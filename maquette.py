"""
Lecture d'une maquette (image) et d'un cahier des charges, pour construire CE QUI EST DEMANDÉ.

Une image jointe n'est plus seulement « décrite » : le modèle de vision la relit avec une
consigne stricte et rend un JSON (couleurs hexadécimales, sections, textes, entités). Ce JSON
alimente fabrique.construire_spec(), qui produit un vrai site — pas une paraphrase.

Tout ce qui sort du modèle est validé ici : une couleur mal formée, un champ vide ou une
section inconnue sont écartés, jamais propagés dans le site.
"""

import json
import re

import cerveau

CONSIGNE = """Tu analyses une maquette d'interface web. Réponds UNIQUEMENT par un objet JSON valide,
sans texte autour, avec exactement ces clés :
{
 "nom": "nom du site ou de la marque visible",
 "slogan": "phrase d'accroche visible",
 "accroche": "paragraphe d'introduction visible",
 "primaire": "#rrggbb",
 "secondaire": "#rrggbb",
 "domaine": "boutique|restaurant|ecole|sante|blog|portfolio|immobilier|evenements|association|generique",
 "sections": [{"titre": "...", "texte": "...", "items": ["..."]}],
 "entites": [{"table": "produits", "libelle": "Produits", "champs": [{"nom": "prix", "type": "nombre", "label": "Prix"}]}]
}
Reprends les TEXTES EXACTS visibles. Estime les couleurs en hexadécimal. N'invente aucun sujet :
si un élément est absent, mets une chaîne vide ou une liste vide."""

DOMAINES = {"boutique", "restaurant", "ecole", "sante", "blog", "portfolio", "immobilier",
            "evenements", "association", "generique"}
TYPES = {"texte", "long", "email", "date", "nombre", "entier", "image", "booleen"}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _hex(valeur, defaut):
    valeur = str(valeur or "").strip()
    if HEX.match(valeur):
        return valeur.lower()
    if re.fullmatch(r"[0-9a-fA-F]{6}", valeur):
        return "#" + valeur.lower()
    return defaut


def _texte(valeur, maximum=300):
    return " ".join(str(valeur or "").split())[:maximum]


def lire(image_base64):
    """Image -> maquette validée. Lève cerveau.CerveauErreur si le modèle ne répond pas."""
    brut = cerveau.demander_vision(CONSIGNE, [image_base64])
    trouve = re.search(r"\{.*\}", brut, re.S)
    if not trouve:
        raise cerveau.CerveauErreur("La maquette n'a pas donné de structure exploitable.")
    try:
        data = json.loads(trouve.group(0))
    except ValueError:
        raise cerveau.CerveauErreur("La description de la maquette est illisible (JSON invalide).")
    return valider(data)


def valider(data):
    """Normalise et borne tout ce qui vient du modèle."""
    domaine = _texte(data.get("domaine"), 20).lower()
    entites = []
    for brute in (data.get("entites") or [])[:6]:
        table = re.sub(r"[^a-z0-9_]", "", _texte(brute.get("table"), 24).lower().replace(" ", "_"))
        champs = []
        for champ in (brute.get("champs") or [])[:12]:
            nom = re.sub(r"[^a-z0-9_]", "", _texte(champ.get("nom"), 24).lower().replace(" ", "_"))
            if not nom or nom in ("id", "cree_le"):
                continue
            type_ = _texte(champ.get("type"), 10).lower()
            champs.append({"nom": nom, "type": type_ if type_ in TYPES else "texte",
                           "label": _texte(champ.get("label") or nom, 40), "requis": not champs})
        if table and champs:
            entites.append({"table": table, "libelle": _texte(brute.get("libelle") or table, 40).capitalize(),
                            "singulier": _texte(brute.get("libelle") or table, 40).lower(),
                            "icone": "📦", "titre": next(c["nom"] for c in champs if c["type"] == "texte"),
                            "image": next((c["nom"] for c in champs if c["type"] == "image"), None),
                            "prix": next((c["nom"] for c in champs if c["type"] == "nombre"), None),
                            "resume": next((c["nom"] for c in champs if c["type"] == "long"), None),
                            "champs": champs, "exemples": []})
    return {
        "nom": _texte(data.get("nom"), 60),
        "slogan": _texte(data.get("slogan"), 90),
        "accroche": _texte(data.get("accroche"), 300),
        "primaire": _hex(data.get("primaire"), ""),
        "secondaire": _hex(data.get("secondaire"), ""),
        "domaine": domaine if domaine in DOMAINES else "generique",
        "sections": [{"titre": _texte(s.get("titre"), 60), "texte": _texte(s.get("texte"), 300),
                      "items": [_texte(i, 80) for i in (s.get("items") or [])[:6]]}
                     for s in (data.get("sections") or [])[:8] if _texte(s.get("titre"), 60)],
        "entites": entites,
    }


def brief(maquette, demande=""):
    """Maquette -> phrase de brief lisible par construire_spec()."""
    morceaux = [demande.strip()] if demande else []
    if maquette["nom"]:
        morceaux.append("nommé " + maquette["nom"])
    if maquette["slogan"]:
        morceaux.append("slogan : " + maquette["slogan"])
    for section in maquette["sections"]:
        morceaux.append("section « " + section["titre"] + " »" + ((" : " + section["texte"]) if section["texte"] else ""))
    return " — ".join(morceaux)


def apercu_html(maquette):
    """Page statique fidèle à la maquette : sert de référence visuelle avant construction."""
    cartes = ""
    for section in maquette["sections"]:
        items = "".join("<li>" + i + "</li>" for i in section["items"])
        cartes += ("<section><h2>" + section["titre"] + "</h2><p>" + section["texte"] + "</p>"
                   + ("<ul>" + items + "</ul>" if items else "") + "</section>")
    return ("<!doctype html><html lang=\"fr\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>Maquette — " + (maquette["nom"] or "aperçu") + "</title>"
            "<style>body{font-family:system-ui,sans-serif;margin:0;background:#fff;color:#111}"
            "header{background:linear-gradient(135deg," + (maquette["primaire"] or "#3b82f6") + ","
            + (maquette["secondaire"] or "#a855f7") + ");color:#fff;padding:4rem 1.5rem}"
            "main{max-width:860px;margin:auto;padding:2rem 1.5rem}"
            "section{border-top:1px solid #e5e7eb;padding:1.5rem 0}h1,h2{margin:.2rem 0}</style></head>"
            "<body><header><h1>" + (maquette["nom"] or "Aperçu") + "</h1><p>"
            + (maquette["slogan"] or "") + "</p></header><main><p>"
            + (maquette["accroche"] or "") + "</p>" + cartes + "</main></body></html>")