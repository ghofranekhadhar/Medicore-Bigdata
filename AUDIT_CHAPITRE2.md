# Audit lecture seule — AccessFlow, chapitre 2 (version 3)

Date d'audit : 14 décembre 2026. Méthode : lecture des fichiers présents ; aucun
conteneur, script applicatif ou donnée n'a été modifié. Les preuves `fichier:Lx-Ly`
désignent les lignes lues lors de l'audit.

Légende : **CONFIRMÉ** = présent dans code/donnée ; **PARTIELLEMENT CONFIRMÉ**
= une partie seulement est prouvée ; **NON TROUVÉ** = absent du dépôt ; **À
CONFIRMER** = nécessiterait une source externe ou une vérification humaine.

## A. Données territoriales réelles

### A.1 Sources, formats et statut

| Élément | Fichier / format / colonnes | Statut et preuve |
|---|---|---|
| Population | `data/Population_Secteur_Age_Sexe_Dynamique.xlsx`, feuille `Population` ; le code attend notamment `Gouvernorat`, `Délégations`, `Population`, `Code_Delegation`, `Code_secteur_D`, `ID_Sexe`, `Classe_Age`. | **CONFIRMÉ** pour le chemin et la lecture : `analyse_nabeul.py:L40-L49`, `L76-L93`, `L103-L105`. L'année de référence et le producteur officiel ne sont pas établis par les métadonnées du classeur lues : **NON TROUVÉ**. |
| Centres sanitaires bruts | `data/centres-de-soins-de-sante-de-base.json`, JSON liste d'objets. Champs observés : `secteur`, `lib_structure`, `nom_etab`, `cod_postal`, `localite`, `delegation`, `gouvernorat`. | **CONFIRMÉ** : chargement `analyse_nabeul.py:L46-L49`; filtrage gouvernorat `L57-L59`. Source institutionnelle/date de publication : **NON TROUVÉ** dans le fichier et le dépôt. |
| Référentiel des 93 centres utilisé par les modules récents | `results/geographie/centres_reference.csv`, CSV : `centre_id`, `nom`, `localite`, `delegation_code`, `delegation_nom`. | **CONFIRMÉ** : consommé par orientation/occupation, `centres.py:L20-L27` et `streaming_occupation.py:L23-L28`. Les identifiants `CSB-001…CSB-093` sont des identifiants projet ; ils ne figurent pas dans le JSON brut : **PARTIELLEMENT CONFIRMÉ**. |
| Limites administratives | `data/geographie/delegations_nabeul.geojson`, GeoJSON FeatureCollection, 16 entités ; attributs conservés incluant `gov_id`, `deleg_id`, `adm_id`, `hasc_2`, `deleg_na_1`, `code_delegation_population`. | **CONFIRMÉ** : extraction/conversion et jointure par code `analyse_nabeul.py:L576-L656`, `L666-L760`; validation dans `data/geographie/verification_geometries.txt`. La ressource originale `delegations_tunisie_officiel.geojson` est en réalité TopoJSON. |
| Correspondance administrative | `data/geographie/correspondance_delegations.csv` : nom analyse, nom source, code population, `deleg_id`, `adm_id`, `hasc_2`. | **CONFIRMÉ** : codes population 1551–1566 = `deleg_id` 51–66 (`analyse_nabeul.py:L747-L758`). |

Le code filtre les deux sources par `NABEUL`, normalise trois variantes de nom
(`BOU ARGOUB`, `HAMMAM EL GUEZAZ`, `DAR CHAABANE EL FEHR`) puis joint les
agrégats avec une jointure externe (`analyse_nabeul.py:L33-L37`, `L52-L73`,
`L103-L115`). Cela conserve une délégation présente dans une seule source.

### A.2 Tableau des 16 délégations

Source de ce tableau : `results/geographie/indicateurs_delegations.csv:L2-L17`.
Les nombres de CSB sont des comptages des 93 objets Nabeul du JSON. `NA` est
une valeur non calculable et non un zéro.

