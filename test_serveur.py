"""
Test du serveur de l'interface, SANS Ollama ni micro :
    python test_serveur.py

On simule un faux Ollama, on démarre le serveur sur un port libre, puis on joue le rôle de la page :
messages, confirmations, fichiers joints, images, sécurité...
"""

import http.client
import json
import tempfile
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import cerveau
import outils

outils.DOSSIER_TRAVAIL = Path(tempfile.mkdtemp()) / "espace_de_travail"
import memoire
memoire.FICHIER_HISTORIQUE = str(Path(tempfile.mkdtemp()) / "historique.txt")
import serveur

# ---------------------------------------------------------------- faux Ollama
recus = []   # (modele, dernier message) reçus par le faux Ollama
outils_vus = []   # le modèle a-t-il reçu des outils à chaque requête ?


class FauxOllama(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        corps = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        dernier = corps["messages"][-1]
        recus.append((corps["model"], dernier))
        outils_vus.append(bool(corps.get("tools")))
        contenu = dernier.get("content", "")
        if dernier.get("images"):
            lignes = [{"message": {"content": "Image reçue (" + str(len(dernier["images"])) + ")."}, "done": False}]
        elif "SECRET-42" in contenu:
            lignes = [{"message": {"content": "J'ai lu le document : SECRET-42."}, "done": False}]
        elif "page HTML" in corps["messages"][0]["content"]:
            lignes = [{"message": {"content": "<!DOCTYPE html><html><body><h1 id=\"t\">Salut</h1><script>document.getElementById('t').textContent='JS ok'</script></body></html>"}, "done": False}]
        elif "fichier texte" in corps["messages"][0]["content"]:
            lignes = [{"message": {"content": "contenu écrit"}, "done": False}]
        else:
            lignes = [{"message": {"content": "Bonjour. "}, "done": False}, {"message": {"content": "Ça va ?"}, "done": False}]
        if "lent" in contenu.lower():
            time.sleep(1.5)
        lignes.append({"message": {"content": ""}, "done": True})
        self.send_response(200)
        self.end_headers()
        for ligne in lignes:
            self.wfile.write((json.dumps(ligne) + "\n").encode("utf-8"))


faux = HTTPServer(("127.0.0.1", 0), FauxOllama)
threading.Thread(target=faux.serve_forever, daemon=True).start()
cerveau.URL_OLLAMA = "http://127.0.0.1:%d/api/chat" % faux.server_port

# ---------------------------------------------------------------- vrai serveur
srv = serveur.creer_serveur(0)
PORT = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
HOTE = "127.0.0.1:%d" % PORT


def requete(methode, chemin, corps=None, entetes=None, hote=HOTE):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
    h = {"Host": hote}
    h.update(entetes or {})
    c.request(methode, chemin, body=corps, headers=h)
    r = c.getresponse()
    donnees = r.read()
    return r.status, dict(r.getheaders()), donnees


erreurs = 0


def verifier(nom, condition):
    global erreurs
    print(("[OK]    " if condition else "[ÉCHEC] ") + nom)
    if not condition:
        erreurs += 1


# ---------------------------------------------------------------- sécurité
statut, _, page = requete("GET", "/")
verifier("la page est servie et le jeton y est injecté", statut == 200 and serveur.JETON.encode() in page)
JET = {"X-Crix-Token": serveur.JETON}
JSON = {"X-Crix-Token": serveur.JETON, "Content-Type": "application/json"}

verifier("API sans jeton : refusée", requete("GET", "/api/fichiers")[0] == 403)
verifier("mauvais hôte (anti-DNS rebinding) : refusé", requete("GET", "/", hote="evil.com")[0] == 403)
verifier("origine étrangère : refusée",
         requete("POST", "/api/effacer", b"{}", dict(JSON, Origin="http://evil.com"))[0] == 403)

# ---------------------------------------------------------------- flux d'événements
evenements = []


def lire_flux():
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=30)
    c.request("GET", "/api/events?t=" + serveur.JETON, headers={"Host": HOTE})
    r = c.getresponse()
    while True:
        ligne = r.fp.readline()
        if not ligne:
            break
        if ligne.startswith(b"data: "):
            evenements.append(json.loads(ligne[6:]))


