# Rapport de déploiement ELK — AccessFlow

Date d'exécution : 15 novembre 2026  
Périmètre : indicateurs réels des 16 délégations de Nabeul uniquement.

## Résultat

Le stack ELK AccessFlow est opérationnel dans des conteneurs Docker distincts :

| Service | État vérifié | Adresse locale |
|---|---|---|
| Elasticsearch 8.17.0 | `healthy` | `http://127.0.0.1:9201` |
| Kibana 8.17.0 | disponible (API `/api/status`) | `http://127.0.0.1:5602` |
| Logstash 8.17.0 | pipeline `main` démarré | interne au réseau Docker |

Les ports 9200 et 5601 n'ont pas été utilisés afin de ne pas interférer avec un autre stack Docker déjà présent sur la machine.

## Données et index

Source réellement ingérée par Logstash : `results/geographie/indicateurs_delegations.csv`.

Index Elasticsearch : `accessflow-indicateurs-delegation-v1`  
Template appliqué : `elk/elasticsearch/indicateurs_delegation_template.json`.

Le pipeline conserve les types numériques définis par le template et emploie `code_delegation_population` comme identifiant de document. Les valeurs vides de `population_par_centre` sont retirées du document : elles restent donc absentes / non calculables et ne deviennent jamais zéro.

Contrôles effectués après le dernier redémarrage du pipeline :

| Contrôle | Résultat |
|---|---:|
| Documents Elasticsearch | 16 |
| Codes de délégation uniques | 16 |
| Population agrégée | 863 172 |
| Centres agrégés | 93 |
| Délégations sans centre | 2 |
| Document d'en-tête parasite | absent (`_id=0` retourne 404) |

Ces résultats concordent avec la table statistique source. Aucune donnée géographique, coordonnée GPS ou donnée fictive n'a été ajoutée.

## Pipeline Logstash

Fichier : `elk/logstash/indicateurs_delegations.conf`.

Le pipeline lit le CSV en lecture unique (`mode => read`), utilise les 12 colonnes réellement présentes, convertit les mesures numériques et indexe dans `accessflow-indicateurs-delegation-v1`.

Test réalisé : `docker compose -f elk/docker-compose.yml run --rm logstash -t`  
Résultat : `Configuration OK`.

Correction apportée : lors du premier test, la ligne d'en-tête UTF-8 avec BOM était indexée comme un 17e document. Le pipeline filtre maintenant toute ligne dont le code de délégation n'est pas un code numérique à quatre chiffres. Le contrôle final confirme 16 documents et l'absence de l'identifiant `0`.

Le montage Docker a également été ajusté pour remplacer le pipeline d'exemple de l'image Logstash : seul le pipeline AccessFlow est chargé. Les avertissements de dépréciation internes de Logstash 8.17 ne bloquent pas l'ingestion ; aucune erreur d'indexation n'a été observée.

## Kibana

Vue de données créée : `AccessFlow — Indicateurs Nabeul`  
Identifiant : `accessflow-indicateurs-delegation`  
Motif : `accessflow-indicateurs-delegation-v1`.

Tableau de bord créé : **AccessFlow — Indicateurs territoriaux de Nabeul**  
URL locale : `http://127.0.0.1:5602/app/dashboards#/view/accessflow-nabeul`

Il comporte six panneaux enregistrés :

1. Population par délégation.
2. Centres de santé par délégation.
3. Habitants par centre (les deux délégations sans centre n'ont pas de valeur artificielle).
4. Centres pour 10 000 habitants.
5. Comparaison population / nombre de centres, avec deux échelles distinctes.
6. Tableau récapitulatif des 16 délégations.

Les API Kibana confirment 6 visualisations AccessFlow et 6 panneaux dans le dashboard. Une tentative de capture automatique locale a produit un écran de chargement/blanc dans le navigateur headless ; elle n'est pas considérée comme une capture de résultat valide et ne sert pas de preuve de rendu. La vérification fonctionnelle repose donc sur les API Kibana et Elasticsearch. Une capture manuelle peut être effectuée en ouvrant l'URL ci-dessus dans Docker Desktop ou un navigateur local.

## Préparation des données futures

L'index actuel reste volontairement limité aux indicateurs validés. Pour les futures données réelles, créer des index et pipelines séparés, reliés par des identifiants stables (code de délégation et identifiant officiel d'établissement lorsqu'il sera disponible) :

| Domaine futur | Index conseillé | Champs minimaux réels attendus |
|---|---|---|
| Consultations / activité | `accessflow-activite-centres-v1` | identifiant centre, date, type d'activité, nombre constaté |
| Personnel | `accessflow-personnel-centres-v1` | identifiant centre, date, catégorie, effectif |
| Équipements | `accessflow-equipements-centres-v1` | identifiant centre, date d'inventaire, équipement, quantité / état |
| Capacités | `accessflow-capacites-centres-v1` | identifiant centre, date, capacité mesurée, unité |

Chaque pipeline devra contrôler le schéma, les dates, les identifiants, les doublons et les valeurs manquantes avant indexation. Aucun rapprochement ne doit assimiler les 93 établissements recensés à une éventuelle liste de 115 CSB sans documenter précisément leur périmètre, leur date et leur clé de correspondance.

## Limites

Le déploiement est descriptif. Il ne contient ni coordonnées GPS de centres, ni distances, ni accessibilité géographique. Le CRS des limites administratives restant non confirmé, aucune carte ni couche géospatiale n'a été créée dans Kibana.

