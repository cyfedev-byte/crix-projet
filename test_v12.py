"""
Tests de Crix v12 (sans Ollama, sans internet, sans Windows) :
    python test_v12.py
Calcul, conseils, mémoire durable, code d'accès, configuration, actualités Cameroun/Afrique,
requêtes précises, plusieurs ordres, tâches sur le PC (dossiers simulés).
"""

import os
import tempfile
from pathlib import Path

RACINE = Path(tempfile.mkdtemp())
os.environ["HOME"] = os.environ["USERPROFILE"] = str(RACINE)      # AVANT les imports : Path.home() est un dossier de test

import actions
import cerveau
import commandes
import extras
import intentions
import memoire
import outils
import pc
import reglages
import web

outils.DOSSIER_TRAVAIL = RACINE / "Crix" / "espace_de_travail"
memoire.FICHIER_PROFIL = str(RACINE / "profil.json")
memoire.FICHIER_HISTORIQUE = str(RACINE / "historique.txt")
reglages.FICHIER = RACINE / "Crix" / "reglages.json"
extras.FICHIER_ACCES = RACINE / "Crix" / "acces.json"
pc.JOURNAL_PC = RACINE / "Crix" / "journal_pc.json"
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
        self.efface = 0
        self.conversation_effacee = lambda: setattr(self, "efface", self.efface + 1)
        self.galeries = []
        self.galerie = lambda titre, elements, sources=None: self.galeries.append((titre, elements, sources))
        self.ouverts = []
        self.ouvrir_fichier = lambda nom, texte=None: self.ouverts.append(nom)


def dire(texte, accord=True):
    ctx = Ctx(accord)
    reponse, fait = commandes.traiter(texte, ctx)
    return reponse, fait, ctx


# ---------------------------------------------------------------- calculatrice
r, _, _ = dire("calcule 12*(3+4)")
verifier("calcul avec parenthèses", r == "Résultat : 12 × (3+4) = 84")
r, _, _ = dire("combien font 10 divisé par 0")
verifier("division par zéro gérée", "zéro" in r)
r, _, _ = dire("combien font 7 fois 6")
verifier("« fois » compris", r.endswith("= 42"))
r, _, _ = dire("calcule 2^10")
verifier("puissance", r.endswith("= 1 024"))
try:
    extras.calculer("__import__('os').system('x')")
    sur = False
except extras.CalculErreur:
    sur = True
verifier("calculatrice : aucun code exécuté", sur)
try:
    extras.calculer("9**9**9")
    sur = False
except extras.CalculErreur:
    sur = True
verifier("calculatrice : puissance géante refusée", sur)
verifier("calcul nu « 12+5*2 »", dire("12+5*2")[0].endswith("= 22"))

# ---------------------------------------------------------------- conseils
verifier("température : froid", "froid" in dire("il fait 5 degrés")[0])
verifier("température : chaud", "chaud" in dire("il fait 31 degrés")[0])
verifier("batterie critique", "critique" in extras.conseil_batterie(12, False) and "chargeur" in extras.conseil_batterie(12, False))
verifier("batterie correcte", "correct" in extras.conseil_batterie(50, True))
verifier("batterie bonne", "bon" in extras.conseil_batterie(90, False))

