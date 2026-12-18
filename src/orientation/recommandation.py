"""Moteur d'orientation AccessFlow (version 2 : temps total = trajet + attente).

RÉEL     : nombre de centres par délégation, voisinage administratif,
           positions OpenStreetMap des chefs-lieux, temps de route OSRM.
SIMULÉ   : patients présents, places par centre, durée moyenne de consultation.
MÉTHODE  : poids du trajet en urgence, gain minimal, seuil de précaution
           (choix de conception, ni réels ni simulés).

Limite : le trajet est calculé de chef-lieu à chef-lieu, pas du domicile du patient
au centre exact (les 93 centres n'ont pas de GPS dans nos données).
"""
from __future__ import annotations

import csv
import json
import math
import os
from pathlib import Path

import redis

ROOT = Path(os.environ.get('ACCESSFLOW_ROOT', Path(__file__).resolve().parents[2]))
PARAM = json.loads((ROOT / 'config/orientation_parametres.json').read_text(encoding='utf-8'))
DUREE = PARAM['duree_moyenne_consultation_min']  # SIMULÉ
FICHIER_TRAJETS = ROOT / 'data/geographie/temps_trajet_chefs_lieux.csv'  # RÉEL (OSRM)

# Paramètres de MÉTHODE (modifiables dans le JSON, sinon valeurs par défaut).
POIDS_TRAJET = {
    'normale': float(PARAM.get('poids_trajet_normale', 1.0)),
    'urgente': float(PARAM.get('poids_trajet_urgente', 2.0)),
}
GAIN_MINIMAL = float(PARAM.get('gain_minimal_min', 5))
TRAJET_MAX_PRECAUTION = float(PARAM.get('trajet_max_precaution_urgence_min', 20))

LIB_STATUT = {'normal': 'normal', 'charge': 'chargé', 'sature': 'saturé', 'sans_capacite': 'sans centre'}

NOTE = ("Temps total estimé = temps de route réel (OSRM, de chef-lieu à chef-lieu) "
        "+ attente simulée. Les effectifs et les places sont simulés.")

ETIQUETTES = {
    'reel': ["nombre de centres par délégation", "voisinage administratif",
             "positions OpenStreetMap des chefs-lieux", "temps et distances de route (OSRM)"],
    'simule': ["patients présents", "places par centre", "durée moyenne de consultation"],
    'methode': ["poids du trajet en urgence", "gain minimal pour orienter", "seuil de précaution en urgence"],
}

LIMITES_FIXES = [
    "Trajet de chef-lieu à chef-lieu, pas du domicile du patient au centre exact.",
    "Position approximative du centre de la délégation pour El Mida, Takelsa et Beni Khalled.",
    "Affluence, places et durée de consultation simulées : ce n'est pas un état réel des centres.",
    "Temps de route en voiture, sans trafic ni transport en commun.",
]


def _m(v) -> str:
    return f"{round(v)} min"


# ───────────────────────── chargement des données ─────────────────────────

def charger_referentiel():
    data = {}
    with (ROOT / 'results/geographie/indicateurs_delegations.csv').open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            data[int(r['Code delegation population'])] = {
                'nom': r['Delegation'],
                'centres': int(r['Nombre de centres']),
            }
    voisins = {k: set() for k in data}
    with (ROOT / 'data/geographie/voisinage_delegations.csv').open(encoding='utf-8') as f:
        for r in csv.DictReader(f):
            a, b = int(r['code_a']), int(r['code_b'])
            voisins[a].add(b)
            voisins[b].add(a)
    return data, voisins


def charger_trajets():
    """{(code_depart, code_arrivee): {'minutes': x, 'km': y}} ; {} si le fichier est absent."""
    if not FICHIER_TRAJETS.exists():
        return {}
    out = {}
    with FICHIER_TRAJETS.open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            try:
                out[(int(r['code_a']), int(r['code_b']))] = {
                    'minutes': float(r['minutes']), 'km': float(r['km'])}
            except (KeyError, ValueError):
                continue  # ligne invalide ignorée, jamais remplacée par une valeur inventée
    return out


# ───────────────────────── attente, statut, états ─────────────────────────

def attente_estimee(presents: int, capacite: int):
    """Pas d'attente tant qu'il reste des places libres.
    Au-delà, chaque « vague » de patients en surplus (= capacité) ajoute une durée de consultation."""
    if capacite == 0:
        return None
    surplus = max(0, presents - capacite)
    return math.ceil(surplus / capacite) * DUREE


