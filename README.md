# AccessFlow — Big Data Santé, Nabeul

AccessFlow étudie descriptivement les indicateurs territoriaux de santé des
16 délégations du gouvernorat de Nabeul : **863 172 habitants** et **93 centres
recensés**. Les ratios non calculables restent `NA` : ils ne sont jamais
remplacés par zéro.

Les données de consultations de démonstration sont fictives et isolées par le
champ `source: simulation`, un topic Kafka, une collection MongoDB, des clés
Redis et un index Elasticsearch propres. Elles ne sont pas des données réelles
de soins.

## Prérequis

- Docker Desktop démarré ;
- PowerShell ouvert à la racine du projet ;
- ports locaux : Elasticsearch 9201, Kibana 5602, Kafka 9092, Kafka UI 8085,
  MongoDB AccessFlow 27018, Redis 6379, Jupyter 8888.

## A — démarrer la stack

```powershell
docker compose -f elk/docker-compose.yml up -d
docker compose -f elk/docker-compose.yml ps
```

Interfaces : Elasticsearch `http://127.0.0.1:9201`, Kibana
`http://127.0.0.1:5602`, Kafka UI `http://127.0.0.1:8085`, Jupyter
`http://127.0.0.1:8888`, prototype patient `http://127.0.0.1:8090`.

## Module Orientation patient (prototype simulé)

Ce module ne contient aucune donnée de soin réelle en temps réel. Il combine
le nombre réel de centres par délégation et le voisinage administratif issu des
limites disponibles avec des événements explicitement marqués
`source: simulation`. La proximité ne signifie ni GPS, ni distance, ni temps
de trajet. El Mida et Takelsa ont une capacité nulle, car elles ont zéro centre
recensé, et sont toujours orientées vers une voisine disponible.

Démo de deux minutes :

```powershell
# 1. Créer le topic une seule fois
docker compose -f elk/docker-compose.yml exec -T kafka /opt/kafka/bin/kafka-topics.sh `
  --bootstrap-server kafka:9092 --create --if-not-exists --topic accessflow.occupation.v1 --partitions 1 --replication-factor 1
# 2. Lancer le streaming (dans une seconde console)
docker compose -f elk/docker-compose.yml exec -T spark spark-submit `
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0 `
  /home/jovyan/work/src/streaming/streaming_occupation.py
# 3. Émettre un scénario fictif de saturation d'Hammamet
docker compose -f elk/docker-compose.yml exec -T spark python `
  /home/jovyan/work/src/simulateur/producteur_occupation.py `
  --duration 4 --rate 20 --scenario saturation-hammamet
```

Ouvrir ensuite `http://127.0.0.1:8090` ou le dashboard Kibana
`AccessFlow — Orientation patient (simulation)`. Les tests du moteur sont
dans `tests/test_recommandation_orientation.py` et s'exécutent dans le
conteneur `orientation-api` :

```powershell
docker compose -f elk/docker-compose.yml exec -T orientation-api sh -lc `
  'PYTHONPATH=/work python -m pytest -q /work/tests/test_recommandation_orientation.py'
```

## B — vérifier les indicateurs validés

```powershell
curl.exe "http://127.0.0.1:9201/accessflow-indicateurs-delegation-v1/_count"
```

Attendu : 16 documents. Les sommes attendues sont 863172 habitants et 93
centres. Le dashboard historique est dans Kibana sous
`AccessFlow — Indicateurs territoriaux de Nabeul`.

## C — exécuter le batch PySpark

```powershell
docker compose -f elk/docker-compose.yml exec -T spark spark-submit `
  /home/jovyan/work/src/batch/controle_indicateurs_spark.py
```

Preuve : `results/spark/rapport_comparaison_spark.txt`.

## D — vérifier ou créer les topics Kafka

```powershell
docker compose -f elk/docker-compose.yml exec -T kafka `
  /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --list
```

Topics AccessFlow : `accessflow.indicateurs.v1`, `accessflow.activite.v1`,
`accessflow.personnel.v1`, `accessflow.equipements.v1`.

## E — produire des consultations simulées

```powershell
docker compose -f elk/docker-compose.yml exec -T spark python `
  /home/jovyan/work/src/simulateur/producteur_consultations.py `
  --count 100 --rate 20 --run-id sim-manuel-001
```

Le producteur lit les 16 délégations validées et ajoute
`source: simulation` à chaque message.

## F — lancer le streaming de données RÉELLES Odoo

```powershell
docker compose -f elk/docker-compose.yml exec -T spark spark-submit \
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0 \
  /home/jovyan/work/src/streaming/streaming_rdv_odoo.py \
  --max-seconds 60
```

Le job lit depuis topic `sante.rendezvous.events` (source="odoo"), maintient l'état par rdv_id,
dédoublonne event_id, calcule par centre l'affluence (patients en attente) et l'attente médiane,
puis écrit dans Redis avec clés `accessflow:rdv:real:*` (séparées de la simulation).

## G — lancer le streaming de simulation (inchangé)

```powershell
docker compose -f elk/docker-compose.yml exec -T spark spark-submit `
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0 `
  /home/jovyan/work/src/streaming/streaming_activite_simulation.py `
  --max-seconds 60
```

Le job valide le schéma, écrit dans MongoDB `accessflow.activite_simulation`,
met à jour Redis `accessflow:simulation:*`, agrège dans
`accessflow-activite-simulation-v1` et conserve son checkpoint sous
`results/streaming/checkpoints/`.

## G — lancer le streaming de simulation (inchangé)

```powershell
docker compose -f elk/docker-compose.yml exec -T spark spark-submit \
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0 \
  /home/jovyan/work/src/streaming/streaming_activite_simulation.py \
  --max-seconds 60
```

## H — consulter les visualisations

- Indicateurs territoriaux réels disponibles :
  `AccessFlow — Indicateurs territoriaux de Nabeul` ;
- démonstration fictive : `AccessFlow — Activité simulée`.

La seconde ne doit jamais être interprétée comme une activité réelle.

## H — arrêter la stack sans supprimer les données

```powershell
docker compose -f elk/docker-compose.yml down
```

Ne pas utiliser `down -v` : les volumes contiennent les données persistantes.

## Preuves principales

- Batch : `results/spark/rapport_comparaison_spark.txt` ;
- tests : `results/tests/resultats_performance.csv` et
  `results/tests/resume_tests.md` ;
- captures Kibana : `results/captures/` ;
- journal de reprise : `PROGRESSION.md` ;
- état final : `ETAT_FINAL.md`.
