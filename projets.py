"""
Module Projets de Crix : des dossiers nommés pour ranger ton travail.

Un projet = un sous-dossier de l'espace de travail : espace_de_travail/projets/<nom>/
Quand un projet est actif, les fichiers que Crix crée y sont rangés automatiquement.
Crix ne sort jamais de l'espace de travail (moindre privilège).
"""

import re
import unicodedata

import outils

SOUS_DOSSIER = "projets"
_etat = {"actif": None}


def nom_sur(nom):
    """Nettoie un nom de projet : lettres, chiffres, espaces, tirets. Lève ValueError si inutilisable."""
    nom = unicodedata.normalize("NFC", str(nom)).strip()
    nom = re.sub(r"[^\w \-]", "", nom, flags=re.UNICODE).strip(" .-_")
    nom = re.sub(r"\s+", " ", nom)[:40]
    if not nom:
        raise ValueError("Nom de projet vide ou invalide.")
    return nom


def _racine():
    racine = outils.DOSSIER_TRAVAIL / SOUS_DOSSIER
    racine.mkdir(parents=True, exist_ok=True)
    return racine


def lister():
    return sorted(p.name for p in _racine().iterdir() if p.is_dir() and not p.name.startswith("."))


def actif():
    nom = _etat["actif"]
    return nom if nom in lister() else None


def creer(nom):
    """Crée le projet (s'il existe, il est simplement ouvert). Renvoie (nom, nouveau)."""
    nom = nom_sur(nom)
    existant = {n.lower(): n for n in lister()}
    if nom.lower() in existant:
        _etat["actif"] = existant[nom.lower()]
        return existant[nom.lower()], False
    (_racine() / nom).mkdir()
    _etat["actif"] = nom
    return nom, True


def ouvrir(nom):
    """Active un projet existant. Renvoie son nom exact, ou None s'il n'existe pas."""
    try:
        nom = nom_sur(nom)
    except ValueError:
        return None
    for existant in lister():
        if existant.lower() == nom.lower():
            _etat["actif"] = existant
            return existant
    return None


def fermer():
    _etat["actif"] = None


def prefixe():
    """Dossier (relatif à l'espace de travail) où ranger les nouveaux fichiers."""
    nom = actif()
    return SOUS_DOSSIER + "/" + nom + "/" if nom else ""


# --- Consignes du projet (idée de CLAUDE.md) : un fichier CRIX.md que Crix relit à chaque réponse ---------

NOM_CONSIGNES = "CRIX.md"
MAX_CONSIGNES = 1500


def _fichier_consignes():
    nom = actif()
    return (_racine() / nom / NOM_CONSIGNES) if nom else None


def lire_consignes():
    """Texte des consignes du projet ouvert (vide s'il n'y en a pas)."""
    fichier = _fichier_consignes()
    try:
        return " ".join(fichier.read_text(encoding="utf-8").split())[:MAX_CONSIGNES] if fichier and fichier.is_file() else ""
    except OSError:
        return ""


def ajouter_consigne(texte):
    """Ajoute une ligne dans CRIX.md du projet ouvert. Renvoie le nombre de consignes, ou None si aucun projet n'est ouvert."""
    fichier = _fichier_consignes()
    if fichier is None:
        return None
    lignes = []
    if fichier.is_file():
        lignes = [l for l in fichier.read_text(encoding="utf-8").splitlines() if l.strip()]
    else:
        lignes = ["# Consignes du projet (Crix les relit à chaque réponse)"]
    lignes.append("- " + " ".join(str(texte).split())[:300])
    fichier.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    return len([l for l in lignes if l.startswith("- ")])
