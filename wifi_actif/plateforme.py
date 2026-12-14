"""
Tout ce qui dépend du système, isolé ici et nulle part ailleurs.

Ce fichier est la seule couture entre la base Windows de Crix et la radio active.

Nuance importante : sur Windows, la présence de WlanHelper prouve que l'OUTIL est là, pas
que le PILOTE accepte le moniteur. On autorise donc l'essai, et c'est l'appel réel qui
tranche. Sous Linux, le type réel de l'interface est vérifié après bascule.

Un cache de 30 secondes évite de relancer netsh et d'importer scapy à chaque action.
"""

import os
import re
import shutil
import subprocess
import sys
import threading
import time

import actions
import outils

DELAI = 15
DOSSIER_AUDITS = "audits_wifi"
DUREE_CACHE = 30
_cache = {}


def _en_cache(cle, calcul):
    maintenant = time.time()
    if cle in _cache and maintenant - _cache[cle][0] < DUREE_CACHE:
        return _cache[cle][1]
    valeur = calcul()
    _cache[cle] = (maintenant, valeur)
    return valeur


def oublier_cache():
    _cache.clear()


# ---------------------------------------------------------------------------
# Système et privilèges
# ---------------------------------------------------------------------------

def systeme():
    if os.name == "nt":
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    if sys.platform == "darwin":
        return "macos"
    return "inconnu"


def administrateur():
    """root sous Linux, membre du groupe Administrateurs sous Windows."""
    if systeme() == "linux":
        try:
            return os.geteuid() == 0
        except AttributeError:
            return False
    if systeme() == "windows":
        try:
            import ctypes
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False
    return False


