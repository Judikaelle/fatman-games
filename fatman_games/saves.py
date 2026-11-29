"""Sauvegarde et restauration des « saves » : tout le profil Windows du jeu (steamuser),
sans les caches. Archives dans <dossier des jeux>/_sauvegardes/<id>-<date>.tar.gz (ou <id>-<date>-auto.tar.gz pour les automatiques).
"""

import re
import tarfile
import time
from pathlib import Path

from . import config
from .library import Game

# Dossiers volumineux et jetables à ne pas archiver (comparaison en minuscules).
SKIP = {
    "temp", "d3dscache", "nvidia", "nvidia corporation", "shadercache", "shader_cache",
    "crashes", "crashdumps", "inetcache", "webcache", "cache", "gpucache", "code cache",
}


def backup_dir() -> Path:
    return config.games_dir() / "_sauvegardes"


def profile(game: Game) -> Path:
    return game.prefix / "drive_c/users/steamuser"


def _filter(info: tarfile.TarInfo):
    parts = [p.lower() for p in Path(info.name).parts]
    if any(p in SKIP for p in parts) or info.name.lower().endswith(".dmp"):
        return None
    if info.issym() or info.islnk():  # liens vers l'extérieur du préfixe : inutiles
        return None
    return info


# Une partie plus courte que ça ne déclenche pas de sauvegarde automatique.
AUTO_MIN_SECONDS = 120
_STAMP = "%Y%m%d-%H%M%S"


def backup(game: Game, auto: bool = False) -> Path | None:
    src = profile(game)
    if not src.is_dir():
        return None
    out = backup_dir()
    out.mkdir(parents=True, exist_ok=True)
    dest = out / f"{game.slug}-{time.strftime(_STAMP)}{'-auto' if auto else ''}.tar.gz"
    tmp = dest.with_suffix(".tmp")
    try:
        with tarfile.open(tmp, "w:gz") as tar:
            tar.add(src, arcname="steamuser", filter=_filter)
        tmp.replace(dest)
    except BaseException:   # disque plein, etc. : pas de .tmp qui s'accumule
        tmp.unlink(missing_ok=True)
        raise
    return dest


def _pattern(slug: str) -> re.Pattern:
    return re.compile(rf"^{re.escape(slug)}-(\d{{8}}-\d{{6}})(-auto)?\.tar\.gz$")


def is_auto(path: Path) -> bool:
    return path.name.endswith("-auto.tar.gz")


def taken_at(slug: str, path: Path) -> float:
    """Horodatage lu dans le nom de l'archive. ValueError si le nom n'est pas reconnu."""
    m = _pattern(slug).match(path.name)
    if not m:
        raise ValueError(f"nom de sauvegarde inconnu : {path.name}")
    return time.mktime(time.strptime(m.group(1), _STAMP))


def archive_label(slug: str, path: Path) -> str:
    """« 29/11/2026 à 14:05 · automatique » (ou « manuelle »), le nom du fichier si illisible."""
    try:
        when = time.strftime("%d/%m/%Y à %H:%M", time.localtime(taken_at(slug, path)))
    except ValueError:
        return path.name
    return f"{when} · {'automatique' if is_auto(path) else 'manuelle'}"


def backups(slug: str) -> list[Path]:
    """Sauvegardes manuelles et automatiques du jeu, de la plus récente à la plus ancienne."""
    d = backup_dir()
    if not d.is_dir():
        return []
    found = []
    for p in d.iterdir():
        try:
            found.append((taken_at(slug, p), p))
        except ValueError:  # autre jeu, ou date impossible dans le nom
            continue
    return [p for _t, p in sorted(found, reverse=True)]


def prune_auto(slug: str, keep: int) -> list[Path]:
    """Supprime les sauvegardes automatiques au-delà des `keep` plus récentes (jamais les manuelles)."""
    old = [p for p in backups(slug) if is_auto(p)][max(keep, 0):]
    for p in old:
        p.unlink(missing_ok=True)
    return old


def restore(game: Game, archive: Path) -> None:
    dest = game.prefix / "drive_c/users"
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tar:
        tar.extractall(dest, filter="data")
