"""
Module Outils de Crix : ce que Crix peut FAIRE (et pas seulement dire).

IDÉE : un « outil » est une simple fonction Python. On la signale avec @outil(...)
et Crix peut alors la proposer au modèle (llama3.2), qui décide de l'appeler ou non.

Pour ajouter un outil plus tard : écris une fonction, mets @outil(...) au-dessus.
C'est tout, le reste est automatique.

SÉCURITÉ (cahier des charges, section 6 : moindre privilège) :
  - Crix ne crée des fichiers que dans un seul dossier (DOSSIER_TRAVAIL).
  - Crix ne lance que les applications de la liste APPLICATIONS_AUTORISEES.
  - Les actions qui modifient quelque chose (sensible=True) demandent ta confirmation.
"""

import os
import unicodedata
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# 1. Le registre (la liste de tous les outils)
# ---------------------------------------------------------------------------

OUTILS = {}  # nom de l'outil -> ses informations


def _normaliser(texte):
    """Minuscules et sans accents : « Crée » et « cree » deviennent identiques."""
    decompose = unicodedata.normalize("NFD", str(texte).lower())
    return "".join(c for c in decompose if unicodedata.category(c) != "Mn")


def outil(description, parametres=None, sensible=False, confirmation=None, declencheurs=None):
    """
    Marque une fonction comme outil de Crix.

    declencheurs : quand proposer cet outil au modèle. Liste de groupes de mots ;
                   l'outil n'est proposé que si ta phrase contient AU MOINS UN mot
                   de CHAQUE groupe. Exemple : [["crée", "écris"], ["fichier", "note"]]
                   Hors de ces cas, le modèle ne voit même pas l'outil : il ne peut pas
                   l'utiliser « sans que tu l'aies demandé ».

    description  : phrase qui explique au modèle à quoi sert l'outil
    parametres   : dict {nom: description} des informations dont l'outil a besoin
    sensible     : True = Crix demande ta confirmation avant d'agir
    confirmation : question posée à voix haute / à l'écran, par exemple
                   "Je crée le fichier {nom_fichier}, d'accord ?"
    """
    parametres = parametres or {}

    def enregistrer(fonction):
        OUTILS[fonction.__name__] = {
            "fonction": fonction,
            "sensible": sensible,
            "confirmation": confirmation,
            "declencheurs": None if declencheurs is None else
                            [[_normaliser(mot) for mot in groupe] for groupe in declencheurs],
            # Format que comprend Ollama pour appeler des outils
            "schema": {
                "type": "function",
                "function": {
                    "name": fonction.__name__,
                    "description": description,
                    "parameters": {
                        "type": "object",
                        "properties": {
                            nom: {"type": "string", "description": desc}
                            for nom, desc in parametres.items()
                        },
                        "required": list(parametres),
                    },
                },
            },
        }
        return fonction

    return enregistrer


def _propose(infos, message):
    """Cet outil est-il pertinent pour cette phrase ?"""
    groupes = infos["declencheurs"]
    if groupes is None:
        return True
    texte = _normaliser(message or "")
    return all(any(mot in texte for mot in groupe) for groupe in groupes)


def schemas(message=None):
    """
    La liste des outils à donner au modèle.
    Avec `message` (ce que tu viens de dire) : seulement les outils pertinents,
    souvent aucun. Sans `message` : tous les outils.
    """
    return [infos["schema"] for infos in OUTILS.values()
            if message is None or _propose(infos, message)]


def executer(nom, arguments, confirmer=None):
    """
    Exécute l'outil `nom` avec `arguments` (un dictionnaire).
    Renvoie TOUJOURS du texte : il est redonné au modèle, qui s'en sert
    pour formuler sa réponse.

    `confirmer` est une fonction(question) -> True/False fournie par crix.py.
    """
    if nom not in OUTILS:
        return "Erreur : l'outil '" + str(nom) + "' n'existe pas."

    infos = OUTILS[nom]
    if not isinstance(arguments, dict):
        arguments = {}

    # Garde-fou : une action sensible demande toujours l'accord de l'utilisateur.
    if infos["sensible"]:
        question = None
        if infos["confirmation"]:
            try:
                question = infos["confirmation"].format(**arguments)
            except (KeyError, IndexError):
                question = None
        if question is None:
            question = "Je veux utiliser l'outil " + nom + ". Tu es d'accord ?"

        if confirmer is None or not confirmer(question):
            return "L'utilisateur a refusé cette action. Elle n'a pas été faite."

    try:
        return str(infos["fonction"](**arguments))
    except TypeError:
        return "Erreur : le modèle a donné de mauvais arguments pour '" + nom + "'."
    except Exception as erreur:
        # Un outil qui plante ne doit JAMAIS faire planter Crix.
        return "Erreur pendant l'exécution de '" + nom + "' : " + str(erreur)


