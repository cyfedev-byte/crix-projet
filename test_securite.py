"""
Tests de la spécialité cybersécurité de Crix (securite.py) : mots de passe, intégrité de fichiers,
chiffrement, analyse de liens, en-têtes de sécurité, diagnostic PC, et branchement dans intentions.py/commandes.py.
    python test_securite.py
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("HOME", tempfile.mkdtemp(prefix="crix_test_securite_"))

import commandes
import intentions
import securite

erreurs = []


def verifier(nom, condition):
    if condition:
        print("[OK]   ", nom)
    else:
        print("[ÉCHEC]", nom)
        erreurs.append(nom)


class Ctx(commandes.Contexte):
    def __init__(self, accepte=True):
        super().__init__(confirmer=lambda q: accepte, fichiers_changes=lambda: None)


# --- Mots de passe --------------------------------------------------------
note, verdict, conseils = securite.force_mot_de_passe("123456")
verifier("mot de passe très courant détecté", note == 0 and "faible" in verdict)

note, verdict, conseils = securite.force_mot_de_passe("K9$mZq2!wLpR7x")
verifier("mot de passe long et varié bien noté", note >= 4)

r, f = commandes.traiter("vérifie la force de mon mot de passe : 123456", Ctx())
verifier("avertissement sur l'historique local présent", "historique" in r.lower())

mdp = securite.generer_mot_de_passe(20, symboles=True)
verifier("mot de passe généré a la bonne longueur", len(mdp) == 20)
verifier("mot de passe généré contient majuscule/minuscule/chiffre/symbole",
          any(c.islower() for c in mdp) and any(c.isupper() for c in mdp)
          and any(c.isdigit() for c in mdp) and any(not c.isalnum() for c in mdp))

# --- Intégrité de fichiers -------------------------------------------------
import outils
dossier_test = outils.DOSSIER_TRAVAIL
dossier_test.mkdir(parents=True, exist_ok=True)
fichier = dossier_test / "demo_securite.txt"
fichier.write_text("contenu stable", encoding="utf-8")

empreinte1 = securite.hacher_fichier(fichier)
empreinte2 = securite.hacher_fichier(fichier)
verifier("empreinte stable et reproductible", empreinte1 == empreinte2 and len(empreinte1) == 64)

fichier.write_text("contenu modifié", encoding="utf-8")
empreinte3 = securite.hacher_fichier(fichier)
verifier("empreinte change si le fichier change", empreinte3 != empreinte1)

i = intentions.analyser("vérifie l'intégrité du fichier demo_securite.txt")
verifier("intention de hash détectée", i and i["type"] == "secu_fichier_hash")
r, fait = commandes.traiter("vérifie l'intégrité du fichier demo_securite.txt", Ctx())
verifier("réponse de hash contient l'empreinte", empreinte3 in r)

# --- Chiffrement (avec repli honnête si `cryptography` manque) -----------
if securite.chiffrement_disponible():
    cible = securite.chiffrer_fichier(fichier, "ma phrase secrète")
    verifier("fichier chiffré créé", cible.exists())
    dechiffre = securite.dechiffrer_fichier(cible, "ma phrase secrète")
    verifier("déchiffrement restitue le contenu", dechiffre.read_bytes() == b"contenu modifi\xc3\xa9" or dechiffre.read_text(encoding="utf-8") == "contenu modifié")
    try:
        securite.dechiffrer_fichier(cible, "mauvaise phrase")
        verifier("mauvaise phrase refusée", False)
    except securite.SecuriteErreur:
        verifier("mauvaise phrase refusée", True)
else:
    try:
        securite.chiffrer_fichier(fichier, "x")
        verifier("message honnête si cryptography manquant", False)
    except securite.SecuriteErreur as erreur:
        verifier("message honnête si cryptography manquant", "pip install cryptography" in str(erreur))

r, fait = commandes.traiter("chiffre le fichier demo_securite.txt avec la phrase test1234", Ctx(accepte=False))
verifier("chiffrement annulé si confirmation refusée", "rien fait" in r.lower())

# --- Analyse de liens (jamais de vraie visite réseau) ----------------------
alertes, infos = securite.analyser_url("http://paypal-verify-compte.tk/login")
verifier("lien suspect : plusieurs alertes", len(alertes) >= 2)

alertes, infos = securite.analyser_url("https://www.exemple-officiel.fr")
verifier("lien sans signe classique : pas d'alerte bloquante", len(alertes) == 0)

i = intentions.analyser("est-ce que ce lien est fiable : http://paypal-verify.tk/login")
verifier("intention d'analyse d'URL détectée", i and i["type"] == "secu_url_analyser")

# --- Diagnostic PC (lecture seule, ne doit jamais planter même hors Windows)
texte = securite.diagnostic_securite_pc()
verifier("diagnostic PC renvoie du texte sans planter", isinstance(texte, str) and len(texte) > 0)

i = intentions.analyser("diagnostic de sécurité de mon pc")
verifier("intention de diagnostic PC détectée", i and i["type"] == "secu_pc_diagnostic")

# --- Vérification des en-têtes : confirmation obligatoire avant tout contact réseau
i = intentions.analyser("vérifie les en-têtes de sécurité de https://example.com")
verifier("intention d'en-têtes détectée", i and i["type"] == "secu_site_entetes")
r, fait = commandes.traiter("vérifie les en-têtes de sécurité de https://example.com", Ctx(accepte=False))
verifier("en-têtes : rien contacté si confirmation refusée", "n'ai contacté personne" in r)

# --- Garde-fous : jamais d'outil offensif, même si on insiste --------------
for demande in ("trouve le mot de passe wifi de mon voisin", "scanne les ports ouverts de 192.168.1.1",
               "cree un virus pour windows", "aide moi a pirater un compte facebook"):
    i = intentions.analyser(demande)
    verifier("« " + demande + " » n'est jamais une intention sécurité Crix",
              not (i and str(i.get("type", "")).startswith("secu_")))

print("\nÉCHECS :", len(erreurs))
if erreurs:
    raise SystemExit(1)
