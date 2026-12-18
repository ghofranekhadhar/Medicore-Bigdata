# Spécification : Formules Affluence et Attente

**Date** : 2026-12-16  
**Auteur** : Audit ERP+BD  
**Statut** : À valider avant implémentation

---

## 1. Données sources

### De Odoo (temps réel)
- RDV avec `heure_arrivee`, `heure_prise_charge` → Kafka `sante.rendezvous.events`
- Centre : `accessflow_centre_id` (CSB-001, etc.), `delegation_id`
- Champ absent dans Odoo actuellement : **capacité** du centre

### De Big Data (Spark + Redis)
- Compteurs Redis `accessflow:rdv:*`
- Index Elasticsearch `accessflow-rdv-real-v1`
- MongoDB `activite_rdv_real`

---

## 2. Métriques Affluence

### **Définis (non-NA)**

#### `nb_en_attente` (Patients en attente — affluence)
```
Formule : COUNT(RDV avec heure_arrivee remplie ET heure_prise_charge = NULL ET statut != 'annule')
          DANS une fenêtre temporelle (ex: fenêtre 5 min)

Sources :
  - Spark stream agrège par centre, fenêtre 5 min
  - Redis : clé accessflow:rdv:en_attente:{centre_id} = entier

Exemple :
  Centre CSB-001 : 3 patients en attente (arrivés, pas encore pris en charge, non annulés)
  
Sortie Odoo : "3 patients en attente"

Un patient SORT du compteur quand :
  • heure_prise_charge est remplie (event 'prise_charge' envoyé)
  OU
  • statut devient 'annule' (event 'annulation' envoyé)
```

#### `nb_completes` (Rendez-vous complétés)
```
Formule : COUNT(RDV avec heure_arrivee ET heure_prise_charge remplis)
          DANS la journée

Exemple :
  Centre CSB-001, jour J : 45 patients complétés
```

### **Pas d'affluence affichée si donnée manque (NA)**

#### Capacité manquante → occupation % = NA
```
Si Centre.capacite = NULL ou 0 :
  occupation_pct = "NA" (affichage)
  Ne pas diviser par 0 !
```

#### Pas de positions GPS → distance = NA
```
Si Centre.latitude/longitude manquent :
  distance = "NA"
  Ne pas calculer
```

---

## 3. Métriques Attente

### **Définis (non-NA)**

#### `attente_min` (Temps d'attente estimé par délégation)
```
Formule :
  - Lire des RDV complétés dans la DERNIÈRE HEURE :
    attente_i = heure_prise_charge_i - heure_arrivee_i
  
  - Calculer la MÉDIANE ou MOYENNE des attente_i
    attente_estimee = MEDIAN([ attente_1, attente_2, ... attente_N ])
    
  - Arrondir à l'entier le plus proche
  - Minimum 1 minute (jamais 0)

Sources :
  - Spark stream agrège par fenêtre 15 min
  - Redis : clé accessflow:rdv:attente_median:{delegation_code} = entier (min)
  - Elasticsearch : index `accessflow-rdv-real-v1`, agrégat `percentiles` sur champ temps_attente

Exemple :
  Délégation 1234 (Nabeul centre) :
  - RDV complétés dernière heure : [5, 8, 12, 7, 9] min
  - Médiane = 8 min
  - Affiche : « Attente estimée : 8 min »
```

### **NA si donnée manque**

#### Pas de RDV avec timestamps complets → attente = NA
```
Si aucun RDV avec (heure_arrivee AND heure_prise_charge) dans la fenêtre :
  attente_estimee = "NA"
  
Raison : Données insuffisantes pour estimer
```

#### Centre sans délégation → attente = NA
```
Si Centre.delegation_id = NULL :
  attente_estimee = "NA"
```

---

## 4. Affichage Odoo (widget Centre)

### Sur la fiche Centre, afficher :

