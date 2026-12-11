"""
Fonctions « assistant » de Crix, issues de tes exercices d'apprentissage, en version améliorée :

  - calculatrice sûre (plusieurs opérations, parenthèses, division par zéro gérée) ;
  - conseil selon la température annoncée ; conseil de batterie (seuils des exercices) ;
  - code d'accès (au lieu d'un mot de passe écrit dans le programme : le code est choisi par toi, stocké HACHÉ,
    jamais écrit dans l'historique) ;
  - configuration visible et modifiable à la voix ; statistiques de session ; au revoir ;
  - mémoire durable : « retiens que… », « que sais-tu de moi ? », « oublie… », « efface l'historique » ;
  - « connecte-toi à internet ».

Deux fonctions publiques : analyser(original, n) -> intention ou None ; executer(intention, ctx) -> (réponse, fait) ou None.
Ce module n'importe PAS intentions.py (intentions.py l'appelle).
"""

import ast
import hashlib
import hmac
import json
import operator
import os
import re
import secrets
import time
from datetime import datetime
from pathlib import Path

import actions
import memoire
import reglages
import web

FICHIER_ACCES = Path.home() / "Crix" / "acces.json"
_etat = {"verrouille": False, "essais": 0, "bloque_jusqua": 0.0, "secret": False, "commandes": 0, "debut": time.time(),
         "attente_code": None}


# ---------------------------------------------------------------------------
# Calculatrice sûre : on lit l'expression avec ast, on n'utilise JAMAIS eval()
# ---------------------------------------------------------------------------

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow}
_UNAIRES = {ast.UAdd: operator.pos, ast.USub: operator.neg}


class CalculErreur(Exception):
    pass


def _evaluer(noeud):
    if isinstance(noeud, ast.Expression):
        return _evaluer(noeud.body)
    if isinstance(noeud, ast.Constant) and isinstance(noeud.value, (int, float)) and not isinstance(noeud.value, bool):
        return noeud.value
    if isinstance(noeud, ast.UnaryOp) and type(noeud.op) in _UNAIRES:
        return _UNAIRES[type(noeud.op)](_evaluer(noeud.operand))
    if isinstance(noeud, ast.BinOp) and type(noeud.op) in _OPS:
        gauche, droite = _evaluer(noeud.left), _evaluer(noeud.right)
        if isinstance(noeud.op, ast.Pow) and (abs(droite) > 100 or abs(gauche) > 1e6):
            raise CalculErreur("Cette puissance est trop grande pour que je la calcule.")
        try:
            return _OPS[type(noeud.op)](gauche, droite)
        except ZeroDivisionError:
            raise CalculErreur("Division par zéro : ce calcul n'a pas de résultat.")
    raise CalculErreur("Je ne sais calculer que des nombres avec + − × ÷ ^ % et des parenthèses.")


def calculer(expression):
    """Renvoie le résultat (int ou float arrondi) ou lève CalculErreur."""
    expression = expression.replace(",", ".").replace("^", "**").replace("×", "*").replace("÷", "/").replace("−", "-")
    expression = re.sub(r"(?<=\d)\s*[x]\s*(?=[\d(])", "*", expression)
    if not re.fullmatch(r"[\d\s+\-*/().%]+", expression) or len(expression) > 120:
        raise CalculErreur("Je n'ai pas compris ce calcul.")
    try:
        resultat = _evaluer(ast.parse(expression.strip(), mode="eval"))
    except SyntaxError:
        raise CalculErreur("Ce calcul est mal écrit (vérifie les parenthèses et les opérateurs).")
    except RecursionError:
        raise CalculErreur("Ce calcul est trop compliqué.")
    if isinstance(resultat, float):
        resultat = int(resultat) if resultat == int(resultat) and abs(resultat) < 1e15 else round(resultat, 8)
    return resultat


def _formater_nombre(valeur):
    texte = str(valeur)
    if isinstance(valeur, int):
        return f"{valeur:,}".replace(",", " ")
    return texte.replace(".", ",")


