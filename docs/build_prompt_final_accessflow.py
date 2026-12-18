from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "Prompt_final_AccessFlow_pour_binome.docx"
BLUE = "17365D"
PALE = "EAF2F8"
BORDER = "D9D9D9"


def shade(cell, color):
    props = cell._tc.get_or_add_tcPr()
    node = OxmlElement("w:shd")
    node.set(qn("w:fill"), color)
    props.append(node)


def border(cell):
    props = cell._tc.get_or_add_tcPr()
    borders = props.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        props.append(borders)
    for edge in ("top", "left", "bottom", "right"):
        tag = qn("w:" + edge)
        item = borders.find(tag)
        if item is None:
            item = OxmlElement("w:" + edge)
            borders.append(item)
        item.set(qn("w:val"), "single")
        item.set(qn("w:sz"), "6")
        item.set(qn("w:color"), BORDER)


def txt(p, value, bold=False, size=10, color=None):
    r = p.add_run(value)
    r.font.name = "Aptos"
    r.font.size = Pt(size)
    r.bold = bold
    if color:
        r.font.color.rgb = RGBColor.from_string(color)
    return r


def table(doc, headers, rows, widths):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        c.text = ""
        c.width = Inches(widths[i])
        c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        txt(p, h, True, 9, "FFFFFF")
        shade(c, BLUE)
        border(c)
    for ridx, row in enumerate(rows):
        cells = t.add_row().cells
        for i, val in enumerate(row):
            c = cells[i]
            c.text = ""
            c.width = Inches(widths[i])
            c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            txt(p, str(val), False, 9)
            if ridx % 2:
                shade(c, PALE)
            border(c)
    doc.add_paragraph()


def heading(doc, text, level=1):
    p = doc.add_heading(text, level=level)
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    for r in p.runs:
        r.font.name = "Aptos Display"
        r.font.color.rgb = RGBColor(0, 0, 0)
    return p


