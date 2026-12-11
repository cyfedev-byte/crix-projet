"""
Démarrage automatique de Crix avec Windows.

Crix place un petit fichier « Crix.bat » dans le dossier Démarrage de TON compte Windows (aucun droit
administrateur, rien dans le système). Au démarrage du PC, Crix se lance en arrière-plan, ouvre son interface
et fait son réveil (salutation, heure, batterie, Wi-Fi, internet). Pour l'enlever : « ne lance plus Crix au
démarrage », ou supprime simplement ce fichier.
"""

import os
import sys
from pathlib import Path

DOSSIER_APP = Path(__file__).resolve().parent
NOM = "Crix.bat"


def dossier_demarrage():
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def _python_sans_console():
    exe = Path(sys.executable)
    candidat = exe.with_name("pythonw.exe")
    return candidat if candidat.is_file() else exe


def contenu_bat():
    return ("@echo off\r\nchcp 65001 >nul\r\ncd /d \"" + str(DOSSIER_APP) + "\"\r\n"
            "start \"\" /min \"" + str(_python_sans_console()) + "\" \"" + str(DOSSIER_APP / "serveur.py") + "\" --reveil\r\n")


def est_installe():
    dossier = dossier_demarrage()
    return bool(dossier and (dossier / NOM).is_file())


def installer():
    dossier = dossier_demarrage()
    if dossier is None:
        raise OSError("Le démarrage automatique ne fonctionne que sous Windows.")
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / NOM).write_text(contenu_bat(), encoding="utf-8")
    return dossier / NOM


def retirer():
    dossier = dossier_demarrage()
    if dossier is None or not (dossier / NOM).is_file():
        return False
    (dossier / NOM).unlink()
    return True