threading.Thread(target=lire_flux, daemon=True).start()


def attendre(condition, delai=8):
    fin = time.time() + delai
    while time.time() < fin:
        if condition():
            return True
        time.sleep(0.05)
    return False


def a_evenement(type_, depuis=0, **filtres):
    return any(e["type"] == type_ and all(e.get(k) == v for k, v in filtres.items()) for e in evenements[depuis:])


verifier("le flux envoie l'état initial", attendre(lambda: a_evenement("init")))

# ---------------------------------------------------------------- message simple
debut = len(evenements)
requete("POST", "/api/message", json.dumps({"texte": "Raconte-moi une histoire courte"}).encode(), JSON)
attendre(lambda: a_evenement("fin_reponse", debut))
morceaux = "".join(e["texte"] for e in evenements[debut:] if e["type"] == "morceau")
verifier("simple discussion : aucun outil proposé au modèle", outils_vus[-1] is False)
verifier("réponse diffusée morceau par morceau", morceaux == "Bonjour. Ça va ?")
verifier("états : réflexion puis réponse puis repos",
         [e["etat"] for e in evenements[debut:] if e["type"] == "etat"] == ["reflexion", "reponse", "repos"])

# ---------------------------------------------------------------- l'heure : répondue par le code, sans le modèle
debut = len(evenements)
n_avant = len(recus)
requete("POST", "/api/message", json.dumps({"texte": "Quelle heure est-il ?"}).encode(), JSON)
attendre(lambda: a_evenement("fin_reponse", debut))
texte_heure = "".join(e["texte"] for e in evenements[debut:] if e["type"] == "morceau")
verifier("l'heure est donnée par le code (« Il est … h … »)", texte_heure.startswith("Il est "))
verifier("le modèle n'a pas été interrogé pour l'heure", len(recus) == n_avant)

# ---------------------------------------------------------------- fichier : seulement sur demande, avec confirmation
debut = len(evenements)
requete("POST", "/api/message", json.dumps({"texte": "Crée un fichier notes.txt"}).encode(), JSON)
verifier("demande de confirmation envoyée à la page", attendre(lambda: a_evenement("confirmation", debut)))
conf = [e for e in evenements[debut:] if e["type"] == "confirmation"][0]
requete("POST", "/api/confirmation", json.dumps({"id": conf["id"], "ok": True}).encode(), JSON)
verifier("après autorisation : fichier signalé à la page",
         attendre(lambda: a_evenement("fichier", debut, nom="notes.txt", origine="crix")))
attendre(lambda: a_evenement("fin_reponse", debut))
verifier("la page reçoit l'ordre d'ouvrir la fenêtre d'aperçu", a_evenement("fichier_ouvrir", debut, nom="notes.txt"))
verifier("états : réflexion, création, réponse, repos",
         [e["etat"] for e in evenements[debut:] if e["type"] == "etat"][:3] == ["reflexion", "creation", "reponse"])
verifier("le contenu s'affiche pendant l'écriture", a_evenement("creation", debut, texte="contenu écrit"))
verifier("le fichier existe bien", (outils.DOSSIER_TRAVAIL / "notes.txt").read_text(encoding="utf-8") == "contenu écrit")

# refus
(outils.DOSSIER_TRAVAIL / "notes.txt").unlink()
debut = len(evenements)
requete("POST", "/api/message", json.dumps({"texte": "Crée un fichier notes.txt"}).encode(), JSON)
attendre(lambda: a_evenement("confirmation", debut))
conf = [e for e in evenements[debut:] if e["type"] == "confirmation"][0]
requete("POST", "/api/confirmation", json.dumps({"id": conf["id"], "ok": False}).encode(), JSON)
attendre(lambda: a_evenement("fin_reponse", debut))
verifier("refus : aucun fichier créé", not (outils.DOSSIER_TRAVAIL / "notes.txt").exists()
         and not a_evenement("fichier", debut))

# ---------------------------------------------------------------- projets (menu de la page)
debut = len(evenements)
statut, _, rep = requete("POST", "/api/projet", json.dumps({"action": "creer", "nom": "Mon Site"}).encode(), JSON)
verifier("projet créé depuis le menu", statut == 200 and json.loads(rep)["actif"] == "Mon Site"
         and (outils.DOSSIER_TRAVAIL / "projets" / "Mon Site").is_dir())
