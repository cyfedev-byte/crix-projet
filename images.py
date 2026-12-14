"""
Création d'images par Crix (100 % local, sur le processeur).

Plus de liste d'interdits : le modèle dessine ce qu'on lui demande. Un complément de style
et un prompt négatif sont ajoutés automatiquement selon le réglage "image_style".

Réglages (reglages.json) : "image_modele", "image_etapes" (1 rapide, 4 soigné),
"image_taille" (512 par défaut), "image_style" ("photo", "illustration", "aucun").
"""

import os
import re

import cerveau
import reglages

MODELE_DEFAUT = "IDKiro/sdxs-512-dreamshaper"
TAILLE = 512

STYLES = {
    "photo": "photographie, 50mm, profondeur de champ, lumière naturelle, texture de peau réaliste",
    "illustration": "illustration numérique, traits nets, couleurs riches",
    "aucun": "",
}

NEGATIF = ("lowres, bad anatomy, bad hands, extra fingers, blurry, watermark, text, "
           "jpeg artifacts, deformed, mutated, duplicate")

_cache = {}


class ImageErreur(Exception):
    """Une image n'a pas pu être créée."""


def demande_acceptable(sujet):
    """Conservé pour compatibilité : plus aucun sujet n'est refusé."""
    return bool(str(sujet).strip())


def indice_style():
    style = reglages.lire().get("image_style") or "photo"
    return STYLES.get(style, "")


def pret():
    import importlib.util
    if all(importlib.util.find_spec(m) for m in ("torch", "diffusers", "PIL")):
        return None
    return ("Je ne suis pas encore équipé pour créer des images. Installe une fois (avec internet) : "
            "pip install torch diffusers transformers accelerate pillow — le modèle (~2 Go) se téléchargera "
            "à la première image.")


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
    torch.set_num_threads(max(2, (os.cpu_count() or 4) - 1))
    try:
        pipe = AutoPipelineForText2Image.from_pretrained(nom, torch_dtype=torch.float32, local_files_only=True)
    except Exception:
        try:
            pipe = AutoPipelineForText2Image.from_pretrained(nom, torch_dtype=torch.float32)
        except Exception as erreur:
            raise ImageErreur("Impossible de charger le modèle d'images « " + nom + " » (internet requis la "
                              "première fois, ~2 Go). Détail : " + " ".join(str(erreur).split())[:160])
    pipe.set_progress_bar_config(disable=True)
    _cache["pipe"] = pipe
    return pipe


def _taille():
    try:
        valeur = int(reglages.lire().get("image_taille") or TAILLE)
    except (TypeError, ValueError):
        valeur = TAILLE
    return max(256, min(valeur // 64 * 64, 1024))


def generer(description_anglais, graine=None):
    """Renvoie une image PIL. Un seul calcul à la fois sur le PC."""
    pipe = _charger()
    import torch
    etapes = int(reglages.lire().get("image_etapes") or 1)
    generateur = torch.Generator("cpu").manual_seed(graine) if graine is not None else None
    cote = _taille()
    with cerveau.verrou_calcul():
        try:
            resultat = pipe(description_anglais, negative_prompt=NEGATIF,
                            num_inference_steps=max(1, min(etapes, 8)), guidance_scale=0.0,
                            width=cote, height=cote, generator=generateur)
        except Exception as erreur:
            raise ImageErreur("La création de l'image a échoué : " + " ".join(str(erreur).split())[:160])
    return resultat.images[0]


def liberer():
    _cache.clear()
