# Démo : matrice de flux

Cette démo reprend le mécanisme qui génère les règles du pare-feu et leurs tests dans le homelab. Les données sont fictives et le code a été réécrit pour fonctionner seul, mais le principe est le même.

<p align="center">
  <img src="../../assets/matrice-de-flux.svg" alt="Un fichier YAML produit à la fois les règles du pare-feu et les tests qui les vérifient" width="820">
</p>

## Principe

Des règles de pare-feu saisies à la main finissent par dériver : on ne sait plus pourquoi une règle existe, on oublie d'en retirer, et rien ne garantit que ce qui doit être bloqué l'est.

Ici, la politique réseau est écrite une seule fois dans [`matrix.yml`](matrix.yml), en termes de zones, de rôles et d'alias, sans adresse. Le script en tire deux choses :

1. les règles du pare-feu. Dans le projet réel, un rôle Ansible les envoie à OPNsense et supprime toute règle qui ne vient pas de la matrice ;
2. les vérifications attendues : chaque flux autorisé doit passer, et ce qui n'est pas dans la matrice doit être refusé.

Les règles et les vérifications viennent de la même source, et un test contrôle que l'une ne va pas sans l'autre.

## Utilisation

```bash
cd demo/flow-matrix
python -m pip install -r requirements.txt

python flow_matrix.py rules             # règles générées, dans l'ordre d'évaluation
python flow_matrix.py checks            # vérifications attendues (autorisé / refusé)
python flow_matrix.py mermaid           # schéma des flux au format Mermaid
python flow_matrix.py rules --phase 1   # règles à une étape antérieure du projet

python -m pytest -q tests               # 21 tests
```

Extrait de `python flow_matrix.py rules` :

```text
seq   action  interface    proto    source             destination       ports   journal  flux
----  ------  -----------  -------  -----------------  ----------------  ------  -------  -------------------
100   block   Guest        tcp      10.80.106.0/24     any               853     oui      block-dns-over-tls
1000  pass    Admin        tcp      10.80.101.0/24     self              443,22           admin-firewall-mgmt
1000  pass    Admin        tcp      10.80.101.0/24     host_monitoring   443              admin-dashboards
1000  pass    Ingest       tcp      10.80.105.0/24     host_nas          2049             ingest-nfs-write
1000  pass    Media        tcp      host_media_server  host_ingest       443              media-requests
1000  pass    Guest        tcp      10.80.106.0/24     !PrivateNetworks  80,443           guest-internet
...
41 règles, phase 2/2. Tout le reste : refusé et journalisé.
```

Extrait de `python flow_matrix.py checks` :

```text
attendu  depuis       vers            adresse        proto  port   ignoré                     origine
allow    Ingest       nas             10.80.103.12   tcp    2049                              ingest-nfs-write
allow    Ingest       TunnelEndpoint  -              udp    51820  alias vide : la règle ...  ingest-tunnel-out
deny     Supervision  Admin           10.80.101.200  tcp    22                                denied:Supervision->Admin
deny     Media        Guest           10.80.106.200  tcp    443                               default:Media->Guest
...
109 vérifications : 45 autorisées, 63 refusées, 1 ignorées (avec leur raison).
```

## Organisation du code

| Fonctionnalité | Emplacement |
| --- | --- |
| Refus par défaut : seules les entrées de `flows` deviennent des autorisations | `Plan._expand` |
| Blocages explicites évalués avant les autorisations, et seuls journalisés | `BLOCK_SEQUENCE`, `test_blocks_are_evaluated_before_passes` |
| Aucune adresse en dur : zones, rôles d'hôtes et alias sont résolus depuis le plan d'adressage | `network.yml`, `test_flows_contain_no_literal_address` |
| Traçabilité : chaque règle porte l'identifiant de sa ligne de matrice | `RULE_PREFIX`, `test_rules_trace_back_to_matrix` |
| Règles appliquées par étape : un flux vers un hôte pas encore créé attend son étape | `phase`, `test_future_flows_wait_for_their_phase` |
| Refus par défaut testé entre chaque paire de zones | `Plan.checks` (étape 3) |
| Une autorisation qui contredit un refus explicite fait échouer la génération, et rien n'est déployé | `_check_denied_against_rules` |
| Un test impossible à jouer est ignoré avec sa raison, et jamais compté comme réussi | `Check.skip` |
| Invariants de sécurité écrits sous forme de tests (la supervision n'ouvre rien vers Admin, les invités n'ont accès qu'à Internet, etc.) | fin de [`tests/test_flow_matrix.py`](tests/test_flow_matrix.py) |

## Différences avec le projet réel

- Les règles sont produites par un filtre Ansible plutôt qu'en ligne de commande. Le rôle du pare-feu crée les alias et les règles par l'API d'OPNsense, puis supprime tout ce qui ne vient pas de la matrice.
- Les vérifications sont jouées par des sondes réseau, une par zone, chacune dans un espace de noms réseau (*network namespace*) avec une interface étiquetée sur le VLAN de la zone. Chaque sonde sert à la fois de source et d'écouteur. Un refus n'est validé que si la connexion expire ; toute autre erreur (pas de route, réseau injoignable) fait échouer le test.
- Chaque appareil WireGuard reçoit une adresse fixe, placée dans l'alias de sa portée (Media, Admin, Backup…), et les règles s'écrivent sur ces alias. Des sondes VPN vérifient qu'un pair n'accède qu'à sa portée.
- Les redirections DNS (NAT de destination) et les listes de blocage DNS sont aussi vérifiées depuis chaque zone.
- Toutes les vérifications passent, au banc d'essai comme en production, où celles qui ne s'appliquent pas sont ignorées avec leur raison.

Pour le contexte : [Sécurité réseau](../../docs/securite-reseau.md) et [Qualité, tests et exploitation](../../docs/qualite-et-exploitation.md).
