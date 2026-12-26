# HomeLab

Infrastructure personnelle : réseau segmenté, hyperviseur chiffré, coffre de secrets et PKI interne, supervision, détection d'intrusion, sauvegardes testées par restauration. Tout est décrit en Ansible et se reconstruit à partir du dépôt.

[![CI](https://github.com/Spartan-John-117/HomeLab/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Spartan-John-117/HomeLab/actions/workflows/ci.yml)
![Ansible](https://img.shields.io/badge/Ansible-EE0000?logo=ansible&logoColor=white)
![Proxmox](https://img.shields.io/badge/Proxmox%20VE-E57000?logo=proxmox&logoColor=white)
![OPNsense](https://img.shields.io/badge/OPNsense-D94F00?logo=opnsense&logoColor=white)
![WireGuard](https://img.shields.io/badge/WireGuard-88171A?logo=wireguard&logoColor=white)
![OpenBao](https://img.shields.io/badge/OpenBao-1F2937)
![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?logo=prometheus&logoColor=white)
![Wazuh](https://img.shields.io/badge/Wazuh-3D5AFE)
![Debian](https://img.shields.io/badge/Debian-A81D33?logo=debian&logoColor=white)

[English summary](README.en.md)

<p align="center">
  <img src="assets/architecture.svg" alt="Architecture : pare-feu OPNsense, switch 802.1Q, serveur Proxmox découpé en zones de confiance, poste d'administration, copies externes, serveur hors site prévu" width="100%">
</p>

Le homelab existe depuis janvier 2025. La version actuelle, la V2, est repartie de zéro en octobre 2026 ; en dix semaines, elle compte 48 rôles Ansible et un peu plus de 170 commits. Plusieurs centaines de tests de flux vérifient les règles du pare-feu.

## Principaux choix techniques

- Aucune règle de pare-feu n'est saisie à la main. Une matrice de flux en YAML génère à la fois les règles et les tests : ce qui est autorisé doit passer, le reste doit être refusé ([sécurité réseau](docs/securite-reseau.md)).
- Les secrets de reprise ne dépendent pas de l'infrastructure qu'ils servent à reconstruire. La clé du coffre est partagée en trois parts (Shamir), l'autorité racine est hors ligne et chaque clé FIDO2 a un double ([résilience](docs/resilience.md)).
- La supervision ne fait que recevoir : elle n'ouvre aucune connexion vers le réseau d'administration. Un service externe prévient si elle se tait ([supervision](docs/supervision-et-detection.md)).
- Sauvegardes chiffrées côté client, copie hors site sur plusieurs générations et test de restauration automatique ([données et sauvegardes](docs/donnees-et-sauvegardes.md)).
- Le trafic interne est chiffré aussi : NFSv4 en `krb5p`, TLS signé par l'autorité interne, clés matérielles pour l'administration ([secrets et identités](docs/secrets-et-identites.md)).
- Les 16 décisions principales sont notées avec les options écartées ([registre des décisions](docs/decisions.md)).

## Domaines couverts

| Domaine | Mise en œuvre | Outils |
| --- | --- | --- |
| Réseau et sécurité | Zones de confiance en refus par défaut vérifié par des tests, VPN avec une portée par appareil appliquée par le pare-feu, DNS imposé et filtré, détection d'intrusion, audit du pare-feu | OPNsense, VLAN 802.1Q, WireGuard, Unbound, Suricata |
| Systèmes et virtualisation | Hyperviseur chiffré déverrouillable à distance, VM construites depuis des paquets signés, conteneurs non privilégiés avec GPU partagé, qualification du matériel | Proxmox VE, ZFS, Debian, LXC |
| Infrastructure as Code | 48 rôles idempotents, rôles communs à la production et au banc d'essai, extensions écrites en Python (filtre, plugins de connexion et de lecture de secrets) | Ansible, pytest, libvirt |
| Secrets et identités | Coffre de secrets, PKI à deux niveaux avec renouvellement automatique, Kerberos, clés matérielles pour tous les accès d'administration | OpenBao, MIT Kerberos, FIDO2, WebAuthn |
| Stockage et sauvegarde | Partage de fichiers chiffré et authentifié, sauvegardes chiffrées côté client, copie hors site, réception en ajout seulement, restauration testée | NFSv4, mergerfs, btrfs, Proxmox Backup Server, restic |
| Observabilité et détection | Métriques, journaux et alertes jusqu'au téléphone, règles de détection écrites et testées, conformité CIS | Prometheus, Loki, Grafana, Alertmanager, ntfy, Wazuh |
| Méthode | Conception écrite avant le code, critères de sortie par étape, mises à jour automatiques avec retour arrière, exercices de reprise | Git, banc d'essai, documentation d'exploitation |

## Démo

[demo/flow-matrix](demo/flow-matrix/) reprend le mécanisme de la matrice de flux avec des données fictives. Le script génère les règles du pare-feu et les vérifications attendues ; 21 tests contrôlent leur cohérence et quelques invariants de sécurité.

<p align="center">
  <img src="assets/matrice-de-flux.svg" alt="La matrice de flux produit les règles du pare-feu et les tests qui les vérifient" width="85%">
</p>

```bash
cd demo/flow-matrix
python -m pip install -r requirements.txt
python flow_matrix.py rules      # règles générées, blocages en premier
python flow_matrix.py checks     # 109 vérifications attendues
python -m pytest -q tests        # cohérence et invariants de sécurité
```

## Documentation

Tout est dans [docs/](docs/README.md). [Le projet](docs/projet.md) et [Architecture](docs/architecture.md) donnent la vue d'ensemble, puis une page par domaine : [sécurité réseau](docs/securite-reseau.md), [secrets et PKI](docs/secrets-et-identites.md), [données et sauvegardes](docs/donnees-et-sauvegardes.md), [supervision](docs/supervision-et-detection.md), [services médias](docs/services-medias.md), [reprise après sinistre](docs/resilience.md). La méthode est décrite dans [Qualité et exploitation](docs/qualite-et-exploitation.md) et le [registre des décisions](docs/decisions.md), les problèmes rencontrés dans les [retours d'expérience](docs/retours-experience.md).

## Avancement

<p align="center">
  <img src="assets/phases.svg" alt="Étapes 0 à 6 terminées ; 7 et 9 en cours ; 8 à venir" width="100%">
</p>

Réseau, hyperviseur, sauvegardes, stockage, supervision et services médias sont en service et validés. Les postes clients sont en cours de configuration, en attendant du matériel de test. Reste la recette finale de l'ensemble.

## À propos de ce dépôt

Ce dépôt public est rédigé à part. Il contient la documentation de conception et une démo ; le code de l'infrastructure reste dans un dépôt privé. Adresses, noms de machines, comptes, chemins et valeurs de configuration ont été retirés, et les machines sont désignées par leur rôle. Un script vérifie l'absence de ces informations avant chaque publication.

## Licence

La documentation et les schémas sont sous licence [CC BY 4.0](LICENSE-docs), et le code de la démo sous licence [MIT](demo/flow-matrix/LICENSE). © 2026 Spartan-John-117.

Les logiciels cités (Proxmox, OPNsense, Wazuh, etc.) restent soumis à leurs propres licences, et leurs noms et logos appartiennent à leurs détenteurs respectifs.
