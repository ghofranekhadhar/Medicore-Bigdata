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


mapping = get("http://127.0.0.1:9201/_mapping")
for idx, body in sorted(mapping.items()):
    if idx.startswith("."):
        continue
    props = (body.get("mappings") or {}).get("properties") or {}
    geos = []

    def walk(prefix, node):
        if not isinstance(node, dict):
            return
        kind = node.get("type")
        if kind in ("geo_point", "geo_shape"):
            geos.append(prefix + ":" + kind)
        for key, value in (node.get("properties") or {}).items():
            walk((prefix + "." + key) if prefix else key, value)

    walk("", props)
    print("INDEX", idx, "fields", len(props), "geo", geos)
    print("  keys", ", ".join(sorted(props)))

dashboard = get("http://127.0.0.1:5602/api/saved_objects/dashboard/accessflow-vue-ensemble")
refs = {item["name"]: item for item in dashboard.get("references") or []}
panels = json.loads(dashboard["attributes"]["panelsJSON"])
print("\nVUE panels", len(panels))
print("options", dashboard["attributes"].get("optionsJSON"))
print("time", dashboard["attributes"].get("timeFrom"), dashboard["attributes"].get("timeTo"))
for panel in panels:
    grid = panel.get("gridData")
    ref = refs.get(panel.get("panelRefName"), {})
    print(
        f"  x={grid['x']:2} y={grid['y']:2} {grid['w']:2}x{grid['h']:<2} "
        f"type={panel.get('type')} title={panel.get('title')!r} id={ref.get('id')}"
    )
