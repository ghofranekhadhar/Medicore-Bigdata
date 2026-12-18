
import pandas as pd
import json
import os

data_path = "data"

print("\n========== 1. ACTIVITE SANITAIRE ==========")

df_activite = pd.read_csv(
    os.path.join(data_path, "Activite_Sante_Nabeul_extrait_rapport.csv"),
    sep=";",
    encoding="utf-8-sig"
)

print(df_activite.to_string(index=False))


print("\n========== 2. CENTRES DE SANTE ==========")

with open(
    os.path.join(data_path, "centres-de-soins-de-sante-de-base.json"),
    encoding="utf-8"
) as f:
    centres = json.load(f)

df_centres = pd.DataFrame(centres)

print("Nombre total de centres :", len(df_centres))
print("\nGouvernorats disponibles :")
print(sorted(df_centres["gouvernorat"].dropna().unique()))

nabeul = df_centres[
    df_centres["gouvernorat"].astype(str).str.strip().str.upper() == "NABEUL"
]

print("\nNombre de centres à Nabeul :", len(nabeul))
print("\nExemples de centres à Nabeul :")
print(nabeul.head(10).to_string(index=False))


print("\n========== 3. POPULATION ==========")

fichier_excel = os.path.join(
    data_path,
    "Population_Secteur_Age_Sexe_Dynamique.xlsx"
)

df_population = pd.read_excel(
    fichier_excel,
    sheet_name="Population"
)

print("Dimensions :", df_population.shape)

print("\nTypes des colonnes :")
print(df_population.dtypes.to_string())

print("\nGouvernorats disponibles :")
print(
    sorted(
        df_population["Gouvernorat"]
        .dropna()
        .astype(str)
        .unique()
    )
)

population_nabeul = df_population[
    df_population["Gouvernorat"]
    .astype(str).str.strip().str.upper() == "NABEUL"
]

print("\nLignes concernant Nabeul :", len(population_nabeul))
print("\nExemples :")
print(population_nabeul.head(10).to_string(index=False))

print("\nValeurs manquantes :")
print(df_population.isnull().sum().to_string())


print("\n========== 4. RENDEZ-VOUS ET SERVICES ==========")

df_rdv = pd.read_csv(
    os.path.join(data_path, "rdv_service.csv")
)

print("Dimensions :", df_rdv.shape)
print("\nContenu complet :")
print(df_rdv.to_string(index=False))

print("\nEtablissements disponibles :")
print(df_rdv["nom_etab"].unique())


print("\n========== FIN DE L'EXPLORATION ==========")
