# AUDIT ERP ODOO 17 + BIG DATA SANTÉ NABEUL

**Date** : 2026-12-16  
**Projet** : Intégration ERP Odoo 17 (module `sante`) et Big Data (Kafka, Spark, Elasticsearch)  
**Gouvernorat** : Nabeul (93 centres, 16 délégations, 863 172 habitants)

---

## 1. ARBORESCENCE ET RÔLES

### 1.1 ERP ODOO 17 (chemin : `f:\Projets ODOO+ERP\Odoo\addons\sante`)

```
sante/
├── __init__.py
├── __manifest__.py                     # Dépendances : Kafka, service Odoo
├── models/
│   ├── centre.py                       # Centre de santé (93 registrés)
│   ├── delegation.py                   # Délégation (16 zones admin)
│   ├── personnel.py                    # Personnel du centre
│   ├── rendezvous.py                   # Rendez-vous patient (Kafka export)
│   ├── service.py                      # Service médical
│   └── __init__.py
├── views/
│   ├── centre_views.xml                # Form + List Centre
│   ├── personnel_views.xml             # Form + List Personnel
│   └── rendezvous_views.xml            # Form + List Rendez-vous
├── data/
│   ├── ir_cron.xml                     # Tâche CRON export Kafka (jour-1)
│   ├── sante.delegation.csv            # 16 délégations (données initiales)
│   └── sante.service.csv               # Services (données initiales)
└── security/
    └── ir.model.access.csv             # ACL par modèle
```

**État** : Module complet, Odoo 17.0, dépendance `base`, service Windows `odoo-server-17.0` sur `odoo17_tp1`.

### 1.2 BIG DATA (chemin : `F:\Projets ODOO+ERP\Big Data\BigData_sante`)

```
BigData_sante/
├── config/                             # Paramètres Kafka/Spark/DB
│   ├── orientation_parametres.json    # Capacités (8 places/centre), vitesse (40 km/h)
│   └── scenario_affluence.json        # Scénarios simulation
├── data/
│   └── geographie/
│       ├── centres_reference.csv       # 93 centres du référentiel CSB-001..CSB-093
│       ├── centres_geo.csv             # Positions : 4 vérifiées, 89 estimées
│       ├── voisinage_delegations.csv   # Graphe administratif (32 paires)
│       └── delegations_nabeul.geojson  # Limites territoriales
├── src/
│   ├── batch/
│   │   └── controle_indicateurs_spark.py        # Validation batch PySpark
│   ├── simulateur/
│   │   ├── producteur_consultations.py          # Génère événements fictifs Kafka
│   │   └── producteur_occupation.py             # Génère affluence fictive
│   ├── streaming/
│   │   ├── streaming_activite_simulation.py     # Spark SQL + MongoDB + Elasticsearch
│   │   ├── streaming_occupation.py              # Occupation par délégation
│   │   └── reconcilier_redis.py                 # Synchronisation compteurs
│   └── orientation/
│       ├── api.py                              # Service HTTP port 8090
│       ├── proche_centre.py                    # Logique recommandation (distance, attente)
│       ├── recommandation.py                   # Routage délégation-vers-délégation
│       ├── calcul_voisinage.py                 # Graphe administratif
│       ├── geocoder_centres.py                 # Géocodage Nominatim/Overpass
│       ├── fusionner_centres_manuel.py         # Fusion positions vérifiées
│       └── calcul_temps_trajet.py              # Temps trajet par pairs chefs-lieux
├── elk/
│   ├── docker-compose.yml              # Stack complète : ES 8.15, Kibana 8.15, Kafka 3.8
│   ├── elasticsearch/                  # Templates + indexes
│   ├── kibana/                         # Dashboards + visualisations
│   └── logstash/                       # (non utilisé actuellement)
├── tests/                              # Tests unitaires (39+ réussis)
├── results/                            # Résultats batch, streaming, captures
├── ETAT_FINAL.md                       # Preuves d'exécution (16 délégations, 93 centres validés)
├── PROGRESSION.md                      # Journal détaillé de chaque étape
└── README.md                           # Guide démarrage A à Z
```

