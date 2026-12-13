"""
Module Intentions de Crix : comprendre ce que tu demandes, SANS le modèle d'IA.

POURQUOI : un petit modèle comme llama3.2 se trompe sur l'heure, invente des fichiers et
prétend avoir fait des choses qu'il n'a pas faites. Donc :
  - le CODE décide ce qui doit être fait (ce fichier) ;
  - le modèle d'IA ne sert qu'à écrire du texte (réponses, contenu des fichiers).
Résultat : Crix ne fait une action que si tu l'as clairement demandée,
et l'heure est toujours exacte.

analyser("quelle heure est-il ?")  ->  {"type": "heure"}
analyser("bonjour")                 ->  None   (simple conversation : le modèle répond)
"""

import re
import unicodedata

import alias
import wifi_actif
import atelier
import extras
import fabrique
import fautes
import operations
import organisation
import outils
import pc
import securite

VERBES_CREATION = r"(?:cree|creer|creez|ecris|ecrire|genere|generer|redige|rediger|construis|construire|fabrique|fais|faire|realise|programme|code|coder|sauvegarde|enregistre|enregistrer)"
VERBES_OUVERTURE = r"(?:ouvre|ouvrir|lance|lancer|demarre|demarrer|execute|executer)"
OBJETS_FICHIER = r"(?:fichier|fichiers|document|documents|note|notes|page|pages|site|sites|html|css|markdown|todo|liste de courses|pdf|docx|word|script|scripts|formulaire|formulaires|portfolio|csv|json|xml|sql|yaml|php|typescript|java|svg|toml|ini|latex|vcard|calendrier|bash|programme|programmes|composant|composants|vue)"
EXTENSIONS = r"(?:txt|md|html|htm|css|json|csv|py|js|xml|log|pdf|docx|sql|bat|ps1|yaml|yml|php|ts|tsx|jsx|vue|java|c|cpp|cs|go|rs|rb|kt|swift|dart|sh|svg|ini|toml|tex|ics|vcf)"


def normaliser(texte):
    """Minuscules, sans accents, apostrophes remplacées par des espaces, espaces simplifiés."""
    texte = unicodedata.normalize("NFC", str(texte))
    decompose = unicodedata.normalize("NFD", texte.lower())
    texte = "".join(c for c in decompose if unicodedata.category(c) != "Mn")
    texte = re.sub(r"[’'`]", " ", texte)
    texte = re.sub(r"-(moi|toi|nous|lui|y|tu|je|il|elle|on|vous|ce|le|la|les)\b", r" \1", texte)
    return re.sub(r"[ \t]+", " ", texte).strip()


def _sans_accents_simple(texte):
    return normaliser(texte)


def _nettoyer_nom(brut):
    brut = brut.strip().strip("\"'«»“”.,;:!? ")
    brut = re.sub(r"^(?:le|la|les|l|un|une)\s+", "", brut, flags=re.I)
    return brut.strip("\"'«»“”.,;:!? ")


def _apres(motif_normalise, original, normalise):
    """Renvoie le morceau du texte ORIGINAL situé après le motif (même position que dans le texte normalisé)."""
    trouve = re.search(motif_normalise, normalise)
    if not trouve:
        return None
    return original[trouve.end():] if len(original) == len(normalise) else normalise[trouve.end():]


def _aligner(texte):
    """Texte original (NFC) et sa version normalisée, de même longueur si possible."""
    original = unicodedata.normalize("NFC", str(texte)).strip()
    original_sans_apostrophes = re.sub(r"[’'`]", " ", original)
    return original_sans_apostrophes, normaliser(original)


def _nom_fichier(original, normalise, genre):
    """Cherche un nom de fichier dans la phrase (« notes.txt », « nommé courses »...)."""
    trouve = re.search(r"([\w\-]+\." + EXTENSIONS + r")\b", normalise)
    if trouve:
        return _extraire(original, normalise, trouve.start(1), trouve.end(1))
    trouve = re.search(r"(?:nomme|appele|intitule|sous le nom(?: de)?)\s+([\w\-]+)", normalise)
    if trouve:
        base = _extraire(original, normalise, trouve.start(1), trouve.end(1))
        return base + "." + genre
    return None


def _extraire(original, normalise, debut, fin):
    if len(original) == len(normalise):
        return original[debut:fin]
    return normalise[debut:fin]


def _nom_application(normalise):
    cles = list(outils.APPLICATIONS_AUTORISEES) + list(outils.NOMS_ALTERNATIFS)
    for cle in sorted(cles, key=len, reverse=True):
        if re.search(r"\b" + re.escape(outils._normaliser(cle)) + r"\b", normalise):
            return outils.NOMS_ALTERNATIFS.get(cle, cle)
    return None


def analyser(texte):
    """Renvoie un dictionnaire décrivant ce que tu demandes, ou None pour une simple conversation."""
    texte = alias.appliquer(texte)           # tes mots à toi (« chat » = « chatgpt »)
    trouve = _analyser(texte)
    if trouve is None:                       # une seule retentative, avec les fautes de frappe corrigées (« cerche » -> « cherche »)
        corrige = fautes.corriger(texte)
        if corrige != str(texte):
            trouve = _analyser(corrige)
    return trouve


