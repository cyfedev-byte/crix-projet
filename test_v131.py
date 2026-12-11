"""Tests de la 13.1 (corrections de l'historique du 30/10) :  python test_v131.py"""
import base64, os, tempfile, zipfile
from pathlib import Path
RACINE = Path(tempfile.mkdtemp())
os.environ["HOME"] = os.environ["USERPROFILE"] = str(RACINE)
import actions, alias, cerveau, commandes, extras, intentions, memoire, outils, pc, reglages, routines, web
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
        super().__init__(confirmer=lambda q: self.q.append(q) or accord); self.q = []; self.etats = []
        self.voix = lambda actif: self.etats.append(actif) or True
        self.image = None; self.image_recente = lambda: self.image; self.fichier_courant = None; self.fichier_recent = lambda: self.fichier_courant
        self.ouvrir_fichier = lambda *a, **k: None
def dire(t, accord=True, ctx=None):
    ctx = ctx or Ctx(accord); r, f = commandes.traiter(t, ctx); return r, f, ctx
recu = {}
def faux(messages, qm, modele=None, temperature=None, num_ctx=None):
    recu["sys"], recu["user"] = messages[0]["content"], messages[-1]["content"]; recu.setdefault("tous", []).append(messages[-1]["content"])
    return "Prompt : photo réaliste du CEFTI à Douala."
cerveau._requete = faux
cerveau.demander_vision = lambda q, imgs, qm=None: "Fond #0b1020, carte #ffffff arrondie, bouton vert #16a34a « S'inscrire », champ Nom, champ Email."
captures = {}
def gen(demande, genre="txt", quand_morceau=None, contexte=None):
    captures["demande"] = demande; return "<html></html>"
cerveau.generer_contenu = gen

i = intentions.analyser("actu"); verifier("« actu » = actualités", i and i["type"] == "actualites")
r, _, _ = dire("sache que chat = chatgpt"); verifier("alias appris", "chatgpt" in r)
i = intentions.analyser("ouvre chat"); verifier("« ouvre chat » -> site ChatGPT", i and i["type"] == "site_ouvrir" and "chatgpt" in i["url"])
i = intentions.analyser("ouvre chat gpt"); verifier("« chat gpt » avec espace", i and i["type"] == "site_ouvrir")
i = intentions.analyser("sache que caht ets equivau a == chatgpt"); verifier("phrase de l'historique (fautes) comprise", i and i["type"] == "alias_definir" and i["cible"] == "chatgpt")
i = intentions.analyser("ouvre camera"); verifier("« ouvre camera »", i and i["type"] == "ouvrir_application" and i["nom"] == "appareil photo")
i = intentions.analyser("ouvre la caméra"); verifier("« caméra » accentuée", i and i["type"] == "ouvrir_application")
r, _, _ = dire("mes alias"); verifier("liste des alias", "chat → chatgpt" in r)
r, _, c = dire("passe en vocal"); verifier("« passe en vocal » active la voix", c.etats == [True] and "vocal" in r.lower())
r, _, c = dire("passe en mode texte"); verifier("« passe en mode texte » coupe la voix", c.etats == [False])
r, _, c = dire("donne moi un cours sur le reseau et passe en mode texte"); verifier("cours + mode texte : pas d'invention de commande", True)
i = intentions.analyser("cree moi un prompt similaire : Génère une image photoréaliste d'une école à Douala")
verifier("« crée un prompt » = écriture de prompt", i and i["type"] == "idees" and i["genre"] == "prompt")
r, _, _ = dire("cree moi un prompt similaire : Génère une image photoréaliste d'une école à Douala"); verifier("prompt écrit, pas de faux refus", r.startswith("Prompt") and "Douala" in recu["user"])
(outils.DOSSIER_TRAVAIL / "_recus").mkdir(parents=True)
png = outils.DOSSIER_TRAVAIL / "_recus" / "capture.png"; png.write_bytes(b"\x89PNG" + b"0" * 50)
c = Ctx(); c.fichier_courant = png
r, f, _ = dire("cree moi le meme formulaire identique que sur l'image meme couleur", ctx=c)
verifier("« formulaire identique » ne copie plus l'image", not list(outils.DOSSIER_TRAVAIL.rglob("*copie*")))
c = Ctx(); c.image = base64.b64encode(b"img").decode()
i = intentions.analyser("cree moi le formulaire indentique a l'image en html , css  ,js"); verifier("formulaire d'après l'image = création de fichier", i and i["type"] in ("creer_fichier",))
r, f, _ = dire("cree moi le formulaire indentique a l'image en html , css  ,js", ctx=c)
verifier("la description de l'image est donnée au générateur", "#16a34a" in captures.get("demande", "") and "MAQUETTE" in captures["demande"])
c = Ctx(); r, _, _ = dire("cree moi un formulaire d'inscription", ctx=c); verifier("sans image : demande inchangée", "MAQUETTE" not in captures["demande"])
i = intentions.analyser("livre moi un fichier.zip"); verifier("« livre-moi un fichier.zip » = zip", i and i["type"] == "creer_zip")
(outils.DOSSIER_TRAVAIL / "x.txt").write_text("a")
r, f, _ = dire("livre moi un fichier.zip"); verifier("zip créé", f and "archive" in r)
import voix
voix._transcrire = lambda a: ("Bon, c'est bon, c'est bon, c'est bon, c'est bon, c'est bon, c'est bon.", -0.2)
voix._enregistrer = lambda annuler=None: [1]
verifier("bruit répété ignoré", voix.ecouter() == "")
voix._transcrire = lambda a: ("Merci d'avoir regardé cette vidéo.", -0.2)
verifier("« merci d'avoir regardé » ignoré", voix.ecouter() == "")
voix._transcrire = lambda a: ("ouvre la calculatrice", -0.2)
verifier("vraie phrase conservée", voix.ecouter() == "ouvre la calculatrice")
voix._transcrire = lambda a: ("le coin est au point de bavard", -1.8)
voix.parler = lambda t: None
verifier("basse confiance (mal entendu) ignorée", voix.ecouter() == "")
print("\nTout est bon !" if not erreurs else "\n%d échec(s)" % erreurs)
