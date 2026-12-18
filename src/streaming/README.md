# Consommateur rendez-vous Kafka → Elasticsearch

## Dépendances

Installer les versions reproduites dans `requirements.txt` :

```powershell
python -m pip install -r src/streaming/requirements.txt
```

`kafka_to_elasticsearch.py` lit les agrégats anonymisés du topic
`sante.rendezvous.agreges` avec le groupe fixe
`accessflow-rdv-elasticsearch-v1` et les indexe dans
`accessflow-activite-rdv-v1`.

Chaque message doit contenir exactement : `date`, `centre_id`,
`delegation_code`, `service`, `statut`, `type_evenement`, `nombre`. Le centre
est contrôlé contre `results/geographie/centres_reference.csv`. Les messages
invalides ou contenant tout champ supplémentaire sont rejetés dans
`results/streaming/kafka_to_elasticsearch_errors.ndjson`, sous une forme sans
contenu de message ni donnée personnelle.

Depuis Windows, avec Elasticsearch sur `127.0.0.1:9201` et Kafka sur
`127.0.0.1:9092` :

```powershell
python src/streaming/kafka_to_elasticsearch.py
```

Pour un test isolé :

```powershell
python src/streaming/kafka_to_elasticsearch.py --topic sante.test.agreges --group-id accessflow-rdv-test-v1 --index accessflow-activite-rdv-test --max-messages 10
```

Le document Elasticsearch utilise `_id = date|centre_id|service|statut`, donc
la réception répétée du même agrégat remplace le document existant.

## Dashboard Kibana

Importer `elk/kibana/accessflow_activite_rdv_saved_objects.ndjson` dans
**Stack Management → Saved Objects → Import**, puis ouvrir
**AccessFlow - Activité des rendez-vous**. L'export crée sa data view dédiée
`accessflow-activite-rdv-v1` avec `date` comme champ temporel. Il n'utilise
aucune carte ni donnée géographique.
