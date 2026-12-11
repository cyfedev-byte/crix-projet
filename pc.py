"""
Phase 2 - Exécution de tâches sur le PC (sécurisée).

Principes (cahier des charges, section 6) :
  - moindre privilège : Crix ne touche QUE tes dossiers personnels (Documents, Téléchargements, Bureau, Images, Musique, Vidéos)
    et son espace de travail ; jamais C:\\Windows, jamais les fichiers cachés ni les programmes ;
  - rien n'est supprimé : déplacer ou ranger se fait avec ton accord, sans écraser, avec un journal pour ANNULER ;
  - les applications fermées sont seulement celles que Crix connaît ; l'arrêt, le verrouillage et l'exécution d'un script
    demandent toujours ton accord explicite ;
  - jamais de shell : les commandes Windows sont lancées avec une liste d'arguments (pas de texte interprété).

Deux fonctions publiques : analyser(original, n) et executer(intention, ctx), comme extras.py.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.parse
from datetime import datetime
from pathlib import Path

import actions
import outils

JOURNAL_PC = Path.home() / "Crix" / "journal_pc.json"
_memoire = {"resultats": []}     # derniers fichiers trouvés : « ouvre le premier »

SITES = {
    "youtube": "https://www.youtube.com", "google": "https://www.google.com", "gmail": "https://mail.google.com",
    "facebook": "https://www.facebook.com", "instagram": "https://www.instagram.com", "twitter": "https://x.com",
    "tiktok": "https://www.tiktok.com", "linkedin": "https://www.linkedin.com", "github": "https://github.com",
    "wikipedia": "https://fr.wikipedia.org", "google maps": "https://maps.google.com", "maps": "https://maps.google.com",
    "netflix": "https://www.netflix.com", "amazon": "https://www.amazon.fr", "whatsapp web": "https://web.whatsapp.com",
    "telegram web": "https://web.telegram.org", "claude": "https://claude.ai", "chatgpt": "https://chatgpt.com",
    "google drive": "https://drive.google.com", "traducteur": "https://translate.google.com", "google traduction": "https://translate.google.com",
    "crunchyroll": "https://www.crunchyroll.com", "spotify web": "https://open.spotify.com", "outlook": "https://outlook.live.com",
    "google meet": "https://meet.google.com", "zoom": "https://zoom.us", "canva": "https://www.canva.com",
}

# Processus que Crix peut fermer (uniquement des applications connues, jamais un processus système)
PROCESSUS = {
    "calculatrice": ["CalculatorApp.exe", "calc.exe", "Calculator.exe"], "bloc-notes": ["notepad.exe"], "paint": ["mspaint.exe"],
    "chrome": ["chrome.exe"], "edge": ["msedge.exe"], "firefox": ["firefox.exe"], "word": ["WINWORD.EXE"],
    "excel": ["EXCEL.EXE"], "powerpoint": ["POWERPNT.EXE"], "telegram": ["Telegram.exe"], "whatsapp": ["WhatsApp.exe", "WhatsApp.Root.exe"],
    "gestionnaire des tâches": ["Taskmgr.exe"],
}

EXTENSIONS_NON_OUVRABLES = outils.EXTENSIONS_INTERDITES | {".bat", ".ps1", ".sh", ".py", ".js", ".msc", ".cpl"}

CATEGORIES_PC = {
    "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".heic"},
    "Vidéos": {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".webm"},
    "Musique": {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"},
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".odt", ".rtf", ".md", ".xls", ".xlsx", ".csv", ".ppt", ".pptx"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Programmes": {".exe", ".msi"},
}
DOSSIER_RANGE = "Rangé par Crix"


def _sans_accents(texte):
    return "".join(c for c in unicodedata.normalize("NFD", str(texte).lower()) if unicodedata.category(c) != "Mn")


# ---------------------------------------------------------------------------
# Dossiers autorisés
# ---------------------------------------------------------------------------

NOMS_DOSSIERS = {
    "telechargements": ["Downloads", "Téléchargements"], "telechargement": ["Downloads", "Téléchargements"], "downloads": ["Downloads"],
    "documents": ["Documents"], "bureau": ["Desktop", "Bureau"], "images": ["Pictures", "Images"], "photos": ["Pictures", "Images"],
    "musique": ["Music", "Musique"], "videos": ["Videos", "Vidéos"], "mes documents": ["Documents"],
}


def dossier_utilisateur(nom):
    """Chemin d'un dossier personnel connu (essaie aussi la version OneDrive), ou None s'il n'existe pas."""
    base = Path.home()
    for variante in NOMS_DOSSIERS.get(_sans_accents(nom).strip(), []):
        for racine in (base, base / "OneDrive"):
            chemin = racine / variante
            if chemin.is_dir():
                return chemin.resolve()
    return None


def zones_autorisees():
    zones = []
    for nom in ("documents", "telechargements", "bureau", "images", "musique", "videos"):
        z = dossier_utilisateur(nom)
        if z and z not in zones:
            zones.append(z)
    racine = outils.DOSSIER_TRAVAIL.resolve()
    if racine.is_dir():
        zones.append(racine)
    return zones


def _dans_zone(chemin):
    chemin = Path(chemin).resolve()
    return any(z == chemin or z in chemin.parents for z in zones_autorisees())


def _cache(chemin):
    return chemin.name.startswith(".") or chemin.name.lower() in {"desktop.ini", "thumbs.db"}


# ---------------------------------------------------------------------------
# Recherche de fichiers
# ---------------------------------------------------------------------------

