"""
Exécution : chaque intention devient une réponse française et, quand c'est long, une tâche
de fond. Tout ce qui change l'état passe par ctx.confirmer().
"""

import json
from pathlib import Path

import actions
import fabrique
import maquette
import outils
import pieces
from . import analyse as moteur
from . import audit, branchement, capture, cassage, emission, plateforme, rapport, scan


def bssid_du_pcap(fichier):
    return fichier.stem[:12].lower() if len(fichier.stem) >= 12 else fichier.stem


def ssid_du_bssid(bssid_hex):
    cible = bssid_hex.lower()
    for fichier in plateforme.dossier_audits().glob("*.json"):
        try:
            contenu = json.loads(fichier.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        if not isinstance(contenu, list):
            continue
        for ap in contenu:
            if str(ap.get("bssid", "")).replace(":", "").lower() == cible and ap.get("ssid"):
                return ap["ssid"]
    return ""


def _lancer_ou_executer(ctx, titre, travail, message):
    if ctx.tache is not None:
        ctx.tache(titre, travail)
        return message, True
    return travail(ctx)


def _iface(intention):
    return intention.get("iface") or plateforme.interface_par_defaut()


def _maquette_site(intention, ctx):
    image = ctx.image_recente()
    if not image:
        return "Joins d'abord l'image de la maquette (trombone), puis redemande-moi le site.", False
    if not ctx.confirmer("Je lis la maquette, j'en tire un plan fidèle (textes, couleurs, sections), "
                         "puis je construis le site et je le vérifie. Tu es d'accord ?"):
        return "D'accord, je ne construis rien.", False

    def travail(c):
        c.etat("creation")
        try:
            plan = maquette.lire(image)
        except Exception as erreur:
            return "Je n'ai pas pu lire la maquette : " + str(erreur)[:160], False
        if not plan["sections"] and not plan["entites"]:
            return "La maquette n'a livré aucune section exploitable. Essaie une image plus nette.", False
        try:
            apercu = outils.ecrire_fichier_sur("maquettes/apercu-" + (plan["nom"] and fabrique._slug(plan["nom"]) or "maquette") + ".html",
                                               maquette.apercu_html(plan))
        except (ValueError, OSError):
            apercu = None
        spec = fabrique.construire_spec(intention.get("demande", ""), nom=plan["nom"] or None, brief=plan)
        racine = outils.DOSSIER_TRAVAIL.resolve()
        dossier, compteur = "site-" + spec["slug"], 1
        while (racine / dossier).exists():
            dossier = "site-" + spec["slug"] + "-" + str(compteur)
            compteur += 1
        c.morceau_creation({"debut": True, "nom": dossier + "/index.php", "genre": "site"})
        try:
            ecrits, _ = fabrique.ecrire(racine / dossier, spec,
                                        quand_fichier=lambda rel: c.morceau_creation({"fichier": dossier + "/" + rel}))
            res = fabrique.verifier(racine / dossier)
            archive = fabrique.zipper(racine / dossier, racine / (dossier + "-hebergement.zip")).name
        except (OSError, ValueError) as erreur:
            return "Je n'ai pas pu écrire le site : " + str(erreur), False
        c.fichiers_changes()
        texte = ("Site « " + spec["nom"] + " » construit depuis la maquette (" + str(len(ecrits)) + " fichiers).\n"
                 + fabrique.rapport_verification(res) + "\nArchive : " + archive)
        if apercu is not None:
            texte += "\nAperçu de lecture de la maquette : " + apercu.name
        texte += "\nDis « lance le site » pour l'essayer sur ce PC."
        return texte, True

    return _lancer_ou_executer(ctx, "Site depuis maquette", travail,
                               "C'est parti : je lis la maquette et je construis le site en arrière-plan.")


def _piece_base(ctx):
    recent = ctx.fichier_recent()
    if recent is None:
        return "Joins d'abord le fichier (trombone), puis redis « prends ce fichier comme base ».", False
    if not ctx.confirmer("Je copie « " + Path(recent).name + " » dans mon espace de travail comme base de "
                         "travail, puis j'y applique ta demande. Ton fichier d'origine n'est pas touché. D'accord ?"):
        return "D'accord, je ne copie rien.", False
    try:
        dossier, message = pieces.preparer(recent, ctx)
    except actions.ActionErreur as erreur:
        return str(erreur), False
    ctx.ouvrir_fichier(dossier.relative_to(outils.DOSSIER_TRAVAIL.resolve()).as_posix())
    return message + " Dis-moi maintenant ce que je dois changer.", True


def executer(intention, ctx):
    genre = intention["type"]

    if genre == "maquette_site":
        return _maquette_site(intention, ctx)

    if genre == "piece_base":
        return _piece_base(ctx)

    if genre == "wifi_actif_etat":
        plateforme.oublier_cache()
        return plateforme.diagnostic(), False

    if genre == "wifi_actif_arreter":
        if emission.arreter_jumeau():
            return "Jumeau arrêté, hostapd et dnsmasq coupés.", True
        return "Aucun jumeau ne tourne. Les autres actions s'arrêtent d'elles-mêmes.", False

    if genre == "wifi_actif_scan":
        manque = plateforme.pret(moniteur=True)
        if manque:
            return manque, False
        duree = intention.get("duree", 45)
        if not ctx.confirmer("Je passe la carte Wi-Fi en mode moniteur pendant " + str(duree) + " secondes pour "
                             "écouter les réseaux autour. Aucune trame n'est émise, mais ta connexion est coupée "
                             "pendant l'écoute. D'accord ?"):
            return "D'accord, je n'écoute pas.", False

        def travail(c):
            c.etat("reflexion")
            try:
                aps = scan.scan_avec_saut(_iface(intention), duree)
                if not aps:
                    return "Je n'ai capté aucun réseau (trop loin, ou carte peu sensible).", False
                scan.enregistrer(aps)
                analyses = list(zip(aps, moteur.analyser_liste(aps)))
                return ("J'ai capté " + str(len(aps)) + " réseaux :\n" + rapport.inventaire_texte(aps)
                        + "\n\nAnalyse :\n" + rapport.global_texte(analyses[:6])), True
            except actions.ActionErreur as erreur:
                return str(erreur), False

        return _lancer_ou_executer(ctx, "Scan Wi-Fi actif", travail,
                                   "C'est parti : j'écoute les réseaux pendant " + str(duree) + " s.")

    if genre == "wifi_actif_audit":
        duree = intention.get("duree", 45)
        if not ctx.confirmer("Je fais un audit : écoute pendant " + str(duree) + " secondes si le mode moniteur "
                             "répond, sinon audit défensif des réseaux connus. Puis rapport écrit. D'accord ?"):
            return "D'accord, je n'audite pas.", False

        def travail(c):
            c.etat("reflexion")
            try:
                return audit.audit(_iface(intention), duree)
            except actions.ActionErreur as erreur:
                return str(erreur), False

        return _lancer_ou_executer(ctx, "Audit Wi-Fi", travail,
                                   "C'est parti : audit en arrière-plan, le rapport suivra.")

    if genre == "wifi_actif_capture":
        manque = plateforme.pret(moniteur=True, emission=True)
        if manque:
            return manque, False
        bssid = intention.get("bssid")
        if not bssid:
            return ("Il me faut le BSSID. Dis « scan actif » puis : capture le handshake de aa:bb:cc:dd:ee:ff."), False
        if not ctx.confirmer("Je capture le handshake de " + bssid + ". Ta connexion est coupée pendant la "
                             "capture et j'envoie quelques déconnexions pour forcer une réauthentification. D'accord ?"):
            return "D'accord, je ne capture pas.", False

        def travail(c):
            c.etat("reflexion")
            try:
                etat = capture.capturer_complet(_iface(intention), bssid,
                                                client=intention.get("client"), delai=intention.get("duree", 90))
            except actions.ActionErreur as erreur:
                return str(erreur), False
            if not etat["valide"]:
                return ("Handshake incomplet (M1=" + str(bool(etat["m1"])) + ", M2=" + str(bool(etat["m2"]))
                        + "). Réessaie plus près, ou avec un client actif."), False
            texte = "Handshake capturé : " + etat["pcap"]
            if etat["pmkid"]:
                texte += "\nPMKID relevé en prime : " + etat["pmkid"]
            return texte + "\nDis « casse " + etat["pcap"] + " ».", True

        return _lancer_ou_executer(ctx, "Capture de handshake", travail,
                                   "C'est parti : capture en arrière-plan, une minute et demie maximum.")

    if genre == "wifi_actif_casser":
        manque = plateforme.pret(cassage=True)
        if manque:
            return manque, False
        fichier = intention.get("fichier")
        if not fichier:
            recents = sorted(plateforme.dossier_audits().glob("*.pcap"), key=lambda p: p.stat().st_mtime, reverse=True)
            if not recents:
                return "Aucune capture à casser : lance d'abord une capture de handshake.", False
            fichier = recents[0].name
        chemin = plateforme.dossier_audits() / fichier
        if not chemin.is_file():
            return "Je ne trouve pas « " + fichier + " » dans mon dossier d'audits.", False
        if not ctx.confirmer("Je lance hashcat sur « " + fichier + " ». Calcul pur, hors ligne : ça peut durer "
                             "longtemps et chauffer. D'accord ?"):
            return "D'accord, je ne casse pas.", False

        def travail(c):
            c.etat("reflexion")
            try:
                hash_ = chemin if chemin.suffix == ".hc22000" else cassage.convertir(chemin)
                resultat = cassage.casser(hash_, dictionnaire=intention.get("dictionnaire"),
                                          masque=intention.get("masque"))
            except actions.ActionErreur as erreur:
                return str(erreur), False
            mot = cassage.trouve(hash_)
            if mot:
                nom = ssid_du_bssid(bssid_du_pcap(hash_))
                branchement.retenir(nom or bssid_du_pcap(hash_), mot)
                suite = ("\nDis « connecte-toi à " + nom + " avec le mot de passe trouvé »."
                         if nom else "\nDis « connecte-toi à <nom du réseau> avec le mot de passe trouvé ».")
                return "Mot de passe trouvé : " + mot + suite, True
            return ("Rien trouvé.\nCommande : " + resultat["commande"]
                    + "\nEssaie un dictionnaire plus large, ou un masque (?d chiffre, ?l minuscule)."), False

        return _lancer_ou_executer(ctx, "Cassage Wi-Fi", travail,
                                   "C'est parti : cassage en arrière-plan. Tu peux continuer à me parler.")

    if genre == "wifi_actif_connecter":
        info = branchement.dernier()
        if not info:
            return "Je n'ai encore cassé aucun réseau.", False
        ssid = intention.get("ssid") or info["ssid"]
        if not ssid or len(ssid) > 32:
            return "Quel réseau ? Dis « connecte-toi à MaBox avec le mot de passe trouvé ».", False
        if not ctx.confirmer("Je crée un profil Windows pour « " + ssid + " » avec le mot de passe trouvé ("
                             + info["mot_de_passe"] + ") et je m'y connecte. D'accord ?"):
            return "D'accord, je ne touche pas au réseau.", False
        try:
            return branchement.connecter(ssid, info["mot_de_passe"]), True
        except actions.ActionErreur as erreur:
            return str(erreur), False

    if genre == "wifi_actif_deauth":
        manque = plateforme.pret(moniteur=True, emission=True)
        if manque:
            return manque, False
        bssid = intention.get("bssid")
        if not bssid:
            return "Quel réseau viser ? Donne le BSSID.", False
        if not ctx.confirmer("J'envoie une rafale de déconnexions sur " + bssid + ". D'accord ?"):
            return "D'accord, pas de déauth.", False
        try:
            carte = plateforme.radio(_iface(intention))
            carte.mode_moniteur()
            try:
                envoyees = emission.deauth_en_rafale(carte.interface_scapy(), bssid, tours=intention.get("tours", 20))
            finally:
                carte.mode_normal()
        except actions.ActionErreur as erreur:
            return str(erreur), False
        return "Déauth terminée : " + str(envoyees) + " trames envoyées sur " + bssid + ".", True

    if genre == "wifi_actif_beacon":
        manque = plateforme.pret(moniteur=True, emission=True)
        if manque:
            return manque, False
        duree = intention.get("duree", 30)
        if not ctx.confirmer("J'inonde le voisinage de faux réseaux pendant " + str(duree) + " secondes. D'accord ?"):
            return "D'accord, pas de flood.", False
        try:
            carte = plateforme.radio(_iface(intention))
            carte.mode_moniteur()
            try:
                emises = emission.flood_balises(carte.interface_scapy(), duree)
            finally:
                carte.mode_normal()
        except actions.ActionErreur as erreur:
            return str(erreur), False
        return "Flood terminé : " + str(emises) + " fausses balises émises.", True

    if genre == "wifi_actif_jumeau":
        manque = plateforme.pret(moniteur=True, jumeau=True)
        if manque:
            return manque, False
        if not intention.get("ssid"):
            return "Quel nom de réseau imiter ? « monte un jumeau sur MaBox ».", False
        amont = plateforme.interface_amont()
        if not ctx.confirmer("Je monte un AP jumeau « " + intention["ssid"] + " » canal " + str(intention["canal"])
                             + ", avec DHCP et NAT vers " + str(amont or "internet") + ". D'accord ?"):
            return "D'accord, pas de jumeau.", False
        try:
            processus, dossier = emission.jumeau(_iface(intention), intention["ssid"], intention["canal"], amont)
        except actions.ActionErreur as erreur:
            return str(erreur), False
        return ("Jumeau actif (PID " + str(processus.pid) + "), configs dans " + dossier.name
                + ". Dis « arrête le jumeau » pour couper."), True

    return None