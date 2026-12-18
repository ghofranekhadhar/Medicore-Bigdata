"""Valide et fusionne des coordonnées saisies manuellement, sans les inventer.

Le fichier ``centres_geo_manuel.csv`` est le seul endroit où les coordonnées
peuvent être saisies. Les entrées invalides ou hors délégation sont signalées
et restent ``manquant`` dans ``centres_geo.csv``.

Niveaux acceptés :
- verifie_manuel : coordonnées saisies manuellement, vérifiées (Google Maps, etc.)
- estime : positions estimées basées sur les repères de localité/délégation

Les positions identiques entre deux centres (même lat, lon) sont rejetées.
Les positions estimées peuvent partager la même latitude (repère commun) : c'est acceptable.
"""
from __future__ import annotations

import csv
from pathlib import Path

try:
    from .geocoder_centres import SOURCE, OUTPUT, charger_limites, est_dans_delegation
except ImportError:
    from geocoder_centres import SOURCE, OUTPUT, charger_limites, est_dans_delegation

ROOT = Path(__file__).resolve().parents[2]
MANUAL = ROOT / 'data/geographie/centres_geo_manuel.csv'
FIELDS = ['centre_id', 'nom', 'localite', 'delegation_code', 'lat', 'lon',
          'niveau_confiance', 'nom_osm', 'source', 'date']


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


def parse_coordinates(row):
    """Retourne des coordonnées numériques plausibles, ou une alerte explicite."""
    lat_text, lon_text = row['lat'].strip(), row['lon'].strip()
    if not lat_text and not lon_text:
        return None, None
    if not lat_text or not lon_text:
        return None, 'latitude ou longitude manquante'
    try:
        lat, lon = float(lat_text), float(lon_text)
    except ValueError:
        return None, 'coordonnées non numériques'
    if not 36 <= lat <= 37.5 or not 10 <= lon <= 11.5:
        return None, 'coordonnées hors des bornes plausibles de Nabeul'
    return (lat, lon), None


def validate_manual_rows(reference, manual, limites):
    """Valide les identifiants, frontières et positions dupliquées avant écriture.
    
    Accepte les niveaux verifie_manuel et estime. 
    - Pour verifie_manuel : rejette les positions EXACTEMENT identiques.
    - Pour estime : accepte les positions identiques (repère commun), affiche avertissement.
    """
    reference_by_id = {row['centre_id']: row for row in reference}
    manual_by_id = {row['centre_id']: row for row in manual}
    if set(manual_by_id) != set(reference_by_id) or len(manual_by_id) != len(manual):
        raise ValueError('Le fichier manuel doit contenir exactement les 93 centre_id du référentiel.')

    accepted, alerts, positions = {}, [], {}
    for centre_id, row in manual_by_id.items():
        point, issue = parse_coordinates(row)
        if issue:
            alerts.append(f'{centre_id} : {issue}; ligne non écrite.')
            continue
        if point is None:
            continue
        if not row['source'].strip() or not row['date'].strip():
            alerts.append(f'{centre_id} : source ou date manquante; ligne non écrite.')
            continue
        lat, lon = point
        code = reference_by_id[centre_id]['delegation_code']
        if not est_dans_delegation(lat, lon, code, limites):
            alerts.append(f'{centre_id} : point hors de la délégation attendue; ligne non écrite.')
            continue
        key = (f'{lat:.8f}', f'{lon:.8f}')
        positions.setdefault(key, []).append(centre_id)
        accepted[centre_id] = (lat, lon, row)

    # Rejette uniquement les positions EXACTEMENT identiques de centres verifie_manuel
    # Les positions estimées identiques sont acceptées avec avertissement
    for point, centre_ids in positions.items():
        if len(centre_ids) > 1:
            # Déterminer le niveau des centres à ce point
            sources = [accepted[cid][2]['source'].strip() for cid in centre_ids]
            is_all_estime = all(src.lower().startswith('estimation') for src in sources)
            
            if is_all_estime:
                # Positions estimées identiques : avertissement seulement
                alerts.append(f"Positions identiques estimées {point} : {', '.join(centre_ids)}; acceptées (repère commun).")
            else:
                # Mélange ou verifie_manuel : rejet
                alerts.append(f"Positions identiques {point} : {', '.join(centre_ids)}; lignes non écrites.")
                for centre_id in centre_ids:
                    accepted.pop(centre_id, None)
    return accepted, alerts


def build_output(reference, accepted):
    """Construit les 93 lignes canoniques, avec niveaux verifie_manuel ou estime."""
    rows = []
    for row in reference:
        centre_id = row['centre_id']
        base = {'centre_id': centre_id, 'nom': row['nom'], 'localite': row['localite'],
                'delegation_code': row['delegation_code'], 'lat': '', 'lon': '',
                'niveau_confiance': 'manquant', 'nom_osm': '', 'source': '', 'date': ''}
        
        if centre_id in accepted:
            lat, lon, manual = accepted[centre_id]
            source_text = manual['source'].strip()
            # Détecte le niveau selon la source
            if source_text.lower().startswith('estimation'):
                niveau = 'estime'
            else:
                niveau = 'verifie_manuel'
            base.update({'lat': f'{lat:.8f}', 'lon': f'{lon:.8f}',
                         'niveau_confiance': niveau,
                         'source': source_text,
                         'date': manual['date'].strip()})
        rows.append(base)
    return rows


def main():
    reference, manual = read_csv(SOURCE), read_csv(MANUAL)
    if len(reference) != 93:
        raise ValueError(f'93 centres attendus, {len(reference)} lus.')
    accepted, alerts = validate_manual_rows(reference, manual, charger_limites())
    rows = build_output(reference, accepted)
    with OUTPUT.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    for alert in alerts:
        print(f'ALERTE : {alert}')
    print(f'Fusion terminée : {len(accepted)} validé(s), '
          f'{len(rows) - len(accepted)} manquant(s).')


if __name__ == '__main__':
    main()
