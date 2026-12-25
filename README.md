# AccessFlow — Big Data Santé, Nabeul

AccessFlow est une plateforme Big Data dédiée à l'analyse descriptive des indicateurs territoriaux de santé dans les 16 délégations du gouvernorat de Nabeul.

Le projet s'appuie sur une population de **863 172 habitants** et **93 centres de santé recensés**. Les ratios qui ne peuvent pas être calculés à partir des données disponibles sont représentés par `NA`, et non par zéro.

Les données territoriales et les événements simulés sont clairement distingués. Les consultations utilisées pour les démonstrations sont fictives et identifiées par le champ `source: simulation`. Elles sont isolées dans des topics Kafka, une collection MongoDB, des clés Redis et un index Elasticsearch dédiés. Elles ne représentent pas des données réelles de soins.

## 1. Prérequis

- Docker Desktop démarré ;
- PowerShell ouvert à la racine du projet ;
- les ports locaux suivants disponibles :

| Service | Port |
|---|---:|
| Elasticsearch | 9201 |
| Kibana | 5602 |
| Kafka | 9092 |
| Kafka UI | 8085 |
| MongoDB AccessFlow | 27018 |
| Redis | 6379 |
| Jupyter | 8888 |
| Prototype d'orientation patient | 8090 |

## 2. Démarrer la plateforme

Démarrer les services :

```powershell
docker compose -f elk/docker-compose.yml up -d
```

Vérifier leur état :

```powershell
docker compose -f elk/docker-compose.yml ps
```

### Interfaces disponibles

- Elasticsearch : http://127.0.0.1:9201
- Kibana : http://127.0.0.1:5602
- Kafka UI : http://127.0.0.1:8085
- Jupyter : http://127.0.0.1:8888
- Prototype d'orientation patient : http://127.0.0.1:8090

## 3. Prototype d'orientation patient

Ce module expérimental combine le nombre recensé de centres par délégation, le voisinage administratif disponible et des événements explicitement identifiés comme simulés.

Il ne fournit ni géolocalisation GPS, ni calcul de distance, ni estimation du temps de trajet. Les recommandations reposent sur le voisinage administratif et la disponibilité définie dans le prototype.

El Mida et Takelsa disposent d'une capacité nulle dans le modèle, car aucun centre n'y est recensé dans les données utilisées. Elles sont donc orientées vers une délégation voisine disposant d'une capacité disponible.

### Démonstration en deux minutes

**Étape 1 — Créer le topic Kafka**

Cette commande peut être exécutée plusieurs fois sans créer de doublon :

```powershell
docker compose -f elk/docker-compose.yml exec -T kafka /opt/kafka/bin/kafka-topics.sh `
  --bootstrap-server kafka:9092 `
  --create --if-not-exists `
  --topic accessflow.occupation.v1 `
  --partitions 1 `
  --replication-factor 1
```

**Étape 2 — Lancer le streaming**

Dans une deuxième console PowerShell :

```powershell
docker compose -f elk/docker-compose.yml exec -T spark spark-submit `
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0 `
  /home/jovyan/work/src/streaming/streaming_occupation.py
```

**Étape 3 — Générer un scénario fictif de saturation à Hammamet**

Dans une troisième console :

```powershell
docker compose -f elk/docker-compose.yml exec -T spark python `
  /home/jovyan/work/src/simulateur/producteur_occupation.py `
  --duration 4 --rate 20 --scenario saturation-hammamet
```

**Étape 4 — Consulter les résultats**

Ouvrir le prototype sur http://127.0.0.1:8090 ou consulter dans Kibana le tableau de bord `AccessFlow — Orientation patient (simulation)`.

### Tests du moteur d'orientation

Les tests sont disponibles dans `tests/test_recommandation_orientation.py`. Pour les exécuter dans le conteneur `orientation-api` :

```powershell
docker compose -f elk/docker-compose.yml exec -T orientation-api sh -lc `
  'PYTHONPATH=/work python -m pytest -q /work/tests/test_recommandation_orientation.py'
```

## 4. Vérifier les indicateurs territoriaux

Consulter le nombre de documents indexés dans Elasticsearch :

```powershell
curl.exe "http://127.0.0.1:9201/accessflow-indicateurs-delegation-v1/_count"
```

**Résultats attendus :**

- 16 documents, correspondant aux 16 délégations ;
- 863 172 habitants au total ;
- 93 centres de santé recensés.

Le tableau de bord correspondant dans Kibana est `AccessFlow — Indicateurs territoriaux de Nabeul`.

