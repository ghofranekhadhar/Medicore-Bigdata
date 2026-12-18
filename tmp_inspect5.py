# -*- coding: utf-8 -*-
import json
import urllib.request

BASE = "http://127.0.0.1:5602"


def get(url):
    req = urllib.request.Request(url, headers={"kbn-xsrf": "true"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


d = get(f"{BASE}/api/saved_objects/dashboard/accessflow-nabeul")
print("dash keys", d.keys())
print("attr keys", d["attributes"].keys())
print("refs sample", json.dumps(d["references"][:2], ensure_ascii=False))
print("version", d.get("version"), d.get("coreMigrationVersion"), d.get("typeMigrationVersion"))
a = d["attributes"]
for k in ("kibanaSavedObjectMeta", "version", "controlGroupInput", "refreshInterval", "timeRestore"):
    print(k, json.dumps(a.get(k), ensure_ascii=False)[:400] if not isinstance(a.get(k), str) else a.get(k)[:400])

dv = get(f"{BASE}/api/saved_objects/index-pattern/c0ddc677-89cd-40dd-8207-7010b0d7a95a")
print("\nOCC DV attr keys", dv["attributes"].keys())
print("runtime", dv["attributes"].get("runtimeFieldMap"))
print("fieldAttrs", (dv["attributes"].get("fieldAttrs") or "")[:300])
print("updated", dv.get("updated_at"), "version", dv.get("version"))

# hourly max avg occupation
body = {
    "size": 0,
    "aggs": {
        "t": {
            "date_histogram": {"field": "snapshot_time", "fixed_interval": "30m"},
            "aggs": {"o": {"avg": {"field": "occupation_pourcent"}}, "w": {"avg": {"field": "attente_estimee_min"}}},
        },
        "by": {
            "terms": {"field": "delegation", "size": 16, "order": {"o": "desc"}},
            "aggs": {
                "o": {"avg": {"field": "occupation_pourcent"}},
                "w": {"avg": {"field": "attente_estimee_min"}},
                "p": {"avg": {"field": "presents"}},
            },
        },
    },
}
req = urllib.request.Request(
    "http://127.0.0.1:9201/accessflow-occupation-simulation-v1/_search",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=60) as r:
    ag = json.load(r)["aggregations"]
vals = [b["o"]["value"] for b in ag["t"]["buckets"] if b["o"]["value"] is not None]
wvals = [b["w"]["value"] for b in ag["t"]["buckets"] if b["w"]["value"] is not None]
print("hourly occ min/max", min(vals), max(vals), "buckets", len(ag["t"]["buckets"]))
print("hourly wait min/max", min(wvals), max(wvals))
print("by deleg")
for b in ag["by"]["buckets"]:
    print(f"  {b['key']}: occ={b['o']['value']:.1f} wait={b['w']['value']} pres={b['p']['value']:.1f}")

# vue updated_at and odoo updated_at for later compare
for did in [
    "accessflow-vue-ensemble",
    "accessflow-activite-rdv-dashboard-v3",
    "432c1575-d27c-4791-8dc8-acb6b45bc8df",
]:
    obj = get(f"{BASE}/api/saved_objects/dashboard/{did}")
    print("STAMP", did, obj.get("updated_at"), obj.get("version"), obj["attributes"].get("title"))
