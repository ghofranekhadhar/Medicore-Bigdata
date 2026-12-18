"""Spark Structured Streaming pour les consultations fictives AccessFlow.

Ce job ne traite que des messages `source == "simulation"` du topic dédié. Les
événements valides sont stockés dans une collection MongoDB séparée, les
compteurs sont préfixés dans Redis et les agrégats vont dans un index
Elasticsearch séparé. Les événements invalides sont rejetés et comptés.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

import redis
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from pyspark.sql import SparkSession, functions as F
from pyspark.sql.types import IntegerType, StringType, StructField, StructType


SCHEMA = StructType(
    [
        StructField("event_id", StringType(), True),
        StructField("run_id", StringType(), True),
        StructField("event_time", StringType(), True),
        StructField("delegation_code", IntegerType(), True),
        StructField("delegation", StringType(), True),
        StructField("consultation_type", StringType(), True),
        StructField("nombre", IntegerType(), True),
        StructField("source", StringType(), True),
        StructField("schema_version", StringType(), True),
    ]
)


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap-servers", default="kafka:9092")
    parser.add_argument("--topic", default="accessflow.activite.v1")
    parser.add_argument("--checkpoint", default="/home/jovyan/work/results/streaming/checkpoints/activite_simulation")
    parser.add_argument("--report", default="/home/jovyan/work/results/streaming/rapport_streaming_simulation.json")
    parser.add_argument("--max-seconds", type=int, default=45)
    parser.add_argument("--mongo-uri", default="mongodb://mongodb:27017")
    parser.add_argument("--mongo-db", default="accessflow")
    parser.add_argument("--mongo-collection", default="activite_simulation")
    parser.add_argument("--redis-host", default="redis")
    parser.add_argument("--elasticsearch-url", default="http://elasticsearch:9200")
    parser.add_argument("--index", default="accessflow-activite-simulation-v1")
    parser.add_argument("--reference", default="/home/jovyan/work/results/geographie/indicateurs_delegations.csv")
    return parser.parse_args()


def references(chemin: str) -> dict[int, str]:
    with open(chemin, encoding="utf-8-sig", newline="") as fichier:
        lignes = list(csv.DictReader(fichier))
    resultat = {int(ligne["Code delegation population"]): ligne["Delegation"] for ligne in lignes}
    if len(resultat) != 16:
        raise ValueError("La référence validée doit contenir exactement 16 délégations.")
    return resultat


def fenetre_cinq_minutes(horodatage: str) -> tuple[str, str]:
    instant = datetime.fromisoformat(horodatage.replace("Z", "+00:00"))
    instant = instant.astimezone(timezone.utc).replace(second=0, microsecond=0)
    debut = instant.replace(minute=instant.minute - (instant.minute % 5))
    fin = debut.replace(minute=debut.minute + 5)
    return debut.isoformat(), fin.isoformat()


def post_bulk(url: str, lignes: list[str]) -> None:
    if not lignes:
        return
    requete = Request(
        f"{url}/_bulk",
        data=("\n".join(lignes) + "\n").encode("utf-8"),
        headers={"Content-Type": "application/x-ndjson"},
        method="POST",
    )
    with urlopen(requete, timeout=30) as reponse:
        contenu = json.loads(reponse.read().decode("utf-8"))
    if contenu.get("errors"):
        raise RuntimeError(f"Erreur Elasticsearch bulk : {contenu}")


def main() -> int:
    args = arguments()
    if args.max_seconds <= 0:
        raise ValueError("--max-seconds doit être strictement positif.")
    noms_delegations = references(args.reference)
    codes_valides = sorted(noms_delegations)
    mesures: dict[str, int | float | str] = {
        "source": "simulation",
        "topic": args.topic,
        "messages_lus": 0,
        "messages_valides": 0,
        "messages_rejetes": 0,
        "documents_mongodb_inseres": 0,
        "doublons_mongodb": 0,
        "increments_agregats": 0,
        "batches": 0,
    }

    mongo = MongoClient(args.mongo_uri, serverSelectionTimeoutMS=10_000)
    collection = mongo[args.mongo_db][args.mongo_collection]
    collection.create_index("event_id", unique=True, name="event_id_unique")
    client_redis = redis.Redis(host=args.redis_host, port=6379, decode_responses=True)
    client_redis.ping()

    spark = SparkSession.builder.appName("accessflow-streaming-activite-simulation").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    try:
        brut = (
            spark.readStream.format("kafka")
            .option("kafka.bootstrap.servers", args.bootstrap_servers)
            .option("subscribe", args.topic)
            .option("startingOffsets", "earliest")
            .load()
        )
        parse = brut.select(
            F.col("timestamp").alias("kafka_timestamp"),
            F.col("value").cast("string").alias("payload"),
            F.from_json(F.col("value").cast("string"), SCHEMA).alias("event"),
        ).select("kafka_timestamp", "payload", "event.*")
        valide = (
            F.col("event_id").isNotNull()
            & F.col("run_id").isNotNull()
            & F.col("event_time").isNotNull()
            & F.col("delegation_code").isin(codes_valides)
            & F.col("delegation").isNotNull()
            & F.col("consultation_type").isNotNull()
            & (F.col("nombre") > 0)
            & (F.col("source") == F.lit("simulation"))
            & (F.col("schema_version") == F.lit("1.0"))
        )

        def traiter_batch(batch, batch_id: int) -> None:
            mesures["batches"] += 1
            total = batch.count()
            invalides = batch.filter(~valide).count()
            valides = batch.filter(valide).select(
                "event_id", "run_id", "event_time", "delegation_code", "delegation",
                "consultation_type", "nombre", "source", "schema_version", "kafka_timestamp"
            ).collect()
            mesures["messages_lus"] += total
            mesures["messages_rejetes"] += invalides
            mesures["messages_valides"] += len(valides)
            if invalides:
                client_redis.incrby("accessflow:simulation:rejets", invalides)

            inseres: list[dict] = []
            for ligne in valides:
                document = ligne.asDict(recursive=True)
                document["kafka_timestamp"] = document["kafka_timestamp"].isoformat() if document["kafka_timestamp"] else None
                document["ingested_at"] = datetime.now(timezone.utc).isoformat()
                try:
                    collection.insert_one(document)
                    inseres.append(document)
                except DuplicateKeyError:
                    mesures["doublons_mongodb"] += 1

            mesures["documents_mongodb_inseres"] += len(inseres)
            agregats: dict[tuple[str, str, int, str], int] = defaultdict(int)
            for document in inseres:
                debut, fin = fenetre_cinq_minutes(document["event_time"])
                cle = (debut, fin, document["delegation_code"], document["delegation"])
                agregats[cle] += int(document["nombre"])
                client_redis.incrby("accessflow:simulation:consultations_total", int(document["nombre"]))
                client_redis.hincrby(
                    "accessflow:simulation:consultations_par_delegation",
                    str(document["delegation_code"]),
                    int(document["nombre"]),
                )

            lignes_bulk: list[str] = []
            for (debut, fin, code, delegation), nombre in agregats.items():
                identifiant = f"{debut}|{code}"
                base = {
                    "source": "simulation",
                    "window_start": debut,
                    "window_end": fin,
                    "delegation_code": code,
                    "delegation": delegation,
                    "consultations": 0,
                    "events": 0,
                }
                params = {"nombre": nombre, "updated_at": datetime.now(timezone.utc).isoformat(), "base": base}
                lignes_bulk.append(json.dumps({"update": {"_index": args.index, "_id": identifiant}}))
                lignes_bulk.append(json.dumps({
                    "scripted_upsert": True,
                    "script": {
                        "lang": "painless",
                        "source": "if (ctx._source.consultations == null) { ctx._source = params.base; } ctx._source.consultations += params.nombre; ctx._source.events += params.nombre; ctx._source.updated_at = params.updated_at;",
                        "params": params,
                    },
                    "upsert": base,
                }))
            post_bulk(args.elasticsearch_url, lignes_bulk)
            mesures["increments_agregats"] += sum(agregats.values())

        requete = (
            parse.writeStream.foreachBatch(traiter_batch)
            .option("checkpointLocation", args.checkpoint)
            .trigger(processingTime="2 seconds")
            .start()
        )
        debut = time.perf_counter()
        requete.awaitTermination(args.max_seconds)
        requete.stop()
        mesures["duree_secondes"] = time.perf_counter() - debut
        mesures["termine_utc"] = datetime.now(timezone.utc).isoformat()
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        with open(args.report, "w", encoding="utf-8") as fichier:
            json.dump(mesures, fichier, ensure_ascii=False, indent=2)
        print(json.dumps(mesures, ensure_ascii=False))
        return 0
    finally:
        mongo.close()
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
