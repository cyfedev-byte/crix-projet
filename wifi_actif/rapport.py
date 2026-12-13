"""
Mise en forme : le même résultat doit servir au chat, au fichier Markdown et au JSON.

Le texte de chat est court et hiérarchisé (un réseau = un bloc, les pires d'abord). Le
Markdown est le document qu'on garde et qu'on relit dans six mois. Le JSON est ce qu'un
autre outil peut relire.
"""

import json
import time

from . import plateforme


def _resume(constats):
    if not constats:
        return "Rien à signaler avec ce que je peux voir."
    return "\n".join("- [" + c["gravite"] + "] " + c["description"] + " → " + c["correction"]
                     for c in constats)


def reseau_texte(ap, analyse):
    lignes = ["Réseau « " + (ap.get("ssid") or "<masqué>") + " » (" + ap.get("bssid", "?") + ") — "
              + analyse["niveau"] + " (" + str(analyse["note"]) + "/100)"]
    lignes.append("canal " + str(ap.get("canal") or "?") + ", sécurité " + str(ap.get("securite"))
                  + ", chiffrement " + str(ap.get("chiffrement") or "-"))
    lignes.append(_resume(analyse["constats"]))
    return "\n".join(lignes)


def inventaire_texte(aps, limite=15):
    lignes = ["Points d'accès détectés :"]
    for ap in aps[:limite]:
        lignes.append("- " + (ap.get("ssid") or "<masqué>") + " | " + ap.get("bssid", "?")
                      + " | canal " + str(ap.get("canal") or "?") + " | " + str(ap.get("securite"))
                      + (" | WPS" if ap.get("wps") else "") + " | " + str(ap.get("constructeur")))
    if len(aps) > limite:
        lignes.append("… et " + str(len(aps) - limite) + " autres (voir le rapport complet).")
    return "\n".join(lignes)


def global_texte(resultats):
    if not resultats:
        return "Aucun réseau exploitable détecté."
    pires = sorted(resultats, key=lambda r: -r[1]["note"])
    return "\n\n".join(reseau_texte(ap, an) for ap, an in pires)


def construire(aps, analyses, cible=""):
    return {
        "genere_le": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "cible": cible,
        "note": max((a["note"] for a in analyses), default=0),
        "niveau": analyses[0]["niveau"] if analyses else "BON",
        "aps": aps,
        "analyses": analyses,
    }


def markdown(dossier):
    lignes = ["# Audit Wi-Fi — " + (dossier["cible"] or "périmètre global"),
              "**Note : " + dossier["niveau"] + " (" + str(dossier["note"]) + "/100)**", ""]
    for ap, analyse in zip(dossier["aps"], dossier["analyses"]):
        lignes.append("## [" + analyse["niveau"] + "] " + (ap.get("ssid") or "<masqué>") + " — `" + ap.get("bssid", "?") + "`")
        for constat in analyse["constats"]:
            lignes.append("- **" + constat["gravite"] + "** " + constat["description"] + " — *Correction :* " + constat["correction"])
        lignes.append("")
    return "\n".join(lignes)


def enregistrer(dossier, nom="audit"):
    base = plateforme.dossier_audits() / nom
    (base.with_suffix(".md")).write_text(markdown(dossier), encoding="utf-8")
    (base.with_suffix(".json")).write_text(json.dumps(dossier, indent=2, ensure_ascii=False), encoding="utf-8")
    return base