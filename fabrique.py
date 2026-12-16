"""
fabrique.py : le constructeur de sites web complets de Crix (PHP + base de données, prêts à être hébergés).

Méthode (comme un développeur, ou comme Claude Code) : comprendre la demande -> présenter un PLAN -> construire
-> VÉRIFIER (php -l, node --check, schéma SQL, vrai test HTTP) -> livrer (zip, lancement local) -> MODIFIER pas à pas.

Tout est écrit par du code à partir de gabarits (gabarits.py) : le petit modèle d'IA ne risque donc pas de produire un site cassé.
Sécurité des sites produits : requêtes préparées (PDO), jetons CSRF, mots de passe hachés (password_hash),
sessions durcies, blocage anti-force-brute, échappement systématique, aucun mot de passe écrit dans le code.
Crix n'écrase JAMAIS un fichier que tu as modifié toi-même (suivi par empreintes dans .crix_manifest.json).
"""
import hashlib
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import time
import unicodedata
import urllib.request
from pathlib import Path

import gabarits as G

MANIFESTE = ".crix_manifest.json"
FICHIER_SPEC = "crix_projet.json"


def _n(texte):
    t = unicodedata.normalize("NFKD", str(texte).lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _slug(texte):
    return re.sub(r"\s+", "-", _n(texte)).strip("-")[:40] or "site"


def _propre(texte):
    """Nom sûr : pas de guillemets, chevrons, $ ni antislash (il est placé dans du PHP, du HTML et du SQL)."""
    return re.sub(r"[\'\"<>\\$`{}]", "", str(texte)).strip()[:60] or "Mon site"


# ---------------------------------------------------------------------------
# Domaines connus : palette, textes, tables et exemples
# ---------------------------------------------------------------------------

def _c(nom, type_, label, requis=False):
    return {"nom": nom, "type": type_, "label": label, "requis": requis}


DOMAINES = {
    "boutique": {
        "mots": r"boutique|e commerce|ecommerce|magasin|vente|vendre|shop|produits?|commerce|mode|vetement|marche en ligne",
        "nom": "Ma Boutique", "palette": ("#f97316", "#facc15"), "devise": "FCFA", "icone": "🛍️",
        "slogan": "Des produits choisis, livrés chez vous",
        "accroche": "Découvrez notre sélection de produits de qualité, à des prix justes.",
        "atouts": [("🚚", "Livraison rapide", "Nous livrons vite et soigneusement."), ("💳", "Paiement simple", "Plusieurs moyens de payer, en confiance."), ("⭐", "Qualité garantie", "Chaque produit est contrôlé avant l'envoi.")],
        "entites": [{"table": "produits", "libelle": "Produits", "singulier": "produit", "icone": "🛍️", "titre": "nom", "image": "image", "prix": "prix", "resume": "description",
                     "champs": [_c("nom", "texte", "Nom", True), _c("categorie", "texte", "Catégorie"), _c("prix", "nombre", "Prix", True), _c("stock", "entier", "Stock"), _c("description", "long", "Description"), _c("image", "image", "Adresse de l'image")],
                     "exemples": [{"nom": "Sac en cuir", "categorie": "Accessoires", "prix": 25000, "stock": 12, "description": "Un sac robuste et élégant pour tous les jours.", "image": "https://images.unsplash.com/photo-1548036328-c9fa89d128fa?w=600"},
                                  {"nom": "Chaussures de sport", "categorie": "Chaussures", "prix": 18000, "stock": 30, "description": "Légères et confortables, idéales pour courir.", "image": "https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=600"},
                                  {"nom": "Montre classique", "categorie": "Accessoires", "prix": 32000, "stock": 8, "description": "Une montre sobre qui va avec toutes les tenues.", "image": "https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=600"}]}],
    },
    "restaurant": {
        "mots": r"restaurant|resto|menu|plats?|cuisine|traiteur|cafe|boulangerie|patisserie|snack|maquis|bar",
        "nom": "Mon Restaurant", "palette": ("#dc2626", "#f59e0b"), "devise": "FCFA", "icone": "🍽️",
        "slogan": "Une cuisine faite avec passion",
        "accroche": "Venez goûter nos plats préparés chaque jour avec des produits frais.",
        "atouts": [("🥘", "Produits frais", "Des ingrédients choisis chaque matin."), ("👨‍🍳", "Fait maison", "Toutes nos recettes sont préparées sur place."), ("🕒", "Service rapide", "Sur place, à emporter ou en livraison.")],
        "entites": [{"table": "plats", "libelle": "Menu", "singulier": "plat", "icone": "🍽️", "titre": "nom", "image": "image", "prix": "prix", "resume": "description",
                     "champs": [_c("nom", "texte", "Nom du plat", True), _c("categorie", "texte", "Catégorie"), _c("prix", "nombre", "Prix", True), _c("description", "long", "Description"), _c("image", "image", "Adresse de l'image")],
                     "exemples": [{"nom": "Poulet DG", "categorie": "Plat", "prix": 4500, "description": "Poulet, plantains frits et légumes sautés.", "image": "https://images.unsplash.com/photo-1604908176997-125f25cc6f3d?w=600"},
                                  {"nom": "Ndolé aux crevettes", "categorie": "Plat", "prix": 3500, "description": "Le grand classique, servi avec du miondo.", "image": "https://images.unsplash.com/photo-1512058564366-18510be2db19?w=600"},
                                  {"nom": "Salade fraîcheur", "categorie": "Entrée", "prix": 1500, "description": "Légumes croquants et vinaigrette maison.", "image": "https://images.unsplash.com/photo-1512621776951-a57141f2eefd?w=600"}]},
                    {"table": "reservations", "libelle": "Réservations", "singulier": "réservation", "icone": "📅", "public": False, "titre": "nom", "image": None, "prix": None, "resume": "notes",
                     "champs": [_c("nom", "texte", "Nom", True), _c("telephone", "texte", "Téléphone"), _c("date_reservation", "date", "Date", True), _c("personnes", "entier", "Nombre de personnes"), _c("notes", "long", "Remarques")],
                     "exemples": []}],
    },
    "ecole": {
        "mots": r"ecole|college|lycee|universite|formation|cours|etudiants?|eleves?|classe|academie|institut|e learning|enseign\w*|scolaire",
        "nom": "Mon Établissement", "palette": ("#2563eb", "#06b6d4"), "devise": "FCFA", "icone": "🎓",
        "slogan": "Apprendre, grandir, réussir",
        "accroche": "Des formations de qualité et un accompagnement qui aide chacun à réussir.",
        "atouts": [("📚", "Cours complets", "Des programmes clairs et à jour."), ("👩‍🏫", "Enseignants engagés", "Une équipe à l'écoute des élèves."), ("🏆", "Résultats", "Un suivi pour avancer pas à pas.")],
        "entites": [{"table": "cours", "libelle": "Cours", "singulier": "cours", "icone": "📚", "titre": "titre", "image": "image", "prix": None, "resume": "description",
                     "champs": [_c("titre", "texte", "Titre", True), _c("niveau", "texte", "Niveau"), _c("duree", "texte", "Durée"), _c("description", "long", "Description"), _c("image", "image", "Adresse de l'image")],
                     "exemples": [{"titre": "Mathématiques", "niveau": "Terminale", "duree": "3 h / semaine", "description": "Analyse, probabilités et préparation à l'examen.", "image": "https://images.unsplash.com/photo-1635070041078-e363dbe005cb?w=600"},
                                  {"titre": "Informatique", "niveau": "Première", "duree": "2 h / semaine", "description": "Algorithmique, bases de données et création de sites web.", "image": "https://images.unsplash.com/photo-1517694712202-14dd9538aa97?w=600"},
                                  {"titre": "Anglais", "niveau": "Tous niveaux", "duree": "2 h / semaine", "description": "Parler et écrire avec confiance.", "image": "https://images.unsplash.com/photo-1546410531-bb4caa6b424d?w=600"}]},
                    {"table": "etudiants", "libelle": "Étudiants", "singulier": "étudiant", "icone": "🧑‍🎓", "public": False, "titre": "nom", "image": None, "prix": None, "resume": "classe",
                     "champs": [_c("nom", "texte", "Nom", True), _c("email", "email", "Email"), _c("classe", "texte", "Classe"), _c("moyenne", "nombre", "Moyenne")],
                     "exemples": []}],
    },
    "sante": {
        "mots": r"sante|clinique|hopital|medecin|docteur|pharmacie|cabinet|dentiste|soins|rendez vous|medical",
        "nom": "Ma Clinique", "palette": ("#0d9488", "#38bdf8"), "devise": "FCFA", "icone": "🩺",
        "slogan": "Votre santé, notre priorité",
        "accroche": "Une équipe attentive pour vous accueillir, vous écouter et vous soigner.",
        "atouts": [("👩‍⚕️", "Équipe qualifiée", "Des professionnels à votre écoute."), ("📅", "Rendez-vous faciles", "Prenez rendez-vous en quelques clics."), ("🔒", "Confidentialité", "Vos informations restent protégées.")],
        "entites": [{"table": "services", "libelle": "Services", "singulier": "service", "icone": "🩺", "titre": "nom", "image": "image", "prix": "tarif", "resume": "description",
                     "champs": [_c("nom", "texte", "Service", True), _c("tarif", "nombre", "Tarif"), _c("description", "long", "Description"), _c("image", "image", "Adresse de l'image")],
                     "exemples": [{"nom": "Consultation générale", "tarif": 5000, "description": "Un bilan complet avec un médecin généraliste.", "image": "https://images.unsplash.com/photo-1576091160399-112ba8d25d1d?w=600"},
                                  {"nom": "Soins dentaires", "tarif": 15000, "description": "Détartrage, soins et conseils pour vos dents.", "image": "https://images.unsplash.com/photo-1606811841689-23dfddce3e95?w=600"},
                                  {"nom": "Analyses de laboratoire", "tarif": 8000, "description": "Résultats fiables et rapides.", "image": "https://images.unsplash.com/photo-1579154204601-01588f351e67?w=600"}]},
                    {"table": "rendez_vous", "libelle": "Rendez-vous", "singulier": "rendez-vous", "icone": "📅", "public": False, "titre": "nom", "image": None, "prix": None, "resume": "motif",
                     "champs": [_c("nom", "texte", "Patient", True), _c("telephone", "texte", "Téléphone"), _c("date_rdv", "date", "Date", True), _c("motif", "long", "Motif")],
                     "exemples": []}],
    },
    "blog": {
        "mots": r"blog|actualites?|journal|magazine|articles?|news|media",
        "nom": "Mon Blog", "palette": ("#7c3aed", "#ec4899"), "devise": "FCFA", "icone": "📰",
        "slogan": "Des idées, des histoires, des conseils",
        "accroche": "Lisez nos derniers articles et restez informé.",
        "atouts": [("✍️", "Contenu original", "Des articles écrits avec soin."), ("🗂️", "Bien classé", "Retrouvez facilement chaque sujet."), ("💬", "Échangeons", "Écrivez-nous vos idées et vos questions.")],
        "entites": [{"table": "articles", "libelle": "Articles", "singulier": "article", "icone": "📰", "titre": "titre", "image": "image", "prix": None, "resume": "contenu",
                     "champs": [_c("titre", "texte", "Titre", True), _c("auteur", "texte", "Auteur"), _c("contenu", "long", "Contenu", True), _c("image", "image", "Adresse de l'image")],
                     "exemples": [{"titre": "Bienvenue sur le blog", "auteur": "La rédaction", "contenu": "Ce blog partage des idées utiles. Reviens souvent : de nouveaux articles arrivent chaque semaine.", "image": "https://images.unsplash.com/photo-1499750310107-5fef28a66643?w=600"},
                                  {"titre": "Bien démarrer un projet", "auteur": "La rédaction", "contenu": "Commence petit, avance vite, et teste auprès de vraies personnes dès la première semaine.", "image": "https://images.unsplash.com/photo-1455390582262-044cdead277a?w=600"}]}],
    },
    "portfolio": {
        "mots": r"portfolio|portefeuille|cv en ligne|freelance|photographe|designer|artiste|mon travail|vitrine personnelle",
        "nom": "Mon Portfolio", "palette": ("#6366f1", "#22d3ee"), "devise": "FCFA", "icone": "💼",
        "slogan": "Créer, construire, livrer",
        "accroche": "Voici une sélection de mes réalisations. Parlons de votre prochain projet.",
        "atouts": [("🎨", "Créatif", "Des idées nouvelles à chaque projet."), ("⚡", "Efficace", "Des délais tenus et un travail soigné."), ("🤝", "À l'écoute", "Un vrai dialogue du début à la fin.")],
        "entites": [{"table": "projets", "libelle": "Réalisations", "singulier": "réalisation", "icone": "💼", "titre": "titre", "image": "image", "prix": None, "resume": "description",
                     "champs": [_c("titre", "texte", "Titre", True), _c("categorie", "texte", "Catégorie"), _c("description", "long", "Description"), _c("lien", "texte", "Lien du projet"), _c("image", "image", "Adresse de l'image")],
                     "exemples": [{"titre": "Site de restaurant", "categorie": "Web", "description": "Un site avec menu en ligne et réservation.", "lien": "", "image": "https://images.unsplash.com/photo-1467232004584-a241de8bcf5d?w=600"},
                                  {"titre": "Application de gestion", "categorie": "Logiciel", "description": "Suivi des ventes et des stocks.", "lien": "", "image": "https://images.unsplash.com/photo-1551288049-bebda4e38f71?w=600"}]}],
    },
    "immobilier": {
        "mots": r"immobilier|immobiliere|agence immobiliere|maisons?|appartements?|terrains?|location de|logements?|annonces?|villas?",
        "nom": "Mon Agence Immobilière", "palette": ("#0ea5e9", "#22c55e"), "devise": "FCFA", "icone": "🏠",
        "slogan": "Trouvez le lieu qui vous ressemble",
        "accroche": "Maisons, appartements et terrains : trouvez votre prochain chez-vous.",
        "atouts": [("🔑", "Biens vérifiés", "Chaque annonce est contrôlée."), ("🤝", "Accompagnement", "Nous vous guidons jusqu'à la signature."), ("📍", "Bien situés", "Des quartiers pratiques et sûrs.")],
        "entites": [{"table": "annonces", "libelle": "Annonces", "singulier": "annonce", "icone": "🏠", "titre": "titre", "image": "image", "prix": "prix", "resume": "description",
                     "champs": [_c("titre", "texte", "Titre", True), _c("ville", "texte", "Ville"), _c("surface", "entier", "Surface (m²)"), _c("prix", "nombre", "Prix", True), _c("description", "long", "Description"), _c("image", "image", "Adresse de l'image")],
                     "exemples": [{"titre": "Villa 4 chambres", "ville": "Douala", "surface": 220, "prix": 45000000, "description": "Villa spacieuse avec jardin, dans un quartier calme.", "image": "https://images.unsplash.com/photo-1564013799919-ab600027ffc6?w=600"},
                                  {"titre": "Appartement moderne", "ville": "Yaoundé", "surface": 85, "prix": 18000000, "description": "Appartement lumineux proche des commerces.", "image": "https://images.unsplash.com/photo-1502672260266-1c1ef2d93688?w=600"}]}],
    },
    "evenements": {
        "mots": r"evenements?|concert|spectacle|billetterie|festival|conference|seminaire|mariage|soiree",
        "nom": "Mes Événements", "palette": ("#db2777", "#8b5cf6"), "devise": "FCFA", "icone": "🎟️",
        "slogan": "Des moments à ne pas manquer",
        "accroche": "Découvrez les prochains événements et réservez votre place.",
        "atouts": [("🎤", "Programme riche", "Des événements pour tous les goûts."), ("🎫", "Réservation simple", "Réservez en quelques clics."), ("📣", "Toujours informé", "Ne ratez aucune date.")],
        "entites": [{"table": "evenements", "libelle": "Événements", "singulier": "événement", "icone": "🎟️", "titre": "titre", "image": "image", "prix": "prix", "resume": "description",
                     "champs": [_c("titre", "texte", "Titre", True), _c("date_evenement", "date", "Date", True), _c("lieu", "texte", "Lieu"), _c("prix", "nombre", "Prix d'entrée"), _c("description", "long", "Description"), _c("image", "image", "Adresse de l'image")],
                     "exemples": [{"titre": "Grand concert d'ouverture", "date_evenement": "2027-01-15", "lieu": "Palais des congrès", "prix": 5000, "description": "Une soirée de musique en direct.", "image": "https://images.unsplash.com/photo-1501386761578-eac5c94b800a?w=600"},
                                  {"titre": "Conférence jeunesse", "date_evenement": "2027-02-20", "lieu": "Salle polyvalente", "prix": 0, "description": "Entrée libre, échanges et ateliers.", "image": "https://images.unsplash.com/photo-1540575467063-178a50c2df87?w=600"}]}],
    },
    "association": {
        "mots": r"association|ong|fondation|solidarite|benevolat|eglise|communaute|don|humanitaire",
        "nom": "Mon Association", "palette": ("#16a34a", "#06b6d4"), "devise": "FCFA", "icone": "🤝",
        "slogan": "Ensemble, nous faisons la différence",
        "accroche": "Rejoignez notre communauté et participez à nos actions.",
        "atouts": [("🌍", "Impact local", "Des actions utiles près de chez nous."), ("🙌", "Bénévoles", "Chacun peut aider à sa manière."), ("📊", "Transparence", "Nous rendons compte de nos actions.")],
        "entites": [{"table": "actions", "libelle": "Nos actions", "singulier": "action", "icone": "🤝", "titre": "titre", "image": "image", "prix": None, "resume": "description",
                     "champs": [_c("titre", "texte", "Titre", True), _c("date_action", "date", "Date"), _c("description", "long", "Description"), _c("image", "image", "Adresse de l'image")],
                     "exemples": [{"titre": "Collecte de fournitures scolaires", "date_action": "2027-03-10", "description": "Aidons les enfants à bien commencer l'année.", "image": "https://images.unsplash.com/photo-1488521787991-ed7bbaae773c?w=600"}]}],
    },
    "generique": {
        "mots": r".",
        "nom": "Mon Site", "palette": ("#3b82f6", "#a855f7"), "devise": "FCFA", "icone": "🌐",
        "slogan": "Un site simple, moderne et sécurisé",
        "accroche": "Bienvenue ! Découvrez ce que nous proposons.",
        "atouts": [("⚡", "Rapide", "Un site léger qui s'affiche vite."), ("🔒", "Sécurisé", "Vos données sont protégées."), ("📱", "Pour tous les écrans", "Téléphone, tablette ou ordinateur.")],
        "entites": [{"table": "elements", "libelle": "Éléments", "singulier": "élément", "icone": "📦", "titre": "titre", "image": "image", "prix": None, "resume": "description",
                     "champs": [_c("titre", "texte", "Titre", True), _c("description", "long", "Description"), _c("image", "image", "Adresse de l'image")],
                     "exemples": [{"titre": "Premier élément", "description": "Modifie ou supprime cet exemple depuis l'administration.", "image": "https://images.unsplash.com/photo-1519389950473-47ba0277781c?w=600"}]}],
    },
}

COULEURS = {
    "bleu": ("#3b82f6", "#06b6d4"), "vert": ("#16a34a", "#84cc16"), "rouge": ("#e11d48", "#f97316"),
    "violet": ("#7c3aed", "#ec4899"), "orange": ("#f97316", "#facc15"), "rose": ("#ec4899", "#8b5cf6"),
    "jaune": ("#eab308", "#f97316"), "turquoise": ("#14b8a6", "#3b82f6"), "noir": ("#64748b", "#94a3b8"), "gris": ("#64748b", "#94a3b8"),
}

TYPES_PAR_NOM = [
    (r"prix|tarif|montant|cout|salaire|budget|moyenne|note", "nombre"), (r"quantite|stock|nombre|age|surface|personnes|duree_jours", "entier"),
    (r"email|mail|courriel", "email"), (r"date|jour|naissance", "date"), (r"image|photo|logo|avatar|illustration", "image"),
    (r"description|contenu|texte|message|commentaire|notes?|remarques?|resume|biographie|motif", "long"), (r"actif|publie|disponible|valide|visible", "booleen"),
]


def _detecter_domaine(n):
    for cle, d in DOMAINES.items():
        if cle != "generique" and re.search(r"\b(?:" + d["mots"] + r")\b", n):
            return cle
    return "generique"


def _extraire_nom(original, n, defaut):
    m = re.search(r"\b(?:nomm|appel|intitul)[ée]e?s?\s+[\"«']?([^\"»',.;:\n]{2,40})", original, re.I)
    if m:
        brut = re.split(r"\s+(?:avec|et|qui|pour|en|dans|sur|ayant|contenant|complet)\b", m.group(1).strip(), flags=re.I)[0]
        return _propre(brut).title() if brut.islower() else _propre(brut)
    m = re.search(r"\b(?:pour|de)\s+(?:la |le |l'|les |mon |ma |notre |ton )?(?:entreprise|societe|boutique|restaurant|ecole|clinique|association|agence|cabinet|marque)\s+([A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*){0,3})", original)
    if m:
        return _propre(m.group(1))
    m = re.search(r"\b(?:[Pp]our|[Dd]e)\s+(?:la |le |l'|l’)?([A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*){0,3})\b", original)
    if m and _n(m.group(1)) not in ("crix", "moi"):
        return _propre(m.group(1))
    return defaut


def _type_pour(nom):
    n = _n(nom).replace(" ", "_")
    for motif, genre in TYPES_PAR_NOM:
        if re.search(motif, n):
            return genre
    return "texte"


def _identifiant(texte):
    return re.sub(r"[^a-z0-9]+", "_", _n(texte)).strip("_")[:30] or "champ"


def construire_spec(demande, nom=None, brief=None):
    """`brief` (dict validé par maquette.valider) impose nom, couleurs, textes et entités."""
    original = str(demande)
    n = _n(original + " " + (brief or {}).get("slogan", "") + " " + " ".join(
        s.get("titre", "") for s in (brief or {}).get("sections", [])))
    cle = (brief or {}).get("domaine") or _detecter_domaine(n)
    if cle not in DOMAINES:
        cle = "generique"
    d = DOMAINES[cle]
    prim, sec = d["palette"]
    for mot, paire in COULEURS.items():
        if re.search(r"\b(?:en|de couleur|couleur|theme|tons?)\s+" + mot + r"\b", n):
            prim, sec = paire
            break
    spec = {
        "version": 1, "domaine": cle, "nom": "", "slug": "", "slug_db": "",
        "slogan": d["slogan"], "accroche": d["accroche"], "icone": d["icone"], "devise": d["devise"],
        "fuseau": "Africa/Douala", "primaire": prim, "secondaire": sec,
        "atouts": [list(a) for a in d["atouts"]],
        "entites": json.loads(json.dumps(d["entites"])), "pages": [], "sections": [],
        "demande": original[:300],
    }
    if brief:
        if brief.get("nom"):
            spec["nom"] = _propre(brief["nom"])
        if brief.get("slogan"):
            spec["slogan"] = _propre(brief["slogan"])[:90]
        if brief.get("accroche"):
            spec["accroche"] = _propre(brief["accroche"])[:300]
        if brief.get("primaire"):
            spec["primaire"] = brief["primaire"]
        if brief.get("secondaire"):
            spec["secondaire"] = brief["secondaire"]
        if brief.get("entites"):
            spec["entites"] = brief["entites"]
        if brief.get("sections"):
            spec["sections"] = brief["sections"]
    spec["nom"] = _propre(nom) if nom else (spec["nom"] or _extraire_nom(original, n, d["nom"]))
    spec["slug"] = _slug(spec["nom"])
    spec["slug_db"] = _identifiant(spec["nom"])[:20] or "site"
    return spec


# ---------------------------------------------------------------------------
# Génération
# ---------------------------------------------------------------------------

def _php(valeur):
    """Littéral PHP sûr (entre apostrophes) à partir d'un texte."""
    return "'" + str(valeur).replace("\\", "\\\\").replace("'", "\\'") + "'"


def _html(texte):
    return str(texte).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _tables_php(spec):
    lignes = ["'users' => 'Utilisateurs'"] + ["%s => %s" % (_php(e["table"]), _php(e["libelle"])) for e in spec["entites"]]
    return "[" + ", ".join(lignes) + "]"


def _remplir(modele, spec):
    return (modele.replace("__NOM__", spec["nom"]).replace("__SLUG_DB__", spec["slug_db"]).replace("__SLUG__", spec["slug"])
            .replace("__DEVISE__", spec["devise"]).replace("__FUSEAU__", spec["fuseau"])
            .replace("__CONTACT_TEXTE__", "Une question, un projet ? Écris-nous : nous répondons rapidement.")
            .replace("__TABLES_PHP__", _tables_php(spec)))


def _champs_php(entite):
    morceaux = []
    for c in entite["champs"]:
        morceaux.append("%s => ['type' => %s, 'label' => %s, 'requis' => %s]" % (_php(c["nom"]), _php(c["type"]), _php(c["label"]), "true" if c.get("requis") else "false"))
    return "[\n    " + ",\n    ".join(morceaux) + "\n]"


def _publiques(spec):
    return [e for e in spec["entites"] if e.get("public", True)]


def _nav_liens(spec):
    liens = [("index.php", "Accueil")]
    liens += [(e["table"] + ".php", e["libelle"]) for e in _publiques(spec)]
    liens += [(p["fichier"], p["titre"]) for p in spec.get("pages", [])]
    liens += [("contact.php", "Contact")]
    return liens


def _header(spec):
    items = "\n".join("      <a href=\"<?= e(url(%s)) ?>\"<?= $courant === %s ? ' aria-current=\"page\"' : '' ?>>%s</a>" % (_php(f), _php(f), _html(t)) for f, t in _nav_liens(spec))
    return """<?php
require_once __DIR__ . '/admin_nav.php';
$titre_page = isset($titre) ? $titre . ' — ' . APP_NAME : APP_NAME . ' — ' . %s;
$utilisateur_h = current_user();
$courant = basename($_SERVER['SCRIPT_NAME']);
$messages_flash = flash() ?: [];
?><!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title><?= e($titre_page) ?></title>
  <meta name="description" content="<?= e(isset($description) ? $description : %s) ?>">
  <link rel="stylesheet" href="<?= e(url('assets/css/style.css')) ?>">
</head>
<body>
<header class="site-header"><div class="container nav-wrap">
  <a class="brand" href="<?= e(url('index.php')) ?>"><span class="brand-mark">%s</span><?= e(APP_NAME) ?></a>
  <nav id="nav" aria-label="Navigation principale">
%s
    <?php if ($utilisateur_h) { ?>
      <a href="<?= e(url('dashboard.php')) ?>"<?= $courant === 'dashboard.php' ? ' aria-current="page"' : '' ?>>Mon espace</a>
      <?php if ($utilisateur_h['role'] === 'admin') { ?><a href="<?= e(url('admin/index.php')) ?>">Administration</a><?php } ?>
      <form method="post" action="<?= e(url('logout.php')) ?>" style="display:inline"><?= csrf_field() ?><button class="linklike" type="submit">Déconnexion</button></form>
    <?php } else { ?>
      <a href="<?= e(url('login.php')) ?>"<?= $courant === 'login.php' ? ' aria-current="page"' : '' ?>>Connexion</a>
      <a class="btn btn-primary btn-sm" href="<?= e(url('register.php')) ?>">Inscription</a>
    <?php } ?>
  </nav>
  <div class="nav-actions"><button class="icon-btn" id="themeToggle" type="button" aria-label="Changer de thème"></button><button class="icon-btn" id="navToggle" type="button" aria-label="Menu" aria-expanded="false">☰</button></div>
</div></header>
<div class="flash-zone" role="status"><?php foreach ($messages_flash as $f) { ?><div class="flash <?= $f['t'] === 'success' ? '' : e($f['t']) ?>"><?= e($f['m']) ?></div><?php } ?></div>
<main>
""" % (_php(spec["slogan"]), _php(spec["accroche"]), _html(spec["nom"][:1].upper()), items)


def _footer(spec):
    liens = "\n".join("      <li><a href=\"<?= e(url(%s)) ?>\">%s</a></li>" % (_php(f), _html(t)) for f, t in _nav_liens(spec))
    return """</main>
<footer class="site-footer"><div class="container">
  <div class="footer-grid">
    <div><a class="brand" href="<?= e(url('index.php')) ?>"><span class="brand-mark">%s</span><?= e(APP_NAME) ?></a><p class="muted" style="margin-top:.8rem">%s</p></div>
    <div><h3>Navigation</h3><ul>
%s
    </ul></div>
    <div><h3>Compte</h3><ul>
      <li><a href="<?= e(url('login.php')) ?>">Connexion</a></li>
      <li><a href="<?= e(url('register.php')) ?>">Inscription</a></li>
    </ul></div>
  </div>
  <small>© <?= date('Y') ?> <?= e(APP_NAME) ?>. Tous droits réservés.</small>
</div></footer>
<script src="<?= e(url('assets/js/main.js')) ?>"></script>
</body>
</html>
""" % (_html(spec["nom"][:1].upper()), _html(spec["slogan"]), liens)


def _admin_nav(spec):
    liens = ["['index.php', 'Tableau de bord']"] + ["[%s, %s]" % (_php(e["table"] + ".php"), _php(e["libelle"])) for e in spec["entites"]]
    liens += ["['messages.php', 'Messages']", "['users.php', 'Utilisateurs']"]
    return """<?php
/** Barre de navigation de l'administration. */
function admin_nav()
{
    $courant = basename($_SERVER['SCRIPT_NAME']);
    $liens = [%s];
    echo '<nav class="admin-nav" aria-label="Administration">';
    foreach ($liens as $l) {
        echo '<a href="' . e(url('admin/' . $l[0])) . '"' . ($courant === $l[0] ? ' class="actif"' : '') . '>' . e($l[1]) . '</a>';
    }
    echo '<a href="' . e(url('index.php')) . '">← Voir le site</a></nav>';
}
""" % ", ".join(liens)


def _carte(e):
    """Code PHP d'une carte pour une ligne $r de l'entité."""
    t, img, prix, res = e["titre"], e.get("image"), e.get("prix"), e.get("resume")
    s = "<a class=\"card reveal\" href=\"<?= e(url('%s.php')) ?>?id=<?= (int)$r['id'] ?>\" style=\"color:inherit;text-decoration:none\">\n" % e["table"]
    if img:
        s += "  <?php if (!empty($r['%s'])) { ?><img class=\"cover\" src=\"<?= e($r['%s']) ?>\" alt=\"<?= e($r['%s']) ?>\" loading=\"lazy\"><?php } ?>\n" % (img, img, t)
    s += "  <h3><?= e($r['%s']) ?></h3>\n" % t
    if res:
        s += "  <p class=\"muted\"><?= e(mb_strlen((string)$r['%s']) > 110 ? mb_substr((string)$r['%s'], 0, 110) . '…' : $r['%s']) ?></p>\n" % (res, res, res)
    if prix:
        s += "  <div class=\"price\"><?= number_format((float)$r['%s'], 0, ',', ' ') ?> <?= e(APP_CURRENCY) ?></div>\n" % prix
    return s + "</a>"

def _sections(spec):
    """Sections libres issues d'une maquette, rendues telles quelles (texte échappé)."""
    blocs = []
    for section in spec.get("sections", []):
        items = "".join("<li>%s</li>" % _html(i) for i in section.get("items", []))
        blocs.append("<section class=\"section\"><div class=\"container\" style=\"max-width:760px\">"
                     "<h2>%s</h2><p class=\"muted\">%s</p>%s</div></section>"
                     % (_html(section["titre"]), _html(section.get("texte", "")),
                        ("<ul>" + items + "</ul>") if items else ""))
    return "\n".join(blocs)

def _index(spec):
    pub = _publiques(spec)
    principal = pub[0] if pub else None
    atouts = "\n".join("    <div class=\"card reveal\"><div class=\"icon\">%s</div><h3>%s</h3><p class=\"muted\">%s</p></div>" % (_html(a[0]), _html(a[1]), _html(a[2])) for a in spec["atouts"])
    recents = ""
    if principal:
        recents = """<section class="section alt"><div class="container">
  <div class="section-title"><h2>%s</h2><p class="muted">Les plus récents</p></div>
  <?php $lignes = db()->query('SELECT * FROM `%s` ORDER BY id DESC LIMIT 6')->fetchAll(); ?>
  <?php if (!$lignes) { ?><p class="empty">Bientôt du contenu ici.</p><?php } ?>
  <div class="grid cards">
  <?php foreach ($lignes as $r) { ?>
%s
  <?php } ?>
  </div>
  <p style="text-align:center;margin-top:2rem"><a class="btn btn-ghost" href="<?= e(url('%s.php')) ?>">Tout voir →</a></p>
</div></section>""" % (_html(principal["libelle"]), principal["table"], _carte(principal), principal["table"])
    stats = ""
    if principal:
        stats = """<section class="section"><div class="container"><div class="stats">
  <div class="stat"><strong data-count="<?= (int)db()->query('SELECT COUNT(*) FROM `%s`')->fetchColumn() ?>">0</strong><span class="muted">%s</span></div>
  <div class="stat"><strong data-count="<?= (int)db()->query('SELECT COUNT(*) FROM users')->fetchColumn() ?>">0</strong><span class="muted">Membres</span></div>
</div></div></section>""" % (principal["table"], _html(principal["libelle"]))
    bouton = "<a class=\"btn btn-primary\" href=\"<?= e(url('%s.php')) ?>\">%s</a>" % (principal["table"], _html("Voir : " + principal["libelle"])) if principal else ""
    return """<?php
require __DIR__ . '/includes/bootstrap.php';
require __DIR__ . '/includes/header.php';
?>
<section class="hero"><div class="container">
  <span class="pill">%s %s</span>
  <h1 style="margin-top:1rem"><?= e(APP_NAME) ?></h1>
  <p class="lead">%s</p>
  <div class="actions">%s<a class="btn btn-ghost" href="<?= e(url('contact.php')) ?>">Nous contacter</a></div>
</div></section>%s
<section class="section"><div class="container"><div class="grid cards">
%s
</div></div></section>
%s
%s
<section class=\"section\"><div class=\"container\"><div class=\"cta-band reveal\">
  <h2>Prêt à commencer ?</h2><p class="muted">Crée ton compte gratuitement ou écris-nous.</p>
  <a class="btn btn-primary" href="<?= e(url('register.php')) ?>">Créer un compte</a>
</div></div></section>
<?php require __DIR__ . '/includes/footer.php'; ?>
""" % (_html(spec["icone"]), _html(spec["slogan"]), _html(spec["accroche"]), bouton, atouts, recents, stats, _sections(spec))


def _entite_publique(spec, e):
    detail = "\n".join("      <p><strong>%s :</strong> <?= e($r['%s']) ?></p>" % (_html(c["label"]), c["nom"]) for c in e["champs"] if c["type"] not in ("image", "booleen") and c["nom"] != e["titre"])
    image = "<?php if (!empty($r['%s'])) { ?><img src=\"<?= e($r['%s']) ?>\" alt=\"<?= e($r['%s']) ?>\" style=\"border-radius:18px;width:100%%\"><?php } ?>" % (e["image"], e["image"], e["titre"]) if e.get("image") else ""
    return """<?php
require __DIR__ . '/includes/bootstrap.php';
$titre = %s;
$id = (int)($_GET['id'] ?? 0);
$q = trim((string)($_GET['q'] ?? ''));
if ($id) {
    $requete = db()->prepare('SELECT * FROM `%s` WHERE id = ?');
    $requete->execute([$id]);
    $r = $requete->fetch();
    if (!$r) { http_response_code(404); }
    else { $titre = (string)$r['%s']; }
} elseif ($q !== '') {
    $requete = db()->prepare('SELECT * FROM `%s` WHERE `%s` LIKE ? ORDER BY id DESC LIMIT 100');
    $requete->execute(['%%' . $q . '%%']);
    $lignes = $requete->fetchAll();
} else {
    $lignes = db()->query('SELECT * FROM `%s` ORDER BY id DESC LIMIT 100')->fetchAll();
}
require __DIR__ . '/includes/header.php';
?>
<section class="section"><div class="container">
<?php if ($id) { ?>
  <?php if (!$r) { ?>
    <p class="empty">Cet élément n'existe pas ou a été supprimé.</p>
  <?php } else { ?>
    <p><a href="<?= e(url('%s.php')) ?>">← Retour</a></p>
    <div class="two-col">
      <div>%s</div>
      <div>
      <h1 style="font-size:2.2rem"><?= e($r['%s']) ?></h1>
%s
      </div>
    </div>
  <?php } ?>
<?php } else { ?>
  <div class="section-title"><h1 style="font-size:2.4rem">%s</h1></div>
  <form method="get" style="max-width:480px;margin:0 auto 2rem;display:flex;gap:.6rem">
    <input type="text" name="q" value="<?= e($q) ?>" placeholder="Rechercher…" aria-label="Rechercher" maxlength="80">
    <button class="btn btn-primary" type="submit">Chercher</button>
  </form>
  <?php if (!$lignes) { ?><p class="empty">Aucun résultat pour le moment.</p><?php } ?>
  <div class="grid cards">
  <?php foreach ($lignes as $r) { ?>
%s
  <?php } ?>
  </div>
<?php } ?>
</div></section>
<?php require __DIR__ . '/includes/footer.php'; ?>
""" % (_php(e["libelle"]), e["table"], e["titre"], e["table"], e["titre"], e["table"], e["table"], image, e["titre"], detail, _html(e["libelle"]), _carte(e))


def _admin_entite(e):
    return """<?php
require __DIR__ . '/../includes/bootstrap.php';
require_admin();
$titre = %s;
require __DIR__ . '/../includes/header.php';
crud_page(%s, %s, %s);
require __DIR__ . '/../includes/footer.php';
""" % (_php("Admin — " + e["libelle"]), _php(e["table"]), _php(e["libelle"]), _champs_php(e))


def _page_libre(spec, p):
    paragraphes = "\n".join("    <p>%s</p>" % _html(t) for t in p.get("paragraphes", []))
    return """<?php
require __DIR__ . '/includes/bootstrap.php';
$titre = %s;
require __DIR__ . '/includes/header.php';
?>
<section class="section"><div class="container" style="max-width:820px">
  <h1>%s</h1>
%s
</div></section>
<?php require __DIR__ . '/includes/footer.php'; ?>
""" % (_php(p["titre"]), _html(p["titre"]), paragraphes)


def _apropos(spec):
    return _page_libre(spec, {"titre": "À propos", "paragraphes": [
        spec["nom"] + " : " + spec["slogan"].lower() + ".", spec["accroche"],
        "Ce site a été conçu pour être rapide, simple à utiliser et sécurisé. Écris-nous via la page Contact : nous te répondrons avec plaisir."]})


def _sql_type(type_, driver):
    sqlite = driver == "sqlite"
    return {"texte": "TEXT" if sqlite else "VARCHAR(255)", "long": "TEXT", "email": "TEXT" if sqlite else "VARCHAR(190)",
            "nombre": "REAL" if sqlite else "DECIMAL(14,2)", "entier": "INTEGER" if sqlite else "INT", "date": "TEXT" if sqlite else "DATE",
            "image": "TEXT" if sqlite else "VARCHAR(500)", "booleen": "INTEGER NOT NULL DEFAULT 0" if sqlite else "TINYINT(1) NOT NULL DEFAULT 0"}.get(type_, "TEXT")


def _sql_valeur(v, type_):
    if v is None or v == "":
        return "NULL" if type_ in ("nombre", "entier", "date") else "''"
    if type_ in ("nombre", "entier", "booleen"):
        return str(float(v)) if type_ == "nombre" else str(int(v))
    return "'" + str(v).replace("'", "''") + "'"


def sql_entite(e, driver, avec_exemples=True):
    sqlite = driver == "sqlite"
    pk = "id INTEGER PRIMARY KEY AUTOINCREMENT" if sqlite else "id INT AUTO_INCREMENT PRIMARY KEY"
    colonnes = [pk] + ["`%s` %s" % (c["nom"], _sql_type(c["type"], driver)) for c in e["champs"]] + ["cree_le DATETIME DEFAULT CURRENT_TIMESTAMP"]
    sql = "CREATE TABLE IF NOT EXISTS `%s` (\n  %s\n)%s;\n" % (e["table"], ",\n  ".join(colonnes), "" if sqlite else " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4")
    if avec_exemples:
        types = {c["nom"]: c["type"] for c in e["champs"]}
        for ligne in e.get("exemples", []):
            noms = [k for k in ligne if k in types]
            sql += "INSERT INTO `%s` (%s) VALUES (%s);\n" % (e["table"], ", ".join("`%s`" % k for k in noms), ", ".join(_sql_valeur(ligne[k], types[k]) for k in noms))
    return sql


def sql_schema(spec, driver):
    sqlite = driver == "sqlite"
    pk = "id INTEGER PRIMARY KEY AUTOINCREMENT" if sqlite else "id INT AUTO_INCREMENT PRIMARY KEY"
    fin = "" if sqlite else " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
    texte = "-- Base de données du site « %s » (%s). Généré par Crix.\n" % (spec["nom"], "SQLite (démonstration)" if sqlite else "MySQL / MariaDB")
    if not sqlite:
        texte += "-- Sur un hébergement : crée la base dans cPanel, ouvre phpMyAdmin, choisis-la, puis « Importer » ce fichier.\n"
    texte += "CREATE TABLE IF NOT EXISTS `users` (\n  %s,\n  nom %s NOT NULL,\n  email %s NOT NULL UNIQUE,\n  mot_de_passe %s NOT NULL,\n  role %s NOT NULL DEFAULT 'user',\n  cree_le DATETIME DEFAULT CURRENT_TIMESTAMP\n)%s;\n" % (
        pk, _sql_type("texte", driver), _sql_type("email", driver), _sql_type("texte", driver), _sql_type("texte", driver), fin)
    texte += "CREATE TABLE IF NOT EXISTS `messages` (\n  %s,\n  nom %s,\n  email %s,\n  sujet %s,\n  message TEXT,\n  lu %s,\n  cree_le DATETIME DEFAULT CURRENT_TIMESTAMP\n)%s;\n" % (
        pk, _sql_type("texte", driver), _sql_type("email", driver), _sql_type("texte", driver), "INTEGER NOT NULL DEFAULT 0" if sqlite else "TINYINT(1) NOT NULL DEFAULT 0", fin)
    texte += "CREATE TABLE IF NOT EXISTS `tentatives` (\n  %s,\n  ip %s,\n  cree_le DATETIME\n)%s;\n" % (pk, _sql_type("texte", driver), fin)
    for e in spec["entites"]:
        texte += "\n" + sql_entite(e, driver)
    return texte


def _readme(spec):
    tables = ", ".join(e["table"] for e in spec["entites"])
    return """# %(nom)s

%(slogan)s. Site web complet généré par Crix : PHP + base de données, avec inscription, connexion, administration et formulaire de contact.

## Tester sur ton ordinateur (démonstration, sans rien installer d'autre que PHP)
1. Double-clique sur `LANCER_LE_SITE.bat` (ou : `php -S localhost:8080` dans ce dossier avec la variable DB_DRIVER=sqlite).
2. Ouvre http://localhost:8080
3. Va sur « Inscription » : **le premier compte créé devient administrateur**. Tu accèdes ensuite à `/admin/`.

## Publier sur un hébergement (cPanel, o2switch, Hostinger, etc.)
1. Dans cPanel > « Bases de données MySQL » : crée une base, un utilisateur et un mot de passe, puis donne tous les droits à cet utilisateur sur la base.
2. Dans phpMyAdmin : choisis la base, clique « Importer » et envoie `database/schema.sql`.
3. Dans `includes/`, copie `config.local.php.example` en `config.local.php` et remplis TES identifiants (nom de la base, utilisateur, mot de passe). Ne partage jamais ce fichier.
4. Envoie tous les fichiers (sauf `data/`) dans `public_html` avec le gestionnaire de fichiers ou FTP.
5. Crée le premier compte via « Inscription » : il sera administrateur. Active ensuite le HTTPS (certificat gratuit Let's Encrypt dans cPanel).

## Contenu
- Pages publiques : accueil, %(tables_pub)s, à propos, contact.
- Espace membre : inscription, connexion, changement de mot de passe.
- Administration (`/admin/`) : tableau de bord, gestion de : %(tables)s, messages reçus, utilisateurs.
- Base de données : `database/schema.sql` (MySQL) et `database/schema.sqlite.sql` (démonstration).

## Sécurité intégrée
Requêtes préparées (pas d'injection SQL), jetons CSRF sur tous les formulaires, mots de passe hachés, sessions durcies, blocage après trop d'échecs de connexion, échappement de toutes les sorties, dossiers internes protégés par `.htaccess`.
Exige PHP 7.4 ou plus récent (extensions PDO MySQL et mbstring, présentes sur tous les hébergements courants).
""" % {"nom": spec["nom"], "slogan": spec["slogan"], "tables": tables, "tables_pub": ", ".join(e["libelle"].lower() for e in _publiques(spec)) or "contenu"}


BAT = """@echo off
chcp 65001 >nul
title %s
cd /d "%%~dp0"
set DB_DRIVER=sqlite
where php >nul 2>nul
if errorlevel 1 (
  if exist "C:\\xampp\\php\\php.exe" ( set "PATH=C:\\xampp\\php;%%PATH%%" ) else (
    echo PHP est introuvable. Installe XAMPP (https://www.apachefriends.org) puis relance ce fichier.
    pause
    exit /b 1
  )
)
echo Le site tourne sur http://localhost:8080  (ferme cette fenetre pour l'arreter)
start "" http://localhost:8080
php -S 127.0.0.1:8080
"""


def fichiers(spec):
    """Tous les fichiers du projet : {chemin relatif: contenu texte}."""
    f = {}
    css = G.CSS + "\n/* Couleurs du site */\nhtml:root[data-theme],html:root:not([data-theme=\"zz\"]){--primary:%s;--secondary:%s}\n" % (spec["primaire"], spec["secondaire"])
    f["assets/css/style.css"] = css
    f["assets/js/main.js"] = G.JS
    for chemin, modele in (("includes/config.php", G.CONFIG_PHP), ("includes/config.local.php.example", G.CONFIG_LOCAL_EXEMPLE), ("includes/bootstrap.php", G.BOOTSTRAP_PHP),
                           ("includes/db.php", G.DB_PHP), ("includes/functions.php", G.FUNCTIONS_PHP), ("register.php", G.REGISTER_PHP), ("login.php", G.LOGIN_PHP),
                           ("logout.php", G.LOGOUT_PHP), ("dashboard.php", G.DASHBOARD_PHP), ("contact.php", G.CONTACT_PHP), ("admin/index.php", G.ADMIN_INDEX_PHP),
                           ("admin/messages.php", G.ADMIN_MESSAGES_PHP), ("admin/users.php", G.ADMIN_USERS_PHP), ("404.php", G.NOT_FOUND_PHP)):
        f[chemin] = _remplir(modele, spec)
    f["includes/header.php"] = _header(spec)
    f["includes/footer.php"] = _footer(spec)
    f["includes/admin_nav.php"] = _admin_nav(spec)
    f["index.php"] = _index(spec)
    f["a-propos.php"] = _apropos(spec)
    for e in spec["entites"]:
        if e.get("public", True):
            f[e["table"] + ".php"] = _entite_publique(spec, e)
        f["admin/" + e["table"] + ".php"] = _admin_entite(e)
    for p in spec.get("pages", []):
        f[p["fichier"]] = _page_libre(spec, p)
    f["database/schema.sql"] = sql_schema(spec, "mysql")
    f["database/schema.sqlite.sql"] = sql_schema(spec, "sqlite")
    f[".htaccess"] = G.HTACCESS_RACINE
    f["includes/.htaccess"] = G.HTACCESS_INTERDIT
    f["database/.htaccess"] = G.HTACCESS_INTERDIT
    f["data/.htaccess"] = G.HTACCESS_INTERDIT
    f["robots.txt"] = G.ROBOTS
    f["sitemap.xml"] = ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
                        "<urlset xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\">\n"
                        + "".join("  <url><loc>/%s</loc></url>\n" % p for p in
                                  ["index.php", "contact.php", "a-propos.php"]
                                  + [e["table"] + ".php" for e in _publiques(spec)])
                        + "</urlset>\n")
    f[".gitignore"] = "includes/config.local.php\ndata/*.sqlite\n"
    f["README.md"] = _readme(spec)
    f["LANCER_LE_SITE.bat"] = BAT % spec["nom"].replace("%", "")
    return f


