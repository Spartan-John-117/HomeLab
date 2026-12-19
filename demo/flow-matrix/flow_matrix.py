#!/usr/bin/env python3
"""Matrice de flux → règles de pare-feu et vérifications attendues.

Démonstrateur autonome du principe appliqué dans le homelab : un seul fichier de données (matrix.yml)
produit à la fois les règles du pare-feu et la liste des tests qui les vérifient, dans les deux sens :
chaque flux autorisé doit passer, et ce qui n'est pas dans la matrice doit être refusé.

Les données sont fictives. Dans le projet réel, les règles sont poussées dans OPNsense par un rôle Ansible
(ce module y est un filtre Jinja) et les vérifications sont jouées par pytest depuis une sonde par VLAN.

Usage :
    python flow_matrix.py rules   [--phase N]   règles générées, dans l'ordre d'évaluation
    python flow_matrix.py checks  [--phase N]   vérifications attendues (autorisé / refusé)
    python flow_matrix.py mermaid [--phase N]   schéma des flux autorisés, au format Mermaid
"""
from __future__ import annotations

import argparse
import ipaddress
import itertools
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent

PROTOCOLS = ("tcp", "udp", "tcp/udp", "icmp", "any")
ALL, SELF, INTERNET, ANY = "all", "self", "internet", "any"
PRIVATE_ALIAS = "PrivateNetworks"
RULE_PREFIX = "mx:"
BLOCK_SEQUENCE = 100    # blocages évalués avant les autorisations
PASS_SEQUENCE = 1000    # autorisations : toutes « quick », l'ordre entre elles est sans effet
DEFAULT_DENY_PORTS = (22, 443)


class MatrixError(ValueError):
    """La matrice est incohérente : rien ne doit être déployé."""


@dataclass(frozen=True)
class Zone:
    name: str
    vlan: int
    network: ipaddress.IPv4Network
    probe_host: int

    @property
    def gateway(self) -> str:
        return str(self.network.network_address + 1)

    @property
    def probe(self) -> str:
        return str(self.network.network_address + self.probe_host)


@dataclass(frozen=True)
class Host:
    role: str
    zone: str
    address: str


@dataclass(frozen=True)
class Rule:
    flow_id: str
    action: str                 # pass | block
    interface: str              # zone source : règle posée en entrée sur son interface
    protocol: str
    source: str                 # réseau de la zone ou alias d'hôte
    destination: str            # réseau, alias, « self » ou « any »
    destination_invert: bool    # True pour « internet » : tout sauf PrivateNetworks
    ports: tuple[str, ...]
    log: bool
    sequence: int
    description: str


@dataclass(frozen=True)
class Check:
    flow_id: str
    expect: str                 # allow | deny
    source: str                 # zone d'où part la sonde
    target: str                 # nom lisible de la destination
    address: str | None         # adresse ou nom réellement testé
    protocol: str
    port: int | None
    skip: str | None = None     # raison si la vérification ne peut pas être jouée


def _as_list(value) -> list:
    return value if isinstance(value, list) else [value]


def _split_protocol(proto: str) -> list[str]:
    return ["tcp", "udp"] if proto == "tcp/udp" else [proto]


