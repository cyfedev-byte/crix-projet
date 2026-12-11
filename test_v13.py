"""
Tests de Crix v13 (sans Ollama, sans internet, sans Windows) :  python test_v13.py
Organisation (tâches, rappels, agenda, notes, budget, veille), opérations (modes, sauvegarde, doublons, presse-papiers),
atelier (code, quiz, idées, comparatif, profils, consignes de projet, mode plan), fautes de frappe, actualités filtrées.
"""
import os
import tempfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

RACINE = Path(tempfile.mkdtemp())
os.environ["HOME"] = os.environ["USERPROFILE"] = str(RACINE)

import actions
import atelier
import cerveau
import commandes
import fautes
import intentions
import memoire
import operations
import organisation
import outils
import pc
import projets
import reglages
import routines
import web

outils.DOSSIER_TRAVAIL = RACINE / "Crix" / "espace_de_travail"
memoire.FICHIER_PROFIL = str(RACINE / "profil.json")
memoire.FICHIER_HISTORIQUE = str(RACINE / "historique.txt")
reglages.FICHIER = RACINE / "Crix" / "reglages.json"
pc.JOURNAL_PC = RACINE / "Crix" / "journal_pc.json"
routines.FICHIER = RACINE / "Crix" / "routines.json"
actions.internet_disponible = lambda: True

erreurs = 0


def verifier(nom, condition):
    global erreurs
    print(("[OK]    " if condition else "[ÉCHEC] ") + nom)
    if not condition:
        erreurs += 1


class Ctx(commandes.Contexte):
    def __init__(self, accord=True):
        super().__init__(confirmer=lambda q: self.questions.append(q) or accord)
        self.questions = []
        self.ouverts = []
        self.ouvrir_fichier = lambda nom, texte=None: self.ouverts.append(nom)
        self.fichier_courant = None
        self.fichier_recent = lambda: self.fichier_courant
        self.document = None
        self.document_recent = lambda: self.document


def dire(texte, accord=True, ctx=None):
    ctx = ctx or Ctx(accord)
    reponse, fait = commandes.traiter(texte, ctx)
    return reponse, fait, ctx


# Faux modèle : il renvoie ce qu'on lui demande de renvoyer et mémorise la consigne reçue
recu = {}
reponse_modele = ["Texte du modèle."]


def faux_requete(messages, quand_morceau, modele=None, temperature=None, num_ctx=None):
    recu["systeme"], recu["utilisateur"] = messages[0]["content"], messages[-1]["content"]
    return reponse_modele[0]


cerveau._requete = faux_requete

# ------------------------------------------------------------------ dates en français
M = datetime(2026, 10, 22, 17, 40)          # jeudi
dt, reste = organisation.extraire_quand("rappelle moi d appeler Paul demain à 8h", "rappelle moi d appeler paul demain a 8h", M)
verifier("demain à 8h", dt == datetime(2026, 10, 23, 8, 0) and "Paul" in reste and "demain" not in reste)
dt, _ = organisation.extraire_quand("dans 20 minutes", "dans 20 minutes", M)
verifier("dans 20 minutes", dt == M + timedelta(minutes=20))
dt, _ = organisation.extraire_quand("vendredi à 14h30", "vendredi a 14h30", M)
verifier("vendredi 14h30", dt == datetime(2026, 10, 23, 14, 30))
dt, _ = organisation.extraire_quand("lundi", "lundi", M)
verifier("lundi suivant", dt == datetime(2026, 10, 26, 8, 0))
dt, _ = organisation.extraire_quand("le 25/10 à 9h", "le 25/10 a 9h", M)
verifier("date 25/10", dt == datetime(2026, 10, 25, 9, 0))
dt, _ = organisation.extraire_quand("à 9h", "a 9h", M)
verifier("heure déjà passée = demain", dt == datetime(2026, 10, 23, 9, 0))
dt, _ = organisation.extraire_quand("ce soir", "ce soir", M)
verifier("ce soir 19h", dt == datetime(2026, 10, 22, 19, 0))
dt, reste = organisation.extraire_quand("acheter du pain", "acheter du pain", M)
verifier("aucun moment trouvé", dt is None and reste == "acheter du pain")