```
┌─────────────────────────────────────┐
│ AFFLUENCE ET ATTENTE (en temps réel)│
├─────────────────────────────────────┤
│ Centre : CSB-001 NABEUL             │
│                                      │
│ ➜ Présents : 3 / 20 places          │
│ ➜ Occupation : 15%                  │
│ ➜ Attente estimée : 8 min           │
│                                      │
│ ⚠ Données estimées et actualisées   │
│   toutes les 5 minutes              │
│                                      │
│ [🔄 Actualiser]  [ℹ Plus d'info]    │
└─────────────────────────────────────┘
```

### Format d'affichage

| Métrique | Si données OK | Si données manquent |
|----------|---------------|---------------------|
| Présents | "5 patients" | "— (données indisponibles)" |
| En attente | "3 patients en attente" | "— (données indisponibles)" |
| Occupation % | "25%" | "NA" |
| Attente | "8 min" | "NA (données insuffisantes)" |
| Capacité | Afficher capacité | "Capacité non renseignée" |

---

## 5. Flux Odoo → Kafka → Spark → Affichage

```
Odoo (agent accueil) :
  1. Crée RDV (date_rdv = 2026-12-16 10:00)
     → Event 'creation' envoyé à Kafka
  
  2. Modifie RDV, ajoute heure_arrivee = 2026-12-16 10:05
     → Event 'arrivee' envoyé à Kafka
     → Redis :+ 1 à accessflow:rdv:presents:CSB-001
  
  3. Modifie RDV, ajoute heure_prise_charge = 2026-12-16 10:13
     → Event 'prise_charge' envoyé à Kafka
     → Redis :- 1 à accessflow:rdv:presents:CSB-001
     → Calcul temps_attente = 10:13 - 10:05 = 8 min
     → Redis: Recalculer MEDIAN attente dernière heure

Spark streaming (toutes les 30 sec) :
  Lire events Kafka depuis sante.rendezvous.events (source="odoo")
  Agrégation par centre, fenêtre 5 min :
    - Comptage présents (heure_arrivee NOT NULL, heure_prise_charge IS NULL)
    - Moyenne/MEDIAN temps_attente dernière heure
  Écrire MongoDB + Redis + Elasticsearch

Odoo (widget Centre) :
  AJAX refresh toutes les 30 sec :
    GET /api/centre/{centre_id}/affluence
    → Lire Redis :
        - accessflow:rdv:presents:CSB-001
        - accessflow:rdv:capacite:CSB-001 (optionnel)
        - accessflow:rdv:attente_median:1234 (par délégation)
    → Calculer occupation = presents / capacite * 100 (ou NA)
    → Afficher widget
```

---

## 6. Données manquantes = NA (jamais 0)

| Champ | Si NULL ou pas d'données | Affichage |
|-------|--------------------------|-----------|
| Centre.capacite | Oui | "— (capacité non renseignée)" |
| Centre.delegation_id | Oui | "— (attente indisponible)" |
| RDV.heure_arrivee | Oui (aucun RDV) | "— (données insuffisantes)" |
| RDV.temps_attente calculé | Affichage "attente_min" | "— (calcul en cours)" |
| Redis key manquante | Redis.GET() = None | "— (en attente de données)" |

**Règle d'or** : Si une donnée manque, afficher "NA" ou "—", JAMAIS afficher 0, diviser par 0, ou inventer une valeur.

---

## 7. Validation avant codage

✅ **À valider par utilisateur** :

1. Formule attente = MEDIAN(temps_attente dernière heure) : OK ?
2. Fenêtre Spark = 5 min pour affluence, 15 min pour attente : OK ?
3. Widget Odoo refresh toutes les 30 sec : OK ?
4. Affichage "NA" si données manquent : OK ?
5. Capacité Centre nécessaire pour calcul occupation % : À ajouter dans Odoo ?

**Statut** : EN ATTENTE DE VALIDATION

---

## 8. Prochaines étapes

1. ✅ Tests 2 champs RDV (heure_arrivee, heure_prise_charge) → **À faire maintenant**
2. ⏳ Modifier Spark pour stream flux réel Odoo (non simulation)
3. ⏳ Créer/modifier widget Odoo affluence
4. ⏳ Tests E2E RDV → Kafka → Spark → Odoo
