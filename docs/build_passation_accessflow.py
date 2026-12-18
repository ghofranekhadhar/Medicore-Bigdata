from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "Passation_AccessFlow_pour_rapport.docx"

BLUE = "17365D"
PALE_BLUE = "EAF2F8"
LIGHT_GRAY = "F2F2F2"
BORDER = "D9D9D9"


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_border(cell, color=BORDER):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = "w:" + edge
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "6")
        element.set(qn("w:color"), color)


def set_cell_margins(cell, top=90, start=110, bottom=90, end=110):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for name, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn("w:" + name))
        if node is None:
            node = OxmlElement("w:" + name)
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def add_text(paragraph, text, bold=False, italic=False, size=None, color=None):
    run = paragraph.add_run(text)
    run.bold = bold
    run.italic = italic
    if size:
        run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    run.font.name = "Aptos"
    return run


def add_bullet(doc, text, level=0):
    p = doc.add_paragraph(style="List Bullet" if level == 0 else "List Bullet 2")
    p.paragraph_format.space_after = Pt(3)
    add_text(p, text)
    return p


def add_number(doc, text):
    p = doc.add_paragraph(style="List Number")
    p.paragraph_format.space_after = Pt(3)
    add_text(p, text)
    return p


def add_table(doc, headers, rows, widths=None):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = False
    hdr = table.rows[0].cells
    for idx, title in enumerate(headers):
        hdr[idx].text = ""
        p = hdr[idx].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_text(p, title, bold=True, size=9, color="FFFFFF")
        set_cell_shading(hdr[idx], BLUE)
        set_cell_border(hdr[idx])
        set_cell_margins(hdr[idx])
        hdr[idx].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        if widths:
            hdr[idx].width = Inches(widths[idx])
    for r_idx, row in enumerate(rows):
        cells = table.add_row().cells
        for idx, value in enumerate(row):
            cells[idx].text = ""
            p = cells[idx].paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            add_text(p, str(value), size=9)
            if r_idx % 2 == 1:
                set_cell_shading(cells[idx], PALE_BLUE)
            set_cell_border(cells[idx])
            set_cell_margins(cells[idx])
            cells[idx].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if widths:
                cells[idx].width = Inches(widths[idx])
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return table


def add_heading(doc, text, level=1):
    p = doc.add_heading(text, level=level)
    p.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(5)
    for run in p.runs:
        run.font.name = "Aptos Display"
        run.font.color.rgb = RGBColor(0, 0, 0)
    return p


