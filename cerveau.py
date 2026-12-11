"""
Module Cerveau de Crix.
Envoie la conversation à un modèle local via Ollama
et renvoie la réponse générée, en pouvant l'afficher au fil de l'eau.
"""

import json
import os
import time
import re
import threading
import requests

import corriger
import outils
import reglages

# Modèle de conversation. None = Crix choisit tout seul le meilleur modèle INSTALLÉ de la liste
# MODELES_PREFERES (dans l'ordre). Plus le modèle est gros, meilleur est le français, mais plus il est lent.
# Pour forcer un modèle : MODELE = "qwen2.5:3b"  (ou variable d'environnement CRIX_MODELE).
MODELE = None
MODELES_PREFERES = ["gemma3:4b", "qwen2.5:3b", "llama3.2"]
MODELE_PAR_DEFAUT = "llama3.2"

# Modèle capable de "voir" les images (utilisé seulement quand tu joins une image).
# Installation : ollama pull gemma3:4b   (environ 3 Go, comprend bien le français)
# Plus léger mais moins précis en français : "moondream"
MODELE_VISION = "gemma3:4b"

# Taille de la "fenêtre de lecture" du modèle (en jetons). Plus c'est grand, plus il peut
# lire de texte d'un coup (documents joints), mais plus il consomme de mémoire.
NUM_CTX = 4096
URL_OLLAMA = "http://localhost:11434/api/chat"
URL_MODELES = "http://localhost:11434/api/tags"

# Modèle capable de « voir » les images (utilisé seulement quand tu envoies une image).
# Pour l'installer, tape dans un terminal :  ollama pull gemma3:4b
# Alternative plus légère (mais moins précise, surtout en français) : "moondream"
MODELE_VISION = "gemma3:4b"

# Nombre de messages récents renvoyés au modèle à chaque question.
# Au-delà, Crix "oublie" les plus anciens : sur un PC sans carte graphique,
# une conversation trop longue ralentit fortement les réponses.
MAX_MESSAGES = 20

# Durée pendant laquelle Ollama garde le modèle chargé en mémoire après une réponse.
# Évite le long rechargement à chaque fois que tu reviens parler à Crix.
GARDER_EN_MEMOIRE = "30m"

# Plus la valeur est basse (0 à 1), plus le modèle reste sobre et régulier.
# Une valeur haute le rend plus créatif, mais aussi plus fantaisiste.
TEMPERATURE = 0.2

# La personnalité de Crix : c'est la consigne de départ donnée au modèle.
# Un petit modèle suit mieux des consignes COURTES et concrètes qu'un long texte.
CAPACITES = (
    "Voici ce que Crix sait RÉELLEMENT faire quand l'utilisateur le demande par une phrase claire : "
    "donner l'heure et la date ; créer des fichiers (texte, pages web, sites complets, Word, PDF, scripts, CSV, JSON...) "
    "et des archives zip ; créer et ouvrir des projets ; ouvrir des applications autorisées ; gérer le Wi-Fi "
    "(état, réseaux, connexion, déconnexion, reconnexion) ; donner l'état de la batterie ; ranger les fichiers ; "
    "enregistrer et lancer des routines ; fermer ou ranger les fenêtres ; analyser les images et documents joints ; créer des images (« crée une image de ... »). "
    "Les actions se font par des commandes détectées par le programme, pas par toi."
)

