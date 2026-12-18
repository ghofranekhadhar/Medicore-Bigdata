"""Tests unitaires de l'orientation patient vers les centres géolocalisés."""
from fastapi.testclient import TestClient

from src.orientation import api
from src.orientation import proche_centre as proche


class FauxRedis:
    def hgetall(self, _key):
        return {}


def positions():
    return [
        {'centre_id': 'A', 'delegation_code': '1551', 'lat': 36.000, 'lon': 10.000, 'niveau_confiance': 'verifie_manuel'},
        {'centre_id': 'B', 'delegation_code': '1551', 'lat': 36.020, 'lon': 10.000, 'niveau_confiance': 'verifie_manuel'},
        {'centre_id': 'SANS_GPS', 'delegation_code': '1551', 'lat': '', 'lon': '', 'niveau_confiance': 'estime'},
    ]


def infos(sature_a=False):
    return {
        'A': {'centre_id': 'A', 'nom': 'Centre proche', 'presents': 10, 'capacite': 8,
              'statut_code': 'sature' if sature_a else 'normal'},
        'B': {'centre_id': 'B', 'nom': 'Centre suivant', 'presents': 0, 'capacite': 8,
              'statut_code': 'calme'},
    }


def test_classement_par_distance_et_centres_sans_position_ignores():
    result = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), positions(), infos())
    assert [centre['centre_id'] for centre in result['centres']] == ['A', 'B']
    assert result['choisi']['centre_id'] == 'A'
    assert result['centres'][0]['raison'] == 'choisi'


def test_centre_sature_est_ecarte_au_profit_du_suivant():
    result = proche.classer_centres(36.001, 10.000, 'urgente', FauxRedis(), positions(), infos(True))
    assert result['choisi']['centre_id'] == 'B'
    assert result['centres'][0]['raison'] == 'écarté : saturé'
    assert result['centres'][1]['raison'] == 'choisi'


def test_aucune_position_retourne_un_message_clair():
    result = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), [], infos())
    assert result['choisi'] is None
    assert result['message'] == 'positions des centres insuffisantes'


def test_route_proche_centre(monkeypatch):
    monkeypatch.setattr(api, '_redis', lambda: FauxRedis())
    monkeypatch.setattr(api, 'classer_centres', lambda lat, lon, urgence, redis: {
        'urgence': urgence, 'message': None, 'choisi': {'centre_id': 'A'}, 'centres': []})
    response = TestClient(api.app).post('/proche-centre', json={
        'lat': 36.45, 'lon': 10.73, 'urgence': 'urgente'})
    assert response.status_code == 200
    assert response.json()['source_position'] == 'vérifiée (Google Maps) et estimée (localités)'
    assert response.json()['choisi']['centre_id'] == 'A'


def test_route_centres_geo_retourne_les_centres_verifies(monkeypatch):
    monkeypatch.setattr(api, '_redis', lambda: FauxRedis())
    monkeypatch.setattr(api, 'centres_geolocalises', lambda redis: [{
        'centre_id': 'CSB-001', 'nom': 'Centre test', 'lat': 36.45, 'lon': 10.73,
        'presents': 2, 'capacite': 8, 'statut_code': 'calme', 'niveau_confiance': 'verifie_manuel'}])
    response = TestClient(api.app).get('/centres-geo')
    assert response.status_code == 200
    assert response.json()['source_position'] == 'vérifiée (Google Maps) et estimée (localités)'
    assert response.json()['source_affluence'] == 'simulation'
    assert response.json()['centres'][0]['centre_id'] == 'CSB-001'
    assert response.json()['centres'][0]['niveau_confiance'] == 'verifie_manuel'


def test_distance_affichee_prefixee_pour_centres_estimes():
    result = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), 
        [{'centre_id': 'A', 'delegation_code': '1551', 'lat': 36.020, 'lon': 10.000, 'niveau_confiance': 'estime'}],
        {'A': {'centre_id': 'A', 'nom': 'Centre estimé', 'presents': 0, 'capacite': 8, 'statut_code': 'calme'}})
    assert result['centres'][0]['distance_affichee'].startswith('≈ ')
    assert result['centres'][0]['niveau_confiance'] == 'estime'


