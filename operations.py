"""
Opérations sur le PC (Phase 2, suite) : modes, sauvegarde, surveillance, presse-papiers, doublons.

Mêmes principes de sécurité que pc.py : zones autorisées seulement, rien n'est supprimé (les doublons sont DÉPLACÉS dans
la corbeille de Crix, avec un journal pour les remettre), pas de shell, accord demandé avant tout ce qui modifie des fichiers.

    « mode travail » / « mode soirée » / « mode étude »    (tes routines du même nom passent avant les modes par défaut)
    « fais une sauvegarde »   « mes sauvegardes »   « restaure la dernière sauvegarde »
    « vérifie le système »    (alertes automatiques : batterie faible, disque presque plein)
    « résume ce que j'ai copié »   « traduis le texte copié en anglais »   « corrige le texte copié »
    « cherche les doublons »   « mes plus gros fichiers »   « nettoie les doublons »   « restaure la corbeille »
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

import actions
import outils
import pc

MODES = {
    "travail": ["ouvre chrome", "ouvre l'explorateur", "baisse le volume"],
    "etude": ["ouvre word", "ouvre chrome", "baisse le volume"],
    "soiree": ["ferme chrome", "ferme word", "ferme excel", "ferme powerpoint"],
    "detente": ["ferme word", "ferme excel", "ferme powerpoint", "ouvre chrome"],
}
_MODES_NOMS = {"travail": "travail", "boulot": "travail", "etude": "etude", "etudes": "etude", "revision": "etude", "revisions": "etude",
               "soiree": "soiree", "nuit": "soiree", "detente": "detente", "repos": "detente", "pause": "detente"}
PROFILS_RESERVES = {"vocal", "texte", "voix", "ecrit", "etudiant", "developpeur", "dev", "createur", "normal", "standard", "creatif", "professionnel"}

_memoire = {"doublons": [], "alertes": {}}


def _racine_crix():
    return Path.home() / "Crix"


# ---------------------------------------------------------------------------
# Sauvegarde
# ---------------------------------------------------------------------------

def dossier_sauvegardes():
    return _racine_crix() / "sauvegardes"


def creer_sauvegarde(maintenant=None):
    """Zip de l'espace de travail dans Crix/sauvegardes/. Vérifie l'archive. Renvoie (chemin, nombre de fichiers, taille en octets)."""
    racine = outils.DOSSIER_TRAVAIL.resolve()
    if not racine.is_dir():
        raise actions.ActionErreur("Il n'y a encore rien à sauvegarder : mon espace de travail est vide.")
    maintenant = maintenant or datetime.now()
    dossier = dossier_sauvegardes()
    dossier.mkdir(parents=True, exist_ok=True)
    cible = dossier / ("espace_" + maintenant.strftime("%Y%m%d_%H%M%S") + ".zip")
    nombre = 0
    with zipfile.ZipFile(cible, "w", zipfile.ZIP_DEFLATED) as archive:
        for chemin in sorted(racine.rglob("*")):
            if chemin.is_file() and not chemin.name.startswith("."):
                archive.write(chemin, chemin.relative_to(racine).as_posix())
                nombre += 1
    if nombre == 0:
        cible.unlink(missing_ok=True)
        raise actions.ActionErreur("Il n'y a encore aucun fichier à sauvegarder.")
    with zipfile.ZipFile(cible) as archive:
        if archive.testzip() is not None:
            raise actions.ActionErreur("La sauvegarde est abîmée : je ne la garde pas.")
    return cible, nombre, cible.stat().st_size


def copier_sauvegarde_externe(archive):
    """Si reglages.json contient \"dossier_sauvegarde\" (ex. une clé USB), y copie aussi l'archive. Renvoie le dossier ou None."""
    import reglages
    destination = str(reglages.lire().get("dossier_sauvegarde", "")).strip()
    if not destination:
        return None
    dossier = Path(destination)
    if not dossier.is_dir():
        raise actions.ActionErreur("Le dossier de sauvegarde « " + destination + " » est introuvable (clé USB branchée ?).")
    shutil.copy2(archive, dossier / Path(archive).name)
    return dossier