# ---------------------------------------------------------------------------
# 2. Réglages de sécurité (à modifier selon tes besoins)
# ---------------------------------------------------------------------------

# Crix ne peut créer des fichiers QUE dans ce dossier.
DOSSIER_TRAVAIL = Path.home() / "Crix" / "espace_de_travail"

# Crix ne peut lancer QUE ces applications.
# À gauche : le nom que tu dis. À droite : la commande Windows.
# Pour en ajouter une, copie une ligne. Exemple : "chrome": "chrome.exe"
APPLICATIONS_AUTORISEES = {
    "calculatrice": "calc.exe",
    "bloc-notes": "notepad.exe",
    "explorateur": "explorer.exe",
    "paint": "mspaint.exe",
    "gestionnaire des tâches": "taskmgr.exe",
    "paramètres": "ms-settings:",
    "chrome": "chrome.exe",
    "edge": "msedge.exe",
    "firefox": "firefox.exe",
    "word": "winword.exe",
    "excel": "excel.exe",
    "powerpoint": "powerpnt.exe",
    "telegram": "tg://",
    "whatsapp": "whatsapp:",
    "appareil photo": "microsoft.windows.camera:",
}

# Tes propres applications : crée le fichier applications_perso.json à côté de serveur.py, par exemple
#   {"spotify": "spotify.exe", "vs code": "code"}
# (à gauche le nom que tu dis, à droite la commande Windows). Crix ne lance QUE cette liste.
FICHIER_APPLICATIONS_PERSO = Path(__file__).resolve().parent / "applications_perso.json"


