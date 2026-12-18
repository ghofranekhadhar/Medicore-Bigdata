from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "Dossier_transmission_AccessFlow_binome.docx"
BLUE = "1F4E78"
PALE = "EAF2F8"
BORDER = "D9D9D9"


def shade(cell, value):
    props = cell._tc.get_or_add_tcPr()
    node = OxmlElement("w:shd")
    node.set(qn("w:fill"), value)
    props.append(node)


def border(cell):
    props = cell._tc.get_or_add_tcPr()
    nodes = props.first_child_found_in("w:tcBorders")
    if nodes is None:
        nodes = OxmlElement("w:tcBorders")
        props.append(nodes)
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        key = qn("w:" + side)
        element = nodes.find(key)
        if element is None:
            element = OxmlElement("w:" + side)
            nodes.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "6")
        element.set(qn("w:color"), BORDER)


def set_margins(cell):
    props = cell._tc.get_or_add_tcPr()
    margins = props.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        props.append(margins)
    for side in ("top", "start", "bottom", "end"):
        node = OxmlElement("w:" + side)
        node.set(qn("w:w"), "100")
        node.set(qn("w:type"), "dxa")
        margins.append(node)


def run(p, text, bold=False, size=10, color=None):
    r = p.add_run(text)
    r.bold = bold
    r.font.name = "Aptos"
    r.font.size = Pt(size)
    if color:
        r.font.color.rgb = RGBColor.from_string(color)
    return r