def paragraph(doc, text, bold_lead=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.08
    if bold_lead:
        txt(p, bold_lead, True)
    txt(p, text)
    return p


def bullet(doc, text):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(2)
    txt(p, text)


doc = Document()
sec = doc.sections[0]
sec.page_width = Inches(8.5)
sec.page_height = Inches(11)
sec.top_margin = Inches(0.7)
sec.bottom_margin = Inches(0.7)
sec.left_margin = Inches(0.78)
sec.right_margin = Inches(0.78)
doc.styles["Normal"].font.name = "Aptos"
doc.styles["Normal"].font.size = Pt(10.5)
for name, size in (("Title", 24), ("Heading 1", 15), ("Heading 2", 12)):
    doc.styles[name].font.name = "Aptos Display"
    doc.styles[name].font.size = Pt(size)
    doc.styles[name].font.color.rgb = RGBColor(0, 0, 0)

foot = sec.footer.paragraphs[0]
foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
txt(foot, "AccessFlow - Prompt de transmission finale", size=8, color="666666")

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(75)
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
txt(p, "AccessFlow", True, 30, BLUE)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
txt(p, "Prompt final de transmission pour la binome", False, 16)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
txt(p, "Projet Big Data Sante - Gouvernorat de Nabeul", False, 12, "444444")

doc.add_paragraph()
paragraph(doc, "Ce document contient un prompt pret a copier et envoyer a la binome ou a son agent. Il explique le projet complet, les donnees, les resultats, l'architecture et les limites. Il est concu pour etre utilise une fois que les controles techniques de fin de projet auront ete realises.")
table(doc, ["Usage", "Instruction"], [
    ("Pour la binome", "Copier le prompt integral de la section 2 et le transmettre avec le dossier du projet."),
    ("Pour l'agent", "Comprendre le projet sans inventer de donnees, de tests, de cartes ou de resultats."),
    ("Regle de verite", "Ne declarer un element termine que si la verification technique correspondante a ete executee et conservee."),
], [1.35, 5.1])

doc.add_page_break()
heading(doc, "1 Consigne avant envoi")
paragraph(doc, "Le texte ci-dessous est volontairement ecrit comme une transmission de projet finalise. Avant de l'envoyer, l'equipe doit confirmer les points techniques par des preuves : captures, logs, commandes, fichiers de sortie et tests. Si une fonction n'a pas ete executee, elle doit etre ecrite comme preparee ou non verifiee, jamais comme terminee.", "Important : ")

heading(doc, "2 Prompt integral a envoyer a la binome ou a son agent")
prompt = '''
Tu recois le projet AccessFlow, un projet Big Data Sante applique au gouvernorat de Nabeul en Tunisie. Ton role est de comprendre le projet dans son ensemble et de produire une presentation ou un rapport professionnel fidele aux preuves disponibles. Ne modifie pas les donnees de reference, ne fabrique aucune valeur et distingue toujours les resultats verifies, les composants prepares et les travaux restant conditionnels.

IDENTITE DU PROJET
AccessFlow analyse de facon descriptive la repartition des centres de sante de base recenses par rapport a la population des 16 delegations du gouvernorat de Nabeul. La question centrale est : comment les centres recenses sont-ils repartis entre les delegations compte tenu de leur population ? Le projet ne mesure pas encore l'accessibilite geographique reelle, les temps de trajet, la capacite, les ressources humaines ou la qualite des soins.

PERIMETRE VALIDE
- 16 delegations de Nabeul.
- Population totale : 863 172 habitants.
- Centres recenses dans le fichier utilise : 93.
- Deux delegations sans centre recense gardent une valeur non calculable pour la population par centre.
- Les 93 centres ne doivent jamais etre fusionnes automatiquement avec une eventuelle liste de 115 CSB : il faut verifier la periode, le perimetre, la definition et les identifiants avant toute comparaison ou fusion.

DONNEES UTILISEES
1. data/Population_Secteur_Age_Sexe_Dynamique.xlsx : source de population, lue dans la feuille Population et agregée par delegation.
2. data/centres-de-soins-de-sante-de-base.json : liste nationale d'etablissements, filtree pour Nabeul. Ce fichier ne contient pas de latitude ni longitude exploitable.
3. data/geographie/delegations_nabeul.geojson : limites des 16 delegations extraites d'une ressource nationale dont le contenu source est TopoJSON.
4. data/geographie/correspondance_delegations.csv : correspondances entre les codes de population et les codes administratifs geographiques.
5. results/geographie/indicateurs_delegations.csv : table de reference integrant population, centres et indicateurs par delegation.

METHODE ANALYTIQUE
Le script principal analyse_nabeul.py lit les sources, filtre le gouvernorat de Nabeul, harmonise les noms des delegations, controle les doublons et calcule les indicateurs. Les indicateurs sont : population totale, nombre de centres, population par centre, centres pour 10 000 habitants, part de population de Nabeul et part des centres de Nabeul.

REGLES DE CALCUL ET D'INTERPRETATION
- Population par centre = population totale / nombre de centres.
- Centres pour 10 000 habitants = nombre de centres / population x 10 000.
- Si une delegation n'a aucun centre, population par centre reste NA ou absente : elle ne devient jamais zero.
- Le nombre eleve de centres ne signifie pas automatiquement une meilleure desserte : il faut le comparer a la population.
- Les resultats decrivent une repartition quantitative. Ils ne prouvent pas une accessibilite geographique, la qualite des soins ou la capacite des etablissements.

TRAVAUX ANALYTIQUES REALISES
Le projet a produit des classements par nombre de centres, population par centre et centres pour 10 000 habitants. Une analyse comparative descriptive est disponible dans results/analyse_comparative_nabeul.txt. Cinq graphiques Matplotlib ont ete generes : population par delegation, centres par delegation, population par centre, centres pour 10 000 habitants et relation population/centres. Ils sont stockes dans results/visualisations/.

GEOGRAPHIE ET LIMITES
Les 16 limites administratives de Nabeul ont ete extraites, converties et controlees structurellement. La jointure statistique-geographique repose sur les codes administratifs confirmes. Cependant, les coordonnees GPS des centres ne sont pas presentes dans le fichier utilise et le CRS des limites administratives n'est pas officiellement confirme. Il est donc interdit de presenter une carte finale des centres, des distances, des temps de trajet ou une analyse d'accessibilite reelle tant que ces donnees ne sont pas confirmees.

ARCHITECTURE TECHNIQUE
L'architecture utilise ou prepare les composants suivants :
- Python Pandas : nettoyage, calcul des indicateurs, controles et exports.
- Matplotlib : graphiques statiques.
- Elasticsearch : index accessflow-indicateurs-delegation-v1 pour les indicateurs des delegations.
- Logstash : ingestion du fichier results/geographie/indicateurs_delegations.csv vers Elasticsearch.
- Kibana : tableau de bord AccessFlow Indicateurs territoriaux de Nabeul.
- Kafka : broker prevu pour les flux futurs.
- Spark Jupyter : environnement prevu pour les traitements batch et streaming.
- MongoDB : stockage documentaire futur.
- Redis : cache ou etat temporaire futur.

ELK ET DASHBOARD
L'index Elasticsearch de reference est accessflow-indicateurs-delegation-v1. Lorsqu'il est correctement alimente, il doit contenir 16 documents correspondant aux 16 delegations, avec une population agregée de 863 172 et 93 centres. Le dashboard Kibana comporte six panneaux : population par delegation, centres par delegation, habitants par centre, centres pour 10 000 habitants, comparaison population/centres et tableau recapitulatif.

Le pipeline Logstash traite le CSV avec encodage UTF-8 BOM, elimine uniquement la ligne d'en-tete, convertit les champs numeriques et conserve la valeur population_par_centre absente lorsqu'elle n'est pas calculable. Cette valeur n'est jamais convertie en zero.

ARCHITECTURE BIG DATA FINALE A DECRIRE SELON LES PREUVES
Le flux architectural cible est : donnees historiques reelles vers Spark Batch ; evenements nouveaux explicitement simules vers Kafka ; Kafka vers Spark Structured Streaming ; resultats ou agregats vers Elasticsearch et Kibana ; MongoDB et Redis uniquement s'ils ont un usage reel, teste et explique.

Le Batch PySpark doit etre decrit comme une reproduction controlee d'un sous-ensemble des calculs Python. Il doit comparer les resultats Spark a la reference Python et verifier 16 delegations, 863 172 habitants, 93 centres et la conservation des valeurs nulles/non calculables. Les sorties Spark doivent etre placees dans un dossier distinct, sans ecraser les fichiers sources ou les resultats initiaux.

Le streaming Kafka Spark doit etre presente uniquement s'il a ete reellement execute. Les evenements de consultations, s'ils sont simules, doivent porter une indication explicite de simulation et ne doivent jamais etre presentes comme des statistiques sanitaires reelles. L'auto-creation des topics Kafka est desactivee : les topics doivent etre crees explicitement.

STATUT DES COMPOSANTS A RESPECTER
- Python, Pandas, indicateurs, classements et graphiques : realises et servant de reference.
- Preparation geographique : realisee au niveau administratif, mais carte de centres et distances non realisables sans GPS et CRS confirme.
- ELK et dashboard : a confirmer par les derniers tests de conteneurs, index et API Kibana avant toute affirmation finale.
- Kafka, Spark, MongoDB et Redis : infrastructure preparee ; les traitements metier ne doivent etre annonces comme termines qu'apres execution et tests documentes.

FICHIERS A CONSULTER
- analyse_nabeul.py
- results/geographie/indicateurs_delegations.csv
- results/visualisations/
- results/analyse_comparative_nabeul.txt
- data/geographie/delegations_nabeul.geojson
- data/geographie/correspondance_delegations.csv
- elk/docker-compose.yml
- elk/logstash/indicateurs_delegations.conf
- elk/kibana/create_accessflow_dashboard.ps1
- results/elk/rapport_deploiement_elk.md
- results/elk/rapport_correction_dashboard_kibana.md

CONTRAINTES ABSOLUES
- Ne pas inventer de donnees, de coordonnees GPS, de CRS, de distance, de source ou de performance.
- Ne pas remplacer les NA par zero.
- Ne pas confondre 93 centres recenses et une liste potentielle de 115 CSB.
- Ne pas declarer une infrastructure preparee comme un pipeline metier fonctionnel sans test.
- Ne pas attribuer EPSG 4326 ou WGS84 sans preuve documentaire officielle.
- Ne pas conclure sur l'accessibilite reelle sans localisation des centres, localisation des populations et donnees de distance ou de reseau routier.

CONCLUSION DU PROJET
AccessFlow fournit une base analytique fiable pour decrire les differences de repartition quantitative des centres de sante entre les delegations de Nabeul. Sa valeur actuelle repose sur des indicateurs verifies, des classements, des visualisations et une architecture de visualisation ELK. Son evolution Big Data doit renforcer la reproductibilite avec Spark Batch, puis demontrer un flux streaming limite et clairement separe des donnees reelles. Les analyses geographiques avancees restent conditionnees a l'obtention de donnees GPS fiables et a la confirmation du CRS.
'''.strip()

for block in prompt.split("\n\n"):
    if block.isupper() and len(block) < 90:
        heading(doc, block, level=2)
    else:
        paragraph(doc, block)

doc.add_page_break()
heading(doc, "3 Verification de fin avant transmission")
paragraph(doc, "Avant de presenter le prompt comme la version finale du projet, verifier les points suivants. Cette verification protege le rapport contre les affirmations non prouvees.")
table(doc, ["Point a verifier", "Preuve attendue", "Statut a communiquer"], [
    ("Python et indicateurs", "Execution ou sorties existantes : 16, 863 172, 93.", "Realise si confirme."),
    ("Graphiques et classements", "Fichiers dans results/ et results/visualisations/.", "Realise si presents."),
    ("ELK", "Index, compte, agregations et dashboard Kibana.", "Verifie seulement apres test."),
    ("Spark Batch", "Script execute, sorties separees, comparaison Python Spark.", "Realise seulement apres preuve."),
    ("Kafka Streaming", "Topic, flux, job Spark et resultat observes.", "Realise seulement apres preuve."),
    ("MongoDB et Redis", "Usage concret, ping et donnees/compteurs testes.", "Optionnel et conditionnel."),
    ("Geographie avancee", "GPS fiables et CRS confirme documentalement.", "Ne pas annoncer avant obtention."),
], [1.85, 2.65, 1.95])

heading(doc, "4 Message court a joindre au document")
paragraph(doc, "Bonjour, voici le prompt et le referentiel complet du projet AccessFlow. Il donne le contexte, les donnees de reference, les resultats deja obtenus, l'architecture Big Data et les limites a respecter. Merci de l'utiliser comme contexte unique pour comprendre le projet. Toute information non accompagnee d'une preuve technique doit etre presentee comme preparee, a verifier ou a realiser, et non comme terminee.")

doc.core_properties.title = "Prompt final AccessFlow pour binome"
doc.core_properties.subject = "Transmission complete du contexte AccessFlow"
doc.core_properties.author = "Projet AccessFlow"
doc.save(OUT)
print(OUT)
