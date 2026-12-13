"""
Scan passif : on écoute les balises (beacon) et les réponses de sonde, on en tire la
configuration de sécurité annoncée par chaque point d'accès.

Aucun paquet n'est émis ici : c'est de l'écoute pure, comme tendre l'oreille. C'est
pourquoi le scan est la seule étape qui ne demande pas d'accord particulier.

Ce qui est extrait par trame : SSID (ou « masqué »), canal, chiffrement, AKM, PMF (802.11w),
présence de WPS, constructeur de la carte. Ces champs alimentent analyse.py.
"""

import json
import time

import actions
from . import plateforme

try:
    from scapy.all import Dot11, Dot11Beacon, Dot11Elt, Dot11ProbeResp, sniff
    SCAPY = True
except ImportError:
    SCAPY = False

# Table OUI locale : les trois premiers octets d'une adresse MAC identifient le constructeur.
# Volontairement hors ligne et sans dépendance : mac-vendor-lookup tire aiohttp, qui n'a pas
# encore de version compilée pour Python 3.14. Le champ est informatif, jamais noté.
CONSTRUCTEURS = {
    "00:0c:42": "MikroTik", "04:18:d6": "Ubiquiti", "24:a4:3c": "Ubiquiti",
    "00:1d:7e": "Cisco-Linksys", "00:14:bf": "Cisco-Linksys", "c0:56:27": "Belkin",
    "00:1f:90": "Actiontec", "00:24:b2": "Netgear", "20:4e:7f": "Netgear",
    "a0:40:a0": "Netgear", "00:1c:df": "Belkin", "14:cc:20": "TP-Link",
    "50:c7:bf": "TP-Link", "a4:2b:b0": "TP-Link", "c4:6e:1f": "TP-Link",
    "00:1e:58": "D-Link", "1c:7e:e5": "D-Link", "78:32:1b": "D-Link",
    "00:22:07": "SFR", "00:1f:9f": "Thomson", "00:26:5a": "D-Link",
    "e4:95:6e": "Sagemcom", "00:1c:10": "Sagemcom", "00:1d:19": "Sagemcom",
    "18:24:0f": "Orange-Livebox", "00:0e:c6": "ASUS", "1c:87:2c": "ASUS",
    "2c:56:dc": "ASUS", "00:26:5e": "Hon Hai (Apple)", "3c:07:54": "Apple",
    "f0:18:98": "Apple", "00:1b:63": "Apple", "ac:de:48": "Apple",
    "00:25:9c": "Cisco", "00:1a:a1": "Cisco", "f4:ce:46": "Samsung",
    "00:15:99": "Samsung", "00:1d:25": "Samsung", "40:4e:36": "Huawei",
    "00:e0:fc": "Huawei", "70:8b:cd": "Huawei", "00:1e:10": "Huawei",
    "64:09:80": "Xiaomi", "50:8f:4c": "Xiaomi", "00:9e:c8": "Xiaomi",
    "00:0c:e7": "MediaTek", "00:90:4c": "Realtek", "52:54:00": "QEMU (virtuel)",
    "00:50:56": "VMware (virtuel)", "00:05:5d": "Intel", "34:13:e8": "Intel",
}

# Si mac-vendor-lookup est un jour installable sur ta version de Python, il prend le relais
# et la table locale ne sert plus que de secours.
try:
    from mac_vendor_lookup import MacLookup
    _constructeurs = MacLookup()
except Exception:
    _constructeurs = None

CHIFFREMENTS = {2: "TKIP", 4: "CCMP", 8: "GCMP", 9: "GCMP-256"}
AKM = {1: "802.1X", 2: "PSK", 4: "FT-802.1X", 5: "FT-PSK", 8: "SAE", 9: "FT-SAE", 18: "OWE"}


def _exiger_scapy():
    if not SCAPY:
        raise actions.ActionErreur("Le scan passif a besoin de scapy : pip install -r requirements_wifi.txt")


def _constructeur(bssid):
    """Constructeur d'après le préfixe OUI. « inconnu » si le préfixe n'est pas dans la table."""
    if _constructeurs is not None:
        try:
            return _constructeurs.lookup(bssid)
        except Exception:
            pass
    return CONSTRUCTEURS.get(str(bssid)[:8].lower(), "inconnu")


