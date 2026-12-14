"""
Audit complet : écoute, analyse, rapport écrit.

Quand le mode moniteur ne répond pas, l'audit ne s'arrête pas : il bascule sur l'audit
défensif netsh déjà présent dans Crix et le passe au même moteur de notation.

L'analyse est faite sur la LISTE entière, jamais AP par AP : sans ça, les règles qui
comparent plusieurs réseaux (AP pirate, canal saturé) resteraient muettes.
"""

import actions
import audit_wifi
from . import analyse as moteur
from . import plateforme, rapport, scan


def audit_defensif():
    """Audit sans radio : réseaux connus de Windows, mêmes règles, même échelle."""
    resultats = audit_wifi.auditer_connus()
    if not resultats:
        return "Aucun réseau enregistré à auditer, et le mode moniteur n'a rien donné.", False
    analyse = moteur.depuis_netsh(resultats)
    lignes = ["Audit défensif de " + str(len(resultats)) + " réseau(x) connu(s) — note globale : "
              + analyse["niveau"] + " (" + str(analyse["note"]) + "/100)."]
    for constat in analyse["constats"][:12]:
        lignes.append("- [" + constat["gravite"] + "] " + constat["description"]
                      + " → " + constat["correction"])
    if not analyse["constats"]:
        lignes.append("Rien à signaler sur ces réseaux avec ce que netsh peut lire.")
    return "\n".join(lignes), False


def audit(iface=None, duree=45, cible=""):
    """Écoute puis rapport. Renvoie (texte, fait). Bascule en défensif si le moniteur refuse."""
    try:
        aps = scan.scan_avec_saut(iface or plateforme.interface_par_defaut(), duree)
        raison = ""
    except actions.ActionErreur as erreur:
        aps, raison = [], str(erreur)

    if not aps:
        texte, fait = audit_defensif()
        if raison:
            texte = ("Mode moniteur indisponible : " + raison + "\n\n" + texte)
        return texte, fait

    analyses = moteur.analyser_liste(aps)
    dossier = rapport.construire(aps, analyses, cible=cible)
    base = rapport.enregistrer(dossier)
    texte = ("Audit terminé sur " + str(len(aps)) + " réseaux. Note globale : "
             + dossier["niveau"] + " (" + str(dossier["note"]) + "/100).\n\n"
             + rapport.global_texte(list(zip(aps, analyses))[:8])
             + "\n\nRapport complet : " + base.with_suffix(".md").name + " (et .json).")
    return texte, True