class Plan:
    """Matrice résolue contre le plan d'adressage, à une phase donnée du projet."""

    def __init__(self, network: dict, matrix: dict, phase: int | None = None):
        addressing = network["addressing"]
        prefix, probe_host = addressing["prefix"], int(addressing.get("probe_host", 250))
        self.internet_target = addressing["internet_target"]

        self.zones: dict[str, Zone] = {}
        for z in network["zones"]:
            net = ipaddress.ip_network(f"{prefix}.{z['vlan']}.0/24")
            if z["name"] in self.zones:
                raise MatrixError(f"zone en double : {z['name']}")
            self.zones[z["name"]] = Zone(z["name"], int(z["vlan"]), net, probe_host)

        self.hosts: dict[str, Host] = {}
        for h in network["hosts"]:
            if h["role"] in self.hosts:
                raise MatrixError(f"rôle d'hôte en double : {h['role']}")
            if h["zone"] not in self.zones:
                raise MatrixError(f"hôte {h['role']} : zone inconnue {h['zone']}")
            address = str(self.zones[h["zone"]].network.network_address + int(h["host"]))
            self.hosts[h["role"]] = Host(h["role"], h["zone"], address)

        self.aliases: dict[str, dict] = matrix.get("aliases") or {}
        if PRIVATE_ALIAS not in self.aliases:
            raise MatrixError(f"alias {PRIVATE_ALIAS} absent : « internet » ne peut pas se résoudre")
        clash = set(self.aliases) & (set(self.zones) | set(self.hosts))
        if clash:
            raise MatrixError(f"nom ambigu (alias et zone ou rôle à la fois) : {sorted(clash)}")

        self.flows: list[dict] = matrix.get("flows") or []
        self.blocks: list[dict] = matrix.get("blocks") or []
        self.denied: list[dict] = matrix.get("denied") or []
        self.final_phase = max([int(f.get("phase", 1)) for f in self.flows + self.blocks] + [1])
        self.phase = self.final_phase if phase is None else int(phase)

        self._validate()
        self._rules = self._expand()
        self._check_denied_against_rules()

    # --- chargement

    @classmethod
    def load(cls, directory: Path = HERE, phase: int | None = None) -> "Plan":
        read = lambda name: yaml.safe_load((directory / name).read_text(encoding="utf-8"))
        return cls(read("network.yml"), read("matrix.yml"), phase)

    # --- validation

    def _validate(self) -> None:
        seen: set[str] = set()
        for entry in self.flows + self.blocks:
            fid = entry.get("id")
            if not fid:
                raise MatrixError(f"entrée sans identifiant : {entry}")
            if fid in seen:
                raise MatrixError(f"identifiant en double : {fid}")
            seen.add(fid)
            if entry.get("proto") not in PROTOCOLS:
                raise MatrixError(f"{fid} : protocole inconnu {entry.get('proto')!r}")
            has_ports = bool(entry.get("ports"))
            if (entry["proto"] in ("icmp", "any")) == has_ports:
                raise MatrixError(f"{fid} : ports requis pour tcp/udp, interdits pour icmp/any")
            for port in entry.get("ports", []):
                if not (isinstance(port, int) and 0 < port < 65536):
                    raise MatrixError(f"{fid} : port invalide {port!r}")
            for name in _as_list(entry["from"]):
                self._source_zone(name, fid)
            for name in _as_list(entry["to"]):
                self._destination(name, fid, allow_any=entry in self.blocks)

        for entry in self.denied:
            for name in _as_list(entry["from"]):
                if name not in self.zones:
                    raise MatrixError(f"refus « {entry.get('description')} » : la source doit être une zone")
            for name in _as_list(entry["to"]):
                if name not in self.zones and name not in self.hosts:
                    raise MatrixError(f"refus « {entry.get('description')} » : destination inconnue {name}")

    def _sources(self, value) -> list[str]:
        out: list[str] = []
        for name in _as_list(value):
            out += list(self.zones) if name == ALL else [name]
        return out

    def _source_zone(self, name: str, fid: str) -> tuple[str, str]:
        """(zone de l'interface, objet source) pour un nom employé dans « from »."""
        if name == ALL:
            return ALL, ALL
        if name in self.zones:
            return name, str(self.zones[name].network)
        if name in self.hosts:
            return self.hosts[name].zone, f"host_{name}"
        raise MatrixError(f"{fid} : source inconnue « {name} » (ni zone, ni rôle d'hôte)")

    def _destination(self, name: str, fid: str, allow_any: bool = False) -> tuple[str, bool]:
        """(objet destination, inversé) pour un nom employé dans « to »."""
        if name == SELF:
            return SELF, False
        if name == INTERNET:
            return PRIVATE_ALIAS, True
        if name == ANY and allow_any:
            return ANY, False
        if name in self.zones:
            return str(self.zones[name].network), False
        if name in self.hosts:
            return f"host_{name}", False
        if name in self.aliases:
            return name, False
        raise MatrixError(f"{fid} : destination inconnue « {name} »")

    # --- règles

    def _active(self, entry: dict) -> bool:
        start, end = int(entry.get("phase", 1)), entry.get("until_phase")
        return start <= self.phase and (end is None or self.phase <= int(end))

    def _expand(self) -> list[Rule]:
        rules: list[Rule] = []
        for entries, action, sequence, log in ((self.blocks, "block", BLOCK_SEQUENCE, True),
                                               (self.flows, "pass", PASS_SEQUENCE, False)):
            for entry in filter(self._active, entries):
                sources, destinations = self._sources(entry["from"]), _as_list(entry["to"])
                labelled = len(sources) > 1 or len(destinations) > 1
                for src, dst in itertools.product(sources, destinations):
                    interface, source = self._source_zone(src, entry["id"])
                    destination, invert = self._destination(dst, entry["id"], allow_any=action == "block")
                    label = f" [{src} → {dst}]" if labelled else ""
                    rules.append(Rule(
                        flow_id=entry["id"], action=action, interface=interface,
                        protocol=entry["proto"], source=source, destination=destination,
                        destination_invert=invert, ports=tuple(str(p) for p in entry.get("ports", [])),
                        log=log, sequence=sequence,
                        description=f"{RULE_PREFIX}{entry['id']}{label} — {entry['description']}",
                    ))
        descriptions = [r.description for r in rules]
        if len(descriptions) != len(set(descriptions)):
            raise MatrixError("deux règles auraient la même description (traçabilité perdue)")
        return sorted(rules, key=lambda r: r.sequence)

    def rules(self) -> list[Rule]:
        return list(self._rules)

    # --- couverture

    def _allows(self, zone: str, target: str, proto: str, port: int) -> Rule | None:
        """Règle d'autorisation qui laisserait passer zone → target (zone ou rôle d'hôte), sinon None."""
        wanted = {str(self.zones[target].network)} if target in self.zones else \
            {f"host_{target}", str(self.zones[self.hosts[target].zone].network)}
        for rule in self._rules:
            if rule.action != "pass" or rule.interface != zone:
                continue
            if rule.protocol not in (proto, "tcp/udp", "any"):
                continue
            if rule.ports and str(port) not in rule.ports:
                continue
            if rule.destination in wanted or rule.destination == ANY:
                return rule
        return None

    def _check_denied_against_rules(self) -> None:
        """Un refus explicite contredit par une autorisation est une erreur de conception, pas un détail."""
        for entry in self.denied:
            proto = entry.get("proto", "tcp")
            for src, dst, port in itertools.product(_as_list(entry["from"]), _as_list(entry["to"]),
                                                    entry.get("ports", DEFAULT_DENY_PORTS)):
                rule = self._allows(src, dst, proto, int(port))
                if rule:
                    raise MatrixError(f"le refus {src} → {dst}:{port} est contredit par {rule.flow_id}")

    # --- vérifications

    def _target(self, zone: str, dst_name: str) -> tuple[str, str | None, str | None]:
        """(libellé, adresse testée, raison d'ignorer) pour une destination vue depuis une zone."""
        if dst_name == SELF:
            return "pare-feu", self.zones[zone].gateway, None
        if dst_name in (INTERNET, ANY):
            return INTERNET, self.internet_target, None
        if dst_name in self.zones:
            return dst_name, self.zones[dst_name].probe, None
        if dst_name in self.hosts:
            return dst_name, self.hosts[dst_name].address, None
        content = self.aliases[dst_name].get("content") or []
        if not content:
            return dst_name, None, "alias vide : la règle existe mais ne laisse rien passer"
        return dst_name, str(content[0]), None

    def checks(self) -> list[Check]:
        checks: list[Check] = []

        # 1. Chaque règle posée produit ses vérifications : autorisation → doit passer, blocage → doit échouer.
        for entries, expect in ((self.blocks, "deny"), (self.flows, "allow")):
            for entry in filter(self._active, entries):
                for src, dst in itertools.product(self._sources(entry["from"]), _as_list(entry["to"])):
                    zone, _ = self._source_zone(src, entry["id"])
                    label, address, skip = self._target(zone, dst)
                    ports = entry.get("ports") or [None]
                    for proto, port in itertools.product(_split_protocol(entry["proto"]), ports):
                        checks.append(Check(entry["id"], expect, zone, label, address, proto, port, skip))

        # 2. Refus explicites, tirés de la politique de sécurité.
        for entry in self.denied:
            proto = entry.get("proto", "tcp")
            for src, dst, port in itertools.product(_as_list(entry["from"]), _as_list(entry["to"]),
                                                    entry.get("ports", DEFAULT_DENY_PORTS)):
                address = self.zones[dst].probe if dst in self.zones else self.hosts[dst].address
                checks.append(Check(f"denied:{src}->{dst}", "deny", src, dst, address, proto, int(port)))

        # 3. Refus par défaut : entre deux zones, ce qu'aucune règle n'ouvre doit être refusé
        #    (sauf si un refus explicite le vérifie déjà).
        explicit = {(c.source, c.target, c.protocol, c.port) for c in checks if c.expect == "deny"}
        for src, dst in itertools.permutations(self.zones, 2):
            for port in DEFAULT_DENY_PORTS:
                if not self._allows(src, dst, "tcp", port) and (src, dst, "tcp", port) not in explicit:
                    checks.append(Check(f"default:{src}->{dst}", "deny", src, dst,
                                        self.zones[dst].probe, "tcp", port))
        return checks

    # --- schéma

    def mermaid(self) -> str:
        """Flux autorisés, agrégés par (zone source, destination), au format Mermaid."""
        edges: dict[tuple[str, str], set[str]] = {}
        for entry in filter(self._active, self.flows):
            for src, dst in itertools.product(self._sources(entry["from"]), _as_list(entry["to"])):
                zone, _ = self._source_zone(src, entry["id"])
                target = self.hosts[dst].zone if dst in self.hosts else dst
                if dst == SELF:
                    target = "Pare-feu"
                ports = entry.get("ports") or [entry["proto"]]
                edges.setdefault((zone, target), set()).update(str(p) for p in ports)
        node = lambda name: "".join(c for c in name if c.isalnum()) or "n"
        lines = ["flowchart LR"]
        for (src, dst), ports in sorted(edges.items()):
            if src == dst:
                continue
            label = ", ".join(sorted(ports, key=lambda p: (not p.isdigit(), p.zfill(5))))
            lines.append(f'    {node(src)}["{src}"] -- "{label}" --> {node(dst)}["{dst}"]')
        return "\n".join(lines)


