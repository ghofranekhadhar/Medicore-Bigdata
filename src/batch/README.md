# Batch PySpark — contrôle des indicateurs

Le script `controle_indicateurs_spark.py` relit exclusivement la table
validée `results/geographie/indicateurs_delegations.csv`. Il vérifie les
totaux, recalcule les ratios dans Spark et conserve les valeurs nulles de
`Population par centre` pour les délégations sans centre.

Depuis la racine du projet, avec la stack Docker démarrée :

```powershell
docker compose -f elk/docker-compose.yml exec -T spark spark-submit `
  /home/jovyan/work/src/batch/controle_indicateurs_spark.py
```

Le rapport généré est `results/spark/rapport_comparaison_spark.txt`.
