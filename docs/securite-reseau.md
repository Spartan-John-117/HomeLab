# Sécurité réseau

Un VLAN par zone de confiance, et aucun flux d'une zone à l'autre sans règle explicite. Les règles sont écrites une seule fois, dans une matrice de flux en YAML qui configure OPNsense et génère les tests. Depuis Internet, seul le port WireGuard est ouvert.

## Zones

Le Wi-Fi n'a pas de zone à lui : un appareil sans fil est considéré comme extérieur et doit passer par le VPN. Les numéros de VLAN et le plan d'adressage ne sont pas publiés.

| Zone | Contenu |
| --- | --- |
| Switch-MGMT | Gestion du switch, joignable seulement depuis Admin |
| Admin | Poste d'administration, gestion de l'hyperviseur, coffre de secrets et PKI, serveur de sauvegarde |
| Supervision | Métriques, journaux, alertes, détection |
| NAS | Serveur de fichiers et KDC Kerberos |
| Backup-Reception | Sauvegarde des appareils tiers, sur un disque et une VM séparés du NAS |
| Media Distant | Jellyfin et Seerr, accessibles aux utilisateurs extérieurs par le VPN |
| Media Local | Kodi, sortie HDMI vers le vidéoprojecteur |
| Ingestion | Récupération et préparation des contenus, sortie par un tunnel chiffré |
| AV | Vidéoprojecteur et home cinéma |
| Guest | Appareils de passage |
| VPN | Sous-réseau des tunnels WireGuard |
| Quarantine | Ports inutilisés ; aucune interface côté pare-feu, donc rien n'y est routé |

```mermaid
flowchart LR
    INTERNET(("Internet"))
    VPN["VPN WireGuard<br/>une portée par tunnel"]
    ADMIN["Administration"]
    SUPER["Supervision"]
    SERV["Services<br/>données, médias, ingestion"]
    PERIPH["Appareils non fiables<br/>invités, audio-vidéo"]

    INTERNET -- "seul point d'entrée" --> VPN
    VPN -- "selon la portée" --> SERV
    ADMIN -- gestion --> SERV
    SERV & ADMIN -. "métriques, journaux (push)" .-> SUPER
    SUPER -- interdit --x ADMIN
    SERV -- "sorties filtrées" --> INTERNET
    PERIPH -- "Internet seulement" --> INTERNET
```

Le schéma regroupe les zones par niveau de confiance ; le détail des flux reste dans la matrice privée.

### Règles principales

Les règles qui comptent le plus pour la sécurité :

- La supervision n'initie aucune connexion de collecte et n'a aucun accès au réseau Admin, même pour des sondes. Les machines d'administration envoient elles-mêmes leurs métriques.
- Jellyfin et Kodi n'accèdent pas au NAS. La bibliothèque leur est fournie en lecture seule par l'hyperviseur. Seule la zone d'ingestion peut écrire sur le NAS.
- La zone de réception des sauvegardes ne peut joindre aucune autre zone.
- Le DNS est imposé : une requête vers un autre serveur que le résolveur interne est bloquée ou redirigée. Cela vaut aussi pour les téléviseurs et projecteurs qui ont leur propre résolveur codé en dur.
- Les sorties vers Internet sont limitées par des alias : un serveur ne joint que ses dépôts de paquets, un lecteur ses sources de métadonnées, et la zone d'ingestion le point d'entrée de son tunnel.

## Matrice de flux

Aucune règle n'est saisie dans l'interface d'OPNsense. Elles sont décrites dans un fichier YAML, en termes de zones, de rôles d'hôtes et d'alias, sans adresse en dur. Deux choses en sont tirées :

1. les règles du pare-feu, par un filtre Ansible : le rôle crée les alias et les règles par l'API d'OPNsense, puis supprime toute règle qui n'est pas dans la matrice ;
2. les vérifications, exécutées par pytest depuis une sonde dans chaque VLAN : un flux autorisé doit passer, tout le reste doit être refusé.

<p align="center"><img src="../assets/matrice-de-flux.svg" alt="La matrice de flux produit les règles du pare-feu et les tests qui les vérifient" width="85%"></p>

Les règles sont appliquées étape par étape : un flux vers un hôte qui n'existe pas encore attend l'étape où l'hôte est créé. Les blocages explicites sont évalués avant les autorisations ; seuls ces blocages et les refus par défaut sont journalisés. Les sondes sont décrites dans [Qualité, tests et exploitation](qualite-et-exploitation.md#tests-de-flux).

La [démo](../demo/flow-matrix/) reproduit ce mécanisme avec des données fictives.

## Accès distant par WireGuard

Un seul port UDP est exposé sur Internet. WireGuard ne répond à aucun paquet non authentifié, donc un scan de ports ne le voit pas.