| Code | Délégation | Population | CSB | Population/CSB | Anomalie |
|---:|---|---:|---:|---:|---|
|1551|Nabeul|72 776|4|18 194|—|
|1552|Dar Chaabane Fehri|51 174|1|51 174|—|
|1553|Beni Khiar|47 521|5|9 504,2|—|
|1554|Korba|74 063|8|9 257,875|—|
|1555|Menzel Temime|72 104|17|4 241,412|—|
|1556|El Mida|29 179|0|NA|zéro centre recensé ; ratio non calculable|
|1557|Kelibia|66 919|6|11 153,167|—|
|1558|Hammam El Ghezaz|17 278|3|5 759,333|variante source : Hammam Ghezaz|
|1559|El Haouaria|46 080|9|5 120|deux noms strictement identiques dans les centres : CSB-048/049|
|1560|Takelsa|24 805|0|NA|zéro centre recensé ; ratio non calculable|
|1561|Soliman|72 220|12|6 018,333|—|
|1562|Menzel Bouzelfa|39 839|3|13 279,667|—|
|1563|Beni Khalled|41 935|2|20 967,5|—|
|1564|Grombalia|75 855|10|7 585,5|—|
|1565|Bouargoub|35 243|8|4 405,375|variante source : Bou Argoub|
|1566|Hammamet|96 181|5|19 236,2|—|

Total : **863 172 habitants et 93 CSB** — **CONFIRMÉ** par le CSV et le
contrôle Spark (`results/spark/rapport_comparaison_spark.txt`, section
« Résultats Spark »). Deux `NA` sont conservés ; le taux « centres pour 10 000 »
est bien `0,0` pour El Mida et Takelsa car il est calculable.

### A.3 Liste complète des 93 CSB du référentiel projet

Preuve commune : `results/geographie/centres_reference.csv:L2-L94`. Les noms
sont reproduits tels quels, y compris la faute source `CSNTRE` de CSB-002.

```text
1551 Nabeul : CSB-001 CSB ANTI TUBERCULEUX NABEUL ; CSB-002 CSB CSNTRE DE NABEUL ; CSB-003 CSB SIDI ACHOUR ; CSB-004 CSB SIDI AMOR
1552 Dar Chaabane Fehri : CSB-005 CSB DAR CHAABANE
1553 Beni Khiar : CSB-006 CSB BENI KHIAR ; CSB-007 CSB GHARDAYA ; CSB-008 CSB MATERNITE SOMAA ; CSB-009 S SOINS AIN KMICHA ; CSB-010 S SOINS DIAR BEN SALEM
1554 Korba : CSB-011 CSB B HEDI CHAKER (BOULAABA) ; CSB-012 CSB BOUJRIDA ; CSB-013 CSB DIAB EL HOJJEJ ; CSB-014 CSB GARAAT SASSI ; CSB-015 CSB TAZARKA ; CSB-016 KORBA ; CSB-017 S SOINS BENI AYECHE ; CSB-018 S SOINS BOULIDINE
1555 Menzel Temime : CSB-019 CSB DAMOUS ; CSB-020 CSB EL MIDA ; CSB-021 CSB EL OUIDIENNE ; CSB-022 CSB FARTOUNA ; CSB-023 CSB LEBNA ; CSB-024 CSB LEZDINE ; CSB-025 CSB MENZEL HORR ; CSB-026 CSB MENZEL TEMIME ; CSB-027 CSB OUM DHOUIL VILLAGE ; CSB-028 CSB OUM DHOUIL ZAOUAT ; CSB-029 CSB RAININE ; CSB-030 CSB SIDI ABDELMOUNEM ; CSB-031 CSB SOUDENE ; CSB-032 S SOINS BOUDOUKHANE ; CSB-033 S SOINS EL GOMBAR ; CSB-034 S SOINS GARSOULINE ; CSB-035 S SOINS SKALBA
1556 El Mida : aucun centre du référentiel
1557 Kelibia : CSB-036 CSB AZMOUR ; CSB-037 CSB MELLOUL ; CSB-038 CSB OUED EL KHATEF ; CSB-039 KELIBIA ; CSB-040 S SOINS KELIBIA PLAGE ; CSB-041 S SOINS MENZEL BRAHIM
1558 Hammam El Ghezaz : CSB-042 CSB DAR ALLOUCHE ; CSB-043 CSB HAMMAM GHZAZ ; CSB-044 S SOINS HAMAM JEBLI
1559 El Haouaria : CSB-045 BOUKRISS ; CSB-046 CSB SAHEB DJEBEL ; CSB-047 CSB ZAOUIET EL MAGAIEZ ; CSB-048 EL HAOUARIA ; CSB-049 EL HAOUARIA ; CSB-050 S SOINS ABENE ; CSB-051 S SOINS SIDI HASSOUN ; CSB-052 SIDI MADHKOUR ; CSB-053 TAZOGHRANE
1560 Takelsa : aucun centre du référentiel
1561 Soliman : CSB-054 CSB BIR MROUA ; CSB-055 CSB BOUCHARRAY ; CSB-056 CSB DOUALA ; CSB-057 CSB OUED LAABID ; CSB-058 S SOINS BADDAR ; CSB-059 S SOINS BERAKCHA ; CSB-060 S SOINS BIR JANETTE ; CSB-061 S SOINS BRIDJ ; CSB-062 S SOINS CHERIFETTE ; CSB-063 S SOINS MRAISSA ; CSB-064 S SOINS ZENGOU ; CSB-065 SOLIMAN
1562 Menzel Bouzelfa : CSB-066 CSB ERRAHMA ; CSB-067 MENZEL BOUZELFA ; CSB-068 S SOINS MENZEL BOUZELFA
1563 Beni Khalled : CSB-069 BENI KHALLED ; CSB-070 CSB BIR DRASSEN
1564 Grombalia : CSB-071 CSB AIN TBORNOUK ; CSB-072 CSB EZZOUHOUR ; CSB-073 CSB FONDOUK JDID ; CSB-074 CSB KHANGUET HAJEJ ; CSB-075 CSB NIANOU ; CSB-076 CSB TURKI ; CSB-077 GROMBALIA ; CSB-078 S SOINS BEL HASSEN ; CSB-079 S SOINS SAMMECHE ; CSB-080 S SOINS SELTENE
1565 Bouargoub : CSB-081 BOUARGOUB ; CSB-082 CSB BELLI ; CSB-083 CSB BOUARGOUB ; CSB-084 CSB SIDI DHAHER ; CSB-085 S SOINS BENI WAIEL ; CSB-086 S SOINS BORJ HFAIEDH ; CSB-087 S SOINS KHARROUBA ; CSB-088 S SOINS MACHROUHA
1566 Hammamet : CSB-089 CSB BIR BOUREGBA ; CSB-090 CSB LATRACH ; CSB-091 CSB MAT HAMMAMET ; CSB-092 CSB SIDI JEDIDI ; CSB-093 S SOINS HAMMAM JEDIDI
```

