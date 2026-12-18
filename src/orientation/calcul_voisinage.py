"""Construit le voisinage administratif depuis les segments partagés du GeoJSON.

Le fichier de départ provient de la conversion contrôlée du TopoJSON officiel.
Cette étape compare les segments exacts des anneaux : aucun CRS, centroïde,
distance, GPS ou estimation spatiale n'est utilisé.
"""
from __future__ import annotations
import csv, json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/geographie/delegations_nabeul.geojson"
OUTPUT = ROOT / "data/geographie/voisinage_delegations.csv"

def rings(geometry):
    if geometry["type"] == "Polygon": return geometry["coordinates"]
    if geometry["type"] == "MultiPolygon": return [r for p in geometry["coordinates"] for r in p]
    raise ValueError(f"Géométrie non gérée: {geometry['type']}")

def edge(a, b):
    # Une frontière est identique indépendamment du sens de parcours.
    return tuple(sorted((tuple(a), tuple(b))))

def main():
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    features = data["features"]
    by_edge = defaultdict(set)
    labels = {}
    for feature in features:
        p = feature["properties"]
        code = int(p["code_delegation_population"])
        labels[code] = p["delegation_analyse"]
        for ring in rings(feature["geometry"]):
            for a, b in zip(ring, ring[1:]): by_edge[edge(a, b)].add(code)
    pairs = set()
    for owners in by_edge.values():
        if len(owners) == 2: pairs.add(tuple(sorted(owners)))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["code_a", "nom_a", "code_b", "nom_b"])
        writer.writeheader()
        for a, b in sorted(pairs): writer.writerow({"code_a":a,"nom_a":labels[a],"code_b":b,"nom_b":labels[b]})
    degree = defaultdict(int)
    for a,b in pairs: degree[a]+=1; degree[b]+=1
    assert len(labels) == 16 and len(degree) == 16 and min(degree.values()) >= 1
    print(json.dumps({"delegations":len(labels),"paires":len(pairs),"degres":dict(sorted(degree.items()))}, ensure_ascii=False))
if __name__ == "__main__": main()