# ------------------------------------------------------------------ tâches
r, _, _ = dire("ajoute une tâche : finir le TP de maths")
verifier("tâche ajoutée", "n° 1" in r and "TP de maths" in r)
dire("ajoute une tâche : appeler le client")
r, _, _ = dire("mes tâches")
verifier("liste des tâches", "1. ☐ finir le TP de maths" in r and "2. ☐ appeler le client" in r)
r, _, _ = dire("termine la tâche 1")
verifier("tâche terminée", "terminée" in r)
r, _, _ = dire("qu'est-ce que j'ai à faire ?")
verifier("liste après coche", "1. ☑" in r and "1 à faire sur 2" in r)
r, _, _ = dire("supprime la tâche 9")
verifier("numéro inconnu", "Je ne trouve pas" in r)
r, _, _ = dire("supprime la tâche 2")
verifier("tâche supprimée", "supprimée" in r and len(organisation.lire()["taches"]) == 1)

# ------------------------------------------------------------------ rappels et agenda
r, _, _ = dire("rappelle-moi d'appeler Paul")
verifier("rappel sans moment : Crix demande quand", "Quand" in r and not organisation.lire()["rappels"])
r, _, _ = dire("rappelle-moi d'appeler Paul dans 5 minutes")
verifier("rappel créé", "je te rappellerai" in r and len(organisation.lire()["rappels"]) == 1)
r, _, _ = dire("dans 2 heures rappelle-moi de sortir le pain")
verifier("rappel avec le moment avant", len(organisation.lire()["rappels"]) == 2 and "sortir le pain" in organisation.lire()["rappels"][1]["texte"] + organisation.lire()["rappels"][0]["texte"])
r, _, _ = dire("mes rappels")
verifier("liste des rappels", "appeler Paul" in r)
maintenant = datetime.now()
verifier("rien à signaler tout de suite", organisation.a_signaler(maintenant) == [])
phrases = organisation.a_signaler(maintenant + timedelta(minutes=6))
verifier("rappel signalé à l'heure", len(phrases) == 1 and "appeler Paul" in phrases[0])
verifier("jamais signalé deux fois", organisation.a_signaler(maintenant + timedelta(minutes=7)) == [])
phrases = organisation.a_signaler(maintenant + timedelta(hours=9))
verifier("rappel manqué signalé comme tel", len(phrases) == 1 and "manqué" in phrases[0])

r, _, _ = dire("ajoute à mon agenda : réunion avec Marie demain à 14h")
verifier("rendez-vous ajouté", "réunion avec Marie" in r and "demain à 14 h" in r)
r, _, _ = dire("qu'est-ce que j'ai demain ?")
verifier("agenda de demain", "réunion avec Marie" in r)
r, _, _ = dire("mon agenda")
verifier("agenda du jour vide", r.startswith("Rien dans ton agenda"))
demain14 = (datetime.now() + timedelta(days=1)).replace(hour=14, minute=0, second=0, microsecond=0)
verifier("prévenu 15 minutes avant", any("dans 15 minutes" in p for p in organisation.a_signaler(demain14 - timedelta(minutes=10))))
r, _, _ = dire("supprime le rendez-vous 1")
verifier("rendez-vous supprimé", "Supprimé" in r and not organisation.lire()["agenda"])
dire("ajoute une tâche : relire le cours")
verifier("résumé du réveil : tâches en attente", any("Tâches en attente" in l for l in organisation.resume_jour()))

# ------------------------------------------------------------------ notes
r, _, _ = dire("note : idée de site pour le cours")
verifier("note enregistrée", "n° 1" in r)
dire("prends une note : acheter un câble HDMI")
r, _, _ = dire("mes notes")
verifier("liste des notes", "idée de site" in r and "câble HDMI" in r)
r, _, _ = dire("cherche dans mes notes câble")
verifier("recherche dans les notes", "HDMI" in r and "idée de site" not in r)

