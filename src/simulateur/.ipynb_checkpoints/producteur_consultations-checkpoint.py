"""Producteur Kafka de consultations explicitement simulées pour AccessFlow.

Les délégations de référence sont lues dans la table validée. Aucune activité
réelle n'est produite ou transformée par ce programme.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from random import Random

from kafka import KafkaProducer


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap-servers", default="kafka:9092")
    parser.add_argument("--topic", default="accessflow.activite.v1")
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--rate", type=float, default=10.0, help="Messages par seconde (> 0).")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--run-id", default=None)
    parser.add_argument(
        "--reference",
        default="/home/jovyan/work/results/geographie/indicateurs_delegations.csv",
    )
    parser.add_argument(
        "--report",
        default="/home/jovyan/work/results/simulation/dernier_envoi.json",
    )
    return parser.parse_args()


def lire_delegations(chemin: str) -> list[dict[str, str]]:
    """Lit les codes/noms de délégation vérifiés et refuse une liste inattendue."""
    with open(chemin, encoding="utf-8-sig", newline="") as fichier:
        lignes = list(csv.DictReader(fichier))
    delegations = [
        {
            "code": ligne["Code delegation population"],
            "nom": ligne["Delegation"],
        }
        for ligne in lignes
    ]
    codes = {item["code"] for item in delegations}
    if len(delegations) != 16 or len(codes) != 16:
        raise ValueError("La référence doit contenir exactement 16 délégations uniques.")
    return delegations


def evenement(run_id: str, sequence: int, delegation: dict[str, str], horodatage: str, alea: Random) -> dict:
    """Construit un événement synthétique, identifiable et clairement séparé."""
    return {
        "event_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"accessflow/simulation/{run_id}/{sequence}")),
        "run_id": run_id,
        "event_time": horodatage,
        "delegation_code": int(delegation["code"]),
        "delegation": delegation["nom"],
        "consultation_type": alea.choice(["medecine_generale", "vaccination", "suivi_maternel"]),
        "nombre": 1,
        "source": "simulation",
        "schema_version": "1.0",
    }


def main() -> int:
    args = arguments()
    if args.count <= 0 or args.rate <= 0:
        raise ValueError("--count et --rate doivent être strictement positifs.")

    delegations = lire_delegations(args.reference)
    run_id = args.run_id or f"sim-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    alea = Random(args.seed)
    producteur = KafkaProducer(
        bootstrap_servers=args.bootstrap_servers,
        value_serializer=lambda valeur: json.dumps(valeur, ensure_ascii=False).encode("utf-8"),
        key_serializer=lambda valeur: valeur.encode("utf-8"),
        acks="all",
        retries=3,
    )
    debut = time.perf_counter()
    try:
        for sequence in range(args.count):
            delegation = delegations[sequence % len(delegations)]
            horodatage = datetime.now(timezone.utc).isoformat()
            message = evenement(run_id, sequence, delegation, horodatage, alea)
            producteur.send(args.topic, key=message["event_id"], value=message)
            cadence = (sequence + 1) / args.rate
            attente = debut + cadence - time.perf_counter()
            if attente > 0:
                time.sleep(attente)
        producteur.flush(timeout=30)
    finally:
        producteur.close(timeout=30)

    duree = time.perf_counter() - debut
    rapport = {
        "source": "simulation",
        "run_id": run_id,
        "topic": args.topic,
        "messages_envoyes": args.count,
        "debit_demande_messages_s": args.rate,
        "debit_observe_messages_s": args.count / duree if duree else None,
        "duree_secondes": duree,
        "delegations_reference": len(delegations),
        "termine_utc": datetime.now(timezone.utc).isoformat(),
    }
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    with open(args.report, "w", encoding="utf-8") as fichier:
        json.dump(rapport, fichier, ensure_ascii=False, indent=2)
    print(json.dumps(rapport, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