def add_para(doc, text, lead=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.08
    if lead:
        add_text(p, lead, bold=True)
    add_text(p, text)
    return p


doc = Document()
section = doc.sections[0]
section.page_width = Inches(8.5)
section.page_height = Inches(11)
section.top_margin = Inches(0.72)
section.bottom_margin = Inches(0.72)
section.left_margin = Inches(0.78)
section.right_margin = Inches(0.78)

styles = doc.styles
styles["Normal"].font.name = "Aptos"
styles["Normal"].font.size = Pt(10.5)
styles["Normal"]._element.rPr.rFonts.set(qn("w:eastAsia"), "Aptos")
for name, size in (("Title", 24), ("Heading 1", 16), ("Heading 2", 12), ("Heading 3", 11)):
    style = styles[name]
    style.font.name = "Aptos Display"
    style.font.size = Pt(size)
    style.font.color.rgb = RGBColor(0, 0, 0)

footer = section.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
add_text(footer, "AccessFlow - Note de passation pour la preparation du rapport", size=8, color="666666")

# Cover page
p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(84)
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
add_text(p, "AccessFlow", bold=True, size=30, color=BLUE)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
add_text(p, "Note de passation pour la preparation du rapport de projet", size=16)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(16)
add_text(p, "Big Data Sante - Gouvernorat de Nabeul", size=12, color="444444")

doc.add_paragraph()
add_table(doc, ["Objet", "Information"], [
    ("Destinataire", "Binome chargee de preparer le rapport professionnel"),
    ("But", "Donner l'etat complet du projet, les resultats valides, les limites et le travail restant"),
    ("Perimetre", "16 delegations de Nabeul, 863 172 habitants, 93 centres recenses"),
    ("Etat", "Analyse descriptive finalisee ; infrastructure Big Data preparee ; traitements Spark et streaming non realises"),
], widths=[1.45, 5.0])

doc.add_paragraph()
add_para(doc, "Ce document est la source de contexte a transmettre a un agent charge d'aider a rediger le rapport. Il distingue les faits verifies, les limites des donnees et les etapes encore a faire. Le rapport final ne doit pas presenter comme realise un traitement, une carte ou une analyse qui n'a pas encore ete executee.")

doc.add_page_break()

add_heading(doc, "1 Contexte et objectif du projet")
add_para(doc, "AccessFlow est un projet Big Data applique a la sante publique dans le gouvernorat de Nabeul en Tunisie. Il vise a organiser, analyser et visualiser les donnees disponibles sur la population et les centres de sante de base. L'objet d'etude est la repartition quantitative des centres recenses entre les 16 delegations, en tenant compte de la population de chacune.")
add_para(doc, "La question principale est la suivante : comment les centres de sante recenses sont-ils repartis entre les delegations de Nabeul par rapport a leur population ? L'analyse actuelle est descriptive. Elle compare des indicateurs, mais ne mesure pas l'accessibilite geographique reelle, le temps de trajet, la qualite des soins ou la capacite effective des etablissements.")

add_heading(doc, "2 Donnees de reference validees")
add_table(doc, ["Donnee", "Valeur ou statut", "Utilisation"], [
    ("Delegations", "16", "Unite principale de comparaison"),
    ("Population totale", "863 172 habitants", "Denominateur des indicateurs territoriaux"),
    ("Centres recenses", "93", "Numerateur des indicateurs territoriaux"),
    ("Fichier population", "Population_Secteur_Age_Sexe_Dynamique.xlsx", "Agregation par delegation"),
    ("Fichier centres", "centres-de-soins-de-sante-de-base.json", "Filtrage sur le gouvernorat de Nabeul"),
    ("Coordonnees des centres", "Absentes dans le fichier utilise", "Aucune carte de centres ni distance calculee"),
    ("CRS des limites", "Non confirme officiellement", "Aucune reprojection ni carte thematique finale"),
], widths=[1.45, 2.25, 2.75])

add_para(doc, "Le JSON national des centres contient 1 442 enregistrements et il est filtre sur le gouvernorat de Nabeul. Les 93 centres recenses dans le projet ne doivent pas etre assimiles a une eventuelle liste de 115 CSB sans verification de la date, du perimetre, de la definition des etablissements et des identifiants de correspondance.", lead="Regle de prudence : ")

add_heading(doc, "3 Indicateurs et regles de calcul")
add_table(doc, ["Indicateur", "Definition", "Regle importante"], [
    ("Population totale", "Somme des habitants de la delegation", "Issue de la source population"),
    ("Nombre de centres", "Nombre de centres recenses dans la delegation", "Issue du filtrage du JSON"),
    ("Population par centre", "Population totale divisee par nombre de centres", "NA si aucun centre ; jamais zero"),
    ("Centres pour 10 000 habitants", "Nombre de centres / population x 10 000", "Compare la dotation relative"),
    ("Part population Nabeul", "Population delegation / population Nabeul", "Mesure de poids demographique"),
    ("Part centres Nabeul", "Centres delegation / 93", "Mesure de poids dans l'offre recensee"),
], widths=[1.55, 3.1, 1.8])
add_para(doc, "Une delegation possedant le plus grand nombre de centres n'est pas automatiquement la mieux desservie. Les indicateurs relatifs doivent etre interpretes avec la population. De meme, une delegation avec peu de centres n'est pas automatiquement inaccessible : l'accessibilite exigerait des donnees de localisation, de distance, de transport et de capacite.")

add_heading(doc, "4 Travaux deja realises")
add_heading(doc, "4.1 Preparation et analyse Python", level=2)
add_bullet(doc, "Lecture des sources de population et des centres dans analyse_nabeul.py.")
add_bullet(doc, "Filtrage du gouvernorat de Nabeul et harmonisation des noms de delegation.")
add_bullet(doc, "Verification de doublons et controle des totaux : 16 delegations, 863 172 habitants et 93 centres.")
add_bullet(doc, "Calcul des indicateurs territoriaux, sans division par zero et sans remplacement de NA par zero.")

add_heading(doc, "4.2 Classements et analyse comparative", level=2)
add_bullet(doc, "Classement par nombre de centres, du plus eleve au plus faible.")
add_bullet(doc, "Classement par habitants par centre, en laissant NA pour les delegations sans centre.")
add_bullet(doc, "Classement par centres pour 10 000 habitants.")
add_bullet(doc, "Generation d'une analyse comparative descriptive dans results/analyse_comparative_nabeul.txt.")

add_heading(doc, "4.3 Visualisations Matplotlib", level=2)
add_bullet(doc, "Population par delegation.")
add_bullet(doc, "Centres par delegation.")
add_bullet(doc, "Population par centre.")
add_bullet(doc, "Centres pour 10 000 habitants.")
add_bullet(doc, "Relation entre population et nombre de centres.")
add_para(doc, "Les cinq fichiers PNG et leur interpretation sont disponibles dans results/visualisations/.")

add_heading(doc, "4.4 Preparation geographique", level=2)
add_bullet(doc, "Extraction des 16 limites de Nabeul depuis une ressource nationale dont le contenu est TopoJSON.")
add_bullet(doc, "Conversion et controles structurels : arcs, transformations, anneaux fermes, coordonnees finies et emprise plausible en Tunisie.")
add_bullet(doc, "Jointure des indicateurs avec les codes administratifs dans results/geographie/indicateurs_delegations.csv.")
add_bullet(doc, "Audit des coordonnees des centres : aucune paire latitude longitude fournie par le fichier utilise.")
add_bullet(doc, "Verification documentaire du CRS : le CRS est reste non confirme.")

doc.add_page_break()

add_heading(doc, "5 Architecture ELK et nouvelle architecture Big Data")
add_para(doc, "La premiere version ELK stocke et visualise les 16 indicateurs par delegation. L'architecture a ensuite ete preparee pour satisfaire une demande plus complete comprenant Spark batch et streaming, Kafka, MongoDB et Redis. Cette infrastructure est preparee mais les traitements Spark, les producers Kafka et les flux streaming ne sont pas encore developpes.")
add_table(doc, ["Composant", "Role actuel ou futur", "Etat"], [
    ("Python Pandas", "Analyse source, controles et exports", "Realise"),
    ("Matplotlib", "Graphiques statiques", "Realise"),
    ("Elasticsearch", "Index des indicateurs et agregations", "Prepare et deja utilise"),
    ("Logstash", "Ingestion du CSV controle vers Elasticsearch", "Prepare ; pipeline corrige"),
    ("Kibana", "Dashboard a six panneaux", "Prepare et dashboard cree"),
    ("Kafka", "Transport futur des evenements", "Infrastructure preparee ; aucun topic metier cree"),
    ("Spark Jupyter", "Traitements batch et streaming futurs", "Infrastructure preparee ; scripts absents"),
    ("MongoDB", "Stockage futur des evenements et documents detailles", "Infrastructure preparee"),
    ("Redis", "Cache ou etat de streaming futur", "Infrastructure preparee"),
], widths=[1.35, 3.35, 1.75])

add_heading(doc, "5.1 Etat de la stack Docker", level=2)
add_para(doc, "Le fichier elk/docker-compose.yml regroupe les services sur le reseau Docker accessflow-net. Tous les ports publies sont limites a 127.0.0.1. Les volumes nommes prevus sont accessflow-es-data, accessflow-kafka-data et accessflow-mongodb-data. Le lancement et les controles reels dependent de Docker Desktop ; ils ne doivent etre annonces comme reussis que si les commandes de verification retournent effectivement les resultats attendus.")
add_table(doc, ["Service", "Port hote", "Limite memoire configuree", "Usage"], [
    ("Elasticsearch", "9201", "1536m", "Index accessflow-indicateurs-delegation-v1"),
    ("Kibana", "5602", "1g", "Dashboard AccessFlow"),
    ("Logstash", "Aucun", "768m", "CSV des indicateurs vers Elasticsearch"),
    ("Kafka", "9092", "768m", "Broker KRaft mono-noeud futur"),
    ("Kafka UI", "8085", "384m", "Interface d'administration Kafka"),
    ("MongoDB", "27017", "512m", "Stockage documentaire futur"),
    ("Redis", "6379", "128m", "Cache ou etat temporaire futur"),
    ("Spark Jupyter", "8888", "1536m", "Batch et streaming futurs"),
], widths=[1.45, 1.0, 1.55, 2.45])

add_heading(doc, "5.2 ELK deja construit", level=2)
add_para(doc, "L'index cible est accessflow-indicateurs-delegation-v1. Il est prevu pour contenir exactement 16 documents, avec une population agregee de 863 172 et 93 centres. Le tableau de bord Kibana se nomme AccessFlow Indicateurs territoriaux de Nabeul et comporte six panneaux : population, centres, habitants par centre, centres pour 10 000 habitants, comparaison population centres et tableau recapitulatif.")
add_para(doc, "Le pipeline Logstash a ete ajuste pour eliminer la ligne d'en-tete CSV avec BOM UTF-8 et conserver population_par_centre absente lorsqu'elle est non calculable. Les valeurs non calculables ne doivent jamais etre transformees en zero.")

add_heading(doc, "6 Fichiers importants a connaitre")
add_table(doc, ["Chemin", "Contenu ou role"], [
    ("analyse_nabeul.py", "Script principal d'analyse, visualisation, controles geographiques et exports."),
    ("results/geographie/indicateurs_delegations.csv", "Table de reference des 16 delegations et indicateurs."),
    ("data/centres-de-soins-de-sante-de-base.json", "Source nationale des etablissements ; contient les champs administratifs mais pas de GPS."),
    ("data/geographie/delegations_nabeul.geojson", "Limites des 16 delegations, structurellement validees mais CRS non confirme."),
    ("elk/docker-compose.yml", "Configuration ELK, Kafka, MongoDB, Redis et Spark Jupyter."),
    ("elk/logstash/indicateurs_delegations.conf", "Pipeline de lecture du CSV reel et d'indexation."),
    ("elk/kibana/create_accessflow_dashboard.ps1", "Creation ou mise a jour de la Data View, des visualisations et du dashboard."),
    ("results/elk/rapport_deploiement_elk.md", "Resultats de deploiement et controles historiques ELK."),
    ("results/elk/rapport_correction_dashboard_kibana.md", "Diagnostic et correction des references de Data View Kibana."),
], widths=[2.65, 3.8])

add_heading(doc, "7 Limites et formulations a respecter dans le rapport")
add_bullet(doc, "Ne pas dire que le projet mesure l'accessibilite geographique reelle : les GPS des centres sont absents, le CRS n'est pas confirme et les distances routieres ne sont pas disponibles.")
add_bullet(doc, "Ne pas presenter une delegation avec plus de centres comme automatiquement mieux desservie ; comparer toujours avec la population.")
add_bullet(doc, "Ne pas ecrire que les 93 centres et une liste eventuelle de 115 CSB sont equivalents.")
add_bullet(doc, "Ne pas remplacer les valeurs NA de population par centre par zero.")
add_bullet(doc, "Ne pas presenter Kafka, Spark Streaming, MongoDB ou Redis comme fonctionnels au niveau metier tant que les scripts et tests reels ne sont pas realises.")
add_bullet(doc, "Ne pas declarer EPSG 4326 ou WGS84 pour la couche administrative sans confirmation documentaire officielle.")

add_heading(doc, "8 Travail restant")
add_heading(doc, "8.1 Verifier l'infrastructure Docker", level=2)
add_number(doc, "Demarrer Docker Desktop, puis valider la configuration Compose et l'etat de chaque conteneur.")
add_number(doc, "Verifier l'index Elasticsearch : 16 documents, population 863 172 et centres 93.")
add_number(doc, "Verifier MongoDB avec ping, Redis avec PONG, Kafka avec la liste des topics, et les reponses HTTP de Kibana, Kafka UI et Jupyter.")
add_number(doc, "Verifier via l'API Kibana que le dashboard et ses six visualisations existent toujours.")

add_heading(doc, "8.2 Construire le batch PySpark", level=2)
add_number(doc, "Creer un script dans src/batch/ lisant uniquement les donnees reelles existantes.")
add_number(doc, "Reproduire les controles de base dans Spark : 16 delegations, 863 172 habitants, 93 centres et conservation des nulls." )
add_number(doc, "Ecrire les resultats dans un nouveau dossier de sortie, sans ecraser les sources ni les exports existants.")
add_number(doc, "Ajouter des tests dans tests/ et mesurer duree, volume lu et volume ecrit.")

add_heading(doc, "8.3 Construire le streaming Kafka Spark", level=2)
add_number(doc, "Definir et creer explicitement les topics Kafka necessaires ; l'auto-creation est desactivee.")
add_number(doc, "Creer un producer distinct pour des flux autorises. Toute simulation doit etre clairement identifiee comme simulation et separee des donnees reelles.")
add_number(doc, "Creer un job Spark Structured Streaming dans src/streaming/ pour consommer Kafka, valider les schemas et ecrire vers MongoDB, Redis ou Elasticsearch selon le besoin." )
add_number(doc, "Ajouter les tests de performance et de panne demandes : arret d'un service, observation du comportement, redemarrage sans destruction des volumes, collecte de logs et mesures." )

add_heading(doc, "8.4 Completer la geographie lorsque les donnees seront obtenues", level=2)
add_number(doc, "Obtenir des coordonnees GPS reelles et verifiees pour les centres." )
add_number(doc, "Obtenir une confirmation documentaire du CRS de la ressource administrative." )
add_number(doc, "Obtenir des localites ou secteurs de population geolocalises et, si possible, un reseau routier." )
add_number(doc, "Seulement ensuite, produire une carte thematique et etudier les distances a vol d'oiseau ou routieres en indiquant clairement la methode." )

doc.add_page_break()

add_heading(doc, "9 Plan conseille pour le rapport professionnel")
add_table(doc, ["Chapitre", "Contenu a developper", "Preuves a citer"], [
    ("Introduction", "Contexte sante, problematique de repartition, objectif descriptif.", "Perimetre Nabeul, 16 delegations."),
    ("Donnees", "Sources, variables, nettoyage, limites et granularite.", "Excel population, JSON centres, CSV indicateurs."),
    ("Methodologie", "Filtrage, normalisation, agregation, indicateurs, controles.", "analyse_nabeul.py et controles de totaux."),
    ("Resultats", "Classements, graphiques, differences entre delegations.", "CSV de classement et PNG."),
    ("Geographie", "Limites obtenues, controles, absence de GPS, CRS non confirme.", "Rapports geographiques."),
    ("Architecture Big Data", "ELK existant et extension preparee Kafka Spark MongoDB Redis.", "docker-compose.yml et documentation."),
    ("Limites", "Analyse descriptive, pas de mesure d'accessibilite reelle.", "Absence de GPS et de CRS confirme."),
    ("Perspectives", "Batch Spark, streaming, donnees metier et geographie future.", "Liste des travaux restants."),
], widths=[1.15, 3.4, 1.9])

add_heading(doc, "10 Instructions a transmettre a un agent de redaction")
add_para(doc, "L'agent doit preparer un rapport professionnel fonde uniquement sur les elements verifies dans ce document et dans les fichiers du projet. Il peut ameliorer la redaction, structurer les chapitres, proposer des tableaux et citer les resultats, mais il ne doit pas inventer de coordonnees, de donnees de consultation, de capacites de centres, de distances, de resultats Spark ou de performances non testes.")
add_bullet(doc, "Employer le terme analyse descriptive pour les resultats actuels.")
add_bullet(doc, "Distinguer clairement travaux realises, infrastructure preparee et travaux a realiser.")
add_bullet(doc, "Utiliser les chiffres 16, 863 172 et 93 uniquement dans le perimetre valide du projet.")
add_bullet(doc, "Mentionner que deux delegations sans centre recense gardent une valeur non calculable pour population par centre, sans attribuer de zero artificiel.")
add_bullet(doc, "Ne pas conclure sur l'accessibilite reelle sans GPS, CRS confirme, localites geolocalisees et donnees routieres.")

add_heading(doc, "11 Conclusion de passation")
add_para(doc, "Le noyau analytique d'AccessFlow est deja constitue : les donnees disponibles ont ete preparees, les indicateurs territoriaux ont ete verifies, les classements et graphiques ont ete produits, les limites administratives ont ete preparees et un dashboard ELK a ete construit. La prochaine phase consiste a rendre l'architecture Big Data operationnelle et a developper les traitements Spark batch et streaming, sans alterer les donnees reelles ni les resultats deja valides.")

doc.core_properties.title = "Passation AccessFlow pour rapport"
doc.core_properties.subject = "Etat du projet AccessFlow et travaux restants"
doc.core_properties.author = "Projet AccessFlow"
doc.save(OUT)
print(OUT)
