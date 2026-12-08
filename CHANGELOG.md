# Journal des versions

## 1.0.0-rc8 — 8 décembre 2026

- Intègre NetAudio 0.6.1 à l'add-on Nexus sur ARM64 et AMD64.
- Activez le service avec `dante_management_embedded: true` dans les options, puis redémarrez Nexus. Le daemon écoute en boucle locale et les sources audio démarrent indépendamment.
- La matrice des abonnements reste en lecture seule. Les options de la version précédente pour un daemon externe restent disponibles.

## 1.0.0-rc7 — 8 décembre 2026

- Ajout de Dante Management avec inventaire, matrice TX/RX en lecture seule et diagnostics selon les données disponibles.
- Le module est désactivé par défaut. Son activation nécessite un daemon NetAudio 0.6.1 sur le même réseau hôte. Les étapes de validation et les limites sont décrites dans [Dante Management](DANTE_MANAGEMENT.md).

## 1.0.0-rc6 — 1er décembre 2026 — ✅ FONCTIONNEL

Testée en production sur le Mac mini de la MCT : toutes les sources démarrent.

- **Dante RX** (Dante_ha_in_1, Dante_ha_in_2, grande salle, petite salle) : prêtes ; Dante_ha_in_1 reçoit l'audio (unicast).
- **AirPlay** (« Mct Airplay ») : prêt.
- **Spotify Connect** (« MCT-spotify ») : prêt.
- **AES67** : en attente de choix d'un flux SAP/SDP (comportement normal).

### Nouveautés
- **Pause quand Music Assistant n'écoute pas** : la source reste abonnée dans Dante Controller,
  mais Nexus ne fait plus que vider le tampon en gros blocs et mesurer le niveau une fois par seconde.
  Le flux reprend tout seul dès que quelqu'un écoute ou enregistre. La qualité audio en lecture ne change pas.

### Corrections
- **Abonnements Dante conservés** : l'état d'Inferno reste dans `/data/inferno-state`, comme en rc5,
  donc rien à refaire dans Dante Controller après une mise à jour.
- **Horloge PTP** : Inferno crée maintenant son socket d'horloge dans `/share` (`TMPDIR`), comme spin2dante.
  Avant, Statime ne pouvait pas le joindre (« can't subscribe, clock not ready ») et aucun son Dante n'arrivait.
- **AirPlay** : D-Bus et Avahi démarrent avec le conteneur (sinon « avahi client: Daemon not running »).
- **Spotify** : `--autoplay on|off`, librespot exige une valeur.
- **Construction** : image de base explicite, versions d'Inferno et de librespot figées, `aiosendspin==9.1.0`,
  `audioop-lts` pour Python ≥ 3.13.
- Suppression du doublon `nexus_audio/config.yaml` (même slug que l'app principale).
