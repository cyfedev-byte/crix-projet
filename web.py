"""
Phase 3 - Modules connectés : recherche sur internet et actualités.

Règles (cahier des charges, sections 3 et 4.3) :
  - ces modules sont OPTIONNELS : sans internet ils échouent proprement (WebErreur) et Crix reste utilisable ;
  - lecture seule : on envoie une requête de recherche, on lit des résultats. Rien n'est téléchargé ni exécuté ;
  - seuls deux services sont contactés (liste blanche ci-dessous), en HTTPS ;
  - la requête quitte le PC : Crix le dit, et le réglage "web": false dans reglages.json coupe tout.
Bibliothèque standard uniquement.
"""

import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html import unescape

import actions

SERVICES_AUTORISES = ("html.duckduckgo.com", "www.bing.com", "news.google.com", "fr.wikipedia.org", "commons.wikimedia.org")
HOTES_IMAGES = ("upload.wikimedia.org",)
TAILLE_MAX_IMAGE = 2_000_000
TYPES_IMAGES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}
DELAI = 10
TAILLE_MAX = 600_000
AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


class WebErreur(Exception):
    """Un module connecté ne peut pas répondre (pas d'internet, service injoignable...)."""
    hors_ligne = True       # vrai : le problème vient de la connexion


class AucunResultat(WebErreur):
    """La connexion marche, mais la recherche n'a rien donné (ou le moteur a refusé de répondre)."""
    hors_ligne = False


def _telecharger(url):
    hote = urllib.parse.urlparse(url)
    if hote.scheme != "https" or hote.hostname not in SERVICES_AUTORISES:
        raise WebErreur("Adresse non autorisée.")
    if not actions.internet_disponible():
        raise WebErreur("Pas de connexion internet pour l'instant (Wi-Fi coupé ou réseau sans accès).")
    demande = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept-Language": "fr-FR,fr;q=0.9"})
    try:
        with urllib.request.urlopen(demande, timeout=DELAI) as reponse:
            return reponse.read(TAILLE_MAX).decode("utf-8", errors="replace")
    except Exception as erreur:
        raise WebErreur("Le service de recherche ne répond pas (" + type(erreur).__name__ + ").")


def _texte(html):
    return " ".join(unescape(re.sub(r"<[^>]+>", "", html)).split())


def _vrai_lien(lien):
    """DuckDuckGo passe par un lien de redirection : on récupère l'adresse réelle."""
    lien = unescape(lien)
    if lien.startswith("//"):
        lien = "https:" + lien
    adresse = urllib.parse.parse_qs(urllib.parse.urlparse(lien).query).get("uddg")
    return urllib.parse.unquote(adresse[0]) if adresse else lien


