"""
fenetre.py : la fenêtre de Crix SANS navigateur.

Avant, Crix s'ouvrait dans Chrome / Edge / Firefox (un onglet parmi d'autres, avec leur barre d'adresse,
leurs favoris, leurs autres onglets). Ici, Crix a sa PROPRE fenêtre d'application, comme un vrai logiciel :
pas de barre d'adresse, pas d'onglets, une icône et un nom à elle dans la barre des tâches.

Comment, techniquement : la bibliothèque "pywebview" affiche une page web dans une fenêtre native, en utilisant
le moteur déjà installé dans Windows (Edge WebView2, présent par défaut sur Windows 10/11) : rien de lourd à
télécharger, pas d'Electron, pas de Chrome caché. Le serveur de Crix (serveur.py) tourne exactement pareil,
en arrière-plan ; seule la manière d'AFFICHER la page change.

Si pywebview n'est pas installé, Crix continue de fonctionner comme avant (ouverture dans le navigateur) :
rien ne casse, voir `disponible()` et le repli dans serveur.py.
"""

PYWEBVIEW_INSTALLE = True
try:
    import webview
except ImportError:
    PYWEBVIEW_INSTALLE = False


def disponible():
    """Vrai si la fenêtre indépendante peut s'afficher sur ce PC."""
    return PYWEBVIEW_INSTALLE


def lancer(url, sur_fermeture=None):
    """
    Ouvre Crix dans sa propre fenêtre (bloque jusqu'à la fermeture de la fenêtre, comme un vrai logiciel).
    `sur_fermeture` : fonction appelée quand l'utilisateur ferme la fenêtre (pour arrêter le serveur proprement).
    """
    fenetre = webview.create_window(
        "Crix",                     # nom affiché dans la barre des tâches / barre de titre
        url,
        width=1180, height=760, min_size=(760, 520),
        background_color="#0b0f14",
        confirm_close=False,
        text_select=True,
    )
    if sur_fermeture:
        fenetre.events.closed += sur_fermeture
    # gui="edgechromium" : moteur natif de Windows (Edge WebView2). Sur un autre système, pywebview choisit tout seul.
    try:
        webview.start(gui="edgechromium", http_server=False)
    except Exception:
        webview.start(http_server=False)   # au cas où edgechromium manquerait : repli sur le moteur par défaut