def charger_applications_perso():
    """Ajoute à la liste autorisée les applications du fichier applications_perso.json (s'il existe)."""
    try:
        import json
        donnees = json.loads(FICHIER_APPLICATIONS_PERSO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    ajoutees = 0
    if isinstance(donnees, dict):
        for nom, commande in donnees.items():
            if isinstance(nom, str) and isinstance(commande, str) and nom.strip() \
                    and len(commande) < 200 and not any(c in commande for c in '|&;<>"`\n'):
                APPLICATIONS_AUTORISEES[nom.strip().lower()] = commande.strip()
                ajoutees += 1
    return ajoutees

# Autres façons de nommer la même application (le modèle ne dit pas toujours le même mot).
NOMS_ALTERNATIFS = {
    "calculator": "calculatrice",
    "calcul": "calculatrice",
    "notepad": "bloc-notes",
    "bloc notes": "bloc-notes",
    "blocnotes": "bloc-notes",
    "explorateur de fichiers": "explorateur",
    "fichiers": "explorateur",
    "task manager": "gestionnaire des tâches",
    "gestionnaire de tâches": "gestionnaire des tâches",
    "settings": "paramètres",
    "parametres": "paramètres",
    "google chrome": "chrome",
    "navigateur": "chrome",
    "microsoft edge": "edge",
    "mozilla firefox": "firefox",
    "microsoft word": "word",
    "microsoft excel": "excel",
    "microsoft powerpoint": "powerpoint",
}


charger_applications_perso()


def _trouver_application(nom):
    """Renvoie la commande de l'application demandée, ou None si elle n'est pas autorisée."""
    nom = nom.lower().strip()
    nom = NOMS_ALTERNATIFS.get(nom, nom)
    return APPLICATIONS_AUTORISEES.get(nom)


# Les fichiers que tu envoies à Crix pour analyse sont rangés ici (séparés de ceux qu'il crée).
DOSSIER_RECUS_NOM = "_recus"

# Crix ne crée jamais de fichiers qui se lancent tout seuls (programmes, scripts système...).
EXTENSIONS_INTERDITES = {
    ".exe", ".cmd", ".com", ".msi", ".scr", ".vbs", ".vbe",
    ".lnk", ".dll", ".jar", ".reg", ".hta", ".wsf",
}
# Scripts Windows que Crix peut ÉCRIRE (sur ta demande et avec ton accord) mais ne lance JAMAIS lui-même.
EXTENSIONS_SCRIPTS_SENSIBLES = {".bat", ".ps1"}

# Fonctions appelées chaque fois que Crix crée un fichier (l'interface s'en sert pour l'afficher).
OBSERVATEURS_FICHIERS = []


# L'interface s'inscrit ici pour être prévenue dès qu'un fichier apparaît
# (créé par un outil, plus tard : image générée, son...).
_ECOUTEURS_FICHIERS = []


def sur_nouveau_fichier(fonction):
    """Enregistre une fonction(chemin) appelée à chaque nouveau fichier produit par Crix."""
    _ECOUTEURS_FICHIERS.append(fonction)


def signaler_fichier(chemin):
    """À appeler dans un outil dès qu'il produit un fichier : l'interface l'affichera."""
    for fonction in list(_ECOUTEURS_FICHIERS) + list(OBSERVATEURS_FICHIERS):
        try:
            fonction(Path(chemin))
        except Exception:
            pass  # l'affichage ne doit jamais faire échouer l'outil


def _chemin_sur(nom_fichier, ecriture=True):
    """
    Renvoie le chemin du fichier DANS le dossier de travail, ou refuse.
    ecriture=False (lecture seule) : le dossier des fichiers reçus est alors accessible.
    """
    DOSSIER_TRAVAIL.mkdir(parents=True, exist_ok=True)
    racine = DOSSIER_TRAVAIL.resolve()
    chemin = (racine / nom_fichier).resolve()
    # Si le chemin sort du dossier de travail (ex. "../../autre"), on refuse.
    if racine not in chemin.parents:
        raise ValueError("chemin refusé : en dehors de l'espace de travail de Crix.")
    if ecriture:
        if chemin.suffix.lower() in EXTENSIONS_INTERDITES:
            raise ValueError("type de fichier refusé : Crix ne crée pas de programmes ni de scripts système.")
        if DOSSIER_RECUS_NOM in chemin.relative_to(racine).parts[:1]:
            raise ValueError("chemin refusé : ce dossier est réservé aux fichiers que tu envoies.")
    return chemin


# ---------------------------------------------------------------------------
# 3. Fonctions utilisées par Crix (commandes.py) et « outils » du registre
# ---------------------------------------------------------------------------
# NOTE : depuis la version 3, le modèle d'IA ne reçoit plus d'outils (il se trompait trop).
# C'est commandes.py qui décide des actions à partir de ta phrase (intentions.py).
# Le registre @outil ci-dessous reste disponible pour de futurs essais avec un modèle plus gros.


def ecrire_fichier_sur(nom_relatif, contenu):
    """
    Écrit un fichier dans l'espace de travail SANS jamais écraser un fichier existant
    (ajoute -1, -2... au nom si besoin). Prévient l'interface. Renvoie le chemin créé.
    """
    chemin = _chemin_sur(nom_relatif)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    final, compteur = chemin, 1
    while final.exists():
        final = chemin.with_name(chemin.stem + "-" + str(compteur) + chemin.suffix)
        compteur += 1
    final.write_text(contenu, encoding="utf-8")
    signaler_fichier(final)
    return final


def ecrire_octets_sur(nom_relatif, octets):
    """Écrit un fichier binaire dans l'espace de travail sans jamais écraser. N'envoie pas de signal (l'appelant s'en charge)."""
    chemin = _chemin_sur(nom_relatif)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    final, compteur = chemin, 1
    while final.exists():
        final = chemin.with_name(chemin.stem + "-" + str(compteur) + chemin.suffix)
        compteur += 1
    final.write_bytes(octets)
    return final


def enregistrer_image_sur(nom_relatif, image):
    """Enregistre une image PIL (PNG) dans l'espace de travail, sans jamais écraser. Renvoie le chemin créé."""
    chemin = _chemin_sur(nom_relatif)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    final, compteur = chemin, 1
    while final.exists():
        final = chemin.with_name(chemin.stem + "-" + str(compteur) + chemin.suffix)
        compteur += 1
    image.save(final, format="PNG")
    signaler_fichier(final)
    return final


def ecrire_document_sur(nom_relatif, contenu):
    """Comme ecrire_fichier_sur, mais fabrique un vrai .docx ou .pdf à partir du texte (voir documents.py)."""
    import documents
    chemin = _chemin_sur(nom_relatif)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    final, compteur = chemin, 1
    while final.exists():
        final = chemin.with_name(chemin.stem + "-" + str(compteur) + chemin.suffix)
        compteur += 1
    if final.suffix.lower() == ".docx":
        documents.ecrire_docx(final, contenu)
    else:
        documents.ecrire_pdf(final, contenu)
    signaler_fichier(final)
    return final


def copier_fichier_sur(source, nom_relatif):
    """Copie exacte d'un fichier DANS l'espace de travail, sans jamais écraser (-1, -2...). Renvoie le chemin créé."""
    import shutil
    from pathlib import Path as _P
    source = _P(source)
    if not source.is_file():
        raise ValueError("fichier source introuvable.")
    if _P(nom_relatif).suffix.lower() in EXTENSIONS_INTERDITES:
        raise ValueError("ce type de fichier est interdit.")
    chemin = _chemin_sur(nom_relatif)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    final, compteur = chemin, 1
    while final.exists():
        final = chemin.with_name(chemin.stem + "-" + str(compteur) + chemin.suffix)
        compteur += 1
    shutil.copyfile(source, final)
    signaler_fichier(final)
    return final


def creer_archive(dossier_relatif=""):
    """Crée une archive .zip du projet (ou de l'espace de travail) dans l'espace de travail. Renvoie le chemin."""
    import zipfile
    racine = DOSSIER_TRAVAIL.resolve()
    racine.mkdir(parents=True, exist_ok=True)
    source = (racine / dossier_relatif).resolve() if dossier_relatif else racine
    if source != racine and racine not in source.parents:
        raise ValueError("dossier refusé : en dehors de l'espace de travail de Crix.")
    if not source.is_dir():
        raise ValueError("dossier introuvable.")
    base = source.name if source != racine else "espace_de_travail"
    destination = racine / (base + ".zip")
    compteur = 1
    while destination.exists():
        destination = racine / (base + "-" + str(compteur) + ".zip")
        compteur += 1
    nombre = 0
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        for chemin in sorted(source.rglob("*")):
            relatif = chemin.relative_to(source)
            if (not chemin.is_file() or chemin == destination or chemin.suffix.lower() == ".zip"
                    or relatif.parts[0] == DOSSIER_RECUS_NOM or any(p.startswith(".") for p in relatif.parts)):
                continue
            archive.write(chemin, relatif.as_posix())
            nombre += 1
    if nombre == 0:
        destination.unlink(missing_ok=True)
        raise ValueError("il n'y a aucun fichier à archiver.")
    signaler_fichier(destination)
    return destination


def ouvrir_dossier(dossier_relatif=""):
    """Ouvre un dossier de l'espace de travail dans l'explorateur Windows."""
    racine = DOSSIER_TRAVAIL.resolve()
    racine.mkdir(parents=True, exist_ok=True)
    cible = (racine / dossier_relatif).resolve() if dossier_relatif else racine
    if cible != racine and racine not in cible.parents:
        raise ValueError("dossier refusé : en dehors de l'espace de travail de Crix.")
    if not cible.is_dir():
        raise ValueError("dossier introuvable.")
    if os.name == "nt":
        os.startfile(str(cible))
    return cible


def trouver_fichier(nom, prefixe=""):
    """Cherche un fichier par son nom dans l'espace de travail (d'abord le projet actif). Renvoie un chemin ou None."""
    racine = DOSSIER_TRAVAIL.resolve()
    if not racine.exists():
        return None
    nom = str(nom).replace("\\", "/").strip("/")
    essais = []
    if prefixe:
        essais.append(racine / prefixe / nom)
    essais.append(racine / nom)
    for essai in essais:
        try:
            essai = essai.resolve()
        except OSError:
            continue
        if racine in essai.parents and essai.is_file():
            return essai
    cible = Path(nom).name.lower()
    candidats = sorted((p for p in racine.rglob("*") if p.is_file() and p.name.lower() == cible),
                       key=lambda p: p.stat().st_mtime, reverse=True)
    return candidats[0] if candidats else None

def heure_actuelle():
    """Phrase donnant la date et l'heure. Le Cerveau la glisse dans chaque demande au modèle."""
    maintenant = datetime.now()
    jours = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
            "août", "septembre", "octobre", "novembre", "décembre"]
    return (
        "Nous sommes " + jours[maintenant.weekday()] + " " + str(maintenant.day) + " "
        + mois[maintenant.month - 1] + " " + str(maintenant.year)
        + ", il est " + maintenant.strftime("%H:%M") + "."
    )


