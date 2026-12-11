"""
securite.py : la spécialité « cybersécurité » de Crix.

Esprit du module : DÉFENSE et PÉDAGOGIE, jamais d'attaque. Crix t'aide à protéger TES mots de passe, TES fichiers
et TON PC, à repérer un lien douteux avant de cliquer, et à vérifier la sécurité d'un site (le tien ou un autre,
en lecture seule — comme le ferait ton navigateur). Il n'écrit jamais de virus, de logiciel espion ni d'outil
pour s'introduire sur un appareil ou un réseau qui n'est pas le tien : ce n'est pas une histoire de blocage
arbitraire, c'est que ce genre d'outil sert presque toujours à faire du tort à quelqu'un d'autre.
Pour apprendre la cybersécurité « offensive » (pentest) légalement : TryHackMe, Hack The Box, un labo chez toi.

Fonctions :
  - force_mot_de_passe(mdp)                         -> estime la solidité d'un mot de passe, sans jamais l'envoyer nulle part
  - generer_mot_de_passe(longueur, symboles)         -> mot de passe aléatoire sûr (module `secrets`)
  - hacher_fichier(chemin, algo)                     -> empreinte SHA-256 / MD5 (vérifier qu'un fichier n'a pas été modifié)
  - chiffrer_fichier / dechiffrer_fichier             -> protège un fichier personnel avec une phrase secrète (AES, via `cryptography`)
  - analyser_url(url)                                -> repère les signes classiques d'un lien de phishing, SANS le visiter
  - verifier_entetes_site(url)                        -> vérifie les protections HTTP d'un site (lecture seule, comme un navigateur)
  - diagnostic_securite_pc()                          -> pare-feu / antivirus actifs ? (Windows, lecture seule)
  - appareils_reseau_actuel()                         -> qui est connecté à TON Wi-Fi actuel, là maintenant (jamais un autre réseau)
  - ports_ouverts_pc()                                -> quels ports sont ouverts SUR CE PC (jamais sur un autre appareil)

« scanne mon réseau » / « scanne mes ports » sont volontairement bornés au réseau Wi-Fi OÙ CE PC EST CONNECTÉ EN CE MOMENT
(vérifié comme une adresse privée, jamais une IP ou un nom tapés par toi) et, pour les ports, à CE PC lui-même : impossible
de viser accidentellement un autre réseau ou un autre appareil, même en le demandant autrement.

Deux fonctions publiques pour Crix : analyser(original, n) -> intention ou None ; executer(intention, ctx) -> (réponse, fait) ou None.
"""
import concurrent.futures
import hashlib
import ipaddress
import os
import re
import secrets
import socket
import string
import subprocess
import urllib.error
import urllib.parse
import urllib.request

import actions
import outils

AGENT = "Mozilla/5.0 (compatible; Crix-securite/1.0; verification locale)"

# ---------------------------------------------------------------------------
# 1. Mots de passe
# ---------------------------------------------------------------------------

# Un petit échantillon de mots de passe parmi les plus utilisés au monde (pas besoin d'internet pour les reconnaître).
MOTS_DE_PASSE_COURANTS = {
    "123456", "123456789", "12345678", "password", "motdepasse", "azerty", "azerty123", "qwerty", "qwerty123",
    "admin", "admin123", "letmein", "welcome", "monkey", "dragon", "football", "iloveyou", "123123", "000000",
    "111111", "abc123", "passer", "soleil", "bonjour", "chouchou", "doudou", "marseille", "1234567890",
}
SUITES = ("0123456789", "abcdefghijklmnopqrstuvwxyz", "azertyuiop", "qwertyuiop")


