"""
Atelier de Crix : créativité, apprentissage, et deux idées inspirées de Claude Code.

    « explique le fichier script.py »            « trouve les erreurs dans script.py »
    « fais un quiz sur la photosynthèse »        « les réponses du quiz »
    « donne-moi des idées de nom pour une boutique de chaussures »    « un slogan pour ma boutique »
    « plan d'exposé sur le Cameroun »            « script de vidéo sur le montage mobile »     « légende pour ma photo de plage »
    « compare Python et JavaScript »
    « passe en mode développeur » (étudiant, créateur, professionnel, normal)
  Inspiré de Claude Code :
    « plan : crée un projet blog puis crée une page web puis range mes fichiers »  -> Crix montre le plan SANS rien faire ;
                                                                                       « exécute le plan » le lance (avec ton accord) ; « annule le plan » l'oublie
    « consigne du projet : toujours des commentaires en français »  -> écrit dans CRIX.md du projet ouvert, relu à chaque réponse

Le modèle ne fait que parler : il propose, tu décides. Les erreurs de syntaxe Python/JSON sont trouvées par le code (fiable), pas par le modèle.
"""

import ast
import json
import re
from pathlib import Path

import outils
import projets

_etat = {"quiz": []}

LANGUES_MODE = {"etudiant": "etudiant", "developpeur": "developpeur", "dev": "developpeur", "createur": "createur", "creatif": "createur",
                "professionnel": "professionnel", "normal": "normal", "standard": "normal"}

IDEES = {
    "nom": ("Propose 8 idées de noms originaux, courts et faciles à retenir pour : {sujet}. Une idée par ligne, avec quelques mots pour expliquer le choix.", "Idées de noms"),
    "slogan": ("Propose 6 slogans percutants (moins de 8 mots chacun) pour : {sujet}. Un par ligne.", "Slogans"),
    "plan": ("Écris un plan d'exposé clair sur : {sujet}. Introduction, 3 à 4 parties avec sous-points, conclusion. Une ligne par point.", "Plan d'exposé"),
    "script": ("Écris le script d'une vidéo courte (60 à 90 secondes) sur : {sujet}. Donne : accroche (3 secondes), 3 à 4 scènes avec ce qu'on voit et ce qu'on dit, puis la conclusion avec appel à l'action.", "Script de vidéo"),
    "legende": ("Écris 3 légendes courtes et accrocheuses pour un post sur : {sujet}. Pour chacune, ajoute 5 hashtags pertinents.", "Légendes et hashtags"),
    "prompt": ("Écris un prompt détaillé et structuré, prêt à copier-coller dans une IA, d'après cette demande. Garde TOUS les détails fournis (lieux, couleurs, objets, ambiance, style, format) "
               "et organise-les clairement (sujet principal, décor, personnages, style, lumière, format). Réponds uniquement avec le prompt. Demande : {sujet}", "Prompt"),
    "idees": ("Donne 8 idées originales et concrètes autour de : {sujet}. Une idée par ligne.", "Idées"),
}


def _nom_fichier(texte):
    m = re.search(r"([\w\-.]+\.(?:py|js|json|html|css|txt|md|csv|sql|bat|ps1|xml|yaml|yml))\b", texte, re.I)
    return m.group(1).strip() if m else None


