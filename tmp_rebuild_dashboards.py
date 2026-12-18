# -*- coding: utf-8 -*-
"""Rebuild 3 AccessFlow dashboards. Does not modify Vue d'ensemble nor the Odoo dashboards."""
import json
import math
import urllib.error
import urllib.request

KIBANA = "http://127.0.0.1:5602"
ES = "http://127.0.0.1:9201"

DV_IND = "1582a0a6-6b86-4de8-9731-fb137d27f380"
DV_SIM = "accessflow-activite-simulation-data-view"
DV_OCC = "c0ddc677-89cd-40dd-8207-7010b0d7a95a"

PROTECTED = [
    "accessflow-vue-ensemble",
    "accessflow-activite-rdv-dashboard-v3",
    "432c1575-d27c-4791-8dc8-acb6b45bc8df",
]

PALETTE = [
    "#EAF2FF",
    "#CFE0FF",
    "#9EC1FF",
    "#6FA3F5",
    "#3F82E0",
    "#1F63C6",
    "#174A99",
    "#0F3470",
    "#0A2347",
]
SERIES = "#1F63C6"
SERIES_ALT = "#3F82E0"
GRID = "#CFE0FF"
KPI_BG = ["#EAF2FF", "#CFE0FF"]


def req(method, url, body=None):
    data = None
    headers = {"kbn-xsrf": "true"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {url} -> {error.code} {detail[:1500]}") from error


def get(url):
    return req("GET", url)


def es(index, body):
    return req("POST", f"{ES}/{index}/_search", body)


def save_vis(vis_id, title, description, vis_state, data_view, search_query="", ui_state=None):
    search = {
        "indexRefName": "kibanaSavedObjectMeta.searchSourceJSON.index",
        "filter": [],
        "query": {"language": "kuery", "query": search_query},
    }
    attributes = {
        "title": title,
        "description": description,
        "version": 1,
        "visState": json.dumps(vis_state, ensure_ascii=False),
        "uiStateJSON": json.dumps(ui_state or {}, ensure_ascii=False),
        "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps(search, ensure_ascii=False)},
    }
    references = [
        {
            "name": "kibanaSavedObjectMeta.searchSourceJSON.index",
            "type": "index-pattern",
            "id": data_view,
        }
    ]
    req(
        "POST",
        f"{KIBANA}/api/saved_objects/visualization/{vis_id}?overwrite=true",
        {"attributes": attributes, "references": references},
    )


def metric_state(title, label, agg_type, field, bg):
    params = {"customLabel": label}
    if field:
        params["field"] = field
    return {
        "title": title,
        "type": "metric",
        "aggs": [
            {
                "id": "1",
                "enabled": True,
                "schema": "metric",
                "type": agg_type,
                "params": params,
            }
        ],
        "params": {
            "addTooltip": False,
            "addLegend": False,
            "type": "metric",
            "fontSize": 32,
            "metric": {
                "percentageMode": False,
                "useRanges": False,
                "colorSchema": "Blues",
                "metricColorMode": "None",
                "colorsRange": [{"from": 0, "to": 10000000000}],
                "labels": {"show": True},
                "invertColors": False,
                "style": {
                    "bgFill": bg,
                    "bgColor": True,
                    "labelColor": False,
                    "subText": "",
                    "fontSize": 32,
                },
            },
        },
    }


def bars_state(title, metric_label, metric_type, metric_field, bucket_field, bucket_size, y_max, horizontal, y_title, interval=None):
    metric = {
        "id": "1",
        "enabled": True,
        "schema": "metric",
        "type": metric_type,
        "params": {"field": metric_field, "customLabel": metric_label},
    }
    if interval:
        bucket = {
            "id": "2",
            "enabled": True,
            "schema": "segment",
            "type": "date_histogram",
            "params": {
                "field": bucket_field,
                "interval": interval,
                "useNormalizedEsInterval": True,
                "drop_partials": False,
                "min_doc_count": 0,
                "extended_bounds": {},
            },
        }
        category_scale = {"type": "time", "mode": "normal"}
        category_title = ""
        rotate = 0
        vis_type = "histogram"
        params_type = "line" if interval == "1h" else "histogram"
        series_type = "line" if interval == "1h" else "histogram"
        category_position = "bottom"
        value_position = "left"
    else:
        bucket = {
            "id": "2",
            "enabled": True,
            "schema": "segment",
            "type": "terms",
            "params": {
                "field": bucket_field,
                "size": bucket_size,
                "order": "desc",
                "orderBy": "1",
                "customLabel": "Délégation",
            },
        }
        category_scale = {"type": "linear", "mode": "normal"}
        category_title = ""
        rotate = 0
        vis_type = "horizontal_bar" if horizontal else "histogram"
        params_type = "histogram"
        series_type = "histogram"
        category_position = "left" if horizontal else "bottom"
        value_position = "bottom" if horizontal else "left"
    color = SERIES_ALT if series_type == "line" else SERIES
    state = {
        "title": title,
        "type": vis_type,
        "aggs": [metric, bucket],
        "params": {
            "addLegend": False,
            "addTooltip": True,
            "addTimeMarker": False,
            "legendPosition": "right",
            "type": params_type,
            "grid": {"categoryLines": False, "style": {"color": GRID}},
            "categoryAxes": [
                {
                    "id": "CategoryAxis-1",
                    "type": "category",
                    "position": category_position,
                    "show": True,
                    "style": {},
                    "scale": category_scale,
                    "labels": {"show": True, "truncate": 28, "filter": False, "rotate": rotate},
                    "title": {"text": category_title} if category_title else {},
                }
            ],
            "valueAxes": [
                {
                    "id": "ValueAxis-1",
                    "name": "ValueAxis-1",
                    "type": "value",
                    "position": value_position,
                    "show": True,
                    "style": {},
                    "scale": {
                        "type": "linear",
                        "mode": "normal",
                        "setYExtents": True,
                        "defaultYExtents": False,
                        "boundsMargin": 0,
                        "min": 0,
                        "max": y_max,
                    },
                    "labels": {"show": True, "rotate": 0, "filter": False, "truncate": 100},
                    "title": {"text": y_title},
                }
            ],
            "seriesParams": [
                {
                    "show": True,
                    "type": series_type,
                    "mode": "normal",
                    "data": {"label": metric_label, "id": "1"},
                    "valueAxis": "ValueAxis-1",
                    "drawLinesBetweenPoints": True,
                    "showCircles": series_type == "line",
                    "interpolate": "linear",
                    "color": color,
                    "colorPicker": {"fill": color},
                }
            ],
            "colors": [color],
        },
    }
    return state, {metric_label: color}


def pie_state(title, metric_type, metric_field, segment, colors, metric_label):
    metric_params = {"customLabel": metric_label}
    if metric_field:
        metric_params["field"] = metric_field
    return {
        "title": title,
        "type": "pie",
        "aggs": [
            segment,
            {
                "id": "2",
                "enabled": True,
                "schema": "metric",
                "type": metric_type,
                "params": metric_params,
            },
        ],
        "params": {
            "addLegend": True,
            "addTooltip": True,
            "isDonut": True,
            "legendPosition": "right",
            "labels": {"show": False, "values": True, "truncate": 24, "last_level": True},
            "colors": [colors[key] for key in colors],
        },
    }


def table_state(title, metrics, order_by, order):
    aggs = [
        {
            "id": "1",
            "enabled": True,
            "schema": "bucket",
            "type": "terms",
            "params": {
                "field": "delegation",
                "size": 16,
                "order": order,
                "orderBy": order_by,
                "customLabel": "Délégation",
            },
        }
    ]
    for index, metric in enumerate(metrics, start=2):
        aggs.append(
            {
                "id": str(index),
                "enabled": True,
                "schema": "metric",
                "type": metric["type"],
                "params": {"field": metric["field"], "customLabel": metric["label"]},
            }
        )
    return {
        "title": title,
        "type": "table",
        "aggs": aggs,
        "params": {
            "perPage": 16,
            "showPartialRows": False,
            "showMetricsAtAllLevels": False,
            "showTotal": False,
            "totalFunc": "sum",
            "percentageCol": "",
            "sort": {"columnIndex": None, "direction": None},
        },
    }


def panel(index, vis_id, data_view, title, x, y, w, h):
    return {
        "type": "visualization",
        "title": title,
        "panelRefName": f"panel_{index}",
        "embeddableConfig": {
            "description": title,
            "enhancements": {"dynamicActions": {"events": []}},
        },
        "panelIndex": str(index),
        "gridData": {"x": x, "y": y, "w": w, "h": h, "i": str(index)},
        "_vis": vis_id,
        "_dv": data_view,
    }


def save_dashboard(dash_id, title, description, panels, time_from=None, time_to=None):
    references = []
    stored = []
    for item in panels:
        vis_id = item.pop("_vis")
        data_view = item.pop("_dv")
        panel_index = item["panelIndex"]
        references.append(
            {
                "name": f"{panel_index}:{item['panelRefName']}",
                "type": "visualization",
                "id": vis_id,
            }
        )
        references.append(
            {
                "name": f"{panel_index}:kibanaSavedObjectMeta.searchSourceJSON.index",
                "type": "index-pattern",
                "id": data_view,
            }
        )
        stored.append(item)
    attributes = {
        "title": title,
        "description": description,
        "timeRestore": bool(time_from),
        "optionsJSON": json.dumps(
            {
                "useMargins": True,
                "syncColors": False,
                "syncCursor": True,
                "syncTooltips": True,
                "hidePanelTitles": False,
            }
        ),
        "kibanaSavedObjectMeta": {
            "searchSourceJSON": json.dumps(
                {"query": {"query": "", "language": "kuery"}, "filter": []},
                ensure_ascii=False,
            )
        },
        "panelsJSON": json.dumps(stored, ensure_ascii=False),
    }
    if time_from:
        attributes["timeFrom"] = time_from
        attributes["timeTo"] = time_to
    else:
        attributes["timeFrom"] = None
        attributes["timeTo"] = None
    req(
        "POST",
        f"{KIBANA}/api/saved_objects/dashboard/{dash_id}?overwrite=true",
        {"attributes": attributes, "references": references},
    )


def nice_max(value):
    if value is None or value <= 0:
        return 1
    padded = float(value) * 1.1
    if padded <= 10:
        return int(math.ceil(padded))
    power = 10 ** math.floor(math.log10(padded))
    fraction = padded / power
    for step in (1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if fraction <= step:
            result = step * power
            return int(result) if result >= 10 else result
    return int(10 * power)


def blue_ramp(count):
    stops = [PALETTE[i] for i in (2, 3, 4, 5, 6, 7, 8)]

    def parse(color):
        return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))

    rgb = [parse(color) for color in stops]
    if count <= 1:
        return [stops[3]]
    out = []
    for index in range(count):
        position = index / (count - 1) * (len(rgb) - 1)
        left = int(math.floor(position))
        right = min(left + 1, len(rgb) - 1)
        mix = position - left
        color = tuple(
            int(round(rgb[left][channel] * (1 - mix) + rgb[right][channel] * mix)) for channel in range(3)
        )
        out.append("#{:02X}{:02X}{:02X}".format(*color))
    return out