def force_mot_de_passe(mdp):
    """
    (note sur 5, verdict, conseils[]) à partir du mot de passe réel. N'enregistre rien d'autre que ce que Crix
    enregistre déjà de toute conversation (voir l'avertissement donné à l'utilisateur dans l'intention).
    """
    conseils = []
    if not mdp:
        return 0, "vide", ["Tape le mot de passe à tester après les deux points."]
    bas = mdp.lower()
    if bas in MOTS_DE_PASSE_COURANTS or re.sub(r"\d+$", "", bas) in MOTS_DE_PASSE_COURANTS:
        return 0, "très faible : c'est un des mots de passe les plus utilisés au monde", ["Change-le, il est deviné en premier par n'importe quel pirate."]
    for suite in SUITES:
        for i in range(len(suite) - 3):
            morceau = suite[i:i + 4]
            if morceau in bas or morceau[::-1] in bas:
                conseils.append("Évite les suites claviers/alphabétiques (" + morceau + "…).")
                break
    if re.search(r"(.)\1{3,}", bas):
        conseils.append("Évite de répéter 4 fois le même caractère.")

    longueur = len(mdp)
    classes = sum([bool(re.search(r"[a-z]", mdp)), bool(re.search(r"[A-Z]", mdp)), bool(re.search(r"\d", mdp)),
                  bool(re.search(r"[^a-zA-Z0-9]", mdp))])
    # Estimation (grossière, hors ligne) de l'« entropie » : log2(taille de l'alphabet utilisé) * longueur.
    alphabet = (26 if re.search(r"[a-z]", mdp) else 0) + (26 if re.search(r"[A-Z]", mdp) else 0) \
        + (10 if re.search(r"\d", mdp) else 0) + (33 if re.search(r"[^a-zA-Z0-9]", mdp) else 0)
    bits = longueur * (alphabet.bit_length() if alphabet else 0)

    if longueur < 8:
        conseils.append("Vise au moins 12 caractères : chaque caractère en plus complique énormément la tâche d'un pirate.")
    if classes <= 1:
        conseils.append("Mélange minuscules, MAJUSCULES, chiffres et symboles.")
    if not conseils and longueur >= 12 and classes >= 3:
        conseils.append("Pense aussi à ne jamais réutiliser ce mot de passe sur un autre site, et active la double authentification si possible.")

    if longueur < 8 or bits < 35:
        note, verdict = 1, "faible"
    elif bits < 50 or classes <= 1:
        note, verdict = 2, "moyen"
    elif bits < 70:
        note, verdict = 3, "bon"
    elif bits < 90:
        note, verdict = 4, "très bon"
    else:
        note, verdict = 5, "excellent"
    return note, verdict, conseils


def generer_mot_de_passe(longueur=16, symboles=True):
    longueur = max(8, min(int(longueur), 128))
    alphabet = string.ascii_letters + string.digits + ("!@#$%^&*-_=+?" if symboles else "")
    while True:
        mdp = "".join(secrets.choice(alphabet) for _ in range(longueur))
        if (re.search(r"[a-z]", mdp) and re.search(r"[A-Z]", mdp) and re.search(r"\d", mdp)
                and (not symboles or re.search(r"[^a-zA-Z0-9]", mdp))):
            return mdp


# ---------------------------------------------------------------------------
# 2. Intégrité et chiffrement de fichiers
# ---------------------------------------------------------------------------

def hacher_fichier(chemin, algo="sha256"):
    h = hashlib.new(algo)
    with open(chemin, "rb") as f:
        for morceau in iter(lambda: f.read(1024 * 1024), b""):
            h.update(morceau)
    return h.hexdigest()


def _cle_depuis_phrase(phrase, sel):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    import base64
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=sel, iterations=390000)
    return base64.urlsafe_b64encode(kdf.derive(phrase.encode("utf-8")))


class SecuriteErreur(Exception):
    pass


def chiffrement_disponible():
    try:
        import cryptography  # noqa: F401
        return True
    except ImportError:
        return False


def chiffrer_fichier(chemin, phrase):
    """Écrit <chemin>.crix (chiffré AES, via Fernet) à côté du fichier. Le fichier original n'est pas touché."""
    if not chiffrement_disponible():
        raise SecuriteErreur("Le chiffrement a besoin d'un module en plus : installe-le avec « pip install cryptography », puis réessaie.")
    from cryptography.fernet import Fernet
    sel = secrets.token_bytes(16)
    cle = _cle_depuis_phrase(phrase, sel)
    with open(chemin, "rb") as f:
        donnees = f.read()
    jeton = Fernet(cle).encrypt(donnees)
    cible = chemin.with_suffix(chemin.suffix + ".crix")
    with open(cible, "wb") as f:
        f.write(sel + jeton)
    return cible


