"""
Module Commandes de Crix : exécute ce que tu demandes (le « cerveau d'action »).

Reçoit ta phrase, demande à intentions.py ce qu'elle veut dire, et :
  - si c'est une action (créer un fichier, ouvrir une appli, Wi-Fi, rangement, projet...),
    la fait avec les garde-fous de sécurité (confirmation, dossier limité) et répond par une
    phrase écrite par le CODE (donc toujours vraie) ;
  - sinon, renvoie None : c'est une simple conversation, le modèle d'IA répond.

Utilisé par le serveur de l'interface ET par le mode console.
"""

import re
from datetime import datetime
from pathlib import Path

import actions
import cerveau
import demarrage
import alias
import wifi_actif
import atelier
import audit_wifi
import extras
import fabrique
import images
import intentions
import memoire
import operations
import organisation
import outils
import pc
import projets
import rapport
import reglages
import routines
import securite
import web

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]

_attente = {"plan": None, "quoi": None, "donnees": None, "sujet_web": None, "dernier_echec": None, "galerie": None}   # Crix a posé une question et attend ta réponse


class Contexte:
    """Les « branchements » fournis par l'interface (ou la console). Tous sont facultatifs."""

    def __init__(self, confirmer=None, etat=None, morceau_creation=None, ouvrir_fichier=None,
                 projets_changes=None, fichiers_changes=None, fenetres=None, fichier_recent=None, tache=None, galerie=None, conversation_effacee=None, document_recent=None, annuler_taches=None, voix=None, image_recente=None, voix_etat=None):
        self.confirmer = confirmer or (lambda question: False)      # sans réponse : refusé
        self.etat = etat or (lambda nom: None)
        self.morceau_creation = morceau_creation or (lambda texte: None)
        self.ouvrir_fichier = ouvrir_fichier or (lambda chemin: None)
        self.projets_changes = projets_changes or (lambda: None)
        self.fichiers_changes = fichiers_changes or (lambda: None)
        self.galerie = galerie or (lambda titre, elements, sources=None: None)   # affiche une galerie d'images trouvées sur le web
        self.conversation_effacee = conversation_effacee or (lambda: None)   # l'interface vide la conversation affichée
        self.annuler_taches = annuler_taches or (lambda: [])      # arrête les tâches de fond ; renvoie leurs titres
        self.voix = voix or (lambda actif: False)      # voix(True/False) : active ou coupe le mode vocal ; renvoie False si impossible
        self.voix_etat = voix_etat or (lambda: None)   # état actuel : True (actif), False (coupé), ou None si inconnu d'ici
        self.image_recente = image_recente or (lambda: None)   # dernière image jointe (base64) ou None
        self.document_recent = document_recent or (lambda: None)   # (nom, texte) du dernier document joint, ou None
        self.tache = tache          # tache(titre, travail) : lance `travail(contexte)` en arrière-plan ; None = tout de suite
        self.fichier_recent = fichier_recent or (lambda: None)   # dernier fichier joint par l'utilisateur (chemin) ou None
        self.fenetres = fenetres or (lambda action, cible: None)   # ordre donné à l'interface : fermer / ranger


def _avec_accord(ctx):
    """Même contexte, mais toutes les confirmations sont déjà données (routine approuvée en bloc)."""
    return Contexte(confirmer=lambda question: True, etat=ctx.etat, morceau_creation=ctx.morceau_creation,
                    ouvrir_fichier=ctx.ouvrir_fichier, projets_changes=ctx.projets_changes,
                    fichiers_changes=ctx.fichiers_changes, fenetres=ctx.fenetres, fichier_recent=ctx.fichier_recent,
                    tache=ctx.tache, galerie=ctx.galerie, conversation_effacee=ctx.conversation_effacee, document_recent=ctx.document_recent, annuler_taches=ctx.annuler_taches, voix=ctx.voix, image_recente=ctx.image_recente)


# ---------------------------------------------------------------------------

def heure_en_francais(maintenant=None):
    m = maintenant or datetime.now()
    return "Il est %d h %02d." % (m.hour, m.minute)


def date_en_francais(maintenant=None):
    m = maintenant or datetime.now()
    jour = "1er" if m.day == 1 else str(m.day)
    return "Nous sommes le %s %s %s %d." % (JOURS[m.weekday()], jour, MOIS[m.month - 1], m.year)


TEXTE_CAPACITES = (
    "Voici ce que je sais faire, uniquement quand tu me le demandes :\n"
    "- l'heure et la date ; discuter, résumer, expliquer ;\n"
    "- construire un SITE WEB COMPLET prêt à héberger (PHP + base de données MySQL, inscription, connexion, administration, sécurité), "
    "le vérifier, le lancer sur ce PC, le zipper, puis le modifier (« crée un site complet pour un restaurant avec base de données », "
    "« ajoute une table clients avec nom, email, ville », « ajoute une page tarifs », « change la couleur en vert », « lance le site ») ;\n"
    "- te donner du code dans la conversation (« donne-moi le code PHP pour… ») ; diagnostiquer ta connexion (« diagnostic de ma connexion ») ;\n"
    "- créer des fichiers de tout type : texte, page web moderne, site complet (HTML + CSS + JavaScript), Word, PDF, "
    "scripts Python/JavaScript, CSV, JSON... ; et compresser un projet en zip ;\n"
    "- créer et ouvrir des projets ; ranger tes fichiers (avec annulation) ;\n"
    "- ouvrir des applications (calculatrice, bloc-notes, Chrome, Word...) ;\n"
    "- gérer le Wi-Fi : état, réseaux connus ou visibles, connexion, déconnexion, reconnexion ;\n"
    "- l'état de la batterie ;\n"
    "- l'audit Wi-Fi ACTIF (Linux, ou Windows avec Npcap) : écoute des réseaux, capture de handshake, cassage, déauth, flood, jumeau ;\n"
    "- automatiser : « crée une routine matin : ouvre la calculatrice, range mes fichiers » ;\n"
    "- fermer ou ranger les fenêtres à l'écran ; me réveiller au démarrage du PC ;\n"
    "- analyser une image ou un document que tu joins ;\n"
    "- t'organiser : tâches, rappels, agenda, notes, budget, veille (« rappelle-moi d'appeler Paul demain à 8h », « j'ai dépensé 5000 F en transport ») ;\n"
    "- sur ton PC : sauvegarde, modes (« mode travail »), alertes batterie/disque, doublons et gros fichiers, texte copié (résumer, traduire, corriger) ;\n"
    "- créer et apprendre : expliquer ou vérifier un code, quiz de révision, idées, plans, scripts de vidéo, comparatifs ;\n"
    "- « plan : … » pour voir ce que je ferais avant de l'exécuter ; « consigne du projet : … » pour fixer des règles à un projet."
)