def _analyser(texte):
    original, n = _aligner(texte)
    if not n:
        return None
    mots = n.split()

    # --- Négations : « ne crée pas », « sans ouvrir » -> aucune action
    if re.search(r"\b(ne|n)\s+\w+\s+pas\b.*\b(cree|creer|ouvre|ouvrir|lance|supprime|efface)\b|\bsans\s+(creer|ouvrir|lancer)\b", n) \
            or re.search(r"\bne\s+(cree|ouvre|lance|supprime|efface)\s+pas\b", n):
        return {"type": "aucune_action"}

    # --- Fonctions « assistant » (mémoire, calcul, code d'accès, configuration) puis tâches sur le PC (Phase 2)
    for module in (extras, alias, organisation, fabrique, securite, wifi_actif, atelier, operations, pc):
        if module is extras:
            trouve = module.analyser(original, n, brut=str(texte))
        elif module is fabrique:
            trouve = module.analyser(original, n, racine=outils.DOSSIER_TRAVAIL)
        else:
            trouve = module.analyser(original, n)
        if trouve is not None:
            return trouve

    # --- Question d'actualité précise (résultats, scores, prix, météo...) : le modèle ne peut pas la connaître, on cherche sur internet
    if (re.match(r"(?:quel|quelle|quels|quelles|qui|combien|ou|quand|est ce que|y a t il|c est quoi|comment)\b", n)
            and re.search(r"\b(?:cette semaine|aujourd hui|ce soir|ce week end|hier|demain|en ce moment|actuellement|actuel\w*|derniers?|dernieres?|recent\w*|match\w*|score\w*|resultats?|classement|meteo|prix|cours|sorti\w*|sortie\w*|gagne|gagnant)\b", n)
            and not re.search(r"\b(?:fichier|fichiers|projet|projets|wifi|batterie|heure|date|fenetre\w*|routine\w*|dossier|ordinateur|pc|ca va|vas tu|allez vous|tu vas)\b", n)):
        return {"type": "recherche_web", "requete": original.strip(" ?!.").strip(), "auto": True}

    # --- « stop », « arrête-toi » : Crix arrête ses tâches (il ne s'éteint pas)
    if re.fullmatch(r"(?:stop|stoppe|arret|arrete|arrets? toi|arrete tout|tais toi|silence|ca suffit|assez)(?: crix)?\s*[!.]*", n):
        return {"type": "stop"}

    # --- « je ne vois pas les images » : la galerie est rouverte
    if re.search(r"\bje (?:ne )?voi\w* pas\b.*\b(?:images?|photos?|galerie|fenetres?)\b|\b(?:reaffiche|reouvre|remets?|rouvre)\b.*\b(?:images?|photos?|galerie|sources)\b|\bou sont (?:les )?(?:images?|photos?)\b|\baffiche(?:s)? (?:les |la )?(?:images?|photos?|galerie)\b.*\becran\b", n):
        return {"type": "reafficher_galerie"}

    # --- « les images de l'oeuvre et du protagoniste » (sans verbe) : recherche d'images
    images_nues = re.match(r"^(?:je veux voir |je voudrais voir |et |aussi )?(?:les |des |quelques |plusieurs |un |une )?(?:images?|photos?|illustrations?|affiches?)\s+(?:concernant|de|du|des|d|sur|a propos de)\s+(.+)$", n)
    if images_nues and not re.search(r"\b(?:joint\w*|cette image|ce fichier|cree\w*|genere\w*|dessine\w*)\b", n):
        sujet = _extraire(original, n, *images_nues.span(1)).strip(" :.,;!?")
        return {"type": "images_web", "requete": re.sub(r"^(?:l|le|la|les)\s+", "", sujet, flags=re.I)}

    # --- Question de culture générale sur un nom propre ou sur le sujet de la conversation : on cherche (sinon le modèle invente)
    if (re.match(r"^(?:cite|liste|donne|dis|explique|raconte|decris|presente|parle|resume)\b|^(?:qui|que|quoi|quel\w*|combien|quand|ou|c est|qu est)\b", n) and len(mots) >= 4
            and not re.search(r"\b(?:fichier\w*|projet\w*|wifi|batterie|heure|date|fenetre\w*|routine\w*|dossier\w*|ordinateur|pc|crix|tu|toi|vous|je|mon|ma|mes|code|script|programme|site|page|calcul\w*|font|fait|degres|temperature)\b", n)):
        propre = re.search(r"(?<=[\s'’])[A-ZÉÈÊÀÂÎÔÛÇ][\wéèêàâîôûç\-]{2,}", original)
        reference = re.search(r"\b(?:l o\w{0,3}uvre|l anime|cet anime|cette serie|ce film|ce livre|ce jeu|ce personnage|le protagoniste|le heros|ses personnages|son histoire)\b", n)
        if propre or reference:
            return {"type": "recherche_web", "requete": original.strip(" ?!.").strip(), "auto": True, "reference": bool(reference and not propre)}

    # --- Montrer des images / exemples trouvés sur internet
    montre = re.search(r"\b(?:montre|montrer|affiche|afficher|cherche|chercher|trouve|trouver|recherche|rechercher|donne|donner|propose|proposer|fais voir)\b(?: moi)?\s+(?:des |quelques |les |plusieurs )?(?:images?|photos?|illustrations?|exemples? visuels?|visuels?)\b\s*(?:sur internet |en ligne |du web )?(?:de |d |du |des |sur |concernant |a propos de |representant )?(.*)$", n)
    if montre and not re.search(r"\b(?:joint\w*|cette image|ce fichier)\b", n):
        sujet = _extraire(original, n, *montre.span(1)).strip(" :.,;!?") if montre.group(1).strip() else ""
        return {"type": "images_web", "requete": re.sub(r"^(?:l|le|la|les)\s+", "", sujet, flags=re.I)}

    # --- Créer une image (pas une analyse d'image jointe)
    objet_image = r"(?:image|images|photo|photos|illustration|illustrations|dessin|dessins|logo|logos|affiche|portrait|paysage|fond d ecran|wallpaper|avatar|icone|peinture|illustration)"
    image = re.search(r"\b(?:cree|creer|genere|generer|dessine|dessiner|fais|faire|fabrique|realise|produis|imagine|peins|peindre)\b(?: moi)?\s+(?:une?|des|l|la|le)?\s*" + objet_image + r"\b\s*(.*)$", n)
    dessin = re.search(r"\b(?:dessine|dessiner|peins|peindre)\b(?: moi)?\s+(.{3,})$", n)
    if (image or dessin) and not re.search(r"\b(?:analyse|decris|decrire|resume|lis|lire)\b|\b(?:pdf|docx|word|fichier|site|page)\b", n):
        reste = (image.group(1) if image else dessin.group(1)).strip()
        reste = re.sub(r"^(?:de|d|du|des|sur|representant|avec|qui montre|montrant|a propos de|:)\s+", "", reste).strip(" :.,;!?")
        if re.search(r"\b(?:peux|sais|capable)\b", n) and "?" in original:
            return {"type": "capacite", "sujet": n}
        return {"type": "creer_image", "sujet": _nettoyer_nom(_extraire(original, n, n.rfind(reste), n.rfind(reste) + len(reste))) if reste and n.rfind(reste) >= 0 else "", "demande": original}

    # --- « pourquoi ? » juste après un échec de Crix : il explique la vraie raison
    if re.fullmatch(r"(?:pourquoi|pourquoi donc|comment ca|ca veut dire quoi|c est quoi le probleme|qu est ce qui s est passe|\?+)\s*[?!.]*", n):
        return {"type": "pourquoi"}

    # --- Reproduire à l'identique un fichier déjà joint (avant la question de capacité)
    if re.search(r"\b(?:cette|ce|la meme)\s+(?:page|site|fichier|document|code)\b|\ba l identique\b|\bidentique\b|\bcopie (?:cette|ce)\b", n) \
            and re.search(r"\b" + VERBES_CREATION + r"\b|\bcapables?\b|\bpeux\b|\bsais\b|\brecopie\w*|\breproduis\w*|\bduplique\w*", n) \
            and not re.search(r"\b(?:html|css|js|javascript|php|formulaire|formulaires|site web|interface|maquette|template)\b|\ben (?:html|css|python|javascript)\b", n):
        return {"type": "reproduire"}

    # --- Salutation simple : la réponse dépend de l'heure, donc c'est le code qui la donne
    if re.fullmatch(r"(?:salut|bonjour|bonsoir|coucou|hello|hey|allez salut|bonne soiree|bonne journee)(?: crix)?\s*[!.?]*", n):
        return {"type": "salutation"}

    # --- État du projet / de la connexion internet
    if re.search(r"\b(?:nom du projet|projet (?:ouvert|actif|actuel|en cours)|quel projet|sur quel projet)\b", n) and not re.search(r"\b(?:cree|creer|ouvre|ouvrir|ferme|fermer)\b", n):
        return {"type": "projet_actuel"}
    if re.search(r"\b(?:actualis\w*|mets? a jour|met a jour|connecte? a internet|connecte sur internet|acces (?:a )?internet|en ligne)\b", n) \
            and re.search(r"\binternet\b|\ben ligne\b|\bnet\b|\bactualis\w*", n) \
            and re.search(r"\b(?:tu|toi|crix)\b|\best ce que\b|\bpeux\b|\bsuis\b|\bes\b", n) and not re.search(r"\b(?:cherche|recherche|actualites?)\b", n):
        return {"type": "internet_etat"}

    # --- Questions « est-ce que tu peux ... ? » : Crix répond, il n'agit pas
    nom_app = _nom_application(n)
    if re.search(r"\b(?:es|est|etes) (?:tu |vous )?(?:capables?|en mesure|aptes?)\b|\btu es (?:capable|en mesure|apte)\b|\b(?:as|avez) (?:tu |vous )?la capacite\b"
                r"|\b(?:quelles?|quel) (?:est|sont) (?:tes|vos) (?:nouvelles? )?capacites?\b|\btes? capacites? (?:en ce qui concerne|concernant|sur|pour|au sujet de)\b", n) or (
            "?" in original and re.search(r"\b(?:peux|sais|arrives?) tu\b|\btu (?:peux|sais|arrives?)\b", n)
            and not (nom_app and not (nom_app == "explorateur" and "explorateur" not in n)) and not re.search(r"\b(?:nomme|appele|pour|avec|sur|ce|cette|mon|ma|mes|moi|le projet)\b|\.\w{2,4}\b", n)):
        return {"type": "capacite", "sujet": n}

    # --- Fenêtres de l'interface
    if re.search(r"\b(?:range|ranger|organise|organiser|reorganise|reorganiser|aligne)\b.*\bfenetres?\b", n):
        return {"type": "ranger_fenetres"}
    if re.search(r"\b(?:ferme|fermer|supprime|supprimer|efface|effacer|retire|retirer|enleve|enlever|nettoie|nettoyer|vide|masque|cache)\b.*\bfenetres?\b|\bplus de fenetres?\b", n):
        if re.search(r"\bfichiers?\b|\bpages?\b|\bnavigateur\b", n):
            cible = "fichiers"
        elif re.search(r"\bderniere\b|\bcette fenetre\b|\bla fenetre\b|\bune fenetre\b", n):
            cible = "derniere"
        elif re.search(r"\brecentes?\b|\bdernieres\b", n):
            cible = "recentes"
        else:
            cible = "toutes"
        return {"type": "fermer_fenetres", "cible": cible}

    # --- Routines (automatiser une action répétitive)
    if re.search(r"\broutines?\b", n):
        if re.search(r"\b(?:liste|lister|quelles|mes|montre|affiche|voir)\b.*\broutines\b", n):
            return {"type": "lister_routines"}
        trouve = re.search(r"\broutine\s+(?:nommee\s+|appelee\s+)?([\w\-]+(?: [\w\-]+)?)\s*$", n)
        if re.search(r"\b(?:supprime|supprimer|efface|effacer|retire|oublie)\b", n) and trouve:
            return {"type": "supprimer_routine", "nom": trouve.group(1)}
        if re.search(r"\b(?:cree|creer|ajoute|ajouter|enregistre|enregistrer|programme|nouvelle|memorise)\b", n):
            heure = None
            texte_n, texte_o = n, original
            h = re.search(r"\b(?:chaque jour|tous les jours|quotidienne(?:ment)?|chaque matin|chaque soir)?\s*(?:a|vers)\s*(\d{1,2})\s*(?:h|:)\s*(\d{2})?", n)
            if h and re.search(r"chaque|tous les jours|quotidien", n):
                heure = "%02d:%02d" % (int(h.group(1)) % 24, int(h.group(2) or 0) % 60)
                if len(original) == len(n):
                    texte_o = (original[:h.start()] + original[h.end():]).replace("  ", " ")
                    texte_n = (n[:h.start()] + n[h.end():]).replace("  ", " ")
                texte_o = re.sub(r"(?i)\b(?:chaque jour|tous les jours|quotidienne(?:ment)?)\b", "", texte_o)
            m = re.search(r"(?i)\broutine\s+(?:nomm[ée]e\s+|appel[ée]e\s+)?([\w\-]+(?: [\w\-]+)?)\s*(?::|\bqui\b|\bavec\b|\bpour\b)\s*(.+)$", texte_o)
            if not m:
                return {"type": "creer_routine", "nom": "", "etapes": [], "heure": heure}
            etapes = [e.strip(" .") for e in re.split(r"\s*(?:,|;|\bet puis\b|\bpuis\b|\bensuite\b|\bet\b)\s*", m.group(2)) if e.strip(" .")]
            return {"type": "creer_routine", "nom": m.group(1).strip(), "etapes": etapes, "heure": heure}
        if re.search(r"\b(?:lance|lancer|execute|executer|demarre|demarrer|active|activer|joue|fais|vas y)\b|^routine\b", n) and trouve:
            return {"type": "lancer_routine", "nom": trouve.group(1)}
        return {"type": "lister_routines"}

    # --- Démarrage automatique avec Windows (réveil de Crix)
    if re.search(r"\bdemarrage\b|\ballumage\b|\bau lancement du pc\b|\bdemarre avec windows\b|\bavec windows\b", n):
        if re.search(r"\b(?:plus|retire|retirer|desactive|desactiver|supprime|supprimer|arrete|enleve|annule)\b", n):
            return {"type": "demarrage_retirer"}
        if re.search(r"\b(?:est ce que|statut|etat|verifie)\b", n):
            return {"type": "demarrage_etat"}
        if re.search(r"\b(?:lance|lancer|active|activer|installe|installer|ajoute|ajouter|automatique|reveille|configure|demarre|demarrer|mets|met)\b", n):
            return {"type": "demarrage_installer"}

    # --- Capacités
    if re.search(r"\b(que|qu)\s+(sais|peux|sait|peut)[- ]?(tu|il)?\b.*\b(faire)\b|\btes capacites\b|\bqu est ce que tu (sais|peux) faire\b|\bquelles sont tes (fonctions|capacites)\b|\bque fais tu\b", n) \
            or re.search(r"\b(?:tes|vos) (?:nouvelles? )?(?:fonctionnalites?|caracteristiques?|options?|possibilites|competences)\b|\bnouvelles? fonctionnalites?\b|\bfaire quoi\b", n) \
            or n in ("aide", "aide moi", "help", "commandes"):
        return {"type": "capacites"}

    # --- Heure et date : répondues par le code, jamais par le modèle
    if (re.search(r"\bquel(?:le)? heure?s?\b|\bil est quel(?:le)? heure?s?\b|\bl heure (?:qu il est|actuelle|exacte|maintenant)\b|\bheure qu il est\b|^l heure\b|\b(?:donne|dis|indique|affiche|montre)(?: moi)? l heure\b", n)
            and not re.search(r"\ba quelle heure\b", n) and len(mots) <= 9):
        return {"type": "heure"}
    if (re.search(r"\bquel jour\b|\bquelle date\b|\bdate d aujourd|\bon est (?:le )?(?:quel|combien)\b|\bjour sommes nous\b|\bquantieme\b|^la date\b|\b(?:donne|dis|indique|affiche|montre)(?: moi)? la date\b", n)
            and len(mots) <= 9):
        return {"type": "date"}

    # --- Ton prénom
    trouve = re.search(r"\b(?:je m appelle|mon nom est|mon prenom est|appelle moi|moi c est)\s+([a-z\-]+)", n)
    if trouve:
        prenom = _extraire(original, n, trouve.start(1), trouve.end(1)).strip(" -")
        return {"type": "retenir_nom", "nom": prenom[:1].upper() + prenom[1:]}
    if re.search(r"\bcomment je m appelle\b|\bquel est mon (?:nom|prenom)\b|\btu (?:connais|sais) mon (?:nom|prenom)\b|\bsais tu comment je m appelle\b", n):
        return {"type": "demander_nom"}

    # --- Archives zip
    if re.search(r"\b(?:zip|zippe|zipper|archive|archiver|compresse|compresser)\b", n) and \
            re.search(r"\b" + VERBES_CREATION + r"\b|\b(?:livre|livres|livrer|donne|donnes|envoie|prepare|sors|sortir)\b|\bzippe\b|\bzipper\b|\barchiver?\b|\bcompress\w*\b", n):
        return {"type": "creer_zip"}

    # --- Projets
    if re.search(r"\bprojets?\b", n):
        if re.search(r"\b(?:liste|lister|quels|mes|montre|affiche|voir)\b.*\bprojets\b", n) and not re.search(r"\b(?:cree|creer|nouveau|nouvelle)\b", n):
            return {"type": "lister_projets"}
        if re.search(r"\b(?:ferme|fermer|quitte|quitter|sors|sortir)\b.*\bprojet\b", n):
            return {"type": "fermer_projet"}
        if re.search(r"\b(?:ouvre|ouvrir|passe|bascule|travaille|active|activer|selectionne|choisis)\b.*\bprojet\b", n):
            apres = _apres(r"\bprojet\s*(?:nomme|appele|intitule)?\s*", original, n)
            if apres and _nettoyer_nom(apres):
                return {"type": "ouvrir_projet", "nom": _nettoyer_nom(apres)}
        if re.search(r"\b(?:cree|creer|creez|ajoute|ajouter|nouveau|nouvelle|fais|faire|demarre|demarrer|commence|lance)\b.*\bprojet\b", n):
            apres = _apres(r"\bprojet\s*(?:s appelle|nomme|appele|intitule|:)?\s*", original, n)
            nom = _nettoyer_nom(apres) if apres else ""
            if re.match(r"^(?:nomme|appele|intitule|s appelle)\s+", nom, re.I):
                nom = _nettoyer_nom(re.sub(r"^(?:nomme|appele|intitule|s appelle)\s+", "", nom, flags=re.I))
            return {"type": "creer_projet", "nom": nom}

    # --- Phase 2 : Wi-Fi et batterie
    # --- Phase 3 : internet (recherche, actualités) et messageries
    if re.search(r"\btelegram\b|\bwhatsapp\b|\bcanal\b|\bcanaux\b", n) and re.search(
            r"\b(?:transfer\w*|copi\w*|colle\w*|colle|publi\w*|envoi\w*|selectionn\w*|navigu\w*|poste\w*|importe\w*)\b", n):
        return {"type": "non_supporte", "raison": "piloter Telegram ou WhatsApp (copier, transférer ou envoyer dans un canal)"}
    if re.search(r"\b(?:actualites?|actus?|infos? du jour|dernieres nouvelles|nouvelles du jour|les news|quoi de neuf)\b|\b(?:infos?|nouvelles) (?:du|de la|de l|d|des) (?:monde|cameroun|afrique|pays|jour|moment)\b", n):
        sujet = re.search(r"\b(?:sur|concernant|au sujet de|a propos de|du|de la|de l|des|d|en|au|aux)\s+(.+)$", n)
        texte_sujet = _nettoyer_nom(_extraire(original, n, sujet.start(1), sujet.end(1))) if sujet else ""
        if re.fullmatch(r"(?:aujourd hui|ce jour|du jour|du moment|maintenant|recentes?|cette semaine|ce matin|ce soir)", _sans_accents_simple(texte_sujet)):
            texte_sujet = ""
        return {"type": "actualites", "sujet": texte_sujet}
    recherche = re.search(r"\b(?:cherche|chercher|recherche|rechercher|trouve|trouver|renseigne moi)\b(.*?)\b(?:sur (?:internet|le net|le web|google)|en ligne|sur la toile)\b\s*(?:sur|a propos de|au sujet de|concernant|pour|:)?\s*(.*)$", n) \
        or re.search(r"\b(?:fais|faire|lance|lancer)\b.*\brecherche\b.*\b(?:sur|a propos de|concernant)\b\s+(?:internet|le net|le web)?\s*(.+)$", n) \
        or re.search(r"\b(?:cherche|recherche|googl\w+)\b\s*:?\s+(.{3,})$", n)
    if recherche and re.search(r"\b(?:internet|net|web|google|en ligne|recherche|googl\w+)\b", n):
        if re.search(r"\b(?:peux|peut|sais|sait|capable|capables|arrives?|possible)\b", n):
            return {"type": "capacite", "sujet": n}      # « tu peux faire des recherches sur internet ? » = une question
        indice = recherche.lastindex or 0
        if indice and not recherche.group(indice).strip() and indice > 1:
            indice = 1
        requete = _extraire(original, n, *recherche.span(indice)) if indice else ""   # texte d'origine : accents conservés
        requete = re.sub(r"^(?:\s*(?:sur|a propos de|à propos de|au sujet de|concernant|pour|internet|le net|le web|l)\s+)+", "", requete, flags=re.I).strip(" :.,;!?")
        requete = re.sub(r"\s*\b(?:avec|et|plus)\s+(?:des |les |quelques |plusieurs )?(?:images?|photos?|illustrations?|affiches?)\b\s*", " ", requete, flags=re.I).strip(" :.,;!?")
        if not requete:             # « sakamoto days cherche sur le web » : le sujet est avant le verbe
            requete = original[:recherche.start()].strip(" :.,;!?") if len(original) == len(n) else ""
        return {"type": "recherche_web", "requete": requete}

    if re.search(r"\bwi ?-?fi\b|\breseaux? sans fil\b|\binternet\b.*\b(?:connect|reseau)\b", n):
        if re.search(r"\bauditer?\b|\baudit\b|\bsecuris\w*\b|\bsecurite\b|\bfaill\w*\b|\bvulnerab\w*\b", n):
            if re.search(r"\bconnus\b|\benregistres?\b|\bmemorises?\b|\btous\b|\bchacun\b", n):
                return {"type": "wifi_audit_connus"}
            return {"type": "wifi_audit"}
        if re.search(r"\breconnect\w*\b|\bredemarre\b|\brelance\b|\brafraichis le wi", n):
            return {"type": "wifi_reconnecter"}
        if re.search(r"\bdeconnect\w*\b|\bcoupe\b|\bdesactive\b|\beteins\b", n):
            return {"type": "wifi_deconnecter"}
        if re.search(r"\bdeja connect\w*|\bconnus\b|\benregistres?\b|\bmemorises?\b|\bdeja utilis\w*|\bauxquels?\b|\bauquel\b|\bau quel\b|\baux quels?\b", n):
            return {"type": "wifi_connus"}
        if re.search(r"\bconnect\w*\b|\brejoins\b|\bbranche\b", n) and not re.search(r"\best[- ]ce que je suis\b|\bsuis[- ]je\b|\bquel(?:s|le|les)?\b", n):
            trouve_nom = re.search(r"(?:reseau|wifi|wi fi)\s+(?:nomme\s+|appele\s+)?([^\s,;.!?]+)\s*$", n)
            nom = ""
            if trouve_nom and trouve_nom.group(1) not in ("wifi", "wi", "fi", "reseau", "connus", "connu", "actuel", "disponible"):
                nom = _extraire(original, n, trouve_nom.start(1), trouve_nom.end(1))
            return {"type": "wifi_connecter", "nom": nom}
        if re.search(r"\bliste\b|\bquels\b|\bdisponibles?\b|\bvisibles?\b|\bscan\w*\b|\balentour\b|\bactualis\w*\b|\brafraich\w*\b|\bcherche\b|\bdetecte\b|\bautour\b", n):
            return {"type": "wifi_lister"}
        return {"type": "wifi_etat"}
    if re.search(r"\bbatterie\b|\bniveau de charge\b|\bautonomie\b|\bcharge de (?:mon|l) (?:pc|ordinateur)\b", n):
        return {"type": "batterie"}

    # --- Phase 2 : ranger les fichiers
    if re.search(r"\b(?:range|ranger|rangez|organise|organiser|trie|trier|classe|classer)\b.*\b(?:fichiers|documents|espace|dossier|dossiers)\b", n) \
            and not re.search(r"\b(?:cree|creer|ecris|ecrire|genere|generer|redige|code|coder|programme|script)\b", n):
        return {"type": "ranger"}
    if re.search(r"\bannule\b.*\b(?:rangement|derniere action)\b|\bremets? (?:les fichiers )?comme avant\b", n):
        return {"type": "annuler_rangement"}

    # --- Actions que Crix ne sait pas (encore) faire : il le dit honnêtement
    if re.search(r"\b(?:supprime|supprimer|efface|effacer|detruis|detruire|renomme|renommer|deplace|deplacer)\b.*\b(?:fichier|fichiers|dossier|dossiers|document|documents|projet)\b", n):
        return {"type": "non_supporte", "raison": "supprimer, renommer ou déplacer un fichier précis"}
    if re.search(r"\b(?:envoie|envoyer|ecris)\b.*\b(?:mail|e mail|email|sms|message a)\b", n):
        return {"type": "non_supporte", "raison": "envoyer des mails ou des messages"}
    if re.search(r"\b(?:installe|installer|telecharge|telecharger|desinstalle)\b", n) and re.search(r"\b(?:logiciel|application|appli|programme|fichier|jeu)\b", n):
        return {"type": "non_supporte", "raison": "installer ou télécharger des programmes"}

    if re.search(r"\.(?:exe|cmd|vbs|msi|scr|dll|lnk|reg|jar|hta|wsf)\b", n) and re.search(r"\b" + VERBES_CREATION + r"\b", n):
        return {"type": "non_supporte", "raison": "créer des programmes ou des scripts (par sécurité)"}

    # --- Ouvrir un dossier dans l'explorateur
    if re.search(r"\b(?:ouvre|ouvrir|affiche|montre)\b.*\b(?:dossier|espace de travail|repertoire)\b", n) and not re.search(r"\.\w{2,4}\b", n):
        return {"type": "ouvrir_dossier"}

    # --- Ouvrir une application
    if re.search(r"\b" + VERBES_OUVERTURE + r"\b", n):
        application = _nom_application(n)
        if application:
            return {"type": "ouvrir_application", "nom": application}
        fichier = re.search(r"([\w\-]+\." + EXTENSIONS + r")\b", n)
        if fichier:
            return {"type": "afficher_fichier", "nom": _extraire(original, n, fichier.start(1), fichier.end(1))}
        if re.search(r"\b(?:application|appli|programme|logiciel)\b", n) or len(mots) <= 3:
            apres = _apres(r"\b" + VERBES_OUVERTURE + r"\s+(?:moi\s+)?(?:(?:l|le|la|les|un|une)\s+)?", original, n)
            return {"type": "application_inconnue", "nom": _nettoyer_nom(apres or "")}

    # --- Montrer / lire un fichier précis
    fichier = re.search(r"([\w\-]+\." + EXTENSIONS + r")\b", n)
    if fichier and re.search(r"\b(?:lis|lire|montre|affiche|afficher|voir|vois|ouvre|resume|resumer|contenu)\b", n) \
            and not re.search(r"\b" + VERBES_CREATION + r"\b", n):
        return {"type": "afficher_fichier", "nom": _extraire(original, n, fichier.start(1), fichier.end(1))}

    # --- Lister les fichiers
    if re.search(r"\b(?:liste|lister|montre|affiche|quels|quelles|voir)\b.*\b(?:fichiers|documents)\b", n):
        return {"type": "lister_fichiers"}

    # --- Créer un fichier : seulement si tu le demandes avec un verbe de création ET un objet « fichier »
    # Garde-fou : une question sur Crix lui-même (« comment tu fais », « donne ... des exemples ») ne doit jamais
    # être prise pour un ordre de création, même si elle contient par coïncidence un verbe et un objet « fichier ».
    if re.search(r"\b" + VERBES_CREATION + r"\b", n) and re.search(r"\b" + OBJETS_FICHIER + r"\b|\." + EXTENSIONS + r"\b", n) \
            and not re.search(r"\bcomment (?:tu|on|je|vous)\b|\bpourquoi (?:tu|on|je|vous)\b|\d+\s*exemples?\b"
                              r"|\b(?:que|qu) (?:tu|vous) (?:peux|peut|sais)\b.{0,20}\b(?:realise|faire|creer|construire)\b"
                              r"|\bquel(?:les?|s)? (?:est|sont|sera|seront)\b|\best ce que\b.{0,25}\bcapable\b", n):
        extension = re.search(r"[\w\-]+\.(" + EXTENSIONS + r")\b", n)
        if re.search(r"\bsite\b|\bsites\b", n) and not extension:
            genre = "site"
        elif extension:
            genre = {"htm": "html", "log": "txt", "yml": "yaml"}.get(extension.group(1), extension.group(1))
        elif re.search(r"\bphp\b", n):
            genre = "php"
        elif re.search(r"\b(?:typescript|tsx?)\b", n):
            genre = "ts"
        elif re.search(r"\b(?:react|jsx)\b", n):
            genre = "jsx"
        elif re.search(r"\bvue\b", n):
            genre = "vue"
        elif re.search(r"\bjava\b", n):
            genre = "java"
        elif re.search(r"\b(?:c sharp|csharp)\b", n):
            genre = "cs"
        elif re.search(r"\b(?:golang|go)\b", n) and re.search(r"\b(?:script|programme|fichier|code)\b", n):
            genre = "go"
        elif re.search(r"\brust\b", n):
            genre = "rs"
        elif re.search(r"\bruby\b", n):
            genre = "rb"
        elif re.search(r"\b(?:bash|shell)\b", n):
            genre = "sh"
        elif re.search(r"\bsvg\b", n):
            genre = "svg"
        elif re.search(r"\btoml\b", n):
            genre = "toml"
        elif re.search(r"\bini\b", n):
            genre = "ini"
        elif re.search(r"\blatex\b", n):
            genre = "tex"
        elif re.search(r"\bvcard\b|\bfiche contact\b", n):
            genre = "vcf"
        elif re.search(r"\bcalendrier\b.*\bics\b|\bics\b", n):
            genre = "ics"
        elif re.search(r"\b(?:html|page|pages|vitrine|landing|accueil|formulaire|formulaires|portfolio)\b", n):
            genre = "html"
        elif re.search(r"\bpdf\b", n):
            genre = "pdf"
        elif re.search(r"\b(?:docx|word)\b", n):
            genre = "docx"
        elif re.search(r"\bpython\b|\bscript python\b", n):
            genre = "py"
        elif re.search(r"\bpowershell\b", n):
            genre = "ps1"
        elif re.search(r"\bjavascript\b", n):
            genre = "js"
        elif re.search(r"\bsql\b", n):
            genre = "sql"
        elif re.search(r"\bcsv\b|\btableau\b", n):
            genre = "csv"
        elif re.search(r"\bjson\b", n):
            genre = "json"
        elif re.search(r"\bxml\b", n):
            genre = "xml"
        elif re.search(r"\byaml\b", n):
            genre = "yaml"
        elif re.search(r"\bmarkdown\b", n):
            genre = "md"
        elif re.search(r"\bcss\b|\bfeuille de style\b", n):
            genre = "css"
        elif re.search(r"\bscripts?\b", n):
            genre = "py"
        else:
            genre = "txt"
        nom = None if genre == "site" else _nom_fichier(original, n, genre)
        return {"type": "creer_fichier", "nom": nom, "genre": genre, "demande": str(texte).strip()}

    return None


