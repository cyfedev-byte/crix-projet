"""
Module Voix de Crix : écouter (micro -> texte) et parler (texte -> voix).

Tout fonctionne hors ligne. Seul le tout premier lancement a besoin d'internet,
pour télécharger une fois le modèle de reconnaissance vocale.
"""

import re

import numpy as np
import parole
import pyttsx3
import sounddevice as sd
from faster_whisper import WhisperModel

# --- Réglages (tu peux les modifier) -----------------------------------------

# Taille du modèle de reconnaissance vocale :
#   "tiny"  = très rapide, comprend moins bien
#   "base"  = bon équilibre pour débuter (environ 150 Mo à télécharger)
#   "small" = comprend mieux le français, mais plus lent (environ 500 Mo)
MODELE_WHISPER = "small"

FREQUENCE = 16000          # fréquence audio attendue par Whisper (Hz)
DUREE_BLOC = 0.1           # on lit le micro par morceaux de 0,1 seconde
SILENCE_POUR_FINIR = 1.2   # secondes de silence qui terminent ta phrase
ATTENTE_MAX_DEBUT = 8      # secondes d'attente max avant que tu commences à parler
DUREE_MAX_PHRASE = 20      # durée max d'une phrase (secondes)

# Volume minimum pour considérer que tu parles (entre 0 et 1).
# Si Crix ne t'entend pas, baisse-le (ex. 0.005). S'il réagit au bruit, augmente-le.
SEUIL_VOLUME_MINIMUM = 0.01

# Mots que tu dis souvent : donnés à Whisper pour qu'il les reconnaisse mieux (noms, applications...).
VOCABULAIRE = ("Crix, ouvre la calculatrice, crée un fichier, crée un projet, page HTML, Wi-Fi, batterie, "
               "range mes fichiers, quelle heure est-il, bloc-notes, explorateur, paramètres.")

# Phrases que Whisper invente parfois quand il n'entend que du silence ou du bruit.
FAUSSES_PHRASES = ["amara.org", "sous-titr", "merci d'avoir regard", "merci de votre attention", "abonnez-vous", "à la prochaine", "n'hésitez pas à vous abonner"]

# ------------------------------------------------------------------------------


class VoixErreur(Exception):
    """Erreur levée quand la voix (micro, reconnaissance ou parole) ne fonctionne pas."""


# Petit "cahier" où l'on range les objets lourds une fois chargés (modèle, voix),
# pour ne pas les recharger à chaque phrase.
_cache = {}


def micro_par_defaut():
    """Renvoie le nom du micro utilisé par défaut (utile pour vérifier)."""
    try:
        return sd.query_devices(kind="input")["name"]
    except Exception:
        return "aucun micro détecté"


def preparer():
    """
    Charge le modèle de reconnaissance vocale.
    À appeler au démarrage : le premier lancement le télécharge (une seule fois).
    """
    if "modele" in _cache:
        return

    # D'abord, un modèle déjà téléchargé (instantané, sans internet) : "small", sinon "base".
    for nom in dict.fromkeys([MODELE_WHISPER, "small", "base"]):
        try:
            _cache["modele"] = WhisperModel(nom, device="cpu", compute_type="int8", local_files_only=True)
            if nom != MODELE_WHISPER:
                print("Modèle vocal « " + MODELE_WHISPER + " » absent : j'utilise « " + nom + " » déjà installé.")
            return
        except Exception:
            continue

    try:
        print("Téléchargement du modèle de reconnaissance vocale (une seule fois)...")
        _cache["modele"] = WhisperModel(MODELE_WHISPER, device="cpu", compute_type="int8")
    except Exception as erreur:
        detail = " ".join(str(erreur).split())[:160]
        raise VoixErreur(
            "Impossible de télécharger le modèle de reconnaissance vocale (internet requis une seule fois). "
            "Connecte-toi puis réactive la voix ; le téléchargement reprend là où il s'est arrêté. Détail : " + detail
        )


def _volume(bloc):
    """Mesure le volume d'un morceau d'audio (0 = silence)."""
    return float(np.sqrt(np.mean(bloc ** 2)))


def _enregistrer(annuler=None):
    """
    Écoute le micro jusqu'à la fin de ta phrase.
    Renvoie l'audio (tableau numpy), ou None si tu n'as rien dit.
    `annuler` (facultatif) : un threading.Event. Dès qu'il est activé, l'écoute s'arrête.
    """
    taille_bloc = int(FREQUENCE * DUREE_BLOC)

    try:
        with sd.InputStream(
            samplerate=FREQUENCE, channels=1, dtype="float32", blocksize=taille_bloc
        ) as flux:
            # 1) On écoute 0,3 s le bruit ambiant pour régler le seuil.
            volumes_bruit = []
            for _ in range(3):
                bloc, depasse = flux.read(taille_bloc)
                volumes_bruit.append(_volume(bloc))
            seuil = max(SEUIL_VOLUME_MINIMUM, 3 * (sum(volumes_bruit) / len(volumes_bruit)))

            # 2) On attend que tu parles, puis on enregistre jusqu'au silence.
            avant = []       # les derniers morceaux avant que tu parles (pour ne pas couper le début de ta phrase)
            blocs = []       # tout ce que tu dis
            parle = False
            silence = 0.0
            ecoule = 0.0

            while True:
                if annuler is not None and annuler.is_set():
                    return None
                bloc, depasse = flux.read(taille_bloc)
                bloc = bloc[:, 0]
                fort = _volume(bloc) > seuil
                ecoule += DUREE_BLOC

                if not parle:
                    avant.append(bloc)
                    avant = avant[-4:]
                    if fort:
                        parle = True
                        blocs = list(avant)
                        silence = 0.0
                        ecoule = 0.0
                    elif ecoule >= ATTENTE_MAX_DEBUT:
                        return None
                else:
                    blocs.append(bloc)
                    if fort:
                        silence = 0.0
                    else:
                        silence += DUREE_BLOC
                    if silence >= SILENCE_POUR_FINIR or ecoule >= DUREE_MAX_PHRASE:
                        break

    except (sd.PortAudioError, ValueError, OSError) as erreur:
        raise VoixErreur("Je n'arrive pas à utiliser le microphone : " + str(erreur))

    return np.concatenate(blocs)