def chercher_fichiers(requete, maximum=8, delai=8.0, dossier=None):
    """Cherche par nom (tous les mots, sans accents ni casse) dans les dossiers autorisés. Renvoie une liste de chemins."""
    mots = [m for m in re.findall(r"[a-z0-9]+", _sans_accents(requete)) if m not in {"le", "la", "les", "un", "une", "de", "du", "des", "fichier", "document"}]
    if not mots:
        return []
    zones = [dossier] if dossier else zones_autorisees()
    debut, trouves = time.time(), []
    for zone in zones:
        for racine, sous_dossiers, fichiers in os.walk(zone):
            sous_dossiers[:] = [d for d in sous_dossiers if not d.startswith(".")]
            if len(Path(racine).relative_to(zone).parts) >= 5 or time.time() - debut > delai:
                sous_dossiers[:] = []
            for nom in fichiers:
                if nom.startswith("."):
                    continue
                plat = _sans_accents(nom)
                if all(m in plat for m in mots):
                    trouves.append(Path(racine) / nom)
        if len(trouves) >= maximum * 3:
            break
    trouves.sort(key=lambda p: (len(p.name), -p.stat().st_mtime if p.exists() else 0))
    return trouves[:maximum]


# ---------------------------------------------------------------------------
# Journal des déplacements (pour annuler)
# ---------------------------------------------------------------------------

def _ecrire_journal(lignes):
    JOURNAL_PC.parent.mkdir(parents=True, exist_ok=True)
    JOURNAL_PC.write_text(json.dumps(lignes, ensure_ascii=False), encoding="utf-8")


def _libre(chemin):
    chemin = Path(chemin)
    compteur, essai = 1, chemin
    while essai.exists():
        essai = chemin.with_name(chemin.stem + "-" + str(compteur) + chemin.suffix)
        compteur += 1
    return essai


def deplacer(source, destination_dossier):
    """Déplace sans écraser. Renvoie le nouveau chemin. Vérifie que tout reste dans les zones autorisées."""
    source, destination_dossier = Path(source).resolve(), Path(destination_dossier).resolve()
    if not (_dans_zone(source) and _dans_zone(destination_dossier)):
        raise ValueError("ce dossier n'est pas dans mes zones autorisées (Documents, Téléchargements, Bureau, Images, Musique, Vidéos).")
    if source.suffix.lower() in outils.EXTENSIONS_INTERDITES and source.suffix.lower() not in (".exe", ".msi"):
        raise ValueError("je ne déplace pas ce type de fichier.")
    destination_dossier.mkdir(parents=True, exist_ok=True)
    cible = _libre(destination_dossier / source.name)
    shutil.move(str(source), str(cible))
    return cible


def plan_rangement_pc(dossier):
    """Prépare le rangement d'un dossier (fichiers à sa racine uniquement). Renvoie [(source, destination_dossier)]."""
    plan = []
    for chemin in sorted(Path(dossier).iterdir()):
        if not chemin.is_file() or _cache(chemin) or chemin.suffix.lower() == ".lnk":
            continue
        categorie = "Autres"
        for nom, extensions in CATEGORIES_PC.items():
            if chemin.suffix.lower() in extensions:
                categorie = nom
                break
        plan.append((chemin, Path(dossier) / DOSSIER_RANGE / categorie))
    return plan


def annuler_dernier():
    """Remet en place les fichiers du dernier déplacement / rangement du PC. Renvoie le nombre de fichiers remis."""
    try:
        journal = json.loads(JOURNAL_PC.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise actions.ActionErreur("Il n'y a aucun déplacement du PC à annuler.")
    remis = 0
    for ligne in reversed(journal):
        src, dst = Path(ligne["vers"]), Path(ligne["de"])
        if src.is_file() and _dans_zone(src) and _dans_zone(dst.parent):
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(_libre(dst)))
            remis += 1
    JOURNAL_PC.unlink(missing_ok=True)
    return remis


# ---------------------------------------------------------------------------
# Système : processus, volume, capture, état
# ---------------------------------------------------------------------------

def _windows():
    return os.name == "nt"


def _lancer(args, delai=20):
    """Lance une commande Windows SANS shell. Renvoie (code, texte)."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=delai, encoding="cp850", errors="replace")
        return r.returncode, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.SubprocessError) as erreur:
        return 1, str(erreur)


def applications_ouvertes():
    """Applications connues de Crix actuellement ouvertes."""
    if not _windows():
        return []
    code, sortie = _lancer(["tasklist", "/FO", "CSV", "/NH"])
    if code != 0:
        return []
    actifs = {ligne.split('","')[0].strip('"').lower() for ligne in sortie.splitlines() if ligne}
    return [nom for nom, exes in PROCESSUS.items() if any(e.lower() in actifs for e in exes)]


def fermer_application(nom):
    """Demande poliment à l'application de se fermer (sans forcer). Renvoie un message."""
    exes = PROCESSUS.get(nom)
    if not exes:
        return "Je ne sais pas fermer « " + nom + " » (je ne ferme que les applications que je connais)."
    if not _windows():
        return "(Test hors Windows) j'aurais fermé " + nom + "."
    fermees = 0
    for exe in exes:
        code, _ = _lancer(["taskkill", "/IM", exe])
        fermees += code == 0
    return ("J'ai demandé à « " + nom + " » de se fermer.") if fermees else "« " + nom + " » ne semble pas ouvert."


def regler_volume(action):
    """action : 'plus', 'moins' ou 'muet'. Touches multimédia de Windows (aucun risque)."""
    if not _windows():
        return False
    import ctypes
    touche = {"plus": 0xAF, "moins": 0xAE, "muet": 0xAD}[action]
    for _ in range(5 if action != "muet" else 1):
        ctypes.windll.user32.keybd_event(touche, 0, 0, 0)
        ctypes.windll.user32.keybd_event(touche, 0, 2, 0)
    return True


def capture_ecran():
    """Capture l'écran et l'enregistre dans l'espace de travail (captures/…). Renvoie le chemin relatif."""
    from io import BytesIO
    try:
        from PIL import ImageGrab
    except ImportError:
        raise actions.ActionErreur("Pour les captures d'écran il faut Pillow : pip install pillow")
    try:
        image = ImageGrab.grab()
    except Exception as erreur:
        raise actions.ActionErreur("La capture d'écran n'est pas possible ici (" + type(erreur).__name__ + ").")
    tampon = BytesIO()
    image.save(tampon, "PNG")
    nom = "captures/capture-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".png"
    chemin = outils.ecrire_octets_sur(nom, tampon.getvalue())
    return chemin.relative_to(outils.DOSSIER_TRAVAIL.resolve()).as_posix()