_MOTS_CALCUL = [(r"\bmultiplie(?:e)? par\b", "*"), (r"\bfois\b", "*"), (r"\bdivise(?:e)? par\b", "/"), (r"\bsur\b", "/"),
                (r"\bplus\b", "+"), (r"\bmoins\b", "-"), (r"\bpuissance\b", "**"), (r"\bau carre\b", "**2"), (r"\bau cube\b", "**3"),
                (r"\bpour cent\b", "%"), (r"\bmodulo\b", "%")]


def _expression_depuis(n):
    expr = n
    for motif, signe in _MOTS_CALCUL:
        expr = re.sub(motif, " " + signe + " ", expr)
    expr = re.sub(r"\b(?:calcule|calculer|calcul|combien|font|fait|vaut|ca|fait|le resultat de|resultat|resous|egal|est ce que|quel est)\b", " ", expr)
    expr = re.sub(r"(\d)\s+(\d{3})\b", r"\1\2", expr)
    return expr.replace("=", " ").replace("?", " ").strip()


# ---------------------------------------------------------------------------
# Conseils (température, batterie)
# ---------------------------------------------------------------------------

def conseil_temperature(degres):
    if degres <= 0:
        return f"{degres} °C : il gèle. Couvre-toi bien (manteau, bonnet, gants)."
    if degres < 10:
        return f"{degres} °C : il fait froid. Mets un manteau."
    if degres < 18:
        return f"{degres} °C : il fait frais. Une veste légère suffit."
    if degres < 27:
        return f"{degres} °C : la température est agréable."
    if degres < 34:
        return f"{degres} °C : il fait chaud. Pense à boire de l'eau et à rester à l'ombre."
    return f"{degres} °C : il fait très chaud. Hydrate-toi souvent et évite l'effort en plein soleil."


def conseil_batterie(pourcentage, branche):
    """Seuils de ton exercice : critique < 20 %, correct de 20 à 70 %, bonne au-delà. Le conseil tient compte du chargeur."""
    if pourcentage is None:
        return ""
    if pourcentage < 20:
        return " Niveau critique : " + ("le PC est branché, laisse-le charger." if branche else "branche le chargeur sans attendre.")
    if pourcentage <= 70:
        return " Niveau correct" + ("." if branche else " ; pense à brancher le chargeur si tu travailles longtemps.")
    return " Niveau bon" + (" : tu peux débrancher le chargeur." if branche else ".")


# ---------------------------------------------------------------------------
# Code d'accès : haché (PBKDF2), jamais écrit en clair ni dans l'historique
# ---------------------------------------------------------------------------

def _hacher(code, sel):
    return hashlib.pbkdf2_hmac("sha256", code.encode("utf-8"), sel, 120_000).hex()


def code_defini():
    try:
        return bool(json.loads(FICHIER_ACCES.read_text(encoding="utf-8")).get("hash"))
    except (OSError, ValueError):
        return False


def definir_code(code):
    code = code.strip()
    if len(code) < 4:
        raise ValueError("Le code doit contenir au moins 4 caractères.")
    sel = secrets.token_bytes(16)
    FICHIER_ACCES.parent.mkdir(parents=True, exist_ok=True)
    FICHIER_ACCES.write_text(json.dumps({"sel": sel.hex(), "hash": _hacher(code, sel)}), encoding="utf-8")
    try:
        os.chmod(FICHIER_ACCES, 0o600)
    except OSError:
        pass


def verifier_code(code):
    try:
        donnees = json.loads(FICHIER_ACCES.read_text(encoding="utf-8"))
        return hmac.compare_digest(_hacher(code.strip(), bytes.fromhex(donnees["sel"])), donnees["hash"])
    except (OSError, ValueError, KeyError):
        return False


def retirer_code():
    FICHIER_ACCES.unlink(missing_ok=True)
    _etat["verrouille"] = False


def verrouiller():
    _etat["verrouille"] = True
    _etat["essais"] = 0


def est_verrouille():
    return _etat["verrouille"]