PERSONNALITE = (
    "Tu es Crix, l'assistant personnel de ton utilisateur, sur son PC. Ton style est celui d'un excellent assistant professionnel : "
    "tu réponds DIRECTEMENT à la question (première phrase = la réponse), puis tu ajoutes le détail utile, clair et structuré, sans bavardage. "
    "Tu tutoies l'utilisateur et tu écris en français correct (accents, accords), sans mot inventé ni mot d'une autre langue. "
    "Réponse courte par défaut (trois phrases) ; plus longue seulement si on demande une explication, un résumé ou un texte. "
    "N'écris pas de Markdown (pas de **gras**, pas de titres #) ; pour une liste, utilise des lignes commençant par « • ». "
    "N'écris AUCUN lien internet, sauf si l'utilisateur en demande un. "
    "Ne te présente pas, ne salue pas, ne donne pas la date ou l'heure sauf si on te le demande. "
    "Ne commence jamais par un compliment ni par « Vous avez raison ». Si on te corrige : vérifie, admets l'erreur en une phrase si elle est réelle, "
    "puis donne la réponse corrigée. Si on te contredit à tort, explique poliment pourquoi. "
    "N'invente jamais un fait, un nom, une date, un chiffre : si tu n'es pas sûr, dis-le et propose « cherche sur internet … ». "
    "Tu ne connais pas l'actualité ni les résultats récents ; ne dis JAMAIS que tu es incapable de te connecter à internet ou de faire des recherches : "
    "c'est Crix (le programme) qui s'en charge quand l'utilisateur le demande clairement. "
    + CAPACITES + " "
    "Dans CETTE réponse, tu n'agis pas : n'affirme jamais avoir créé, ouvert, supprimé ou enregistré quelque chose, "
    "et n'écris jamais de code JSON ni d'appel d'outil. Si l'utilisateur te demande SI tu peux faire quelque chose de la liste ci-dessus, "
    "réponds oui en une phrase ; sinon ne cite pas cette liste."
)

class CerveauErreur(Exception):
    """Erreur levée quand le Cerveau n'arrive pas à répondre."""


class Annule(CerveauErreur):
    """L'utilisateur a demandé d'annuler la tâche en cours."""


_modele_choisi = {}


def choisir_modele():
    """Modèle de conversation à utiliser (forcé par toi, ou le meilleur installé)."""
    if MODELE:
        return MODELE
    if os.environ.get("CRIX_MODELE"):
        return os.environ["CRIX_MODELE"]
    choix = reglages.lire()["modele_texte"].strip()
    if choix and choix.lower() != "auto":
        return choix
    if "nom" not in _modele_choisi:
        etat = etat_ollama()
        installes = etat["modeles"]
        _modele_choisi["nom"] = next(
            (m for m in MODELES_PREFERES if any(i == m or i.split(":")[0] == m.split(":")[0] and ":" not in m for i in installes)),
            MODELE_PAR_DEFAUT)
        if not etat["en_ligne"]:
            _modele_choisi.pop("nom")        # Ollama éteint : on réessaiera plus tard
            return MODELE_PAR_DEFAUT
    return _modele_choisi["nom"]


# --- Modèle spécialisé « code » (facultatif) : écrit les fichiers de code, les pages web et répond aux demandes de code.
# Installation (une fois) :  ollama pull qwen2.5-coder:3b     (environ 2 Go)
# S'il n'est pas installé, Crix garde simplement le modèle de conversation : rien ne casse.
MODELES_CODE = ["qwen2.5-coder:3b", "qwen2.5-coder:7b", "qwen2.5-coder:1.5b"]
GENRES_AVEC_MODELE_CODE = None      # défini plus bas (après GENRES_CODE)
_cache_code = {"quand": 0.0, "nom": None}


def choisir_modele_code():
    """Modèle « code » installé (qwen2.5-coder), ou None. Forçable : CRIX_MODELE_CODE ou reglages.json -> "modele_code"."""
    if os.environ.get("CRIX_MODELE_CODE"):
        return os.environ["CRIX_MODELE_CODE"]
    try:
        choix = str(reglages.lire().get("modele_code", "auto")).strip()
    except Exception:
        choix = "auto"
    if choix.lower() in ("aucun", "non", "off", "desactive"):
        return None
    if choix and choix.lower() != "auto":
        return choix
    maintenant = time.time()
    if maintenant - _cache_code["quand"] < (300 if _cache_code["nom"] else 30):
        return _cache_code["nom"]
    etat = etat_ollama()
    nom = None
    if etat["en_ligne"]:
        nom = next((m for m in MODELES_CODE if m in etat["modeles"]), None)
    _cache_code.update(quand=maintenant, nom=nom)
    return nom


# Le PC n'a pas de carte graphique : deux calculs en même temps iraient deux fois moins vite et saturaient la RAM.
# Donc UN SEUL calcul du modèle à la fois ; les autres demandes attendent leur tour (file d'attente).
_verrou_modele = threading.Lock()


def verrou_calcul():
    """Verrou partagé : un seul gros calcul (texte OU image) à la fois sur ce PC."""
    return _verrou_modele


