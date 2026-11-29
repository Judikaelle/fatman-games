"""Dossier de téléchargements surveillé : repère les installateurs qu'un autre outil a déjà téléchargés.

FatMan ne télécharge rien : il regarde seulement un dossier choisi par toi, sur deux niveaux.
"""

import json
import os
import threading
from pathlib import Path

from . import config
from .detect import installer_kind

PARTIAL = (".!qb", ".part", ".crdownload")  # comparés en minuscules
SEEN_FILE = config.CONFIG_DIR / "seen.json"

# installer_kind lit jusqu'à 16 Mo : on ne relit un fichier que s'il a changé.
_kind_cache: dict[tuple, str] = {}


def _kind(p: Path, st: os.stat_result) -> str:
    key = (str(p), st.st_size, st.st_mtime_ns)
    if key not in _kind_cache:
        _kind_cache[key] = installer_kind(p)
    return _kind_cache[key]


def _exes(folder: Path) -> list[Path]:
    try:
        return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".exe")
    except OSError:
        return []


def _subdirs(folder: Path) -> list[Path]:
    try:
        return sorted(p for p in folder.iterdir() if p.is_dir())
    except OSError:
        return []


def _candidates(watch_dir: Path) -> list[tuple[Path, os.stat_result]]:
    """Tous les .exe du dossier et de ses sous-dossiers directs (pas plus profond)."""
    watch_dir = Path(watch_dir)
    found = []
    for folder in [watch_dir, *_subdirs(watch_dir)]:
        for p in _exes(folder):
            try:
                found.append((p, p.stat()))
            except OSError:
                continue
    return found


def _is_installer(p: Path, st: os.stat_result) -> bool:
    return p.name.lower().startswith("setup") or bool(_kind(p, st))


def installers(watch_dir: Path) -> list[Path]:
    """Installateurs dans le dossier et ses sous-dossiers directs (pas plus profond)."""
    return [p for p, st in _candidates(watch_dir) if _is_installer(p, st)]


def partial(installer: Path, watch_dir: Path) -> bool:
    """Vrai si un téléchargement est encore en cours à côté de l'installateur."""
    installer, watch_dir = Path(installer), Path(watch_dir)
    try:
        if installer.parent != watch_dir:
            return any(p.is_file() and p.name.lower().endswith(PARTIAL) for p in installer.parent.iterdir())
        names = {n.lower() for n in os.listdir(watch_dir)}
    except OSError:
        return False
    bases = {installer.name.lower(), installer.stem.lower()}
    return any(b + s in names for b in bases for s in PARTIAL)


def _read(seen_file: Path) -> dict:
    data = {"ignored": [], "notified": []}
    try:
        raw = json.loads(Path(seen_file).read_text())
        for key in data:
            if isinstance(raw.get(key), list):
                data[key] = [str(x) for x in raw[key]]
    except (OSError, ValueError, AttributeError):
        pass
    return data


class Watcher:
    """Un par fenêtre : retient les tailles d'un passage à l'autre pour attendre la fin des téléchargements."""

    def __init__(self, seen_file: Path = SEEN_FILE):
        self.seen_file = Path(seen_file)
        self._seen = _read(self.seen_file)
        self._sizes: dict[str, int] = {}
        self._lock = threading.Lock()

    def scan(self, watch_dir: Path, used: set[str]) -> list[Path]:
        watch_dir = Path(watch_dir)
        sizes, ready, keys = {}, [], set()
        for p, st in _candidates(watch_dir):
            keys.add((str(p), st.st_size, st.st_mtime_ns))
            try:
                key = str(p.resolve())
            except OSError:
                continue
            sizes[key] = st.st_size
            with self._lock:
                stable = st.st_size > 0 and self._sizes.get(key) == st.st_size
                ignored = key in self._seen["ignored"]
            # Un fichier dont la taille bouge n'est pas prêt : inutile de lire ses 16 premiers Mo.
            if (stable and key not in used and not ignored and _is_installer(p, st)
                    and not partial(p, watch_dir)):
                ready.append(p)
        for k in list(_kind_cache):
            if k not in keys:
                del _kind_cache[k]
        with self._lock:
            self._sizes = sizes
        return ready

    def _add(self, field: str, path: Path) -> None:
        key = str(Path(path).resolve())
        with self._lock:
            if key in self._seen[field]:
                return
            self._seen[field].append(key)
            try:
                self.seen_file.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.seen_file.with_name(self.seen_file.name + ".tmp")
                tmp.write_text(json.dumps(self._seen, indent=2, ensure_ascii=False) + "\n")
                os.replace(tmp, self.seen_file)
            except OSError:
                pass

    def ignore(self, path: Path) -> None:
        self._add("ignored", path)

    def mark_notified(self, path: Path) -> None:
        self._add("notified", path)

    def notified(self, path: Path) -> bool:
        with self._lock:
            return str(Path(path).resolve()) in self._seen["notified"]
