"""
Cassage hors ligne : le pcap est converti au format 22000 (hcxtools), puis attaqué par
hashcat sur dictionnaire ou masque. aircrack-ng reste en secours si hashcat est absent.

Tout tourne dans le dossier d'audits : plus de « wifi.pot » perdu dans le répertoire courant.
Le délai est plafonné pour qu'un cassage long ne bloque pas Crix indéfiniment.
"""

import shutil

import actions
from . import plateforme

DICTIONNAIRE_DEFAUT = "/usr/share/wordlists/rockyou.txt"


def outils_disponibles():
    return {
        "hcxtools": shutil.which("hcxpcapngtool") is not None,
        "hashcat": shutil.which("hashcat") is not None,
        "aircrack": shutil.which("aircrack-ng") is not None,
    }


def convertir(pcap):
    """pcap -> .hc22000. Échoue clairement si le handshake est incomplet."""
    if shutil.which("hcxpcapngtool") is None:
        raise actions.ActionErreur("hcxpcapngtool manque (paquet hcxtools) : sans lui, le pcap n'est pas exploitable.")
    sortie = pcap.with_suffix(".hc22000")
    plateforme._lancer(["hcxpcapngtool", "-o", str(sortie), str(pcap)], delai=120)
    if not sortie.is_file() or sortie.stat().st_size == 0:
        raise actions.ActionErreur("Aucun hash exploitable : le handshake ou le PMKID est incomplet. "
                                   "Relance la capture, plus près du réseau.")
    return sortie


def casser(fichier, dictionnaire=None, masque=None, regles=None, delai=1800):
    """Renvoie {commande, code, sortie}. Ne lève pas sur échec de cassage (un mot de passe non trouvé n'est pas une erreur)."""
    pot = plateforme.dossier_audits() / "wifi.pot"
    commande = ["hashcat", "-m", "22000", str(fichier), "--potfile-path", str(pot),
                "--status", "--status-timer", "10", "--quiet"]
    if masque:
        commande += ["-a", "3", masque]
    elif dictionnaire:
        commande += [str(dictionnaire)]
        if regles:
            commande += ["-r", regles]
    elif shutil.which("hashcat") and __import__("os").path.isfile(DICTIONNAIRE_DEFAUT):
        commande += [DICTIONNAIRE_DEFAUT]
    else:
        raise actions.ActionErreur("Aucun dictionnaire : indique un fichier de mots de passe, ou un masque "
                                   "du type « ?d?d?d?d?d?d?d?d » pour 8 chiffres.")
    sortie = plateforme._lancer(commande, delai=delai, verifier=False)
    return {"commande": " ".join(commande), "sortie": sortie[-3000:]}


def trouve(fichier):
    """Le mot de passe déjà trouvé pour ce fichier, ou None."""
    if shutil.which("hashcat") is None:
        return None
    pot = plateforme.dossier_audits() / "wifi.pot"
    sortie = plateforme._lancer(["hashcat", "-m", "22000", str(fichier), "--show",
                                 "--potfile-path", str(pot)], verifier=False)
    for ligne in sortie.splitlines():
        morceaux = ligne.strip().split(":")
        if len(morceaux) >= 5 and morceaux[-1]:
            return morceaux[-1]
    return None