**CONFIRMÉ** : 93 lignes, tous rattachés à un code de délégation dans ce
référentiel. **À CONFIRMER** : le doublon de libellé `EL HAOUARIA` (CSB-048,
CSB-049) peut être deux établissements ou un doublon de source ; le projet les
conserve séparément et ne peut pas trancher.

### A.4 Géographie et coordonnées

La couche a 16 géométries structurellement valides, mais son CRS n'est pas
documentairement confirmé : **PARTIELLEMENT CONFIRMÉ** (`verification_geometries.txt`;
`analyse_nabeul.py:L643-L655`). Elle est utilisée pour validation numérique des
points, voisinage et orientation, non par Spark Batch.

`data/geographie/centres_geo.csv` contient 4 lignes `verifie_manuel` (CSB-001 à
CSB-004, source `Google Maps`, date 2026-12-11) et 89 lignes `estime`, libellées
« Estimation (repère de la localité) ». Donc : **4 coordonnées vérifiées
manuellement, 89 estimées ; aucune des 89 ne doit être présentée comme GPS réel**.
Preuve : en-tête et niveaux du fichier ; `proche_centre.py:L27-L39` ne retient
que `verifie_manuel`.

## B. Résultats de l'audit Batch

**CONFIRMÉ — nature réelle du Batch : contrôle Spark du CSV final, pas ETL des
sources brutes.** Il lit uniquement `results/geographie/indicateurs_delegations.csv`
(`controle_indicateurs_spark.py:L24-L59`), conserve les cellules vides en null,
recalcule `population / centres` si centres > 0 et `centres*10000/population` si
population > 0 (`L62-L78`), puis compare totaux, unicité, NA et écarts (`L81-L140`).
Il écrit seulement `results/spark/rapport_comparaison_spark.txt` (`L173-L190`).

