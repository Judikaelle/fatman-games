"""Widgets de la bibliothèque : jaquettes à largeur variable, en-tête, bandeau, grille et cartes (GTK)."""

import time
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Graphene, Gsk, Gtk, Pango  # noqa: E402

from . import installqueue, library, timefmt  # noqa: E402
from .detect import human_size  # noqa: E402
from .layout import FILTER_PILLS, GUTTER, MIN_CARD, cover_height, grid_columns, status_tone, width_bucket  # noqa: E402

COVER_RADIUS = 14
LOGO = Path(__file__).resolve().parent.parent / "data" / "fatman-games.svg"

# Une seule texture par (chemin, échelle) : le dernier palier demandé. Un redimensionnement ne fait
# donc jamais grossir la mémoire. Les vignettes de la page Statistiques (autre largeur) et les cartes
# partagent le même chemin : on garde au plus _MAX_BUCKETS paliers par (chemin, échelle), le plus
# ancien étant retiré en premier (LRU).
_MAX_BUCKETS = 3
_CACHE: dict[tuple[str, int], tuple[float, dict[int, Gdk.Texture]]] = {}
# Image source décodée : une entrée par chemin (avec son mtime). Un changement de palier ne fait
# que redimensionner, sans relire le fichier.
_SOURCES: dict[str, tuple[float, GdkPixbuf.Pixbuf]] = {}
_MAX_SOURCES = 64


