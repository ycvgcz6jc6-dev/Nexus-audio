# Dante Management

## Arborescences auditées

| Élément | Rôle |
| --- | --- |
| `config.yaml`, `Dockerfile`, `run.sh`, `app/` | Add-on RC6 actif. Le Dockerfile copie cette application dans `/app`. |
| `nexus_audio/` | Variante issue de la préparation RC3. Elle a son propre Dockerfile et ses dépendances et ne possède plus de manifeste d'add-on. Ses sources ont divergé, notamment sur le choix des interfaces audio, l'horloge Inferno et les diagnostics. |
| Inferno et Statime | Réception Dante native et horloge utilisée par le moteur audio. Le point d'accès historique `GET /api/dante` décrit les sources Nexus. |
| AES67/SAP et Sendspin | Découverte et réception de flux AES67 puis transmission vers Music Assistant. Ils restent indépendants de l'inventaire Dante. |

La CI de construction cible désormais le Dockerfile racine. Les tests de
régression historiques continuent de couvrir la variante `nexus_audio/`.

## Démarrage sur un banc isolé

1. Installer [NetAudio 0.6.1](https://pypi.org/project/netaudio/0.6.1/)
   sur un hôte de test, par exemple avec `uv tool install netaudio==0.6.1`.
   Démarrer le service sur le même espace réseau que Nexus. Le port HTTP
   local de NetAudio est 4780 par défaut. Conserver la configuration TLS
   par défaut de NetAudio, qui limite son HTTP en clair à la boucle locale.
2. Sur un banc Linux avec des appareils de test, choisir le NIC ou VLAN voulu
   avant le démarrage du daemon. Le CLI permet de mémoriser le choix
   avec `netaudio daemon interfaces eth1` puis de démarrer le service avec
   `netaudio daemon run --port 4780`. Remplacer `eth1` par le nom réel du
   banc. L'option globale `--interface` fige le choix au démarrage.
3. Régler `dante_management_port: 4780` dans les options Supervisor du
   banc, puis ouvrir **Dante Management** depuis Nexus Audio. Pour exécuter
   Nexus hors Supervisor, placer `{"dante_management_port": 4780, "sources": []}`
   dans `options.json` sous `NEXUS_DATA_DIR`.

Le port `0` désactive le module. La phase 1 nécessite un daemon local
distinct. Son installation dans l'add-on HAOS et la disponibilité sur
AMD64 et AArch64 en environnement HAOS restent à valider. Sur HAOS, un
service de test doit partager le réseau hôte pour être joignable via
`127.0.0.1`. Le module utilise l'API publiée de NetAudio, sans dépendance
Python supplémentaire dans Nexus.

## Lecture et choix réseau

- **Inventaire** actualisé toutes les cinq secondes pendant l'affichage.
  Les appareils conservés hors ligne sont identifiés. La fréquence, la
  latence de réception configurée et l'état PTP proviennent du modèle NetAudio
  quand l'appareil les rapporte. La latence configurée n'est pas une mesure
  de délai bout en bout.
- **Matrice** filtrable par émetteur et récepteur, paginée. Les associations
  sont résolues par identité d'inventaire, nom d'appareil et nom TX de
  protocole. Les alias ambigus et les appareils ou canaux absents laissent
  une route visible sous la matrice. Une cellule vide signifie qu'aucune
  route n'est rapportée pour la paire.
- **Diagnostics** consultés à la demande. Les observations retenues d'horloge,
  de récepteurs et de réseau dépendent du modèle et du firmware. Une donnée
  manquante reste inconnue. Cette phase ne propose pas de mesure active des
  niveaux ni de déduction de perte de paquets à partir d'une donnée absente.
- **Interfaces** lues via `GET /settings`. Le seul appel d'écriture est
  `POST /settings/network`, qui enregistre les interfaces de découverte
  dans le daemon. Une liste vide signifie toutes les interfaces IPv4.
  Le choix s'applique à l'instance NetAudio entière. Sur le banc, utiliser
  une instance dédiée pour que ce réglage ne touche pas un autre client.
  Les interfaces des sources audio dans Nexus gardent leur réglage propre.

Le contrat vérifié est celui de [NetAudio 0.6.1, API v1](https://github.com/chris-ritsen/network-audio-controller/blob/af35dfde8e4df1b40474ef9c7079ce52bdc460f4/packages/netaudio-daemon/assets/openapi.json).
`GET /devices` lit le cache du daemon, `GET /diagnostics/{device}` lit
les diagnostics retenus et `GET /settings` expose les interfaces. Le code
amont et la licence Unlicense ont été vérifiés au commit
`af35dfde8e4df1b40474ef9c7079ce52bdc460f4`. Aucun artefact NetAudio n'est
redistribué. NetAudio est un contrôleur non officiel. Voir les
[appareils testés en amont](https://netaudio.app/hardware).

## Validation et phases suivantes

Avant une validation de phase 1, comparer sur le banc l'inventaire, les
canaux, les statuts d'abonnement et l'horloge affichés par Nexus et Dante
Controller. Couvrir un NIC sur un VLAN de test, une interface figée, un
émetteur hors ligne et un appareil sans télémétrie d'horloge. Vérifier les
abonnements et l'état des sources audio avant et après le changement de NIC.
Les tests automatisés emploient un daemon HTTP simulé.

**Phase 2, routage.** Après validation, définir un format de plan avec
identités TX/RX stables, état initial et état demandé. Prévisualiser le
plan, vérifier les capacités et les droits par appareil, refuser les plans
périmés, confirmer explicitement, puis relire l'état après chaque écriture.
Tester les erreurs partielles et le retour arrière sur un réseau de test.

**Phase 3, auto-recovery.** Après validation du routage, commencer par une
politique en simulation. Distinguer une source disparue, un incident PTP
et une panne de route confirmée. N'autoriser une action que pour des
abonnements explicitement approuvés, avec temporisation, limite d'essais
et journal d'audit. Prévoir un arrêt manuel et tester les échecs répétés
avant toute automatisation Home Assistant.