def statut_de(taux, capacite: int) -> str:
    if capacite == 0:
        return 'sans_capacite'
    if taux > 90:
        return 'sature'
    if taux >= 70:
        return 'charge'
    return 'normal'


def _calculer_etats(data, presents):
    out = {}
    for code, row in data.items():
        try:
            p = max(0, int(presents.get(str(code), 0)))
        except (TypeError, ValueError):
            p = 0
        cap = row['centres'] * PARAM['places_par_centre']
        taux = None if cap == 0 else round(100 * p / cap, 1)
        out[code] = {
            **row,
            'code': code,
            'presents': p,
            'capacite': cap,
            'occupation_pourcent': taux,
            'statut': statut_de(taux, cap),
            'attente_min': attente_estimee(p, cap),
        }
    return out


def etats(redis_client):
    data, _ = charger_referentiel()
    return _calculer_etats(data, redis_client.hgetall('accessflow:occupation:presents'))


# ───────────────────────── classement des alternatives ─────────────────────────

def _classer(code, states, voisins, trajets, urgence):
    poids = POIDS_TRAJET[urgence]
    ranked, exclus = [], []
    for c, st in states.items():
        if c == code:
            continue
        voisine = c in voisins[code]
        if not trajets and not voisine:
            continue  # mode dégradé : sans trajets, on ne regarde que les voisines directes
        if st['capacite'] == 0:
            exclus.append({'code': c, 'nom': st['nom'], 'raison': 'aucun centre'})
            continue
        if st['statut'] == 'sature':
            exclus.append({'code': c, 'nom': st['nom'], 'raison': 'saturée'})
            continue
        t = trajets.get((code, c))  # sens : du patient vers le candidat
        if trajets and t is None:
            exclus.append({'code': c, 'nom': st['nom'], 'raison': 'trajet inconnu'})
            continue
        trajet = t['minutes'] if t else None
        km = t['km'] if t else None
        att = st['attente_min']
        ranked.append({
            **st,
            'trajet_min': trajet,
            'trajet_km': km,
            'total_min': round((trajet or 0) + att, 1),
            'score': round(poids * (trajet or 0) + att, 1),
            'voisine_directe': voisine,
        })
    # Égalités : score, puis attente, puis occupation, puis nom (ordre stable et reproductible).
    ranked.sort(key=lambda o: (o['score'], o['attente_min'], o['occupation_pourcent'], o['nom']))
    for i, o in enumerate(ranked, 1):
        o['rang'] = i
    return ranked, exclus


# ───────────────────────── niveau de confiance ─────────────────────────

NIVEAUX = ['faible', 'moyenne', 'elevee']


def _baisser(n):
    return NIVEAUX[max(0, NIVEAUX.index(n) - 1)]


def _confiance(motif, cur, choisie, ranked, ecart, trajets_ok, affluence_ok):
    if not trajets_ok:
        return {'niveau': 'faible', 'raisons': [
            "Fichier des temps de trajet absent : classement sur l'attente seule, voisines directes uniquement."]}
    if not affluence_ok:
        return {'niveau': 'faible', 'raisons': [
            "Aucune donnée d'affluence reçue (Redis vide) : tous les effectifs valent 0."]}
    niveau, raisons = 'elevee', []
    if motif == 'aucune_alternative':
        return {'niveau': 'moyenne', 'raisons': [
            "Aucune alternative utilisable : rester est la seule issue, sans garantie sur l'attente."]}
    if motif == 'aucun_centre':
        raisons.append("Aucun centre dans la délégation : l'orientation est obligatoire.")
    elif motif == 'places_disponibles':
        if cur['statut'] == 'charge':
            niveau = 'moyenne'
            raisons.append(f"{cur['nom']} est chargée ({cur['occupation_pourcent']} %) : la situation peut basculer vite.")
        else:
            raisons.append("Des places sont largement disponibles sur place.")
    elif motif == 'precaution_urgence':
        niveau = 'moyenne'
        raisons.append("Orientation de précaution : aucune attente n'est encore estimée sur place.")
    elif ecart is not None:
        # L'écart est en minutes RÉELLES (total contre total), comme dans le tableau.
        if ecart < GAIN_MINIMAL:
            niveau = 'faible'
            if ecart < 1:
                raisons.append("Écart de moins d'une minute entre rester et partir.")
            else:
                raisons.append(f"Écart de seulement {_m(ecart)} entre rester et partir.")
        elif ecart < 2 * GAIN_MINIMAL:
            niveau = 'moyenne'
            raisons.append(f"Écart modéré de {_m(ecart)} entre rester et partir.")
        else:
            raisons.append(f"Écart net de {_m(ecart)} entre rester et partir.")
    if choisie and choisie['statut'] == 'charge':
        niveau = _baisser(niveau)
        raisons.append(f"{choisie['nom']} est elle-même chargée ({choisie['occupation_pourcent']} %).")
    if (choisie and len(ranked) >= 2 and ranked[0] is choisie
            and abs(ranked[1]['score'] - ranked[0]['score']) <= 1):
        niveau = _baisser(niveau)
        raisons.append(f"{ranked[1]['nom']} est presque à égalité avec {ranked[0]['nom']}.")
    return {'niveau': niveau, 'raisons': raisons}