REPONSES_CAPACITE = [
    (r"\bpdf\b", "Oui, je crée de vrais fichiers PDF. Dis par exemple : « crée un pdf sur la photosynthèse »."),
    (r"\b(?:word|docx)\b", "Oui, je crée des documents Word. Dis par exemple : « crée un fichier word pour ma lettre »."),
    (r"\b(?:zip|archive|compress\w*)\b", "Oui, je compresse ton projet (ou mon espace de travail) en zip. Dis : « crée un zip du projet »."),
    (r"\bsites?\b", "Oui, deux façons : un site COMPLET prêt à héberger, avec base de données, inscription, connexion et administration "
                      "(« crée un site complet pour une boutique avec base de données »), ou un petit site simple en trois fichiers HTML/CSS/JS "
                      "sans base de données (« crée un site pour une boutique de chaussures »)."),
    (r"\b(?:page|pages|html|formulaire|css|javascript|front)\w*", "Oui, je crée des pages web modernes et des formulaires. Dis par exemple : « crée une page d'accueil pour une boutique »."),
    (r"\bimages?\b.*\b(?:analys|decri|lire|lis|voir|regard|comprend)\w*|\b(?:analys|decri)\w*.*\bimages?\b", "Oui : joins l'image avec le trombone et j'en fais l'analyse (avec le modèle gemma3:4b). Compte 30 à 90 secondes sur ce PC."),
    (r"\b(?:recherch\w*|internet|web|net|actualit\w*|google|chercher|information\w*)\b", "Oui, quand le Wi-Fi est connecté : « cherche sur internet … » (résumé + sources), « montre-moi des images de … », « donne-moi les actualités », ou une question d'actualité précise (« qui a gagné le match hier ? »). Pour de meilleurs résultats, donne le titre exact entre guillemets."),
    (r"\b(?:videos?|musiques?|films?|sons?)\b", "Pas encore : je ne génère ni vidéos ni musique. Je peux créer des images et analyser celles que tu joins."),
    (r"\b(?:images?|photos?|dessins?|logos?|illustrations?|affiches?)\b", "Oui, je crée des images en local (10 à 60 secondes sur ce PC) : « crée une image d'un chat astronaute ». Elles sont enregistrées dans mon espace de travail. Il faut avoir installé une fois les modules d'images (voir LISEZMOI)."),
    (r"\bwi ?-?fi\b", "Oui : « quel est mon Wi-Fi », « quels réseaux sont connus », « actualise les réseaux », « connecte-toi au Wi-Fi MaBox », « déconnecte puis reconnecte le Wi-Fi », « audite mon Wi-Fi », « audite les réseaux connus »."),
    (r"\bbatterie\b", "Oui, dis « niveau de batterie »."),
    (r"\bfenetres?\b", "Oui : « ferme toutes les fenêtres », « ferme la dernière fenêtre », « range les fenêtres »."),
    (r"\b(?:routine|automatis\w*|repetitif\w*|repeter)\b", "Oui : « crée une routine matin : ouvre la calculatrice, range mes fichiers » ; tu peux ajouter « chaque jour à 8h30 ». Puis « lance la routine matin »."),
    (r"\b(?:applications?|appli|programmes?|logiciels?|ouvrir|lancer)\b", "Oui, j'ouvre : {apps}. Dis par exemple « ouvre la calculatrice »."),
    (r"\b(?:script|python|code|coder|programmer)\b", "Oui, j'écris des scripts (Python, JavaScript, SQL, PowerShell, .bat) dans un fichier. Je ne les lance jamais moi-même. Dis par exemple : « crée un script python qui trie des nombres »."),
    (r"\b(?:supprim\w*|effac\w*)\b", "Pas encore : je ne supprime pas de fichiers, par sécurité. Je peux les ranger, et annuler le rangement."),
    (r"\b(?:mails?|e-?mails?|sms|messages?)\b", "Pas encore : l'envoi de mails ou de messages n'est pas prévu avant les phases avancées."),
    (r"\bfichiers?\b|\bdocuments?\b|\bcreer\b|\bcree\b", "Oui, je crée des fichiers de tout type (texte, page web, site, Word, PDF, scripts, CSV, JSON...). Dis par exemple : « crée un fichier notes.txt »."),
]


def reponse_capacite(sujet):
    for motif, reponse in REPONSES_CAPACITE:
        if re.search(motif, sujet):
            return reponse.replace("{apps}", ", ".join(outils.APPLICATIONS_AUTORISEES))
    return TEXTE_CAPACITES


def _nom_affichable(prefixe):
    return prefixe.rstrip("/").split("/")[-1] if prefixe else ""


def _slug(texte):
    texte = intentions.normaliser(texte)
    texte = re.sub(r"[^a-z0-9]+", "-", texte).strip("-")
    return texte[:30].strip("-")


NOMS_PAR_DEFAUT = {"html": "page", "css": "style", "md": "document", "pdf": "document", "docx": "document",
                   "py": "script", "js": "script", "bat": "script", "ps1": "script", "sql": "requete",
                   "php": "index", "svg": "image", "ics": "evenement", "vcf": "contact", "tex": "document", "csv": "donnees", "json": "donnees", "xml": "donnees", "yaml": "config", "site": "site", "txt": "note"}


def _nom_automatique(demande, genre):
    n = intentions.normaliser(demande)
    sujet = re.search(r"\b(?:pour|de|sur|about)\s+(?:un|une|le|la|les|l|des|mon|ma|mes|ton|ta)?\s*([a-z0-9 \-]{3,40})$", n)
    base = _slug(sujet.group(1)) if sujet else ""
    defaut = NOMS_PAR_DEFAUT.get(genre, "note")
    if base and genre in ("html", "site"):
        base = defaut + "-" + base
    nom = base or defaut
    return nom if genre == "site" else nom + "." + genre


def _nom_fichier_sur(nom, genre):
    nom = re.sub(r"[\\/:*?\"<>|]", "", str(nom)).strip(" .")
    if not nom:
        nom = "note." + genre
    if "." not in nom:
        nom += "." + genre
    return nom


# ---------------------------------------------------------------------------
# Création de fichiers (le modèle écrit, le code enregistre)
# ---------------------------------------------------------------------------

def _lancer_ou_executer(ctx, titre, travail, message_lancement):
    """Exécute `travail(ctx)` en tâche de fond si le serveur sait le faire, sinon tout de suite (console, tests)."""
    if ctx.tache is not None:
        ctx.tache(titre, travail)
        return message_lancement, True
    return travail(ctx)


_RENVOI_DOCUMENT = re.compile(r"\b(?:a partir d[eu]s?|d apres|selon|en suivant|en te basant sur|base sur|avec|depuis|grace a)\b.*\b(?:document|cahier|charges?|fichier|informations?|recolte\w*|joint\w*|pdf|docx|word)\b"
                              r"|\b(?:ce|le|du|cet) (?:document|cahier des charges|cahier de charge)\b|\bcahier (?:des|de) charges?\b")


def _demande_avec_document(demande, ctx):
    """
    Si la demande renvoie à un document joint (« crée le site à partir du cahier des charges »), le contenu du document
    est ajouté à la demande : le modèle doit le RESPECTER (nom, sections, couleurs, fonctions). Renvoie (demande, titre du document ou None).
    """
    document = ctx.document_recent()
    if not document or not _RENVOI_DOCUMENT.search(intentions.normaliser(demande)):
        return demande, None
    nom, texte = document
    premiere = next((l.strip() for l in texte.splitlines() if l.strip() and not l.startswith("---")), nom)
    titre = re.split(r"\s[-–—:|]\s|[:|]", premiere)[0].strip()[:40] or nom.rsplit(".", 1)[0]
    return (demande + "\n\nDOCUMENT « " + nom + " » À RESPECTER FIDÈLEMENT (reprends son nom, ses sections, ses fonctionnalités, son style et ses couleurs ; "
            "n'invente pas un autre sujet) :\n" + texte[:5500]), titre


_RENVOI_IMAGE = re.compile(r"\b(?:image|capture|visuel|maquette|screenshot|photo|identique|meme que|comme sur|d apres)\b")
CONSIGNE_MAQUETTE = ("Décris cette interface pour qu'un développeur la recrée À L'IDENTIQUE en HTML/CSS : la disposition de haut en bas, chaque élément avec son texte EXACT "
                     "(titres, étiquettes, boutons, liens), et les couleurs estimées en code hexadécimal (fond de page, carte, texte, champs, boutons, bordures), "
                     "les coins arrondis, les ombres, la police, les tailles relatives et les espacements. Réponds en français, en liste, sans commentaire.")


def _avec_maquette(demande, ctx, c=None):
    """Si la demande renvoie à l'image jointe (« identique à l'image »), le modèle de vision en décrit la maquette et la description est ajoutée à la demande."""
    image = ctx.image_recente()
    if not image or not _RENVOI_IMAGE.search(intentions.normaliser(demande)):
        return demande
    try:
        description = cerveau.demander_vision(CONSIGNE_MAQUETTE, [image])
    except cerveau.CerveauErreur:
        return demande
    return demande + "\n\nMAQUETTE À REPRODUIRE FIDÈLEMENT (description de l'image fournie ; respecte ses textes, couleurs et disposition) :\n" + description[:3500]