def etat_pc():
    """Résumé : mémoire, disque, processeur, batterie."""
    lignes = []
    try:
        if _windows():
            import ctypes

            class MEM(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("charge", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("libre", ctypes.c_ulonglong),
                            ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong), ("c", ctypes.c_ulonglong), ("d", ctypes.c_ulonglong)]
            m = MEM()
            m.l = ctypes.sizeof(MEM)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            total, libre = m.total, m.libre
        else:
            infos = {l.split(":")[0]: int(l.split()[1]) * 1024 for l in open("/proc/meminfo") if l.split()[1:2] and l.split()[1].isdigit()}
            total, libre = infos["MemTotal"], infos.get("MemAvailable", 0)
        lignes.append("Mémoire : %.1f Go utilisés sur %.1f Go." % ((total - libre) / 2**30, total / 2**30))
    except Exception:
        pass
    try:
        du = shutil.disk_usage(Path.home().anchor or "/")
        lignes.append("Disque : %.0f Go libres sur %.0f Go." % (du.free / 2**30, du.total / 2**30))
    except OSError:
        pass
    lignes.append("Processeur : " + str(os.cpu_count() or "?") + " cœurs.")
    try:
        b = actions.batterie()
        if b["pourcentage"] is not None:
            lignes.append("Batterie : " + str(b["pourcentage"]) + " %" + (" (sur secteur)." if b["branche"] else "."))
    except actions.ActionErreur:
        pass
    return lignes


def script_risques(chemin):
    """Mots dangereux repérés dans un script Python (pour les montrer avant d'obtenir ton accord)."""
    try:
        texte = Path(chemin).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    motifs = {"supprime des fichiers": r"os\.(?:remove|unlink|rmdir)|shutil\.rmtree|\.unlink\(", "lance d'autres programmes": r"subprocess|os\.system|os\.popen",
              "utilise le réseau": r"\bsocket\b|requests|urllib|http\.client", "exécute du texte comme du code": r"\beval\(|\bexec\(|__import__"}
    return [nom for nom, motif in motifs.items() if re.search(motif, texte)]


def executer_script(chemin, delai=30):
    """Lance un script .py de l'espace de travail (sans shell, durée limitée). Renvoie (code, sortie)."""
    try:
        r = subprocess.run([sys.executable, "-I", str(chemin)], capture_output=True, text=True, timeout=delai, cwd=str(Path(chemin).parent),
                           encoding="utf-8", errors="replace")
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "Le script a dépassé " + str(delai) + " secondes : je l'ai arrêté."
    except OSError as erreur:
        return 1, str(erreur)


# ---------------------------------------------------------------------------
# Applications installées (menu Démarrer) et placement des fenêtres sur les écrans
# ---------------------------------------------------------------------------

def _dossiers_menu_demarrer():
    dossiers = []
    for variable in ("APPDATA", "PROGRAMDATA"):
        base = os.environ.get(variable)
        if base:
            dossiers.append(Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    return [d for d in dossiers if d.is_dir()]


_cache_raccourcis = {"quand": 0.0, "liste": {}, "cles": ()}


def lister_raccourcis():
    """Raccourcis (.lnk) des applications installées : c'est la liste que Windows montre dans le menu Démarrer."""
    cles = tuple(str(d) for d in _dossiers_menu_demarrer())
    if cles == _cache_raccourcis["cles"] and time.time() - _cache_raccourcis["quand"] < 30:
        return _cache_raccourcis["liste"]
    trouves = {}
    for dossier in _dossiers_menu_demarrer():
        for lnk in dossier.rglob("*.lnk"):
            nom = lnk.stem
            if any(mot in nom.lower() for mot in ("uninstall", "désinstall", "desinstall", "readme", "license", "licence", "website", "site web", "help", "aide")):
                continue
            trouves.setdefault(nom.lower(), lnk)
    _cache_raccourcis.update(quand=time.time(), liste=trouves, cles=cles)
    return trouves


def trouver_raccourci(nom):
    """Meilleur raccourci du menu Démarrer pour le nom demandé (« discord », « vs code »…), ou None."""
    q = _sans_accents(nom).strip()
    if not q:
        return None
    meilleur, score_max = None, 0.0
    for cle, lnk in lister_raccourcis().items():
        stem = _sans_accents(cle)
        if q == stem:
            return lnk
        score = 0.0
        if q in stem:
            score = 2 + len(q) / len(stem)
        elif all(m in stem for m in q.split()):
            score = 1
        if score > score_max:
            meilleur, score_max = lnk, score
    return meilleur


def _raccourci_sur(lnk):
    """Un raccourci n'est lancé que s'il est bien dans le menu Démarrer (jamais un chemin libre)."""
    lnk = Path(lnk).resolve()
    return lnk.suffix.lower() == ".lnk" and any(d.resolve() in lnk.parents for d in _dossiers_menu_demarrer())


def _ecrans():
    """Écrans connectés : liste de (gauche, haut, droite, bas). Windows seulement."""
    if not _windows():
        return []
    import ctypes
    from ctypes import wintypes
    ecrans = []
    proc = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def rappel(hmon, hdc, lprc, lparam):
        r = lprc.contents
        ecrans.append((r.left, r.top, r.right, r.bottom))
        return 1
    ctypes.windll.user32.EnumDisplayMonitors(0, 0, proc(rappel), 0)
    return ecrans


def choisir_ecran(cible):
    """« gauche », « droite », « haut », « bas », « principal » ou un numéro -> rectangle d'écran, ou None."""
    ecrans = _ecrans()
    t = str(cible or "").strip().lower()
    if not ecrans:
        return None
    if t.isdigit():
        i = int(t) - 1
        return ecrans[i] if 0 <= i < len(ecrans) else None
    if t in ("gauche", "left"):
        return min(ecrans, key=lambda m: m[0])
    if t in ("droite", "droit", "right"):
        return max(ecrans, key=lambda m: m[2])
    if t in ("haut", "top"):
        return min(ecrans, key=lambda m: m[1])
    if t in ("bas", "bottom"):
        return max(ecrans, key=lambda m: m[3])
    for m in ecrans:
        if m[0] <= 0 < m[2] and m[1] <= 0 < m[3]:
            return m
    return ecrans[0]


def _fenetres_visibles():
    if not _windows():
        return {}
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    fenetres = {}
    proc = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HWND, wintypes.LPARAM)

    def rappel(hwnd, lparam):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                tampon = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, tampon, n + 1)
                fenetres[hwnd] = tampon.value
        return 1
    user32.EnumWindows(proc(rappel), 0)
    return fenetres