# ---------------------------------------------------------------------------
# Plusieurs ordres dans une seule phrase : « ouvre la calculatrice, crée un projet puis range mes fichiers »
# ---------------------------------------------------------------------------

_ATOMIQUES = {"creer_routine", "recherche_web", "images_web", "actualites", "retenir_nom", "capacite", "capacites", "non_supporte"}
# Phrases qui ne se découpent JAMAIS (leur texte contient lui-même des « et » ou des virgules)
_INDIVISIBLES = {"plan_creer", "rappel_creer", "tache_ajouter", "note_ajouter", "agenda_ajouter", "consigne_ajouter", "idees", "comparer", "quiz_creer",
                 "veille_ajouter", "budget_ajouter", "code_expliquer", "code_verifier", "presse_papiers", "creer_routine", "capacite", "capacites", "non_supporte", "retenir_nom", "memoire_retenir", "memoire_oublier", "code_definir", "code_demander"}
_INDIVISIBLES |= {"wifi_actif_scan", "wifi_actif_audit", "wifi_actif_capture",
                  "wifi_actif_casser", "wifi_actif_deauth", "wifi_actif_beacon", "wifi_actif_jumeau"}
_VERBES_REPRIS = re.compile(r"^(?:ouvre|ouvrir|lance|lancer|cree|creer|genere|ecris|fais|fabrique|dessine|range|ranger|ferme|fermer|montre|affiche)\b")
_VERBES_ORDRE = (r"(?:ouvre|ouvrir|lance|lancer|cree|creer|genere|ecris|fais|fabrique|dessine|range|ranger|ferme|fermer|montre|affiche|donne|dis|cherche|"
                 r"recherche|trouve|connecte|deconnecte|reconnecte|prends|monte|baisse|coupe|calcule|retiens|efface|verrouille|copie|deplace|execute|"
                 r"active|desactive|compresse|zippe|projette|va|mets|met|peins|imagine|fait|donnes|liste|vide|reinitialise|annule)")
