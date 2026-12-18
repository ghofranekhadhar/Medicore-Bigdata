# -*- coding: utf-8 -*-
import json
import urllib.request

BASE = "http://127.0.0.1:5602"


def get(url):
    req = urllib.request.Request(url, headers={"kbn-xsrf": "true"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


d = get(f"{BASE}/api/saved_objects/dashboard/accessflow-vue-ensemble")
refs = d.get("references") or []
print("REF COUNT", len(refs))
for r in refs:
    print(r.get("name"), r.get("type"), r.get("id"))

# fetch first few unique visualization ids
seen = []
for r in refs:
    if r["type"] == "visualization" and r["id"] not in seen:
        seen.append(r["id"])

for vid in seen[:8]:
    obj = get(f"{BASE}/api/saved_objects/visualization/{vid}")
    a = obj["attributes"]
    print("\n====", vid, a.get("title"))
    vs = a.get("visState")
    if isinstance(vs, str):
        vs = json.loads(vs)
    print(json.dumps(vs, ensure_ascii=False)[:1800])

# geo fields anywhere?
print("\n==== geo search")
req = urllib.request.Request("http://127.0.0.1:9201/_mapping")
with urllib.request.urlopen(req, timeout=30) as r:
    mapping = json.load(r)
for idx, body in mapping.items():
    if idx.startswith("."):
        continue
    props = (body.get("mappings") or {}).get("properties") or {}
    geos = [k for k, v in props.items() if v.get("type") in ("geo_point", "geo_shape")]
    print(idx, "geo", geos)

# occupation latest snapshot stats for KPIs
body = {
    "size": 0,
    "aggs": {
        "max_t": {"max": {"field": "snapshot_time"}},
    },
}
req = urllib.request.Request(
    "http://127.0.0.1:9201/accessflow-occupation-simulation-v1/_search",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=30) as r:
    mx = json.load(r)["aggregations"]["max_t"]["value_as_string"]
print("latest", mx)
# get one snapshot window: last minute
body = {
    "size": 0,
    "query": {"range": {"snapshot_time": {"gte": "2026-12-12T11:47:00.000Z", "lte": "2026-12-12T11:49:00.000Z"}}},
    "aggs": {
        "deleg": {"cardinality": {"field": "delegation"}},
        "presents": {"sum": {"field": "presents"}},
        "cap": {"sum": {"field": "capacite"}},
        "occ": {"avg": {"field": "occupation_pourcent"}},
        "wait": {"avg": {"field": "attente_estimee_min"}},
        "statut": {"terms": {"field": "statut", "size": 10}},
        "docs": {"value_count": {"field": "delegation"}},
        "by": {
            "terms": {"field": "delegation", "size": 20},
            "aggs": {
                "occ": {"avg": {"field": "occupation_pourcent"}},
                "wait": {"avg": {"field": "attente_estimee_min"}},
                "presents": {"avg": {"field": "presents"}},
            },
        },
    },
}
req = urllib.request.Request(
    "http://127.0.0.1:9201/accessflow-occupation-simulation-v1/_search",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=30) as r:
    data = json.load(r)
print("snap aggs", json.dumps(data["aggregations"], ensure_ascii=False)[:2500])
print("hits in window", data["hits"]["total"])

# unique snapshots count
body = {"size": 0, "aggs": {"t": {"cardinality": {"field": "snapshot_time"}}}}
req = urllib.request.Request(
    "http://127.0.0.1:9201/accessflow-occupation-simulation-v1/_search",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=30) as r:
    print("snapshots", json.load(r)["aggregations"])

# min max occupation and attente overall
body = {
    "size": 0,
    "aggs": {
        "occ_min": {"min": {"field": "occupation_pourcent"}},
        "occ_max": {"max": {"field": "occupation_pourcent"}},
        "w_min": {"min": {"field": "attente_estimee_min"}},
        "w_max": {"max": {"field": "attente_estimee_min"}},
        "p_min": {"min": {"field": "presents"}},
        "p_max": {"max": {"field": "presents"}},
    },
}
req = urllib.request.Request(
    "http://127.0.0.1:9201/accessflow-occupation-simulation-v1/_search",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=30) as r:
    print("ranges", json.dumps(json.load(r)["aggregations"], ensure_ascii=False))

# indicateurs ranges
body = {
    "size": 0,
    "aggs": {
        "pmin": {"min": {"field": "population_totale"}},
        "pmax": {"max": {"field": "population_totale"}},
        "cmin": {"min": {"field": "nombre_de_centres"}},
        "cmax": {"max": {"field": "nombre_de_centres"}},
        "ppcmin": {"min": {"field": "population_par_centre"}},
        "ppcmax": {"max": {"field": "population_par_centre"}},
        "c10min": {"min": {"field": "centres_pour_10000_habitants"}},
        "c10max": {"max": {"field": "centres_pour_10000_habitants"}},
    },
}
req = urllib.request.Request(
    "http://127.0.0.1:9201/accessflow-indicateurs-delegation-v1/_search",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=30) as r:
    print("ind ranges", json.dumps(json.load(r)["aggregations"], ensure_ascii=False))

body = {
    "size": 16,
    "_source": ["delegation", "population_totale", "nombre_de_centres", "population_par_centre", "centres_pour_10000_habitants"],
    "sort": [{"population_totale": "desc"}],
}
req = urllib.request.Request(
    "http://127.0.0.1:9201/accessflow-indicateurs-delegation-v1/_search",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=30) as r:
    hits = json.load(r)["hits"]["hits"]
for h in hits:
    print(h["_source"])

# sim consultations min max per delegation already known ~25-31
body = {
    "size": 0,
    "aggs": {
        "cmin": {"min": {"field": "consultations"}},
        "cmax": {"max": {"field": "consultations"}},
        "emin": {"min": {"field": "events"}},
        "emax": {"max": {"field": "events"}},
        "by_time": {
            "date_histogram": {"field": "window_start", "fixed_interval": "5m"},
            "aggs": {"e": {"sum": {"field": "events"}}},
        },
    },
}
req = urllib.request.Request(
    "http://127.0.0.1:9201/accessflow-activite-simulation-v1/_search",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=30) as r:
    ag = json.load(r)["aggregations"]
print("sim ranges", ag["cmin"], ag["cmax"], ag["emin"], ag["emax"])
for b in ag["by_time"]["buckets"]:
    print(b["key_as_string"], b["doc_count"], b["e"]["value"])