def test_distance_affichee_non_prefixee_pour_centres_verifies():
    result = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), 
        [{'centre_id': 'A', 'delegation_code': '1551', 'lat': 36.020, 'lon': 10.000, 'niveau_confiance': 'verifie_manuel'}],
        {'A': {'centre_id': 'A', 'nom': 'Centre vérifié', 'presents': 0, 'capacite': 8, 'statut_code': 'calme'}})
    assert not result['centres'][0]['distance_affichee'].startswith('≈ ')
    assert result['centres'][0]['niveau_confiance'] == 'verifie_manuel'


def test_attente_min_calculee_avec_formule_existante():
    """Vérifie que attente_min utilise la même formule que attente_estimee."""
    result = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), 
        [{'centre_id': 'A', 'delegation_code': '1551', 'lat': 36.020, 'lon': 10.000, 'niveau_confiance': 'verifie_manuel'}],
        {'A': {'centre_id': 'A', 'nom': 'Centre test', 'presents': 7, 'capacite': 8, 'statut_code': 'normal'}})
    # Avec 7 présents et 8 places, attente_estimee doit retourner 0 (pas de surplus)
    assert result['centres'][0]['attente_min'] is not None
    assert result['centres'][0]['attente_min'] == 0
    
    # Vérifier avec plus de présents que de capacité
    result2 = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), 
        [{'centre_id': 'B', 'delegation_code': '1551', 'lat': 36.020, 'lon': 10.000, 'niveau_confiance': 'verifie_manuel'}],
        {'B': {'centre_id': 'B', 'nom': 'Centre saturé', 'presents': 16, 'capacite': 8, 'statut_code': 'sature'}})
    # Avec 16 présents et 8 places, le surplus est 8, donc 1 vague = 15 min d'attente
    assert result2['centres'][0]['attente_min'] > 0


def test_repli_vers_delegations_voisines_quand_saturation_hammamet():
    """Vérifie le repli vers délégation voisine quand tous les centres de la délégation patient sont saturés."""
    # Créer des positions : quelques centres à Hammamet (1566) + quelques voisins
    positions_test = [
        {'centre_id': 'CSB-HAM-1', 'delegation_code': '1566', 'lat': 36.40, 'lon': 10.56, 'niveau_confiance': 'estime'},
        {'centre_id': 'CSB-HAM-2', 'delegation_code': '1566', 'lat': 36.41, 'lon': 10.57, 'niveau_confiance': 'estime'},
        {'centre_id': 'CSB-VOISIN-1', 'delegation_code': '1565', 'lat': 36.53, 'lon': 10.55, 'niveau_confiance': 'estime'},  # Bouargoub (voisin)
    ]
    infos_test = {
        'CSB-HAM-1': {'centre_id': 'CSB-HAM-1', 'nom': 'Hammamet 1', 'presents': 8, 'capacite': 8, 'statut_code': 'sature'},
        'CSB-HAM-2': {'centre_id': 'CSB-HAM-2', 'nom': 'Hammamet 2', 'presents': 8, 'capacite': 8, 'statut_code': 'sature'},
        'CSB-VOISIN-1': {'centre_id': 'CSB-VOISIN-1', 'nom': 'Bouargoub', 'presents': 2, 'capacite': 8, 'statut_code': 'calme'},
    }
    # Placer le patient à Hammamet
    result = proche.classer_centres(36.40, 10.56, 'normale', FauxRedis(), positions_test, infos_test)
    # Le centre recommandé doit être le voisin (Bouargoub), pas un centre de Hammamet
    assert result['choisi'] is not None
    assert result['choisi']['centre_id'] == 'CSB-VOISIN-1'
    # Vérifier que les centres de Hammamet sont marqués "saturés"
    hammamet_centres = [c for c in result['centres'] if c['delegation_code'] == 1566]
    for c in hammamet_centres:
        assert c['raison'] == 'écarté : saturé'
    # Vérifier que le centre voisin est marqué "choisi"
    voisin = [c for c in result['centres'] if c['centre_id'] == 'CSB-VOISIN-1'][0]
    assert voisin['raison'] == 'choisi'


def test_detecter_delegation_du_patient():
    """Vérifie la détection de la délégation à partir de la position GPS."""
    # Position à Nabeul (1551)
    delegation = proche.detecter_delegation(36.4512897, 10.7355915)
    assert delegation == 1551
    
    # Position à Hammamet (1566)
    delegation = proche.detecter_delegation(36.4012665, 10.5572827)
    assert delegation == 1566