def dechiffrer_fichier(chemin, phrase):
    if not chiffrement_disponible():
        raise SecuriteErreur("Le déchiffrement a besoin d'un module en plus : installe-le avec « pip install cryptography », puis réessaie.")
    from cryptography.fernet import Fernet, InvalidToken
    with open(chemin, "rb") as f:
        brut = f.read()
    sel, jeton = brut[:16], brut[16:]
    cle = _cle_depuis_phrase(phrase, sel)
    try:
        donnees = Fernet(cle).decrypt(jeton)
    except InvalidToken:
        raise SecuriteErreur("Mot de passe incorrect, ou ce fichier n'a pas été chiffré par Crix.")
    cible = chemin.with_suffix("") if chemin.suffix == ".crix" else chemin.with_suffix(chemin.suffix + ".dechiffre")
    with open(cible, "wb") as f:
        f.write(donnees)
    return cible


# ---------------------------------------------------------------------------
# 3. Liens et sites : phishing, en-têtes de sécurité
# ---------------------------------------------------------------------------

MOTS_CLES_IMITES = ("paypal", "orange", "mtn", "orangemoney", "momo", "banque", "bank", "cbao", "ecobank",
                    "google", "facebook", "whatsapp", "microsoft", "apple", "netflix", "amazon", "poste")
TLD_SUSPECTS = (".tk", ".ml", ".ga", ".cf", ".gq", ".xyz", ".top", ".click", ".work", ".zip")


def analyser_url(url):
    """
    Analyse un lien SANS jamais le visiter : juste la forme de l'adresse. Donne des signaux d'alerte, pas un
    verdict définitif (un lien peut être propre malgré ces signaux, ou l'inverse). Si un doute subsiste,
    ne clique pas et vérifie l'adresse officielle toi-même (tape-la à la main dans le navigateur).
    """
    alertes, infos = [], []
    brut = url.strip()
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", brut):
        brut = "http://" + brut
    morceaux = urllib.parse.urlparse(brut)
    hote = (morceaux.hostname or "").lower()
    if not hote:
        return ["Je ne reconnais pas d'adresse valide dans ce que tu as collé."], []

    if morceaux.scheme != "https":
        alertes.append("Pas de HTTPS (connexion non chiffrée) : évite d'y taper un mot de passe ou un numéro de carte.")
    try:
        ipaddress.ip_address(hote)
        alertes.append("L'adresse est une suite de chiffres (IP) plutôt qu'un nom de site : très inhabituel pour un site légitime.")
    except ValueError:
        pass
    if "@" in morceaux.netloc.split("@")[0] + "@" if "@" in (morceaux.netloc or "") else False:
        pass
    if "@" in (urllib.parse.urlparse(brut).netloc or ""):
        alertes.append("Un « @ » dans l'adresse : tout ce qui est avant peut être un faux nom pour te tromper sur le vrai site visité.")
    if hote.startswith("xn--") or ".xn--" in hote:
        alertes.append("Nom de domaine encodé (punycode) : souvent utilisé pour imiter des lettres d'un site connu.")
    if any(hote.endswith(tld) for tld in TLD_SUSPECTS):
        alertes.append("Extension de domaine (" + hote.rsplit(".", 1)[-1] + ") très utilisée pour des sites gratuits et jetables, prudence.")
    sous_domaines = hote.split(".")
    if len(sous_domaines) >= 4:
        alertes.append("Beaucoup de sous-domaines (" + hote + ") : technique classique pour cacher le vrai nom du site.")
    for marque in MOTS_CLES_IMITES:
        if marque in hote and not re.search(r"(?:^|\.)" + marque + r"\.[a-z]{2,6}$", hote):
            alertes.append("Le nom « " + marque + " » apparaît dans l'adresse mais ce n'est pas le vrai domaine officiel (" + hote + ") : signe classique d'imitation.")
            break
    if len(brut) > 90:
        infos.append("Adresse très longue (" + str(len(brut)) + " caractères) : pas forcément dangereux, mais regarde bien le vrai nom de domaine : « " + hote + " ».")
    if not alertes:
        infos.append("Aucun signe classique de phishing détecté dans la FORME de l'adresse (" + hote + "). Ça ne prouve pas que le contenu est sûr : vérifie que c'est bien le domaine officiel.")
    return alertes, infos


