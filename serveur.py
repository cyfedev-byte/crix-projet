"""
Serveur de l'interface de Crix.

Lance avec :   python serveur.py
Puis ouvre :   http://127.0.0.1:8765   (le navigateur s'ouvre tout seul)

Ce que fait ce fichier :
  - il affiche la page interface/crix.html ;
  - il relie la page au Cerveau, aux Outils et à la Voix de Crix ;
  - il envoie à la page, en direct, tout ce qui se passe (réponse qui s'écrit,
    fichiers créés, demandes de confirmation...) grâce à un flux d'événements ;
  - il reçoit les fichiers et images que tu joins, pour les faire analyser.

N'utilise que la bibliothèque standard de Python : rien de plus à installer.

SÉCURITÉ (cahier des charges, section 6) :
  - le serveur n'écoute QUE sur ton PC (127.0.0.1) : il n'est jamais exposé sur le réseau ;
  - chaque lancement crée un « jeton » secret, donné uniquement à la page ouverte ici :
    un autre site web ouvert dans ton navigateur ne peut donc pas piloter Crix ;
  - les fichiers servis ne peuvent jamais s'exécuter comme une page web.
"""

import base64
import json
import mimetypes
import queue
import re
import secrets
import threading
import time
import webbrowser
import sys
import zipfile
from datetime import datetime
from html import unescape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

import actions
import cerveau
import commandes
import extras
import corriger
import intentions
import memoire
import outils
import phrases
import projets
import reglages
import operations
import organisation
import routines
from crix import est_oui, est_quitter

DOSSIER_APP = Path(__file__).resolve().parent
PAGE = DOSSIER_APP / "interface" / "crix.html"
PORT = 8765

JETON = secrets.token_urlsafe(24)  # secret de cette session, voir « SÉCURITÉ » ci-dessus

TAILLE_MAX_ENVOI = 25 * 1024 * 1024   # 25 Mo par fichier joint
MAX_CARACTERES_DOCUMENT = 8000        # au-delà, le document est tronqué avant d'être lu par le modèle
SOUS_DOSSIER_RECUS = outils.DOSSIER_RECUS_NOM   # "_recus" : Crix ne peut pas y écrire

EXT_IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
EXT_AUDIO = {".wav", ".mp3", ".ogg", ".m4a"}
EXT_TEXTE = {".txt", ".md", ".csv", ".json", ".py", ".html", ".css", ".js", ".xml",
             ".log", ".yaml", ".yml", ".ini"}
EXT_DOCUMENTS = {".pdf", ".docx"}
EXT_TABLEURS = {".xlsx", ".xlsm"}
EXT_ARCHIVES = {".zip"}
EXT_ACCEPTEES = EXT_IMAGES | EXT_TEXTE | EXT_DOCUMENTS | EXT_ARCHIVES | EXT_TABLEURS
MAX_FICHIERS_ZIP = 300
MAX_OCTETS_ZIP = 150 * 1024 * 1024   # taille totale après décompression (protège contre les « bombes zip »)


# ---------------------------------------------------------------------------
# 1. Le « bus » : distribue chaque événement à toutes les pages ouvertes
# ---------------------------------------------------------------------------

class Bus:
    def __init__(self):
        self._abonnes = []
        self._verrou = threading.Lock()

    def abonner(self):
        file = queue.Queue()
        with self._verrou:
            self._abonnes.append(file)
        return file

    def desabonner(self, file):
        with self._verrou:
            if file in self._abonnes:
                self._abonnes.remove(file)

    def publier(self, **evenement):
        with self._verrou:
            abonnes = list(self._abonnes)
        for file in abonnes:
            file.put(evenement)


bus = Bus()


# ---------------------------------------------------------------------------
# 2. L'état de Crix pendant que le serveur tourne
# ---------------------------------------------------------------------------

class Session:
    def __init__(self):
        self.conversation = []                  # mémoire de la conversation (sans le contenu des documents)
        self.verrou = threading.Lock()          # une seule demande traitée à la fois
        self.generation = 0                     # augmente à chaque message (sert à ignorer un écho vocal)
        self.voix_actif = False
        self.zips = {}                          # archive reçue -> dossier où elle a été décompressée
        self.dernier_document = None            # (nom, texte) du dernier document joint
        self.derniere_image = None              # dernière image jointe (base64) : « crée le formulaire identique à l'image »
        self.dernier_fichier = None             # dernier fichier joint (chemin), pour « recrée cette page à l'identique »
        self.voix_chargement = False
        self.voix_session = 0                   # identifie la boucle d'écoute en cours
        self.voix_module = None
        self.parleur = None
        self.annuler_ecoute = threading.Event()  # interrompt l'écoute du micro immédiatement
        self.confirmations = {}                 # id -> (événement d'attente, résultat)
        self.verrou_confirmations = threading.Lock()


S = Session()


def definir_etat(etat):
    """etat : 'repos', 'ecoute', 'reflexion' ou 'reponse' (l'interface anime le noyau en conséquence)."""
    bus.publier(type="etat", etat=etat)


# ---------------------------------------------------------------------------
# 3. Fichiers : description, lecture, sécurité des chemins
# ---------------------------------------------------------------------------

class FichierErreur(Exception):
    """Un fichier ne peut pas être lu ou utilisé."""


def racine_travail():
    racine = Path(outils.DOSSIER_TRAVAIL)
    racine.mkdir(parents=True, exist_ok=True)
    return racine.resolve()


def type_fichier(chemin):
    ext = Path(chemin).suffix.lower()
    if ext in EXT_IMAGES:
        return "image"
    if ext in EXT_AUDIO:
        return "audio"
    if ext in EXT_TEXTE:
        return "texte"
    return "fichier"


def resoudre_fichier(nom):
    """Transforme un nom relatif en chemin DANS l'espace de travail, ou lève FichierErreur."""
    racine = racine_travail()
    chemin = (racine / nom).resolve()
    if racine not in chemin.parents or not chemin.is_file():
        raise FichierErreur("Fichier introuvable : " + str(nom))
    return chemin


def info_fichier(chemin, origine=None):
    """Description d'un fichier, telle qu'envoyée à la page."""
    racine = racine_travail()
    chemin = Path(chemin).resolve()
    nom = chemin.relative_to(racine).as_posix()
    if origine is None:
        origine = "utilisateur" if nom.startswith(SOUS_DOSSIER_RECUS + "/") else "crix"
    genre = type_fichier(chemin)
    info = {
        "nom": nom,
        "taille": chemin.stat().st_size,
        "genre": genre,
        "origine": origine,
        "url": "/files/" + quote(nom),
    }
    info["rendu"] = chemin.suffix.lower() in {".html", ".htm"}
    if genre == "texte":
        try:
            info["apercu"] = chemin.read_text(encoding="utf-8", errors="replace")[:600]
        except OSError:
            pass
    return info