def lister_sauvegardes():
    dossier = dossier_sauvegardes()
    return sorted(dossier.glob("espace_*.zip"), reverse=True) if dossier.is_dir() else []


def restaurer_sauvegarde(maintenant=None):
    """Extrait la dernière sauvegarde dans un NOUVEAU dossier (rien n'est écrasé). Renvoie (dossier, nombre)."""
    sauvegardes = lister_sauvegardes()
    if not sauvegardes:
        raise actions.ActionErreur("Je n'ai aucune sauvegarde. Dis d'abord « fais une sauvegarde ».")
    maintenant = maintenant or datetime.now()
    destination = _racine_crix() / ("restauration_" + maintenant.strftime("%Y%m%d_%H%M%S"))
    destination.mkdir(parents=True, exist_ok=True)
    nombre = 0
    with zipfile.ZipFile(sauvegardes[0]) as archive:
        for info in archive.infolist():
            cible = (destination / info.filename).resolve()
            if info.is_dir() or destination.resolve() not in cible.parents:
                continue                      # protection contre les chemins piégés (../)
            cible.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, open(cible, "wb") as sortie:
                shutil.copyfileobj(source, sortie)
            nombre += 1
    return destination, nombre


def _taille(octets):
    for unite in ("o", "Ko", "Mo", "Go"):
        if octets < 1024 or unite == "Go":
            return (str(int(octets)) if unite == "o" else f"{octets:.1f}".replace(".", ",")) + " " + unite
        octets /= 1024


# ---------------------------------------------------------------------------
# Surveillance du système
# ---------------------------------------------------------------------------

def verifier_systeme():
    """Renvoie (alertes, constats) : alertes = problèmes ; constats = lignes d'état pour « vérifie le système »."""
    alertes, constats = [], []
    try:
        etat = actions.batterie()
        if etat["pourcentage"] is not None:
            constats.append("Batterie : " + str(etat["pourcentage"]) + " %" + (" (sur secteur)" if etat["branche"] else " (sur batterie)" if etat["branche"] is False else ""))
            if etat["branche"] is False and etat["pourcentage"] <= 20:
                alertes.append(("batterie", "Batterie faible : " + str(etat["pourcentage"]) + " %. Branche le chargeur."))
    except actions.ActionErreur:
        pass
    try:
        usage = shutil.disk_usage(Path.home())
        libre = usage.free / usage.total
        constats.append("Disque : " + _taille(usage.free) + " libres sur " + _taille(usage.total) + " (" + str(int(round(libre * 100))) + " %)")
        if libre < 0.10 or usage.free < 5 * 1024 ** 3:
            alertes.append(("disque", "Le disque est presque plein : il reste " + _taille(usage.free) + ". Dis « mes plus gros fichiers » ou « cherche les doublons »."))
    except OSError:
        pass
    return alertes, constats


def alertes_a_signaler(maintenant=None, intervalle=3600):
    """Alertes nouvelles (une même alerte n'est répétée qu'après `intervalle` secondes). Appelée par le serveur."""
    maintenant = time.time() if maintenant is None else maintenant
    sortie = []
    for cle, texte in verifier_systeme()[0]:
        if maintenant - _memoire["alertes"].get(cle, 0) >= intervalle:
            _memoire["alertes"][cle] = maintenant
            sortie.append(texte)
    return sortie


# ---------------------------------------------------------------------------
# Presse-papiers
# ---------------------------------------------------------------------------

def lire_presse_papiers():
    """Texte copié, ou chaîne vide. Windows : PowerShell (sans shell) ; sinon xclip / xsel / wl-paste s'ils existent."""
    commandes = ([["powershell", "-NoProfile", "-NonInteractive", "-Command", "Get-Clipboard -Raw"]] if os.name == "nt"
                 else [["wl-paste", "--no-newline"], ["xclip", "-selection", "clipboard", "-o"], ["xsel", "-b", "-o"]])
    for commande in commandes:
        try:
            r = subprocess.run(commande, capture_output=True, text=True, timeout=6, encoding="utf-8", errors="replace")
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            continue
    return ""