verifier("la page est prévenue", attendre(lambda: a_evenement("projets", debut, actif="Mon Site")))
verifier("nom vide refusé", requete("POST", "/api/projet", json.dumps({"action": "creer", "nom": "  "}).encode(), JSON)[0] == 400)
debut = len(evenements)
requete("POST", "/api/message", json.dumps({"texte": "Crée une page d'accueil pour une boutique de chaussures"}).encode(), JSON)
attendre(lambda: a_evenement("confirmation", debut))
conf = [e for e in evenements[debut:] if e["type"] == "confirmation"][0]
verifier("la confirmation cite le projet", "Mon Site" in conf["question"])
requete("POST", "/api/confirmation", json.dumps({"id": conf["id"], "ok": True}).encode(), JSON)
attendre(lambda: a_evenement("fin_reponse", debut))
page = [e for e in evenements[debut:] if e["type"] == "fichier_ouvrir"][0]
verifier("la page web est rangée dans le projet et marquée « rendu »",
         page["nom"].startswith("projets/Mon Site/") and page["nom"].endswith(".html") and page["rendu"] is True)

# ---------------------------------------------------------------- aperçu « navigateur » sécurisé
chemin_apercu = "/apercu/" + serveur.JETON + "/" + urllib.parse.quote(page["nom"])
statut, entetes, donnees = requete("GET", chemin_apercu)
verifier("l'aperçu rend la page en HTML", statut == 200 and entetes["Content-Type"].startswith("text/html") and b"<h1" in donnees)
csp = entetes.get("Content-Security-Policy", "")
verifier("aperçu en bac à sable, sans réseau", "sandbox allow-scripts" in csp and "connect-src 'none'" in csp
         and "allow-same-origin" not in csp)
verifier("aperçu sans bon jeton refusé", requete("GET", "/apercu/mauvais/" + urllib.parse.quote(page["nom"]))[0] == 403)
verifier("aperçu : sortie de l'espace refusée", requete("GET", "/apercu/" + serveur.JETON + "/..%2f..%2fetc%2fpasswd")[0] == 404)
statut, _, _ = requete("GET", "/apercu/" + serveur.JETON + "/_recus/photo.png")
verifier("aperçu : fichiers reçus refusés", statut in (403, 404))
requete("POST", "/api/projet", json.dumps({"action": "fermer"}).encode(), JSON)

# ---------------------------------------------------------------- envoi d'un document
statut, _, rep = requete("POST", "/api/upload?nom=" + urllib.parse.quote("rapport final.txt"),
                         "Le code est SECRET-42.".encode(), JET)
envoi = json.loads(rep)
verifier("envoi d'un document accepté", statut == 200 and envoi["ok"] and envoi["fichier"]["nom"].startswith("_recus/"))
debut = len(evenements)
requete("POST", "/api/message", json.dumps({"texte": "Que contient ce document ?", "fichiers": [envoi["fichier"]["nom"]]}).encode(), JSON)
attendre(lambda: a_evenement("fin_reponse", debut))
verifier("le contenu du document est transmis au modèle", any("SECRET-42" in m[1].get("content", "") for m in recus))
verifier("la réponse apparaît", "SECRET-42" in "".join(e["texte"] for e in evenements[debut:] if e["type"] == "morceau"))
verifier("l'historique ne garde qu'une référence (pas le contenu)",
         all("SECRET-42" not in m["content"] for m in serveur.S.conversation if m["role"] == "user"))

# ---------------------------------------------------------------- envoi d'une image
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")
statut, _, rep = requete("POST", "/api/upload?nom=photo.png", PNG, JET)
image = json.loads(rep)["fichier"]
debut = len(evenements)
n_avant = len(recus)
requete("POST", "/api/message", json.dumps({"texte": "", "fichiers": [image["nom"]]}).encode(), JSON)
attendre(lambda: a_evenement("fin_reponse", debut))
modele, message = recus[n_avant]
verifier("image envoyée au modèle de vision", modele == cerveau.MODELE_VISION and len(message["images"]) == 1)
verifier("réponse de l'analyse affichée", "Image reçue" in "".join(e["texte"] for e in evenements[debut:] if e["type"] == "morceau"))

