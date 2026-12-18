"""Détail d'occupation simulée par centre, sans changer la recommandation."""
from __future__ import annotations

import csv

from .recommandation import ROOT, PARAM

# Corrections limitées à l'affichage : la source CSV reste inchangée.
CORRECTIONS_AFFICHAGE = {'CSNTRE': 'CENTRE'}


def nom_affichage(nom):
    """Corrige les coquilles connues sans modifier le référentiel source."""
    for ancien, nouveau in CORRECTIONS_AFFICHAGE.items():
        nom = nom.replace(ancien, nouveau)
    return nom


def charger_centres():
    out = {}
    with (ROOT / 'results/geographie/centres_reference.csv').open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            code = int(row['delegation_code'])
            out.setdefault(code, []).append({'centre_id': row['centre_id'],
                                              'nom': nom_affichage(row['nom'])})
    return out


def statut_centre(presents, capacite):
    taux = 100 * presents / capacite
    if taux < 25:
        return 'calme'
    if taux < 70:
        return 'normal'
    if taux <= 100:
        return 'charge'
    return 'sature'


def detail_centres(code, redis_client):
    """Liste des centres avec somme vérifiable pour la délégation demandée."""
    code = int(code)
    grouped = charger_centres()
    if code not in grouped:
        raise ValueError('Délégation inconnue ou sans centre recensé')
    values = redis_client.hgetall('accessflow:occupation:centres')
    capacite = PARAM['places_par_centre']
    centres = []
    for centre in grouped[code]:
        presents = max(0, int(values.get(centre['centre_id'], 0)))
        statut_code = statut_centre(presents, capacite)
        libelles = {'calme': 'calme', 'normal': 'normal',
                    'charge': 'chargé', 'sature': 'saturé'}
        centres.append({**centre, 'capacite': capacite, 'presents': presents,
                        'statut': libelles[statut_code], 'statut_code': statut_code})
    return {'delegation_code': code, 'centres': centres,
            'presents_total_centres': sum(c['presents'] for c in centres)}