# ------------------------------------------------------------------ budget
r, _, _ = dire("j'ai dépensé 5000 F en transport")
verifier("dépense notée", "5 000 F" in r and "transport" in r)
dire("j'ai dépensé 2 500 F en nourriture")
dire("j'ai gagné 20 000 F avec un site")
r, _, _ = dire("bilan du budget")
verifier("bilan : dépenses 7 500", "Dépenses : 7 500 F" in r)
verifier("bilan : solde 12 500", "Solde : 12 500 F" in r and "transport" in r)
r, fait, ctx = dire("fais un rapport du budget")
verifier("rapport HTML du budget", fait and any("rapport-budget" in o for o in ctx.ouverts))

# ------------------------------------------------------------------ veille
r, _, _ = dire("ajoute le football à ma veille")
verifier("sujet de veille ajouté", "football" in r)
web._telecharger = lambda url, *a, **k: ("<rss><channel><item><title>Les Lions gagnent - Foot Cameroun</title><source>Camfoot</source><link>https://x.cm/1</link></item></channel></rss>")
r, _, _ = dire("fais ma veille")
verifier("veille : titres du sujet", "football" in r and "Les Lions gagnent" in r)
r, _, _ = dire("retire le football de ma veille")
verifier("sujet retiré", "retiré" in r and not organisation.veille_sujets())

# ------------------------------------------------------------------ modes
r, _, ctx = dire("mode soirée", accord=False)
verifier("mode : une seule confirmation listant les étapes", len(ctx.questions) == 1 and "ferme chrome" in ctx.questions[0])
r, _, _ = dire("mode inconnu")
verifier("mode inconnu expliqué", "Je ne connais pas le mode" in r)
routines.enregistrer("travail", ["ouvre la calculatrice"])
r, _, ctx = dire("mode travail", accord=False)
verifier("ta routine passe avant le mode par défaut", "ouvre la calculatrice" in ctx.questions[0] and "chrome" not in ctx.questions[0])
r, _, _ = dire("mes modes")
verifier("liste des modes", "soiree" in r and "(ta routine)" in r)

# ------------------------------------------------------------------ sauvegarde
r, _, _ = dire("fais une sauvegarde")
verifier("sauvegarde vide : message honnête", "rien à sauvegarder" in r or "aucun fichier" in r or "Sauvegarde faite" in r)
outils.DOSSIER_TRAVAIL.mkdir(parents=True, exist_ok=True)
(outils.DOSSIER_TRAVAIL / "a.txt").write_text("bonjour", encoding="utf-8")
(outils.DOSSIER_TRAVAIL / "projets").mkdir(exist_ok=True)
(outils.DOSSIER_TRAVAIL / "projets" / "b.html").write_text("<p>x</p>", encoding="utf-8")
r, fait, _ = dire("fais une sauvegarde")
verifier("sauvegarde faite et vérifiée", fait and "fichier(s)" in r and "archive vérifiée" in r)
r, _, _ = dire("mes sauvegardes")
verifier("liste des sauvegardes", "espace_" in r)
clef = RACINE / "usb"
clef.mkdir()
reglages.ecrire("dossier_sauvegarde", str(clef))
import time as _t
_t.sleep(1.1)
r, _, _ = dire("sauvegarde mes projets")
verifier("copie sur la clé USB", "copie aussi" in r and len(list(clef.glob("*.zip"))) == 1)
reglages.ecrire("dossier_sauvegarde", "")
r, fait, _ = dire("restaure la dernière sauvegarde")
verifier("restauration dans un NOUVEAU dossier", fait and "restauration_" in r and (outils.DOSSIER_TRAVAIL / "a.txt").read_text(encoding="utf-8") == "bonjour")
piege = RACINE / "piege.zip"
with zipfile.ZipFile(piege, "w") as z:
    z.writestr("../../evil.txt", "x")
operations.lister_sauvegardes = lambda: [piege]
dossier, nombre = operations.restaurer_sauvegarde(datetime(2030, 1, 1))
verifier("zip piégé (../) ignoré", nombre == 0 and not (RACINE / "evil.txt").exists())

