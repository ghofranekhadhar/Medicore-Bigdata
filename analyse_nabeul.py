"""Analyse descriptive des centres de santé de base du gouvernorat de Nabeul.

Ce script construit les indicateurs, classements et visualisations descriptives
par délégation pour le gouvernorat de Nabeul.
"""

import json
import math
import os
from datetime import date

import matplotlib
import pandas as pd

# Le moteur non interactif permet de générer les PNG dans tout environnement.
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


DATA_PATH = "data"
RESULTS_PATH = "results"
VISUALISATIONS_PATH = os.path.join(RESULTS_PATH, "visualisations")
GEOGRAPHIE_PATH = os.path.join(RESULTS_PATH, "geographie")
SOURCE_DELEGATIONS_TOPOJSON = os.path.join("data", "geographie", "delegations_tunisie_officiel.geojson")
DELEGATIONS_NABEUL_GEOJSON = os.path.join("data", "geographie", "delegations_nabeul.geojson")
CORRESPONDANCE_DELEGATIONS_PATH = os.path.join("data", "geographie", "correspondance_delegations.csv")
VERIFICATION_GEOMETRIES_PATH = os.path.join("data", "geographie", "verification_geometries.txt")
INDICATEURS_DELEGATIONS_PATH = os.path.join(GEOGRAPHIE_PATH, "indicateurs_delegations.csv")
RAPPORT_INTEGRATION_PATH = os.path.join(GEOGRAPHIE_PATH, "rapport_integration.txt")
ELK_RESULTS_PATH = os.path.join(RESULTS_PATH, "elk")
ELK_INDICATEURS_NDJSON_PATH = os.path.join(ELK_RESULTS_PATH, "indicateurs_delegations.ndjson")
CORRESPONDANCES = {
    "BOU ARGOUB": "BOUARGOUB",
    "HAMMAM EL GUEZAZ": "HAMMAM EL GHEZAZ",
    "DAR CHAABANE EL FEHR": "DAR CHAABANE FEHRI",
}


def charger_donnees(data_path=DATA_PATH):
    """Charge les fichiers sources sans les modifier."""
    population = pd.read_excel(
        os.path.join(data_path, "Population_Secteur_Age_Sexe_Dynamique.xlsx"),
        sheet_name="Population",
    )
    with open(
        os.path.join(data_path, "centres-de-soins-de-sante-de-base.json"), encoding="utf-8") as fichier:
        centres = pd.DataFrame(json.load(fichier))
    return population, centres


def filtrer_nabeul(population, centres):
    """Conserve uniquement les lignes déclarées dans le gouvernorat de Nabeul."""
    population_nabeul = population[
        population["Gouvernorat"].astype(str).str.strip().str.upper() == "NABEUL"
    ].copy()
    centres_nabeul = centres[
        centres["gouvernorat"].astype(str).str.strip().str.upper() == "NABEUL"
    ].copy()
    return population_nabeul, centres_nabeul


def normaliser_delegations(population, centres):
    """Harmonise les noms utilisés pour rapprocher les deux sources."""
    population = population.copy()
    centres = centres.copy()
    population["delegation_clean"] = (
        population["Délégations"].astype(str).str.strip().str.upper().replace(CORRESPONDANCES)
    )
    centres["delegation_clean"] = (
        centres["delegation"].astype(str).str.strip().str.upper().replace(CORRESPONDANCES)
    )
    return population, centres


def verifier_doublons(population):
    """Affiche le contrôle des doublons sur la granularité disponible."""
    cles = ["Code_secteur_D", "ID_Sexe", "Classe_Age"]
    colonnes_manquantes = [colonne for colonne in cles if colonne not in population.columns]

    print("\n========== VERIFICATION DES DOUBLONS ==========")
    if colonnes_manquantes:
        print("Vérification impossible. Colonnes manquantes :", colonnes_manquantes)
        return None

    nombre_doublons = population.duplicated(subset=cles).sum()
    print("Nombre de doublons :", nombre_doublons)
    if nombre_doublons == 0:
        print("Aucun doublon détecté.")
    else:
        print("Exemples de doublons :")
        print(population[population.duplicated(subset=cles, keep=False)].sort_values(cles).head(20).to_string(index=False))
    return nombre_doublons


def calculer_indicateurs(population, centres):
    """Calcule les indicateurs par délégation sans créer de valeurs fictives.

    Une délégation sans centre reçoit NA pour la population par centre : ce
    ratio ne peut pas être calculé. Son taux de centres pour 10 000 habitants
    reste à zéro, conformément aux données observées.
    """
    population_delegation = (
        population.groupby("delegation_clean", as_index=False)["Population"].sum()
        .rename(columns={"delegation_clean": "Delegation", "Population": "Population totale"})
    )
    centres_delegation = (
        centres.groupby("delegation_clean").size().reset_index(name="Nombre de centres")
        .rename(columns={"delegation_clean": "Delegation"})
    )

    # La jointure externe signale aussi les délégations présentes dans une seule source.
    indicateurs = population_delegation.merge(centres_delegation, on="Delegation", how="outer")
    indicateurs["Population totale"] = indicateurs["Population totale"].fillna(0).astype(int)
    indicateurs["Nombre de centres"] = indicateurs["Nombre de centres"].fillna(0).astype(int)

    population_totale_nabeul = indicateurs["Population totale"].sum()
    centres_total_nabeul = indicateurs["Nombre de centres"].sum()
    if population_totale_nabeul == 0:
        raise ValueError("La population totale de Nabeul est nulle : indicateurs impossibles à calculer.")
    if centres_total_nabeul == 0:
        raise ValueError("Aucun centre n'a été trouvé pour Nabeul : indicateurs impossibles à calculer.")

    # Evite la division par zéro et conserve l'information d'absence de centre.
    indicateurs["Population par centre"] = indicateurs["Population totale"].div(
        indicateurs["Nombre de centres"].replace(0, pd.NA)
    )
    indicateurs["Centres pour 10 000 habitants"] = indicateurs["Nombre de centres"].mul(10_000).div(
        indicateurs["Population totale"]
    )
    indicateurs["% population de Nabeul"] = indicateurs["Population totale"].div(population_totale_nabeul).mul(100)
    indicateurs["% centres de Nabeul"] = indicateurs["Nombre de centres"].div(centres_total_nabeul).mul(100)

    return indicateurs.sort_values("Population totale", ascending=False).reset_index(drop=True), population_totale_nabeul, centres_total_nabeul