def lister_fichiers():
    racine = racine_travail()
    chemins = [p for p in racine.rglob("*") if p.is_file() and not p.name.startswith(".")]
    chemins.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [info_fichier(p) for p in chemins[:200]]


def lire_texte_fichier(chemin):
    """Extrait le texte d'un fichier texte, .docx ou .pdf (tronqué si trop long)."""
    ext = chemin.suffix.lower()
    if ext in EXT_TEXTE:
        brut = chemin.read_bytes()
        try:
            texte = brut.decode("utf-8-sig")
        except UnicodeDecodeError:
            texte = brut.decode("cp1252", errors="replace")
    elif ext == ".docx":
        try:
            with zipfile.ZipFile(chemin) as archive:
                xml = archive.read("word/document.xml").decode("utf-8", errors="replace")
        except (zipfile.BadZipFile, KeyError):
            raise FichierErreur("Ce fichier .docx est illisible.")
        xml = re.sub(r"</w:p>", "\n", xml)
        texte = unescape(re.sub(r"<[^>]+>", "", xml))
    elif ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            raise FichierErreur("Pour lire les PDF, installe pypdf : pip install pypdf")
        try:
            texte = "\n".join((page.extract_text() or "") for page in PdfReader(str(chemin)).pages)
        except Exception as erreur:
            raise FichierErreur("PDF illisible : " + str(erreur))
        if not texte.strip():
            raise FichierErreur("Ce PDF ne contient pas de texte (scan ?). Joins-le plutôt comme image.")
    else:
        raise FichierErreur("Type de fichier non pris en charge : " + ext)

    texte = texte.strip()
    if len(texte) > MAX_CARACTERES_DOCUMENT:
        texte = texte[:MAX_CARACTERES_DOCUMENT] + "\n[... document tronqué]"
    return texte


def extraire_zip(chemin):
    """
    Décompresse une archive reçue dans _recus/<nom>_contenu/ SANS rien de dangereux :
    pas de chemin qui sort du dossier (« ../ »), pas de fichiers cachés ni de programmes (.exe...),
    et des limites de nombre et de taille. Renvoie (dossier relatif, [fichiers relatifs], nombre d'ignorés).
    """
    chemin = Path(chemin)
    racine = racine_travail()
    dossier = chemin.parent / (chemin.stem + "_contenu")
    compteur = 1
    while dossier.exists():
        dossier = chemin.parent / (chemin.stem + "_contenu-" + str(compteur))
        compteur += 1
    ecrits, ignores, total = [], 0, 0
    try:
        archive = zipfile.ZipFile(chemin)
    except zipfile.BadZipFile:
        raise FichierErreur("Cette archive zip est illisible ou abîmée.")
    with archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            morceaux = [m for m in info.filename.replace("\\", "/").split("/") if m not in ("", ".")]
            if (not morceaux or ".." in morceaux or ":" in morceaux[0] or any(m.startswith(".") for m in morceaux)
                    or Path(morceaux[-1]).suffix.lower() in outils.EXTENSIONS_INTERDITES or info.flag_bits & 0x1):
                ignores += 1
                continue
            if len(ecrits) >= MAX_FICHIERS_ZIP or total + info.file_size > MAX_OCTETS_ZIP:
                ignores += 1
                continue
            propres = [re.sub(r"[^\w.\- ()]", "_", m)[:80] or "_" for m in morceaux]
            destination = dossier.joinpath(*propres)
            if dossier.resolve() not in destination.resolve().parents:
                ignores += 1
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            ecrit = 0
            with archive.open(info) as entree, open(destination, "wb") as sortie:
                while True:
                    bloc = entree.read(65536)
                    if not bloc:
                        break
                    ecrit += len(bloc)
                    if ecrit > info.file_size + 1024 or total + ecrit > MAX_OCTETS_ZIP:
                        break
                    sortie.write(bloc)
            if ecrit > info.file_size + 1024 or total + ecrit > MAX_OCTETS_ZIP:
                destination.unlink(missing_ok=True)
                ignores += 1
                continue
            total += ecrit
            ecrits.append(destination.relative_to(racine).as_posix())
    S.zips[chemin.resolve()] = dossier.resolve()
    return dossier.relative_to(racine).as_posix(), ecrits, ignores


def nom_envoi_sur(nom_demande):
    """Nettoie le nom d'un fichier envoyé et choisit un nom libre dans le dossier 'recus'."""
    nom = Path(str(nom_demande).replace("\\", "/")).name
    nom = re.sub(r"[^\w.\- ()]", "_", nom).strip(" .") or "fichier"
    ext = Path(nom).suffix.lower()
    if ext not in EXT_ACCEPTEES:
        raise FichierErreur("Type de fichier non accepté (" + (ext or "sans extension") + ").")
    dossier = racine_travail() / SOUS_DOSSIER_RECUS
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / nom
    compteur = 1
    while chemin.exists():
        chemin = dossier / (Path(nom).stem + "-" + str(compteur) + ext)
        compteur += 1
    return chemin


# Quand un outil produit un fichier, on prévient la page.
outils.sur_nouveau_fichier(lambda chemin: bus.publier(type="fichier", **info_fichier(chemin, "crix")))


def ouvrir_fichier_page(nom_relatif, texte=None, tache=None):
    """Demande à la page d'ouvrir une fenêtre d'aperçu pour ce fichier (rendu d'une page web, image, texte...).
    `texte` : contenu à montrer pour un .docx/.pdf (la page ne sait pas lire ces formats)."""
    try:
        info = info_fichier(resoudre_fichier(nom_relatif), "crix")
    except FichierErreur:
        return
    if texte and info["genre"] == "fichier":
        info["apercu"] = texte[:6000]
        info["apercu_texte"] = True
    if tache:
        info["tache"] = tache
    bus.publier(type="fichier_ouvrir", **info)


def publier_galerie(titre, elements, sources=None):
    """Envoie à la page une galerie d'images (déjà enregistrées dans _web/) avec leur source."""
    images = []
    for e in elements:
        try:
            info = info_fichier(resoudre_fichier(e["nom"]), "crix")
        except FichierErreur:
            continue
        images.append({"nom": e["nom"], "url": info["url"], "titre": e.get("titre", ""), "extrait": e.get("extrait", ""),
                       "lien": e.get("lien", ""), "licence": e.get("licence", "")})
    chips = [{"nom": str(c.get("nom", ""))[:40], "titre": str(c.get("titre", ""))[:120], "lien": c.get("lien", "")}
             for c in (sources or []) if str(c.get("lien", "")).startswith("https://")][:12]
    if images or chips:
        bus.publier(type="galerie", titre=titre, images=images, sources=chips)