def analyser(original, n):
    """Intentions de l'atelier (texte normalisé n) ou None."""
    m = re.match(r"^(?:passe|mets?|met|active|bascule)\s+(?:en |au |le )?mode\s+(etudiant|developpeur|dev|createur|creatif|professionnel|normal|standard)\s*[!.]*$", n)
    if m:
        return {"type": "profil_changer", "mode": LANGUES_MODE[m.group(1)]}
    if re.search(r"\b(?:quel est mon mode|dans quel mode (?:es tu|suis je)|mon mode actuel)\b", n):
        return {"type": "profil_voir"}

    # --- Inspiré de Claude Code : consignes de projet
    m = re.match(r"^(?:ajoute |note |enregistre )?(?:une |la )?consigne (?:du |pour le |au )?projet\s*[:,\-]\s*(.+)$", n) \
        or re.match(r"^(?:dans ce projet|pour ce projet)\s*[:,]\s*(.+)$", n)
    if m:
        brut = original[m.start(1):m.end(1)] if len(original) == len(n) else m.group(1)
        return {"type": "consigne_ajouter", "texte": brut.strip(" .")}
    if re.search(r"\b(?:consignes?|instructions?)\s+(?:du |de ce |pour le )?projet\b", n) and re.search(r"\b(?:montre|affiche|quelles|liste|voir|lis)\w*\b", n):
        return {"type": "consignes_voir"}

    # --- Inspiré de Claude Code : mode plan
    m = re.match(r"^(?:plan|plan d action|fais (?:d abord |moi )?(?:un )?plan|montre(?: moi)? (?:d abord )?le plan|planifie|prepare le plan)\s*(?:pour|de|du)?\s*[:,\-]\s*(.+)$", n)
    if m:
        brut = original[m.start(1):m.end(1)] if len(original) == len(n) else m.group(1)
        return {"type": "plan_creer", "texte": brut.strip()}
    if re.match(r"^(?:execute|lance|applique|valide|vas y|go|fais)\s*(?:le |ce |mon )?(?:plan)?\s*(?:maintenant)?\s*[!.]*$", n) and (re.search(r"\bplan\b", n) or re.match(r"^(?:vas y|go)\b", n)):
        return {"type": "plan_lancer", "explicite": bool(re.search(r"\bplan\b", n))}
    if re.match(r"^(?:annule|oublie|abandonne|supprime)\s+(?:le |ce )?plan\b", n):
        return {"type": "plan_annuler"}

    # --- Prompts (texte à donner à une IA) : c'est de l'écriture, pas la création d'une image ou d'un fichier
    if re.search(r"\b(?:cree|creer|ecris|ecrire|redige|rediger|genere|generer|fais|faire|donne|propose|ameliore|ameliorer|ecris moi|reecris)\b.*\bprompts?\b", n):
        return {"type": "idees", "genre": "prompt", "sujet": original.strip()}

    # --- Demande de code (réponse dans la conversation, rien n'est créé sur le disque)
    if re.search(r"\b(?:fichier|enregistre|sauvegarde|dans un fichier|dans le dossier|sur le bureau)\b", n) is None and (
            re.match(r"^(?:donne|ecris|ecrire|montre|propose|genere|generer|fais|faire|redige)\s+(?:moi\s+)?(?:le |un |une |du |des |ton )?(?:code|snippet|exemple de code|fonction|requete(?: sql)?|classe|algorithme)\b", n)
            or re.match(r"^comment\s+(?:faire|ecrire|coder|programmer|creer|on fait|je fais|fait on)\b.*\b(?:en|avec|dans)\s+(?:python|php|javascript|js|java|sql|mysql|html|css|c|cpp|typescript|react|node|bash|powershell)\b", n)):
        return {"type": "code_demander", "texte": original.strip()}

    # --- Code
    m = re.match(r"^(?:explique|expliquer|decris|commente|analyse|lis)\s+(?:moi\s+)?(?:le |ce |mon |cette |ma )?(?:fichier|code|script|programme|page)\s*(.*)$", n)
    if m and not re.search(r"\b(?:image|photo|pdf|document)\b", n):
        return {"type": "code_expliquer", "nom": _nom_fichier(original[m.start(1):] if len(original) == len(n) else m.group(1))}
    m = re.search(r"\b(?:trouve|cherche|detecte|verifie|corrige|debogue|debug|repere)\w*\s+(?:moi\s+)?(?:les |des |l )?(?:erreurs?|bugs?|problemes?|fautes?)\s*(?:dans|de|du|sur)?\s*(.*)$", n)
    if m and (_nom_fichier(original) or re.search(r"\b(?:code|script|programme|fichier|ce fichier)\b", n)):
        return {"type": "code_verifier", "nom": _nom_fichier(original)}

    # --- Quiz
    if re.search(r"\b(?:reponses?|correction|corrige)\b.*\bquiz\b|\bquiz\b.*\b(?:reponses?|correction)\b", n):
        return {"type": "quiz_reponses"}
    m = re.match(r"^(?:fais|fait|cree|creer|genere|generer|prepare|donne|propose)(?: moi)?\s+(?:un |des )?(?:quiz|qcm|questions? de revision|questionnaire)\s*(?:sur|de|a partir de|d apres)?\s*(.*)$", n)
    if m:
        sujet = (original[m.start(1):m.end(1)] if len(original) == len(n) else m.group(1)).strip(" .?!")
        return {"type": "quiz_creer", "sujet": sujet}

    # --- Idées et rédaction créative
    m = re.search(r"\b(?:idees?|propose|suggere|trouve|donne)\b.*?\b(?:de |d )?noms?\b.*?\b(?:pour|de|d|sur)\s+(.+)$", n)
    if m and not re.search(r"\b(?:fichier|dossier|projet nomme)\b", n):
        return {"type": "idees", "genre": "nom", "sujet": _suite(original, n, m)}
    m = re.search(r"\bslogans?\b.*?\b(?:pour|de|d|sur)\s+(.+)$", n)
    if m:
        return {"type": "idees", "genre": "slogan", "sujet": _suite(original, n, m)}
    m = re.search(r"\bplan (?:d |de |du )?(?:expose|presentation|dissertation|redaction|article|memoire|cours)\b.*?\b(?:sur|de|d|pour)\s+(.+)$", n)
    if m:
        return {"type": "idees", "genre": "plan", "sujet": _suite(original, n, m)}
    m = re.search(r"\bscript (?:de |d |pour une |pour un )?(?:video|reel|tiktok|short|podcast)s?\b.*?\b(?:sur|de|d|pour)\s+(.+)$", n)
    if m:
        return {"type": "idees", "genre": "script", "sujet": _suite(original, n, m)}
    m = re.search(r"\b(?:legendes?|hashtags?)\b.*?\b(?:pour|sur|de|d)\s+(.+)$", n)
    if m:
        return {"type": "idees", "genre": "legende", "sujet": _suite(original, n, m)}
    m = re.match(r"^(?:donne|propose|trouve|suggere)(?: moi)?\s+(?:des |quelques |plein d )?idees?\s+(?:de |d |pour |sur )(.+)$", n)
    if m:
        return {"type": "idees", "genre": "idees", "sujet": (original[m.start(1):m.end(1)] if len(original) == len(n) else m.group(1)).strip(" .?!")}

    # --- Comparatif
    m = re.match(r"^compare(?:r)?(?: moi)?\s+(.+?)\s+(?:et|avec|vs|versus|a|contre)\s+(.+)$", n)
    if m and not re.search(r"\b(?:fichiers?|dossiers?|images?|photos?)\b", n):
        def morceau(i):
            return (original[m.start(i):m.end(i)] if len(original) == len(n) else m.group(i)).strip(" .?!")
        return {"type": "comparer", "a": re.sub(r"^(?:le |la |les |l )", "", morceau(1), flags=re.I), "b": re.sub(r"^(?:le |la |les |l )", "", morceau(2), flags=re.I)}
    return None