def _envoyer_sur_ecran(hwnd, ecran):
    import ctypes
    user32 = ctypes.windll.user32
    gauche, haut, droite, bas = ecran
    user32.ShowWindow(hwnd, 9)          # restaurer (une fenêtre agrandie ne se déplace pas)
    user32.MoveWindow(hwnd, gauche + 40, haut + 40, max(400, droite - gauche - 80), max(300, bas - haut - 80), True)
    user32.ShowWindow(hwnd, 3)          # puis agrandir sur ce nouvel écran
    user32.SetForegroundWindow(hwnd)


def placer_fenetre(nom, ecran, avant=None, delai=15.0):
    """
    Attend la fenêtre de l'application (nouvelle de préférence, sinon une fenêtre déjà ouverte dont le titre contient le nom)
    puis l'envoie sur l'écran demandé. Renvoie le titre de la fenêtre, ou None.
    """
    q = _sans_accents(nom)
    fin = time.time() + delai
    candidate = None
    while time.time() < fin:
        fenetres = _fenetres_visibles()
        nouvelles = {h: t for h, t in fenetres.items() if avant is None or h not in avant}
        for h, titre in (nouvelles if avant is not None else fenetres).items():
            if q in _sans_accents(titre):
                _envoyer_sur_ecran(h, ecran)
                return titre
        if nouvelles and avant is not None and candidate is None:
            candidate = max(nouvelles)
        if avant is None:
            break
        time.sleep(0.5)
    if candidate:
        titre = _fenetres_visibles().get(candidate, nom)
        _envoyer_sur_ecran(candidate, ecran)
        return titre
    return None


# ---------------------------------------------------------------------------
# Reconnaissance des phrases
# ---------------------------------------------------------------------------

_ORDINAUX = {"premier": 1, "1er": 1, "1": 1, "un": 1, "deuxieme": 2, "second": 2, "2": 2, "deux": 2, "troisieme": 3, "3": 3, "trois": 3,
             "quatrieme": 4, "4": 4, "cinquieme": 5, "5": 5, "dernier": -1}
_FICHIER_MOT = r"(?:fichiers?|documents?|photos?|images?|videos?|pdf|musiques?|chansons?|films?)"


def _nom_dossier(n):
    for cle in sorted(NOMS_DOSSIERS, key=len, reverse=True):
        if cle in ("telechargements", "telechargement", "downloads"):
            motif = r"\b" + cle + r"\b"
        else:   # mots courants (images, bureau…) : seulement s'ils désignent TON dossier
            motif = r"\b(?:mes|mon|ma|le dossier|du dossier|dossier|sur le|sur mon)\s+(?:dossier\s+)?" + cle + r"\b"
        if re.search(motif, n):
            return cle
    return None


def _app_connue(n):
    for cle in sorted(PROCESSUS, key=len, reverse=True):
        if re.search(r"\b" + re.escape(_sans_accents(cle)) + r"\b", n):
            return cle
    alt = {"calculator": "calculatrice", "notepad": "bloc-notes", "google chrome": "chrome", "microsoft edge": "edge", "task manager": "gestionnaire des tâches"}
    for cle, nom in alt.items():
        if cle in n:
            return nom
    return None