## 5. Exécuter le traitement batch avec PySpark

Lancer le contrôle des indicateurs :

```powershell
docker compose -f elk/docker-compose.yml exec -T spark spark-submit `
  /home/jovyan/work/src/batch/controle_indicateurs_spark.py
```

Le rapport de comparaison est disponible dans :

`results/spark/rapport_comparaison_spark.txt`

## 6. Vérifier les topics Kafka

Lister les topics disponibles :

```powershell
docker compose -f elk/docker-compose.yml exec -T kafka `
  /opt/kafka/bin/kafka-topics.sh `
  --bootstrap-server kafka:9092 --list
```

Les topics AccessFlow utilisés pour les différents domaines sont :

- `accessflow.indicateurs.v1`
- `accessflow.activite.v1`
- `accessflow.personnel.v1`
- `accessflow.equipements.v1`

Le topic `accessflow.occupation.v1` est utilisé par la démonstration d'orientation patient.

## 7. Générer des consultations simulées

Pour produire 100 événements fictifs :

```powershell
docker compose -f elk/docker-compose.yml exec -T spark python `
  /home/jovyan/work/src/simulateur/producteur_consultations.py `
  --count 100 --rate 20 --run-id sim-manuel-001
```

Le producteur utilise les 16 délégations validées et ajoute le champ `source: simulation` à chaque événement.

Ces données servent uniquement aux tests et aux démonstrations.

## 8. Traiter les événements de rendez-vous provenant d'Odoo

Le job suivant traite les événements provenant du topic Kafka `sante.rendezvous.events` :

```powershell
docker compose -f elk/docker-compose.yml exec -T spark spark-submit `
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0 `
  /home/jovyan/work/src/streaming/streaming_rdv_odoo.py `
  --max-seconds 60
```

Selon son implémentation, le job maintient l'état des rendez-vous à partir de `rdv_id`, déduplique les événements avec `event_id`, calcule des indicateurs par centre — notamment les patients en attente et l'attente médiane — puis écrit les résultats dans Redis avec des clés préfixées par `accessflow:rdv:real:`.

Ce traitement concerne les événements provenant d'Odoo. Leur disponibilité dépend de la présence des événements dans le topic Kafka et du fonctionnement de la source.

## 9. Exécuter le streaming d'activité simulée

Lancer le traitement des événements fictifs :

```powershell
docker compose -f elk/docker-compose.yml exec -T spark spark-submit `
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0 `
  /home/jovyan/work/src/streaming/streaming_activite_simulation.py `
  --max-seconds 60
```

Le job valide le schéma des événements, écrit les données dans la collection MongoDB `accessflow.activite_simulation`, met à jour les clés Redis `accessflow:simulation:*` et agrège les résultats dans l'index Elasticsearch `accessflow-activite-simulation-v1`.

Le checkpoint du traitement est conservé dans `results/streaming/checkpoints/`.

## 10. Consulter les tableaux de bord

Deux tableaux de bord permettent de distinguer les données territoriales des démonstrations simulées :

- **AccessFlow — Indicateurs territoriaux de Nabeul :** consultation des indicateurs territoriaux disponibles ;
- **AccessFlow — Activité simulée :** visualisation des événements fictifs et des résultats de leur traitement.

Les résultats de simulation ne doivent pas être interprétés comme une activité réelle des centres de santé.

## 11. Arrêter la plateforme

Pour arrêter les services sans supprimer les données persistantes :

```powershell
docker compose -f elk/docker-compose.yml down
```

**Important :** ne pas utiliser `docker compose down -v` si les volumes doivent être conservés, car cette option supprime également les volumes associés au projet.

## 12. Fichiers de référence et résultats

| Fichier ou dossier | Contenu |
|---|---|
| `results/spark/rapport_comparaison_spark.txt` | Rapport du traitement batch |
| `results/tests/resultats_performance.csv` | Résultats des tests de performance |
| `results/tests/resume_tests.md` | Synthèse des tests |
| `results/captures/` | Captures des visualisations |
| `PROGRESSION.md` | Journal de suivi du projet |
| `ETAT_FINAL.md` | État final documenté du projet |

## Projet complémentaire

**MediCore ERP** est le module de gestion des centres de santé développé avec Odoo 17. AccessFlow complète ce projet par le traitement et l'analyse des données.

[Consulter le dépôt MediCore ERP](https://github.com/ghofranekhadhar/Medicore-ERP)

## Auteures

Ghofrane Khadhar et Nour Garali
