"""
Module Actions de Crix (Phase 2 : autonomie sur le PC).

Contient les actions « système » : Wi-Fi, batterie, rangement des fichiers.
Règles de sécurité (cahier des charges, section 6 : moindre privilège) :
  - chaque action est précise et limitée (aucune commande libre n'est jamais exécutée) ;
  - les commandes sont lancées SANS shell, avec des arguments séparés (pas d'injection possible) ;
  - le rangement ne touche que l'espace de travail de Crix, ne supprime RIEN,
    n'écrase RIEN, et peut être annulé ;
  - les actions qui changent quelque chose demandent ta confirmation (gérée par serveur.py).
"""

import json
import locale
import os
import re
import shutil
import socket
import subprocess
import time
from pathlib import Path

import outils

DELAI_COMMANDE = 15  # secondes


class ActionErreur(Exception):
    """Une action n'a pas pu être faite (message lisible, en français)."""


# ---------------------------------------------------------------------------
# Lancer une commande système (isolé ici pour pouvoir être simulé dans les tests)
# ---------------------------------------------------------------------------

def _lancer(commande):
    """Lance une commande (liste d'arguments, sans shell) et renvoie sa sortie texte."""
    if os.name != "nt":
        raise ActionErreur("Cette action ne fonctionne que sous Windows.")
    try:
        resultat = subprocess.run(
            commande, capture_output=True, timeout=DELAI_COMMANDE, shell=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except FileNotFoundError:
        raise ActionErreur("Commande système introuvable : " + commande[0])
    except subprocess.TimeoutExpired:
        raise ActionErreur("La commande a mis trop de temps à répondre.")
    sortie = resultat.stdout + resultat.stderr
    for encodage in ("utf-8", locale.getpreferredencoding(False), "cp850"):
        try:
            return sortie.decode(encodage)
        except (UnicodeDecodeError, LookupError):
            continue
    return sortie.decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Wi-Fi
# ---------------------------------------------------------------------------

def _valeur(texte, *cles):
    """Cherche « Cle : valeur » (français ou anglais) dans la sortie de netsh."""
    for cle in cles:
        trouve = re.search(r"^\s*" + cle + r"\s*:\s*(.+?)\s*$", texte, re.M | re.I)
        if trouve:
            return trouve.group(1)
    return None


def wifi_etat():
    """Renvoie {"connecte": bool, "reseau": str|None, "signal": str|None}."""
    sortie = _lancer(["netsh", "wlan", "show", "interfaces"])
    etat = (_valeur(sortie, "State", "État", "Etat") or "").lower()
    if not etat:
        raise ActionErreur("Je ne trouve pas de carte Wi-Fi sur ce PC.")
    connecte = etat in ("connected", "connecté", "connecte")
    reseau = _valeur(sortie, "SSID") if connecte else None
    signal = _valeur(sortie, "Signal") if connecte else None
    return {"connecte": connecte, "reseau": reseau, "signal": signal}


def wifi_lister():
    """Renvoie la liste des noms de réseaux Wi-Fi visibles."""
    sortie = _lancer(["netsh", "wlan", "show", "networks"])
    noms = []
    for ligne in sortie.splitlines():
        trouve = re.match(r"^\s*SSID\s+\d+\s*:\s*(.*)$", ligne)
        if trouve and trouve.group(1).strip() and trouve.group(1).strip() not in noms:
            noms.append(trouve.group(1).strip())
    return noms


def _nom_reseau_sur(nom):
    nom = str(nom).strip()
    if not nom or len(nom) > 32 or re.search(r"[\x00-\x1f\"\\]", nom):
        raise ActionErreur("Nom de réseau Wi-Fi invalide.")
    return nom


def _pause(secondes):
    time.sleep(secondes)


def wifi_connus():
    """Noms des réseaux Wi-Fi déjà enregistrés dans Windows (ceux auxquels ce PC s'est déjà connecté)."""
    sortie = _lancer(["netsh", "wlan", "show", "profiles"])
    noms = []
    for ligne in sortie.splitlines():
        trouve = re.match(r"^\s*(?:All User Profile|User Profile|Profil Tous les utilisateurs|Profil utilisateur|Profil)\s*:\s*(.+?)\s*$", ligne, re.I)
        if trouve and trouve.group(1) not in noms:
            noms.append(trouve.group(1))
    return noms


def _attendre_connexion(nom, tentatives=8):
    for _ in range(tentatives):
        _pause(1)
        try:
            etat = wifi_etat()
        except ActionErreur:
            continue
        if etat["connecte"] and (nom is None or etat["reseau"] == nom):
            return etat
    return None


def wifi_connecter(nom):
    """Se connecte à un réseau DÉJÀ enregistré dans Windows (Crix ne manipule jamais de mot de passe)."""
    nom = _nom_reseau_sur(nom)
    sortie = _lancer(["netsh", "wlan", "connect", "name=" + nom])
    if re.search(r"profil|profile", sortie, re.I) and not re.search(r"success|réussi|reussi|terminée|terminee", sortie, re.I):
        raise ActionErreur("Le réseau « " + nom + " » n'est pas enregistré dans Windows. "
                           "Connecte-toi une première fois toi-même (je ne gère pas les mots de passe).")
    if not re.search(r"success|réussi|reussi|terminée|terminee", sortie, re.I):
        raise ActionErreur("Windows n'a pas pu se connecter à « " + nom + " ».")
    if _attendre_connexion(nom):
        return "Connecté au réseau « " + nom + " »."
    return "J'ai demandé la connexion à « " + nom + " », mais je ne la vois pas encore établie (réseau hors de portée ?)."


def wifi_connecter_connu(preferer=None):
    """
    Se connecte tout seul à un réseau CONNU de Windows et actuellement visible.
    `preferer` : réseau à choisir en priorité (par exemple celui d'avant une déconnexion).
    """
    visibles, connus = wifi_lister(), wifi_connus()
    candidats = [n for n in visibles if n in connus]
    if not candidats:
        if not connus:
            raise ActionErreur("Aucun réseau Wi-Fi n'est enregistré dans Windows : connecte-toi une première fois toi-même.")
        raise ActionErreur("Aucun de tes réseaux connus (" + ", ".join(connus[:5]) + ") n'est visible pour l'instant.")
    choix = preferer if preferer in candidats else candidats[0]
    return wifi_connecter(choix)


def wifi_deconnecter():
    _lancer(["netsh", "wlan", "disconnect"])
    return "Wi-Fi déconnecté."


def wifi_reconnecter():
    """Coupe puis rétablit le Wi-Fi : retourne sur le même réseau, ou à défaut sur un réseau connu visible."""
    avant = wifi_etat()
    reseau = avant["reseau"] if avant["connecte"] else None
    if avant["connecte"]:
        wifi_deconnecter()
        _pause(2)
    return wifi_connecter_connu(preferer=reseau)


def internet_disponible():
    """Vrai si une connexion internet fonctionne (test rapide, rien n'est envoyé)."""
    for hote in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        try:
            with socket.create_connection(hote, timeout=2):
                return True
        except OSError:
            continue
    return False


def diagnostic_reseau():
    """
    Diagnostic honnête de la connexion, avec de VRAIES mesures (rien n'est envoyé à part des tentatives de connexion TCP) :
    carte Wi-Fi, accès à internet (temps de réponse), résolution des noms (DNS). Distingue « pas de Wi-Fi », « Wi-Fi sans internet »,
    « internet sans DNS » et « tout va bien ».
    """
    import time
    lignes, wifi_ok = [], None
    try:
        wifi = wifi_etat()
        wifi_ok = wifi["connecte"]
        lignes.append(("Wi-Fi : connecté à « " + str(wifi["reseau"]) + " »" + (", signal " + wifi["signal"] if wifi["signal"] else "") + ".") if wifi_ok
                      else "Wi-Fi : non connecté.")
    except ActionErreur as erreur:
        lignes.append("Wi-Fi : " + str(erreur) + " (si tu es en câble réseau, c'est normal).")
    delais = []
    for hote in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        debut = time.time()
        try:
            with socket.create_connection(hote, timeout=3):
                delais.append(round((time.time() - debut) * 1000))
        except OSError:
            continue
    internet = bool(delais)
    if internet:
        moyen = sum(delais) // len(delais)
        qualite = "très bon" if moyen < 60 else "correct" if moyen < 150 else "lent" if moyen < 400 else "très lent"
        lignes.append("Accès internet : oui, temps de réponse %d ms (%s)." % (moyen, qualite))
    else:
        lignes.append("Accès internet : non (aucune réponse des serveurs de test).")
    dns = False
    try:
        socket.setdefaulttimeout(3)
        socket.gethostbyname("wikipedia.org")
        dns = True
    except OSError:
        dns = False
    finally:
        socket.setdefaulttimeout(None)
    lignes.append("Noms de sites (DNS) : " + ("fonctionnent." if dns else "ne fonctionnent pas."))
    if internet and dns:
        verdict = "Verdict : ta connexion fonctionne bien."
    elif internet and not dns:
        verdict = "Verdict : internet répond mais les noms de sites ne sont pas résolus : problème de DNS. Essaie de redémarrer la box ou de changer de DNS (1.1.1.1)."
    elif wifi_ok:
        verdict = ("Verdict : tu es connecté au Wi-Fi mais SANS accès à internet : le problème vient de la box ou de l'abonnement, pas de ton PC. "
                   "Redémarre la box, ou vérifie si un portail de connexion (hôtel, école) demande une identification dans le navigateur.")
    elif wifi_ok is False:
        verdict = "Verdict : le Wi-Fi est coupé. Dis « connecte-toi au wifi » pour que j'essaie un réseau connu."
    else:
        verdict = "Verdict : pas d'accès à internet. Vérifie le câble ou le Wi-Fi."
    return "\n".join(lignes + [verdict])


# ---------------------------------------------------------------------------
# Batterie
# ---------------------------------------------------------------------------

def batterie():
    """Renvoie {"pourcentage": int|None, "branche": bool|None}."""
    if os.name != "nt":
        raise ActionErreur("L'état de la batterie n'est lisible que sous Windows.")
    import ctypes

    class EtatAlimentation(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]

    etat = EtatAlimentation()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(etat)):
        raise ActionErreur("Impossible de lire l'état de la batterie.")
    pourcentage = None if etat.BatteryLifePercent == 255 else int(etat.BatteryLifePercent)
    branche = None if etat.ACLineStatus == 255 else bool(etat.ACLineStatus)
    return {"pourcentage": pourcentage, "branche": branche}


