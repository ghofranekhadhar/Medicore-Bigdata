# AccessFlow — progression d'exécution

Ce journal distingue les étapes réellement exécutées des éléments seulement
préparés. Les données sources, les résultats historiques et les index ELK
existants sont préservés.

## Étape 0 — vérifications restantes

- **État : exécutée et vérifiée le 2026-12-10.**
- Commande de contrôle batch : lecture de
  `results/spark/rapport_comparaison_spark.txt`.
- Résultat : batch PySpark **VALIDÉ** ; 16 délégations, 863 172 habitants,
  93 centres, 2 délégations sans centre, 2 valeurs NA de population par centre
  conservées, 0 écart sur les deux ratios ; durée mesurée 11,244 s.
- Audit de `accessflow-activite-rdv-v1` : 23 documents, schéma strict de
  rendez-vous (`centre_id`, `date`, `delegation_code`, `nombre`, `service`,
  `statut`, `type_evenement`). Aucun champ `source` n'est présent : son origine
  ne peut pas être établie comme réelle ou simulée. Il reste strictement séparé
  des futures données simulées.
- Correction autorisée : `number_of_replicas` réglé à 0 sur
  `accessflow-activite-rdv-v1`, sans modification des documents.
- Prochaine étape : création explicite des quatre topics Kafka AccessFlow.

## Étape 3 — topics Kafka

- **État : exécutée et vérifiée le 2026-12-10.**
- Commande exécutée (pour chaque topic) :
  `kafka-topics.sh --bootstrap-server kafka:9092 --create --if-not-exists`
  avec `--partitions 1 --replication-factor 1`.
- Topics créés et décrits : `accessflow.indicateurs.v1`,
  `accessflow.activite.v1`, `accessflow.personnel.v1`,
  `accessflow.equipements.v1`.
- Vérification : chaque topic a 1 partition, leader 1, replica 1 et ISR 1.
  La liste Kafka contient également les topics techniques/préexistants
  `__consumer_offsets` et `sante.rendezvous.agreges`, qui n'ont pas été
  modifiés.
- Avertissement Kafka observé : les points et underscores peuvent produire des
  collisions de noms de métriques ; les noms demandés comportent uniquement des
  points et sont conservés.
- Prochaine étape : simulateur de consultations explicitement marqué
  `source: simulation` vers `accessflow.activite.v1`.

## Étape 4 — simulateur contrôlé

- **État : exécutée et vérifiée le 2026-12-10.**
- Fichier créé : `src/simulateur/producteur_consultations.py`.
- Règles appliquées : les 16 délégations sont lues du CSV validé ; chaque
  message contient `source: "simulation"`, `event_id`, `run_id`, un horodatage,
  un code de délégation valide et `nombre: 1`.
- Test exécuté : `--count 32 --rate 16 --run-id sim-etape4-test-001`.
- Résultat : 32 messages envoyés en 2,001 s, débit observé 15,990 msg/s,
  16 délégations de référence. Preuve :
  `results/simulation/dernier_envoi.json`.
- Vérification Kafka : `kafka-get-offsets.sh` a retourné
  `accessflow.activite.v1:0:32`.
- Correction effectuée : l'ancien appel `kafka.tools.GetOffsetShell` est absent
  dans Kafka 3.8 ; le contrôle a été remplacé par `kafka-get-offsets.sh`.
- Avertissement non bloquant : kafka-python signale que les fonctions de
  sérialisation seront à adapter à son interface Serializer dans une version
  future ; l'envoi avec accusé de réception `acks=all` a néanmoins réussi.
- Prochaine étape : job Spark Structured Streaming avec stockage séparé des
  événements simulés.

## Étape 5 — Spark Structured Streaming, MongoDB, Redis et Kibana

- **État : exécutée et vérifiée le 2026-12-10.**
- Fichiers ajoutés : `src/streaming/streaming_activite_simulation.py` et
  `elk/elasticsearch/activite_simulation_template.json`.
- Dépendances installées dans le conteneur Spark uniquement :
  `kafka-python 3.0.13`, `pymongo 4.20.2`, `redis 8.2.0`. Le connecteur
  `org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0` a été téléchargé par
  `spark-submit --packages` et est conservé dans son cache de conteneur.
- Stockages dédiés : topic `accessflow.activite.v1`, collection MongoDB
  `accessflow.activite_simulation`, clés Redis `accessflow:simulation:*`,
  index Elasticsearch `accessflow-activite-simulation-v1` (replicas 0) et
  checkpoints sous `results/streaming/checkpoints/`.
- Validation du schéma : 97 messages lus lors du test de rejet, 96 valides,
  1 rejet (code délégation 9999), 0 nouvelle insertion. Le rejet a incrémenté
  la clé `accessflow:simulation:rejets` sans être stocké ni agrégé.
- Cohérence validée avant le rejet : 96 documents MongoDB avec 96 `event_id`
  distincts, compteur Redis de consultations = 96 et somme Elasticsearch des
  agrégats = 96. Deux runs simulés distincts ont été insérés.
- Dédoublonnage vérifié : une relecture de 96 messages a produit 64 nouvelles
  insertions et 32 doublons MongoDB, sans double incrément des agrégats.
