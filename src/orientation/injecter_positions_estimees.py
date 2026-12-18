"""Injecte les 89 positions estimées dans centres_geo_manuel.csv pour fusion."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANUAL = ROOT / 'data/geographie/centres_geo_manuel.csv'
ESTIMEES = ROOT / 'data/geographie/centres-geo-manuel-complete.csv'

# Lire les positions estimées
estimees_by_id = {}
with ESTIMEES.open(encoding='utf-8', newline='') as f:
    reader = csv.DictReader(f)
    for row in reader:
        centre_id = row['centre_id']
        estimees_by_id[centre_id] = {
            'lat': row['lat'],
            'lon': row['lon'],
            'source': 'Estimation (repère de la localité)',
            'date': '2026-12-11'
        }

# Lire manuel, injecter, écrire
rows = []
with MANUAL.open(encoding='utf-8-sig', newline='') as f:
    reader = csv.DictReader(f)
    for row in reader:
        centre_id = row['centre_id']
        # Si vide et dans les estimées, injecter
        if not row['lat'].strip() and centre_id in estimees_by_id:
            row['lat'] = estimees_by_id[centre_id]['lat']
            row['lon'] = estimees_by_id[centre_id]['lon']
            row['source'] = estimees_by_id[centre_id]['source']
            row['date'] = estimees_by_id[centre_id]['date']
        rows.append(row)

# Écrire
with MANUAL.open('w', encoding='utf-8', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=['centre_id', 'nom', 'localite', 'delegation_nom', 'lat', 'lon', 'source', 'date'])
    writer.writeheader()
    writer.writerows(rows)

print(f'✓ {len([r for r in rows if r["source"].startswith("Estimation")])} positions estimées injectées.')