def analyser_resultats(html, maximum=5):
    """Extrait [{titre, lien, extrait}] de la page de résultats DuckDuckGo (version HTML)."""
    resultats = []
    for bloc in re.split(r'<div class="[^"]*\bresult\b[^"]*"', html)[1:]:
        titre = re.search(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', bloc, re.S)
        if not titre:
            continue
        extrait = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', bloc, re.S)
        lien = _vrai_lien(titre.group(1))
        if not lien.startswith("http"):
            continue
        resultats.append({"titre": _texte(titre.group(2)), "lien": lien, "extrait": _texte(extrait.group(1)) if extrait else ""})
        if len(resultats) >= maximum:
            break
    return resultats


def _json(url):
    try:
        return json.loads(_telecharger(url))
    except ValueError:
        raise WebErreur("Réponse illisible du service d'images.")


def analyser_resultats_bing(xml, maximum=5):
    """Résultats du flux RSS de Bing : [{titre, lien, extrait}]."""
    try:
        racine = ET.fromstring(xml)
    except ET.ParseError:
        return []
    resultats = []
    for item in racine.iter("item"):
        titre, lien = _texte(item.findtext("title") or ""), (item.findtext("link") or "").strip()
        if titre and lien.startswith("http"):
            resultats.append({"titre": titre, "lien": lien, "extrait": _texte(item.findtext("description") or "")})
        if len(resultats) >= maximum:
            break
    return resultats


def _bloque(html):
    return bool(re.search(r"anomaly|captcha|challenge|unusual traffic|are you a robot", html, re.I))


ADULTE = re.compile(r"xnxx|xvideos|pornhub|xhamster|redtube|youporn|porn|\bsex(?:e|y)?\b|\bxxx\b|hentai|onlyfans|erotic|erotique|escort", re.I)
MOTS_VIDES = {"le", "la", "les", "un", "une", "des", "de", "du", "d", "l", "et", "en", "au", "aux", "sur", "pour", "que", "qui", "quoi",
              "moi", "oeuvre", "litteraire", "anime", "film", "serie", "livre", "roman", "recherche", "internet"}
# Mots qui décrivent le TYPE d'information voulue (pas le sujet) : ils ne servent pas à juger si un résultat est pertinent.
MOTS_GENERIQUES = {"personnage", "personnages", "acteur", "acteurs", "episode", "episodes", "saison", "saisons", "histoire", "synopsis",
                   "resume", "intrigue", "auteur", "createur", "informations", "information", "infos", "details", "precis", "precise",
                   "precises", "images", "image", "photo", "photos", "recherches", "recherche", "fiche", "tout", "propos", "sujet"}
MOTS_VIDES |= MOTS_GENERIQUES


def _sans_accents(texte):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", texte.lower()) if unicodedata.category(c) != "Mn")


def mots_cles(requete):
    """Les mots importants d'une demande (sans accents ni petits mots) : sert à écarter les résultats hors sujet."""
    return [m for m in re.findall(r"[a-z0-9]+", _sans_accents(requete)) if len(m) > 3 and m not in MOTS_VIDES]


def _pertinent(resultat, requete):
    """Écarte le contenu adulte et les résultats sans aucun rapport avec la demande."""
    texte = resultat["titre"] + " " + resultat["lien"] + " " + resultat.get("extrait", "")
    if ADULTE.search(_sans_accents(texte)) and not ADULTE.search(_sans_accents(requete)):
        return False
    cles = mots_cles(requete)
    if not cles:
        return True
    t = _sans_accents(texte)
    return any(c[:5] in t for c in cles)     # 5 premières lettres : tolère pluriels et petites fautes


ACTUALITE = re.compile(r"\b(?:score|scores|resultat|resultats|match|matchs|prix|cours|meteo|temperature|hier|aujourd hui|aujourd|demain|ce soir|cette semaine|derniers?|dernieres?|classement|en direct|vs|contre)\b")
_MOTS_INUTILES = {"quel", "quelle", "quels", "quelles", "est", "sont", "le", "la", "les", "un", "une", "du", "de", "des", "d", "l", "hier", "aujourd", "hui", "demain",
                  "recherche", "cherche", "moi", "dis", "donne", "match", "pour", "sur", "en", "et", "a", "au", "aux", "qui", "que", "yo", "svp", "stp", "opposant"}


def requete_simplifiee(requete):
    """« quel est le score du match d'hier le 20 psg VS fcb » -> « score psg vs fcb » (mots-clés seulement)."""
    mots = [m for m in re.findall(r"[a-z0-9]+", _sans_accents(requete)) if m not in _MOTS_INUTILES and not (m.isdigit() and len(m) <= 2)]
    return " ".join(mots)


def _wikipedia_textes(requete, maximum=3):
    """Pages Wikipédia les plus proches de la demande (résumé de chaque page) : très fiable pour œuvres, personnes, lieux, notions."""
    propre = " ".join(re.sub(r"[\"“”«»]", " ", requete).split())
    donnees = _json("https://fr.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": propre, "gsrlimit": maximum, "gsrnamespace": 0,
        "prop": "extracts", "exintro": 1, "explaintext": 1, "exchars": 450, "exlimit": maximum, "format": "json", "formatversion": 2}))
    pages = sorted(donnees.get("query", {}).get("pages", []), key=lambda p: p.get("index", 99))
    return [{"titre": p.get("title", "") + " — Wikipédia", "extrait": " ".join((p.get("extract") or "").split()),
             "lien": "https://fr.wikipedia.org/wiki/" + urllib.parse.quote(p.get("title", "").replace(" ", "_"))}
            for p in pages if p.get("extract")]


