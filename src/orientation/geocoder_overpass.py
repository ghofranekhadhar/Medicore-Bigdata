"""Rapproche les 93 centres avec les établissements OpenStreetMap via Overpass.

Les requêtes Overpass sont limitées au gouvernorat de Nabeul et effectuées
séquentiellement (un seul appel actif à la fois). Aucun
point de localité, chef-lieu ou centroïde n'est utilisé : sans correspondance
claire entre le centre et un établissement OSM situé dans sa délégation, la
ligne reste ``manquant`` avec latitude et longitude vides.

Usage (Internet requis) :
    $env:ACCESSFLOW_CONTACT_EMAIL = 'votre.adresse@example.com'
    python src/orientation/geocoder_overpass.py
"""
from __future__ import annotations

import csv
import json
import os
import re
import unicodedata
import urllib.parse
import urllib.request
from urllib.error import HTTPError, URLError
import time
from datetime import date
from pathlib import Path

try:  # exécution comme module de package (tests)
    from .geocoder_centres import SOURCE, OUTPUT, charger_limites, est_dans_delegation, normaliser
except ImportError:  # exécution directe : python src/orientation/geocoder_overpass.py
    from geocoder_centres import SOURCE, OUTPUT, charger_limites, est_dans_delegation, normaliser

ROOT = Path(__file__).resolve().parents[2]
RAW_OUTPUT = ROOT / 'data/geographie/osm_sante_nabeul.json'
REPORT = ROOT / 'results/geographie/rapport_geocodage_overpass.txt'
# Les miroirs sont essayés séquentiellement : jamais plus d'une requête active.
OVERPASS_SERVERS = (
    'https://overpass-api.de/api/interpreter',
    'https://lz4.overpass-api.de/api/interpreter',
    'https://overpass.private.coffee/api/interpreter',
)
MAX_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 30
FIELDS = ['centre_id', 'nom', 'localite', 'delegation_code', 'lat', 'lon',
          'niveau_confiance', 'nom_osm', 'source', 'date']


def user_agent():
    email = os.environ.get('ACCESSFLOW_CONTACT_EMAIL', '').strip()
    if not email:
        raise RuntimeError(
            "ACCESSFLOW_CONTACT_EMAIL est absente. Définissez une adresse de contact "
            "réelle avant d'interroger Overpass."
        )
    return f'AccessFlow-PFE-ITBS/1.0 (contact: {email})'


class OverpassUnavailable(RuntimeError):
    """Aucun miroir Overpass n'a accepté la requête après les trois essais."""


def all_coordinates(geometry):
    """Itère les coordonnées [lon, lat] de Polygon et MultiPolygon."""
    if geometry['type'] == 'Polygon':
        for ring in geometry['coordinates']:
            yield from ring
    elif geometry['type'] == 'MultiPolygon':
        for polygon in geometry['coordinates']:
            for ring in polygon:
                yield from ring


def bbox_nabeul(limites):
    """Emprise minimale des 16 limites Nabeul, calculée depuis le GeoJSON local."""
    points = [point for geometry in limites.values() for point in all_coordinates(geometry)]
    lons, lats = zip(*points)
    return f'{min(lats):.6f},{min(lons):.6f},{max(lats):.6f},{max(lons):.6f}'


def query_overpass(bbox):
    """Requête légère limitée à Nabeul : tags, nom et coordonnées de centre."""
    return f'''[out:json][timeout:90];
(
  nwr["amenity"~"^(clinic|doctors|hospital)$"]({bbox});
  nwr["healthcare"]({bbox});
);
out center tags;'''


def requete_overpass(bbox):
    """Interroge les miroirs, au plus trois cycles, sans requêtes parallèles."""
    query = query_overpass(bbox)
    data = urllib.parse.urlencode({'data': query}).encode('utf-8')
    failures = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        for server in OVERPASS_SERVERS:
            request = urllib.request.Request(
                server, data=data,
                headers={'User-Agent': user_agent(), 'Accept': 'application/json'},
            )
            try:
                with urllib.request.urlopen(request, timeout=120) as response:
                    payload = json.loads(response.read().decode('utf-8'))
                return {'source': 'OpenStreetMap/Overpass', 'server': server,
                        'date': date.today().isoformat(), 'query': query,
                        'elements': payload.get('elements', [])}
            except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
                failures.append(f'essai {attempt} {server}: {exc}')
                print(f'Échec Overpass : {failures[-1]}')
        if attempt < MAX_ATTEMPTS:
            print(f'Nouvel essai dans {RETRY_DELAY_SECONDS} secondes…')
            time.sleep(RETRY_DELAY_SECONDS)
    raise OverpassUnavailable(' ; '.join(failures))


def coordonnees(element):
    if 'lat' in element and 'lon' in element:
        return float(element['lat']), float(element['lon'])
    center = element.get('center') or {}
    if 'lat' in center and 'lon' in center:
        return float(center['lat']), float(center['lon'])
    return None


def tokens_significatifs(value):
    stop = {'csb', 's', 'soins', 'centre', 'sante', 'de', 'la', 'le', 'el', 'et',
            'base', 'health', 'care', 'medical', 'clinique'}
    return {token for token in normaliser(value).split()
            if token not in stop and len(token) >= 3}