**État** : Stack complète testée, 7 étapes achevées, performances mesurées, orientation patient prototype fonctionnel.

---

## 2. QU'EST-CE QUI FONCTIONNE / CASSÉ / INCOMPLET

| Domaine | Composant | Statut | Détails |
|---------|-----------|--------|---------|
| **ERP — ODOO 17** | Module `sante` | ✓ **Fonctionnel** | 5 modèles, ACL, vues FORM/LIST |
| | Centre | ✓ Complet | nom, ville, horaires, accessflow_centre_id, delegation_id |
| | Rendez-vous | ✓ Partiel | nom_patient, centre_id, service_id, date_rdv, statut (attente/confirme/annule) |
| | | ⚠️ **Manque** | heure_arrivée, heure_prise_charge, temps_attente, doublon détecté, date passée interdite |
| | Personnel | ✓ Partiel | nom, prénom, fonction, téléphone, centre_id |
| | | ⚠️ **Manque** | disponibilités horaires, chevauchement horaire détecté, qualifications |
| | Délégation | ✓ Complet | name, code_population, deleg_id, adm_id, hasc, centre_ids (1-N) |
| | Service | ✓ Complet | code, name |
| | Équipements | ✗ **Absent** | (Besoin demandé) : nom, centre, état (disponible/panne/maintenance) |
| | Rôles / ACL | ✓ Basique | ACL existe, mais droits par centre **non implémentés** |
| | Dashboard ERP | ✗ **Absent** | (Besoin demandé) : rendez-vous, fréquentation, occupation personnel, état équipements |
| | Rapports | ✗ **Absent** | (Besoin demandé) : export CSV/Excel par centre/période |
| **BIG DATA — KAFK** | Topics | ✓ 4 créés | `accessflow.indicateurs.v1`, `activite.v1`, `personnel.v1`, `equipements.v1` |
| | | ✓ + Simulation | `accessflow.activite.v1` + `accessflow.occupation.v1` |
| | Producteurs | ✓ Simulation | `producteur_consultations.py`, `producteur_occupation.py` (fictifs, source="simulation") |
| | | ⚠️ **Manque** | Producteur **Odoo → Kafka** pour événements réels (création RDV, confirmation, annulation) |
| **BIG DATA — SPARK** | Batch | ✓ Validé | Lecture CSV → ES (16 délégations, 863172 habitants, 93 centres) |
| | Streaming | ✓ Validé | Validation schéma, dédoublonnage event_id, MongoDB + Redis + ES |
| | | ✓ Occupation | Occupation simulée par délégation, refonte `top_hits` appliquée |
| | | ⚠️ **Manque** | Stream Odoo → Spark pour événements réels (arrivée patient, prise en charge, etc.) |
| **BIG DATA — BASES** | Elasticsearch | ✓ 10 index | Indicateurs, activité sim, occupation sim, voisinage, positions |
| | Kibana | ✓ 1 dashboard | Vue d'ensemble (16 panneaux : réels + simulation) + 2 anciennes |
| | | ⚠️ Partiel | Dashboard réels OK, simulation OK, orientation OK ; **Manque : lien vers Odoo** |
| | MongoDB | ✓ Bases | Collections `activite_simulation`, `occupation_simulation` |
| | Redis | ✓ Compteurs | Clés `accessflow:simulation:*`, `accessflow:occupation:*` |
| **Orientation patient** | Prototype HTTP API | ✓ Validé | 30 tests passés, positions 4 vérifiées + 89 estimées, recommandation délégation + centre |
| | | ✓ Carte Leaflet | Position GPS, map interactive, centres géolocalisés |
| | | ✓ Tableau affluence | Délégations, centres, distances estimées, attente calculée, statut |
| | | ⚠️ **Lien Odoo** | API isolée, pas de synchronisation bidirectionnelle Odoo ↔ Big Data |