def metric_values(buckets, name):
    values = []
    for bucket in buckets:
        raw = bucket.get(name) or {}
        if raw.get("value") is not None:
            values.append(raw["value"])
    return values


def assert_layout(panels):
    for item in panels:
        grid = item["gridData"]
        if grid["x"] + grid["w"] > 48 or grid["x"] < 0 or grid["y"] < 0:
            raise RuntimeError(f"horizontal overflow {item['title']}")
        if not (6 <= grid["w"] <= 48) or grid["h"] < 8:
            raise RuntimeError(f"unexpected size {item['title']} {grid}")
    for left_index, left in enumerate(panels):
        a = left["gridData"]
        for right in panels[left_index + 1 :]:
            b = right["gridData"]
            separated = (
                a["x"] + a["w"] <= b["x"]
                or b["x"] + b["w"] <= a["x"]
                or a["y"] + a["h"] <= b["y"]
                or b["y"] + b["h"] <= a["y"]
            )
            if not separated:
                raise RuntimeError(f"overlap {left['title']} / {right['title']}")


def kpi_row(specs, y=0):
    panels = []
    for index, spec in enumerate(specs):
        panels.append(panel(spec["id"], spec["vis"], spec["dv"], spec["title"], index * 8, y, 8, 8))
    return panels