def _transcrire(audio):
    """
    Transforme l'audio en texte avec Whisper.
    Renvoie (texte, confiance) : `confiance` est la probabilité moyenne que Whisper donne à sa propre transcription
    (proche de 0 = sûr de lui, très négatif = il devine). Sert à repérer les phrases mal comprises (bruit, accent,
    micro trop loin) AVANT de les faire exécuter par Crix comme s'il s'agissait d'une vraie demande.
    """
    preparer()
    try:
        segments, _ = _cache["modele"].transcribe(
            audio, language="fr", beam_size=3, vad_filter=True,
            initial_prompt=VOCABULAIRE, condition_on_previous_text=False
        )
        segments = list(segments)
        texte = " ".join(segment.text.strip() for segment in segments).strip()
        confiances = [s.avg_logprob for s in segments if getattr(s, "avg_logprob", None) is not None]
        confiance = (sum(confiances) / len(confiances)) if confiances else None
        return texte, confiance
    except Exception as erreur:
        raise VoixErreur("Erreur de reconnaissance vocale : " + str(erreur))


# En dessous de ce seuil, Whisper n'est pas sûr de ce qu'il a entendu : mieux vaut redemander
# que de risquer d'exécuter une commande inventée (ex. « le coin est au point de bavard »).
SEUIL_CONFIANCE = -0.9


def ecouter(annuler=None):
    """
    Écoute une phrase au micro et renvoie le texte compris.
    Renvoie une chaîne vide si rien n'a été dit ou compris.
    `annuler` (facultatif) : un threading.Event pour interrompre l'écoute à tout moment.
    """
    audio = _enregistrer(annuler)
    if audio is None or (annuler is not None and annuler.is_set()):
        return ""

    texte, confiance = _transcrire(audio)
    if not texte:
        return ""
    if any(fausse in texte.lower() for fausse in FAUSSES_PHRASES):
        return ""
    mots = re.findall(r"\w+", texte.lower())
    if len(mots) >= 6 and len(set(mots)) <= len(mots) // 3:       # « c'est bon, c'est bon, c'est bon… » : bruit pris pour de la parole
        return ""
    if confiance is not None and confiance < SEUIL_CONFIANCE:
        # Whisper devine plus qu'il n'entend : on le dit plutôt que d'exécuter une commande inventée.
        try:
            parler("Je n'ai pas bien compris, peux-tu répéter plus près du micro ?")
        except VoixErreur:
            pass
        return ""
    return texte


def _voix_francaise():
    """
    Cherche une seule fois une voix française installée dans Windows.
    Renvoie son identifiant, ou None s'il n'y en a pas.
    """
    if "voix_id" not in _cache:
        moteur = pyttsx3.init()

        voix_trouvee = None
        for voix in moteur.getProperty("voices"):
            identite = (voix.id + " " + voix.name).lower()
            if "french" in identite or "fr-" in identite or "fran" in identite:
                voix_trouvee = voix.id
                break

        if voix_trouvee is None:
            print(
                "[Voix] Aucune voix française trouvée sur Windows : Crix parlera avec "
                "la voix par défaut, qui lira mal le français. Pour en ajouter une : "
                "Paramètres > Heure et langue > Voix."
            )
        _cache["voix_id"] = voix_trouvee
    return _cache["voix_id"]


def _nettoyer_ancien(texte):
    """
    Prépare le texte pour la voix : la ponctuation et les symboles ne sont PAS lus et ne créent aucune pause
    (virgules, points, deux-points, parenthèses, guillemets, puces...). Seule l'apostrophe d'un mot (l'anime) reste.
    """
    texte = re.sub(r"(?<=\d)[.,](?=\d)", " virgule ", texte)          # 3.5 -> « 3 virgule 5 »
    texte = re.sub(r"[\U00010000-\U0010ffff\u2600-\u27bf]", " ", texte)    # émojis
    texte = re.sub(r"[’`]", "'", texte)
    texte = re.sub(r"(?<![\w])'|'(?![\w])", " ", texte)               # apostrophes isolées
    texte = re.sub(r"[.,;:!?…()\[\]{}«»\"“”*_#>~|/\\<=+@&%$^\-–—•·▪►]+", " ", texte)
    return re.sub(r"\s+", " ", texte).strip()


_nettoyer = parole.nettoyer
_moteur = {"objet": None, "compte": 0}


def _moteur_voix(voix_id):
    """Un moteur réutilisé pour plusieurs mots (pas de réinitialisation entre deux mots = pas de coupure),
    renouvelé de temps en temps car un moteur trop ancien peut devenir muet sous Windows."""
    if _moteur["objet"] is None or _moteur["compte"] >= 40:
        _moteur["objet"] = pyttsx3.init()
        if voix_id is not None:
            _moteur["objet"].setProperty("voice", voix_id)
        _moteur["objet"].setProperty("rate", 180)
        _moteur["compte"] = 0
    _moteur["compte"] += 1
    return _moteur["objet"]


def parler(texte):
    """Lit `texte` à voix haute avec la voix de Windows (hors ligne), sans lire la ponctuation. Voir parole.py (repli PowerShell)."""
    try:
        parole.parler(texte)
    except parole.ParoleErreur as erreur:
        raise VoixErreur(str(erreur))
