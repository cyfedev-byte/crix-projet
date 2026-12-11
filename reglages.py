"""
Réglages de Crix, dans le fichier  Crix/reglages.json  de ton dossier utilisateur.
Tu peux le modifier avec le Bloc-notes ; les valeurs manquantes prennent la valeur par défaut.

  reveil          : Crix te salue au lancement et fait le point (heure, batterie, Wi-Fi, internet, cerveau)
  reveil_wifi     : au réveil, si le Wi-Fi est coupé, Crix essaie de se reconnecter à un réseau DÉJÀ connu
  reveil_voix     : au réveil, Crix active tout de suite le mode vocal et te salue à voix haute
  modele_code     : "auto" (défaut : qwen2.5-coder:3b s'il est installé, pour écrire le code) ou un nom précis, ou "aucun"
  modele_texte    : "auto" (défaut : gemma3:4b s'il est installé, sinon llama3.2) ou un nom précis, par exemple
                    "llama3.2" pour discuter plus vite. L'analyse d'images utilise TOUJOURS gemma3:4b.
  region_actus    : pays dont les actualités passent en premier (code à 2 lettres : "CM" Cameroun, puis l'Afrique, puis le monde)
  dossier_sauvegarde : dossier où copier aussi les sauvegardes (ex. "E:\\Sauvegardes" pour une clé USB) ; alertes_systeme : alertes batterie / disque
  image_modele    : modèle de création d'images (voir images.py) ; image_etapes : 1 = rapide, 2 à 4 = plus soigné
"""

import json
from pathlib import Path

FICHIER = Path.home() / "Crix" / "reglages.json"
PAR_DEFAUT = {"reveil": True, "reveil_wifi": True, "reveil_voix": False, "web": True, "reveil_actus": True, "surveillance_wifi": True, "modele_texte": "auto", "modele_code": "auto",
                "image_modele": "IDKiro/sdxs-512-dreamshaper", "image_etapes": 1, "region_actus": "CM", "dossier_sauvegarde": "", "alertes_systeme": True}


def lire():
    reglages = dict(PAR_DEFAUT)
    try:
        donnees = json.loads(Path(FICHIER).read_text(encoding="utf-8"))
        if isinstance(donnees, dict):
            for cle, defaut in PAR_DEFAUT.items():
                if isinstance(donnees.get(cle), type(defaut)):
                    reglages[cle] = donnees[cle]
    except (OSError, ValueError):
        pass
    return reglages


def ecrire(cle, valeur):
    """Change UN réglage dans reglages.json (le reste du fichier est conservé)."""
    if cle not in PAR_DEFAUT or not isinstance(valeur, type(PAR_DEFAUT[cle])):
        raise ValueError("Réglage inconnu ou valeur invalide : " + str(cle))
    try:
        donnees = json.loads(Path(FICHIER).read_text(encoding="utf-8"))
        if not isinstance(donnees, dict):
            donnees = {}
    except (OSError, ValueError):
        donnees = {}
    donnees[cle] = valeur
    Path(FICHIER).parent.mkdir(parents=True, exist_ok=True)
    Path(FICHIER).write_text(json.dumps(donnees, ensure_ascii=False, indent=2), encoding="utf-8")
