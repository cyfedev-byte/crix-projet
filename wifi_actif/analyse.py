"""
Moteur de risque : la configuration observée devient des constats chiffrés et corrigeables.

FUSION ASSUMÉE : règles d'analyze.py (WPS, PMF absent, AP pirate, canal saturé) et règles
d'audit_wifi.py (ouvert, WEP, TKIP, SSID d'usine). Une seule échelle, un seul score.

POINT CRUCIAL : certaines règles dépendent de PLUSIEURS réseaux à la fois. Les appeler AP
par AP les rend muettes. analyser_liste() analyse l'ensemble une fois, puis ventile.
"""

SSID_USINE = ("linksys", "netgear", "dlink", "belkin", "tp-link", "tplink", "livebox-",
              "freebox-", "sfr_", "bbox-", "orange", "asus", "wifi-", "default")

POIDS = {"CRITIQUE": 40, "ÉLEVÉ": 20, "MOYEN": 10, "FAIBLE": 4, "INFO": 0}

REGLES = {
    "OUVERT": ("CRITIQUE", "Réseau ouvert : tout le trafic circule en clair, à la portée de n'importe qui.",
               "Active WPA2-CCMP ou WPA3-SAE avec une vraie phrase de passe, et isole les invités."),
    "WEP": ("ÉLEVÉ", "WEP se casse en quelques minutes avec les outils d'aujourd'hui.",
            "Passe en WPA2-CCMP ou WPA3 ; si la box ne sait faire que du WEP, elle est à remplacer."),
    "TKIP": ("MOYEN", "TKIP est un chiffrement hérité, plus faible et plus lent que CCMP.",
             "Force le mode « WPA2-AES » dans l'administration de la box et désactive TKIP."),
    "WPS": ("ÉLEVÉ", "WPS actif : la méthode du PIN se contourne (PixieDust, PIN par force brute).",
            "Désactive WPS, ou passe en WPS2 avec verrouillage après quelques échecs."),
    "SANS_PMF": ("MOYEN", "802.11w (PMF) absent : les trames de déconnexion forgées et le faux AP sont facilités.",
                 "Active PMF en obligatoire sur WPA3, en optionnel sur WPA2."),
    "SSID_USINE": ("FAIBLE", "Nom de réseau d'usine : il trahit souvent une configuration jamais retouchée.",
                   "Renomme le SSID et change l'identifiant et le mot de passe d'administration de la box."),
    "MASQUE": ("INFO", "SSID masqué : fausse protection, mais ça réduit le bruit autour.",
               "À garder seulement si tu y tiens, sinon rends le SSID visible."),
    "AP_PIRATE": ("ÉLEVÉ", "Même SSID annoncé par plusieurs BSSID ou plusieurs sécurités : possible faux AP.",
                  "Vérifie chaque BSSID ; en entreprise, ajoute une détection d'AP pirate (WIDS)."),
    "CANAL_SATURE": ("FAIBLE", "Canal 2,4 GHz encombré : collisions, débit instable.",
                     "Bascule en 5 GHz, ou réduis la largeur de canal, ou choisis un canal libre."),
}


def niveau(note):
    if note >= 70:
        return "CRITIQUE"
    if note >= 45:
        return "ÉLEVÉ"
    if note >= 20:
        return "MOYEN"
    if note:
        return "FAIBLE"
    return "BON"


def analyser(aps):
    """Renvoie {note, niveau, constats, compte, nombre_ap} à partir d'une liste d'AP."""
    constats, vus = [], set()

    def ajouter(regle, bssid, detail=""):
        gravite, description, correction = REGLES[regle]
        cle = (regle, bssid)
        if cle in vus:
            return
        vus.add(cle)
        constats.append({"regle": regle, "gravite": gravite, "bssid": bssid,
                         "description": description, "correction": correction, "detail": detail})

    par_ssid, par_canal = {}, {}
    for ap in aps:
        bssid, securite = ap.get("bssid", "?"), ap.get("securite", "OUVERT")
        if securite == "OUVERT":
            ajouter("OUVERT", bssid)
        if securite == "WEP":
            ajouter("WEP", bssid)
        if securite in ("WPA2/WPA3", "WPA3-SAE") and ap.get("chiffrement") == "TKIP":
            ajouter("TKIP", bssid)
        if ap.get("wps"):
            ajouter("WPS", bssid)
        if securite in ("WPA2/WPA3", "WPA3-SAE") and not ap.get("pmf"):
            ajouter("SANS_PMF", bssid)
        if ap.get("ssid") and ap["ssid"].lower().startswith(SSID_USINE):
            ajouter("SSID_USINE", bssid, ap["ssid"])
        if ap.get("masque"):
            ajouter("MASQUE", bssid)
        if ap.get("ssid"):
            par_ssid.setdefault(ap["ssid"], set()).add((bssid, securite))
        if ap.get("canal") and ap["canal"] <= 14:
            par_canal[ap["canal"]] = par_canal.get(ap["canal"], 0) + 1

    for ssid, entrees in par_ssid.items():
        if len(entrees) > 1:
            for bssid, _ in entrees:
                ajouter("AP_PIRATE", bssid, "SSID « " + ssid + " » annoncé par " + str(len(entrees)) + " BSSID")
    for canal, nombre in par_canal.items():
        if nombre >= 4:
            ajouter("CANAL_SATURE", "*", "canal " + str(canal) + " : " + str(nombre) + " AP")

    note = min(sum(POIDS[c["gravite"]] for c in constats), 100)
    return {
        "note": note,
        "niveau": niveau(note),
        "constats": sorted(constats, key=lambda c: -POIDS[c["gravite"]]),
        "compte": {g: sum(1 for c in constats if c["gravite"] == g) for g in POIDS},
        "nombre_ap": len(aps),
    }


def analyser_liste(aps):
    """Analyse GLOBALE puis ventilation par AP : indispensable aux règles multi-réseaux."""
    global_ = analyser(aps)
    par_bssid = {}
    for constat in global_["constats"]:
        par_bssid.setdefault(constat["bssid"], []).append(constat)
    resultats = []
    for ap in aps:
        constats = par_bssid.get(ap.get("bssid"), [])
        note = min(sum(POIDS[c["gravite"]] for c in constats), 100)
        resultats.append({"note": note, "niveau": niveau(note), "constats": constats,
                          "compte": {}, "nombre_ap": len(aps)})
    return resultats


def depuis_netsh(resultats_audit_wifi):
    """Convertit les rapports d'audit_wifi.py au même format, pour un rapport unique."""
    constats = []
    for resultat in resultats_audit_wifi:
        for constat in resultat.get("constats", []):
            constats.append({"regle": "NETSH", "gravite": constat["gravite"],
                             "bssid": resultat.get("reseau", "?"),
                             "description": constat["titre"], "correction": constat["correction"],
                             "detail": "authentification " + str(resultat.get("authentification"))})
    note = min(sum(POIDS[c["gravite"]] for c in constats), 100)
    return {"note": note, "niveau": niveau(note),
            "constats": sorted(constats, key=lambda c: -POIDS[c["gravite"]]),
            "compte": {g: sum(1 for c in constats if c["gravite"] == g) for g in POIDS},
            "nombre_ap": len(resultats_audit_wifi)}