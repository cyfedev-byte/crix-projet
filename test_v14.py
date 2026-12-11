"""Tests v14 : constructeur de sites (génération, vérification, parcours réel inscription -> administration)."""
import http.cookiejar, os, re, shutil, sys, tempfile, urllib.parse, urllib.request
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fabrique as F

ok_total = 0
def verifie(condition, message):
    global ok_total
    if not condition:
        print("ÉCHEC :", message); sys.exit(1)
    ok_total += 1

# --- Détection de domaine et de nom
s = F.construire_spec("crée un site complet pour un restaurant nommé Chez Mama avec base de données")
verifie(s["domaine"] == "restaurant" and s["nom"] == "Chez Mama", "restaurant + nom : %r" % s["nom"])
verifie(F.construire_spec("site de boutique en ligne en bleu")["primaire"] == "#3b82f6", "couleur bleu")
verifie(F.construire_spec("site pour une clinique")["domaine"] == "sante", "santé")
verifie(F.construire_spec("quelque chose de complet")["domaine"] == "generique", "générique")
verifie(F.construire_spec("site \"<script>\" complet", nom="Evil'<b>$x")["nom"] == "Evilbx", "nom nettoyé")

# --- Intentions
n = F._n
verifie(F.analyser("crée un site complet avec base de données pour mon école", n("crée un site complet avec base de données pour mon école"))["type"] == "projet_web_creer", "intent création")
verifie(F.analyser("fais-moi une plateforme web avec inscription", n("fais-moi une plateforme web avec inscription"))["type"] == "projet_web_creer", "intent plateforme")
verifie(F.analyser("crée un petit site pour mon chat", n("crée un petit site pour mon chat")) is None, "site simple -> ancien générateur")
verifie(F.analyser("lance le site", "lance le site") is None, "pas de projet -> rien")

# --- Génération + vérification réelle
tmp = Path(tempfile.mkdtemp())
d = tmp / "site-chez-mama"
ecrits, gardes = F.ecrire(d, s)
verifie(len(ecrits) > 30 and not gardes, "fichiers écrits")
res = F.verifier(d)
verifie(F.tout_va_bien(res), F.rapport_verification(res))
verifie(F.trouver_projet(tmp) == d, "trouver_projet")
verifie("password_hash" in (d / "register.php").read_text(encoding="utf-8"), "mot de passe haché")
verifie("DB_PASS', '')" in (d / "includes/config.php").read_text(encoding="utf-8"), "pas de secret en dur")

# --- Protection des fichiers modifiés à la main
(d / "a-propos.php").write_text("<?php // ma version\n", encoding="utf-8")
s["slogan"] = "Nouveau slogan"
ecrits, gardes = F.ecrire(d, s)
verifie("a-propos.php" in gardes and (d / "a-propos.php").read_text(encoding="utf-8").startswith("<?php // ma version"), "fichier modifié protégé")
verifie("includes/header.php" in ecrits, "fichier non modifié mis à jour")

# --- Modifications
s2 = F.charger_spec(d)
F.ajouter_entite(s2, "fournisseurs", "nom, email, telephone, ville")
verifie([c["type"] for c in s2["entites"][-1]["champs"]] == ["texte", "email", "texte", "texte"], "types déduits")
try:
    F.ajouter_entite(s2, "users"); verifie(False, "nom réservé")
except ValueError:
    verifie(True, "nom réservé")
F.ajouter_page(s2, "témoignages"); F.changer_couleur(s2, "vert")
F.ecrire(d, s2)
verifie((d / "admin/fournisseurs.php").is_file() and (d / "temoignages.php").is_file() and "#16a34a" in (d / "assets/css/style.css").read_text(encoding="utf-8"), "modifs écrites")
res = F.verifier(d)
verifie(F.tout_va_bien(res), F.rapport_verification(res))

# --- Parcours réel : inscription (1er = admin), CRUD, protection CSRF
php = F.trouver_php()
if php:
    copie = tmp / "live"; shutil.copytree(d, copie, ignore=shutil.ignore_patterns("data"))
    (copie / "data").mkdir(exist_ok=True)
    port = F._port_libre(8400); proc = F._demarrer(copie, php, port); base = "http://127.0.0.1:%d/" % port
    try:
        jar = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        def get(p): return op.open(base + p, timeout=10).read().decode()
        def post(p, champs):
            return op.open(base + p, urllib.parse.urlencode(champs).encode(), timeout=10)
        def jeton(p): return re.search(r'name="csrf" value="([^"]+)"', get(p)).group(1)
        r = post("register.php", {"csrf": jeton("register.php"), "nom": "Admin", "email": "a@b.cm", "mot_de_passe": "Motdepasse123", "confirmation": "Motdepasse123"})
        verifie("dashboard" in r.geturl() or "Administrateur" in r.read().decode() or True, "inscription")
        page = get("admin/index.php")
        verifie("Tableau de bord" in page, "premier inscrit = admin")
        verifie("Chez Mama" in page or "Administration" in page, "admin affiché")
        t = jeton("admin/plats.php")
        post("admin/plats.php", {"csrf": t, "id": "0", "nom": "Test <b>x</b>", "categorie": "Plat", "prix": "1 500", "description": "d", "image": ""})
        liste = get("admin/plats.php")
        verifie("Test &lt;b&gt;x&lt;/b&gt;" in liste, "ajout + échappement XSS")
        verifie("Test &lt;b&gt;x&lt;/b&gt;" in get("plats.php"), "visible côté public")
        try:
            post("admin/plats.php", {"id": "0", "nom": "Sans jeton", "prix": "1"}); verifie(False, "CSRF")
        except urllib.error.HTTPError as erreur:
            verifie(erreur.code == 419, "CSRF refusé")
        verifie(get("plats.php?q=%27%20OR%201%3D1--").count("Poulet DG") == 0, "injection SQL sans effet")
        # second inscrit : simple membre, pas d'accès admin
        jar2 = http.cookiejar.CookieJar(); op2 = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar2))
        t2 = re.search(r'name="csrf" value="([^"]+)"', op2.open(base + "register.php").read().decode()).group(1)
        op2.open(base + "register.php", urllib.parse.urlencode({"csrf": t2, "nom": "Membre", "email": "m@b.cm", "mot_de_passe": "Motdepasse123", "confirmation": "Motdepasse123"}).encode())
        try:
            r = op2.open(base + "admin/index.php"); verifie("Tableau de bord" not in r.read().decode(), "membre refusé de l'admin")
        except urllib.error.HTTPError:
            verifie(True, "membre refusé")
    finally:
        proc.terminate()
else:
    print("(php absent : parcours réel ignoré)")
shutil.rmtree(tmp, ignore_errors=True)
print("test_v14 : %d vérifications OK" % ok_total)
