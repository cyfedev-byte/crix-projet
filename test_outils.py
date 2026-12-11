"""
Test des outils de Crix, SANS Ollama ni micro :
    python test_outils.py

On simule un faux Ollama pour vérifier que toute la chaîne fonctionne :
modèle -> demande d'outil -> confirmation -> exécution -> réponse finale.
Les fichiers de test sont créés dans un dossier temporaire, jamais dans ton espace de travail.
"""

import json
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import cerveau
import outils

outils.DOSSIER_TRAVAIL = Path(tempfile.mkdtemp()) / "espace_de_travail"


# --- Un faux Ollama : selon la question, il demande un outil ou répond directement ---

class FauxOllama(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # pas de bruit dans la console

    def do_POST(self):
        corps = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        messages = corps["messages"]
        dernier = messages[-1]

        if dernier["role"] == "tool":  # 2e passage : formuler la réponse finale
            lignes = [{"message": {"content": "Résultat : " + dernier["content"]}, "done": False},
                      {"message": {"content": ""}, "done": True}]
        else:
            question = dernier["content"].lower()
            appel = None
            if "heure" in question:
                appel = {"function": {"name": "heure_actuelle", "arguments": {}}}
            elif "fichier" in question:
                appel = {"function": {"name": "creer_fichier",
                                      "arguments": {"nom_fichier": "notes.txt", "contenu": "salut"}}}
            elif "evil" in question:
                appel = {"function": {"name": "creer_fichier",
                                      "arguments": {"nom_fichier": "../evil.txt", "contenu": "x"}}}
            if appel:
                lignes = [{"message": {"content": "", "tool_calls": [appel]}, "done": False},
                          {"message": {"content": ""}, "done": True}]
            else:
                lignes = [{"message": {"content": "Bonjour !"}, "done": False},
                          {"message": {"content": ""}, "done": True}]

        self.send_response(200)
        self.end_headers()
        for ligne in lignes:
            self.wfile.write((json.dumps(ligne) + "\n").encode("utf-8"))


serveur = HTTPServer(("127.0.0.1", 0), FauxOllama)
threading.Thread(target=serveur.serve_forever, daemon=True).start()
cerveau.URL_OLLAMA = "http://127.0.0.1:%d/api/chat" % serveur.server_port


def poser(question, reponse_confirmation):
    questions_posees = []

    def confirmer(q):
        questions_posees.append(q)
        return reponse_confirmation

    texte = cerveau.demander_ia([{"role": "user", "content": question}], confirmer=confirmer)
    return texte, questions_posees


erreurs = 0


def verifier(nom, condition):
    global erreurs
    print(("[OK]    " if condition else "[ÉCHEC] ") + nom)
    if not condition:
        erreurs += 1


texte, q = poser("Salut", True)
verifier("discussion normale : réponse directe, aucune confirmation", texte == "Bonjour !" and q == [])

texte, q = poser("Quelle heure est-il ?", True)
verifier("outil heure_actuelle appelé sans confirmation", "il est" in texte and q == [])

texte, q = poser("Crée un fichier", True)
verifier("création de fichier : confirmation demandée", len(q) == 1 and "notes.txt" in q[0])
verifier("création de fichier : fichier bien créé", (outils.DOSSIER_TRAVAIL / "notes.txt").exists())

texte, q = poser("Crée un fichier", True)
verifier("fichier existant : jamais écrasé", "existe déjà" in texte)

outils.DOSSIER_TRAVAIL.joinpath("notes.txt").unlink()
texte, q = poser("Crée un fichier", False)
verifier("confirmation refusée : rien n'est créé",
         "refusé" in texte and not (outils.DOSSIER_TRAVAIL / "notes.txt").exists())

texte, q = poser("evil", True)
verifier("chemin dangereux (../) refusé", "refusé" in texte or "en dehors" in texte)

verifier("application non listée refusée",
         "non autorisée" in outils.executer("ouvrir_application", {"nom_application": "cmd"}, lambda q: True))

verifier("« Calculator » est reconnu comme la calculatrice",
         "calc.exe" in outils.executer("ouvrir_application", {"nom_application": "Calculator"}, lambda q: True)
         or "ouvert" in outils.executer("ouvrir_application", {"nom_application": "Calculator"}, lambda q: True))

verifier("outil inconnu : pas de plantage", "n'existe pas" in outils.executer("pirate", {}))

print("\nTout est bon !" if erreurs == 0 else "\n" + str(erreurs) + " test(s) en échec.")