def _suite(original, n, m):
    brut = original[m.start(1):m.end(1)] if len(original) == len(n) else m.group(1)
    return brut.strip(" .?!")


# ---------------------------------------------------------------------------
# Code : vérification par le programme lui-même
# ---------------------------------------------------------------------------

def verifier_syntaxe(nom, texte):
    """Erreur de syntaxe trouvée par Python (.py) ou le lecteur JSON (.json). Renvoie un texte, ou None si tout est correct / non vérifiable."""
    suffixe = Path(nom).suffix.lower()
    try:
        if suffixe == ".py":
            ast.parse(texte, filename=nom)
        elif suffixe == ".json":
            json.loads(texte)
        else:
            return None
    except SyntaxError as erreur:
        ligne = (erreur.text or "").strip()
        return "Erreur de syntaxe ligne " + str(erreur.lineno) + " : " + str(erreur.msg) + (" → « " + ligne[:80] + " »" if ligne else "")
    except ValueError as erreur:
        return "JSON invalide : " + str(erreur)
    return None


def _lire_fichier(nom, ctx):
    """Renvoie (nom, texte) du fichier demandé (espace de travail) ou du dernier document joint ; lève ValueError sinon."""
    chemin = outils.trouver_fichier(nom, projets.prefixe()) if nom else None
    if chemin is not None:
        if chemin.stat().st_size > 400_000:
            raise ValueError("Ce fichier est trop gros pour que je le lise en entier.")
        return chemin.name, chemin.read_text(encoding="utf-8", errors="replace")
    document = ctx.document_recent()
    if document and (not nom or document[0].lower() == nom.lower()):
        return document[0], document[1]
    recent = ctx.fichier_recent()
    if recent and Path(recent).is_file() and (not nom or Path(recent).name.lower() == nom.lower()):
        return Path(recent).name, Path(recent).read_text(encoding="utf-8", errors="replace")
    raise ValueError("Je ne trouve pas " + ("« " + nom + " »" if nom else "de fichier à lire") + " dans mon espace de travail. Joins-le avec le trombone ou donne son nom exact.")