def _creer_site(intention, ctx, prefixe, lieu):
    racine = outils.DOSSIER_TRAVAIL.resolve()
    demande_site, titre_doc = _demande_avec_document(intention["demande"], ctx)
    brief_maquette = None
    image = ctx.image_recente()
    if image and _RENVOI_IMAGE.search(intentions.normaliser(intention["demande"])):
        try:
            import maquette as _maquette
            brief_maquette = _maquette.valider(_maquette.lire(image))
        except Exception:
            brief_maquette = None
    base = (_slug(titre_doc) if titre_doc else "") or _nom_automatique(intention["demande"], "site")
    dossier, compteur = prefixe + base, 1
    while (racine / dossier).exists():
        dossier = prefixe + base + "-" + str(compteur)
        compteur += 1
    try:
        outils._chemin_sur(dossier + "/index.html")
    except ValueError as erreur:
        return "Je ne peux pas créer ce site : " + str(erreur), False
    court = dossier.split("/")[-1]
    if not ctx.confirmer("Je crée un petit site complet (index.html, style.css, script.js) dans le dossier « "
                         + court + " »" + lieu + ". Tu es d'accord ?"):
        return "D'accord, je n'ai rien créé.", False

    def travail(c):
        c.etat("creation")
        c.morceau_creation({"debut": True, "nom": court + "/index.html", "genre": "site"})
        try:
            fichiers = cerveau.generer_site(_avec_maquette(demande_site, ctx),
                                            quand_fichier=lambda nom: c.morceau_creation({"fichier": nom}),
                                            quand_morceau=lambda t: c.morceau_creation({"texte": t}))
        except cerveau.CerveauErreur as erreur:
            return "Je n'ai pas pu écrire le site : " + str(erreur), False
        ecrits = []
        try:
            for nom, contenu in fichiers.items():
                outils.ecrire_fichier_sur(dossier + "/" + nom, contenu)
                ecrits.append(nom)
        except (ValueError, OSError) as erreur:
            return "Je n'ai pas pu enregistrer le site : " + str(erreur), False
        c.ouvrir_fichier(dossier + "/index.html")
        return ("C'est fait : j'ai créé le site « " + court + " »" + lieu + " (" + ", ".join(ecrits)
                + "). Je l'affiche à l'écran."), True

    return _lancer_ou_executer(ctx, "Site « " + court + " »", travail,
                               "C'est parti : j'écris le site « " + court + " » en arrière-plan, dans sa propre fenêtre. Tu peux continuer à me parler.")


def _site_web(intention, ctx):
    """Constructeur de sites complets (fabrique.py) : plan -> accord -> construction -> vérification -> zip ; puis modifications."""
    genre = intention["type"]
    racine = outils.DOSSIER_TRAVAIL.resolve()

    if genre == "projet_web_creer":
        demande_site, titre_doc = _demande_avec_document(intention["demande"], ctx)
        spec = fabrique.construire_spec(demande_site, nom=titre_doc if titre_doc else None)
        prefixe = projets.prefixe()
        dossier, compteur = prefixe + "site-" + spec["slug"], 1
        while (racine / dossier).exists():
            dossier = prefixe + "site-" + spec["slug"] + "-" + str(compteur)
            compteur += 1
        try:
            outils._chemin_sur(dossier + "/index.php")
        except ValueError as erreur:
            return "Je ne peux pas créer ce site : " + str(erreur), False
        court = dossier.split("/")[-1]
        if not ctx.confirmer(fabrique.plan_texte(spec) + "\n\nJe le crée dans le dossier « " + court + " ». Tu es d'accord ?"):
            return "D'accord, je n'ai rien créé.", False

        def travail(c):
            c.etat("creation")
            c.morceau_creation({"debut": True, "nom": court + "/index.php", "genre": "site"})
            try:
                ecrits, gardes = fabrique.ecrire(racine / dossier, spec, quand_fichier=lambda rel: c.morceau_creation({"fichier": court + "/" + rel}))
            except (OSError, ValueError) as erreur:
                return "Je n'ai pas pu écrire le site : " + str(erreur), False
            c.fichiers_changes()
            try:
                res = fabrique.verifier(racine / dossier)
            except Exception as erreur:      # la vérification ne doit jamais faire perdre le site déjà écrit
                res = [(False, "Vérification impossible : " + str(erreur))]
            archive = ""
            try:
                archive = fabrique.zipper(racine / dossier, racine / (court + "-hebergement.zip")).name
            except OSError:
                pass
            texte = "Le site « " + spec["nom"] + " » est construit dans « " + court + " » (" + str(len(ecrits)) + " fichiers).\n" + fabrique.rapport_verification(res)
            if archive:
                texte += "\nArchive prête pour l'hébergement : " + archive + " (dans ton espace de travail)."
            texte += "\nDis « lance le site » pour l'essayer sur ce PC, puis crée le premier compte : il sera administrateur. Tu peux aussi dire « ajoute une table clients avec nom, email, ville », « ajoute une page tarifs » ou « change la couleur en vert »."
            return texte, True

        return _lancer_ou_executer(ctx, "Site complet « " + spec["nom"] + " »", travail,
                                   "C'est parti : je construis le site complet « " + spec["nom"] + " » en arrière-plan, puis je le vérifie. Tu peux continuer à me parler.")

    dossier = fabrique.trouver_projet(racine)
    if dossier is None:
        return "Je n'ai pas encore construit de site complet. Dis par exemple « crée un site complet pour un restaurant avec base de données ».", False
    rel = dossier.relative_to(racine).as_posix()

    if genre == "site_lancer":
        adresse, message = fabrique.lancer(dossier)
        if adresse:
            try:
                import webbrowser
                webbrowser.open(adresse)
            except Exception:
                pass
            return message + " Le premier compte créé devient administrateur. Dis « arrête le site » pour couper.", True
        return message, False
    if genre == "site_arreter":
        return ("Le site local est arrêté.", True) if fabrique.arreter() else ("Aucun site ne tourne en ce moment.", False)
    if genre == "site_zip":
        try:
            archive = fabrique.zipper(dossier, racine / (dossier.name + "-hebergement.zip"))
        except OSError as erreur:
            return "Je n'ai pas pu créer l'archive : " + str(erreur), False
        ctx.fichiers_changes()
        return "Archive créée : " + archive.name + " (dans ton espace de travail). Décompresse-la dans public_html, importe database/schema.sql dans phpMyAdmin, puis remplis includes/config.local.php (voir README.md).", True
    if genre == "site_verifier":
        def verif(c):
            c.etat("creation")
            res = fabrique.verifier(dossier)
            return "Vérification du site « " + dossier.name + " » :\n" + fabrique.rapport_verification(res), True
        return _lancer_ou_executer(ctx, "Vérification du site", verif, "Je vérifie le site (syntaxe, base de données, test réel des pages) en arrière-plan.")

    if genre == "projet_web_modifier":
        action, nom = intention["action"], intention["nom"]
        phrases = {"entite": "Je rajoute la gestion « %s » (table + page d'administration" + (" + page publique" if True else "") + ") au site « %s ».",
                   "page": "J'ajoute la page « %s » au site « %s ».", "couleur": "Je change la couleur du site « %s » en %s."}
        question = (phrases[action] % ((nom, dossier.name) if action != "couleur" else (dossier.name, nom))) + " Mes fichiers modifiés à la main seront gardés tels quels. D'accord ?"
        if not ctx.confirmer(question):
            return "D'accord, je n'ai rien changé.", False

        def modif(c):
            c.etat("creation")
            spec = fabrique.charger_spec(dossier)
            entite = None
            try:
                if action == "entite":
                    brut = intention.get("original", nom)
                    entite = fabrique.ajouter_entite(spec, nom, intention.get("champs", ""))
                elif action == "page":
                    fabrique.ajouter_page(spec, nom)
                else:
                    fabrique.changer_couleur(spec, nom)
            except ValueError as erreur:
                return str(erreur), False
            ecrits, gardes = fabrique.ecrire(dossier, spec, quand_fichier=lambda r: c.morceau_creation({"fichier": rel + "/" + r}))
            if entite:
                fabrique.appliquer_au_sqlite(dossier, entite)
            c.fichiers_changes()
            res = fabrique.verifier(dossier)
            texte = "C'est fait : " + str(len(ecrits)) + " fichier(s) mis à jour.\n" + fabrique.rapport_verification(res)
            if gardes:
                texte += "\nFichiers que tu as modifiés, laissés intacts : " + ", ".join(gardes[:6])
            if entite:
                texte += "\nSur l'hébergement, réimporte database/schema.sql (ou seulement le bloc de la table « " + entite["table"] + " »)."
            return texte, True
        return _lancer_ou_executer(ctx, "Modification du site", modif, "C'est parti : je modifie le site en arrière-plan puis je le revérifie.")
    return None


def faire_rapport(chemin, ctx):
    """Tableau de bord (chiffres clés, graphique, tableau) à partir d'un CSV ou d'un Excel ; la page s'ouvre dans une fenêtre."""
    chemin = Path(chemin)
    try:
        colonnes, lignes = rapport.lire_tableau(chemin)
        html = rapport.construire_html(chemin.name, colonnes, lignes)
        resume = rapport.resume_texte(chemin.name, colonnes, lignes)
        sortie = outils.ecrire_fichier_sur("rapports/rapport-" + (_slug(chemin.stem) or "donnees") + ".html", html)
    except (rapport.RapportErreur, ValueError, OSError) as erreur:
        return "Je n'ai pas pu faire le rapport : " + str(erreur), False
    ctx.fichiers_changes()
    ctx.ouvrir_fichier(sortie.relative_to(outils.DOSSIER_TRAVAIL.resolve()).as_posix())
    return "Voici le rapport (tableau de bord dans la fenêtre) :\n" + resume, True