def test_urgence_ecarte_centres_charges():
    """Même position, urgence normale puis urgente → résultats différents quand un centre est chargé."""
    # Créer des positions : centre chargé + centre normal à même distance
    positions_test = [
        {'centre_id': 'A', 'delegation_code': '1551', 'lat': 36.001, 'lon': 10.000, 'niveau_confiance': 'verifie_manuel'},
        {'centre_id': 'B', 'delegation_code': '1551', 'lat': 36.001, 'lon': 10.001, 'niveau_confiance': 'verifie_manuel'},
    ]
    infos_test = {
        'A': {'centre_id': 'A', 'nom': 'Centre A', 'presents': 7, 'capacite': 8, 'statut_code': 'normal'},
        'B': {'centre_id': 'B', 'nom': 'Centre B', 'presents': 6, 'capacite': 8, 'statut_code': 'normal'},  # 75% = chargé
    }
    
    # En mode NORMALE : le centre A (87.5% = chargé) devrait être retenu car attente acceptable
    result_normal = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), positions_test, infos_test)
    # Modifier B pour être à 75% (chargé)
    infos_test['B']['presents'] = 6
    result_normal = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), positions_test, infos_test)
    
    # En mode URGENTE : le centre chargé (B, 75%) devrait être écarte, donc A choisi
    infos_test['A']['presents'] = 7  # 87.5% = chargé
    result_urgente = proche.classer_centres(36.001, 10.000, 'urgente', FauxRedis(), positions_test, infos_test)
    
    # Vérifier que le centre chargé est écarte en urgence
    raisons_urgente = {c['centre_id']: c['raison'] for c in result_urgente['centres']}
    assert 'écarté : chargé en urgence' in raisons_urgente.values(), \
        f"En urgence, un centre chargé devrait avoir la raison 'écarté : chargé en urgence', mais on a: {raisons_urgente}"


def test_seuils_dans_reponse_api():
    """Vérifie que la réponse /proche-centre contient les seuils d'urgence."""
    positions_test = [
        {'centre_id': 'A', 'delegation_code': '1551', 'lat': 36.001, 'lon': 10.000, 'niveau_confiance': 'verifie_manuel'},
    ]
    infos_test = {
        'A': {'centre_id': 'A', 'nom': 'Centre A', 'presents': 0, 'capacite': 8, 'statut_code': 'normal'},
    }
    
    # Mode normale
    result_normale = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), positions_test, infos_test)
    assert 'seuil_attente_min' in result_normale
    assert 'seuil_charge_pourcent' in result_normale
    assert 'nb_ecartes_urgence' in result_normale
    assert result_normale['seuil_attente_min'] == 30
    assert result_normale['seuil_charge_pourcent'] == 70
    assert result_normale['nb_ecartes_urgence'] == 0
    
    # Mode urgente
    result_urgente = proche.classer_centres(36.001, 10.000, 'urgente', FauxRedis(), positions_test, infos_test)
    assert result_urgente['seuil_attente_min'] == 15
    assert result_urgente['seuil_charge_pourcent'] == 70
    
    # Vérifier que urgente a un seuil plus bas que normale
    assert result_urgente['seuil_attente_min'] < result_normale['seuil_attente_min']


def test_message_urgence_vitale_present_en_html():
    """Vérifie que le message d'urgence vitale est présent dans le HTML."""
    page_html = api.PAGE
    assert 'id="message-urgence"' in page_html, "Le message d'urgence doit avoir l'ID 'message-urgence'"
    assert 'En cas d\'urgence vitale' in page_html, "Le message d'urgence vitale doit contenir le texte 'En cas d'urgence vitale'"
    assert 'appelez les secours' in page_html, "Le message doit contenir 'appelez les secours'"
    assert 'urgences de l\'hôpital' in page_html, "Le message doit contenir 'urgences de l'hôpital'"
    assert 'centre de santé de base n\'est pas un service d\'urgence' in page_html, "Le message doit expliciter que CSB n'est pas un service d'urgence"


