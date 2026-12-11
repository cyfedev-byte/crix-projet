"""
Organisation de Crix : tâches, rappels, agenda, notes, budget et veille.

Tout est stocké EN LOCAL dans  Crix/organisation.json  (ton dossier utilisateur) : rien ne quitte le PC.
    « ajoute une tâche : finir le TP de maths »      « mes tâches »      « termine la tâche 2 »
    « rappelle-moi d'appeler Paul demain à 8h »       « mes rappels »
    « ajoute à mon agenda : réunion vendredi à 14h »  « qu'est-ce que j'ai demain ? »
    « note : idée de site pour le cours »             « mes notes »       « cherche dans mes notes site »
    « j'ai dépensé 5000 F en transport »              « bilan du budget »
    « ajoute le football à ma veille »                « fais ma veille »

Deux fonctions publiques comme extras.py et pc.py : analyser(original, n) et executer(intention, ctx).
Les rappels et rendez-vous arrivent à l'heure dite : le serveur appelle a_signaler() chaque minute.
"""

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

import projets

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
_MOIS_N = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre", "decembre"]
_NOMBRES = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9,
            "dix": 10, "quinze": 15, "vingt": 20, "trente": 30}
MAX_PAR_LISTE = 500


# ---------------------------------------------------------------------------
# Stockage
# ---------------------------------------------------------------------------

def fichier():
    return Path.home() / "Crix" / "organisation.json"


def _vide():
    return {"taches": [], "rappels": [], "agenda": [], "notes": [], "budget": [], "veille": []}


def lire():
    donnees = _vide()
    try:
        lu = json.loads(fichier().read_text(encoding="utf-8"))
        if isinstance(lu, dict):
            for cle in donnees:
                if isinstance(lu.get(cle), list):
                    donnees[cle] = lu[cle]
    except (OSError, ValueError):
        pass
    return donnees


def ecrire(donnees):
    fichier().parent.mkdir(parents=True, exist_ok=True)
    for cle in donnees:
        donnees[cle] = donnees[cle][-MAX_PAR_LISTE:]
    fichier().write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")


def _maintenant(m=None):
    return m or datetime.now()


def _iso(dt):
    return dt.strftime("%Y-%m-%d %H:%M")


