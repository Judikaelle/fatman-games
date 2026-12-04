"""Widgets de la bibliothèque : jaquettes à largeur variable (GTK)."""

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Graphene, Gsk, Gtk, Pango  # noqa: E402

from . import library, timefmt  # noqa: E402
from .layout import FILTER_PILLS, cover_height, width_bucket  # noqa: E402

COVER_RADIUS = 14
LOGO = Path(__file__).resolve().parent.parent / "data" / "fatman-games.svg"

# (chemin, mtime, palier, échelle) -> texture. Pas de limite : les paliers sont peu nombreux.
_CACHE: dict[tuple[str, float, int, int], Gdk.Texture] = {}


def cover_texture(path: Path, width: int, scale: int = 1) -> Gdk.Texture | None:
    """Jaquette recadrée au centre au ratio 3:4, rendue à `width_bucket(width) * scale` px de large."""
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    bucket = width_bucket(width)
    key = (str(path), mtime, bucket, scale)
    tex = _CACHE.get(key)
    if tex:
        return tex
    for old in [k for k in _CACHE if k[0] == key[0] and k[1] != mtime]:
        del _CACHE[old]
    try:
        pb = GdkPixbuf.Pixbuf.new_from_file(str(path))
    except GLib.Error:
        return None
    w, h = bucket * scale, cover_height(bucket) * scale
    k = max(w / pb.get_width(), h / pb.get_height())
    sw, sh = max(w, round(pb.get_width() * k)), max(h, round(pb.get_height() * k))
    pb = pb.scale_simple(sw, sh, GdkPixbuf.InterpType.BILINEAR)
    pb = pb.new_subpixbuf((sw - w) // 2, (sh - h) // 2, w, h)
    tex = Gdk.Texture.new_for_pixbuf(pb)
    _CACHE[key] = tex
    return tex


class CoverArt(Gtk.Widget):
    """Jaquette à la taille exacte de la carte. Un Gtk.Picture annonce la taille de son image comme
    largeur naturelle : en double résolution (écran HiDPI), chaque carte prenait 400 px dans la grille.
    Ici la taille demandée vient de la largeur de carte, jamais de la texture."""

    def __init__(self, path: Path, width: int):
        super().__init__()
        self.path = path
        self._width = width
        self._bucket = None
        self._scale = None
        self._texture = None
        self.add_css_class("cover")

    def set_card_width(self, width: int) -> None:
        if width != self._width:
            self._width = width
            self.queue_resize()
        self.queue_draw()

    def do_measure(self, orientation, for_size):
        n = self._width if orientation == Gtk.Orientation.HORIZONTAL else cover_height(self._width)
        return n, n, -1, -1

    def do_snapshot(self, snapshot):
        scale = self.get_scale_factor()
        bucket = width_bucket(self._width)
        if (bucket, scale) != (self._bucket, self._scale):
            self._bucket, self._scale = bucket, scale
            self._texture = cover_texture(self.path, self._width, scale)
        if not self._texture:
            return
        w, h = self.get_width(), self.get_height()
        rect = Graphene.Rect().init(0, 0, w, h)
        snapshot.push_rounded_clip(Gsk.RoundedRect().init_from_rect(rect, COVER_RADIUS))
        self._texture.snapshot(snapshot, w, h)
        snapshot.pop()


class FallbackCover(Gtk.Box):
    """Jaquette de remplacement : dégradé, icône du jeu et nom."""

    def __init__(self, name: str, icon: Path):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14,
                         valign=Gtk.Align.FILL, halign=Gtk.Align.FILL)
        self.add_css_class("cover-fallback")
        img = (Gtk.Image.new_from_file(str(icon)) if icon.exists()
               else Gtk.Image.new_from_icon_name("applications-games-symbolic"))
        img.set_pixel_size(96)
        img.set_vexpand(True)
        img.set_valign(Gtk.Align.END)
        self.append(img)
        self.append(Gtk.Label(label=name, wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=12,
                              vexpand=True, valign=Gtk.Align.START, margin_start=12, margin_end=12))

    def set_card_width(self, width: int) -> None:
        self.set_size_request(width, cover_height(width))


def _round_button(icon: str, tooltip: str, action: str) -> Gtk.Button:
    btn = Gtk.Button(icon_name=icon, tooltip_text=tooltip, action_name=action, valign=Gtk.Align.CENTER)
    btn.add_css_class("circular")
    btn.add_css_class("round-btn")
    return btn