def _creer_fichier(intention, ctx):
    genre = intention["genre"]
    demande_fichier, _ = _demande_avec_document(intention["demande"], ctx)
    prefixe = projets.prefixe()
    lieu = " dans le projet « " + _nom_affichable(prefixe) + " »" if prefixe else ""
    if genre == "site":
        return _creer_site(intention, ctx, prefixe, lieu)

    nom = _nom_fichier_sur(intention["nom"], genre) if intention.get("nom") else _nom_automatique(intention["demande"], genre)
    extension = "." + nom.rsplit(".", 1)[-1].lower()
    genre_contenu = {"log": "txt", "htm": "html", "yml": "yaml"}.get(extension[1:], extension[1:])
    avertissement = ""
    if extension in outils.EXTENSIONS_SCRIPTS_SENSIBLES:
        avertissement = " C'est un script Windows : je l'écris seulement, je ne le lancerai jamais moi-même."
    if not ctx.confirmer("Je crée le fichier « " + nom + " »" + lieu + "." + avertissement + " Tu es d'accord ?"):
        return "D'accord, je n'ai rien créé.", False
    try:
        outils._chemin_sur(prefixe + nom)  # refuse les noms dangereux avant de dépenser du temps de calcul
    except ValueError as erreur:
        return "Je ne peux pas créer ce fichier : " + str(erreur), False

    def travail(c):
        c.etat("creation")
        c.morceau_creation({"debut": True, "nom": nom, "genre": genre_contenu})
        try:
            contenu = cerveau.generer_contenu(_avec_maquette(demande_fichier, ctx) if genre_contenu in ("html", "css", "js") else demande_fichier, genre_contenu,
                                              quand_morceau=lambda t: c.morceau_creation({"texte": t}))
        except cerveau.CerveauErreur as erreur:
            return "Je n'ai pas pu écrire le fichier : " + str(erreur), False
        try:
            if extension in (".docx", ".pdf"):
                chemin = outils.ecrire_document_sur(prefixe + nom, contenu)
            else:
                chemin = outils.ecrire_fichier_sur(prefixe + nom, contenu)
        except (ValueError, OSError) as erreur:
            return "Je n'ai pas pu enregistrer le fichier : " + str(erreur), False
        relatif = chemin.relative_to(outils.DOSSIER_TRAVAIL.resolve()).as_posix()
        c.ouvrir_fichier(relatif, contenu if extension in (".docx", ".pdf") else None)
        return "C'est fait : j'ai créé « " + chemin.name + " »" + lieu + ". Je l'affiche à l'écran.", True

    return _lancer_ou_executer(ctx, "Fichier « " + nom + " »", travail,
                               "C'est parti : j'écris « " + nom + " » en arrière-plan, dans sa propre fenêtre. Tu peux continuer à me parler.")


# ---------------------------------------------------------------------------
# Réveil de Crix (au lancement ou au démarrage du PC)
# ---------------------------------------------------------------------------

def salutation(maintenant=None):
    heure = (maintenant or datetime.now()).hour
    return "Bonsoir" if heure < 5 else "Bonjour" if heure < 12 else "Bon après-midi" if heure < 18 else "Bonsoir"


def _titre_propre(infos):
    """Google Actualités écrit « Titre - Journal » : on garde le titre, le journal est affiché à part."""
    titre, source = infos["titre"], infos.get("source", "")
    if source and titre.endswith(" - " + source):
        titre = titre[:-len(" - " + source)]
    return titre.strip()


def _rubriques_texte(rubriques):
    """Actualités mises en forme : une rubrique par bloc, titre puis journal, sans lien (les liens sont dans la fenêtre Sources)."""
    blocs = []
    noms = [n for n, _ in rubriques]
    if noms and not any("cameroun" in n.lower() for n in noms) and "Cameroun" in web.PAYS.get(reglages.lire()["region_actus"], ""):
        blocs.append("Je n'ai trouvé aucune actualité récente du Cameroun pour le moment (je n'affiche pas de titres d'ailleurs à la place).")
    for nom, infos in rubriques:
        blocs.append(nom + " :\n" + "\n".join("• " + _titre_propre(i) + (" (" + i["source"] + ")" if i.get("source") else "") for i in infos))
    return "\n\n".join(blocs)


def actualites_courtes(nombre=2):
    """Quelques titres pour le réveil ou le retour d'internet : Cameroun d'abord, puis Afrique. Ne lève jamais d'erreur."""
    try:
        rubriques = web.actualites_regionales(None, reglages.lire()["region_actus"], nombre)
    except web.WebErreur:
        return []
    lignes = ["Actualités du moment :"]
    for nom, infos in rubriques[:2]:
        lignes += ["• " + nom + " : " + _titre_propre(i) for i in infos[:nombre]]
    return lignes


def reveil(maintenant=None, wifi_auto=None):
    """
    Le « réveil » : Crix te salue et fait le point. Renvoie (lignes de texte, action_faite).
    Tentative d'actualisation : si le Wi-Fi est coupé, il essaie de se reconnecter à un réseau DÉJÀ connu
    (jamais à un nouveau réseau), puis teste internet. Tout échoue proprement : Crix reste utilisable hors ligne.
    """
    reg = reglages.lire()
    wifi_auto = reg["reveil_wifi"] if wifi_auto is None else wifi_auto
    prenom = memoire.lire_profil().get("prenom")
    lignes = [salutation(maintenant) + (" " + prenom if prenom else "") + ", je suis réveillé.",
              heure_en_francais(maintenant) + " " + date_en_francais(maintenant)]
    agi = False
    try:
        etat = actions.batterie()
        if etat["pourcentage"] is not None:
            lignes.append("Batterie à " + str(etat["pourcentage"]) + " %" +
                          (", sur secteur." if etat["branche"] else ", sur batterie." if etat["branche"] is False else ".") +
                          extras.conseil_batterie(etat["pourcentage"], etat["branche"]))
    except actions.ActionErreur:
        pass
    try:
        wifi = actions.wifi_etat()
        if wifi["connecte"]:
            lignes.append("Wi-Fi : connecté à « " + str(wifi["reseau"]) + " ».")
        elif wifi_auto:
            lignes.append("Wi-Fi : coupé, j'essaie de me reconnecter à un réseau connu…")
            try:
                lignes.append("Wi-Fi : " + actions.wifi_connecter_connu())
                agi = True
            except actions.ActionErreur as erreur:
                lignes.append("Wi-Fi : " + str(erreur))
        else:
            lignes.append("Wi-Fi : non connecté.")
    except actions.ActionErreur:
        pass
    if actions.internet_disponible():
        lignes.append("Internet : disponible.")
        if reg["web"] and reg["reveil_actus"]:
            lignes += actualites_courtes()
    else:
        lignes.append("Internet : indisponible. Je reste utilisable hors ligne.")
    try:
        lignes += organisation.resume_jour(maintenant)
    except Exception:
        pass
    etat_ia = cerveau.etat_ollama()
    if etat_ia["en_ligne"]:
        lignes.append("Cerveau : " + cerveau.choisir_modele() + " est prêt"
                      + ("." if etat_ia["vision_installe"] else " (pour analyser des images : ollama pull " + cerveau.MODELE_VISION + ")."))
    else:
        lignes.append("Cerveau : Ollama n'est pas lancé. Ouvre l'application Ollama pour que je puisse discuter.")
    return lignes, agi