---

## 3. TABLEAU EXIGENCES vs RÉALITÉ

| # | Exigence (CAHIER DES CHARGES) | État | Lien Big Data | Priorité |
|---|------|------|---|---|
| **ERP CENTRES** |
| 1 | Adresse complète (rue, code postal) | ✗ Absent | Optionnel | Moyenne |
| 2 | Téléphone du centre | ✗ Absent | Optionnel | Moyenne |
| 3 | Horaires d'ouverture | ✓ Partiel (champ horaires texte) | Optionnel | Basse |
| 4 | Services offerts (relation N-N) | ✗ Absent | ✓ Utile (export Kafka) | Haute |
| 5 | Capacité (nb places/lits) | ✗ Absent | ✓ Critique (calcul attente) | **CRITIQUE** |
| 6 | Latitude / Longitude | ✓ Partial (89 estimées) | ✓ Critique (recommandation spatiale) | **CRITIQUE** |
| 7 | Source position (GPS/estimated/Google) | ✓ Existant (niveau_confiance) | ✓ Important | Haute |
| 8 | Identifiant CSB-xxx | ✓ Complet (93 validés) | ✓ Clé de réconciliation | **CRITIQUE** |
| **ERP RENDEZ-VOUS** |
| 9 | Création avec validation (pas date passée) | ✗ Absent | ✓ Important | Haute |
| 10 | Doublon détecté (même patient, centre, heure) | ✗ Absent | ✓ Important | Haute |
| 11 | Modification statut (boutons : attendre → confirmer → annuler) | ✓ Partiel (dropdown) | ✓ Critique | Haute |
| 12 | Heure d'arrivée (timestamp) | ✗ Absent | ✓ Critique | **CRITIQUE** |
| 13 | Heure de prise en charge (timestamp) | ✗ Absent | ✓ Critique | **CRITIQUE** |
| 14 | Temps d'attente calculé (prise_charge - arrivée) | ✗ Absent | ✓ Critique (Kafka + attente affichée orientation) | **CRITIQUE** |
| 15 | Vue liste avec filtres | ✓ Basique | ✓ Important | Moyenne |
| 16 | Vue calendrier | ✗ Absent | Optionnel | Moyenne |
| **ERP PERSONNEL** |
| 17 | Infos professionnelles (spécialité, diplômes) | ✗ Absent | Optionnel | Basse |
| 18 | Disponibilités (créneaux par jour) | ✗ Absent | ✓ Important | Moyenne |
| 19 | Horaires sans chevauchement | ✗ Absent | ✓ Important | Moyenne |
| 20 | Exporter vers Kafka (nouveau personnel) | ✗ Absent | ✓ Critique | Haute |
| **ERP ÉQUIPEMENTS** |
| 21 | Model Équipement (nom, centre, état) | ✗ Absent | ✓ Critique | **CRITIQUE** |
| 22 | États (disponible/panne/maintenance) | ✗ Absent | ✓ Critique | **CRITIQUE** |
| 23 | Exporter vers Kafka | ✗ Absent | ✓ Critique | **CRITIQUE** |
| **ERP RÔLES** |
| 24 | Rôle Administrateur (tous les droits) | ✓ Basique | Optionnel | Basse |
| 25 | Rôle Responsable centre (droits par centre) | ✗ Absent | ✓ Important | Haute |
| 26 | Rôle Agent d'accueil (créer RDV, modifier arrivée) | ✗ Absent | ✓ Important | Haute |
| 27 | Rôle Direction (lecture rapports) | ✗ Absent | ✓ Important | Moyenne |
| **ERP DASHBOARDS** |
| 28 | Tableau rendez-vous du jour | ✗ Absent | ✓ Important | Haute |
| 29 | Fréquentation (nb rdv, nb patients uniques) | ✗ Absent | ✓ Important | Haute |
| 30 | Attente moyenne par centre | ✗ Absent | ✓ Critique | **CRITIQUE** |
| 31 | Occupation personnel en temps réel | ✗ Absent | ✓ Critique (calcul orientation) | **CRITIQUE** |
| 32 | État équipements | ✗ Absent | ✓ Important | Haute |
| **ERP RAPPORTS** |
| 33 | Export CSV/Excel par centre et période | ✗ Absent | Optionnel | Moyenne |
| **LIAISON ODOO ↔ BIG DATA** |
| 34 | Clé commune CSB-xxx et code_delegation | ✓ Existant | ✓ Critique | **CRITIQUE** |
| 35 | Positions GPS réutilisées (pas recalculées) | ✓ Existant (centres_geo.csv) | ✓ Important | Haute |
| 36 | Odoo → Kafka : événements RDV (création, confirmation, annulation) | ✗ Absent | ✓ **Critique** | **CRITIQUE** |
| 37 | Odoo → Kafka : heure_arrivée, heure_prise_charge (événements) | ✗ Absent | ✓ Critique | **CRITIQUE** |
| 38 | Odoo → Kafka : personnel (nouveau/modifié) | ✗ Absent | ✓ Important | Haute |
| 39 | Odoo → Kafka : équipements (état) | ✗ Absent | ✓ Critique | **CRITIQUE** |
| 40 | Spark : calcul affluence, attente estimée, saturation | ✓ Partiel (simulation) | ✓ Critique | **CRITIQUE** |
| 41 | Retour Odoo (via Redis/API) : affluence, attente, centres proches | ✗ Absent | ✓ **Critique** | **CRITIQUE** |
| 42 | Kibana : dashboards complétées avec données Odoo | ⚠️ Partiel (simulation) | ✓ Critique | **CRITIQUE** |
| 43 | Odoo fonctionne si Big Data arrêté (graceful degradation) | ✓ Kafka async, try/except | ✓ Important | Haute |
| 44 | Pas de nom/info patient en Kafka/NoSQL | ✓ Existant | ✓ **Critique** | **CRITIQUE** |
| 45 | Données simulées étiquetées "SIMULÉ" / "estimé" | ✓ Existant | ✓ Important | Haute |