def message_secret():
    """Vrai UNE fois si le dernier message était un code : le serveur ne l'écrit alors ni dans l'historique ni en mémoire."""
    secret, _etat["secret"] = _etat["secret"], False
    return secret


def attend_code():
    """Vrai si le prochain message sera lu comme un code (Crix verrouillé, ou en train de recevoir un code)."""
    return _etat["verrouille"] or _etat["attente_code"] is not None


def garde(texte):
    """
    Appelée avant tout. Renvoie une réponse (str) si le message est consommé par le code d'accès
    (Crix verrouillé, ou Crix attend un nouveau code), sinon None.
    """
    if _etat["attente_code"] is not None and texte.strip():
        mode = _etat["attente_code"]
        _etat["secret"] = True
        if mode == "nouveau":
            try:
                definir_code(texte)
            except ValueError as erreur:
                _etat["attente_code"] = None
                return str(erreur) + " Redis « définis un code d'accès » pour réessayer."
            _etat["attente_code"] = None
            return "C'est enregistré (sous forme chiffrée). Dis « verrouille Crix » pour me verrouiller ; je demanderai ce code pour me déverrouiller."
        _etat["attente_code"] = None
        if verifier_code(texte):
            retirer_code()
            return "Code correct : l'accès par code est supprimé."
        return "Code incorrect : je ne supprime rien."
    if not _etat["verrouille"]:
        return None
    _etat["secret"] = True
    maintenant = time.time()
    if maintenant < _etat["bloque_jusqua"]:
        return "Trop d'essais. Réessaie dans " + str(int(_etat["bloque_jusqua"] - maintenant) + 1) + " secondes."
    if verifier_code(texte):
        _etat["verrouille"] = False
        _etat["essais"] = 0
        return "Accès autorisé. Bon retour !"
    _etat["essais"] += 1
    if _etat["essais"] >= 3:
        _etat["essais"] = 0
        _etat["bloque_jusqua"] = maintenant + 30
        return "Code incorrect trois fois. Je bloque les essais pendant 30 secondes."
    return "Crix est verrouillé. Donne le code d'accès (essai " + str(_etat["essais"]) + " sur 3)."


# ---------------------------------------------------------------------------
# Configuration à la voix
# ---------------------------------------------------------------------------

REGLAGES_NOMMES = [
    ("reveil_voix", r"reveil vocal|voix (?:au|du) reveil|salut(?:ation)? vocal\w*", "le réveil vocal"),
    ("reveil_actus", r"actualites? (?:au|du) reveil|actus (?:au|du) reveil|actualites? (?:de|au) demarrage", "les actualités au réveil"),
    ("reveil_wifi", r"reconnexion wi ?fi (?:au|du) reveil|wi ?fi (?:au|du) reveil", "la reconnexion Wi-Fi au réveil"),
    ("surveillance_wifi", r"surveillance (?:du )?wi ?fi|surveillance de la connexion", "la surveillance du Wi-Fi"),
    ("reveil", r"reveil|salutation au demarrage", "le réveil au lancement"),
    ("web", r"modules? (?:internet|web|connectes?)|acces (?:a )?internet|internet|\bweb\b", "les modules internet"),
]

_SENSIBLE = re.compile(r"malad|diagnos|depress|suicid|cancer|\bvih\b|religi|musulman|chretien|catholique|politi[qc]|parti |vote|salaire|dette|"
                       r"orientation|homosex|avort|drogue|casier|prison|police|viol|mot de passe|code secret|carte bancaire|\biban\b|\bpin\b", re.I)