def cover_texture(path: Path, width: int, scale: int = 1) -> Gdk.Texture | None:
    """Jaquette recadrée au centre au ratio 3:4, rendue à `width_bucket(width) * scale` px de large."""
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    bucket = width_bucket(width)
    spath = str(path)
    key = (spath, scale)
    cached = _CACHE.get(key)
    if cached and cached[0] == mtime:
        tex = cached[1].pop(bucket, None)
        if tex:
            cached[1][bucket] = tex  # le plus récent en dernier
            return tex
    else:
        cached = _CACHE[key] = (mtime, {})
    src = _SOURCES.get(spath)
    if src is None or src[0] != mtime:
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file(spath)
        except GLib.Error:
            _SOURCES.pop(spath, None)
            return None
        _SOURCES.pop(spath, None)
        while len(_SOURCES) >= _MAX_SOURCES:
            del _SOURCES[next(iter(_SOURCES))]
        _SOURCES[spath] = (mtime, pixbuf)
    else:
        pixbuf = src[1]
    w, h = bucket * scale, cover_height(bucket) * scale
    k = max(w / pixbuf.get_width(), h / pixbuf.get_height())
    sw, sh = max(w, round(pixbuf.get_width() * k)), max(h, round(pixbuf.get_height() * k))
    pb = pixbuf.scale_simple(sw, sh, GdkPixbuf.InterpType.BILINEAR)
    pb = pb.new_subpixbuf((sw - w) // 2, (sh - h) // 2, w, h)
    tex = Gdk.Texture.new_for_pixbuf(pb)
    textures = cached[1]
    textures[bucket] = tex
    while len(textures) > _MAX_BUCKETS:
        del textures[next(iter(textures))]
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


class FallbackCover(Gtk.Overlay):
    """Jaquette de remplacement : dégradé, icône du jeu et nom. Sa taille ne dépend que de la largeur
    de carte (le contenu est en surimpression, rogné) : un nom long ne grandit jamais la carte."""

    def __init__(self, name: str, icon: Path):
        super().__init__(valign=Gtk.Align.START, halign=Gtk.Align.FILL, overflow=Gtk.Overflow.HIDDEN)
        self.add_css_class("cover-fallback")
        self._sizer = Gtk.Box()
        self.set_child(self._sizer)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self._img = (Gtk.Image.new_from_file(str(icon)) if icon.exists()
                     else Gtk.Image.new_from_icon_name("applications-games-symbolic"))
        self._img.set_pixel_size(96)
        self._img.set_vexpand(True)
        self._img.set_valign(Gtk.Align.END)
        content.append(self._img)
        content.append(Gtk.Label(label=name, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, lines=3,
                                 ellipsize=Pango.EllipsizeMode.END, justify=Gtk.Justification.CENTER,
                                 max_width_chars=12, vexpand=True, valign=Gtk.Align.START,
                                 margin_start=10, margin_end=10))
        self.add_overlay(content)

    def set_card_width(self, width: int) -> None:
        self._sizer.set_size_request(width, cover_height(width))
        self._img.set_pixel_size(min(96, round(width / 2)))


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
    header.pack_end(overlay)  # packé après les boutons : juste à leur gauche
    header.set_title_widget(Gtk.Box())  # pas de titre de fenêtre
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
    cover.set_cursor_from_name("pointer")
    cover.set_halign(Gtk.Align.END)
    cover.set_valign(Gtk.Align.CENTER)
    hero.append(cover)

    click = Gtk.GestureClick()
    click.connect("released", lambda gst, n, x, y: n == 1 and win.show_detail(g.slug))
    cover.add_controller(click)
    return hero


# ------------------------------------------------------------------ grille

class GridHost(Gtk.Widget):
    """Contient la grille (Gtk.FlowBox) et la fait remplir toute la largeur : le nombre de colonnes
    et la largeur des cartes viennent de `layout.grid_columns`. Les réglages sont appliqués hors
    allocation (GLib.idle_add), et seulement s'ils changent, pour ne jamais boucler."""

    def __init__(self, flow: Gtk.FlowBox, base: int):
        super().__init__(hexpand=True)
        self.flow = flow
        self._base = base
        self._width = 0
        self._applied: tuple[int, int] | None = None
        self._pending = False
        flow.set_min_children_per_line(2)
        flow.set_max_children_per_line(2)
        flow.set_parent(self)

    @property
    def card_width(self) -> int:
        """Largeur de carte en vigueur (celle de base avant la première allocation)."""
        return self._applied[1] if self._applied else self._base

    def set_base(self, base: int) -> None:
        if base != self._base:
            self._base = base
            self._schedule()

    def do_dispose(self):
        if self.flow is not None:
            self.flow.unparent()
            self.flow = None
        super().do_dispose()

    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def _flow_min_width(self) -> int:
        return self.flow.measure(Gtk.Orientation.HORIZONTAL, -1)[0]

    def do_measure(self, orientation, for_size):
        if orientation == Gtk.Orientation.HORIZONTAL:
            # Petit minimum : la fenêtre peut rétrécir, les colonnes suivront à l'allocation.
            n = 2 * MIN_CARD + GUTTER
            return n, n, -1, -1
        if for_size >= 0:
            for_size = max(for_size, self._flow_min_width())
        mn, nat, _mb, _nb = self.flow.measure(orientation, for_size)
        return mn, nat, -1, -1

    def do_size_allocate(self, width, height, baseline):
        # Pendant un rétrécissement, la grille peut encore réclamer l'ancienne largeur de carte :
        # on ne l'alloue jamais sous son minimum (dépassement d'une image, corrigé à l'idle).
        flow_w = max(width, self._flow_min_width())
        flow_h = max(height, self.flow.measure(Gtk.Orientation.VERTICAL, flow_w)[0])
        self.flow.allocate(flow_w, flow_h, -1, None)
        if width != self._width:
            self._width = width
            self._schedule()

    def _schedule(self) -> None:
        if not self._pending:
            self._pending = True
            GLib.idle_add(self._apply)

    def _apply(self) -> bool:
        self._pending = False
        if self.flow is None or self._width <= 0:
            return False
        cols, w = grid_columns(self._width, self._base)
        if (cols, w) == self._applied:
            return False
        self._applied = (cols, w)
        if cols > self.flow.get_max_children_per_line():
            self.flow.set_max_children_per_line(cols)
            self.flow.set_min_children_per_line(cols)
        else:
            self.flow.set_min_children_per_line(cols)
            self.flow.set_max_children_per_line(cols)
        child = self.flow.get_first_child()
        while child:
            card = child.get_child() if isinstance(child, Gtk.FlowBoxChild) else None
            if card is not None and hasattr(card, "set_card_width"):
                card.set_card_width(w)
            child = child.get_next_sibling()
        return False


def _card_cover(win, g: library.Game, width: int) -> Gtk.Widget:
    if g.cover.exists() and cover_texture(g.cover, width, win.get_scale_factor()):  # image lisible ?
        return CoverArt(g.cover, width)
    box = FallbackCover(g.name, g.icon)
    box.set_card_width(width)
    return box


def _inside_button(widget: Gtk.Widget | None, stop: Gtk.Widget) -> bool:
    """Vrai si `widget` est (dans) un bouton de la carte `stop` : le clic appartient au bouton."""
    while widget is not None and widget is not stop:
        if isinstance(widget, (Gtk.Button, Gtk.MenuButton)):
            return True
        widget = widget.get_parent()
    return False


class GameCard(Gtk.Box):
    """Carte d'un jeu, sans fond : jaquette (pastilles, boutons, barre d'installation), nom, ligne d'état."""

    def __init__(self, win, g: library.Game, width: int):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4, halign=Gtk.Align.FILL,
                         valign=Gtk.Align.START, width_request=width)
        self.add_css_class("game-card")
        self.win, self.game = win, g
        self._popover = None
        running = g.slug in win.running
        installing = g.slug in win.installing
        busy = g.slug in win.busy
        target = GLib.Variant("s", g.slug)

        self.cover = _card_cover(win, g, width)
        self.cover.set_cursor_from_name("pointer")
        overlay = Gtk.Overlay(child=self.cover, overflow=Gtk.Overflow.HIDDEN, valign=Gtk.Align.START,
                              css_classes=["card-cover"])
        self.append(overlay)
        # Bas de la jaquette : pastille, puis bouton d'action toujours visible (le haut porte souvent le logo).
        bottom = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, valign=Gtk.Align.END,
                         halign=Gtk.Align.FILL, margin_start=10, margin_end=10, margin_bottom=10)
        overlay.add_overlay(bottom)

        def badge(text, kind=None, spinner=False):
            b = Gtk.Box(spacing=6, halign=Gtk.Align.START, css_classes=["badge"])
            if kind:
                b.add_css_class(kind)
            if spinner:
                b.append(Adw.Spinner())
            b.append(Gtk.Label(label=text, ellipsize=Pango.EllipsizeMode.END))
            bottom.append(b)

        def visible_button(label, action, icon, tooltip):
            b = Gtk.Button(action_name=f"win.{action}", action_target=target, tooltip_text=tooltip,
                           halign=Gtk.Align.FILL, css_classes=["cover-button"])
            b.set_child(Adw.ButtonContent(label=label, icon_name=icon, can_shrink=True))
            bottom.append(b)

        def round_button(icon, action, tooltip, css):
            b = Gtk.Button(icon_name=icon, action_name=f"win.{action}", action_target=target,
                           tooltip_text=tooltip, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
                           css_classes=["circular", css])
            overlay.add_overlay(b)

        name = Gtk.Label(label=g.name, xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=1,
                         tooltip_text=g.name, margin_top=6, css_classes=["card-name"])
        self.append(name)
        status = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=1,
                           css_classes=["card-status", f"status-{status_tone(g, running, installing, busy)}"])
        self.append(status)

        if busy:
            badge("Patiente…", spinner=True)
            status.set_label("Opération en cours")
        elif g.status == library.INSTALLING and installing:
            badge("Installation", spinner=True)
            status.set_label("Installation automatique…" if g.install_mode == "auto"
                             else "Suis l'installateur Windows")
            bar = Gtk.ProgressBar(pulse_step=0.08, valign=Gtk.Align.END, halign=Gtk.Align.FILL,
                                  margin_start=10, margin_end=10, margin_bottom=4, css_classes=["grad-progress"])
            overlay.add_overlay(bar)
            bottom.set_margin_bottom(16)  # la pastille reste au-dessus de la barre
            # `_show_progress` / `_poll_progress` mettent à jour cette barre et la ligne d'état.
            old = win.progress.get(g.slug)
            win.progress[g.slug] = (bar, status, old[2] if old else 0, old[3] if old else time.time())
            if old and old[2]:
                status.set_label(f"{human_size(old[2])} écrits")
        elif g.status == library.QUEUED:
            badge("En attente")
            status.set_label(installqueue.position_label(win.queue_pos.get(g.slug, 0)))
        elif g.status == library.FAILED:
            badge("Échec", "error")
            status.set_label(g.fail_reason or "Installation automatique échouée")
            status.set_tooltip_text("Voir « Journal d'installation » dans la page du jeu")
            visible_button("Réessayer", "retry-install", "view-refresh-symbolic", "Réessayer avec la fenêtre")
        elif g.status in (library.INSTALLING, library.NEEDS_EXE):
            status.set_label("Installation interrompue" if g.status == library.INSTALLING
                             else "Choisis le fichier du jeu")
            visible_button("Choisir le .exe", "change-exe", "document-open-symbolic", "Choisir le .exe du jeu")
        elif running:
            badge("En jeu", "live")
            status.set_label(timefmt.session_line(g.last_played, g.playtime))
            round_button("media-playback-stop-symbolic", "stop", "Arrêter", "cover-stop")
        else:
            if g.steam_pending:
                badge("Mise à jour Steam en attente" if g.steam_shortcut else "En attente de Steam", "warn")
            status.set_label(timefmt.card_line(g.playtime, g.last_played))
            tip = f"Installé le {timefmt.date(g.installed_at)}"
            status.set_tooltip_text(f"{tip} · {human_size(g.disk_size)}" if g.disk_size else tip)
            if g.status == library.READY:
                round_button("media-playback-start-symbolic", "play", "Jouer", "cover-play")
        if not bottom.get_first_child():
            bottom.set_visible(False)

        # « … » au survol, en haut à droite : le menu complet du jeu.
        self.menu = win._game_menu(g)
        more = Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=self.menu, tooltip_text="Plus d'actions",
                              halign=Gtk.Align.END, valign=Gtk.Align.START, margin_top=8, margin_end=8,
                              css_classes=["circular", "cover-action"])
        overlay.add_overlay(more)

        click = Gtk.GestureClick(button=Gdk.BUTTON_PRIMARY)
        click.connect("pressed", self._on_pressed)
        self.add_controller(click)
        menu_click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        menu_click.connect("pressed", self._on_menu_click)
        self.add_controller(menu_click)

    def set_card_width(self, width: int) -> None:
        self.set_size_request(width, -1)
        self.cover.set_card_width(width)

    def _cancel_detail(self) -> None:
        # Le minuteur vit sur la fenêtre : un rafraîchissement qui remplace la carte ne perd pas le clic.
        src = getattr(self.win, "_pending_detail", 0)
        if src:
            GLib.source_remove(src)
            self.win._pending_detail = 0

    def _on_pressed(self, _gesture, n_press, x, y) -> None:
        if _inside_button(self.pick(x, y, Gtk.PickFlags.DEFAULT), self):
            return
        slug = self.game.slug
        if n_press == 1:
            # Page de détail différée : un second clic dans le délai de double-clic lance le jeu.
            self._cancel_detail()
            delay = Gtk.Settings.get_default().props.gtk_double_click_time
            self.win._pending_detail = GLib.timeout_add(delay, self._open_detail, slug)
        elif n_press == 2:
            self._cancel_detail()
            if self.game.status == library.READY and slug not in self.win.running:
                self.win.activate_action("win.play", GLib.Variant("s", slug))
            else:
                self.win.show_detail(slug)  # rien à lancer : le double-clic ouvre la page

    def _open_detail(self, slug: str) -> bool:
        self.win._pending_detail = 0
        self.win.show_detail(slug)
        return False

    def _on_menu_click(self, _gesture, _n_press, x, y) -> None:
        if self._popover is None:
            self._popover = Gtk.PopoverMenu.new_from_model(self.menu)
            self._popover.set_has_arrow(False)
            self._popover.set_halign(Gtk.Align.START)
            self._popover.set_parent(self)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        self._popover.set_pointing_to(rect)
        self._popover.popup()


