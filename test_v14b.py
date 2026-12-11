"""Tests v14 : branchement du constructeur dans Crix (intentions, commandes, plan, modifications, lancement)."""
import os, tempfile, zipfile
from pathlib import Path
RACINE = Path(tempfile.mkdtemp())
os.environ["HOME"] = os.environ["USERPROFILE"] = str(RACINE)
import actions, alias, cerveau, commandes, extras, intentions, memoire, outils, pc, reglages, routines, web, fabrique
outils.DOSSIER_TRAVAIL = RACINE / "Crix" / "espace_de_travail"
memoire.FICHIER_PROFIL = str(RACINE / "profil.json"); memoire.FICHIER_HISTORIQUE = str(RACINE / "historique.txt")
reglages.FICHIER = RACINE / "Crix" / "reglages.json"; pc.JOURNAL_PC = RACINE / "Crix" / "journal_pc.json"
actions.internet_disponible = lambda: True
erreurs = 0
def verifier(nom, c):
    global erreurs
    print(("[OK]    " if c else "[ÉCHEC] ") + nom); erreurs += (not c)
class Ctx(commandes.Contexte):
    def __init__(self, accord=True):
        super().__init__(confirmer=lambda q: self.q.append(q) or accord); self.q = []
        self.ouvrir_fichier = lambda *a, **k: None
def dire(t, accord=True):
    ctx = Ctx(accord); r, f = commandes.traiter(t, ctx); return r, f, ctx
cerveau._requete = lambda *a, **k: "ok"

demande = "crée un site complet pour un restaurant nommé Chez Mama avec base de données, inscription et connexion"
i = intentions.analyser(demande); verifier("création reconnue (une seule demande, pas découpée)", i and i["type"] == "projet_web_creer")
r, f, c = dire(demande, accord=False); verifier("refus = rien créé", not f and not (outils.DOSSIER_TRAVAIL).exists() or not list(outils.DOSSIER_TRAVAIL.glob("site-*")))
verifier("le plan est montré avant d'agir", c.q and "Plan du site" in c.q[0] and "Chez Mama" in c.q[0])
r, f, c = dire(demande)
d = outils.DOSSIER_TRAVAIL / "site-chez-mama"
verifier("site construit", f and d.is_dir() and (d / "admin/plats.php").is_file())
verifier("rapport avec vérifications", "✔" in r and "✘" not in r and "hebergement.zip" in r)
z = outils.DOSSIER_TRAVAIL / "site-chez-mama-hebergement.zip"
noms = zipfile.ZipFile(z).namelist() if z.is_file() else []
verifier("zip : .htaccess inclus, pas de base ni d'identifiants", any(n.endswith(".htaccess") for n in noms) and not any(n.endswith(".sqlite") or "config.local.php" == n.split("/")[-1] for n in noms))
i = intentions.analyser("ajoute une table fournisseurs avec nom, email, ville"); verifier("modif table", i and i["action"] == "entite" and i["nom"] == "fournisseurs" and "email" in i["champs"])
r, f, c = dire("ajoute une table fournisseurs avec nom, email, ville"); verifier("table ajoutée + vérifiée", f and (d / "admin/fournisseurs.php").is_file() and "✘" not in r)
r, f, c = dire("ajoute une page tarifs"); verifier("page ajoutée", f and (d / "tarifs.php").is_file())
r, f, c = dire("change la couleur en violet"); verifier("couleur changée", f and "#7c3aed" in (d / "assets/css/style.css").read_text(encoding="utf-8"))
r, f, c = dire("ajoute une table clients", accord=False); verifier("modif refusée = rien", not f and not (d / "admin/clients.php").exists())
r, f, c = dire("vérifie le site"); verifier("vérification", f and "✔" in r)
r, f, c = dire("zippe le site"); verifier("zip à la demande", f and "Archive créée" in r)
if fabrique.trouver_php():
    r, f, c = dire("lance le site"); verifier("lancement local", f and "http://localhost:" in r)
    r, f, c = dire("arrête le site"); verifier("arrêt", f)
i = intentions.analyser("ajoute une note : acheter du pain"); verifier("« ajoute une note » non détournée", not i or i["type"] != "projet_web_modifier")
i = intentions.analyser("crée un petit site pour mon chat"); verifier("site simple -> ancien générateur", i and i["type"] != "projet_web_creer")

# --- Types de fichiers
for phrase, genre in [("crée un fichier php pour un formulaire de contact", "php"), ("crée un script bash pour sauvegarder", "sh"), ("crée un composant vue pour une carte", "vue"),
                      ("crée un fichier typescript pour trier une liste", "ts"), ("crée un fichier svg avec un cercle", "svg"), ("écris un programme java qui affiche bonjour", "java"),
                      ("crée un fichier config.toml", "toml"), ("crée un document latex pour mon rapport", "tex"), ("crée la page html d'accueil", "html")]:
    i = intentions.analyser(phrase); verifier("fichier : " + phrase, i and i["type"] == "creer_fichier" and i["genre"] == genre)
import cerveau as _c
verifier("consignes pour chaque type", all(g in _c.CONSIGNES_CONTENU for g in ("php", "ts", "vue", "java", "svg", "toml", "tex", "ics", "vcf", "sh", "rs", "go")))
cerveau.generer_contenu = lambda demande, genre="txt", quand_morceau=None, contexte=None: "<?php echo 'ok';"
r, f, c = dire("crée un fichier php pour un formulaire de contact"); verifier("fichier .php créé", f and list(outils.DOSSIER_TRAVAIL.glob("*.php")))

