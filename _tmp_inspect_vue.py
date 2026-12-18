# -*- coding: utf-8 -*-
import json
import urllib.request


def get(url):
    req = urllib.request.Request(url, headers={"kbn-xsrf": "true"})
    with urllib.request.urlopen(req, timeout=40) as response:
        return json.load(response)


dashboard = get("http://127.0.0.1:5602/api/saved_objects/dashboard/accessflow-vue-ensemble")
refs = dashboard.get("references") or []
print("REF NAMES")
for ref in refs:
    print(ref)
panels = json.loads(dashboard["attributes"]["panelsJSON"])
print("PANEL KEYS", panels[2].keys())
print(json.dumps(panels[2], ensure_ascii=False)[:1500])
print("--- banner ---")
print(json.dumps(panels[0], ensure_ascii=False)[:800])

# find visualization ids from references
vis_ids = []
for ref in refs:
    if ref.get("type") == "visualization" and ref["id"] not in vis_ids:
        vis_ids.append(ref["id"])
print("VIS COUNT", len(vis_ids))
for vis_id in vis_ids[:6]:
    obj = get(f"http://127.0.0.1:5602/api/saved_objects/visualization/{vis_id}")
    attrs = obj["attributes"]
    state = attrs.get("visState")
    if isinstance(state, str):
        state = json.loads(state)
    print("\n====", vis_id, attrs.get("title"), "type", state.get("type"))
    params = state.get("params") or {}
    print("param keys", list(params)[:25])
    if state.get("type") == "metric":
        print(json.dumps(params.get("metric"), ensure_ascii=False)[:700])
    if "seriesParams" in params:
        print("series", json.dumps(params.get("seriesParams"), ensure_ascii=False)[:500])
        print("valueAxes scale", json.dumps((params.get("valueAxes") or [{}])[0].get("scale"), ensure_ascii=False))
    print("ui", attrs.get("uiStateJSON")[:300] if attrs.get("uiStateJSON") else None)
