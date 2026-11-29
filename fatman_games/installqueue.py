"""La file d'installation : un seul installateur tourne à la fois, les autres attendent.

La file est sur le disque (état `queued` dans game.json) : elle reprend au lancement suivant.
"""

import time
from pathlib import Path

from . import library

NOT_FOUND = "Installateur introuvable"


def enqueue(game: library.Game, silent: bool) -> None:
    """Met le jeu à la fin de la file, en gardant le choix « automatique ou fenêtre »."""
    library.update_fields(game, status=library.QUEUED, queued_at=time.time(),
                          install_mode="auto" if silent else "window", fail_reason="")


def waiting(root: Path) -> list[library.Game]:
    """Les jeux en file, le plus ancien d'abord."""
    games = [g for g in library.all_games(root) if g.status == library.QUEUED]
    return sorted(games, key=lambda g: (g.queued_at, g.name.lower()))


def position(root: Path, slug: str) -> int:
    """Rang dans la file à partir de 1, 0 si le jeu n'y est pas."""
    for i, g in enumerate(waiting(root), 1):
        if g.slug == slug:
            return i
    return 0


def ordinal(pos: int) -> str:
    return f"{pos}ᵉʳ" if pos == 1 else f"{pos}ᵉ"


def position_label(pos: int) -> str:
    return f"{ordinal(pos)} dans la file"


def promote(game: library.Game, root: Path) -> None:
    """Passe le jeu en tête de la file."""
    queue = waiting(root)
    first = min((g.queued_at for g in queue), default=time.time())
    library.update_fields(game, queued_at=first - 1)


def take_next(root: Path, skipped: list | None = None) -> library.Game | None:
    """Premier jeu de la file dont l'installateur existe ; les autres passent en échec
    (et sont ajoutés à `skipped` si on la fournit)."""
    for g in waiting(root):
        if g.installer and Path(g.installer).is_file():
            return g
        library.update_fields(g, status=library.FAILED, fail_reason=NOT_FOUND)
        if skipped is not None:
            skipped.append(g)
        try:
            with open(g.install_log, "a") as log:
                log.write(f"=== {NOT_FOUND} : {g.installer}\n")
        except OSError:
            pass
    return None
