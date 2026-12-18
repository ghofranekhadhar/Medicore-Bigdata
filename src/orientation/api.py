import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from .centres import detail_centres
from .proche_centre import centres_geolocalises, classer_centres, est_dans_nabeul
from .recommandation import ROOT, charger_trajets, client_redis, etats, recommander

app = FastAPI(title='AccessFlow Orientation (prototype)')


def _redis():
    return client_redis(os.environ.get('REDIS_HOST', 'redis'))


@app.get('/health')
def health():
    trajets = charger_trajets()
    return {'status': 'ok', 'source': 'mixte', 'racine': str(ROOT),
            'trajets_disponibles': bool(trajets), 'nb_trajets': len(trajets)}


@app.get('/etat')
def etat():
    return {'source': 'simulation', 'delegations': list(etats(_redis()).values())}


@app.get('/orientation')
def orientation(delegation: int, urgence: str = 'normale'):
    if urgence not in ('normale', 'urgente'):
        raise HTTPException(400, 'urgence doit être normale ou urgente')
    try:
        return recommander(delegation, urgence, _redis())
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.get('/centres/{delegation}')
def centres(delegation: int):
    """Détail d'affluence simulée des centres recensés d'une délégation."""
    try:
        return {'source': 'simulation', **detail_centres(delegation, _redis())}
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.get('/centre/{centre_id}/affluence')
def centre_affluence(centre_id: str):
    """Affluence temps réel RDV Odoo pour un centre (lit Redis)."""
    redis_client = _redis()
    try:
        en_attente_key = f"accessflow:rdv:real:en_attente:{centre_id}"
        attente_moyenne_key = f"accessflow:rdv:real:attente_moyenne:{centre_id}"
        
        en_attente = redis_client.get(en_attente_key)
        attente_moyenne = redis_client.get(attente_moyenne_key)
        
        return {
            'en_attente': int(en_attente) if en_attente and en_attente != 'NA' else 0,
            'attente_moyenne': int(attente_moyenne) if attente_moyenne and attente_moyenne != 'NA' else 'NA'
        }
    except (ValueError, TypeError):
        return {'en_attente': 0, 'attente_moyenne': 'NA'}


class ProcheCentreRequest(BaseModel):
    lat: float
    lon: float
    urgence: str = 'normale'


@app.post('/proche-centre')
def proche_centre(request: ProcheCentreRequest):
    """Orientation géométrique vers les centres vérifiés ou estimés."""
    try:
        return {'source_position': 'vérifiée (Google Maps) et estimée (localités)', 'source_affluence': 'simulation',
                **classer_centres(request.lat, request.lon, request.urgence, _redis())}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get('/centres-geo')
def centres_geo():
    """Centres avec positions vérifiées (Google Maps) ou estimées (localités), avec occupation simulée pour Leaflet."""
    return {'source_position': 'vérifiée (Google Maps) et estimée (localités)', 'source_affluence': 'simulation',
            'centres': centres_geolocalises(_redis())}


@app.get('/position-dans-nabeul')
def position_dans_nabeul(lat: float, lon: float):
    return {'dans_nabeul': est_dans_nabeul(lat, lon)}


@app.get('/chefs-lieux')
def chefs_lieux():
    """Coordonnées des chefs-lieux depuis chefs_lieux_osm.csv pour le fallback sans géolocalisation."""
    import csv
    from .recommandation import ROOT
    chefs = {}
    with (ROOT / 'data/geographie/chefs_lieux_osm.csv').open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            try:
                code = int(row['code'])
                chefs[code] = {
                    'code': code,
                    'delegation': row['delegation'],
                    'lat': float(row['lat']),
                    'lon': float(row['lon']),
                }
            except (ValueError, KeyError):
                pass
    return {'source': 'chefs-lieux OpenStreetMap', 'chefs_lieux': chefs}


@app.get('/delegations-geo')
def delegations_geo():
    """Limites des 16 délégations (GeoJSON) pour la carte de la vue d'ensemble."""
    from .proche_centre import DELEGATIONS_GEOJSON
    return json.loads(DELEGATIONS_GEOJSON.read_text(encoding='utf-8'))


# Page patient : le HTML/CSS/JS est dans page.html (même dossier).
# On le charge ici pour garder la variable PAGE (utilisée par les tests).
PAGE = (Path(__file__).with_name('page.html')).read_text(encoding='utf-8')


@app.get('/', response_class=HTMLResponse)
def page():
    return PAGE