@outil(
    "Crée un nouveau fichier texte dans l'espace de travail de Crix.",
    {"nom_fichier": "Nom du fichier, par exemple notes.txt",
     "contenu": "Texte à écrire dans le fichier"},
    sensible=True,
    confirmation="Je crée le fichier {nom_fichier}. Tu es d'accord ?",
    declencheurs=[["crée", "créer", "écris", "écrire", "génère", "générer", "rédige", "rédiger",
                   "sauvegarde", "enregistre", "enregistrer"],
                  ["fichier", ".txt", "document", "note"]],
)
def creer_fichier(nom_fichier, contenu):
    chemin = _chemin_sur(nom_fichier)
    if chemin.exists():
        return "Le fichier " + nom_fichier + " existe déjà : je ne l'écrase pas."
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(contenu, encoding="utf-8")
    signaler_fichier(chemin)
    return "Fichier créé : " + chemin.relative_to(DOSSIER_TRAVAIL.resolve()).as_posix() + " (dans l'espace de travail de Crix)."


@outil(
    "Ouvre une application autorisée sur le PC.",
    {"nom_application": "Nom de l'application parmi : " + ", ".join(APPLICATIONS_AUTORISEES)},
    sensible=True,
    confirmation="J'ouvre l'application {nom_application}. Tu es d'accord ?",
    declencheurs=[["ouvre", "ouvrir", "lance", "lancer", "démarre", "démarrer", "exécute"],
                  list(APPLICATIONS_AUTORISEES) + list(NOMS_ALTERNATIFS)
                  + ["application", "appli", "programme", "logiciel"]],
)
def ouvrir_application(nom_application):
    commande = _trouver_application(nom_application)
    if commande is None:
        return ("Application non autorisée. Choix possibles : "
                + ", ".join(APPLICATIONS_AUTORISEES) + ".")
    if os.name != "nt":
        return "(Test hors Windows) j'aurais lancé " + commande + "."
    os.startfile(commande)  # ouvre l'application comme un double-clic, sans passer par un shell
    return nom_application + " est ouvert."