ACTIONS_TEXTE = {
    "resumer": "Résume ce texte en français en 3 à 5 phrases claires, sans rien inventer.",
    "corriger": "Corrige l'orthographe, la grammaire et la ponctuation de ce texte sans changer son sens ni son ton. Réponds uniquement avec le texte corrigé.",
    "expliquer": "Explique ce texte simplement, en français, comme à un débutant. Si c'est du code, explique ce qu'il fait étape par étape.",
    "reformuler": "Reformule ce texte de façon plus claire et plus professionnelle. Réponds uniquement avec la nouvelle version.",
}


# ---------------------------------------------------------------------------
# Doublons et gros fichiers (zones autorisées seulement)
# ---------------------------------------------------------------------------

def _parcourir(zones, delai=20.0, profondeur=6):
    debut = time.time()
    for zone in zones:
        for racine, sous_dossiers, fichiers in os.walk(zone):
            sous_dossiers[:] = [d for d in sous_dossiers if not d.startswith(".") and d.lower() not in {"node_modules", "__pycache__", "site-packages", "crix_corbeille"}]
            if len(Path(racine).relative_to(zone).parts) >= profondeur or time.time() - debut > delai:
                sous_dossiers[:] = []
            for nom in fichiers:
                chemin = Path(racine) / nom
                if nom.startswith(".") or chemin.suffix.lower() == ".lnk":
                    continue
                try:
                    yield chemin, chemin.stat()
                except OSError:
                    continue
            if time.time() - debut > delai:
                return


def _empreinte(chemin, complet=False):
    h = hashlib.sha1()
    try:
        with open(chemin, "rb") as f:
            if not complet:
                h.update(f.read(65536))
            else:
                for bloc in iter(lambda: f.read(1 << 20), b""):
                    h.update(bloc)
    except OSError:
        return None
    return h.hexdigest()


def trouver_doublons(zones=None, taille_min=1024):
    """Groupes de fichiers identiques : [[chemin, ...], ...] (le plus ancien en premier). Ne modifie rien."""
    zones = zones if zones is not None else pc.zones_autorisees()
    par_taille = {}
    for chemin, info in _parcourir(zones):
        if info.st_size >= taille_min:
            par_taille.setdefault(info.st_size, []).append((chemin, info.st_mtime))
    groupes = []
    for taille, candidats in par_taille.items():
        if len(candidats) < 2:
            continue
        partiel = {}
        for chemin, date in candidats:
            e = _empreinte(chemin)
            if e:
                partiel.setdefault(e, []).append((chemin, date))
        for membres in partiel.values():
            if len(membres) < 2:
                continue
            complet = {}
            for chemin, date in membres:
                e = _empreinte(chemin, True)
                if e:
                    complet.setdefault(e, []).append((chemin, date))
            for identiques in complet.values():
                if len(identiques) >= 2:
                    identiques.sort(key=lambda cd: (cd[1], len(str(cd[0]))))
                    groupes.append([c for c, _ in identiques])
    groupes.sort(key=lambda g: -g[0].stat().st_size * (len(g) - 1))
    return groupes


def gros_fichiers(zones=None, nombre=10):
    zones = zones if zones is not None else pc.zones_autorisees()
    trouves = sorted(((info.st_size, chemin) for chemin, info in _parcourir(zones)), reverse=True)
    return trouves[:nombre]


def corbeille():
    return _racine_crix() / "corbeille"


def _journal_corbeille():
    return _racine_crix() / "journal_corbeille.json"