def rechercher(requete, maximum=5, _seconde_chance=False):
    """
    Wikipédia (fiable) puis DuckDuckGo, puis Bing (flux RSS) en secours. Les résultats adultes ou sans rapport avec la
    demande sont écartés : mieux vaut peu de résultats justes que du bruit.
    """
    requete = " ".join(str(requete).split())[:200]
    if not requete:
        raise AucunResultat("Je n'ai pas compris ce que je dois chercher.")
    resultats, bloque = [], False

    def ajouter(liste, strict=True):
        for r in liste:
            bon = _pertinent(r, requete) if strict else not ADULTE.search(_sans_accents(r["titre"]))
            if bon and all(r["lien"] != e["lien"] for e in resultats):
                resultats.append(r)

    def connexion_coupee(erreur):
        return erreur.hors_ligne and "internet" in str(erreur)

    if ACTUALITE.search(_sans_accents(requete)):
        try:        # scores, prix, météo, « hier »… : les titres de presse récents sont la meilleure source
            for i in _flux_actualites(requete_simplifiee(requete), "FR", 6):
                ajouter([{"titre": i["titre"], "extrait": i["titre"] + (" (" + i["source"] + ")" if i["source"] else ""), "lien": i["lien"],
                          "source_nom": i["source"] or "Presse"}], strict=False)
        except WebErreur as erreur:
            if connexion_coupee(erreur):
                raise
    try:
        ajouter(_wikipedia_textes(requete, 3))
    except WebErreur as erreur:
        if connexion_coupee(erreur):
            raise
    try:
        html = _telecharger("https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": requete, "kl": "fr-fr"}))
        ajouter(analyser_resultats(html, maximum))
        bloque = _bloque(html)
    except WebErreur as erreur:
        if connexion_coupee(erreur):
            raise
    if len(resultats) < 3:
        try:
            xml = _telecharger("https://www.bing.com/search?" + urllib.parse.urlencode({"q": requete, "format": "rss", "setlang": "fr"}))
            ajouter(analyser_resultats_bing(xml, maximum))
        except WebErreur as erreur:
            if connexion_coupee(erreur):
                raise
    if resultats:
        return resultats[:maximum]
    simple = requete_simplifiee(requete)
    if not _seconde_chance and simple and simple.lower() != requete.lower():
        return rechercher(simple, maximum, _seconde_chance=True)     # on retire les mots qui gênent (« d'hier le 20 »…)
    if bloque:
        raise AucunResultat("Les moteurs de recherche n'ont pas répondu à cette demande (blocage temporaire). Réessaie dans quelques minutes.")
    raise AucunResultat("Je n'ai trouvé aucun résultat pertinent pour « " + requete + " ». Essaie avec d'autres mots (le titre exact aide).")


def analyser_actualites(xml, maximum=6):
    try:
        racine = ET.fromstring(xml)
    except ET.ParseError:
        raise WebErreur("Le flux d'actualités est illisible.")
    infos = []
    for item in racine.iter("item"):
        titre = _texte(item.findtext("title") or "")
        source = _texte(item.findtext("source") or "")
        lien = (item.findtext("link") or "").strip()
        if titre:
            infos.append({"titre": titre, "source": source, "lien": lien})
        if len(infos) >= maximum:
            break
    return infos


PAYS = {"CM": "Cameroun", "SN": "Sénégal", "CI": "Côte d'Ivoire", "GA": "Gabon", "CD": "RD Congo", "BJ": "Bénin", "TG": "Togo",
        "ML": "Mali", "BF": "Burkina Faso", "MA": "Maroc", "DZ": "Algérie", "TN": "Tunisie", "FR": "France", "BE": "Belgique", "CA": "Canada"}