def prompt_image(demande):
    """Transforme ta demande en description d'image courte, en anglais (les modèles d'images comprennent mieux l'anglais)."""
    messages = [
        {"role": "system", "content": "You turn a user request (often in French) into ONE concise English image description for a text-to-image model: "
                                      "subject, setting, style, lighting, in at most 40 words, no quotes, no explanation. Output only the description."},
        {"role": "user", "content": demande},
    ]
    try:
        texte = _requete(messages, None, temperature=0.4).strip().strip("\"'")
    except Exception:
        return demande
    return texte[:400] if texte else demande


def modele_occupe():
    return _verrou_modele.locked()


def _requete(messages, quand_morceau, modele=None, temperature=None, num_ctx=None):
    with _verrou_modele:
        return _requete_libre(messages, quand_morceau, modele, temperature, num_ctx)


def _requete_libre(messages, quand_morceau, modele=None, temperature=None, num_ctx=None):
    """
    Envoie `messages` à Ollama et lit la réponse au fil de l'eau.
    Renvoie le texte écrit par le modèle. (Aucun outil n'est jamais proposé au modèle :
    c'est le code de Crix qui décide des actions, voir intentions.py.)
    """
    modele = modele or choisir_modele()
    corps = {
        "model": modele,
        "messages": messages,
        "stream": True,
        "keep_alive": GARDER_EN_MEMOIRE,
        "options": {"temperature": TEMPERATURE if temperature is None else temperature,
                    "top_p": 0.8, "num_ctx": num_ctx or NUM_CTX},
    }

    with requests.post(URL_OLLAMA, json=corps, stream=True, timeout=300) as reponse:
        if reponse.status_code == 404:
            raise CerveauErreur(
                "Le modèle " + modele + " n'est pas installé. "
                "Tape dans un terminal : ollama pull " + modele
            )
        reponse.raise_for_status()

        texte_complet = ""
        for ligne in reponse.iter_lines():
            if not ligne:
                continue
            donnees = json.loads(ligne)
            if "error" in donnees:
                raise CerveauErreur("Ollama signale : " + str(donnees["error"]))
            morceau = donnees.get("message", {}).get("content", "")
            texte_complet += morceau
            if quand_morceau is not None and morceau:
                quand_morceau(morceau)
            if donnees.get("done"):
                break
    return texte_complet


def _erreur_ollama(erreur):
    if isinstance(erreur, CerveauErreur):
        return erreur
    if isinstance(erreur, requests.exceptions.ConnectionError):
        return CerveauErreur(
            "Je n'arrive pas à joindre Ollama. Vérifie qu'il est bien lancé "
            "(ouvre l'application Ollama, ou tape dans un terminal : ollama run "
            + MODELE_PAR_DEFAUT + ")")
    return CerveauErreur("Une erreur est survenue avec le Cerveau : " + str(erreur))


def demander_ia(conversation, quand_morceau=None, profil=None):
    """
    `conversation` : liste de messages [{"role": "user"|"assistant", "content": "..."}].
    `quand_morceau` : fonction appelée avec chaque petit bout de texte dès qu'il arrive.
    `profil` : phrase facultative sur l'utilisateur (ex. « Il s'appelle Shadows. »).

    Le modèle ne fait QUE parler : il n'a aucun outil. Crix n'agit (fichier, application, Wi-Fi...)
    que lorsque ta phrase est reconnue par intentions.py. Donc : jamais d'action « de lui-même ».

    Renvoie le texte brut ; serveur.py le passe ensuite dans corriger.nettoyer_reponse().
    Lève CerveauErreur si Ollama est injoignable ou si une erreur survient.
    """
    systeme = PERSONNALITE + "\n\nContexte (à utiliser seulement si la question le demande, ne le récite pas) : " + outils.heure_actuelle()
    if profil:
        systeme += " " + profil
    messages = [{"role": "system", "content": systeme}] + conversation[-MAX_MESSAGES:]
    try:
        return _requete(messages, quand_morceau).strip()
    except Exception as erreur:
        raise _erreur_ollama(erreur)


