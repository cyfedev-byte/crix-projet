"""
Module Parole de Crix : parler MOT PAR MOT pendant que la réponse s'écrit (DecoupeurMots + Parleur).
(Le découpage par phrases, DecoupeurPhrases, reste utilisé par le mode console.)

Avant : Crix attendait la réponse complète, puis la lisait d'un bloc.
Maintenant : dès qu'une phrase est terminée, elle est lue à voix haute, pendant que
le modèle continue d'écrire la suite à l'écran. Le premier son arrive donc bien plus tôt.

Deux petits outils :
  - DecoupeurPhrases : reçoit les morceaux de texte au fil de l'eau et rend les phrases complètes.
  - Parleur          : lit les phrases une par une, en arrière-plan (dans un « fil » séparé),
                       pour que l'écriture à l'écran ne soit jamais bloquée par la voix.
"""

import queue
import re
import threading
import time

# Une phrase plus courte que ça est regroupée avec la suivante
# (évite de lire "1." ou "Ok." tout seuls, ce qui sonne haché).
LONGUEUR_MINI_PHRASE = 15

# Fin de phrase = ponctuation forte suivie d'un espace, OU un retour à la ligne.
# Un point collé à un chiffre ("3.5") ne coupe donc pas la phrase.
_FIN_DE_PHRASE = re.compile(r"(?<=[.!?…])\s+|\n+")


class DecoupeurPhrases:
    """Reçoit le texte morceau par morceau, et rend les phrases dès qu'elles sont complètes."""

    def __init__(self):
        self._tampon = ""

    def ajouter(self, morceau):
        """Ajoute un morceau de texte. Renvoie la liste des phrases devenues complètes."""
        self._tampon += morceau
        phrases = []
        debut_recherche = 0
        while True:
            trouve = False
            for coupure in _FIN_DE_PHRASE.finditer(self._tampon, debut_recherche):
                candidate = self._tampon[:coupure.start()].strip()
                if len(candidate) >= LONGUEUR_MINI_PHRASE:
                    phrases.append(candidate)
                    self._tampon = self._tampon[coupure.end():]
                    debut_recherche = 0
                    trouve = True
                    break
            if not trouve:
                break
        return phrases

    def reste(self):
        """À appeler à la fin de la réponse : renvoie ce qui n'a pas encore été rendu."""
        fin = self._tampon.strip()
        self._tampon = ""
        return fin


class DecoupeurMots:
    """
    Reçoit le texte morceau par morceau et rend chaque MOT dès qu'il est terminé
    (c'est-à-dire dès qu'un espace ou une ponctuation le suit). Crix lit donc chaque mot
    presque au moment où il s'écrit à l'écran, au lieu d'attendre la fin de la phrase.
    """

    def __init__(self):
        self._tampon = ""

    def ajouter(self, morceau):
        self._tampon += morceau
        dernier_espace = max(self._tampon.rfind(c) for c in (" ", "\n", "\t"))
        if dernier_espace == -1:
            return []
        pret, self._tampon = self._tampon[:dernier_espace + 1], self._tampon[dernier_espace + 1:]
        return pret.split()

    def reste(self):
        fin = self._tampon.strip()
        self._tampon = ""
        return fin


def _initialiser_com():
    """
    Sous Windows, la voix (pyttsx3) a besoin que le système « COM » soit préparé dans
    chaque fil d'exécution. Si ce n'est pas possible, on ignore : l'erreur éventuelle
    sera signalée proprement plus tard.
    """
    try:
        import pythoncom
        pythoncom.CoInitialize()
        return
    except Exception:
        pass
    try:
        import comtypes
        comtypes.CoInitialize()
    except Exception:
        pass


class Parleur:
    """
    Lit des phrases à voix haute en arrière-plan, dans l'ordre.

        parleur = Parleur(voix.parler)
        parleur.ajouter("Première phrase.")   # rend la main tout de suite
        parleur.ajouter("Deuxième phrase.")
        parleur.attendre()                    # attend que tout soit dit

    Si la voix tombe en panne, `parleur.erreur` contient l'erreur (sinon None).
    """

    def __init__(self, fonction_parler):
        self._parler = fonction_parler
        self._file = queue.Queue()
        self._fil = None
        self.erreur = None

    def ajouter(self, texte):
        if self.erreur is not None:
            return  # la voix est en panne : on n'empile plus rien
        if self._fil is None:
            self._fil = threading.Thread(target=self._travailler, daemon=True)
            self._fil.start()
        self._file.put(texte)

    def attendre(self):
        """Attend que toutes les phrases aient été dites (Ctrl+C reste possible)."""
        while self._file.unfinished_tasks:
            time.sleep(0.05)

    def _travailler(self):
        _initialiser_com()
        while True:
            texte = self._file.get()
            prises = 1
            # Fluidité : on laisse 0,25 s aux mots suivants pour arriver et on les dit d'un seul trait (pas de
            # coupure entre deux mots) ; tout ce qui s'est accumulé pendant que Crix parlait est repris d'un coup.
            fin_attente = time.time() + 0.25
            while True:
                try:
                    texte += " " + self._file.get(timeout=max(0.0, fin_attente - time.time())) if time.time() < fin_attente else " " + self._file.get_nowait()
                    prises += 1
                except queue.Empty:
                    break
            try:
                if self.erreur is None:
                    self._parler(texte)
            except Exception as erreur:
                self.erreur = erreur
            finally:
                for _ in range(prises):
                    self._file.task_done()
