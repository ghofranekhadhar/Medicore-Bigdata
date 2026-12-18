"""Géocode avec prudence les 93 centres AccessFlow via OpenStreetMap/Nominatim.

Le programme n'invente aucune position : une localisation de centre est
acceptée seulement si le résultat Nominatim reprend une signature du nom du
centre. Un repli sur la localité est explicitement classé ``approximatif``.
Les géométries administratives servent uniquement à rejeter un point hors de
la délégation attendue ; le CRS de cette couche demeure à confirmer.

Usage (Internet requis, environ 2 minutes ou plus) :
    $env:ACCESSFLOW_CONTACT_EMAIL = 'votre.adresse@example.com'
    python src/orientation/geocoder_centres.py --reprendre
"""
from __future__ import annotations

import csv
import argparse
import json
import os
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from urllib.error import HTTPError, URLError
from datetime import date
from pathlib import Path

def racine_projet():
    """Racine commune : projet local ou volume `/work` de orientation-api."""
    return Path(os.environ.get('ACCESSFLOW_ROOT', Path(__file__).resolve().parents[2]))


ROOT = racine_projet()
SOURCE = ROOT / 'results/geographie/centres_reference.csv'
BOUNDARIES = ROOT / 'data/geographie/delegations_nabeul.geojson'
OUTPUT = ROOT / 'data/geographie/centres_geo.csv'
REPORT = ROOT / 'results/geographie/rapport_geocodage_centres.txt'
DELAY_SECONDS = 1.1
SERVICE_ERROR = None


class NominatimUnavailable(RuntimeError):
    """Le service a refusé ou interrompu les recherches : on ne le sollicite plus."""


def user_agent():
    """Construit un User-Agent transparent, avec un contact réel obligatoire."""
    email = os.environ.get('ACCESSFLOW_CONTACT_EMAIL', '').strip()
    if not email:
        raise RuntimeError(
            "ACCESSFLOW_CONTACT_EMAIL est absente. Définissez une adresse de contact "
            "réelle avant d'interroger Nominatim."
        )
    return f'AccessFlow-PFE-ITBS/1.0 (contact: {email})'


def normaliser(value):
    value = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', value).strip()


def signature_centre(nom):
    """Mots distinctifs d'un nom, sans les préfixes génériques de structure."""
    ignored = {'csb', 's', 'soins', 'centre', 'de', 'la', 'le', 'el', 'et'}
    return [word for word in normaliser(nom).split() if word not in ignored and len(word) >= 4]


def point_in_ring(point, ring):
    """Test rayon horizontal : point = (longitude, latitude)."""
    x, y = point
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > y) != (y2 > y):
            x_cross = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < x_cross:
                inside = not inside
    return inside


def point_in_geometry(point, geometry):
    if geometry['type'] == 'Polygon':
        rings = geometry['coordinates']
        return bool(rings) and point_in_ring(point, rings[0]) and not any(
            point_in_ring(point, hole) for hole in rings[1:])
    if geometry['type'] == 'MultiPolygon':
        return any(point_in_geometry(point, {'type': 'Polygon', 'coordinates': polygon})
                   for polygon in geometry['coordinates'])
    return False


def charger_limites():
    # Recalcule le chemin : le même mécanisme ACCESSFLOW_ROOT est utilisé à
    # l'exécution locale et dans le conteneur, sans dépendre du code copié.
    boundaries = racine_projet() / 'data/geographie/delegations_nabeul.geojson'
    data = json.loads(boundaries.read_text(encoding='utf-8'))
    if data.get('type') != 'FeatureCollection':
        raise ValueError('La couche Nabeul doit être un FeatureCollection.')
    return {int(feature['properties']['code_delegation_population']): feature['geometry']
            for feature in data['features']}


def est_dans_delegation(lat, lon, code, limites):
    """Contrôle numérique sur les coordonnées du fichier de limites existant.

    Cela ne déclare pas de CRS : la confirmation documentaire du CRS de la
    couche reste une condition avant tout usage cartographique de production.
    """
    geometry = limites.get(int(code))
    return geometry is not None and point_in_geometry((lon, lat), geometry)


def requete_nominatim(query):
    global SERVICE_ERROR
    if SERVICE_ERROR:
        raise NominatimUnavailable(SERVICE_ERROR)
    params = urllib.parse.urlencode({
        'q': query, 'format': 'jsonv2', 'limit': 5, 'countrycodes': 'tn',
    })
    request = urllib.request.Request(
        'https://nominatim.openstreetmap.org/search?' + params,
        headers={'User-Agent': user_agent(), 'Accept': 'application/json'},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode('utf-8'))
    except HTTPError as exc:
        SERVICE_ERROR = f'nominatim_http_{exc.code}'
        raise NominatimUnavailable(SERVICE_ERROR) from exc
    except URLError as exc:
        SERVICE_ERROR = 'nominatim_indisponible'
        raise NominatimUnavailable(SERVICE_ERROR) from exc
    time.sleep(DELAY_SECONDS)
    return result


