# Résilience et reprise

Chaque protection (disque chiffré, coffre scellé, sauvegardes chiffrées) est aussi une chose qu'il faut pouvoir rouvrir après un sinistre. Règle de base : aucun secret nécessaire à la reprise ne dépend de l'infrastructure qu'il sert à reconstruire. Les procédures de secours sont testées.

## Dépendances circulaires

La relecture de la conception a fait apparaître trois boucles entre protections :

- les sauvegardes étaient chiffrées avec une clé conservée dans le coffre, lui-même sauvegardé, sur un disque chiffré dont la phrase de passe n'était notée nulle part ailleurs ;
- le poste d'administration concentrait le dépôt Git, les clés SSH et les sauvegardes, ce qui en faisait un point de défaillance unique pour toute la reprise ;
- si le coffre ou le pare-feu tombait, le poste d'administration perdait l'accès à Internet au moment où il en avait besoin pour tout réinstaller.

Les décisions ci-dessous les corrigent.

## Décisions de reprise

| Sujet | Décision |
| --- | --- |
| Trousseau d'urgence | Deux formes indépendantes, dans deux lieux différents ; chacune couvre l'indisponibilité de l'autre |
| Clé du coffre | Partage de Shamir, deux parts sur trois, dans trois lieux différents. Aucun lieu n'en détient deux, aucun détenteur ne peut agir seul, et la perte d'un lieu en laisse assez pour repartir |
| Clés physiques | Deux clés FIDO2 identiques, conservées dans deux lieux différents pour ne pas disparaître ensemble |
| Accès SSH d'administration | Clés matérielles résidentes : la clé privée n'est pas sur le poste, donc perdre le poste ne coupe pas l'accès aux serveurs |
| Autorité racine | Exportable et conservée dans le trousseau, pour ne pas avoir à installer une nouvelle racine sur tous les appareils après un sinistre |
| Certificats de service | Une validité assez longue pour tenir pendant une absence où le coffre resterait scellé |
| Kit de reprise | Support hors ligne avec des images système vérifiées et une copie du dépôt, sans aucun secret, pour pouvoir réinstaller sans Internet |
| Internet de secours | Une connexion indépendante du pare-feu, déjà configurée sur le poste d'administration, pour réinstaller même si le pare-feu est hors service |

## Coupures de courant et redémarrages

- L'onduleur alimente les équipements principaux. Il est piloté par NUT, qui lance un arrêt propre quand la batterie atteint un seuil, et son passage sur batterie déclenche une alerte.
- Au retour du courant, le matériel redémarre seul, puis le serveur attend qu'on déverrouille son disque à distance. Si l'accès distant est indisponible, le serveur attend le retour de l'opérateur, plutôt qu'un chiffrement affaibli ([D08](decisions.md#d08--pas-de-déverrouillage-automatique-du-chiffrement)).
- Déverrouillage à distance testé depuis un réseau extérieur, par le tunnel VPN réservé à cet usage.
- Après une mise à jour du noyau, le serveur ne redémarre pas seul ; une alerte « redémarrage en attente » le signale.
- Un chien de garde matériel redémarre l'hôte si le noyau se fige.
- L'ordre de démarrage des VM est défini dans le code, pour que les services dont dépendent les autres démarrent en premier.

## Accès de secours

Des accès de secours existent pour le cas où les clés matérielles ou le coffre seraient indisponibles. Ils demandent un accès physique ou plusieurs parts de clé, et chaque utilisation déclenche une alerte d'urgence. Les accès provisoires de la construction suivent la même règle.

## Options écartées

- Le descellement automatique par un service tiers, qui annulerait l'intérêt d'un coffre scellé et d'un disque chiffré.
- Du matériel de rechange (second pare-feu, second switch), trop coûteux pour un usage domestique ; pendant une panne du pare-feu, la box assure la connexion de la maison.
- La sauvegarde du pool média, expliquée dans [Données et sauvegardes](donnees-et-sauvegardes.md#compromis-acceptés).

## Exercices

Chaque accès de secours a été testé : connexion avec la seconde clé FIDO2 seule, descellement du coffre avec deux parts, régénération du jeton racine, accès local, reconstruction du pare-feu depuis le kit sur le banc d'essai. L'alerte d'urgence est arrivée sur le téléphone à chaque utilisation.

Des exercices de reconstruction sont prévus régulièrement, pour vérifier qu'on repart toujours du dépôt et du trousseau avec les versions logicielles du moment, et que la documentation de reprise suit. Les scénarios : perte du poste d'administration, du serveur, du coffre.

---

[← Services médias](services-medias.md) · [Sommaire](README.md) · [Qualité, tests et exploitation →](qualite-et-exploitation.md)
