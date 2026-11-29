"""Pousser les jeux vers Steam et vider la file d'attente des ajouts.

Steam réécrit shortcuts.vdf en quittant : on n'écrit que s'il est fermé. Les jeux
qui attendent portent `steam_pending`.
"""

from pathlib import Path

from . import covers, desktop, library, steam
from .library import Game


def art(game: Game) -> dict[str, Path]:
    """Images du jeu pour la bibliothèque Steam (celles qui existent)."""
    files = {"portrait": game.cover, "wide": game.header, "hero": game.hero, "logo": game.logo}
    return {kind: p for kind, p in files.items() if p.exists()}


SYNCED = ("steam_shortcut", "steam_pending", "steam_appid", "cover_checked", "hero_checked")


def _fresh(game: Game) -> Game:
    """Version à jour sur le disque : proton.play y écrit last_played et playtime pendant qu'on travaille."""
    return library.get(game.slug, game.dir.parent) or game


def push(game: Game, fetch: bool = True) -> int:
    """Ajoute le jeu à shortcuts.vdf (Steam doit être fermé). Renvoie l'appid."""
    if fetch:
        work = _fresh(game)
        covers.ensure_art(work)
        for f in SYNCED:
            setattr(game, f, getattr(work, f))
    appid = steam.add(
        game.name, f'"{desktop.launcher_command()}"', f'"{game.dir}"',
        icon=str(game.icon) if game.icon.exists() else "",
        art=art(game), launch_options=f"--play {game.slug}",
        last_played=int(game.last_played or 0),
    )
    game.steam_shortcut = appid
    game.steam_pending = False
    fresh = _fresh(game)  # ne réécrit que nos champs, pas un temps de jeu périmé
    for f in SYNCED:
        setattr(fresh, f, getattr(game, f))
    fresh.save()
    return appid


def pending(root: Path | None = None) -> list[Game]:
    return [g for g in library.all_games(root) if g.status == library.READY and g.steam_pending]


def flush_pending(root: Path | None = None) -> list[Game]:
    """Ajoute les jeux en attente si Steam est fermé. Renvoie ceux qui ont été ajoutés."""
    if steam.user_dir() is None or steam.is_running():
        return []
    added = []
    for g in pending(root):
        try:
            push(g)
        except (OSError, RuntimeError, ValueError):
            continue  # reste en attente
        added.append(g)
    return added
