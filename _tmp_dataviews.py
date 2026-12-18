# -*- coding: utf-8 -*-
import json
import urllib.request


def get(url, body=None):
    data = None
    headers = {"kbn-xsrf": "true", "Content-Type": "application/json"}
    if body is not None:
        data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=40) as response:
        return json.load(response)


ids = [
    "1582a0a6-6b86-4de8-9731-fb137d27f380",
    "accessflow-activite-simulation-data-view",
    "c0ddc677-89cd-40dd-8207-7010b0d7a95a",
]
for data_id in ids:
    obj = get(f"http://127.0.0.1:5602/api/saved_objects/index-pattern/{data_id}")
    attrs = obj["attributes"]
    print("\n====", data_id)
    print("title", attrs.get("title"))
    print("timeField", attrs.get("timeFieldName"))
    fields = attrs.get("fields")
    if isinstance(fields, str):
        fields = json.loads(fields)
    names = []
    if isinstance(fields, list):
        names = [f.get("name") for f in fields if f.get("type") not in ("_source",)]
        print("field count", len(fields))
        print("aggregatable", [f["name"] for f in fields if f.get("aggregatable") and not str(f.get("name")).startswith("_")][:40])
    runtime = attrs.get("runtimeFieldMap")
    if runtime:
        print("runtime", runtime if isinstance(runtime, str) else json.dumps(runtime, ensure_ascii=False)[:500])

# counts and time bounds
queries = {
    "accessflow-indicateurs-delegation-v1": {
        "size": 0,
        "aggs": {
            "n": {"value_count": {"field": "delegation"}},
            "pop": {"sum": {"field": "population_totale"}},
            "centres": {"sum": {"field": "nombre_de_centres"}},
            "sans": {"filter": {"term": {"nombre_de_centres": 0}}},
            "ppc": {"avg": {"field": "population_par_centre"}},
            "c10": {"avg": {"field": "centres_pour_10000_habitants"}},
            "part": {"avg": {"field": "pourcentage_population_nabeul"}},
            "pmax": {"max": {"field": "population_totale"}},
            "cmax": {"max": {"field": "nombre_de_centres"}},
            "ppcmax": {"max": {"field": "population_par_centre"}},
            "c10max": {"max": {"field": "centres_pour_10000_habitants"}},
            "partmax": {"max": {"field": "pourcentage_population_nabeul"}},
            "dmin": {"min": {"field": "date_generation"}},
            "dmax": {"max": {"field": "date_generation"}},
        },
    },
    "accessflow-activite-simulation-v1": {
        "size": 0,
        "aggs": {
            "events": {"sum": {"field": "events"}},
            "consult": {"sum": {"field": "consultations"}},
            "deleg": {"cardinality": {"field": "delegation"}},
            "windows": {"cardinality": {"field": "window_start"}},
            "tmin": {"min": {"field": "window_start"}},
            "tmax": {"max": {"field": "window_start"}},
            "by": {"terms": {"field": "delegation", "size": 16, "order": {"c": "desc"}}, "aggs": {"c": {"sum": {"field": "consultations"}}, "e": {"sum": {"field": "events"}}}},
            "time": {"date_histogram": {"field": "window_start", "fixed_interval": "5m"}, "aggs": {"e": {"sum": {"field": "events"}}}},
        },
    },
    "accessflow-occupation-simulation-v1": {
        "size": 0,
        "aggs": {
            "docs": {"value_count": {"field": "delegation"}},
            "deleg": {"cardinality": {"field": "delegation"}},
            "occ": {"avg": {"field": "occupation_pourcent"}},
            "wait": {"avg": {"field": "attente_estimee_min"}},
            "presents": {"avg": {"field": "presents"}},
            "cap": {"avg": {"field": "capacite"}},
            "tmin": {"min": {"field": "snapshot_time"}},
            "tmax": {"max": {"field": "snapshot_time"}},
            "statut": {"terms": {"field": "statut", "size": 10}},
            "by": {
                "terms": {"field": "delegation", "size": 16},
                "aggs": {
                    "o": {"avg": {"field": "occupation_pourcent"}},
                    "w": {"avg": {"field": "attente_estimee_min"}},
                },
            },
            "time": {"date_histogram": {"field": "snapshot_time", "fixed_interval": "1h"}, "aggs": {"o": {"avg": {"field": "occupation_pourcent"}}}},
        },
    },
}
for index, body in queries.items():
    data = get(f"http://127.0.0.1:9201/{index}/_search", body)
    aggs = data["aggregations"]
    print("\n####", index, "hits", data["hits"]["total"])
    # compact print without big buckets first
    for key, value in aggs.items():
        if key in ("by", "time", "statut"):
            buckets = value.get("buckets") or []
            print(key, "buckets", len(buckets))
            if key == "statut":
                print(" ", [(b["key"], b["doc_count"]) for b in buckets])
            elif key == "by":
                sample = []
                for bucket in buckets:
                    sample.append({k: bucket.get(k, bucket.get(k, {}).get("value") if isinstance(bucket.get(k), dict) else bucket.get(k)) for k in bucket if k != "key"})
                    # simpler
                print("  first", json.dumps(buckets[0], ensure_ascii=False)[:300] if buckets else None)
                print("  last", json.dumps(buckets[-1], ensure_ascii=False)[:300] if buckets else None)
            else:
                vals = []
                for bucket in buckets:
                    metric = {k: bucket[k].get("value") for k in bucket if isinstance(bucket[k], dict) and "value" in bucket[k]}
                    vals.append((bucket.get("key_as_string") or bucket.get("key"), metric))
                print("  ", vals[:3], "...", vals[-2:])
        else:
            if "value" in value:
                print(key, value.get("value"), value.get("value_as_string", ""))
            else:
                print(key, value.get("doc_count"))