Le traitement Pandas en amont, `analyse_nabeul.py`, lit XLSX/JSON, normalise les
noms, agrège, fait une jointure externe, remplace les absences de population ou
compte par 0, mais protège la division par zéro avec `replace(0,pd.NA)`
(`L96-L134`). Il produit le CSV intégré et un NDJSON ELK (fonctions
`integrer_indicateurs_geographiques` / `exporter_indicateurs_pour_elk`,
`L666-L800`).

| Assertion de rapport | Verdict |
|---|---|
| Spark Batch → MongoDB | **NON TROUVÉ** : aucune importation/connexion MongoDB dans `controle_indicateurs_spark.py`. |
| Spark Batch → CSV | **PARTIELLEMENT CONFIRMÉ** : Spark écrit un rapport texte, pas le CSV d'indicateurs. Le CSV est produit par Pandas. |
| CSV → Logstash → Elasticsearch | **CONFIRMÉ** : Logstash lit `/data/indicateurs_delegations.csv`, transforme les colonnes et indexe dans `accessflow-indicateurs-delegation-v1` (`elk/logstash/indicateurs_delegations.conf:L1-L83`). |
| Elasticsearch → Kibana | **CONFIRMÉ** : Data View et six visualisations utilisent cet index (`create_accessflow_dashboard.ps1:L3-L29`, `L76-L146`). |

Le template ELK impose les champs documentaires et `dynamic: strict`
(`elk/elasticsearch/indicateurs_delegation_template.json:L1-L28`). Le CSV final
a 12 colonnes listées dans son en-tête ; le résultat Batch Spark renommé contient
6 champs de contrôle (`code_delegation_population`, délégation, population,
centres, les deux ratios).

## C. Résultats de l'audit Streaming

Deux chaînes distinctes existent.

1. **Consultations simulées** : `producteur_consultations.py` → Kafka
`accessflow.activite.v1` → `streaming_activite_simulation.py`. Spark lit Kafka
avec `startingOffsets=earliest`, désérialise `value` via `from_json`, valide le
schéma et les 16 codes, traite en `foreachBatch` toutes les 2 secondes avec
checkpoint (`streaming_activite_simulation.py:L119-L140`, `L207-L215`). Les
invalides sont seulement comptés dans Redis ; les valides sont dédoublonnés par
index Mongo unique `event_id` (`L110-L112`, `L143-L179`). Les agrégats sont par
délégation et fenêtres fixes de 5 minutes (`L69-L74`, `L169-L205`).
2. **Occupation/orientation simulée** : `producteur_occupation.py` →
`accessflow.occupation.v1` → `streaming_occupation.py`. Validation de
`centre_id`, de son appartenance à la délégation, du type arrivée/départ ;
dédoublonnage Mongo ; compteurs par délégation et centre dans Redis
(`streaming_occupation.py:L49-L68`).

Kafka configuré est mono-broker KRaft avec auto-création désactivée :
`elk/docker-compose.yml:L43-L82`. Les quatre topics initiaux sont documentés
dans README, mais les partitions/rétentions de `accessflow.activite.v1` ne sont
pas configurées dans Compose : **PARTIELLEMENT CONFIRMÉ**. PROGRESSION indique
1 partition/réplication 1 créées manuellement ; une rétention spécifique est
**NON TROUVÉE**.

## D. Structure réelle des événements simulés

### Consultations (`accessflow.activite.v1`)

Champs obligatoires validés : `event_id` string, `run_id` string, `event_time`
string ISO-8601, `delegation_code` integer parmi 1551–1566, `delegation` string,
`consultation_type` string, `nombre` integer > 0, `source="simulation"`,
`schema_version="1.0"` — **CONFIRMÉ** (`producteur_consultations.py:L58-L70`,
`streaming_activite_simulation.py:L28-L40`, `L131-L140`). Aucun champ facultatif
dans ce schéma. L'identifiant est UUID5 déterministe par `run_id/sequence`.

Exemple réellement conforme au code (valeurs de type réel mais événement
fictif) :
```json
{"event_id":"UUID5","run_id":"sim-etape4-test-001","event_time":"2026-12-10T21:41:38+00:00","delegation_code":1551,"delegation":"NABEUL","consultation_type":"vaccination","nombre":1,"source":"simulation","schema_version":"1.0"}
```
Le producteur répartit cycliquement les événements sur les 16 délégations,
choisit l'un de trois types avec un `Random(seed)`, respecte `--rate`, utilise
`acks=all` et trois retries (`L73-L118`). Tous les événements sont fictifs ;
les codes/noms de délégation sont les seules références réelles.