def ordre_fenetres(action, cible):
    bus.publier(type="fenetres", action=action, cible=cible)


def etat_projets():
    return {"type": "projets", "actif": projets.actif(), "liste": projets.lister()}


def publier_projets():
    bus.publier(**etat_projets())


def publier_fichiers():
    bus.publier(type="fichiers_maj", fichiers=lister_fichiers())


# ---------------------------------------------------------------------------
# 4. Confirmations (boutons de la page, ou « oui / non » à la voix)
# ---------------------------------------------------------------------------

def confirmer(question):
    identifiant = secrets.token_hex(4)
    attente = threading.Event()
    resultat = {"ok": False}
    with S.verrou_confirmations:
        S.confirmations[identifiant] = (attente, resultat)

    bus.publier(type="confirmation", id=identifiant, question=question)

    fil_voix = None
    arret_micro = threading.Event()
    if S.voix_actif and S.voix_module is not None and S.parleur is not None and hasattr(S.voix_module, "ecouter"):
        def ecouter_reponse():
            try:
                S.parleur.attendre()
                S.voix_module.parler(question)
                reponse = ecouter_micro(S.voix_module, arret_micro)
                if not attente.is_set():
                    resultat["ok"] = est_oui(reponse)
            except Exception:
                pass
            attente.set()
        fil_voix = threading.Thread(target=ecouter_reponse, daemon=True)
        fil_voix.start()

    attente.wait(timeout=120)  # sans réponse en 2 minutes : refusé
    arret_micro.set()          # si tu as répondu avec les boutons, on coupe l'écoute du micro
    ok = bool(resultat["ok"])
    with S.verrou_confirmations:
        S.confirmations.pop(identifiant, None)
    bus.publier(type="confirmation_close", id=identifiant, ok=ok)
    if fil_voix is not None:
        fil_voix.join(timeout=12)
    return ok


def repondre_confirmation(identifiant, ok):
    with S.verrou_confirmations:
        element = S.confirmations.get(identifiant)
    if element is None:
        return False
    attente, resultat = element
    resultat["ok"] = bool(ok)
    attente.set()
    return True


# ---------------------------------------------------------------------------
# 5. Traiter un message (texte ou voix) : le cœur de Crix
# ---------------------------------------------------------------------------

def _court(valeur, limite=300):
    texte = valeur if isinstance(valeur, str) else json.dumps(valeur, ensure_ascii=False)
    return texte if len(texte) <= limite else texte[:limite] + "…"


def decrire_archive(chemin):
    """Texte donné au modèle pour une archive : la liste des fichiers + le début de quelques fichiers texte."""
    dossier = S.zips.get(Path(chemin).resolve())
    if dossier is None or not dossier.is_dir():
        raise FichierErreur("Cette archive n'a pas été décompressée : renvoie-la.")
    racine = racine_travail()
    fichiers = sorted(p for p in dossier.rglob("*") if p.is_file())
    liste = "\n".join("- " + p.relative_to(dossier).as_posix() for p in fichiers[:80])
    texte = "--- Archive " + Path(chemin).name + " : " + str(len(fichiers)) + " fichier(s) ---\n" + liste
    if len(fichiers) > 80:
        texte += "\n[... " + str(len(fichiers) - 80) + " autres fichiers]"
    extraits = 0
    for p in fichiers:
        if extraits >= 5 or p.suffix.lower() not in EXT_TEXTE:
            continue
        try:
            debut = lire_texte_fichier(p)[:1200]
        except FichierErreur:
            continue
        texte += "\n\n--- Début de " + p.relative_to(dossier).as_posix() + " ---\n" + debut
        extraits += 1
    return texte + "\n--- Fin de l'archive ---"


def preparer_tour(texte, noms_fichiers):
    """
    Prépare la demande : renvoie (consigne pour le modèle, trace pour l'historique,
    images en base64, infos des fichiers joints).
    Le contenu des documents n'est donné au modèle que pour CE tour ; l'historique ne garde
    qu'une référence (sinon la conversation deviendrait trop lourde pour un PC sans GPU).
    """
    images, blocs, infos = [], [], []
    for nom in noms_fichiers:
        chemin = resoudre_fichier(nom)
        infos.append(info_fichier(chemin))
        S.dernier_fichier = chemin
        ext = chemin.suffix.lower()
        if ext in EXT_IMAGES:
            images.append(base64.b64encode(chemin.read_bytes()).decode("ascii"))
            S.derniere_image = images[-1]
        elif ext == ".zip":
            blocs.append(decrire_archive(chemin))
        elif ext in EXT_TABLEURS:
            try:
                import rapport
                colonnes, lignes = rapport.lire_tableau(chemin)
                blocs.append("--- Début du tableau " + chemin.name + " ---\n" + rapport.resume_texte(chemin.name, colonnes, lignes)
                             + "\n" + "\n".join(" ; ".join(l) for l in [colonnes] + lignes[:30]) + "\n--- Fin du tableau ---")
            except Exception as erreur:
                raise FichierErreur("Je n'arrive pas à lire " + chemin.name + " : " + str(erreur))
        elif ext in EXT_TEXTE or ext in EXT_DOCUMENTS:
            contenu_doc = lire_texte_fichier(chemin)
            S.dernier_document = (chemin.name, contenu_doc)       # pour « crée le site à partir de ce document »
            blocs.append("--- Début du fichier " + chemin.name + " ---\n" + contenu_doc + "\n--- Fin du fichier " + chemin.name + " ---")
        else:
            raise FichierErreur("Je ne sais pas lire ce type de fichier : " + chemin.name)

    if texte.strip():
        consigne = texte.strip()
    elif images:
        consigne = "Décris cette image en détail et explique ce qu'elle montre."
    else:
        consigne = "Résume ce document et indique les points importants."

    if images:
        consigne = "Réponds en français. " + consigne
    trace = consigne if not noms_fichiers else (
        consigne + " [Fichiers joints : " + ", ".join(noms_fichiers) + "]")
    consigne_modele = consigne + ("\n\n" + "\n\n".join(blocs) if blocs else "")
    return consigne_modele, trace, images, infos