def analyser(original, n, brut=None):
    """Reconnaît les demandes de ce module (texte normalisé n ; `brut` = phrase exacte, apostrophes comprises). Renvoie un dictionnaire ou None."""
    mots = n.split()
    brut = (brut if brut is not None else original).strip()

    # --- Quitter / au revoir
    if re.fullmatch(r"(?:au revoir|a bientot|a plus tard|a plus|bye|ciao|bonne nuit|bonne soiree|je pars|je m en vais|quitte|quitter|ferme toi)(?: crix)?\s*[!.?]*", n):
        return {"type": "au_revoir"}

    # --- Mode vocal / mode texte
    if re.search(r"\b(?:passe|passer|mets?|met|active|activer|bascule|basculer|lance|lancer|reviens)\b.*\b(?:vocal|vocale|voix|micro|parler|oral)\b|^parle moi(?: a voix haute| maintenant)?\s*[!.]*$|\bje veux (?:te )?parler\b", n) \
            and not re.search(r"\b(?:desactive|coupe|stop|arrete)\b|\bmode texte\b", n):
        return {"type": "voix_activer"}
    if re.search(r"\b(?:mode (?:texte|ecrit|silencieux)|(?:desactive|coupe|arrete|eteins)\w* (?:le )?(?:mode )?(?:vocal|voix|micro)|(?:desactive|coupe|arrete|stoppe)\w* (?:de )?parler|tais toi|passe en (?:mode )?(?:texte|ecrit))\b", n):
        return {"type": "voix_desactiver"}

    # --- Question honnête sur l'état de la voix (jamais inventée par le modèle) :
    # « pourquoi tu ne réponds pas en voix ? », « le mode vocal marche pas », « est-ce que la voix est active ? »
    if re.search(r"\b(?:vocal|voix|micro)\b", n) and re.search(
            r"\bpour ?quoi\b|\bcomment ca se fait\b|\b(?:ne )?(?:repond|reponds|marche|fonctionne)\w*\s*(?:pas|plus)?\b.{0,15}\b(?:vocal|voix|micro)\b"
            r"|\b(?:vocal|voix|micro)\b.{0,15}\b(?:marche|fonctionne|repond|reponds)\w*|\bca marche\b|\bproblem\w*\b|\bbug\w*\b"
            r"|\b(?:est[ -]?ce que|est|es|etes)\b.*\b(?:operationnel\w*|actif\w*|active\w*|disponible)\b", n):
        return {"type": "voix_diagnostic"}

    # --- Annuler les tâches en cours (créations de fichiers, sites, images)
    if re.search(r"\b(?:annule|annuler|arrete|arreter|stoppe|stopper|interromps|interrompre|abandonne)\b.*\b(?:tache|taches|creation|creations|travail|generation|ecriture|operation|operations)\b", n):
        return {"type": "tache_annuler"}

    # --- Code d'accès
    if re.search(r"\b(?:definis|defini|definir|change|changer|cree|creer|mets|mettre|configure|configurer|modifie|modifier)\b.*\b(?:code d acces|mot de passe|code secret)\b", n):
        return {"type": "code_definir"}
    if re.search(r"\b(?:supprime|supprimer|retire|retirer|enleve|enlever|desactive|desactiver)\b.*\b(?:code d acces|mot de passe|code secret|verrouillage)\b", n):
        return {"type": "code_retirer"}
    if re.search(r"\b(?:verrouille|verrouiller|bloque|bloquer|protege|proteger)\b.*\b(?:crix|toi|l acces|l assistant)\b|\bmets? toi en (?:veille|securite)\b", n) \
            and not re.search(r"\b(?:pc|ordinateur|ecran|session|windows)\b", n):
        return {"type": "verrouiller"}

    # --- Mémoire durable
    if re.search(r"\b(?:efface\w*|supprime\w*|vide\w*|reinitialise\w*|reset|nettoie\w*|purge\w*|remets? a zero|remise a zero|reinitialisation)\b.*\b(?:historique|conversation|discussion|echanges)\b", n) \
            or re.fullmatch(r"(?:nouvelle conversation|nouvelle discussion|on recommence|repars de zero|recommence a zero)\s*[!.?]*", n):
        return {"type": "memoire_effacer_historique"}
    if re.search(r"\b(?:efface\w*|supprime\w*|vide\w*|reinitialise\w*|reset|remets? a zero|remise a zero|oublie\w*)\b.*\b(?:toute |tout |ta |la |ma )?(?:memoire|tout)\b", n) \
            and not re.search(r"\b(?:fichier|projet|dossier)\b", n):
        return {"type": "memoire_tout_effacer"}
    retenir = re.match(r"^(?:s il te plait |stp |crix )?(?:retiens|retenir|memorise|memoriser|souviens toi|rappelle toi|n oublie pas|noublie pas|garde en memoire|enregistre en memoire)(?: bien)?(?: que| qu| ceci| ca| :)?\s+(.{3,})$", n)
    if retenir:
        debut = re.match(r"^(?:s'il te plaît |s'il te plait |stp |crix )?(?:retiens|retenir|mémorise|memorise|mémoriser|souviens-toi|souviens toi|rappelle-toi|rappelle toi|n'oublie pas|noublie pas|garde en mémoire|enregistre en mémoire)(?: bien)?(?: que| qu'|\s*:)?\s*", brut, re.I)
        fait = brut[debut.end():].strip(" .!") if debut else retenir.group(1)
        if fait:
            return {"type": "memoire_retenir", "fait": fait}
    if re.search(r"\b(?:que|qu est ce que|qu est ce qu)\s+(?:tu\s+)?sais(?:\s+tu)?\s+(?:de|sur)\s+moi\b|\bce que tu sais (?:de|sur) moi\b|\bque retiens tu\b|\bqu est ce que tu retiens\b|\b(?:montre|affiche|liste|lis)\b.*\b(?:ta memoire|ma fiche|ce que tu retiens|ce que tu sais)\b|\bqu as tu retenu\b", n):
        return {"type": "memoire_voir"}
    oubli = re.match(r"^(?:oublie|oublier)\s+(?:que |qu |le fait que |mon |ma |mes )?(.{2,})$", n)
    if oubli and not re.search(r"\b(?:tout|memoire|historique|conversation)\b", n):
        brut_oubli = re.match(r"^\s*(?:oublie|oublier)\s+(?:que |qu['’] |le fait que |mon |ma |mes )?(.{2,})$", brut, re.I)
        return {"type": "memoire_oublier", "sujet": (brut_oubli.group(1) if brut_oubli else oubli.group(1)).strip()}

    # --- Connexion à internet
    if re.search(r"\b(?:connecte|connecter|reconnecte|reconnecter|branche|rebranche|mets?|met)\b(?: toi| moi| le pc| l ordinateur| crix)?\s*(?:a|au|sur|en ligne|a un)\s*(?:internet|le net|le web|la toile|reseau)\b|\bva (?:en ligne|sur internet)\b|\bconnecte toi\b(?!.*\bwi ?-?fi\b)", n) \
            and not re.search(r"\b(?:peux|sais|capable)\b", n):
        return {"type": "connecter_internet"}

    # --- Calculatrice
    calcul = re.match(r"^(?:peux tu |pouvez vous |crix )?(?:calcule|calculer|calcul|combien (?:font|fait|vaut|ca fait|ca donne)|resous|quel est le resultat de|donne moi le resultat de|c est combien)\b(.*)$", n)
    if calcul and re.search(r"\d", n):
        return {"type": "calcul", "expression": _expression_depuis(n)}
    if re.fullmatch(r"[\d\s.,()+\-*/x×÷^%=?]+", n) and re.search(r"\d\s*[+\-*/x×÷^%]\s*[\d(]", n) and len(n) < 60:
        return {"type": "calcul", "expression": _expression_depuis(n)}

    # --- Température annoncée
    temp = re.search(r"\bil fait\s+(-?\d{1,2})\s*(?:°|deg|degre|degres|c\b)", n) or re.search(r"\b(-?\d{1,2})\s*(?:°|degres?)\s*(?:c\b|celsius)?\s*(?:dehors|aujourd hui|chez moi|ici)\b", n)
    if temp:
        return {"type": "temperature", "degres": int(temp.group(1))}

    # --- Configuration
    if re.search(r"\b(?:montre|affiche|donne|voir|quelle est|quels sont|liste)\b.*\b(?:ma |mes |ta |tes |la )?(?:configuration|reglages?|parametres?)\b", n):
        return {"type": "config_voir"}
    modif = re.match(r"^(?:peux tu )?(active|activer|desactive|desactiver|coupe|couper|allume|allumer|eteins|eteindre)\s+(?:le |la |les |l |mon |ma |mes )?(.+)$", n)
    if modif:
        cible = modif.group(2)
        for cle, motif, libelle in REGLAGES_NOMMES:
            if re.search(motif, cible):
                actif = modif.group(1).startswith(("active", "allume"))
                return {"type": "config_changer", "cle": cle, "valeur": actif, "libelle": libelle}

    # --- Rapport de données : « fais un rapport de ventes.csv », « analyse ce fichier excel »
    if re.search(r"\b(?:rapport|tableau de bord|dashboard|graphique|statistiques?|analyse|analyser|analyses|resume|resumer)\b", n) \
            and (re.search(r"\b(?:csv|excel|xlsx|tableur|donnees)\b", n) or re.search(r"[\w\-]+\.(?:csv|xlsx|xlsm)\b", n)):
        nom = re.search(r"([\w\-]+\.(?:csv|xlsx|xlsm))\b", original, re.I)
        return {"type": "rapport", "nom": nom.group(1) if nom else ""}

    # --- Statistiques de session
    if re.search(r"\bstatistiques?\b|\bcombien de commandes\b|\bbilan de (?:la |cette )?session\b|\bdepuis combien de temps (?:tu|crix)\b", n) and len(mots) <= 10:
        return {"type": "stats"}

    return None


