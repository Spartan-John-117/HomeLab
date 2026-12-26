# Retours d'expérience

Problèmes rencontrés pendant la construction, avec leur cause et leur correction. Ils ont tous été repérés par le banc d'essai, les tests de fin d'étape ou la supervision, avant d'affecter l'usage.

| Domaine | Problème |
| --- | --- |
| Réseau | [Réponses de l'API d'OPNsense tronquées](#réponses-de-lapi-dopnsense-tronquées) |
| Réseau | [Collection Ansible non idempotente](#collection-ansible-non-idempotente) |
| Réseau | [Ports fermés confondus avec un blocage](#ports-fermés-confondus-avec-un-blocage) |
| Réseau | [Alias DNS et CDN à adresses multiples](#alias-dns-et-cdn-à-adresses-multiples) |
| Stockage | [Kerberos dans des conteneurs non privilégiés](#kerberos-dans-des-conteneurs-non-privilégiés) |
| Médias | [Transcodage matériel incomplet](#transcodage-matériel-incomplet) |
| Médias | [Perte de réseau après redémarrage du client VPN](#perte-de-réseau-après-redémarrage-du-client-vpn) |
| Détection | [Alerte critique à l'arrêt de Kodi](#alerte-critique-à-larrêt-de-kodi) |
| Détection | [Règle Wazuh déclenchée par une commande Ansible](#règle-wazuh-déclenchée-par-une-commande-ansible) |
| Durcissement | [Durcissement CIS des VM](#durcissement-cis-des-vm) |
| Durcissement | [Noyau de la distribution et vulnérabilités](#noyau-de-la-distribution-et-vulnérabilités) |
| Systèmes | [Noms de périphériques instables](#noms-de-périphériques-instables) |

---

## Réponses de l'API d'OPNsense tronquées

Au banc d'essai, les modules Ansible qui lisent toute la configuration (règles, alias) échouaient dès qu'elle grossissait, avec du JSON invalide.

En cause, un défaut du noyau FreeBSD dans cette version d'OPNsense : le chiffrement TLS dans le noyau (kTLS) corrompait les réponses de plus de 64 Ko environ en HTTP/1.1. HTTP/2 n'était pas touché, mais la collection et le module `uri` d'Ansible utilisent HTTP/1.1.

kTLS est désactivé par un réglage système en attendant le correctif amont. Le rôle commence aussi par vérifier qu'une réponse n'est pas corrompue, et s'arrête si c'est le cas, plutôt que de laisser un module agir sur une lecture partielle.

## Collection Ansible non idempotente

Un second passage du playbook, qui n'aurait rien dû changer, annonçait des modifications ou créait des doublons. Les causes, trouvées en testant les modules un par un :

- un module DNS cherchait l'entrée existante sur un champ que l'API renvoyait vide au lieu de nul, d'où un doublon à chaque passage. Il compare maintenant le nom, le domaine et le type ;
- le serveur WireGuard et ses pairs déclaraient chacun le lien entre eux et s'annulaient. Seuls les pairs le portent désormais ;
- un VLAN était enregistré dans la configuration mais pas créé dans le système. Le rôle détecte l'écart et déclenche l'application ;
- un sous-réseau DHCP sans plage d'adresses était signalé comme modifié à chaque passage.

La configuration seule ne montrait rien. Ces défauts sont apparus parce qu'un rôle n'est validé que si le second passage donne `changed=0`.

## Ports fermés confondus avec un blocage

Des tests de flux vers des services du pare-feu pas encore installés étaient comptés comme des refus réussis.

FreeBSD ignore sans répondre une connexion vers un port fermé du pare-feu (comportement *blackhole*) au lieu de la rejeter. Vu de la sonde, c'est impossible à distinguer d'un blocage.

Ces services sont maintenant déclarés dans la matrice, et leur test est marqué comme ignoré, avec sa raison, au lieu d'être compté comme réussi. Un refus n'est validé que si la connexion expire ; toute autre erreur fait échouer le test.

## Alias DNS et CDN à adresses multiples

Le serveur média mettait une centaine de secondes à charger chaque affiche, et l'analyse de la bibliothèque restait bloquée. Le journal du pare-feu montrait des connexions refusées vers des adresses inconnues.

Les sorties Internet des serveurs sont limitées par des alias de noms de domaine. Les images viennent d'un CDN dont le DNS renvoie, selon le moment, une adresse parmi plusieurs dizaines, alors que l'alias ne connaît que celles de sa dernière résolution.

Pour ce cas, l'alias porte désormais les plages réseau publiées par le CDN, avec une procédure écrite pour l'étendre si une nouvelle plage apparaît dans le journal. Les couches d'images Docker, servies depuis un autre domaine que le registre, posaient le même problème.

## Kerberos dans des conteneurs non privilégiés

Dans les conteneurs Jellyfin et Kodi, la bibliothèque montée renvoyait « Stale file handle ». Dans la VM d'ingestion, les applications recevaient « Permission denied ».

En `krb5p`, le serveur n'accepte que les utilisateurs qui présentent un ticket Kerberos. Seul root en avait un, celui de la machine ; les comptes de service des applications n'en avaient pas. Dans un conteneur non privilégié s'ajoute le décalage des identifiants : vu de l'hôte, un processus porte l'identifiant 100000 plus son identifiant dans le conteneur.

Pour chaque identifiant déclaré, l'hôte dépose maintenant un ticket obtenu avec la clé de la machine, au nom de cet identifiant, et un minuteur systemd le renouvelle. L'exposition ne change pas : le montage reste en lecture seule, et seul le principal de la machine peut monter l'export. Les identifiants des comptes de service sont fixés avant l'installation des paquets, et une étape n'est plus déclarée terminée sans un test avec le vrai compte de service.

## Transcodage matériel incomplet

Au premier test à distance, sur un film 4K HEVC HDR, l'interface annonçait un transcodage matériel, mais `ffmpeg` consommait 360 % de processeur.

Par défaut, la liste des codecs décodés par le GPU ne contenait que H.264 et VC-1. Seul l'encodage passait par le GPU ; le décodage HEVC et la mise à l'échelle se faisaient sur le processeur.

Le décodage matériel est maintenant activé pour HEVC, AV1, VP9 et les autres codecs courants, ainsi que la conversion HDR vers SDR par le processeur vidéo d'Intel, le tout fixé dans le rôle Ansible. Sur le même film, `ffmpeg` descend à 70 %, surtout pour l'audio, et le conteneur à 15 %.

## Perte de réseau après redémarrage du client VPN

Après un redémarrage du conteneur VPN de la zone d'ingestion, les applications qui partagent son espace réseau perdaient toute connectivité et ne la retrouvaient pas seules. La coupure automatique, elle, avait fonctionné : rien n'était sorti.

Ces applications restent attachées à l'espace réseau de l'ancien conteneur, détruit entre-temps. Ni la politique de redémarrage de Docker ni un nouveau `docker compose up` ne les relancent, puisque leur configuration n'a pas changé.

Un service systemd écoute maintenant les événements Docker. À chaque démarrage du client VPN, il attend que le tunnel soit monté, puis redémarre les applications. Vérifié en forçant un redémarrage du conteneur.

## Alerte critique à l'arrêt de Kodi

Régulièrement, un arrêt normal de Kodi déclenchait une alerte Wazuh de niveau élevé : « processus terminé anormalement ».

À l'arrêt, une extension de Kodi ne fermait pas sa connexion WebSocket dans le délai prévu. Kodi l'interrompait, et l'interpréteur Python plantait pendant le nettoyage. L'audit du noyau de l'hôte, qui ne distingue pas les conteneurs, remontait ce plantage. Changer de sortie audio n'a rien résolu, et ce réglage a été retiré.

Une règle Wazuh locale abaisse le niveau pour ce seul exécutable ; le plantage de tout autre processus reste en niveau élevé. La règle a été vérifiée avec `wazuh-logtest` dans les deux cas.

## Règle Wazuh déclenchée par une commande Ansible

Une règle critique, censée détecter l'utilisation d'un accès de secours, s'est déclenchée alors que personne ne l'avait utilisé.

Des lignes d'exemple collées dans une commande Ansible avaient été enregistrées dans le journal système, et la règle les a prises pour un vrai événement. Les règles sont maintenant limitées par l'origine des journaux : seuls ceux de la machine surveillée comptent.

## Durcissement CIS des VM

Le module SCA de Wazuh donnait aux VM un score faible par rapport au référentiel CIS pour Debian. La plupart des contrôles en échec étaient communs à toutes les machines : c'étaient des défauts du gabarit de construction.

Les corrections ont été appliquées au rôle de base, testées sur la machine la moins critique, puis généralisées après avoir vérifié que tout restait pilotable et relancé l'analyse. Le score des VM a nettement progressé, celui des conteneurs aussi. Les écarts restants ont une raison écrite ; par exemple, un conteneur non privilégié ne peut pas gérer l'audit du noyau, l'heure ni le chargeur de démarrage.

## Noyau de la distribution et vulnérabilités

Le détecteur de vulnérabilités de Wazuh signalait plusieurs centaines de failles par VM, toutes à jour pourtant. Près de neuf sur dix venaient d'un seul paquet : le noyau de la distribution stable, dont les correctifs ne sont publiés que dans les versions de développement.

Les VM utilisent maintenant le noyau des rétroportages, choisi pour ce seul paquet. Le rôle de base l'installe, autorise sa mise à jour automatique, ne garde que le noyau en cours et le précédent, et signale le redémarrage nécessaire. Essayé d'abord sur une seule machine (services, authentification, audit et supervision vérifiés), puis généralisé. Après redémarrage, le nombre de failles distinctes par VM est passé de près de 400 à une cinquantaine. Le gain est réel, mais il oblige à suivre un noyau plus récent que celui de la distribution stable.

## Noms de périphériques instables

La désactivation du Wi-Fi et du Bluetooth dans le BIOS a changé le nom de la carte Ethernet du poste d'administration. Les profils réseau désignent désormais la carte par son adresse MAC.

Dans une VM avec un disque de données brut, ce disque apparaissait avant le disque système. Le chargeur de démarrage et les montages utilisent désormais des identifiants stables, jamais `/dev/sdX`. Tout ce qui dépend du matériel est regroupé dans un fichier de variables par machine physique.

---

[← Registre des décisions](decisions.md) · [Sommaire](README.md)