@outil(
    "Liste les fichiers de l'espace de travail de Crix (fichiers créés par Crix et fichiers reçus).",
    declencheurs=[["liste", "lister", "quels", "quelles", "montre", "affiche", "voir", "existe"],
                  ["fichier", "fichiers", "document", "documents"]],
)
def lister_fichiers():
    racine = DOSSIER_TRAVAIL.resolve()
    if not racine.exists():
        return "L'espace de travail est vide."
    noms = sorted(
        p.relative_to(racine).as_posix() for p in racine.rglob("*") if p.is_file()
    )
    if not noms:
        return "L'espace de travail est vide."
    return "Fichiers : " + ", ".join(noms[:50])


@outil(
    "Lit le début d'un fichier texte de l'espace de travail de Crix.",
    {"nom_fichier": "Nom du fichier à lire, par exemple notes.txt"},
    declencheurs=[["lis", "lire", "lit", "contenu", "affiche", "montre", "ouvre", "résume", "analyse"],
                  ["fichier", ".txt", "document", "note"]],
)
def lire_fichier(nom_fichier):
    chemin = _chemin_sur(nom_fichier, ecriture=False)
    if not chemin.is_file():
        return "Fichier introuvable : " + nom_fichier
    texte = chemin.read_text(encoding="utf-8", errors="replace")
    if len(texte) > 3000:
        texte = texte[:3000] + "\n[... fichier tronqué]"
    return texte