# ---------------------------------------------------------------- mémoire durable
r, _, _ = dire("retiens que j'habite à Douala")
verifier("retenir un fait", "Douala" in r and memoire.lire_faits() == ["j'habite à Douala"])
verifier("même fait : pas de doublon", "déjà" in dire("retiens que j'habite à Douala")[0])
memoire.ecrire_profil(prenom="Shadows")
r, _, _ = dire("qu'est-ce que tu sais sur moi ?")
verifier("ce que Crix sait de moi", "Shadows" in r and "Douala" in r)
verifier("profil donné au modèle", "Shadows" in memoire.resume_profil() and "Douala" in memoire.resume_profil())
verifier("mémoire automatique : j'aime", extras.apprendre("j'aime le football") and "j'aime le football" in memoire.lire_faits())
verifier("mémoire automatique : sujet sensible refusé", not extras.apprendre("j'aime ma religion") and not extras.apprendre("j'habite avec mon salaire de 2000"))
r, _, _ = dire("oublie que j'aime le football")
verifier("oublier un souvenir", "j'aime le football" not in memoire.lire_faits() and "oublié" in r)
memoire.ajouter_historique("Toi : bonjour")
memoire.ajouter_historique("Crix : Salut Shadows")
memoire.ajouter_historique("Toi : quel est mon plat préféré ?")
memoire.ajouter_historique("Crix : Je ne sais pas encore.")
rel = memoire.recharger_conversation()
verifier("conversation rechargée au démarrage", len(rel) == 4 and rel[0]["role"] == "user")
r, f, ctx = dire("efface l'historique", accord=False)
verifier("effacement refusé : rien ne change", memoire.lire_historique() and ctx.efface == 0)
r, f, ctx = dire("efface l'historique")
verifier("historique effacé, souvenirs gardés", memoire.lire_historique() == "" and ctx.efface == 1 and memoire.lire_faits() and "Shadows" in memoire.resume_profil())
r, f, ctx = dire("réinitialise toute la mémoire")
verifier("réinitialisation complète", memoire.lire_faits() == [] and memoire.lire_profil() == {} and ctx.efface == 1)

# ---------------------------------------------------------------- code d'accès
r, _, _ = dire("définis un code d'accès")
verifier("code : Crix demande le code", "Quel code" in r and extras.attend_code())
r, _, _ = dire("CRIX2026")
verifier("code enregistré", "enregistré" in r and extras.message_secret() is True and extras.code_defini())
verifier("code stocké haché (jamais en clair)", "CRIX2026" not in extras.FICHIER_ACCES.read_text())
r, _, _ = dire("verrouille crix")
verifier("verrouillage", extras.est_verrouille())
r, _, _ = dire("quelle heure est-il")
verifier("verrouillé : aucune commande", "verrouillé" in r)
r, _, _ = dire("mauvais")
r2, _, _ = dire("encore faux")
r3, _, _ = dire("toujours faux")
verifier("trois essais ratés : blocage", "essais" in r3 or "bloque" in r3)
extras._etat["bloque_jusqua"] = 0
r, _, _ = dire("CRIX2026")
verifier("bon code : déverrouillé", "Accès autorisé" in r and not extras.est_verrouille())
verifier("heure à nouveau disponible", dire("quelle heure est-il")[0].startswith("Il est"))
dire("supprime le code d'accès")
r, _, _ = dire("CRIX2026")
verifier("code supprimé", "supprimé" in r and not extras.code_defini())

# ---------------------------------------------------------------- configuration
r, _, _ = dire("montre ma configuration")
verifier("configuration affichée", "Ma configuration" in r and "Cameroun" in r)
r, f, _ = dire("désactive le réveil vocal")
verifier("réglage modifié et enregistré", f and reglages.lire()["reveil_voix"] is False and "reveil_voix" in reglages.FICHIER.read_text())
dire("active les actualités au réveil")
verifier("réglage réactivé", reglages.lire()["reveil_actus"] is True)
verifier("statistiques", "commande" in dire("statistiques de la session")[0])
verifier("au revoir", dire("à bientôt")[0].startswith("À bientôt"))

# ---------------------------------------------------------------- actualités : Cameroun et Afrique d'abord
def rss(*titres):
    return "<rss><channel>" + "".join("<item><title>%s - Journal</title><source>Journal</source><link>https://exemple.org/%d</link></item>" % (t, i) for i, t in enumerate(titres)) + "</channel></rss>"


appels = []


def faux_flux(url):
    appels.append(url)
    if "gl=CM" in url and "q=Afrique" in url:
        return rss("Sommet africain à Addis-Abeba", "Le franc CFA en débat")
    if "gl=CM" in url:
        return rss("Yaoundé : le budget adopté", "Douala : le port se modernise", "Les Lions indomptables s'entraînent")
    return rss("Élection aux États-Unis", "Sommet sur le climat")


