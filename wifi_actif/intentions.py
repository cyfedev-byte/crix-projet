"""
Compréhension des demandes Wi-Fi ACTIVES, dans la même forme que les autres modules de Crix :
on renvoie un dictionnaire, ou None pour laisser la main.

DÉLIMITATION IMPORTANTE : ce module ne réclame que les demandes actives. Tout ce que
l'audit défensif sait déjà faire (« quel est mon wifi », « connecte-toi », « audite mon
wifi ») continue d'être traité par intentions.py et audit_wifi.py — on ne double pas.
"""

import re

GENRES = {"wifi_actif_etat", "wifi_actif_scan", "wifi_actif_audit", "wifi_actif_capture",
          "wifi_actif_casser", "wifi_actif_deauth", "wifi_actif_beacon", "wifi_actif_jumeau",
          "wifi_actif_arreter", "wifi_actif_connecter"}

BSSID = r"\b([0-9a-f]{2}(?::[0-9a-f]{2}){5})\b"


def _canal(n):
    trouve = re.search(r"\bcanal\s*(\d{1,3})\b|\bsur le canal\s*(\d{1,3})\b", n)
    if trouve:
        return int(trouve.group(1) or trouve.group(2))
    return None


def _bssid(original, n):
    trouve = re.search(BSSID, n)
    return trouve.group(1) if trouve else None


def analyser(original, n):
    # Capacités / préparation de la compétence
    if re.search(r"\b(?:capacites?|diagnostic|etat)\b.*\bwi ?-?fi actif\b|\bwi ?-?fi actif\b.*\b(?:capacites?|peut|sais)\b"
                 r"|\bcompetence wi ?-?fi active\b", n):
        return {"type": "wifi_actif_etat"}

    if re.search(r"\bstoppe?\b|\barrete\b|\bcoupe\b", n) and re.search(r"\b(?:audit|scan|deauth|flood|jumeau)\b", n):
        return {"type": "wifi_actif_arreter"}

    # Jumeau
    if re.search(r"\b(?:jumeau|jumele\w*|evil ?-? ?twin|faux (?:point d acces|ap|reseau))\b", n):
        ssid = re.search(r"\b(?:reseau|ssid|wifi)\s+(?:nomme\s+|appele\s+)?([^\s,;]+)", n)
        return {"type": "wifi_actif_jumeau",
                "ssid": ssid.group(1) if ssid else "",
                "canal": _canal(n) or 6}

    # Cassage
    if re.search(r"\b(?:casse|casser|craque|craquer|crack\w*|devine\w*)\b", n) and re.search(r"\b(?:wi ?-?fi|mot de passe|cle|wpa)\b", n):
        masque = re.search(r"\bmasque\s+(\S+)", n)
        fichier = re.search(r"([\w\-.]+\.(?:pcap|hc22000|cap))\b", n)
        return {"type": "wifi_actif_casser",
                "fichier": fichier.group(1) if fichier else None,
                "masque": masque.group(1) if masque else None,
                "dictionnaire": (re.search(r"\b(?:dictionnaire|wordlist)\s+(\S+)", n) or [None, None])[1] if re.search(r"\b(?:dictionnaire|wordlist)\s+(\S+)", n) else None}

    # Capture de handshake
    if re.search(r"\b(?:capture\w*|poignee de main|handshake|pmkid)\b", n):
        return {"type": "wifi_actif_capture",
                "bssid": _bssid(original, n),
                "client": (re.search(r"\bclient\s+" + BSSID, n) or [None, None])[1] if re.search(r"\bclient\s+" + BSSID, n) else None,
                "duree": 90}

    # Déauth
    if re.search(r"\b(?:deauth\w*|deauthentifie\w*|deconnecte (?:tous|les clients|les appareils)|ejecte\w*)\b", n):
        return {"type": "wifi_actif_deauth", "bssid": _bssid(original, n),
                "tours": int((re.search(r"\b(\d{1,3})\s*(?:tours|fois)\b", n) or [None, 20])[1]) if re.search(r"\b(\d{1,3})\s*(?:tours|fois)\b", n) else 20}

    # Flood de balises
    if re.search(r"\b(?:flood\w*|inonde\w*|noye\w*|sature\w*)\b.*\b(?:balises?|ssid|reseaux|beacon)\b", n) \
            or re.search(r"\bfaux (?:reseaux|ssid|balises)\b", n):
        return {"type": "wifi_actif_beacon",
                "duree": int((re.search(r"\b(\d{1,4})\s*(?:secondes|s)\b", n) or [None, 30])[1]) if re.search(r"\b(\d{1,4})\s*(?:secondes|s)\b", n) else 30}

    # Audit actif complet
    if re.search(r"\baudit\w*\b|\bscann?\w*\b", n) and re.search(r"\bactif\w*\b|\bcomplet\w*\b|\bapprofondi\w*\b", n) and re.search(r"\bwi ?-?fi\b|\breseaux\b", n):
        return {"type": "wifi_actif_audit", "duree": int((re.search(r"\b(\d{2,3})\s*(?:secondes|s)\b", n) or [None, 45])[1]) if re.search(r"\b(\d{2,3})\s*(?:secondes|s)\b", n) else 45}
    #connecte
    if re.search(r"\bconnecte\b|\bbranche\b|\bassocie\b", n) and re.search(r"\bmot de passe (?:trouve|trouvee|du scan)\b|\bavec (?:le|ce) mot de passe\b|\bsur ce reseau\b", n):
        ssid = re.search(r"\b(?:a|sur|au reseau|au wifi)\s+([^\s,;]+)", n)
        return {"type": "wifi_actif_connecter", "ssid": ssid.group(1) if ssid else ""}

    # Scan actif (écoute seule)
    if re.search(r"\bscann?e\w*\s+(?:les\s+)?(?:reseaux|alentours)\b|\becoute\w*\s+(?:les\s+|le\s+)?(?:reseaux|wifi|alentours)\b"
                 r"|\bscan actif\b|\bqui emet\b|\bcapte les reseaux\b", n):
        return {"type": "wifi_actif_scan", "duree": int((re.search(r"\b(\d{2,3})\s*(?:secondes|s)\b", n) or [None, 45])[1]) if re.search(r"\b(\d{2,3})\s*(?:secondes|s)\b", n) else 45}

    return None