def _contexte_commandes():
    """Les « branchements » de commandes.py vers la page : confirmations, états, fenêtres."""
    def etat(nom):
        definir_etat(nom)

    def morceau_creation(donnee):
        bus.publier(type="creation", **donnee)

    return commandes.Contexte(confirmer=confirmer, etat=etat, morceau_creation=morceau_creation,
                              ouvrir_fichier=ouvrir_fichier_page, projets_changes=publier_projets,
                              fichiers_changes=publier_fichiers, fenetres=ordre_fenetres,
                              fichier_recent=lambda: S.dernier_fichier, document_recent=lambda: S.dernier_document, tache=lancer_tache, galerie=publier_galerie,
                              conversation_effacee=lambda: (S.conversation.clear(), bus.publier(type="conversation_effacee")),
                              annuler_taches=annuler_taches, voix=commander_voix, image_recente=lambda: S.derniere_image, voix_etat=lambda: S.voix_actif)


# ---------------------------------------------------------------------------
# 4b. Tâches de fond : plusieurs demandes en même temps, une fenêtre par tâche
# ---------------------------------------------------------------------------
# Les commandes rapides (heure, Wi-Fi, fenêtres, applications, rangement...) sont immédiates.
# Les créations (qui font travailler le modèle) partent en arrière-plan ; comme le PC n'a pas de GPU,
# le modèle ne fait qu'un calcul à la fois : les tâches suivantes attendent leur tour (« en attente »).

_taches = {"numero": 0, "actives": 0, "verrou": threading.Lock(), "liste": {}}      # liste : id -> {"titre", "annule"}


def annuler_taches():
    """Demande l'arrêt de toutes les tâches en cours (elles s'arrêtent au prochain morceau écrit). Renvoie les titres."""
    with _taches["verrou"]:
        actives = list(_taches["liste"].values())
    for t in actives:
        t["annule"].set()
    return [t["titre"] for t in actives]


def lancer_tache(titre, travail):
    with _taches["verrou"]:
        _taches["numero"] += 1
        _taches["actives"] += 1
        identifiant = "t" + str(_taches["numero"])
    bus.publier(type="tache", id=identifiant, titre=titre, etat="attente" if cerveau.modele_occupe() else "cours")
    debut = {"fait": False}
    annule = threading.Event()
    with _taches["verrou"]:
        _taches["liste"][identifiant] = {"titre": titre, "annule": annule}

    def morceau(donnee):
        if annule.is_set():
            raise cerveau.Annule("tâche annulée")
        if "texte" in donnee and not debut["fait"]:
            debut["fait"] = True
            bus.publier(type="tache", id=identifiant, titre=titre, etat="cours")
        bus.publier(type="creation", tache=identifiant, **donnee)

    base = _contexte_commandes()
    contexte = commandes.Contexte(
        confirmer=confirmer, etat=lambda nom: definir_etat(nom), morceau_creation=morceau,
        ouvrir_fichier=lambda nom, texte=None: ouvrir_fichier_page(nom, texte, tache=identifiant),
        projets_changes=base.projets_changes, fichiers_changes=base.fichiers_changes, fenetres=base.fenetres, voix_etat=base.voix_etat)

    def courir():
        try:
            reponse, reussi = travail(contexte)
        except Exception as erreur:   # une tâche qui plante ne doit jamais arrêter Crix
            reponse, reussi = "La tâche « " + titre + " » a échoué : " + str(erreur)[:200], False
        if annule.is_set():
            reponse, reussi = "La tâche « " + titre + " » est annulée : rien n'a été enregistré.", False
        with _taches["verrou"]:
            _taches["liste"].pop(identifiant, None)
            _taches["actives"] -= 1
            reste = _taches["actives"]
        bus.publier(type="tache", id=identifiant, titre=titre, etat="fini" if reussi else "echec")
        bus.publier(type="tache_fin", id=identifiant, titre=titre, texte=reponse, reussi=bool(reussi))
        S.conversation.append({"role": "assistant", "content": reponse})
        memoire.ajouter_historique("Crix : " + reponse)
        if reste == 0 and not S.verrou.locked():
            definir_etat("repos")

    threading.Thread(target=courir, daemon=True).start()
    return identifiant


def _options_reponse(texte):
    """Ce que l'utilisateur a demandé explicitement : une salutation, un lien (sinon on les retire de la réponse)."""
    n = intentions.normaliser(texte)
    return {"salutation_demandee": bool(re.search(r"\b(?:bonjour|salut|bonsoir|coucou|hello|presente toi|qui es tu)\b", n)),
            "lien_demande": bool(re.search(r"\b(?:lien|liens|url|adresse du site|site officiel)\b", n))}