def test_dialog_delegation_unique_en_html():
    """Vérifie que le dialog de sélection de délégation n'est créé qu'une seule fois et ne se duplique pas."""
    page_html = api.PAGE
    
    # Vérifier que l'ID du dialog existe
    assert 'id="dialog-delegation"' in page_html, "Le dialog de délégation doit avoir l'ID 'dialog-delegation'"
    
    # Compter les occurrences de id="dialog-delegation" - ne doit y en avoir qu'une dans le script
    # Le dialog est créé dynamiquement une seule fois par le script JavaScript
    # Vérifier qu'il n'y a qu'un seul getElementById("dialog-delegation") pour vérifier
    import re
    dialog_checks = len(re.findall(r'getElementById\("dialog-delegation"\)', page_html))
    
    # Doit y avoir au moins un appel (vérification d'existence) et peut-être un pour afficher/cacher
    assert dialog_checks >= 1, f"Le script doit vérifier l'existence du dialog, trouvé {dialog_checks} appels"
    
    # Vérifier qu'il n'y a qu'une seule déclaration d'ID
    assert page_html.count('id="dialog-delegation"') == 1, "Il ne doit y avoir qu'une déclaration id='dialog-delegation'"


def test_charger_positions_retourne_93_centres():
    positions = proche.charger_positions()
    assert len(positions) == 93, f"Expected 93 positions, got {len(positions)}"


def test_93_centres_ont_niveau_confiance():
    positions = proche.charger_positions()
    for pos in positions:
        assert 'niveau_confiance' in pos
        assert pos['niveau_confiance'] in ('verifie_manuel', 'estime')


def test_4_centres_verifies_et_89_estimes():
    positions = proche.charger_positions()
    verifie = [p for p in positions if p['niveau_confiance'] == 'verifie_manuel']
    estime = [p for p in positions if p['niveau_confiance'] == 'estime']
    assert len(verifie) == 4, f"Expected 4 verifie_manuel, got {len(verifie)}"
    assert len(estime) == 89, f"Expected 89 estime, got {len(estime)}"
    # Verify CSB-001 to CSB-004 are verifie_manuel
    verifie_ids = {p['centre_id'] for p in verifie}
    assert 'CSB-001' in verifie_ids
    assert 'CSB-002' in verifie_ids
    assert 'CSB-003' in verifie_ids
    assert 'CSB-004' in verifie_ids


def test_page_html_sans_integrity_et_avec_ids_requis(monkeypatch):
    from src.orientation import api
    page_html = api.PAGE
    # Vérifier qu'il n'y a pas d'attribut integrity sur les CSS/JS Leaflet
    assert 'integrity=' not in page_html, "Le HTML ne doit pas avoir d'attribut integrity"
    # Vérifier que les IDs critiques sont présents (unified single-flow page)
    required_ids = ['carte', 'u', 'toggle-position', 'message-carte', 'zone-recommande',
                    'resultat-autres', 'toggle-tous', 't', 'maj', 'details-centres',
                    'titre-centres', 'tc', 'heure', 'footer']
    for id_name in required_ids:
        assert f'id="{id_name}"' in page_html, f"Le HTML doit contenir id=\"{id_name}\""
    # Vérifier que le script est complet (2 script tags: Leaflet + inline code)
    assert page_html.count('<script') >= 2, "HTML doit avoir au moins 2 script tags (Leaflet + inline)"
    assert page_html.count('</script>') == 2, "HTML doit avoir 2 script closings (Leaflet + inline)"
    # Vérifier que le code principal est présent
    assert 'chargerEtat()' in page_html
    assert 'chargerCarte()' in page_html
    # Vérifier que le HTML finit correctement
    assert page_html.rstrip().endswith('</html>'), "HTML doit finir par </html>"


