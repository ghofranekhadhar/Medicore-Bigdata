"""Tests du moteur d'orientation : données fictives, sans Redis ni CSV."""
import pytest

from src.orientation import recommandation as rec

# code: (nom, nombre de centres)
CODES = {1: ('Alpha', 4), 2: ('Beta', 4), 3: ('Gamma', 4), 4: ('Delta', 0), 5: ('Epsilon', 4)}
# Epsilon (5) n'est voisine de personne : sert à tester les candidats non voisins.
VOISINS = {1: {2, 3, 4}, 2: {1, 3}, 3: {1, 2}, 4: {1}, 5: set()}


class FauxRedis:
    def __init__(self, presents):
        self._p = presents

    def hgetall(self, cle):
        return dict(self._p)


def redis_avec(a=0, b=0, c=0, d=0, e=0):
    return FauxRedis({'1': a, '2': b, '3': c, '4': d, '5': e})


def faire_trajets(surcharges=None):
    """Tous les trajets = 20 min, sauf ceux listés. Les trajets sont asymétriques."""
    t = {(a, b): {'minutes': 20.0, 'km': 15.0} for a in CODES for b in CODES if a != b}
    base = {(1, 2): 16, (2, 1): 99, (1, 3): 30, (1, 4): 10, (4, 1): 12,
            (4, 2): 25, (4, 3): 40, (1, 5): 25}
    for k, v in {**base, **(surcharges or {})}.items():
        t[k] = {'minutes': float(v), 'km': float(v)}
    return t


@pytest.fixture
def monde(monkeypatch):
    data = {c: {'nom': n, 'centres': k} for c, (n, k) in CODES.items()}
    monkeypatch.setattr(rec, 'charger_referentiel', lambda: (data, VOISINS))
    monkeypatch.setattr(rec, 'charger_trajets', lambda: faire_trajets())
    monkeypatch.setitem(rec.PARAM, 'places_par_centre', 10)  # 4 centres = 40 places
    monkeypatch.setattr(rec, 'DUREE', 15)
    return data


def test_attente_par_vagues(monde):
    assert rec.attente_estimee(30, 40) == 0
    assert rec.attente_estimee(40, 40) == 0
    assert rec.attente_estimee(61, 40) == 15
    assert rec.attente_estimee(130, 40) == 45
    assert rec.attente_estimee(5, 0) is None


def test_statuts(monde):
    assert rec.statut_de(None, 0) == 'sans_capacite'
    assert rec.statut_de(69.9, 40) == 'normal'
    assert rec.statut_de(70, 40) == 'charge'
    assert rec.statut_de(90, 40) == 'charge'
    assert rec.statut_de(90.1, 40) == 'sature'


@pytest.mark.parametrize('urgence', ['normale', 'urgente'])
def test_forte_saturation_oriente(monde, urgence):
    x = rec.recommander(1, urgence, redis_avec(a=130))
    assert x['decision'] == 'orienter'
    assert x['motif'] == 'saturation'
    assert x['alternative']['code'] == 2
    assert x['alternative']['trajet_min'] == 16   # sens 1 -> 2 (et non 2 -> 1 = 99)
    assert x['gain_minutes'] == 29                # 45 min sur place - 16 min au total
    assert x['confiance']['niveau'] == 'elevee'


@pytest.mark.parametrize('urgence', ['normale', 'urgente'])
def test_trajet_trop_long_on_reste(monde, urgence):
    """Cas Hammamet : 15 min d'attente sur place contre 16 min au total ailleurs."""
    x = rec.recommander(1, urgence, redis_avec(a=61))
    assert x['decision'] == 'rester'
    assert x['motif'] == 'trajet_trop_long'
    assert x['confiance']['niveau'] == 'faible'
    assert '1 min' in ' '.join(x['confiance']['raisons'])  # écart en minutes réelles


def test_delegation_sans_centre_on_oriente(monde):
    x = rec.recommander(4, 'normale', redis_avec())
    assert x['decision'] == 'orienter'
    assert x['motif'] == 'aucun_centre'
    assert x['alternative']['code'] == 1          # la plus proche (12 min)
    assert x['option_rester'] is None


def test_voisines_saturees_mais_non_voisine_libre(monde):
    x = rec.recommander(1, 'normale', redis_avec(a=130, b=130, c=130))
    assert x['decision'] == 'orienter'
    assert x['alternative']['code'] == 5
    assert x['alternative']['voisine_directe'] is False
    assert {e['raison'] for e in x['exclues']} == {'saturée', 'aucun centre'}


def test_toutes_saturees_aucune_option(monde):
    x = rec.recommander(1, 'normale', redis_avec(a=130, b=130, c=130, e=130))
    assert x['decision'] == 'aucune_option'
    assert x['motif'] == 'aucune_alternative'
    assert x['alternative'] is None
    assert len(x['exclues']) == 4
    assert x['confiance']['niveau'] == 'moyenne'


def test_urgence_chargee_precaution(monde):
    x = rec.recommander(1, 'urgente', redis_avec(a=28))   # 70 % = chargé
    assert x['decision'] == 'orienter'
    assert x['motif'] == 'precaution_urgence'
    assert x['alternative']['code'] == 2                  # normal et à 16 min (<= 20)


def test_urgence_chargee_cible_trop_loin(monde, monkeypatch):
    monkeypatch.setattr(rec, 'charger_trajets', lambda: faire_trajets({(1, 2): 25}))
    x = rec.recommander(1, 'urgente', redis_avec(a=28))
    assert x['decision'] == 'rester'
    assert x['motif'] == 'places_disponibles'


def test_normale_chargee_reste_confiance_moyenne(monde):
    x = rec.recommander(1, 'normale', redis_avec(a=28))
    assert x['decision'] == 'rester'
    assert x['confiance']['niveau'] == 'moyenne'


def test_sans_fichier_trajets_mode_degrade(monde, monkeypatch):
    monkeypatch.setattr(rec, 'charger_trajets', lambda: {})
    x = rec.recommander(1, 'normale', redis_avec(a=130))
    assert x['confiance']['niveau'] == 'faible'
    assert all(o['voisine_directe'] for o in x['alternatives'])
    assert 'Fichier des temps de trajet introuvable' in x['limites'][0]


def test_redis_vide_confiance_faible(monde):
    x = rec.recommander(1, 'normale', FauxRedis({}))
    assert x['confiance']['niveau'] == 'faible'


def test_delegation_inconnue(monde):
    with pytest.raises(ValueError):
        rec.recommander(999, 'normale', redis_avec())