def traiter_message(texte, noms_fichiers=None, source="texte"):
    """
    Étapes : (1) fichiers joints -> analyse ; (2) sinon le CODE reconnaît-il un ordre ? (heure, fichier,
    appli, Wi-Fi...) -> il l'exécute et répond lui-même ; (3) sinon, simple conversation : le modèle répond,
    puis sa réponse est nettoyée (outils fantômes, faux « j'ai créé », fautes courantes).
    """
    noms_fichiers = noms_fichiers or []
    with S.verrou:
        S.generation += 1
        try:
            consigne_modele, trace, images, infos = preparer_tour(texte, noms_fichiers)
        except FichierErreur as erreur:
            bus.publier(type="erreur", texte=str(erreur))
            definir_etat("repos")
            return

        masque = extras.attend_code()      # Crix verrouillé ou en attente d'un code : le message n'est ni affiché ni gardé
        bus.publier(type="message_utilisateur", texte="••••••" if masque else texte.strip(), source=source, fichiers=infos)
        vocal = S.voix_actif and S.parleur is not None
        decoupeur = phrases.DecoupeurMots() if vocal else None   # chaque MOT est lu dès qu'il s'écrit
        premier_morceau = [True]

        definir_etat("analyse" if noms_fichiers else "reflexion")
        bus.publier(type="debut_reponse", mode="fenetre" if noms_fichiers else "auto")

        def quand_morceau(morceau):
            if not morceau:
                return
            if premier_morceau[0]:
                premier_morceau[0] = False
                definir_etat("reponse")
            bus.publier(type="morceau", texte=morceau)
            if decoupeur is not None:
                for mot in decoupeur.ajouter(morceau):
                    S.parleur.ajouter(mot)

        action_faite = bool(noms_fichiers)
        try:
            creation_image = bool(images) and (intentions.analyser(texte) or {}).get("type") == "creer_fichier"   # « crée le formulaire identique à cette image »
            if images and not creation_image:
                brut = cerveau.analyser_images(consigne_modele, images, quand_morceau)
                reponse = corriger.nettoyer_reponse(brut, action_faite=True, **_options_reponse(texte))
            else:
                tableur = next((resoudre_fichier(n) for n in noms_fichiers if Path(n).suffix.lower() in (".csv", ".xlsx", ".xlsm")), None)
                if tableur is not None and re.search(r"\b(?:rapport|tableau de bord|dashboard|graphique|statistiques?)\b", intentions.normaliser(texte)):
                    reponse, fait = commandes.faire_rapport(tableur, _contexte_commandes())      # « fais un rapport » avec un CSV/Excel joint
                else:
                    reponse, fait = (None, False) if (noms_fichiers and not creation_image) else commandes.traiter(texte, _contexte_commandes())
                if reponse is not None:
                    # Réponse écrite par le code : affichée mot par mot, et lue.
                    action_faite = fait
                    for mot in re.findall(r"\S+\s*", reponse):
                        quand_morceau(mot)
                else:
                    tour = S.conversation + [{"role": "user", "content": consigne_modele}]
                    extras.apprendre(texte)       # « j'habite à Douala » : retenu sans qu'on le demande (sujets sensibles exclus)
                    brut = cerveau.demander_ia(tour, quand_morceau=quand_morceau, profil=memoire.resume_profil() or None)
                    reponse = corriger.nettoyer_reponse(brut, action_faite=bool(noms_fichiers), **_options_reponse(texte))
        except cerveau.CerveauErreur as erreur:
            bus.publier(type="erreur", texte=str(erreur))
            bus.publier(type="fin_reponse", texte="", erreur=True)
            definir_etat("repos")
            return
        except Exception as erreur:  # une erreur inattendue ne doit pas arrêter le serveur
            bus.publier(type="erreur", texte="Erreur inattendue : " + str(erreur))
            bus.publier(type="fin_reponse", texte="", erreur=True)
            definir_etat("repos")
            return

        if decoupeur is not None:
            reste = decoupeur.reste()
            if reste:
                S.parleur.ajouter(reste)

        if extras.message_secret() or masque:
            trace = "[message confidentiel]"
        if S.conversation or reponse:       # (la conversation a pu être vidée par « efface l'historique » : on ne réécrit pas l'ordre d'effacement)
            effacement = bool(re.search(r"historique est effacé|mémoire est entièrement", reponse or ""))
            if not effacement:
                S.conversation.append({"role": "user", "content": trace})
                S.conversation.append({"role": "assistant", "content": reponse})
                memoire.ajouter_historique("Toi : " + trace)
                memoire.ajouter_historique("Crix : " + reponse)

        bus.publier(type="fin_reponse", texte=reponse)

        if vocal:
            S.parleur.attendre()
            if S.parleur.erreur is not None:
                bus.publier(type="erreur", texte="La voix a échoué : " + str(S.parleur.erreur))
                S.parleur.erreur = None
                desactiver_voix()
        definir_etat("repos")


# ---------------------------------------------------------------------------
# 5b. Réveil de Crix et routines planifiées
# ---------------------------------------------------------------------------

REVEIL_DEMANDE = "--reveil" in sys.argv    # lancé par le démarrage de Windows
_reveil = {"fait": False}


def faire_reveil():
    """Une seule fois par lancement : Crix salue, fait le point, tente de se reconnecter à un réseau connu."""
    if _reveil["fait"] or not reglages.lire()["reveil"]:
        return
    _reveil["fait"] = True
    time.sleep(1.0)   # laisse la page finir de se connecter
    with S.verrou:
        definir_etat("reflexion")
        try:
            lignes, _ = commandes.reveil()
        except Exception as erreur:   # le réveil ne doit jamais empêcher Crix de fonctionner
            lignes = ["Bonjour, je suis réveillé. (Le point de départ a échoué : " + str(erreur)[:120] + ")"]
        texte = "\n".join(lignes)
        bus.publier(type="debut_reponse", mode="fenetre")
        for mot in re.findall(r"\S+\s*", texte):
            bus.publier(type="morceau", texte=mot)
        bus.publier(type="fin_reponse", texte=texte)
        memoire.ajouter_historique("Crix : " + texte)
        if reglages.lire()["reveil_voix"] and S.voix_actif and S.parleur is not None:
            S.parleur.ajouter(lignes[0] + " " + lignes[1])
            S.parleur.attendre()
        definir_etat("repos")


def signaler(texte):
    """Message spontané de Crix (rappel, rendez-vous, alerte) : il s'ajoute à la conversation sans couper une réponse en cours."""
    bus.publier(type="reponse_rapide", texte="⏰ " + texte)
    memoire.ajouter_historique("Crix : " + texte)
    if S.voix_actif and S.parleur is not None:
        try:
            S.parleur.ajouter(texte)
        except Exception:
            pass


def planificateur():
    """Chaque minute : une routine programmée à cette heure est PROPOSÉE (elle demande toujours ton accord)."""
    derniere = [None]
    while True:
        time.sleep(20)
        maintenant = datetime.now()
        cle = maintenant.strftime("%Y-%m-%d %H:%M")
        if derniere[0] == cle:
            continue
        derniere[0] = cle
        try:
            textes = organisation.a_signaler(maintenant)
            if reglages.lire()["alertes_systeme"]:
                textes += operations.alertes_a_signaler()
            for texte in textes:
                signaler(texte)
        except Exception:
            pass                              # un rappel raté ne doit jamais gêner Crix
        for nom in routines.a_lancer_maintenant(maintenant):
            threading.Thread(target=lancer_routine_planifiee, args=(nom,), daemon=True).start()


def surveiller_connexion_une_fois(precedent):
    """
    Compare l'état d'internet à celui de la dernière vérification. Quand internet REVIENT, Crix le signale et
    s'actualise (quelques titres). Renvoie le nouvel état connu (None = ne rien changer, Crix était occupé).
    """
    reg = reglages.lire()
    if not reg["surveillance_wifi"]:
        return precedent
    actuel = actions.internet_disponible()
    if precedent is False and actuel is True:
        if not S.verrou.acquire(blocking=False):
            return precedent                  # Crix répond à quelqu'un : on réessaiera à la prochaine vérification
        try:
            lignes = ["Internet est de retour. Je peux de nouveau chercher sur le web."]
            if reg["web"] and reg["reveil_actus"]:
                lignes += commandes.actualites_courtes()
            texte = "\n".join(lignes)
            bus.publier(type="debut_reponse", mode="fenetre" if len(lignes) > 1 else "auto")
            for mot in re.findall(r"\S+\s*", texte):
                bus.publier(type="morceau", texte=mot)
            bus.publier(type="fin_reponse", texte=texte)
        finally:
            S.verrou.release()
    return actuel