def _lancer(commande, delai=DELAI, verifier=True):
    """Commande système, sans shell, arguments séparés. `verifier` lève si le code retour est non nul."""
    try:
        resultat = subprocess.run(commande, capture_output=True, timeout=delai, shell=False,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except FileNotFoundError:
        raise actions.ActionErreur("Commande système introuvable : " + commande[0])
    except subprocess.TimeoutExpired:
        raise actions.ActionErreur("La commande « " + commande[0] + " » a mis trop de temps à répondre.")
    sortie = (resultat.stdout + resultat.stderr).decode("utf-8", errors="replace")
    if verifier and resultat.returncode != 0:
        raise actions.ActionErreur("« " + commande[0] + " » a échoué : " + sortie.strip()[:200])
    return sortie


def _exiger(outil):
    if shutil.which(outil) is None:
        raise actions.ActionErreur("L'outil « " + outil + " » n'est pas installé (paquet à installer).")


def _wlanhelper():
    """WlanHelper.exe est livré par Npcap : c'est lui qui demande la bascule au pilote."""
    trouve = shutil.which("WlanHelper")
    if trouve:
        return trouve
    for base in (os.environ.get("SystemRoot", r"C:\Windows"), r"C:\Program Files\Npcap"):
        essai = os.path.join(base, "System32", "Npcap", "WlanHelper.exe") \
            if base.lower().endswith("windows") else os.path.join(base, "WlanHelper.exe")
        if os.path.isfile(essai):
            return essai
    return None


# ---------------------------------------------------------------------------
# Capacités
# ---------------------------------------------------------------------------

def _scapy_installe():
    try:
        import scapy  # noqa: F401
        return True
    except ImportError:
        return False


def _capacites():
    sys_ = systeme()
    cap = {
        "systeme": sys_,
        "administrateur": administrateur(),
        "scapy": _scapy_installe(),
        "moniteur": False,
        "moniteur_outil": False,
        "emission": False,
        "cassage": False,
        "jumeau": False,
        "manques": [],
        "raisons": {},
    }
    if sys_ == "linux":
        cap["moniteur_outil"] = shutil.which("iw") is not None
        cap["moniteur"] = cap["moniteur_outil"]
        if not cap["moniteur"]:
            cap["manques"].append("iw")
            cap["raisons"]["moniteur"] = "le paquet « iw » est absent (apt install iw)"
        cap["emission"] = cap["moniteur"] and cap["scapy"]
        cap["cassage"] = shutil.which("hashcat") is not None or shutil.which("aircrack-ng") is not None
        if not cap["cassage"]:
            cap["manques"].append("hashcat")
            cap["raisons"]["cassage"] = "ni hashcat ni aircrack-ng ne sont installés"
        cap["jumeau"] = shutil.which("hostapd") is not None and shutil.which("dnsmasq") is not None
        if not cap["jumeau"]:
            cap["raisons"]["jumeau"] = "hostapd et dnsmasq sont nécessaires (AP logiciel)"
    elif sys_ == "windows":
        cap["moniteur_outil"] = _wlanhelper() is not None
        cap["moniteur"] = cap["moniteur_outil"]
        if not cap["moniteur_outil"]:
            cap["raisons"]["moniteur"] = ("WlanHelper est absent : Npcap n'est pas installé en variante OEM. "
                                          "Le pilote ne peut pas passer la carte en mode moniteur.")
        cap["emission"] = cap["moniteur"] and cap["scapy"]
        cap["cassage"] = shutil.which("hashcat") is not None
        if not cap["cassage"]:
            cap["raisons"]["cassage"] = "hashcat n'est pas installé"
        cap["raisons"]["jumeau"] = "hostapd est un démon Linux : le jumeau demande WSL ou une machine Linux"
    else:
        cap["raisons"]["moniteur"] = "système non pris en charge pour la radio active"

    if not cap["administrateur"]:
        cap["raisons"]["privileges"] = ("droits administrateur nécessaires (sudo sous Linux, "
                                        "terminal administrateur sous Windows)")
    return cap


def capacites():
    """Version en cache de _capacites()."""
    return _en_cache("capacites", _capacites)


def diagnostic():
    """Texte lisible sur l'état de la compétence sur CETTE machine."""
    cap = capacites()
    lignes = ["Compétence Wi-Fi active sur ce PC :", "- système : " + cap["systeme"]]
    lignes.append("- droits administrateur : " + ("oui" if cap["administrateur"] else "NON"))
    lignes.append("- paquets radio (scapy) : " + ("oui" if cap["scapy"] else "non"))
    lignes.append("- outil de bascule (WlanHelper) : " + ("présent" if cap.get("moniteur_outil") else "absent"))
    lignes.append("- mode moniteur autorisé par l'outil : " + ("oui" if cap["moniteur"] else "non"))
    lignes.append("- pilote acceptant le moniteur : inconnu tant qu'on n'a pas essayé")
    lignes.append("- émission de trames : " + ("oui" if cap["emission"] else "non"))
    lignes.append("- cassage de mot de passe : " + ("oui" if cap["cassage"] else "non"))
    lignes.append("- point d'accès jumeau : " + ("oui" if cap["jumeau"] else "non"))
    for nom, raison in cap["raisons"].items():
        lignes.append("  · " + nom + " : " + raison)
    if cap["manques"]:
        lignes.append("À installer : pip install -r requirements_wifi.txt"
                      + ("  (Linux : sudo apt install iw hashcat hostapd dnsmasq)" if cap["systeme"] == "linux" else ""))
    if not cap["emission"]:
        lignes.append("Sans émission, l'audit DÉFENSIF reste utilisable : « audite mon wifi » lit la "
                      "configuration des réseaux connus, sans toucher à la carte.")
    return "\n".join(lignes)


def pret(moniteur=False, emission=False, cassage=False, jumeau=False):
    """None si tout est disponible, sinon un message français prêt à afficher."""
    cap = capacites()
    if not cap["administrateur"]:
        return ("La compétence Wi-Fi active a besoin des droits administrateur : "
                + ("relance Crix avec sudo." if cap["systeme"] == "linux"
                   else "relance Crix depuis un terminal « Exécuter en tant qu'administrateur »."))
    for drapeau, nom in ((moniteur, "moniteur"), (emission, "émission"), (cassage, "cassage"), (jumeau, "jumeau")):
        if drapeau and not cap[nom]:
            return ("Impossible ici : " + cap["raisons"].get(nom, "brique indisponible")
                    + ".\n\n" + diagnostic())
    if not cap["scapy"] and (moniteur or emission):
        return "Le module scapy est nécessaire : pip install -r requirements_wifi.txt"
    return None


# ---------------------------------------------------------------------------
# Cartes réseau
# ---------------------------------------------------------------------------

def _interfaces():
    try:
        if systeme() == "linux":
            sortie = _lancer(["iw", "dev"])
            return re.findall(r"Interface (\S+)", sortie)
        if systeme() == "windows":
            sortie = _lancer(["netsh", "wlan", "show", "interfaces"])
            return [m.strip() for m in re.findall(r"^\s*(?:Name|Nom)\s*:\s*(.+)$", sortie, re.M)]
    except actions.ActionErreur:
        pass
    return []


def interfaces():
    """Version en cache de _interfaces()."""
    return _en_cache("interfaces", _interfaces)


def interface_par_defaut():
    noms = interfaces()
    if not noms:
        raise actions.ActionErreur("Aucune carte Wi-Fi détectée sur ce PC.")
    return noms[0]


def interface_amont():
    """Interface par laquelle le PC sort sur internet (pour le NAT du jumeau)."""
    try:
        sortie = _lancer(["ip", "route", "show", "default"])
        trouve = re.search(r"\bdev\s+(\S+)", sortie)
        if trouve:
            return trouve.group(1)
    except actions.ActionErreur:
        pass
    return None


def dossier_audits():
    """Tous les artefacts (pcap, hash, rapports) restent dans l'espace de travail."""
    dossier = outils.DOSSIER_TRAVAIL.resolve() / DOSSIER_AUDITS
    dossier.mkdir(parents=True, exist_ok=True)
    return dossier


# ---------------------------------------------------------------------------
# Radio
# ---------------------------------------------------------------------------

class Radio:
    """Pilotage de la carte. Les deux implémentations exposent la même interface."""

    def __init__(self, iface):
        self.iface = iface

    def mode_moniteur(self):
        raise NotImplementedError

    def mode_normal(self):
        raise NotImplementedError

    def mode_point_acces(self):
        raise NotImplementedError

    def canal(self, numero):
        raise NotImplementedError

    def canaux(self):
        return list(range(1, 14))

    def interface_scapy(self):
        return self.iface


class RadioLinux(Radio):
    def _sh(self, *args, verifier=True):
        return _lancer(list(args), verifier=verifier)

    def _type(self):
        try:
            return re.search(r"type\s+(\S+)", _lancer(["iw", "dev", self.iface, "info"])).group(1)
        except Exception:
            return "?"

    def mode_moniteur(self):
        _exiger("iw")
        _exiger("ip")
        self._sh("nmcli", "device", "set", self.iface, "managed", "no", verifier=False)
        self._sh("ip", "link", "set", self.iface, "down", verifier=False)
        self._sh("iw", "dev", self.iface, "set", "type", "monitor")
        self._sh("ip", "link", "set", self.iface, "up")
        time.sleep(0.4)
        type_actuel = self._type()
        if type_actuel != "monitor":
            raise actions.ActionErreur("Le pilote n'a pas basculé la carte en moniteur (type resté « "
                                       + type_actuel + " »).")
        return self.iface

    def mode_normal(self):
        self._sh("ip", "link", "set", self.iface, "down", verifier=False)
        self._sh("iw", "dev", self.iface, "set", "type", "managed", verifier=False)
        self._sh("ip", "link", "set", self.iface, "up", verifier=False)
        self._sh("nmcli", "device", "set", self.iface, "managed", "yes", verifier=False)

    def mode_point_acces(self):
        self._sh("ip", "link", "set", self.iface, "down", verifier=False)
        self._sh("iw", "dev", self.iface, "set", "type", "__ap")
        self._sh("ip", "link", "set", self.iface, "up", verifier=False)

    def canal(self, numero):
        _exiger("iw")
        self._sh("iw", "dev", self.iface, "set", "channel", str(int(numero)))

    def canaux(self):
        try:
            sortie = _lancer(["iw", "dev", self.iface, "info"])
            phy = re.search(r"wiphy (\d+)", sortie)
            if not phy:
                return list(range(1, 14))
            dump = _lancer(["iw", "phy", "phy" + phy.group(1), "info"])
        except actions.ActionErreur:
            return list(range(1, 14))
        canaux, courant = [], None
        for ligne in dump.splitlines():
            trouve = re.search(r"^\s*\* (\d{4}) MHz \[(\d+)\]", ligne)
            if trouve:
                courant = int(trouve.group(2))
            elif courant and "disabled" not in ligne:
                canaux.append(courant)
                courant = None
        return canaux or list(range(1, 14))


class RadioWindows(Radio):
    def _wlan(self, outil, *args):
        sortie = _lancer([outil, self.iface] + list(args))
        if "Error" in sortie:
            raise actions.ActionErreur("Le pilote refuse la bascule (code 50 = non pris en charge). "
                                       "Les cartes Intel AC 9xxx n'implémentent pas le mode moniteur : "
                                       "il faut une clé USB Atheros AR9271 ou MediaTek MT7612U.")
        return sortie

    def _exiger_npcap(self):
        outil = _wlanhelper()
        if outil is None:
            raise actions.ActionErreur(
                "Le mode moniteur sous Windows demande Npcap en variante OEM (elle seule fournit WlanHelper), "
                "et une carte dont le pilote accepte le moniteur. Sans ça, l'audit défensif reste disponible.")
        return outil

    def mode_moniteur(self):
        self._wlan(self._exiger_npcap(), "mode", "monitor")

    def mode_normal(self):
        self._wlan(self._exiger_npcap(), "mode", "managed")

    def mode_point_acces(self):
        raise actions.ActionErreur("Le mode point d'accès (jumeau) demande Linux : utilise WSL ou une machine Linux.")

    def canal(self, numero):
        self._wlan(self._exiger_npcap(), "channel", str(int(numero)))

    def interface_scapy(self):
        """scapy n'accepte pas « Wi-Fi » sous Windows : il lui faut le nom de périphérique Npcap."""
        try:
            from scapy.arch.windows import get_windows_if_list
        except Exception:
            return self.iface
        for carte in get_windows_if_list():
            if self.iface.lower() in str(carte.get("name", "")).lower():
                return carte.get("guid") or carte.get("name") or self.iface
        return self.iface


def radio(iface=None):
    iface = iface or interface_par_defaut()
    if systeme() == "linux":
        return RadioLinux(iface)
    if systeme() == "windows":
        return RadioWindows(iface)
    raise actions.ActionErreur("Radio active non prise en charge sur ce système.")


class SautCanaux(threading.Thread):
    """Saut de canal en tâche de fond : indispensable pour écouter sans rater d'AP."""

    def __init__(self, carte, sejour=0.25, canaux=None):
        super().__init__(daemon=True)
        self.carte = carte
        self.sejour = sejour
        self.canaux = canaux or carte.canaux()
        self._arret = threading.Event()

    def run(self):
        while not self._arret.is_set():
            for canal in self.canaux:
                if self._arret.is_set():
                    return
                try:
                    self.carte.canal(canal)
                except Exception:
                    pass
                time.sleep(self.sejour)

    def stop(self):
        self._arret.set()
        self.join(timeout=3)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.stop()