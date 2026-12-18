# Dépendances et ordre d'exécution — Intégration ERP + Big Data

## Vue d'ensemble : graphe des dépendances

```
COUCHE 1 : FONDATIONS (semaine 1–2)
══════════════════════════════════════════════════════════════════

┌─────────────────────────────────────────────────────────────────┐
│ 1.1 Modèle Équipement (Odoo)                        [1–2 jours] │
│ → Crée modèle sante.equipement (nom, centre, état)              │
│ → Sortie : équipements peuvent être créés                        │
└─────────────────────────────────────────────────────────────────┘
              ↓
┌─────────────────────────────────────────────────────────────────┐
│ 1.2 Timestamps RDV (Odoo)                           [1–2 jours] │
│ → Ajoute heure_arrivee, heure_prise_charge (Datetime)           │
│ → Calcul temps_attente (computed field)                          │
│ → Validation : date_rdv pas passée, doublon détecté              │
│ → Sortie : temps_attente disponible pour calculs                 │
└─────────────────────────────────────────────────────────────────┘
              ↓
┌─────────────────────────────────────────────────────────────────┐
│ 1.3 Capacité Centre (Odoo)                             [1 jour] │
│ → Ajoute champ capacite (Integer, défaut 20)                     │
│ → Migration des 93 centres (fichier CSV)                         │
│ → Sortie : capacite disponible pour calculs affluence            │
└─────────────────────────────────────────────────────────────────┘
              ↓
╔═════════════════════════════════════════════════════════════════╗
║ 1.4 Connecteur Odoo → Kafka async (Odoo + Infra)  [2–3 jours] ║
║ → Crée module odoo_kafka_connector (async, non-bloquant)        ║
║ → Méthodes : envoyer_rdv_cree(), _confirme(), _annule()         ║
║ → Event ID unique pour dédoublonnage                             ║
║ → Try/except : Odoo continue même si Kafka down                  ║
║ → Prérequis : Python kafka-python, config ir.config_parameter  ║
║ → Sortie : connecteur prêt à être utilisé par modèles            ║
╚═════════════════════════════════════════════════════════════════╝
              ↓
┌─────────────────────────────────────────────────────────────────┐
│ 1.5 Intégration RDV → Kafka (Odoo)                  [2 jours]   │
│ Dépend de : 1.2 (timestamps), 1.3 (capacité), 1.4 (connecteur)  │
│ → Sur CREATE Rendez-vous : envoyer_rdv_cree()                   │
│ → Sur WRITE (statut) : envoyer_rdv_confirme() / _annule()       │
│ → Sur WRITE (arrivée/prise_charge) : envoyer_rdv_modifie()      │
│ → Logs : timestamp, event_id, centre_id, delegation_code        │
│ → Test : 10 RDV → vérifier topic `sante.rendezvous.events`     │
│ → Sortie : RDV en temps réel dans Kafka                          │
└─────────────────────────────────────────────────────────────────┘
              ↓
┌─────────────────────────────────────────────────────────────────┐
│ 1.6 Stream Spark temps réel RDV (Big Data)         [2–3 jours] │
│ Dépend de : 1.5 (RDV dans Kafka)                                │
│ → Lire topic `sante.rendezvous.events` (ou équivalent)          │
│ → Schéma : event_id, event_type, rdv_id, centre_id,            │
│            delegation_code, heure_arrivée, heure_prise_charge   │
│            temps_attente_sec, timestamp, source="odoo"           │
│ → Dédoublonnage par event_id (MongoDB comme source de vérité)   │
│ → Sorties :                                                       │
│   • MongoDB : activite_rdv_real (séparé de simulation)           │
│   • Redis : accessflow:rdv:* (compteurs temps réel)              │
│   • Elasticsearch : accessflow-rdv-real-v1 (agrégats)            │
│ → Checkpoint : results/streaming/checkpoints/rdv_real/           │
│ → Test : 50 messages Kafka → vérifier ES + Redis + MongoDB      │
│ → Sortie : affluence temps réel disponible                        │
└─────────────────────────────────────────────────────────────────┘
              ↓
┌─────────────────────────────────────────────────────────────────┐
│ 1.7 API retour affluence (Orientation API)        [1–2 jours]  │
│ Dépend de : 1.6 (stream Spark) + existant (90 centres geo)      │
│ → Route FastAPI : GET /affluence/{delegation_code}              │
│   → Retour : centres avec presents, capacite, occupation %       │
│ → Route : GET /centre/{centre_id}/affluence                     │
│ → Cache Redis 30 sec (clé cache:affluence:{delegation_code})    │
│ → Test : appel direct, vérifier réponse JSON                    │
│ → Sortie : API prête pour widget Odoo                            │
└─────────────────────────────────────────────────────────────────┘
              ↓
┌─────────────────────────────────────────────────────────────────┐
│ 1.8 Widget Odoo affluence temps réel (Odoo)       [1 jour]     │
│ Dépend de : 1.7 (API affluence)                                  │
│ → Sur vue Centre, ajouter bouton "🔄 Actualiser affluence"      │
│ → AJAX call : GET /affluence/{delegation_code}                  │
│ → Afficher : occupation %, temps d'attente estimé, nb_présents  │
│ → Étiquette visible : « ESTIMÉ - données simulation »            │
│ → Sortie : affluence affichée dans Odoo                          │
└─────────────────────────────────────────────────────────────────┘

═══════════════════════════════════════════════════════════════════


COUCHE 2 : ENRICHISSEMENTS ODOO (semaine 2–3)
══════════════════════════════════════════════════════════════════

                   ┌─────────────────────────────────────┐
                   │ 2.1 Rôles + ACL par centre [2 jours]│
                   │ Dépend de : 1.8 (widget fonction)    │
                   │ → Rôle Responsable centre            │
                   │ → Rôle Agent accueil                 │
                   │ → Rôle Direction (lecture)           │
                   │ → Implémenter _check_access_rule()  │
                   └─────────────────────────────────────┘
                         ↓
        ┌────────────────┬─────────────────────────────┐
        ↓                ↓                             ↓
 ┌──────────────┐  ┌──────────────┐    ┌──────────────────┐
 │ 2.2 Dispon.  │  │ 2.3 Services │    │ 2.5 Rapports     │
 │ Personnel    │  │ du Centre    │    │ export           │
 │ [2 jours]    │  │ [1 jour]     │    │ [2 jours]        │
 └──────────────┘  └──────────────┘    └──────────────────┘
        ↓                ↓                     ↓
  Tables horaires   N-N Centre/Service   Builder rapport
   sans chevau-     Export Kafka         CSV/Excel
   chement
                   │
                   └───────────────────────┬─────────────────┐
                                           ↓                 ↓
                              ┌────────────────────────────────────┐
                              │ 2.4 Dashboard Odoo Centre [2 jours]│
                              │ Dépend de : 1.8, 2.1, 2.2, 2.3     │
                              │ → Panneaux : RDV jour              │
                              │ → Occupation personnel             │
                              │ → État équipements                 │
                              │ → Affluence temps réel (widget 1.8)│
                              │ → Menus filtrage                   │
                              └────────────────────────────────────┘

═══════════════════════════════════════════════════════════════════


COUCHE 3 : DASHBOARDS KIBANA (semaine 3–4)
══════════════════════════════════════════════════════════════════

         ┌────────────────────────────────────────────────┐
         │ 3.1 Dashboard RDV réels + simulation  [2 jours]│
         │ Dépend de : 1.6 (stream Spark) + existant (sim)│
         │ → Index : accessflow-rdv-real-v1               │
         │ → Visu : barres, courbe, tableau, camembert    │
         │ → Dashboard : "AccessFlow — Activité Réelle"   │
         └────────────────────────────────────────────────┘
                    ↓
         ┌────────────────────────────────────────────────┐
         │ 3.2 Réel vs Simulation (1 jour)                │
         │ Dépend de : 3.1 + existant dashboard sim       │
         │ → Dashboard : 2 colonnes (réel | simulation)   │
         │ → Mêmes métriques, couleurs différentes        │
         └────────────────────────────────────────────────┘
                    ↓
         ┌────────────────────────────────────────────────┐
         │ 3.3 Kibana → Odoo retour (1 jour)              │
         │ Dépend de : 3.1 (Kibana dashboard complet)     │
         │ → Vue Centre : iframe Kibana filtrée           │
         │ → Lien : « Voir l'activité sur Kibana »        │
         └────────────────────────────────────────────────┘

═══════════════════════════════════════════════════════════════════


COUCHE 4 : TESTS + DÉPLOIEMENT (semaine 4–5)
══════════════════════════════════════════════════════════════════

   ┌────────────────────────────────────────────┐
   │ 4.1 Tests E2E (3 jours)                    │
   │ Dépend de : 3.3 (tout intégré)             │
   │ → Scénario complet : RDV → affluence       │
   │ → Charge : 100 RDV/min × 10 min            │
   │ → Mesures latence, retours                 │
   └────────────────────────────────────────────┘
                    ↓
   ┌────────────────────────────────────────────┐
   │ 4.2 Documentation (2 jours)                │
   │ Dépend de : tout terminé                   │
   │ → README, diagrammes UML/C4                │
   │ → Guide architecture et troubleshooting    │
   └────────────────────────────────────────────┘
                    ↓
   ┌────────────────────────────────────────────┐
   │ 4.3 Déploiement production (2 jours)       │
   │ Dépend de : 4.1 (tests ok) + 4.2 (doc ok) │
   │ → Sauvegarde BD Odoo                       │
   │ → Migration modules                        │
   │ → Vérification stack Docker                │
   │ → Tests production simulée                 │
   └────────────────────────────────────────────┘

═══════════════════════════════════════════════════════════════════
```

