"""Spark Structured Streaming pour RDV Odoo.

État persiste dans MongoDB (jamais perdu au redémarrage checkpoint).
Lire depuis earliest, calculer affluence par centre, écrire Redis (clés séparées simulation).
"""

from __future__ import annotations

import argparse
import logging

import redis
from pymongo import MongoClient
from pyspark.sql import SparkSession, functions as F, Window
from pyspark.sql.types import StructType, StructField, StringType, IntegerType


_logger = logging.getLogger(__name__)

SCHEMA = StructType(
    [
        StructField("event_id", StringType(), True),
        StructField("rdv_id", IntegerType(), True),
        StructField("event_type", StringType(), True),
        StructField("centre_id", StringType(), True),
        StructField("delegation_code", IntegerType(), True),
        StructField("heure_arrivee", StringType(), True),
        StructField("heure_prise_charge", StringType(), True),
        StructField("temps_attente_min", IntegerType(), True),
        StructField("timestamp", StringType(), True),
        StructField("source", StringType(), True),
    ]
)


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap-servers", default="kafka:9092")
    parser.add_argument("--topic", default="sante.rendezvous.events")
    parser.add_argument("--checkpoint", default="/home/jovyan/work/results/streaming/checkpoints/rdv_odoo")
    parser.add_argument("--mongo-uri", default="mongodb://mongodb:27017")
    parser.add_argument("--mongo-db", default="accessflow")
    parser.add_argument("--redis-host", default="redis")
    parser.add_argument("--redis-port", type=int, default=6379)
    parser.add_argument("--max-seconds", type=int, default=60)
    return parser.parse_args()


def process_batch(batch_df, batch_id, mongo_client, redis_client, mongo_db):
    """Traiter microbatch : stocker MongoDB, recalculer affluence depuis MongoDB."""
    if batch_df.count() == 0:
        return
    
    # Garder dernier état par rdv_id
    window_spec = Window.partitionBy("rdv_id").orderBy(F.col("timestamp").desc())
    latest_per_rdv = batch_df.withColumn("rn", F.row_number().over(window_spec)).filter(F.col("rn") == 1).drop("rn")
    
    # Stocker dans MongoDB
    db = mongo_client[mongo_db]
    collection = db["activite_rdv_real"]
    
    for row in latest_per_rdv.collect():
        doc = {
            "_id": row["rdv_id"],
            "centre_id": row["centre_id"],
            "delegation_code": row["delegation_code"],
            "heure_arrivee": row["heure_arrivee"],
            "heure_prise_charge": row["heure_prise_charge"],
            "temps_attente_min": row["temps_attente_min"],
            "timestamp": row["timestamp"],
            "source": "odoo",
        }
        collection.update_one({"_id": row["rdv_id"]}, {"$set": doc}, upsert=True)
    
    # Lire MongoDB (état complet persiste)
    all_rdv = list(collection.find({"source": "odoo"}))
    
    if not all_rdv:
        return
    
    # Recalculer affluence depuis MongoDB (jamais perdue)
    affluence = {}
    attente = {}
    
    for doc in all_rdv:
        centre = doc["centre_id"]
        
        # En attente : arrivée oui, prise_charge non
        if doc.get("heure_arrivee") and not doc.get("heure_prise_charge"):
            affluence[centre] = affluence.get(centre, 0) + 1
        
        # Attente : prise_charge oui + temps_attente rempli
        if doc.get("heure_prise_charge") and doc.get("temps_attente_min"):
            if centre not in attente:
                attente[centre] = []
            attente[centre].append(doc["temps_attente_min"])
    
    # Écrire Redis
    for centre, nb in affluence.items():
        redis_client.set(f"accessflow:rdv:real:en_attente:{centre}", nb)
    
    for centre, times in attente.items():
        avg = int(sum(times) / len(times)) if times else None
        val = avg if avg is not None else "NA"
        redis_client.set(f"accessflow:rdv:real:attente_moyenne:{centre}", val)
        
        _logger.info(f"Redis: {centre} -> {affluence.get(centre, 0)} en attente, moyenne={val}min")


def main():
    args = arguments()
    
    spark = SparkSession.builder.appName("AccessFlow-RDV-Odoo").getOrCreate()
    spark.sparkContext.setLogLevel("INFO")
    
    _logger.info(f"[*] Streaming RDV Odoo depuis {args.topic}")
    
    mongo_client = MongoClient(args.mongo_uri)
    redis_client = redis.Redis(host=args.redis_host, port=args.redis_port, decode_responses=True)
    
    df = spark.readStream.format("kafka") \
        .option("kafka.bootstrap.servers", args.bootstrap_servers) \
        .option("subscribe", args.topic) \
        .option("startingOffsets", "earliest") \
        .load()
    
    df = df.select(F.from_json(F.col("value").cast("string"), SCHEMA).alias("data")).select("data.*")
    df = df.filter(F.col("source") == "odoo")
    
    query = df.writeStream \
        .foreachBatch(lambda batch_df, batch_id: process_batch(batch_df, batch_id, mongo_client, redis_client, args.mongo_db)) \
        .option("checkpointLocation", args.checkpoint) \
        .start()
    
    _logger.info(f"[✓] Stream démarré")
    
    try:
        query.awaitTermination(timeout=args.max_seconds if args.max_seconds > 0 else None)
    except KeyboardInterrupt:
        _logger.info("[*] Arrêt...")
    finally:
        query.stop()
        mongo_client.close()
        _logger.info("[✓] Arrêté")


if __name__ == "__main__":
    main()