def analyser(original, n):
    """Reconnaît les tâches PC. Renvoie un dictionnaire ou None."""
    # --- Applications installées (menu Démarrer)
    if re.search(r"\b(?:quelles?|quels?|liste|montre|affiche)\b.*\b(?:applications?|applis?|programmes?|logiciels?)\b.*\b(?:installe\w*|disponibles?|sur (?:mon|ce) (?:pc|ordinateur))\b", n):
        return {"type": "apps_installees"}

    # --- Placer une application ou un site sur un écran : « ouvre Discord sur l'écran de gauche », « mets Chrome sur l'écran 2 »
    placer = re.match(r"^(?:peux tu |pourrais tu |s il te plait )?(ouvre|ouvrir|lance|lancer|mets|met|mettre|place|placer|deplace|deplacer|affiche|envoie)\s+(?:moi\s+)?(?:l |le |la |les |mon |ma |l application |l appli )?(.+?)\s+(?:sur|a|dans|vers)\s+(?:le |l |mon |ma |la |son |un )?(?:(?:ecran|moniteur)\s*(?:de |du |d )?\s*(gauche|droite|droit|haut|bas|principal|\d+|un|deux|trois|1er|2eme)|(premier|deuxieme|second|1er|2eme|autre)\s+(?:ecran|moniteur)|(?:ecran|moniteur) (?:principal|secondaire))\s*$", n)
    if placer:
        mot = (placer.group(3) or placer.group(4) or ("principal" if "principal" in n else "droite")).strip()
        ecran = {"un": "1", "1er": "1", "premier": "1", "deux": "2", "2eme": "2", "deuxieme": "2", "second": "2", "autre": "2", "trois": "3", "droit": "droite"}.get(mot, mot)
        return {"type": "app_placer", "nom": placer.group(2).strip(" ."), "ecran": ecran, "seulement_deplacer": placer.group(1) in ("mets", "met", "mettre", "place", "placer", "deplace", "deplacer", "envoie")}

    # --- Sites web
    if re.search(r"\b(?:ouvre|ouvrir|lance|lancer|va|aller|affiche|visite|visiter|emmene moi|vas)\b", n):
        recherche_yt = re.search(r"\b(?:ouvre|lance|va sur|vas sur)\s+youtube\s+(?:et\s+)?(?:cherche|recherche|mets?|joue)\s+(.+)$", n)
        if recherche_yt:
            return {"type": "site_ouvrir", "nom": "YouTube", "url": "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": recherche_yt.group(1)})}
        for cle in sorted(SITES, key=len, reverse=True):
            if re.search(r"\b" + re.escape(cle) + r"\b", n) and not re.search(r"\b(?:application|appli)\b", n):
                if cle in ("telegram web", "whatsapp web") or cle not in PROCESSUS:
                    return {"type": "site_ouvrir", "nom": cle.title() if len(cle) > 3 else cle.upper(), "url": SITES[cle]}
        domaine = re.search(r"\b(?:ouvre|ouvrir|va sur|vas sur|aller sur|visite|affiche)\s+(?:le site\s+|la page\s+)?(?:https?\s*:?\s*//)?((?:www\.)?[a-z0-9][a-z0-9\-]*(?:\.[a-z0-9\-]+)*\.(?:com|fr|cm|org|net|io|dev|info|app|co|edu|gov|africa|tv|me))\b(?:/\S*)?", n)
        if domaine:
            hote = domaine.group(1)
            return {"type": "site_ouvrir", "nom": hote, "url": "https://" + hote}
    youtube = re.search(r"\b(?:cherche|recherche|mets|met|joue|lance)\b\s+(?:moi\s+)?(?:des?\s+|la\s+|le\s+|une?\s+)?(?:musique\s+|video\s+|videos\s+|clip\s+|chanson\s+)?(?:de\s+|d\s+)?(.+?)\s+(?:sur|dans)\s+youtube\b", n)
    if youtube:
        return {"type": "site_ouvrir", "nom": "YouTube", "url": "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": youtube.group(1)})}

    # --- Fermer une application connue
    if re.search(r"\b(?:ferme|fermer|quitte|quitter|arrete|arreter|termine|stoppe)\b", n) and not re.search(r"\b(?:projet|fenetres?|conversation|toi)\b", n):
        app = _app_connue(n)
        if app:
            return {"type": "app_fermer", "nom": app}
    if re.search(r"\b(?:quelles?|quels?|liste|montre)\b.*\b(?:applications?|applis?|programmes?|logiciels?)\b.*\b(?:ouverts?|ouvertes?|lancees?|en cours|actives?)\b", n):
        return {"type": "apps_ouvertes"}

    # --- Volume
    if re.search(r"\b(?:volume|son)\b", n) or re.search(r"\b(?:mute|muet)\b", n):
        if re.search(r"\b(?:coupe|couper|mute|muet|silence|desactive)\b", n) or re.search(r"\b(?:remets?|reactive|rallume)\b.*\bson\b", n):
            return {"type": "volume", "action": "muet"}
        if re.search(r"\b(?:monte|monter|augmente|augmenter|plus fort|hausse|hausser|baisse pas)\b", n):
            return {"type": "volume", "action": "plus"}
        if re.search(r"\b(?:baisse|baisser|diminue|diminuer|moins fort|reduis|reduire)\b", n):
            return {"type": "volume", "action": "moins"}

    # --- Capture d'écran
    if re.search(r"\b(?:capture|screenshot|copie)\s*(?:d ecran|de l ecran|ecran)\b|\bprends?\b.*\bcapture\b|\bscreenshot\b|\bphoto de l ecran\b", n):
        return {"type": "capture_ecran"}

    # --- Verrouiller / éteindre le PC
    if re.search(r"\b(?:verrouille|verrouiller|bloque|bloquer)\b.*\b(?:pc|ordinateur|ecran|session|windows)\b", n):
        return {"type": "pc_verrouiller"}
    if re.search(r"\b(?:annule|annuler|stoppe)\b.*\b(?:extinction|arret|redemarrage)\b", n):
        return {"type": "pc_annuler_extinction"}
    if re.search(r"\b(?:eteins|eteindre|arrete|arreter|redemarre|redemarrer|reboot)\b.*\b(?:pc|ordinateur|machine|windows)\b", n):
        return {"type": "pc_eteindre", "redemarrer": bool(re.search(r"redemarr|reboot", n))}

    # --- État du PC
    if re.search(r"\b(?:etat|infos?|informations?|statut|sante|performances?)\b.*\b(?:du |de mon |de l )?(?:pc|ordinateur|systeme|machine)\b|\b(?:espace disque|memoire vive|ram)\b.*\b(?:libre|disponible|reste|restante|utilise)\b|\bcombien d espace\b", n):
        return {"type": "etat_pc"}

    # --- Dossiers personnels
    dossier = _nom_dossier(n)
    if dossier:
        if re.search(r"\b(?:annule|annuler)\b.*\b(?:rangement|deplacement)\b", n):
            return {"type": "pc_annuler"}
        if re.search(r"\b(?:range|ranger|trie|trier|organise|organiser|classe|classer|nettoie|nettoyer)\b", n):
            return {"type": "dossier_ranger", "dossier": dossier}
        if re.search(r"\b(?:ouvre|ouvrir|affiche|montre|va dans)\b", n) and not re.search(r"\b(?:liste|contenu|contient)\b", n):
            return {"type": "dossier_ouvrir_pc", "dossier": dossier}
        if re.search(r"\b(?:liste|lister|contenu|contient|contiennent|dedans|quels fichiers|quoi dans|montre le contenu)\b", n):
            return {"type": "dossier_lister", "dossier": dossier}
    if re.search(r"\b(?:annule|annuler)\b.*\b(?:dernier\s+)?(?:deplacement|rangement du pc|rangement de mes)\b", n):
        return {"type": "pc_annuler"}

    # --- Chercher un fichier sur le PC
    cherche = re.search(r"\b(?:cherche|chercher|trouve|trouver|retrouve|retrouver|localise|localiser|ou est|ou se trouve)\b\s*(?:moi\s+)?(?:le |la |les |mon |ma |mes |un |une |des |l )?" + _FICHIER_MOT + r"?\s*(?:qui s appelle |appele |nomme |intitule |de nom )?(.+?)(?:\s+(?:sur|dans) (?:mon pc|mon ordinateur|l ordinateur|le pc|mes documents|mes telechargements|le bureau|mon bureau|mes images)|$)", n)
    if cherche and re.search(r"\b" + _FICHIER_MOT + r"\b|\bsur mon pc\b|\bsur l ordinateur\b", n) and not re.search(r"\b(?:internet|web|en ligne|google|net)\b", n):
        return {"type": "fichier_chercher", "requete": cherche.group(1).strip(" .,;:?!")}
    ordinal = re.search(r"\bouvre\s+(?:le |la |l )?(premier|1er|deuxieme|second|troisieme|quatrieme|cinquieme|dernier)\b(?: resultat| fichier| document)?", n) \
        or re.search(r"\bouvre\s+(?:le |la )?(?:resultat|fichier|document)\s+(?:numero |n |n° )?(\d)\b", n)
    if ordinal and _memoire["resultats"]:
        return {"type": "fichier_ouvrir_resultat", "rang": _ORDINAUX.get(ordinal.group(1), 1)}
    ouvre_pc = re.search(r"\b(?:ouvre|ouvrir|lance)\b\s+(?:le |la |mon |ma |l )?" + _FICHIER_MOT + r"\s+(.+?)\s+(?:sur mon pc|de mon pc|dans mes \w+|dans mon \w+|du pc)\b", n)
    if ouvre_pc:
        return {"type": "fichier_ouvrir_pc", "requete": ouvre_pc.group(1).strip()}

    # --- Copier / déplacer un fichier vers un dossier personnel
    mouvement = re.search(r"\b(copie|copier|deplace|deplacer|transfere|transferer|mets|met|bouge)\b\s+(?:le |la |les |mon |ma |l )?" + _FICHIER_MOT + r"?\s*(.+?)\s+(?:dans|vers|sur|a)\s+(?:le dossier |mon dossier |mes |mon |le |la |l )?(\w+)\s*$", n)
    if mouvement and _sans_accents(mouvement.group(3)) in NOMS_DOSSIERS:
        verbe = "copier" if mouvement.group(1).startswith("copi") else "deplacer"
        if not re.search(r"\b(?:telegram|whatsapp|canal)\b", n):
            return {"type": "fichier_" + verbe, "requete": mouvement.group(2).strip(" ."), "destination": _sans_accents(mouvement.group(3))}

    # --- « ouvre Visual Studio Code » : une application installée (menu Démarrer) qui n'est pas dans ma liste habituelle
    ouvrir = re.match(r"^(?:peux tu |pourrais tu )?(?:ouvre|ouvrir|lance|lancer|demarre|demarrer)\s+(?:moi\s+)?(?:l application |l appli |le logiciel |le programme |le |la |l |les )?(.{2,40})$", n)
    if ouvrir and not outils._trouver_application(ouvrir.group(1).strip()):
        if trouver_raccourci(ouvrir.group(1).strip()) is not None:
            return {"type": "application_inconnue", "nom": ouvrir.group(1).strip()}

    # --- Exécuter un script de l'espace de travail
    script = re.search(r"\b(?:execute|executer|lance|lancer|fais tourner|demarre)\b\s+(?:le |mon |ce )?(?:script |programme |code )?([\w\-]+\.py)\b", n)
    if script:
        return {"type": "script_executer", "nom": script.group(1)}
    return None