def candidate(result, code, limites):
    try:
        lat, lon = float(result['lat']), float(result['lon'])
    except (KeyError, TypeError, ValueError):
        return None, 'coordonnees_invalides'
    if not est_dans_delegation(lat, lon, code, limites):
        return None, 'hors_delegation_attendue'
    return {'lat': lat, 'lon': lon, 'nom_osm': result.get('display_name', '')}, None


def chercher_centre(row, limites):
    """Retourne une ligne CSV et une raison d'audit si elle n'est pas trouvée."""
    base = {'centre_id': row['centre_id'], 'nom': row['nom'], 'localite': row['localite'],
            'delegation_code': row['delegation_code'], 'lat': '', 'lon': '',
            'niveau_confiance': 'manquant', 'nom_osm': '', 'source': '',
            'date': date.today().isoformat()}
    code = int(row['delegation_code'])
    query = f"{row['nom']}, {row['localite']}, {row['delegation_nom']}, Nabeul, Tunisie"
    try:
        centre = requete_nominatim(query)
    except NominatimUnavailable as exc:
        return base, str(exc)
    signature = signature_centre(row['nom'])
    for result in centre:
        text = normaliser(result.get('display_name', ''))
        if signature and any(word in text for word in signature):
            point, reason = candidate(result, code, limites)
            if point:
                return {**base, **point, 'niveau_confiance': 'verifie',
                        'source': 'OpenStreetMap/Nominatim (nom etablissement)'}, None
            return base, reason

    # Repli assumé : le point représente seulement la localité, jamais le centre.
    try:
        localite = requete_nominatim(f"{row['localite']}, {row['delegation_nom']}, Nabeul, Tunisie")
    except NominatimUnavailable as exc:
        return base, str(exc)
    for result in localite:
        point, reason = candidate(result, code, limites)
        if point:
            return {**base, **point, 'niveau_confiance': 'approximatif',
                    'source': 'OpenStreetMap/Nominatim (localite uniquement)'}, None
        if reason == 'hors_delegation_attendue':
            return base, reason
    return base, 'aucun_resultat'


def charger_resultats_existants(centres):
    """Lit le CSV existant et protège les lignes déjà trouvées lors d'une reprise."""
    if not OUTPUT.exists():
        return {}
    with OUTPUT.open(encoding='utf-8-sig', newline='') as handle:
        rows = {row['centre_id']: row for row in csv.DictReader(handle)}
    reference_ids = {row['centre_id'] for row in centres}
    return {centre_id: row for centre_id, row in rows.items() if centre_id in reference_ids}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--reprendre', action='store_true',
                        help='Ne géocode que les lignes encore marquées manquant.')
    args = parser.parse_args()
    # Échoue avant tout appel réseau si le contact n'est pas fourni.
    user_agent()
    limites = charger_limites()
    with SOURCE.open(encoding='utf-8-sig', newline='') as handle:
        centres = list(csv.DictReader(handle))
    if len(centres) != 93:
        raise ValueError(f'93 centres attendus, {len(centres)} lus.')

    existants = charger_resultats_existants(centres) if args.reprendre else {}
    rows, reasons = [], []
    for index, row in enumerate(centres, 1):
        precedent = existants.get(row['centre_id'])
        if precedent and precedent.get('niveau_confiance') != 'manquant':
            output, reason = precedent, None
            print(f"{index:02d}/93 {row['centre_id']} : conservé ({output['niveau_confiance']})")
        else:
            output, reason = chercher_centre(row, limites)
            print(f"{index:02d}/93 {row['centre_id']} : {output['niveau_confiance']}")
        rows.append(output)
        if reason:
            reasons.append((row['centre_id'], row['nom'], reason))

    fields = ['centre_id', 'nom', 'localite', 'delegation_code', 'lat', 'lon',
              'niveau_confiance', 'nom_osm', 'source', 'date']
    with OUTPUT.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    duplicate_names = {}
    for row in centres:
        duplicate_names.setdefault(normaliser(row['nom']), []).append(row['centre_id'])
    duplicates = [ids for ids in duplicate_names.values() if len(ids) > 1]
    counts = {level: sum(row['niveau_confiance'] == level for row in rows)
              for level in ('verifie', 'approximatif', 'manquant')}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    with REPORT.open('w', encoding='utf-8') as handle:
        handle.write('GÉOCODAGE DES CENTRES — RAPPORT DE PRUDENCE\n')
        handle.write(f"Centres traités : {len(rows)}\n")
        handle.write(f"Vérifiés : {counts['verifie']} ; approximatifs : {counts['approximatif']} ; manquants : {counts['manquant']}\n")
        handle.write('Le CRS des limites administratives reste non confirmé ; le contrôle de frontière est numérique et ne vaut pas confirmation du CRS.\n\n')
        handle.write('Rejets / absences :\n')
        for centre_id, nom, reason in reasons:
            handle.write(f'- {centre_id} | {nom} | {reason}\n')
        handle.write('\nNoms en doublon, conservés séparément :\n')
        for ids in duplicates:
            handle.write('- ' + ', '.join(ids) + '\n')
    print(json.dumps({'output': str(OUTPUT), 'counts': counts, 'duplicates': duplicates}, ensure_ascii=False))


if __name__ == '__main__':
    main()
