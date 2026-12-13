"""
Audit complet : scan, analyse, puis rapport écrit. Une seule opération, un seul accord.

L'ordre compte : on écoute d'abord (aucune émission), on analyse, puis on n'émet que si
l'utilisateur a demandé la capture. Les rapports atterrissent dans audits_wifi/ et sont
aussi résumés dans le chat.
"""

import actions
from . import analyse as moteur
from . import plateforme, rapport, scan


def audit(iface=None, duree=45, cible=""):
    """Scan + analyse + rapport. Renvoie (texte, chemins écrits)."""
    iface = iface or plateforme.interface_par_defaut()
    aps = scan.scan_avec_saut(iface, duree)
    if not aps:
        return "Je n'ai capté aucun réseau. Reste près de la box, ou rallonge la durée.", []
    analyses = [moteur.analyser([ap]) for ap in aps]
    dossier = rapport.construire(aps, analyses, cible=cible)
    base = rapport.enregistrer(dossier)
    texte = ("Audit terminé sur " + str(len(aps)) + " réseaux. Note globale : "
             + dossier["niveau"] + " (" + str(dossier["note"]) + "/100).\n\n"
             + rapport.global_texte(list(zip(aps, analyses))[:8])
             + "\n\nRapport complet : " + base.with_suffix(".md").name + " (et .json).")
    return texte, [base.with_suffix(".md"), base.with_suffix(".json")]