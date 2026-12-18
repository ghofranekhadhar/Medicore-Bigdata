"""Réconcilie les compteurs Redis de simulation depuis MongoDB.

MongoDB est la source de vérité des événements de simulation validés. Le script
ne lit ni n'écrit aucune donnée réelle et ne modifie que deux clés Redis :
``accessflow:simulation:consultations_total`` et
``accessflow:simulation:consultations_par_delegation``.

Le compteur ``accessflow:simulation:rejets`` est volontairement préservé : les
rejets ne sont pas stockés dans MongoDB et ne peuvent donc pas être recalculés
à partir de cette collection.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable

import redis
from pymongo import MongoClient


PREFIX = "accessflow:simulation:"
TOTAL_KEY = f"{PREFIX}consultations_total"
BY_DELEGATION_KEY = f"{PREFIX}consultations_par_delegation"


def lire_agregats(collection) -> tuple[int, dict[str, int]]:
    """Retourne le total et les sommes par délégation MongoDB."""
    pipeline: Iterable[dict] = [
        {
            "$group": {
                "_id": "$delegation_code",
                "consultations": {"$sum": "$nombre"},
            }
        },
        {"$sort": {"_id": 1}},
    ]
    par_delegation = {
        str(ligne["_id"]): int(ligne["consultations"])
        for ligne in collection.aggregate(pipeline)
    }
    return sum(par_delegation.values()), par_delegation


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Réconcilie les compteurs Redis de simulation depuis MongoDB."
    )
    parser.add_argument("--mongo-uri", default="mongodb://mongodb:27017")
    parser.add_argument("--mongo-db", default="accessflow")
    parser.add_argument("--mongo-collection", default="activite_simulation")
    parser.add_argument("--redis-host", default="redis")
    parser.add_argument("--redis-port", type=int, default=6379)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Affiche les valeurs attendues sans modifier Redis.",
    )
    args = parser.parse_args()

    mongo = MongoClient(args.mongo_uri)
    collection = mongo[args.mongo_db][args.mongo_collection]
    total_mongo, par_delegation = lire_agregats(collection)

    client_redis = redis.Redis(
        host=args.redis_host, port=args.redis_port, decode_responses=True
    )
    client_redis.ping()

    avant_total = int(client_redis.get(TOTAL_KEY) or 0)
    avant_hash = {
        code: int(valeur)
        for code, valeur in client_redis.hgetall(BY_DELEGATION_KEY).items()
    }

    if not args.dry_run:
        # Pipeline transactionnel : seules les deux clés de compteurs sont remplacées.
        with client_redis.pipeline(transaction=True) as pipeline_redis:
            pipeline_redis.delete(TOTAL_KEY, BY_DELEGATION_KEY)
            pipeline_redis.set(TOTAL_KEY, total_mongo)
            if par_delegation:
                pipeline_redis.hset(BY_DELEGATION_KEY, mapping=par_delegation)
            pipeline_redis.execute()

    apres_total = int(client_redis.get(TOTAL_KEY) or 0)
    apres_hash = {
        code: int(valeur)
        for code, valeur in client_redis.hgetall(BY_DELEGATION_KEY).items()
    }
    somme_redis = sum(apres_hash.values())
    coherent = apres_total == total_mongo == somme_redis and apres_hash == par_delegation

    resultat = {
        "source_verite": f"MongoDB {args.mongo_db}.{args.mongo_collection}",
        "dry_run": args.dry_run,
        "redis_keys_modified": [] if args.dry_run else [TOTAL_KEY, BY_DELEGATION_KEY],
        "redis_key_preserved": f"{PREFIX}rejets",
        "mongo_total": total_mongo,
        "redis_total_before": avant_total,
        "redis_sum_by_delegation_before": sum(avant_hash.values()),
        "redis_total_after": apres_total,
        "redis_sum_by_delegation_after": somme_redis,
        "delegations": len(par_delegation),
        "coherent": coherent,
    }
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    mongo.close()
    return 0 if coherent else 1


if __name__ == "__main__":
    raise SystemExit(main())