## Chemin critique (longest path)

```
START
  ↓
1.1 Équipement (1.5j)
  ↓
1.2 Timestamps (1.5j)
  ↓
1.3 Capacité (1j)
  ↓
1.4 Connecteur Kafka (2.5j) ⭐ CRITICAL
  ↓
1.5 Intégration RDV (2j)
  ↓
1.6 Stream Spark (2.5j) ⭐ CRITICAL
  ↓
1.7 API affluence (1.5j)
  ↓
1.8 Widget Odoo (1j)
  ↓
2.1 Rôles ACL (2j) + 2.4 Dashboard (2j) = parallelizable
  ↓
3.1 Dashboard Kibana (2j) ⭐ CRITICAL
  ↓
3.2 Réel vs Sim (1j)
  ↓
3.3 Kibana → Odoo (1j)
  ↓
4.1 Tests E2E (3j) ⭐ CRITICAL
  ↓
4.2 Documentation (2j)
  ↓
4.3 Déploiement (2j)
  ↓
END

TEMPS CRITIQUE : 1.5 + 1.5 + 1 + 2.5 + 2 + 2.5 + 1.5 + 1 + 2 + 2 + 1 + 1 + 3 + 2 + 2
              = 26.5 jours minimum (chemin critique)
              
TEMPS AVEC PARALLÉLISATION (2.1 + 2.2 + 2.3 + 2.5 durant 2.4)
              ≈ 24–26 jours
```