- Chaque appareil et chaque usage a son propre tunnel, avec ses clés et une clé pré-partagée en plus, qui protégerait les échanges si la cryptographie à clé publique venait à être cassée.
- La portée d'un tunnel est appliquée par le pare-feu. Les `AllowedIPs` d'un client ne servent qu'à son routage local et ne limitent rien ; chaque tunnel reçoit donc une adresse fixe, placée dans l'alias de pare-feu de sa portée.
- Chaque portée correspond à un usage précis et n'ouvre que ce dont cet usage a besoin.
- Un appareil perdu se révoque sans toucher aux autres.

Le nom public du point d'accès utilise un compte DNS dédié, distinct de celui des services exposés : un jeton volé ailleurs ne permettrait pas de rediriger le VPN.

## DNS

Le résolveur, Unbound, interroge directement les serveurs racine au lieu de passer par un résolveur public. Le fournisseur d'accès voit les requêtes, mais aucun service tiers n'en a la vue d'ensemble ni ne peut modifier les réponses. DNSSEC est validé en mode strict et des listes de blocage s'appliquent selon les zones.

Le DNS sur TLS est bloqué par son port. Le DNS sur HTTPS utilise le port 443 et ne peut pas être bloqué de la même façon :

- les serveurs ne peuvent pas s'en servir, puisque leurs sorties sont limitées ;
- sur les zones où l'on navigue, il est limité par une liste de blocage des fournisseurs connus et le domaine canari de Firefox ;
- depuis Guest, un DNS sur HTTPS vers un serveur inconnu reste possible. C'est accepté : Guest n'atteint rien d'interne.

## IPv6

Sans politique dédiée, des règles écrites pour IPv4 pourraient être contournées en IPv6. IPv6 est donc désactivé sur le pare-feu et sur chaque hôte (`sysctl`). Un test de recette vérifie qu'aucun appareil n'obtient d'adresse globale et qu'aucune sortie IPv6 n'est possible ([D04](decisions.md#d04--ipv6-désactivé-partout)).

## Durcissement du pare-feu

Le pare-feu a été audité à partir du code et d'une VM du banc d'essai : lecture de la configuration en root, `pkg audit`, `pkg check` et scan TCP complet depuis chaque zone. Principaux réglages qui en sont sortis :

| Réglage | Raison |
| --- | --- |
| Règle anti-verrouillage désactivée | Elle ouvrait l'administration à tout un VLAN ; l'accès passe désormais par des règles explicites de la matrice |
| HTTP coupé, en-tête HSTS | Le navigateur refuse de revenir en clair |
| SSH limité à des algorithmes modernes, dont des échanges de clés post-quantiques | Retrait des algorithmes anciens |
| NTP et DNS limités aux interfaces internes | Rien n'écoute côté WAN |
| Unbound : identité et version masquées, DNSSEC strict | Moins d'informations divulguées |
| Noyau : lecture du journal et débogage réservés à root | Surface locale réduite |
| Interface web et SSH : double authentification (TOTP) | Un mot de passe ne suffit pas |

### Pilotage d'OPNsense par Ansible

La collection Ansible communautaire n'est pas déclarée compatible avec la version d'OPNsense utilisée. Plutôt que de revenir à une version qui ne reçoit plus de correctifs, chaque module est testé au banc d'essai, avec un repli sur l'API directe. Ces tests ont révélé plusieurs défauts, contournés dans le code ([détail](retours-experience.md#collection-ansible-non-idempotente)).

L'API ne couvre pas la configuration des interfaces : elle est faite une fois à la main, selon une procédure écrite, et Ansible vérifie à chaque passage qu'elle n'a pas changé ([D03](decisions.md#d03--opnsense-par-son-api-et-vérification-de-dérive-pour-le-reste)).

## Switch

Le switch n'a pas d'API. Sa configuration est décrite dans la documentation, appliquée à la main et vérifiée par la recette. Les ports d'accès sont protégés par l'isolation de ports, une limite d'adresses MAC et une limitation du broadcast ; les ports inutilisés sont placés dans un VLAN de quarantaine.

Son interface de gestion est dans un VLAN dédié, joignable seulement depuis Admin, et la recette vérifie qu'elle est injoignable depuis un port d'accès.

## Mise en service

Une configuration réseau appliquée à distance peut couper l'accès qui sert à l'appliquer. Le réseau utilisé pendant l'installation est donc directement le VLAN de gestion, sans sous-réseau provisoire. Un poste de dépannage est branché sur un port de secours, la configuration est appliquée à tous les autres ports, puis validée depuis le poste d'administration. Ce port de secours est surveillé.

---

[← Architecture](architecture.md) · [Sommaire](README.md) · [Secrets, identités et PKI →](secrets-et-identites.md)
