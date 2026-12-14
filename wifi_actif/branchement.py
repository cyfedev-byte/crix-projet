"""
Du mot de passe trouvé à la connexion réelle.

Le cassage rend un mot de passe ; Windows, lui, ne sait se connecter qu'à un profil
enregistré. Ce module comble l'écart : profil WLAN temporaire, installation, connexion,
puis vérification que la liaison est réellement montée.

Rien n'est deviné : si la connexion échoue, l'erreur Windows est rendue telle quelle.
"""

import json
import re
import time
import xml.sax.saxutils as sax

import actions
from . import plateforme

FICHIER_DERNIER = "dernier_casse.json"


def _echapper(texte):
    return sax.escape(str(texte), {'"': "&quot;"})


def retenir(ssid, mot_de_passe):
    """Mémorise le dernier cassage, pour que « connecte-toi avec » sache quoi utiliser."""
    chemin = plateforme.dossier_audits() / FICHIER_DERNIER
    chemin.write_text(json.dumps({"ssid": ssid, "mot_de_passe": mot_de_passe,
                                  "quand": time.strftime("%Y-%m-%dT%H:%M:%S")},
                                 ensure_ascii=False), encoding="utf-8")


def dernier():
    chemin = plateforme.dossier_audits() / FICHIER_DERNIER
    if not chemin.is_file():
        return None
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except ValueError:
        return None


def _profil(ssid, mot_de_passe, wpa3=False):
    authentification = "WPA3SAE" if wpa3 else "WPA2PSK"
    return ('<?xml version="1.0"?>\n'
            '<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">\n'
            "  <name>" + _echapper(ssid) + "</name>\n"
            "  <SSIDConfig><SSID><name>" + _echapper(ssid) + "</name></SSID></SSIDConfig>\n"
            "  <connectionType>ESS</connectionType>\n"
            "  <connectionMode>auto</connectionMode>\n"
            "  <MSM><security>\n"
            "    <authEncryption><authentication>" + authentification + "</authentication>"
            "<encryption>AES</encryption><useOneX>false</useOneX></authEncryption>\n"
            "    <sharedKey><keyType>passPhrase</keyType><protected>false</protected>"
            "<keyMaterial>" + _echapper(mot_de_passe) + "</keyMaterial></sharedKey>\n"
            "  </security></MSM>\n"
            "</WLANProfile>\n")


def connecter(ssid, mot_de_passe, wpa3=False):
    """Installe le profil puis connecte. Renvoie un message vrai, ou lève ActionErreur."""
    if plateforme.systeme() != "windows":
        raise actions.ActionErreur("L'enregistrement de profil passe par netsh : Windows uniquement. "
                                   "Sous Linux, utilise wpa_supplicant ou nmcli.")
    if not re.fullmatch(r"[^\x00-\x1f\"\\]{1,32}", str(ssid)):
        raise actions.ActionErreur("Nom de réseau invalide.")

    fichier = plateforme.dossier_audits() / "profil_temporaire.xml"
    fichier.write_text(_profil(ssid, mot_de_passe, wpa3), encoding="utf-8")

    sortie = plateforme._lancer(["netsh", "wlan", "add", "profile", "filename=" + str(fichier),
                                 "user=current"], verifier=False)
    if not re.search(r"ajout|added|success|réussi", sortie, re.I):
        raise actions.ActionErreur("Windows a refusé le profil : " + sortie.strip()[:200])

    plateforme._lancer(["netsh", "wlan", "connect", "name=" + ssid], verifier=False)
    for _ in range(10):
        time.sleep(1)
        try:
            etat = actions.wifi_etat()
        except actions.ActionErreur:
            continue
        if etat["connecte"] and etat["reseau"] == ssid:
            plateforme.oublier_cache()
            return "Connecté à « " + ssid + " ». Le profil est enregistré, la reconnexion sera automatique."
    plateforme.oublier_cache()
    return ("Profil installé pour « " + ssid + " », mais la liaison n'est pas encore montée "
            "(réseau hors de portée, ou mot de passe refusé).")