## Tableau des dépendances précises

| Tâche | ID | Durée | Dépend de | Critique |
|-------|-----|-------|-----------|----------|
| Équipement | 1.1 | 1–2j | — | ⭐ |
| Timestamps RDV | 1.2 | 1–2j | — | ⭐⭐⭐⭐⭐ |
| Capacité Centre | 1.3 | 1j | — | ⭐⭐⭐⭐⭐ |
| Connecteur Kafka | 1.4 | 2–3j | — | ⭐⭐⭐⭐⭐ |
| Intégration RDV Kafka | 1.5 | 2j | 1.2, 1.3, 1.4 | ⭐⭐⭐⭐ |
| Stream Spark réels | 1.6 | 2–3j | 1.5 | ⭐⭐⭐⭐⭐ |
| API affluence | 1.7 | 1–2j | 1.6 | ⭐⭐⭐⭐ |
| Widget Odoo | 1.8 | 1j | 1.7 | ⭐⭐⭐⭐ |
| Rôles ACL | 2.1 | 2j | 1.8 | ⭐⭐⭐ |
| Dispon. Personnel | 2.2 | 2j | — | ⭐⭐ |
| Services Centre | 2.3 | 1j | — | ⭐⭐ |
| Dashboard Odoo | 2.4 | 2j | 1.8, 2.1 | ⭐⭐⭐ |
| Rapports export | 2.5 | 2j | — | ⭐⭐ |
| Dashboard Kibana réels | 3.1 | 2j | 1.6 | ⭐⭐⭐⭐ |
| Comparaison Kibana | 3.2 | 1j | 3.1 | ⭐⭐ |
| Kibana → Odoo | 3.3 | 1j | 3.1 | ⭐⭐ |
| Tests E2E | 4.1 | 3j | 3.3 | ⭐⭐⭐⭐⭐ |
| Documentation | 4.2 | 2j | 4.1 | ⭐⭐⭐ |
| Déploiement | 4.3 | 2j | 4.1, 4.2 | ⭐⭐⭐ |

## Risques identifiés

| Risque | Probabilité | Impact | Mitigation |
|--------|-------------|--------|-----------|
| Latence Kafka > 2s bloque RDV | Moyen | ⭐⭐⭐⭐ | Async + try/except (non-bloquant) |
| Dédoublonnage Spark complexe | Moyen | ⭐⭐⭐ | Tester avec 10K messages |
| Capacités Centre manquantes | Faible | ⭐⭐⭐⭐⭐ | Migration CSV étape 1.3 |
| Kibana instable sous charge | Faible | ⭐⭐ | Tests charges phase 4 |
| ACL non propagée Odoo → Kafka | Moyen | ⭐⭐⭐ | Validation phase 2.1 |
| Désync affluence (cache Redis) | Faible | ⭐⭐ | TTL 30s + manuel refresh |

## Points de décision (gate checks)

```
Gate 1 (après 1.5) : Timestamps RDV en production Odoo ?
  ✓ OUI → continuer 1.6
  ✗ NON → revenir 1.2

Gate 2 (après 1.6) : Stream Spark enrichit ES/Redis/MongoDB ?
  ✓ OUI → continuer 1.7
  ✗ NON → debug Spark / Kafka

Gate 3 (après 3.3) : Tous les dashboards Kibana + lien Odoo OK ?
  ✓ OUI → continuer phase 4
  ✗ NON → revenir 3.1

Gate 4 (après 4.1) : Tests E2E passent (latence < 500ms) ?
  ✓ OUI → production
  ✗ NON → debug + optimise
```