def _lire_rsn(donnees):
    """(chiffrement, akm) depuis l'IE RSN (identifiant 48). « inconnu » si la trame est trop courte."""
    try:
        if len(donnees) < 14:
            return "inconnu", "inconnu"
        groupe = donnees[8:12]
        chiffrement = CHIFFREMENTS.get(groupe[3], "inconnu")
        debut = 12 + 2
        akm = AKM.get(donnees[debut + 3], "inconnu") if debut + 4 <= len(donnees) else "inconnu"
        return chiffrement, akm
    except Exception:
        return "inconnu", "inconnu"


def _trame(paquet):
    if not paquet.haslayer(Dot11Beacon) and not paquet.haslayer(Dot11ProbeResp):
        return None

    ssid, canal = "", None
    securite, chiffrement, akm, pmf, wps = "OUVERT", None, None, False, False

    element = paquet.getlayer(Dot11Elt)
    while element:
        if element.ID == 0:
            ssid = element.info.decode("utf-8", "ignore")
        elif element.ID == 3 and element.info:
            canal = element.info[0]
        elif element.ID == 48:
            securite = "WPA2/WPA3"
            chiffrement, akm = _lire_rsn(bytes(element.info))
            if akm in ("SAE", "FT-SAE"):
                securite = "WPA3-SAE"
            if len(element.info) > 14:
                capacites = int.from_bytes(bytes(element.info[6:8]), "little")
                pmf = bool(capacites & 0x0080)
        elif element.ID == 221 and bytes(element.info[:4]) == b"\x00\x50\xf2\x04":
            wps = True
        elif element.ID == 7 and securite == "OUVERT":
            securite = "WEP"
        element = element.payload.getlayer(Dot11Elt) if element.payload else None

    if securite == "OUVERT" and paquet.haslayer(Dot11Beacon):
        capacites = int.from_bytes(bytes(paquet[Dot11Beacon].cap), "little")
        if capacites & 0x0010:
            securite = "WEP"

    return {
        "bssid": paquet[Dot11].addr3,
        "ssid": ssid,
        "masque": ssid == "",
        "canal": canal,
        "signal": getattr(paquet, "dBm_AntSignal", None),
        "securite": securite,
        "chiffrement": chiffrement,
        "akm": akm,
        "pmf": pmf,
        "wps": wps,
        "constructeur": _constructeur(paquet[Dot11].addr3),
        "vu_a": time.time(),
    }


def scan_passif(iface, duree=45):
    """Écoute `duree` secondes, déduplique par BSSID, renvoie les AP du plus fort au plus faible."""
    _exiger_scapy()
    trouves = {}

    def traiter(paquet):
        info = _trame(paquet)
        if not info:
            return
        bssid = info["bssid"]
        if bssid in trouves:
            if info["signal"] and (trouves[bssid]["signal"] is None or info["signal"] > trouves[bssid]["signal"]):
                trouves[bssid]["signal"] = info["signal"]
            trouves[bssid]["balises"] = trouves[bssid].get("balises", 0) + 1
        else:
            info["balises"] = 1
            trouves[bssid] = info

    sniff(iface=iface, prn=traiter, store=False, timeout=int(duree))
    return sorted(trouves.values(), key=lambda ap: ap.get("signal") or -999, reverse=True)


def scan_avec_saut(iface, duree=45):
    """Scan complet : carte en moniteur, saut de canaux, puis retour en mode normal."""
    carte = plateforme.radio(iface)
    carte.mode_moniteur()
    try:
        with plateforme.SautCanaux(carte):
            return scan_passif(carte.interface_scapy(), duree)
    finally:
        try:
            carte.mode_normal()
        except Exception:
            pass


def enregistrer(aps, nom="scan"):
    """Écrit le scan en JSON dans l'espace de travail (traçabilité, réutilisation par analyse.py)."""
    chemin = plateforme.dossier_audits() / (nom + ".json")
    chemin.write_text(json.dumps(aps, indent=2, ensure_ascii=False), encoding="utf-8")
    return chemin


def charger(nom):
    chemin = plateforme.dossier_audits() / (nom + ".json")
    if not chemin.is_file():
        raise actions.ActionErreur("Aucun scan enregistré sous le nom « " + nom + " ».")
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except ValueError:
        raise actions.ActionErreur("Le scan « " + nom + " » est illisible.")