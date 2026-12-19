"""Tests hors réseau de la matrice de flux.

Trois familles :
- cohérence : la matrice se résout, chaque règle est vérifiée et réciproquement ;
- garde-fous : une matrice incohérente est refusée avant tout déploiement ;
- invariants de sécurité : des propriétés de la politique, écrites comme des tests.
"""
import copy
import re

import pytest
import yaml

from flow_matrix import DEFAULT_DENY_PORTS, HERE, MatrixError, Plan

NETWORK = yaml.safe_load((HERE / "network.yml").read_text(encoding="utf-8"))
MATRIX = yaml.safe_load((HERE / "matrix.yml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def plan() -> Plan:
    return Plan(NETWORK, MATRIX)


def build(**changes) -> Plan:
    """Plan construit sur une copie modifiée de la matrice."""
    matrix = copy.deepcopy(MATRIX)
    for key, value in changes.items():
        matrix[key] = value
    return Plan(NETWORK, matrix)


def flow(**fields) -> dict:
    return {"id": "test", "description": "test", "proto": "tcp", "ports": [443], **fields}


# --- cohérence

@pytest.mark.parametrize("phase", [1, 2])
def test_matrix_resolves_at_every_phase(phase):
    plan = Plan(NETWORK, MATRIX, phase)
    assert plan.rules() and plan.checks()


def test_rules_and_checks_match(plan):
    """Le pare-feu et les tests disent la même chose : aucun flux posé sans test, aucun test sans flux."""
    rule_ids = {r.flow_id for r in plan.rules()}
    checked_ids = {c.flow_id for c in plan.checks() if not c.flow_id.startswith(("denied:", "default:"))}
    assert rule_ids == checked_ids


def test_blocks_are_evaluated_before_passes(plan):
    sequences = [(r.action, r.sequence) for r in plan.rules()]
    last_block = max(s for a, s in sequences if a == "block")
    first_pass = min(s for a, s in sequences if a == "pass")
    assert last_block < first_pass


def test_only_refusals_are_logged(plan):
    assert all(r.log == (r.action == "block") for r in plan.rules())


def test_rules_trace_back_to_matrix(plan):
    ids = {f["id"] for f in MATRIX["flows"] + MATRIX["blocks"]}
    for rule in plan.rules():
        match = re.match(r"mx:([\w-]+)", rule.description)
        assert match and match.group(1) in ids


def test_flows_contain_no_literal_address():
    """Les règles s'écrivent sur des noms (zones, rôles, alias), jamais sur des adresses en dur."""
    literal = re.compile(r"\d+\.\d+\.\d+\.\d+")
    for entry in MATRIX["flows"] + MATRIX["blocks"] + MATRIX["denied"]:
        for name in [entry["from"], entry["to"]]:
            for value in name if isinstance(name, list) else [name]:
                assert not literal.search(str(value)), entry


def test_future_flows_wait_for_their_phase():
    assert "media-requests" not in {r.flow_id for r in Plan(NETWORK, MATRIX, 1).rules()}
    assert "media-requests" in {r.flow_id for r in Plan(NETWORK, MATRIX, 2).rules()}


def test_empty_alias_skipped_with_reason(plan):
    skipped = [c for c in plan.checks() if c.skip]
    assert skipped and all(c.address is None and "alias vide" in c.skip for c in skipped)


def test_default_deny_between_zones(plan):
    """Pour chaque couple de zones, chaque port témoin est soit ouvert par une règle, soit vérifié refusé."""
    zones = list(plan.zones)
    for src in zones:
        for dst in zones:
            if src == dst:
                continue
            for port in DEFAULT_DENY_PORTS:
                opened = plan._allows(src, dst, "tcp", port) is not None
                tested = any(c.expect == "deny" and c.source == src and c.target == dst and c.port == port
                             for c in plan.checks())
                assert opened != tested, (src, dst, port)


# --- garde-fous

def test_duplicate_id_is_rejected():
    with pytest.raises(MatrixError, match="en double"):
        build(flows=MATRIX["flows"] + [dict(MATRIX["flows"][0])])


def test_unknown_name_is_rejected():
    with pytest.raises(MatrixError, match="inconnue"):
        build(flows=[flow(**{"from": "Admin", "to": "printer"})])


def test_tcp_without_ports_is_rejected():
    with pytest.raises(MatrixError, match="ports requis"):
        build(flows=[flow(**{"from": "Admin", "to": "NAS", "ports": []})])


def test_invalid_port_is_rejected():
    with pytest.raises(MatrixError, match="port invalide"):
        build(flows=[flow(**{"from": "Admin", "to": "NAS", "ports": [70000]})])


def test_any_reserved_to_blocks():
    with pytest.raises(MatrixError, match="inconnue"):
        build(flows=[flow(**{"from": "Admin", "to": "any"})])


def test_contradicting_flow_is_rejected():
    """Ouvrir Supervision → Admin viole la politique : la matrice est refusée, rien n'est déployé."""
    with pytest.raises(MatrixError, match="contredit"):
        build(flows=MATRIX["flows"] + [flow(id="oops", **{"from": "Supervision", "to": "Admin", "ports": [22]})])


# --- invariants de sécurité

def _passes_from(plan: Plan, zone: str):
    return [r for r in plan.rules() if r.action == "pass" and r.interface == zone]


def test_supervision_never_reaches_admin(plan):
    admin = str(plan.zones["Admin"].network)
    assert all(r.destination != admin for r in _passes_from(plan, "Supervision"))


def test_guest_only_firewall_and_internet(plan):
    for rule in _passes_from(plan, "Guest"):
        assert rule.destination == "self" or rule.destination_invert, rule.description


def test_nfs_only_ingest_and_hypervisor(plan):
    """Les lecteurs (Media) passent par un montage en lecture seule de l'hyperviseur, jamais en direct."""
    nfs = [r for r in plan.rules() if r.action == "pass" and "2049" in r.ports]
    assert {r.interface for r in nfs} == {"Ingest", "Admin"}
    assert all("2049" not in r.ports for r in _passes_from(plan, "Media"))


def test_dot_blocked_from_every_zone(plan):
    blocked = {r.interface for r in plan.rules() if r.action == "block" and "853" in r.ports}
    assert blocked == set(plan.zones)


def test_servers_use_named_aliases_only(plan):
    """Seuls le poste d'administration et les invités ont une sortie Internet générale."""
    general = {r.interface for r in plan.rules() if r.action == "pass" and r.destination_invert}
    assert general == {"Admin", "Guest"}