def is_blue(color):
    if not isinstance(color, str) or not color.startswith("#") or len(color) != 7:
        return False
    red, green, blue = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return blue >= red and blue >= green and blue > 0


def walk_colors(node, found):
    if isinstance(node, dict):
        for value in node.values():
            walk_colors(value, found)
    elif isinstance(node, list):
        for value in node:
            walk_colors(value, found)
    elif isinstance(node, str) and node.startswith("#") and len(node) == 7:
        found.append(node)


def main():
    before = {}
    for dash_id in PROTECTED:
        obj = get(f"{KIBANA}/api/saved_objects/dashboard/{dash_id}")
        before[dash_id] = (
            obj.get("updated_at"),
            obj.get("version"),
            obj["attributes"].get("title"),
            obj["attributes"].get("panelsJSON"),
            obj["attributes"].get("description"),
        )

    ind = es(
        "accessflow-indicateurs-delegation-v1",
        {
            "size": 0,
            "aggs": {
                "pop": {"max": {"field": "population_totale"}},
                "centres": {"max": {"field": "nombre_de_centres"}},
                "ppc": {"max": {"field": "population_par_centre"}},
                "c10": {"max": {"field": "centres_pour_10000_habitants"}},
                "part": {"max": {"field": "pourcentage_population_nabeul"}},
            },
        },
    )["aggregations"]
    sim = es(
        "accessflow-activite-simulation-v1",
        {
            "size": 0,
            "aggs": {
                "by": {
                    "terms": {"field": "delegation", "size": 16, "order": {"c": "desc"}},
                    "aggs": {"c": {"sum": {"field": "consultations"}}},
                },
                "time": {
                    "date_histogram": {"field": "window_start", "fixed_interval": "5m", "min_doc_count": 0},
                    "aggs": {"e": {"sum": {"field": "events"}}},
                },
            },
        },
    )["aggregations"]
    occ = es(
        "accessflow-occupation-simulation-v1",
        {
            "size": 0,
            "aggs": {
                "by": {
                    "terms": {"field": "delegation", "size": 16},
                    "aggs": {
                        "o": {"avg": {"field": "occupation_pourcent"}},
                        "w": {"avg": {"field": "attente_estimee_min"}},
                    },
                },
                "time": {
                    "date_histogram": {"field": "snapshot_time", "fixed_interval": "1h", "min_doc_count": 1},
                    "aggs": {"o": {"avg": {"field": "occupation_pourcent"}}},
                },
            },
        },
    )["aggregations"]

    scales = {
        "pop": nice_max(ind["pop"]["value"]),
        "centres": nice_max(ind["centres"]["value"]),
        "ppc": nice_max(ind["ppc"]["value"]),
        "c10": nice_max(ind["c10"]["value"]),
        "part": nice_max(ind["part"]["value"]),
        "consult": nice_max(max(metric_values(sim["by"]["buckets"], "c"))),
        "events": nice_max(max(metric_values(sim["time"]["buckets"], "e"))),
        "occ": nice_max(max(metric_values(occ["by"]["buckets"], "o"))),
        "wait": nice_max(max(metric_values(occ["by"]["buckets"], "w"))),
        "evo": nice_max(max(metric_values(occ["time"]["buckets"], "o"))),
    }
    print("scales", json.dumps(scales))
    sim_names = [bucket["key"] for bucket in sim["by"]["buckets"]]
    sim_colors = {name: color for name, color in zip(sim_names, blue_ramp(len(sim_names)))}

    ind_desc = "Indicateurs réels des 16 délégations du gouvernorat de Nabeul."
    kpis = [
        ("af-ind-kpi-deleg", "Délégations", "délégations", "count", None, ""),
        ("af-ind-kpi-pop", "Habitants", "habitants", "sum", "population_totale", ""),
        ("af-ind-kpi-centres", "Centres", "centres", "sum", "nombre_de_centres", ""),
        ("af-ind-kpi-sans", "Sans centre", "délégations", "count", None, "nombre_de_centres: 0"),
        ("af-ind-kpi-ppc", "Habitants / centre", "habitants", "avg", "population_par_centre", ""),
        ("af-ind-kpi-c10", "Centres / 10 000", "centres", "avg", "centres_pour_10000_habitants", ""),
    ]
    for index, (vis_id, title, label, agg_type, field, query) in enumerate(kpis):
        save_vis(
            vis_id,
            title,
            ind_desc,
            metric_state(title, label, agg_type, field, KPI_BG[index % 2]),
            DV_IND,
            query,
        )

    charts = [
        ("af-ind-pop", "Population par délégation", "Habitants", "sum", "population_totale", scales["pop"], "Habitants"),
        ("af-ind-centres", "Centres par délégation", "Centres", "sum", "nombre_de_centres", scales["centres"], "Centres"),
        ("af-ind-ppc", "Habitants par centre", "Habitants par centre", "avg", "population_par_centre", scales["ppc"], "Habitants par centre"),
        ("af-ind-c10", "Centres pour 10 000 habitants", "Centres pour 10 000 habitants", "avg", "centres_pour_10000_habitants", scales["c10"], "Centres pour 10 000 habitants"),
        ("af-ind-part", "Part de la population", "Part (%)", "avg", "pourcentage_population_nabeul", scales["part"], "Part (%)"),
    ]
    for vis_id, title, label, agg_type, field, y_max, y_title in charts:
        state, colors = bars_state(title, label, agg_type, field, "delegation", 16, y_max, True, y_title)
        save_vis(vis_id, title, ind_desc, state, DV_IND, ui_state={"vis": {"colors": colors}})

    donut_colors = {"Avec centre": "#1F63C6", "Sans centre": "#9EC1FF"}
    save_vis(
        "af-ind-donut",
        "Présence d'un centre",
        ind_desc,
        pie_state(
            "Présence d'un centre",
            "count",
            None,
            {
                "id": "1",
                "enabled": True,
                "schema": "segment",
                "type": "filters",
                "params": {
                    "filters": [
                        {"input": {"query": "nombre_de_centres > 0", "language": "kuery"}, "label": "Avec centre"},
                        {"input": {"query": "nombre_de_centres: 0", "language": "kuery"}, "label": "Sans centre"},
                    ]
                },
            },
            donut_colors,
            "Délégations",
        ),
        DV_IND,
        ui_state={"vis": {"colors": donut_colors}},
    )
    save_vis(
        "af-ind-table",
        "Les 16 délégations",
        ind_desc,
        table_state(
            "Les 16 délégations",
            [
                {"type": "sum", "field": "population_totale", "label": "Population"},
                {"type": "sum", "field": "nombre_de_centres", "label": "Centres"},
                {"type": "avg", "field": "population_par_centre", "label": "Habitants par centre"},
                {"type": "avg", "field": "centres_pour_10000_habitants", "label": "Centres pour 10 000 hab."},
                {"type": "avg", "field": "pourcentage_population_nabeul", "label": "Part (%)"},
            ],
            "_key",
            "asc",
        ),
        DV_IND,
    )
    ind_panels = kpi_row(
        [
            {"id": "k1", "vis": "af-ind-kpi-deleg", "dv": DV_IND, "title": "Délégations"},
            {"id": "k2", "vis": "af-ind-kpi-pop", "dv": DV_IND, "title": "Habitants"},
            {"id": "k3", "vis": "af-ind-kpi-centres", "dv": DV_IND, "title": "Centres"},
            {"id": "k4", "vis": "af-ind-kpi-sans", "dv": DV_IND, "title": "Sans centre"},
            {"id": "k5", "vis": "af-ind-kpi-ppc", "dv": DV_IND, "title": "Habitants / centre"},
            {"id": "k6", "vis": "af-ind-kpi-c10", "dv": DV_IND, "title": "Centres / 10 000"},
        ]
    )
    ind_panels += [
        panel("pop", "af-ind-pop", DV_IND, "Population par délégation", 0, 8, 24, 16),
        panel("centres", "af-ind-centres", DV_IND, "Centres par délégation", 24, 8, 24, 16),
        panel("ppc", "af-ind-ppc", DV_IND, "Habitants par centre", 0, 24, 24, 16),
        panel("c10", "af-ind-c10", DV_IND, "Centres pour 10 000 habitants", 24, 24, 24, 16),
        panel("part", "af-ind-part", DV_IND, "Part de la population", 0, 40, 24, 16),
        panel("donut", "af-ind-donut", DV_IND, "Présence d'un centre", 24, 40, 24, 16),
        panel("table", "af-ind-table", DV_IND, "Les 16 délégations", 0, 56, 48, 18),
    ]
    assert_layout(ind_panels)
    save_dashboard(
        "accessflow-nabeul",
        "AccessFlow — Indicateurs territoriaux de Nabeul",
        "Tableau de bord descriptif fondé sur les 16 délégations, 863 172 habitants et 93 centres recensés. Les valeurs non calculables restent absentes.",
        ind_panels,
    )

    sim_desc = "Données fictives de démonstration, séparées des indicateurs et des rendez-vous existants."
    sim_kpis = [
        ("af-sim-kpi-events", "Événements", "événements", "sum", "events"),
        ("af-sim-kpi-consult", "Consultations", "consultations", "sum", "consultations"),
        ("af-sim-kpi-deleg", "Délégations", "délégations", "cardinality", "delegation"),
        ("af-sim-kpi-windows", "Fenêtres", "fenêtres", "cardinality", "window_start"),
        ("af-sim-kpi-avg-e", "Événements moyens", "par relevé", "avg", "events"),
        ("af-sim-kpi-avg-c", "Consultations moyennes", "par relevé", "avg", "consultations"),
    ]
    for index, (vis_id, title, label, agg_type, field) in enumerate(sim_kpis):
        save_vis(vis_id, title, sim_desc, metric_state(title, label, agg_type, field, KPI_BG[index % 2]), DV_SIM)
    state, colors = bars_state(
        "Consultations par délégation", "Consultations", "sum", "consultations", "delegation", 16, scales["consult"], True, "Consultations"
    )
    save_vis("af-sim-consult", "Consultations par délégation", sim_desc, state, DV_SIM, ui_state={"vis": {"colors": colors}})
    state, colors = bars_state(
        "Événements dans le temps", "Événements", "sum", "events", "window_start", 16, scales["events"], False, "Événements", interval="5m"
    )
    save_vis("af-sim-events", "Événements dans le temps", sim_desc, state, DV_SIM, ui_state={"vis": {"colors": colors}})
    save_vis(
        "af-sim-donut",
        "Répartition des consultations",
        sim_desc,
        pie_state(
            "Répartition des consultations",
            "sum",
            "consultations",
            {
                "id": "1",
                "enabled": True,
                "schema": "segment",
                "type": "terms",
                "params": {
                    "field": "delegation",
                    "size": 16,
                    "order": "desc",
                    "orderBy": "2",
                    "customLabel": "Délégation",
                },
            },
            sim_colors,
            "Consultations",
        ),
        DV_SIM,
        ui_state={"vis": {"colors": sim_colors}},
    )
    save_vis(
        "af-sim-table",
        "Détail par délégation",
        sim_desc,
        table_state(
            "Détail par délégation",
            [
                {"type": "sum", "field": "consultations", "label": "Consultations"},
                {"type": "sum", "field": "events", "label": "Événements"},
            ],
            "2",
            "desc",
        ),
        DV_SIM,
    )
    sim_panels = kpi_row(
        [
            {"id": "k1", "vis": "af-sim-kpi-events", "dv": DV_SIM, "title": "Événements"},
            {"id": "k2", "vis": "af-sim-kpi-consult", "dv": DV_SIM, "title": "Consultations"},
            {"id": "k3", "vis": "af-sim-kpi-deleg", "dv": DV_SIM, "title": "Délégations"},
            {"id": "k4", "vis": "af-sim-kpi-windows", "dv": DV_SIM, "title": "Fenêtres"},
            {"id": "k5", "vis": "af-sim-kpi-avg-e", "dv": DV_SIM, "title": "Événements moyens"},
            {"id": "k6", "vis": "af-sim-kpi-avg-c", "dv": DV_SIM, "title": "Consultations moyennes"},
        ]
    )
    sim_panels += [
        panel("bar", "af-sim-consult", DV_SIM, "Consultations par délégation", 0, 8, 24, 16),
        panel("time", "af-sim-events", DV_SIM, "Événements dans le temps", 24, 8, 24, 16),
        panel("donut", "af-sim-donut", DV_SIM, "Répartition des consultations", 0, 24, 24, 16),
        panel("table", "af-sim-table", DV_SIM, "Détail par délégation", 24, 24, 24, 16),
    ]
    assert_layout(sim_panels)
    save_dashboard(
        "accessflow-activite-simulation-dashboard",
        "AccessFlow — Activité simulée",
        sim_desc,
        sim_panels,
        "2026-12-10T21:35:00.000Z",
        "2026-12-10T22:40:00.000Z",
    )

    ori_desc = "Prototype — données simulées. Proximité administrative uniquement, sans GPS ni temps de trajet."
    ori_kpis = [
        ("af-ori-kpi-deleg", "Délégations", "délégations", "cardinality", "delegation"),
        ("af-ori-kpi-occ", "Occupation", "pourcentage", "avg", "occupation_pourcent"),
        ("af-ori-kpi-wait", "Attente", "minutes", "avg", "attente_estimee_min"),
        ("af-ori-kpi-count", "Relevés", "relevés", "count", None),
        ("af-ori-kpi-presents", "Présents", "personnes", "avg", "presents"),
        ("af-ori-kpi-cap", "Capacité", "places", "avg", "capacite"),
    ]
    for index, (vis_id, title, label, agg_type, field) in enumerate(ori_kpis):
        save_vis(vis_id, title, ori_desc, metric_state(title, label, agg_type, field, KPI_BG[index % 2]), DV_OCC)
    state, colors = bars_state(
        "Occupation par délégation",
        "Occupation (%)",
        "avg",
        "occupation_pourcent",
        "delegation",
        16,
        scales["occ"],
        True,
        "Occupation (%)",
    )
    save_vis(
        "accessflow-orientation-occupation",
        "Occupation par délégation",
        ori_desc,
        state,
        DV_OCC,
        ui_state={"vis": {"colors": colors}},
    )
    state, colors = bars_state(
        "Attente par délégation",
        "Attente (min)",
        "avg",
        "attente_estimee_min",
        "delegation",
        16,
        scales["wait"],
        True,
        "Minutes",
    )
    save_vis(
        "accessflow-orientation-attente",
        "Attente par délégation",
        ori_desc,
        state,
        DV_OCC,
        ui_state={"vis": {"colors": colors}},
    )
    state, colors = bars_state(
        "Évolution de l'occupation",
        "Occupation (%)",
        "avg",
        "occupation_pourcent",
        "snapshot_time",
        16,
        scales["evo"],
        False,
        "Occupation (%)",
        interval="1h",
    )
    save_vis(
        "accessflow-orientation-evolution",
        "Évolution de l'occupation",
        ori_desc,
        state,
        DV_OCC,
        ui_state={"vis": {"colors": colors}},
    )
    statut_colors = {
        "Normal": "#9EC1FF",
        "Chargé": "#3F82E0",
        "Saturé": "#174A99",
        "Sans capacité": "#0A2347",
    }
    save_vis(
        "af-ori-donut",
        "Répartition par statut",
        ori_desc,
        pie_state(
            "Répartition par statut",
            "count",
            None,
            {
                "id": "1",
                "enabled": True,
                "schema": "segment",
                "type": "filters",
                "params": {
                    "filters": [
                        {"input": {"query": "statut: normal", "language": "kuery"}, "label": "Normal"},
                        {"input": {"query": "statut: charge", "language": "kuery"}, "label": "Chargé"},
                        {"input": {"query": "statut: sature", "language": "kuery"}, "label": "Saturé"},
                        {"input": {"query": "statut: sans_capacite", "language": "kuery"}, "label": "Sans capacité"},
                    ]
                },
            },
            statut_colors,
            "Relevés",
        ),
        DV_OCC,
        ui_state={"vis": {"colors": statut_colors}},
    )
    save_vis(
        "af-ori-table",
        "Détail par délégation",
        ori_desc,
        table_state(
            "Détail par délégation",
            [
                {"type": "avg", "field": "occupation_pourcent", "label": "Occupation (%)"},
                {"type": "avg", "field": "attente_estimee_min", "label": "Attente (min)"},
                {"type": "avg", "field": "presents", "label": "Présents"},
                {"type": "avg", "field": "capacite", "label": "Capacité"},
            ],
            "2",
            "desc",
        ),
        DV_OCC,
    )
    ori_panels = kpi_row(
        [
            {"id": "k1", "vis": "af-ori-kpi-deleg", "dv": DV_OCC, "title": "Délégations"},
            {"id": "k2", "vis": "af-ori-kpi-occ", "dv": DV_OCC, "title": "Occupation"},
            {"id": "k3", "vis": "af-ori-kpi-wait", "dv": DV_OCC, "title": "Attente"},
            {"id": "k4", "vis": "af-ori-kpi-count", "dv": DV_OCC, "title": "Relevés"},
            {"id": "k5", "vis": "af-ori-kpi-presents", "dv": DV_OCC, "title": "Présents"},
            {"id": "k6", "vis": "af-ori-kpi-cap", "dv": DV_OCC, "title": "Capacité"},
        ]
    )
    ori_panels += [
        panel("occ", "accessflow-orientation-occupation", DV_OCC, "Occupation par délégation", 0, 8, 24, 16),
        panel("wait", "accessflow-orientation-attente", DV_OCC, "Attente par délégation", 24, 8, 24, 16),
        panel("evo", "accessflow-orientation-evolution", DV_OCC, "Évolution de l'occupation", 0, 24, 24, 16),
        panel("donut", "af-ori-donut", DV_OCC, "Répartition par statut", 24, 24, 24, 16),
        panel("table", "af-ori-table", DV_OCC, "Détail par délégation", 0, 40, 48, 18),
    ]
    assert_layout(ori_panels)
    save_dashboard(
        "accessflow-orientation-simulation",
        "AccessFlow — Orientation patient (simulation)",
        ori_desc,
        ori_panels,
        "2026-12-11T14:20:00.000Z",
        "2026-12-12T12:00:00.000Z",
    )

    for dash_id in PROTECTED:
        obj = get(f"{KIBANA}/api/saved_objects/dashboard/{dash_id}")
        current = (
            obj.get("updated_at"),
            obj.get("version"),
            obj["attributes"].get("title"),
            obj["attributes"].get("panelsJSON"),
            obj["attributes"].get("description"),
        )
        if current != before[dash_id]:
            raise RuntimeError(f"protected dashboard changed: {dash_id}")

    expected = {
        "accessflow-nabeul": "AccessFlow — Indicateurs territoriaux de Nabeul",
        "accessflow-activite-simulation-dashboard": "AccessFlow — Activité simulée",
        "accessflow-orientation-simulation": "AccessFlow — Orientation patient (simulation)",
    }
    for dash_id, title in expected.items():
        obj = get(f"{KIBANA}/api/saved_objects/dashboard/{dash_id}")
        attrs = obj["attributes"]
        if attrs["title"] != title:
            raise RuntimeError(f"title mismatch {dash_id}: {attrs['title']!r}")
        blob = json.dumps(attrs, ensure_ascii=False) + json.dumps(obj.get("references"), ensure_ascii=False)
        if "â€" in blob or "Ã©" in blob or "Ã‰" in blob or "dÃ©" in blob:
            raise RuntimeError(f"mojibake left in {dash_id}")
        panels = json.loads(attrs["panelsJSON"])
        ref_names = {ref["name"] for ref in obj["references"]}
        colors = []
        for item in panels:
            vis_name = f"{item['panelIndex']}:{item['panelRefName']}"
            if vis_name not in ref_names:
                raise RuntimeError(f"missing reference {vis_name}")
            vis_id = next(ref["id"] for ref in obj["references"] if ref["name"] == vis_name)
            vis = get(f"{KIBANA}/api/saved_objects/visualization/{vis_id}")
            vis_blob = json.dumps(vis["attributes"], ensure_ascii=False)
            if "â€" in vis_blob or "Ã©" in vis_blob or "Ã‰" in vis_blob:
                raise RuntimeError(f"mojibake in vis {vis_id}")
            state = json.loads(vis["attributes"]["visState"])
            ui = json.loads(vis["attributes"].get("uiStateJSON") or "{}")
            walk_colors(state, colors)
            walk_colors(ui, colors)
            if state["type"] == "metric":
                style = state["params"]["metric"]["style"]
                if style.get("bgColor") is not True or not is_blue(style.get("bgFill")):
                    raise RuntimeError(f"metric without blue background {vis_id}")
                if state["params"]["metric"].get("metricColorMode") != "None":
                    raise RuntimeError(f"metric color mode {vis_id}")
        foreign = [color for color in colors if not is_blue(color)]
        if foreign:
            raise RuntimeError(f"non-blue colors in {dash_id}: {sorted(set(foreign))}")
        print(dash_id, "panels", len(panels), "colors", len(set(colors)), "time", attrs.get("timeFrom"), attrs.get("timeTo"))

    print("protected unchanged")
    print("done")


if __name__ == "__main__":
    main()