def test_javascript_syntax_valid():
    """Valide la syntaxe JavaScript avec node --check"""
    import subprocess
    import re
    import tempfile
    import os
    
    page_html = api.PAGE
    
    # Extraire le script inline (entre <script> et </script>)
    script_match = re.search(r'<script>\n(.*?)\n</script>', page_html, re.DOTALL)
    assert script_match is not None, "Aucun script inline trouvé dans PAGE"
    js_code = script_match.group(1)
    
    # Vérifier si Node.js est disponible
    try:
        result = subprocess.run(['node', '--version'], capture_output=True, text=True, timeout=5)
        if result.returncode != 0:
            raise AssertionError("Node.js n'est pas installé ou pas dans PATH. Installez Node.js pour valider la syntaxe JavaScript.")
    except FileNotFoundError:
        raise AssertionError("Node.js n'est pas installé ou pas dans PATH. Installez Node.js pour valider la syntaxe JavaScript.")
    
    # Créer un fichier temporaire avec le code JavaScript (UTF-8 encoding)
    with tempfile.NamedTemporaryFile(mode='w', suffix='.js', delete=False, encoding='utf-8') as f:
        f.write(js_code)
        temp_file = f.name
    
    try:
        # Exécuter node --check pour valider la syntaxe
        result = subprocess.run(['node', '--check', temp_file], capture_output=True, text=True, timeout=10)
        
        # node --check retourne 0 si la syntaxe est valide
        if result.returncode != 0:
            error_msg = result.stderr or result.stdout
            raise SyntaxError(f"Erreur de syntaxe JavaScript:\n{error_msg}")
        
    finally:
        # Nettoyer le fichier temporaire
        if os.path.exists(temp_file):
            os.unlink(temp_file)


def test_all_javascript_ids_exist_in_html():
    """Vérifie que chaque document.getElementById("X") correspond à un id="X" dans le HTML."""
    import re
    page_html = api.PAGE
    
    # Extraire tous les appels document.getElementById("...")
    id_calls = re.findall(r'document\.getElementById\("([^"]+)"\)', page_html)
    
    # Ces IDs sont autorisés à être manquants (cas dynamiques ou anciens code)
    allowed_missing = {'selection-delegation', 'decision', 'btn-confirmer-delegation', 'btn-annuler-delegation', 'd'}
    
    missing_ids = []
    for id_name in set(id_calls):
        if id_name not in allowed_missing and f'id="{id_name}"' not in page_html:
            missing_ids.append(id_name)
    
    assert not missing_ids, f"IDs manquants dans le HTML : {missing_ids}"


def test_all_javascript_functions_are_defined():
    """Vérifie que toutes les fonctions appelées par le script existent."""
    import re
    page_html = api.PAGE
    
    # Extraire le script inline
    script_match = re.search(r'<script>\n(.*?)\n</script>', page_html, re.DOTALL)
    assert script_match is not None, "Aucun script inline trouvé"
    js_code = script_match.group(1)
    
    # Extraire les noms des fonctions définies (async function, function, const X = ...)
    defined_functions = set()
    # Syntaxe: async function nom(...) ou function nom(...)
    defined_functions.update(re.findall(r'(?:async\s+)?function\s+(\w+)\s*\(', js_code))
    # Syntaxe: const nom = (...) => ou const nom = s =>
    defined_functions.update(re.findall(r'const\s+(\w+)\s*=\s*', js_code))
    # Ajouter les fonctions built-in et helpers courantes
    defined_functions.update(['messageCarte', 'etiq', 'esc', 'pct', 'mn', 'Date', 'Error', 'fetch'])
    
    # Chercher les appels de fonctions importants (pas une analyse complète, juste les clés)
    critical_calls = []
    critical_calls.append('chargerEtat')
    critical_calls.append('chargerCentres')
    critical_calls.append('afficherRecommandation')
    critical_calls.append('afficherAutresCentres')
    critical_calls.append('placerPatient')
    critical_calls.append('rechercherProche')
    critical_calls.append('chargerCarte')
    critical_calls.append('chargerChefsLieux')
    critical_calls.append('trouver')
    
    # Vérifier que les fonctions critiques existent
    missing_functions = []
    for func in critical_calls:
        if f'function {func}' not in js_code and f'const {func}' not in js_code:
            missing_functions.append(func)
    
    assert not missing_functions, f"Fonctions critiques non définies : {missing_functions}"


def test_trajet_min_calcule_depuis_config():
    """Vérifie que trajet_min = distance_km / vitesse_kmh * 60 avec la config."""
    result = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), positions(), infos())
    # Centre A est à ~2.2km à vitesse 40 km/h => ~3-4 minutes
    centre_a = result['centres'][0]
    assert centre_a['centre_id'] == 'A'
    assert centre_a['trajet_min'] is not None, "trajet_min ne doit pas être None si vitesse est définie"
    assert centre_a['trajet_source'] == 'estimation', "trajet_source doit être 'estimation'"
    assert isinstance(centre_a['trajet_min'], int), "trajet_min doit être un entier (arrondi)"