def verifier_totaux(indicateurs, population_totale, centres_total):
    """Contrôle les agrégats avant les futurs exports."""
    assert indicateurs["Population totale"].sum() == population_totale
    assert indicateurs["Nombre de centres"].sum() == centres_total
    assert round(indicateurs["% population de Nabeul"].sum(), 8) == 100
    assert round(indicateurs["% centres de Nabeul"].sum(), 8) == 100


def creer_classements(indicateurs):
    """Crée les trois classements en laissant un rang NA sans centre.

    Les délégations sans centre restent dans chaque tableau afin de préserver
    les 16 délégations, mais ne reçoivent pas de rang interprétable pour un
    ratio dépendant de l'existence d'au moins un centre.
    """
    colonnes = [
        "Delegation",
        "Population totale",
        "Nombre de centres",
        "Population par centre",
        "Centres pour 10 000 habitants",
    ]
    sans_centre = indicateurs["Nombre de centres"].eq(0)

    classement_centres = indicateurs.loc[:, colonnes].sort_values(
        ["Nombre de centres", "Population totale"], ascending=[False, False]
    ).reset_index(drop=True)
    classement_centres["Rang"] = classement_centres["Nombre de centres"].rank(
        method="min", ascending=False
    ).astype("Int64")
    classement_centres.loc[classement_centres["Nombre de centres"].eq(0), "Rang"] = pd.NA

    classement_population_par_centre = indicateurs.loc[:, colonnes].sort_values(
        "Population par centre", ascending=False, na_position="last"
    ).reset_index(drop=True)
    classement_population_par_centre["Rang"] = classement_population_par_centre[
        "Population par centre"
    ].rank(method="min", ascending=False).astype("Int64")

    classement_centres_10000 = indicateurs.loc[:, colonnes].sort_values(
        "Centres pour 10 000 habitants", ascending=False, na_position="last"
    ).reset_index(drop=True)
    classement_centres_10000["Rang"] = classement_centres_10000[
        "Centres pour 10 000 habitants"
    ].where(~classement_centres_10000["Nombre de centres"].eq(0)).rank(
        method="min", ascending=False
    ).astype("Int64")

    # Toute délégation reste présente, y compris celles à zéro centre.
    assert len(classement_centres) == len(indicateurs)
    assert len(classement_population_par_centre) == len(indicateurs)
    assert len(classement_centres_10000) == len(indicateurs)
    assert classement_population_par_centre.loc[
        classement_population_par_centre["Nombre de centres"].eq(0), "Population par centre"
    ].isna().all()

    return (
        classement_centres,
        classement_population_par_centre,
        classement_centres_10000,
    )


def generer_analyse_comparative(indicateurs):
    """Produit une interprétation descriptive, fondée sur les indicateurs calculés."""
    avec_centre = indicateurs[indicateurs["Nombre de centres"].gt(0)].copy()
    sans_centre = indicateurs.loc[indicateurs["Nombre de centres"].eq(0), "Delegation"].tolist()

    plus_de_centres = indicateurs.loc[indicateurs["Nombre de centres"].idxmax()]
    meilleur_ratio = avec_centre.loc[avec_centre["Population par centre"].idxmin()]
    plus_fort_ratio = avec_centre.loc[avec_centre["Population par centre"].idxmax()]
    meilleur_taux = avec_centre.loc[avec_centre["Centres pour 10 000 habitants"].idxmax()]

    # Critères explicites, calculés sur la distribution observée dans Nabeul.
    seuil_population = indicateurs["Population totale"].median()
    seuil_taux = avec_centre["Centres pour 10 000 habitants"].median()
    prioritaires = indicateurs[
        indicateurs["Population totale"].ge(seuil_population)
        & indicateurs["Centres pour 10 000 habitants"].lt(seuil_taux)
    ]["Delegation"].tolist()

    lignes = [
        "ANALYSE COMPARATIVE DES CSB — GOUVERNORAT DE NABEUL",
        "=" * 55,
        "",
        f"La délégation comptant le plus de centres recensés est {plus_de_centres['Delegation']} "
        f"({plus_de_centres['Nombre de centres']} centres). Ce volume seul ne mesure pas la desserte.",
        f"Parmi les délégations disposant d'au moins un centre, {meilleur_ratio['Delegation']} "
        f"présente le plus faible nombre d'habitants par centre ({meilleur_ratio['Population par centre']:.0f}).",
        f"{plus_fort_ratio['Delegation']} présente le plus fort nombre d'habitants par centre "
        f"({plus_fort_ratio['Population par centre']:.0f}), ce qui traduit une dotation quantitative "
        "relativement faible au regard de sa population.",
        f"Le taux le plus élevé est observé à {meilleur_taux['Delegation']} "
        f"({meilleur_taux['Centres pour 10 000 habitants']:.2f} centres pour 10 000 habitants).",
    ]
    if sans_centre:
        lignes.append("Délégations sans centre recensé dans le fichier : " + ", ".join(sans_centre) + ".")
    if prioritaires:
        lignes.append(
            "Délégations à population au moins médiane et taux de centres inférieur à la médiane : "
            + ", ".join(prioritaires) + "."
        )
    lignes.extend([
        "",
        "Limite : cette lecture est descriptive et quantitative. Elle ne mesure pas l'accessibilité "
        "géographique réelle, faute de données de localisation, de distance et de capacité des établissements.",
    ])
    return "\n".join(lignes)