web._telecharger = faux_flux
r, f, ctx = dire("donne moi les actualités")
verifier("actualités : Cameroun en premier", r.index("Cameroun :") < r.index("Afrique :") < r.index("Monde :"))
verifier("actualités : titres du Cameroun présents", "Yaoundé" in r and "Addis-Abeba" in r)
verifier("actualités : pas de lien brut dans le texte", "https://" not in r)
verifier("actualités : liens dans la fenêtre Sources", ctx.galeries and ctx.galeries[0][2] and ctx.galeries[0][2][0]["lien"].startswith("https://"))
verifier("actualités : édition du Cameroun demandée", any("gl=CM" in u and "ceid=CM%3Afr" in u for u in appels))
verifier("titre sans le nom du journal en double", "Yaoundé : le budget adopté (Journal)" in r)
appels.clear()
r, _, _ = dire("actualités de l'Afrique")
verifier("actualités Afrique seulement", "Sommet africain" in r and "Élection" not in r)
appels.clear()
r, _, _ = dire("les actualités du Cameroun")
verifier("actualités Cameroun seulement", "Yaoundé" in r and "Addis" not in r)
r, _, _ = dire("donne moi les infos du monde")
verifier("actualités du monde", "Élection" in r)
verifier("réveil : titres Cameroun puis Afrique", commandes.actualites_courtes()[1].startswith("• Cameroun"))

# ---------------------------------------------------------------- requêtes précises
verifier("nettoyage « fait les recherche precis sur… »", web.nettoyer_requete("fait les recherche precis sur les personnage et de rimuru") == "personnage et de rimuru")
verifier("« qui est X »", web.nettoyer_requete("qui est Paul Biya") == "Paul Biya")
verifier("sujet précédent repris", web.nettoyer_requete("et les personnages ?", "Rimuru Tempest") == "Rimuru Tempest personnages")
verifier("« parle-moi de lui »", web.nettoyer_requete("parle moi de lui", "Rimuru Tempest") == "Rimuru Tempest")
verifier("source nommée, pas d'adresse", web.nom_source("https://fr.wikipedia.org/wiki/X") == "Wikipédia" and web.nom_source("https://www.crunchyroll.com/a") == "Crunchyroll")

# ---------------------------------------------------------------- fiche de recherche
WIKI = ('{"query":{"pages":[{"title":"Rimuru Tempest","index":1,"extract":"Rimuru Tempest est le héros de Moi, quand je me réincarne en Slime."}]}}')
web._telecharger = lambda url: WIKI if "wikipedia" in url else "<html></html>"
web.chercher_images = lambda requete, maximum=6: [{"titre": "Rimuru", "extrait": "", "lien": "https://fr.wikipedia.org/wiki/Rimuru", "licence": "Wikipédia", "octets": b"\xff\xd8\xffX", "extension": ".jpg"}]
cerveau.resumer_resultats = lambda requete, matiere: "Rimuru est un slime.\n\nPoints clés :\n• Héros de la série"
r, _, ctx = dire("fait les recherche precis sur rimuru sur internet")
verifier("fiche : titre, résumé, sources par nom", r.startswith("Rimuru Tempest\n\nRimuru est un slime.") and "Sources : Wikipédia" in r and "https://" not in r)
verifier("fiche : image à l'affiche + pastilles de sources", ctx.galeries and ctx.galeries[0][1] and ctx.galeries[0][2])

# ---------------------------------------------------------------- plusieurs ordres
verifier("heure + date", intentions.decouper("donne l'heure et la date") == ["donne l heure", "la date"])
verifier("projet, fichier puis rangement", len(intentions.decouper("crée un projet blog, crée un fichier notes.txt puis range mes fichiers")) == 3)
verifier("recherche + application", len(intentions.decouper("cherche sur internet le volcan etna et ouvre la calculatrice")) == 2)
verifier("« retiens que … et … » reste un seul ordre", intentions.decouper("retiens que j'aime le foot et la musique") == [])
r, f, ctx = dire("donne l'heure et la date")
verifier("plusieurs ordres : un seul accord", len(ctx.questions) == 1 and "2 ordres" in r)
cerveau.resumer_resultats = lambda requete, matiere: "Résumé."
r, f, ctx = dire("cherche sur internet rimuru et donne les actualités du monde et dis moi l'heure")
verifier("recherche + actualités + heure ensemble", "3 ordres" in r and "Résumé." in r and "Élection" not in r.split("2)")[0])

