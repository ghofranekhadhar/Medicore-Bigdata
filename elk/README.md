# AccessFlow — intégration ELK préparée

Ce dossier prépare l'ingestion des indicateurs validés dans Elasticsearch et
leur exploitation future par Kibana. Il ne lance aucun conteneur, n'installe
aucun logiciel et n'indexe aucune géométrie ou coordonnée.

## État vérifié

- Docker est disponible sur le poste ; Elasticsearch, Logstash et Kibana ne
  sont pas installés localement.
- Le document source d'ingestion est généré dans
  `results/elk/indicateurs_delegations.ndjson` à partir de la table contrôlée.
- La couche administrative et les centres ne sont pas ingérés comme données
  géographiques : le CRS des limites n'est pas confirmé et les CSB n'ont pas
  de coordonnées vérifiées.

## Déploiement à valider avant exécution

Choisir une version unique et compatible d'Elasticsearch, Logstash et Kibana,
un mode de déploiement (Docker local ou Elastic Cloud), les identifiants, TLS
et le mot de passe Elasticsearch. Le pipeline attend les variables
`ELASTICSEARCH_HOSTS`, `ELASTIC_USERNAME` et `ELASTIC_PASSWORD`.

1. Créer le template :
   `PUT _index_template/accessflow-indicateurs-delegation-v1` avec le contenu
   de `elasticsearch/indicateurs_delegation_template.json`.
2. Monter `results/elk/` dans Logstash sous `/data`.
3. Monter `elk/logstash/indicateurs_delegations.conf` sous
   `/usr/share/logstash/pipeline/` puis démarrer Logstash.
4. Vérifier exactement 16 documents dans
   `accessflow-indicateurs-delegation-v1` et les agrégats population=863172,
   centres=93.
5. Créer dans Kibana la data view
   `accessflow-indicateurs-delegation-v1` sans champ temporel, puis suivre
   `kibana/tableaux_de_bord.md`.

Les objets Kibana exportables dépendent de la version Kibana cible ; ils ne
sont volontairement pas fabriqués sans cette version. Les exports/imports de
saved objects sont dépendants de version.

Références :

- https://www.elastic.co/docs/reference/logstash/plugins/plugins-inputs-file
- https://www.elastic.co/docs/reference/logstash/plugins/plugins-outputs-elasticsearch
- https://www.elastic.co/docs/explore-analyze/find-and-organize/saved-objects

## Nouvelle architecture

La configuration unique `elk/docker-compose.yml` conserve ELK et ajoute Kafka,
MongoDB, Redis et un environnement Spark/Jupyter. Tous les ports publiés sont
liés à `127.0.0.1` ; ils ne sont donc pas exposés au réseau local.

| Service | Rôle | Port hôte | Port interne | Limite mémoire |
|---|---|---:|---:|---:|
| Elasticsearch | Index des indicateurs validés | 9201 | 9200 | 1 Go |
| Kibana | Dashboard des indicateurs | 5602 | 5601 | 1 Go |
| Logstash | Ingestion CSV vers Elasticsearch | aucun | 5044 / 9600 | 512 Mo |
| Kafka | Broker KRaft mono-nœud | 9092 | 9092 / 9093 / 29092 | 768 Mo |
| Kafka UI | Administration visuelle du broker | 8085 | 8080 | 256 Mo |
| MongoDB | Stockage documentaire futur | 27018 | 27017 | 512 Mo |
| Redis | Cache et état de streaming futur | 6379 | 6379 | 128 Mo |
| Spark/Jupyter | Batch et streaming futurs | 8888 | 8888 | 1,5 Go |

Le réseau Docker commun est `accessflow-net`. Les volumes nommés
`accessflow-es-data`, `accessflow-kafka-data` et `accessflow-mongodb-data`
assurent respectivement la persistance Elasticsearch, Kafka et MongoDB. Le projet est monté dans Spark sous
`/home/jovyan/work` : les répertoires `data/`, `results/` et `src/` y sont
accessibles.

Avant un lancement, copier `.env.example` vers `.env` et changer le token
Jupyter. Le fichier `.env` n'est pas versionné. Les variables `.env`
décrivent les valeurs prévues ; la configuration actuelle conserve des valeurs
par défaut explicites.

```powershell
Copy-Item .env.example .env
# Modifier ensuite JUPYTER_TOKEN dans .env.
```

Validation de la configuration, sans démarrer de conteneur :

```powershell
docker compose -f .\elk\docker-compose.yml config
```

Lancement complet, seulement lorsque Docker Desktop est démarré :

```powershell
docker compose --env-file .env -f elk/docker-compose.yml up -d
```

Arrêt sans supprimer les volumes nommés :

```powershell
docker compose -f .\elk\docker-compose.yml down
```

## Restauration de l'ELK après perte de données

Les commandes ci-dessous reprennent uniquement les commandes explicitement
présentes dans `results/elk/rapport_deploiement_elk.md`. Lorsqu'une commande
de restauration n'y est pas écrite, elle est laissée à compléter.

1. Application du template Elasticsearch : **à compléter**.
   Le rapport identifie le fichier
   `elk/elasticsearch/indicateurs_delegation_template.json`, mais ne contient
   pas la commande d'application du template.
2. Relance de Logstash : **à compléter**.
   Le rapport contient uniquement ce test réel de configuration :

   ```powershell
   docker compose -f elk/docker-compose.yml run --rm logstash -t
   ```

3. Exécution de `elk/kibana/create_accessflow_dashboard.ps1` : **à compléter**.
   Le rapport confirme l'existence du script mais ne contient pas sa commande
   d'exécution.
4. Vérification : **à compléter** pour les commandes HTTP exactes. Le résultat
   attendu documenté dans le rapport est : 16 documents, 863172 habitants et
   93 centres.