def _flux_actualites(requete=None, pays="FR", maximum=6):
    """Un flux Google Actualités (édition du pays donné, en français)."""
    base = {"hl": "fr", "gl": pays, "ceid": pays + ":fr"}
    if requete:
        url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(dict(base, q=requete[:120]))
    else:
        url = "https://news.google.com/rss?" + urllib.parse.urlencode(base)
    return analyser_actualites(_telecharger(url), maximum)


def actualites(sujet=None, maximum=6, pays="FR"):
    infos = _flux_actualites(sujet, pays, maximum)
    if not infos:
        raise WebErreur("Aucune actualité trouvée.")
    return infos


def _sans_accents_min(texte):
    return _sans_accents(texte)


VILLES = {"CM": "Yaoundé OR Douala", "SN": "Dakar", "CI": "Abidjan", "GA": "Libreville", "CD": "Kinshasa", "BJ": "Cotonou", "TG": "Lomé",
          "ML": "Bamako", "BF": "Ouagadougou", "MA": "Rabat OR Casablanca", "DZ": "Alger", "TN": "Tunis"}


def _requete_pays(region):
    """Requête « Cameroun OR Yaoundé OR Douala » : l'édition nationale de Google Actualités renvoie surtout des titres français, la requête non."""
    pays = PAYS.get(region, "Cameroun")
    return pays + (" OR " + VILLES[region] if region in VILLES else "") + " when:3d"


# Journaux du Cameroun : une requête « site: » force Google Actualités à renvoyer la presse locale
SITES_PRESSE = {"CM": ["actucameroun.com", "journalducameroun.com", "cameroon-tribune.cm", "crtv.cm", "camer.be", "cameroon-info.net",
                       "mimimefoinfos.com", "datacameroon.com", "stopblablacam.com", "237actu.com", "lanouvelleexpression.info"]}
MOTS_PAYS = {"CM": r"cameroun|camerounais|yaounde|douala|garoua|bafoussam|bamenda|buea|maroua|ebolowa|bertoua|ngaoundere|kribi|biya|"
                   r"crtv|elecam|lions indomptables|fecafoot|minsante|mincom|camtel|eneo|sdf|cpdm|anglophone"}
MOTS_AFRIQUE = (r"afriqu|africain|sahel|maghreb|union africaine|\bcan\b|cedeao|cemac|nigeria|ghana|senegal|dakar|abidjan|cote d ivoire|mali|niger\b|burkina|"
                r"tchad|gabon|congo|kinshasa|brazzaville|centrafri|angola|zambie|zimbabwe|kenya|nairobi|ouganda|tanzanie|rwanda|burundi|ethiopie|soudan|somalie|"
                r"egypte|le caire|libye|tunisie|algerie|maroc|rabat|mauritanie|guinee|liberia|sierra leone|togo|benin|madagascar|mozambique|namibie|botswana|"
                r"afrique du sud|johannesburg|lagos|abuja|lome|cotonou|bamako|ouagadougou|conakry|libreville|niamey|ndjamena|bangui|malabo")


def _filtrer(infos, motif, domaines=()):
    """Garde seulement les titres qui parlent vraiment du sujet (un titre de Paris n'a rien à faire sous « Cameroun »)."""
    garde = []
    for i in infos:
        texte = _sans_accents(i["titre"] + " " + i.get("source", "")).lower()
        texte = re.sub(r"[^a-z0-9 ]+", " ", texte)
        if re.search(motif, texte) or any(d.split(".")[0] in texte.replace(" ", "") for d in domaines):
            garde.append(i)
    return garde


def _actus_pays(region, maximum):
    """Presse locale d'abord (requête site:), puis requête mots-clés ; tout est filtré. Peut renvoyer une liste vide."""
    motif = MOTS_PAYS.get(region) or _sans_accents(PAYS.get(region, "")).lower()
    domaines = SITES_PRESSE.get(region, [])
    trouves, derniere = [], None
    requetes = []
    if domaines:
        requetes.append(" OR ".join("site:" + d for d in domaines[:8]) + " when:3d")
    requetes.append(_requete_pays(region))
    for requete in requetes:
        try:
            trouves += _filtrer(_flux_actualites(requete, region, 15), motif, domaines)
        except WebErreur as erreur:
            derniere = erreur
        if len(trouves) >= maximum:
            break
    if not trouves and derniere is not None:
        raise derniere
    return trouves[:maximum]


