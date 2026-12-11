"""
Test du découpage en phrases et de la lecture en arrière-plan, sans micro ni voix :
    python test_phrases.py
"""

import time

import phrases

erreurs = 0


def verifier(nom, condition):
    global erreurs
    print(("[OK]    " if condition else "[ÉCHEC] ") + nom)
    if not condition:
        erreurs += 1


def decouper(morceaux):
    """Simule l'arrivée des morceaux de texte et renvoie toutes les phrases obtenues."""
    d = phrases.DecoupeurPhrases()
    resultat = []
    for m in morceaux:
        resultat += d.ajouter(m)
    reste = d.reste()
    if reste:
        resultat.append(reste)
    return resultat


# Le texte arrive par petits bouts, comme avec Ollama
r = decouper(["Bonjour", " Shadows", " !", " Comment", " puis-je", " t'aider", " aujourd'hui", " ?",
              " Je", " suis", " prêt", "."])
verifier("phrases coupées au bon endroit", r == ["Bonjour Shadows !", "Comment puis-je t'aider aujourd'hui ?", "Je suis prêt."])

r = decouper(["Il fait ", "3.", "5 degrés ", "dehors. ", "Il pleut."])
verifier("un nombre décimal (3.5) ne coupe pas la phrase", r == ["Il fait 3.5 degrés dehors.", "Il pleut."])

r = decouper(["1. Vérifiez votre téléphone.\n2. Regardez l'horloge."])
verifier("la numérotation (1.) n'est pas lue toute seule", r == ["1. Vérifiez votre téléphone.", "2. Regardez l'horloge."])

r = decouper(["Une réponse sans point final"])
verifier("la dernière phrase sans ponctuation est conservée", r == ["Une réponse sans point final"])

r = decouper(["Salut. ", "Ça va ", "bien, merci beaucoup pour ta question."])
verifier("une phrase très courte est regroupée avec la suivante",
         r == ["Salut. Ça va bien, merci beaucoup pour ta question."])

# Le Parleur : lit dans l'ordre, sans bloquer, et attend à la demande
dites = []


def fausse_voix(texte):
    time.sleep(0.2)
    dites.append(texte)


p = phrases.Parleur(fausse_voix)
debut = time.time()
p.ajouter("Première phrase assez longue.")
p.ajouter("Deuxième phrase assez longue.")
rendu = time.time() - debut
verifier("ajouter() rend la main tout de suite (n'attend pas la voix)", rendu < 0.1)
p.attendre()
verifier("attendre() patiente jusqu'à la fin, dans l'ordre",
         " ".join(dites) == "Première phrase assez longue. Deuxième phrase assez longue.")

# --- lecture mot par mot
d = phrases.DecoupeurMots()
mots = []
for morceau in ["Bon", "jour to", "i, ça va", " bien"]:
    mots += d.ajouter(morceau)
verifier("DecoupeurMots : un mot n'est rendu que lorsqu'il est terminé", mots == ["Bonjour", "toi,", "ça", "va"] and d.reste() == "bien")


def voix_cassee(texte):
    raise RuntimeError("voix en panne")


p = phrases.Parleur(voix_cassee)
p.ajouter("Une phrase qui échoue.")
p.attendre()
verifier("une voix en panne ne bloque pas et l'erreur est signalée", p.erreur is not None)

print("\nTout est bon !" if erreurs == 0 else "\n" + str(erreurs) + " test(s) en échec.")
