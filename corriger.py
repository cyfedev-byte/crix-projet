"""
Module Correction de Crix : nettoyer ce que le modèle écrit AVANT de te l'afficher.

Trois protections :
  1. retirer les « appels d'outils » qui s'affichent par erreur en texte ({"name": ...}) ;
  2. remplacer toute phrase qui prétend qu'une action a été faite alors que ce n'est pas le cas
     (« j'ai créé le fichier... », « voici la calculatrice... ») : seul le code agit vraiment ;
  3. corriger les fautes courantes et la mise en forme des espaces.

Pour corriger une faute que tu vois souvent : ajoute une ligne dans FAUTES_COURANTES.
"""

import re

import intentions

# (motif, remplacement) : appliqué sur le texte final, mots entiers uniquement.
FAUTES_COURANTES = [
    (r"\bsa va\b", "ça va"), (r"\bca va\b", "ça va"), (r"\bça\s+va\s+bien\s+et\s+toi\b", "ça va bien, et toi"),
    (r"\bdéja\b", "déjà"), (r"\bdeja\b", "déjà"), (r"\bvoila\b", "voilà"), (r"\bdesolé\b", "désolé"),
    (r"\bdésole\b", "désolé"), (r"\bdacord\b", "d'accord"), (r"\bd accord\b", "d'accord"),
    (r"\bquelquechose\b", "quelque chose"), (r"\bparceque\b", "parce que"), (r"\bpuisque\b", "puisque"),
    (r"\bà bientot\b", "à bientôt"), (r"\ba bientôt\b", "à bientôt"), (r"\bbientot\b", "bientôt"),
    (r"\bplutot\b", "plutôt"), (r"\bmaintenent\b", "maintenant"), (r"\bmaitenant\b", "maintenant"),
    (r"\bsuper\s+bien\s+merci\b", "très bien, merci"), (r"\bcreé\b", "créé"), (r"\bcree\b(?=\s+(?:le|la|un|une|ce|cette)\b)", "créé"),
    (r"\bfichiés\b", "fichiers"), (r"\bfichié\b", "fichier"), (r"\bj'ai fais\b", "j'ai fait"),
    (r"\bje peut\b", "je peux"), (r"\bje veut\b", "je veux"), (r"\btu peut\b", "tu peux"), (r"\btu veut\b", "tu veux"),
    (r"\bje suis désoler\b", "je suis désolé"), (r"\bpeut être\b(?=\s+(?:que|de|un|une|le|la)\b)", "peut-être"),
    (r"\bquand même\b", "quand même"), (r"\bau jour d'aujourd'hui\b", "aujourd'hui"),
    (r"\bvraiement\b", "vraiment"), (r"\bsurment\b", "sûrement"), (r"\bévidamment\b", "évidemment"),
    (r"\bdéfinitivement\b", "définitivement"),
]

_FAUTES = [(re.compile(m, re.I), r) for m, r in FAUTES_COURANTES]

# Une réponse qui contient une de ces phrases prétend avoir AGI.
_AFFIRME_ACTION = re.compile(
    r"\bj ai (?:cree|ouvert|supprime|enregistre|lance|genere|envoye|deplace|efface|redige|ecrit|modifie|installe|telecharge)\b"
    r"|\bje (?:viens de|vais) (?:creer|ouvrir|supprimer|lancer|generer|enregistrer)\b"
    r"|\b(?:fichier|page|projet|document|dossier|site)s?\b[^\n]{0,70}\b(?:est|sont|a ete|ont ete) (?:maintenant |bien |desormais )?(?:cree|creee|ouvert|ouverte|genere|generee|enregistre|enregistree|supprime|supprimee)s?\b"
    r"|\bvoici (?:le|la) (?:contenu|calculatrice|fichier)\b"
    r"|\bvoici l invite\b",
)

_AFFIRME_RECHERCHE = re.compile(r"\bje (?:recherche|cherche|consulte|fouille|parcours)\b|\bvoici (?:quelques |des )?(?:images?|photos?)\b|\bces (?:images?|photos?) proviennent\b|\bj ai (?:trouve|cherche|recherche)\b")
MESSAGE_RECHERCHE_NON_FAITE = ("Je n'ai rien cherché sur internet pour cette demande, je préfère être honnête. "
                               "Dis « cherche sur internet » suivi de ta question, ou « montre-moi des images de » suivi du sujet.")
MESSAGE_RIEN_FAIT = ("Je n'ai rien fait sur ton PC pour cette demande, je préfère être honnête. "
                     "Pour créer un fichier, dis par exemple « crée un fichier notes.txt » ; "
                     "pour une application, « ouvre la calculatrice ».")