---

## 4. RÉSUMÉ EXIGENCES PAR ÉTAT

| Catégorie | Existe | Partiel | Absent | % Réalisé |
|-----------|--------|---------|--------|-----------|
| **ERP Centres** | 2 | 1 | 5 | 29 % |
| **ERP Rendez-vous** | 2 | 1 | 5 | 29 % |
| **ERP Personnel** | 1 | 0 | 3 | 25 % |
| **ERP Équipements** | 0 | 0 | 3 | 0 % |
| **ERP Rôles** | 1 | 0 | 3 | 25 % |
| **ERP Dashboards** | 0 | 0 | 5 | 0 % |
| **ERP Rapports** | 0 | 0 | 1 | 0 % |
| **Liaison ERP ↔ BD** | 3 | 1 | 8 | 25 % |
| **TOTAL** | 9 | 3 | 33 | **27 %** |

**Conclusion** : Projet **27 % réalisé**. Les briques de base existent (ERP 5 modèles, BD stack complète, Kafka topics, Spark streaming, Kibana), mais la **liaison ERP ↔ Big Data** est quasi-absente.

---

## 5. PLAN D'AMÉLIORATION PAR PRIORITÉ

### PHASE 1 : FONDATIONS CRITIQUES (semaine 1–2)
> Établir la chaîne de bout en bout : événement Odoo → Kafka → Spark → Redis/Odoo

#### 1.1 — Modèle Équipement dans Odoo (1–2 jours)
- [ ] Créer modèle `sante.equipement` (nom, centre_id, état, date_modif)
- [ ] États : `disponible`, `panne`, `maintenance`
- [ ] Vue FORM/LIST
- [ ] Tests CRUD