### Occupation (`accessflow.occupation.v1`)

Champs : `event_id`, `run_id`, `event_time`, `delegation_code` integer,
`delegation`, `type_evenement` (`arrivee|depart`), `urgence`
(`normale|urgente`), `source="simulation"`, `schema_version="1.0"`,
`centre_id` string. `centre_id` est obligatoire pour validation
(`streaming_occupation.py:L13-L16`, `L52-L64`). Le simulateur lit les 93
identifiants réels, répartit des cibles simulées sous plafond par centre ;
Hammamet peut dépasser le plafond standard pour respecter la cible scénarisée
(`producteur_occupation.py:L29-L64`, `L67-L96`).

## E. Stockage et indexation

| Système | Nom exact | Contenu | Écriture | Statut |
|---|---|---|---|---|
| MongoDB | Base `accessflow`, collection `activite_simulation` | Événements de consultation détaillés + `kafka_timestamp`, `ingested_at`; index unique `event_id`. | `insert_one` dans `foreachBatch`; doublon ignoré. | **CONFIRMÉ**, `streaming_activite_simulation.py:L110-L168`. |
| MongoDB | `accessflow.occupation_simulation` | Événements détaillés arrivée/départ d'occupation. | `insert_one`, index unique `event_id`. | **CONFIRMÉ**, `streaming_occupation.py:L49-L64`. |
| Redis | `accessflow:simulation:consultations_total`, hash `...:consultations_par_delegation`, `...:rejets` | Compteurs de consultations, par délégation et rejets. | Spark incrémente seulement après insertion Mongo réussie. | **CONFIRMÉ**, activité `L154-L179`. |
| Redis | hashes `accessflow:occupation:presents`, `accessflow:occupation:centres`, clé `...:rejets` | Présents simulés par délégation/centre, rejets. | Spark occupation utilise `HINCRBY` atomique via Lua. | **CONFIRMÉ**, occupation `L55-L65`. |
| Elasticsearch | `accessflow-activite-simulation-v1` | Agrégats 5 minutes/délégation : source, fenêtre, code, nom, consultations, events, updated_at. | Bulk `update` scripted upsert depuis Spark. | **CONFIRMÉ**, template `activite_simulation_template.json:L1-L22`, job `L181-L205`. |
| Elasticsearch | `accessflow-indicateurs-delegation-v1` | 16 indicateurs territoriaux. | Logstash lit le CSV, `document_id=code`. | **CONFIRMÉ**, Logstash `L77-L83`. |
| Elasticsearch | `accessflow-occupation-simulation-v1` | Snapshots d'occupation par délégation. | Streaming occupation, bulk. | **CONFIRMÉ**, `streaming_occupation.py:L29-L47`, `L65`. |

Conclusion : MongoDB conserve des détails, Elasticsearch des agrégats/snapshots,
Redis des compteurs. Redis ne reçoit pas directement Kafka ou MongoDB : Spark
met les compteurs à jour dans `foreachBatch`.

## F. Architecture Docker et architecture globale

Services confirmés dans `elk/docker-compose.yml` : Elasticsearch 8.17.0
(9201→9200), Kibana 8.17.0 (5602→5601), Logstash 8.17.0, Kafka 3.8.0
(9092→29092), Kafka UI (8085→8080), MongoDB 7 (27018→27017), Redis 7
(6379), Spark/Jupyter (8888), orientation-api (8090). Tous sont sur
`accessflow-net`; les volumes nommés sont ES, Kafka, Mongo ; Spark monte le
projet et orientation-api monte seulement les données nécessaires en lecture
seule (`docker-compose.yml:L1-L173`).

Le simulateur et les jobs Spark ne sont pas des services Compose persistants :
ils sont lancés par `docker compose exec ... spark-submit/python` —
**CONFIRMÉ** (`README.md`, sections C, E et F). Logstash dépend d'Elasticsearch,
Kibana dépend d'Elasticsearch, Kafka UI dépend de Kafka, orientation-api dépend
de Redis. Spark n'a pas de dépendance déclarée.

## G. Informations exactes pour les cinq figures