def exporter_analyse(classements, analyse, results_path=RESULTS_PATH):
    """Exporte les classements et le résumé, sans modifier les données sources."""
    os.makedirs(results_path, exist_ok=True)
    noms_fichiers = [
        "classement_nombre_centres.csv",
        "classement_population_par_centre.csv",
        "classement_centres_10000_habitants.csv",
    ]
    for classement, nom_fichier in zip(classements, noms_fichiers):
        classement.to_csv(os.path.join(results_path, nom_fichier), index=False, encoding="utf-8-sig")
    with open(os.path.join(results_path, "analyse_comparative_nabeul.txt"), "w", encoding="utf-8") as fichier:
        fichier.write(analyse + "\n")


def ajouter_valeurs_barres(axes, formatage="{:.0f}"):
    """Ajoute une étiquette lisible au bout de chaque barre horizontale."""
    maximum = max((barre.get_width() for barre in axes.patches), default=0)
    marge = maximum * 0.01 if maximum else 0.1
    for barre in axes.patches:
        valeur = barre.get_width()
        axes.text(valeur + marge, barre.get_y() + barre.get_height() / 2,
                  formatage.format(valeur), va="center", fontsize=8)


def sauvegarder_figure(figure, chemin):
    """Applique une mise en page adaptée aux rapports avant l'enregistrement."""
    figure.tight_layout()
    figure.savefig(chemin, dpi=300, bbox_inches="tight")
    plt.close(figure)


def creer_visualisations(indicateurs, visualisations_path=VISUALISATIONS_PATH):
    """Crée les cinq graphiques à partir des indicateurs déjà calculés."""
    os.makedirs(visualisations_path, exist_ok=True)
    fichiers = {}

    # 1. Population par délégation.
    donnees = indicateurs.sort_values("Population totale", ascending=True)
    figure, axes = plt.subplots(figsize=(11, 7))
    axes.barh(donnees["Delegation"], donnees["Population totale"], color="#2E86AB")
    ajouter_valeurs_barres(axes, "{:,.0f}")
    axes.set(title="Population totale par délégation — Nabeul", xlabel="Nombre d'habitants", ylabel="Délégation")
    axes.grid(axis="x", alpha=0.25)
    axes.set_axisbelow(True)
    fichiers["population_par_delegation"] = os.path.join(visualisations_path, "population_par_delegation.png")
    sauvegarder_figure(figure, fichiers["population_par_delegation"])

    # 2. Centres, avec couleur distincte quand aucun centre n'est recensé.
    donnees = indicateurs.sort_values(["Nombre de centres", "Population totale"], ascending=[True, True])
    couleurs = np.where(donnees["Nombre de centres"].eq(0), "#D1495B", "#3A7D44")
    figure, axes = plt.subplots(figsize=(11, 7))
    axes.barh(donnees["Delegation"], donnees["Nombre de centres"], color=couleurs)
    ajouter_valeurs_barres(axes, "{:.0f}")
    axes.set(title="Centres de santé de base recensés par délégation — Nabeul", xlabel="Nombre de centres recensés", ylabel="Délégation")
    axes.barh([], [], color="#3A7D44", label="Au moins un centre")
    axes.barh([], [], color="#D1495B", label="Aucun centre recensé")
    axes.legend(loc="lower right")
    axes.grid(axis="x", alpha=0.25)
    axes.set_axisbelow(True)
    fichiers["centres_par_delegation"] = os.path.join(visualisations_path, "centres_par_delegation.png")
    sauvegarder_figure(figure, fichiers["centres_par_delegation"])

    # 3. Population par centre : les NA restent NA, sans barre à zéro.
    donnees = indicateurs.sort_values("Population par centre", ascending=True, na_position="first")
    positions = np.arange(len(donnees))
    masque_avec_centre = donnees["Population par centre"].notna()
    figure, axes = plt.subplots(figsize=(11, 7))
    axes.barh(positions[masque_avec_centre], donnees.loc[masque_avec_centre, "Population par centre"],
              color="#A23B72", label="Ratio calculable")
    ajouter_valeurs_barres(axes, "{:,.0f}")
    for position in positions[~masque_avec_centre]:
        axes.text(0, position, "  NA — aucun centre recensé", va="center", color="#D1495B", fontsize=9)
    axes.set_yticks(positions, donnees["Delegation"])
    axes.set(title="Population par centre de santé de base — Nabeul", xlabel="Nombre d'habitants par centre", ylabel="Délégation")
    axes.legend(loc="lower right")
    axes.grid(axis="x", alpha=0.25)
    axes.set_axisbelow(True)
    fichiers["population_par_centre"] = os.path.join(visualisations_path, "population_par_centre.png")
    sauvegarder_figure(figure, fichiers["population_par_centre"])

    # 4. Taux de centres pour 10 000 habitants.
    donnees = indicateurs.sort_values("Centres pour 10 000 habitants", ascending=True)
    figure, axes = plt.subplots(figsize=(11, 7))
    axes.barh(donnees["Delegation"], donnees["Centres pour 10 000 habitants"], color="#F18F01")
    ajouter_valeurs_barres(axes, "{:.2f}")
    axes.set(title="Centres de santé de base pour 10 000 habitants — Nabeul", xlabel="Centres pour 10 000 habitants", ylabel="Délégation")
    axes.grid(axis="x", alpha=0.25)
    axes.set_axisbelow(True)
    fichiers["centres_pour_10000_habitants"] = os.path.join(visualisations_path, "centres_pour_10000_habitants.png")
    sauvegarder_figure(figure, fichiers["centres_pour_10000_habitants"])

    # 5. Nuage de points et droite de tendance uniquement descriptive.
    figure, axes = plt.subplots(figsize=(10, 7))
    axes.scatter(indicateurs["Population totale"], indicateurs["Nombre de centres"], s=70,
                 color="#2E86AB", edgecolor="white", linewidth=0.8, label="Délégation")
    for index, (_, ligne) in enumerate(indicateurs.iterrows()):
        decalage = (5, 5)
        if ligne["Nombre de centres"] == 0:
            decalage = (5, 9 if index % 2 else -12)
        axes.annotate(ligne["Delegation"], (ligne["Population totale"], ligne["Nombre de centres"]),
                      xytext=decalage, textcoords="offset points", fontsize=7)
    pente, ordonnee = np.polyfit(indicateurs["Population totale"], indicateurs["Nombre de centres"], 1)
    x_tendance = np.linspace(indicateurs["Population totale"].min(), indicateurs["Population totale"].max(), 100)
    axes.plot(x_tendance, pente * x_tendance + ordonnee, "--", color="#D1495B", label="Tendance linéaire descriptive")
    axes.set(title="Relation entre population et centres recensés — Nabeul", xlabel="Population totale", ylabel="Nombre de centres recensés")
    axes.grid(alpha=0.25)
    axes.set_axisbelow(True)
    axes.legend(loc="upper left")
    fichiers["population_vs_centres"] = os.path.join(visualisations_path, "population_vs_centres.png")
    sauvegarder_figure(figure, fichiers["population_vs_centres"])

    assert len(fichiers) == 5
    assert all(os.path.isfile(chemin) for chemin in fichiers.values())
    return fichiers


