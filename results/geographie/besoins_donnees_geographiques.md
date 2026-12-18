# Données nécessaires pour l'analyse géographique AccessFlow

## Constat sur les fichiers locaux

| Fichier | Informations géographiques exploitables | Limite |
|---|---|---|
| `centres-de-soins-de-sante-de-base.json` | nom de l'établissement, localité, code postal, délégation, secteur | aucune latitude, longitude ou géométrie |
| `Population_Secteur_Age_Sexe_Dynamique.xlsx` | codes et noms de gouvernorat, délégation et secteur, population | aucune géométrie ou coordonnée |
| `Activite_Sante_Nabeul_extrait_rapport.csv` | indicateurs agrégés au gouvernorat | aucune localisation |
| `rdv_service.csv` | nom d'établissement de test (`ETAB1`, `ETAB2`) | aucun identifiant géographique ni coordonnées |

Pour les 93 centres de Nabeul, les cinq clés `nom_etab`, `localite`,
`cod_postal`, `delegation` et `secteur` sont renseignées. Il existe toutefois
un doublon de couple nom/localité : le rapprochement doit donc être contrôlé
manuellement avant toute intégration de coordonnées.

## Données à obtenir

1. Un registre officiel des établissements de santé avec, au minimum :
   identifiant pérenne, nom officiel, type, adresse, localité, code postal,
   délégation, latitude, longitude, système de référence (WGS 84 / EPSG:4326),
   date de mise à jour et source.
2. Une couche polygonale des 16 délégations de Nabeul au format GeoJSON ou
   Shapefile, avec codes administratifs stables pour réaliser les jointures.
3. Si l'analyse doit être fine : une couche polygonale ou des centroïdes des
   secteurs (imadas), liée au code `Code_secteur_D` du fichier population.
4. Pour mesurer un accès routier ultérieurement : un réseau routier routable,
   et idéalement des vitesses ou temps de parcours. Les distances Haversine ne
   mesurent que la distance à vol d'oiseau.

## Sources à privilégier

| Besoin | Source proposée | Avantage | Limite / contrôle requis |
|---|---|---|---|
| Coordonnées des CSB | Ministère de la Santé / Direction régionale de la santé de Nabeul : demander ou rechercher le registre SIG officiel | source la plus autoritative, possibilité d'identifiant et d'adresse | disponibilité et mise à jour non garanties ; contrôler chaque enregistrement |
| Limites des délégations | Portail national `data.gov.tn` : découpage administratif par délégation (GeoJSON) | portail public national ; géométries réutilisables | vérifier licence, date, projection et concordance des noms/codes |
| Limites des délégations et imadas | Ministère de l'Intérieur et code géographique INS | source institutionnelle des unités administratives et des codes | les catalogues de listes ne sont pas nécessairement des couches polygonales ; vérifier le millésime |
| Couche de secours pour les limites | Map Tunisia / OpenStreetMap | GeoJSON disponible et attributs avec codes INS ; utile pour prototype | données communautaires : attribution ODbL obligatoire et validation contre une source officielle |
| Points de centres en secours | OpenStreetMap / requête Overpass, puis validation manuelle contre le registre officiel | peut compléter les établissements absents d'un registre ouvert | couverture, nommage et position non garantis ; ne jamais fusionner automatiquement sur la seule localité |

## Démarche d'intégration proposée

1. Créer un fichier séparé `data/centres_geocodes.csv` ou GeoJSON, sans
   modifier le JSON source. Une ligne doit représenter un établissement et
   contenir les champs de traçabilité ci-dessus.
2. Normaliser les noms puis rapprocher d'abord sur une clé composée de nom,
   localité, code postal et délégation. Isoler les correspondances ambiguës,
   les doublons et les absences pour revue humaine.
3. Valider les coordonnées : numériques, non nulles, latitude entre -90 et 90,
   longitude entre -180 et 180, position située en Tunisie puis dans ou près de
   la délégation attendue. Détecter les paires dupliquées.
4. Joindre les polygones des délégations par code administratif lorsque
   possible, plutôt que par nom seul. Pour les secteurs, utiliser les codes du
   fichier population après vérification de leur millésime.
5. Conserver les champs `source_coordonnees`, `date_verification` et
   `statut_validation`. Seules les coordonnées validées pourront alimenter une
   carte, une distance Haversine ou une analyse de proximité.

## Règles de prudence

- Le centre d'une localité ne doit pas être attribué à tous les établissements
  portant cette localité.
- Un centroïde de délégation ou de secteur ne remplace pas le point réel d'un
  centre ; il peut uniquement servir à une analyse agrégée explicitement
  étiquetée comme telle.
- Une carte de points ne démontre pas l'accessibilité. Celle-ci exige au moins
  des localisations fiables, puis idéalement le réseau routier, les temps de
  parcours et la capacité des établissements.