def tags_localite(tags):
    """Valeurs de localisation disponibles dans OSM, pas de géocodage de repli."""
    keys = ('addr:city', 'addr:place', 'addr:suburb', 'is_in', 'place', 'locality')
    return ' '.join(str(tags.get(key, '')) for key in keys)


def nom_correspond_clairement(centre, osm_name):
    a, b = tokens_significatifs(centre), tokens_significatifs(osm_name)
    if not a or not b:
        return False
    common = a & b
    # Au moins deux mots communs, ou nom court et exactement identique.
    return len(common) >= 2 or normaliser(centre) == normaliser(osm_name)


def localite_correspond(row, tags):
    expected = tokens_significatifs(row['localite'])
    available = tokens_significatifs(tags_localite(tags))
    # Une localité vide dans OSM ne suffit pas ; la frontière seule ne remplace
    # pas le rapprochement localité demandé.
    return bool(expected and available and expected & available)


def candidats_osm(elements, row, limites):
    """Candidats établissement ayant nom, localité et délégation cohérents."""
    matches = []
    for element in elements:
        tags = element.get('tags') or {}
        osm_name = tags.get('name', '')
        point = coordonnees(element)
        if not osm_name or point is None:
            continue
        if not nom_correspond_clairement(row['nom'], osm_name):
            continue
        if not localite_correspond(row, tags):
            continue
        lat, lon = point
        if not est_dans_delegation(lat, lon, row['delegation_code'], limites):
            continue
        matches.append((element, lat, lon, osm_name))
    return matches


def ligne_manquante(row, jour, reason):
    return ({'centre_id': row['centre_id'], 'nom': row['nom'], 'localite': row['localite'],
             'delegation_code': row['delegation_code'], 'lat': '', 'lon': '',
             'niveau_confiance': 'manquant', 'nom_osm': '',
             'source': f'OpenStreetMap/Overpass ({reason})', 'date': jour})


def construire_lignes(centres, elements, limites, jour):
    """Repart de zéro : les anciennes positions approximatives sont supprimées."""
    rows, audit = [], []
    for centre in centres:
        matches = candidats_osm(elements, centre, limites)
        if len(matches) != 1:
            reason = 'aucune_correspondance_claire' if not matches else 'correspondances_ambiguës'
            rows.append(ligne_manquante(centre, jour, reason))
            audit.append((centre['centre_id'], centre['nom'], reason))
            continue
        element, lat, lon, osm_name = matches[0]
        identity = f"{element.get('type')}/{element.get('id')}"
        rows.append({'centre_id': centre['centre_id'], 'nom': centre['nom'],
                     'localite': centre['localite'], 'delegation_code': centre['delegation_code'],
                     'lat': lat, 'lon': lon, 'niveau_confiance': 'verifie',
                     'nom_osm': osm_name, 'source': f'OpenStreetMap/Overpass ({identity})',
                     'date': jour})
    return rows, audit


def positions_verifiees_distinctes(rows):
    """Détecte les positions répétées, sauf même élément OSM explicitement signalé."""
    seen = {}
    for row in rows:
        if row['niveau_confiance'] != 'verifie':
            continue
        position = (row['delegation_code'], row['lat'], row['lon'])
        previous = seen.get(position)
        if previous and previous['source'] != row['source']:
            return False
        seen[position] = row
    return True


def main():
    # Échec immédiat avant toute requête si le contact n'est pas fourni.
    user_agent()
    with SOURCE.open(encoding='utf-8-sig', newline='') as handle:
        centres = list(csv.DictReader(handle))
    if len(centres) != 93:
        raise ValueError(f'93 centres attendus, {len(centres)} lus.')

    limites = charger_limites()
    try:
        raw = requete_overpass(bbox_nabeul(limites))
    except OverpassUnavailable as exc:
        # Important : aucun fichier de résultats n'est modifié en cas d'échec.
        print('ÉCHEC FINAL OVERPASS : centres_geo.csv n’a pas été modifié.')
        print(exc)
        return 1
    RAW_OUTPUT.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding='utf-8')
    rows, audit = construire_lignes(centres, raw['elements'], limites, raw['date'])
    if not positions_verifiees_distinctes(rows):
        raise RuntimeError('Deux centres vérifiés ont la même position sans même élément OSM signalé.')
    with OUTPUT.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    with REPORT.open('w', encoding='utf-8') as handle:
        handle.write('RAPPROCHEMENT DES CENTRES AVEC OVERPASS\n')
        handle.write(f"Éléments OSM bruts : {len(raw['elements'])}\n")
        handle.write(f"Centres vérifiés : {sum(r['niveau_confiance'] == 'verifie' for r in rows)}\n")
        handle.write('Les anciennes positions approximatives de localité sont supprimées.\n')
        handle.write('Le CRS des limites administratives reste non confirmé.\n\n')
        for centre_id, nom, reason in audit:
            handle.write(f'- {centre_id} | {nom} | {reason}\n')
    print(json.dumps({'brut': str(RAW_OUTPUT), 'csv': str(OUTPUT),
                      'verifies': sum(r['niveau_confiance'] == 'verifie' for r in rows)},
                     ensure_ascii=False))


if __name__ == '__main__':
    raise SystemExit(main())
