"""
Test du « cerveau d'action » de Crix, SANS Ollama ni micro :
    python test_commandes.py

Vérifie, avec les phrases réelles de ton historique : l'heure, les fichiers non demandés,
les faux « j'ai créé », les projets, le Wi-Fi (simulé), le rangement et l'annulation.
"""

import json
import tempfile
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import actions
import cerveau
import commandes
import corriger
import intentions
import memoire
import outils
import projets

outils.DOSSIER_TRAVAIL = Path(tempfile.mkdtemp()) / "espace_de_travail"
memoire.FICHIER_PROFIL = str(Path(tempfile.mkdtemp()) / "profil.json")

erreurs = 0


def verifier(nom, condition):
    global erreurs
    print(("[OK]    " if condition else "[ÉCHEC] ") + nom)
    if not condition:
        erreurs += 1


# ---- faux Ollama : écrit une page ou un texte, ou répond bêtement "Voici le contenu du fichier..."
class FauxOllama(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        corps = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        systeme = corps["messages"][0]["content"]
        assert "tools" not in corps, "le modèle ne doit JAMAIS recevoir d'outils"
        if "page HTML" in systeme:
            texte = "Voici la page :\n```html\n<!DOCTYPE html><html><body><h1>Chaussures</h1></body></html>\n```\nBon courage !"
        elif "style.css qui habille" in systeme:
            texte = "```css\nbody{margin:0}\n```"
        elif "fichier script.js" in systeme:
            texte = "```javascript\nconsole.log('ok');\n```"
        elif "fichier index.html" in systeme:
            texte = "```html\n<!DOCTYPE html><html><head><link rel=\"stylesheet\" href=\"style.css\"></head><body><h1>Site</h1><script src=\"script.js\"></script></body></html>\n```"
        elif "Python" in systeme:
            texte = "```python\nprint(sorted([3, 1, 2]))\n```"
        elif "fichier texte" in systeme:
            texte = "Lait\nPain\nBeurre"
        else:
            texte = "Bonjour."
        lignes = [{"message": {"content": texte}, "done": False}, {"message": {"content": ""}, "done": True}]
        self.send_response(200)
        self.end_headers()
        for ligne in lignes:
            self.wfile.write((json.dumps(ligne) + "\n").encode("utf-8"))


faux = HTTPServer(("127.0.0.1", 0), FauxOllama)
threading.Thread(target=faux.serve_forever, daemon=True).start()
cerveau.URL_OLLAMA = "http://127.0.0.1:%d/api/chat" % faux.server_port


class Espion(commandes.Contexte):
    def __init__(self, reponse=True):
        self.questions, self.ouverts, self.etats, self.creation = [], [], [], []
        super().__init__(
            confirmer=lambda q: (self.questions.append(q), reponse)[1],
            etat=self.etats.append, morceau_creation=self.creation.append,
            ouvrir_fichier=lambda n, t=None: self.ouverts.append(n))


# ---------------------------------------------------------------- l'heure et la date
maintenant = datetime(2026, 10, 18, 17, 5)
verifier("heure en français", commandes.heure_en_francais(maintenant) == "Il est 17 h 05.")
verifier("date en français", commandes.date_en_francais(maintenant) == "Nous sommes le dimanche 18 octobre 2026.")
for phrase in ["quelle heure est-il ?", "il est quelle heure", "Donne-moi l'heure", "l'heure ?"]:
    reponse, _ = commandes.traiter(phrase, Espion())
    verifier("heure : « " + phrase + " » répondue par le code", reponse is not None and reponse.startswith("Il est "))
verifier("« à quelle heure ouvre le magasin » n'est pas une demande d'heure", intentions.analyser("à quelle heure ouvre le magasin ?") is None)
reponse, _ = commandes.traiter("quel jour on est ?", Espion())
verifier("date : répondue par le code", reponse is not None and reponse.startswith("Nous sommes le "))

# ---------------------------------------------------------------- jamais d'action non demandée
for phrase in ["quels sont les anime du moment ?", "je veus les nom des anime du sorties en octobre 2026",
               "continue", "oui", "explique la photosynthèse", "écris-moi un poème sur la mer",
               "j'ai besoin d'un site pour vendre des chaussures", "parle-moi des fichiers"]:
    espion = Espion()
    reponse, fait = commandes.traiter(phrase, espion)
    verifier("aucune action pour : « " + phrase + " »", reponse is None and not fait and not espion.questions)
verifier("aucun fichier créé par la conversation", not list(outils.DOSSIER_TRAVAIL.rglob("*")) or all(p.is_dir() for p in outils.DOSSIER_TRAVAIL.rglob("*")))
verifier("« ne crée pas de fichier » : rien", commandes.traiter("ne crée pas de fichier", Espion())[0] == "D'accord, je ne fais rien.")
reponse, _ = commandes.traiter("tu peux créer des fichiers ?", Espion())
verifier("question sur les capacités : réponse, pas de création", reponse.startswith("Oui"))

# ---------------------------------------------------------------- création de fichiers : seulement sur demande, avec accord
espion = Espion(reponse=False)
reponse, fait = commandes.traiter("crée un fichier courses.txt", espion)
verifier("refus : rien n'est créé", not fait and not (outils.DOSSIER_TRAVAIL / "courses.txt").exists() and len(espion.questions) == 1)

espion = Espion()
reponse, fait = commandes.traiter("crée un fichier courses.txt avec ma liste de courses", espion)
verifier("fichier créé avec le contenu écrit par le modèle",
         fait and (outils.DOSSIER_TRAVAIL / "courses.txt").read_text(encoding="utf-8") == "Lait\nPain\nBeurre")
verifier("le fichier est ouvert à l'écran", espion.ouverts == ["courses.txt"])
verifier("l'état « création » est annoncé", "creation" in espion.etats)
reponse, fait = commandes.traiter("crée un fichier courses.txt", Espion())
verifier("jamais d'écrasement (courses-1.txt)", (outils.DOSSIER_TRAVAIL / "courses-1.txt").exists()
         and (outils.DOSSIER_TRAVAIL / "courses.txt").read_text(encoding="utf-8") == "Lait\nPain\nBeurre")

espion = Espion()
reponse, fait = commandes.traiter("cree moi une page d'accueil vitrine pour la vente de chaussure", espion)
page = next(outils.DOSSIER_TRAVAIL.glob("page-*.html"), None)
verifier("page web : nom automatique, code HTML extrait (sans phrases autour)",
         fait and page is not None and page.read_text(encoding="utf-8").startswith("<!DOCTYPE html>") and "Bon courage" not in page.read_text(encoding="utf-8"))
verifier("un nom piégé est refusé", "ne peux pas" in commandes.traiter("crée un fichier ../../evil.txt", Espion())[0]
         or not (outils.DOSSIER_TRAVAIL.parent / "evil.txt").exists())
esp_bat = Espion()
commandes.traiter("crée un fichier salut.bat", esp_bat)
verifier("script .bat : écrit seulement, avec avertissement dans la confirmation", "je ne le lancerai jamais" in esp_bat.questions[0])
verifier("exécutable refusé", not commandes.traiter("crée un fichier virus.exe", Espion())[1])

# ---------------------------------------------------------------- projets
espion = Espion()
reponse, fait = commandes.traiter("crée un projet nommé Boutique", espion)
verifier("projet créé et ouvert", fait and projets.actif() == "Boutique" and (outils.DOSSIER_TRAVAIL / "projets" / "Boutique").is_dir())
commandes.traiter("crée un fichier idees.txt", Espion())
verifier("fichier rangé dans le projet actif", (outils.DOSSIER_TRAVAIL / "projets" / "Boutique" / "idees.txt").exists())
reponse, _ = commandes.traiter("crée un projet", Espion())
verifier("projet sans nom : Crix demande le nom", "Comment veux-tu appeler" in reponse)
reponse, fait = commandes.traiter("Blog perso", Espion())
verifier("la réponse suivante devient le nom", fait and projets.actif() == "Blog perso")
commandes.traiter("ferme le projet", Espion())
verifier("projet fermé", projets.actif() is None)
verifier("liste des projets", "Blog perso" in commandes.traiter("liste mes projets", Espion())[0])
commandes.traiter("ouvre le projet boutique", Espion())
verifier("ouvrir un projet (sans tenir compte des majuscules)", projets.actif() == "Boutique")
verifier("nom de projet dangereux nettoyé", projets.nom_sur("../../x*y") == "xy")
projets.fermer()

# ---------------------------------------------------------------- applications
espion = Espion()
reponse, fait = commandes.traiter("ouvre calculatrice", espion)
verifier("« ouvre calculatrice » : confirmation puis action vraie", fait and len(espion.questions) == 1 and "ouvre" in reponse.lower())
verifier("application non autorisée refusée", "Je ne trouve pas" in commandes.traiter("ouvre le registre", Espion())[0])

# ---------------------------------------------------------------- actions impossibles : honnêteté
for phrase in ["supprime le fichier a.txt", "envoie un mail à Paul"]:
    reponse, fait = commandes.traiter(phrase, Espion())
    verifier("honnête : « " + phrase + " »", "Rien n'a été fait" in reponse and not fait)

# ---------------------------------------------------------------- prénom
commandes.traiter("je m'appelle Shadows", Espion())
verifier("prénom retenu", commandes.traiter("comment je m'appelle ?", Espion())[0] == "Tu t'appelles Shadows.")

# ---------------------------------------------------------------- Wi-Fi et batterie (simulés)
SORTIE_ETAT = "    Nom : Wi-Fi\n    État                   : connecté\n    SSID                   : MaBox\n    Signal                 : 82%\n"
SORTIE_RESEAUX = "SSID 1 : MaBox\n    Type : Infrastructure\nSSID 2 : Voisin\nSSID 3 : \n"
appels = []


def faux_lancer(commande):
    appels.append(commande)
    if commande[:4] == ["netsh", "wlan", "show", "interfaces"]:
        return SORTIE_ETAT
    if commande[:4] == ["netsh", "wlan", "show", "networks"]:
        return SORTIE_RESEAUX
    if commande[:3] == ["netsh", "wlan", "connect"]:
        return "La demande de connexion a réussi."
    return "ok"


actions._lancer = faux_lancer
verifier("Wi-Fi : état", "MaBox" in commandes.traiter("suis-je connecté au wifi ?", Espion())[0] and "82%" in commandes.traiter("quel est mon wifi", Espion())[0])
verifier("Wi-Fi : liste", "MaBox, Voisin" in commandes.traiter("quels wifi sont disponibles ?", Espion())[0])
espion = Espion()
reponse, fait = commandes.traiter("connecte-toi au wifi MaBox", espion)
verifier("Wi-Fi : connexion avec confirmation", fait and ["netsh", "wlan", "connect", "name=MaBox"] in appels and len(espion.questions) == 1)
espion = Espion(reponse=False)
appels.clear()
commandes.traiter("déconnecte le wifi", espion)
verifier("Wi-Fi : refus = aucune commande lancée", appels == [])
commandes.traiter("déconnecte le wifi", Espion())
verifier("Wi-Fi : déconnexion", ["netsh", "wlan", "disconnect"] in appels)
verifier("nom de réseau piégé refusé", all(
    isinstance(commandes.traiter('connecte-toi au wifi a"b', Espion())[0], str) for _ in [0]) and not any('a"b' in " ".join(a) for a in appels))

# ---------------------------------------------------------------- rangement + annulation
racine = outils.DOSSIER_TRAVAIL
for nom in list(racine.iterdir()):
    if nom.is_file():
        nom.unlink()
(racine / "a.png").write_bytes(b"x"); (racine / "b.txt").write_text("b"); (racine / "c.html").write_text("c"); (racine / "d.zzz").write_text("d")
reponse, fait = commandes.traiter("range mes fichiers", Espion())
verifier("rangement fait", fait and (racine / "rangement" / "Images" / "a.png").exists()
         and (racine / "rangement" / "Documents" / "b.txt").exists()
         and (racine / "rangement" / "Pages web" / "c.html").exists()
         and (racine / "rangement" / "Autres" / "d.zzz").exists())
verifier("rien n'est supprimé", len(list(racine.rglob("*.*"))) >= 4 and not (racine / "a.png").exists())
reponse, fait = commandes.traiter("annule le rangement", Espion())
verifier("annulation : tout revient", fait and (racine / "a.png").exists() and (racine / "b.txt").exists() and (racine / "d.zzz").exists())
verifier("refus de ranger : rien ne bouge", not commandes.traiter("range mes fichiers", Espion(reponse=False))[1] and (racine / "a.png").exists())


# ---------------------------------------------------------------- Phase 2 complétée
import demarrage, routines, reglages

# fenêtres
ordres = []
esp = Espion(); esp.fenetres = lambda a, c: ordres.append((a, c))
verifier("fermer les fenêtres récentes", commandes.traiter("supprime les fenêtres les plus récentes", esp)[1] and ordres[-1] == ("fermer", "recentes"))
commandes.traiter("ranger les fenêtres", esp)
verifier("ranger les fenêtres", ordres[-1][0] == "ranger")

# capacités
for phrase, mot in [("tu peux créer des pdf ?", "PDF"), ("peux-tu faire un zip ?", "zip"), ("tu sais gérer le wifi ?", "Wi-Fi"),
                    ("tu peux créer un site complet ?", "trois fichiers")]:
    r, f = commandes.traiter(phrase, Espion())
    verifier("capacité : " + phrase, r is not None and r.startswith("Oui") and mot in r and not f)

# documents Word / PDF, script, site, zip
for phrase, nom_attendu, signature in [("crée un fichier word sur la mer", ".docx", b"PK"), ("crée un pdf sur la mer", ".pdf", b"%PDF"),
                                       ("crée un script python qui trie des nombres", ".py", None)]:
    avant = set(outils.DOSSIER_TRAVAIL.rglob("*"))
    r, fait = commandes.traiter(phrase, Espion())
    nouveaux = [p for p in set(outils.DOSSIER_TRAVAIL.rglob("*")) - avant if p.is_file()]
    verifier("création : " + phrase, fait and len(nouveaux) == 1 and nouveaux[0].suffix == nom_attendu
             and (signature is None or nouveaux[0].read_bytes().startswith(signature)))
avant = set(outils.DOSSIER_TRAVAIL.rglob("*"))
esp = Espion()
r, fait = commandes.traiter("crée un site pour une boutique de chaussures", esp)
nouveaux = [p.name for p in set(outils.DOSSIER_TRAVAIL.rglob("*")) - avant if p.is_file()]
verifier("site complet : 3 fichiers dans un dossier", fait and sorted(nouveaux) == ["index.html", "script.js", "style.css"] and esp.ouverts)
r, fait = commandes.traiter("crée un zip de mon travail", Espion())
verifier("zip créé", fait and any(p.suffix == ".zip" for p in outils.DOSSIER_TRAVAIL.rglob("*")))
verifier("zip refusé : rien", not commandes.traiter("crée un zip du projet", Espion(reponse=False))[1])

# Wi-Fi : connus / reconnexion (simulés)
actions._pause = lambda s: None
journal = []
actions.wifi_connus = lambda: ["MaBox", "Cafe"]
actions.wifi_lister = lambda: ["Voisin", "MaBox"]
actions.wifi_etat = lambda: {"connecte": True, "reseau": "MaBox", "signal": "80%"}
actions._lancer = lambda args: journal.append(args) or "ok"
actions.wifi_connecter = lambda nom: journal.append(("connecter", nom)) or "Connecté à " + nom + "."
r, f = commandes.traiter("quel sont les reseau wifi au quel je suis deja connecter", Espion())
verifier("Wi-Fi connus listés", "MaBox" in r and "Cafe" in r)
r, f = commandes.traiter("déconnecte et reconnecte le wifi", Espion())
verifier("reconnexion : coupe puis revient sur le même réseau", f and ("connecter", "MaBox") in journal and any("disconnect" in a for a in journal if isinstance(a, list)))
journal.clear()
actions.wifi_etat = lambda: {"connecte": False, "reseau": None, "signal": None}
lignes, agi = commandes.reveil(datetime(2026, 10, 19, 8, 0), wifi_auto=True)
verifier("réveil : salue, se reconnecte à un réseau connu", lignes[0].startswith("Bonjour") and agi and ("connecter", "MaBox") in journal)
journal.clear()
lignes, agi = commandes.reveil(datetime(2026, 10, 19, 20, 0), wifi_auto=False)
verifier("réveil sans reconnexion auto : n'agit pas", lignes[0].startswith("Bonsoir") and not agi and not journal)
actions.wifi_connus = lambda: []
actions.wifi_lister = lambda: []
r, _ = commandes.traiter("connecte-toi au wifi", Espion())
verifier("aucun réseau connu : message clair, pas de plantage", "Aucun réseau" in r)

# routines
routines.FICHIER = Path(tempfile.mkdtemp()) / "routines.json"
r, f = commandes.traiter("crée une routine matin : ouvre la calculatrice, range mes fichiers", Espion())
verifier("routine créée", f and "matin" in routines.lister())
r, _ = commandes.traiter("liste mes routines", Espion())
verifier("routines listées", "matin" in r)
r, f = commandes.traiter("crée une routine mauvaise : crée un fichier a.txt", Espion())
verifier("création de fichier interdite dans une routine", not f and "mauvaise" not in routines.lister())
lancees = []
outils.ouvrir_application = lambda nom: lancees.append(nom) or "ok"
esp = Espion()
r, f = commandes.traiter("lance la routine matin", esp)
verifier("routine lancée avec UNE seule confirmation", f and len(esp.questions) == 1 and lancees)
verifier("routine refusée : rien ne se lance", not commandes.traiter("lance la routine matin", Espion(reponse=False))[1])
commandes.traiter("supprime la routine matin", Espion())
verifier("routine supprimée", "matin" not in routines.lister())

# démarrage automatique
demarrage.dossier_demarrage = lambda: Path(tempfile.mkdtemp())
dossier_d = demarrage.dossier_demarrage()
demarrage.dossier_demarrage = lambda: dossier_d
r, f = commandes.traiter("lance-toi au démarrage du pc", Espion())
verifier("démarrage installé", f and demarrage.est_installe())
commandes.traiter("retire crix du démarrage", Espion())
verifier("démarrage retiré", not demarrage.est_installe())

# ---------------------------------------------------------------- salutation, projet actuel, internet, recopie fidèle
import web
try:
    web._telecharger("https://exemple.org/")
    refus = False
except web.WebErreur:
    refus = True
verifier("adresse hors liste blanche refusée", refus)
r, f = commandes.traiter("salut", Espion())
verifier("salutation donnée par le code", r.split()[0] in ("Bonjour", "Bonsoir", "Bon") and not f)
projets.fermer()
verifier("projet actuel : aucun", "Aucun projet" in commandes.traiter("quel est le nom du projet ouvert ?", Espion())[0])
commandes.traiter("crée un projet cyber sécurité", Espion())
verifier("projet actuel : nom donné", "cyber" in commandes.traiter("quel est le nom du projet ouvert ?", Espion())[0])
projets.fermer()

HTML_DDG = ('<div class="result results_links"><h2><a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexemple.org%2Fbtc&rut=x">Prix du <b>Bitcoin</b></a></h2>'
            '<a class="result__snippet" href="x">Le bitcoin vaut <b>60000</b> dollars.</a></div>')
verifier("analyse des résultats de recherche", web.analyser_resultats(HTML_DDG) == [{"titre": "Prix du Bitcoin", "lien": "https://exemple.org/btc", "extrait": "Le bitcoin vaut 60000 dollars."}])
actions.internet_disponible = lambda: False
r, f = commandes.traiter("cherche sur internet le prix du bitcoin", Espion())
verifier("hors ligne : échec propre, sans plantage", "Pas de connexion" in r and "hors ligne" in r and not f)
verifier("hors ligne : réponse claire à « tu peux t\'actualiser ? »", commandes.traiter("est-ce que tu peux t\'actualiser sur internet ?", Espion())[0].startswith("Non"))
actions.internet_disponible = lambda: True
web._telecharger = lambda url: HTML_DDG if "duckduckgo" in url else "<rss><channel><item><title>Titre un</title><source>Le Monde</source><link>https://x</link></item></channel></rss>"
r, f = commandes.traiter("cherche sur internet le prix du bitcoin", Espion())
verifier("recherche : fiche + noms de sources, sans lien brut", "Sources : " in r and "Exemple" in r and "https://" not in r)
r, f = commandes.traiter("donne-moi les actualités", Espion())
verifier("actualités listées", "Titre un" in r and "Le Monde" in r)
reglages_lire = reglages.lire
reglages.lire = lambda: {**reglages_lire(), "web": False}
verifier("réglage web=false : tout coupé", "désactivés" in commandes.traiter("cherche sur internet les volcans", Espion())[0])
reglages.lire = reglages_lire

verifier("minuit : « Bonsoir », pas « Bonjour »", commandes.salutation(datetime(2026, 10, 20, 0, 33)) == "Bonsoir"
         and commandes.salutation(datetime(2026, 10, 20, 8, 0)) == "Bonjour" and commandes.salutation(datetime(2026, 10, 20, 14, 0)) == "Bon après-midi")
actions.wifi_etat = lambda: {"connecte": True, "reseau": "Redmi", "signal": "70%"}
lignes, _ = commandes.reveil(datetime(2026, 10, 20, 0, 33), wifi_auto=False)
verifier("réveil : titres d'actualité quand internet est là", "Actualités du moment :" in lignes and any("Titre un" in l for l in lignes))
actions.internet_disponible = lambda: False
lignes, _ = commandes.reveil(datetime(2026, 10, 20, 9, 0), wifi_auto=False)
verifier("réveil hors ligne : aucune actualité, pas de plantage", not any("Actualités" in l for l in lignes))
actions.internet_disponible = lambda: True

# ---------------------------------------------------------------- images et exemples liés à une recherche
import json as _json
WIKI = _json.dumps({"query": {"pages": [
    {"title": "Volcan", "index": 1, "extract": "Un volcan est une montagne.", "thumbnail": {"source": "https://upload.wikimedia.org/a/volcan.jpg"}},
    {"title": "Sans image", "index": 2, "extract": "x"}]}})
COMMONS = _json.dumps({"query": {"pages": [{"title": "Fichier:Etna.jpg", "index": 1, "imageinfo": [{"thumburl": "https://upload.wikimedia.org/b/etna.jpg",
    "descriptionurl": "https://commons.wikimedia.org/wiki/File:Etna.jpg", "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"}, "ObjectName": {"value": "Etna"}}}]}]}})