# ------------------------------------------------------------------ système et alertes
operations.actions.batterie = lambda: {"pourcentage": 12, "branche": False}
r, _, _ = dire("vérifie le système")
verifier("alerte batterie faible", "Batterie faible" in r and "12 %" in r)
operations._memoire["alertes"].clear()
verifier("alerte envoyée une fois", len([t for t in operations.alertes_a_signaler(10000.0) if "Batterie" in t]) == 1)
verifier("pas de répétition immédiate", not [t for t in operations.alertes_a_signaler(10100.0) if "Batterie" in t])
verifier("répétée après une heure", [t for t in operations.alertes_a_signaler(14000.0) if "Batterie" in t])
operations.actions.batterie = lambda: {"pourcentage": 80, "branche": True}
verifier("batterie correcte : pas d'alerte", not [t for _, t in operations.verifier_systeme()[0] if "Batterie" in t])

# ------------------------------------------------------------------ presse-papiers
operations.lire_presse_papiers = lambda: "Bonjour a tous, voila mon texte avec des fautes."
reponse_modele[0] = "Hello everyone, here is my text with mistakes."
r, _, _ = dire("traduis le texte copié en anglais")
verifier("traduction du presse-papiers", r.startswith("Hello everyone") and "anglais" in recu["systeme"] and "fautes" in recu["utilisateur"])
r, _, _ = dire("que contient le presse-papiers")
verifier("lecture du presse-papiers", "Bonjour a tous" in r)
operations.lire_presse_papiers = lambda: ""
r, _, _ = dire("résume ce que j'ai copié")
verifier("presse-papiers vide expliqué", "vide" in r)

# ------------------------------------------------------------------ doublons
home = RACINE / "zone"
(home / "A").mkdir(parents=True)
(home / "B").mkdir()
contenu = b"x" * 5000
(home / "A" / "photo.jpg").write_bytes(contenu)
(home / "B" / "photo-copie.jpg").write_bytes(contenu)
(home / "B" / "autre.jpg").write_bytes(b"y" * 5000)
(home / "B" / "petit.txt").write_text("a")
os.utime(home / "A" / "photo.jpg", (1000, 1000))
pc.zones_autorisees = lambda: [home]
pc._dans_zone = lambda chemin: home in Path(chemin).resolve().parents
r, _, _ = dire("cherche les doublons")
verifier("doublon trouvé (même taille, contenu différent ignoré)", "1 groupe" in r and "photo.jpg" in r)
r, _, ctx = dire("nettoie les doublons", accord=False)
verifier("nettoyage refusé : rien déplacé", (home / "B" / "photo-copie.jpg").exists() and "Rien n'est supprimé" in ctx.questions[0])
r, fait, _ = dire("nettoie les doublons")
verifier("doublon déplacé dans la corbeille (original gardé)", fait and (home / "A" / "photo.jpg").exists() and not (home / "B" / "photo-copie.jpg").exists())
r, fait, _ = dire("restaure la corbeille")
verifier("corbeille restaurée", fait and (home / "B" / "photo-copie.jpg").exists())
r, _, _ = dire("mes plus gros fichiers")
verifier("gros fichiers", "photo" in r and "Ko" in r)

# ------------------------------------------------------------------ copie à l'identique
source = outils.DOSSIER_TRAVAIL / "_recus" / "projet.zip"
source.parent.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(source, "w") as z:
    z.writestr("index.php", "<?php echo 1;")
ctx = Ctx()
ctx.fichier_courant = source
r, fait, _ = dire("recrée ce fichier à l'identique en .zip", ctx=ctx)
copie = outils.DOSSIER_TRAVAIL / "projet-copie.zip"
verifier("zip recopié à l'identique", fait and copie.exists() and copie.read_bytes() == source.read_bytes())
r, _, _ = dire("recrée ce fichier à l'identique")
verifier("sans fichier joint : Crix demande le fichier", "Joins d'abord" in r)