ENTETES_SECURITE = {
    "strict-transport-security": "Force le HTTPS pour toutes les prochaines visites (empêche un piratage de te rediriger en HTTP).",
    "content-security-policy": "Limite les scripts qui peuvent tourner sur la page (réduit les failles XSS).",
    "x-content-type-options": "Empêche le navigateur de deviner le type d'un fichier (anti-piégeage de fichiers).",
    "x-frame-options": "Empêche le site d'être affiché caché dans une autre page (anti-clickjacking).",
    "referrer-policy": "Limite les informations envoyées aux autres sites quand on clique sur un lien.",
    "permissions-policy": "Limite l'accès à la caméra, au micro, à la localisation depuis la page.",
}


def verifier_entetes_site(url):
    """Lit les en-têtes HTTP d'un site (lecture seule, comme un navigateur qui ouvre la page). Renvoie (presents, absents, erreur)."""
    brut = url.strip()
    if not re.match(r"^https?://", brut):
        brut = "https://" + brut
    demande = urllib.request.Request(brut, method="HEAD", headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(demande, timeout=10) as reponse:
            entetes = {k.lower(): v for k, v in reponse.getheaders()}
            adresse_finale = reponse.geturl()
    except urllib.error.HTTPError as erreur:
        entetes = {k.lower(): v for k, v in erreur.headers.items()} if erreur.headers else {}
        adresse_finale = brut
    except Exception as erreur:
        return None, None, "Je n'ai pas pu contacter ce site (" + type(erreur).__name__ + ") : vérifie l'adresse et ta connexion."
    presents = [(nom, entetes[nom]) for nom in ENTETES_SECURITE if nom in entetes]
    absents = [nom for nom in ENTETES_SECURITE if nom not in entetes]
    return (adresse_finale, presents, absents), None, None


# ---------------------------------------------------------------------------
# 4. Sécurité du PC lui-même (Windows : pare-feu, antivirus — lecture seule)
# ---------------------------------------------------------------------------

def diagnostic_securite_pc():
    lignes = []
    if os.name != "nt":
        lignes.append("Ce diagnostic détaillé (pare-feu, antivirus) est prévu pour Windows ; ce PC ne tourne pas sous Windows.")
        return "\n".join(lignes)
    drapeaux = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "(Get-NetFirewallProfile | Select-Object Name,Enabled | ConvertTo-Json -Compress)"],
                           capture_output=True, text=True, timeout=15, creationflags=drapeaux)
        if r.returncode == 0 and r.stdout.strip():
            import json
            profils = json.loads(r.stdout)
            profils = profils if isinstance(profils, list) else [profils]
            actifs = [p["Name"] for p in profils if p.get("Enabled")]
            inactifs = [p["Name"] for p in profils if not p.get("Enabled")]
            if inactifs:
                lignes.append("⚠ Pare-feu Windows DÉSACTIVÉ sur : " + ", ".join(inactifs) + ". Active-le dans Paramètres > Confidentialité et sécurité > Pare-feu.")
            if actifs:
                lignes.append("✔ Pare-feu actif sur : " + ", ".join(actifs) + ".")
        else:
            lignes.append("Pare-feu : je n'ai pas pu vérifier (" + (r.stderr.strip()[:120] or "réponse vide") + ").")
    except Exception as erreur:
        lignes.append("Pare-feu : vérification impossible (" + str(erreur)[:120] + ").")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "(Get-MpComputerStatus | Select-Object AntivirusEnabled,RealTimeProtectionEnabled,AntivirusSignatureAge | ConvertTo-Json -Compress)"],
                           capture_output=True, text=True, timeout=15, creationflags=drapeaux)
        if r.returncode == 0 and r.stdout.strip():
            import json
            etat = json.loads(r.stdout)
            if etat.get("AntivirusEnabled") and etat.get("RealTimeProtectionEnabled"):
                lignes.append("✔ Windows Defender actif (protection en temps réel activée)" + ((", signatures vieilles de " + str(etat["AntivirusSignatureAge"]) + " jour(s)") if etat.get("AntivirusSignatureAge") is not None else "") + ".")
            else:
                lignes.append("⚠ L'antivirus ou sa protection en temps réel semble désactivé. Si tu utilises un autre antivirus, c'est normal.")
        else:
            lignes.append("Antivirus : je n'ai pas pu vérifier Windows Defender (tu utilises peut-être un autre antivirus).")
    except Exception as erreur:
        lignes.append("Antivirus : vérification impossible (" + str(erreur)[:120] + ").")
    lignes.append("Bonnes pratiques à vérifier toi-même : mises à jour Windows à jour, double authentification sur tes comptes importants, sauvegardes régulières.")
    return "\n".join(lignes)


