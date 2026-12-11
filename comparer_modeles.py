"""
Compare des modèles Ollama SUR TON PC, pour choisir celui qui écrit le mieux le français
et qui obéit bien aux outils de Crix :

    python comparer_modeles.py                  (compare les modèles de la liste ci-dessous)
    python comparer_modeles.py llama3.2 gemma3:4b     (compare ceux que tu indiques)

Pour chaque modèle, le script mesure :
  - la vitesse (jetons par seconde) : plus c'est haut, plus Crix répond vite ;
  - le français : il affiche les réponses, c'est TOI qui juges l'orthographe et le naturel ;
  - les outils : sait-il appeler un outil quand on le lui demande ? et n'en appelle-t-il
    pas un « pour rien » dans une simple discussion ?

Un modèle absent s'installe avec :  ollama pull NOM_DU_MODELE
"""

import os
import re
import sys

import requests

OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODELES_PAR_DEFAUT = ["llama3.2", "qwen3.5:4b", "gemma3:4b"]

SYSTEME = ("Tu es Crix, un assistant personnel. Tu tutoies. Tu écris uniquement en français "
           "correct, en deux phrases maximum.")

QUESTIONS = [
    "Dis bonjour à Shadows, comme un assistant sympa.",
    "Explique à quoi sert un fichier .txt.",
    "Écris une phrase correcte avec les mots : après-midi, jeudi, réunion.",
    "Quelle est la différence entre « a » et « à » ?",
]

OUTIL = {
    "type": "function",
    "function": {
        "name": "creer_fichier",
        "description": "Crée un nouveau fichier texte dans l'espace de travail de Crix.",
        "parameters": {
            "type": "object",
            "properties": {"nom_fichier": {"type": "string", "description": "Nom du fichier"},
                           "contenu": {"type": "string", "description": "Texte à écrire"}},
            "required": ["nom_fichier", "contenu"],
        },
    },
}

AUTRES_ALPHABETS = re.compile(r"[Ѐ-ӿ؀-ۿ぀-ヿ一-鿿]")


def discuter(modele, question, avec_outil=False):
    corps = {
        "model": modele,
        "messages": [{"role": "system", "content": SYSTEME}, {"role": "user", "content": question}],
        "stream": False,
        "options": {"temperature": 0.2, "top_p": 0.8, "num_ctx": 4096},
    }
    if avec_outil:
        corps["tools"] = [OUTIL]
    reponse = requests.post(OLLAMA + "/api/chat", json=corps, timeout=600)
    return reponse


def modele_installe(modele):
    try:
        noms = [m["name"] for m in requests.get(OLLAMA + "/api/tags", timeout=10).json().get("models", [])]
    except requests.exceptions.RequestException:
        return None
    return any(n == modele or n.startswith(modele + ":") or n.split(":")[0] == modele for n in noms)


def tester(modele):
    print("\n" + "=" * 70 + "\nMODÈLE : " + modele + "\n" + "=" * 70)
    present = modele_installe(modele)
    if present is None:
        print("Impossible de joindre Ollama. Vérifie qu'il est lancé.")
        return None
    if not present:
        print("Pas installé. Pour l'installer :  ollama pull " + modele)
        return None

    vitesses, alertes = [], 0
    for question in QUESTIONS:
        r = discuter(modele, question)
        if r.status_code != 200:
            print("Erreur Ollama :", r.text[:200])
            return None
        donnees = r.json()
        texte = donnees["message"]["content"].strip()
        if donnees.get("eval_duration"):
            vitesses.append(donnees["eval_count"] / (donnees["eval_duration"] / 1e9))
        if AUTRES_ALPHABETS.search(texte):
            alertes += 1
            texte += "   [⚠ caractères d'une autre langue]"
        print("\nQ : " + question + "\nR : " + texte)

    # Test des outils
    outils_ok, appel_inutile = None, None
    r = discuter(modele, "Crée un fichier courses.txt avec pain et lait.", avec_outil=True)
    if r.status_code == 200:
        outils_ok = bool(r.json()["message"].get("tool_calls"))
        r2 = discuter(modele, "Salut, ça va ?", avec_outil=True)
        appel_inutile = r2.status_code == 200 and bool(r2.json()["message"].get("tool_calls"))
    else:
        outils_ok, appel_inutile = False, False
        print("\nOutils : ce modèle ne gère pas les outils (" + r.text[:120] + ")")

    vitesse = sum(vitesses) / len(vitesses) if vitesses else 0
    return {"modele": modele, "vitesse": vitesse, "alertes": alertes,
            "outils": outils_ok, "inutile": appel_inutile}


def oui_non(valeur):
    return "?" if valeur is None else ("oui" if valeur else "non")


def main():
    modeles = sys.argv[1:] or MODELES_PAR_DEFAUT
    bilans = [b for b in (tester(m) for m in modeles) if b]
    if not bilans:
        return
    print("\n\nRÉSUMÉ")
    print("%-18s %-14s %-18s %-24s %s" % ("modèle", "vitesse", "appelle un outil", "outil appelé pour rien", "alertes"))
    for b in bilans:
        print("%-18s %-14s %-18s %-24s %d" % (b["modele"], "%.1f jetons/s" % b["vitesse"],
                                              oui_non(b["outils"]), oui_non(b["inutile"]), b["alertes"]))
    print("\nLis les réponses ci-dessus : le meilleur modèle est celui dont le français te paraît le plus "
          "naturel ET qui reste assez rapide (viser au moins 4 à 5 jetons/s pour une conversation fluide).\n"
          "Crix choisit tout seul le meilleur modèle installé (liste MODELES_PREFERES dans cerveau.py) ; pour en forcer un, mets son nom dans MODELE.")


if __name__ == "__main__":
    main()
