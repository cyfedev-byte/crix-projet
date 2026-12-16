"""
Compréhension des demandes Wi-Fi ACTIVES, et des deux compétences de production
(maquette -> site, pièce jointe -> base de travail).

Ce module ne réclame que ses propres demandes. Tout ce que le routeur sait déjà faire
(« quel est mon wifi », « connecte-toi », « audite mon wifi », « reproduis cette page »)
continue de lui appartenir — on ne double pas.
"""

import re

GENRES = {"wifi_actif_etat", "wifi_actif_scan", "wifi_actif_audit", "wifi_actif_capture",
          "wifi_actif_casser", "wifi_actif_deauth", "wifi_actif_beacon", "wifi_actif_jumeau",
          "wifi_actif_arreter", "wifi_actif_connecter", "maquette_site", "piece_base"}

BSSID = r"\b([0-9a-f]{2}(?::[0-9a-f]{2}){5})\b"

MOTS_VIDES_SSID = {"avec", "le", "la", "les", "mot", "ce", "cet", "cette", "sur", "au", "a",
                   "du", "de", "des", "mon", "ma", "mes", "trouve", "trouvee"}


def _canal(n):
    trouve = re.search(r"\bcanal\s*(\d{1,3})\b|\bsur le canal\s*(\d{1,3})\b", n)
    if trouve:
        return int(trouve.group(1) or trouve.group(2))
    return None


def _bssid(n):
    trouve = re.search(BSSID, n)
    return trouve.group(1) if trouve else None


def _duree(n, defaut):
    trouve = re.search(r"\b(\d{1,4})\s*(?:secondes|seconde|s)\b", n)
    return int(trouve.group(1)) if trouve else defaut


def analyser(original, n):
    # --- Maquette : construire un site à partir d'une image jointe
    if re.search(r"\b(?:maquette|maquettes?|capture d ecran|screenshot)\b", n) and \
            re.search(r"\b(?:cree|creer|construis|construire|reproduis|reproduire|fais|faire|"
                      r"genere|generer|transforme|adapte|realise|site)\b", n):
        return {"type": "maquette_site", "demande": original.strip()}

    # --- Pièce jointe prise comme base de travail
    if re.search(r"\b(?:prends?|utilise|pars de|base[- ]toi sur|modifie|corrige|ameliore|"
                 r"complete|reprends?)\b", n) and \
            re.search(r"\b(?:ce fichier|le fichier joint|ce document|ce zip|ce projet|"
                      r"fichier joint|cette piece jointe)\b", n):
        return {"type": "piece_base"}

    # --- Capacités / diagnostic de la compétence
    if re.search(r"\b(?:capacites?|diagnostic|etat)\b.*\bwi ?-?fi actif\b"
                 r"|\bwi ?-?fi actif\b.*\b(?:capacites?|peut|sais)\b"
                 r"|\bcompetence wi ?-?fi active\b", n):
        return {"type": "wifi_actif_etat"}

    # --- Arrêt
    if re.search(r"\b(?:stoppe?|arrete\w*|coupe|stop)\b", n) and \
            re.search(r"\b(?:audit|scan|deauth|flood|jumeau|balises)\b", n):
        return {"type": "wifi_actif_arreter"}

    # --- Jumeau
    if re.search(r"\b(?:jumeau|jumele\w*|evil ?-? ?twin|faux (?:point d acces|ap|reseau))\b", n):
        brut = re.search(r"\b(?:reseau|ssid|wifi)\s+(?:nomme\s+|appele\s+)?([^\s,;]+)", n)
        ssid = brut.group(1) if brut else ""
        if ssid in MOTS_VIDES_SSID:
            ssid = ""
        return {"type": "wifi_actif_jumeau", "ssid": ssid, "canal": _canal(n) or 6}

    # --- Cassage
    if re.search(r"\b(?:casse|casser|craque\w*|crack\w*|devine\w*)\b", n) and \
            re.search(r"\b(?:wi ?-?fi|mot de passe|cle|wpa|handshake|pcap)\b", n):
        masque = re.search(r"\bmasque\s+(\S+)", n)
        fichier = re.search(r"([\w\-.]+\.(?:pcap|hc22000|cap))\b", n)
        dictionnaire = re.search(r"\b(?:dictionnaire|wordlist)\s+(\S+)", n)
        return {"type": "wifi_actif_casser",
                "fichier": fichier.group(1) if fichier else None,
                "masque": masque.group(1) if masque else None,
                "dictionnaire": dictionnaire.group(1) if dictionnaire else None}

    # --- Capture de handshake
    if re.search(r"\b(?:capture\w*|poignee de main|handshake|pmkid)\b", n):
        client = re.search(r"\bclient\s+" + BSSID, n)
        return {"type": "wifi_actif_capture", "bssid": _bssid(n),
                "client": client.group(1) if client else None,
                "duree": _duree(n, 90)}

    # --- Connexion avec un mot de passe déjà trouvé
    if re.search(r"\b(?:connecte\w*|branche\w*|associe\w*)\b", n) and \
            re.search(r"\bmot de passe (?:trouve|trouvee)\b|\bavec (?:le|ce) mot de passe\b|\bsur ce reseau\b", n):
        brut = re.search(r"\b(?:a|sur|au reseau|au wifi)\s+([^\s,;]+)", n)
        ssid = brut.group(1) if brut else ""
        if ssid in MOTS_VIDES_SSID:
            ssid = ""
        return {"type": "wifi_actif_connecter", "ssid": ssid}

    # --- Déauth
    if re.search(r"\b(?:deauth\w*|deauthentifie\w*|ejecte\w*)\b", n) or \
            re.search(r"\bdeconnecte (?:tous|les clients|les appareils)\b", n):
        tours = re.search(r"\b(\d{1,3})\s*(?:tours|fois)\b", n)
        return {"type": "wifi_actif_deauth", "bssid": _bssid(n),
                "tours": int(tours.group(1)) if tours else 20}

    # --- Flood de balises
    if re.search(r"\b(?:flood\w*|inonde\w*|noye\w*|sature\w*)\b.*\b(?:balises?|ssid|reseaux|beacon)\b", n) or \
            re.search(r"\bfaux (?:reseaux|ssid|balises)\b", n):
        return {"type": "wifi_actif_beacon", "duree": _duree(n, 30)}

    # --- Audit (actif ou complet)
    if re.search(r"\baudit\w*\b|\bscann?\w*\b", n) and \
            re.search(r"\bactif\w*\b|\bcomplet\w*\b|\bapprofondi\w*\b", n) and \
            re.search(r"\bwi ?-?fi\b|\breseaux\b", n):
        return {"type": "wifi_actif_audit", "duree": _duree(n, 45)}

    # --- Scan (écoute seule)
    if re.search(r"\bscann?e\w*\s+(?:les\s+)?(?:reseaux|alentours)\b"
                 r"|\becoute\w*\s+(?:les\s+|le\s+)?(?:reseaux|wifi|alentours)\b"
                 r"|\bscan actif\b|\bqui emet\b|\bcapte les reseaux\b", n):
        return {"type": "wifi_actif_scan", "duree": _duree(n, 45)}

    return None