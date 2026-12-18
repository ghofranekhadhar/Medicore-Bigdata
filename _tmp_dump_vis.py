# -*- coding: utf-8 -*-
import json
import urllib.request


def get(url):
    req = urllib.request.Request(url, headers={"kbn-xsrf": "true"})
    with urllib.request.urlopen(req, timeout=40) as response:
        return json.load(response)


ids = [
    "vue-ensemble-kpi-delegations",
    "accessflow-population",
    "occ-sim-status-pie",
    "vue-ensemble-tableau",
    "accessflow-simulation-evenements",
]
for vis_id in ids:
    obj = get(f"http://127.0.0.1:5602/api/saved_objects/visualization/{vis_id}")
    attrs = obj["attributes"]
    state = json.loads(attrs["visState"]) if isinstance(attrs["visState"], str) else attrs["visState"]
    path = f"_tmp_vis_{vis_id}.json"
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(
            {
                "title": attrs.get("title"),
                "uiStateJSON": attrs.get("uiStateJSON"),
                "visState": state,
                "references": obj.get("references"),
            },
            handle,
            ensure_ascii=False,
            indent=2,
        )
    print("wrote", path, "type", state.get("type"), "bytes", len(json.dumps(state)))

# current dashboards panel counts and titles
for dash_id in (
    "accessflow-nabeul",
    "accessflow-activite-simulation-dashboard",
    "accessflow-orientation-simulation",
):
    obj = get(f"http://127.0.0.1:5602/api/saved_objects/dashboard/{dash_id}")
    attrs = obj["attributes"]
    panels = json.loads(attrs["panelsJSON"])
    print("\nDASH", dash_id, attrs["title"])
    print("desc", attrs.get("description"))
    print("refs", len(obj.get("references") or []), "panels", len(panels))
    print("ref names sample", [r["name"] for r in (obj.get("references") or [])[:4]])