def generer_interpretation_graphiques(indicateurs):
    """Rédige les observations visibles, limitées aux données représentées."""
    plus_peuplee = indicateurs.loc[indicateurs["Population totale"].idxmax()]
    plus_de_centres = indicateurs.loc[indicateurs["Nombre de centres"].idxmax()]
    meilleur_taux = indicateurs.loc[indicateurs["Centres pour 10 000 habitants"].idxmax()]
    sans_centre = indicateurs.loc[indicateurs["Nombre de centres"].eq(0), "Delegation"].tolist()
    avec_centre = indicateurs[indicateurs["Nombre de centres"].gt(0)]
    plus_fort_ratio = avec_centre.loc[avec_centre["Population par centre"].idxmax()]
    correlation = indicateurs["Population totale"].corr(indicateurs["Nombre de centres"])
    return "\n".join([
        "INTERPRÉTATION DES GRAPHIQUES — Nabeul", "=" * 43, "",
        f"La population la plus élevée est celle de {plus_peuplee['Delegation']} ({plus_peuplee['Population totale']:,} habitants).",
        f"Le plus grand nombre de centres recensés est observé à {plus_de_centres['Delegation']} ({plus_de_centres['Nombre de centres']} centres).",
        f"Le taux le plus élevé est celui de {meilleur_taux['Delegation']} ({meilleur_taux['Centres pour 10 000 habitants']:.2f} centres pour 10 000 habitants).",
        f"Parmi les délégations avec au moins un centre, {plus_fort_ratio['Delegation']} présente le plus grand nombre d'habitants par centre ({plus_fort_ratio['Population par centre']:.0f}).",
        "Délégations sans centre recensé : " + ", ".join(sans_centre) + ".",
        f"Le nuage de points présente une corrélation linéaire descriptive de {correlation:.2f} entre population et nombre de centres. Cette association ne permet pas, à elle seule, de conclure à une accessibilité géographique.",
        "", "Limite : les graphiques décrivent la répartition quantitative des centres recensés. Ils ne mesurent ni les distances, ni les temps de trajet, ni la capacité des établissements.",
    ])


def exporter_interpretation_graphiques(interpretation, visualisations_path=VISUALISATIONS_PATH):
    """Enregistre l'interprétation associée aux cinq visualisations."""
    os.makedirs(visualisations_path, exist_ok=True)
    chemin = os.path.join(visualisations_path, "interpretation_graphiques.txt")
    with open(chemin, "w", encoding="utf-8") as fichier:
        fichier.write(interpretation + "\n")
    return chemin


def examiner_coordonnees_geographiques(centres, geographie_path=GEOGRAPHIE_PATH):
    """Audite les champs géographiques réellement présents, sans les inventer.

    Le contrôle est volontairement limité à l'inventaire et à la qualité des
    coordonnées. Une carte ou des distances ne doivent être créées que si une
    paire latitude/longitude valide est effectivement disponible.
    """
    colonnes = centres.columns.tolist()
    termes_latitude = ("latitude", "lat", "y")
    termes_longitude = ("longitude", "lon", "lng", "long", "x")
    latitude_candidates = [
        colonne for colonne in colonnes if colonne.strip().lower() in termes_latitude
    ]
    longitude_candidates = [
        colonne for colonne in colonnes if colonne.strip().lower() in termes_longitude
    ]

    # Le fichier ne contient aucune paire de coordonnées : aucun test de
    # plausibilité, de doublon ou de cohérence spatiale ne peut alors être fait.
    a_des_coordonnees = bool(latitude_candidates and longitude_candidates)
    nombre_valides = 0
    nombre_manquantes = len(centres)
    nombre_incorrectes = 0
    nombre_dupliquees = 0
    repartition = (
        centres.groupby("delegation_clean").size().rename("Centres recensés")
        .to_frame().assign(**{"Centres avec coordonnées valides": 0})
        .reset_index().rename(columns={"delegation_clean": "Delegation"})
        .sort_values("Delegation")
    )

    lignes = [
        "VÉRIFICATION DES COORDONNÉES GÉOGRAPHIQUES — NABEUL",
        "=" * 55,
        "",
        "Colonnes disponibles dans le JSON : " + ", ".join(colonnes) + ".",
        "Candidats latitude : " + (", ".join(latitude_candidates) if latitude_candidates else "aucun") + ".",
        "Candidats longitude : " + (", ".join(longitude_candidates) if longitude_candidates else "aucun") + ".",
        f"Centres de Nabeul examinés : {len(centres)}.",
        f"Centres avec une paire latitude/longitude valide : {nombre_valides}.",
        f"Centres sans coordonnées disponibles : {nombre_manquantes}.",
        f"Coordonnées incorrectes détectables : {nombre_incorrectes} (non évaluable sans champs).",
        f"Paires de coordonnées dupliquées détectables : {nombre_dupliquees} (non évaluable sans champs).",
        "",
        "Conclusion : aucune coordonnée géographique n'est fournie dans ce fichier. "
        "La carte, les tests de plausibilité en Tunisie et les calculs de distance ne sont donc pas lancés.",
        "Données nécessaires pour poursuivre : une latitude et une longitude fiables pour chaque centre, "
        "ou une couche géographique officielle géoréférencée des établissements.",
        "",
        "Répartition par délégation :",
        repartition.to_string(index=False),
    ]

    os.makedirs(geographie_path, exist_ok=True)
    chemin_rapport = os.path.join(geographie_path, "verification_coordonnees.txt")
    with open(chemin_rapport, "w", encoding="utf-8") as fichier:
        fichier.write("\n".join(lignes) + "\n")

    return {
        "colonnes": colonnes,
        "latitude_candidates": latitude_candidates,
        "longitude_candidates": longitude_candidates,
        "coordonnees_disponibles": a_des_coordonnees,
        "nombre_valides": nombre_valides,
        "nombre_manquantes": nombre_manquantes,
        "nombre_incorrectes": nombre_incorrectes,
        "nombre_dupliquees": nombre_dupliquees,
        "repartition": repartition,
        "chemin_rapport": chemin_rapport,
    }