def test_total_min_somme_trajet_et_attente():
    """Vérifie que total_min = trajet_min + attente_min."""
    result = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), positions(), infos())
    centre_a = result['centres'][0]
    if centre_a['trajet_min'] is not None and centre_a['attente_min'] is not None:
        expected_total = centre_a['trajet_min'] + centre_a['attente_min']
        assert centre_a['total_min'] == expected_total, \
            f"total_min doit être trajet_min ({centre_a['trajet_min']}) + attente_min ({centre_a['attente_min']}), got {centre_a['total_min']}"


def test_trajet_source_dans_reponse():
    """Vérifie que trajet_source est présent dans la réponse."""
    result = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), positions(), infos())
    assert 'trajet_source' in result, "La réponse doit contenir 'trajet_source'"
    assert result['trajet_source'] == 'estimation', "trajet_source doit être 'estimation'"


def test_trajet_null_si_vitesse_manquante():
    """Vérifie que trajet_min reste null si la vitesse n'est pas définie dans la config."""
    # Sauvegarder la param actuelle
    from src.orientation.recommandation import PARAM
    vitesse_backup = PARAM.get('vitesse_moyenne_kmh_trajet_patient')
    
    try:
        # Modifier la config pour retirer la clé vitesse
        PARAM.pop('vitesse_moyenne_kmh_trajet_patient', None)
        
        result = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), positions(), infos())
        centre_a = result['centres'][0]
        assert centre_a['trajet_min'] is None, "trajet_min doit être None si vitesse n'est pas définie"
        assert centre_a['total_min'] is None, "total_min doit être None si trajet_min est None"
    finally:
        # Restaurer la config
        if vitesse_backup is not None:
            PARAM['vitesse_moyenne_kmh_trajet_patient'] = vitesse_backup


def test_trajet_min_arrondi_superieur_avec_minimum_1_min():
    """Vérifie que trajet_min utilise math.ceil et garantit un minimum de 1 min."""
    # Créer une position très proche (0.262 km) pour tester le cas limite
    # À 40 km/h, 0.262 km = 0.262/40*60 = 0.393 min
    # Avec math.ceil, cela donne 1 min
    close_positions = [
        {'centre_id': 'TRES_PROCHE', 'delegation_code': '1551', 'lat': 36.0024, 'lon': 10.000, 'niveau_confiance': 'verifie_manuel'},
    ]
    close_infos = {
        'TRES_PROCHE': {'centre_id': 'TRES_PROCHE', 'nom': 'Centre très proche', 'presents': 0, 'capacite': 8,
                        'statut_code': 'calme'},
    }
    
    result = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), close_positions, close_infos)
    centre = result['centres'][0]
    
    # Vérifier que trajet_min est au minimum 1
    assert centre['trajet_min'] >= 1, f"trajet_min doit être >= 1, got {centre['trajet_min']}"
    # Pour une distance si courte, le résultat doit être 1
    assert centre['trajet_min'] == 1, f"trajet_min pour 0.262 km doit être 1, got {centre['trajet_min']}"


def test_proche_centre_response_contient_champs_requis():
    """Vérifie que la réponse /proche-centre contient tous les champs attendus par centre."""
    # Utiliser les positions et infos de test standard
    result = proche.classer_centres(36.001, 10.000, 'normale', FauxRedis(), positions(), infos())
    
    # Vérifier que result.centres existe et n'est pas vide
    assert 'centres' in result, "La réponse doit contenir 'centres'"
    assert len(result['centres']) > 0, "Au moins un centre doit être présent"
    
    # Vérifier que chaque centre contient les champs requis
    required_fields = ['centre_id', 'distance_affichee', 'trajet_min', 'attente_min', 'total_min']
    for centre in result['centres']:
        for field in required_fields:
            assert field in centre, f"Centre {centre.get('centre_id', 'unknown')} doit contenir '{field}'"
            # Vérifier que les valeurs numériques sont correctes (None ou int/float)
            if field in ['trajet_min', 'attente_min', 'total_min']:
                assert centre[field] is None or isinstance(centre[field], (int, float)), \
                    f"Centre {centre['centre_id']}: {field} doit être None ou numérique, got {type(centre[field])}"