ancien_tel = web._telecharger
vrai_octets = web._octets
try:
    vrai_octets("https://evil.example/x.jpg"); refus_img = False
except web.WebErreur:
    refus_img = True
verifier("téléchargement d'image : hôte hors liste blanche refusé", refus_img)
# secours de recherche : DuckDuckGo bloqué (captcha) -> Bing RSS ; tout vide -> message sans « hors ligne »
RSS = "<rss><channel><item><title>Slime, l'anime</title><link>https://exemple.org/slime</link><description>Un anime isekai.</description></item></channel></rss>"
actions.internet_disponible = lambda: True
web._telecharger = lambda url: ("<html>anomaly captcha</html>" if "duckduckgo" in url else RSS)
verifier("recherche : DuckDuckGo bloqué -> Bing en secours", web.rechercher("slime anime")[0]["lien"] == "https://exemple.org/slime")
web._telecharger = lambda url: "<html>captcha</html>" if "duckduckgo" in url else "<rss><channel></channel></rss>"
try:
    web.rechercher("zzz"); msg = ""
except web.AucunResultat as e:
    msg = str(e)
verifier("recherche : moteurs bloqués -> message précis (pas « hors ligne »)", "blocage" in msg)
web._telecharger = lambda url: "<html></html>" if "duckduckgo" in url else "<rss><channel></channel></rss>"
r, f = commandes.traiter("cherche sur internet zzz introuvable", Espion())
verifier("aucun résultat : pas de faux « hors ligne »", "aucun résultat" in r and "hors ligne" not in r)
web._telecharger = ancien_tel
web._telecharger = lambda url: (WIKI if "wikipedia" in url else COMMONS if "commons" in url else HTML_DDG)
web._octets = lambda url: (b"\xff\xd8\xffFAKE", ".jpg")
galeries = []
esp = Espion(); esp.galerie = lambda titre, elements, sources=None: galeries.append((titre, elements))
r, f = commandes.traiter("montre-moi des images de volcans", esp)
verifier("images : galerie envoyée avec sources", galeries and len(galeries[0][1]) == 2 and galeries[0][1][0]["titre"] == "Volcan"
         and galeries[0][1][1]["licence"] == "CC BY-SA 4.0" and "2 image" in r)