# ---------------------------------------------------------------- tâches sur le PC
telech = RACINE / "Downloads"
docs = RACINE / "Documents"
telech.mkdir()
docs.mkdir()
for nom in ("photo.jpg", "cv-shadows.pdf", "musique.mp3", "archive.zip", "notes.txt"):
    (telech / nom).write_text("x")
r, _, _ = dire("liste mes téléchargements")
verifier("dossier listé", "cv-shadows.pdf" in r and "5 éléments" in r)
r, f, ctx = dire("range mes téléchargements", accord=False)
verifier("rangement refusé : rien ne bouge", (telech / "photo.jpg").exists() and not f)
r, f, ctx = dire("range mes téléchargements")
verifier("rangement PC fait avec un accord détaillé", f and (telech / pc.DOSSIER_RANGE / "Images" / "photo.jpg").exists() and "1 Images" in ctx.questions[0])
r, f, _ = dire("annule le déplacement")
verifier("rangement PC annulé", f and (telech / "photo.jpg").exists() and not (telech / pc.DOSSIER_RANGE / "Images" / "photo.jpg").exists())
r, _, _ = dire("cherche le fichier cv sur mon pc")
verifier("fichier trouvé sur le PC", "cv-shadows.pdf" in r)
r, f, ctx = dire("déplace le fichier cv vers mes documents")
verifier("déplacement vers Documents", f and (docs / "cv-shadows.pdf").exists() and not (telech / "cv-shadows.pdf").exists())
r, f, _ = dire("annule le déplacement")
verifier("déplacement annulé", (telech / "cv-shadows.pdf").exists())
r, f, _ = dire("copie le fichier notes dans mes documents")
verifier("copie (l'original reste)", f and (docs / "notes.txt").exists() and (telech / "notes.txt").exists())
r, f, _ = dire("copie le fichier notes dans mes documents")
verifier("copie sans écraser", (docs / "notes-1.txt").exists())
r, f, ctx = dire("ouvre youtube")
verifier("site : accord demandé avec l'adresse", f and "www.youtube.com" in ctx.questions[0])
r, f, ctx = dire("ouvre youtube", accord=False)
verifier("site refusé", not f)
r, f, ctx = dire("ferme la calculatrice")
verifier("fermeture d'application avec accord", len(ctx.questions) == 1 and "calculatrice" in ctx.questions[0])
verifier("monte le volume (hors Windows : message clair)", "Windows" in dire("monte le volume")[0])
verifier("capture d'écran : échec propre", dire("prends une capture d'écran")[0])
verifier("état du PC", "Processeur" in dire("donne l'état de mon pc")[0])
verifier("ne sort pas des zones autorisées", not pc._dans_zone(Path("/etc")))
try:
    pc.deplacer(telech / "notes.txt", "/etc")
    refuse = False
except ValueError:
    refuse = True
verifier("déplacement hors zone refusé", refuse)
espace = outils.DOSSIER_TRAVAIL
espace.mkdir(parents=True, exist_ok=True)
(espace / "bonjour.py").write_text("print('salut depuis le script')\n")
(espace / "danger.py").write_text("import os\nos.remove('x')\n")
r, f, ctx = dire("exécute le script bonjour.py")
verifier("script exécuté avec accord, sortie rendue", f and "salut depuis le script" in r)
r, f, ctx = dire("exécute le script danger.py", accord=False)
verifier("script risqué : avertissement dans la demande d'accord", "supprime des fichiers" in ctx.questions[0] and not f)
r, f, ctx = dire("exécute le script inconnu.py")
verifier("script inconnu : refus clair", "Je ne trouve pas" in r)
r, f, _ = dire("connecte toi a internet")
verifier("« connecte-toi à internet » : action du code, pas un refus du modèle", "déjà disponible" in r)
actions.internet_disponible = lambda: False
actions.wifi_connecter_connu = lambda preferer=None: "Connecté au réseau « Maison »."
r, f, ctx = dire("connecte toi a internet")
verifier("connexion tentée avec accord", f and ctx.questions and "Wi-Fi" in ctx.questions[0])

