# Le projet

Une infrastructure domestique sécurisée, entièrement décrite en code, supervisée, sauvegardée, et qu'on peut reconstruire à partir du dépôt seul. Chaque étape est d'abord conçue par écrit, puis automatisée, puis validée par des critères de sortie mesurables.

La V1 du homelab a démarré en janvier 2025. La V2, reprise de zéro, a commencé en octobre 2026 : un peu plus de 170 commits en dix semaines, sept étapes sur dix terminées.

## Objectifs

| Objectif | En pratique |
| --- | --- |
| Sécurité | Zones de confiance, refus par défaut, flux internes chiffrés, authentification matérielle, détection d'intrusion |
| Maintenabilité | Des outils établis plutôt que des scripts maison, des mises à jour automatiques, une documentation à jour à chaque étape |
| Reconstructibilité | Tout redéployer sur un autre matériel à partir du dépôt et du trousseau d'urgence |
| Usage quotidien | Une médiathèque fiable : lecture 4K sur vidéoprojecteur et home cinéma, lecture à distance, demandes de contenu |

## Contraintes de départ

- Un seul exemplaire de chaque équipement principal : un pare-feu, un switch, un serveur, un poste d'administration et un onduleur. Faute de préproduction physique, les changements risqués passent d'abord par un banc d'essai en machines virtuelles.
- Le Wi-Fi n'est pas considéré comme fiable. Un appareil sans fil est traité comme un appareil extérieur et passe par le VPN.
- Les flux internes sont chiffrés : NFSv4 avec Kerberos pour les fichiers, TLS avec une autorité interne pour les interfaces web.
- La sortie HDMI 4K vers le vidéoprojecteur et le home cinéma est prioritaire. Elle a été validée avant tout autre service média.

## Principes

1. Chaque choix est argumenté, en comparant les alternatives.
2. Entre sécurité et simplicité, la sécurité l'emporte, et le compromis est écrit.
3. Une étape n'est terminée que lorsqu'elle fonctionne et qu'elle est sécurisée.
4. Tout est en code et versionné dans Git ; les secrets sont gérés à part.
5. Les conteneurs LXC sont non privilégiés, sauf exception justifiée par écrit.
6. Les machines et les comptes ont des noms neutres, qui ne disent pas ce qu'ils contrôlent.
7. La supervision et les sauvegardes passent avant les services, pour couvrir chaque machine dès sa création.
8. La documentation s'écrit en même temps que le code, en séparant ce que fait l'infrastructure de la raison des choix.
9. Une technologie mise en place à la main pour l'apprendre est automatisée avant de passer à l'étape suivante.

## Étapes

<p align="center"><img src="../assets/phases.svg" alt="Avancement : étapes 0 à 6 terminées ; 7 et 9 en cours ; 8 à venir" width="100%"></p>

Ce sont les étapes de la V2. Le réseau vient en premier, puisque tout en dépend. Les sauvegardes existent avant la première machine, la supervision avant les services.

| Étape | Contenu | État |
| --- | --- | --- |
| 0. Préparation | Qualification du serveur (BIOS, test mémoire, test de charge), relevés du matériel, supports d'installation vérifiés | Terminée |
| 1. Réseau | Plan de VLAN, pare-feu OPNsense piloté par Ansible, DHCP et DNS, VPN WireGuard, banc d'essai, mise en service | Terminée |
| 2. Hyperviseur | Proxmox durci, chiffrement ZFS avec déverrouillage à distance, VM et conteneurs créés par Ansible, coffre de secrets et PKI | Terminée |
| 3. Sauvegardes | Proxmox Backup Server, copie hors site chiffrée, restauration testée | Terminée |
| 4. Stockage | NAS en VM, mergerfs sur btrfs, NFSv4 avec Kerberos, sauvegarde des appareils tiers | Terminée |
| 5. Supervision et sécurité | Prometheus, Loki, Grafana, Alertmanager, ntfy, Wazuh, Suricata | Validée |
| 6. Services médias | Jellyfin, Seerr, Kodi, ingestion, reverse proxy et TLS | Validée |
| 7. Postes clients | Poste d'administration, poste secondaire, confiance dans l'autorité interne | Partielle, en attente de matériel de test |
| 8. Recette finale | Recette de bout en bout, état validé étiqueté dans Git | À venir |
| 9. Documentation et portabilité | Documentation publiable (ce dépôt), redéploiement complet sur un matériel vierge | En cours |

Les critères de chaque étape sont dans [Qualité, tests et exploitation](qualite-et-exploitation.md#critères-de-sortie).

## Méthode de travail

- Le code d'une étape n'est écrit qu'une fois sa conception terminée, juste avant de l'appliquer sur le matériel.
- Avant d'écrire le code, toute la documentation du bloc est relue pour repérer les contradictions entre étapes, comme les [dépendances circulaires entre protections](resilience.md#dépendances-circulaires).
- Les décisions sont datées et argumentées dans un [registre](decisions.md). Les questions ouvertes sont listées, puis tranchées ou reportées explicitement.
- Un assistant de développement (Claude Code) sert à la mise en place de chaque brique.

## Suite du projet

- Un laboratoire AWX isolé sur le banc d'essai, pour apprendre l'outil sans l'introduire en production ([pourquoi](decisions.md#d16--awx-écarté-en-production)).
- Un serveur de sauvegarde dédié, allumé en permanence, installé hors site pour la redondance. Les sauvegardes ne dépendront plus de l'allumage du poste d'administration. Il s'ajoutera à la copie dans le cloud, éventuellement avec une copie déconnectée, et servira de point de reprise si le site principal est perdu.
- Sur ce même serveur, la vidéosurveillance, avec accès distant aux images. Les caméras seront dans leur propre zone, sans accès à Internet, et les images ne seront consultables à distance que par le VPN, sans nouveau port exposé.

### Vidéosurveillance et RGPD

Les images de personnes identifiables sont des données personnelles. Le RGPD ne s'applique pas à un usage strictement personnel ou domestique (article 2), mais cette exception tombe dès qu'une caméra filme au-delà de la propriété privée, par exemple la voie publique (arrêt *Ryneš* de la Cour de justice de l'Union européenne, 2014). Enregistrer l'image d'une personne dans un lieu privé sans son consentement est en outre une infraction pénale (article 226-1 du Code pénal).

La conception suivra les recommandations de la CNIL pour les particuliers :

- les caméras ne filment que la propriété ; la voie publique et les propriétés voisines sont exclues par l'orientation des caméras et, si besoin, par des zones masquées dans l'image ;
- les occupants du lieu hors site sont informés et d'accord, les visiteurs prévenus par un panneau ; une personne qui travaille sur place est informée et n'est filmée ni en permanence pendant son travail, ni dans ses espaces de pause ;
- pas d'enregistrement du son, et un enregistrement déclenché par la détection de mouvement plutôt que continu quand c'est suffisant ;
- une durée de conservation courte, fixée à l'avance et appliquée par une purge automatique, avec une alerte si la purge échoue (la CNIL retient un mois au plus dans les cas où elle fixe une durée) ;
- des comptes nominatifs avec double authentification, une consultation par le VPN seulement et un journal des consultations ;
- des images chiffrées sur le disque, qui ne sont pas copiées dans le cloud puisque ce ne sont pas des données de reprise.

---

[Sommaire](README.md) · [Architecture →](architecture.md)
