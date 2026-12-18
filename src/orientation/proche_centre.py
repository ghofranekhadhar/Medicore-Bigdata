"""Classe les centres réellement géolocalisés par distance à vol d'oiseau.

Les distances sont calculées par Haversine, donc ne représentent ni un trajet
routier ni un temps de parcours. L'affluence et les capacités restent simulées.
"""
from __future__ import annotations

import csv
import json
import math

from .centres import charger_centres, statut_centre
from .geocoder_centres import charger_limites, est_dans_delegation
from .recommandation import PARAM, ROOT, attente_estimee

POSITIONS = ROOT / 'data/geographie/centres_geo.csv'
RAYON_TERRE_KM = 6371.0088
VOISINAGE = ROOT / 'data/geographie/voisinage_delegations.csv'
DELEGATIONS_GEOJSON = ROOT / 'data/geographie/delegations_nabeul.geojson'

# Seuils d'occupation depuis la config (en mode urgence, écarter les centres chargés)
SEUIL_CHARGE_URGENCE = PARAM.get('seuils_occupation_pourcent', {}).get('normal_max_exclusif', 70)


def haversine_km(lat_a, lon_a, lat_b, lon_b):
    """Distance orthodromique en kilomètres entre deux positions WGS84."""
    lat_a, lon_a, lat_b, lon_b = map(math.radians, (lat_a, lon_a, lat_b, lon_b))
    a = (math.sin((lat_b - lat_a) / 2) ** 2
         + math.cos(lat_a) * math.cos(lat_b) * math.sin((lon_b - lon_a) / 2) ** 2)
    return RAYON_TERRE_KM * 2 * math.asin(math.sqrt(a))


def charger_positions():
    """Retient les coordonnées saisies, vérifiées manuellement ou estimées."""
    positions = []
    with POSITIONS.open(encoding='utf-8-sig', newline='') as handle:
        for row in csv.DictReader(handle):
            niveau = row.get('niveau_confiance', '')
            # Accepter verifie_manuel et estime
            if niveau not in ('verifie_manuel', 'estime'):
                continue
            try:
                row['lat'], row['lon'] = float(row['lat']), float(row['lon'])
            except (KeyError, TypeError, ValueError):
                continue
            positions.append(row)
    return positions


def charger_delegations():
    """Charge les noms des délégations depuis le CSV."""
    delegations = {}
    with (ROOT / 'results/geographie/indicateurs_delegations.csv').open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            delegations[int(r['Code delegation population'])] = r['Delegation']
    return delegations


def charger_voisinage():
    """Charge le graphe de voisinage : {code -> set(codes_voisins)}."""
    voisins = {}
    with VOISINAGE.open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            a, b = int(r['code_a']), int(r['code_b'])
            if a not in voisins:
                voisins[a] = set()
            if b not in voisins:
                voisins[b] = set()
            voisins[a].add(b)
            voisins[b].add(a)
    return voisins


def detecter_delegation(lat, lon):
    """Détecte la délégation du patient à partir de sa position.
    
    Retourne le code de délégation ou None si hors limites ou erreur.
    """
    limites = charger_limites()
    for code, limits in limites.items():
        if est_dans_delegation(lat, lon, code, limites):
            return code
    return None


def infos_centres(redis_client):
    """Joint le référentiel et le hash Redis d'affluence simulée par centre."""
    presents = redis_client.hgetall('accessflow:occupation:centres')
    capacite = PARAM['places_par_centre']
    out = {}
    for centres in charger_centres().values():
        for centre in centres:
            value = max(0, int(presents.get(centre['centre_id'], 0)))
            out[centre['centre_id']] = {**centre, 'presents': value, 'capacite': capacite,
                                        'statut_code': statut_centre(value, capacite)}
    return out


def centres_geolocalises(redis_client):
    """Centres avec position (vérifiée ou estimée), avec occupation et confiance."""
    infos = infos_centres(redis_client)
    out = []
    for position in charger_positions():
        centre = infos.get(position['centre_id'])
        if centre:
            statut = {'calme': 'calme', 'normal': 'normal', 'charge': 'chargé',
                      'sature': 'saturé'}[centre['statut_code']]
            out.append({**centre, 'delegation_code': int(position['delegation_code']),
                        'lat': position['lat'], 'lon': position['lon'], 'statut': statut,
                        'niveau_confiance': position['niveau_confiance']})
    return out


def est_dans_nabeul(lat, lon):
    """Contrôle numérique sur les limites disponibles, sans déclarer leur CRS."""
    limites = charger_limites()
    return any(est_dans_delegation(lat, lon, code, limites) for code in limites)