def build_card(win, g: library.Game) -> Gtk.Widget:
    """Carte d'un jeu à la largeur en vigueur de la grille ; `set_card_width(w)` la redimensionne."""
    return GameCard(win, g, win.grid_host.card_width)


class InstallCell(Gtk.Box):
    """Dernière case de la grille : « Installer un jeu », en pointillés, au ratio des jaquettes."""

    def __init__(self, width: int):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10, halign=Gtk.Align.FILL,
                         valign=Gtk.Align.START, css_classes=["install-cell"])
        self.set_cursor_from_name("pointer")
        icon = Gtk.Image(icon_name="list-add-symbolic", pixel_size=32, vexpand=True, valign=Gtk.Align.END)
        self.append(icon)
        self.append(Gtk.Label(label="Installer un jeu", wrap=True, justify=Gtk.Justification.CENTER,
                              max_width_chars=1, vexpand=True, valign=Gtk.Align.START,
                              margin_start=8, margin_end=8))
        self.set_card_width(width)

    def set_card_width(self, width: int) -> None:
        self.set_size_request(width, cover_height(width))


def build_install_cell(win) -> Gtk.Widget:
    """Case « Installer un jeu » ; clic, Entrée ou Espace → `win.install`."""
    cell = InstallCell(win.grid_host.card_width)
    click = Gtk.GestureClick(button=Gdk.BUTTON_PRIMARY)
    click.connect("released", lambda _g, n, _x, _y: n == 1 and win.activate_action("win.install", None))
    cell.add_controller(click)
    return cell