def para(doc, text, lead=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.08
    if lead:
        run(p, lead, bold=True)
    run(p, text)
    return p


def heading(doc, text, level=1):
    p = doc.add_heading(text, level)
    p.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(5)
    for r in p.runs:
        r.font.name = "Aptos Display"
        r.font.color.rgb = RGBColor(0, 0, 0)
    return p


def bullet(doc, text):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    run(p, text)


def table(doc, headers, rows, widths):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, value in enumerate(headers):
        c = t.rows[0].cells[i]
        c.text = ""
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run(p, value, bold=True, size=9, color="FFFFFF")
        shade(c, BLUE); border(c); set_margins(c)
        c.width = Inches(widths[i])
    for ri, values in enumerate(rows):
        cells = t.add_row().cells
        for i, value in enumerate(values):
            c = cells[i]
            c.text = ""
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            run(p, str(value), size=9)
            if ri % 2:
                shade(c, PALE)
            border(c); set_margins(c)
            c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            c.width = Inches(widths[i])
    doc.add_paragraph()
    return t


doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
sec.top_margin = sec.bottom_margin = Inches(0.75)
sec.left_margin = sec.right_margin = Inches(0.8)
doc.styles["Normal"].font.name = "Aptos"
doc.styles["Normal"].font.size = Pt(10.5)

footer = sec.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
run(footer, "AccessFlow - Dossier de transmission pour rapport professionnel", size=8, color="666666")

# Cover
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_before = Pt(76)
run(p, "ACCESSFLOW", bold=True, size=30, color=BLUE)
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
run(p, "Dossier de transmission complet", size=17)
p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
run(p, "Projet Big Data Santé - Gouvernorat de Nabeul - Tunisie", size=12, color="444444")
doc.add_paragraph()
table(doc, ["Élément", "Contenu"], [
    ("Destinataire", "Binôme en charge du rapport professionnel et son agent de rédaction"),
    ("Objectif", "Expliquer le projet, les résultats validés, l'architecture et l'état réel des extensions"),
    ("Périmètre validé", "16 délégations, 863 172 habitants, 93 centres recensés"),
    ("Principe", "Distinguer toujours les fonctions réalisées, préparées et restant à développer"),
], [1.55, 4.95])
para(doc, "Ce fichier peut être transmis directement à la binôme. Il contient un prompt prêt à envoyer à son agent ainsi qu'une description complète d'AccessFlow. Il ne faut pas modifier les faits techniques lors de la rédaction du rapport.")
doc.add_page_break()

heading(doc, "1 Présentation complète du projet")
para(doc, "AccessFlow est un projet Big Data Santé consacré au gouvernorat de Nabeul en Tunisie. Il analyse la répartition quantitative des centres de santé de base recensés dans les 16 délégations par rapport à leur population. Le projet répond à la question suivante : comment comparer les délégations à partir de leur population et du nombre de centres recensés, tout en préparant une architecture de données évolutive ?")
para(doc, "Le projet est fondé sur des données réelles disponibles. Il reste descriptif : il ne prétend pas mesurer l'accessibilité géographique réelle, les distances routières, les temps de déplacement, la qualité des soins ou la capacité opérationnelle des établissements.")

heading(doc, "2 Chiffres et données de référence")
table(doc, ["Élément", "Valeur validée", "Signification"], [
    ("Délégations", "16", "Unité territoriale de comparaison"),
    ("Population totale", "863 172 habitants", "Total contrôlé du périmètre Nabeul"),
    ("Centres recensés", "93", "Centres issus du fichier utilisé et filtrés pour Nabeul"),
    ("Centres sans coordonnées GPS", "93", "Aucune latitude ou longitude exploitable dans le fichier source"),
    ("CRS des limites", "Non confirmé", "Pas de reprojection ni de carte géographique définitive"),
], [1.5, 1.65, 3.35])
para(doc, "La source de population est le fichier data/Population_Secteur_Age_Sexe_Dynamique.xlsx. La source des établissements est data/centres-de-soins-de-sante-de-base.json. Cette source nationale comporte 1 442 enregistrements ; le projet filtre les données pour conserver le périmètre de Nabeul.")
para(doc, "Une éventuelle liste de 115 CSB ne doit jamais être fusionnée automatiquement avec les 93 centres du projet. Avant tout rapprochement, il faudrait confirmer la date, la couverture, la définition des établissements et les identifiants communs.", lead="Règle indispensable : ")

heading(doc, "3 Indicateurs calculés")
table(doc, ["Indicateur", "Définition", "Règle de qualité"], [
    ("Population totale", "Somme des habitants par délégation", "Conservée comme donnée de référence"),
    ("Nombre de centres", "Nombre de centres recensés par délégation", "Total validé : 93"),
    ("Population par centre", "Population divisée par nombre de centres", "NA quand aucun centre ; jamais 0"),
    ("Centres pour 10 000 habitants", "Centres / population × 10 000", "Indicateur relatif de comparaison"),
    ("Part de population", "Population délégation / population totale", "Poids démographique"),
    ("Part des centres", "Centres délégation / 93", "Poids de l'offre recensée"),
], [1.55, 3.05, 1.9])
para(doc, "Le nombre de centres seul ne suffit pas à dire qu'une délégation est mieux desservie. Il doit être comparé à la population. Les délégations sans centre recensé conservent une valeur non calculable pour population par centre ; cette valeur n'est jamais remplacée par un zéro artificiel.")

heading(doc, "4 Travaux effectivement réalisés")
heading(doc, "4.1 Analyse et résultats Python", level=2)
for item in [
    "Lecture des données de population et des centres dans analyse_nabeul.py.",
    "Filtrage du gouvernorat de Nabeul, harmonisation des noms de délégations et contrôles de doublons.",
    "Calcul des indicateurs, contrôles des totaux et conservation des valeurs non calculables.",
    "Production de trois classements : nombre de centres, population par centre et centres pour 10 000 habitants.",
    "Production de l'analyse comparative descriptive dans results/analyse_comparative_nabeul.txt.",
]: bullet(doc, item)

heading(doc, "4.2 Visualisations", level=2)
for item in [
    "Population par délégation.",
    "Nombre de centres par délégation.",
    "Population par centre.",
    "Centres pour 10 000 habitants.",
    "Relation entre population et nombre de centres.",
]: bullet(doc, item)
para(doc, "Les graphiques sont enregistrés dans results/visualisations/ avec une interprétation descriptive associée.")

heading(doc, "4.3 Préparation géographique", level=2)
for item in [
    "Extraction et conversion des limites des 16 délégations de Nabeul depuis une ressource TopoJSON officielle.",
    "Contrôles structurels des géométries : arcs, transformations, anneaux fermés, coordonnées finies et emprise plausible.",
    "Création de la table intégrée results/geographie/indicateurs_delegations.csv, avec les codes administratifs confirmés.",
    "Audit des coordonnées : le fichier des centres ne fournit pas de coordonnées utilisables.",
    "Vérification du CRS : aucune confirmation documentaire suffisante pour déclarer EPSG 4326 ou WGS84.",
]: bullet(doc, item)

doc.add_page_break()

heading(doc, "5 Architecture technique du projet")
para(doc, "AccessFlow conserve l'analyse Python existante et ajoute une architecture technique permettant d'évoluer vers une démonstration Big Data. L'architecture ne remplace pas les résultats existants : elle les complète.")
table(doc, ["Composant", "Rôle", "État actuel"], [
    ("Python Pandas", "Préparation, calcul des indicateurs et exports", "Réalisé"),
    ("Matplotlib", "Graphiques descriptifs", "Réalisé"),
    ("Elasticsearch", "Index et agrégations d'indicateurs", "Préparé et utilisé dans les contrôles précédents"),
    ("Logstash", "Ingestion du CSV d'indicateurs vers Elasticsearch", "Préparé ; filtre BOM et valeurs NA traités"),
    ("Kibana", "Dashboard de six visualisations", "Créé ; doit être revalidé à chaque démarrage de stack"),
    ("Kafka", "Transport futur d'événements", "Infrastructure préparée ; pas de flux métier réalisé"),
    ("Spark Jupyter", "Traitements batch et streaming futurs", "Infrastructure préparée ; scripts métier absents"),
    ("MongoDB", "Stockage documentaire futur", "Infrastructure préparée"),
    ("Redis", "Cache ou état temporaire de streaming", "Infrastructure préparée"),
], [1.45, 3.0, 2.05])

heading(doc, "5.1 ELK existant", level=2)
para(doc, "L'index Elasticsearch prévu est accessflow-indicateurs-delegation-v1. Son contenu de référence est de 16 documents, 863 172 habitants et 93 centres. Le dashboard AccessFlow Indicateurs territoriaux de Nabeul contient six panneaux : population, centres, habitants par centre, centres pour 10 000 habitants, comparaison population-centres et tableau récapitulatif.")
para(doc, "Le pipeline Logstash lit results/geographie/indicateurs_delegations.csv. Il élimine l'en-tête du CSV avec BOM UTF-8 et garde population_par_centre absent lorsqu'il est non calculable. Les NA ne deviennent jamais zéro.")

heading(doc, "5.2 Infrastructure Docker préparée", level=2)
table(doc, ["Service", "Port local", "Rôle"], [
    ("Elasticsearch", "9201", "Index des indicateurs"),
    ("Kibana", "5602", "Dashboard"),
    ("Kafka", "9092", "Broker KRaft mono-nœud futur"),
    ("Kafka UI", "8085", "Interface de Kafka"),
    ("MongoDB", "27017", "Base documentaire future"),
    ("Redis", "6379", "Cache ou état futur"),
    ("Spark Jupyter", "8888", "Environnement batch et streaming futur"),
], [1.6, 1.15, 3.75])
para(doc, "Tous les ports publiés sont limités à 127.0.0.1. Le fichier elk/docker-compose.yml définit également le réseau accessflow-net et les volumes persistants Elasticsearch, Kafka et MongoDB.")

heading(doc, "6 État réel des améliorations Big Data")
table(doc, ["Élément", "Statut exact", "Ce qu'il ne faut pas affirmer"], [
    ("PySpark Batch", "À développer et à exécuter", "Ne pas dire que Spark a déjà produit les résultats"),
    ("Kafka streaming", "À développer", "Ne pas dire qu'un flux de santé réel est disponible"),
    ("Spark Structured Streaming", "À développer", "Ne pas dire que le streaming est fonctionnel"),
    ("MongoDB", "Service préparé", "Ne pas dire que les consultations y sont stockées"),
    ("Redis", "Service préparé", "Ne pas dire qu'il est utilisé par un pipeline métier"),
    ("Tests de performance et panne", "À réaliser et documenter", "Ne pas inventer des chiffres de performance"),
    ("Carte des centres et distances", "Bloquée par GPS/CRS", "Ne pas conclure sur l'accessibilité réelle"),
], [1.65, 2.1, 2.75])

heading(doc, "7 Améliorations prévues dans le prolongement du projet")
para(doc, "Les améliorations suivantes sont compatibles avec le travail existant. Elles doivent être ajoutées sans supprimer ou modifier les résultats sources déjà validés.")
for item in [
    "Créer un traitement PySpark Batch dans src/batch/ qui reproduit des contrôles et agrégations de référence à partir de données réelles.",
    "Comparer les résultats Spark avec les résultats Python : 16 délégations, 863 172 habitants, 93 centres et valeurs NA conservées.",
    "Créer des tests dans tests/ et mesurer simplement la durée, les volumes lus et les volumes écrits.",
    "Créer explicitement des topics Kafka, puisque l'auto-création est désactivée.",
    "Créer seulement si nécessaire des événements de démonstration clairement étiquetés comme simulés et séparés de toute donnée réelle.",
    "Créer un job Spark Structured Streaming minimal pour valider un schéma, agréger quelques événements simulés et publier un résultat dans un index distinct.",
    "Ajouter MongoDB seulement si la persistance détaillée apporte une valeur démontrable ; ajouter Redis seulement pour un besoin concret de cache ou compteur.",
    "Réaliser des tests limités et reproductibles de redémarrage, de logs et de performance sans supprimer les volumes Docker.",
]: bullet(doc, item)

heading(doc, "8 Limites scientifiques et règles à respecter")
for item in [
    "Ne pas inventer de coordonnées GPS, de distances, de localités géolocalisées ou de CRS.",
    "Ne pas déclarer la couche géographique en EPSG 4326 ou WGS84 sans confirmation officielle.",
    "Ne pas remplacer une valeur NA par zéro.",
    "Ne pas fusionner les 93 centres avec une liste de 115 CSB sans audit de correspondance.",
    "Ne pas mesurer l'accessibilité géographique réelle sans réseau routier, coordonnées vérifiées et données de capacité.",
    "Ne pas présenter les événements simulés comme des statistiques sanitaires réelles.",
    "Ne pas affirmer qu'un composant technique est fonctionnel sans test, commande, log ou capture à l'appui.",
]: bullet(doc, item)

doc.add_page_break()

heading(doc, "9 Prompt prêt à envoyer à l'agent de la binôme")
para(doc, "Copier le texte ci-dessous et l'envoyer à l'agent chargé d'aider à rédiger le rapport. Il doit utiliser ce dossier comme contexte de référence.")
prompt = '''Tu dois aider à rédiger un rapport professionnel complet sur le projet AccessFlow, un projet Big Data Santé appliqué au gouvernorat de Nabeul en Tunisie.

Le projet analyse de manière descriptive la répartition quantitative des centres de santé de base recensés par rapport à la population des 16 délégations de Nabeul. Les données validées sont : 16 délégations, 863 172 habitants et 93 centres recensés. Les indicateurs calculés sont la population totale, le nombre de centres, la population par centre, les centres pour 10 000 habitants, la part de population et la part des centres.

Les résultats déjà réalisés sont : préparation des données avec Python/Pandas, contrôles de doublons et de totaux, classements comparatifs, analyse descriptive, cinq graphiques Matplotlib, préparation et contrôle structurel des limites géographiques, intégration des indicateurs par codes administratifs, index Elasticsearch, pipeline Logstash et dashboard Kibana à six panneaux.

Les fichiers importants sont analyse_nabeul.py, results/geographie/indicateurs_delegations.csv, results/visualisations/, elk/docker-compose.yml, elk/logstash/indicateurs_delegations.conf, elk/kibana/create_accessflow_dashboard.ps1 et results/elk/.

Tu dois distinguer explicitement les éléments réalisés des éléments seulement préparés. L'infrastructure Docker prévoit Kafka, Kafka UI, MongoDB, Redis et Spark/Jupyter, mais les scripts PySpark Batch, Kafka producer, Spark Streaming, stockage MongoDB/Redis métier et tests de performance/panne ne sont pas encore réalisés ou validés. Ne les présente jamais comme terminés sans preuve d'exécution.

Règles obligatoires : ne jamais inventer de coordonnées GPS, CRS, distances, données de consultations, sources, performances ou résultats. Ne pas remplacer les valeurs NA par zéro. Ne pas fusionner les 93 centres avec une éventuelle liste de 115 CSB. Ne pas prétendre mesurer l'accessibilité géographique réelle, car les coordonnées des centres sont absentes et le CRS des limites administratives n'est pas confirmé.

Rédige un rapport clair, universitaire et professionnel. Présente le contexte, la problématique, les données, la méthodologie Python, les indicateurs, les résultats, les visualisations, la préparation géographique, l'architecture ELK et la nouvelle architecture Big Data. Présente PySpark Batch, Kafka streaming, MongoDB et Redis comme des améliorations prévues ou à valider, sauf si l'équipe fournit des preuves réelles de leur exécution. Termine par les limites et perspectives. Chaque affirmation technique doit être reliée à un fichier, un résultat, un test ou une capture disponible.'''
p = doc.add_paragraph()
p.paragraph_format.left_indent = Inches(0.25)
p.paragraph_format.right_indent = Inches(0.25)
p.paragraph_format.space_after = Pt(8)
run(p, prompt, size=9)

heading(doc, "10 Message court à envoyer avec le fichier")
para(doc, "Bonjour, voici le dossier complet de transmission du projet AccessFlow. Il explique les données, les résultats déjà validés, l'architecture technique, les limites et les améliorations Big Data prévues. Tu peux le transmettre à ton agent pour rédiger le rapport professionnel. Merci de conserver la différence entre ce qui est réalisé, ce qui est préparé et ce qui reste à développer, afin de ne pas ajouter de résultats non vérifiés.")

doc.core_properties.title = "Dossier transmission AccessFlow binome"
doc.core_properties.subject = "Contexte complet et prompt de rédaction du rapport AccessFlow"
doc.core_properties.author = "Projet AccessFlow"
doc.save(OUT)
print(OUT)