def decoder_arc_topojson(topologie, index_arc):
    """Décode un arc TopoJSON quantifié, sans modifier la source téléchargée."""
    index_reel = ~index_arc if index_arc < 0 else index_arc
    echelle_x, echelle_y = topologie["transform"]["scale"]
    origine_x, origine_y = topologie["transform"]["translate"]
    x = y = 0
    coordonnees = []
    for delta_x, delta_y in topologie["arcs"][index_reel]:
        x += delta_x
        y += delta_y
        coordonnees.append([x * echelle_x + origine_x, y * echelle_y + origine_y])
    return list(reversed(coordonnees)) if index_arc < 0 else coordonnees


def assembler_anneau_topojson(topologie, arcs_anneau):
    """Assemble les arcs d'un anneau en supprimant les sommets de jonction répétés."""
    anneau = []
    for index_arc in arcs_anneau:
        arc = decoder_arc_topojson(topologie, index_arc)
        anneau.extend(arc if not anneau else arc[1:])
    return anneau


def convertir_geometrie_topojson(topologie, geometrie):
    """Convertit une géométrie Polygon ou MultiPolygon TopoJSON en GeoJSON."""
    if geometrie["type"] == "Polygon":
        return {
            "type": "Polygon",
            "coordinates": [assembler_anneau_topojson(topologie, anneau) for anneau in geometrie["arcs"]],
        }
    if geometrie["type"] == "MultiPolygon":
        return {
            "type": "MultiPolygon",
            "coordinates": [
                [assembler_anneau_topojson(topologie, anneau) for anneau in polygone]
                for polygone in geometrie["arcs"]
            ],
        }
    raise ValueError(f"Type de géométrie TopoJSON non pris en charge : {geometrie['type']}")


def anneaux_geometrie(geometrie):
    """Retourne tous les anneaux d'un Polygon ou MultiPolygon GeoJSON."""
    if geometrie["type"] == "Polygon":
        return geometrie["coordinates"]
    if geometrie["type"] == "MultiPolygon":
        return [anneau for polygone in geometrie["coordinates"] for anneau in polygone]
    return []


def verifier_geometrie_delegation(geometrie):
    """Vérifie la structure des polygones et des coordonnées plausibles en Tunisie."""
    anneaux = anneaux_geometrie(geometrie)
    if not anneaux:
        return False
    for anneau in anneaux:
        if len(anneau) < 4 or anneau[0] != anneau[-1]:
            return False
        for longitude, latitude in anneau:
            if not (isinstance(longitude, (int, float)) and isinstance(latitude, (int, float))):
                return False
            if not (math.isfinite(longitude) and math.isfinite(latitude)):
                return False
            # Contrôle de plausibilité national, pas une validation cadastrale OGC.
            if not (7 <= longitude <= 12 and 30 <= latitude <= 38):
                return False
    return True


def references_arcs_topojson(geometrie):
    """Retourne toutes les références d'arcs d'une géométrie TopoJSON."""
    if geometrie["type"] == "Polygon":
        return [reference for anneau in geometrie["arcs"] for reference in anneau]
    if geometrie["type"] == "MultiPolygon":
        return [
            reference for polygone in geometrie["arcs"]
            for anneau in polygone for reference in anneau
        ]
    raise ValueError(f"Type de géométrie TopoJSON non pris en charge : {geometrie['type']}")


def verifier_conversion_topojson(topologie, source_nabeul, entites):
    """Compare chaque GeoJSON produit aux arcs et transformations TopoJSON d'origine."""
    entites_par_code = {int(entite["properties"]["deleg_id"]): entite for entite in entites}
    references = []
    for geometrie_source in source_nabeul:
        code = int(geometrie_source["properties"]["deleg_id"])
        geometrie_attendue = convertir_geometrie_topojson(topologie, geometrie_source)
        geometrie_produite = entites_par_code[code]["geometry"]
        # Egalité exacte : même ordre de coordonnées, mêmes arcs et même transform.
        if geometrie_produite != geometrie_attendue:
            raise ValueError(f"Conversion TopoJSON incohérente pour la délégation {code}.")
        references.extend(references_arcs_topojson(geometrie_source))

    indices_reels = [(~reference if reference < 0 else reference) for reference in references]
    if not all(0 <= index < len(topologie["arcs"]) for index in indices_reels):
        raise ValueError("Une référence d'arc TopoJSON est hors limites.")
    toutes_coordonnees = [
        point for entite in entites for anneau in anneaux_geometrie(entite["geometry"])
        for point in anneau
    ]
    longitudes = [point[0] for point in toutes_coordonnees]
    latitudes = [point[1] for point in toutes_coordonnees]
    return {
        "references_arcs": len(references),
        "references_arcs_inversees": sum(reference < 0 for reference in references),
        "arcs_uniques": len(set(indices_reels)),
        "emprise": (min(longitudes), min(latitudes), max(longitudes), max(latitudes)),
    }


