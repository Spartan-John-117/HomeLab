# Architecture

Le matériel principal : un pare-feu, un switch, un serveur et un poste d'administration. Le serveur fait tourner Proxmox et une dizaine de VM et de conteneurs, répartis en zones de confiance. Tout est créé et configuré par Ansible ; l'hôte n'est pas sauvegardé, puisqu'il se reconstruit depuis le dépôt.

<p align="center"><img src="../assets/architecture.svg" alt="Architecture : pare-feu OPNsense, switch 802.1Q, serveur Proxmox découpé en zones, poste d'administration, copies externes, serveur hors site prévu" width="100%"></p>

## Matériel

| Composant | Choix |
| --- | --- |
| Pare-feu | Mini PC dédié sous OPNsense |
| Switch | Switch manageable avec VLAN 802.1Q, sans API ([conséquences](securite-reseau.md#switch)) |
| Serveur | Processeur Intel avec GPU intégré, mémoire dimensionnée VM par VM avec de la marge, stockage système NVMe chiffré |
| Données | Plusieurs disques durs de tailles différentes, passés tels quels à la VM NAS, et un disque réservé à la sauvegarde des appareils tiers |
| Alimentation | Onduleur piloté par NUT, avec arrêt propre quand la batterie s'épuise |

Avant toute installation, disques de données débranchés, la plate-forme a été qualifiée : BIOS à jour, test mémoire complet, test de charge prolongé. Les erreurs matérielles sont ensuite surveillées en continu ([détail](qualite-et-exploitation.md#qualification-du-matériel)).

## Répartition des services

| Service | Type | Zone | Rôle |
| --- | --- | --- | --- |
| Coffre de secrets et PKI | VM | Admin | OpenBao : secrets d'Ansible, autorité de certification intermédiaire |
| NAS | VM | NAS | Fichiers, NFSv4 avec Kerberos |
| KDC | VM | NAS | Authentification Kerberos, séparée du NAS pour que la clé maîtresse ne soit pas sur le serveur de fichiers |
| Réception de sauvegardes | VM | Backup-Reception | Sauvegardes des appareils tiers, en ajout seulement |
| Supervision | VM | Supervision | Prometheus, Loki, Grafana, Alertmanager, ntfy |
| Détection | VM | Supervision | Wazuh |
| Ingestion | VM | Ingestion | Récupération et préparation des contenus avant leur import, sortie par un tunnel chiffré |
| Jellyfin, Seerr, Kodi | LXC non privilégiés | Media Distant, Media Local | Services médias |
| Proxmox Backup Server | VM sur le poste d'administration | Admin | Sauvegarde des VM et conteneurs, sur une machine physiquement distincte du serveur |

### Choix entre VM et conteneur

Un service qui reçoit du contenu non maîtrisé ou qui garde des secrets tourne dans une VM, avec son propre noyau. Les autres tournent dans des conteneurs LXC non privilégiés, où l'UID 0 du conteneur correspond à un UID sans privilège sur l'hôte. Seule exception, Jellyfin reste en conteneur pour partager le GPU intégré avec Kodi ([détail](services-medias.md#partage-du-gpu)).

## Hyperviseur

### Stockage et chiffrement

- Le système est sur ZFS, avec compression et instantanés.
- Le chiffrement natif de ZFS protège les données en cas de vol du serveur.
- Le disque se déverrouille à distance, par un accès dédié joignable seulement depuis le réseau d'administration ou un tunnel VPN réservé à cet usage.
- Les disques de données sont passés aux VM par identifiant stable, jamais par `/dev/sdX`, et l'hôte garde la surveillance SMART.

### Durcissement

- SSH n'accepte que des clés matérielles résidentes (`ed25519-sk`, FIDO2), et la connexion root est refusée.
- L'interface web exige une double authentification (WebAuthn avec clé physique) et n'est accessible que depuis le réseau d'administration.
- Les services inutiles sont masqués, et Ansible vérifie à chaque passage la liste des ports en écoute. IPv6 est désactivé.
- Un chien de garde matériel redémarre l'hôte si le noyau se fige.

## Déploiement avec Ansible

- Ansible seul, sans OpenTofu, pour n'avoir qu'un outil à maintenir ([D01](decisions.md#d01--ansible-seul-sans-opentofu)). Un rôle compare chaque VM ou conteneur à sa déclaration et n'applique que les différences, en appelant l'API de Proxmox directement sur l'hôte, sans jeton supplémentaire.
- Les VM sont construites avec `debootstrap` depuis les dépôts Debian, dont apt vérifie chaque paquet avec la clé de l'archive ([D06](decisions.md#d06--systèmes-construits-par-debootstrap)). Système minimal, sans cloud-init, et clé SSH de l'hôte connue avant le premier démarrage.
- Les conteneurs n'ont pas de serveur SSH. Un plugin de connexion écrit pour le projet fait passer Ansible par l'hyperviseur, toujours avec les clés matérielles.
- Les rôles décrivent une configuration, pas des versions : une reconstruction installe les versions du moment, après une mise à jour complète.

---

[← Le projet](projet.md) · [Sommaire](README.md) · [Sécurité réseau →](securite-reseau.md)