# --- interface en ligne de commande

def _table(rows: list[list[str]], headers: list[str]) -> str:
    widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    return "\n".join([fmt.format(*headers), fmt.format(*("-" * w for w in widths))]
                     + [fmt.format(*map(str, r)) for r in rows])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=("rules", "checks", "mermaid"))
    parser.add_argument("--phase", type=int, help="phase atteinte (défaut : état final)")
    args = parser.parse_args(argv)
    try:
        plan = Plan.load(phase=args.phase)
    except MatrixError as exc:
        print(f"Matrice refusée : {exc}", file=sys.stderr)
        return 1

    if args.command == "rules":
        rows = [[r.sequence, r.action, r.interface, r.protocol, r.source,
                 ("!" if r.destination_invert else "") + r.destination, ",".join(r.ports) or "*",
                 "oui" if r.log else "", r.flow_id] for r in plan.rules()]
        print(_table(rows, ["seq", "action", "interface", "proto", "source", "destination", "ports", "journal", "flux"]))
        print(f"\n{len(rows)} règles, phase {plan.phase}/{plan.final_phase}. Tout le reste : refusé et journalisé.")
    elif args.command == "checks":
        checks = plan.checks()
        rows = [[c.expect, c.source, c.target, c.address or "-", c.protocol, c.port or "*",
                 c.skip or "", c.flow_id] for c in checks]
        print(_table(rows, ["attendu", "depuis", "vers", "adresse", "proto", "port", "ignoré", "origine"]))
        allow = sum(c.expect == "allow" and not c.skip for c in checks)
        deny = sum(c.expect == "deny" and not c.skip for c in checks)
        print(f"\n{len(checks)} vérifications : {allow} autorisées, {deny} refusées, "
              f"{sum(bool(c.skip) for c in checks)} ignorées (avec leur raison).")
    else:
        print(plan.mermaid())
    return 0


if __name__ == "__main__":
    sys.exit(main())
