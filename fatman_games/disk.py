"""Espace disque : taille des jeux, espace libre, avertissement avant une installation."""
import shutil
from pathlib import Path

from . import library, repack
from .detect import human_size

# L'installation peut demander jusqu'à ce multiple de la taille de l'installateur.
LOW_FACTOR = 2.5


def measure(game: library.Game) -> int:
    """Taille du dossier du jeu (préfixe compris), enregistrée dans game.json. Renvoie la taille."""
    n = repack.size([game.dir])
    library.update_fields(game, disk_size=n)
    return n


def free_space(path: Path) -> int:
    """Octets libres sur le disque de `path` (premier parent existant) ; 0 si illisible."""
    p = Path(path)
    while not p.exists() and p != p.parent:
        p = p.parent
    try:
        return shutil.disk_usage(p).free
    except OSError:
        return 0


def installer_size(installer: Path) -> int:
    """Taille du dossier du repack s'il est reconnu, sinon de l'installateur et de ses .bin."""
    return repack.size(repack.targets(installer))


def low_space(free: int, installer_bytes: int) -> bool:
    return installer_bytes > 0 and free <= LOW_FACTOR * installer_bytes


def footer(games: list[library.Game], free: int) -> str:
    """« 412,0 Go utilisés · 1,2 To libres » ; sans taille connue, seulement l'espace libre."""
    used = sum(g.disk_size for g in games)
    libre = f"{human_size(free)} libres"
    return f"{human_size(used)} utilisés · {libre}" if used else libre
