# Données et sauvegardes

Une VM NAS sert les fichiers en NFSv4 avec Kerberos (`sec=krb5p`), donc avec authentification et chiffrement. Proxmox Backup Server sauvegarde les VM et les conteneurs sur une autre machine, chiffrés côté client, puis une copie part hors site. Les appareils tiers ont leur propre serveur de sauvegarde, en ajout seulement.

## Stockage

- Le pool média regroupe plusieurs disques durs de tailles différentes, chacun en btrfs, réunis en un seul point de montage par mergerfs.
- Le NAS est une VM Debian minimale qui ne fait que servir des fichiers. Les disques lui sont passés bruts, par identifiant stable ; l'hôte garde la surveillance SMART.
- Un disque séparé, rattaché à une VM dédiée, reçoit les sauvegardes des appareils tiers sans passer par le NAS.

```mermaid
flowchart LR
    SEED["Ingestion<br/>écriture"] -- "NFSv4 krb5p" --> NAS
    HOST["Hôte Proxmox<br/>lecture seule"] -- "NFSv4 krb5p" --> NAS
    KDC["KDC Kerberos<br/>VM dédiée"] -. tickets .-> SEED & HOST & NAS
    NAS["VM NAS<br/>mergerfs"] --> D1[("btrfs")] & D2[("btrfs")] & D3[("btrfs")]
    HOST -- "bind mount lecture seule" --> LXC["LXC Jellyfin et Kodi"]
```

### Pourquoi mergerfs sur btrfs

