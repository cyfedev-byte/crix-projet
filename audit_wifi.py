"""
Module Audit Wi-Fi de Crix : vérifie la configuration de sécurité de TES réseaux
(celui auquel tu es connecté, et ceux déjà enregistrés sur ce PC).

Ce module est volontairement défensif, dans l'esprit de actions.py (section 6 : moindre
privilège) :
  - il ne touche jamais à une carte Wi-Fi en mode moniteur, n'injecte et n'envoie aucun
    paquet, ne force aucune déconnexion ;
  - il ne regarde que les réseaux connus de Windows (netsh wlan show profiles) ou le
    réseau actuellement connecté (netsh wlan show interfaces) ;
  - il ne révèle jamais un mot de passe : « key=clear » dans netsh affiche la clé
    enregistrée, donc on ne lit QUE le bloc Authentification/Chiffrement, jamais le mot
    de passe lui-même ;
  - comme pour le reste de Crix, les commandes sont lancées sans shell, avec des
    arguments séparés.

Trois étapes, trois fonctions publiques :
  1. profil_securite(nom)       -> lit la config d'un réseau connu (ou actuel)
  2. _constats(infos)            -> transforme la config en problèmes + corrections
  3. auditer_connus() / auditer_reseau_actuel() -> fait tourner tout ça et rend un rapport
"""

import re

import actions   # réutilise _lancer() : même façon de lancer netsh, mêmes erreurs lisibles

# ---------------------------------------------------------------------------
# Règles de constat : mêmes idées qu'un audit Wi-Fi classique, mais limitées à ce que
# netsh peut nous dire sans scanner personne (pas de WPS, pas de PMF détectables ici).
# ---------------------------------------------------------------------------

SSID_PAR_DEFAUT = ("linksys", "netgear", "dlink", "belkin", "tp-link", "tplink",
                   "livebox-", "freebox-", "sfr_", "bbox-", "orange-", "asus",
                   "wifi-", "default", "default")

GRAVITE_POIDS = {"CRITIQUE": 40, "ÉLEVÉ": 20, "MOYEN": 10, "FAIBLE": 4}


def _constats(nom, auth, chiffrement):
    """À partir de (authentification, chiffrement) lus par netsh, renvoie la liste des problèmes."""
    trouves = []

    def ajoute(gravite, titre, correction):
        trouves.append({"gravite": gravite, "titre": titre, "correction": correction})

    a = (auth or "").lower()
    c = (chiffrement or "").lower()

    if a in ("open", "ouvert", "ouverte") or c in ("none", "aucun", "aucune"):
        ajoute("CRITIQUE", "Réseau ouvert : tout le trafic circule en clair.",
               "Active WPA2 (CCMP) ou WPA3 sur la box, avec une phrase de passe.")
    if "wep" in a or "wep" in c:
        ajoute("ÉLEVÉ", "Chiffrement WEP : cassable en quelques minutes avec les bons outils.",
               "Passe en WPA2-CCMP ou WPA3 ; si la box ne sait faire que du WEP, change-la.")
    if "tkip" in c:
        ajoute("MOYEN", "Chiffrement TKIP (hérité) : moins robuste que CCMP/AES.",
               "Dans l'administration de la box, force le mode « WPA2-AES » ou « WPA2/WPA3 », désactive TKIP.")
    if nom and any(nom.lower().startswith(d) for d in SSID_PAR_DEFAUT):
        ajoute("FAIBLE", "Nom de réseau (SSID) qui ressemble à un réglage d'usine.",
               "Renomme le réseau et change l'identifiant/mot de passe par défaut de la box.")
    return trouves


def _profil_detail(nom):
    """Lance netsh wlan show profile name=<nom> key=clear et lit SEULEMENT la sécurité (jamais le mot de passe)."""
    sortie = actions._lancer(["netsh", "wlan", "show", "profile", "name=" + nom, "key=clear"])
    auth = actions._valeur(sortie, "Authentification", "Authentication")
    chiffrement = actions._valeur(sortie, "Chiffrement", "Cipher")
    return auth, chiffrement


def profil_securite(nom):
    """Sécurité d'UN réseau connu de Windows. Renvoie {"reseau", "authentification", "chiffrement", "constats"}."""
    nom = actions._nom_reseau_sur(nom)
    try:
        auth, chiffrement = _profil_detail(nom)
    except actions.ActionErreur:
        raise
    if auth is None:
        raise actions.ActionErreur("Je ne trouve pas de profil Wi-Fi enregistré nommé « " + nom + " ».")
    return {"reseau": nom, "authentification": auth, "chiffrement": chiffrement,
            "constats": _constats(nom, auth, chiffrement)}


def auditer_reseau_actuel():
    """Audite le réseau auquel ce PC est CONNECTÉ EN CE MOMENT (netsh wlan show interfaces)."""
    etat = actions.wifi_etat()
    if not etat["connecte"]:
        raise actions.ActionErreur("Le Wi-Fi n'est pas connecté : rien à auditer pour l'instant.")
    sortie = actions._lancer(["netsh", "wlan", "show", "interfaces"])
    auth = actions._valeur(sortie, "Authentification", "Authentication")
    chiffrement = actions._valeur(sortie, "Chiffrement", "Cipher")
    return {"reseau": etat["reseau"], "authentification": auth, "chiffrement": chiffrement,
            "constats": _constats(etat["reseau"], auth, chiffrement)}


def auditer_connus(limite=15):
    """Audite TOUS les réseaux déjà enregistrés sur ce PC (jusqu'à `limite`). Ignore ceux illisibles."""
    resultats = []
    for nom in actions.wifi_connus()[:limite]:
        try:
            resultats.append(profil_securite(nom))
        except actions.ActionErreur:
            continue
    return resultats


# ---------------------------------------------------------------------------
# Mise en forme : transforme un ou plusieurs résultats d'audit en texte pour le chat.
# ---------------------------------------------------------------------------

def _note(constats):
    score = min(sum(GRAVITE_POIDS[c["gravite"]] for c in constats), 100)
    if score >= 40:
        return score, "CRITIQUE"
    if score >= 20:
        return score, "ÉLEVÉ"
    if score >= 8:
        return score, "MOYEN"
    if score:
        return score, "FAIBLE"
    return 0, "BON"


def rapport_texte(resultat):
    """Résultat d'UN réseau (profil_securite / auditer_reseau_actuel) -> texte lisible pour le chat."""
    constats = resultat["constats"]
    if not constats:
        return ("Réseau « " + str(resultat["reseau"]) + " » : rien à signaler avec ce que je peux voir "
                "(" + str(resultat.get("authentification") or "authentification inconnue") + ").")
    score, note = _note(constats)
    lignes = ["Réseau « " + str(resultat["reseau"]) + " » — note : " + note + " (" + str(score) + "/100)."]
    for c in sorted(constats, key=lambda c: -GRAVITE_POIDS[c["gravite"]]):
        lignes.append("- [" + c["gravite"] + "] " + c["titre"] + " → " + c["correction"])
    return "\n".join(lignes)


def rapport_global(resultats):
    """Liste de résultats (auditer_connus) -> un seul texte, réseaux à problème d'abord."""
    if not resultats:
        return "Aucun réseau Wi-Fi enregistré à auditer."
    classes = sorted(resultats, key=lambda r: -_note(r["constats"])[0])
    return "\n\n".join(rapport_texte(r) for r in classes)