# ---------------------------------------------------------------------------
# Exécution
# ---------------------------------------------------------------------------

def _libelle(chemin):
    chemin = Path(chemin)
    for zone in zones_autorisees():
        if zone in chemin.parents:
            return zone.name + "/" + chemin.relative_to(zone).as_posix()
    return chemin.name


def _trouver_un(requete, ctx, hors_dossier=None):
    """Trouve UN fichier (hors du dossier de destination s'il est donné). Renvoie (chemin, message) : message non vide si 0 ou plusieurs résultats."""
    trouves = [t for t in chercher_fichiers(requete) if hors_dossier is None or t.parent.resolve() != Path(hors_dossier).resolve()]
    if not trouves:
        return None, "Je ne trouve aucun fichier correspondant à « " + requete + " » dans tes dossiers personnels."
    exacts = [t for t in trouves if _sans_accents(t.stem) == _sans_accents(requete)]
    if len(exacts) == 1:
        return exacts[0], ""
    if len(trouves) == 1:
        return trouves[0], ""
    _memoire["resultats"] = trouves
    return None, "J'ai trouvé plusieurs fichiers :\n" + "\n".join(str(i + 1) + ". " + _libelle(t) for i, t in enumerate(trouves)) + \
        "\nDis « ouvre le premier » ou précise le nom."


