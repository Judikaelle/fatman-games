"""Calculs de mise en page de la bibliothèque, sans GTK : grille, jaquettes, tons d'état.

Pas d'import `gi` ici : tout ce module se teste sans affichage.
"""

from . import library

COVER_SIZES = {"small": ("Petite", 140), "medium": ("Moyenne", 170), "large": ("Grande", 210)}
GUTTER = 20       # espace entre deux cartes
ROW_GAP = 24      # espace entre deux rangées
MIN_CARD = 110    # largeur de carte en dessous de laquelle on ne descend jamais
FILTER_PILLS = {"all": "Tous", "never": "Jamais lancés", "todo": "À configurer"}


def cover_size(cfg: dict) -> str:
    """Taille de jaquette réglée ; clé inconnue ou absente → « medium »."""
    size = cfg.get("cover_size")
    return size if size in COVER_SIZES else "medium"


def grid_columns(avail: int, base: int, gutter: int = GUTTER) -> tuple[int, int]:
    """Nombre de colonnes et largeur de carte pour remplir `avail` pixels à partir de `base`."""
    cols = max(2, (avail + gutter) // (base + gutter))
    width = max(MIN_CARD, (avail - (cols - 1) * gutter) // cols)
    return cols, width


def cover_height(width: int) -> int:
    """Jaquettes au ratio 3:4."""
    return round(width * 4 / 3)


def width_bucket(width: int) -> int:
    """Arrondi au multiple de 10 supérieur, pour ne pas redessiner à chaque pixel."""
    return -(-width // 10) * 10


def status_tone(game: library.Game, running: bool, installing: bool, busy: bool) -> str:
    """Ton visuel d'une carte : « muted », « progress » ou « todo »."""
    if busy:
        return "progress"
    if game.status == library.INSTALLING:
        return "progress" if installing else "todo"   # installation interrompue → à faire
    if game.status in (library.FAILED, library.NEEDS_EXE, library.QUEUED):
        return "todo"
    return "muted"


def cell_visible(kind: str, matches: bool, query: str) -> bool:
    """Une case « install » reste visible hors recherche ; une case « game » suit le filtre."""
    if kind == "install":
        return not query
    return matches
