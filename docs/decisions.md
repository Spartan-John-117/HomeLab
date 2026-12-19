# Registre des décisions

Les décisions qui ont orienté la conception, au format ADR (*Architecture Decision Record*) : le contexte, le choix, ce qui a été écarté et ce que cela implique. Une décision révisée garde la trace de la version précédente.

| # | Décision | Domaine |
| --- | --- | --- |
| [D01](#d01--ansible-seul-sans-opentofu) | Ansible seul, sans OpenTofu | Automatisation |
| [D02](#d02--une-matrice-de-flux-source-unique) | Une matrice de flux, source unique | Réseau |
| [D03](#d03--opnsense-par-son-api-et-vérification-de-dérive-pour-le-reste) | OPNsense par son API, et vérification de dérive pour le reste | Réseau |
| [D04](#d04--ipv6-désactivé-partout) | IPv6 désactivé partout | Réseau |
| [D05](#d05--vm-ou-lxc--un-critère-unique) | VM ou LXC : un critère unique | Virtualisation |
| [D06](#d06--systèmes-construits-par-debootstrap) | Systèmes construits par `debootstrap` | Virtualisation |
| [D07](#d07--openbao-coffre-et-pki) | OpenBao, coffre et PKI | Secrets |
| [D08](#d08--pas-de-déverrouillage-automatique-du-chiffrement) | Pas de déverrouillage automatique du chiffrement | Secrets |
| [D09](#d09--nfsv4-avec-kerberos-et-un-kdc-dédié) | NFSv4 avec Kerberos, et un KDC dédié | Stockage |
| [D10](#d10--mergerfs-sur-btrfs-sans-redondance) | mergerfs sur btrfs, sans redondance | Stockage |
| [D11](#d11--deux-outils-de-sauvegarde) | Deux outils de sauvegarde | Sauvegarde |
| [D12](#d12--sauvegarde-opportuniste-plutôt-que-réveil-à-distance) | Sauvegarde opportuniste plutôt que réveil à distance | Sauvegarde |
| [D13](#d13--supervision-en-mode-push) | Supervision en mode push | Supervision |
| [D14](#d14--outils-standards-plutôt-que-scripts-maison) | Outils standards plutôt que scripts maison | Supervision |
| [D15](#d15--jellyfin-natif-sans-docker) | Jellyfin natif, sans Docker | Médias |
| [D16](#d16--awx-écarté-en-production) | AWX écarté en production | Méthode |

---

## D01 · Ansible seul, sans OpenTofu

*Révisée le 11 novembre 2026. Version précédente : OpenTofu pour le provisionnement, Ansible pour la configuration.*

Question rouverte à la création de la première VM. OpenTofu apporte un état complet, où une ressource retirée du code est détruite sans logique de purge à écrire, et un `plan` qui montre chaque écart attribut par attribut. En contrepartie, il ajoute un outil et un langage, un fichier d'état contenant de la configuration et des secrets (à chiffrer, stocker et sauvegarder), un jeton d'API de plus, et sépare la création de la configuration.

Ansible reste seul. Un rôle compare chaque VM ou conteneur à sa déclaration et n'applique que les écarts. Il appelle l'API de Proxmox sur l'hôte (`pvesh`) avec un compte dédié, ce qui n'ajoute aucun secret et laisse l'interface web à l'opérateur.

Le provisionnement est moins déclaratif et la purge s'écrit à la main, comme c'était déjà le cas pour le pare-feu. À revoir si le nombre de machines ou leur fréquence de recréation augmente nettement.

## D02 · Une matrice de flux, source unique

Des règles saisies dans une interface finissent par dériver, et rien ne garantit que ce qui doit être bloqué l'est.

Les flux sont décrits une fois, dans un fichier YAML, sur des noms (zones, rôles d'hôtes, alias) et jamais sur des adresses. Un filtre Ansible en tire les règles d'OPNsense, pytest en tire les vérifications dans les deux sens, jouées depuis une sonde par VLAN. Piloter `nmap` ou `nc` a été écarté : la source et la destination étant deux sondes maîtrisées, une connexion TCP ou un aller-retour UDP en Python suffit, et les tests UDP deviennent fiables.

La matrice sert donc aussi de recette réseau, puis de test de non-régression. Voir la [démo](../demo/flow-matrix/).

## D03 · OPNsense par son API, et vérification de dérive pour le reste

La collection Ansible communautaire n'est pas déclarée compatible avec la version d'OPNsense retenue, et l'API ne couvre pas la configuration des interfaces.

Trois options ont été écartées. Une version plus ancienne d'OPNsense, compatible avec la collection, ne recevait plus de correctifs de sécurité. Modifier `config.xml` par SSH contourne les validations, dépend d'un format interne et demande un accès root sur l'hôte le plus exposé. Restaurer un export de configuration sortirait la configuration du code.

La collection est utilisée après un test de fumée module par module au banc d'essai, avec repli sur l'API directe. Ce que l'API ne couvre pas est fait une fois à la main, selon une procédure écrite, puis vérifié par Ansible à chaque passage.

## D04 · IPv6 désactivé partout

*3 novembre 2026, premier point traité d'un audit externe.*

La box distribue de l'IPv6. Sans politique explicite, des règles pensées pour l'IPv4 seraient contournables en IPv6. IPv6 est donc coupé sur le pare-feu et sur chaque hôte (`sysctl`), et un test de recette vérifie qu'aucun appareil n'obtient d'adresse globale.

Aucun service n'est joignable en IPv6. Le choix est réversible si un besoin apparaît, avec alors une politique écrite pour les deux familles.

## D05 · VM ou LXC : un critère unique

Tout ce qui reçoit du contenu non maîtrisé ou garde des secrets a son propre noyau, donc une VM : coffre de secrets, NAS, KDC, réception de sauvegardes, supervision, Wazuh, ingestion. Les services applicatifs simples tournent en LXC non privilégiés, l'UID 0 du conteneur correspondant à un UID sans privilège sur l'hôte.

Jellyfin et Kodi font exception : Jellyfin est exposé, mais les deux doivent partager le GPU intégré. En VM, le passage d'un GPU est exclusif, et le partage virtuel n'est pas fiable sur ce matériel. Ils n'ont donc que l'isolation d'un conteneur, risque accepté et réduit par des conteneurs non privilégiés et un accès au GPU limité au nécessaire.

## D06 · Systèmes construits par `debootstrap`

*11 novembre 2026.*

Les images cloud officielles ne sont protégées que par le transport (HTTPS), pas par une signature, et un modèle cloné vieillit entre deux reconstructions. Chaque VM est donc construite depuis les dépôts Debian : apt vérifie chaque paquet avec la clé de l'archive, le système est minimal, sans cloud-init, et la clé SSH de l'hôte est générée par l'hyperviseur, donc connue avant le premier démarrage.

## D07 · OpenBao, coffre et PKI

OpenBao sert à la fois de coffre de secrets et d'autorité de certification intermédiaire. La racine est générée hors ligne et conservée dans le trousseau d'urgence.

Un second outil de PKI (`step-ca`) n'apportait rien de plus. Une racine non exportable a aussi été écartée : elle ne se sauvegarde pas, et un sinistre obligerait à redistribuer une nouvelle racine sur tous les appareils.

Comme un coffre redémarré reste scellé jusqu'à ce que deux parts de clé soient réunies, les certificats de service ont une validité assez longue. Aucun jeton racine n'est conservé. Détails dans [Secrets, identités et PKI](secrets-et-identites.md).

## D08 · Pas de déverrouillage automatique du chiffrement

Un descellement automatique, par un service tiers ou au démarrage, annulerait l'intérêt d'un coffre scellé et d'un disque chiffré en cas de vol du serveur.

Après une coupure ou une mise à jour du noyau, le serveur attend donc sa phrase de passe. Il se déverrouille à distance, par un accès dédié joignable depuis le réseau d'administration ou par un tunnel VPN réservé à cet usage. Si cet accès est indisponible, le serveur attend le retour de l'opérateur.

## D09 · NFSv4 avec Kerberos, et un KDC dédié

NFSv4 seulement, en `sec=krb5p` (authentification et chiffrement), avec un KDC MIT dans sa propre VM pour que la clé maîtresse ne soit pas sur le serveur de fichiers. Le KDC n'expose que la distribution de tickets.

La base Kerberos a d'abord été créée à la main, pour comprendre son fonctionnement, puis principaux et keytabs ont été automatisés avant l'étape suivante, comme l'exigent ses critères de sortie.

Les identités décalées des conteneurs non privilégiés n'ont pas de ticket. La solution est décrite dans les [retours d'expérience](retours-experience.md#kerberos-dans-des-conteneurs-non-privilégiés).

## D10 · mergerfs sur btrfs, sans redondance

Les disques sont de tailles différentes et le contenu, volumineux, est reconstituable. Chaque disque est formaté en btrfs indépendant, et mergerfs les réunit : perdre un disque ne fait perdre que son contenu. Des instantanés en lecture seule, jamais exportés, protègent contre une fausse manipulation ou un rançongiciel côté client.

Le RAID et un pool ZFS homogène gaspillent de la place avec des tailles hétérogènes. Sauvegarder le pool coûterait plus que le reste de l'infrastructure. Un sinistre total ferait donc perdre ce contenu, ce qui est accepté.

## D11 · Deux outils de sauvegarde

Proxmox Backup Server sauvegarde les VM et les conteneurs (déduplication, chiffrement côté client). restic, avec rest-server en ajout seulement, sauvegarde les appareils tiers.

PBS est conçu pour des images de VM, pas pour des fichiers personnels venant d'appareils variés, dont certains sous Windows ou macOS. Le mode *append-only* de rest-server répond aussi au risque visé : un appareil compromis peut ajouter des sauvegardes, pas en effacer.

## D12 · Sauvegarde opportuniste plutôt que réveil à distance

Le serveur de sauvegarde est une VM du poste d'administration, qui n'est pas allumé en permanence. Le réveiller chaque nuit par Wake-on-LAN aurait obligé à rendre son disque chiffré déverrouillable sans personne, et ajouté un flux.

C'est donc l'hyperviseur qui guette le poste : à intervalle régulier, si PBS répond et qu'aucune sauvegarde n'a réussi récemment, il sauvegarde. Le poste n'a ainsi aucun droit sur l'hyperviseur.

La perte maximale de données dépend de l'usage du poste, et une alerte se déclenche au-delà de quelques jours sans sauvegarde. Le serveur hors site prévu, allumé en permanence, doit lever cette limite ([suite du projet](projet.md#suite-du-projet)).

## D13 · Supervision en mode push

Les agents poussent métriques et journaux. La supervision n'ouvre aucune connexion de collecte, et le réseau d'administration lui est fermé. Elle tourne en VM parce qu'elle reçoit en continu les journaux des machines les plus exposées.

Une supervision compromise ne donne donc aucune prise sur l'administration. En contrepartie, les hôtes d'administration ne sont observés que par leurs propres agents.

## D14 · Outils standards plutôt que scripts maison

Des scripts maison (collecte d'événements, surveillance de fichiers, état des disques) auraient suffi pour démarrer, mais chaque cas aurait été à écrire, tester et maintenir.

Le choix s'est porté sur Prometheus, Loki et Grafana pour les métriques et les journaux, Wazuh pour l'intégrité des fichiers, l'audit et les vulnérabilités, et Suricata pour le réseau. blackbox_exporter remplace Uptime Kuma, pour n'avoir qu'un tableau de bord. ntfy a été remis en question puis gardé : il est auto-hébergé, léger et maintenu, alors que Pushover ou Telegram dépendent d'un service tiers.

Wazuh est plus lourd à exploiter que des scripts, mais il couvre bien plus de cas.

## D15 · Jellyfin natif, sans Docker

*Revue de sécurité du 24 octobre 2026.*

Docker dans un LXC exige le *nesting*, qui relâche des protections du conteneur. Or ce conteneur traite des fichiers d'origine non maîtrisée et sert des utilisateurs distants.

Jellyfin s'installe donc depuis le dépôt officiel, sans nesting, avec une clé de dépôt épinglée par empreinte. Seerr, qui a besoin de Docker mais n'a ni GPU, ni média, ni montage, a son propre conteneur.

## D16 · AWX écarté en production

*5 novembre 2026.*

AWX ne peut pas construire le réseau sur lequel il tourne. Il ne sait pas utiliser des clés SSH matérielles, qui demandent un toucher, et il faudrait donc stocker des clés logicielles dans sa base. Il concentrerait enfin tous les identifiants et l'accès à tous les VLAN.

Il sera installé dans un laboratoire isolé sur le banc d'essai, pour apprendre l'outil sans en faire un point d'entrée unique vers tout le réseau.

---

[← Qualité, tests et exploitation](qualite-et-exploitation.md) · [Sommaire](README.md) · [Retours d'expérience →](retours-experience.md)
