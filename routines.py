"""
Routines de Crix : automatiser une action répétitive.

Une routine = un nom + une liste d'ordres que tu aurais pu dire à Crix, + (facultatif) une heure quotidienne.
    « crée une routine matin : ouvre la calculatrice, range mes fichiers »
    « crée une routine sauvegarde chaque jour à 18h30 : crée un zip du projet »
    « lance la routine matin »    « liste mes routines »    « supprime la routine matin »
Lancer une routine demande TON accord (une seule question qui liste les étapes), même quand c'est l'heure prévue.
"""

import json
import re
from pathlib import Path

FICHIER = Path.home() / "Crix" / "routines.json"
MAX_ETAPES = 8


def _lire():
    try:
        donnees = json.loads(Path(FICHIER).read_text(encoding="utf-8"))
        return donnees if isinstance(donnees, dict) else {}
    except (OSError, ValueError):
        return {}


def _ecrire(donnees):
    Path(FICHIER).parent.mkdir(parents=True, exist_ok=True)
    Path(FICHIER).write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")


def nom_sur(nom):
    nom = re.sub(r"[^\w \-]", "", str(nom), flags=re.UNICODE).strip(" -_")
    nom = re.sub(r"\s+", " ", nom)[:30].lower()
    if not nom:
        raise ValueError("Nom de routine invalide.")
    return nom


def lister():
    return _lire()


def obtenir(nom):
    try:
        return _lire().get(nom_sur(nom))
    except ValueError:
        return None


def enregistrer(nom, etapes, heure=None):
    nom = nom_sur(nom)
    etapes = [e.strip() for e in etapes if e and e.strip()][:MAX_ETAPES]
    if not etapes:
        raise ValueError("Une routine a besoin d'au moins une étape.")
    if heure is not None and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", heure):
        raise ValueError("Heure invalide.")
    donnees = _lire()
    donnees[nom] = {"etapes": etapes, "heure": heure}
    _ecrire(donnees)
    return nom


def supprimer(nom):
    donnees = _lire()
    try:
        nom = nom_sur(nom)
    except ValueError:
        return False
    if nom in donnees:
        del donnees[nom]
        _ecrire(donnees)
        return True
    return False


def a_lancer_maintenant(maintenant):
    """Noms des routines dont l'heure quotidienne est « maintenant » (datetime)."""
    hhmm = maintenant.strftime("%H:%M")
    return [nom for nom, r in _lire().items() if r.get("heure") == hhmm]