def actualites_regionales(sujet=None, region="CM", par_rubrique=3):
    """
    Actualités classées par priorité : le pays choisi (Cameroun par défaut), puis l'Afrique, puis le monde.
    Renvoie [(rubrique, [ {titre, source, lien} ])]. Un sujet précis (ex. « football ») est cherché d'abord côté Cameroun/Afrique.
    Lève WebErreur seulement si rien n'a pu être récupéré.
    """
    region = region if region in PAYS else "CM"
    pays = PAYS[region]
    cle = _sans_accents(sujet or "").strip()
    rubriques = []
    if not cle:
        rubriques = [(pays, lambda: _actus_pays(region, par_rubrique + 2)),
                     ("Afrique", lambda: _filtrer(_flux_actualites("Afrique when:3d", region, 15), MOTS_AFRIQUE)[:par_rubrique]),
                     ("Monde", lambda: _flux_actualites(None, "FR", max(2, par_rubrique - 1)))]
    elif re.fullmatch(r"(?:le |du |au |l )?(?:cameroun|camerounaise?s?)", cle) or cle == _sans_accents(pays):
        rubriques = [(pays, lambda: _actus_pays(region, par_rubrique * 2))]
    elif re.fullmatch(r"(?:l |de l |en |d )?afrique(?: noire| centrale| de l ouest)?", cle):
        rubriques = [(sujet.strip().capitalize() if sujet else "Afrique", lambda: _flux_actualites(sujet, region, par_rubrique * 2))]
    elif re.fullmatch(r"(?:le )?monde|internationales?|international|mondiales?", cle):
        rubriques = [("Monde", lambda: _flux_actualites(None, "FR", par_rubrique * 2))]
    else:
        rubriques = [(sujet.strip().capitalize() + " · Cameroun et Afrique", lambda: _flux_actualites(sujet + " (" + pays + " OR Afrique)", region, par_rubrique + 1)),
                     (sujet.strip().capitalize() + " · Monde", lambda: _flux_actualites(sujet, "FR", par_rubrique))]
    sortie, vus, erreur_reseau = [], set(), None
    for titre, charger in rubriques:
        try:
            infos = charger()
        except WebErreur as erreur:
            if erreur.hors_ligne and "internet" in str(erreur):
                raise
            erreur_reseau = erreur
            continue
        uniques = []
        for i in infos:
            empreinte = re.sub(r"\W+", " ", _sans_accents(i["titre"]))[:60]
            if empreinte not in vus:
                vus.add(empreinte)
                uniques.append(i)
        if uniques:
            sortie.append((titre, uniques))
    if not sortie:
        raise erreur_reseau or WebErreur("Aucune actualité trouvée.")
    return sortie


# ---------------------------------------------------------------------------
# Images et exemples : Wikipédia (images + courts extraits) puis Wikimedia Commons (images libres de droits)
# Le programme télécharge lui-même les miniatures : ton navigateur ne contacte aucun site tiers.
# ---------------------------------------------------------------------------

def _images_wikipedia(requete, maximum):
    donnees = _json("https://fr.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": requete, "gsrlimit": 10, "gsrnamespace": 0,
        "prop": "pageimages|extracts", "piprop": "thumbnail", "pithumbsize": 420, "exintro": 1, "explaintext": 1,
        "exchars": 260, "exlimit": 10, "format": "json", "formatversion": 2}))
    pages = sorted(donnees.get("query", {}).get("pages", []), key=lambda p: p.get("index", 99))
    sortie = []
    for page in pages:
        miniature = (page.get("thumbnail") or {}).get("source", "")
        if miniature:
            titre = page.get("title", "")
            sortie.append({"titre": titre, "miniature": miniature, "extrait": " ".join((page.get("extract") or "").split()),
                           "lien": "https://fr.wikipedia.org/wiki/" + urllib.parse.quote(titre.replace(" ", "_")), "licence": "Wikipédia"})
        if len(sortie) >= maximum:
            break
    return sortie