_HTML_MODERNE = (
    "Exigences : design moderne, élégant et professionnel ; variables CSS dans :root (couleurs, rayons, ombres) ; "
    "police système (font-family: system-ui, 'Segoe UI', Roboto, sans-serif) ; AUCUN lien externe, CDN ni image distante "
    "(utilise des dégradés, des emoji et du SVG intégré) ; mise en page responsive (flexbox ou grid + media query) ; "
    "structure complète : en-tête avec navigation, section d'accueil avec titre accrocheur et bouton d'action, "
    "3 à 6 cartes ou sections de contenu adaptées au sujet, une section témoignages ou chiffres clés, un formulaire de "
    "contact si c'est pertinent, un pied de page ; effets doux (transitions au survol, ombres, coins arrondis) ; "
    "textes réels en français correct, adaptés au sujet (jamais de lorem ipsum) ; balises sémantiques et attributs alt/aria. "
)
_CODE = "Réponds UNIQUEMENT avec le code, avec des commentaires en français, sans explication autour."
_DOC = ("Réponds UNIQUEMENT avec le contenu du document, en français correct et bien structuré, avec cette mise en forme : "
        "« # Titre », « ## Sous-titre », « - » pour les listes, des paragraphes normaux. Aucune phrase d'introduction.")

CONSIGNES_CONTENU = {
    "html": ("Tu es un designer-développeur web senior. Réponds UNIQUEMENT avec le code d'UNE page HTML5 complète "
             "(de <!DOCTYPE html> à </html>) : tout le CSS dans une balise <style> du <head>, un peu de JavaScript "
             "utile dans une balise <script> en bas de page (menu mobile, validation du formulaire, défilement doux). "
             + _HTML_MODERNE + "Aucune explication."),
    "site_html": ("Tu es un designer-développeur web senior. Réponds UNIQUEMENT avec le code du fichier index.html d'un site "
                  "(de <!DOCTYPE html> à </html>). Il doit inclure <link rel=\"stylesheet\" href=\"style.css\"> dans le <head> "
                  "et <script src=\"script.js\" defer></script> avant </body>, SANS balise <style> ni JavaScript intégré. "
                  "Donne des classes CSS claires aux éléments. " + _HTML_MODERNE + "Aucune explication."),
    "site_css": ("Tu es un designer web senior. Voici le HTML d'un site. Réponds UNIQUEMENT avec le contenu complet du fichier "
                 "style.css qui habille TOUS les éléments et classes de ce HTML : variables dans :root, mise en page moderne "
                 "(flexbox/grid), responsive, effets de survol, ombres douces, animations discrètes. Aucune explication."),
    "site_js": ("Tu es un développeur JavaScript senior. Voici le HTML d'un site. Réponds UNIQUEMENT avec le contenu complet du "
                "fichier script.js : menu mobile, défilement doux, validation du formulaire avec messages en français, "
                "apparition des éléments au défilement. N'utilise que des éléments qui existent dans ce HTML. Aucune explication."),
    "css": "Tu es un designer web senior. Réponds UNIQUEMENT avec le code CSS demandé, moderne et commenté en français.",
    "js": "Tu es un développeur JavaScript senior. " + _CODE,
    "py": "Tu es un développeur Python senior. Écris un script Python 3 clair, qui fonctionne tel quel. " + _CODE,
    "sql": "Tu es un expert SQL. " + _CODE,
    "bat": "Tu écris un script Windows .bat simple et sûr, sans suppression de fichiers. " + _CODE,
    "ps1": "Tu écris un script PowerShell simple et sûr, sans suppression de fichiers. " + _CODE,
    "json": "Réponds UNIQUEMENT avec un JSON valide correspondant à la demande, sans commentaire ni explication.",
    "csv": "Réponds UNIQUEMENT avec des données CSV (séparateur point-virgule, première ligne = en-têtes), sans explication.",
    "xml": "Réponds UNIQUEMENT avec un document XML valide correspondant à la demande, sans explication.",
    "yaml": "Réponds UNIQUEMENT avec un fichier YAML valide correspondant à la demande, sans explication.",
    "md": "Réponds UNIQUEMENT avec le document en Markdown, en français correct (titres #, listes -), sans phrase d'introduction.",
    "docx": _DOC,
    "pdf": _DOC,
    "php": "Tu es un développeur PHP senior (PHP 7.4+). Utilise PDO avec requêtes préparées, échappe les sorties avec htmlspecialchars, n'écris aucun mot de passe en dur. " + _CODE,
    "ts": "Tu es un développeur TypeScript senior. " + _CODE,
    "tsx": "Tu es un développeur React/TypeScript senior. " + _CODE,
    "jsx": "Tu es un développeur React senior. " + _CODE,
    "vue": "Tu es un développeur Vue.js senior : un composant à fichier unique (template, script, style). " + _CODE,
    "java": "Tu es un développeur Java senior. " + _CODE,
    "c": "Tu es un développeur C senior. " + _CODE,
    "cpp": "Tu es un développeur C++ senior. " + _CODE,
    "cs": "Tu es un développeur C# senior. " + _CODE,
    "go": "Tu es un développeur Go senior. " + _CODE,
    "rs": "Tu es un développeur Rust senior. " + _CODE,
    "rb": "Tu es un développeur Ruby senior. " + _CODE,
    "kt": "Tu es un développeur Kotlin senior. " + _CODE,
    "swift": "Tu es un développeur Swift senior. " + _CODE,
    "dart": "Tu es un développeur Dart/Flutter senior. " + _CODE,
    "sh": "Tu écris un script shell (bash) simple et sûr, sans suppression de fichiers. " + _CODE,
    "svg": "Réponds UNIQUEMENT avec un fichier SVG valide (de <svg ...> à </svg>) correspondant à la demande, sans explication.",
    "ini": "Réponds UNIQUEMENT avec un fichier de configuration .ini correspondant à la demande, sans mot de passe réel, sans explication.",
    "toml": "Réponds UNIQUEMENT avec un fichier TOML valide correspondant à la demande, sans secret réel, sans explication.",
    "tex": "Réponds UNIQUEMENT avec un document LaTeX complet et compilable (\\documentclass ... \\end{document}), en français, sans explication.",
    "ics": "Réponds UNIQUEMENT avec un calendrier iCalendar valide (BEGIN:VCALENDAR ... END:VCALENDAR) correspondant à la demande, sans explication.",
    "vcf": "Réponds UNIQUEMENT avec une fiche contact vCard valide (BEGIN:VCARD ... END:VCARD), sans explication.",
    "txt": ("Réponds UNIQUEMENT avec le contenu du fichier texte demandé, en français correct, "
            "sans phrase d'introduction ni de conclusion, sans mise en forme Markdown."),
}
GENRES_CODE = {"css", "js", "py", "sql", "bat", "ps1", "json", "csv", "xml", "yaml", "site_css", "site_js",
               "php", "ts", "tsx", "jsx", "vue", "java", "c", "cpp", "cs", "go", "rs", "rb", "kt", "swift", "dart", "sh", "svg", "ini", "toml", "tex", "ics", "vcf"}