#### 1.2 — Enrichir Rendez-vous avec timestamps critiques (1–2 jours)
- [ ] Ajouter champs : `heure_arrivee`, `heure_prise_charge` (Datetime)
- [ ] Calculer et afficher `temps_attente` (computed field, en minutes)
- [ ] Contrainte : `date_rdv` pas passée
- [ ] Validation doublon : même centre + heure ± 30 min

#### 1.3 — Capacité du Centre (1 jour)
- [ ] Ajouter champ `capacite` (Integer, défaut 20)
- [ ] Lier avec calcul affluence Spark
- [ ] Migration des 93 centres (fichier CSV)

#### 1.4 — Connecteur Odoo → Kafka v1 (2–3 jours)
- [ ] Créer module `odoo_kafka_connector` (base, indépendant de `sante`)
- [ ] Connecteur Kafka async (non-bloquant)
- [ ] Méthodes : `envoyer_rdv_cree()`, `envoyer_rdv_confirme()`, `envoyer_rdv_annule()`, `envoyer_equipement()`
- [ ] Chaque événement : `event_id` unique, `timestamp`, `source: "odoo"`
- [ ] Configuration par `ir.config_parameter` (bootstrap servers, topic)
- [ ] Try/except : Odoo continue même si Kafka down

#### 1.5 — Intégration Kafka dans le modèle Rendez-vous (2 jours)
- [ ] Sur CREATE : appeler `envoyer_rdv_cree()`
- [ ] Sur WRITE (statut) : appeler `envoyer_rdv_confirme()` ou `_annule()`
- [ ] Sur WRITE (arrivée/prise_charge) : appeler `envoyer_rdv_modifie()`
- [ ] Logs structurés (timestamp, event_id, centre_id, delegation_code)
- [ ] Test : créer 10 RDV → vérifier Kafka topic

#### 1.6 — Stream Spark : flux temps réel Odoo (2–3 jours)
- [ ] Créer `src/streaming/streaming_rdv_odoo.py`
- [ ] Lire depuis topic `sante.rendezvous.events` (ou `accessflow.rdv.odoo.v1`)
- [ ] Schéma : event_id, event_type, rdv_id, centre_id, delegation_code, heure_arrivée, heure_prise_charge, temps_attente_sec, timestamp, source
- [ ] Dédoublonnage par event_id
- [ ] Sorties :
  - MongoDB `activite_rdv_real` (séparé de simulation)
  - Redis `accessflow:rdv:*` (compteurs temps réel)
  - Elasticsearch `accessflow-rdv-real-v1` (agrégats par fenêtre / centre / statut)
- [ ] Checkpoint séparé de simulation (`results/streaming/checkpoints/rdv_real/`)
- [ ] Test : 50 messages Kafka → vérifier ES + Redis + MongoDB

#### 1.7 — API retour vers Odoo (1–2 jours)
- [ ] Route FastAPI : `GET /affluence/{delegation_code}`
- [ ] Retour : `{délégation, centres: [{centre_id, presents, capacite, occupation_pct, attente_min_estimee}]}`
- [ ] Route : `GET /centre/{centre_id}/affluence`
- [ ] Cache Redis 30 sec (clé `cache:affluence:{delegation_code}`)
- [ ] Test : appeler depuis Odoo (Python requests)

#### 1.8 — Widget Odoo : Affluence en temps réel sur Centre (1 jour)
- [ ] Sur vue Centre, ajouter bouton "🔄 Actualiser affluence"
- [ ] Au clic : appel API `/affluence/{delegation_code}` via AJAX
- [ ] Afficher : occupation %, temps d'attente estimé, nombre présents / capacité
- [ ] Étiquette : « RealTime simulé / données estimées »

---

### PHASE 2 : ENRICHISSEMENTS ODOO (semaine 2–3)

