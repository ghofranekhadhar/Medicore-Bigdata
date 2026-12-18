# AccessFlow — résultats des tests de performance et de reprise

Tous les événements ci-dessous sont explicitement fictifs (`source: simulation`)
et sont stockés séparément des données existantes.

## Performance

| Niveau | Messages | Débit observé producteur | Insertions MongoDB | Doublons | Latence moyenne MongoDB |
|---|---:|---:|---:|---:|---:|
| 1 | 20 | 9,994 msg/s | 20 | 0 | 5 573,75 ms |
| 2 | 50 | 49,963 msg/s | 50 | 0 | 5 547,12 ms |
| 3 | 200 | 199,843 msg/s | 200 | 0 | 5 883,06 ms |

La latence mesure l'écart entre `event_time` et `ingested_at` dans MongoDB. Elle
inclut la cadence des micro-batches Spark (2 s) et le coût du job local.

## Reprise après arrêt du job Spark

- Lot avant arrêt : 20 événements ; lot pendant arrêt : 20 événements.
- Après relance sur le même checkpoint : les 20 événements en attente ont été
  intégrés ; les deux lots totalisent 40 documents et aucun doublon.
- RTO mesuré : **15 711,18 ms**.
- Preuve : `rto_reprise_spark.json`.

## Reprise après redémarrage Kafka

- Broker Kafka redevenu `healthy` : **9 601,28 ms**.
- Lot post-redémarrage : 20 événements, 20 documents MongoDB, aucun doublon.
- RTO de chaîne mesuré depuis l'émission du lot après le broker healthy jusqu'à
  l'intégration complète : **7 997,05 ms**.
- Preuves : `rto_reprise_kafka_broker.json`,
  `rto_reprise_kafka_pipeline.json` et
  `producteur_reprise_kafka_apres.json`.

## Limites

Ces tests sont effectués sur un seul ordinateur, avec Kafka mono-broker et
Spark local. Ils démontrent la reprise technique du prototype ; ils ne
représentent pas une capacité de production ni une tolérance aux pannes
multi-nœuds.