def surveillant_connexion():
    precedent = None
    while True:
        time.sleep(25)
        try:
            precedent = surveiller_connexion_une_fois(precedent)
        except Exception:
            pass                              # la surveillance ne doit jamais gêner Crix


def lancer_routine_planifiee(nom):
    with S.verrou:
        definir_etat("reflexion")
        reponse, _ = commandes.lancer_routine(nom, _contexte_commandes(), automatique=True)
        bus.publier(type="debut_reponse", mode="auto")
        bus.publier(type="fin_reponse", texte=reponse or "")
        definir_etat("repos")


# Ordres qui ne demandent aucun calcul du modèle : ils sont exécutés TOUT DE SUITE, même si Crix est occupé à répondre,
# à écrire un fichier ou à dessiner une image.
RAPIDES = {"heure", "date", "salutation", "capacite", "capacites", "ouvrir_application", "application_inconnue", "fermer_fenetres",
           "ranger_fenetres", "wifi_etat", "wifi_lister", "wifi_connus", "wifi_connecter", "wifi_deconnecter", "wifi_reconnecter",
           "batterie", "projet_actuel", "internet_etat", "lister_projets", "lister_fichiers", "lister_routines", "demarrage_etat",
           "ouvrir_dossier", "retenir_nom", "demander_nom", "aucune_action", "non_supporte", "ouvrir_projet", "fermer_projet",
           "calcul", "temperature", "memoire_retenir", "memoire_voir", "memoire_oublier", "config_voir", "config_changer", "stats", "au_revoir",
           "site_ouvrir", "app_fermer", "apps_ouvertes", "volume", "dossier_ouvrir_pc", "dossier_lister", "etat_pc", "capture_ecran",
           "fichier_chercher", "fichier_ouvrir_resultat", "fichier_ouvrir_pc", "pc_verrouiller", "pc_annuler_extinction", "tache_annuler", "stop", "reafficher_galerie",
           "app_placer", "apps_installees", "pc_annuler", "annuler_rangement", "site_lancer", "site_arreter", "reseau_diagnostic",
           "tache_ajouter", "taches_voir", "tache_changer", "rappel_creer", "rappels_voir", "evenement_supprimer", "agenda_ajouter", "agenda_voir",
           "note_ajouter", "notes_voir", "budget_ajouter", "budget_bilan", "veille_ajouter", "veille_retirer", "profil_changer", "profil_voir",
           "consigne_ajouter", "consignes_voir", "alias_definir", "alias_voir", "alias_retirer", "voix_activer", "voix_desactiver", "plan_creer", "plan_annuler", "quiz_reponses", "modes_liste", "sauvegarde_creer",
           "sauvegardes_voir", "sauvegarde_restaurer", "systeme_verifier", "doublons_chercher", "doublons_nettoyer", "gros_fichiers",
           "corbeille_restaurer", "fichier_dupliquer", "mode_lancer", "dossier_ranger", "fichier_copier", "fichier_deplacer", "script_executer",
           "voix_diagnostic", "secu_mdp_force", "secu_mdp_generer", "secu_fichier_hash", "secu_url_analyser", "secu_pc_diagnostic"}


def repondre_vite(texte, source):
    """Réponse immédiate pendant qu'un autre travail est en cours : elle s'ajoute à la conversation sans toucher au flux en cours."""
    bus.publier(type="message_utilisateur", texte=texte.strip(), source=source, fichiers=[], rapide=True)
    try:
        reponse, _ = commandes.traiter(texte, _contexte_commandes())
    except Exception as erreur:
        reponse = "Erreur inattendue : " + str(erreur)[:150]
    reponse = reponse or "D'accord."
    S.conversation.append({"role": "user", "content": texte.strip()})
    S.conversation.append({"role": "assistant", "content": reponse})
    memoire.ajouter_historique("Toi : " + texte.strip())
    memoire.ajouter_historique("Crix : " + reponse)
    bus.publier(type="reponse_rapide", texte=reponse)


def lancer_message(texte, noms_fichiers, source="texte"):
    if S.verrou.locked() and not noms_fichiers and not extras.attend_code():
        intention = intentions.analyser(texte)
        ordres = intentions.decouper(texte)
        if intention is not None and (intention["type"] in RAPIDES) and (not ordres or all(
                (intentions.analyser(o) or {}).get("type") in RAPIDES for o in ordres)):
            threading.Thread(target=repondre_vite, args=(texte, source), daemon=True).start()
            return
    threading.Thread(target=traiter_message, args=(texte, noms_fichiers, source), daemon=True).start()


def effacer_conversation():
    with S.verrou:
        S.conversation.clear()
    bus.publier(type="conversation_effacee")


# ---------------------------------------------------------------------------
# 6. Mode vocal : activé / désactivé depuis la page
# ---------------------------------------------------------------------------

def ecouter_micro(voix, annuler):
    """Écoute une phrase ; `annuler` permet d'interrompre tout de suite (voix.py récent)."""
    try:
        return voix.ecouter(annuler=annuler)
    except TypeError:          # ancienne version de voix.py, sans « annuler »
        return voix.ecouter()


def boucle_voix(session):
    voix = S.voix_module
    while S.voix_actif and S.voix_session == session:
        if S.verrou.locked():          # Crix est en train de répondre : on n'écoute pas (il s'entendrait)
            time.sleep(0.2)
            continue
        generation = S.generation
        definir_etat("ecoute")
        try:
            texte = ecouter_micro(voix, S.annuler_ecoute)
        except Exception as erreur:
            bus.publier(type="erreur", texte="Micro : " + str(erreur))
            desactiver_voix()
            return
        if not (S.voix_actif and S.voix_session == session):
            break
        if generation != S.generation or not texte.strip():
            continue                    # rien compris, ou une réponse tapée a eu lieu entre-temps
        if est_quitter(texte):
            bus.publier(type="message_utilisateur", texte=texte.strip(), source="voix", fichiers=[])
            desactiver_voix()
            break
        traiter_message(texte, [], source="voix")
    if S.voix_session == session:
        definir_etat("repos")


def commander_voix(actif):
    """Appelé par « passe en vocal » / « passe en mode texte »."""
    try:
        (activer_voix if actif else desactiver_voix)()
        return True
    except Exception:
        return False


