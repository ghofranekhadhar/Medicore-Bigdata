"""Produit des arrivées et départs fictifs pour le prototype d'orientation.

Modes :
  normal / saturation-hammamet : anciens modes aléatoires (inchangés).
  affluence : suit config/scenario_affluence.json (chaque délégation a un niveau
              cible, réparti de façon inégale entre ses centres).
"""
from __future__ import annotations
import argparse, csv, json, math, time, uuid
from datetime import datetime, timezone
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parents[2]


def delegations():
    with (ROOT / 'results/geographie/indicateurs_delegations.csv').open(encoding='utf-8-sig') as f:
        return [(int(r['Code delegation population']), r['Delegation']) for r in csv.DictReader(f)]


def reference():
    """code -> (nom, nombre de centres), comme le fait streaming_occupation.py."""
    with (ROOT / 'results/geographie/indicateurs_delegations.csv').open(encoding='utf-8-sig') as f:
        return {int(r['Code delegation population']): (r['Delegation'], int(r['Nombre de centres']))
                for r in csv.DictReader(f)}


def centres_par_delegation():
    """code délégation -> liste des centre_id (fichier centres_reference.csv)."""
    out = {}
    with (ROOT / 'results/geographie/centres_reference.csv').open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            out.setdefault(int(r['delegation_code']), []).append(r['centre_id'])
    return out


def construire_plan(chemin, rng):
    """Calcule, pour chaque délégation avec des centres, la cible et le poids de chaque centre."""
    sc = json.loads(Path(chemin).read_text(encoding='utf-8'))
    places = json.loads((ROOT / 'config/orientation_parametres.json').read_text(encoding='utf-8'))['places_par_centre']
    ids = centres_par_delegation()
    cfg_all = {int(k): v for k, v in sc['delegations'].items()}
    plan = {}
    for code, (nom, nb) in sorted(reference().items()):
        capacite = nb * places
        if capacite == 0:
            continue  # pas de centre : aucun événement (donnée réelle)
        cfg = cfg_all.get(code, {'profil': sc['profil_par_defaut']})
        if 'presents' in cfg:
            cible = int(cfg['presents']); profil = 'personnalise'
        else:
            profil = cfg['profil']; cible = round(sc['profils'][profil] / 100 * capacite)
        centres = ids.get(code)
        if not centres:
            raise ValueError(f'Centres de référence absents pour la délégation {code}')
        poids = [rng.random() ** 2 + 0.05 for _ in centres]  # centres très inégaux
        # Plafond habituel : deux fois la capacité simulée. Une cible globale
        # supérieure (Hammamet = 130) impose un plafond minimal pour la préserver.
        plafond = max(2 * places, math.ceil(cible / len(centres)))
        plan[code] = {'nom': nom, 'profil': profil, 'capacite': capacite, 'cible': cible,
                      'centres': centres, 'poids': poids, 'plafond_centre': plafond,
                      'compte': {c: 0 for c in centres}}
    return plan


def evenement(run, code, nom, type_evenement, rng, centre_id=None):
    e = {'event_id': str(uuid.uuid4()), 'run_id': run,
         'event_time': datetime.now(timezone.utc).isoformat(),
         'delegation_code': code, 'delegation': nom, 'type_evenement': type_evenement,
         'urgence': 'urgente' if rng.random() < .2 else 'normale',
         'source': 'simulation', 'schema_version': '1.0'}
    if centre_id:
        e['centre_id'] = centre_id
    return e


def choisir_centre_arrivee(plan_delegation, rng):
    """Choisit un centre sous plafond dans la délégation, sans en créer."""
    disponibles = [c for c in plan_delegation['centres']
                   if plan_delegation['compte'][c] < plan_delegation['plafond_centre']]
    if not disponibles:
        raise RuntimeError(f"Plafond atteint pour {plan_delegation['nom']} avant la cible du scénario")
    poids = [plan_delegation['poids'][plan_delegation['centres'].index(c)] for c in disponibles]
    return rng.choices(disponibles, weights=poids)[0]


