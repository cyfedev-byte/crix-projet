"""
Test de diagnostic de la parole, sans micro ni modèle :
    python test_parole.py
Dis-moi quelles phrases (1, 2, 3, 4) tu entends.
"""

import pyttsx3

print("Phrase 1 : un moteur, premier usage...")
moteur = pyttsx3.init()
moteur.say("Phrase un. Je parle avec le moteur initial.")
moteur.runAndWait()

print("Phrase 2 : le même moteur, réutilisé...")
moteur.say("Phrase deux. Je parle avec le même moteur réutilisé.")
moteur.runAndWait()

print("Phrase 3 : après avoir supprimé le moteur, un moteur tout neuf...")
moteur.stop()
del moteur
moteur = pyttsx3.init()
moteur.say("Phrase trois. Je parle avec un moteur tout neuf.")
moteur.runAndWait()

print("Phrase 4 : encore un moteur tout neuf, comme le fait maintenant voix.py...")
moteur.stop()
del moteur
moteur = pyttsx3.init()
moteur.say("Phrase quatre. Encore un moteur tout neuf.")
moteur.runAndWait()

print("Fin du test.")