verifier("miniatures enregistrées dans _web", len(list((outils.DOSSIER_TRAVAIL / "_web").glob("*.jpg"))) == 2)
galeries.clear()
esp = Espion(); esp.galerie = lambda titre, elements, sources=None: galeries.append(elements)
r, f = commandes.traiter("cherche sur internet le prix du bitcoin", esp)
verifier("une recherche affiche aussi des images liées", "Sources : " in r and galeries)
web._telecharger = lambda url: (_ for _ in ()).throw(web.WebErreur("Pas de connexion internet pour l'instant."))
galeries.clear()
r, f = commandes.traiter("montre-moi des images de volcans", esp)
verifier("images hors ligne : message clair, pas de plantage", "Pas de connexion" in r and not galeries)
web._telecharger = ancien_tel

# ---------------------------------------------------------------- plusieurs ordres, recherche pertinente
lancees.clear()
esp = Espion()
r, f = commandes.traiter("ouvre la calculatrice et le bloc-notes", esp)
verifier("deux applications d'une phrase : UNE confirmation, deux lancements", f and len(esp.questions) == 1 and len(lancees) == 2)
lancees.clear()
esp = Espion()
r, f = commandes.traiter("ouvre la calculatrice puis range mes fichiers, crée une page web pour une boutique", esp)
verifier("trois ordres enchaînés avec un seul accord", f and len(esp.questions) == 1 and lancees == ["calculatrice"] and "3 ordres" in r)
verifier("refus global : rien ne s'exécute", not commandes.traiter("ouvre la calculatrice et le bloc-notes", Espion(reponse=False))[1])
verifier("une routine n'est jamais découpée", intentions.decouper("crée une routine matin : ouvre la calculatrice, range mes fichiers") == [])
verifier("une recherche avec « et » n'est pas découpée", intentions.decouper("cherche sur internet le prix du bitcoin et du pétrole") == [])
verifier("question sur la capacité de rechercher : réponse, pas de recherche",
         commandes.traiter("tu ne peux faire des recherche sur le internet ?", Espion())[0].startswith("Oui, quand le Wi-Fi"))