def mettre_en_corbeille(groupes, maintenant=None):
    """Déplace tous les exemplaires SAUF le premier de chaque groupe dans Crix/corbeille/. Renvoie (nombre, octets libérés)."""
    maintenant = maintenant or datetime.now()
    dossier = corbeille() / maintenant.strftime("%Y%m%d_%H%M%S")
    journal, octets = [], 0
    for groupe in groupes:
        for chemin in groupe[1:]:
            if not chemin.is_file() or not pc._dans_zone(chemin):
                continue
            taille = chemin.stat().st_size
            cible = pc._libre(dossier / chemin.name)
            dossier.mkdir(parents=True, exist_ok=True)
            shutil.move(str(chemin), str(cible))
            journal.append({"de": str(chemin), "vers": str(cible)})
            octets += taille
    if journal:
        _journal_corbeille().parent.mkdir(parents=True, exist_ok=True)
        ancien = []
        try:
            ancien = json.loads(_journal_corbeille().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        _journal_corbeille().write_text(json.dumps(ancien + journal, ensure_ascii=False), encoding="utf-8")
    return len(journal), octets


def restaurer_corbeille():
    """Remet à leur place les fichiers de la corbeille de Crix. Renvoie le nombre de fichiers remis."""
    try:
        journal = json.loads(_journal_corbeille().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise actions.ActionErreur("La corbeille de Crix est vide : il n'y a rien à restaurer.")
    remis = 0
    for ligne in reversed(journal):
        source, origine = Path(ligne["vers"]), Path(ligne["de"])
        if source.is_file() and pc._dans_zone(origine.parent):
            origine.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(pc._libre(origine)))
            remis += 1
    _journal_corbeille().unlink(missing_ok=True)
    return remis


# ---------------------------------------------------------------------------
# Reconnaissance des phrases
# ---------------------------------------------------------------------------

def analyser(original, n):
    if re.search(r"\b(?:diagnostic|diagnostique|diagnostiquer|etat|qualite|test|teste|tester|verifie|verifier|analyse)\w*\b.*\b(?:connexion|reseau|wifi|wi fi|internet|signal|debit|ping)\b", n) \
            or re.search(r"\b(?:ping|latence)\b", n) or re.search(r"\b(?:ma connexion|mon internet|mon wifi|mon reseau)\b.*\b(?:lent|lente|marche|fonctionne|coupe|bug|probleme)\w*|\bpourquoi\b.*\b(?:pas d internet|internet (?:ne marche|ne fonctionne|est lent|coupe)|wifi (?:ne marche|ne fonctionne|est lent))", n):
        return {"type": "reseau_diagnostic"}
    if re.search(r"\b(?:html|css|js|javascript|php|formulaire|page|site|code|programme|application|appli)\b", n):
        pass                                  # « recrée le formulaire identique à l'image » = créer une page, pas copier le fichier
    elif (re.search(r"\b(?:recree|recopie|duplique|clone|reproduis|copie)\w*\b.*\b(?:a l identique|identique|tel quel|exactement|copie conforme)\b", n)
            or re.match(r"^(?:fais|fait|cree)\s+(?:moi\s+)?une copie\b.*\b(?:fichier|zip|archive)\b", n)
            or re.match(r"^(?:duplique|clone)\s+(?:ce|cet|cette|le|mon)\s+(?:fichier|zip|archive)\b", n)) and re.search(r"\b(?:fichier|zip|archive|ce|cet|cette|le)\b", n):
        return {"type": "fichier_dupliquer", "zip": bool(re.search(r"\b(?:zip|archive)\b", n))}
    m = re.match(r"^(?:active |lance |passe en |passe au |mets? |met |demarre |enclenche )?(?:le |en )?mode\s+([a-z]+)\s*[!.]*$", n)
    if m and m.group(1) not in PROFILS_RESERVES:
        nom = _MODES_NOMS.get(m.group(1))
        return {"type": "mode_lancer", "mode": nom or m.group(1)}
    if re.search(r"\b(?:liste|quels sont|mes) (?:des |les |mes )?modes\b", n):
        return {"type": "modes_liste"}

    if re.match(r"^(?:fais|fait|lance|effectue|cree|creer|prepare)\s+(?:moi\s+)?(?:une |la )?(?:nouvelle )?sauvegarde\b", n) \
            or re.match(r"^sauvegarde\s*(?:mes projets|tout|mon travail|mes fichiers|l espace de travail|crix|maintenant)?\s*[!.]*$", n) \
            or re.match(r"^(?:sauvegarde|backup)\s+(?:de )?(?:mes projets|mon travail|mon espace)\b", n):
        return {"type": "sauvegarde_creer"}
    if re.search(r"\b(?:mes sauvegardes|liste des sauvegardes|quelles sauvegardes|derniere sauvegarde)\b", n) and not re.search(r"\brestaur", n):
        return {"type": "sauvegardes_voir"}
    if re.search(r"\b(?:restaure|restaurer|recupere|recuperer|retrouve|rends moi)\b.*\bsauvegarde\b", n):
        return {"type": "sauvegarde_restaurer"}

    if re.search(r"\b(?:verifie|controle|diagnostique|analyse|surveille|check)\w*\b.*\b(?:systeme|pc|ordinateur|machine)\b|\balertes? (?:du |de |systeme)\b|\bmon pc va bien\b|\btout va bien (?:sur )?(?:le |mon )?(?:pc|systeme)\b", n) \
            and not re.search(r"\b(?:wifi|internet|fichier|fichiers)\b", n):
        return {"type": "systeme_verifier"}

    m = re.search(r"\b(?:ce que j ai copie|le texte copie|le presse[ -]papiers?|le contenu copie|ce que j ai dans le presse[ -]papiers?|mon presse[ -]papiers?|la selection copiee|ce texte copie)\b", n)
    if m:
        for action, motif in (("resumer", r"\b(?:resume|resumer|synthetise|synthese)\w*\b"), ("corriger", r"\b(?:corrige|corriger|orthographe)\w*\b"),
                              ("expliquer", r"\b(?:explique|expliquer|decris|que veut dire|signifie)\w*\b"), ("reformuler", r"\b(?:reformule|reformuler|ameliore|ameliorer|reecris|reecrire)\w*\b")):
            if re.search(motif, n):
                return {"type": "presse_papiers", "action": action}
        t = re.search(r"\b(?:traduis|traduire|traduction)\b.*?(?:en|vers)\s+(anglais|francais|espagnol|allemand|italien|portugais|arabe|chinois|japonais|russe|turc|neerlandais)\b", n)
        if t:
            return {"type": "presse_papiers", "action": "traduire", "langue": t.group(1)}
        if re.search(r"\b(?:traduis|traduire|traduction)\b", n):
            return {"type": "presse_papiers", "action": "traduire", "langue": "anglais"}
        if re.search(r"\b(?:que contient|qu est ce qu il y a|montre|affiche|lis|lire|quel est)\b", n):
            return {"type": "presse_papiers", "action": "voir"}

    if re.search(r"\bdoublons?\b|\bfichiers? (?:en double|identiques?|dupliques?)\b", n):
        if re.search(r"\b(?:restaure|restaurer|remets?|annule|annuler)\b", n):
            return {"type": "corbeille_restaurer"}
        if re.search(r"\b(?:nettoie|nettoyer|supprime|supprimer|elimine|eliminer|enleve|enlever|deplace|deplacer|efface|effacer|retire|retirer|range|ranger)\b", n):
            return {"type": "doublons_nettoyer"}
        return {"type": "doublons_chercher"}
    if re.search(r"\b(?:gros|lourds?|volumineux|plus grands?)\s+fichiers?\b|\bfichiers? (?:les )?(?:plus )?(?:gros|lourds|volumineux)\b|\bqu est ce qui (?:prend|occupe) (?:de la )?(?:place|espace)\b|\bqu est ce qui remplit\b", n):
        return {"type": "gros_fichiers"}
    if re.search(r"\b(?:restaure|restaurer|remets?|annule|annuler)\b.*\b(?:corbeille|nettoyage)\b", n):
        return {"type": "corbeille_restaurer"}
    return None


# ---------------------------------------------------------------------------
# Exécution
# ---------------------------------------------------------------------------

GENRES = {"modes_liste", "sauvegarde_creer", "sauvegardes_voir", "sauvegarde_restaurer", "systeme_verifier", "presse_papiers", "doublons_chercher",
          "doublons_nettoyer", "gros_fichiers", "corbeille_restaurer", "fichier_dupliquer", "reseau_diagnostic"}


def executer(intention, ctx):
    """Renvoie (réponse, action_faite) ou None. « mode_lancer » est traité par commandes.py (il réutilise les routines)."""
    genre = intention["type"]
    if genre not in GENRES:
        return None

    if genre == "reseau_diagnostic":
        import actions
        return actions.diagnostic_reseau(), False

    if genre == "fichier_dupliquer":
        import projets
        recent = ctx.fichier_recent()
        if not recent or not Path(recent).is_file():
            return "Joins d'abord le fichier à recopier (trombone), puis redis-le-moi.", False
        source = Path(recent)
        dossier = outils.DOSSIER_TRAVAIL.resolve() / projets.prefixe()
        dossier.mkdir(parents=True, exist_ok=True)
        if intention["zip"] and source.suffix.lower() != ".zip":
            cible, action = pc._libre(dossier / (source.stem + ".zip")), "compresse"
        else:
            cible, action = pc._libre(dossier / (source.stem + "-copie" + source.suffix)), "recopie"
        if not ctx.confirmer("Je " + action + " « " + source.name + " » sous le nom « " + cible.name + " » dans mon espace de travail (copie exacte, l'original n'est pas touché). Tu es d'accord ?"):
            return "D'accord, je ne copie rien.", False
        if action == "compresse":
            with zipfile.ZipFile(cible, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.write(source, source.name)
        else:
            shutil.copy2(source, cible)
        ctx.fichiers_changes()
        return "Fait : « " + cible.name + " » est une copie exacte (" + _taille(cible.stat().st_size) + "). Elle est dans l'onglet Fichiers.", True

    if genre == "modes_liste":
        import routines
        lignes = ["Modes disponibles (dis « mode travail », « mode étude », « mode soirée », « mode détente ») :"]
        for nom, etapes in MODES.items():
            perso = routines.obtenir(nom)
            lignes.append("• " + nom + " : " + " ; ".join((perso or {"etapes": etapes})["etapes"]) + (" (ta routine)" if perso else ""))
        lignes.append("Pour personnaliser un mode : « crée une routine travail : ouvre chrome, ouvre l'explorateur ».")
        return "\n".join(lignes), False

    if genre == "sauvegarde_creer":
        try:
            archive, nombre, taille = creer_sauvegarde()
            extra = copier_sauvegarde_externe(archive)
        except actions.ActionErreur as erreur:
            return str(erreur), False
        return ("Sauvegarde faite : " + str(nombre) + " fichier(s), " + _taille(taille) + ", archive vérifiée.\n"
                "Emplacement : Crix/sauvegardes/" + archive.name + (" ; copie aussi dans « " + str(extra) + " »." if extra else
                " (tu peux ajouter \"dossier_sauvegarde\" dans reglages.json pour en copier aussi une sur une clé USB).")), True
    if genre == "sauvegardes_voir":
        liste = lister_sauvegardes()
        if not liste:
            return "Je n'ai encore aucune sauvegarde. Dis « fais une sauvegarde ».", False
        return "Tes sauvegardes (de la plus récente à la plus ancienne) :\n" + "\n".join(
            "• " + p.name + " — " + _taille(p.stat().st_size) for p in liste[:8]), False
    if genre == "sauvegarde_restaurer":
        if not ctx.confirmer("Je restaure la dernière sauvegarde dans un NOUVEAU dossier (Crix/restauration_…). Rien n'est écrasé. Tu es d'accord ?"):
            return "D'accord, je ne restaure rien.", False
        try:
            dossier, nombre = restaurer_sauvegarde()
        except actions.ActionErreur as erreur:
            return str(erreur), False
        return "Restauré : " + str(nombre) + " fichier(s) dans « " + str(dossier) + " ». Tes fichiers actuels n'ont pas été touchés ; copie ce dont tu as besoin.", True

    if genre == "systeme_verifier":
        alertes, constats = verifier_systeme()
        lignes = ["Vérification du système :"] + ["• " + c for c in constats]
        lignes += ["⚠ " + t for _, t in alertes] if alertes else ["Tout est en ordre."]
        return "\n".join(lignes), False

    if genre == "presse_papiers":
        texte = lire_presse_papiers()
        if not texte:
            return "Le presse-papiers est vide (ou je ne peux pas le lire). Copie un texte avec Ctrl+C puis redis-le-moi.", False
        if intention["action"] == "voir":
            return "Voici ce que tu as copié (" + str(len(texte)) + " caractères) :\n" + texte[:1500] + ("…" if len(texte) > 1500 else ""), False
        import cerveau
        consigne = ("Traduis ce texte en " + intention.get("langue", "anglais") + ". Réponds uniquement avec la traduction."
                    if intention["action"] == "traduire" else ACTIONS_TEXTE[intention["action"]])
        try:
            return cerveau.travailler_texte(consigne, texte), False
        except cerveau.CerveauErreur as erreur:
            return str(erreur), False

    if genre == "doublons_chercher":
        groupes = trouver_doublons()
        _memoire["doublons"] = groupes
        if not groupes:
            return "Aucun doublon trouvé dans tes dossiers (Documents, Téléchargements, Bureau, Images, Musique, Vidéos).", False
        gain = sum(g[0].stat().st_size * (len(g) - 1) for g in groupes)
        lignes = ["J'ai trouvé " + str(len(groupes)) + " groupe(s) de fichiers identiques, soit " + _taille(gain) + " récupérables :"]
        for g in groupes[:6]:
            lignes.append("• " + g[0].name + " — " + str(len(g)) + " exemplaires (" + _taille(g[0].stat().st_size) + " chacun) : " + " | ".join(str(p.parent) for p in g[:3]))
        lignes.append("Dis « nettoie les doublons » : je garde le plus ancien exemplaire et je déplace les autres dans ma corbeille (rien n'est supprimé, tu pourras restaurer).")
        return "\n".join(lignes), False
    if genre == "doublons_nettoyer":
        groupes = _memoire["doublons"] or trouver_doublons()
        groupes = [[c for c in g if c.is_file()] for g in groupes]
        groupes = [g for g in groupes if len(g) >= 2]
        if not groupes:
            return "Je n'ai aucun doublon à nettoyer. Dis « cherche les doublons » pour lancer une recherche.", False
        nombre = sum(len(g) - 1 for g in groupes)
        gain = sum(g[0].stat().st_size * (len(g) - 1) for g in groupes)
        if not ctx.confirmer("Je déplace " + str(nombre) + " doublon(s) (" + _taille(gain) + ") dans la corbeille de Crix, en gardant un exemplaire de chaque fichier. "
                             "Rien n'est supprimé. Tu es d'accord ?"):
            return "D'accord, je ne touche à rien.", False
        deplaces, octets = mettre_en_corbeille(groupes)
        _memoire["doublons"] = []
        ctx.fichiers_changes()
        return "C'est fait : " + str(deplaces) + " doublon(s) déplacé(s) (" + _taille(octets) + "). Dis « restaure la corbeille » pour tout remettre.", deplaces > 0
    if genre == "corbeille_restaurer":
        try:
            return "Corbeille restaurée : " + str(restaurer_corbeille()) + " fichier(s) remis à leur place.", True
        except actions.ActionErreur as erreur:
            return str(erreur), False
    if genre == "gros_fichiers":
        trouves = gros_fichiers()
        if not trouves:
            return "Je n'ai trouvé aucun fichier dans mes zones autorisées.", False
        return "Tes plus gros fichiers :\n" + "\n".join("• " + _taille(t) + " — " + str(c) for t, c in trouves), False
    return None