MAX_ORDRES = 8


def _couper(original, n, motif):
    """Coupe le texte ORIGINAL (accents conservés) aux endroits où le texte normalisé correspond au motif."""
    if len(original) != len(n):
        original = n
    morceaux, debut = [], 0
    for trouve in re.finditer(motif, n):
        morceaux.append(original[debut:trouve.start()])
        debut = trouve.end()
    morceaux.append(original[debut:])
    return [m.strip(" .;!?,") for m in morceaux if m.strip(" .;!?,")]


def _est_ordre(intention):
    return intention is not None and intention["type"] not in ("aucune_action", "application_inconnue")


def decouper(texte):
    """
    Renvoie la liste des ordres (au moins 2) si la phrase en contient plusieurs, sinon [].

    1) Séparateurs « forts » (« ; », « puis », « ensuite », « et puis », « après ça », ou « et » / virgule SUIVIS d'un verbe d'action) :
       chaque morceau doit être un ordre à lui seul (sinon il complète l'ordre précédent). Marche aussi pour la recherche, les actualités, les images.
    2) Sinon, pour une phrase simple (« ouvre la calculatrice et le bloc-notes »), tous les « et » et virgules séparent, et le verbe
       du premier ordre est repris pour les morceaux incomplets.
    """
    original, n = _aligner(texte)
    if len(n) < 8:
        return []
    entier = analyser(texte)
    if entier is not None and entier["type"] in _INDIVISIBLES:
        return []

    fort = r"\s*(?:;|\bet puis\b|\bpuis\b|\bensuite\b|\bapres (?:ca|cela)\b|\bet aussi\b|\bainsi que\b|(?:,|\bet\b)(?=\s*" + _VERBES_ORDRE + r"\b))\s*"
    morceaux = _couper(original, n, fort)
    ordres = []
    if len(morceaux) >= 2:
        for morceau in morceaux:
            intention = analyser(morceau)
            if _est_ordre(intention):
                ordres.append(morceau)
            elif ordres:
                ordres[-1] += " " + morceau
            else:
                ordres = []
                break
        if len(ordres) >= 2:
            return ordres[:MAX_ORDRES]

    if entier is None or entier["type"] in _ATOMIQUES or len(n) < 10:
        return []
    morceaux = _couper(original, n, r"\s*(?:,|;|\bet puis\b|\bpuis\b|\bensuite\b|\bet\b)\s*")
    if entier["type"] == "creer_fichier" and not all(re.search(r"\.\w{2,4}\b", m) for m in morceaux[1:]):
        return []                                  # « crée le site en html, css et js » : UNE demande (pas trois fichiers)
    if len(morceaux) < 2:
        return []
    ordres = []
    for morceau in morceaux:
        intention = analyser(morceau)
        if _est_ordre(intention) and intention["type"] not in _ATOMIQUES:
            ordres.append(morceau)
            continue
        if not ordres:
            return []                              # le premier morceau doit déjà être un ordre
        premier = normaliser(ordres[-1]).split()[0]
        if _VERBES_REPRIS.match(premier):
            repris = analyser(ordres[-1].split()[0] + " " + morceau)
            if _est_ordre(repris) and repris["type"] not in _ATOMIQUES:
                ordres.append(ordres[-1].split()[0] + " " + morceau)
                continue
        ordres[-1] += " " + morceau                # simple complément de l'ordre précédent
    return ordres[:MAX_ORDRES] if len(ordres) >= 2 else []
