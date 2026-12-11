"""
Création d'images par Crix (100 % local, sur le processeur, aucune donnée ne quitte le PC).

Modèle par défaut : SDXS « sdxs-512-dreamshaper », un modèle de diffusion distillé qui dessine une image 512x512
en UNE étape : de quelques secondes à environ une minute sur un PC sans carte graphique.

Installation (une seule fois, avec internet) :
    pip install torch diffusers transformers accelerate pillow
Le modèle (environ 2 Go) se télécharge tout seul à la première image, puis reste sur le PC.
Sans ces modules, Crix reste utilisable : il explique simplement ce qu'il faut installer.

Réglages (reglages.json) : "image_modele" (nom du modèle), "image_etapes" (1 = rapide ; 2 à 4 = plus soigné mais plus lent).
"""

import re

import cerveau
import reglages

MODELE_DEFAUT = "IDKiro/sdxs-512-dreamshaper"
TAILLE = 512

# Demandes que Crix refuse de dessiner (contenu sexuel, personnes réelles dans un contexte trompeur...).
INTERDITS = re.compile(r"\b(?:nu|nue|nus|nues|nudite|porno\w*|erotique|sexe|sexuel\w*|xxx|hentai|seins|fesses)\b", re.I)

_cache = {}


class ImageErreur(Exception):
    """Une image n'a pas pu être créée (module absent, modèle introuvable, demande refusée...)."""


def demande_acceptable(sujet):
    import unicodedata
    n = "".join(c for c in unicodedata.normalize("NFD", sujet.lower()) if unicodedata.category(c) != "Mn")
    return not INTERDITS.search(n)


def pret():
    """None si les modules d'images sont installés, sinon le message expliquant quoi installer."""
    import importlib.util
    if all(importlib.util.find_spec(m) for m in ("torch", "diffusers", "PIL")):
        return None
    return ("Je ne suis pas encore équipé pour créer des images. Installe une fois (avec internet) : "
            "pip install torch diffusers transformers accelerate pillow — le modèle (~2 Go) se téléchargera à la première image.")


def _charger():
    if "pipe" in _cache:
        return _cache["pipe"]
    try:
        import torch
        from diffusers import AutoPipelineForText2Image
    except ImportError:
        raise ImageErreur("Pour créer des images, installe une fois (avec internet) : "
                          "pip install torch diffusers transformers accelerate pillow — puis relance Crix.")
    nom = reglages.lire().get("image_modele") or MODELE_DEFAUT
    torch.set_num_threads(max(2, (__import__("os").cpu_count() or 4) - 1))
    try:
        pipe = AutoPipelineForText2Image.from_pretrained(nom, torch_dtype=torch.float32, local_files_only=True)
    except Exception:
        try:
            pipe = AutoPipelineForText2Image.from_pretrained(nom, torch_dtype=torch.float32)   # premier lancement : téléchargement
        except Exception as erreur:
            raise ImageErreur("Impossible de charger le modèle d'images « " + nom + " » (internet requis la première fois, ~2 Go). Détail : "
                              + " ".join(str(erreur).split())[:160])
    pipe.set_progress_bar_config(disable=True)
    _cache["pipe"] = pipe
    return pipe


def generer(description_anglais, graine=None):
    """Renvoie une image PIL. Un seul calcul à la fois sur le PC (partagé avec le modèle de texte)."""
    pipe = _charger()
    import torch
    etapes = int(reglages.lire().get("image_etapes") or 1)
    generateur = torch.Generator("cpu").manual_seed(graine) if graine is not None else None
    with cerveau.verrou_calcul():
        try:
            resultat = pipe(description_anglais, num_inference_steps=max(1, min(etapes, 8)), guidance_scale=0.0,
                            width=TAILLE, height=TAILLE, generator=generateur)
        except Exception as erreur:
            raise ImageErreur("La création de l'image a échoué : " + " ".join(str(erreur).split())[:160])
    return resultat.images[0]


def liberer():
    """Libère la mémoire (RAM) prise par le modèle d'images."""
    _cache.clear()