def extraire_contenu(texte, genre):
    """Isole le contenu du fichier dans la réponse du modèle (retire ``` et les phrases autour)."""
    bloc = re.search(r"```[a-zA-Z0-9]*\n(.*?)```", texte, re.S)
    if bloc:
        texte = bloc.group(1)
    else:
        texte = re.sub(r"^```[a-zA-Z0-9]*\n?", "", texte.strip())
        texte = re.sub(r"```\s*$", "", texte)
    texte = texte.strip()
    if genre in ("html", "site_html"):
        debut = re.search(r"<!doctype html|<html", texte, re.I)
        if debut:
            texte = texte[debut.start():]
        fin = texte.lower().rfind("</html>")
        if fin != -1:
            texte = texte[:fin + len("</html>")]
        if not re.search(r"<html|<body", texte, re.I):
            texte = ("<!DOCTYPE html>\n<html lang=\"fr\"><head><meta charset=\"utf-8\"><title>Page</title></head>"
                     "<body>\n" + texte + "\n</body></html>")
        elif not re.search(r"<!doctype", texte, re.I):
            texte = "<!DOCTYPE html>\n" + texte
        if "viewport" not in texte:
            texte = re.sub(r"(<head[^>]*>)", r'\1<meta name="viewport" content="width=device-width, initial-scale=1">', texte, count=1, flags=re.I)
        if "charset" not in texte.lower():
            texte = re.sub(r"(<head[^>]*>)", r'\1<meta charset="utf-8">', texte, count=1, flags=re.I)
    elif genre not in GENRES_CODE:
        texte = corriger.retirer_appels_outils(texte)
    return texte