Avec des disques de tailles différentes, un RAID classique ou un pool ZFS aurait gaspillé de la place. Le contenu du pool est reconstituable et ne fait pas partie de l'infrastructure, donc la capacité et l'indépendance des disques passent avant la redondance. Si un disque lâche, seul son contenu est perdu ([D10](decisions.md#d10--mergerfs-sur-btrfs-sans-redondance)).

Ce choix a des conséquences, couvertes par des tests :

- Les applications importent les contenus préparés par lien physique (*hardlink*) plutôt que par copie, pour ne pas occuper deux fois l'espace. Or un lien physique ne fonctionne que sur un même disque, un même sous-volume btrfs et un même montage. La politique de création `epmfs` de mergerfs place donc un nouveau fichier sur le disque qui contient déjà son dossier parent, et la zone de préparation partage le même sous-volume que la bibliothèque sur chaque disque.
- Comme un lien ne traverse pas deux montages, chaque disque est exporté séparément et monté dans la VM d'ingestion. Chaque disque a une étiquette dans les applications, et un script garde un contenu sur le disque où se trouve déjà son dossier.
- Des instantanés btrfs en lecture seule sont pris régulièrement. Ils ne sont pas exportés : un client NFS compromis ne peut ni les lire ni les supprimer.
- Les disques sont montés sans exécution, sans fichiers de périphérique et sans setuid.

### NFSv4 avec Kerberos

- Seul NFSv4 est activé, en `sec=krb5p` (authentification et chiffrement). Les services propres à NFSv3 sont désactivés.
- Le KDC MIT Kerberos tourne dans sa propre VM, pour que la clé maîtresse ne soit pas sur le serveur de fichiers. Le KDC n'expose que la distribution de tickets ([D09](decisions.md#d09--nfsv4-avec-kerberos-et-un-kdc-dédié)).
- Les principaux et les keytabs sont gérés par Ansible, après une première création manuelle de la base pour en maîtriser le fonctionnement.
- Kerberos exige une heure synchronisée (NTP du pare-feu) et une résolution DNS directe et inverse fiable.
- Seuls deux clients y ont accès : l'hyperviseur, en lecture seule et avec des options de montage restrictives, et la VM d'ingestion, en lecture et écriture avec son propre principal.
- Les conteneurs non privilégiés ne peuvent pas monter NFS. L'hôte monte donc la bibliothèque et la leur transmet en *bind mount*, en lecture seule. Le décalage des identifiants dans les conteneurs impose un mécanisme de tickets spécifique ([détail](retours-experience.md#kerberos-dans-des-conteneurs-non-privilégiés)).

Tests effectués : capture réseau sans aucun contenu lisible, écriture refusée sur le montage en lecture seule, lien physique accepté sur un même disque et refusé entre deux disques, restauration depuis un instantané, redémarrage du NAS sans erreur.

## Sauvegardes

Les sauvegardes existaient avant la première VM : chaque machine est sauvegardée dès sa création.

```mermaid
flowchart LR
    VM["VM et LXC<br/>du serveur"] -- "vzdump, chiffré côté client" --> PBS["Proxmox Backup Server<br/>VM sur le poste admin"]
    FW["Configuration du pare-feu<br/>exportée par API"] --> PBS
    PBS -- "instantané btrfs + archive" --> OFF[("Copie hors site<br/>plusieurs générations")]
```

1. En local, Proxmox Backup Server tourne dans une VM du poste d'administration, donc sur une machine physiquement distincte du serveur. Il assure la déduplication, le chiffrement côté client, une rétention progressive (quotidienne, hebdomadaire, mensuelle) et un quota.
2. Régulièrement, une archive du dépôt de sauvegarde (des blocs déjà chiffrés) part vers un stockage cloud, avec la CLI officielle du fournisseur. Plusieurs générations sont conservées, et la nouvelle archive est vérifiée avant la suppression de la plus ancienne : avec une seule génération, un logiciel malveillant passé inaperçu pourrait contaminer l'unique copie.

L'hyperviseur n'est pas sauvegardé, puisqu'il est entièrement décrit dans Ansible. La configuration du pare-feu est exportée régulièrement par son API.

### Déclenchement des sauvegardes

Le poste d'administration n'est pas allumé en permanence, et le réveiller chaque nuit aurait obligé à rendre son disque chiffré déverrouillable sans intervention. La sauvegarde est donc opportuniste ([D12](decisions.md#d12--sauvegarde-opportuniste-plutôt-que-réveil-à-distance)) :

- la VM PBS démarre avec le poste ;
- sur le serveur, un minuteur vérifie régulièrement si PBS répond et si aucune sauvegarde n'a réussi récemment ; dans ce cas, il sauvegarde toutes les machines, à débit limité ;
- c'est l'hyperviseur qui déclenche la sauvegarde, et le poste n'a aucun droit sur lui ;
- une sauvegarde interrompue reprend au passage suivant (testé en coupant la VM pendant un transfert) ;
- la supervision alerte si aucune sauvegarde n'a réussi depuis plusieurs jours.

### Clés et accès

La clé de chiffrement de PBS est stockée dans le coffre de secrets et dans le trousseau d'urgence hors ligne. Il y a deux comptes : un compte d'administration avec double authentification matérielle, et un compte de sauvegarde qui peut créer des sauvegardes mais ne peut ni les purger, ni les supprimer, ni administrer le serveur.

### Copie hors site

- CLI officielle du fournisseur ; le client tiers expérimental existant exigeait le mot de passe du compte.
- Les identifiants du stockage cloud ne sont jamais écrits sur disque.
- Test d'acceptation préalable : débits stables à l'envoi comme au téléchargement, aucune limitation ni erreur, et des fichiers identiques à l'original au retour, aussi bien pour de gros fichiers que pour des centaines de petits.
- À chaque réussite, la tâche envoie un signal à un service de contrôle externe, qui alerte si le signal n'arrive plus.

### Restauration

Un test automatique restaure une machine dans une VM jetable. La supervision suit la date de la dernière restauration réussie, comme l'âge de chaque sauvegarde. Des exercices de reconstruction ont lieu en plus périodiquement ([Résilience](resilience.md#exercices)).

## Sauvegarde des appareils tiers

Un service séparé reçoit les sauvegardes d'appareils qui ne sont pas entièrement de confiance, y compris sous Windows ou macOS.

- restic et rest-server tournent dans une VM dédiée, en mode ajout seulement (*append-only*) : un client, même compromis, ne peut ni supprimer ni réécrire un instantané ([D11](decisions.md#d11--deux-outils-de-sauvegarde)).
- Chaque appareil a son compte et son dépôt, avec un mot de passe long généré par Ansible et stocké dans le coffre. Le chiffrement se fait côté client ; le serveur ne voit que des données chiffrées.
- TLS est obligatoire, avec un certificat de l'autorité interne.
- Les tests confirment qu'un client peut sauvegarder, mais ne peut ni supprimer un instantané ou son dépôt, ni réécrire des données, ni accéder au dépôt d'un autre appareil ; sans identifiants, tout accès est refusé.
- Les clients ne pouvant pas purger, une tâche planifiée, extérieure à la zone de réception, applique la rétention, avec une alerte en cas d'échec.
- La zone de réception ne peut joindre aucune autre zone du réseau.

## Compromis acceptés

| Compromis | Raison |
| --- | --- |
| Le contenu du pool média n'est pas sauvegardé | Le volume est important et le contenu est reconstituable ; sa sauvegarde coûterait plus que le reste de l'infrastructure. Il est protégé par les instantanés btrfs et une liste des contenus irremplaçables, mais un sinistre total le ferait perdre |
| Pas de sauvegarde quand le poste est éteint | Une alerte se déclenche au-delà de quelques jours. Le serveur hors site prévu, allumé en permanence, doit lever cette limite |
| La sauvegarde pourrait ralentir le poste | Débit limité et priorité d'entrée-sortie basse |
| La CLI du fournisseur cloud est récente | Test d'acceptation, alerte en cas d'échec, solution de repli identifiée |

---

[← Secrets, identités et PKI](secrets-et-identites.md) · [Sommaire](README.md) · [Supervision et détection →](supervision-et-detection.md)