# ---------------------------------------------------------------------------
# 5. Ton propre réseau, seulement : découverte d'appareils + ports ouverts sur CE PC
#
# Pas de paramètre libre (pas d'IP ni de nom d'hôte à taper) : la cible est TOUJOURS déduite du réseau
# sur lequel ce PC est connecté EN CE MOMENT, jamais choisie dans le texte de la demande.
# ---------------------------------------------------------------------------

class ReseauErreur(Exception):
    pass


def _sous_reseau_actuel():
    """
    (ip_locale, reseau, ssid) du réseau sur lequel CE PC est connecté EN CE MOMENT.
    Refuse (ReseauErreur) si ce n'est pas une adresse privée classique : on ne scanne jamais autre chose
    que « chez toi » (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16).
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))     # aucune donnée envoyée : sert seulement à savoir quelle carte réseau Windows choisirait
        ip_locale = s.getsockname()[0]
    except OSError:
        raise ReseauErreur("Je ne détecte pas de réseau actif sur ce PC (es-tu bien connecté ?).")
    finally:
        s.close()
    ip = ipaddress.ip_address(ip_locale)
    if not ip.is_private or ip.is_loopback:
        raise ReseauErreur("Ce PC n'a pas d'adresse réseau privée habituelle (" + ip_locale + ") : par prudence, je ne scanne pas ce cas-là.")
    reseau = ipaddress.ip_network(ip_locale + "/24", strict=False)
    ssid = None
    try:
        ssid = actions.wifi_etat().get("reseau")
    except Exception:
        pass
    return ip_locale, reseau, ssid


def _ping(ip):
    drapeaux = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    cmd = ["ping", "-n", "1", "-w", "350", str(ip)] if os.name == "nt" else ["ping", "-c", "1", "-W", "1", str(ip)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=2, creationflags=drapeaux)
        return r.returncode == 0
    except Exception:
        return False


def appareils_reseau_actuel():
    """
    Liste les appareils qui répondent sur TON réseau actuel (comme la page « appareils connectés » de ta box).
    Lecture seule : un simple ping à chaque adresse de ta propre plage locale, rien d'autre.
    """
    ip_locale, reseau, ssid = _sous_reseau_actuel()
    hotes = [h for h in reseau.hosts()][:254]
    trouves = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=32) as executeur:
        resultats = executeur.map(lambda h: (str(h), _ping(h)), hotes)
        for ip, repond in resultats:
            if repond or ip == ip_locale:
                nom = None
                try:
                    nom = socket.gethostbyaddr(ip)[0]
                except OSError:
                    pass
                trouves.append((ip, nom, ip == ip_locale))
    trouves.sort(key=lambda t: tuple(int(x) for x in t[0].split(".")))
    return ssid, reseau, trouves


COMMUNS = [21, 22, 23, 25, 80, 135, 139, 443, 445, 1433, 3306, 3389, 5900, 8080, 8443]
NOMS_PORTS = {21: "FTP", 22: "SSH", 23: "Telnet (ancien, à éviter)", 25: "SMTP", 80: "HTTP", 135: "RPC Windows",
              139: "partage de fichiers Windows", 443: "HTTPS", 445: "partage de fichiers Windows (SMB)",
              1433: "SQL Server", 3306: "MySQL", 3389: "Bureau à distance (RDP)", 5900: "VNC (bureau à distance)",
              8080: "proxy/web alternatif", 8443: "web alternatif sécurisé"}


def ports_ouverts_pc(ports=None):
    """Ports ouverts sur 127.0.0.1 (CE PC uniquement) parmi une liste de ports courants, par simple connexion TCP locale."""
    ports = ports or COMMUNS
    ouverts = []
    for port in ports:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.3)
        try:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                ouverts.append(port)
        finally:
            s.close()
    return ouverts


# ---------------------------------------------------------------------------
# 6. Intentions
# ---------------------------------------------------------------------------

GENRES = {"secu_mdp_force", "secu_mdp_generer", "secu_fichier_hash", "secu_fichier_chiffrer", "secu_fichier_dechiffrer",
          "secu_url_analyser", "secu_site_entetes", "secu_pc_diagnostic", "secu_reseau_appareils", "secu_pc_ports"}


def _capter(original, n, m):
    return (original[m.start(1):m.end(1)] if len(original) == len(n) else m.group(1)).strip(" .!?\"'«»")


def analyser(original, n):
    m = re.search(r"\b(?:verifie|teste|evalue|analyse|controle)\w*\s+(?:la\s+(?:force|securite|solidite)\s+de\s+)?(?:mon\s+)?mot de passe\s*:?\s*(.+)$", n)
    if not m:
        m = re.search(r"\bmot de passe\s*:?\s*(.+?)\s+est[ -]?il\s+(?:fort|sur|solide|securise|bon)\b", n)
    if m and m.group(1).strip():
        return {"type": "secu_mdp_force", "mdp": _capter(original, n, m)}

    if re.search(r"\bgenere\w*\s+(?:moi\s+)?(?:un\s+)?(?:nouveau\s+)?mot de passe\b", n):
        longueur = re.search(r"\b(\d{1,3})\s*(?:caracteres?|chiffres?|signes?)\b", n)
        return {"type": "secu_mdp_generer", "longueur": int(longueur.group(1)) if longueur else 16,
                "symboles": not re.search(r"\bsans\s+(?:symboles?|caracteres? speciaux)\b|\bsimple\b", n)}

    m = re.search(r"\b(?:hash|empreinte|somme de controle|checksum)\w*\s*(?:sha ?256|md5|sha ?1)?\s*(?:du|de|pour le)?\s*fichier\s+(.+)$", n)
    if not m:
        m = re.search(r"\bverifie\w*\s+l[' ]integrite\s+(?:du\s+)?(?:fichier\s+)?(.+)$", n)
    if m and m.group(1).strip():
        algo = "md5" if re.search(r"\bmd5\b", n) else "sha1" if re.search(r"\bsha ?1\b", n) else "sha256"
        return {"type": "secu_fichier_hash", "nom": _capter(original, n, m), "algo": algo}

    m = re.search(r"\b(?:chiffre|protege|verrouille)\w*\s+(?:le\s+fichier\s+)?(.+?)\s+avec\s+(?:la\s+phrase|le\s+mot\s+de\s+passe|la\s+cle)\s+(.+)$", n)
    if m:
        return {"type": "secu_fichier_chiffrer", "nom": _capter(original, n, m), "phrase": original[m.start(2):m.end(2)].strip() if len(original) == len(n) else m.group(2).strip()}
    m = re.search(r"\b(?:dechiffre|deverrouille)\w*\s+(?:le\s+fichier\s+)?(.+?)\s+avec\s+(?:la\s+phrase|le\s+mot\s+de\s+passe|la\s+cle)\s+(.+)$", n)
    if m:
        return {"type": "secu_fichier_dechiffrer", "nom": _capter(original, n, m), "phrase": original[m.start(2):m.end(2)].strip() if len(original) == len(n) else m.group(2).strip()}

    if (re.search(r"\b(?:ce lien|cette adresse|ce site|cette url|l adresse)\b", n)
            and re.search(r"\bfiable\b|\bphishing\b|\barnaque\b|\blouche\b|\bdangereux\b|\bsecurise\w*\b|\bsans danger\b", n)) \
            or re.search(r"\b(?:verifie|analyse)\w*\s+(?:ce lien|cette adresse|ce site|cette url|l adresse)\b", n) \
            or re.search(r"\best[ -]?ce\s+(?:que\s+)?(?:c est\s+)?(?:du\s+)?phishing\b", n):
        url = re.search(r"((?:https?://|www\.)\S+|\b[\w-]+(?:\.[\w-]+)+(?:/\S*)?)", original)
        if url:
            return {"type": "secu_url_analyser", "url": url.group(1).strip(" .,;:!?\"'«»")}

    if re.search(r"\b(?:verifie|audite)\w*\s+(?:les\s+)?(?:en[ -]?tetes?|protections?)\s+(?:de\s+securite\s+)?(?:de|du|pour)\b", n) \
            or re.search(r"\baudite\w*\s+la\s+securite\s+(?:de\s+)?(?:mon\s+)?site\b", n):
        url = re.search(r"((?:https?://|www\.)\S+|\b[\w-]+(?:\.[\w-]+)+(?:/\S*)?)", original)
        if url:
            return {"type": "secu_site_entetes", "url": url.group(1).strip(" .,;:!?\"'«»")}

    if re.search(r"\b(?:verifie|audite|diagnostique)\w*\s+la\s+securite\s+(?:de\s+)?(?:mon\s+pc|du\s+pc|de\s+l ordinateur|de\s+cet\s+ordinateur)\b", n) \
            or re.search(r"\b(?:diagnostic|audit)\s+(?:de\s+)?securite\b", n) \
            or re.search(r"\b(?:mon\s+)?pare[ -]?feu\s+est[ -]?il\s+actif\b", n):
        return {"type": "secu_pc_diagnostic"}

    if re.search(r"\bscann?\w*\s+(?:mon\s+)?(?:reseau|wifi|wi fi)\b", n) \
            or re.search(r"\b(?:qui|quels?\s+appareils?)\s+(?:est|sont|sont ils)\s+(?:connecte\w*|sur mon (?:reseau|wifi))\b", n) \
            or re.search(r"\bappareils?\s+connecte\w*\s+(?:a|sur)\s+(?:mon\s+)?(?:reseau|wifi)\b", n) \
            or re.search(r"\b(?:liste|montre)\w*\s+les\s+appareils?\s+(?:de\s+mon\s+reseau|connecte\w*)\b", n):
        return {"type": "secu_reseau_appareils"}

    if re.search(r"\bscann?\w*\s+(?:mes|les)\s+ports\b", n) \
            or re.search(r"\b(?:quels?\s+)?ports?\s+(?:sont[ -]?ils?\s+|sont\s+)?(?:ouverts?|exposes?)\b", n):
        return {"type": "secu_pc_ports"}
    return None


def executer(intention, ctx):
    genre = intention["type"]

    if genre == "secu_mdp_force":
        note, verdict, conseils = force_mot_de_passe(intention["mdp"])
        texte = "Solidité : " + verdict + " (" + str(note) + "/5)."
        if conseils:
            texte += " " + " ".join(conseils)
        texte += " (Je ne garde ce mot de passe nulle part à part l'historique local de cette conversation sur ce PC ; pour un vrai mot de passe que tu utilises déjà, change-le ensuite par prudence.)"
        return texte, False

    if genre == "secu_mdp_generer":
        mdp = generer_mot_de_passe(intention["longueur"], intention["symboles"])
        return ("Voici un mot de passe aléatoire sûr : " + mdp + "\nNote-le tout de suite dans un gestionnaire de mots de passe : "
                "il reste aussi dans l'historique local de cette conversation, sur ce PC uniquement."), True

    if genre == "secu_fichier_hash":
        chemin = outils.trouver_fichier(intention["nom"])
        if not chemin:
            return "Je ne trouve pas de fichier « " + intention["nom"] + "  » dans ton espace de travail.", False
        try:
            empreinte = hacher_fichier(chemin, intention["algo"])
        except OSError as erreur:
            return "Je n'ai pas pu lire ce fichier : " + str(erreur), False
        return "Empreinte " + intention["algo"].upper() + " de « " + chemin.name + " » :\n" + empreinte + "\nCompare-la à celle annoncée par la source (site officiel) pour vérifier que le fichier n'a pas été modifié.", False

    if genre in ("secu_fichier_chiffrer", "secu_fichier_dechiffrer"):
        chemin = outils.trouver_fichier(intention["nom"])
        if not chemin:
            return "Je ne trouve pas de fichier « " + intention["nom"] + " » dans ton espace de travail.", False
        chiffrer = genre == "secu_fichier_chiffrer"
        verbe = "chiffrer" if chiffrer else "déchiffrer"
        if not ctx.confirmer(("Je vais " + verbe + " « " + chemin.name + " » avec la phrase secrète donnée"
                              + (" (le fichier original n'est pas touché, un nouveau fichier .crix est créé)." if chiffrer
                                 else " (un nouveau fichier est créé ; si la phrase est fausse, ça échoue simplement).")
                              + " Si tu oublies cette phrase, le contenu sera perdu pour toujours. D'accord ?")):
            return "D'accord, je n'ai rien fait.", False
        try:
            cible = (chiffrer_fichier if chiffrer else dechiffrer_fichier)(chemin, intention["phrase"])
        except SecuriteErreur as erreur:
            return str(erreur), False
        except OSError as erreur:
            return "Je n'ai pas pu écrire le résultat : " + str(erreur), False
        ctx.fichiers_changes()
        return ("Fichier " + ("chiffré" if chiffrer else "déchiffré") + " : " + cible.name
                + ". Garde la phrase secrète en lieu sûr : sans elle, impossible de revenir en arrière."), True

    if genre == "secu_url_analyser":
        alertes, infos = analyser_url(intention["url"])
        if len(alertes) == 1 and not infos:
            return alertes[0], False
        texte = "Analyse de « " + intention["url"] + " » (sans l'avoir visité) :\n"
        texte += "\n".join("⚠ " + a for a in alertes) if alertes else "Pas de signal d'alerte évident."
        if infos:
            texte += "\n" + "\n".join(infos)
        return texte, False

    if genre == "secu_site_entetes":
        if not ctx.confirmer("Pour vérifier ses protections, je dois contacter « " + intention["url"] + " » (comme le ferait ton navigateur, en lecture seule). D'accord ?"):
            return "D'accord, je n'ai contacté personne.", False
        resultat, _, erreur = verifier_entetes_site(intention["url"])
        if erreur:
            return erreur, False
        adresse, presents, absents = resultat
        note = len(presents)
        texte = "Vérification de " + adresse + " (" + str(note) + "/" + str(len(ENTETES_SECURITE)) + " protections HTTP présentes) :\n"
        if presents:
            texte += "\n".join("✔ " + nom + " — " + ENTETES_SECURITE[nom] for nom, _ in presents) + "\n"
        if absents:
            texte += "\n".join("✘ absent : " + nom + " — " + ENTETES_SECURITE[nom] for nom in absents)
        return texte.strip(), False

    if genre == "secu_pc_diagnostic":
        return diagnostic_securite_pc(), False

    if genre == "secu_reseau_appareils":
        try:
            ip_locale, reseau, ssid = _sous_reseau_actuel()
        except ReseauErreur as erreur:
            return str(erreur), False
        if not ctx.confirmer("Je vais regarder qui répond sur ton réseau actuel" + (" (« " + ssid + " »)" if ssid else "")
                              + ", plage " + str(reseau) + " — jamais un autre réseau. Ça prend quelques secondes. D'accord ?"):
            return "D'accord, je n'ai rien scanné.", False
        ssid, reseau, trouves = appareils_reseau_actuel()
        if not trouves:
            return "Aucun appareil n'a répondu sur " + str(reseau) + " (certains appareils ne répondent pas au ping, c'est normal).", False
        lignes = ["Appareils détectés sur " + ("« " + ssid + " » " if ssid else "") + str(reseau) + " :"]
        for ip, nom, cest_moi in trouves:
            lignes.append("- " + ip + (" (ce PC)" if cest_moi else "") + (" — " + nom if nom else ""))
        lignes.append("Un appareil que tu ne reconnais pas ? Regarde aussi la page « appareils connectés » de ta box, "
                       "change le mot de passe Wi-Fi par prudence si un doute persiste.")
        return "\n".join(lignes), False

    if genre == "secu_pc_ports":
        if not ctx.confirmer("Je vais vérifier les ports réseau ouverts SUR CE PC uniquement (jamais un autre appareil). D'accord ?"):
            return "D'accord, je n'ai rien vérifié.", False
        ouverts = ports_ouverts_pc()
        if not ouverts:
            return "Aucun des ports courants testés n'est ouvert sur ce PC parmi ceux surveillés (" + ", ".join(map(str, COMMUNS)) + ").", False
        lignes = ["Ports ouverts détectés sur ce PC :"]
        for port in ouverts:
            lignes.append("- " + str(port) + " (" + NOMS_PORTS.get(port, "service inconnu") + ")")
        lignes.append("Si un de ces ports t'étonne (ex. Bureau à distance ou partage de fichiers que tu n'utilises pas), "
                       "désactive le service correspondant dans Windows ou vérifie qu'aucun programme inconnu ne l'utilise.")
        return "\n".join(lignes), False
    return None