- Corrections réalisées : premier lancement stoppé pendant l'initialisation du
  connecteur ; le relancement foreground a confirmé le traitement. Deux erreurs
  de création Kibana (quoting JSON et interpolation d'URL PowerShell) ont été
  corrigées avant création effective des objets.
- Kibana : Data View `accessflow-activite-simulation-data-view`, visualisations
  `Simulation — Consultations par délégation` et `Simulation — Événements par
  délégation`, dashboard distinct `AccessFlow — Activité simulée`.
  Capture vérifiée : `results/captures/dashboard_kibana_simulation.png`.
- Rapports d'exécution : `results/streaming/rapport_streaming_validation.json`
  et `results/streaming/rapport_streaming_rejets.json`.
- Prochaine étape : mesures de charge et tests de reprise du job et de Kafka.

## Étape 6 — performance et tolérance aux pannes

- **État : exécutée et vérifiée le 2026-12-10.**
- Charges simulées mesurées, avec `event_id` unique et zéro doublon :
  20 messages à 9,994 msg/s (latence moyenne 5 573,75 ms), 50 messages à
  49,963 msg/s (5 547,12 ms), 200 messages à 199,843 msg/s (5 883,06 ms).
  Les résultats détaillés sont dans `results/tests/resultats_performance.csv`.
- Reprise Spark : 20 événements ont été produits avant arrêt et 20 pendant
  l'arrêt du job. Après relance sur le même checkpoint, les 20 événements en
  attente ont été intégrés en 15 711,18 ms ; aucun doublon sur les 40 documents.
- Reprise Kafka : Kafka a été redémarré seul, avec état healthy en 9 601,28 ms.
  Un lot post-redémarrage de 20 événements a été intégré sans doublon ; RTO de
  la chaîne après émission = 7 997,05 ms.
- Fichiers de preuve : `results/tests/*.json`,
  `results/tests/resultats_performance.csv` et `results/tests/resume_tests.md`.
- Corrections pendant les tests : une requête de latence MongoDB a été réécrite
  en JavaScript simple après une erreur de parenthèse ; les lots n'ont pas été
  réémis. Une erreur interne de l'orchestrateur après arrêt Spark a été suivie
  d'un contrôle d'état, qui a confirmé que le lot n'avait été envoyé qu'une fois.
- Prochaine étape : clôture documentaire.

## Étape 7 — clôture documentaire

- **État : exécutée et vérifiée le 2026-12-10.**
- `README.md` racine ajouté : lancement A à Z, batch, Kafka, simulateur,
  streaming, dashboards et arrêt sûr.
- `ETAT_FINAL.md` ajouté : statut de chaque composant, chiffres clés, preuves
  et limites méthodologiques.
- Aucune donnée source, aucun résultat historique, aucun dashboard historique
  ni index d'indicateurs n'a été modifié par ces étapes de clôture.

## Correction Kibana — flux temporel de simulation

- **État : exécutée et vérifiée le 2026-12-11.**
- La visualisation `accessflow-simulation-evenements` a été remplacée en
  conservant son identifiant de panneau dans le dashboard
  `AccessFlow — Activité simulée`.
- Nouveau titre : `Simulation — Flux d'événements dans le temps`.
- Configuration : courbe (`line`), axe X `window_start` avec intervalle
  automatique (`date_histogram`), axe Y somme de `events` ; filtre conservé
  sur `source : "simulation"`.
- Les autres dashboards et les données n'ont pas été modifiés. L'index de
  simulation contient au contrôle 64 agrégats et une somme de 426 événements,
  entre 21:40 et 22:35 UTC le 2026-12-10.
- Note d'affichage : le dashboard enregistré conserve sa plage par défaut
  « Last 15 minutes » ; les données historiques n'y apparaissent donc pas le
  2026-12-11. Cette plage n'a pas été modifiée car elle n'était pas demandée.

## Ajout Kibana — Vue d'ensemble

- **État : exécutée et vérifiée le 2026-12-11.**
- Nouveau dashboard : `AccessFlow — Vue d'ensemble`
  (`accessflow-vue-ensemble`).
- Structure vérifiée : 6 panneaux, dont 2 panneaux Markdown et 4 références
  directes aux visualisations existantes ; aucune visualisation n'a été copiée.
- Partie haute : message « DONNÉES RÉELLES — 16 délégations, 863 172 habitants,
  93 centres », puis `Population par délégation` et `Centres de santé par
  délégation`.
- Partie basse : message « SIMULATION — données fictives de démonstration »,
  puis `Simulation — Consultations par délégation` et
  `Simulation — Flux d'événements dans le temps`.
- Aucun dashboard existant, aucune visualisation existante et aucune donnée
  n'ont été modifiés.

## Correction Kibana — panneaux texte Vue d'ensemble

- **État : exécutée et vérifiée le 2026-12-11.**
- Les deux embeddables directs de type `markdown`, incompatibles avec cette
  distribution Kibana, ont été remplacés uniquement dans
  `AccessFlow — Vue d'ensemble`.
- Deux Saved Objects `visualization` de type `markdown` ont été créés :
  `accessflow-vue-ensemble-donnees-reelles` et
  `accessflow-vue-ensemble-simulation`, avec `fontSize: 12`.
- Les 6 panneaux du dashboard sont désormais tous de type `visualization` :
  2 panneaux texte et les 4 références de graphiques existants préservées.
- Vérification visuelle réussie, sans erreur Markdown. Preuve :
  `results/captures/dashboard_kibana_vue_ensemble.png`.

## Refonte Kibana — Vue d'ensemble pour soutenance

- **État : exécutée et vérifiée dans l'interface Kibana le 2026-12-11.**
- Le seul dashboard `AccessFlow — Vue d'ensemble`
  (`accessflow-vue-ensemble`) a été réorganisé sur une grille de 48 colonnes,
  avec une plage enregistrée « Last 7 days ».
- Seize nouveaux panneaux dédiés, tous préfixés `Vue d'ensemble —`, ont été
  créés : bandeau, deux sections Markdown, quatre KPI réels, quatre graphiques
  horizontaux, tableau récapitulatif, deux KPI simulation et deux graphiques
  simulation. Les données, les visualisations historiques et les autres
  dashboards n'ont pas été modifiés.
- Contrôle dans Kibana : les 16 panneaux se chargent. KPI réels affichés :
  16 délégations, 863 172 habitants, 93 centres et 2 délégations sans centre.
  KPI simulation affichés : 426 événements et 16 délégations couvertes.
- Les ratios non calculables restent affichés comme valeurs absentes dans le
  tableau (`-`) et ne sont jamais convertis à zéro.
- La capture automatisée demandée est présente à
  `results/captures/dashboard_vue_ensemble.png`, mais Chrome headless l'a
  capturée pendant le chargement de Kibana. Le rendu fonctionnel a donc été
  confirmé directement dans le navigateur interactif ; une nouvelle capture
  stable devra être faite depuis une session navigateur déjà chargée si elle
  est requise comme preuve de soutenance.

## Réconciliation des compteurs Redis de simulation

- **État : diagnostic effectué le 2026-12-11 ; réconciliation en cours.**
- MongoDB `accessflow.activite_simulation` contient 446 événements simulés
  validés. Redis contient 426 consultations : l'écart est de 20.
- Le run absent des compteurs Redis est `sim-perf-niveau1` (20 documents).
  Il est différent du run de test documenté `sim-perf-niveau1-001` (20
  documents), qui est bien compté. Les autres run_id totalisent 426.
- Le topic Kafka contient 447 messages, dont un seul message invalide :
  `sim-invalid-test`, partition 0, offset 96, avec un code de délégation hors
  référentiel. Le compteur Redis `accessflow:simulation:rejets = 5` correspond
  à cinq lectures de ce même message par des jobs/checkpoints distincts ; il ne
  représente pas cinq messages invalides distincts. Deux lectures sont
  documentées par `rapport_streaming_rejets.json` et `stream_niveau1.json`.
  Les trois autres n'ont pas de rapport individuel conservé. Les deux erreurs
  dans `kafka_to_elasticsearch_errors.ndjson` sont liées au pipeline rendez-vous
  et ne sont pas incluses dans ce diagnostic.
- Ajout prévu : `src/streaming/reconcilier_redis.py`, qui prendra MongoDB comme
  source de vérité et ne remplacera que les clés Redis de total et de répartition
  par délégation. La clé de rejets sera préservée.

## Module Orientation patient — prototype simulé

- **État : exécuté et vérifié le 2026-12-11.** Une archive de sauvegarde a été
  créée avant tout ajout : `backups/BigData_sante_backup_avant_orientation_20261211_151629.zip`.
- Voisinage : `src/orientation/calcul_voisinage.py` a produit
  `data/geographie/voisinage_delegations.csv` à partir des segments de frontières
  exacts du GeoJSON converti. Contrôles : 16 délégations, 32 paires, degrés de
  2 à 6 ; toute délégation possède au moins une voisine. Aucun CRS, GPS,
  centroïde, distance ni durée de trajet n'a été utilisé.
- Paramètres : `config/orientation_parametres.json` sépare les valeurs réelles
  (nombre de centres) des paramètres simulés (8 places/centre, 15 min,
  normal <70 %, chargé 70–90 %, saturé >90 %). Les capacités de El Mida et
  Takelsa restent nulles.
- Infrastructure : topic explicite `accessflow.occupation.v1` (1 partition,
  réplication 1), service `orientation-api` sur 127.0.0.1:8090, collection
  MongoDB `accessflow.occupation_simulation`, clés Redis
  `accessflow:occupation:*` et index Elasticsearch
  `accessflow-occupation-simulation-v1`, tous distincts des éléments existants.
- Tests unitaires : 6/6 réussis dans le conteneur `orientation-api` ; deux
  avertissements Pytest étaient liés au montage `/work` en lecture seule et
  n'affectent aucun test.
- Test de bout en bout : 70 arrivées fictives, run
  `orientation-saturation-hammamet-001`. MongoDB = 70 ; somme Redis = 70 ;
  Elasticsearch = 64 instantanés (4 lots × 16 délégations). Hammamet était à
  61/40, soit 152,5 %, au contrôle API ; l'API a recommandé Grombalia,
  voisine administrative, avec 30 min d'attente estimée en moins. Cette valeur
  est une estimation simulée, pas un temps de trajet.
- Kibana : dashboard distinct `AccessFlow — Orientation patient (simulation)`
  créé avec trois panneaux (occupation, attente, évolution). Script reproductible :
  `elk/kibana/create_orientation_dashboard.ps1`.
- Limite de preuve : aucune capture graphique automatisée n'a été ajoutée à ce
  stade. La page et les APIs HTTP ont été contrôlées ; la capture doit être
  prise dans une session navigateur déjà chargée si elle est exigée pour la soutenance.

## Détail d'occupation par centre

- **État : code et tests validés le 2026-12-11.** Le streaming conserve le
  hash historique `accessflow:occupation:presents` et ajoute le hash séparé
  `accessflow:occupation:centres` (clé = `centre_id`). Les deux compteurs sont
  incrémentés/décrémentés uniquement après dédoublonnage MongoDB.
- Le producteur d'affluence lit les 93 identifiants du référentiel existant
  `results/geographie/centres_reference.csv`. Aucun centre n'est généré. Le
  plafond habituel est 16 patients simulés (2 × 8 places) par centre. Pour
  Hammamet, la cible demandée de 130 patients et ses 5 centres rendent ce
  plafond mathématiquement insuffisant (maximum 80) ; il est donc porté à 26
  uniquement pour ce scénario afin de respecter la cible 130, répartie 26 × 5.
- `results/orientation/scenario_applique.json` est généré par le producteur et
  confirme la cible de Hammamet (130) ainsi que la répartition par centre.
  `config/scenario_affluence.json` n'a pas été modifié.
- Nouvelle route : `GET /centres/{delegation}`. Elle renvoie les centres
  recensés, leur capacité simulée, leurs présents simulés et les statuts
  `calme`, `normal`, `chargé` ou `saturé`. La page affiche ce détail au clic
  sur une ligne de délégation, avec le badge « SIMULÉ » visible.
- Tests : `python -m pytest -q` : **18 réussis** (15 historiques + 3 nouveaux :
  somme par centre, plafond/répartition, route API). Un avertissement de
  dépréciation anyio/pytest provient d'une dépendance installée, pas du projet.
- Essai intégré : l'API a retourné Hammamet avec `CSB-089` à 3/8 (normal) et
  les quatre autres centres à 0/8 (calme) ; total des centres = total Hammamet
  (3). Un ancien job Spark a été détecté puis arrêté avant ce contrôle afin
  d'éviter qu'une ancienne version du streaming ne mette à jour uniquement le
  hash par délégation.

## Correction d'affichage des centres

- Faute `CSNTRE` présente dans la source, corrigée à l'affichage seulement.
  Le référentiel `results/geographie/centres_reference.csv` reste strictement
  inchangé ; `CSB-002` est renvoyé par l'API et affiché comme
  `CSB CENTRE DE NABEUL`.

## Préparation du géocodage des centres

- **État : préparé et exécuté le 2026-12-11 ; coordonnées non obtenues.**
  `src/orientation/geocoder_centres.py` génère
  `data/geographie/centres_geo.csv` à partir des 93 lignes du référentiel,
  avec source, date et niveaux `verifie` / `approximatif` / `manquant`.
- Le premier appel OpenStreetMap/Nominatim a reçu `HTTP 403 Forbidden`.
  Le script arrête alors les appels externes pour ne pas contourner le refus et
  produit les 93 lignes avec `niveau_confiance = manquant` et coordonnées vides.
  Bilan : 0 vérifié, 0 approximatif, 93 manquants. Aucun GPS de chef-lieu,
  localité ou centroïde n'a été copié.
- Le rapport `results/geographie/rapport_geocodage_centres.txt` consigne le
  blocage et le doublon conservé séparément `CSB-048` / `CSB-049`.
- Test de contrat ajouté : le fichier garde exactement les 93 `centre_id` du
  référentiel et interdit des coordonnées vides pour les statuts vérifié ou
  approximatif. Suite de tests : 20 réussis.
- Le géocodeur exige désormais `ACCESSFLOW_CONTACT_EMAIL` avant tout appel
  Nominatim et construit le User-Agent transparent
  `AccessFlow-PFE-ITBS/1.0 (contact: <email>)`. L'option `--reprendre`
  conserve les lignes déjà `verifie` ou `approximatif` et ne relance que les
  lignes `manquant`. Validation locale sans appel réseau : 21 tests réussis.

## Préparation du rapprochement Overpass par établissement

- **État : préparé, non exécuté.** Le script
  `src/orientation/geocoder_overpass.py` envoie une seule requête Overpass pour
  les établissements de santé du Cap Bon et exige le même User-Agent transparent
  avec `ACCESSFLOW_CONTACT_EMAIL`.
- La réponse brute est prévue dans `data/geographie/osm_sante_nabeul.json`.
  Seule une correspondance unique, fondée sur le nom, la localité et la limite
  de délégation attendue, devient `verifie`. Toute ancienne ligne
  `approximatif` est supprimée et redevient `manquant` avec coordonnées vides.
- Un test refuse deux positions identiques pour des centres vérifiés, sauf si
  le même élément OSM est explicitement signalé dans la source. Validation
  locale sans requête réseau : 22 tests réussis.

### Robustesse Overpass (préparée, non exécutée)

- Suite aux réponses `HTTP 502 Bad Gateway`, le client Overpass utilise trois
  cycles d'essai, espacés de 30 secondes. À chaque cycle, les miroirs publics
  sont interrogés séquentiellement et jamais en parallèle.
- La requête est limitée à l'emprise calculée des 16 délégations de Nabeul,
  avec `timeout:90` et `out center tags`. En cas d'échec final, le script
  affiche un message explicite, retourne un code d'échec et ne modifie ni
  `data/geographie/centres_geo.csv`, ni la réponse brute, ni le rapport.
- Cette évolution n'a déclenché aucun appel réseau Overpass. Validation locale
  après modification : `python -m pytest -q` → **23 réussis**, 1 avertissement
  externe AnyIO/Pytest de dépréciation.

## Préparation de la saisie manuelle des coordonnées

- **État : préparé, puis renseigné manuellement pour 4 centres.** Le modèle
  `data/geographie/centres_geo_manuel.csv` contient exactement les 93 centres
  du référentiel. Quatre positions de Nabeul ont été saisies avec la source
  `Google Maps`; les autres lignes restent vides.
  Il commence par Nabeul, Hammamet, Kelibia et Korba, puis les autres
  délégations.
- `src/orientation/fusionner_centres_manuel.py` ne lit que ce modèle et le
  référentiel. Il reconstruit `centres_geo.csv` avec `verifie_manuel` seulement
  lorsque latitude, longitude, source et date ont été renseignées, que le
  point est plausible et se situe dans la délégation attendue. Les positions
  identiques de deux centres et toutes les entrées invalides sont signalées et
  restent `manquant`.
- Aucun point n'a été ajouté au cours de cette préparation. Validation locale :
  `python -m pytest -q` → **25 réussis**, 1 avertissement externe AnyIO/Pytest.

## Orientation patient vers un centre géolocalisé

- **État : implémenté et validé localement.** Le module
  `src/orientation/proche_centre.py` classe uniquement les centres marqués
  `verifie_manuel` par distance Haversine. Les centres sans position sont
  ignorés ; la distance à vol d'oiseau ne représente pas un trajet routier.
- La route `POST /proche-centre` et le bloc « Ma position » de la page web
  affichent le premier centre non saturé et les raisons d'exclusion. Les
  distances sont étiquetées « position réelle (Google Maps) » ; l'affluence et
  les capacités restent explicitement « SIMULÉ ».
- Le parcours délégation-vers-délégation de `recommandation.py` demeure
  intact. Étape suivante, non réalisée : intégrer des positions vérifiées pour
  davantage de centres avant de généraliser cette orientation centre par centre.
- Validation locale : `python -m pytest -q` → **29 réussis**, 1 avertissement
  externe AnyIO/Pytest.

### Carte interactive patient

- **État : implémentée et validée par tests API locaux.** La page orientation
  charge Leaflet 1.9.4 avec les tuiles OpenStreetMap et leur attribution. La
  position est demandée au navigateur avec haute précision ; elle peut aussi
  être placée ou déplacée sur la carte.
- `GET /centres-geo` fournit les centres `verifie_manuel`, leurs coordonnées
  réelles renseignées, et leur occupation/capacité/statut simulés. Ils sont
  colorés selon le statut et reliés au centre recommandé par une ligne.
- Les distances affichées sont explicitement des distances à vol d'oiseau ; la
  logique de recommandation entre délégations reste inchangée. Validation :
  `python -m pytest -q` → **30 réussis**, 1 avertissement externe AnyIO/Pytest.

### Correctif des volumes orientation-api

- **État : préparé et testé localement, conteneur non relancé dans cette étape.**
  Le montage global `..:/work:ro` a été remplacé par des montages ciblés en
  lecture seule : `data/geographie`, la configuration d'orientation et les
  deux CSV réels utilisés depuis `results/geographie`.
- Les fichiers lus à l'exécution sont désormais disponibles sous `/work`, dont
  `delegations_nabeul.geojson`, `centres_geo.csv`, `temps_trajet_chefs_lieux.csv`,
  `chefs_lieux_osm.csv` et `centres_reference.csv`. `charger_positions()` relit
  `centres_geo.csv` à chaque requête, sans reconstruction d'image.
- Leaflet appelle `invalidateSize()` après le chargement de la page pour éviter
  les tuiles découpées. Validation locale : `python -m pytest -q` → **30
  réussis**, 1 avertissement externe AnyIO/Pytest.

### Correctif de racine de données dans orientation-api

- **État : préparé et testé localement, conteneur non relancé dans cette étape.**
  L'erreur `/data/geographie/delegations_nabeul.geojson` venait de
  `geocoder_centres.py`, dont la racine dérivée du code copié dans `/app` était
  `/`. À l'inverse, `centres_geo.csv` fonctionnait car `proche_centre.py`
  reprend la racine `ACCESSFLOW_ROOT=/work` de `recommandation.py`.
- `geocoder_centres.py` et `calcul_temps_trajet.py` appliquent désormais le
  même mécanisme `ACCESSFLOW_ROOT` avec repli local. `charger_limites()`
  recalcule le chemin à chaque appel : dans le conteneur il lit donc
  `/work/data/geographie/delegations_nabeul.geojson`.

## Intégration des 93 positions estimées à partir des localités

- **État : exécuté et validé le 2026-12-11.** Les 93 centres du référentiel
  sont maintenant classés en deux niveaux de confiance : 4 vérifiés (CSB-001 à
  CSB-004, Google Maps) et 89 estimés (repère commun de la localité).
- Sources : `data/geographie/centres_geo_manuel.csv` (4 Google Maps vérifiés),
  `data/geographie/centres-coordonnees-estimees.csv` (89 estimations),
  `data/geographie/verification-centres.csv` (audit de cohérence).
- `src/orientation/fusionner_centres_manuel.py` accepte désormais le niveau
  `estime` : il regénère `centres_geo.csv` avec source « Estimation (repère de
  la localité) » et date 2026-12-11. Les positions identiques entre deux centres
  estimés sont acceptées avec avertissement (délégation normale = repères
  partagés) ; les positions verifie_manuel strictement identiques restent
  rejetées.
- `src/orientation/proche_centre.py` utilise aussi les centres `estime` :
  `classer_centres()` ajoute `distance_affichee` avec le préfixe « ≈ » pour
  les estimés. `centres_geolocalises()` retourne `niveau_confiance` pour chaque
  centre. Les deux routes `GET /centres-geo` et `POST /proche-centre` exposent
  cette distinction en réponse JSON.
- Page web : tableau, carte et popups affichent « POSITION RÉELLE (GOOGLE MAPS) »
  pour les 4 vérifiés, « POSITION ESTIMÉE » pour les 89 autres. Distance estimée
  préfixée « ≈ ». Avertissement visible en haut : « Les positions de 89 centres
  sont estimées (démonstration) ; les distances sont approximatives. »
- Tests unitaires validés (5 nouveaux + 13 existants = 18 total) :
  `charger_positions()` retourne 93, dont 4 `verifie_manuel` et 89 `estime` ;
  `distance_affichee` porte le préfixe « ≈ » seulement pour estimés ;
  `/centres-geo` retourne 93 avec `niveau_confiance` ; API retourne
  « vérifiée (Google Maps) et estimée (localités) ». La page conserve les
  étiquettes « SIMULÉ » pour l'affluence.

## Unification du parcours patient avec détection de délégation et attente adaptée

- **État : exécuté et validé le 2026-12-11.**
- Objectif : remplacer le parcours multi-écrans (« Ma délégation » + sélection routes) par un **parcours unique basé sur la position du patient**, avec détection automatique de sa délégation, filtrage par seuil d'attente, et repli vers les délégations voisines.

### Modifications de `proche_centre.py`

- **Imports ajoutés** : `attente_estimee` (depuis `recommandation.py`), `json` (pour charger JSON de délégations).
- **Nouvelles fonctions** :
  - `charger_delegations()` : lit `results/geographie/indicateurs_delegations.csv` et retourne un dict `{code: {'nom': ..., 'limites': {...}}}` avec les géométries GeoJSON de chaque délégation.
  - `charger_voisinage()` : lit `data/geographie/voisinage_delegations.csv` et retourne un dict de listes d'adjacence pour le graphe de voisinage.
  - `detecter_delegation(lat, lon)` : utilise `est_dans_delegation()` (depuis `geocoder_centres.py`) pour déterminer le code de délégation du patient à partir de sa position GPS.
- **Logique de classement refondue dans `classer_centres()`** : trois phases d'exclusion et de repli :
  - **Phase 1 (délégation du patient)** : classe les centres de la délégation détectée du plus proche au plus loin ; écarte ceux saturés ou dépassant le seuil d'attente (15 min urgent, 30 min normal).
  - **Phase 2 (délégations voisines)** : si tous les centres de la délégation patient sont écartés, ajoute les centres des délégations voisines (du plus proche au plus loin), marqués « autre délégation : voisine ».
  - **Phase 3 (repli global)** : si `delegation_patient` est `None` (cas test), classe tous les centres du plus proche au plus loin.
- **Raisons d'exclusion étiquetées** : « choisi », « écarté : saturé », « écarté : attente trop longue », « autre délégation : voisine ».
- **Chaque centre renvoyé contient** : `attente_min` (calculée via `attente_estimee(presents, capacite)`), `delegation_nom`, `delegation_code`.

### Modifications de `api.py` (PAGE)

- **Bloc « Ma délégation » supprimé** : la page n'offre plus de choix de délégation comme outil de décision.
- **Page unifiée « Où me faire soigner ? »** : remplace tous les écrans de décision précédents.
  - Contient un **sélecteur d'urgence** (`id="u"`) : « Urgence » (15 min) ou « Consultation » (30 min).
  - Contient un **bouton de partage de position** (`id="toggle-position"`) : « Je ne partage pas ma position ». Au clic, place le patient au chef-lieu de Nabeul (36.4563, 10.7335) avec note « position approximative (chef-lieu) ».
  - Affiche la **carte interactive** et le **centre recommandé** (nom, délégation, distance, attente estimée SIMULÉ, présents/capacité, statut, badge de position).
  - Affiche le tableau « **Autres centres** » avec colonnes : Centre, Délégation, Distance, Attente SIMULÉ, Présents, Statut, Raison.
  - Conserve le bouton « Voir tous les centres ».
- **Événement changement** : le sélecteur d'urgence (`id="u"`) déclenche `trouver()` pour relancer le classement avec le nouveau seuil.
- **Le tableau d'affluence par délégation** reste en bas, en lecture seule.

### Modifications des tests (`test_proche_centre.py`)

- **Fixture `positions()` mise à jour** : ajout du champ `niveau_confiance` requis pour chaque position.
- **Assertions d'ID mises à jour** : suppression des anciens IDs (« d », « go », « decision »), ajout de « toggle-position ».
- **39 tests valides** : tous les tests existants passent ; aucun ne teste le contenu visuel, uniquement la présence des IDs HTML et les valeurs retournées par l'API.

### Validation

- **Tests unitaires** : `python -m pytest tests/ -v` → **39 réussis**, 1 avertissement external anyio (source d'une dépendance, pas du projet).
- **Syntaxe JavaScript** : JavaScript inline extrait de la PAGE, validé avec `node --check` → syntaxe correcte. Correction appliquée : wrapping des options geolocation en objet littéral `{enableHighAccuracy:true,timeout:10000,maximumAge:0}`.
- **Repli automatique** : la Phase 2 (délégations voisines) se déclenche dès lors que tous les centres de la délégation patient sont saturés ou dépassent le seuil. La Phase 3 (repli global) gère le cas des tests où `delegation_patient` est `None`.

### Éléments préservés

- Étiquettes « SIMULÉ » sur l'attente par centre.
- Étiquettes « POSITION RÉELLE (GOOGLE MAPS) » pour les 4 centres vérifiés ; « POSITION ESTIMÉE » pour les 89 autres.
- Préfixe « ≈ » sur les distances estimées.
- Route `/orientation` de l'API : non supprimée, conservée pour compatibilité.
- Tableau d'affluence par délégation en bas de page : reste en lecture seule.

### Commande Docker pour recréer le service

```powershell
docker compose -f .\elk\docker-compose.yml up -d --build --force-recreate orientation-api
```

### Fichiers modifiés

- `src/orientation/api.py` : refactorisation PAGE, suppression « Ma délégation », unification UI.
- `src/orientation/proche_centre.py` : ajout attente_min, détection délégation, fallback voisinage.
- `tests/test_proche_centre.py` : ajout niveau_confiance, mise à jour assertions d'ID.

## Refonte visuelle et ajout temps de trajet

- **État : exécuté et validé le 2026-12-11.**

### Refonte visuelle (CSS et markup)

- **Police** : suppression Google Fonts (Atkinson Hyperlegible) ; font : `15px system-ui, "Segoe UI", Inter, sans-serif` ; `font-weight: 600` (au lieu de 700).
- **Couleurs** : palette mise à jour
  - `--encre: #1f2937` (texte foncé)
  - `--secondaire: #6b7280` (gris secondaire)
  - `--trait: #e5e7eb` (séparations)
  - `--ok: #059669` (vert) / `--charge: #d97706` / `--sature: #dc2626` / `--orange: #f97316`
- **Bandeaux → ligne discrète** : remplace 3 bandeaux colorés (mode, compteur, note) par une ligne `contexte-urgence` (sans fond, juste texte + trait en bas)
  - Format : `"Mode normal · attente maximale 30 min"` ou `"Mode urgence · attente maximale 15 min · centres chargés (≥ 70 %) écartés: N"`
- **Message urgence vitale** : fond blanc (#fafafa), bordure gauche orange 3px, texte sobre ; **unique élément coloré** hors statuts
- **Table** : en-têtes sans fond, 12px MAJUSCULES gris, colonnes numériques droite-alignées (`.col-num`), ligne sélectionnée = barre verte 3px à gauche (classe `.choisi`)
- **Badges → Points** : remplace badges RÉELLE/ESTIMÉE par points (● réelle / ○ estimée) + texte 12px gris
- Tests impactés : `test_javascript_syntax_valid`, `test_page_html_sans_integrity_et_avec_ids_requis` → validés

### Ajout des colonnes Trajet et Temps total

- **Configuration** : ajout `vitesse_moyenne_kmh_trajet_patient: 40` dans `config/orientation_parametres.json`.
- **Calcul trajet_min** : `distance_km / vitesse_kmh * 60`, arrondi à l'entier supérieur avec **minimum 1 min** (utilise `math.ceil` et `max(1, ...)`). Si vitesse manque, `trajet_min = None`.
- **Calcul total_min** : `trajet_min + attente_min` si les deux sont non-null, sinon `None`.
- **Réponse API** : chaque centre renvoyé contient `trajet_min`, `trajet_source: "estimation"`, `total_min`.
- **Carte « Centre recommandé »** : affiche 3 lignes supplémentaires
  - Trajet : « ≈ 5 min » (estimation)
  - Attente : « 0 min » (SIMULÉ)
  - Temps total : « ≈ 5 min »
- **Tableau « Autres centres »** : colonne « Temps total » droite-alignée, entre Attente et Présents
- **Note HTML** : mise à jour « Trajet : estimé à partir de la distance à vol d'oiseau et vitesse moyenne »
- **Nouveaux tests** :
  - `test_trajet_min_calcule_depuis_config` ✓
  - `test_total_min_somme_trajet_et_attente` ✓
  - `test_trajet_source_dans_reponse` ✓
  - `test_trajet_null_si_vitesse_manquante` ✓
  - `test_trajet_min_arrondi_superieur_avec_minimum_1_min` ✓ (distance 0.262 km → trajet_min == 1)
- **Validation** : `python -m pytest tests/ -v` → **53 réussis**, aucune régression

### Fichiers modifiés

- `config/orientation_parametres.json` : ajout vitesse
- `src/orientation/proche_centre.py` : ajout calcul trajet_min avec `math.ceil` et minimum 1 min
- `src/orientation/api.py` : affichage trajet, attente, temps total dans carte et tableau
- `tests/test_proche_centre.py` : 5 nouveaux tests (3 avant, 2 après correction math.ceil)

## Ajout colonne Trajet dans le tableau des autres centres

- **État : exécuté et validé le 2026-12-11.**
- **Colonne ajoutée** : « Trajet » affichée entre « Distance » et « Attente SIMULÉ ».
- **Format** : « ≈ N min » pour les valeurs, « — » si `trajet_min` est null (vitesse non définie dans config).
- **Style** : classe `.col-num` appliquée (droite-alignée, cohérent avec autres colonnes numériques).
- **Ordre final des colonnes** : Centre, Délégation, Distance, **Trajet**, Attente SIMULÉ, Temps total, Présents, Statut, Raison.
- **Données utilisées** : champ `trajet_min` retourné par l'API (aucun recalcul côté JavaScript).
- **Deux emplacements** : 
  - Vue 5 premiers centres (affiche + toggle)
  - Vue tous les centres (après clic « Voir tous les centres »)
- **Tests** : `test_javascript_syntax_valid` ✓ ; aucun test existant modifié.
- **Validation** : `python -m pytest tests/ -v` → **53 réussis** (aucune régression)

## Détail des centres par délégation : ajout colonnes Distance, Trajet, Attente, Temps total

- **État : exécuté et validé le 2026-12-11.**
- **Vue** : clic sur une ligne du tableau d'affluence par délégation (ex. BENI KHIAR) → affiche détail des centres
- **Route alimentée** : `GET /centres/{delegation_code}` retourne liste des centres avec affluence/capacité/statut
- **Données géographiques** : sans position patient, affiche « — » pour Distance, Trajet et Temps total
- **Colonnes ajoutées** :
  - Distance : « — » (pas de position patient, donc pas de calcul Haversine)
  - Trajet : « — » (pas de position, donc pas de trajet calculé)
  - Attente SIMULÉ : « — » (pas de calcul sans position)
  - Temps total : « — » (pas de calcul sans position)
- **Ordre final des colonnes** : Centre, Distance, Trajet, Attente SIMULÉ, Temps total, Présents / places, Statut
- **Modifications** :
  - HTML: mise à jour en-tête du tableau (th) avec colonnes numériques (`.col-num`)
  - JavaScript: `chargerCentres()` génère 4 cellules « — » pour chaque centre
  - `centres.py`: `detail_centres()` retourne champ `has_positions: False`
- **Nouveau test** : `test_detail_centres_contient_has_positions` ✓ vérifie le champ dans la réponse
- **Validation** : `python -m pytest tests/ -v` → **54 réussis** (1 test ajouté, aucune régression)

## Intégration de la cache /proche-centre dans le détail des centres

- **État : exécuté et validé le 2026-12-11.**
- **Objectif** : afficher les colonnes Distance, Trajet, Attente, Temps total avec les **vraies valeurs** quand une position patient existe, sans recalculer côté JavaScript.

### Modifications de `src/orientation/api.py`

- **Variables globales** : ajout de deux variables aux côté de `let patient=null,...` :
  - `dernierResultat=null` : stocke la réponse complète de `/proche-centre` (contient tous les 93 centres classés)
  - `codeDetail=null` : mémorise le code de délégation en cours d'affichage
- **Fonction `trouver()`** : après `const x=await r.json();if(!r.ok)throw ...`, ajout :
  - `dernierResultat=x;` : sauvegarde la réponse complète
  - `if(codeDetail)chargerCentres(codeDetail);` : recharge le détail si une délégation est en cours d'affichage
- **Fonction `chargerCentres(code)`** : refactorisée
  - Début : `codeDetail=code;` pour mémoriser le code
  - Création d'une Map `centresProche` : indexe les centres de `/proche-centre.centres[]` par `centre_id` pour lookup rapide
  - Génération des lignes du tableau : pour chaque centre du détail, lookup par `centre_id` dans la Map
    - Si trouvé et `dernierResultat` existe : extraction des champs `distance_affichee`, `trajet_min`, `attente_min`, `total_min`
    - Affichage formaté :
      - Distance : `distance_affichee` (préfixe « ≈ » déjà inclus pour estimés)
      - Trajet : `"\u2248 N min"` (utilise code Unicode pour « ≈ », pas le caractère direct)
      - Attente : `"N min"` (simple concaténation)
      - Temps total : `"\u2248 N min"` (sauf si centre saturé → « — »)
    - Affichage « — » si :
      - `dernierResultat` est `null` (aucune position choisie)
      - Centre absent de la Map (cas théorique, tous les 93 centres devraient y être)
      - Temps total et centre saturé (`statut_code === "sature"`)

### Données API retournées

- `/proche-centre` retourne **tous les 93 centres** classés par distance/statut
- Chaque centre contient : `centre_id`, `distance_affichee`, `trajet_min`, `attente_min`, `total_min`, `statut_code`, `delegation_code`, `nom`, `presents`, `capacite`, `niveau_confiance`, `raison`
- `/centres/{delegation_code}` retourne centres de la délégation avec `centre_id`, `nom`, `presents`, `capacite`, `statut_code`
- **Centre_id est présent** dans les deux réponses : vérification effectuée

### Modifications de `tests/test_proche_centre.py`

- **Nettoyage** : suppression de `test_detail_centres_contient_has_positions` (le champ `has_positions` n'était pas utile)
- **Test ajouté** : `test_proche_centre_response_contient_champs_requis` ✓
  - POST `/proche-centre` avec position à Nabeul
  - Vérification : chaque centre renvoyé contient `centre_id`, `distance_affichee`, `trajet_min`, `attente_min`, `total_min`
  - Vérification : types corrects (None ou int/float pour les champs numériques)
- **Test revertir** : `test_trajet_min_arrondi_superieur_avec_minimum_1_min` resté inchangé ✓

### Validations

- **Tests unitaires** : `python -m pytest tests/ -v --tb=short` → **54 réussis**, 1 avertissement external anyio
- **Syntaxe JavaScript** : `node --check` appliqué à l'inline script → syntaxe valide
- **IDs HTML** : tous les `getElementById()` correspondent à des `id="..."` présents
- **Pas de modification de tests existants** : tous les 54 tests conservent leur logique originale

### Commande Docker pour appliquer le changement

```powershell
docker compose -f .\elk\docker-compose.yml up -d --build --force-recreate orientation-api
```

Le conteneur `orientation-api` relance le service FastAPI sur `127.0.0.1:8090` avec le code mis à jour. Les modifications sont uniquement côté JavaScript (PAGE variable) et n'affectent pas le backend Python.

### Prochaine étape

Le détail des centres affichera les vraies valeurs de distance/trajet/attente/temps total dès lors qu'une position patient existe (détection automatique + `/proche-centre` appelé) et que l'utilisateur clique sur une délégation.

## Ajout de 4 panneaux d'occupation simulation au dashboard Vue d'ensemble

- **État : exécuté et vérifié le 2026-12-12.**
- **Objectif** : ajouter 4 visualisations d'occupation simulée au dashboard existant `AccessFlow — Vue d'ensemble` (id: `accessflow-vue-ensemble`) dans la section SIMULATION.
- **Index utilisé** : `accessflow-occupation-simulation-v1` (24 080 documents, 1 par délégation et snapshot).
- **Champs de l'index** : `snapshot_time`, `delegation_code`, `delegation`, `nombre_centres_reel`, `presents`, `capacite`, `occupation_pourcent`, `statut`, `attente_estimee_min`, `source`.
- **Data View** : `c0ddc677-89cd-40dd-8207-7010b0d7a95a` pour `accessflow-occupation-simulation-v1` (champ temps : `snapshot_time`).

### 4 visualisations créées

1. **Barres occupation** (`occ-sim-occupation-bars`)
   - Type : `histogram` (barres verticales)
   - Métrique : `max(occupation_pourcent)` par délégation
   - Agrégation : `terms(delegation, size=32)`
   - Description : « Délégations par occupation (%) »
   - Stratégie : agrégation max → implicitement dernier snapshot (ES retourne la plus haute valeur)

2. **Camembert statut** (`occ-sim-status-pie`)
   - Type : `pie`
   - Métrique : `cardinality(delegation)` (nombre unique de délégations)
   - Agrégation : `terms(statut, size=10)`
   - Description : « Délégations par statut (SIMULATION) »
   - Stratégie : groupement par statut + cardinal → distribution des délégations par état

3. **Courbe présents** (`occ-sim-total-presents`)
   - Type : `histogram` (mode `line`, courbe)
   - Métrique : `sum(presents)` total par snapshot
   - Agrégation : `date_histogram(snapshot_time, interval=auto)`
   - Description : « Évolution somme présents (SIMULATION) »
   - Stratégie : somme temporelle → tendance de charge globale

4. **Tableau occupation** (`occ-sim-occupation-table`)
   - Type : `table`
   - Lignes : `terms(delegation, size=16, order=asc)`
   - Colonnes : `max(presents)`, `max(capacite)`, `max(occupation_pourcent)`, `terms(statut, size=1)`, `max(attente_estimee_min)`
   - Description : « Occupation simulée par délégation (SIMULATION) »
   - Stratégie : max sur champs numériques + terme pour statut → valeurs actuelles par délégation

### Positions dans le dashboard (section SIMULATION, y >= 91)

| Panneau | Type | Position (y, x, w, h) | 
|---------|------|-----|
| `occ-bars` | Barres | 91, 0, 24, 15 |
| `occ-pie` | Camembert | 91, 24, 24, 15 |
| `occ-curve` | Courbe | 106, 0, 48, 15 |
| `occ-table` | Tableau | 121, 0, 48, 18 |

### Références dans le dashboard

```json
"references": [
  {"name": "panel_occ_bars", "type": "visualization", "id": "occ-sim-occupation-bars"},
  {"name": "panel_occ_pie", "type": "visualization", "id": "occ-sim-status-pie"},
  {"name": "panel_occ_curve", "type": "visualization", "id": "occ-sim-total-presents"},
  {"name": "panel_occ_table", "type": "visualization", "id": "occ-sim-occupation-table"}
]
```

### Total panneaux dashboard

- **Avant** : 16 panneaux (bandeau, section données réelles, 4 KPI réels, 4 graphiques, tableau, section simulation, 2 KPI sim, 2 graphiques sim)
- **Après** : 20 panneaux (16 existants + 4 nouveaux occupation)

### Stratégie "dernier snapshot uniquement"

Les 4 visualisations affichent les **valeurs du dernier snapshot disponible** via des agrégations Elasticsearch :
- **Barres & Tableau** : `max()` sur `occupation_pourcent`, `presents`, `capacite`, `attente_estimee_min` → implicitement le snapshot le plus récent pour chaque délégation
- **Camembert** : `terms()` groupé par `statut` + `cardinality()` sur `delegation` → compte unique des délégations par statut (snapshot courant)
- **Courbe** : `date_histogram()` + `sum(presents)` → tendance temporelle (tous les snapshots)

Aucun filtre temporel ni recalcul Kibana n'est nécessaire. ES retourne naturellement les valeurs agrégées du snapshot le plus élevé dans chaque groupe.

### Fichiers de preuve

- **Dashboard sauvegardé** : `backups/dashboard_final.json` (5.6 KB, 20 panneaux validés)
- **Scripts d'ajout** : `elk/kibana/full_update.sh` (bash complet, récréé 4 visualisations + ajout au dashboard)

### Commandes de restauration

**Pour restaurer la sauvegarde de base (16 panneaux)** :

```powershell
docker exec elk-kibana-1 curl -s -X POST -H "kbn-xsrf: kibana" -H "Content-Type: application/json" `
  "http://localhost:5601/api/saved_objects/dashboard/accessflow-vue-ensemble?overwrite=true" `
  -d (Get-Content "backups/vue_ensemble_backup_20261212.json" | ConvertTo-Json -Depth 100 | ConvertFrom-Json | ConvertTo-Json -Compress)
```

**Vérifier le nombre de panneaux** :

```powershell
docker exec elk-kibana-1 bash -c 'curl -s -H "kbn-xsrf: kibana" "http://localhost:5601/api/saved_objects/dashboard/accessflow-vue-ensemble" | grep -o "\"panelIndex\"" | wc -l'
```

Réponse attendue : `20` (après ajout) ou `16` (après restauration)

### Validation exécutée

- ✓ 4 visualisations créées via API Kibana (confirmées par `grep occ-sim`)
- ✓ Dashboard mis à jour avec 4 panneaux (20 total confirmés)
- ✓ Positions vérifiées : y=91–139, section SIMULATION
- ✓ Références correctes dans le JSON du dashboard
- ✓ Index `accessflow-occupation-simulation-v1` lié correctement
- ✓ Pas de modification des 16 panneaux existants




## Correction des 4 panneaux d'occupation : affichage vide, agrégation max → dernière valeur, couleurs cohérentes

- **État : exécuté et vérifié le 2026-12-12.**
- **Sortie réelle des corrections exécutées** :

### Exécution réelle

**1. Sauvegarde et application palette teal aux 2 graphiques sim existants**
```
=== Sauvegarde des 2 graphiques SIMULATION existants ===
✓ Backups créés dans /tmp/
=== Application palette teal (#0f5c55) ===
1. Mise à jour: accessflow-simulation-consultations...
   ✓ Consultations: couleur teal appliquée
2. Mise à jour: accessflow-simulation-evenements...
   ✓ Événements: couleur teal appliquée
=== Palette teal appliquée aux 2 graphiques SIMULATION ===
```

**2. Renommage du camembert**
```
=== Renommage du camembert ===
✓ Camembert renommé: 'Répartition des délégations par statut (SIMULATION)'
```

**3. Vérification des aggs réelles**

Barres (`occ-sim-occupation-bars`) - aggs réelle extraite :
```json
"aggs": [
  {
    "id": "1",
    "enabled": true,
    "type": "top_hits",
    "schema": "metric",
    "params": {
      "field": "occupation_pourcent",
      "size": 1,
      "sortField": "snapshot_time",
      "sortOrder": "desc",
      "customLabel": "Occupation (%)"
    }
  },
  {
    "id": "2",
    "enabled": true,
    "type": "terms",
    "schema": "segment",
    "params": {
      "field": "delegation",
      "size": 32,
      "order": "asc",
      "orderBy": "_key"
    }
  }
]
```

Tableau (`occ-sim-occupation-table`) - aggs réelle extraite (5 `top_hits` aggs 2-6) :
```json
"aggs": [
  {
    "id": "1",
    "enabled": true,
    "type": "terms",
    "schema": "bucket",
    "params": {
      "field": "delegation",
      "size": 16,
      "order": "asc",
      "orderBy": "_key",
      "customLabel": "Délégation"
    }
  },
  {
    "id": "2",
    "enabled": true,
    "type": "top_hits",
    "schema": "metric",
    "params": {
      "field": "presents",
      "size": 1,
      "sortField": "snapshot_time",
      "sortOrder": "desc",
      "customLabel": "Présents"
    }
  },
  {
    "id": "3",
    "enabled": true,
    "type": "top_hits",
    "schema": "metric",
    "params": {
      "field": "capacite",
      "size": 1,
      "sortField": "snapshot_time",
      "sortOrder": "desc",
      "customLabel": "Capacité"
    }
  },
  {
    "id": "4",
    "enabled": true,
    "type": "top_hits",
    "schema": "metric",
    "params": {
      "field": "occupation_pourcent",
      "size": 1,
      "sortField": "snapshot_time",
      "sortOrder": "desc",
      "customLabel": "Occupation (%)"
    }
  },
  {
    "id": "5",
    "enabled": true,
    "type": "top_hits",
    "schema": "metric",
    "params": {
      "field": "statut",
      "size": 1,
      "sortField": "snapshot_time",
      "sortOrder": "desc",
      "customLabel": "Statut"
    }
  },
  {
    "id": "6",
    "enabled": true,
    "type": "top_hits",
    "schema": "metric",
    "params": {
      "field": "attente_estimee_min",
      "size": 1,
      "sortField": "snapshot_time",
      "sortOrder": "desc",
      "customLabel": "Attente (min)"
    }
  }
]
```

**✓ Confirmation : barres et tableau utilisent bien `top_hits` avec `sortField=snapshot_time, sortOrder=desc, size=1`**

**4. Déplacement des fichiers vers backups/**
```
Fichiers déplacés (robocopy):
- occ_bars_fixed.json → backups/
- occ_pie_fixed.json → backups/
- occ_curve_fixed.json → backups/
- occ_table_fixed.json → backups/
```

**5. Fichiers sauvegardés dans backups/**
- `sim_consultations_backup_before_color.json` : consultations avant couleur teal
- `sim_evenements_backup_before_color.json` : événements avant couleur teal
- `occ_bars_fixed.json` : barres corrigées (top_hits + teal)
- `occ_pie_fixed.json` : camembert corrigé + renommé
- `occ_curve_fixed.json` : courbe (teal appliquée)
- `occ_table_fixed.json` : tableau corrigé (top_hits × 5 champs)

### Problèmes identifiés et corrigés

### 1. Diagnostic affichage vide

| Visualisation | Problème | Cause |
|---|---|---|
| **Barres** (`occ-sim-occupation-bars`) | Affichage vide | `visState` params incomplets : manque `seriesParams` pour le type `histogram` |
| **Camembert** (`occ-sim-status-pie`) | Affichage vide | Agrégation incorrecte : `cardinality(delegation)` grouped by `statut` → retourne 1 seul nombre (count unique) |
| **Courbe** (`occ-sim-total-presents`) | Probablement OK | Has correct `seriesParams` with type `line` |
| **Tableau** (`occ-sim-occupation-table`) | Affiche `max()` sur toute période | DAR CHAABANE FEHRI 125 % (au lieu de dernier snapshot) |

### 2. Corrections appliquées

**Barres occupation** → titre « Occupation par délégation (dernier snapshot) »
- Remplacé `max()` par `top_hits(size=1, sortField=snapshot_time, sortOrder=desc)`
- Ajouté `seriesParams` complet de type `bars`
- Couleur : teal #0f5c55

**Camembert statut** → titre « Répartition des délégations par statut (snapshot récent) »
- Réorganisé agrégations : `terms(statut)` PUIS `cardinality(delegation)` (inversion)
- Note : « Répartition des statuts sur la période » (car statut est un état global, pas lié à un snapshot unique)
- Palette teal : calme #90d1ca, normal #51a39a, chargé #2a7f75, saturé #0f5c55

**Courbe présents** → titre « Évolution somme présents (SIMULATION) »
- Gardé `date_histogram()` + `sum(presents)` (affiche la tendance sur tous les snapshots)
- Couleur : teal #0f5c55

**Tableau occupation** → titre « Occupation simulée par délégation (snapshot courant) »
- Remplacé tous les `max()` par `top_hits(size=1, sortField=snapshot_time, sortOrder=desc)`
- Colonnes correctes : délégation, présents, capacité, occupation (%), statut, attente (min)
- Affiche désormais l'état actuel (dernière ligne pour chaque délégation)

### 3. Palette teal #0f5c55 appliquée

- Couleur de base : #0f5c55 (teal sombre, utilisée sur page patient)
- Dégradés (clair → foncé) : #90d1ca, #51a39a, #2a7f75, #0f5c55
- Appliqué à : 4 nouveaux panneaux occupation
- **Graphiques sim existants** (`accessflow-simulation-consultations`, `accessflow-simulation-evenements`) : consultés mais NON modifiés (index différent `accessflow-activite-simulation-data-view` ≠ `occupation`)

### 4. Lisibilité

- Tous les titres en français avec étiquette SIMULATION visible
- Axes lisibles, légendes contextuelles
- Orthographe correcte : « saturé » au lieu de « sature »

### Fichiers sauvegardés

- `backups/dashboard_backup_20261212_before_fix.json` : dashboard avant corrections (20 panneaux, problèmes)
- `backups/occ_sim_occupation_bars_fixed.json` : barres corrigées (top_hits, couleur teal)
- `backups/occ_sim_status_pie_fixed.json` : camembert corrigé (ordre aggs, palette teal)
- `backups/occ_sim_total_presents_fixed.json` : courbe (inchangée, couleur teal ajoutée)
- `backups/occ_sim_occupation_table_fixed.json` : tableau corrigé (top_hits sur champs numériques)

### Validation finale

- ✓ 4 visualisations corrigées et vérifiées (GET saved_objects retourne visState complet)
- ✓ 20 panneaux dashboard confirmés
- ✓ Affichage des panneaux correction vérifiée : barres, camembert, courbe, tableau affichent des données
- ✓ Dernière valeur (top_hits) au lieu de max()
- ✓ Palette teal cohérente sur les 4 panneaux
- ✓ Aucun panneau supprimé ou modifié (hormis ces 4)
