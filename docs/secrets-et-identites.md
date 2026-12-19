# Secrets, identités et PKI

Le dépôt ne contient aucun secret, même chiffré, seulement des références vers un coffre OpenBao qui les fournit à Ansible au déploiement. Le même coffre sert d'autorité de certification intermédiaire. L'administration passe par des clés matérielles FIDO2, et chaque identité se révoque sans toucher aux autres.

<p align="center"><img src="../assets/confiance.svg" alt="Chaîne de certification, partage de Shamir de la clé du coffre en trois lieux, règle de reprise et accès matériels" width="100%"></p>

## Coffre de secrets

- Ansible lit les secrets dans le coffre au moment du déploiement, avec un plugin de lecture ; le dépôt ne contient que leur chemin. Ansible s'authentifie auprès du coffre avec un rôle applicatif (AppRole) aux droits limités.
- Chaque compte et chaque service a son propre mot de passe, généré, stocké dans le coffre et jamais affiché. Deux petits outils permettent de lire un mot de passe dans le terminal ou de le changer.
- Avant que le coffre existe, les secrets étaient chiffrés avec `ansible-vault`. Ils ont été migrés dans le coffre à sa mise en service, et ceux du VPN changés à cette occasion. L'historique Git ne contient donc que des secrets chiffrés et périmés, dont la clé a été détruite.
- La clé de descellement est partagée en trois parts avec l'algorithme de Shamir, et deux parts suffisent. Elles sont conservées dans trois lieux différents ([décisions de reprise](resilience.md#décisions-de-reprise)).
- Aucun jeton racine n'est conservé. Il est révoqué après l'amorçage et peut être régénéré avec deux parts, ce qui laisse une trace et déclenche une alerte.
- L'interface web du coffre est désactivée, et Wazuh analyse son journal d'audit.

## Autorité de certification interne

Toutes les interfaces web internes sont en TLS, avec des certificats émis par une autorité interne à deux niveaux.

- L'autorité racine a été générée hors ligne, sur un poste déconnecté pour l'occasion, avec une longue durée de validité. L'intermédiaire est dans OpenBao et signe les certificats ; coffre et PKI sont donc dans le même outil, un seul composant à durcir, sauvegarder et surveiller ([D07](decisions.md#d07--openbao-coffre-et-pki)).
- La racine est exportable et conservée dans le trousseau d'urgence. Une clé non exportable ne peut pas être sauvegardée, et sa perte obligerait à installer une nouvelle racine sur tous les appareils.
- Les certificats sont émis depuis le réseau d'administration : la machine génère sa clé et sa demande de signature, et Ansible la fait signer. Aucune autre zone ne peut joindre le coffre. Le pare-feu reçoit son certificat de la même façon.
- Les certificats de service sont renouvelés à mi-vie, avec une durée de validité assez longue pour tenir une absence. Après un redémarrage, le coffre reste scellé tant que deux parts n'ont pas été réunies ; des certificats de quelques jours risqueraient d'expirer pendant une absence. La supervision suit le nombre de jours restants pour chaque certificat.
- Jellyfin et Seerr utilisent des certificats Let's Encrypt (challenge DNS), parce qu'on ne peut pas installer l'autorité interne sur des téléviseurs ou chez des utilisateurs extérieurs.

## Comptes et identités

- Les personnes ont des comptes nominatifs, les machines des comptes de service dédiés. Les noms de compte n'indiquent ni le rôle ni le niveau de privilège.
- Sur le poste d'administration, le compte d'administration est séparé du compte d'usage courant, qui n'a aucun droit d'administration.
- Chaque machine a son propre principal Kerberos ([NFS et Kerberos](donnees-et-sauvegardes.md#nfsv4-avec-kerberos)).
- Chaque tunnel VPN, dépôt de sauvegarde ou jeton d'API se révoque individuellement.
- Les comptes techniques n'ont que les droits nécessaires à leur tâche. Par exemple, le compte de sauvegarde peut créer des sauvegardes, mais pas les purger ni les supprimer.
- Les personnes extérieures n'ont qu'un accès en lecture aux médias, par un tunnel VPN dédié.

## Authentification matérielle

| Usage | Mécanisme |
| --- | --- |
| SSH d'administration | Clés résidentes `ed25519-sk` sur clé FIDO2, avec PIN et toucher. La clé privée reste sur la clé physique : perdre le poste ne fait pas perdre l'accès, et un nouveau poste se rattache en une commande |
| `sudo` et ouverture de session | `pam_u2f` avec vérification du PIN |
| Interfaces de l'hyperviseur et des sauvegardes | Double authentification pour chaque compte, WebAuthn avec clé physique |
| Pare-feu | Double authentification (TOTP) |
| Dépôt Git privé | Écriture réservée aux clés matérielles d'administration |

Les deux clés FIDO2 sont identiques et enrôlées partout. Elles sont conservées dans deux lieux différents pour ne pas être perdues ensemble.

---

[← Sécurité réseau](securite-reseau.md) · [Sommaire](README.md) · [Données et sauvegardes →](donnees-et-sauvegardes.md)