# pertinence des résultats
bruit = [{"titre": "XNXX.COM", "lien": "https://www.xnxx.com/", "extrait": "porn"}, {"titre": "Google Traduction", "lien": "https://translate.google.com/", "extrait": "traduire"},
         {"titre": "Prix du Bitcoin en direct", "lien": "https://exemple.org/btc", "extrait": "cours du bitcoin"}]
verifier("contenu adulte écarté", not web._pertinent(bruit[0], "le prix du bitcoin"))
verifier("résultat hors sujet écarté", not web._pertinent(bruit[1], "le vieux negre et la medaille"))
verifier("résultat pertinent gardé", web._pertinent(bruit[2], "le prix du bitcoin"))
WIKI_TXT = _json.dumps({"query": {"pages": [{"title": "Le Vieux Nègre et la Médaille", "index": 1, "extract": "Roman de Ferdinand Oyono publié en 1956."}]}})
actions.internet_disponible = lambda: True
web._telecharger = lambda url: WIKI_TXT if "wikipedia" in url else ("<html>captcha</html>" if "duckduckgo" in url else "<rss><channel></channel></rss>")
res = web.rechercher('oeuvre litteraire "le vieux negre et le medaille"')
verifier("recherche : Wikipédia retrouve l'œuvre même avec une faute", res and "Vieux Nègre" in res[0]["titre"] and "Oyono" in res[0]["extrait"])
web._telecharger = lambda url: _json.dumps({"query": {"pages": [{"title": "Ligue 1", "index": 1, "extract": "Les matchs de la semaine de Ligue 1."}]}}) if "wikipedia" in url else "<html></html>"
r, f = commandes.traiter("quelles sont les match qui ont joué cette semaine", Espion())
verifier("question d'actualité : recherche automatique", r is not None and r.startswith("Ligue 1") and "Sources : " in r)
web._telecharger = lambda url: (_ for _ in ()).throw(web.WebErreur("Pas de connexion internet pour l'instant."))
r, f = commandes.traiter("quelles sont les match qui ont joué cette semaine", Espion())
verifier("question d'actualité sans internet : le modèle répond comme avant", r is None)
web._telecharger = ancien_tel

