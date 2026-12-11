"""
Module Mémoire de Crix.
Garde une trace des échanges dans un fichier texte.
"""

import os

_DOSSIER = os.path.dirname(os.path.abspath(__file__))     # toujours à côté du programme, quel que soit le dossier de lancement
FICHIER_HISTORIQUE = os.path.join(_DOSSIER, "historique.txt")


def ajouter_historique(message):
    """Ajoute une ligne à la fin du fichier d'historique, sans effacer le reste."""
    with open(FICHIER_HISTORIQUE, "a", encoding="utf-8") as fichier:
        fichier.write(message + "\n")


def lire_historique():
    """Renvoie tout l'historique sous forme de texte (chaîne vide si le fichier n'existe pas encore)."""
    try:
        with open(FICHIER_HISTORIQUE, "r", encoding="utf-8") as fichier:
            return fichier.read()
    except FileNotFoundError:
        return ""


# --- Profil : ce que Crix retient de toi (ton prénom) ------------------------------------

FICHIER_PROFIL = os.path.join(_DOSSIER, "profil.json")


def lire_profil():
    import json
    try:
        with open(FICHIER_PROFIL, "r", encoding="utf-8") as fichier:
            donnees = json.load(fichier)
            return donnees if isinstance(donnees, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def ecrire_profil(**infos):
    import json
    profil = lire_profil()
    profil.update(infos)
    with open(FICHIER_PROFIL, "w", encoding="utf-8") as fichier:
        json.dump(profil, fichier, ensure_ascii=False)


# --- Mémoire durable : faits que Crix retient sur toi -----------------------------------------
# Les faits sont écrits dans profil.json (liste "faits"). Ils sont renvoyés au modèle à CHAQUE question,
# donc Crix s'en souvient d'une session à l'autre. L'historique complet reste dans historique.txt.

MAX_FAITS = 40


def lire_faits():
    faits = lire_profil().get("faits", [])
    return [f for f in faits if isinstance(f, str) and f.strip()] if isinstance(faits, list) else []


def ajouter_fait(fait):
    """Retient un fait (sans doublon). Renvoie False s'il était déjà connu."""
    fait = " ".join(str(fait).split()).strip(" .")
    if not fait:
        return False
    faits = lire_faits()
    if any(f.lower() == fait.lower() for f in faits):
        return False
    faits.append(fait[:300])
    ecrire_profil(faits=faits[-MAX_FAITS:])
    return True


def oublier_fait(morceau):
    """Retire les faits qui contiennent `morceau`. Renvoie le nombre de faits retirés."""
    def plat(t):
        import re, unicodedata
        t = "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if unicodedata.category(c) != "Mn")
        return " ".join(re.sub(r"[’'`]", " ", t).split())
    morceau = plat(morceau)
    faits = lire_faits()
    gardes = [f for f in faits if morceau not in plat(f)] if morceau else faits
    if len(gardes) != len(faits):
        ecrire_profil(faits=gardes)
    return len(faits) - len(gardes)


def resume_profil():
    """Phrase donnée au modèle : ce que Crix sait de toi (prénom + faits). Chaîne vide si rien."""
    profil = lire_profil()
    morceaux = []
    if profil.get("prenom"):
        morceaux.append("L'utilisateur s'appelle " + profil["prenom"] + ".")
    faits = lire_faits()
    if faits:
        morceaux.append("Informations qu'il t'a données sur lui (écrites par lui, à la première personne ; utilise-les naturellement, sans les réciter) : "
                        + " ; ".join("« " + f + " »" for f in faits) + ".")
    style = STYLES.get(profil.get("mode"))
    if style:
        morceaux.append(style)
    try:
        import projets
        consignes = projets.lire_consignes()
        if consignes:
            morceaux.append("Consignes du projet « " + str(projets.actif()) + " » (à respecter dans tes réponses et dans le code que tu écris) : " + consignes)
    except Exception:
        pass
    return " ".join(morceaux)


# --- Profils : le style de Crix s'adapte à ton activité --------------------------------------

STYLES = {
    "etudiant": "Mode étudiant : explique simplement, avec des exemples concrets, étape par étape, et propose de vérifier la compréhension.",
    "developpeur": "Mode développeur : sois technique et concis, donne du code propre et commenté, signale les erreurs probables et les bonnes pratiques.",
    "createur": "Mode créateur : sois inventif, propose plusieurs idées originales, un ton vivant adapté aux réseaux sociaux et à la vidéo.",
    "professionnel": "Mode professionnel : ton formel et structuré, phrases courtes, précision avant tout.",
}


def lire_mode():
    return lire_profil().get("mode") or "normal"


def definir_mode(nom):
    """Mode normal, etudiant, developpeur, createur ou professionnel. Renvoie le nom enregistré."""
    nom = nom if nom in STYLES else "normal"
    ecrire_profil(mode=None if nom == "normal" else nom)
    return nom


def recharger_conversation(maximum=8):
    """Relit la fin de historique.txt (les derniers échanges) pour reprendre la conversation après un redémarrage."""
    texte = lire_historique()
    messages, courant = [], None
    for ligne in texte.splitlines():
        if ligne.startswith("Toi : ") or ligne.startswith("Crix : "):
            role = "user" if ligne.startswith("Toi : ") else "assistant"
            courant = {"role": role, "content": ligne.split(" : ", 1)[1]}
            messages.append(courant)
        elif courant is not None and ligne.strip():
            courant["content"] += "\n" + ligne
    messages = [m for m in messages if m["content"].strip()][-maximum:]
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    for m in messages:
        m["content"] = m["content"][:600]
    return messages


def effacer_historique():
    """Vide le fichier d'historique. Les faits et le prénom restent. Renvoie le nombre de lignes effacées."""
    nombre = len(lire_historique().splitlines())
    with open(FICHIER_HISTORIQUE, "w", encoding="utf-8"):
        pass
    return nombre


def tout_oublier():
    """Remise à zéro complète : historique, prénom et faits."""
    nombre = effacer_historique()
    with open(FICHIER_PROFIL, "w", encoding="utf-8") as fichier:
        fichier.write("{}")
    return nombre