# --- Demandes de code : réponse dans la conversation, aucun fichier
cerveau._requete = lambda *a, **k: "```php\n<?php echo 1;\n```\nCe code affiche 1."
avant = set(outils.DOSSIER_TRAVAIL.rglob("*"))
r, f, c = dire("donne-moi le code php pour une connexion PDO"); verifier("code donné dans la conversation", "```php" in r and set(outils.DOSSIER_TRAVAIL.rglob("*")) == avant)
i = intentions.analyser("comment faire une boucle en python ?"); verifier("« comment faire … en python »", i and i["type"] == "code_demander")
i = intentions.analyser("donne moi le code dans un fichier php"); verifier("« dans un fichier » = création", not i or i["type"] != "code_demander")
cerveau._requete = lambda *a, **k: "ok"

# --- Réseau
import actions
actions.wifi_etat = lambda: {"connecte": True, "reseau": "BoxTest", "signal": "80%"}
actions.socket.create_connection = lambda *a, **k: (_ for _ in ()).throw(OSError("pas d'internet"))
r, f, c = dire("diagnostic de ma connexion"); verifier("Wi-Fi sans internet dit honnêtement", "SANS accès à internet" in r and "BoxTest" in r)
actions.wifi_etat = lambda: {"connecte": False, "reseau": None, "signal": None}
r, f, c = dire("pourquoi mon internet ne marche pas"); verifier("Wi-Fi coupé détecté", "Wi-Fi est coupé" in r)
i = intentions.analyser("quel est l'état du wifi"); verifier("état du wifi simple conservé ou diagnostiqué", i is not None)

# --- Divers
r, f, c = dire("..."); verifier("« ... » n'est pas envoyé au modèle", r and "écoute" in r and not f)
i = intentions.analyser("est-ce que tu es en mesure de créer un site web ?"); verifier("« en mesure » = question de capacité", i and i["type"] == "capacite")

# --- Parole : repli PowerShell si pyttsx3 échoue
import parole
appels = []
parole._par_pyttsx3 = lambda t: (_ for _ in ()).throw(RuntimeError("SAPI muet"))
parole._par_powershell = lambda t: appels.append(t)
parole._etat["pyttsx3_ko"] = False
parole.parler("Bonjour, ça va ? (test)"); parole.parler("Deuxième phrase")
verifier("repli PowerShell + texte nettoyé", appels == ["Bonjour ça va test", "Deuxième phrase"] and parole._etat["pyttsx3_ko"])
verifier("texte vide ignoré", parole.parler("...") is None and len(appels) == 2)

# --- Modèle « code » (qwen2.5-coder) : utilisé pour le code, jamais pour la conversation ; repli sans erreur
import importlib, cerveau as C
importlib.reload(C)      # retire les faux utilisés plus haut
vus = []
C._requete = lambda messages, qm, modele=None, temperature=None, num_ctx=None: vus.append(modele) or "```php\n<?php\n```\nok"
C.etat_ollama = lambda: {"en_ligne": True, "modeles": ["gemma3:4b", "qwen2.5-coder:3b"], "vision_installe": True}
C._cache_code.update(quand=0.0, nom=None)
verifier("qwen2.5-coder:3b détecté", C.choisir_modele_code() == "qwen2.5-coder:3b")
C.repondre_code("code php"); C.generer_contenu("une page", "php"); C.generer_contenu("une note", "txt"); C.demander_ia if False else None
verifier("code -> modèle code ; texte -> modèle de conversation", vus[:3] == ["qwen2.5-coder:3b", "qwen2.5-coder:3b", None])
C.etat_ollama = lambda: {"en_ligne": True, "modeles": ["gemma3:4b"], "vision_installe": True}
C._cache_code.update(quand=0.0, nom=None); vus.clear()
verifier("non installé -> repli sur le modèle de conversation", C.choisir_modele_code() is None)
C.repondre_code("code php"); verifier("repli : aucune erreur, modèle par défaut", vus == [None])
import reglages as R
R.ecrire("modele_code", "aucun"); verifier("réglage « aucun » respecté", C.choisir_modele_code() is None)
R.ecrire("modele_code", "auto")

# --- Diagnostic vocal honnête (plus jamais inventé par le modèle)
cerveau._requete = lambda *a, **k: "RÉPONSE DU MODÈLE (ne doit jamais apparaître ici)"
i = intentions.analyser("pour quoi ne repond tu pas en avec ta voix en mode vocal ?")
verifier("question vocale honnête détectée par le code", i and i["type"] == "voix_diagnostic")
r, f, c = dire("pourquoi tu ne réponds pas avec ta voix en mode vocal ?")
verifier("réponse honnête (pas le modèle)", "RÉPONSE DU MODÈLE" not in r and "mode vocal" in r and not f)
r, f, c = dire("est-ce que le mode vocal est actif ?")
verifier("question d'état aussi détectée", "RÉPONSE DU MODÈLE" not in r)
cerveau._requete = lambda *a, **k: "ok"

# --- Bug corrigé : une question sur les capacités ne doit plus créer de faux sites
avant = set(outils.DOSSIER_TRAVAIL.rglob("*"))
r, f, c = dire("quel est sont tes capacite en ce qui concerne la creation de site web ? comment tu fais et donne 20 exemple de site que tu peux realise !")
verifier("question capacités : aucun site créé", set(outils.DOSSIER_TRAVAIL.rglob("*")) == avant and not f)
verifier("réponse parle bien de création de site", "site" in r.lower())

print("\nÉCHECS :", erreurs); raise SystemExit(1 if erreurs else 0)