web._telecharger = lambda url: "<html></html>" if "duckduckgo" in url else ("{}" if "wikipedia" in url or "commons" in url else "<rss><channel></channel></rss>")
commandes.traiter("recherche les images de zzz", Espion())
r, f = commandes.traiter("pourquoi ?", Espion())
verifier("« pourquoi ? » après un échec : vraie raison, pas une fausse incapacité", r is not None and "n'est pas une limite" in r)
web._telecharger = ancien_tel

# recopie fidèle d'un fichier joint
src = Path(tempfile.mkdtemp()) / "cyfeanime.html"; src.write_text("<html>ÉÀ identique</html>", encoding="utf-8")
verifier("sans fichier joint : demande de le joindre", "Joins" in commandes.traiter("est tu capable de créer cette page à l\'identique ?", Espion())[0])
esp = Espion(); esp.fichier_recent = lambda: src
r, f = commandes.traiter("est tu capable de créer cette page à l\'identique ? sans erreur", esp)
copie = outils.DOSSIER_TRAVAIL / "cyfeanime-copie.html"
verifier("copie exacte octet pour octet", f and copie.exists() and copie.read_bytes() == src.read_bytes())

# ---------------------------------------------------------------- création d'images (modèle simulé)
import images
from PIL import Image
r, f = commandes.traiter("crée une image d'un chat astronaute", Espion())
verifier("modules d'images absents : explication claire, rien ne plante", (images.pret() is None) or ("pip install" in r and not f))
images.pret = lambda: None
images.generer = lambda description: Image.new("RGB", (64, 64), (200, 30, 30))
cerveau.prompt_image = lambda demande: "a cat astronaut, studio light"
esp = Espion()
r, f = commandes.traiter("crée une image d'un chat astronaute", esp)
png = next(outils.DOSSIER_TRAVAIL.glob("image-*.png"), None)
verifier("image créée et ouverte à l'écran", f and png is not None and png.read_bytes()[:4] == b"\x89PNG" and esp.ouverts and esp.ouverts[-1].endswith(".png"))
verifier("demande refusée pour contenu sexuel", commandes.traiter("génère une image porno", Espion())[0] == "Je ne crée pas ce type d'image.")
verifier("refus de confirmation : aucune image", not commandes.traiter("dessine un dragon", Espion(reponse=False))[1] and len(list(outils.DOSSIER_TRAVAIL.glob("image-*.png"))) == 1)
verifier("capacité images : oui", commandes.traiter("tu peux créer des images ?", Espion())[0].startswith("Oui, je crée des images"))

