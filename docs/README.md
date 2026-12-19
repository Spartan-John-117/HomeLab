# Documentation

Une page par domaine. Les compromis acceptés sont notés là où ils se posent.

Pour un aperçu rapide : le [README](../README.md) et les [retours d'expérience](retours-experience.md). Pour la conception : [Architecture](architecture.md), [Sécurité réseau](securite-reseau.md), [Résilience et reprise](resilience.md), puis la [démo](../demo/flow-matrix/).

## Vue d'ensemble

| Page | Contenu |
| --- | --- |
| [Le projet](projet.md) | Objectifs, contraintes, principes, étapes et avancement |
| [Architecture](architecture.md) | Matériel, répartition en VM et conteneurs, hyperviseur chiffré, déploiement par Ansible |

## Domaines

| Page | Contenu |
| --- | --- |
| [Sécurité réseau](securite-reseau.md) | VLAN en refus par défaut, matrice de flux et tests, WireGuard, DNS, durcissement du pare-feu |
| [Secrets, identités et PKI](secrets-et-identites.md) | Coffre OpenBao, autorité de certification interne, comptes, clés FIDO2 |
| [Données et sauvegardes](donnees-et-sauvegardes.md) | NAS, NFSv4 avec Kerberos, Proxmox Backup Server, copie hors site, sauvegarde des appareils tiers |
| [Supervision et détection](supervision-et-detection.md) | Prometheus, Loki, alertes, Wazuh, conformité CIS |
| [Services médias](services-medias.md) | Jellyfin, Kodi, partage du GPU, zone d'ingestion isolée |
| [Résilience et reprise](resilience.md) | Secrets de reprise, coupures de courant, accès de secours, exercices |

## Méthode

| Page | Contenu |
| --- | --- |
| [Qualité, tests et exploitation](qualite-et-exploitation.md) | Banc d'essai, tests de flux, critères de sortie, mises à jour, conventions |
| [Registre des décisions](decisions.md) | Contexte, choix, options écartées et conséquences |
| [Retours d'expérience](retours-experience.md) | Problèmes rencontrés, cause, correction |

## Conventions

Les machines sont désignées par leur rôle (le NAS, le coffre de secrets), pas par leur nom. Les schémas sont en SVG dans [assets/](../assets/) ou en Mermaid, que GitHub affiche directement.
