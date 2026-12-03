"""La bibliothèque : un dossier par jeu dans games_dir, décrit par game.json.

Pas de base centrale : la liste, c'est le contenu du disque. Supprimer un dossier
à la main retire le jeu de la liste, le recopier ailleurs ne casse rien.
"""

import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import config
from .detect import slugify

META = "game.json"

INSTALLING = "installing"
QUEUED = "queued"         # en attente derrière l'installateur en cours
NEEDS_EXE = "needs_exe"
READY = "ready"
FAILED = "failed"         # installation automatique sans résultat

SORTS = {"recent": "Dernière partie", "name": "Nom", "playtime": "Temps de jeu",
         "installed": "Date d'installation"}
FILTERS = {"all": "Tous", "never": "Jamais lancés", "todo": "À configurer ou en échec"}


@dataclass
class Game:
    slug: str
    name: str
    status: str = INSTALLING
    exe: str = ""            # relatif au dossier du jeu
    # Réglages par jeu
    launch_args: str = ""    # arguments passés au .exe
    env: str = ""            # « CLE=valeur CLE2=valeur »
    proton: str = ""         # dossier d'un Proton précis, vide = celui par défaut
    mangohud: bool = False
    gamescope: bool = False
    gamescope_args: str = "-f"
    # Manette PlayStation hors Steam : « auto » (DualSense native si le jeu la gère, sinon
    # Xbox), « playstation » (HID brut, le jeu doit la gérer) ou « xbox » (XInput par SDL).
    pad_mode: str = "auto"
    pad_scan: str = ""          # « <exe>|<taille>|<raison> » : détection mise en cache
    installer: str = ""
    install_mode: str = ""      # « auto » (sans fenêtre) ou « window »
    queued_at: float = 0.0      # entrée dans la file d'installation (le plus petit passe en premier)
    fail_reason: str = ""       # cause d'un échec connue, affichée sur la carte
    delete_installer: bool = False  # supprimer le setup.exe téléchargé une fois le jeu prêt
    installed_at: float = field(default_factory=time.time)
    last_played: float = 0.0
    playtime: float = 0.0       # secondes
    steam_appid: int = 0        # id boutique Steam : sert uniquement à récupérer la jaquette
    steam_shortcut: int = 0     # id du raccourci « jeu non-Steam », 0 = pas dans Steam
    auto_steam: bool = False    # ajouter ce jeu à Steam automatiquement une fois installé
    steam_pending: bool = False  # en attente d'ajout à Steam (file d'attente)
    disk_size: int = 0          # octets du dossier du jeu, préfixe compris (0 = pas encore mesuré)
    cover_checked: bool = False
    cover_custom: bool = False  # jaquette choisie par l'utilisateur : jamais écrasée
    hero_checked: bool = False  # grande illustration Steam (bandeau « Reprendre ») cherchée
    dir: Path = field(default=None, repr=False, compare=False)

    @property
    def prefix(self) -> Path:
        return self.dir / "pfx"

    @property
    def exe_path(self) -> Path | None:
        return self.dir / self.exe if self.exe else None

    @property
    def icon(self) -> Path:
        return self.dir / "icon.png"

    @property
    def cover(self) -> Path:
        return self.dir / "cover.jpg"

    @property
    def hero(self) -> Path:
        return self.dir / "hero.jpg"

    @property
    def header(self) -> Path:
        return self.dir / "header.jpg"  # bandeau Steam (460x215), image de la liste Steam

    @property
    def logo(self) -> Path:
        return self.dir / "logo.png"    # logo Steam transparent

    @property
    def pid_file(self) -> Path:
        return self.dir / "running.pid"

    @property
    def install_log(self) -> Path:
        return self.dir / "install.log"

    @property
    def run_log(self) -> Path:
        return self.dir / "last-run.log"

    def save(self) -> None:
        data = asdict(self)
        data.pop("dir")
        # Nom unique par écriture : deux écrivains (fil, autre processus) ne se marchent pas dessus.
        tmp = self.dir / f"{META}.{os.getpid()}.{threading.get_ident()}.tmp"
        try:
            tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
            tmp.replace(self.dir / META)
        finally:
            tmp.unlink(missing_ok=True)


def _load(d: Path) -> Game | None:
    try:
        data = json.loads((d / META).read_text())
    except (OSError, ValueError):
        return None
    known = Game.__dataclass_fields__.keys() - {"dir"}
    g = Game(**{k: v for k, v in data.items() if k in known})
    g.dir = d
    g.slug = d.name
    return g


def all_games(root: Path | None = None) -> list[Game]:
    root = root or config.games_dir()
    if not root.is_dir():
        return []
    games = [g for d in root.iterdir() if d.is_dir() and (g := _load(d))]
    games.sort(key=lambda g: (-(g.last_played or 0), g.name.lower()))
    return games


def sort_games(games: list[Game], key: str) -> list[Game]:
    """Trie les jeux : une clé inconnue revient à « recent » (dernière partie)."""
    if key == "name":
        return sorted(games, key=lambda g: g.name.lower())
    if key == "playtime":
        return sorted(games, key=lambda g: (-g.playtime, g.name.lower()))
    if key == "installed":
        return sorted(games, key=lambda g: (-g.installed_at, g.name.lower()))
    return sorted(games, key=lambda g: (-(g.last_played or 0), g.name.lower()))


def matches(game: Game, flt: str) -> bool:
    """Le jeu passe-t-il ce filtre ? Un filtre inconnu revient à « all »."""
    if flt == "never":
        return game.status == READY and not game.last_played
    if flt == "todo":
        return game.status in (INSTALLING, NEEDS_EXE, FAILED)
    return True


def get(slug: str, root: Path | None = None) -> Game | None:
    root = root or config.games_dir()
    return _load(root / slug)


def update_fields(game: Game, **fields) -> Game:
    """Écrit seulement ces champs dans game.json, sur la version à jour du disque.

    Évite qu'un objet chargé plus tôt (thread de jaquettes, push) n'écrase un temps de jeu ou
    un état d'attente écrits entre-temps. Les champs sont aussi posés sur `game`. Renvoie la
    version enregistrée (`game` si le dossier a disparu : rien n'est alors écrit)."""
    for k, v in fields.items():
        setattr(game, k, v)
    fresh = get(game.slug, game.dir.parent)
    if fresh is None:
        return game
    for k, v in fields.items():
        setattr(fresh, k, v)
    fresh.save()
    return fresh


def create(name: str, installer: str, root: Path | None = None) -> Game:
    root = root or config.games_dir()
    root.mkdir(parents=True, exist_ok=True)
    base = slugify(name)
    slug, n = base, 2
    while (root / slug).exists():
        slug, n = f"{base}-{n}", n + 1
    d = root / slug
    d.mkdir()
    g = Game(slug=slug, name=name, installer=str(installer))
    g.dir = d
    g.save()
    return g