def build_header(win) -> tuple[Gtk.Widget, Gtk.SearchEntry, dict[str, Gtk.ToggleButton]]:
    """En-tête de la bibliothèque : logo, filtres en pastilles, recherche, actions rondes.
    Renvoie (en-tête, champ de recherche, pastilles par clé de filtre)."""
    header = Adw.HeaderBar()
    header.add_css_class("app-header")

    brand = Gtk.Box(spacing=10, valign=Gtk.Align.CENTER)
    if LOGO.is_file():
        logo = Gtk.Image.new_from_file(str(LOGO))
        logo.set_pixel_size(36)
        brand.append(logo)
    brand.append(Gtk.Label(label="FatMan", css_classes=["brand"]))
    header.pack_start(brand)

    pills_box = Gtk.Box(spacing=8, margin_start=18, valign=Gtk.Align.CENTER)
    pills: dict[str, Gtk.ToggleButton] = {}
    first = None
    for key, label in FILTER_PILLS.items():
        pill = Gtk.ToggleButton(label=label, action_name="win.filter", tooltip_text=library.FILTERS[key])
        pill.set_action_target_value(GLib.Variant("s", key))
        pill.add_css_class("pill")
        if first is None:
            first = pill
        else:
            pill.set_group(first)
        pills[key] = pill
        pills_box.append(pill)
    header.pack_start(pills_box)

    # pack_end empile de droite à gauche : ordre inverse de l'affichage.
    more = Gio.Menu()
    more.append("Actualiser", "win.refresh")
    more.append("Mettre à jour tous les jeux dans Steam", "win.steam-update-all")
    menu_btn = Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=more, tooltip_text="Plus",
                              valign=Gtk.Align.CENTER, css_classes=["circular", "round-btn"])
    header.pack_end(menu_btn)
    header.pack_end(_round_button("preferences-system-symbolic", "Préférences", "win.preferences"))
    header.pack_end(_round_button("utilities-system-monitor-symbolic", "Statistiques", "win.stats"))
    install = _round_button("list-add-symbolic", "Installer un jeu", "win.install")
    install.add_css_class("suggested-action")
    header.pack_end(install)

    search = Gtk.SearchEntry(placeholder_text="Rechercher un jeu", width_chars=26, valign=Gtk.Align.CENTER)
    search.add_css_class("search-field")
    hint = Gtk.Label(label="Ctrl F", css_classes=["kbd-hint"], halign=Gtk.Align.END, valign=Gtk.Align.CENTER,
                     can_target=False)
    search.connect("changed", lambda e: hint.set_visible(not e.get_text()))
    overlay = Gtk.Overlay(child=search, valign=Gtk.Align.CENTER, margin_end=8)
    overlay.add_overlay(hint)
    header.set_title_widget(overlay)
    return header, search, pills


HERO_COVER_W = 172


def _hero_facts(g: library.Game) -> str:
    facts = []
    if g.last_played:
        facts.append(f"Dernière partie {timefmt.since(g.last_played)}")
    if g.playtime >= 60:
        facts.append(f"{timefmt.duration(g.playtime)} de jeu au total")
    if len(facts) == 2:
        return f"{facts[0]}, {facts[1][0].lower()}{facts[1][1:]}"
    return facts[0] if facts else ""


def build_hero(win, g: library.Game, kicker: str, running: bool) -> Gtk.Widget:
    """Bandeau « Reprendre » : état, faits, titre, bouton Jouer/Arrêter et menu à gauche ; jaquette à droite."""
    hero = Gtk.Box(spacing=32, css_classes=["hero-card"])

    info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, hexpand=True, valign=Gtk.Align.CENTER)
    pill = Gtk.Label(label="En cours de jeu" if running else kicker, xalign=0, halign=Gtk.Align.START,
                     css_classes=["hero-pill", "live"] if running else ["hero-pill"])
    info.append(pill)
    facts = _hero_facts(g)
    if facts:
        info.append(Gtk.Label(label=facts, xalign=0, wrap=True, css_classes=["hero-facts"]))
    info.append(Gtk.Label(label=g.name, xalign=0, wrap=True, lines=2, ellipsize=Pango.EllipsizeMode.END,
                          max_width_chars=1, hexpand=True, tooltip_text=g.name,
                          css_classes=["display", "hero-name"]))

    actions = Gtk.Box(spacing=10, margin_top=8)
    play = Gtk.Button(action_name="win.stop" if running else "win.play",
                      action_target=GLib.Variant("s", g.slug), valign=Gtk.Align.CENTER)
    play.set_child(Adw.ButtonContent(label="Arrêter" if running else "Jouer",
                                     icon_name="media-playback-stop-symbolic" if running
                                     else "media-playback-start-symbolic"))
    play.add_css_class("play-pill")
    if running:
        play.add_css_class("stop")
    actions.append(play)
    more = Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=win._game_menu(g),
                          valign=Gtk.Align.CENTER, tooltip_text="Plus d'actions")
    more.add_css_class("circular")
    more.add_css_class("round-btn")
    actions.append(more)
    info.append(actions)
    hero.append(info)

    if g.cover.exists() and cover_texture(g.cover, HERO_COVER_W, win.get_scale_factor()):
        cover = CoverArt(g.cover, HERO_COVER_W)
    else:
        cover = FallbackCover(g.name, g.icon)
        cover.set_card_width(HERO_COVER_W)
    cover.add_css_class("hero-cover")
    cover.set_halign(Gtk.Align.END)
    cover.set_valign(Gtk.Align.CENTER)
    hero.append(cover)

    click = Gtk.GestureClick()
    click.connect("released", lambda gst, n, x, y: n == 1 and win.show_detail(g.slug))
    cover.add_controller(click)
    return hero
