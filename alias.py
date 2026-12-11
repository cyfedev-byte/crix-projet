"""
Tes propres mots pour Crix : « sache que chat = chatgpt »  ->  ensuite « ouvre chat » ouvre ChatGPT.
Les alias sont dans Crix/alias.json ; ils remplacent un mot (ou groupe de mots) entier dans ta phrase AVANT l'analyse.
Quelques alias de base sont déjà connus (caméra, chat gpt…).  « mes alias » les liste ; « oublie l'alias chat » en retire un.
"""
import json
import re
import unicodedata
from pathlib import Path

DE_BASE = {"chat gpt": "chatgpt", "camera": "appareil photo", "webcam": "appareil photo"}


def _plat(t):
    d = unicodedata.normalize("NFD", str(t).lower())
    return re.sub(r"\s+", " ", re.sub(r"[’'`]", " ", "".join(c for c in d if unicodedata.category(c) != "Mn"))).strip()


def fichier():
    return Path.home() / "Crix" / "alias.json"


def lire():
    try:
        d = json.loads(fichier().read_text(encoding="utf-8"))
        perso = {_plat(k): _plat(v) for k, v in d.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(d, dict) else {}
    except (OSError, ValueError):
        perso = {}
    return dict(DE_BASE, **perso)


def _sans_accent_court(texte):
    """Même longueur que le texte : chaque lettre accentuée devient sa lettre simple."""
    return "".join((unicodedata.normalize("NFD", c)[0] if unicodedata.normalize("NFD", c) else c) for c in str(texte)).lower()


def appliquer(texte):
    """Remplace chaque alias (mot entier, accents ignorés) dans le texte ; texte inchangé s'il n'y en a pas."""
    texte = str(texte)
    alias = lire()
    plat = re.sub(r"[’'`]", " ", _sans_accent_court(texte))
    for cle in sorted(alias, key=len, reverse=True):
        if cle == alias[cle]:
            continue
        motif = re.compile(r"(?<![\w])" + re.escape(cle).replace(r"\ ", r"\s+") + r"(?![\w])")
        for m in reversed(list(motif.finditer(plat))):
            texte = texte[:m.start()] + alias[cle] + texte[m.end():]
            plat = plat[:m.start()] + alias[cle] + plat[m.end():]
    return texte


def analyser(original, n):
    m = re.match(r"^(?:sache|retiens|note|souviens toi|rappelle toi)\s+(?:que\s+)?(.+?)\s*(?:est equivalent a|est equivalente a|equivaut a|equivau a|ets equivau a|est egal a|veut dire|signifie|est|ets|=+)\s*=*\s*(.+)$", n) \
        or re.match(r"^quand je dis\s+(.+?)\s*,?\s*(?:c est|je veux dire|ca veut dire|je parle de|tu comprends)\s+(.+)$", n)
    if m and 0 < len(m.group(1)) <= 30 and 0 < len(m.group(2)) <= 30:
        return {"type": "alias_definir", "mot": m.group(1).strip(" ."), "cible": m.group(2).strip(" .")}
    if re.search(r"\b(?:mes alias|liste des alias|quels sont mes alias)\b", n):
        return {"type": "alias_voir"}
    m = re.match(r"^(?:oublie|retire|supprime|enleve)\s+l alias\s+(.+)$", n)
    if m:
        return {"type": "alias_retirer", "mot": m.group(1).strip(" .")}
    return None


def executer(intention, ctx):
    genre = intention["type"]
    if genre == "alias_voir":
        try:
            perso = json.loads(fichier().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            perso = {}
        if not perso:
            return "Tu n'as pas encore d'alias. Dis par exemple « sache que chat = chatgpt ».", False
        return "Tes alias :\n" + "\n".join("• " + k + " → " + v for k, v in perso.items()), False
    if genre == "alias_retirer":
        try:
            perso = json.loads(fichier().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            perso = {}
        cle = next((k for k in perso if _plat(k) == _plat(intention["mot"])), None)
        if cle is None:
            return "Je n'ai pas d'alias « " + intention["mot"] + " ».", False
        del perso[cle]
        fichier().write_text(json.dumps(perso, ensure_ascii=False, indent=1), encoding="utf-8")
        return "Alias « " + cle + " » retiré.", True
    if genre == "alias_definir":
        mot, cible = _plat(intention["mot"]), _plat(intention["cible"])
        if mot == cible or not mot or not cible:
            return "Je n'ai pas compris. Dis par exemple « sache que chat = chatgpt ».", False
        try:
            perso = json.loads(fichier().read_text(encoding="utf-8"))
            perso = perso if isinstance(perso, dict) else {}
        except (OSError, ValueError):
            perso = {}
        perso[mot] = cible
        fichier().parent.mkdir(parents=True, exist_ok=True)
        fichier().write_text(json.dumps(perso, ensure_ascii=False, indent=1), encoding="utf-8")
        return "C'est noté : quand tu dis « " + mot + " », je comprends « " + cible + " ».", True
    return None