# ---------------------------------------------------------------- applications installées, écrans
menu = RACINE / "AppData" / "Microsoft" / "Windows" / "Start Menu" / "Programs"
menu.mkdir(parents=True)
os.environ["APPDATA"] = str(RACINE / "AppData")
(menu / "Discord.lnk").write_text("x")
(menu / "Désinstaller Discord.lnk").write_text("x")
(menu / "Visual Studio Code.lnk").write_text("x")
r, f, ctx = dire("ouvre discord")
verifier("application installée trouvée dans le menu Démarrer, avec accord", f and "Discord" in ctx.questions[0] and "Désinstaller" not in ctx.questions[0])
r, f, ctx = dire("ouvre vs code")
verifier("recherche approximative (vs code)", not f and "Je ne trouve pas" in r)
r, f, ctx = dire("ouvre visual studio code")
verifier("« visual studio code » trouvé", f and "Visual Studio Code" in ctx.questions[0])
r, f, ctx = dire("ouvre logicielinconnu")
verifier("application introuvable : message clair", not f and "applications installées" in r)
verifier("liste des applications installées", "Discord" in dire("quelles applications sont installées ?")[0])
verifier("placement sur écran : hors Windows, message clair", "Windows" in dire("ouvre discord sur l'écran de gauche")[0])
verifier("reconnaissance « mets chrome sur l'écran 2 »", intentions.analyser("mets chrome sur l'écran 2") == {"type": "app_placer", "nom": "chrome", "ecran": "2", "seulement_deplacer": True})

# ---------------------------------------------------------------- site à partir du document joint
class CtxDoc(Ctx):
    def __init__(self):
        super().__init__()
        self.tache = None
        self.document_recent = lambda: ("CYFEANIME_Cahier_des_charges.docx", "CYFEANIME - Cahier des charges\nPlateforme de streaming d'anime avec page CANAL et système Premium.")


demandes = []
cerveau.generer_site = lambda demande, quand_fichier=None, quand_morceau=None: demandes.append(demande) or {"index.html": "<html></html>", "style.css": "a{}", "script.js": "//"}
ctx = CtxDoc()
r, f = commandes.traiter("cree le site complet a partir des information recolte dans le document en html , css et js", ctx)
verifier("un seul ordre (html, css, js ne sont pas trois demandes)", "ordres" not in r and f)
verifier("le contenu du document est donné au modèle", demandes and "page CANAL" in demandes[0] and "FIDÈLEMENT" in demandes[0])
verifier("le site porte le nom du document", (outils.DOSSIER_TRAVAIL / "cyfeanime").is_dir())

# ---------------------------------------------------------------- rapport de données
(outils.DOSSIER_TRAVAIL / "ventes.csv").write_text("ville;produit;montant\nDouala;riz;1200,5\nYaoundé;riz;800\nDouala;huile;450\nBafoussam;huile;300\n", encoding="utf-8")
r, f, ctx = dire("fais un rapport de ventes.csv")
page = outils.DOSSIER_TRAVAIL / "rapports" / "rapport-ventes.html"
verifier("rapport : page créée et ouverte", f and page.is_file() and ctx.ouverts and "montant : total" in r)
verifier("rapport : graphique, chiffres clés, aucun script ni lien externe", "<svg" in page.read_text() and "kpi" in page.read_text() and "<script" not in page.read_text() and "http" not in page.read_text())
r, f, ctx = dire("fais un rapport du fichier inconnu.csv")
verifier("rapport : fichier introuvable demandé", not f and "Quel fichier" in r)

# ---------------------------------------------------------------- annulation de tâche
class CtxAnnul(Ctx):
    def __init__(self):
        super().__init__()
        self.annuler_taches = lambda: ["Site « cyfeanime »"]


r, f = commandes.traiter("annule la tâche", CtxAnnul())
verifier("annulation : les tâches en cours sont arrêtées", f and "cyfeanime" in r)
verifier("annulation sans tâche", "Aucune tâche" in dire("arrête la création")[0])

