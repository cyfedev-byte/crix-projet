"""
Crix - chef d'orchestre principal (Phase 1 : mode texte et mode vocal).
Réunit le Cerveau (cerveau.py), la Mémoire (memoire.py) et la Voix (voix.py).
"""

import datetime
import cerveau
import commandes
import corriger
import memoire
import phrases


def message_reveil():
    heure = datetime.datetime.now().hour
    if heure < 12:
        return "Bonjour, je suis Crix."
    elif heure < 18:
        return "Bon après-midi, je suis Crix."
    else:
        return "Bonsoir, je suis Crix."


def charger_voix():
    """
    Essaie de préparer la voix.
    Renvoie le module voix, ou None si ce n'est pas possible
    (Crix continue alors simplement en mode texte).
    """
    try:
        import voix

        print("Préparation de la voix (le premier lancement télécharge un modèle, "
              "ça peut être long)...")
        voix.preparer()
        return voix
    except Exception as erreur:
        print("[Voix] Impossible d'activer la voix :", erreur)
        print("[Voix] Crix continue en mode texte.")
        return None


def est_quitter(message):
    """Reconnaît 'quitter' même avec une majuscule ou un point (utile pour la voix)."""
    propre = message.lower().strip(" .!?,;")
    return propre in ("quitter", "au revoir")


MOTS_OUI = ("oui", "ouais", "ok", "d'accord", "vas-y", "vas y", "go", "confirme", "yes")


def est_oui(texte):
    """Reconnaît un 'oui' dit ou tapé. Dans le doute, la réponse est NON (plus prudent)."""
    propre = texte.lower().strip(" .!?,;")
    return propre in ("o",) + MOTS_OUI or any(propre.startswith(m) for m in ("oui", "d'accord", "vas-y"))


def boucle_principale():
    print(message_reveil())

    voix = None
    parole_active = False

    choix = input("Mode texte (t) ou vocal (v) ? ").strip().lower()
    if choix == "v":
        voix = charger_voix()

    if voix is None:
        print("Tape 'quitter' pour arrêter.\n")
    else:
        parole_active = True
        print("Dis 'quitter' pour arrêter (ou appuie sur Ctrl+C).\n")
        try:
            voix.parler(message_reveil())
        except voix.VoixErreur as erreur:
            print("[Voix]", erreur)
            parole_active = False

    conversation = []  # la mémoire de la conversation en cours

    # Le Parleur lit les phrases à voix haute en arrière-plan, pendant que la réponse s'écrit.
    parleur = phrases.Parleur(voix.parler) if voix is not None else None

    def attendre_parole():
        """Attend que Crix ait fini de parler (pour ne pas l'écouter lui-même au micro)."""
        nonlocal parole_active
        if parleur is None:
            return
        parleur.attendre()
        if parleur.erreur is not None:
            print("[Voix]", parleur.erreur)
            parole_active = False
            parleur.erreur = None

    def confirmer(question):
        """
        Demande ton accord avant une action sensible (créer un fichier, ouvrir un programme).
        En mode vocal, Crix pose la question à voix haute et écoute ta réponse.
        Sans réponse claire, l'action est refusée.
        """
        print("\n[Confirmation] " + question)
        if voix is not None and parole_active:
            try:
                attendre_parole()
                voix.parler(question)
                print("Toi (oui / non) : ", end="", flush=True)
                reponse = voix.ecouter()
                print(reponse if reponse else "(rien entendu)")
                return est_oui(reponse)
            except voix.VoixErreur as erreur:
                print("[Voix]", erreur)
        return est_oui(input("Toi (oui / non) : "))

    while True:
        # --- 1) Récupérer ce que dit l'utilisateur ---
        if voix is None:
            message = input("Toi : ")
        else:
            print("Toi (je t'écoute) : ", end="", flush=True)
            try:
                message = voix.ecouter()
            except voix.VoixErreur as erreur:
                print("\n[Voix]", erreur)
                print("[Voix] Retour au mode texte.")
                voix = None
                continue
            print(message if message else "(rien entendu)")

        if message.strip() == "":
            continue

        if est_quitter(message):
            print("Crix : à bientôt !")
            if parole_active:
                try:
                    voix.parler("À bientôt !")
                except voix.VoixErreur:
                    pass
            break

        # --- 2) Commande (action) ou conversation ---
        # Le code reconnaît d'abord les ordres (heure, fichier, application...) : le modèle ne fait que parler.
        contexte = commandes.Contexte(
            confirmer=confirmer,
            etat=lambda nom: None,
            morceau_creation=lambda m: None,
            ouvrir_fichier=lambda chemin: print("[Fichier] " + chemin),
        )
        print("Crix : ", end="", flush=True)
        reponse, action_faite = commandes.traiter(message, contexte)
        if reponse is not None:
            print(reponse)
            if parole_active:
                parleur.ajouter(reponse)
            conversation.append({"role": "user", "content": message})
        else:
            conversation.append({"role": "user", "content": message})
            # Chaque mot est lu dès qu'il est écrit.
            decoupeur = phrases.DecoupeurMots() if parole_active else None

            def quand_morceau(morceau):
                print(morceau, end="", flush=True)
                if decoupeur is not None:
                    for mot in decoupeur.ajouter(morceau):
                        parleur.ajouter(mot)

            prenom = memoire.lire_profil().get("prenom")
            try:
                brut = cerveau.demander_ia(conversation, quand_morceau=quand_morceau,
                                           profil=memoire.resume_profil() or None)
            except cerveau.CerveauErreur as erreur:
                print("\n[Problème]", erreur)
                conversation.pop()
                attendre_parole()
                continue
            print()
            if decoupeur is not None:
                reste = decoupeur.reste()
                if reste:
                    parleur.ajouter(reste)
            reponse = corriger.nettoyer_reponse(brut)
            if reponse != brut.strip():
                print("Crix (corrigé) : " + reponse)

        conversation.append({"role": "assistant", "content": reponse})

        memoire.ajouter_historique("Toi : " + message)
        memoire.ajouter_historique("Crix : " + reponse)

        # --- 3) Laisser Crix finir de parler avant de t'écouter à nouveau ---
        if parole_active:
            attendre_parole()


if __name__ == "__main__":
    try:
        boucle_principale()
    except KeyboardInterrupt:
        print("\nCrix : à bientôt !")
