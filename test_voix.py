"""
Petit test de la voix, à lancer AVANT crix.py pour vérifier que tout marche :
    python test_voix.py
"""

import voix

try:
    print("Micro utilisé :", voix.micro_par_defaut())

    print("\n1) Test de la parole : tu dois entendre une phrase...")
    voix.parler("Bonjour, je suis Crix. Ceci est un test de ma voix.")

    print("\n2) Chargement de la reconnaissance vocale...")
    voix.preparer()

    print("\n3) Parle maintenant (une phrase), puis arrête-toi un instant...")
    texte = voix.ecouter()
    print("J'ai compris :", repr(texte))

    if texte:
        voix.parler("J'ai compris : " + texte)
    else:
        print("Rien compris. Parle plus fort ou plus près du micro, "
              "ou baisse SEUIL_VOLUME_MINIMUM dans voix.py.")

except voix.VoixErreur as erreur:
    print("[Voix]", erreur)
