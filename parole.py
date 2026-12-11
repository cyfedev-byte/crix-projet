"""
parole.py : Crix PARLE avec la voix de Windows, quoi qu'il arrive aux modules du micro.

Avant, la voix ne marchait que si TOUS les modules (micro, reconnaissance, synthèse) étaient installés : s'il en manquait un seul,
Crix restait muet. Ici, la parole est indépendante :
  1. pyttsx3 (voix de Windows, SAPI5) s'il est installé et fonctionne ;
  2. sinon PowerShell + System.Speech (déjà présent dans Windows, rien à installer) ;
  3. sinon une erreur claire qui dit quoi faire.
Le texte est donné à PowerShell par l'entrée standard (jamais dans la ligne de commande : aucune injection possible).
"""
import os
import re
import shutil
import subprocess


class ParoleErreur(Exception):
    pass


_etat = {"pyttsx3_ko": False, "moteur": None, "compte": 0, "voix_id": "?"}

SCRIPT_PS = (
    "[Console]::InputEncoding=[Text.Encoding]::UTF8;"
    "Add-Type -AssemblyName System.Speech;"
    "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
    "try{$s.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::NotSet,[System.Speech.Synthesis.VoiceAge]::NotSet,0,[Globalization.CultureInfo]'fr-FR')}catch{};"
    "$s.Rate=0;$t=[Console]::In.ReadToEnd();$s.Speak($t)"
)


def nettoyer(texte):
    """Prépare le texte : ponctuation et symboles ne sont pas lus et ne créent aucune pause (seule l'apostrophe d'un mot reste)."""
    texte = re.sub(r"(?<=\d)[.,](?=\d)", " virgule ", str(texte))
    texte = re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf]", " ", texte)
    texte = re.sub(r"[’`]", "'", texte)
    texte = re.sub(r"(?<![\w])'|'(?![\w])", " ", texte)
    texte = re.sub(r"[.,;:!?…()\[\]{}«»\"“”*_#>~|/\\<=+@&%$^\-–—•·▪►]+", " ", texte)
    return re.sub(r"\s+", " ", texte).strip()


def _powershell():
    return shutil.which("powershell") or shutil.which("pwsh") or (r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe" if os.path.isfile(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe") else None)


def _par_powershell(texte):
    ps = _powershell()
    if not ps or os.name != "nt":
        raise ParoleErreur("PowerShell n'est pas disponible.")
    drapeaux = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", SCRIPT_PS],
                       input=texte.encode("utf-8"), capture_output=True, timeout=120, creationflags=drapeaux)
    if r.returncode != 0:
        raise ParoleErreur("La voix PowerShell a échoué : " + r.stderr.decode("utf-8", "replace").strip()[:200])


def _voix_francaise(pyttsx3):
    if _etat["voix_id"] == "?":
        trouvee = None
        moteur = pyttsx3.init()
        for v in moteur.getProperty("voices"):
            identite = (v.id + " " + v.name).lower()
            if "french" in identite or "fr-" in identite or "fran" in identite or "hortense" in identite or "julie" in identite or "paul" in identite:
                trouvee = v.id
                break
        _etat["voix_id"] = trouvee
    return _etat["voix_id"]


def _par_pyttsx3(texte):
    import pyttsx3
    if _etat["moteur"] is None or _etat["compte"] >= 40:
        _etat["moteur"] = pyttsx3.init()
        voix = _voix_francaise(pyttsx3)
        if voix is not None:
            _etat["moteur"].setProperty("voice", voix)
        _etat["moteur"].setProperty("rate", 180)
        _etat["compte"] = 0
    _etat["compte"] += 1
    _etat["moteur"].say(texte)
    _etat["moteur"].runAndWait()


def parler(texte):
    """Lit `texte` à voix haute avec la voix de Windows (hors ligne)."""
    texte = nettoyer(texte)
    if not texte:
        return
    derniere = None
    if not _etat["pyttsx3_ko"]:
        try:
            _par_pyttsx3(texte)
            return
        except ImportError:
            _etat["pyttsx3_ko"] = True
        except Exception as erreur:
            _etat["moteur"] = None
            _etat["pyttsx3_ko"] = True          # on ne réessaie plus : PowerShell prend le relais pour de bon
            derniere = erreur
    try:
        _par_powershell(texte)
    except ParoleErreur as erreur:
        raise ParoleErreur("Je n'arrive pas à parler. " + str(erreur) + (" (pyttsx3 : " + str(derniere) + ")" if derniere else "")
                           + " Installe la voix : pip install pyttsx3, et vérifie Paramètres > Heure et langue > Voix.")
    except Exception as erreur:
        raise ParoleErreur("Je n'arrive pas à parler : " + str(erreur))


def disponible():
    """Vrai si au moins une des deux méthodes peut exister sur ce PC."""
    try:
        import pyttsx3  # noqa: F401
        return True
    except ImportError:
        return os.name == "nt" and _powershell() is not None


def diagnostic():
    """Phrase qui explique l'état de la voix (utile quand « Crix ne parle pas »)."""
    morceaux = []
    try:
        import pyttsx3  # noqa: F401
        morceaux.append("pyttsx3 installé")
    except ImportError:
        morceaux.append("pyttsx3 absent (PowerShell sera utilisé)")
    morceaux.append("PowerShell " + ("disponible" if (os.name == "nt" and _powershell()) else "indisponible"))
    return ", ".join(morceaux) + "."