# ---------------------------------------------------------------- réponses « professionnelles »
import corriger
brut = ("Bonjour. Nous sommes mercredi 21 octobre 2026 et il est 16h22. Je suis Crix, votre assistant personnel. Wakanim est une plateforme.\n\n"
        "* **Contenu :** un catalogue d'animes.\nPour en savoir plus : [https://www.wakanim.com/](https://www.wakanim.com/)\n"
        'Par exemple, si vous me demandez "comment créer un CSV ?", je vous répondrai "OUI".')
propre = corriger.nettoyer_reponse(brut)
verifier("réponse : accroche répétée retirée", not propre.startswith("Bonjour") and "Wakanim est une plateforme" in propre)
verifier("réponse : plus de lien, de gras, de phrase-exemple", "http" not in propre and "**" not in propre and "Par exemple" not in propre and "• Contenu" in propre)
verifier("réponse : « bonjour » gardé si demandé", corriger.nettoyer_reponse("Bonjour Shadows !", salutation_demandee=True).startswith("Bonjour"))
verifier("réponse : lien gardé si demandé", "https://x.org" in corriger.nettoyer_reponse("Voici : [x](https://x.org)", lien_demande=True))

# ---------------------------------------------------------------- recherche d'un score
def flux_score(url):
    if "news.google.com" in url:
        return rss("PSG - FC Barcelone : Paris s'impose 3-1")
    return "<html></html>"


web._telecharger = flux_score
res = web.rechercher("quel est le score du match d hier le 20 psg VS fcb")
verifier("score : titres de presse trouvés malgré une question longue", res and "3-1" in res[0]["titre"] and res[0]["source_nom"])
verifier("requête simplifiée", web.requete_simplifiee("quel est le score du match d hier le 20 psg VS fcb") == "score psg vs fcb")

# ---------------------------------------------------------------- retours de l'historique du 22/10
web._telecharger = faux_flux
appels.clear()
dire("donne moi les actualités")
verifier("actualités : requête Cameroun/Yaoundé/Douala (pas l'édition française)", any("q=Cameroun+OR+Yaound" in u for u in appels))
verifier("« cite-moi les personnages de l'œuvre… » : recherche automatique avec le sujet précédent",
         intentions.analyser("cite moi les personnage de l'oeuvre et combien de saison anime sont deja sortie ?").get("reference") is True)
commandes._attente["sujet_web"] = "Tensei shitara Slime datta ken"
verifier("référence « l'œuvre » : le sujet précédent est repris", web.nettoyer_requete("cite moi les personnage de l'oeuvre et combien de saison anime sont deja sortie", "Tensei shitara Slime datta ken") == "Tensei shitara Slime datta ken personnage saison")
verifier("« les image concernant l'ouevre et le protagoniste » = recherche d'images", intentions.analyser("les image concernant l'ouevre et le protagoniste")["type"] == "images_web")
vus = []
ctx = Ctx(); ctx.galerie = lambda titre, elements, sources=None: vus.append(titre)
commandes._attente["galerie"] = ("Rimuru", [], [{"nom": "x", "lien": "https://x.org"}])
r, f = commandes.traiter("je ne voit pas les image affiche les a l'ecran", ctx)
verifier("images invisibles : la fenêtre est rouverte", f and vus == ["Rimuru"])
verifier("« arrêt toi » : action du code, pas « je suis arrêté »", intentions.analyser("arret toi")["type"] == "stop")
r, f = commandes.traiter("stop", CtxAnnul())
verifier("stop : tâches arrêtées", f and "cyfeanime" in r)
verifier("« qui est Paul Biya ? » : recherche", intentions.analyser("qui est Paul Biya ?").get("auto") is True)
verifier("« comment ça va aujourd'hui ? » reste une conversation", intentions.analyser("comment ça va aujourd'hui ?") is None)
verifier("faux « je recherche… » du modèle remplacé", corriger.nettoyer_reponse("Je recherche « image rimuru ».\n\nVoici quelques images du personnage :").startswith("Je n'ai rien cherché"))

print("\n" + ("Tout est bon !" if not erreurs else str(erreurs) + " test(s) en échec."))
