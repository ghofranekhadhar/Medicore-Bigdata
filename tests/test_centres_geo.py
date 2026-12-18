"""Contrat de qualité du fichier de géocodage des 93 centres."""
import csv
import shutil
import pytest

from src.orientation import geocoder_centres as geo
from src.orientation import geocoder_overpass as overpass
from src.orientation import fusionner_centres_manuel as manuel


def test_centres_geo_conserve_les_93_identifiants_et_coordonnees_coherentes():
    with geo.SOURCE.open(encoding='utf-8-sig', newline='') as f:
        reference = list(csv.DictReader(f))
    with geo.OUTPUT.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 93
    assert [row['centre_id'] for row in rows] == [row['centre_id'] for row in reference]
    for row in rows:
        if row['niveau_confiance'] in {'verifie', 'approximatif'}:
            assert row['lat'] != '' and row['lon'] != ''


def test_user_agent_exige_un_contact(monkeypatch):
    monkeypatch.delenv('ACCESSFLOW_CONTACT_EMAIL', raising=False)
    with pytest.raises(RuntimeError, match='ACCESSFLOW_CONTACT_EMAIL'):
        geo.user_agent()


def test_charger_limites_utilise_la_racine_du_conteneur(monkeypatch, tmp_path):
    """orientation-api définit ACCESSFLOW_ROOT=/work dans docker-compose."""
    target = tmp_path / 'data/geographie'
    target.mkdir(parents=True)
    shutil.copy(geo.BOUNDARIES, target / 'delegations_nabeul.geojson')
    monkeypatch.setenv('ACCESSFLOW_ROOT', str(tmp_path))
    limites = geo.charger_limites()
    assert len(limites) == 16


def test_centres_verifies_n_ont_pas_la_meme_position_sans_doublon_osm():
    distincts = [
        {'delegation_code': '1551', 'lat': '36.1', 'lon': '10.1',
         'niveau_confiance': 'verifie', 'source': 'OpenStreetMap/Overpass (node/1)'},
        {'delegation_code': '1551', 'lat': '36.2', 'lon': '10.2',
         'niveau_confiance': 'verifie', 'source': 'OpenStreetMap/Overpass (node/2)'},
    ]
    doublon_signale = distincts + [
        {'delegation_code': '1551', 'lat': '36.1', 'lon': '10.1',
         'niveau_confiance': 'verifie', 'source': 'OpenStreetMap/Overpass (node/1)'}]
    collision = distincts + [
        {'delegation_code': '1551', 'lat': '36.1', 'lon': '10.1',
         'niveau_confiance': 'verifie', 'source': 'OpenStreetMap/Overpass (way/2)'}]
    assert overpass.positions_verifiees_distinctes(distincts)
    assert overpass.positions_verifiees_distinctes(doublon_signale)
    assert not overpass.positions_verifiees_distinctes(collision)


def test_requete_overpass_est_limitee_a_l_emprise_nabeul():
    limites = geo.charger_limites()
    query = overpass.query_overpass(overpass.bbox_nabeul(limites))
    assert '[timeout:90]' in query
    assert 'out center tags;' in query
    assert 'amenity' in query and 'healthcare' in query


def test_modele_manuel_contient_les_93_centres_sans_coordonnees():
    reference = manuel.read_csv(geo.SOURCE)
    rows = manuel.read_csv(manuel.MANUAL)
    assert len(rows) == 93
    assert {row['centre_id'] for row in rows} == {row['centre_id'] for row in reference}
    for row in rows:
        # Le modèle peut ensuite être complété à la main, jamais par le code.
        assert bool(row['lat']) == bool(row['lon'])
        if row['lat']:
            assert row['source'] and row['date']


def test_fusion_manuelle_rejette_hors_delegation_et_doublon():
    reference = [
        {'centre_id': 'CSB-001', 'delegation_code': '1551', 'nom': 'A', 'localite': 'A'},
        {'centre_id': 'CSB-002', 'delegation_code': '1551', 'nom': 'B', 'localite': 'A'},
    ]
    manual = [
        {'centre_id': 'CSB-001', 'lat': '36.5', 'lon': '10.5', 'source': 'manuel', 'date': '2026-12-11'},
        {'centre_id': 'CSB-002', 'lat': '36.5', 'lon': '10.5', 'source': 'manuel', 'date': '2026-12-11'},
    ]
    accepted, alerts = manuel.validate_manual_rows(reference, manual, {1551: {
        'type': 'Polygon', 'coordinates': [[[10, 36], [11, 36], [11, 37], [10, 37], [10, 36]]]
    }})
    assert not accepted
    assert any('Positions identiques' in alert for alert in alerts)


def test_fusion_manuelle_accepte_positions_estimees_identiques():
    """Les positions estimées identiques (repère commun) sont acceptées avec avertissement."""
    reference = [
        {'centre_id': 'CSB-001', 'delegation_code': '1551', 'nom': 'A', 'localite': 'A'},
        {'centre_id': 'CSB-002', 'delegation_code': '1551', 'nom': 'B', 'localite': 'A'},
    ]
    manual = [
        {'centre_id': 'CSB-001', 'lat': '36.5', 'lon': '10.5', 'source': 'Estimation (repère de la localité)', 'date': '2026-12-11'},
        {'centre_id': 'CSB-002', 'lat': '36.5', 'lon': '10.5', 'source': 'Estimation (repère de la localité)', 'date': '2026-12-11'},
    ]
    accepted, alerts = manuel.validate_manual_rows(reference, manual, {1551: {
        'type': 'Polygon', 'coordinates': [[[10, 36], [11, 36], [11, 37], [10, 37], [10, 36]]]
    }})
    # Les deux centres estimés avec même position doivent être acceptés
    assert len(accepted) == 2
    assert 'CSB-001' in accepted
    assert 'CSB-002' in accepted
    # Un avertissement doit être affiché
    assert any('estimées' in alert and 'acceptées' in alert for alert in alerts)