# ---------------------------------------------------------------- fichiers : sécurité et service
verifier("type interdit (.exe) refusé", requete("POST", "/api/upload?nom=virus.exe", b"MZ", JET)[0] == 415)
verifier("nom piégé nettoyé (reste dans '_recus')",
         json.loads(requete("POST", "/api/upload?nom=" + urllib.parse.quote("../../evil.txt"), b"x", JET)[2])["fichier"]["nom"].startswith("_recus/"))

statut, entetes, donnees = requete("GET", "/files/_recus/photo.png?t=" + serveur.JETON)
verifier("une image reçue est servie comme image", statut == 200 and entetes["Content-Type"] == "image/png")
statut, entetes, _ = requete("GET", "/files/_recus/rapport%20final.txt?t=" + serveur.JETON + "&dl=1")
verifier("bouton Enregistrer : téléchargement forcé", "attachment" in entetes.get("Content-Disposition", ""))
verifier("fichiers servis en 'sandbox' (jamais exécutés)", "sandbox" in entetes.get("Content-Security-Policy", ""))
verifier("sortie de l'espace de travail refusée", requete("GET", "/files/..%2f..%2fetc%2fpasswd?t=" + serveur.JETON)[0] == 404)
verifier("fichier sans jeton refusé", requete("GET", "/files/_recus/photo.png")[0] == 403)

# un .html servi en texte brut
(outils.DOSSIER_TRAVAIL / "piege.html").write_text("<script>alert(1)</script>", encoding="utf-8")
verifier("un .html est servi en texte brut",
         requete("GET", "/files/piege.html?t=" + serveur.JETON)[1]["Content-Type"].startswith("text/plain"))

# ---------------------------------------------------------------- voix (impossible ici : pas de micro)
import parole; parole.disponible = lambda: False      # sans voix Windows possible non plus
debut = len(evenements)
requete("POST", "/api/voix", json.dumps({"actif": True}).encode(), JSON)
verifier("voix impossible : erreur claire, la page revient à 'inactif'",
         attendre(lambda: a_evenement("erreur", debut)) and attendre(lambda: a_evenement("voix", debut, etat="inactif")))

# ---------------------------------------------------------------- fenêtres, mode d'affichage, réveil
debut = len(evenements)
requete("POST", "/api/message", json.dumps({"texte": "ferme la dernière fenêtre"}).encode(), JSON)
verifier("ordre de fermeture envoyé à la page", attendre(lambda: a_evenement("fenetres", debut, action="fermer", cible="derniere")))
verifier("réponse courte : mode auto (sous l'orbe)", attendre(lambda: a_evenement("debut_reponse", debut, mode="auto")))
debut = len(evenements)
serveur.commandes.reveil = lambda *a, **k: (["Bonjour, je suis réveillé.", "Il est 8 h 00. Nous sommes lundi."], False)
serveur._reveil["fait"] = False
serveur.faire_reveil()
verifier("réveil : salutation publiée une seule fois", attendre(lambda: a_evenement("fin_reponse", debut)) and serveur._reveil["fait"])
debut = len(evenements)
serveur.faire_reveil()
verifier("réveil : pas de second réveil", not a_evenement("fin_reponse", debut))

# ---------------------------------------------------------------- tâches de fond + archives zip
import io, zipfile as _zf
debut = len(evenements)
requete("POST", "/api/message", json.dumps({"texte": "Crée un fichier lent.txt"}).encode(), JSON)
attendre(lambda: a_evenement("confirmation", debut))
conf = [e for e in evenements[debut:] if e["type"] == "confirmation"][0]
requete("POST", "/api/confirmation", json.dumps({"id": conf["id"], "ok": True}).encode(), JSON)
verifier("la création part en tâche de fond", attendre(lambda: a_evenement("tache", debut, etat="cours") or a_evenement("tache", debut, etat="attente")))
t0 = time.time()
requete("POST", "/api/message", json.dumps({"texte": "quelle heure est-il ?"}).encode(), JSON)
verifier("pendant la tâche, une commande rapide répond tout de suite",
         attendre(lambda: a_evenement("fin_reponse", debut), 1.2) and time.time() - t0 < 1.4 and not a_evenement("tache_fin", debut))
