# -*- coding: utf-8 -*-
import json
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:5602"
ES = "http://127.0.0.1:9201"


def get(url):
    req = urllib.request.Request(url, headers={"kbn-xsrf": "true"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


d = get(f"{BASE}/api/saved_objects/dashboard/accessflow-vue-ensemble")
a = d["attributes"]
panels = json.loads(a["panelsJSON"])
# dump one metric, one bar, one pie, one table structure keys
wanted = {"k1", "pop", "occ-pie", "table", "bandeau", "stime", "occ-curve"}
for p in panels:
    if p.get("panelIndex") not in wanted:
        continue
    print("=" * 40, p.get("panelIndex"), p.get("type"))
    print("keys", sorted(p.keys()))
    ec = p.get("embeddableConfig") or {}
    print("embeddableConfig keys", sorted(ec.keys())[:30])
    # saved vis might be in explicitInput
    ei = p.get("explicitInput") or {}
    print("explicitInput keys", sorted(ei.keys())[:40])
    vis = None
    for candidate in (ei.get("savedVis"), ei.get("vis"), p.get("embeddableConfig")):
        if candidate:
            vis = candidate
            break
    blob = json.dumps(p, ensure_ascii=False)
    print("panel json len", len(blob))
    # print a trimmed version: strip huge query if needed
    print(blob[:3500])
    print("\n")

print("\n##### MAPPINGS keyword #####")
for index in [
    "accessflow-indicateurs-delegation-v1",
    "accessflow-activite-simulation-v1",
    "accessflow-occupation-simulation-v1",
]:
    mapping = get(f"{ES}/{index}/_mapping")
    props = mapping[index]["mappings"]["properties"]
    print(index)
    for k, v in sorted(props.items()):
        print(" ", k, v.get("type"), "fields" if "fields" in v else "")

print("\n##### AGG CHECKS #####")

def search(index, body):
    req = urllib.request.Request(
        f"{ES}/{index}/_search",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

# stats indicateurs
s = search("accessflow-indicateurs-delegation-v1", {
    "size": 0,
    "aggs": {
        "pop": {"sum": {"field": "population_totale"}},
        "centres": {"sum": {"field": "nombre_de_centres"}},
        "deleg": {"cardinality": {"field": "delegation"}},
        "sans": {"filter": {"term": {"nombre_de_centres": 0}}},
        "by": {"terms": {"field": "delegation", "size": 20}, "aggs": {"pop": {"sum": {"field": "population_totale"}}}},
    },
})
print("indicateurs", json.dumps(s["aggregations"], ensure_ascii=False)[:2000])

s = search("accessflow-activite-simulation-v1", {
    "size": 0,
    "aggs": {
        "events": {"sum": {"field": "events"}},
        "consult": {"sum": {"field": "consultations"}},
        "deleg": {"cardinality": {"field": "delegation"}},
        "min": {"min": {"field": "window_start"}},
        "max": {"max": {"field": "window_start"}},
        "by": {"terms": {"field": "delegation", "size": 20}, "aggs": {"c": {"sum": {"field": "consultations"}}}},
    },
})
print("sim", json.dumps({k: s["aggregations"][k] for k in ("events", "consult", "deleg", "min", "max")}, ensure_ascii=False))
print("sim by", json.dumps(s["aggregations"]["by"], ensure_ascii=False)[:1500])

s = search("accessflow-occupation-simulation-v1", {
    "size": 0,
    "aggs": {
        "min": {"min": {"field": "snapshot_time"}},
        "max": {"max": {"field": "snapshot_time"}},
        "statut": {"terms": {"field": "statut", "size": 10}},
        "latest": {"max": {"field": "snapshot_time"}},
    },
})
print("occ range", json.dumps(s["aggregations"], ensure_ascii=False)[:2000])

# data view field lists for orientation
for dv in [
    "1582a0a6-6b86-4de8-9731-fb137d27f380",
    "accessflow-activite-simulation-data-view",
    "c0ddc677-89cd-40dd-8207-7010b0d7a95a",
    "=true",
]:
    try:
        obj = get(f"{BASE}/api/saved_objects/index-pattern/{urllib.parse.quote(dv, safe='')}")
    except Exception as e:
        print("DV FAIL", dv, e)
        continue
    print("DV", dv, obj["attributes"].get("title"), "time", obj["attributes"].get("timeFieldName"))

# check which vis reference which data view
print("\n##### VIS REFS #####")
for vid in [
    "accessflow-population",
    "accessflow-simulation-consultations",
    "accessflow-simulation-evenements",
    "accessflow-orientation-occupation",
    "accessflow-orientation-attente",
    "accessflow-orientation-evolution",
    "accessflow-tableau-recapitulatif",
]:
    obj = get(f"{BASE}/api/saved_objects/visualization/{vid}")
    refs = obj.get("references")
    print(vid, [(r["type"], r["id"], r["name"]) for r in refs])
    vs = json.loads(obj["attributes"]["visState"])
    params = vs.get("params") or {}
    # colors
    print("  series", json.dumps(params.get("seriesParams"), ensure_ascii=False)[:500])
    print("  valueAxes", json.dumps(params.get("valueAxes"), ensure_ascii=False)[:800])
    print("  colors", params.get("colors"))