#### 2.1 — Rôles et ACL par centre (2 jours)
- [ ] Rôle `Responsable centre` : droits CRUD pour son centre seulement
- [ ] Rôle `Agent accueil` : créer/modifier RDV + heure arrivée/prise charge
- [ ] Rôle `Direction` : lire rapports, dashboards (aucun droit création)
- [ ] Implémenter `_check_access_rule()` sur Centre

#### 2.2 — Disponibilités Personnel (2 jours)
- [ ] Modèle `sante.personnel_horaire` (personnel_id, jour_semaine, heure_debut, heure_fin)
- [ ] Validation : pas de chevauchement pour même personnel
- [ ] Vue FORM : tableau horaires par personne
- [ ] Export Kafka nouveau personnel

#### 2.3 — Services du Centre (1 jour)
- [ ] Relation N-N : Centre ↔ Service
- [ ] Vue : checklist services dans Centre FORM
- [ ] Export Kafka : centre_id + services_codes

#### 2.4 — Tableau de bord Centre (2 jours)
- [ ] Créer vue `sante.centre.dashboard`
- [ ] Panneaux : RDV jour, occupation personnel, état équipements, affluence temps réel
- [ ] Menus : filtre par centre (Responsable) ou vue globale (Direction)

#### 2.5 — Rapports export CSV/Excel (2 jours)
- [ ] Report Builder : RDV par centre, période, statut
- [ ] Columns : date, patient, service, heure_arrivée, heure_prise_charge, temps_attente
- [ ] Export : CSV via `report_py` ou `py3o`

---

### PHASE 3 : DASHBOARDS KIBANA (semaine 3–4)

#### 3.1 — Dashboard RDV Réels dans Kibana (2 jours)
- [ ] Data View : `accessflow-rdv-real-data-view`
- [ ] Visualisations :
  - Barres : RDV par centre (jour courant)
  - Courbe : temps d'attente moyen par fenêtre 1h
  - Tableau : centre, nb présents, capacité, occupation %
  - Camembert : statut (en_attente, confirme, annule)
- [ ] Dashboard : `AccessFlow — Activité Réelle`

#### 3.2 — Dashboard comparaison Réel vs Simulation (1 jour)
- [ ] 2 colonnes : gauche = réel, droite = simulation
- [ ] Mêmes métriques, couleurs différentes

#### 3.3 — Kibana → Odoo (retour dashboards) (1 jour)
- [ ] Sur vue Centre, iframe Kibana dashboard (filtre par centre_id)
- [ ] Ou lien : « Voir l'activité sur Kibana »

---

### PHASE 4 : TESTS ET DÉPLOIEMENT (semaine 4–5)

#### 4.1 — Tests d'intégration E2E (3 jours)
- [ ] Scénario : créer RDV → vérifier Kafka → Spark → ES/Redis → Odoo widget
- [ ] Charge : 100 RDV/min pendant 10 min
- [ ] Mesures : latence Odoo→Kafka, Kafka→Spark, affichage dans widget

#### 4.2 — Documentation et démonstration (2 jours)
- [ ] README.md ERP + Big Data (architecture, déploiement, troubleshooting)
- [ ] Diagrammes UML et C4
- [ ] Scénario démo 10–15 min (créer centre, ajouter personnel, planifier RDV, voir affluence)

#### 4.3 — Déploiement et rollout (2 jours)
- [ ] Sauvegarde BD Odoo
- [ ] Migrate modules (Équipement, timestamps RDV, etc.)
- [ ] Stack Docker Big Data vérifiée
- [ ] Tests en production simulée

---

## 6. DÉPENDANCES ET BLOCAGES

### Blocages identifiés

1. **Capacité Centre** : sans elle, l'équation `attente_estimee = files_attente / capacite * temps_moyen` est impossible → **BLOQUER Phase 1.3**
2. **Timestamps RDV** (arrivée, prise charge) : critique pour calcul temps d'attente → **BLOQUER Phase 1.2**
3. **Connecteur Kafka async** : si synchrone, risque d'arrêt Odoo → **BLOQUER Phase 1.4**
4. **event_id unique** : pour dédoublonnage Spark → **BLOQUER Phase 1.4**
5. **Équipements** : besoin pour compléter Kibana dashboard → **BLOQUER Phase 1.1**