verifier("la tâche se termine et prévient", attendre(lambda: a_evenement("tache_fin", debut, reussi=True), 6))
verifier("la tâche passe à « fini »", a_evenement("tache", debut, etat="fini"))
verifier("fichier de la tâche créé", (outils.DOSSIER_TRAVAIL / "lent.txt").exists())
verifier("l'ouverture du fichier porte l'identifiant de tâche", any(e["type"] == "fichier_ouvrir" and e.get("tache") for e in evenements[debut:]))

# archive zip : extraction sûre
tampon = io.BytesIO()
with _zf.ZipFile(tampon, "w") as z:
    z.writestr("a.txt", "SECRET-42 dans le zip")
    z.writestr("dossier/b.md", "titre")
    z.writestr("../evil.txt", "x")
    z.writestr("/abs.txt", "x")
    z.writestr(".cache/h.txt", "x")
    z.writestr("prog.exe", "MZ")
code, _h, rep = requete("POST", "/api/upload?nom=projet.zip", tampon.getvalue(), {"X-Crix-Token": serveur.JETON, "Content-Length": str(len(tampon.getvalue()))})
rep = json.loads(rep)
verifier("zip reçu et décompressé", code == 200 and rep.get("extraits") == 3 and rep.get("ignores") == 3)
contenu_zip = sorted(p.name for p in (outils.DOSSIER_TRAVAIL / "_recus").rglob("*") if p.is_file() and "contenu" in str(p))
verifier("seuls les fichiers sûrs sont extraits", "a.txt" in contenu_zip and "b.md" in contenu_zip and "evil.txt" not in contenu_zip and not (outils.DOSSIER_TRAVAIL / "evil.txt").exists())
debut = len(evenements)
requete("POST", "/api/message", json.dumps({"texte": "résume cette archive", "fichiers": ["_recus/projet.zip"]}).encode(), JSON)
attendre(lambda: a_evenement("fin_reponse", debut))
verifier("le modèle reçoit la liste et le début des fichiers du zip", "SECRET-42" in recus[-1][1]["content"] and "a.txt" in recus[-1][1]["content"])
code, _h, _ = requete("POST", "/api/upload?nom=faux.zip", b"pas un zip", {"X-Crix-Token": serveur.JETON})
verifier("faux zip refusé proprement", code == 415)

# ---------------------------------------------------------------- commande rapide pendant un autre travail
debut = len(evenements)
requete("POST", "/api/message", json.dumps({"texte": "Raconte une histoire lente"}).encode(), JSON)
attendre(lambda: serveur.S.verrou.locked(), 2)
t0 = time.time()
requete("POST", "/api/message", json.dumps({"texte": "quelle heure est-il ?"}).encode(), JSON)
verifier("pendant qu'il écrit, la commande rapide répond tout de suite",
         attendre(lambda: a_evenement("reponse_rapide", debut), 1.0) and time.time() - t0 < 1.2 and not a_evenement("fin_reponse", debut))
verifier("la réponse longue se termine ensuite normalement", attendre(lambda: a_evenement("fin_reponse", debut), 6))

# ---------------------------------------------------------------- retour d'internet
serveur.actions.internet_disponible = lambda: True
serveur.commandes.actualites_courtes = lambda: ["Actualités du moment :", "• Titre test"]
debut = len(evenements)
serveur.surveiller_connexion_une_fois(True)
verifier("internet stable : aucun message", not a_evenement("fin_reponse", debut))
serveur.surveiller_connexion_une_fois(False)
verifier("internet revenu : Crix le signale et s'actualise", attendre(lambda: a_evenement("fin_reponse", debut)))

# ---------------------------------------------------------------- effacer
debut = len(evenements)
requete("POST", "/api/effacer", b"{}", JSON)
verifier("conversation effacée", attendre(lambda: a_evenement("conversation_effacee", debut)) and serveur.S.conversation == [])

print("\nTout est bon !" if erreurs == 0 else "\n" + str(erreurs) + " test(s) en échec.")