# ---------------------------------------------------------------------------
# Rangement des fichiers (sans rien supprimer, avec annulation)
# ---------------------------------------------------------------------------

CATEGORIES = {
    "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"},
    "Documents": {".txt", ".md", ".docx", ".pdf", ".log"},
    "Pages web": {".html", ".htm", ".css", ".js"},
    "Données": {".csv", ".json", ".xml", ".yaml", ".yml", ".ini"},
}
DOSSIER_RANGEMENT = "rangement"
JOURNAL = ".rangement_journal.json"


def _categorie(chemin):
    ext = chemin.suffix.lower()
    for nom, extensions in CATEGORIES.items():
        if ext in extensions:
            return nom
    return "Autres"


def _libre(destination):
    """Renvoie un chemin qui n'existe pas encore (ajoute -1, -2... au besoin) : jamais d'écrasement."""
    if not destination.exists():
        return destination
    compteur = 1
    while True:
        essai = destination.with_name(destination.stem + "-" + str(compteur) + destination.suffix)
        if not essai.exists():
            return essai
        compteur += 1


def _zone(prefixe=""):
    racine = outils.DOSSIER_TRAVAIL.resolve()
    racine.mkdir(parents=True, exist_ok=True)
    zone = (racine / prefixe).resolve() if prefixe else racine
    if zone != racine and racine not in zone.parents:
        raise ActionErreur("Zone de rangement refusée.")
    return racine, zone