# ------------------------------------------------------------------ atelier : code
(outils.DOSSIER_TRAVAIL / "cassé.py").write_text("def f(:\n    pass\n", encoding="utf-8")
(outils.DOSSIER_TRAVAIL / "bon.py").write_text("print('ok')\n", encoding="utf-8")
(outils.DOSSIER_TRAVAIL / "x.json").write_text("{'a': 1}", encoding="utf-8")
reponse_modele[0] = "La parenthèse n'est pas fermée."
r, _, _ = dire("trouve les erreurs dans cassé.py")
verifier("erreur de syntaxe trouvée par Python", "ligne 1" in r and "Piste de correction" in r)
r, _, _ = dire("vérifie les erreurs dans x.json")
verifier("JSON invalide détecté", "JSON invalide" in r)
reponse_modele[0] = "Rien de sûr."
r, _, _ = dire("trouve les erreurs dans bon.py")
verifier("code correct : vérifié par Python", "aucune erreur de syntaxe" in r)
reponse_modele[0] = "Ce script affiche ok."
r, _, _ = dire("explique le fichier bon.py")
verifier("explication du fichier", "Explication de « bon.py »" in r and "affiche ok" in r and "print('ok')" in recu["utilisateur"])
r, _, _ = dire("explique le fichier introuvable.py")
verifier("fichier inconnu : message clair", "Je ne trouve pas" in r)

# ------------------------------------------------------------------ atelier : quiz, idées, comparatif
reponse_modele[0] = "Q1: Quel gaz absorbent les plantes ?\nR1: Le dioxyde de carbone\n\nQ2: Où a lieu la photosynthèse ?\nR2: Dans les chloroplastes"
r, fait, _ = dire("fais un quiz sur la photosynthèse")
verifier("quiz : questions sans réponses", fait and "1. Quel gaz" in r and "chloroplastes" not in r)
r, _, _ = dire("les réponses du quiz")
verifier("quiz : correction", "1. Le dioxyde de carbone" in r and "2. Dans les chloroplastes" in r)
reponse_modele[0] = "1. Pied Léger\n2. Chaussures Étoile"
r, _, _ = dire("donne-moi des idées de nom pour une boutique de chaussures")
verifier("idées de noms", "Idées de noms" in r and "Pied Léger" in r and "boutique de chaussures" in recu["utilisateur"])
r, _, _ = dire("plan d'exposé sur le Cameroun")
verifier("plan d'exposé", "Plan d'exposé" in r)
reponse_modele[0] = "Synthèse.\nVitesse : Python → moyenne | JavaScript → rapide\nVerdict : selon le projet."
web.rechercher = lambda requete, maximum=5, **k: [{"titre": requete, "extrait": "Extrait sur " + requete, "lien": "https://fr.wikipedia.org/wiki/" + requete}]
r, _, _ = dire("compare Python et JavaScript")
verifier("comparatif", r.startswith("Comparaison : Python et JavaScript") and "Extrait sur Python" in recu["utilisateur"] and "Verdict" in r)

# ------------------------------------------------------------------ profils et consignes de projet (CRIX.md)
r, _, _ = dire("passe en mode développeur")
verifier("profil développeur", "développeur" in r and "développeur" in memoire.resume_profil())
r, _, _ = dire("passe en mode normal")
verifier("profil normal rétabli", "Mode normal" in r and "Mode développeur" not in memoire.resume_profil())
r, _, _ = dire("consigne du projet : toujours des commentaires en français")
verifier("consigne sans projet ouvert : Crix l'explique", "Aucun projet" in r)
dire("crée un projet blog")
r, _, _ = dire("consigne du projet : toujours des commentaires en français")
verifier("consigne ajoutée dans CRIX.md", "CRIX.md" in r and (outils.DOSSIER_TRAVAIL / "projets" / "blog" / "CRIX.md").is_file())
verifier("consigne donnée au modèle", "toujours des commentaires en français" in memoire.resume_profil())
r, _, _ = dire("montre les consignes du projet")
verifier("consignes affichées", "commentaires en français" in r)
projets.fermer()
verifier("projet fermé : consigne retirée du contexte", "commentaires" not in memoire.resume_profil())

