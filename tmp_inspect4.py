# -*- coding: utf-8 -*-
import json
import urllib.request

BASE = "http://127.0.0.1:5602"


def get(url):
    req = urllib.request.Request(url, headers={"kbn-xsrf": "true"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


found = get(f"{BASE}/api/saved_objects/_find?type=lens&per_page=5")
print("lens total", found.get("total"))
for o in found.get("saved_objects") or []:
    print(o["id"], o["attributes"].get("title"), o.get("coreMigrationVersion"), o.get("typeMigrationVersion"))

# get full one small
oid = found["saved_objects"][0]["id"]
obj = get(f"{BASE}/api/saved_objects/lens/{oid}")
print("KEYS ATTR", obj["attributes"].keys())
print("MIGRATION", obj.get("coreMigrationVersion"), obj.get("typeMigrationVersion"), obj.get("managed"))
state = obj["attributes"]["state"]
print(json.dumps(state, ensure_ascii=False)[:6000])

# also markdown vis full attributes for template
md = get(f"{BASE}/api/saved_objects/visualization/vue-ensemble-bandeau")
print("\nMD ATTR KEYS", md["attributes"].keys())
print(json.dumps({k: md["attributes"][k] for k in md["attributes"] if k != "visState"}, ensure_ascii=False)[:1500])
print("references", md.get("references"))
print("versions", md.get("coreMigrationVersion"), md.get("typeMigrationVersion"))

# kpi filter for sans centre
kpi = get(f"{BASE}/api/saved_objects/visualization/vue-ensemble-kpi-sans-centre")
print("\nKPI search", kpi["attributes"].get("kibanaSavedObjectMeta"))
print("vis", kpi["attributes"].get("visState")[:500])

# pie occ
pie = get(f"{BASE}/api/saved_objects/visualization/occ-sim-status-pie")
print("\nPIE", pie["attributes"].get("visState")[:2000])
print("search", pie["attributes"].get("kibanaSavedObjectMeta"))

# check lens y extents from a known file if any in kibana - search title evolution
# data view fields format
dv = get(f"{BASE}/api/data_views/data_view/1582a0a6-6b86-4de8-9731-fb137d27f380")
print("\nDV API keys", dv.keys())