# ---------------------------------------------------------------------------
# Écriture protégée (manifeste d'empreintes)
# ---------------------------------------------------------------------------

def _empreinte(texte):
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def ecrire(dossier, spec, quand_fichier=None):
    """Écrit les fichiers. Renvoie (écrits, gardés) : les fichiers que tu as modifié toi-même sont gardés tels quels."""
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    chemin_m = dossier / MANIFESTE
    try:
        manifeste = json.loads(chemin_m.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifeste = {}
    ecrits, gardes = [], []
    racine = dossier.resolve()
    for rel, contenu in fichiers(spec).items():
        cible = (dossier / rel).resolve()
        if racine not in cible.parents:
            continue
        nouveau = _empreinte(contenu)
        if cible.exists():
            actuel = _empreinte(cible.read_text(encoding="utf-8", errors="replace"))
            if actuel == nouveau:
                manifeste[rel] = nouveau
                continue
            if manifeste.get(rel) != actuel:        # modifié à la main, ou fichier qui n'est pas à Crix : on n'y touche pas
                gardes.append(rel)
                continue
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(contenu, encoding="utf-8", newline="\n" if not rel.endswith(".bat") else "\r\n")
        manifeste[rel] = _empreinte(cible.read_text(encoding="utf-8"))
        ecrits.append(rel)
        if quand_fichier:
            quand_fichier(rel)
    (dossier / FICHIER_SPEC).write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
    chemin_m.write_text(json.dumps(manifeste, indent=0), encoding="utf-8")
    return ecrits, gardes


def charger_spec(dossier):
    return json.loads((Path(dossier) / FICHIER_SPEC).read_text(encoding="utf-8"))


def trouver_projet(racine, nom=None):
    """Dernier projet construit par Crix dans l'espace de travail (ou celui dont le nom correspond)."""
    racine = Path(racine)
    trouves = []
    if racine.is_dir():
        for p in racine.rglob(FICHIER_SPEC):
            if len(p.relative_to(racine).parts) <= 3:
                trouves.append(p.parent)
    if not trouves:
        return None
    if nom:
        cle = _n(nom)
        for p in trouves:
            if cle and cle in _n(p.name):
                return p
    return max(trouves, key=lambda p: (p / FICHIER_SPEC).stat().st_mtime)


# ---------------------------------------------------------------------------
# Vérification
# ---------------------------------------------------------------------------

def trouver_php():
    chemin = shutil.which("php")
    if chemin:
        return chemin
    for c in (r"C:\xampp\php\php.exe", r"C:\wamp64\bin\php\php.exe", r"C:\laragon\bin\php\php.exe", r"C:\php\php.exe"):
        if os.path.isfile(c):
            return c
    return None


def _port_libre(debut=8080):
    for port in range(debut, debut + 40):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return debut


_serveur = {"proc": None, "port": None, "dossier": None}


def _demarrer(dossier, php, port, sqlite=True):
    env = dict(os.environ)
    if sqlite:
        env["DB_DRIVER"] = "sqlite"
    proc = subprocess.Popen([php, "-S", "127.0.0.1:%d" % port, "-t", str(dossier)], cwd=str(dossier), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        try:
            urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=1).read()
            return proc
        except Exception:
            if proc.poll() is not None:
                break
            time.sleep(0.15)
    return proc


def verifier(dossier):
    """Renvoie une liste de (ok, message). Ne modifie rien dans le projet (test sur une copie temporaire)."""
    dossier = Path(dossier)
    spec = charger_spec(dossier)
    res = []
    php = trouver_php()
    pages = sorted(p for p in dossier.rglob("*.php"))
    if php:
        mauvais = []
        for p in pages:
            r = subprocess.run([php, "-l", str(p)], capture_output=True, text=True, timeout=30)
            if r.returncode != 0:
                mauvais.append(p.name + " : " + (r.stdout + r.stderr).strip().splitlines()[0][:120])
        res.append((not mauvais, "PHP : %d fichiers sans erreur de syntaxe" % (len(pages) - len(mauvais)) if not mauvais else "Erreurs PHP : " + " ; ".join(mauvais)))
    else:
        res.append((True, "PHP n'est pas installé sur ce PC : vérification PHP ignorée (installe XAMPP pour tester le site)."))
    node = shutil.which("node")
    js = dossier / "assets/js/main.js"
    if node and js.is_file():
        r = subprocess.run([node, "--check", str(js)], capture_output=True, text=True, timeout=30)
        res.append((r.returncode == 0, "JavaScript : syntaxe correcte" if r.returncode == 0 else "Erreur JavaScript : " + r.stderr.strip().splitlines()[0][:120]))
    for nom in ("schema.sqlite.sql",):
        try:
            base = sqlite3.connect(":memory:")
            base.executescript((dossier / "database" / nom).read_text(encoding="utf-8"))
            nb = base.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchone()[0]
            base.close()
            res.append((True, "Base de données : %d tables créées sans erreur" % nb))
        except sqlite3.Error as erreur:
            res.append((False, "Erreur dans le schéma SQL : " + str(erreur)))
    sql_my = (dossier / "database" / "schema.sql").read_text(encoding="utf-8") if (dossier / "database" / "schema.sql").is_file() else ""
    res.append((bool(sql_my) and "CREATE TABLE" in sql_my, "Schéma MySQL (hébergement) présent" if sql_my else "schema.sql manquant"))
    if php and all(ok for ok, _ in res):
        copie = Path(tempfile.mkdtemp(prefix="crix_test_"))
        proc = None
        try:
            shutil.copytree(dossier, copie / "site", ignore=shutil.ignore_patterns("data", "config.local.php"))
            (copie / "site" / "data").mkdir(exist_ok=True)
            port = _port_libre(8300)
            proc = _demarrer(copie / "site", php, port)
            base_url = "http://127.0.0.1:%d/" % port
            pages_test = ["index.php", "contact.php", "login.php", "register.php", "a-propos.php", "404.php"] + [e["table"] + ".php" for e in _publiques(spec)] + [p["fichier"] for p in spec.get("pages", [])]
            pannes = []
            for page in pages_test:
                try:
                    with urllib.request.urlopen(base_url + page, timeout=10) as r:
                        corps = r.read().decode("utf-8", "replace")
                        code = r.status
                except urllib.error.HTTPError as erreur:
                    code, corps = erreur.code, erreur.read().decode("utf-8", "replace")
                except Exception as erreur:
                    code, corps = 0, str(erreur)
                if (code != 200 and page != "404.php") or re.search(r"(Fatal error|Parse error|Warning:|Notice:|Uncaught)", corps):
                    pannes.append("%s (code %s)" % (page, code))
            res.append((not pannes, "Test réel du site : %d pages s'affichent correctement" % len(pages_test) if not pannes else "Pages en erreur : " + ", ".join(pannes)))
            try:
                with urllib.request.urlopen(base_url + "admin/index.php", timeout=10) as r:
                    protege = "login" in r.geturl()
            except Exception:
                protege = False
            res.append((protege, "Administration protégée (redirige vers la connexion)" if protege else "L'administration n'est pas protégée !"))
        finally:
            if proc:
                proc.terminate()
            shutil.rmtree(copie, ignore_errors=True)
    return res


def rapport_verification(res):
    return "\n".join(("✔ " if ok else "✘ ") + msg for ok, msg in res)


def tout_va_bien(res):
    return all(ok for ok, _ in res)


def zipper(dossier, destination):
    """Archive prête à envoyer sur l'hébergement : sans base de démonstration ni identifiants locaux, avec les .htaccess."""
    import zipfile
    dossier = Path(dossier)
    destination = Path(destination)
    compteur, final = 1, destination
    while final.exists():
        final = destination.with_name(destination.stem + "-" + str(compteur) + destination.suffix)
        compteur += 1
    exclus = {MANIFESTE, FICHIER_SPEC, "config.local.php", "LANCER_LE_SITE.bat"}
    with zipfile.ZipFile(final, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(dossier.rglob("*")):
            rel = p.relative_to(dossier)
            if p.is_dir() or p.name in exclus or p.suffix == ".sqlite" or p.suffix == ".zip":
                continue
            z.write(p, (Path(dossier.name) / rel).as_posix())
    return final


# ---------------------------------------------------------------------------
# Lancement local
# ---------------------------------------------------------------------------

def lancer(dossier):
    """Démarre le site en local (127.0.0.1 seulement, jamais exposé). Renvoie (adresse, message)."""
    php = trouver_php()
    if not php:
        return None, "PHP n'est pas installé. Installe XAMPP (apachefriends.org), puis redis « lance le site »."
    arreter()
    port = _port_libre()
    proc = _demarrer(Path(dossier), php, port)
    if proc.poll() is not None:
        return None, "Le serveur n'a pas pu démarrer."
    _serveur.update(proc=proc, port=port, dossier=str(dossier))
    return "http://localhost:%d" % port, "Site lancé sur http://localhost:%d (visible seulement sur ce PC)." % port


def arreter():
    proc = _serveur.get("proc")
    if proc and proc.poll() is None:
        proc.terminate()
        _serveur.update(proc=None, port=None, dossier=None)
        return True
    return False


# ---------------------------------------------------------------------------
# Plan et modifications
# ---------------------------------------------------------------------------

def plan_texte(spec):
    pub = [e["libelle"] for e in _publiques(spec)]
    adm = [e["libelle"] for e in spec["entites"]]
    return ("Plan du site « %s » (%s) :\n"
            "• Pages publiques : accueil, %s, à propos, contact\n"
            "• Espace membre : inscription, connexion, mot de passe (le premier inscrit est administrateur)\n"
            "• Administration : %s, messages, utilisateurs (ajout, modification, suppression)\n"
            "• Base de données : MySQL pour l'hébergement + SQLite pour tester ici, avec des exemples\n"
            "• Sécurité : requêtes préparées, CSRF, mots de passe hachés, anti-force-brute\n"
            "• Je vérifie tout (syntaxe PHP, JavaScript, SQL, test réel des pages) puis je prépare le zip.") % (
        spec["nom"], spec["domaine"], ", ".join(pub) or "—", ", ".join(adm))


def _champs_depuis_texte(texte):
    champs = []
    for morceau in re.split(r"\s*(?:,|;|\bet\b)\s*", texte.strip(" .")):
        morceau = morceau.strip()
        if not morceau or len(morceau) > 40:
            continue
        ident = _identifiant(morceau)
        if ident in ("id", "cree_le") or any(c["nom"] == ident for c in champs):
            continue
        champs.append({"nom": ident, "type": _type_pour(morceau), "label": morceau[:1].upper() + morceau[1:], "requis": not champs})
    return champs[:12]


def ajouter_entite(spec, nom, champs_texte=""):
    ident = _identifiant(nom)
    if not ident or any(e["table"] == ident for e in spec["entites"]) or ident in ("users", "messages", "tentatives"):
        raise ValueError("Une table « %s » existe déjà (ou ce nom est réservé)." % nom)
    champs = _champs_depuis_texte(champs_texte) if champs_texte else []
    if not champs:
        champs = [_c("titre", "texte", "Titre", True), _c("description", "long", "Description"), _c("image", "image", "Adresse de l'image")]
    titre = next((c["nom"] for c in champs if c["type"] == "texte"), champs[0]["nom"])
    entite = {"table": ident, "libelle": nom.strip().capitalize(), "singulier": nom.strip(), "icone": "📦", "titre": titre,
              "image": next((c["nom"] for c in champs if c["type"] == "image"), None), "prix": next((c["nom"] for c in champs if c["type"] == "nombre" and re.search(r"prix|tarif|montant", c["nom"])), None),
              "resume": next((c["nom"] for c in champs if c["type"] == "long"), None), "champs": champs, "exemples": []}
    spec["entites"].append(entite)
    return entite


def ajouter_page(spec, titre, paragraphes=None):
    fichier = _slug(titre) + ".php"
    if any(p["fichier"] == fichier for p in spec.get("pages", [])) or fichier in ("index.php", "contact.php", "login.php"):
        raise ValueError("La page « %s » existe déjà." % titre)
    spec.setdefault("pages", []).append({"titre": titre.strip().capitalize(), "fichier": fichier, "paragraphes": paragraphes or ["Écris ici le contenu de la page « %s »." % titre.strip()]})
    return fichier


def changer_couleur(spec, couleur):
    paire = COULEURS.get(_n(couleur))
    if not paire:
        raise ValueError("Je connais ces couleurs : " + ", ".join(sorted(COULEURS)) + ".")
    spec["primaire"], spec["secondaire"] = paire


def appliquer_au_sqlite(dossier, entite):
    """Ajoute la nouvelle table à la base de démonstration existante, sans toucher aux données déjà saisies."""
    base_fichier = Path(dossier) / "data" / "app.sqlite"
    if not base_fichier.is_file():
        return False
    base = sqlite3.connect(str(base_fichier))
    try:
        existe = base.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (entite["table"],)).fetchone()
        if not existe:
            base.executescript(sql_entite(entite, "sqlite"))
            base.commit()
        return True
    finally:
        base.close()


# ---------------------------------------------------------------------------
# Intentions
# ---------------------------------------------------------------------------

GENRES = {"projet_web_creer", "projet_web_modifier", "site_lancer", "site_arreter", "site_verifier", "site_zip"}
_SIGNES_COMPLET = (r"base de donnees?|bdd|php|mysql|sqlite|complet|entier|heberg\w*|administration|admin|connexion|inscription|login|authentification|"
                   r"e commerce|ecommerce|boutique en ligne|full ?stack|dynamique|back ?end|application web|plateforme|site web complet|avec un espace membre|espace membre|panier|crud")


def analyser(original, n, racine=None):
    """Intentions du constructeur (texte normalisé n) ou None. `racine` : espace de travail (pour savoir si un site existe)."""
    statique = re.search(r"\b(?:html|css|js|javascript)\b", n) and not re.search(r"\b(?:php|sql|mysql|sqlite|base de donnees?|bdd|admin|administration|inscription|connexion|login|authentification|heberg\w*|crud|e commerce|ecommerce)\b", n)
    if not statique and re.match(r"^(?:cree|creer|fais|faire|construis|construire|genere|generer|developpe|developper|realise|realiser|monte|monter|code|coder|programme|programmer|build)\w*\s+(?:moi\s+)?(?:un|une|le|la|mon|ma|des)?\s*(?:nouveau |nouvelle )?(?:site|application|appli|plateforme|projet web|web app|webapp|systeme)\b", n) \
            and re.search(r"\b(?:" + _SIGNES_COMPLET + r")\b", n) and not re.search(r"\b(?:android|ios|mobile native|bureau|desktop)\b", n):
        return {"type": "projet_web_creer", "demande": original.strip()}

    existe = bool(racine) and trouver_projet(racine) is not None
    if not existe:
        return None
    if re.match(r"^(?:lance|demarre|teste|execute|mets en route|fais tourner)\s+(?:moi\s+)?(?:le |mon |ce |notre )?(?:site|projet web|site web|serveur)(?: .*)?\s*[!.]*$", n):
        return {"type": "site_lancer"}
    if re.match(r"^(?:arrete|stoppe|coupe|ferme|eteins)\s+(?:le |mon )?(?:serveur|site|site web)(?: local)?\s*[!.]*$", n):
        return {"type": "site_arreter"}
    if re.match(r"^(?:verifie|controle|teste|valide|audite)\s+(?:moi\s+)?(?:le |mon |ce )?(?:site|site web|projet web)\s*[!.]*$", n):
        return {"type": "site_verifier"}
    if re.match(r"^(?:zippe|zip|compresse|archive|prepare|empaquette|exporte)\s+(?:moi\s+)?(?:le |mon |ce )?(?:site|site web|projet web)(?: pour (?:l )?(?:hebergement|heberger|publier))?\s*[!.]*$", n):
        return {"type": "site_zip"}
    m = re.match(r"^(?:ajoute|rajoute|cree|creer|ajouter)\s+(?:au site\s+)?(?:une |la |un |des )?(?:table|gestion|catalogue|liste|base)\s+(?:de |des |d |du )?(.+?)(?:\s+(?:avec|contenant)\s+(?:les |des )?(?:champs?\s+|colonnes?\s+)?:?\s*(.+))?\s*[!.]*$", n)
    if m and not re.search(r"\b(?:note|tache|rappel|budget|agenda|depense)\b", m.group(1)):
        champs = (m.group(2) or "").strip()
        brut = re.search(r"\b(?:avec|contenant)\s+(?:les |des )?(?:champs?|colonnes?)?\s*:?\s*(.+?)\s*[!.]*$", original, re.I)
        if champs and brut:
            champs = brut.group(1)      # texte d'origine : garde les virgules
        return {"type": "projet_web_modifier", "action": "entite", "nom": m.group(1).strip(), "champs": champs, "original": original}
    m = re.match(r"^(?:ajoute|rajoute|ajouter)\s+(?:au site\s+)?(?:une |la )?page\s+(?:de |d |du |des )?(.+?)\s*[!.]*$", n)
    if m:
        return {"type": "projet_web_modifier", "action": "page", "nom": m.group(1).strip()}
    m = re.match(r"^(?:change|changer|mets|met|passe|passer|modifie)\s+(?:la |les )?(?:couleurs?|theme)(?: du site)?\s+(?:en|au|a)\s+(\w+)\s*[!.]*$", n)
    if m:
        return {"type": "projet_web_modifier", "action": "couleur", "nom": m.group(1)}
    return None