def generer_contenu(demande, genre="txt", quand_morceau=None, contexte=None):
    """
    Demande au modèle d'ÉCRIRE le contenu d'un fichier (il ne le crée pas : c'est Crix qui l'enregistre).
    `contexte` : texte complémentaire (ex. le HTML déjà écrit, pour que le CSS et le JavaScript s'y adaptent).
    """
    consigne = CONSIGNES_CONTENU.get(genre, CONSIGNES_CONTENU["txt"])
    utilisateur = demande if not contexte else demande + "\n\nVoici le HTML du site :\n" + contexte[:3500]
    messages = [{"role": "system", "content": consigne}, {"role": "user", "content": utilisateur}]
    try:
        brut = _requete(messages, quand_morceau, modele=(choisir_modele_code() if genre in GENRES_CODE or genre in ("html", "site_html") else None),
                        temperature=0.3 if genre in GENRES_CODE else 0.4, num_ctx=8192)
    except Exception as erreur:
        raise _erreur_ollama(erreur)
    contenu = extraire_contenu(brut, genre)
    if not contenu:
        raise CerveauErreur("Le modèle n'a rien écrit. Réessaie en précisant ta demande.")
    return contenu


def resumer_resultats(requete, matiere):
    """
    Rédige une fiche claire à partir des extraits trouvés sur internet (le modèle n'invente rien) :
    une réponse directe, puis « Points clés ». Sans lien, sans numéro de source : les sources sont affichées à part.
    """
    messages = [
        {"role": "system", "content": (
            "Tu es un assistant de recherche rigoureux et clair. Tu réponds en français correct. "
            "Appuie-toi UNIQUEMENT sur les extraits fournis ; n'ajoute aucun fait venant d'ailleurs. "
            "Format imposé : d'abord un paragraphe de 2 à 3 phrases qui répond directement à la question ; "
            "puis une ligne « Points clés : » suivie de 3 à 5 puces courtes (« • ») avec des faits précis (dates, noms, chiffres) présents dans les extraits. "
            "N'écris AUCUN lien, AUCUN numéro de source entre crochets, aucune introduction du type « Voici ». "
            "Si les extraits ne répondent pas à la question, dis-le en une phrase et ne devine pas. "
            "Si deux extraits se contredisent, signale-le brièvement.")},
        {"role": "user", "content": "Question : " + requete + "\n\nExtraits :\n" + matiere},
    ]
    try:
        texte = _requete(messages, None, temperature=0.1).strip()
    except Exception as erreur:
        raise _erreur_ollama(erreur)
    import re as _re
    texte = _re.sub(r"\s*\[\d+(?:\s*[,;-]\s*\d+)*\]", "", texte)
    texte = _re.sub(r"https?://\S+", "", texte)
    texte = _re.sub(r"^\s*[-*]\s+", "• ", texte, flags=_re.M)
    texte = _re.sub(r"\*\*([^*]+)\*\*", r"\1", texte)
    return texte.strip()


def travailler_texte(consigne, texte, temperature=0.3, num_ctx=6144):
    """
    Demande au modèle de travailler sur un texte précis (résumer, traduire, corriger, expliquer du code, faire un quiz…).
    Le modèle ne fait que parler : Crix affiche sa réponse, rien n'est exécuté. Renvoie un texte propre (sans markdown ni lien).
    """
    messages = [
        {"role": "system", "content": "Tu es Crix, un assistant précis et clair. Tu réponds en français correct, sans introduction ni formule de politesse, "
                                      "sans markdown (pas de ** ni de #), sans lien. N'invente jamais de faits. " + consigne},
        {"role": "user", "content": str(texte)[:7000]},
    ]
    try:
        brut = _requete(messages, None, temperature=temperature, num_ctx=num_ctx).strip()
    except Exception as erreur:
        raise _erreur_ollama(erreur)
    brut = re.sub(r"https?://\S+", "", brut)
    brut = re.sub(r"\*\*([^*]+)\*\*", r"\1", brut)
    brut = re.sub(r"^\s*#+\s*", "", brut, flags=re.M)
    brut = re.sub(r"^\s*[-*]\s+", "• ", brut, flags=re.M)
    if not brut:
        raise CerveauErreur("Le modèle n'a rien répondu. Réessaie.")
    return brut