_JSON_OUTIL = re.compile(r"\{[^{}]*\"(?:name|function|tool|action)\"[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", re.S)


def retirer_appels_outils(texte):
    """Enlève les blocs JSON d'appel d'outil écrits comme du texte."""
    def remplacer(trouve):
        bloc = trouve.group(0)
        return "" if re.search(r"\"(?:arguments|parameters)\"|\"name\"\s*:", bloc) else bloc
    return _JSON_OUTIL.sub(remplacer, texte).strip()


def affirme_une_action(texte):
    return bool(_AFFIRME_ACTION.search(intentions.normaliser(texte)))


def corriger_orthographe(texte):
    for motif, remplacement in _FAUTES:
        texte = motif.sub(remplacement, texte)
    texte = re.sub(r"[ \t]{2,}", " ", texte)
    texte = re.sub(r"[ \t]+([,.;])", r"\1", texte)
    texte = re.sub(r"[ \t]+\n", "\n", texte)
    # Une phrase commence par une majuscule.
    texte = re.sub(r"(^|[.!?]\s+)([a-zàâçéèêëîïôûù])", lambda m: m.group(1) + m.group(2).upper(), texte)
    return texte.strip()


_ACCROCHE = re.compile(r"^\s*(?:Bonjour|Bonsoir|Salut|Bon après-midi)[ ,.!]+(?:(?:Nous sommes|Il est|On est)[^.\n]*\.\s*)*(?:Je suis Crix[^.\n]*\.\s*)?(?:Je suis (?:prêt|là|disponible)[^.\n]*\.\s*)?", re.I)
_EXEMPLE_PARASITE = re.compile(r"\s*(?:Par exemple,? )?si (?:vous|tu) me demandez?s? [^\n]*?(?:répondrai|je te dirai|je vous dirai)[^\n]*$", re.I | re.M)
_LIEN_MD = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_LIEN_NU = re.compile(r"\s*\(?<?https?://[^\s)>\]]+>?\)?")


def epurer(texte, salutation_demandee=False, lien_demande=False):
    """
    Mise en forme « professionnelle » : plus de formule d'accroche répétée (« Bonjour. Nous sommes mercredi… Je suis Crix… »),
    plus de phrase-exemple parasite, plus de Markdown brut (**gras**, [lien](adresse)), plus de liens partout.
    """
    if not salutation_demandee:
        retire = _ACCROCHE.sub("", texte, count=1)
        if retire.strip():
            texte = retire
    texte = _EXEMPLE_PARASITE.sub("", texte)
    if not lien_demande:
        texte = _LIEN_MD.sub(lambda m: "" if m.group(1).startswith("http") else m.group(1), texte)
        texte = re.sub(r"^\s*(?:Sources?|Lien|Liens|Site web)\s*:?\s*$", "", texte, flags=re.M | re.I)
        texte = re.sub(r"(?im)^\s*(?:Sources?|Lien|Liens|Site web|Pour en savoir plus[^:\n]*)\s*:\s*(?:https?://\S+)?\s*$", "", texte)
        texte = _LIEN_NU.sub("", texte)
        texte = re.sub(r"(?i)\s*(?:Vous pouvez en savoir plus[^.\n]*?(?:site web|site)[^.\n]*\.?)\s*$", "", texte)
    else:
        texte = _LIEN_MD.sub(lambda m: m.group(2), texte)
    texte = re.sub(r"\*\*([^*\n]+)\*\*", r"\1", texte)
    texte = re.sub(r"(?m)^\s*[*-]\s+", "• ", texte)
    texte = re.sub(r"(?m)^#{1,6}\s*", "", texte)
    texte = re.sub(r"\n{3,}", "\n\n", texte)
    return texte.strip()


def nettoyer_reponse(texte, action_faite=False, salutation_demandee=False, lien_demande=False):
    """
    Texte final à afficher. `action_faite` = True quand le code a réellement fait une action
    pendant ce tour (alors une phrase annonçant une action est légitime).
    """
    texte = retirer_appels_outils(texte)
    if not texte:
        return "Je n'ai pas de réponse à te donner. Peux-tu reformuler ?"
    if not action_faite and _AFFIRME_RECHERCHE.search(intentions.normaliser(texte)):
        return MESSAGE_RECHERCHE_NON_FAITE
    if not action_faite and affirme_une_action(texte):
        return MESSAGE_RIEN_FAIT
    texte = epurer(texte, salutation_demandee, lien_demande) or texte
    return corriger_orthographe(texte)