def traiter(texte, ctx=None):
    """
    Renvoie (réponse, action_faite) si ta phrase est une commande, ou (None, False)
    pour une simple conversation (le modèle d'IA répondra).
    """
    ctx = ctx or Contexte()

    if str(texte).strip() and not re.search(r"\w", str(texte)):      # « ... », « ?? », « !! » : pas une demande, le modèle n'a rien à inventer
        return "Je t'écoute : dis-moi ce que je peux faire.", False

    # Code d'accès : Crix verrouillé, ou en train de recevoir un nouveau code
    reponse_code = extras.garde(texte)
    if reponse_code is not None:
        return reponse_code, False

    # Crix attendait ta réponse à une question (ex. le nom d'un projet)
    if _attente["quoi"] == "nom_projet":
        _attente["quoi"] = None
        if intentions.analyser(texte) is None and texte.strip():
            return _creer_projet(texte.strip(), ctx)

    ordres = intentions.decouper(texte)
    if len(ordres) >= 2:
        return _plusieurs_ordres(ordres, ctx)

    intention = intentions.analyser(texte)
    if intention is None:
        return None, False
    genre = intention["type"]
    extras.compter()

    for module in (extras, alias, organisation, securite, wifi_actif, atelier, operations, pc):   # assistant, organisation, cybersécurité, atelier, opérations et tâches sur le PC
        try:
            fait_par_module = module.executer(intention, ctx)
        except actions.ActionErreur as erreur:
            return str(erreur), False
        if fait_par_module is not None:
            return fait_par_module

    if genre in fabrique.GENRES:
        return _site_web(intention, ctx)
    if genre == "mode_lancer":
        return _mode(intention["mode"], ctx)
    if genre == "budget_rapport":
        destination = outils.DOSSIER_TRAVAIL.resolve() / projets.prefixe() / "budget.csv"
        if organisation.exporter_budget_csv(destination) == 0:
            return "Ton budget est vide. Dis par exemple « j'ai dépensé 5000 F en transport », puis redemande le rapport.", False
        return faire_rapport(destination, ctx)
    if genre in ("plan_creer", "plan_lancer", "plan_annuler"):
        return _plan(intention, ctx)

    if genre == "rapport":
        chemin = outils.trouver_fichier(intention["nom"], projets.prefixe()) if intention["nom"] else None
        if chemin is None:
            recent = ctx.fichier_recent()
            chemin = Path(recent) if recent and Path(recent).suffix.lower() in (".csv", ".xlsx", ".xlsm") else None
        if chemin is None:
            return "Quel fichier analyser ? Joins un fichier .csv ou .xlsx, ou dis son nom (« fais un rapport de ventes.csv »).", False
        return faire_rapport(chemin, ctx)

    if genre == "heure":
        return heure_en_francais(), False
    if genre == "date":
        return date_en_francais(), False
    if genre == "salutation":
        prenom = memoire.lire_profil().get("prenom")
        return salutation() + (" " + prenom if prenom else "") + " ! Que puis-je faire pour toi ?", False
    if genre == "projet_actuel":
        actif = projets.actif()
        return (("Le projet ouvert est « " + actif + " ».") if actif else "Aucun projet n'est ouvert pour l'instant."), False
    if genre == "internet_etat":
        if not reglages.lire()["web"]:
            return "Les modules internet sont désactivés dans reglages.json (\"web\": false).", False
        if actions.internet_disponible():
            return ("Oui, internet est disponible. Dis « cherche sur internet … » pour une recherche, ou « donne-moi les actualités ». "
                    "Mon fonctionnement de base reste local."), False
        return ("Non, je n'ai pas internet pour l'instant. Je fonctionne en local ; dès que le Wi-Fi est connecté, je peux chercher sur le web. "
                "Dis « connecte-toi au wifi » pour que j'essaie un réseau connu."), False
    if genre == "creer_image":
        return _creer_image(intention, ctx)
    if genre == "reproduire":
        return _reproduire(ctx)
    if genre == "pourquoi":
        echec = _attente["dernier_echec"]
        if not echec:
            return None, False
        return ("Voici ce qui s'est passé : " + echec + " Ce n'est pas une limite de mes capacités : je sais chercher sur internet et "
                "afficher des images ; ici, la recherche n'a simplement rien donné de fiable."), False
    if genre in ("images_web", "recherche_web", "actualites"):
        reponse, fait = (_images_web(intention.get("requete", ""), ctx) if genre == "images_web" else _internet(intention, ctx))
        if reponse is not None:
            _attente["dernier_echec"] = reponse if (reponse.startswith(("Je n'ai trouvé", "Le service", "Pas de connexion", "Les moteurs")) or "Pas de connexion" in reponse) else None
        return reponse, fait
    if genre == "reafficher_galerie":
        derniere = _attente["galerie"]
        if not derniere:
            return "Je n'ai pas encore montré d'images. Dis par exemple « montre-moi des images de Rimuru ».", False
        ctx.galerie(derniere[0], derniere[1], sources=derniere[2])
        return "Je rouvre la fenêtre « " + derniere[0] + " » à l'écran.", True
    if genre == "capacites":
        return TEXTE_CAPACITES, False
    if genre == "capacite":
        return reponse_capacite(intention.get("sujet", "")), False

    # --- Fenêtres de l'interface
    if genre == "fermer_fenetres":
        ctx.fenetres("fermer", intention["cible"])
        mots = {"toutes": "J'ai fermé toutes les fenêtres.", "fichiers": "J'ai fermé les fenêtres de fichiers.",
                "derniere": "J'ai fermé la dernière fenêtre.", "recentes": "J'ai fermé les fenêtres les plus récentes."}
        return mots.get(intention["cible"], "C'est fait."), True
    if genre == "ranger_fenetres":
        ctx.fenetres("ranger", "toutes")
        return "J'ai rangé les fenêtres en colonne sur le côté.", True
    if genre == "aucune_action":
        return "D'accord, je ne fais rien.", False

    if genre == "retenir_nom":
        memoire.ecrire_profil(prenom=intention["nom"])
        return "Enchanté, " + intention["nom"] + " ! Je retiens ton prénom.", False
    if genre == "demander_nom":
        prenom = memoire.lire_profil().get("prenom")
        return ("Tu t'appelles " + prenom + ".") if prenom else "Je ne connais pas encore ton prénom. Dis-moi « je m'appelle … ».", False

    # --- Projets
    if genre == "creer_projet":
        if not intention["nom"]:
            _attente["quoi"] = "nom_projet"
            return "Comment veux-tu appeler ce projet ?", False
        return _creer_projet(intention["nom"], ctx)
    if genre == "ouvrir_projet":
        nom = projets.ouvrir(intention["nom"])
        if nom is None:
            return "Je ne trouve pas de projet « " + intention["nom"] + " ». Dis « crée un projet " + intention["nom"] + " » pour le créer.", False
        ctx.projets_changes()
        return "Le projet « " + nom + " » est ouvert : mes prochains fichiers y seront rangés.", True
    if genre == "fermer_projet":
        if projets.actif() is None:
            return "Aucun projet n'est ouvert.", False
        projets.fermer()
        ctx.projets_changes()
        return "J'ai fermé le projet. Les prochains fichiers iront dans l'espace de travail général.", True
    if genre == "lister_projets":
        liste = projets.lister()
        if not liste:
            return "Tu n'as pas encore de projet. Dis « crée un projet » suivi d'un nom.", False
        return "Tes projets : " + ", ".join(liste) + ".", False

    # --- Fichiers
    if genre == "creer_fichier":
        return _creer_fichier(intention, ctx)
    if genre == "afficher_fichier":
        chemin = outils.trouver_fichier(intention["nom"], projets.prefixe())
        if chemin is None:
            return "Je ne trouve pas le fichier « " + intention["nom"] + " » dans mon espace de travail.", False
        ctx.ouvrir_fichier(chemin.relative_to(outils.DOSSIER_TRAVAIL.resolve()).as_posix())
        return "Voici « " + chemin.name + " », je l'affiche à l'écran.", True
    if genre == "lister_fichiers":
        resultat = outils.lister_fichiers()
        return resultat.replace("Fichiers : ", "Dans mon espace de travail : ") + ("." if not resultat.endswith(".") else ""), False
    if genre == "creer_zip":
        prefixe = projets.prefixe()
        lieu = "le projet « " + _nom_affichable(prefixe) + " »" if prefixe else "tout l'espace de travail"
        if not ctx.confirmer("Je compresse " + lieu + " dans une archive zip. Tu es d'accord ?"):
            return "D'accord, je ne crée pas de zip.", False
        try:
            chemin = outils.creer_archive(prefixe.rstrip("/"))
        except ValueError as erreur:
            return "Je n'ai pas pu créer le zip : " + str(erreur), False
        ctx.fichiers_changes()
        return "C'est fait : l'archive « " + chemin.name + " » est dans mon espace de travail.", True
    if genre == "ouvrir_dossier":
        try:
            outils.ouvrir_dossier(projets.prefixe().rstrip("/"))
        except ValueError as erreur:
            return "Je ne peux pas ouvrir ce dossier : " + str(erreur), False
        return "J'ouvre mon dossier de travail dans l'explorateur.", True
    if genre == "ranger":
        return _ranger(ctx)
    if genre == "annuler_rangement":
        try:      # annuler = remettre en place : aucun risque, donc pas de confirmation
            nombre = actions.annuler_rangement()
        except actions.ActionErreur as erreur:
            return str(erreur), False
        ctx.fichiers_changes()
        return "Rangement annulé : " + str(nombre) + " fichier(s) remis à leur place.", True

    # --- Applications
    if genre == "ouvrir_application":
        if not ctx.confirmer("J'ouvre l'application « " + intention["nom"] + " ». Tu es d'accord ?"):
            return "D'accord, je ne l'ouvre pas.", False
        resultat = outils.ouvrir_application(intention["nom"])
        return resultat if resultat.startswith("Application non") else "J'ouvre « " + intention["nom"] + " ».", True
    if genre == "application_inconnue":
        lnk = pc.trouver_raccourci(intention["nom"]) if intention["nom"] else None
        if lnk is not None and pc._raccourci_sur(lnk):
            if not ctx.confirmer("J'ouvre l'application installée « " + lnk.stem + " » (menu Démarrer de Windows). Tu es d'accord ?"):
                return "D'accord, je ne l'ouvre pas.", False
            if pc._windows():
                import os
                os.startfile(str(lnk))
            return "J'ouvre « " + lnk.stem + " ».", True
        return ("Je ne trouve pas « " + intention["nom"] + " » parmi les applications installées (menu Démarrer). "
                "Dis « quelles applications sont installées ? » pour voir la liste, ou ajoute-la dans applications_perso.json."), False

    # --- Phase 2 : système
    try:
        if genre == "wifi_etat":
            etat = actions.wifi_etat()
            if not etat["connecte"]:
                return "Le Wi-Fi n'est pas connecté.", False
            signal = " (signal " + etat["signal"] + ")" if etat["signal"] else ""
            return "Tu es connecté au réseau « " + str(etat["reseau"]) + " »" + signal + ".", False
        if genre == "wifi_lister":
            noms = actions.wifi_lister()
            return ("Réseaux Wi-Fi visibles : " + ", ".join(noms[:12]) + ".") if noms else "Je ne vois aucun réseau Wi-Fi.", False
        if genre == "wifi_connus":
            noms = actions.wifi_connus()
            return (("Réseaux Wi-Fi connus de ce PC : " + ", ".join(noms[:15]) + ".") if noms
                    else "Aucun réseau Wi-Fi n'est enregistré dans Windows."), False
        if genre == "wifi_reconnecter":
            if not ctx.confirmer("Je coupe puis je rétablis le Wi-Fi (réseau connu). Tu es d'accord ?"):
                return "D'accord, je ne touche pas au Wi-Fi.", False
            return actions.wifi_reconnecter(), True
        if genre == "wifi_connecter":
            if not intention["nom"]:
                if not ctx.confirmer("Je me connecte à un de tes réseaux Wi-Fi connus et visibles. Tu es d'accord ?"):
                    return "D'accord, je ne change pas de réseau.", False
                return actions.wifi_connecter_connu(), True
            if not ctx.confirmer("Je connecte le PC au Wi-Fi « " + intention["nom"] + " ». Tu es d'accord ?"):
                return "D'accord, je ne change pas de réseau.", False
            return actions.wifi_connecter(intention["nom"]), True
        if genre == "wifi_deconnecter":
            if not ctx.confirmer("Je déconnecte le Wi-Fi du PC. Tu es d'accord ?"):
                return "D'accord, je laisse le Wi-Fi connecté.", False
            return actions.wifi_deconnecter(), True
        if genre == "wifi_audit":
            return audit_wifi.rapport_texte(audit_wifi.auditer_reseau_actuel()), False
        if genre == "wifi_audit_connus":
            return audit_wifi.rapport_global(audit_wifi.auditer_connus()), False
        if genre == "batterie":
            etat = actions.batterie()
            if etat["pourcentage"] is None:
                return "Je ne détecte pas de batterie sur ce PC.", False
            branche = {True: ", le PC est branché", False: ", le PC est sur batterie", None: ""}[etat["branche"]]
            return "La batterie est à " + str(etat["pourcentage"]) + " %" + branche + "." + extras.conseil_batterie(etat["pourcentage"], etat["branche"]), False
    except actions.ActionErreur as erreur:
        return str(erreur), False

    # --- Routines et démarrage automatique
    if genre == "lister_routines":
        liste = routines.lister()
        if not liste:
            return "Tu n'as pas encore de routine. Dis par exemple : « crée une routine matin : ouvre la calculatrice, range mes fichiers ».", False
        morceaux = []
        for nom, r in liste.items():
            morceaux.append(nom + (" (chaque jour à " + r["heure"] + ")" if r.get("heure") else "") + " : " + " ; ".join(r["etapes"]))
        return "Tes routines : " + " | ".join(morceaux) + ".", False
    if genre == "creer_routine":
        if not intention["nom"] or not intention["etapes"]:
            return "Dis-moi la routine ainsi : « crée une routine matin : ouvre la calculatrice, range mes fichiers ».", False
        refus = _etapes_invalides(intention["etapes"])
        if refus:
            return refus, False
        try:
            nom = routines.enregistrer(intention["nom"], intention["etapes"], intention.get("heure"))
        except ValueError as erreur:
            return str(erreur), False
        quand = " Elle se proposera chaque jour à " + intention["heure"] + "." if intention.get("heure") else ""
        return "Routine « " + nom + " » enregistrée : " + " ; ".join(intention["etapes"]) + "." + quand + " Dis « lance la routine " + nom + " » pour l'exécuter.", True
    if genre == "supprimer_routine":
        return ("Routine supprimée." if routines.supprimer(intention["nom"]) else "Je ne trouve pas cette routine."), False
    if genre == "lancer_routine":
        return lancer_routine(intention["nom"], ctx)
    if genre == "demarrage_etat":
        return ("Crix se lance automatiquement au démarrage de Windows." if demarrage.est_installe()
                else "Crix ne se lance pas tout seul au démarrage. Dis « lance-toi au démarrage du PC » pour l'activer."), False
    if genre == "demarrage_installer":
        if not ctx.confirmer("J'ajoute Crix au démarrage de Windows (dossier Démarrage de ton compte, sans droits administrateur). Tu es d'accord ?"):
            return "D'accord, je ne change rien.", False
        try:
            demarrage.installer()
        except OSError as erreur:
            return str(erreur), False
        return "C'est fait : Crix se réveillera à l'ouverture de ta session Windows.", True
    if genre == "demarrage_retirer":
        return ("J'ai retiré Crix du démarrage de Windows." if demarrage.retirer() else "Crix n'était pas dans le démarrage."), True

    if genre == "non_supporte":
        return "Je ne sais pas encore " + intention["raison"] + ". Rien n'a été fait.", False

    return None, False