def activer_voix():
    if S.voix_actif or S.voix_chargement:
        return
    S.voix_chargement = True
    bus.publier(type="voix", etat="chargement")

    def preparer():
        try:
            import voix
            voix.preparer()
            S.voix_module = voix
            S.parleur = phrases.Parleur(voix.parler)
            S.voix_session += 1
            S.annuler_ecoute = threading.Event()
            S.voix_actif = True
            bus.publier(type="voix", etat="actif")
            threading.Thread(target=boucle_voix, args=(S.voix_session,), daemon=True).start()
        except Exception as erreur:
            # Repli : Crix PARLE quand même avec la voix de Windows, même si le micro / la reconnaissance ne sont pas disponibles
            try:
                import parole
                if parole.disponible():
                    S.voix_module = parole
                    S.parleur = phrases.Parleur(parole.parler)
                    S.voix_session += 1
                    S.annuler_ecoute = threading.Event()
                    S.voix_actif = True
                    bus.publier(type="voix", etat="actif")
                    detail = ("il manque le module « " + str(erreur.name) + " »") if isinstance(erreur, ModuleNotFoundError) else " ".join(str(erreur).split())[:160]
                    bus.publier(type="info", texte="Je parle maintenant avec la voix de Windows. L'écoute au micro n'est pas disponible (" + detail
                                + "). Pour l'activer : pip install -r requirements.txt")
                    return
            except Exception:
                pass
            S.voix_actif = False
            bus.publier(type="voix", etat="inactif")
            if isinstance(erreur, ModuleNotFoundError):
                texte = ("Impossible d'activer la voix : il manque le module Python « " + str(erreur.name)
                         + " ». Dans un terminal, tape : pip install -r requirements.txt")
            else:
                texte = "Impossible d'activer la voix : " + " ".join(str(erreur).split())[:300]
            bus.publier(type="erreur", texte=texte)
        finally:
            S.voix_chargement = False

    threading.Thread(target=preparer, daemon=True).start()


def desactiver_voix():
    S.voix_actif = False
    S.annuler_ecoute.set()
    S.voix_session += 1
    bus.publier(type="voix", etat="inactif")
    definir_etat("repos")


# ---------------------------------------------------------------------------
# 7. Le serveur HTTP
# ---------------------------------------------------------------------------

def _etat_initial():
    if not _reveil["fait"]:
        threading.Thread(target=faire_reveil, daemon=True).start()
    return {
        "type": "init",
        "voix": S.voix_actif,
        "fichiers": lister_fichiers(),
        "conversation": S.conversation[-40:],
        "occupe": S.verrou.locked(),
        "projets": etat_projets(),
    }


