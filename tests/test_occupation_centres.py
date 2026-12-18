"""Tests du détail par centre, entièrement simulés et sans Redis réel."""
import csv
from random import Random

from fastapi.testclient import TestClient

from src.orientation import api
from src.orientation import centres
from src.simulateur import producteur_occupation as producteur


class FauxRedis:
    def __init__(self, values):
        self.values = values

    def hgetall(self, key):
        assert key == 'accessflow:occupation:centres'
        return self.values


def test_somme_des_centres_egale_total_delegation(monkeypatch):
    monkeypatch.setattr(centres, 'charger_centres', lambda: {1566: [
        {'centre_id': 'A', 'nom': 'Centre A'}, {'centre_id': 'B', 'nom': 'Centre B'}]})
    detail = centres.detail_centres(1566, FauxRedis({'A': '7', 'B': '11'}))
    assert detail['presents_total_centres'] == 18
    assert sum(c['presents'] for c in detail['centres']) == 18


def test_plan_affluence_plafonne_les_centres_et_garde_hammamet(monkeypatch):
    scenario = producteur.ROOT / 'config/scenario_affluence.json'
    plan = producteur.construire_plan(scenario, Random(42))
    hammamet = plan[1566]
    assert hammamet['cible'] == 130
    assert hammamet['plafond_centre'] >= 26
    # Le plafond rehaussé permet de respecter 130 sans ignorer de centre réel.
    assert len(hammamet['centres']) == 5
    assert hammamet['plafond_centre'] * len(hammamet['centres']) >= 130
    for _ in range(hammamet['cible']):
        centre = producteur.choisir_centre_arrivee(hammamet, Random(_))
        hammamet['compte'][centre] += 1
    assert sum(hammamet['compte'].values()) == 130
    assert max(hammamet['compte'].values()) <= hammamet['plafond_centre']


def test_route_centres_retourne_le_detail(monkeypatch):
    monkeypatch.setattr(api, '_redis', lambda: FauxRedis({'CSB-001': '3'}))
    monkeypatch.setattr(api, 'detail_centres', lambda code, redis: {
        'delegation_code': code, 'presents_total_centres': 3,
        'centres': [{'centre_id': 'CSB-001', 'nom': 'Centre test',
                     'capacite': 8, 'presents': 3, 'statut': 'normal', 'statut_code': 'normal'}]})
    response = TestClient(api.app).get('/centres/1551')
    assert response.status_code == 200
    assert response.json()['source'] == 'simulation'
    assert response.json()['presents_total_centres'] == 3
    assert response.json()['centres'][0]['statut'] == 'normal'


def test_correction_csntre_est_uniquement_a_l_affichage():
    with (centres.ROOT / 'results/geographie/centres_reference.csv').open(encoding='utf-8-sig') as f:
        source = next(row for row in csv.DictReader(f) if row['centre_id'] == 'CSB-002')
    assert source['nom'] == 'CSB CSNTRE DE NABEUL'
    affiches = centres.charger_centres()[1551]
    csb_002 = next(centre for centre in affiches if centre['centre_id'] == 'CSB-002')
    assert csb_002['nom'] == 'CSB CENTRE DE NABEUL'