def _creer_image(intention, ctx):
    demande = intention["demande"]
    if not images.demande_acceptable(demande):
        return "Je ne crée pas ce type d'image.", False
    manque = images.pret()
    if manque:
        return manque, False
    sujet = intention.get("sujet") or "image"
    prefixe = projets.prefixe()
    lieu = " dans le projet « " + _nom_affichable(prefixe) + " »" if prefixe else ""
    nom = "image-" + (_slug(sujet) or "creation") + ".png"
    if not ctx.confirmer("Je crée une image (« " + sujet + " »)" + lieu + ". Cela occupe le PC de quelques secondes à une minute. Tu es d'accord ?"):
        return "D'accord, je ne crée pas d'image.", False

    def travail(c):
        c.etat("creation")
        c.morceau_creation({"debut": True, "nom": nom, "genre": "image"})
        try:
            description = cerveau.prompt_image(demande)
            description = description + ", " + images.indice_style() if images.indice_style() else description
            c.morceau_creation({"texte": "Description envoyée au modèle d'images :\n" + description + "\n\nCréation de l'image en cours (10 à 60 s)…"})
            image = images.generer(description)
            chemin = outils.enregistrer_image_sur(prefixe + nom, image)
        except (images.ImageErreur, cerveau.CerveauErreur, ValueError, OSError) as erreur:
            return "Je n'ai pas pu créer l'image : " + str(erreur), False
        c.ouvrir_fichier(chemin.relative_to(outils.DOSSIER_TRAVAIL.resolve()).as_posix())
        return "C'est fait : l'image « " + chemin.name + " »" + lieu + " est créée. Je l'affiche à l'écran.", True

    return _lancer_ou_executer(ctx, "Image « " + sujet + " »", travail,
                               "C'est parti : je dessine l'image en arrière-plan, dans sa propre fenêtre. Tu peux continuer à me parler.")