def mode_affluence(a, run, envoyer, rng):
    plan = construire_plan(a.scenario_file, rng)
    arrivees = departs = 0

    def arrivee(code):
        p = plan[code]
        c = choisir_centre_arrivee(p, rng)
        p['compte'][c] += 1
        return evenement(run, code, p['nom'], 'arrivee', rng, c)

    def depart(code):
        p = plan[code]
        occ = [c for c in p['centres'] if p['compte'][c] > 0]
        c = rng.choices(occ, weights=[p['compte'][x] for x in occ])[0]
        p['compte'][c] -= 1
        return evenement(run, code, p['nom'], 'depart', rng, c)

    # Phase 1 : remplissage rapide jusqu'à la cible de chaque délégation
    file = [code for code, p in plan.items() for _ in range(p['cible'])]
    rng.shuffle(file)
    for code in file:
        envoyer(arrivee(code)); arrivees += 1
        time.sleep(1 / max(a.fill_rate, .1))
    # Phase 2 : petites variations autour de la cible (le système reste « vivant »)
    end = time.monotonic() + a.duration
    codes = list(plan)
    while time.monotonic() < end:
        code = rng.choice(codes); p = plan[code]
        total = sum(p['compte'].values())
        p_arr = min(.8, max(.2, .5 + (p['cible'] - total) * .1))
        if total == 0 or rng.random() < p_arr:
            envoyer(arrivee(code)); arrivees += 1
        else:
            envoyer(depart(code)); departs += 1
        time.sleep(1 / max(a.rate, .1))
    bilan = {str(c): {'nom': p['nom'], 'profil': p['profil'], 'capacite': p['capacite'],
                      'cible': p['cible'], 'presents_envoyes': sum(p['compte'].values()),
                      'plafond_centre': p['plafond_centre'],
                      'par_centre': p['compte']} for c, p in plan.items()}
    rapport = ROOT / 'results/orientation/scenario_applique.json'
    rapport.parent.mkdir(parents=True, exist_ok=True)
    rapport.write_text(json.dumps(bilan, ensure_ascii=False, indent=2), encoding='utf-8')
    return arrivees, departs


def mode_ancien(a, run, envoyer, rng):
    ds = delegations(); count = arrivees = departs = 0
    end = time.monotonic() + a.duration
    while time.monotonic() < end:
        code, name = (1566, 'HAMMAMET') if a.scenario == 'saturation-hammamet' and rng.random() < .85 else rng.choice(ds)
        arrivee = a.scenario == 'saturation-hammamet' or rng.random() < .65
        envoyer(evenement(run, code, name, 'arrivee' if arrivee else 'depart', rng))
        arrivees += int(arrivee); departs += int(not arrivee)
        time.sleep(1 / max(a.rate, .1))
    return arrivees, departs


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--bootstrap', default='kafka:9092')
    p.add_argument('--topic', default='accessflow.occupation.v1')
    p.add_argument('--duration', type=int, default=30)
    p.add_argument('--rate', type=float, default=2)
    p.add_argument('--fill-rate', type=float, default=50, help='événements/s pendant le remplissage')
    p.add_argument('--scenario', choices=['normal', 'saturation-hammamet', 'affluence'], default='normal')
    p.add_argument('--scenario-file', default=str(ROOT / 'config/scenario_affluence.json'))
    p.add_argument('--run-id', default=None)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--dry-run', action='store_true', help="n'envoie rien à Kafka")
    a = p.parse_args()
    run = a.run_id or 'occupation-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    rng = Random(a.seed)
    envoyes = []
    if a.dry_run:
        envoyer = envoyes.append
    else:
        from kafka import KafkaProducer
        prod = KafkaProducer(bootstrap_servers=a.bootstrap,
                             value_serializer=lambda x: json.dumps(x).encode(), acks='all')
        envoyer = lambda e: (prod.send(a.topic, e).get(timeout=10), envoyes.append(1))
    arrivees, departs = (mode_affluence if a.scenario == 'affluence' else mode_ancien)(a, run, envoyer, rng)
    if not a.dry_run:
        prod.flush(); prod.close()
    print(json.dumps({'run_id': run, 'events': len(envoyes), 'arrivees': arrivees,
                      'departs': departs, 'scenario': a.scenario, 'source': 'simulation'}))


if __name__ == '__main__':
    main()