def apprendre(texte):
    """
    Mémoire automatique : une phrase comme « j'habite à Douala » ou « j'aime le football » est retenue sans que tu le demandes.
    Les sujets sensibles (santé, religion, argent, secrets...) ne sont JAMAIS retenus automatiquement. Renvoie True si retenu.
    """
    phrase = " ".join(str(texte).split()).strip(" .!")
    if not phrase or phrase.endswith("?") or len(phrase) > 160 or _SENSIBLE.search(phrase):
        return False
    if re.match(r"^(?:moi,? )?(?:j'habite|j’habite|je vis|j'adore|j’adore|j'aime|j’aime|je préfère|je prefere|je travaille|j'étudie|j’étudie|je suis né|je suis nee|"
                r"mon anniversaire|ma couleur préférée|ma couleur preferee|mon (?:film|plat|sport|anime|jeu|groupe|chanteur|métier|metier|langage)(?: préféré| prefere)?\b.*\best\b)", phrase, re.I):
        return memoire.ajouter_fait(phrase)
    return False


# ---------------------------------------------------------------------------
# Exécution
# ---------------------------------------------------------------------------

def compter():
    _etat["commandes"] += 1


def _duree(secondes):
    minutes = int(secondes // 60)
    if minutes < 1:
        return "moins d'une minute"
    if minutes < 60:
        return str(minutes) + " minute" + ("s" if minutes > 1 else "")
    return str(minutes // 60) + " h " + str(minutes % 60).zfill(2)


def executer(intention, ctx):
    """Exécute une intention de ce module. Renvoie (réponse, action_faite) ou None si l'intention n'est pas la sienne."""
    genre = intention["type"]

    if genre == "au_revoir":
        heure = datetime.now().hour
        souhait = "Bonne nuit" if (heure >= 21 or heure < 5) else "Bonne soirée" if heure >= 18 else "Bonne journée"
        prenom = memoire.lire_profil().get("prenom")
        return "À bientôt" + (", " + prenom if prenom else "") + " ! " + souhait + ". Je reste disponible quand tu reviens.", False

    if genre == "voix_diagnostic":
        import parole
        actif = ctx.voix_etat() if hasattr(ctx, "voix_etat") else None
        morceaux = []
        if actif is True:
            morceaux.append("Le mode vocal est actif en ce moment : je t'écoute et je réponds à voix haute.")
        elif actif is False:
            morceaux.append("Le mode vocal est éteint en ce moment (je ne fais que lire et écrire). Dis « active le mode vocal » pour l'allumer.")
        else:
            morceaux.append("Par défaut je suis en mode texte. Dis « active le mode vocal » pour que je t'écoute et que je te réponde à voix haute.")
        morceaux.append("Parole (synthèse) : " + parole.diagnostic())
        morceaux.append("Écoute (micro) : nécessite les modules numpy, sounddevice et faster-whisper installés une fois (voir requirements.txt) ; "
                        "sans eux, je peux quand même PARLER (voix de Windows) mais pas t'écouter.")
        return " ".join(morceaux), False

    if genre in ("voix_activer", "voix_desactiver"):
        actif = genre == "voix_activer"
        if not ctx.voix(actif):
            return "Je ne peux pas changer le mode vocal d'ici. Utilise le bouton « Voix » en haut de la page.", False
        return (("Mode vocal en préparation : je charge la reconnaissance vocale (quelques secondes), puis je t'écoute et je réponds à voix haute."
                 if actif else "Mode texte : je ne parle plus ni n'écoute le micro. Dis « passe en vocal » pour revenir à la voix.")), True

    if genre == "tache_annuler":
        titres = ctx.annuler_taches()
        if not titres:
            return "Aucune tâche n'est en cours.", False
        return "J'arrête : " + ", ".join("« " + t + " »" for t in titres) + ". Elles s'interrompent dans un instant, sans rien enregistrer.", True

    if genre == "stop":
        titres = ctx.annuler_taches()
        return (("D'accord, j'arrête : " + ", ".join("« " + t + " »" for t in titres) + ".") if titres
                else "Je n'ai rien en cours. Je reste à l'écoute (je ne m'éteins pas : ferme la fenêtre du terminal pour m'arrêter)."), bool(titres)

    if genre == "calcul":
        try:
            resultat = calculer(intention["expression"])
        except CalculErreur as erreur:
            return str(erreur), False
        expression = re.sub(r"\s+", " ", intention["expression"]).replace("**", "^").replace("*", " × ").replace("/", " ÷ ")
        return "Résultat : " + re.sub(r"\s+", " ", expression).strip() + " = " + _formater_nombre(resultat), False

    if genre == "temperature":
        return conseil_temperature(intention["degres"]), False

    if genre == "code_definir":
        if code_defini() and not ctx.confirmer("Un code d'accès existe déjà. Je le remplace par un nouveau ?"):
            return "D'accord, je garde l'ancien code.", False
        _etat["attente_code"] = "nouveau"
        _etat["secret"] = False
        return "Quel code veux-tu utiliser ? (4 caractères minimum ; je ne l'écris ni dans l'historique ni à l'écran de façon lisible, et je le stocke chiffré.)", False
    if genre == "code_retirer":
        if not code_defini():
            return "Aucun code d'accès n'est défini.", False
        _etat["attente_code"] = "retirer"
        return "Pour supprimer le code d'accès, donne-moi d'abord le code actuel.", False
    if genre == "verrouiller":
        if not code_defini():
            return "Je n'ai pas encore de code d'accès. Dis d'abord « définis un code d'accès ».", False
        verrouiller()
        return "Crix est verrouillé. Donne le code d'accès pour le déverrouiller.", False

    if genre == "memoire_retenir":
        nouveau = memoire.ajouter_fait(intention["fait"])
        return ("C'est noté, je m'en souviendrai : « " + intention["fait"] + " ». Tu peux me demander ce que je sais de toi à tout moment."
                if nouveau else "Je le savais déjà : « " + intention["fait"] + " »."), False
    if genre == "memoire_voir":
        profil = memoire.lire_profil()
        faits = memoire.lire_faits()
        lignes = []
        if profil.get("prenom"):
            lignes.append("• Tu t'appelles " + profil["prenom"] + ".")
        lignes += ["• " + f for f in faits]
        if not lignes:
            return "Je ne sais encore rien sur toi. Dis par exemple « retiens que j'habite à Douala » ou « je m'appelle … ».", False
        return "Voici ce que je sais de toi :\n" + "\n".join(lignes) + "\n\nDis « oublie … » pour retirer un souvenir.", False
    if genre == "memoire_oublier":
        sujet = intention["sujet"]
        if re.search(r"\b(?:prenom|nom)\b", sujet):
            ecrit = memoire.lire_profil()
            if ecrit.get("prenom"):
                memoire.ecrire_profil(prenom="")
                return "C'est oublié : je ne connais plus ton prénom.", False
        retires = memoire.oublier_fait(sujet)
        return (("J'ai oublié " + str(retires) + " souvenir" + ("s" if retires > 1 else "") + " qui parlai" + ("ent" if retires > 1 else "t") + " de « " + sujet + " ».")
                if retires else "Je n'ai aucun souvenir qui correspond à « " + sujet + " »."), False
    if genre == "memoire_effacer_historique":
        if not ctx.confirmer("J'efface l'historique de nos conversations (le fichier et la conversation en cours). "
                             "Je garde ce que je sais de toi (prénom, souvenirs). Tu es d'accord ?"):
            return "D'accord, je garde l'historique.", False
        nombre = memoire.effacer_historique()
        ctx.conversation_effacee()
        return "L'historique est effacé (" + str(nombre) + " ligne" + ("s" if nombre > 1 else "") + "). Nous repartons sur une conversation neuve ; je me souviens toujours de ce que tu m'as demandé de retenir.", True
    if genre == "memoire_tout_effacer":
        if not ctx.confirmer("Je réinitialise TOUTE ma mémoire : historique, prénom et souvenirs. Cette action est définitive. Tu es d'accord ?"):
            return "D'accord, je ne touche pas à ma mémoire.", False
        memoire.tout_oublier()
        ctx.conversation_effacee()
        return "Ma mémoire est entièrement remise à zéro. Nous repartons de rien.", True

    if genre == "connecter_internet":
        try:
            if actions.internet_disponible():
                return "Internet est déjà disponible : je peux chercher sur le web et donner les actualités.", False
            if not ctx.confirmer("Internet est indisponible. J'essaie de me connecter à un de tes réseaux Wi-Fi connus. Tu es d'accord ?"):
                return "D'accord, je ne change pas de réseau.", False
            message = actions.wifi_connecter_connu()
            time.sleep(2)
            return message + (" Internet est maintenant disponible." if actions.internet_disponible() else " Internet n'est pas encore joignable : réessaie dans quelques secondes."), True
        except actions.ActionErreur as erreur:
            return str(erreur), False

    if genre == "config_voir":
        reg = reglages.lire()
        libelles = {cle: libelle for cle, _, libelle in REGLAGES_NOMMES}
        lignes = [("✔ " if reg[cle] else "✘ ") + libelles[cle][0].upper() + libelles[cle][1:]
                  for cle in ("reveil", "reveil_voix", "reveil_actus", "reveil_wifi", "surveillance_wifi", "web")]
        lignes.append("Modèle de texte : " + str(reg["modele_texte"]))
        lignes.append("Modèle de code : " + str(reg["modele_code"]) + " (qwen2.5-coder:3b s'il est installé)")
        lignes.append("Région des actualités : " + web.PAYS.get(reg["region_actus"], reg["region_actus"]) + " (puis Afrique, puis monde)")
        lignes.append("Code d'accès : " + ("défini" if code_defini() else "non défini"))
        return "Ma configuration :\n" + "\n".join(lignes) + "\n\nDis par exemple « désactive le réveil vocal » pour changer un réglage.", False
    if genre == "config_changer":
        reglages.ecrire(intention["cle"], intention["valeur"])
        return ("J'ai " + ("activé " if intention["valeur"] else "désactivé ") + intention["libelle"] + ". C'est enregistré dans reglages.json."), True

    if genre == "stats":
        return ("Session en cours depuis " + _duree(time.time() - _etat["debut"]) + " : " + str(_etat["commandes"]) +
                " commande" + ("s" if _etat["commandes"] > 1 else "") + " exécutée" + ("s" if _etat["commandes"] > 1 else "") + "."), False
    return None