### Dépendances internes

```
1.1 Équipement 
  ↓ (alimente Kafka)
1.4 Connecteur Kafka
  ← 1.2 Timestamps RDV (arrivée, prise_charge)
  ← 1.3 Capacité
  ↓ (envoie événements)
1.6 Stream Spark RDV réels
  ↓ (calcule affluence, attente)
1.7 API retour Odoo
  ↓ (alimente widget)
1.8 Widget Odoo
  ← 2.1 ACL par centre

2.4 Dashboard Odoo (utilise affluence temps réel)
  ← 1.8 Widget

3.1 Kibana RDV réels
  ← 1.6 Stream Spark
```

---

## 7. RESSOURCES DISPONIBLES

| Ressource | Chemin | Statut |
|-----------|--------|--------|
| ERP Odoo 17 | `f:\Projets ODOO+ERP\Odoo\addons\sante` | ✓ Service Windows `odoo-server-17.0` sur base `odoo17_tp1` |
| Big Data stack | `F:\Projets ODOO+ERP\Big Data\BigData_sante` | ✓ Docker Compose, tous les services actifs, volumes persistants |
| Kafka bootstrap | localhost:9092 | ✓ 3 brokers, 4 topics AccessFlow + 1 topic `sante.rendezvous.agreges` |
| Elasticsearch | localhost:9201 | ✓ 10 index, replicas 0 |
| Kibana | localhost:5602 | ✓ 3 dashboards, 10+ visualisations |
| MongoDB | localhost:27018 | ✓ Données simulation + occupation |
| Redis | localhost:6379 | ✓ Compteurs temps réel |
| API Orientation | localhost:8090 | ✓ 30 tests passés, positions 93 centres |
| PySpark | Conteneur Spark (docker) | ✓ 3.5.0, Hadoop 3.4.0 |

---

## 8. CONCLUSION AUDIT

### Points forts
- ✓ ERP Odoo 17 structure claire, 5 modèles validés
- ✓ Big Data stack production-ready, 7 étapes testées
- ✓ Kafka, Spark, Elasticsearch, Kibana opérationnels
- ✓ Orientation patient prototype fonctionnel
- ✓ 93 centres validés (CSB-001 à CSB-093), 16 délégations
- ✓ Positions : 4 vérifiées (Google Maps), 89 estimées (localités)
- ✓ Pas de données patient en Kafka/NoSQL

### Points faibles
- ✗ Lien ERP ↔ Big Data quasi-absent (27 % réalisé)
- ✗ Événements Odoo → Kafka non implémentés
- ✗ Affichage affluence/attente en temps réel absent
- ✗ Rôles et ACL par centre non implémentés
- ✗ Équipements : modèle absent
- ✗ Timestamps RDV (arrivée, prise_charge) absents
- ✗ Dashboard Odoo absent

### Coût estimé de réalisation
- **Phase 1 (Fondations)** : 15–20 jours (~50 h)
- **Phase 2 (Enrichissements ERP)** : 10–15 jours (~40 h)
- **Phase 3 (Kibana)** : 5–8 jours (~20 h)
- **Phase 4 (Tests + déploiement)** : 7–10 jours (~30 h)
- **TOTAL** : 37–53 jours (~140–160 h)

### Livrables attendus
1. Code ERP + Big Data intégrés
2. Tests d'intégration E2E
3. README, diagrammes UML/C4, guide architecture
4. Scenario démo 10–15 min (vidéo ou démonstration en direct)
5. Kibana dashboards complets (réel + simulation)

---

## ✅ AUDIT COMPLÉTÉ

**À valider avant de passer à PHASE 1 (implémentation)**