def classer_centres(lat, lon, urgence, redis_client, positions=None, infos=None):
    """Retourne les centres classés et le premier centre non saturé.

    Classement : par distance croissante, écarte les saturés et ceux avec attente
    trop longue, puis bascule vers les délégations voisines si besoin.
    Les distances estimées sont préfixées par « ≈ ».
    
    En mode urgence, applique la règle de précaution : écarte les centres chargés
    (70-90% d'occupation) pour chercher des centres au statut normal à proximité.
    
    Calcule aussi trajet_min (distance / vitesse * 60) et total_min = trajet_min + attente_min.
    """
    if urgence not in {'normale', 'urgente'}:
        raise ValueError('urgence doit être normale ou urgente')
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError) as exc:
        raise ValueError('lat et lon doivent être numériques') from exc
    
    positions = charger_positions() if positions is None else positions
    infos = infos_centres(redis_client) if infos is None else infos
    delegations = charger_delegations()
    voisins = charger_voisinage()
    
    # Charger la vitesse moyenne depuis la config
    vitesse_kmh = PARAM.get('vitesse_moyenne_kmh_trajet_patient')
    
    # Détecter la délégation du patient
    delegation_patient = detecter_delegation(lat, lon)
    
    # Paramètres : seuil d'attente (minutes) et urgence
    # En attente "normale" : accepter jusqu'à ~30 min (2 vagues de 15 min)
    # En attente "urgente" : accepter jusqu'à ~15 min (1 vague)
    seuil_attente = 15 if urgence == 'urgente' else 30
    
    # Classer tous les centres avec distance, attente et info délégation
    ranked = []
    for position in positions:
        centre = infos.get(position['centre_id'])
        if centre is None:
            continue
        distance = haversine_km(lat, lon, float(position['lat']), float(position['lon']))
        # Calculer l'attente avec la formule existante
        attente = attente_estimee(centre['presents'], centre['capacite'])
        # Prefixer la distance si elle est estimée
        niveau = position.get('niveau_confiance', '')
        prefix = '≈ ' if niveau == 'estime' else ''
        distance_str = f"{prefix}{round(distance, 3)} km"
        
        # Calculer trajet_min (distance / vitesse * 60), arrondi à l'entier supérieur avec minimum 1 min
        trajet_min = None
        trajet_source = None
        if vitesse_kmh and vitesse_kmh > 0:
            trajet_min = max(1, math.ceil(distance / vitesse_kmh * 60))
            trajet_source = 'estimation'
        
        # Calculer total_min = trajet_min + attente_min
        total_min = None
        if trajet_min is not None and attente is not None:
            total_min = trajet_min + attente
        
        code_delegation = int(position['delegation_code'])
        delegation_nom = delegations.get(code_delegation, f'Code {code_delegation}')
        
        # Calculer le taux d'occupation (%)
        capacite = centre['capacite']
        taux_occupation = None
        if capacite > 0:
            taux_occupation = round(100 * centre['presents'] / capacite, 1)
        
        # Déterminer le statut selon les seuils de config (70 = charge, >90 = saturé)
        statut_calcule = centre['statut_code']
        
        ranked.append({
            **centre,
            'delegation_code': code_delegation,
            'delegation_nom': delegation_nom,
            'distance_km': round(distance, 3),
            'distance_affichee': distance_str,
            'attente_min': attente,
            'trajet_min': trajet_min,
            'trajet_source': trajet_source,
            'total_min': total_min,
            'niveau_confiance': niveau,
            'taux_occupation': taux_occupation,
            'raison': '',
        })
    
    if not ranked:
        return {
            'urgence': urgence,
            'message': 'positions des centres insuffisantes',
            'centres': [],
            'choisi': None,
            'delegation_patient': delegation_patient,
            'limite': 'Aucun centre avec une position vérifiée ou estimée n\'est disponible.',
            'trajet_source': 'estimation',
        }

    # Phase 1 : chercher dans la délégation du patient
    centres_delegation = [c for c in ranked if c['delegation_code'] == delegation_patient] if delegation_patient else []
    centres_delegation.sort(key=lambda c: (c['distance_km'], c['nom']))
    
    # Filtrer : non saturé ET attente acceptable ET (en urgence) pas chargé
    candidats = []
    for c in centres_delegation:
        # Écarter les saturés
        if c['statut_code'] == 'sature':
            continue
        # Écarter ceux avec attente trop longue
        if c['attente_min'] is not None and c['attente_min'] > seuil_attente:
            continue
        # En mode urgence, écarter les centres chargés (taux >= seuil de charge)
        if urgence == 'urgente' and c['taux_occupation'] is not None and c['taux_occupation'] >= SEUIL_CHARGE_URGENCE:
            continue
        candidats.append(c)
    
    if not candidats and delegation_patient:
        # Phase 2 : délégations voisines
        delegations_voisines = voisins.get(delegation_patient, set())
        centres_voisins = [c for c in ranked if c['delegation_code'] in delegations_voisines]
        centres_voisins.sort(key=lambda c: (c['distance_km'], c['nom']))
        
        for c in centres_voisins:
            # Écarter les saturés
            if c['statut_code'] == 'sature':
                continue
            # Écarter ceux avec attente trop longue
            if c['attente_min'] is not None and c['attente_min'] > seuil_attente:
                continue
            # En mode urgence, écarter les centres chargés (taux >= seuil de charge)
            if urgence == 'urgente' and c['taux_occupation'] is not None and c['taux_occupation'] >= SEUIL_CHARGE_URGENCE:
                continue
            candidats.append(c)
    
    # Phase 3 : si toujours pas de candidat ET pas de délégation détectée (test/edge case), utiliser tous les centres
    if not candidats and not delegation_patient:
        ranked.sort(key=lambda c: (c['distance_km'], c['nom']))
        candidats = [c for c in ranked
                     if c['statut_code'] != 'sature' and (c['attente_min'] is None or c['attente_min'] <= seuil_attente)]
    
    # Si toujours rien, sortir tous les centres classés avec raisons
    if not candidats:
        ranked.sort(key=lambda c: (c['distance_km'], c['nom']))
        for centre in ranked:
            if centre['statut_code'] == 'sature':
                centre['raison'] = 'écarté : saturé'
            elif urgence == 'urgente' and centre['taux_occupation'] is not None and centre['taux_occupation'] >= SEUIL_CHARGE_URGENCE:
                centre['raison'] = 'écarté : chargé en urgence'
            elif centre['attente_min'] and centre['attente_min'] > seuil_attente:
                centre['raison'] = 'écarté : attente trop longue'
            else:
                centre['raison'] = 'autre délégation'
        
        nb_ecartes_urgence = sum(1 for c in ranked 
                                 if urgence == 'urgente' and c['taux_occupation'] is not None 
                                 and c['taux_occupation'] >= SEUIL_CHARGE_URGENCE 
                                 and c['raison'] == 'écarté : chargé en urgence')
        
        return {
            'urgence': urgence,
            'message': None,
            'centres': ranked,
            'choisi': None,
            'delegation_patient': delegation_patient,
            'limite': 'Distance à vol d\'oiseau. Les positions de 89 centres sont estimées (démonstration). Trajet estimé à partir de la vitesse moyenne.',
            'seuil_attente_min': seuil_attente,
            'seuil_charge_pourcent': SEUIL_CHARGE_URGENCE,
            'nb_ecartes_urgence': nb_ecartes_urgence,
            'trajet_source': trajet_source,
        }
    
    # Classer tous les centres avec raisons explicitées
    chosen = candidats[0]
    ranked.sort(key=lambda c: (c['distance_km'], c['nom']))
    
    for centre in ranked:
        if centre['centre_id'] == chosen['centre_id']:
            centre['raison'] = 'choisi'
        elif centre['statut_code'] == 'sature':
            centre['raison'] = 'écarté : saturé'
        elif urgence == 'urgente' and centre['taux_occupation'] is not None and centre['taux_occupation'] >= SEUIL_CHARGE_URGENCE:
            centre['raison'] = 'écarté : chargé en urgence'
        elif centre['attente_min'] and centre['attente_min'] > seuil_attente:
            centre['raison'] = 'écarté : attente trop longue'
        elif centre['delegation_code'] != delegation_patient and delegation_patient:
            centre['raison'] = 'autre délégation : voisine'
        else:
            centre['raison'] = 'non retenu : plus éloigné'
    
    # Compter les centres écartés à cause de l'urgence (chargés)
    nb_ecartes_urgence = sum(1 for c in ranked 
                             if urgence == 'urgente' and c['taux_occupation'] is not None 
                             and c['taux_occupation'] >= SEUIL_CHARGE_URGENCE 
                             and c['raison'] == 'écarté : chargé en urgence')
    
    limite_msg = 'Distance à vol d\'oiseau. Les positions de 89 centres sont estimées (démonstration). Trajet estimé à partir de la vitesse moyenne.'
    return {
        'urgence': urgence,
        'message': None,
        'centres': ranked,
        'choisi': chosen,
        'delegation_patient': delegation_patient,
        'limite': limite_msg,
        'seuil_attente_min': seuil_attente,
        'seuil_charge_pourcent': SEUIL_CHARGE_URGENCE,
        'nb_ecartes_urgence': nb_ecartes_urgence,
        'trajet_source': trajet_source,
    }