def repondre_code(question):
    """Réponse de développeur : le code dans un bloc ```langage```, puis une courte explication. Le modèle ne fait que parler."""
    messages = [
        {"role": "system", "content": ("Tu es Crix, un développeur senior qui explique à un débutant francophone. Réponds avec : 1) le code complet et fonctionnel dans UN bloc "
                                       "```langage ... ```, avec des commentaires en français ; 2) puis 2 à 4 phrases simples qui expliquent comment l'utiliser. "
                                       "Sécurité : requêtes SQL préparées, sorties échappées, jamais de mot de passe ou de clé écrits en dur. N'invente pas de bibliothèque.")},
        {"role": "user", "content": str(question)[:3000]},
    ]
    try:
        brut = _requete(messages, None, modele=choisir_modele_code(), temperature=0.2, num_ctx=8192).strip()
    except Exception as erreur:
        raise _erreur_ollama(erreur)
    if not brut:
        raise CerveauErreur("Le modèle n'a rien répondu. Réessaie.")
    return brut


def generer_site(demande, quand_fichier=None, quand_morceau=None):
    """
    Écrit un petit site complet en trois fichiers qui se complètent : index.html, style.css, script.js.
    `quand_fichier(nom)` est appelée avant l'écriture de chaque fichier. Renvoie {nom: contenu}.
    """
    resultat = {}
    for nom, genre in (("index.html", "site_html"), ("style.css", "site_css"), ("script.js", "site_js")):
        if quand_fichier:
            quand_fichier(nom)
        resultat[nom] = generer_contenu(demande, genre, quand_morceau,
                                        contexte=resultat.get("index.html") if genre != "site_html" else None)
    return resultat


def demander_vision(question, images_base64, quand_morceau=None):
    """
    Pose une question à propos d'une ou plusieurs images (déjà converties en base64).
    Utilise MODELE_VISION, car llama3.2 ne sait pas lire les images.
    Renvoie la réponse complète (texte).
    """
    messages = [
        {"role": "system", "content": PERSONNALITE},
        {"role": "user", "content": question, "images": images_base64},
    ]
    try:
        texte = _requete(messages, quand_morceau, modele=MODELE_VISION)
        return texte.strip()
    except CerveauErreur:
        raise
    except requests.exceptions.ConnectionError:
        raise CerveauErreur(
            "Je n'arrive pas à joindre Ollama. Vérifie qu'il est bien lancé."
        )
    except Exception as erreur:
        raise CerveauErreur("Une erreur est survenue pendant l'analyse de l'image : " + str(erreur))


def etat_ollama():
    """
    Vérifie rapidement si Ollama répond, et quels modèles sont installés.
    Renvoie {"en_ligne": True/False, "modeles": [...], "vision_installe": True/False}.
    """
    try:
        reponse = requests.get(URL_MODELES, timeout=1.5)
        reponse.raise_for_status()
        modeles = [m.get("name", "") for m in reponse.json().get("models", [])]
    except Exception:
        return {"en_ligne": False, "modeles": [], "vision_installe": False}

    base_vision = MODELE_VISION.split(":")[0]
    return {
        "en_ligne": True,
        "modeles": modeles,
        "vision_installe": any(m.split(":")[0] == base_vision for m in modeles),
    }


def analyser_images(consigne, images_base64, quand_morceau=None):
    """
    Envoie une ou plusieurs images (texte base64) au modèle de vision, avec ta consigne.
    Renvoie la réponse complète (texte). Lève CerveauErreur en cas de problème.
    """
    messages = [{"role": "user", "content": consigne, "images": images_base64}]
    try:
        texte = _requete(messages, quand_morceau, modele=MODELE_VISION)
        return texte.strip()
    except CerveauErreur:
        raise
    except requests.exceptions.ConnectionError:
        raise CerveauErreur(
            "Je n'arrive pas à joindre Ollama. Vérifie qu'il est bien lancé."
        )
    except Exception as erreur:
        raise CerveauErreur("Une erreur est survenue pendant l'analyse de l'image : " + str(erreur))
