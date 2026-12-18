"""Contrôle batch PySpark des indicateurs territoriaux AccessFlow.

Le script relit la table validée produite par analyse_nabeul.py. Il ne modifie
ni les données sources ni les résultats existants : il recalcule uniquement les
ratios dans Spark et écrit un rapport de comparaison séparé.
"""

from __future__ import annotations

import argparse
import os
import time
from datetime import datetime, timezone

from pyspark.sql import SparkSession, functions as F


NOMBRE_DELEGATIONS_ATTENDU = 16
POPULATION_ATTENDUE = 863_172
CENTRES_ATTENDUS = 93
TOLERANCE = 1e-9


def lire_arguments() -> argparse.Namespace:
    """Lit les chemins d'entrée et de sortie, avec les chemins du conteneur."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        default="/home/jovyan/work/results/geographie/indicateurs_delegations.csv",
        help="CSV d'indicateurs validés à contrôler.",
    )
    parser.add_argument(
        "--report",
        default="/home/jovyan/work/results/spark/rapport_comparaison_spark.txt",
        help="Rapport texte produit par le contrôle.",
    )
    return parser.parse_args()


def charger_indicateurs(spark: SparkSession, chemin: str):
    """Charge le CSV en conservant les cellules vides comme valeurs nulles."""
    brut = (
        spark.read.option("header", True)
        .option("inferSchema", False)
        .option("nullValue", "")
        .option("encoding", "UTF-8")
        .csv(chemin)
    )

    return brut.select(
        F.col("Code delegation population").cast("string").alias("code_delegation_population"),
        F.col("Delegation").alias("delegation"),
        F.col("Population totale").cast("long").alias("population_totale"),
        F.col("Nombre de centres").cast("long").alias("nombre_de_centres"),
        F.col("Population par centre").cast("double").alias("population_par_centre_source"),
        F.col("Centres pour 10 000 habitants")
        .cast("double")
        .alias("centres_pour_10000_habitants_source"),
    )


def calculer_et_controler(indicateurs):
    """Recalcule les ratios Spark et retourne les valeurs de validation."""
    calcule = (
        indicateurs.withColumn(
            "population_par_centre_spark",
            F.when(
                F.col("nombre_de_centres") > 0,
                F.col("population_totale") / F.col("nombre_de_centres"),
            ).otherwise(F.lit(None).cast("double")),
        )
        .withColumn(
            "centres_pour_10000_habitants_spark",
            F.when(
                F.col("population_totale") > 0,
                F.col("nombre_de_centres") * F.lit(10_000.0) / F.col("population_totale"),
            ).otherwise(F.lit(None).cast("double")),
        )
    )

    agrege = calcule.agg(
        F.count("*").alias("delegations"),
        F.countDistinct("code_delegation_population").alias("codes_distincts"),
        F.sum("population_totale").alias("population_totale"),
        F.sum("nombre_de_centres").alias("nombre_de_centres"),
        F.sum(F.when(F.col("nombre_de_centres") == 0, 1).otherwise(0)).alias("delegations_sans_centre"),
        F.sum(
            F.when(
                (F.col("nombre_de_centres") == 0)
                & F.col("population_par_centre_source").isNull()
                & F.col("population_par_centre_spark").isNull(),
                1,
            ).otherwise(0)
        ).alias("na_population_par_centre_conserves"),
        F.sum(
            F.when(
                F.col("population_par_centre_source").isNull()
                != F.col("population_par_centre_spark").isNull(),
                1,
            )
            .when(
                F.abs(
                    F.col("population_par_centre_source")
                    - F.col("population_par_centre_spark")
                ) > F.lit(TOLERANCE),
                1,
            )
            .otherwise(0)
        ).alias("ecarts_population_par_centre"),
        F.sum(
            F.when(
                F.col("centres_pour_10000_habitants_source").isNull()
                != F.col("centres_pour_10000_habitants_spark").isNull(),
                1,
            )
            .when(
                F.abs(
                    F.col("centres_pour_10000_habitants_source")
                    - F.col("centres_pour_10000_habitants_spark")
                ) > F.lit(TOLERANCE),
                1,
            )
            .otherwise(0)
        ).alias("ecarts_centres_10000"),
    ).first()

    return calcule, agrege.asDict()


def produire_rapport(resultats: dict, duree_secondes: float, chemin_source: str) -> str:
    """Construit le rapport factuel de comparaison entre le CSV Python et Spark."""
    validations = [
        ("16 délégations", resultats["delegations"] == NOMBRE_DELEGATIONS_ATTENDU),
        ("codes administratifs uniques", resultats["codes_distincts"] == NOMBRE_DELEGATIONS_ATTENDU),
        ("population totale = 863 172", resultats["population_totale"] == POPULATION_ATTENDUE),
        ("nombre de centres = 93", resultats["nombre_de_centres"] == CENTRES_ATTENDUS),
        ("NA population par centre conservés", resultats["na_population_par_centre_conserves"] == resultats["delegations_sans_centre"]),
        ("écarts population par centre = 0", resultats["ecarts_population_par_centre"] == 0),
        ("écarts centres pour 10 000 habitants = 0", resultats["ecarts_centres_10000"] == 0),
    ]
    statut = "VALIDÉ" if all(ok for _, ok in validations) else "ÉCHEC"
    lignes = [
        "ACCESSFLOW — Contrôle batch PySpark des indicateurs territoriaux",
        "=" * 68,
        f"Date UTC : {datetime.now(timezone.utc).isoformat()}",
        f"Source lue (sans modification) : {chemin_source}",
        "Méthode : lecture du CSV validé par Python, recalcul indépendant des ratios dans Spark.",
        "Aucune donnée géographique, coordonnée GPS, distance ni donnée simulée n'est utilisée.",
        "",
        "Résultats Spark :",
        f"- Délégations : {resultats['delegations']}",
        f"- Codes administratifs distincts : {resultats['codes_distincts']}",
        f"- Population totale : {resultats['population_totale']}",
        f"- Nombre de centres : {resultats['nombre_de_centres']}",
        f"- Délégations sans centre : {resultats['delegations_sans_centre']}",
        f"- NA population par centre conservés : {resultats['na_population_par_centre_conserves']}",
        f"- Écarts population par centre : {resultats['ecarts_population_par_centre']}",
        f"- Écarts centres pour 10 000 habitants : {resultats['ecarts_centres_10000']}",
        "",
        "Validations :",
    ]
    lignes.extend(f"- [{'OK' if ok else 'KO'}] {libelle}" for libelle, ok in validations)
    lignes.extend(
        [
            "",
            f"Temps d'exécution mesuré : {duree_secondes:.3f} seconde(s)",
            f"Statut final : {statut}",
        ]
    )
    return "\n".join(lignes) + "\n"


def main() -> int:
    """Exécute le contrôle et retourne un code non nul en cas d'écart."""
    args = lire_arguments()
    debut = time.perf_counter()
    spark = SparkSession.builder.appName("accessflow-controle-indicateurs-batch").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    try:
        indicateurs = charger_indicateurs(spark, args.input)
        _, resultats = calculer_et_controler(indicateurs)
        duree = time.perf_counter() - debut
        rapport = produire_rapport(resultats, duree, args.input)
        os.makedirs(os.path.dirname(args.report), exist_ok=True)
        with open(args.report, "w", encoding="utf-8") as fichier:
            fichier.write(rapport)
        print(rapport)
        return 0 if "Statut final : VALIDÉ" in rapport else 1
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