# ---------------------------------------------------------------- garde anti-mensonge et nettoyage
rien = corriger.MESSAGE_RIEN_FAIT
for faux_texte in ['Voici le contenu du fichier "index.htm" :\n```\n<html>\n```', "Le fichier fichier.html est maintenant créé.",
                   "J'ai créé le fichier pour toi.", "Voici la calculatrice :", "Voici l'invite à ouvrir la calculatrice"]:
    verifier("faux « action faite » remplacé : " + faux_texte[:35], corriger.nettoyer_reponse(faux_texte) == rien)
verifier("action réelle : le message est conservé", corriger.nettoyer_reponse("J'ai créé le fichier.", action_faite=True) == "J'ai créé le fichier.")
verifier("JSON d'outil retiré", "creer_fichier" not in corriger.nettoyer_reponse('Bien sûr. {"name": "creer_fichier", "arguments": {"nom_fichier": "a.txt"}}'))
verifier("fautes courantes corrigées", corriger.nettoyer_reponse("sa va bien, je peut t'aider") == "Ça va bien, je peux t'aider")
verifier("une explication normale n'est pas bloquée", corriger.nettoyer_reponse("Un fichier est un conteneur de données.") == "Un fichier est un conteneur de données.")

# ---------------------------------------------------------------- le modèle ne reçoit aucun outil et connaît l'heure
verifier("demander_ia : réponse simple, sans outil", cerveau.demander_ia([{"role": "user", "content": "salut"}]) == "Bonjour.")

print("\nTout est bon !" if erreurs == 0 else "\n" + str(erreurs) + " test(s) en échec.")
