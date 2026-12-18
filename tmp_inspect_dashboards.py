# -*- coding: utf-8 -*-
import json
import urllib.request

BASE = "http://127.0.0.1:5602"
ES = "http://127.0.0.1:9201"


def get(url):
    req = urllib.request.Request(url, headers={"kbn-xsrf": "true"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def summarize_vis(obj):
    t = obj.get("type")
    a = obj.get("attributes") or {}
    out = {"type": t, "id": obj.get("id"), "title": a.get("title")}
    if t == "lens":
        state = a.get("state") or {}
        vis = state.get("visualization") or {}
        out["visualizationType"] = a.get("visualizationType")
        out["vis_keys"] = list(vis.keys())
        layers = vis.get("layers") or vis.get("layerId")
        # compact columns
        ds = (state.get("datasourceStates") or {}).get("formBased") or {}
        layers_ds = (ds.get("layers") or {})
        cols = {}
        for lid, layer in layers_ds.items():
            cols[lid] = []
            for cid, col in (layer.get("columns") or {}).items():
                cols[lid].append({
                    "id": cid,
                    "op": col.get("operationType"),
                    "field": col.get("sourceField"),
                    "label": col.get("label"),
                    "params": {k: col.get("params", {}).get(k) for k in ("interval", "size", "orderBy", "orderDirection") if k in (col.get("params") or {})},
                })
        out["columns"] = cols
        # color / palette hints
        interesting = {}
        for k in ("legend", "preferredSeriesType", "palette", "colorMapping", "shape", "valueAccessor"):
            if k in vis:
                interesting[k] = vis[k]
        # dive one level for palette-like
        def find_palette(node, path=""):
            found = []
            if isinstance(node, dict):
                for k, v in node.items():
                    lk = k.lower()
                    if any(s in lk for s in ("color", "palette", "series")):
                        found.append((path + "." + k, v if not isinstance(v, (dict, list)) or (isinstance(v, dict) and len(json.dumps(v)) < 800) else type(v).__name__))
                    if isinstance(v, (dict, list)) and len(json.dumps(v, default=str)) < 4000:
                        found.extend(find_palette(v, path + "." + k))
            elif isinstance(node, list) and len(node) < 20:
                for i, v in enumerate(node[:8]):
                    found.extend(find_palette(v, path + f"[{i}]"))
            return found
        out["colorish"] = find_palette(vis)[:40]
        out["query"] = state.get("query")
        out["filters"] = state.get("filters")
    elif t == "map":
        out["map_title"] = a.get("title")
        ms = a.get("mapStateJSON")
        if isinstance(ms, str):
            try:
                ms = json.loads(ms)
            except Exception:
                ms = {"raw": ms[:200]}
        out["mapState_keys"] = list(ms.keys()) if isinstance(ms, dict) else None
        layers = a.get("layerListJSON")
        if isinstance(layers, str):
            layers = json.loads(layers)
        brief = []
        for layer in layers or []:
            brief.append({
                "id": layer.get("id"),
                "type": layer.get("type"),
                "sourceDescriptor": {k: (layer.get("sourceDescriptor") or {}).get(k) for k in ("type", "indexPatternId", "geoField", "indexPatternRefName")},
                "style_keys": list((layer.get("style") or {}).keys()) if isinstance(layer.get("style"), dict) else None,
            })
        out["layers"] = brief
    elif t == "visualization":
        vs = a.get("visState")
        if isinstance(vs, str):
            vs = json.loads(vs)
        out["visType"] = (vs or {}).get("type")
        out["aggs"] = (vs or {}).get("aggs")
        params = (vs or {}).get("params") or {}
        out["param_keys"] = list(params.keys())
    elif t == "search":
        out["columns"] = a.get("columns")
        out["sort"] = a.get("sort")
    elif t == "index-pattern":
        out["index"] = a.get("title")
        out["timeField"] = a.get("timeFieldName")
    return out


ids = [
    "accessflow-vue-ensemble",
    "accessflow-nabeul",
    "accessflow-activite-simulation-dashboard",
    "accessflow-orientation-simulation",
]
all_refs = {}
for did in ids:
    d = get(f"{BASE}/api/saved_objects/dashboard/{did}")
    a = d["attributes"]
    panels = json.loads(a.get("panelsJSON") or "[]")
    print("=" * 80)
    print(did)
    print("TITLE", a.get("title"))
    print("DESC", a.get("description"))
    print("timeRestore", a.get("timeRestore"), "from", a.get("timeFrom"), "to", a.get("timeTo"))
    print("options", a.get("optionsJSON"))
    print("controlGroup", "yes" if a.get("controlGroupInput") else "no")
    refs = d.get("references") or []
    print("panels", len(panels), "refs", len(refs))
    by_name = {r["name"]: r for r in refs}
    for p in panels:
        g = p.get("gridData") or {}
        title = p.get("title") or (p.get("embeddableConfig") or {}).get("title")
        ref = by_name.get(p.get("panelRefName") or "", {})
        print(
            f"  {p.get('panelIndex')} {p.get('type')} x={g.get('x')} y={g.get('y')} w={g.get('w')} h={g.get('h')} "
            f"title={title!r} -> {ref.get('type')}:{ref.get('id')}"
        )
        if ref.get("type") and ref.get("id"):
            all_refs.setdefault((ref["type"], ref["id"]), set()).add(did)

print("\n\n##### VISUALIZATIONS #####\n")
for (typ, oid), used in sorted(all_refs.items(), key=lambda x: (x[0][0], x[0][1])):
    try:
        obj = get(f"{BASE}/api/saved_objects/{typ}/{oid}")
    except Exception as e:
        print("FAIL", typ, oid, e)
        continue
    summary = summarize_vis(obj)
    summary["used_by"] = sorted(used)
    print(json.dumps(summary, ensure_ascii=False, default=str)[:4000])
    print("---")

print("\n\n##### SAMPLE DOCS #####\n")
for index in [
    "accessflow-indicateurs-delegation-v1",
    "accessflow-activite-simulation-v1",
    "accessflow-occupation-simulation-v1",
]:
    body = json.dumps({"size": 1, "query": {"match_all": {}}}).encode()
    req = urllib.request.Request(
        f"{ES}/{index}/_search",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    hits = data["hits"]["hits"]
    print("INDEX", index, "total", data["hits"]["total"])
    if hits:
        print(json.dumps(hits[0]["_source"], ensure_ascii=False, indent=2)[:2500])
    mapping = get(f"{ES}/{index}/_mapping")
    props = mapping[index]["mappings"].get("properties") or {}
    print("FIELDS", sorted(props.keys()))
    print("---")