def plan_rangement(prefixe=""):
    """
    Prépare le rangement SANS rien déplacer.
    Ne concerne que les fichiers placés directement dans la zone (pas ceux des projets,
    ni les fichiers reçus). Renvoie une liste de (source, destination) en chemins relatifs.
    """
    racine, zone = _zone(prefixe)
    plan = []
    for chemin in sorted(zone.iterdir()):
        if not chemin.is_file() or chemin.name.startswith("."):
            continue
        destination = zone / DOSSIER_RANGEMENT / _categorie(chemin) / chemin.name
        plan.append((chemin.relative_to(racine).as_posix(), destination.relative_to(racine).as_posix()))
    return plan


def appliquer_rangement(plan):
    """Déplace les fichiers selon le plan, note le journal pour pouvoir annuler. Renvoie le nombre déplacé."""
    racine = outils.DOSSIER_TRAVAIL.resolve()
    journal, faits = [], []
    for source, destination in plan:
        src = (racine / source).resolve()
        dst = (racine / destination).resolve()
        if racine not in src.parents or racine not in dst.parents or not src.is_file():
            continue
        if src.suffix.lower() in outils.EXTENSIONS_INTERDITES:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst = _libre(dst)
        shutil.move(str(src), str(dst))
        journal.append({"de": source, "vers": dst.relative_to(racine).as_posix()})
        faits.append(dst)
    if journal:
        (racine / JOURNAL).write_text(json.dumps(journal, ensure_ascii=False), encoding="utf-8")
    return len(journal)


def annuler_rangement():
    """Remet les fichiers à leur place d'avant. Renvoie le nombre de fichiers remis."""
    racine = outils.DOSSIER_TRAVAIL.resolve()
    fichier = racine / JOURNAL
    if not fichier.is_file():
        raise ActionErreur("Il n'y a aucun rangement à annuler.")
    try:
        journal = json.loads(fichier.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ActionErreur("Le journal de rangement est illisible.")
    remis = 0
    for ligne in reversed(journal):
        src = (racine / ligne["vers"]).resolve()
        dst = (racine / ligne["de"]).resolve()
        if racine in src.parents and racine in dst.parents and src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(_libre(dst)))
            remis += 1
    fichier.unlink(missing_ok=True)
    return remis
