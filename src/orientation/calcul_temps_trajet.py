"""Calcule UNE FOIS les temps de trajet routiers entre les chefs-lieux des 16 délégations.

Sources ouvertes :
  - OpenStreetMap / Nominatim : position du chef-lieu de chaque délégation ;
  - OSRM (router.project-osrm.org) : temps et distance en voiture entre chefs-lieux.
Limite : ce sont des trajets de chef-lieu à chef-lieu, PAS entre le patient et un centre précis.

À lancer sur le PC (Internet requis), depuis la racine du projet :
    python src/orientation/calcul_temps_trajet.py
Sorties :
    data/geographie/chefs_lieux_osm.csv
    data/geographie/temps_trajet_chefs_lieux.csv
"""
import csv
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(os.environ.get('ACCESSFLOW_ROOT', Path(__file__).resolve().parents[2]))
SORTIE = ROOT / 'data/geographie'
UA = {'User-Agent': 'AccessFlow-projet-etudiant/1.0 (usage academique)'}
# Cadre grossier autour du Cap Bon : rejette un mauvais géocodage.
LAT, LON = (36.2, 37.2), (10.3, 11.2)
# Noms écrits comme dans OpenStreetMap quand ils diffèrent du fichier d'indicateurs.
ALIAS = {
    'BOUARGOUB': 'Bou Argoub',
    'BOU ARGOUB': 'Bou Argoub',
    'DAR CHAABANE FEHRI': 'Dar Chaabane',
    'DAR CHAABANE EL FEHRI': 'Dar Chaabane',
    'HAMMAM GHEZAZ': 'Hammam El Ghezaz',
    'HAMMAM EL GHEZAZ': 'Hammam El Ghezaz',
}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))


def delegations():
    with (ROOT / 'results/geographie/indicateurs_delegations.csv').open(encoding='utf-8-sig') as f:
        return [(int(r['Code delegation population']), r['Delegation']) for r in csv.DictReader(f)]


def geocoder(nom):
    ville = ALIAS.get(nom.upper(), nom.title())
    for requete in (f'{ville}, Nabeul, Tunisie', f'{ville}, Tunisie'):
        q = urllib.parse.urlencode({'q': requete, 'format': 'json', 'limit': 1, 'countrycodes': 'tn'})
        res = get('https://nominatim.openstreetmap.org/search?' + q)
        time.sleep(1.1)  # règle d'usage de Nominatim : 1 requête par seconde maximum
        if res:
            lat, lon = float(res[0]['lat']), float(res[0]['lon'])
            if LAT[0] <= lat <= LAT[1] and LON[0] <= lon <= LON[1]:
                return lat, lon, res[0]['display_name']
    return None


def main():
    SORTIE.mkdir(parents=True, exist_ok=True)
    jour = date.today().isoformat()
    points, echecs = [], []
    for code, nom in delegations():
        g = geocoder(nom)
        if g is None:
            echecs.append(nom)
            print(f'ECHEC  {nom}')
            continue
        points.append((code, nom, *g))
        print(f'OK     {nom:<25} {g[0]:.5f}, {g[1]:.5f}  ({g[2][:60]})')

    if echecs:
        print('\nChefs-lieux introuvables :', ', '.join(echecs))
        print('Ajoutez-les dans ALIAS avec leur nom OpenStreetMap, puis relancez.')
        return

    with (SORTIE / 'chefs_lieux_osm.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['code', 'delegation', 'lat', 'lon', 'nom_osm', 'source', 'date'])
        for code, nom, lat, lon, osm in points:
            w.writerow([code, nom, lat, lon, osm, 'OpenStreetMap/Nominatim', jour])

    coords = ';'.join(f'{lon},{lat}' for _, _, lat, lon, _ in points)
    res = get(f'https://router.project-osrm.org/table/v1/driving/{coords}?annotations=duration,distance')
    if res.get('code') != 'Ok':
        raise SystemExit(f'Erreur OSRM : {res}')

    with (SORTIE / 'temps_trajet_chefs_lieux.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['code_a', 'code_b', 'minutes', 'km', 'source', 'date'])
        for i, a in enumerate(points):
            for j, b in enumerate(points):
                if i != j:
                    minutes = round(res['durations'][i][j] / 60, 1)
                    km = round(res['distances'][i][j] / 1000, 1)
                    w.writerow([a[0], b[0], minutes, km, 'OSRM (OpenStreetMap), voiture', jour])

    print(f'\n{len(points)} chefs-lieux, {len(points) * (len(points) - 1)} trajets enregistrés dans {SORTIE}')


if __name__ == '__main__':
    main()