class Gestionnaire(BaseHTTPRequestHandler):
    port = PORT  # remplacé à la création du serveur

    def log_message(self, *args):
        pass  # console silencieuse

    # --- sécurité -----------------------------------------------------------

    def _hotes_autorises(self):
        return {"127.0.0.1:%d" % self.port, "localhost:%d" % self.port}

    def _verifier(self, besoin_jeton=True):
        """Refuse les requêtes qui ne viennent pas de la page de Crix elle-même."""
        if self.headers.get("Host", "") not in self._hotes_autorises():
            self._json(403, {"ok": False, "erreur": "hôte refusé"})
            return False
        origine = self.headers.get("Origin")
        if origine is not None and origine.replace("http://", "") not in self._hotes_autorises():
            self._json(403, {"ok": False, "erreur": "origine refusée"})
            return False
        if besoin_jeton:
            fourni = self.headers.get("X-Crix-Token") or parse_qs(urlparse(self.path).query).get("t", [""])[0]
            if not secrets.compare_digest(fourni, JETON):
                self._json(403, {"ok": False, "erreur": "jeton invalide"})
                return False
        return True

    # --- réponses -----------------------------------------------------------

    def _json(self, code, objet):
        donnees = json.dumps(objet, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(donnees)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(donnees)

    def _corps_json(self):
        longueur = int(self.headers.get("Content-Length") or 0)
        if longueur > 1_000_000:
            return {}
        try:
            return json.loads(self.rfile.read(longueur) or b"{}")
        except json.JSONDecodeError:
            return {}

    # --- GET ----------------------------------------------------------------

    def do_GET(self):
        chemin = urlparse(self.path).path
        if chemin == "/":
            if not self._verifier(besoin_jeton=False):
                return
            page = PAGE.read_text(encoding="utf-8").replace("__CRIX_TOKEN__", JETON)
            donnees = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(donnees)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(donnees)
        elif chemin == "/api/events":
            if self._verifier():
                self._flux_evenements()
        elif chemin == "/api/fichiers":
            if self._verifier():
                self._json(200, {"fichiers": lister_fichiers()})
        elif chemin == "/api/projets":
            if self._verifier():
                self._json(200, etat_projets())
        elif chemin.startswith("/apercu/"):
            self._servir_apercu(chemin[len("/apercu/"):])
        elif chemin.startswith("/files/"):
            if self._verifier():
                self._servir_fichier(unquote(chemin[len("/files/"):]))
        else:
            self._json(404, {"ok": False, "erreur": "introuvable"})

    def _flux_evenements(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        file = bus.abonner()
        try:
            self._ecrire_evenement(_etat_initial())
            while True:
                try:
                    evenement = file.get(timeout=15)
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    continue
                self._ecrire_evenement(evenement)
        except OSError:
            pass  # la page a été fermée
        finally:
            bus.desabonner(file)

    def _ecrire_evenement(self, evenement):
        ligne = "data: " + json.dumps(evenement, ensure_ascii=False) + "\n\n"
        self.wfile.write(ligne.encode("utf-8"))
        self.wfile.flush()

    def _servir_fichier(self, nom):
        try:
            chemin = resoudre_fichier(nom)
        except FichierErreur:
            self._json(404, {"ok": False, "erreur": "fichier introuvable"})
            return
        genre_mime = mimetypes.guess_type(chemin.name)[0] or "application/octet-stream"
        if chemin.suffix.lower() in {".html", ".htm", ".xml", ".js", ".css"}:
            genre_mime = "text/plain"  # jamais exécuté comme une page web
        if genre_mime.startswith("text/"):
            genre_mime += "; charset=utf-8"
        donnees = chemin.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", genre_mime)
        self.send_header("Content-Length", str(len(donnees)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "sandbox; default-src 'none'; style-src 'unsafe-inline'")
        if parse_qs(urlparse(self.path).query).get("dl"):
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(chemin.name))
        self.end_headers()
        self.wfile.write(donnees)

    def _servir_apercu(self, reste):
        """
        Affiche une page créée par Crix COMME DANS UN NAVIGATEUR (HTML + CSS + JavaScript).
        Adresse : /apercu/<jeton>/<chemin du fichier>. Le jeton est dans le chemin pour que les liens
        relatifs (style.css, image.png) fonctionnent. La page est « bac à sable » : elle ne peut pas
        parler à Crix, ni au réseau, ni sortir de son cadre.
        """
        jeton, _, nom = reste.partition("/")
        if not self._verifier(besoin_jeton=False):
            return
        if not secrets.compare_digest(unquote(jeton), JETON):
            self._json(403, {"ok": False, "erreur": "jeton invalide"})
            return
        try:
            chemin = resoudre_fichier(unquote(nom))
        except FichierErreur:
            self._json(404, {"ok": False, "erreur": "fichier introuvable"})
            return
        if SOUS_DOSSIER_RECUS in chemin.relative_to(racine_travail()).parts[:1]:
            self._json(403, {"ok": False, "erreur": "fichier reçu : aperçu refusé"})
            return
        autorises = {".html": "text/html", ".htm": "text/html", ".css": "text/css", ".js": "text/javascript",
                     ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
                     ".webp": "image/webp", ".txt": "text/plain", ".md": "text/plain", ".json": "application/json"}
        genre_mime = autorises.get(chemin.suffix.lower())
        if genre_mime is None:
            self._json(415, {"ok": False, "erreur": "type non affichable"})
            return
        if genre_mime.startswith("text/") or genre_mime == "application/json":
            genre_mime += "; charset=utf-8"
        donnees = chemin.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", genre_mime)
        self.send_header("Content-Length", str(len(donnees)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "sandbox allow-scripts; default-src 'none'; style-src 'unsafe-inline' 'self'; "
                         "script-src 'unsafe-inline' 'self'; img-src data: 'self'; font-src data:; "
                         "connect-src 'none'; form-action 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(donnees)

    # --- POST ---------------------------------------------------------------

    def do_POST(self):
        if not self._verifier():
            return
        chemin = urlparse(self.path).path

        if chemin == "/api/message":
            corps = self._corps_json()
            texte = str(corps.get("texte", ""))
            fichiers = [str(n) for n in corps.get("fichiers", []) if isinstance(n, str)][:12]
            if not texte.strip() and not fichiers:
                self._json(400, {"ok": False, "erreur": "message vide"})
                return
            lancer_message(texte, fichiers)
            self._json(200, {"ok": True})

        elif chemin == "/api/confirmation":
            corps = self._corps_json()
            ok = repondre_confirmation(str(corps.get("id", "")), bool(corps.get("ok")))
            self._json(200, {"ok": ok})

        elif chemin == "/api/voix":
            if bool(self._corps_json().get("actif")):
                activer_voix()
            else:
                desactiver_voix()
            self._json(200, {"ok": True})

        elif chemin == "/api/projet":
            corps = self._corps_json()
            action = str(corps.get("action", ""))
            try:
                if action == "creer":
                    nom, nouveau = projets.creer(str(corps.get("nom", "")))
                elif action == "ouvrir":
                    if projets.ouvrir(str(corps.get("nom", ""))) is None:
                        raise ValueError("Projet introuvable.")
                elif action == "fermer":
                    projets.fermer()
                else:
                    raise ValueError("Action inconnue.")
            except ValueError as erreur:
                self._json(400, {"ok": False, "erreur": str(erreur)})
                return
            publier_projets()
            self._json(200, {"ok": True, **etat_projets()})

        elif chemin == "/api/effacer":
            effacer_conversation()
            self._json(200, {"ok": True})

        elif chemin == "/api/upload":
            self._recevoir_fichier()

        else:
            self._json(404, {"ok": False, "erreur": "introuvable"})

    def _recevoir_fichier(self):
        longueur = int(self.headers.get("Content-Length") or 0)
        if longueur <= 0 or longueur > TAILLE_MAX_ENVOI:
            self._json(413, {"ok": False, "erreur": "fichier vide ou supérieur à 25 Mo"})
            return
        nom_demande = parse_qs(urlparse(self.path).query).get("nom", ["fichier"])[0]
        try:
            destination = nom_envoi_sur(nom_demande)
        except FichierErreur as erreur:
            self._json(415, {"ok": False, "erreur": str(erreur)})
            return
        restant = longueur
        with open(destination, "wb") as sortie:
            while restant > 0:
                bloc = self.rfile.read(min(65536, restant))
                if not bloc:
                    break
                sortie.write(bloc)
                restant -= len(bloc)
        if restant > 0:
            destination.unlink(missing_ok=True)
            self._json(400, {"ok": False, "erreur": "envoi interrompu"})
            return
        reponse = {"ok": True, "fichier": info_fichier(destination, "utilisateur")}
        if destination.suffix.lower() == ".zip":
            try:
                dossier, ecrits, ignores = extraire_zip(destination)
            except FichierErreur as erreur:
                destination.unlink(missing_ok=True)
                self._json(415, {"ok": False, "erreur": str(erreur)})
                return
            reponse.update(dossier=dossier, extraits=len(ecrits), ignores=ignores)
            publier_fichiers()
        self._json(200, reponse)


def creer_serveur(port=PORT):
    class Serveur(ThreadingHTTPServer):
        daemon_threads = True

    serveur = Serveur(("127.0.0.1", port), Gestionnaire)  # 127.0.0.1 = ton PC uniquement
    Gestionnaire.port = serveur.server_address[1]
    return serveur


def main():
    try:
        serveur = creer_serveur(PORT)
    except OSError:
        print("Le port %d est déjà utilisé (Crix est peut-être déjà lancé dans une autre fenêtre)." % PORT)
        return
    S.conversation[:] = memoire.recharger_conversation()    # Crix reprend la conversation là où elle s'était arrêtée
    url = "http://127.0.0.1:%d/" % PORT
    print("Crix est prêt : " + url)
    threading.Thread(target=planificateur, daemon=True).start()
    threading.Thread(target=surveillant_connexion, daemon=True).start()

    import fenetre
    if fenetre.disponible():
        # Fenêtre indépendante (sans navigateur) : le serveur tourne en arrière-plan, la fenêtre au premier plan.
        print("(ferme la fenêtre de Crix pour l'arrêter)")
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
        try:
            fenetre.lancer(url, sur_fermeture=serveur.shutdown)
        finally:
            serveur.server_close()
        print("À bientôt !")
        return

    # Repli : pywebview n'est pas installé -> Crix s'ouvre dans le navigateur, comme avant.
    print("(Ctrl+C pour arrêter)")
    print("Astuce : pip install pywebview pour que Crix ait sa propre fenêtre, sans navigateur.")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("\nÀ bientôt !")
    finally:
        serveur.server_close()


if __name__ == "__main__":
    main()
