# AccessFlow — état final vérifié

| Composant | Statut | Preuves et chiffres clés |
|---|---|---|
| Analyse Python/Pandas | vérifié | 16 délégations, 863 172 habitants, 93 centres ; `analyse_nabeul.py` préservé ; résultats dans `results/`. |
| Visualisations Matplotlib | vérifié antérieurement | 5 PNG dans `results/visualisations/`. |
| Géographie | préparé, limites non confirmées | GeoJSON et correspondances conservés ; aucun CRS déclaré, aucune carte de centres ni distance calculée. |
| Elasticsearch indicateurs | vérifié | `accessflow-indicateurs-delegation-v1` : 16 documents ; population 863172 ; centres 93 ; replicas 0. |
| Dashboard Kibana indicateurs | vérifié | 6 panneaux chargés ; `results/captures/dashboard_kibana_accessflow.png`. |
| PySpark batch | vérifié | Rapport `results/spark/rapport_comparaison_spark.txt` : 16/863172/93, 2 NA conservés, écarts ratios 0. |
| Kafka | vérifié | 4 topics AccessFlow créés, 1 partition / réplication 1 chacun. |
| Simulateur | vérifié | `src/simulateur/producteur_consultations.py` ; tous les messages portent `source: simulation`. |
| Spark Structured Streaming | vérifié | `src/streaming/streaming_activite_simulation.py` ; validation schéma, checkpoint, dédoublonnage `event_id`, rejet d’un message invalide. |
| MongoDB simulation | vérifié | Collection `accessflow.activite_simulation` séparée ; 446 documents simulés au contrôle final. |
| Redis simulation | vérifié | Clés `accessflow:simulation:*` et compteur temps réel mis à jour par le streaming. |
| Elasticsearch simulation | vérifié | Index séparé `accessflow-activite-simulation-v1`, agrégats par fenêtre et délégation, replicas 0. |
| Dashboard Kibana simulation | vérifié | 2 panneaux distincts, explicitement libellés Simulation ; capture `results/captures/dashboard_kibana_simulation.png`. |
| Performance et pannes | vérifié | 10/50/200 msg/s ; aucune duplication sur les runs contrôlés ; reprise Spark 15,711 s ; Kafka broker 9,601 s et pipeline 7,997 s. Voir `results/tests/`. |
| Orientation patient (prototype) | vérifié | Voisinage administratif : 16 délégations, 32 paires ; 70 événements fictifs de saturation testés ; API `http://127.0.0.1:8090`, index/collection/clés séparés avec suffixe occupation. |

## Limites à respecter

- Les 93 centres ne sont pas fusionnés avec une éventuelle liste de 115 CSB.
- Aucune coordonnée GPS ni distance n’a été inventée.
- Le CRS des limites administratives n’est pas confirmé ; aucune conclusion
  cartographique ou d’accessibilité géographique ne peut être tirée.
- L’index préexistant `accessflow-activite-rdv-v1` contient 23 documents mais
  ne porte pas de champ `source` : son origine réelle/simulée est indéterminée.
  Il est préservé et séparé de toute simulation.
- Les performances mesurées concernent un prototype mono-machine, mono-broker
  et ne valent pas pour une production distribuée.
- Pour une version réelle de l'orientation, il faut des capacités réelles des
  établissements, des flux réels, les coordonnées GPS vérifiées des centres et
  des temps de trajet routiers. Ces éléments ne sont pas présents ici.
