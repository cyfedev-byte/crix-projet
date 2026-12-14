"""
Une pièce jointe n'est plus seulement lue : elle devient une BASE DE TRAVAIL.

Un fichier joint est copié dans `_base/` sous un nom horodaté, les zip sont extraits, et le
chemin de travail est rendu à l'appelant. Les modifications demandées ensuite (« change le
titre », « ajoute une page ») s'appliquent à cette copie, jamais à ton fichier d'origine.
"""

import shutil
import time
import zipfile
from pathlib import Path

import actions
import outils

EXTENSIONS_TEXTE = {".txt", ".md", ".html", ".htm", ".css", ".js", ".json", ".csv", ".py",
                    ".php", ".sql", ".yaml", ".yml", ".xml", ".ini", ".toml"}
TAILLE_MAX = 20 * 1024 * 1024


def _dossier():
    dossier = outils.DOSSIER_TRAVAIL.resolve() / "_base"
    dossier.mkdir(parents=True, exist_ok=True)
    return dossier


def preparer(chemin, ctx=None):
    """Copie la pièce jointe dans l'espace de travail. Renvoie (dossier de travail, description)."""
    source = Path(chemin)
    if not source.is_file():
        raise actions.ActionErreur("Le fichier joint est introuvable.")
    if source.stat().st_size > TAILLE_MAX:
        raise actions.ActionErreur("Ce fichier dépasse 20 Mo : trop lourd pour être pris comme base.")
    cible = _dossier() / (time.strftime("%Y%m%d-%H%M%S") + "-" + source.stem[:40])
    if source.suffix.lower() == ".zip":
        dossier = cible.with_suffix("")
        dossier.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(source) as archive:
                membres = [m for m in archive.namelist() if ".." not in m and not m.startswith("__MACOSX")][:300]
                archive.extractall(dossier, members=membres)
        except zipfile.BadZipFile:
            raise actions.ActionErreur("L'archive zip est illisible ou protégée par mot de passe.")
        if ctx is not None:
            ctx.fichiers_changes()
        return dossier, "Archive extraite (" + str(len(membres)) + " fichiers) dans " + dossier.name + "."
    dossier = cible
    dossier.mkdir(parents=True, exist_ok=True)
    copie = dossier / source.name
    shutil.copy2(source, copie)
    if ctx is not None:
        ctx.fichiers_changes()
    return dossier, "« " + source.name + " » copié comme base de travail dans " + dossier.name + "."


def lire(chemin, maximum=4000):
    """Texte du fichier, ou None si c'est du binaire."""
    fichier = Path(chemin)
    if fichier.suffix.lower() not in EXTENSIONS_TEXTE:
        return None
    try:
        return fichier.read_text(encoding="utf-8", errors="replace")[:maximum]
    except OSError:
        return None


def dernier(extension=None):
    """Dernier fichier préparé, éventuellement filtré par extension."""
    fichiers = sorted(_dossier().rglob("*"), key=lambda p: p.stat().st_mtime, reverse=True)
    for fichier in fichiers:
        if fichier.is_file() and (extension is None or fichier.suffix.lower() == extension):
            return fichier
    return None