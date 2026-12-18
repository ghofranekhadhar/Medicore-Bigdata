# Simulateur Kafka AccessFlow

`producteur_consultations.py` émet uniquement des consultations fictives vers
`accessflow.activite.v1`. Chaque message contient explicitement
`"source": "simulation"`, un identifiant déterministe par exécution et un code
parmi les 16 délégations de référence.

Exemple depuis la racine, après démarrage de la stack :

```powershell
docker compose -f elk/docker-compose.yml exec -T spark python \
  /home/jovyan/work/src/simulateur/producteur_consultations.py \
  --count 100 --rate 10
```

Le compte rendu de la dernière exécution est écrit dans
`results/simulation/dernier_envoi.json`.