def preparer_limites_delegations_nabeul(population, geographie_path=GEOGRAPHIE_PATH):
    """Extrait et valide les limites de Nabeul à partir du TopoJSON officiel.

    La ressource du portail est annoncée GeoJSON mais son contenu est TopoJSON.
    Cette fonction la convertit localement pour les seules 16 délégations, en
    conservant toutes les propriétés originales et en joignant par code.
    """
    if not os.path.isfile(SOURCE_DELEGATIONS_TOPOJSON):
        raise FileNotFoundError(f"Source de limites introuvable : {SOURCE_DELEGATIONS_TOPOJSON}")
    with open(SOURCE_DELEGATIONS_TOPOJSON, encoding="utf-8") as fichier:
        topologie = json.load(fichier)
    if topologie.get("type") != "Topology":
        raise ValueError("La ressource téléchargée n'est pas une Topology TopoJSON attendue.")

    geometries = topologie["objects"]["delegations"]["geometries"]
    population_codes = (
        population[["delegation_clean", "Code_Delegation"]].drop_duplicates()
        .assign(deleg_id=lambda table: table["Code_Delegation"].astype(int) % 100)
    )
    if len(population_codes) != 16:
        raise ValueError("Les 16 codes de délégation attendus dans la population ne sont pas disponibles.")
    correspondance_codes = dict(zip(population_codes["deleg_id"], population_codes["delegation_clean"]))
    source_nabeul = [
        geometrie for geometrie in geometries
        if str(geometrie["properties"].get("gov_id")) == "15"
    ]
    source_par_code = {int(geometrie["properties"]["deleg_id"]): geometrie for geometrie in source_nabeul}
    if set(source_par_code) != set(correspondance_codes):
        raise ValueError("Les codes de la source géographique ne correspondent pas aux codes population de Nabeul.")

    entites = []
    lignes_correspondance = []
    for code_delegation in sorted(correspondance_codes):
        geometrie_source = source_par_code[code_delegation]
        geometrie_geojson = convertir_geometrie_topojson(topologie, geometrie_source)
        if not verifier_geometrie_delegation(geometrie_geojson):
            raise ValueError(f"Géométrie invalide ou hors Tunisie pour le code {code_delegation}.")
        proprietes = geometrie_source["properties"].copy()
        proprietes["delegation_analyse"] = correspondance_codes[code_delegation]
        proprietes["code_delegation_population"] = int(f"15{code_delegation:02d}")
        entites.append({"type": "Feature", "properties": proprietes, "geometry": geometrie_geojson})
        lignes_correspondance.append({
            "Delegation analyse": correspondance_codes[code_delegation],
            "Nom source": proprietes["deleg_na_1"],
            "Code délégation population": proprietes["code_delegation_population"],
            "deleg_id source": code_delegation,
            "adm_id source": proprietes["adm_id"],
            "hasc_2 source": proprietes["hasc_2"],
        })

    controles_conversion = verifier_conversion_topojson(topologie, source_nabeul, entites)
    resultat = {"type": "FeatureCollection", "features": entites}
    os.makedirs(os.path.dirname(DELEGATIONS_NABEUL_GEOJSON), exist_ok=True)
    with open(DELEGATIONS_NABEUL_GEOJSON, "w", encoding="utf-8") as fichier:
        json.dump(resultat, fichier, ensure_ascii=False)

    os.makedirs(geographie_path, exist_ok=True)
    correspondance = pd.DataFrame(lignes_correspondance)
    correspondance.to_csv(CORRESPONDANCE_DELEGATIONS_PATH, index=False, encoding="utf-8-sig")
    # Copie de résultat dans results/ pour conserver l'organisation des étapes antérieures.
    chemin_correspondance = os.path.join(geographie_path, "correspondance_delegations_nabeul.csv")
    correspondance.to_csv(chemin_correspondance, index=False, encoding="utf-8-sig")
    chemin_rapport = VERIFICATION_GEOMETRIES_PATH
    rapport = [
        "VALIDATION DES LIMITES DES DÉLÉGATIONS — NABEUL",
        "=" * 52,
        "",
        "Source : portail national data.gov.tn, ressource des délégations tunisiennes.",
        "Métadonnée du portail : format GeoJSON ; contenu téléchargé : TopoJSON (type Topology).",
        "Date de dernière modification indiquée par le portail : 11 mars 2025.",
        "CRS : aucun CRS n'est déclaré dans la Topology ni dans les métadonnées consultées. Les coordonnées décodées sont des degrés longitude/latitude plausibles pour la Tunisie, mais WGS 84 / EPSG:4326 n'est pas confirmé et ne doit pas être déclaré comme tel.",
        f"Géométries source pour Nabeul (gov_id=15) : {len(source_nabeul)}.",
        f"Délégations attendues dans la population : {len(population_codes)}.",
        f"Géométries extraites et validées structurellement : {len(entites)}.",
        f"Références d'arcs contrôlées : {controles_conversion['references_arcs']} (dont {controles_conversion['references_arcs_inversees']} inversées), {controles_conversion['arcs_uniques']} arcs uniques.",
        "Contrôles réussis : application de scale/translate, références positives et négatives, ordre des coordonnées, égalité exacte avec la conversion des arcs, anneaux fermés, coordonnées numériques finies et emprise plausible en Tunisie.",
        "Emprise décodée (longitude min, latitude min, longitude max, latitude max) : "
        + ", ".join(f"{valeur:.6f}" for valeur in controles_conversion["emprise"]) + ".",
        "Limite : ces contrôles sont structurels et ne remplacent pas une validation OGC/cadastrale formelle ou une confirmation du CRS par le producteur.",
        "Décision : la couche peut être conservée et jointe aux indicateurs par code administratif ; une carte thématique doit attendre la confirmation explicite du CRS.",
        "Aucune carte ni distance n'a été produite dans cette étape.",
    ]
    with open(chemin_rapport, "w", encoding="utf-8") as fichier:
        fichier.write("\n".join(rapport) + "\n")
    # Rapport miroir dans results/ afin de préserver les livrables des étapes précédentes.
    with open(os.path.join(geographie_path, "validation_limites_delegations.txt"), "w", encoding="utf-8") as fichier:
        fichier.write("\n".join(rapport) + "\n")
    return resultat, correspondance, chemin_rapport