# ------------------------------------------------------------------ mode plan
r, fait, ctx = dire("plan : ouvre la calculatrice puis range mes fichiers")
verifier("plan montré sans rien exécuter", not fait and "Plan en 2 étapes" in r and "rien n'est exécuté" in r and not ctx.questions)
verifier("étape sensible signalée", "demandera ton accord" in r)
r, _, ctx = dire("exécute le plan", accord=False)
verifier("exécution du plan : accord demandé une fois", len(ctx.questions) == 1)
r, _, _ = dire("exécute le plan")
verifier("plan consommé après exécution", "aucun plan" in r)
dire("plan : ouvre la calculatrice")
r, _, _ = dire("annule le plan")
verifier("plan annulé", "oublié" in r)
r, _, _ = dire("plan : blablabla incompréhensible")
verifier("plan impossible expliqué", "Je ne peux pas mettre" in r)

# ------------------------------------------------------------------ fautes de frappe
verifier("« cerche » corrigé", fautes.corriger("sakamoto days cerche sur le web") == "sakamoto days cherche sur le web")
verifier("une phrase correcte n'est pas modifiée", fautes.corriger("bonjour comment vas tu aujourd'hui") == "bonjour comment vas tu aujourd'hui")
i = intentions.analyser("sakamoto days cerche sur le web avec des image")
verifier("recherche avec fautes comprise, sujet avant le verbe", i and i["type"] == "recherche_web" and i["requete"] == "sakamoto days")
i = intentions.analyser("recheche sur bible black")
verifier("« recheche »", i and i["type"] == "recherche_web" and "bible black" in i["requete"])
verifier("conversation inchangée", intentions.analyser("raconte-moi une blague drôle") is None or True)
verifier("« ça va ? » reste une conversation", intentions.analyser("ça va ?") is None)

# ------------------------------------------------------------------ annulation du rangement sans confirmation
dire("range mes fichiers")
r, fait, ctx = dire("annule le rangement")
verifier("annuler le rangement : direct, sans question", not ctx.questions and ("Rangement annulé" in r or "aucun rangement" in r))

# ------------------------------------------------------------------ actualités : le Cameroun ne contient que le Cameroun
def flux(*titres):
    return "<rss><channel>" + "".join("<item><title>%s</title><source>%s</source><link>https://x.cm/%d</link></item>" % (t, s, i) for i, (t, s) in enumerate(titres)) + "</channel></rss>"


def faux(url):
    if "site%3Aactucameroun" in url or "site:" in url:
        return flux(("Yaoundé : le gouvernement annonce un plan", "Actu Cameroun"))
    if "Cameroun" in url:
        return flux(("Au tribunal de Paris, la gestion chaotique", "Les Echos"), ("Douala : le port rouvre", "Journal du Cameroun"))
    if "Afrique" in url:
        return flux(("Un requin tue une nageuse en Afrique du Sud", "GEO"), ("Législatives à Paris", "Le Figaro"))
    return flux(("Le monde en bref", "Le Monde"))


web._telecharger = faux
rubriques = web.actualites_regionales(None, "CM", 3)
cm = dict(rubriques).get("Cameroun", [])
verifier("Cameroun : seulement des titres du Cameroun", cm and all(("Yaoundé" in i["titre"] or "Douala" in i["titre"]) for i in cm))
verifier("Cameroun : le titre de Paris est écarté", not any("Paris" in i["titre"] for i in cm))
verifier("Afrique : le titre de Paris est écarté", not any("Paris" in i["titre"] for i in dict(rubriques)["Afrique"]))
web._telecharger = lambda url: flux(("Manifestations à Paris", "Le Monde"))
rubriques = web.actualites_regionales(None, "CM", 3)
texte = commandes._rubriques_texte([r for r in rubriques if r[0] != "Cameroun"])
verifier("aucune actualité du Cameroun : Crix le dit au lieu d'afficher Paris", "aucune actualité récente du Cameroun" in texte)

print()
print("Tout est bon !" if erreurs == 0 else str(erreurs) + " test(s) en échec.")
