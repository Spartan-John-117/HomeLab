# Supervision et détection

Une pile standard : Grafana Alloy sur chaque hôte, Prometheus, Loki, Alertmanager, Grafana, et ntfy pour les notifications. Wazuh surveille les hôtes, Suricata le réseau. Deux contraintes de conception : une panne de la supervision doit être signalée, et une supervision compromise ne doit donner accès à rien.

## Composants

| Composant | Rôle |
| --- | --- |
| Grafana Alloy, sur chaque hôte | Un seul agent pour les métriques et les journaux, qui envoie ses données à la supervision |
| Prometheus | Stockage des métriques (reçues par `remote_write`) et règles d'alerte |
| Loki | Agrégation des journaux |
| Alertmanager | Routage de toutes les alertes |
| ntfy | Notifications sur le téléphone et le poste |
| Grafana | Tableaux de bord, en consultation seulement ; aucune règle d'alerte n'y est définie |
| blackbox_exporter | Sondes de disponibilité HTTP, TCP et ICMP |
| Wazuh | Intégrité des fichiers, journaux d'audit, vulnérabilités, conformité, corrélation |
| Suricata, sur le pare-feu | Détection d'intrusion réseau sur les zones les plus exposées |
| auditd, Fail2ban | Sur chaque hôte, leurs journaux sont analysés par Wazuh |

## Choix de conception

- Les agents envoient leurs données ; la supervision n'ouvre aucune connexion vers les hôtes, et le réseau d'administration lui est fermé ([D13](decisions.md#d13--supervision-en-mode-push)).
- La supervision tourne dans une VM plutôt que dans un conteneur, parce qu'elle reçoit en permanence les journaux de toutes les machines, y compris les plus exposées.
- Les conteneurs sont durcis : écoute en local seulement (sauf le reverse proxy), Docker sans pont ni règles iptables (le pare-feu de la VM est le seul filtre), système de fichiers en lecture seule, aucune capability, pas d'élévation de privilèges, images épinglées par empreinte.
- Chaque agent s'authentifie avec son propre mot de passe, généré et stocké dans le coffre. Seuls les points de réception sont exposés.
- Les machines qui ne tournent pas en permanence ont des alertes adaptées à leur usage.
- L'état SMART des disques est publié par un script sur l'hôte, sans exporteur supplémentaire.
- La rétention est limitée en durée et en taille.

## Alertes

Prometheus évalue les règles d'alerte, avec plusieurs niveaux de gravité et des inhibitions pour éviter les cascades. Elles couvrent entre autres :

- une machine qui ne remonte plus rien, un disque qui se dégrade, la température du processeur ou des disques, les erreurs matérielles du noyau ;
- une sauvegarde sans réussite depuis trop longtemps, avec deux niveaux de gravité, pour chaque type de sauvegarde, y compris la copie hors site et le test de restauration ;
- un certificat proche de l'expiration ;
- le coffre de secrets scellé, non initialisé ou indisponible ;
- le passage de l'onduleur sur batterie, sa batterie faible ou à remplacer ;
- le tunnel de la zone d'ingestion coupé, une application d'ingestion en panne, des téléchargements en erreur ;
- une mise à jour en attente depuis trop longtemps, ou un redémarrage nécessaire.

La chaîne a été testée de bout en bout avec une alerte critique et un avertissement : réception sur le téléphone par le VPN, notifications lisibles et inaccessibles sans compte, aucune fausse alerte au démarrage.

## Surveillance de la supervision

Alertmanager envoie en permanence une alerte `Watchdog` à un service externe (*dead man's switch*), qui alerte si elle cesse d'arriver. Cela couvre l'arrêt de Prometheus, d'Alertmanager, de la VM ou de l'hôte, une panne du pare-feu ou de la box, et une coupure de courant.

Testé en arrêtant Alertmanager, avec un redémarrage programmé à l'avance : l'alerte externe est arrivée.

## Wazuh

- Wazuh a sa propre VM, dimensionnée à partir de mesures. Il est installé par Ansible depuis le dépôt officiel et se met à jour automatiquement, après un instantané de la VM, avec retour arrière si le contrôle de santé échoue.
- Il surveille en temps réel l'intégrité des fichiers sensibles, analyse les journaux d'audit, tient un inventaire et détecte les vulnérabilités.
- Les agents sont installés sur les machines supervisées, y compris le pare-feu. Le journal d'audit du pare-feu alimente des règles dédiées aux changements de configuration sensibles.
- Les règles locales sont écrites à partir de journaux réels et testées avec `wazuh-logtest` avant leur mise en service ([exemple](retours-experience.md#alerte-critique-à-larrêt-de-kodi)).
- Les alertes urgentes et les bannissements Fail2ban sont envoyés sur ntfy.

### Vulnérabilités

Le détecteur de Wazuh compte une alerte par paquet concerné, ce qui surestime beaucoup le nombre de failles distinctes. Une grande partie venait du noyau de la distribution stable, dont les failles ne sont corrigées que dans les versions de développement. Les VM utilisent donc le noyau des rétroportages de la distribution, installé et mis à jour automatiquement par le rôle de base : le nombre de failles distinctes par VM a été divisé par plus de sept ([détail](retours-experience.md#noyau-de-la-distribution-et-vulnérabilités)). Les failles restantes concernent surtout des bibliothèques de base en attente d'un correctif de la distribution ; celles des dépendances de l'hyperviseur et du lecteur multimédia sont acceptées, avec une exposition jugée faible.

### Conformité CIS

Le module SCA de Wazuh évalue chaque machine par rapport au référentiel CIS pour Debian. La plupart des échecs étant communs à toutes les machines, ils sont corrigés dans le gabarit de construction. Le score des VM a nettement progressé, et chaque contrôle non appliqué a une justification écrite ([détail](retours-experience.md#durcissement-cis-des-vm)).

## Tableaux de bord

Les tableaux de bord sont provisionnés par fichiers : ils ne sont pas modifiables depuis l'interface et se reconstruisent avec le reste. Ils sont organisés pour qu'on puisse répondre vite à « tout va bien ? ». La page d'accueil est une rangée de voyants (vert ou rouge, avec des repères en clair plutôt que des chiffres bruts) ; chaque thème a ensuite sa page :

- machines : processeur, mémoire, réseau, températures, erreurs dans les journaux ;
- stockage et disques : occupation et données SMART ;
- sauvegardes et certificats : âge de chaque sauvegarde et jours restants pour chaque certificat, avec des seuils de couleur ;
- énergie : consommation et état de l'onduleur ;
- médias : état de la zone d'ingestion et de la lecture.

---

[← Données et sauvegardes](donnees-et-sauvegardes.md) · [Sommaire](README.md) · [Services médias →](services-medias.md)