def _dt(texte):
    try:
        return datetime.strptime(texte, "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Dates et heures en français
# ---------------------------------------------------------------------------

def _nombre(mot):
    mot = str(mot).strip()
    return int(mot) if mot.isdigit() else _NOMBRES.get(mot)


def extraire_quand(original, n, maintenant=None):
    """
    Cherche une date / heure dans la phrase (« demain à 8h », « dans 20 minutes », « vendredi 14h30 », « le 25/10 à 9h »).
    Renvoie (datetime ou None, phrase sans l'indication de moment).
    """
    maintenant = _maintenant(maintenant)
    brut = original if len(original) == len(n) else n
    spans = []
    jour = heure = None
    defaut_heure = None
    relatif = None

    def prendre(motif):
        trouve = re.search(motif, n)
        if trouve:
            spans.append(trouve.span())
        return trouve

    m = prendre(r"\bdans (?:(\d+|un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|quinze|vingt|trente)\s+)?(minutes?|mins?|heures?|jours?|semaines?)\b")
    if m:
        quantite = _nombre(m.group(1)) if m.group(1) else 1
        if quantite:
            unite = m.group(2)
            relatif = timedelta(minutes=quantite) if unite.startswith("min") else timedelta(hours=quantite) if unite.startswith("heure") \
                else timedelta(days=quantite) if unite.startswith("jour") else timedelta(weeks=quantite)
    else:
        m = prendre(r"\bdans (?:une )?demi heure\b")
        if m:
            relatif = timedelta(minutes=30)
        else:
            m = prendre(r"\bdans un quart d heure\b")
            if m:
                relatif = timedelta(minutes=15)

    if relatif is None:
        m = prendre(r"\b(apres demain|demain|aujourd hui|ce soir|ce matin|cet apres midi|ce midi)\b")
        if m:
            mot = m.group(1)
            jour = maintenant.date() + timedelta(days=2 if mot == "apres demain" else 1 if mot == "demain" else 0)
            defaut_heure = {"ce soir": 19, "ce matin": 8, "cet apres midi": 15, "ce midi": 12}.get(mot, 8 if mot in ("demain", "apres demain") else None)
        else:
            m = prendre(r"\b(?:(?:ce|le|ce prochain|prochain)\s+)?(lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)(?: prochain)?\b")
            if m:
                voulu = JOURS.index(m.group(1))
                ecart = (voulu - maintenant.weekday()) % 7
                jour = maintenant.date() + timedelta(days=ecart)
                defaut_heure = 8
                if ecart == 0:
                    jour = ("meme_jour", jour)
            else:
                m = prendre(r"\ble (\d{1,2})(?:er)?\s+(janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre)(?:\s+(\d{4}))?\b")
                if m:
                    try:
                        annee = int(m.group(3)) if m.group(3) else maintenant.year
                        jour = datetime(annee, _MOIS_N.index(m.group(2)) + 1, int(m.group(1))).date()
                        if not m.group(3) and jour < maintenant.date():
                            jour = jour.replace(year=annee + 1)
                        defaut_heure = 8
                    except ValueError:
                        jour = None
                else:
                    m = prendre(r"\ble (\d{1,2})[/\-.](\d{1,2})(?:[/\-.](\d{2,4}))?\b")
                    if m:
                        try:
                            annee = int(m.group(3)) if m.group(3) else maintenant.year
                            annee = annee + 2000 if annee < 100 else annee
                            jour = datetime(annee, int(m.group(2)), int(m.group(1))).date()
                            if not m.group(3) and jour < maintenant.date():
                                jour = jour.replace(year=annee + 1)
                            defaut_heure = 8
                        except ValueError:
                            jour = None

        m = prendre(r"\b(?:a|vers|pour)\s+(\d{1,2})\s*(?:h|:|heures?)\s*(\d{2})?(?!\d)") or prendre(r"\b(\d{1,2})(?:h|:)(\d{2})?(?!\d)")
        if m:
            h, mi = int(m.group(1)), int(m.group(2) or 0)
            if 0 <= h <= 23 and 0 <= mi <= 59:
                heure = (h, mi)
        else:
            m = prendre(r"\b(?:a )?(midi|minuit)\b")
            if m:
                heure = (12, 0) if m.group(1) == "midi" else (0, 0)

    if relatif is None and jour is None and heure is None:
        return None, original
    if relatif is not None:
        dt = maintenant + relatif
        dt = dt.replace(second=0, microsecond=0)
    else:
        meme_jour = False
        if isinstance(jour, tuple):
            jour, meme_jour = jour[1], True
        base = jour or maintenant.date()
        if heure is None and defaut_heure is not None:
            heure = (defaut_heure, 0)
        if heure is None:
            heure = (8, 0)
        dt = datetime(base.year, base.month, base.day, heure[0], heure[1])
        if jour is None and dt <= maintenant:
            dt += timedelta(days=1)
        if meme_jour and dt <= maintenant:
            dt += timedelta(days=7)
    reste = brut
    for debut, fin in sorted(spans, reverse=True):
        reste = reste[:debut] + " " + reste[fin:]
    reste = re.sub(r"\s+", " ", reste).strip(" ,.;:!?-")
    return dt, reste


def quand_fr(dt, maintenant=None):
    m = _maintenant(maintenant)
    ecart = (dt.date() - m.date()).days
    jour = "aujourd'hui" if ecart == 0 else "demain" if ecart == 1 else "après-demain" if ecart == 2 else \
        JOURS[dt.weekday()] + " " + str(dt.day) + " " + MOIS[dt.month - 1] if 0 < ecart < 300 else str(dt.day) + " " + MOIS[dt.month - 1] + " " + str(dt.year)
    heure = str(dt.hour) + " h" + ("" if dt.minute == 0 else " " + str(dt.minute).zfill(2))
    return jour + " à " + heure


def _nettoyer_texte(texte):
    texte = re.sub(r"^(?:de |d |que |qu |a |pour |:|,)+\s*", "", texte.strip(), flags=re.I)
    texte = re.sub(r"\s+(?:a|le|de|pour|dans)$", "", texte.strip(" ,.;:!?"), flags=re.I)
    return texte.strip(" ,.;:!?\"«»")[:200]


# ---------------------------------------------------------------------------
# Tâches
# ---------------------------------------------------------------------------

def ajouter_tache(texte, maintenant=None):
    donnees = lire()
    donnees["taches"].append({"texte": texte[:200], "fait": False, "cree": _iso(_maintenant(maintenant)), "projet": projets.actif() or ""})
    ecrire(donnees)
    return len(donnees["taches"])


def texte_taches():
    taches = lire()["taches"]
    if not taches:
        return "Ta liste de tâches est vide. Dis « ajoute une tâche : … »."
    a_faire = [t for t in taches if not t.get("fait")]
    lignes = ["Tes tâches (" + str(len(a_faire)) + " à faire sur " + str(len(taches)) + ") :"]
    for i, t in enumerate(taches, 1):
        lignes.append(str(i) + ". " + ("☑ " if t.get("fait") else "☐ ") + t["texte"] + (" [" + t["projet"] + "]" if t.get("projet") else ""))
    return "\n".join(lignes)


def changer_tache(numero, action):
    donnees = lire()
    if not 1 <= numero <= len(donnees["taches"]):
        return None
    tache = donnees["taches"][numero - 1]
    if action == "finir":
        tache["fait"] = True
    elif action == "rouvrir":
        tache["fait"] = False
    elif action == "supprimer":
        donnees["taches"].pop(numero - 1)
    ecrire(donnees)
    return tache["texte"]


# ---------------------------------------------------------------------------
# Rappels et agenda (même mécanique : un moment + un texte)
# ---------------------------------------------------------------------------

def ajouter_evenement(liste, texte, dt):
    donnees = lire()
    donnees[liste].append({"texte": texte, "quand": _iso(dt), "signale": False})
    donnees[liste].sort(key=lambda e: e.get("quand", ""))
    ecrire(donnees)


def _a_venir(liste, maintenant=None, jusqua=None):
    m = _maintenant(maintenant)
    sortie = []
    for i, e in enumerate(lire()[liste], 1):
        dt = _dt(e.get("quand"))
        if dt and dt >= m.replace(second=0, microsecond=0) - timedelta(minutes=1) and (jusqua is None or dt < jusqua):
            sortie.append((i, dt, e))
    return sortie


def texte_rappels(maintenant=None):
    items = _a_venir("rappels", maintenant)
    if not items:
        return "Tu n'as aucun rappel à venir. Dis « rappelle-moi de … demain à 8h »."
    return "Tes rappels :\n" + "\n".join(str(i) + ". " + quand_fr(dt, maintenant) + " — " + e["texte"] for i, dt, e in items)


def texte_agenda(portee, maintenant=None):
    m = _maintenant(maintenant)
    debut = m.replace(hour=0, minute=0, second=0, microsecond=0)
    if portee == "aujourd_hui":
        fin, titre = debut + timedelta(days=1), "aujourd'hui"
    elif portee == "demain":
        debut += timedelta(days=1)
        fin, titre = debut + timedelta(days=1), "demain"
    else:
        fin, titre = debut + timedelta(days=7), "dans les 7 prochains jours"
    elements = []
    for i, e in enumerate(lire()["agenda"], 1):
        dt = _dt(e.get("quand"))
        if dt and debut <= dt < fin:
            elements.append(str(i) + ". " + quand_fr(dt, m) + " — " + e["texte"])
    if portee in ("aujourd_hui", "demain", "semaine"):
        if not elements:
            return "Rien dans ton agenda " + titre + "."
        return "Ton agenda " + titre + " :\n" + "\n".join(elements)
    return "\n".join(elements)


def supprimer_evenement(liste, numero):
    donnees = lire()
    if not 1 <= numero <= len(donnees[liste]):
        return None
    texte = donnees[liste].pop(numero - 1)["texte"]
    ecrire(donnees)
    return texte


def a_signaler(maintenant=None):
    """Rappels et rendez-vous arrivés à échéance (une seule fois chacun). Renvoie une liste de phrases à afficher."""
    m = _maintenant(maintenant).replace(second=0, microsecond=0)
    donnees = lire()
    phrases, change = [], False
    for liste, etiquette in (("rappels", "Rappel"), ("agenda", "Rendez-vous")):
        for e in donnees[liste]:
            dt = _dt(e.get("quand"))
            if dt is None or e.get("signale"):
                continue
            if liste == "agenda" and dt - m <= timedelta(minutes=15) and dt > m and not e.get("prevenu"):
                e["prevenu"] = True
                change = True
                phrases.append("Rendez-vous dans 15 minutes : " + e["texte"] + " (" + quand_fr(dt, m) + ").")
            if dt <= m:
                e["signale"] = True
                change = True
                retard = m - dt > timedelta(minutes=5)
                phrases.append(etiquette + (" manqué" if retard else "") + " : " + e["texte"] + (" (prévu " + quand_fr(dt, m) + ")." if retard else "."))
    if change:
        ecrire(donnees)
    return phrases


def resume_jour(maintenant=None):
    """Lignes pour le réveil : agenda du jour et tâches restantes. Liste vide si rien."""
    m = _maintenant(maintenant)
    lignes = []
    agenda = texte_agenda("aujourd_hui", m)
    if not agenda.startswith("Rien"):
        lignes.append(agenda)
    en_attente = [t for t in lire()["taches"] if not t.get("fait")]
    if en_attente:
        lignes.append("Tâches en attente : " + str(len(en_attente)) + " (la première : « " + en_attente[0]["texte"] + " »).")
    rappels = _a_venir("rappels", m, m.replace(hour=0, minute=0) + timedelta(days=1))
    if rappels:
        lignes.append("Rappels du jour : " + " ; ".join(e["texte"] + " (" + dt.strftime("%H:%M") + ")" for _, dt, e in rappels))
    return lignes


# ---------------------------------------------------------------------------
# Notes
# ---------------------------------------------------------------------------

def ajouter_note(texte, maintenant=None):
    donnees = lire()
    donnees["notes"].append({"texte": texte[:1000], "date": _iso(_maintenant(maintenant)), "projet": projets.actif() or ""})
    ecrire(donnees)
    return len(donnees["notes"])


def texte_notes(recherche=None, portee=None, maintenant=None):
    m = _maintenant(maintenant)
    notes = lire()["notes"]
    choisies = []
    for i, note in enumerate(notes, 1):
        dt = _dt(note.get("date"))
        if portee == "semaine" and (dt is None or m - dt > timedelta(days=7)):
            continue
        if portee == "aujourd_hui" and (dt is None or dt.date() != m.date()):
            continue
        if recherche and not all(mot in _plat(note["texte"] + " " + note.get("projet", "")) for mot in _plat(recherche).split()):
            continue
        choisies.append((i, note))
    if not choisies:
        return ("Aucune note ne correspond à « " + recherche + " »." if recherche else "Tu n'as pas encore de notes. Dis « note : … » pour en prendre une.")
    return "Tes notes :\n" + "\n".join(
        str(i) + ". [" + (_dt(n_.get("date")).strftime("%d/%m %H:%M") if _dt(n_.get("date")) else "?") + "] " + n_["texte"]
        + (" (projet " + n_["projet"] + ")" if n_.get("projet") else "") for i, n_ in choisies[-15:])


def _plat(texte):
    import unicodedata
    d = unicodedata.normalize("NFD", str(texte).lower())
    return re.sub(r"\s+", " ", "".join(c for c in d if unicodedata.category(c) != "Mn")).strip()


# ---------------------------------------------------------------------------
# Budget
# ---------------------------------------------------------------------------

def _montant(texte):
    nombre = re.sub(r"[\s  ]", "", texte).replace(",", ".")
    try:
        return float(nombre)
    except ValueError:
        return None


def ajouter_mouvement(type_, montant, categorie, devise="F", maintenant=None):
    donnees = lire()
    donnees["budget"].append({"type": type_, "montant": montant, "categorie": (categorie or "divers")[:40], "devise": devise,
                              "date": _iso(_maintenant(maintenant))})
    ecrire(donnees)


def _format_montant(valeur, devise="F"):
    texte = f"{valeur:,.2f}".replace(",", " ").replace(".00", "")
    return texte.replace(".", ",") + " " + devise


def bilan_budget(portee="mois", maintenant=None):
    m = _maintenant(maintenant)
    debut = m.replace(day=1, hour=0, minute=0) if portee == "mois" else (m - timedelta(days=7))
    depenses, revenus, par_categorie, devise = 0.0, 0.0, {}, "F"
    for mv in lire()["budget"]:
        dt = _dt(mv.get("date"))
        if dt is None or dt < debut:
            continue
        devise = mv.get("devise", "F")
        if mv.get("type") == "revenu":
            revenus += mv["montant"]
        else:
            depenses += mv["montant"]
            par_categorie[mv["categorie"]] = par_categorie.get(mv["categorie"], 0) + mv["montant"]
    titre = "ce mois-ci" if portee == "mois" else "sur les 7 derniers jours"
    if not depenses and not revenus:
        return "Aucun mouvement enregistré " + titre + ". Dis par exemple « j'ai dépensé 5000 F en transport »."
    lignes = ["Budget " + titre + " :", "• Dépenses : " + _format_montant(depenses, devise), "• Revenus : " + _format_montant(revenus, devise),
              "• Solde : " + _format_montant(revenus - depenses, devise)]
    if par_categorie:
        lignes.append("Dépenses par catégorie :")
        for cat, total in sorted(par_categorie.items(), key=lambda x: -x[1])[:8]:
            part = int(round(100 * total / depenses)) if depenses else 0
            lignes.append("  - " + cat + " : " + _format_montant(total, devise) + " (" + str(part) + " %)")
    return "\n".join(lignes)


def exporter_budget_csv(destination):
    """Écrit le budget en CSV (pour le rapport HTML). Renvoie le nombre de lignes."""
    import csv
    mouvements = lire()["budget"]
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as sortie:
        ecrivain = csv.writer(sortie)
        ecrivain.writerow(["date", "type", "categorie", "montant"])
        for mv in mouvements:
            ecrivain.writerow([mv.get("date", ""), mv.get("type", ""), mv.get("categorie", ""), mv.get("montant", 0)])
    return len(mouvements)


# ---------------------------------------------------------------------------
# Veille (sujets suivis)
# ---------------------------------------------------------------------------

def veille_sujets():
    return [s for s in lire()["veille"] if isinstance(s, str)]


def veille_ajouter(sujet):
    donnees = lire()
    if _plat(sujet) in [_plat(s) for s in donnees["veille"]]:
        return False
    donnees["veille"].append(sujet[:60])
    ecrire(donnees)
    return True


def veille_retirer(sujet):
    donnees = lire()
    reste = [s for s in donnees["veille"] if _plat(s) != _plat(sujet)]
    if len(reste) == len(donnees["veille"]):
        return False
    donnees["veille"] = reste
    ecrire(donnees)
    return True


# ---------------------------------------------------------------------------
# Reconnaissance des phrases
# ---------------------------------------------------------------------------

_NUM = r"(?:n ?(?:°|o)? ?|numero |no )?(\d{1,3})"


def analyser(original, n, brut=None):
    """Renvoie un dictionnaire d'intention (texte normalisé n) ou None."""
    mots = n.split()
    if not mots:
        return None

    # --- Tâches
    m = re.match(r"^(?:ajoute|ajouter|rajoute|note|mets|met|inscris|cree|creer)\s+(?:moi\s+)?(?:une |la |ma )?(?:nouvelle )?(?:tache|todo)s?\s*(?:dans ma liste|sur ma liste)?\s*[:,\-]?\s*(.+)$", n) \
        or re.match(r"^(?:a faire|todo)\s*[:,\-]\s*(.+)$", n)
    if m:
        return {"type": "tache_ajouter", "texte": _nettoyer_texte(original[m.start(1):m.end(1)] if len(original) == len(n) else m.group(1))}
    m = re.match(r"^(?:ajoute|ajouter|rajoute|mets|met)\s+(.+?)\s+(?:a|dans|sur) (?:ma|la) (?:liste de taches|liste des taches|todo|to do)$", n)
    if m:
        return {"type": "tache_ajouter", "texte": _nettoyer_texte(original[m.start(1):m.end(1)] if len(original) == len(n) else m.group(1))}
    if re.search(r"\b(?:mes taches|ma liste de taches|la liste de taches|ma todo|ma to do|mes todos|taches en cours|taches a faire|qu est ce que j ai a faire|ce que j ai a faire|que dois je faire|montre moi mes taches)\b", n) \
            and not re.search(r"\b(?:fichier|projet)\b", n):
        return {"type": "taches_voir"}
    m = re.search(r"\b(?:termine|terminer|coche|cocher|valide|valider|finis|fini|finir|cloture|clos)\w*\b.*\btache\s*" + _NUM, n) \
        or re.search(r"\btache\s*" + _NUM + r"\s*(?:est |c est )?(?:terminee|faite|finie|validee|ok|cochee)\b", n) \
        or re.search(r"\bj ai (?:termine|fini|fait)\b.*\btache\s*" + _NUM, n)
    if m:
        return {"type": "tache_changer", "numero": int(m.group(1)), "action": "finir"}
    m = re.search(r"\b(?:rouvre|rouvrir|decoche|decocher|remets?)\b.*\btache\s*" + _NUM, n)
    if m:
        return {"type": "tache_changer", "numero": int(m.group(1)), "action": "rouvrir"}
    m = re.search(r"\b(?:supprime|supprimer|retire|retirer|enleve|enlever|efface|effacer)\b.*\btache\s*" + _NUM, n)
    if m:
        return {"type": "tache_changer", "numero": int(m.group(1)), "action": "supprimer"}

    # --- Rappels
    if re.search(r"\b(?:rappelle moi|rappelez moi|peux tu me rappeler|pourrais tu me rappeler|n oublie pas de me rappeler|fais moi un rappel|cree un rappel|ajoute un rappel|mets un rappel|met un rappel)\b", n):
        return {"type": "rappel_creer", "original": original, "n": n}
    if re.search(r"\b(?:mes rappels|liste des rappels|liste de mes rappels|quels sont mes rappels|montre moi mes rappels)\b", n):
        return {"type": "rappels_voir"}
    m = re.search(r"\b(?:supprime|supprimer|retire|retirer|annule|annuler|efface|effacer)\b.*\brappel\s*" + _NUM, n)
    if m:
        return {"type": "evenement_supprimer", "liste": "rappels", "numero": int(m.group(1))}

    # --- Agenda
    m = re.search(r"\b(?:supprime|supprimer|retire|retirer|annule|annuler|efface|effacer)\b.*\b(?:rendez vous|rdv|agenda|evenement)\s*" + _NUM, n)
    if m:
        return {"type": "evenement_supprimer", "liste": "agenda", "numero": int(m.group(1))}
    if re.match(r"^(?:ajoute|ajouter|rajoute|mets|met|inscris|note|programme|planifie|cree)\b.*\b(?:agenda|calendrier)\b", n) \
            or re.match(r"^j ai (?:un |une |mon |ma )?(?:rendez vous|rdv|reunion|cours|examen|entretien|interrogation|devoir|seance)\b", n) \
            or re.match(r"^(?:ajoute|rajoute|programme|planifie|inscris)\s+(?:un |une )?(?:rendez vous|rdv|reunion|evenement)\b", n):
        return {"type": "agenda_ajouter", "original": original, "n": n}
    if re.search(r"\b(?:mon agenda|mon calendrier|mes rendez vous|mes rdv|mes evenements|mon planning)\b|\bqu est ce que j ai (?:aujourd hui|demain|cette semaine|ce soir)\b|\bai je (?:quelque chose|un rendez vous|des rendez vous)\b|\bmon programme (?:du jour|de demain)\b", n):
        portee = "demain" if re.search(r"\bdemain\b", n) else "semaine" if re.search(r"\bsemaine\b", n) else "aujourd_hui"
        return {"type": "agenda_voir", "portee": portee}

    # --- Notes
    m = re.match(r"^(?:prends? (?:une )?note|prend une note|note moi|note que|notes?|retiens? par ecrit)\s*(?:que\s*)?[:,\-]\s*(.+)$", n) \
        or re.match(r"^(?:prends? (?:une )?note|note moi|note) (?:que )?(.{4,})$", n)
    if m and not re.match(r"^note\s+(?:le|la|les|l)\s+(?:fichier|document|dossier)\b", n) and not re.match(r"^notes?\s+(?:de |du |des )?(?:cours|musique)\b", n):
        return {"type": "note_ajouter", "texte": _nettoyer_texte(original[m.start(1):m.end(1)] if len(original) == len(n) else m.group(1))}
    m = re.search(r"\b(?:cherche|recherche|trouve|retrouve)\w*\b.*\bdans mes notes\b\s*(.*)$", n) or re.search(r"\bdans mes notes\b.*\b(?:cherche|recherche|trouve)\w*\s+(.+)$", n)
    if m:
        return {"type": "notes_voir", "recherche": m.group(1).strip() or None, "portee": None}
    if re.search(r"\b(?:mes notes|mes dernieres notes|liste de mes notes|montre moi mes notes|affiche mes notes)\b", n):
        portee = "semaine" if re.search(r"\bsemaine\b", n) else "aujourd_hui" if re.search(r"\baujourd hui\b", n) else None
        return {"type": "notes_voir", "recherche": None, "portee": portee}
    m = re.search(r"\b(?:supprime|supprimer|retire|retirer|efface|effacer)\b.*\bnote\s*" + _NUM, n)
    if m:
        return {"type": "evenement_supprimer", "liste": "notes", "numero": int(m.group(1))}

    # --- Budget
    m = re.search(r"\bj ai (?:depense|paye|achete|claque|perdu)\w*\s+(\d[\d  ]*(?:[.,]\d+)?)\s*(f cfa|fcfa|xaf|francs?|f|euros?|€|dollars?|\$)?(?:\s+(?:en|pour|dans|de|d|au|a|sur)\s+(.+))?$", n)
    if m:
        return {"type": "budget_ajouter", "sens": "depense", "montant": _montant(m.group(1)), "devise": _devise(m.group(2)), "categorie": _categorie(m.group(3))}
    m = re.search(r"\bj ai (?:gagne|recu|touche|encaisse|vendu)\w*\s+(\d[\d  ]*(?:[.,]\d+)?)\s*(f cfa|fcfa|xaf|francs?|f|euros?|€|dollars?|\$)?(?:\s+(?:en|pour|de|d|grace|sur|avec)\s+(.+))?$", n)
    if m:
        return {"type": "budget_ajouter", "sens": "revenu", "montant": _montant(m.group(1)), "devise": _devise(m.group(2)), "categorie": _categorie(m.group(3))}
    if re.search(r"\b(?:rapport|graphique|tableau de bord)\b.*\b(?:budget|depenses)\b", n):
        return {"type": "budget_rapport"}
    if re.search(r"\b(?:bilan|resume|recapitulatif|total|etat)\b.*\b(?:budget|depenses|finances)\b|\bmes depenses\b|\bmon budget\b|\bcombien (?:j ai|ai je) depense\b", n):
        return {"type": "budget_bilan", "portee": "semaine" if re.search(r"\bsemaine\b", n) else "mois"}

    # --- Veille
    m = re.match(r"^(?:ajoute|ajouter|rajoute|suis|surveille)\s+(.+?)\s+(?:a|dans|sur) ma veille$", n) or re.match(r"^(?:ajoute|rajoute|suis|surveille)\s+(?:a |dans )?ma veille\s*[:,]?\s*(.+)$", n)
    if m:
        return {"type": "veille_ajouter", "sujet": _nettoyer_texte(original[m.start(1):m.end(1)] if len(original) == len(n) else m.group(1))}
    m = re.match(r"^(?:retire|retirer|enleve|enlever|supprime|supprimer)\s+(.+?)\s+(?:de|dans|sur) ma veille$", n)
    if m:
        return {"type": "veille_retirer", "sujet": _nettoyer_texte(original[m.start(1):m.end(1)] if len(original) == len(n) else m.group(1))}
    if re.search(r"\b(?:fais|lance|donne|montre|affiche)\b.*\bma veille\b|^ma veille$|^(?:quels sont )?mes sujets de veille$", n):
        return {"type": "veille_lire"}
    return None


def _devise(texte):
    texte = (texte or "").strip()
    return "€" if texte in ("euro", "euros", "€") else "$" if texte in ("dollar", "dollars", "$") else "F"


def _categorie(texte):
    texte = re.sub(r"^(?:le |la |les |l |un |une |du |des )+", "", (texte or "").strip())
    return texte[:40] or "divers"


# ---------------------------------------------------------------------------
# Exécution
# ---------------------------------------------------------------------------

GENRES = {"tache_ajouter", "taches_voir", "tache_changer", "rappel_creer", "rappels_voir", "evenement_supprimer", "agenda_ajouter", "agenda_voir",
          "note_ajouter", "notes_voir", "budget_ajouter", "budget_bilan", "veille_ajouter", "veille_retirer", "veille_lire"}


def executer(intention, ctx):
    """Renvoie (réponse, action_faite), ou None si l'intention n'est pas de ce module."""
    genre = intention["type"]
    if genre not in GENRES:
        return None
    m = datetime.now()

    if genre == "tache_ajouter":
        if not intention["texte"]:
            return "Quelle tâche dois-je ajouter ? Dis par exemple « ajoute une tâche : finir le TP ».", False
        numero = ajouter_tache(intention["texte"])
        return "Tâche ajoutée (n° " + str(numero) + ") : « " + intention["texte"] + " ». Dis « mes tâches » pour voir la liste.", True
    if genre == "taches_voir":
        return texte_taches(), False
    if genre == "tache_changer":
        texte = changer_tache(intention["numero"], intention["action"])
        if texte is None:
            return "Je ne trouve pas la tâche n° " + str(intention["numero"]) + ". Dis « mes tâches » pour voir les numéros.", False
        verbe = {"finir": "terminée ☑", "rouvrir": "rouverte", "supprimer": "supprimée"}[intention["action"]]
        return "Tâche « " + texte + " » " + verbe + ".", True

    if genre == "rappel_creer":
        dt, texte = extraire_quand(intention["original"], intention["n"], m)
        texte = re.sub(r"\b(?:rappelle[ -]moi|rappelez[ -]moi|peux[ -]tu me rappeler|pourrais[ -]tu me rappeler|n oublie pas de me rappeler|fais[ -]moi un rappel|cree un rappel|ajoute un rappel|mets un rappel|met un rappel)\s*", " ", texte, flags=re.I)
        texte = _nettoyer_texte(texte)
        if dt is None:
            return "Quand dois-je te le rappeler ? Redis-moi la phrase avec un moment, par exemple « rappelle-moi de " + (texte or "appeler Paul") + " demain à 8h » ou « dans 20 minutes ».", False
        if not texte:
            return "Que dois-je te rappeler ? Par exemple « rappelle-moi d'appeler Paul " + quand_fr(dt, m) + " ».", False
        ajouter_evenement("rappels", texte, dt)
        return "C'est noté : je te rappellerai « " + texte + " » " + quand_fr(dt, m) + ". (Crix doit être lancé à ce moment-là.)", True
    if genre == "rappels_voir":
        return texte_rappels(m), False
    if genre == "agenda_ajouter":
        dt, texte = extraire_quand(intention["original"], intention["n"], m)
        texte = re.sub(r"^(?:ajoute|ajouter|rajoute|mets|met|inscris|note|programme|planifie|cree)\s+(?:a |dans |sur )?(?:mon |un |une |l )?(?:agenda|calendrier)?\s*[:,\-]?\s*", "", texte, flags=re.I)
        texte = re.sub(r"^j ai\s+(?:un |une |mon |ma )?", "", texte, flags=re.I)
        texte = _nettoyer_texte(re.sub(r"^(?:dans mon agenda|a mon agenda|sur mon agenda)\s*[:,]?\s*", "", texte, flags=re.I))
        if dt is None:
            return "Pour quand ? Redis-moi avec une date, par exemple « ajoute à mon agenda : " + (texte or "réunion") + " vendredi à 14h ».", False
        if not texte:
            return "Quel est le titre du rendez-vous ?", False
        ajouter_evenement("agenda", texte, dt)
        return "Ajouté à ton agenda : « " + texte + " », " + quand_fr(dt, m) + ". Je te préviens 15 minutes avant.", True
    if genre == "agenda_voir":
        return texte_agenda(intention["portee"], m), False
    if genre == "evenement_supprimer":
        texte = supprimer_evenement(intention["liste"], intention["numero"])
        if texte is None:
            return "Je ne trouve pas l'élément n° " + str(intention["numero"]) + ".", False
        return "Supprimé : « " + texte + " ».", True

    if genre == "note_ajouter":
        if not intention["texte"]:
            return "Que dois-je noter ? Dis par exemple « note : idée de site pour le cours ».", False
        numero = ajouter_note(intention["texte"])
        return "Note enregistrée (n° " + str(numero) + ") : « " + intention["texte"] + " ».", True
    if genre == "notes_voir":
        return texte_notes(intention.get("recherche"), intention.get("portee"), m), False

    if genre == "budget_ajouter":
        if not intention["montant"] or intention["montant"] <= 0:
            return "Je n'ai pas compris le montant. Dis par exemple « j'ai dépensé 5000 F en transport ».", False
        ajouter_mouvement("revenu" if intention["sens"] == "revenu" else "depense", intention["montant"], intention["categorie"], intention["devise"])
        return (("Revenu noté : " if intention["sens"] == "revenu" else "Dépense notée : ") + _format_montant(intention["montant"], intention["devise"])
                + " (" + intention["categorie"] + "). Dis « bilan du budget » pour le total du mois."), True
    if genre == "budget_bilan":
        return bilan_budget(intention["portee"], m), False

    if genre == "veille_ajouter":
        if not intention["sujet"]:
            return "Quel sujet dois-je suivre ?", False
        return (("C'est ajouté à ta veille : « " + intention["sujet"] + " ». ") if veille_ajouter(intention["sujet"]) else "« " + intention["sujet"] + " » est déjà dans ta veille. ") \
            + "Dis « fais ma veille » pour les titres du moment.", True
    if genre == "veille_retirer":
        return (("« " + intention["sujet"] + " » est retiré de ta veille.", True) if veille_retirer(intention["sujet"])
                else ("« " + intention["sujet"] + " » n'est pas dans ta veille.", False))
    if genre == "veille_lire":
        import web
        sujets = veille_sujets()
        if not sujets:
            return "Ta veille est vide. Dis par exemple « ajoute le football à ma veille » ou « ajoute l'intelligence artificielle à ma veille ».", False
        blocs = []
        for sujet in sujets[:5]:
            try:
                rubriques = web.actualites_regionales(sujet, "CM", 3)
                titres = [i for _, infos in rubriques for i in infos][:3]
                blocs.append(sujet.capitalize() + " :\n" + "\n".join("• " + i["titre"] + (" (" + i["source"] + ")" if i.get("source") else "") for i in titres))
            except web.WebErreur as erreur:
                blocs.append(sujet.capitalize() + " : " + str(erreur))
                if getattr(erreur, "hors_ligne", False):
                    break
        return "Ta veille :\n\n" + "\n\n".join(blocs), False
    return None