def _reproduire(ctx):
    """Recopie FIDÈLEMENT le dernier fichier joint (une copie exacte vaut mieux qu'une réécriture par le modèle)."""
    source = ctx.fichier_recent()
    if source is None:
        return "Joins d'abord le fichier avec le trombone, puis redemande-moi de le recréer.", False
    prefixe = projets.prefixe()
    nom = source.stem + "-copie" + source.suffix
    if not ctx.confirmer("Je recopie « " + source.name + " » à l'identique sous le nom « " + nom + " ». Tu es d'accord ?"):
        return "D'accord, je ne copie rien.", False
    try:
        chemin = outils.copier_fichier_sur(source, prefixe + nom)
    except (ValueError, OSError) as erreur:
        return "Je n'ai pas pu copier le fichier : " + str(erreur), False
    ctx.ouvrir_fichier(chemin.relative_to(outils.DOSSIER_TRAVAIL.resolve()).as_posix())
    return "C'est fait : « " + chemin.name + " » est une copie exacte, sans aucune erreur de recopie. Dis-moi ce que tu veux modifier.", True


def _nettoyer_cache_web(garder=80):
    """Les miniatures téléchargées sont un cache : on ne garde que les plus récentes."""
    dossier = outils.DOSSIER_TRAVAIL.resolve() / "_web"
    if not dossier.is_dir():
        return
    fichiers = sorted((p for p in dossier.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    for ancien in fichiers[garder:]:
        try:
            ancien.unlink()
        except OSError:
            pass


def _montrer_images(requete, ctx, maximum=6, trouvees=None, sources=None):
    """Télécharge des miniatures (Wikipédia / Wikimedia Commons) et les affiche dans une fenêtre galerie. Renvoie le nombre."""
    if trouvees is None:
        try:
            trouvees = web.chercher_images(requete, maximum)
        except web.WebErreur:
            return 0
    base = _slug(requete) or "recherche"
    elements = []
    for i, t in enumerate(trouvees, 1):
        try:
            chemin = outils.ecrire_octets_sur("_web/" + base + "-" + str(i) + t["extension"], t["octets"])
        except (ValueError, OSError):
            continue
        elements.append({"nom": chemin.relative_to(outils.DOSSIER_TRAVAIL.resolve()).as_posix(), "titre": t["titre"],
                         "extrait": t["extrait"], "lien": t["lien"], "licence": t["licence"]})
    _nettoyer_cache_web()
    if elements or sources:
        _attente["galerie"] = (requete, elements, sources or [])
        ctx.galerie(requete, elements, sources=sources or [])
    return len(elements)


def _candidats_images(requete):
    """Du plus précis au plus général : la demande entière, le titre entre guillemets, puis le dernier sujet cherché."""
    brut = " ".join(requete.split())
    n = intentions.normaliser(brut)
    if re.search(r"\b(?:en question|dont on parle|dont on parlait|cet anime|cette serie|cette oeuvre|ce film|du meme|celui ci|ci dessus)\b", n) and _attente["sujet_web"]:
        return [_attente["sujet_web"]]
    precedent = _attente["sujet_web"] or ""
    nettoye = web.nettoyer_requete(brut, precedent)
    candidats = [nettoye]
    # le « cœur » du sujet : sans mots génériques (personnages, images…) ni petits mots -> « rimuru »
    coeur = " ".join(m for m in nettoye.split() if intentions.normaliser(m) not in web.MOTS_VIDES and intentions.normaliser(m) not in ("et", "ou"))
    if coeur and coeur != nettoye:
        candidats.append(coeur)
    candidats += re.findall(r"[\"“«]\s*([^\"”»]{3,80}?)\s*[\"”»]", brut)
    if brut != nettoye:
        candidats.append(brut)
    if precedent:
        candidats.append(precedent)
    vus = []
    for c in candidats:
        if c and c not in vus:
            vus.append(c)
    return vus


def _images_web(requete, ctx):
    if not reglages.lire()["web"]:
        return "Les modules internet sont désactivés dans reglages.json (\"web\": false).", False
    if not requete:
        return "De quoi veux-tu voir des images ? Dis par exemple « montre-moi des images de volcans ».", False
    ctx.etat("reflexion")
    derniere = None
    for candidat in _candidats_images(requete):
        try:
            trouvees = web.chercher_images(candidat)
        except web.AucunResultat as erreur:
            derniere = erreur
            continue
        except web.WebErreur as erreur:
            return str(erreur) + (" Je reste utilisable hors ligne." if erreur.hors_ligne else ""), False
        nombre = _montrer_images(candidat, ctx, trouvees=trouvees)
        if nombre:
            _attente["sujet_web"] = candidat
            return "Voici " + str(nombre) + " image(s) pour « " + candidat + " » (Wikipédia et Wikimedia Commons). Clique sur une image pour ouvrir sa source.", False
    return ("Je n'ai trouvé aucune image pour « " + requete + " ». Essaie le titre exact, ou « cherche sur internet " + requete + " »."), False


def _sources_chips(resultats):
    vus, sortie = set(), []
    for r in resultats:
        nom = r.get("source_nom") or web.nom_source(r["lien"], r.get("titre", ""))
        if r["lien"].startswith("https://") and r["lien"] not in vus:
            vus.add(r["lien"])
            sortie.append({"nom": nom, "titre": r.get("titre", "")[:90], "lien": r["lien"]})
    return sortie


def _internet(intention, ctx):
    """Phase 3 : recherche et actualités. Échoue proprement sans internet ; le modèle ne fait que rédiger la fiche."""
    auto = bool(intention.get("auto"))
    if not reglages.lire()["web"]:
        return (None, False) if auto else ("Les modules internet sont désactivés dans reglages.json (\"web\": false).", False)
    try:
        if intention["type"] == "actualites":
            ctx.etat("reflexion")
            sujet = intention.get("sujet") or None
            rubriques = web.actualites_regionales(sujet, reglages.lire()["region_actus"])
            liens = [{"nom": i.get("source") or web.nom_source(i["lien"]), "titre": _titre_propre(i)[:90], "lien": i["lien"]}
                     for _, infos in rubriques for i in infos if i["lien"].startswith("https://")]
            if liens:
                _attente["galerie"] = ("Actualités" + (" · " + sujet if sujet else ""), [], liens)
                ctx.galerie("Actualités" + (" · " + sujet if sujet else ""), [], sources=liens)
            titre = "Actualités" + (" · " + sujet if sujet else " · Cameroun, Afrique, puis le monde")
            return titre + "\n\n" + _rubriques_texte(rubriques) + "\n\nLes articles complets sont dans la fenêtre « Sources » (clique sur un titre).", False
        requete = intention["requete"]
        if not requete:
            return "Que dois-je chercher ? Dis par exemple « cherche sur internet le prix du bitcoin ».", False
        if intention.get("reference") and not _attente["sujet_web"]:
            return None, False              # « l'oeuvre » sans sujet connu : le modèle répond (ou demande de préciser)
        requete = web.nettoyer_requete(requete, _attente["sujet_web"] or "")
        ctx.etat("reflexion")
        resultats = web.rechercher(requete)
    except web.WebErreur as erreur:
        if auto and erreur.hors_ligne:
            return None, False            # question d'actualité sans internet : le modèle répond comme avant
        return str(erreur) + (" Je reste utilisable hors ligne." if erreur.hors_ligne else ""), False
    _attente["sujet_web"] = requete
    # Titre de la fiche et image à l'affiche : la page Wikipédia la plus proche, sinon la demande elle-même
    wiki = next((r for r in resultats if r["titre"].endswith("— Wikipédia")), None)
    sujet_fiche = wiki["titre"].replace(" — Wikipédia", "") if wiki else requete[:1].upper() + requete[1:]
    coeur = " ".join(m for m in requete.split() if intentions.normaliser(m) not in web.MOTS_VIDES)
    trouvees = None
    for candidat in dict.fromkeys([sujet_fiche, coeur, requete]):
        if not candidat:
            continue
        try:
            trouvees = web.chercher_images(candidat)
            break
        except web.WebErreur:
            continue
    _montrer_images(sujet_fiche, ctx, trouvees=trouvees if trouvees else [], sources=_sources_chips(resultats))
    matiere = "\n".join("[" + str(i + 1) + "] " + r["titre"] + " : " + r["extrait"] for i, r in enumerate(resultats))
    try:
        synthese = cerveau.resumer_resultats(requete, matiere)
    except cerveau.CerveauErreur:
        synthese = "\n".join("• " + r["titre"].replace(" — Wikipédia", "") + " : " + r["extrait"][:220] for r in resultats[:3]) + \
                   "\n(Le modèle n'est pas disponible : voici les extraits bruts.)"
    noms = []
    for r in resultats:
        nom = r.get("source_nom") or web.nom_source(r["lien"], r["titre"])
        if nom not in noms:
            noms.append(nom)
    return sujet_fiche + "\n\n" + synthese + "\n\nSources : " + ", ".join(noms[:5]) + " (liens dans la fenêtre « Sources »).", False


INTERDITS_EN_SERIE = {"demarrage_installer", "demarrage_retirer", "lancer_routine", "supprimer_routine", "creer_routine", "annuler_rangement"}
INTERDITS_EN_SERIE |= {"wifi_actif_deauth", "wifi_actif_beacon", "wifi_actif_jumeau",
                       "wifi_actif_capture", "wifi_actif_casser"}


PARALLELES = {"recherche_web", "images_web", "actualites", "fichier_chercher"}      # attentes réseau/disque : lancées en même temps


def _plusieurs_ordres(ordres, ctx):
    """
    Plusieurs ordres dans une phrase : UNE seule demande d'accord qui les liste tous, puis exécution.
    Les ordres d'attente (recherches, actualités, images) partent EN MÊME TEMPS que les autres ; les créations de fichiers
    partent chacune dans leur tâche de fond (une fenêtre par tâche). Les ordres qui dépendent les uns des autres
    (projet puis fichier) restent dans l'ordre. Le bilan reprend les résultats dans l'ordre de ta phrase.
    """
    import threading
    types = []
    for ordre in ordres:
        intention = intentions.analyser(ordre)
        if intention is None or intention["type"] in INTERDITS_EN_SERIE:
            return "Je ne peux pas enchaîner l'ordre « " + ordre + " » avec d'autres : dis-le séparément.", False
        types.append(intention["type"])
    liste = " ; ".join(str(i + 1) + ") " + o for i, o in enumerate(ordres))
    if not ctx.confirmer("Je fais " + str(len(ordres)) + " choses : " + liste + ". Tu es d'accord pour toutes ?"):
        return "D'accord, je ne fais rien.", False
    accord = _avec_accord(ctx)
    resultats = [None] * len(ordres)

    def faire(i):
        try:
            resultats[i] = traiter(ordres[i], accord)
        except Exception as erreur:       # un ordre qui échoue n'arrête pas les autres
            resultats[i] = ("échec (" + str(erreur)[:80] + ")", False)

    fils = [threading.Thread(target=faire, args=(i,), daemon=True) for i, t in enumerate(types) if t in PARALLELES]
    for f in fils:
        f.start()
    for i, t in enumerate(types):
        if t not in PARALLELES:
            faire(i)
    for f in fils:
        f.join(timeout=120)
    fait_un, blocs = False, []
    for i, ordre in enumerate(ordres):
        reponse, fait = resultats[i] or ("pas de réponse à temps", False)
        fait_un = fait_un or fait
        blocs.append(str(i + 1) + ") " + ordre[:1].upper() + ordre[1:] + "\n" + (reponse or "Rien à faire."))
    return "J'ai traité " + str(len(ordres)) + " ordres :\n\n" + "\n\n".join(blocs), fait_un


def _etapes_invalides(etapes):
    """Une routine ne contient que des commandes simples (pas de routine dans une routine, pas de simple discussion)."""
    for etape in etapes:
        intention = intentions.analyser(etape)
        if intention is None or intention["type"] in ("aucune_action", "application_inconnue", "non_supporte"):
            return "L'étape « " + etape + " » n'est pas une commande que je sais faire."
        if intention["type"] in ("lancer_routine", "creer_routine", "supprimer_routine", "creer_fichier"):
            return "L'étape « " + etape + " » n'est pas autorisée dans une routine."
    return None


def _mode(nom, ctx):
    """« mode travail » : ta routine du même nom si elle existe, sinon les étapes par défaut de operations.MODES."""
    perso = routines.obtenir(nom)
    etapes = perso["etapes"] if perso else operations.MODES.get(nom)
    if not etapes:
        return "Je ne connais pas le mode « " + nom + " ». Modes disponibles : " + ", ".join(operations.MODES) + ". Dis « mes modes » pour le détail.", False
    return lancer_routine(nom, ctx, etapes=etapes)


def _decrire_etape(ordre):
    intention = intentions.analyser(ordre)
    sensibles = {"ranger", "pc_eteindre", "script_executer", "fichier_deplacer", "dossier_ranger", "doublons_nettoyer", "sauvegarde_restaurer", "site_ouvrir", "creer_fichier"}
    if intention is None:
        return None
    return ordre.strip().rstrip(".") + (" — ⚠ demandera ton accord" if intention["type"] in sensibles else "")


def _plan(intention, ctx):
    """Mode plan (idée de Claude Code) : Crix montre ce qu'il ferait SANS rien exécuter ; « exécute le plan » le lance."""
    genre = intention["type"]
    if genre == "plan_annuler":
        existait = _attente["plan"] is not None
        _attente["plan"] = None
        return ("Plan oublié. Je n'ai rien exécuté." if existait else "Je n'ai aucun plan en attente."), False
    if genre == "plan_lancer":
        ordres = _attente["plan"]
        if not ordres:
            return (("Je n'ai aucun plan en attente. Dis « plan : … » avec ce que tu veux faire.", False) if intention.get("explicite") else (None, False))
        _attente["plan"] = None
        return traiter(ordres[0], ctx) if len(ordres) == 1 else _plusieurs_ordres(ordres, ctx)
    ordres = intentions.decouper(intention["texte"]) or [intention["texte"]]
    lignes, valides = [], []
    for ordre in ordres:
        decrit = _decrire_etape(ordre)
        if decrit is None:
            return "Je ne peux pas mettre « " + ordre.strip() + " » dans un plan : ce n'est pas une commande que je sais exécuter.", False
        valides.append(ordre.strip())
        lignes.append(str(len(valides)) + ". " + decrit)
    _attente["plan"] = valides
    return ("Plan en " + str(len(valides)) + " étape" + ("s" if len(valides) > 1 else "") + " — rien n'est exécuté pour l'instant :\n" + "\n".join(lignes)
            + "\nDis « exécute le plan » pour le lancer (je redemanderai ton accord) ou « annule le plan »."), False


def lancer_routine(nom, ctx, automatique=False, etapes=None):
    routine = {"etapes": etapes} if etapes else routines.obtenir(nom)
    if routine is None:
        return "Je ne connais pas de routine « " + nom + " ». Dis « liste mes routines ».", False
    if _etapes_invalides(routine["etapes"]):
        return "Cette routine contient une étape que je ne peux plus exécuter.", False
    if not ctx.confirmer("Je lance la routine « " + nom + " » : " + " ; ".join(routine["etapes"]) + ". Tu es d'accord pour toutes les étapes ?"):
        return "D'accord, je ne lance pas la routine.", False
    accord = _avec_accord(ctx)
    bilan = []
    for etape in routine["etapes"]:
        reponse, _ = traiter(etape, accord)
        bilan.append("• " + etape + " → " + (reponse or "rien à faire"))
    return "Routine « " + nom + " » terminée.\n" + "\n".join(bilan), True


def _creer_projet(nom, ctx):
    try:
        nom_final, nouveau = projets.creer(nom)
    except ValueError as erreur:
        return str(erreur), False
    ctx.projets_changes()
    if nouveau:
        return "J'ai créé le projet « " + nom_final + " » et je l'ai ouvert : mes fichiers y seront rangés.", True
    return "Le projet « " + nom_final + " » existait déjà : je l'ai ouvert.", True


def _ranger(ctx):
    prefixe = projets.prefixe()
    try:
        plan = actions.plan_rangement(prefixe.rstrip("/"))
    except actions.ActionErreur as erreur:
        return str(erreur), False
    if not plan:
        return "Il n'y a rien à ranger ici : les fichiers sont déjà rangés.", False
    categories = {}
    for _, destination in plan:
        categories[destination.split("/")[-2]] = categories.get(destination.split("/")[-2], 0) + 1
    detail = ", ".join(str(n) + " dans « " + c + " »" for c, n in categories.items())
    if not ctx.confirmer("Je range " + str(len(plan)) + " fichier(s) (" + detail + ") sans rien supprimer. Tu es d'accord ?"):
        return "D'accord, je ne range rien.", False
    nombre = actions.appliquer_rangement(plan)
    ctx.fichiers_changes()
    return "J'ai rangé " + str(nombre) + " fichier(s). Dis « annule le rangement » pour tout remettre comme avant.", True