def executer(intention, ctx):
    genre = intention["type"]

    if genre == "site_ouvrir":
        if not ctx.confirmer("J'ouvre « " + intention["nom"] + " » (" + urllib.parse.urlparse(intention["url"]).hostname + ") dans ton navigateur. Tu es d'accord ?"):
            return "D'accord, je n'ouvre pas ce site.", False
        if _windows():
            import webbrowser
            webbrowser.open(intention["url"])
        return "J'ouvre " + intention["nom"] + " dans ton navigateur.", True

    if genre == "apps_installees":
        noms = sorted({l.stem for l in lister_raccourcis().values()}, key=str.lower)
        if not noms:
            return "Je ne peux pas lister les applications installées ici (cette fonction marche sur Windows).", False
        return "Applications installées que je peux ouvrir (" + str(len(noms)) + ") :\n" + ", ".join(noms[:60]) + ("…" if len(noms) > 60 else "") + "\nDis « ouvre » suivi du nom.", False

    if genre == "app_placer":
        if not _windows():
            return "Placer une fenêtre sur un écran ne marche que sur Windows.", False
        nom, ecran_nom = intention["nom"], intention["ecran"]
        ecran = choisir_ecran(ecran_nom)
        if ecran is None:
            return "Je ne trouve pas l'écran « " + ecran_nom + " » (je vois " + str(len(_ecrans())) + " écran(s)).", False
        site = next((u for cle, u in SITES.items() if _sans_accents(cle) == _sans_accents(nom)), None)
        if intention["seulement_deplacer"]:
            if not ctx.confirmer("Je déplace la fenêtre « " + nom + " » sur l'écran " + ecran_nom + ". Tu es d'accord ?"):
                return "D'accord, je ne déplace rien.", False
            titre = placer_fenetre(nom, ecran, avant=None, delai=2)
            return (("J'ai déplacé « " + titre + " » sur l'écran " + ecran_nom + ".") if titre else "Je ne trouve pas de fenêtre ouverte « " + nom + " »."), bool(titre)
        commande = outils._trouver_application(nom)
        lnk = None if (commande or site) else trouver_raccourci(nom)
        if not (commande or site or lnk):
            return "Je ne trouve pas « " + nom + " » (ni dans mes applications, ni dans le menu Démarrer).", False
        if not ctx.confirmer("J'ouvre « " + nom + " » et je le place sur l'écran " + ecran_nom + ". Tu es d'accord ?"):
            return "D'accord, je n'ouvre rien.", False
        avant = _fenetres_visibles()
        if site:
            import webbrowser
            webbrowser.open(site)
            cherche = urllib.parse.urlparse(site).hostname.replace("www.", "").split(".")[0]
        elif commande:
            os.startfile(commande)
            cherche = nom
        else:
            if not _raccourci_sur(lnk):
                return "Ce raccourci n'est pas dans le menu Démarrer : je ne le lance pas.", False
            os.startfile(str(lnk))
            cherche = nom
        titre = placer_fenetre(cherche, ecran, avant=avant)
        return (("C'est fait : « " + titre + " » est sur l'écran " + ecran_nom + ".") if titre
                else "J'ai ouvert « " + nom + " », mais je n'ai pas pu repérer sa fenêtre pour la placer."), True

    if genre == "app_fermer":
        if not ctx.confirmer("Je demande à « " + intention["nom"] + " » de se fermer (le travail non enregistré peut être perdu). Tu es d'accord ?"):
            return "D'accord, je la laisse ouverte.", False
        message = fermer_application(intention["nom"])
        return message, message.startswith("J'ai demandé")
    if genre == "apps_ouvertes":
        if not _windows():
            return "Cette fonction marche sur Windows.", False
        ouvertes = applications_ouvertes()
        return (("Applications que je connais et qui sont ouvertes : " + ", ".join(ouvertes) + ".") if ouvertes
                else "Aucune des applications que je connais n'est ouverte."), False

    if genre == "volume":
        if not _windows():
            return "Le réglage du volume ne marche que sur Windows.", False
        regler_volume(intention["action"])
        return {"plus": "J'ai monté le volume.", "moins": "J'ai baissé le volume.", "muet": "J'ai coupé ou remis le son."}[intention["action"]], True

    if genre == "capture_ecran":
        try:
            nom = capture_ecran()
        except actions.ActionErreur as erreur:
            return str(erreur), False
        ctx.fichiers_changes()
        ctx.ouvrir_fichier(nom)
        return "Capture d'écran enregistrée : « " + nom + " ». Je l'affiche.", True

    if genre == "pc_verrouiller":
        if not ctx.confirmer("Je verrouille la session Windows. Tu es d'accord ?"):
            return "D'accord, je ne verrouille pas.", False
        if _windows():
            _lancer(["rundll32.exe", "user32.dll,LockWorkStation"])
        return "J'ai verrouillé le PC.", True
    if genre == "pc_eteindre":
        mot = "redémarre" if intention["redemarrer"] else "éteins"
        if not ctx.confirmer("Je " + mot + " le PC dans 60 secondes (tu pourras dire « annule l'extinction »). Enregistre ton travail. Tu es d'accord ?"):
            return "D'accord, je ne touche pas au PC.", False
        if _windows():
            _lancer(["shutdown", "/r" if intention["redemarrer"] else "/s", "/t", "60"])
        return "C'est lancé : le PC va " + ("redémarrer" if intention["redemarrer"] else "s'éteindre") + " dans 60 secondes. Dis « annule l'extinction » pour arrêter.", True
    if genre == "pc_annuler_extinction":
        if _windows():
            code, texte = _lancer(["shutdown", "/a"])
            return ("L'extinction est annulée." if code == 0 else "Aucune extinction n'est en cours."), code == 0
        return "Aucune extinction n'est en cours.", False

    if genre == "etat_pc":
        return "État du PC :\n" + "\n".join(etat_pc()), False

    if genre == "dossier_ouvrir_pc":
        chemin = dossier_utilisateur(intention["dossier"])
        if chemin is None:
            return "Je ne trouve pas le dossier « " + intention["dossier"] + " » sur ce PC.", False
        if _windows():
            os.startfile(str(chemin))
        return "J'ouvre ton dossier " + chemin.name + ".", True
    if genre == "dossier_lister":
        chemin = dossier_utilisateur(intention["dossier"])
        if chemin is None:
            return "Je ne trouve pas le dossier « " + intention["dossier"] + " » sur ce PC.", False
        elements = [p for p in chemin.iterdir() if not _cache(p)]
        elements.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        if not elements:
            return "Le dossier " + chemin.name + " est vide.", False
        lignes = [("📁 " if p.is_dir() else "• ") + p.name for p in elements[:20]]
        return "Dossier " + chemin.name + " (" + str(len(elements)) + " élément" + ("s" if len(elements) > 1 else "") + ", les plus récents d'abord) :\n" + "\n".join(lignes) + \
            ("\n… et " + str(len(elements) - 20) + " autres." if len(elements) > 20 else ""), False

    if genre == "dossier_ranger":
        chemin = dossier_utilisateur(intention["dossier"])
        if chemin is None:
            return "Je ne trouve pas le dossier « " + intention["dossier"] + " » sur ce PC.", False
        plan = plan_rangement_pc(chemin)
        if not plan:
            return "Il n'y a rien à ranger directement dans " + chemin.name + ".", False
        comptes = {}
        for _, dest in plan:
            comptes[dest.name] = comptes.get(dest.name, 0) + 1
        detail = ", ".join(str(v) + " " + k for k, v in comptes.items())
        if not ctx.confirmer("Je range " + str(len(plan)) + " fichier(s) de ton dossier " + chemin.name + " dans des sous-dossiers « " + DOSSIER_RANGE + " » (" + detail +
                             "). Rien n'est supprimé et tu pourras annuler. Tu es d'accord ?"):
            return "D'accord, je ne range rien.", False
        journal = []
        for source, destination in plan:
            try:
                cible = deplacer(source, destination)
                journal.append({"de": str(source), "vers": str(cible)})
            except (ValueError, OSError):
                continue
        if journal:
            _ecrire_journal(journal)
        return "J'ai rangé " + str(len(journal)) + " fichier(s) dans « " + DOSSIER_RANGE + " » (" + detail + "). Dis « annule le déplacement » pour tout remettre.", bool(journal)
    if genre == "pc_annuler":
        try:
            return "Annulé : " + str(annuler_dernier()) + " fichier(s) remis à leur place.", True
        except actions.ActionErreur as erreur:
            return str(erreur), False

    if genre == "fichier_chercher":
        trouves = chercher_fichiers(intention["requete"])
        _memoire["resultats"] = trouves
        if not trouves:
            return "Je ne trouve aucun fichier « " + intention["requete"] + " » dans Documents, Téléchargements, Bureau, Images, Musique ou Vidéos.", False
        return ("J'ai trouvé " + str(len(trouves)) + " fichier(s) :\n" + "\n".join(str(i + 1) + ". " + _libelle(t) for i, t in enumerate(trouves)) +
                "\nDis « ouvre le premier » pour en ouvrir un."), False
    if genre in ("fichier_ouvrir_resultat", "fichier_ouvrir_pc"):
        if genre == "fichier_ouvrir_resultat":
            liste = _memoire["resultats"]
            rang = intention["rang"]
            cible = liste[-1] if rang == -1 else (liste[rang - 1] if 0 < rang <= len(liste) else None)
            if cible is None:
                return "Il n'y a pas de résultat numéro " + str(rang) + ".", False
            message = ""
        else:
            cible, message = _trouver_un(intention["requete"], ctx)
        if cible is None:
            return message, False
        if cible.suffix.lower() in EXTENSIONS_NON_OUVRABLES:
            return "Je n'ouvre pas ce type de fichier (« " + cible.suffix + " ») : ce serait lancer un programme.", False
        if not ctx.confirmer("J'ouvre le fichier « " + _libelle(cible) + " » avec son application habituelle. Tu es d'accord ?"):
            return "D'accord, je ne l'ouvre pas.", False
        if _windows():
            os.startfile(str(cible))
        return "J'ouvre « " + cible.name + " ».", True
    if genre in ("fichier_copier", "fichier_deplacer"):
        destination = dossier_utilisateur(intention["destination"])
        if destination is None:
            return "Je ne trouve pas le dossier « " + intention["destination"] + " » sur ce PC.", False
        cible, message = _trouver_un(intention["requete"], ctx, hors_dossier=destination)
        if cible is None:
            return message, False
        copier = genre == "fichier_copier"
        if not copier and cible.parent == destination:
            return "« " + cible.name + " » est déjà dans " + destination.name + ".", False
        if not ctx.confirmer("Je " + ("copie" if copier else "déplace") + " « " + _libelle(cible) + " » vers " + destination.name + ". Rien n'est écrasé. Tu es d'accord ?"):
            return "D'accord, je ne touche à rien.", False
        try:
            if copier:
                if not _dans_zone(cible):
                    raise ValueError("ce fichier n'est pas dans mes zones autorisées.")
                nouveau = _libre(destination / cible.name)
                shutil.copy2(str(cible), str(nouveau))
            else:
                nouveau = deplacer(cible, destination)
                _ecrire_journal([{"de": str(cible), "vers": str(nouveau)}])
        except (ValueError, OSError) as erreur:
            return "Je n'ai pas pu le faire : " + str(erreur), False
        ctx.fichiers_changes()
        return ("Copié" if copier else "Déplacé") + " : « " + nouveau.name + " » est maintenant dans " + destination.name + "." + ("" if copier else " Dis « annule le déplacement » pour revenir en arrière."), True

    if genre == "script_executer":
        chemin = outils.trouver_fichier(intention["nom"])
        if chemin is None or chemin.suffix.lower() != ".py":
            return "Je ne trouve pas le script « " + intention["nom"] + " » dans mon espace de travail (je n'exécute que mes propres scripts Python).", False
        risques = script_risques(chemin)
        avertissement = (" ⚠ Ce script " + ", ".join(risques) + ".") if risques else ""
        if not ctx.confirmer("J'exécute le script « " + chemin.name + " » (30 secondes maximum, mêmes droits que moi)." + avertissement + " Tu es d'accord ?"):
            return "D'accord, je ne l'exécute pas.", False
        ctx.etat("reflexion")
        code, sortie = executer_script(chemin)
        sortie = sortie[:1500] + ("…" if len(sortie) > 1500 else "")
        if code == 0:
            return "Le script « " + chemin.name + " » s'est terminé normalement." + ("\nSortie :\n" + sortie if sortie else " Il n'a rien affiché."), True
        return "Le script « " + chemin.name + " » a échoué (code " + str(code) + ")." + ("\n" + sortie if sortie else ""), False
    return None
