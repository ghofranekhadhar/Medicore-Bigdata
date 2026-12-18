# Préparation ELK — AccessFlow (proposition, sans installation)

## Audit des données existantes

| Fichier | Format / volume | Usage ELK proposé | Observation de qualité |
|---|---:|---|---|
| `data/Population_Secteur_Age_Sexe_Dynamique.xlsx` | Excel, 70 721 lignes nationales ; 3 434 pour Nabeul | source de détail population à préparer en CSV/NDJSON avant ingestion | 16 codes de délégation, 101 codes secteur pour Nabeul ; aucune géométrie |
| `data/centres-de-soins-de-sante-de-base.json` | JSON, 1 442 centres ; 93 Nabeul | index des centres | champs complets pour les 93 lignes Nabeul, aucune coordonnée |
| `data/Activite_Sante_Nabeul_extrait_rapport.csv` | CSV, 24 lignes | index activité sanitaire | séparateur réel : `;`, et non `,` |
| `data/rdv_service.csv` | CSV, 16 lignes | index rendez-vous, seulement après rapprochement des établissements | `ETAB1`/`ETAB2` ne correspondent pas aux noms du registre des centres : aucune jointure automatique |
| `results/classement_*.csv` | 3 CSV de 16 lignes | index des classements ou documents imbriqués dans l’index indicateurs | mêmes indicateurs répétés ; seul `Rang` varie selon le fichier |
| `data/geographie/correspondance_delegations.csv` | CSV, 16 lignes | table de référence administrative, pas un index obligatoire | jointure confirmée par codes 1551–1566 / 51–66 |
| `data/geographie/delegations_nabeul.geojson` | GeoJSON, 16 entités | exclu à ce stade | CRS source non confirmé : ne pas indexer comme `geo_shape` |

Il n'existe pas, à ce jour, de fichier consolidé `indicateurs_nabeul.csv` dans
`results/`. Les trois classements peuvent néanmoins être utilisés comme sources
temporaires, à condition de ne pas ingérer les mêmes indicateurs trois fois.

## Modèle logique Elasticsearch proposé

Préfixe commun : `accessflow-` ; versionner les mappings, par exemple `-v1`.
Les documents sont liés par `code_delegation_population` (entier, 1551–1566),
qui est la clé de référence. Les noms servent seulement à l'affichage et à la
recherche.

| Index | Granularité / identifiant recommandé | Champs et types principaux |
|---|---|---|
| `accessflow-population-delegation-v1` | une délégation ; ID = code de délégation | `code_delegation` `integer`, `delegation` `keyword` + sous-champ `text`, `gouvernorat` `keyword`, `population_totale` `long` |
| `accessflow-population-secteur-v1` (optionnel) | secteur × sexe × classe d’âge ; ID déterministe des codes source | `code_secteur_d` `integer`, `code_delegation` `integer`, `id_sexe` `integer`, `classe_age` `keyword`, `population` `long` |
| `accessflow-centres-sante-v1` | établissement ; ID seulement si un identifiant stable est fourni ultérieurement | `nom_etab` `keyword` + `text`, `lib_structure` `keyword`, `gouvernorat` `keyword`, `delegation` `keyword`, `localite` `keyword`, `cod_postal` `keyword`, `secteur` `integer` |
| `accessflow-indicateurs-delegation-v1` | une délégation ; ID = code de délégation | population et centres `long`, ratios et pourcentages `double`, `rang_nombre_centres`, `rang_population_par_centre`, `rang_centres_10000` `integer` avec valeur absente pour les rangs non calculables |
| `accessflow-activite-sante-v1` | activité × année × niveau de soins ; ID déterministe recommandé | `gouvernorat` `keyword`, `annee` `integer`, `activite` `keyword`, `niveau_de_soins` `keyword`, `nombre` `long`, `unite` `keyword`, provenance `keyword` |
| `accessflow-rendez-vous-v1` (isolé) | `_id` existant | `service` `keyword`, `dmc_min` `integer`, heures `keyword`, `nom_etab_source` `keyword` ; aucune relation centre tant que `ETAB1`/`ETAB2` ne sont pas résolus |

Ne pas mapper `Population par centre` à zéro : pour El Mida et Takelsa, le
champ doit être absent ou `null`. Le taux `Centres pour 10 000 habitants` est,
lui, exactement `0.0` et peut être indexé. Aucun champ `geo_point` ni
`geo_shape` n'est proposé.

## Préparation Logstash proposée

Avant exécution, produire un export tabulaire consolidé et contrôlé des
indicateurs avec la clé de code. Cette préparation est nécessaire car les CSV
de classement ne contiennent pas de code administratif et se recouvrent.

Pipeline conceptuel :

1. Lire le JSON des centres avec l'input `file` et codec `json`; filtrer
   `gouvernorat == NABEUL`, nettoyer seulement les espaces/casse pour les
   contrôles, et écrire vers l'index centres. Ajouter une étiquette de source.
2. Lire le CSV d'activité avec l'input `file`, le codec `plain`, puis le filtre
   `csv { separator => ";" }`; convertir `annee` et `nombre` en entiers.
3. Lire les exports des indicateurs/classements uniquement après consolidation.
   Convertir les champs numériques et préserver l'absence de ratio/rang ;
   affecter l'index cible par `[@metadata][target_index]`.
4. Employer un `document_id` fondé sur les clés métier stables pour rendre les
   relances idempotentes. Configurer un index template explicite avant le
   premier chargement afin d'éviter le mapping dynamique ambigu.
5. Envoyer les documents invalides vers une Dead Letter Queue ou un fichier de
   rejet. L'output Elasticsearch peut placer les erreurs de mapping 400/404 en
   DLQ lorsqu'elle est activée.

Contrôles à automatiser avant indexation : encodage UTF-8, nombre de lignes,
16 codes de délégation attendus, population totale 863172, total de centres
93, nombres non négatifs, unicité des IDs, et liste des valeurs nulles
attendues. Aucun enrichissement géographique ni jointure sur le seul nom ne
doit être fait.

## Tableaux de bord Kibana proposés

- Barres horizontales : population par délégation.
- Barres horizontales : nombre de centres par délégation, avec filtre sur zéro.
- Barres : centres pour 10 000 habitants, tri décroissant.
- Tableau : les trois rangs et indicateurs par délégation ; afficher `—` pour
  les rangs non calculables.
- Nuage de points : population totale en X, nombre de centres en Y, nom de
  délégation en infobulle.
- Filtres de tableau de bord : délégation, année et niveau de soins pour les
  données d'activité sanitaire.

Ces visualisations restent quantitatives : elles ne prouvent pas
l'accessibilité géographique, qui ne sera étudiée qu'après validation de
coordonnées et du CRS.

## Décision et prérequis de la phase suivante

Cette étape ne crée ni configuration Logstash exécutable, ni index, ni compte,
ni installation. Avant déploiement, valider : version cible Elastic, mode
local ou Elastic Cloud, stratégie d'authentification/TLS, version des mappings,
et format de l'export consolidé des indicateurs.

Références :

- [Filtre CSV Logstash](https://www.elastic.co/docs/reference/logstash/plugins/plugins-filters-csv)
- [Output Elasticsearch Logstash](https://www.elastic.co/docs/reference/logstash/plugins/plugins-outputs-elasticsearch)