1. **Modèle territorial** : `Délégation` (code 1551–1566, nom, population,
ratios) 1—0..N `Centre` (centre_id, nom, localité) ; une délégation peut avoir
zéro centre. Ajouter `Géométrie` 1—1 avec `deleg_id/adm_id/hasc_2`. Ne pas
dessiner les 89 coordonnées estimées comme GPS vérifiées.
2. **Événement de consultation** : montrer les 9 champs du schéma D ;
`event_id` est la clé, `delegation_code` une référence vers Délégation ;
`source=simulation` obligatoire. Ne pas présenter l'événement comme un soin réel.
3. **Batch** : XLSX + JSON → Pandas → indicateurs CSV/NDJSON → Logstash →
Elasticsearch → Kibana ; ajouter en parallèle « Spark contrôle le CSV et écrit
un rapport ». Ne pas dessiner Spark→MongoDB.
4. **Streaming** : producteur fictif → Kafka topic → Spark `from_json` /
validation / dédoublonnage → Mongo détails + Redis compteurs + ES agrégats →
Kibana. Ajouter checkpoint et flux de rejets vers compteur Redis.
5. **Architecture globale** : inclure Docker network, services ci-dessus,
volume ES/Kafka/Mongo, Spark/Jupyter, API orientation. Séparer visuellement
réel territorial, simulation et estimation géographique.

## H. Incohérences détectées / écarts conception-implémentation

- **CONFIRMÉ** : le batch Spark ne joint pas les deux sources brutes, n'écrit
  ni MongoDB ni CSV d'indicateurs ; toute phrase affirmant
  « Spark → MongoDB + CSV → Logstash » est erronée.
- **CONFIRMÉ** : le fichier `centres_geo.csv` contient désormais 89 coordonnées
  marquées `estime`, ce qui contredit les anciens documents affirmant qu'aucune
  coordonnée n'a été inventée. Seules 4 sont `verifie_manuel`; les estimées
  sont explicitement des repères de localité et ne sont pas utilisées par
  `proche_centre.py`.
- **PARTIELLEMENT CONFIRMÉ** : les anciens documents disent que le CRS est
  inconnu, mais la carte Leaflet et le test de point utilisent numériquement
  les coordonnées. Le rapport doit conserver la réserve : ce n'est pas une
  confirmation documentaire du CRS.
- **CONFIRMÉ** : aucune carte territoriale Kibana avec géométries de
  délégation n'est prouvée. Les cartes Leaflet de l'API orientation sont une
  visualisation applicative, pas une carte Kibana.
- **À CONFIRMER** : les dashboards Kibana existent d'après scripts, rapports
  et captures ; leur état actuel de chargement exige une session Kibana active.
- **NON TROUVÉ** : source officielle et année des données de population ;
  source officielle/date du JSON des centres ; rétention Kafka explicite.

## I. Informations manquantes à demander à l'équipe

1. URL/source officielle et année de référence du classeur population.
2. Producteur, date et licence du JSON national de centres.
3. Confirmation humaine que CSB-048 et CSB-049 sont deux établissements.
4. Procédure de vérification des coordonnées manuelles Google Maps et une
source institutionnelle préférable.
5. Confirmation documentaire du CRS de la Topology/GeoJSON.
6. Politique Kafka retenue pour rétention/cleanup et nombre de partitions en
production.
7. Export des Saved Objects actuel pour confirmer Data Views/dashboards de
Kibana dans l'environnement de soutenance.

## J. Recommandations pour la version 3 du chapitre 2

- Présenter les données territoriales comme données réelles *présentes dans le
  projet*, sans attribuer une année ou une source officielle non prouvée.
- Nommer Spark Batch « contrôle/recalcul indépendant des indicateurs » et
  représenter Pandas comme producteur du CSV/NDJSON territorial.
- Séparer graphiquement trois niveaux : données territoriales réelles,
  événements de démonstration `source=simulation`, positions estimées/à
  confirmer.
- Indiquer que MongoDB stocke les détails d'événement, Redis les compteurs,
  Elasticsearch les agrégats ; ne pas dire que MongoDB reçoit les agrégats.
- Réserver les mesures de performances, captures exactes et scénarios de panne
  au chapitre 3 (résultats expérimentaux), en gardant au chapitre 2 le modèle
  de conception et les mécanismes.
- Ne pas conclure sur l'accessibilité réelle, la distance routière ou la
  couverture géographique avant données GPS/CRS/capacités validées.
