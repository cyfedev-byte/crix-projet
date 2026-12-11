"""
Tolérance aux fautes de frappe : « cerche », « recheche », « ouvr », « fremre »… sont ramenés au bon mot de commande.

Principe prudent : on ne touche JAMAIS à une phrase déjà comprise. Si Crix ne comprend pas la phrase, il retente UNE fois
avec les mots de commande corrigés (comparaison de lettres avec une liste de verbes connus, seuil élevé).
"""

import difflib
import re

MOTS = [
    "cherche", "chercher", "recherche", "rechercher", "trouve", "ouvre", "ouvrir", "ferme", "fermer", "cree", "creer", "ecris", "ecrire",
    "affiche", "afficher", "montre", "montrer", "donne", "genere", "range", "ranger", "lance", "lancer", "sauvegarde", "explique", "expliquer",
    "compare", "traduis", "resume", "corrige", "calcule", "rappelle", "ajoute", "supprime", "retire", "termine", "annule", "restaure",
    "images", "image", "photos", "internet", "actualites", "fichier", "fichiers", "projet", "projets", "taches", "tache", "agenda", "rappels",
    "notes", "budget", "depenses", "doublons", "systeme", "sauvegarde", "quiz", "idees", "slogan", "veille", "presse", "papiers",
    "calculatrice", "navigateur", "explorateur", "volume", "batterie", "ordinateur", "dossier", "dossiers", "telechargements", "documents",
    "demain", "aujourd", "semaine", "recherches", "personnage", "personnages", "oeuvre", "anime", "saisons", "episodes",
]
_MOTS_SET = set(MOTS)
_COURANTS = set("""le la les un une des de du et ou a au aux en sur sous dans par pour avec sans ce cet cette ces mon ma mes ton ta tes son sa ses
notre votre leur je tu il elle on nous vous ils elles que qui quoi dont ou comment pourquoi quand est sont suis es fais fait faire dis dire veux peux
peut dois doit va vais aller tout tous toute toutes plus moins tres bien mal oui non merci salut bonjour crix web net site page script code heure date
sujet titre nom mot texte chose temps jour mois an annee moi toi lui eux avoir etre mets met mettre prends prend prendre vois voir sais sait savoir""".split())


def _sans_accents(texte):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", texte.lower()) if unicodedata.category(c) != "Mn")


def corriger(texte):
    """Renvoie la phrase avec les mots de commande corrigés (identique si rien à corriger)."""
    morceaux = re.split(r"(\W+)", str(texte))
    change = False
    for i, mot in enumerate(morceaux):
        base = _sans_accents(mot)
        if len(base) < 4 or not base.isalpha() or base in _MOTS_SET or base in _COURANTS:
            continue
        proche = difflib.get_close_matches(base, MOTS, n=1, cutoff=0.82)
        if proche and abs(len(proche[0]) - len(base)) <= 2:
            morceaux[i] = proche[0]
            change = True
    return "".join(morceaux) if change else str(texte)