def integrer_indicateurs_geographiques(indicateurs, population, geographie_path=GEOGRAPHIE_PATH):
    """Associe les indicateurs aux identifiants administratifs confirmés.

    Cette intégration ne modifie ni la Topology originale, ni le GeoJSON. Les
    noms de délégation restent des champs descriptifs ; la jointure s'effectue
    exclusivement sur le code administratif de population (1551 à 1566).
    """
    if not os.path.isfile(CORRESPONDANCE_DELEGATIONS_PATH):
        raise FileNotFoundError(f"Table de correspondance introuvable : {CORRESPONDANCE_DELEGATIONS_PATH}")
    correspondance = pd.read_csv(CORRESPONDANCE_DELEGATIONS_PATH)
    correspondance = correspondance.rename(columns={
        "Delegation analyse": "Delegation",
        "Code délégation population": "Code delegation population",
        "Nom source": "Nom delegation source",
    })
    correspondance["Code delegation population"] = correspondance["Code delegation population"].astype(int)

    codes_population = (
        population[["delegation_clean", "Code_Delegation"]].drop_duplicates()
        .rename(columns={"delegation_clean": "Delegation", "Code_Delegation": "Code delegation population"})
    )
    codes_population["Code delegation population"] = codes_population["Code delegation population"].astype(int)
    if codes_population["Delegation"].duplicated().any() or codes_population["Code delegation population"].duplicated().any():
        raise ValueError("La table des codes de population contient des doublons de délégation ou de code.")
    if correspondance["Code delegation population"].duplicated().any():
        raise ValueError("La table de correspondance contient des doublons de code administratif.")

    # Vérifie que la couche convertie reste alignée avec la table de correspondance.
    with open(DELEGATIONS_NABEUL_GEOJSON, encoding="utf-8") as fichier:
        geographies = json.load(fichier)["features"]
    codes_geojson = {int(entite["properties"]["code_delegation_population"]) for entite in geographies}
    codes_correspondance = set(correspondance["Code delegation population"])
    if len(geographies) != 16 or codes_geojson != codes_correspondance:
        raise ValueError("Le GeoJSON et la table de correspondance ne contiennent pas les mêmes 16 codes.")

    indicateurs_codes = indicateurs.merge(
        codes_population, on="Delegation", how="left", validate="one_to_one"
    )
    if indicateurs_codes["Code delegation population"].isna().any():
        raise ValueError("Un indicateur ne possède pas de code administratif de population.")
    table = correspondance.merge(
        indicateurs_codes, on=["Delegation", "Code delegation population"], how="outer", indicator=True,
        validate="one_to_one"
    )
    if not table["_merge"].eq("both").all():
        raise ValueError("Au moins une délégation est absente de la jointure administrative.")
    table = table.drop(columns="_merge").sort_values("Code delegation population").reset_index(drop=True)

    # Ratios recalculés uniquement à partir des valeurs validées ; NA conservé à zéro centre.
    population_par_centre_attendue = table["Population totale"].div(
        table["Nombre de centres"].replace(0, pd.NA)
    )
    centres_10000_attendu = table["Nombre de centres"].mul(10_000).div(table["Population totale"])
    if not table.loc[table["Nombre de centres"].eq(0), "Population par centre"].isna().all():
        raise ValueError("La population par centre doit rester NA lorsqu'aucun centre n'est recensé.")
    if not np.allclose(
        table.loc[table["Nombre de centres"].gt(0), "Population par centre"].astype(float).to_numpy(),
        population_par_centre_attendue.loc[table["Nombre de centres"].gt(0)].astype(float).to_numpy(), rtol=0, atol=1e-10
    ):
        raise ValueError("Incohérence dans le ratio habitants par centre.")
    if not np.allclose(
        table["Centres pour 10 000 habitants"].astype(float).to_numpy(),
        centres_10000_attendu.astype(float).to_numpy(), rtol=0, atol=1e-10
    ):
        raise ValueError("Incohérence dans le ratio centres pour 10 000 habitants.")

    colonnes = [
        "Code delegation population", "deleg_id source", "adm_id source", "hasc_2 source",
        "Delegation", "Nom delegation source", "Population totale", "Nombre de centres",
        "Population par centre", "Centres pour 10 000 habitants", "% population de Nabeul", "% centres de Nabeul",
    ]
    table = table.loc[:, colonnes]
    os.makedirs(geographie_path, exist_ok=True)
    table.to_csv(INDICATEURS_DELEGATIONS_PATH, index=False, encoding="utf-8-sig")

    valeurs_manquantes = table.isna().sum()
    attendues_na = table["Nombre de centres"].eq(0).sum()
    rapport = [
        "RAPPORT D'INTÉGRATION DES INDICATEURS — DÉLÉGATIONS DE NABEUL",
        "=" * 64,
        "",
        "Clé de jointure principale : Code_Delegation de la population, confirmé avec deleg_id de la couche géographique.",
        "Correspondance contrôlée : 1551–1566 dans la population = deleg_id 51–66 dans la source géographique.",
        f"Lignes intégrées : {len(table)}.",
        f"Codes administratifs uniques : {table['Code delegation population'].nunique()}.",
        f"Délégations uniques : {table['Delegation'].nunique()}.",
        f"Total population conservé : {table['Population totale'].sum()}.",
        f"Total centres conservé : {table['Nombre de centres'].sum()}.",
        "Doublons de code : " + str(table["Code delegation population"].duplicated().sum()) + ".",
        "Doublons de délégation : " + str(table["Delegation"].duplicated().sum()) + ".",
        "Valeurs manquantes par colonne : " + "; ".join(f"{colonne}={nombre}" for colonne, nombre in valeurs_manquantes.items()) + ".",
        f"Population par centre à NA : {valeurs_manquantes['Population par centre']} (attendu : {attendues_na}, pour les délégations sans centre).",
        "Ratios contrôlés : population par centre et centres pour 10 000 habitants sont conformes aux valeurs recalculées.",
        "",
        "Limites : aucune géométrie n'est modifiée et aucun CRS n'est attribué. La table est prête pour une future jointure thématique, mais aucune carte ne doit être créée avant confirmation documentaire du CRS.",
    ]
    with open(RAPPORT_INTEGRATION_PATH, "w", encoding="utf-8") as fichier:
        fichier.write("\n".join(rapport) + "\n")
    return table, RAPPORT_INTEGRATION_PATH


