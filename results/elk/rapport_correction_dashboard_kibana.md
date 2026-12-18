# Correction du dashboard Kibana AccessFlow

Date : 15 novembre 2026  
Dashboard conservé : **AccessFlow — Indicateurs territoriaux de Nabeul**  
URL locale : `http://127.0.0.1:5602/app/dashboards#/view/accessflow-nabeul`

## Diagnostic

La Data View existe dans Kibana :

| Propriété | Valeur |
|---|---|
| Nom de l'index | `accessflow-indicateurs-delegation-v1` |
| Nom affiché | `AccessFlow — Indicateurs Nabeul` |
| ID réel retourné par l'API Kibana | `accessflow-indicateurs-delegation` |

Les six visualisations avaient bien une entrée `references` avec cet ID, mais leur attribut `kibanaSavedObjectMeta.searchSourceJSON` ne contenait pas `indexRefName`.

Kibana ne pouvait donc pas associer la référence enregistrée à son `SearchSource`. L'expression `esaggs` appelait `indexPatternLoad` sans l'argument `id`, ce qui produisait exactement l'erreur :

```
missing argument: [esaggs] > [indexPatternLoad] > indexPatternLoad requires the "id" argument
```

## Correction appliquée

Le script `elk/kibana/create_accessflow_dashboard.ps1` a été rendu réutilisable :

1. Il recherche d'abord la Data View par son titre exact.
2. Il réutilise l'ID effectivement renvoyé par Kibana ; il ne déduit jamais l'ID depuis le nom de l'index.
3. Il crée la Data View seulement si elle est absente.
4. Pour chaque visualisation, il écrit le `searchSourceJSON` suivant :

```json
{
  "indexRefName": "kibanaSavedObjectMeta.searchSourceJSON.index",
  "query": {"query": "", "language": "kuery"},
  "filter": []
}
```

5. Cette clé est reliée à la référence sauvegardée qui porte l'ID de la Data View.

Les six objets existants ont été mis à jour avec leurs mêmes identifiants, leurs mêmes titres et le dashboard existant a été conservé. Aucun index n'a été supprimé et aucune donnée n'a été réimportée.

## Vérifications finales

| Visualisation | Référence Data View valide |
|---|---|
| Population par délégation | oui |
| Centres de santé par délégation | oui |
| Habitants par centre | oui |
| Centres pour 10 000 habitants | oui |
| Comparaison population et centres | oui |
| Tableau récapitulatif des délégations | oui |

Le contrôle des objets enregistrés confirme `6/6` visualisations avec :

- `indexRefName = kibanaSavedObjectMeta.searchSourceJSON.index` ;
- référence de type `index-pattern` ;
- `referenceId = accessflow-indicateurs-delegation` ;
- référence résolue vers la Data View de l'index demandé.

Contrôle direct de l'index Elasticsearch utilisé par les visualisations :

| Mesure | Valeur |
|---|---:|
| Documents | 16 |
| Délégations distinctes | 16 |
| Population totale | 863 172 |
| Nombre total de centres | 93 |

Les données restent donc celles de la source validée. Les valeurs non calculables de population par centre ne sont pas transformées en zéro.

## Action utilisateur éventuelle

Actualiser la page du dashboard dans Kibana (rechargement complet du navigateur si elle était déjà ouverte) pour remplacer les anciens objets chargés en mémoire par les objets corrigés.
