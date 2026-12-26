# Services médias

La partie la plus exposée de l'infrastructure : fichiers d'origine inconnue, utilisateurs distants, sources externes. Jellyfin sert la lecture à distance, Kodi la lecture locale sur le vidéoprojecteur et le home cinéma, Seerr les demandes de contenu. Une VM d'ingestion récupère et prépare les contenus avant leur import dans la bibliothèque.

## Répartition

| Service | Type | Raison |
| --- | --- | --- |
| Jellyfin | LXC non privilégié, sans *nesting* | Traite des fichiers d'origine non maîtrisée ; pas de Docker, pour ne pas relâcher les protections du conteneur ([D15](decisions.md#d15--jellyfin-natif-sans-docker)) |
| Seerr | LXC non privilégié, Docker | Demandes de contenu ; ni GPU, ni médias, ni montage |
| Kodi | LXC non privilégié, natif | Lecture locale avec sortie HDMI |
| Applications d'ingestion | VM, Docker | Zone la plus exposée (contenu non fiable, sources externes), d'où un noyau séparé |

## Sortie HDMI

La lecture locale est l'usage principal. Avant tout déploiement, un conteneur jetable a servi à valider que Kodi pouvait piloter la sortie HDMI depuis un conteneur non privilégié : décodage matériel, 4K à 60 Hz, audio transmis au home cinéma. Kodi pilote l'affichage directement, sans serveur graphique.

Particularité du matériel : l'allumage du home cinéma impose une réinitialisation de l'affichage. Un service détecte le changement d'état du port HDMI et lance la réinitialisation.

## Partage du GPU

Jellyfin et Kodi utilisent le même GPU intégré, l'un pour le transcodage (Quick Sync), l'autre pour le décodage et l'affichage. Un GPU ne pouvant être attribué qu'à une seule VM, ce partage impose des conteneurs : c'est la seule exception à la [règle de choix entre VM et conteneur](architecture.md#choix-entre-vm-et-conteneur). Jellyfin, pourtant exposé, n'a donc que l'isolation d'un conteneur. Le risque est réduit par des conteneurs non privilégiés, qui ne reçoivent que les accès au GPU dont ils ont besoin.

Charge du transcodage mesurée sur un film 4K HEVC HDR : avec la configuration par défaut, la vidéo n'était pas décodée sur le GPU et `ffmpeg` montait à 360 % de processeur ; après correction, 70 %, et 15 % pour le conteneur ([détail](retours-experience.md#transcodage-matériel-incomplet)).

## Accès à la bibliothèque

Ni Jellyfin ni Kodi n'accèdent directement au NAS. L'hôte monte la bibliothèque (NFSv4 avec Kerberos, en lecture seule) et la leur transmet en *bind mount*. Kodi synchronise sa bibliothèque depuis Jellyfin avec une extension et lit les fichiers directement.

## Zone d'ingestion

Elle manipule le contenu le moins fiable. Elle tourne dans une VM et ne sort jamais directement par la connexion de la maison.

- Tout le trafic sortant des applications passe par un client VPN en conteneur, avec coupure automatique. Les applications partagent son espace réseau : si le tunnel tombe, plus rien ne sort. De son côté, le pare-feu n'autorise la zone qu'à joindre le point d'entrée du tunnel.
- Absence de fuite vérifiée, y compris pendant un redémarrage du client VPN. Ce redémarrage oblige à relancer les applications rattachées, et un service s'en charge ([détail](retours-experience.md#perte-de-réseau-après-redémarrage-du-client-vpn)).
- La clé privée du VPN est lue dans le coffre et montée en fichier, en lecture seule, plutôt que passée en variable d'environnement.
- L'écriture sur le NAS se fait en NFSv4 avec Kerberos, avec un export par disque pour que les liens physiques fonctionnent.
- Une alternative plus récente, qui regroupe plusieurs applications, est écartée faute de maturité.

## Accès et certificats

Chaque service est derrière un reverse proxy Traefik, configuré par fichiers statiques et sans accès au socket Docker. Les ports des applications ne sont jamais exposés sur le réseau.

- Jellyfin et Seerr ont un certificat public (Let's Encrypt, challenge DNS), parce qu'ils servent des utilisateurs extérieurs et des téléviseurs sur lesquels on ne peut pas installer l'autorité interne.
- Tous les autres services, y compris les applications de la zone d'ingestion, utilisent l'autorité interne.
- L'accès depuis l'extérieur passe uniquement par le VPN, avec un tunnel de portée Media par appareil.

## Recette

La recette médias vérifie, dans cet ordre : la sortie HDMI, le transcodage matériel, les comptes, la connexion rapide depuis un téléviseur, une demande complète (demande dans Seerr, récupération, import par lien physique, apparition dans Jellyfin) et la coupure automatique du tunnel. Elle est terminée : la lecture simultanée sur le vidéoprojecteur et à distance avec transcodage, les demandes de contenu de bout en bout et la coupure du tunnel ont été validées.

Les sources de contenu sont volontairement peu nombreuses : un indexeur privé principal, complété par des indexeurs publics à faible priorité. Une médiathèque musicale, montée en lecture seule comme les autres, est servie sans passer par un fournisseur de métadonnées sur Internet.

Des métriques propres aux médias (état du tunnel, applications d'ingestion, téléchargements en erreur, transcodages en cours) alimentent un tableau de bord et des alertes ([supervision](supervision-et-detection.md#tableaux-de-bord)).

---

[← Supervision et détection](supervision-et-detection.md) · [Sommaire](README.md) · [Résilience et reprise →](resilience.md)