def _images_commons(requete, maximum):
    donnees = _json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": requete, "gsrnamespace": 6, "gsrlimit": 10,
        "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 420, "format": "json", "formatversion": 2}))
    pages = sorted(donnees.get("query", {}).get("pages", []), key=lambda p: p.get("index", 99))
    sortie = []
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        miniature = info.get("thumburl", "")
        if not miniature or not re.search(r"\.(?:jpe?g|png|webp|gif)(?:$|\?)", miniature, re.I):
            continue
        meta = info.get("extmetadata") or {}
        titre = _texte((meta.get("ObjectName") or {}).get("value") or re.sub(r"^Fichier:|^File:|\.\w+$", "", page.get("title", "")))
        sortie.append({"titre": titre, "miniature": miniature, "extrait": "", "lien": info.get("descriptionurl", ""),
                       "licence": _texte((meta.get("LicenseShortName") or {}).get("value") or "Wikimedia Commons")})
        if len(sortie) >= maximum:
            break
    return sortie


def _octets(url):
    """Télécharge une miniature (liste blanche stricte, image uniquement, taille limitée). Renvoie (octets, extension)."""
    hote = urllib.parse.urlparse(url)
    if hote.scheme != "https" or hote.hostname not in HOTES_IMAGES:
        raise WebErreur("Adresse d'image non autorisée.")
    demande = urllib.request.Request(url, headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(demande, timeout=DELAI) as reponse:
            type_ = (reponse.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if type_ not in TYPES_IMAGES:
                raise WebErreur("Type d'image non pris en charge.")
            donnees = reponse.read(TAILLE_MAX_IMAGE + 1)
    except WebErreur:
        raise
    except Exception as erreur:
        raise WebErreur("Image indisponible (" + type(erreur).__name__ + ").")
    if len(donnees) > TAILLE_MAX_IMAGE:
        raise WebErreur("Image trop grosse.")
    return donnees, TYPES_IMAGES[type_]


def chercher_images(requete, maximum=6):
    """
    Renvoie [{titre, extrait, lien, licence, octets, extension}] : de vraies miniatures téléchargées.
    Sans internet ou sans résultat : WebErreur / liste vide, sans jamais bloquer le reste de Crix.
    """
    requete = " ".join(str(requete).split())[:150]
    if not requete:
        raise AucunResultat("Je n'ai pas compris de quoi chercher des images.")
    trouvees = []
    for source in (_images_wikipedia, _images_commons):
        try:
            trouvees += source(requete, maximum)
        except WebErreur as erreur:
            if erreur.hors_ligne and "internet" in str(erreur):
                raise
        if len(trouvees) >= maximum:
            break
    sortie = []
    for element in trouvees[:maximum + 2]:
        try:
            element["octets"], element["extension"] = _octets(element.pop("miniature"))
        except WebErreur:
            continue
        sortie.append(element)
        if len(sortie) >= maximum:
            break
    if not sortie:
        raise AucunResultat("Je n'ai trouvé aucune image pour « " + requete + " ».")
    return sortie


# ---------------------------------------------------------------------------
# Requêtes précises : on retire les tournures de politesse, on reprend le sujet précédent si besoin
# ---------------------------------------------------------------------------

_DEBUTS = re.compile(
    r"^(?:(?:s il te plait|stp|crix|dis moi|donne moi|montre moi|trouve moi|fais moi|fait moi|je veux|je voudrais|j aimerais|peux tu|pourrais tu)\s+)*"
    r"(?:(?:(?:fais|fait|faire|lance|lancer|effectue|effectuer)\s+(?:moi\s+)?)?(?:des|les|une|la|un|le)?\s*recherches?(?:\s+(?:precis(?:es?)?|detaill\w+|approfondi\w*))?"
    r"|(?:cherche|chercher|recherche|rechercher|trouve|trouver)(?:\s+(?:des|les|des)\s+(?:informations?|infos|details))?"
    r"|(?:tout|des informations?|des infos|plus d informations?|les details)(?:\s+(?:precises?|complets?))?"
    r"|(?:parle|parler)(?:\s+moi)?|(?:savoir|connaitre)(?:\s+tout)?"
    r"|(?:qui est|qui sont|qui etait|c est qui|c est quoi|qu est ce que c est que|qu est ce que c est|qu est ce qu un|qu est ce qu une|qu est ce que|quel est|quelle est|que veut dire))?"
    r"(?:\s+(?:sur|a propos de|au sujet de|concernant|de|d|du|des|l|la|le|les|un|une)\b)*\s*", re.I)
_PRONOMS = re.compile(r"\b(?:lui|elle|eux|ca|cela|ce sujet|en question|dont on parle|dont on parlait|du meme|celui ci|celle ci|ci dessus)\b")
_REFERENCE = re.compile(r"\b(?:l o\w{0,3}uvre|de l o\w{0,3}uvre|l anime|cet anime|cette serie|ce film|ce livre|ce jeu|ce personnage|le protagoniste|le heros|l heroine|son histoire|ses personnages|sa serie)\b")


def nettoyer_requete(requete, sujet_precedent=""):
    """
    « fait les recherche precis sur les personnage et de rimuru » -> « personnage et de rimuru ».
    Si la demande ne contient aucun vrai sujet (« et les personnages ? », « parle-moi de lui ») ou renvoie au sujet précédent,
    le sujet précédent est repris : « rimuru personnages ».
    """
    import intentions
    brut = " ".join(str(requete).split()).strip(" ?!.,;:")
    norm = intentions.normaliser(brut)
    original = re.sub(r"[’'`]", " ", brut)
    trouve = _DEBUTS.match(norm)
    propre = original[trouve.end():] if trouve and len(original) == len(norm) else (norm[trouve.end():] if trouve else original)
    propre = re.sub(r"^(?:et|de|des|du|d|l|le|la|les|un|une)\s+", "", propre.strip(), flags=re.I).strip(" ?!.,;:") or brut
    if sujet_precedent and _REFERENCE.search(intentions.normaliser(propre)) and not _sans_accents(sujet_precedent)[:6] in _sans_accents(propre):
        reste = " ".join(m for m in re.findall(r"\w+", propre) if _sans_accents(m) not in (MOTS_VIDES - MOTS_GENERIQUES) and _sans_accents(m) not in ("cite", "combien", "sont", "deja", "sortie", "sorties", "sorti", "liste", "donne", "dis", "quels", "quelles", "quel", "quelle", "est", "ont", "ete", "oeuvre", "ouevre", "anime", "serie", "film", "livre", "jeu", "protagoniste", "heros", "heroine", "ce", "cet", "cette", "ses", "son", "sa"))
        return (sujet_precedent + " " + reste).strip()[:200]
    if sujet_precedent:
        cles = mots_cles(propre)
        if not cles or _PRONOMS.search(intentions.normaliser(propre)):
            reste = _PRONOMS.sub(" ", intentions.normaliser(propre)).strip()
            propre = (sujet_precedent + " " + (reste if not cles else "")).strip()
            if not cles:
                generiques = [m for m in re.findall(r"[a-z]+", intentions.normaliser(brut)) if m in MOTS_GENERIQUES]
                propre = (sujet_precedent + " " + " ".join(generiques)).strip()
    return propre[:200]


_NOMS_SOURCES = {"fr.wikipedia.org": "Wikipédia", "en.wikipedia.org": "Wikipedia", "commons.wikimedia.org": "Wikimedia Commons",
                 "news.google.com": "Google Actualités", "www.bing.com": "Bing", "html.duckduckgo.com": "DuckDuckGo"}


def nom_source(lien, titre=""):
    """Nom lisible d'une source (« Wikipédia », « Crunchyroll »…) au lieu d'une adresse."""
    hote = (urllib.parse.urlparse(lien).hostname or "").lower()
    if hote in _NOMS_SOURCES:
        return _NOMS_SOURCES[hote]
    hote = re.sub(r"^(?:www|fr|m|en)\.", "", hote)
    base = hote.split(".")[0] if hote else (titre or "Source")
    return base[:1].upper() + base[1:]