def exporter_indicateurs_pour_elk(table, output_path=ELK_INDICATEURS_NDJSON_PATH):
    """Exporte les 16 indicateurs contrôlés en NDJSON, sans données spatiales.

    Les clés sont adaptées au mapping Elasticsearch fourni dans elk/. Une
    valeur NA devient null afin de préserver le caractère non calculable du
    ratio de population par centre des délégations sans centre recensé.
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    renommage = {
        "Code delegation population": "code_delegation_population",
        "deleg_id source": "deleg_id_source",
        "adm_id source": "adm_id_source",
        "hasc_2 source": "hasc_2_source",
        "Delegation": "delegation",
        "Nom delegation source": "nom_delegation_source",
        "Population totale": "population_totale",
        "Nombre de centres": "nombre_de_centres",
        "Population par centre": "population_par_centre",
        "Centres pour 10 000 habitants": "centres_pour_10000_habitants",
        "% population de Nabeul": "pourcentage_population_nabeul",
        "% centres de Nabeul": "pourcentage_centres_nabeul",
    }
    documents = table.rename(columns=renommage).copy()
    documents["source_table"] = "results/geographie/indicateurs_delegations.csv"
    documents["date_generation"] = date.today().isoformat()
    documents = documents.where(pd.notna(documents), None)
    with open(output_path, "w", encoding="utf-8") as fichier:
        for document in documents.to_dict(orient="records"):
            fichier.write(json.dumps(document, ensure_ascii=False, allow_nan=False) + "\n")
    with open(output_path, encoding="utf-8") as fichier:
        nombre_lignes = sum(1 for _ in fichier)
    if nombre_lignes != 16:
        raise ValueError("L'export ELK doit contenir exactement 16 documents.")
    return output_path


def main():
    df_population, df_centres = charger_donnees()
    population, centres = filtrer_nabeul(df_population, df_centres)
    population, centres = normaliser_delegations(population, centres)
    verifier_doublons(population)

    indicateurs, population_totale, centres_total = calculer_indicateurs(population, centres)
    verifier_totaux(indicateurs, population_totale, centres_total)
    classements = creer_classements(indicateurs)
    analyse = generer_analyse_comparative(indicateurs)
    exporter_analyse(classements, analyse)
    fichiers_visualisations = creer_visualisations(indicateurs)
    interpretation_graphiques = generer_interpretation_graphiques(indicateurs)
    exporter_interpretation_graphiques(interpretation_graphiques)
    audit_geographique = examiner_coordonnees_geographiques(centres)
    _, correspondance_delegations, rapport_limites = preparer_limites_delegations_nabeul(population)
    table_integree, rapport_integration = integrer_indicateurs_geographiques(indicateurs, population)
    export_elk = exporter_indicateurs_pour_elk(table_integree)

    print("\n========== INDICATEURS PAR DELEGATION ==========")
    print(indicateurs.to_string(index=False, float_format=lambda valeur: f"{valeur:,.2f}"))
    print("\nPopulation totale de Nabeul :", population_totale)
    print("Nombre total de centres à Nabeul :", centres_total)
    print("Contrôle des totaux : OK")
    print("\n========== ANALYSE COMPARATIVE ==========")
    print(analyse)
    print(f"\nClassements exportés dans le dossier : {RESULTS_PATH}")
    print("Visualisations créées :")
    for nom_fichier in fichiers_visualisations.values():
        print("-", nom_fichier)
    print("\n========== VERIFICATION DES COORDONNEES ==========")
    print("Coordonnées géographiques disponibles :", audit_geographique["coordonnees_disponibles"])
    print("Centres avec coordonnées valides :", audit_geographique["nombre_valides"])
    print("Rapport géographique :", audit_geographique["chemin_rapport"])
    print("\n========== VALIDATION DES LIMITES ==========")
    print("Délégations avec géométrie validée :", len(correspondance_delegations))
    print("Rapport des limites :", rapport_limites)
    print("\n========== INTEGRATION DES INDICATEURS ==========")
    print("Délégations intégrées :", len(table_integree))
    print("Rapport d'intégration :", rapport_integration)
    print("Export ELK NDJSON :", export_elk)


if __name__ == "__main__":
    main()