# ───────────────────────── décision ─────────────────────────

def _txt_trajet(o):
    return f"{_m(o['trajet_min'])} de route" if o['trajet_min'] is not None else "trajet inconnu"


def recommander(code, urgence, redis_client):
    data, voisins = charger_referentiel()
    code = int(code)
    if code not in data:
        raise ValueError('Délégation inconnue')
    presents = redis_client.hgetall('accessflow:occupation:presents')
    affluence_ok = bool(presents)
    states = _calculer_etats(data, presents)
    trajets = charger_trajets()
    trajets_ok = bool(trajets)
    cur = states[code]
    poids = POIDS_TRAJET[urgence]
    ranked, exclus = _classer(code, states, voisins, trajets, urgence)
    best = ranked[0] if ranked else None

    # --- Raisonnement lisible (affiché tel quel sur la page) ---
    rais = []
    if cur['capacite'] == 0:
        rais.append(f"{cur['nom']} n'a aucun centre recensé (donnée réelle) : on ne peut pas y rester.")
    else:
        rais.append(f"{cur['nom']} : {cur['presents']} présents pour {cur['capacite']} places "
                    f"({cur['occupation_pourcent']} %, {LIB_STATUT[cur['statut']]}), "
                    f"attente estimée {_m(cur['attente_min'])} (simulation).")
    if poids == 1:
        rais.append("Méthode : temps total = trajet + attente.")
    else:
        rais.append(f"Méthode (urgence) : le trajet compte ×{poids:g} dans le classement "
                    f"(score = {poids:g} × trajet + attente) ; le total affiché reste trajet + attente.")
    if not trajets_ok:
        rais.append("Fichier de trajets introuvable : mode dégradé, voisines directes et attente seule.")
    for o in ranked[:3]:
        rais.append(f"{o['rang']}. {o['nom']} ({'voisine directe' if o['voisine_directe'] else 'non voisine'}) : "
                    f"{_txt_trajet(o)} + {_m(o['attente_min'])} d'attente = {_m(o['total_min'])} au total.")
    if exclus:
        rais.append("Écartées : " + ", ".join(f"{e['nom']} ({e['raison']})" for e in exclus) + ".")

    decision = motif = alt = gain = ecart = None

    # 1) Aucun centre recensé : toujours orienter.
    if cur['capacite'] == 0:
        if best:
            decision, motif, alt = 'orienter', 'aucun_centre', best
            phrase = (f"Aucun centre recensé à {cur['nom']} : allez à {best['nom']} ({_txt_trajet(best)}, "
                      f"attente estimée {_m(best['attente_min'])}, environ {_m(best['total_min'])} au total).")
        else:
            decision, motif = 'aucune_option', 'aucune_alternative'
            phrase = (f"Aucun centre recensé à {cur['nom']} et aucune autre délégation n'est utilisable "
                      "(saturées ou trajets inconnus).")

    # 2) Délégation saturée : partir seulement si le gain est réel.
    elif cur['statut'] == 'sature':
        reste = cur['attente_min']  # rester = 0 min de trajet + attente sur place
        if not best:
            decision, motif = 'aucune_option', 'aucune_alternative'
            phrase = (f"{cur['nom']} est saturée et aucune alternative n'est utilisable : "
                      "restez et signalez votre urgence à l'accueil.")
        elif best['score'] + GAIN_MINIMAL <= reste:
            decision, motif, alt = 'orienter', 'saturation', best
            gain = round(reste - best['total_min'], 1)
            ecart = reste - best['total_min']  # CORRIGÉ : minutes réelles (avant : best['score'])
            phrase = (f"{cur['nom']} est saturée ({cur['occupation_pourcent']} %) : allez à {best['nom']}. "
                      f"Environ {_m(best['total_min'])} au total ({_txt_trajet(best)} + "
                      f"{_m(best['attente_min'])} d'attente) contre {_m(reste)} sur place, "
                      f"soit {_m(gain)} gagnées.")
            rais.append(f"Décision : partir fait gagner {_m(gain)}, au-dessus du seuil de {_m(GAIN_MINIMAL)}.")
        else:
            decision, motif = 'rester', 'trajet_trop_long'
            ecart = abs(reste - best['total_min'])  # CORRIGÉ : minutes réelles (avant : best['score'])
            possible = reste - best['total_min']
            if possible <= 0:
                pourquoi = f"la meilleure, {best['nom']}, coûterait {_m(best['total_min'])} au total"
            else:
                pourquoi = (f"la meilleure, {best['nom']}, ne ferait gagner que {_m(possible)} "
                            f"(seuil : {_m(GAIN_MINIMAL)})")
            phrase = (f"{cur['nom']} est saturée (attente estimée {_m(reste)}), mais le trajet annule l'intérêt de partir : "
                      f"{pourquoi}. Restez et signalez votre urgence à l'accueil.")
            rais.append("Décision : le trajet est plus long que l'attente économisée, on reste.")

    else:
        # 3) Urgence + délégation chargée : précaution vers une délégation « normale » proche.
        prec = None
        if urgence == 'urgente' and cur['statut'] == 'charge':
            prec = next((o for o in ranked if o['statut'] == 'normal'
                         and (o['trajet_min'] is None or o['trajet_min'] <= TRAJET_MAX_PRECAUTION)), None)
        if prec:
            decision, motif, alt = 'orienter', 'precaution_urgence', prec
            phrase = (f"Urgence : {cur['nom']} est chargée ({cur['occupation_pourcent']} %). Par précaution, "
                      f"{prec['nom']} (statut normal, {prec['occupation_pourcent']} %) est à {_txt_trajet(prec)}.")
            rais.append(f"Décision : {prec['nom']} est au statut normal et à moins de {_m(TRAJET_MAX_PRECAUTION)} de route.")
        else:
            # 4) Sinon : rester.
            decision, motif = 'rester', 'places_disponibles'
            phrase = (f"Restez à {cur['nom']} : des places sont disponibles "
                      f"(occupation {cur['occupation_pourcent']} %, aucune attente estimée).")
            if urgence == 'urgente' and cur['statut'] == 'charge':
                rais.append(f"Aucune délégation au statut normal à moins de {_m(TRAJET_MAX_PRECAUTION)} : on reste.")
            else:
                rais.append("Des places sont libres sur place : aller ailleurs ne ferait pas gagner de temps.")

    option_rester = None
    if cur['capacite'] > 0:
        option_rester = {
            'code': cur['code'], 'nom': cur['nom'], 'trajet_min': 0, 'trajet_km': 0,
            'attente_min': cur['attente_min'], 'total_min': cur['attente_min'],
            'statut': cur['statut'], 'occupation_pourcent': cur['occupation_pourcent'],
        }

    limites = list(LIMITES_FIXES)
    if not trajets_ok:
        limites.insert(0, "Fichier des temps de trajet introuvable : trajets non pris en compte.")
    if not affluence_ok:
        limites.insert(0, "Aucune donnée d'affluence dans Redis : tous les effectifs sont à 0.")

    return {
        'source': 'mixte',
        'urgence': urgence,
        'decision': decision,
        'motif': motif,
        'recommandation': phrase,
        'delegation': cur,
        'alternative': alt,
        'alternatives': ranked[:3],
        'exclues': exclus,
        'option_rester': option_rester,
        'gain_minutes': gain,
        'confiance': _confiance(motif, cur, alt, ranked, ecart, trajets_ok, affluence_ok),
        'raisonnement': rais,
        'etiquettes': ETIQUETTES,
        'limites': limites,
        'explication': NOTE,
        'parametres': {'poids_trajet': poids, 'gain_minimal_min': GAIN_MINIMAL,
                       'trajet_max_precaution_min': TRAJET_MAX_PRECAUTION},
    }


def client_redis(host='redis'):
    return redis.Redis(host=host, port=6379, decode_responses=True)