def _quiz_depuis(texte):
    questions = []
    for bloc in re.split(r"\n\s*\n", texte.strip()):
        q = re.search(r"Q\s*\d*\s*[:.)-]\s*(.+?)(?:\n|$)", bloc)
        r = re.search(r"R\s*\d*\s*[:.)-]\s*(.+?)(?:\n|$)", bloc)
        if q and r:
            questions.append((q.group(1).strip(), r.group(1).strip()))
    return questions


def executer(intention, ctx):
    """Renvoie (réponse, action_faite) ou None (plan_* est traité par commandes.py)."""
    genre = intention["type"]

    if genre == "profil_changer":
        import memoire
        nom = memoire.definir_mode(intention["mode"])
        return ("Mode normal rétabli." if nom == "normal" else "Mode " + {"developpeur": "développeur", "etudiant": "étudiant", "createur": "créateur"}.get(nom, nom) + " activé : " + memoire.STYLES[nom].split(": ", 1)[1]), True
    if genre == "profil_voir":
        import memoire
        return "Mode actuel : " + memoire.lire_mode() + ". Tu peux dire « passe en mode étudiant / développeur / créateur / professionnel / normal ».", False

    if genre == "consigne_ajouter":
        if not intention["texte"]:
            return "Quelle consigne dois-je retenir pour ce projet ?", False
        nombre = projets.ajouter_consigne(intention["texte"])
        if nombre is None:
            return "Aucun projet n'est ouvert. Dis « ouvre le projet X » (ou « crée un projet X »), puis redonne la consigne.", False
        return "Consigne ajoutée au projet « " + projets.actif() + " » (" + str(nombre) + " au total, dans CRIX.md). Je la respecterai dans mes réponses tant que ce projet est ouvert.", True
    if genre == "consignes_voir":
        if not projets.actif():
            return "Aucun projet n'est ouvert.", False
        texte = projets.lire_consignes()
        return ("Consignes du projet « " + projets.actif() + " » :\n" + texte) if texte else "Ce projet n'a pas encore de consignes. Dis « consigne du projet : … ».", False

    if genre == "code_demander":
        import cerveau
        try:
            return cerveau.repondre_code(intention["texte"]), False
        except cerveau.CerveauErreur as erreur:
            return str(erreur), False

    if genre in ("code_expliquer", "code_verifier"):
        import cerveau
        try:
            nom, texte = _lire_fichier(intention.get("nom"), ctx)
        except ValueError as erreur:
            return str(erreur), False
        probleme = verifier_syntaxe(nom, texte)
        if genre == "code_verifier":
            if probleme:
                avis = ""
                try:
                    avis = "\n\nPiste de correction : " + cerveau.travailler_texte(
                        "Voici une erreur trouvée par l'interpréteur : " + probleme + ". Explique en 2 phrases simples la cause probable et comment la corriger. Ne réécris pas tout le fichier.",
                        texte[:4000], temperature=0.1)
                except cerveau.CerveauErreur:
                    pass
                return "« " + nom + " » : " + probleme + avis, False
            consigne = ("Relis ce code et signale au maximum 5 vrais problèmes probables (bug, oubli, cas non géré, faille de sécurité), chacun en une ligne avec le numéro de ligne approximatif. "
                        "S'il n'y a rien de sûr, dis-le. Ne réécris pas le fichier.")
            try:
                avis = cerveau.travailler_texte(consigne, texte, temperature=0.1)
            except cerveau.CerveauErreur as erreur:
                return str(erreur), False
            return "« " + nom + " » : aucune erreur de syntaxe" + (" (vérifié par Python)" if nom.lower().endswith((".py", ".json")) else "") + ".\nRelecture (avis du modèle, à vérifier) :\n" + avis, False
        try:
            explication = cerveau.travailler_texte(
                "Explique ce fichier à un débutant : d'abord son rôle en une phrase, puis ses parties principales dans l'ordre (une puce par partie, avec ce qu'elle fait), "
                "puis une ligne « À retenir : » avec le point le plus important." + (" Python a signalé : " + probleme + "." if probleme else ""), texte, temperature=0.2)
        except cerveau.CerveauErreur as erreur:
            return str(erreur), False
        return "Explication de « " + nom + " » :\n" + explication, False

    if genre == "quiz_creer":
        import cerveau
        sujet, source = intention["sujet"], None
        if re.search(r"\b(?:ce document|ce fichier|ce cours|ce texte|le document|le pdf)\b", sujet, re.I) or not sujet:
            document = ctx.document_recent()
            if not document:
                return "Joins d'abord un document (trombone) ou dis le sujet : « fais un quiz sur la photosynthèse ».", False
            source = document[1]
            sujet = document[0]
        try:
            texte = cerveau.travailler_texte(
                "Crée un quiz de 5 questions de révision" + (" UNIQUEMENT à partir du texte fourni" if source else " sur le sujet donné") + ". "
                "Format STRICT, une question par bloc séparé par une ligne vide :\nQ1: question\nR1: réponse courte et exacte\n"
                "Questions variées (définition, pourquoi, exemple), sans piège, réponses vérifiables.",
                source or "Sujet : " + sujet, temperature=0.3)
        except cerveau.CerveauErreur as erreur:
            return str(erreur), False
        questions = _quiz_depuis(texte)
        if len(questions) < 2:
            return "Je n'ai pas réussi à construire un quiz propre. Réessaie en précisant le sujet.", False
        _etat["quiz"] = questions
        return ("Quiz : " + sujet + "\n" + "\n".join(str(i) + ". " + q for i, (q, _) in enumerate(questions, 1))
                + "\n\nRéponds dans ta tête ou par écrit, puis dis « les réponses du quiz » pour la correction."), True
    if genre == "quiz_reponses":
        if not _etat["quiz"]:
            return "Je n'ai pas de quiz en cours. Dis « fais un quiz sur … ».", False
        return "Correction :\n" + "\n".join(str(i) + ". " + r for i, (_, r) in enumerate(_etat["quiz"], 1)), False

    if genre == "idees":
        import cerveau
        consigne, titre = IDEES[intention["genre"]]
        if not intention["sujet"]:
            return "Sur quel sujet ?", False
        try:
            texte = cerveau.travailler_texte(consigne.format(sujet=intention["sujet"]), "Sujet : " + intention["sujet"], temperature=0.9)
        except cerveau.CerveauErreur as erreur:
            return str(erreur), False
        return titre + " — " + intention["sujet"] + " :\n" + texte + "\n\nDis « crée un fichier » ou « crée un pdf » si tu veux le garder.", False

    if genre == "comparer":
        import cerveau
        import web
        matiere, hors_ligne = [], False
        for sujet in (intention["a"], intention["b"]):
            try:
                resultats = web.rechercher(sujet, 2)
                matiere.append(sujet + " : " + " ".join(r["extrait"] for r in resultats[:2])[:700])
            except web.WebErreur as erreur:
                hors_ligne = hors_ligne or getattr(erreur, "hors_ligne", False)
        base = ("Extraits trouvés sur le web :\n" + "\n".join(matiere)) if matiere else "(aucun extrait : appuie-toi sur tes connaissances générales sûres et dis-le)"
        try:
            texte = cerveau.travailler_texte(
                "Compare « " + intention["a"] + " » et « " + intention["b"] + " » : d'abord une phrase de synthèse, puis 5 critères pertinents, une ligne chacun au format "
                "« Critère : " + intention["a"] + " → … | " + intention["b"] + " → … », puis une ligne « Verdict : » qui dit dans quel cas choisir l'un ou l'autre. "
                "N'affirme que ce qui est sûr ; si tu doutes d'un point, dis-le.", "Comparaison demandée.\n" + base, temperature=0.2, num_ctx=6144)
        except cerveau.CerveauErreur as erreur:
            return str(erreur), False
        return "Comparaison : " + intention["a"] + " et " + intention["b"] + "\n" + texte + ("" if matiere else "\n(Hors ligne : réponse à partir de mes connaissances, à vérifier.)"), False
    return None
