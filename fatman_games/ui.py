"""Fenêtre GTK4 / libadwaita : glisser un setup.exe, suivre l'installation, lancer les jeux."""

import shutil
import threading
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

from . import APP_ID, APP_NAME, audio, config, covers, desktop, disk, installqueue, library, proton, repack, saves, steam, steamsync, timefmt, watch  # noqa: E402
from .pages import cover_picker, detail, preferences, stats as stats_page  # noqa: E402
from .detect import find_executables, guess_name, human_size, installer_kind, obvious_exe  # noqa: E402

MAX_CANDIDATES = 15
# Installation automatique cachée : arrêtée si elle n'écrit plus et ne travaille plus
# (processeur, lectures) pendant STALL_SECONDS, ou n'écrit plus depuis STALL_HARD_SECONDS.
STALL_SECONDS = 600
STALL_HARD_SECONDS = 7200


def _date(ts: float) -> str:
    return time.strftime("%d/%m/%Y", time.localtime(ts)) if ts else ""


CSS = """
/* DA « arcade feutrée » : le bleu nuit de la borne, adouci, autour de l'icône du FatMan en
   pixel art (data/fatman-games.svg). Le jaune est réservé à l'action principale ; la chasse
   fixe ne sert qu'aux petites étiquettes. Les couleurs passent par les variables de
   libadwaita : boutons, interrupteurs, dialogues et menus suivent sans être stylés un à un.
   Dans les règles d'ici, lire var(--accent-…) et non @accent_… : l'ancienne syntaxe garde
   la couleur d'accent du système. */
:root {
  --accent-bg-color: #FFD23F;
  --accent-fg-color: #1B1A28;
  --accent-color: #FFD23F;
  --window-bg-color: #1B1A28;
  --window-fg-color: #ECEAF5;
  --view-bg-color: #1B1A28;
  --view-fg-color: #ECEAF5;
  --headerbar-bg-color: #222133;
  --headerbar-fg-color: #ECEAF5;
  --headerbar-backdrop-color: #222133;
  --card-bg-color: #262438;
  --card-fg-color: #ECEAF5;
  --popover-bg-color: #262438;
  --popover-fg-color: #ECEAF5;
  --dialog-bg-color: #222133;
  --dialog-fg-color: #ECEAF5;
  --sidebar-bg-color: #222133;
  --destructive-bg-color: #D9544D;
  --success-color: #6FD99A;
  --warning-color: #FFD23F;
  --error-color: #F0736A;
}
window.fatman { font-family: "Fira Sans", "Cantarell", sans-serif; }
.library { padding: 24px 32px 32px 32px; }
.hero { border-radius: 14px; box-shadow: 0 12px 32px alpha(black, 0.45); }
.hero-scrim {
  background: linear-gradient(to top, alpha(#1B1A28, 0.92), alpha(#1B1A28, 0.5) 45%, alpha(#1B1A28, 0) 80%);
}
.hero-kicker { color: #7FCDEB; font-family: "Fira Mono", "Hack", monospace; font-size: 9.5pt; letter-spacing: 2px; }
.hero-title { color: #ECEAF5; font-size: 26pt; font-weight: 800; letter-spacing: -0.5px; }
.hero-sub { color: alpha(#ECEAF5, 0.8); font-size: 10.5pt; }
/* Le bouton de borne : un petit socle sous le jaune. */
.hero-play {
  border-radius: 999px; font-weight: 800; font-size: 12pt; padding: 10px 28px;
  box-shadow: 0 3px 0 #A88A1C;
}
.section-title { font-size: 13pt; font-weight: 800; margin-top: 28px; margin-bottom: 14px; }
.section-count {
  font-family: "Fira Mono", "Hack", monospace; font-size: 9.5pt; letter-spacing: 1px;
  color: #8E8BA8; margin-top: 28px; margin-bottom: 14px;
}
.game-grid > flowboxchild,
.game-grid > flowboxchild:hover,
.game-grid > flowboxchild:active,
.game-grid > flowboxchild:focus,
.game-grid > flowboxchild:selected {
  background: none;
  box-shadow: none;
  outline: none;
  padding: 0;
}
.game-grid > flowboxchild:focus-visible .game-card { outline: 2px solid var(--accent-color); outline-offset: 3px; }
.game-card {
  background: #262438;
  border-radius: 12px;
  padding: 0 0 12px 0;
  box-shadow: 0 1px 3px alpha(black, 0.3);
  transition: transform 160ms ease, box-shadow 160ms ease;
}
.game-card:hover {
  transform: translateY(-4px);
  box-shadow: 0 0 0 2px var(--accent-color), 0 10px 28px alpha(black, 0.5);
}
.cover { border-radius: 12px 12px 0 0; }
.cover-fallback { border-radius: 12px 12px 0 0; background: #33314A; }
.cover-fallback label { color: #ECEAF5; font-weight: 800; font-size: 15pt; }
.card-title { font-weight: 700; font-size: 10.5pt; }
.card-sub { font-size: 9pt; color: #8E8BA8; }
.badge {
  background: alpha(#14122B, 0.85); color: #ECEAF5;
  border-radius: 999px; padding: 4px 10px; font-size: 9pt; font-weight: 700;
}
.badge.warn { background: alpha(#C9861A, 0.95); color: #1B1A28; }
.badge.live { background: alpha(#2E9E68, 0.95); }
.badge.error { background: alpha(#C8423C, 0.95); }
.card-menu { min-width: 24px; min-height: 24px; padding: 0; }
.play-btn { border-radius: 999px; font-weight: 700; }
.card-play { background: #33314A; }
.card-play:hover { background: var(--accent-bg-color); color: var(--accent-fg-color); }
.window-btn { background: #33314A; font-weight: 600; }
/* La barre d'installation : le rose de la casquette du FatMan. */
progressbar > trough > progress { background-color: #E8578F; border-radius: 0; }
progressbar > trough { background-color: #3A3852; border-radius: 0; }
""".encode()

CARD_W, CARD_H = 200, 300


def _hero_texture(g: library.Game, scale: int = 1):
    """Grande illustration Steam ; à défaut la jaquette floutée (Pillow) ; sinon rien."""
    if g.hero.exists():
        try:
            return Gdk.Texture.new_from_filename(str(g.hero))
        except GLib.Error:
            pass
    if not g.cover.exists():
        return None
    try:
        import io
        from PIL import Image, ImageFilter
        im = Image.open(g.cover).convert("RGB")
        w = 1280
        h = round(w * im.height / im.width)
        im = im.resize((w, h)).crop((0, h // 4, w, h // 4 + 420)).filter(ImageFilter.GaussianBlur(28))
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return Gdk.Texture.new_from_bytes(GLib.Bytes.new(buf.getvalue()))
    except Exception:  # Pillow absent ou image illisible : pas de bandeau
        return None


def _cover_texture(path: Path, scale: int = 1):
    """Jaquette recadrée et réduite à la taille exacte de la carte (sinon elle étire la grille)."""
    try:
        pb = GdkPixbuf.Pixbuf.new_from_file(str(path))
    except GLib.Error:
        return None
    w, h = CARD_W * scale, CARD_H * scale
    k = max(w / pb.get_width(), h / pb.get_height())
    sw, sh = max(w, round(pb.get_width() * k)), max(h, round(pb.get_height() * k))
    pb = pb.scale_simple(sw, sh, GdkPixbuf.InterpType.BILINEAR)
    pb = pb.new_subpixbuf((sw - w) // 2, (sh - h) // 2, w, h)
    return Gdk.Texture.new_for_pixbuf(pb)


class _CoverArt(Gtk.Widget):
    """Jaquette à la taille exacte de la carte. Un Gtk.Picture annonce la taille de son image comme
    largeur naturelle : en double résolution (écran HiDPI), chaque carte prenait 400 px dans la grille."""

    def __init__(self, texture):
        super().__init__()
        self.texture = texture

    def do_measure(self, orientation, for_size):
        n = CARD_W if orientation == Gtk.Orientation.HORIZONTAL else CARD_H
        return n, n, -1, -1

    def do_snapshot(self, snapshot):
        self.texture.snapshot(snapshot, self.get_width(), self.get_height())


def _steam_done_text(games, updating) -> str:
    """Message après passage dans Steam ; `updating` : slugs déjà dans Steam avant (mise à jour)."""
    ups = sum(g.slug in updating for g in games)
    if len(games) == 1:
        return (f"{games[0].name} mis à jour dans Steam." if ups else f"{games[0].name} ajouté à Steam.")
    if ups == len(games):
        return f"{len(games)} jeux mis à jour dans Steam."
    return f"{len(games)} jeux ajoutés à Steam." if not ups else f"{len(games)} jeux ajoutés ou mis à jour dans Steam."


def _steam_offer_text(games, updating) -> str:
    ups = sum(g.slug in updating for g in games)
    if len(games) == 1:
        return (f"{games[0].name} sera mis à jour dans Steam à sa fermeture." if ups
                else f"{games[0].name} sera ajouté à Steam à sa fermeture.")
    if ups == len(games):
        return f"{len(games)} jeux seront mis à jour dans Steam à sa fermeture."
    return (f"{len(games)} jeux seront ajoutés à Steam à sa fermeture." if not ups
            else f"{len(games)} jeux seront ajoutés ou mis à jour dans Steam à sa fermeture.")


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=APP_NAME)
        self.set_default_size(1100, 760)
        self.add_css_class("fatman")
        self.queue_pos: dict[str, int] = {}       # slug -> rang dans la file (recalculé à chaque refresh)
        self.installing: dict[str, object] = {}   # slug -> Popen de l'installateur
        self.running: set[str] = set()            # jeux lancés (par l'appli ou le menu K)
        self.progress: dict[str, tuple] = {}      # slug -> (barre, étiquette, octets, instant)
        self.stall: dict[str, tuple] = {}         # slug -> (octets, écrits à, actif à, activité)
        self.to_window: set[str] = set()          # installations auto arrêtées pour repartir avec la fenêtre
        self.busy: set[str] = set()               # désinstallation / recherche en cours
        self.fetching = False
        self.fresh: set[str] = set()              # installés à l'instant : proposer de supprimer l'installateur
        self.steam_syncing = False                # une écriture dans Steam est en cours
        self.steam_updates: set[str] = set()      # jeux en attente qui sont déjà dans Steam (mise à jour)
        self.steam_was_running = steam.is_running()
        self.steam_toast = None                   # toast « Redémarrer Steam » affiché

        css = Gtk.CssProvider()
        css.load_from_data(CSS, -1)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.detail_slug: str | None = None       # jeu dont la page de détail est affichée
        self.detail_page = None
        self.toasts = Adw.ToastOverlay()
        view = Adw.ToolbarView()
        header = Adw.HeaderBar()
        add = Gtk.Button()
        add.set_child(Adw.ButtonContent(icon_name="list-add-symbolic", label="Installer un jeu"))
        add.add_css_class("suggested-action")
        add.connect("clicked", self._pick_installer)
        header.pack_start(add)
        self.search = Gtk.SearchEntry(placeholder_text="Rechercher un jeu", width_chars=28)
        self.search.connect("search-changed", self._on_search)
        self.search.connect("stop-search", lambda e: e.set_text(""))
        header.set_title_widget(self.search)
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Actualiser")
        refresh.connect("clicked", lambda *_: self.refresh())
        header.pack_end(refresh)
        main_menu = Gio.Menu()
        prefs_section = Gio.Menu()
        prefs_section.append("Statistiques", "win.stats")
        prefs_section.append("Préférences", "win.preferences")
        main_menu.append_section(None, prefs_section)
        steam_section = Gio.Menu()
        steam_section.append("Mettre à jour tous les jeux dans Steam", "win.steam-update-all")
        main_menu.append_section(None, steam_section)
        header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=main_menu,
                                       tooltip_text="Menu"))
        view.add_top_bar(header)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.empty = Adw.StatusPage(
            icon_name="applications-games-symbolic",
            title="Aucun jeu installé",
            description="Glisse un setup.exe dans cette fenêtre,\nou clique sur « Installer un jeu ».",
        )
        self.stack.add_named(self.empty, "empty")
        self.grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                                activate_on_single_click=False,
                                valign=Gtk.Align.START, halign=Gtk.Align.START, column_spacing=24, row_spacing=26,
                                min_children_per_line=2, max_children_per_line=12)
        self.grid.add_css_class("game-grid")
        self.grid.connect("child-activated", lambda _g, child: self.show_detail(child.game_slug))
        self.grid.set_filter_func(self._filter)
        # Bandeau « Reprendre » (dernier jeu lancé), puis toute la bibliothèque.
        self.hero_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.section = Gtk.Box(spacing=10)
        self.section.append(Gtk.Label(label="Bibliothèque", xalign=0, css_classes=["section-title"]))
        self.count = Gtk.Label(xalign=0, css_classes=["section-count"])
        self.section.append(self.count)
        cfg = config.load()
        self.sort_key = cfg["sort"] if cfg["sort"] in library.SORTS else "recent"
        self.filter_key = cfg["filter"] if cfg["filter"] in library.FILTERS else "all"
        self.section.append(Gtk.MenuButton(icon_name="view-sort-descending-symbolic", menu_model=self._sort_menu(),
                                           tooltip_text="Trier et filtrer", css_classes=["flat"]))
        lib = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["library"])
        lib.append(self.hero_slot)
        # « À installer » : installateurs complets repérés dans le dossier surveillé.
        self.todo_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        self.todo_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_bottom=18, visible=False)
        self.todo_box.append(Gtk.Label(label="À installer", xalign=0, css_classes=["section-title"]))
        self.todo_box.append(self.todo_list)
        lib.append(self.todo_box)
        lib.append(self.section)
        lib.append(self.grid)
        self.disk_label = Gtk.Label(xalign=0, margin_top=18, css_classes=["section-count"])
        lib.append(self.disk_label)
        self.stack.add_named(Gtk.ScrolledWindow(child=Adw.Clamp(child=lib, maximum_size=1280,
                                                                tightening_threshold=1280),
                                                vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER), "list")
        view.set_content(self.stack)
        self.nav = Adw.NavigationView()
        self.nav.add(Adw.NavigationPage(title=APP_NAME, tag="library", child=view))
        # Taper au clavier sur la bibliothèque remplit la recherche.
        self.search.set_key_capture_widget(view)
        self.nav.connect("popped", self._on_popped)
        self.toasts.set_child(self.nav)
        self.set_content(self.toasts)

        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", self._on_drop)
        self.add_controller(drop)

        for name, cb in [
            ("play", self._play), ("change-exe", self._change_exe), ("open-dir", self._open_dir),
            ("install-log", self._install_log), ("run-log", self._run_log),
            ("stop", self._stop), ("uninstall", self._uninstall),
            ("delete-repack", self._delete_repack), ("settings", self._settings),
            ("steam", self._steam_toggle), ("steam-update", self._steam_update),
            ("steam-cancel", self._steam_cancel), ("retry-install", self._retry_install),
            ("install-window", self._switch_to_window),
            ("queue-first", self._queue_first), ("queue-remove", self._queue_remove), ("backup", self._backup), ("restore", self._restore),
            ("details", self.show_detail), ("cover-picker", self._cover_picker),
        ]:
            act = Gio.SimpleAction.new(name, GLib.VariantType.new("s"))
            act.connect("activate", lambda a, p, cb=cb: cb(p.get_string()))
            self.add_action(act)

        update_all = Gio.SimpleAction.new("steam-update-all", None)
        update_all.connect("activate", lambda *_: self._steam_update_all())
        self.add_action(update_all)
        prefs = Gio.SimpleAction.new("preferences", None)
        prefs.connect("activate", lambda *_: preferences.present(self))
        self.add_action(prefs)
        stats_act = Gio.SimpleAction.new("stats", None)
        stats_act.connect("activate", lambda *_: self.show_stats())
        self.add_action(stats_act)

        for name, value, cb in [("sort", self.sort_key, self._set_sort), ("filter", self.filter_key, self._set_filter)]:
            act = Gio.SimpleAction.new_stateful(name, GLib.VariantType.new("s"), GLib.Variant("s", value))
            act.connect("activate", lambda a, p, cb=cb: cb(a, p.get_string()))
            self.add_action(act)
        for name, cb in [("search", self._focus_search), ("install", self._pick_installer),
                         ("refresh", self.refresh)]:
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", lambda a, p, cb=cb: cb())
            self.add_action(act)

        self._last_minute = int(time.time() // 60)
        GLib.timeout_add_seconds(3, self._poll_running)
        GLib.timeout_add_seconds(2, self._poll_progress)
        self.watcher = watch.Watcher()
        self._watch_busy = False
        self._watch_again = False
        self._todo_hidden: set[str] = set()
        GLib.timeout_add_seconds(30, self._watch_tick)
        self.watch_now()
        self.refresh()
        self._start_next()  # file d'installation d'une session précédente
        self._steam_sync(prompt=True)  # file d'attente d'une session précédente, Steam peut être ouvert

    # ---------------------------------------------------------------- dossier surveillé

    def _watch_tick(self) -> bool:
        self.watch_now()
        return True

    def watch_now(self) -> None:
        """Lance tout de suite un passage sur le dossier surveillé (dans un fil)."""
        wd = config.load().get("watch_dir", "")
        if not wd:
            self._show_todo([])
            return
        if self._watch_busy:
            self._watch_again = True  # le dossier a peut-être changé : on refera un passage
            return
        self._watch_busy = True
        watcher, root = self.watcher, config.games_dir()

        def work():
            rows = []
            try:
                if Path(wd).is_dir():
                    used = set()
                    for g in library.all_games(root):
                        if g.installer:
                            used.add(str(Path(g.installer).resolve()))
                    rows = [(p, guess_name(p), human_size(disk.installer_size(p)), watcher.notified(p))
                            for p in watcher.scan(Path(wd), used)]
            except Exception:  # un dossier illisible ne doit pas casser la fenêtre
                rows = []
            GLib.idle_add(self._watch_done, wd, rows)

        threading.Thread(target=work, daemon=True).start()

    def _watch_done(self, wd: str, rows: list) -> bool:
        self._watch_busy = False
        if config.load().get("watch_dir", "") != wd or self._watch_again:
            # Résultat périmé (dossier changé ou désactivé) : on le jette et on repart si besoin.
            self._watch_again = False
            if config.load().get("watch_dir", ""):
                self.watch_now()
            return False
        self._show_todo([r[:3] for r in rows])
        for path, name, _size, was_notified in rows:
            if not was_notified:
                desktop.notify(f"Prêt à installer : {name}", "Ouvre FatMan Games pour l'installer.")
                self.watcher.mark_notified(path)
        return False

    def _show_todo(self, rows: list) -> None:
        while (c := self.todo_list.get_first_child()):
            self.todo_list.remove(c)
        rows = [r for r in rows if str(r[0].resolve()) not in self._todo_hidden]
        for path, name, size in rows:
            row = Adw.ActionRow(title=GLib.markup_escape_text(name),
                                subtitle=GLib.markup_escape_text(f"{size} · {path.parent}"))
            ignore = Gtk.Button(label="Ignorer", valign=Gtk.Align.CENTER)
            install = Gtk.Button(label="Installer", valign=Gtk.Align.CENTER, css_classes=["suggested-action"])
            ignore.connect("clicked", self._todo_ignore, path, row)
            install.connect("clicked", self._todo_install, path, row)
            row.add_suffix(ignore)
            row.add_suffix(install)
            self.todo_list.append(row)
        self.todo_box.set_visible(bool(rows))

    def _todo_install(self, _btn, path: Path, row) -> None:
        # La ligne disparaît tout de suite et reste cachée pendant la fenêtre d'installation :
        # un second clic ou un passage du fil ne doit pas lancer deux fois le même installateur.
        key = str(path.resolve())
        self._todo_hidden.add(key)
        self.todo_list.remove(row)
        self.todo_box.set_visible(self.todo_list.get_first_child() is not None)

        def after():
            self._todo_hidden.discard(key)
            self.watch_now()  # installé : il est « utilisé » ; annulé : la ligne revient
        self.start_install(path, then=after)

    def _todo_ignore(self, _btn, path: Path, row) -> None:
        self.watcher.ignore(path)
        self.todo_list.remove(row)
        self.todo_box.set_visible(self.todo_list.get_first_child() is not None)

    # ---------------------------------------------------------------- liste

    def toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=5))

    def _focus_search(self) -> None:
        self.nav.pop_to_tag("library")
        self.search.grab_focus()

    def _sort_menu(self) -> Gio.Menu:
        menu = Gio.Menu()
        for title, action, options in [("Trier par", "win.sort", library.SORTS),
                                       ("Afficher", "win.filter", library.FILTERS)]:
            section = Gio.Menu()
            for key, label in options.items():
                item = Gio.MenuItem.new(label, None)
                item.set_action_and_target_value(action, GLib.Variant("s", key))
                section.append_item(item)
            menu.append_section(title, section)
        return menu

    def _set_sort(self, action, key: str) -> None:
        action.set_state(GLib.Variant("s", key))
        self.sort_key = key
        config.set_value("sort", key)
        self.refresh()

    def _set_filter(self, action, key: str) -> None:
        action.set_state(GLib.Variant("s", key))
        self.filter_key = key
        config.set_value("filter", key)
        self.refresh()

    def _filter(self, child) -> bool:
        """Recherche et filtre d'affichage, combinés."""
        q = self.search.get_text().strip().lower()
        if q and q not in getattr(child, "game_name", "").lower():
            return False
        game = getattr(child, "game", None)
        return game is None or library.matches(game, self.filter_key)

    def _on_card_key(self, _ctl, keyval, _keycode, _state, child) -> bool:
        """Entrée : jouer (si le jeu est prêt et arrêté), sinon sa page. Espace : sa page."""
        if self.get_focus() is not child:  # Entrée/Espace sur un bouton de la carte : on ne touche à rien
            return False
        slug = child.game_slug
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if child.game.status == library.READY and slug not in self.running:
                self.activate_action("win.play", GLib.Variant("s", slug))
            else:
                self.show_detail(slug)
            return True
        if keyval == Gdk.KEY_space:
            self.show_detail(slug)
            return True
        return False

    def refresh(self) -> None:
        self.grid.remove_all()
        root = config.games_dir()
        if not root.parent.exists():
            self.empty.set_title("Disque des jeux introuvable")
            self.empty.set_description(f"{root.parent} n'est pas monté.")
            self.stack.set_visible_child_name("empty")
            if self.detail_slug:
                self.nav.pop_to_tag("library")
            return
        games = library.sort_games(library.all_games(root), self.sort_key)
        self.queue_pos = {x.slug: i for i, x in enumerate(installqueue.waiting(root), 1)}
        for g in games:
            child = Gtk.FlowBoxChild(child=self._card(g))
            child.game_name = g.name
            child.game_slug = g.slug
            child.game = g
            keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
            keys.connect("key-pressed", self._on_card_key, child)
            child.add_controller(keys)
            self.grid.append(child)
        # Largeur naturelle = autant de cartes que de jeux : la grille reste serrée.
        self.grid.set_max_children_per_line(max(2, min(12, len(games))))
        self._update_count()
        self._update_disk_footer(games)
        self._show_hero(games)
        self.stack.set_visible_child_name("list" if games else "empty")
        self._fetch_covers([g for g in games if (not g.cover_checked and not g.cover.exists())
                            or (not g.hero_checked and g.steam_appid)])
        self._refresh_detail()

    # --------------------------------------------------------------- détail

    def show_detail(self, slug: str) -> None:
        g = library.get(slug)
        if not g or self.detail_slug == slug:
            return
        self.detail_slug = slug
        self.detail_page = detail.build(self, g)
        self.nav.push(self.detail_page)
        self._measure_disk(slug)

    def _update_disk_footer(self, games: list[library.Game]) -> None:
        """Pied de bibliothèque : espace pris par les jeux et espace libre (lecture rapide)."""
        self.disk_label.set_label(disk.footer(games, disk.free_space(config.games_dir())))

    def _measure_disk(self, slug: str) -> None:
        """Mesure le dossier du jeu dans un fil, puis remet à jour sa page et le pied de page."""
        def work():
            fresh = library.get(slug)  # copie à part : jamais l'objet partagé avec le fil principal
            if not fresh:
                return
            try:
                size = repack.size([fresh.dir])
            except OSError:
                return
            GLib.idle_add(done, fresh, size)

        def done(fresh, size):
            # Écriture sur le fil principal : pas de game.json ressuscité dans un dossier en cours
            # de désinstallation (ou déjà supprimé).
            if slug not in self.busy and fresh.dir.is_dir():
                library.update_fields(fresh, disk_size=size)
            self._refresh_detail()
            self._update_disk_footer(library.all_games(config.games_dir()))
            return False
        threading.Thread(target=work, daemon=True).start()

    def show_stats(self) -> None:
        """Pousse la page Statistiques, sauf si elle est déjà affichée."""
        page = self.nav.get_visible_page()
        if page and page.get_tag() == "stats":
            return
        self.nav.push(stats_page.build(self))

    def _on_popped(self, _nav, page) -> None:
        if page.get_tag() == "stats":
            return
        self.detail_slug = None
        self.detail_page = None

    def _refresh_detail(self) -> None:
        """Remet à jour la page de détail affichée ; elle disparaît si le jeu n'existe plus."""
        if not self.detail_slug:
            return
        g = library.get(self.detail_slug)
        if g:
            detail.update(self, self.detail_page, g)
        else:
            self.nav.pop_to_tag("library")

    def _cover_picker(self, slug: str) -> None:
        cover_picker.present(self, slug)

    def _on_search(self, *_):
        self.grid.invalidate_filter()
        q = self.search.get_text().strip().lower()
        self.hero_slot.set_visible(not q and self.hero_slot.get_first_child() is not None)
        self._update_count()

    def _update_count(self) -> None:
        q = self.search.get_text().strip()
        n = 0
        child = self.grid.get_first_child()
        while child:
            n += self._filter(child)
            child = child.get_next_sibling()
        if q:
            self.count.set_label("aucun résultat" if n == 0 else f"{n} résultat" + ("s" if n > 1 else ""))
        elif n == 0 and self.filter_key != "all":
            self.count.set_label("aucun jeu")
        else:
            self.count.set_label(f"{n} jeu" + ("x" if n > 1 else ""))

    def _hero_game(self, games):
        ready = [g for g in games if g.status == library.READY]
        played = [g for g in ready if g.last_played]
        if played:
            return max(played, key=lambda g: g.last_played), "Reprendre"
        if ready:
            return max(ready, key=lambda g: g.installed_at), "Prêt à jouer"
        return None, ""

    def _show_hero(self, games) -> None:
        while (c := self.hero_slot.get_first_child()):
            self.hero_slot.remove(c)
        g, kicker = self._hero_game(games)
        tex = _hero_texture(g, self.get_scale_factor()) if g else None
        self.hero_slot.set_visible(bool(tex) and not self.search.get_text().strip())
        if not tex:
            return
        pic = Gtk.Picture(paintable=tex, can_shrink=True, content_fit=Gtk.ContentFit.COVER, height_request=260)
        overlay = Gtk.Overlay(child=pic, css_classes=["hero"], overflow=Gtk.Overflow.HIDDEN)
        overlay.add_overlay(Gtk.Box(css_classes=["hero-scrim"]))
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.END,
                       halign=Gtk.Align.START, margin_start=32, margin_bottom=28, margin_end=32)
        running = g.slug in self.running
        info.append(Gtk.Label(label="En cours de jeu" if running else kicker, xalign=0,
                              css_classes=["hero-kicker"]))
        info.append(Gtk.Label(label=g.name, xalign=0, wrap=True, css_classes=["hero-title"]))
        facts = []
        if g.last_played:
            facts.append(f"Dernière partie {timefmt.since(g.last_played)}")
        if g.playtime >= 60:
            facts.append(f"{timefmt.duration(g.playtime)} de jeu au total")
        if facts:
            info.append(Gtk.Label(label=", ".join(facts) if len(facts) == 1
                                  else f"{facts[0]}, {facts[1][0].lower()}{facts[1][1:]}",
                                  xalign=0, css_classes=["hero-sub"]))
        target = GLib.Variant("s", g.slug)
        btn = Gtk.Button(action_name="win.stop" if running else "win.play", action_target=target,
                         halign=Gtk.Align.START, margin_top=14)
        btn.set_child(Adw.ButtonContent(label="Arrêter" if running else "Jouer",
                                        icon_name="media-playback-stop-symbolic" if running
                                        else "media-playback-start-symbolic"))
        btn.add_css_class("destructive-action" if running else "suggested-action")
        btn.add_css_class("hero-play")
        info.append(btn)
        overlay.add_overlay(info)
        self.hero_slot.append(overlay)

    def _fetch_covers(self, todo) -> None:
        if not todo or self.fetching:
            return
        self.fetching = True

        def work():
            got = 0
            for old in todo:
                g = library.get(old.slug)  # version à jour : un choix de jaquette a pu avoir lieu entre-temps
                if g is None:
                    continue
                if not g.cover_checked and not g.cover.exists():
                    got += covers.fetch(g)
                if not g.hero_checked and g.steam_appid:
                    got += covers.fetch_hero(g)
            GLib.idle_add(done, got)

        def done(got):
            self.fetching = False
            if got:
                self.refresh()
            return False
        threading.Thread(target=work, daemon=True).start()

    def _cover(self, g: library.Game) -> Gtk.Widget:
        tex = _cover_texture(g.cover, self.get_scale_factor()) if g.cover.exists() else None
        if tex:
            pic = _CoverArt(tex)
            pic.add_css_class("cover")
            return pic
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14,
                      valign=Gtk.Align.FILL, halign=Gtk.Align.FILL)
        box.add_css_class("cover-fallback")
        box.set_size_request(CARD_W, CARD_H)
        img = (Gtk.Image.new_from_file(str(g.icon)) if g.icon.exists()
               else Gtk.Image.new_from_icon_name("applications-games-symbolic"))
        img.set_pixel_size(96)
        img.set_vexpand(True)
        img.set_valign(Gtk.Align.END)
        box.append(img)
        lbl = Gtk.Label(label=g.name, wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=12,
                        vexpand=True, valign=Gtk.Align.START, margin_start=12, margin_end=12)
        box.append(lbl)
        return box

    def _card(self, g: library.Game) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, width_request=CARD_W,
                       halign=Gtk.Align.CENTER, valign=Gtk.Align.START)
        card.add_css_class("game-card")
        card.set_overflow(Gtk.Overflow.HIDDEN)

        overlay = Gtk.Overlay(child=self._cover(g))
        card.append(overlay)

        def badge(text, kind=None, spinner=False):
            # En bas de la jaquette : le haut porte souvent le logo du jeu.
            b = Gtk.Box(spacing=6, halign=Gtk.Align.START, valign=Gtk.Align.END,
                        margin_bottom=10, margin_start=10)
            b.add_css_class("badge")
            if kind:
                b.add_css_class(kind)
            if spinner:
                b.append(Adw.Spinner())
            b.append(Gtk.Label(label=text))
            overlay.add_overlay(b)

        target = GLib.Variant("s", g.slug)
        menu = Gio.Menu()
        waiting = g.status == library.READY and g.steam_pending
        if waiting:
            steam_entries = [("Annuler la mise à jour dans Steam" if g.steam_shortcut
                              else "Annuler l'ajout à Steam", "steam-cancel")]
        elif g.steam_shortcut:
            steam_entries = [("Mettre à jour dans Steam", "steam-update"), ("Retirer de Steam", "steam")]
        else:
            steam_entries = [("Ajouter à Steam", "steam")]
        sections = [
            [("Réglages…", "settings"), *steam_entries],
            [("Ouvrir le dossier", "open-dir")],
            [("Désinstaller…", "uninstall")],
        ]
        if g.status == library.QUEUED:
            sections = [[("Installer maintenant", "queue-first"), ("Retirer de la file", "queue-remove")]]
        for entries in sections:
            sec = Gio.Menu()
            for label, action in entries:
                item = Gio.MenuItem.new(label, None)
                item.set_action_and_target_value(f"win.{action}", target)
                sec.append_item(item)
            menu.append_section(None, sec)
        # Le menu va à côté du nom, sous la jaquette, pour ne rien cacher de l'image.
        mb = Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=menu, valign=Gtk.Align.CENTER,
                            tooltip_text="Plus d'actions")
        mb.add_css_class("flat")
        mb.add_css_class("circular")
        mb.add_css_class("card-menu")

        title = Gtk.Label(label=g.name, xalign=0, ellipsize=3, tooltip_text=g.name,
                          max_width_chars=1, hexpand=True, wrap=True, lines=2,
                          wrap_mode=Pango.WrapMode.WORD_CHAR)
        title.add_css_class("card-title")
        head = Gtk.Box(spacing=2, margin_start=12, margin_end=6, margin_top=4)
        head.append(title)
        head.append(mb)
        card.append(head)
        # Ligne d'état : petite horloge (visible seulement si le jeu a du temps de jeu) + libellé.
        clock = Gtk.Image(icon_name="preferences-system-time-symbolic", pixel_size=16, visible=False)
        clock.add_css_class("card-sub")
        sub = Gtk.Label(xalign=0, ellipsize=3, hexpand=True, max_width_chars=1)
        sub.add_css_class("card-sub")
        subrow = Gtk.Box(spacing=5, margin_start=14, margin_end=14)
        subrow.append(clock)
        subrow.append(sub)
        card.append(subrow)

        def button(label, action, css="suggested-action", icon=None):
            b = Gtk.Button(action_name=f"win.{action}", action_target=target,
                           margin_start=12, margin_end=12, margin_top=4)
            b.set_child(Adw.ButtonContent(label=label, icon_name=icon or "", can_shrink=True))
            b.add_css_class(css)
            b.add_css_class("play-btn")
            card.append(b)

        if g.slug in self.busy:
            badge("Patiente…", spinner=True)
            sub.set_label("Opération en cours")
        elif g.status == library.INSTALLING and g.slug in self.installing:
            badge("Installation", spinner=True)
            sub.set_label("Installation automatique…" if g.install_mode == "auto"
                          else "Suis l'installateur Windows")
            bar = Gtk.ProgressBar(margin_start=14, margin_end=14, margin_top=2, pulse_step=0.08)
            card.append(bar)
            old = self.progress.get(g.slug)
            self.progress[g.slug] = (bar, sub, old[2] if old else 0, old[3] if old else time.time())
            if old and old[2]:
                sub.set_label(f"{human_size(old[2])} écrits")
            if g.install_mode == "auto" and g.slug not in self.to_window:
                # Sans attendre l'échec : si ça a l'air de bloquer, on bascule tout de suite.
                button("Passer en mode fenêtre", "install-window", css="window-btn",
                       icon="window-new-symbolic")
        elif g.status == library.QUEUED:
            badge("En attente")
            sub.set_label(installqueue.position_label(self.queue_pos.get(g.slug, 0)))
        elif g.status == library.FAILED:
            badge("Échec", "error")
            sub.set_label(g.fail_reason or "Installation automatique échouée")
            sub.set_tooltip_text("Voir « Journal d'installation » dans la page du jeu")
            button("Réessayer avec la fenêtre", "retry-install", icon="view-refresh-symbolic")
        elif g.status in (library.INSTALLING, library.NEEDS_EXE):
            badge("À configurer", "warn")
            sub.set_label("Installation interrompue" if g.status == library.INSTALLING
                          else "Choisis le fichier du jeu")
            button("Choisir le .exe", "change-exe", icon="document-open-symbolic")
        elif g.slug in self.running:
            badge("En cours", "live")
            sub.set_label(timefmt.session_line(g.last_played, g.playtime))
            button("Arrêter", "stop", "destructive-action", icon="media-playback-stop-symbolic")
        else:
            if waiting:
                badge("Mise à jour Steam en attente" if g.steam_shortcut else "En attente de Steam", "warn")
            sub.set_label(timefmt.card_line(g.playtime, g.last_played))
            clock.set_visible(g.playtime >= 60)
            tip = f"Installé le {_date(g.installed_at)}"
            subrow.set_tooltip_text(f"{tip} · {human_size(g.disk_size)}" if g.disk_size else tip)
            # Bouton neutre : l'accent bleu est réservé au bandeau et aux actions à faire.
            button("Jouer", "play", css="card-play", icon="media-playback-start-symbolic")

        # Clic sur la jaquette = page de détail
        click = Gtk.GestureClick()
        click.connect("released", lambda gst, n, x, y: n == 1 and self.show_detail(g.slug))
        overlay.add_controller(click)
        return card

    # ---------------------------------------------------------- installation

    def _on_drop(self, _target, value, _x, _y):
        exes = [Path(f.get_path()) for f in value.get_files()
                if f.get_path() and f.get_path().lower().endswith(".exe")]
        if not exes:
            self.toast("Dépose un fichier .exe (le setup.exe du jeu).")
            return False
        self.start_installs(exes)
        return True

    def _pick_installer(self, *_):
        dlg = Gtk.FileDialog(title="Choisis le setup.exe")
        f = Gtk.FileFilter(name="Installateurs Windows (*.exe)")
        f.add_suffix("exe")
        f.add_suffix("EXE")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(f)
        dlg.set_filters(filters)
        dlg.set_initial_folder(Gio.File.new_for_path(str(Path.home() / "Téléchargements"))
                               if (Path.home() / "Téléchargements").is_dir() else None)

        def done(d, res):
            try:
                file = d.open_finish(res)
            except GLib.Error:
                return
            if file and file.get_path():
                self.start_install(Path(file.get_path()))
        dlg.open(self, None, done)

    def start_installs(self, paths: list[Path]) -> None:
        """Ouvre les fenêtres « Installer un jeu » l'une après l'autre (la suivante après la réponse)."""
        if not paths:
            return
        first, rest = paths[0], paths[1:]
        try:
            self.start_install(first, then=lambda: self.start_installs(rest))
        except Exception as e:  # noqa: BLE001 : une fenêtre qui plante ne doit pas bloquer les suivantes
            self.toast(f"Impossible d'ouvrir l'installation de {first.name} : {e}")
            self.start_installs(rest)

    def start_install(self, installer: Path, then=None) -> None:
        """`then` est appelé après la réponse de la fenêtre, même sur « Annuler »."""
        if not installer.is_file():
            self.toast(f"Fichier introuvable : {installer}")
            if then:
                then()
            return
        cfg = config.load()
        kind = installer_kind(installer)
        entry = Gtk.Entry(text=guess_name(installer), activates_default=True)
        source = (installer.parent.name if installer.stem.lower() in {"setup", "install", "installer"}
                  else installer.name)
        dlg = Adw.AlertDialog(heading="Installer un jeu", body=f"{source}\n\nNom du jeu dans ta liste :")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.append(entry)
        opts = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        opts.add_css_class("boxed-list")
        auto = Adw.SwitchRow(title="Installation automatique")
        if kind:
            auto.set_active(bool(cfg.get("auto_install", True)))
            auto.set_subtitle("Aucune fenêtre Windows : options par défaut de l'installateur "
                              "(en général tout le jeu et ses DLC)")
        else:
            auto.set_active(False)
            auto.set_sensitive(False)
            auto.set_subtitle("Pas prise en charge par cet installateur : il va s'ouvrir")
        opts.append(auto)
        delete = Adw.SwitchRow(title="Supprimer l'installateur à la fin",
                               subtitle="Une fois le jeu prêt. Définitif, sans corbeille",
                               active=bool(cfg.get("delete_installer", False)))
        opts.append(delete)
        add_steam = Adw.SwitchRow(title="Ajouter à Steam",
                                  subtitle="Raccourci avec jaquette et illustrations, pour jouer depuis Steam",
                                  active=bool(cfg.get("auto_steam", True)))
        opts.append(add_steam)
        box.append(opts)
        hint = Gtk.Label(wrap=True, xalign=0)
        hint.add_css_class("dim-label")
        box.append(hint)

        def update_hint(*_):
            hint.set_label(
                "Tu recevras une notification quand le jeu sera prêt." if auto.get_active() else
                "L'installateur Windows va s'ouvrir. Garde le dossier qu'il propose "
                "(C:\\Games\\…) et coche ce que tu veux, puis attends la fin.")
        auto.connect("notify::active", update_hint)
        update_hint()
        self._space_widgets(box, installer)
        dlg.set_extra_child(box)
        dlg.add_response("cancel", "Annuler")
        dlg.add_response("install", "Installer")
        dlg.set_response_appearance("install", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("install")
        dlg.set_close_response("cancel")

        def on_response(_d, resp):
            try:
                self._install_answer(resp, entry, kind, auto, delete, add_steam, installer)
            finally:
                if then:
                    then()
        dlg.connect("response", on_response)
        dlg.present(self)

    def _install_answer(self, resp, entry, kind, auto, delete, add_steam, installer: Path) -> None:
        """Réponse de la fenêtre « Installer un jeu » : crée le jeu, puis l'installe ou le met en file."""
        name = entry.get_text().strip()
        if resp != "install" or not name:
            return
        cfg = config.load()
        if kind:
            cfg["auto_install"] = auto.get_active()
        cfg["delete_installer"] = delete.get_active()
        cfg["auto_steam"] = add_steam.get_active()
        try:
            config.save(cfg)
        except OSError:
            pass
        try:
            g = library.create(name, str(installer))
        except OSError as e:
            self.toast(f"Impossible de créer le dossier du jeu : {e}")
            return
        g.delete_installer = delete.get_active()
        g.auto_steam = add_steam.get_active()
        g.save()
        self._run_or_queue(g, installer, auto.get_active())

    def _run_or_queue(self, g: library.Game, installer: Path, silent: bool) -> None:
        """Un seul installateur à la fois : si un autre tourne ou attend, le jeu va dans la file."""
        root = g.dir.parent
        if self.installing or installqueue.waiting(root):
            silent = silent and bool(installer_kind(installer))
            installqueue.enqueue(g, silent)
            self.refresh()
            pos = installqueue.position(root, g.slug)
            self.toast(f"{g.name} : {installqueue.ordinal(pos)} dans la file d'installation")
            # La file peut être non vide sans rien qui tourne (reprise interrompue) : on la relance.
            self._start_next()
        else:
            self._run_installer(g, installer, silent)

    def _start_next(self) -> None:
        """Lance le prochain installateur de la file, s'il n'y en a plus un qui tourne.

        Une boucle, jamais de récursion : chaque jeu n'est essayé qu'une fois par appel."""
        if self.installing:
            return
        root = config.games_dir()
        tried: set[str] = set()
        changed = False
        while not self.installing:
            skipped: list[library.Game] = []
            g = installqueue.take_next(root, skipped)
            for x in skipped:
                changed = True
                self.toast(f"{x.name} : {installqueue.NOT_FOUND.lower()}, retiré de la file.")
            if g is None or g.slug in tried:
                break
            tried.add(g.slug)
            if not self._run_installer(g, Path(g.installer), g.install_mode == "auto"):
                changed = True   # échec de démarrage : marqué en échec, on passe au suivant
        if changed:
            self.refresh()

    def _queue_first(self, slug: str) -> None:
        g = library.get(slug)
        if g and g.status == library.QUEUED:
            installqueue.promote(g, g.dir.parent)
            self.refresh()
            self._start_next()

    def _queue_remove(self, slug: str) -> None:
        g = library.get(slug)
        if not g or g.status != library.QUEUED:
            self.toast("Ce jeu n'est plus dans la file d'installation.")
            self.refresh()
            return
        shutil.rmtree(g.dir, ignore_errors=True)
        if self.detail_slug == slug:
            self.nav.pop_to_tag("library")
        self.toast(f"{g.name} : retiré de la file d'installation.")
        self.refresh()

    def _space_widgets(self, box: Gtk.Box, installer: Path) -> None:
        """Ajoute à `box` l'espace libre du disque des jeux, et un avertissement s'il risque d'être juste."""
        free_row = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        warn = Gtk.Label(xalign=0, wrap=True, visible=False, css_classes=["warning"])
        box.append(free_row)
        box.append(warn)

        def work():
            free = disk.free_space(config.games_dir())
            try:
                need = disk.installer_size(installer)
            except OSError:
                need = 0
            GLib.idle_add(show, free, need)

        def show(free, need):
            free_row.set_label(f"Espace libre sur le disque des jeux : {human_size(free)}")
            if disk.low_space(free, need):
                warn.set_label("Attention : l'installation peut demander jusqu'à 2,5 fois la taille de "
                               f"l'installateur (≈ {human_size(int(disk.LOW_FACTOR * need))}).")
                warn.set_visible(True)
            return False
        threading.Thread(target=work, daemon=True).start()

    def _run_installer(self, g: library.Game, installer: Path, silent: bool) -> bool:
        """Lance l'installateur. Renvoie False (jeu marqué en échec) s'il n'a pas pu démarrer."""
        silent = silent and bool(installer_kind(installer))
        g.install_mode = "auto" if silent else "window"
        g.status = library.INSTALLING
        g.fail_reason = ""
        try:
            g.save()
            proc = proton.start_installer(g, installer, silent)
        except (OSError, RuntimeError) as e:
            self.toast(f"Impossible de lancer l'installation : {e}")
            try:
                library.update_fields(g, status=library.FAILED, fail_reason="Impossible de lancer l'installateur")
            except OSError:
                pass
            self.refresh()
            return False
        self.installing[g.slug] = proc
        self.progress[g.slug] = (None, None, 0, time.time())
        self.stall[g.slug] = (0, time.time(), time.time(), None)
        self.refresh()
        first = "" if (g.prefix / "drive_c").is_dir() else " La première fois, Proton prépare l'environnement (une minute)."
        self.toast((f"Installation automatique de {g.name}, sans fenêtre." if silent
                    else f"Installation de {g.name} : l'installateur s'ouvre.") + first)
        self._watch_installer(g, installer, proc)
        return True

    def _watch_installer(self, g: library.Game, installer: Path, proc) -> None:

        muter = audio.Muter(g.slug, installer).start() if config.load().get("mute_installer", True) else None

        def wait():
            rc = proc.wait()
            proton.wait_wineserver(g)
            if muter:
                muter.stop()
            if g.slug in self.to_window:   # arrêtée pour repartir avec la fenêtre
                GLib.idle_add(self._installer_done, g.slug, rc, [])
                return
            removed = proton.clean_hosts(g)
            if removed:
                with open(g.install_log, "a") as log:
                    log.write(f"=== {removed} ligne(s) ajoutée(s) au hosts du préfixe par l'installateur : retirées\n")
            if proton.missing_vc_redists(g):
                GLib.idle_add(self.toast, f"{g.name} : installation des runtimes Visual C++…")
                notes = proton.install_vc_redists(g)
                with open(g.install_log, "a") as log:
                    log.writelines(f"=== {n}\n" for n in notes)
            cands = find_executables(g.prefix / "drive_c", g.name)
            GLib.idle_add(self._installer_done, g.slug, rc, cands)
        threading.Thread(target=wait, daemon=True).start()

    def _retry_install(self, slug: str) -> None:
        g = library.get(slug)
        if not g or slug in self.installing:
            return
        installer = Path(g.installer) if g.installer else None
        if not installer or not installer.is_file():
            self.toast("L'installateur n'est plus là : retélécharge-le, ou choisis le .exe à la main.")
            return
        if self.installing or installqueue.waiting(g.dir.parent):
            self._run_or_queue(g, installer, silent=False)
            return
        proton.kill_prefix(g)
        self._run_installer(g, installer, silent=False)

    def _switch_to_window(self, slug: str) -> None:
        """Arrête une installation automatique en cours et la relance avec la fenêtre Windows.

        Le fil qui attend l'installateur voit `to_window` et rend la main à `_installer_done`,
        qui relance au lieu de conclure : rien n'est marqué en échec entre les deux."""
        g = library.get(slug)
        if not g or slug not in self.installing or g.install_mode != "auto" or slug in self.to_window:
            return
        self.to_window.add(slug)
        with open(g.install_log, "a") as log:
            log.write("=== Installation automatique arrêtée à la demande : relance avec la fenêtre\n")
        threading.Thread(target=proton.kill_prefix, args=(g,), daemon=True).start()
        self.toast(f"{g.name} : arrêt de l'installation automatique, la fenêtre va s'ouvrir.")
        self.refresh()

    def _installer_done(self, slug, rc, cands):
        self.installing.pop(slug, None)
        if slug in self.to_window:
            self.to_window.discard(slug)
            self.progress.pop(slug, None)
            self.stall.pop(slug, None)
            g = library.get(slug)
            if g and g.installer and Path(g.installer).is_file():
                self._run_installer(g, Path(g.installer), silent=False)
                return False
            self.toast("L'installateur n'est plus là : retélécharge-le, ou choisis le .exe à la main.")
        try:
            self._finish_install(slug, rc, cands)
        finally:
            self._start_next()   # sur tous les chemins de sortie, le suivant de la file démarre
        return False

    def _finish_install(self, slug, rc, cands):
        self.progress.pop(slug, None)
        self.stall.pop(slug, None)
        g = library.get(slug)
        if not g:
            return False
        auto = g.install_mode == "auto"
        icon = str(g.icon) if g.icon.exists() else ""
        with open(g.install_log, "a") as log:
            log.write(f"=== Fin : code {rc}, {len(cands)} exécutable(s) trouvé(s)\n")
        if not cands:
            g.status = library.FAILED if auto else library.NEEDS_EXE
            g.save()
            self.refresh()
            desktop.notify(f"{g.name} : aucun jeu trouvé",
                           "L'installation automatique a échoué : réessaie avec la fenêtre."
                           if auto else "L'installation a peut-être été annulée.")
            self.toast(f"{g.name} : aucun jeu trouvé (code {rc}). Voir le journal d'installation.")
            return False
        g.status = library.NEEDS_EXE
        g.save()
        self.fresh.add(slug)
        best = obvious_exe(cands) if auto and rc == 0 else None
        if best:
            self.set_exe(g, best.path)
            desktop.notify(f"{g.name} est prêt", f"Installé automatiquement ({best.path.name}).",
                           str(g.icon) if g.icon.exists() else icon)
            return False
        desktop.notify(f"{g.name} : installation terminée", "Choisis le fichier du jeu pour finir.", icon)
        self.refresh()
        self._choose_exe_dialog(g, cands)
        return False

    # ------------------------------------------------------------ choix .exe

    def _change_exe(self, slug: str) -> None:
        g = library.get(slug)
        if not g:
            return
        self.busy.add(slug)
        self.refresh()

        def scan():
            cands = find_executables(g.prefix / "drive_c", g.name)
            GLib.idle_add(after, cands)

        def after(cands):
            self.busy.discard(slug)
            self.refresh()
            self._choose_exe_dialog(g, cands)
            return False
        threading.Thread(target=scan, daemon=True).start()

    def _choose_exe_dialog(self, g: library.Game, cands) -> None:
        dlg = Adw.AlertDialog(heading=f"Quel fichier lance « {g.name} » ?")
        dlg.set_body("Le plus probable est présélectionné." if cands
                     else "Aucun .exe évident trouvé. Choisis-le à la main.")
        listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        listbox.add_css_class("boxed-list")
        checks = []
        drive_c = g.prefix / "drive_c"
        for c in cands[:MAX_CANDIDATES]:
            check = Gtk.CheckButton(group=checks[0][0] if checks else None, valign=Gtk.Align.CENTER)
            try:
                where = "C:\\" + str(c.path.parent.relative_to(drive_c)).replace("/", "\\")
            except ValueError:
                where = str(c.path.parent)
            row = Adw.ActionRow(title=c.path.name, subtitle=f"{where} · {human_size(c.size)}",
                                use_markup=False, activatable_widget=check)
            row.add_prefix(check)
            listbox.append(row)
            checks.append((check, c.path))
        if checks:
            checks[0][0].set_active(True)
            scroller = Gtk.ScrolledWindow(child=listbox, min_content_height=min(70 * len(checks), 360),
                                          hscrollbar_policy=Gtk.PolicyType.NEVER)
            dlg.set_extra_child(scroller)
        dlg.add_response("later", "Plus tard")
        dlg.add_response("other", "Autre fichier…")
        if checks:
            dlg.add_response("ok", "Valider")
            dlg.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
            dlg.set_default_response("ok")
        dlg.set_close_response("later")

        def on_response(_d, resp):
            if resp == "ok":
                for check, path in checks:
                    if check.get_active():
                        self.set_exe(g, path)
            elif resp == "other":
                self._pick_exe_manually(g)
        dlg.connect("response", on_response)
        dlg.present(self)

    def _pick_exe_manually(self, g: library.Game) -> None:
        dlg = Gtk.FileDialog(title=f"Exécutable de {g.name}")
        start = g.prefix / "drive_c" / "Games"
        dlg.set_initial_folder(Gio.File.new_for_path(str(start if start.is_dir() else g.prefix / "drive_c")))
        f = Gtk.FileFilter(name="Programmes Windows (*.exe)")
        f.add_suffix("exe")
        f.add_suffix("EXE")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(f)
        dlg.set_filters(filters)

        def done(d, res):
            try:
                file = d.open_finish(res)
            except GLib.Error:
                return
            if file and file.get_path():
                self.set_exe(g, Path(file.get_path()))
        dlg.open(self, None, done)

    def set_exe(self, g: library.Game, path: Path) -> None:
        try:
            g.exe = str(path.relative_to(g.dir))
        except ValueError:
            g.exe = str(path)  # hors du dossier du jeu : chemin absolu
        g.status = library.READY
        g.save()
        desktop.extract_icon(path, g.icon)
        desktop.write_entry(g)
        self.refresh()
        self.toast(f"{g.name} est prêt : bouton « Jouer », ou cherche-le dans le menu K.")
        if g.auto_steam and not g.steam_shortcut:
            g.steam_pending = True
            g.auto_steam = False  # demande consommée, même si FatMan a été fermé entre-temps
            g.save()
            self.refresh()
            self._steam_sync(prompt=True)
        if g.slug in self.fresh:
            self.fresh.discard(g.slug)
            if g.delete_installer:
                self._delete_repack(g.slug, after_install=True)
        self._measure_disk(g.slug)

    # ------------------------------------------------------- installateur

    def _delete_repack(self, slug: str, after_install: bool = False) -> None:
        g = library.get(slug)
        if not g:
            return
        if slug in self.installing:
            self.toast("L'installation est en cours : l'installateur est encore utilisé.")
            return
        paths = repack.targets(g.installer) if g.installer else []
        if not paths:
            if not after_install:
                self.toast("Installateur introuvable : déjà supprimé ou déplacé.")
            return
        total = repack.size(paths)
        what = (f"Le dossier :\n{paths[0]}" if len(paths) == 1 and paths[0].is_dir()
                else "Les fichiers :\n" + "\n".join(p.name for p in paths[:6])
                + ("\n…" if len(paths) > 6 else "") + f"\n(dans {paths[0].parent})")
        dlg = Adw.AlertDialog(
            heading="Supprimer l'installateur ?",
            body=(("Le jeu est installé, l'installateur ne sert plus.\n\n" if after_install else "")
                  + f"{what}\n\n{human_size(total)} libérés. Suppression définitive "
                  "(pas de corbeille) ; il faudra le retélécharger pour réinstaller."),
        )
        dlg.add_response("keep", "Garder")
        dlg.add_response("delete", "Supprimer")
        dlg.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dlg.set_close_response("keep")

        def on_response(_d, resp):
            if resp != "delete":
                return

            def work():
                try:
                    repack.delete(paths)
                    err = None
                except OSError as e:
                    err = e
                GLib.idle_add(after, err)

            def after(err):
                self.toast(f"Suppression incomplète : {err}" if err
                           else f"Installateur supprimé : {human_size(total)} libérés.")
                return False
            threading.Thread(target=work, daemon=True).start()
        dlg.connect("response", on_response)
        if after_install:  # déjà demandé dans la fenêtre « Installer un jeu »
            on_response(dlg, "delete")
        else:
            dlg.present(self)

    # ---------------------------------------------------------- actions jeu

    def _play(self, slug: str) -> None:
        g = library.get(slug)
        if not g:
            return
        if proton.is_running(g):
            self.toast(f"{g.name} est déjà lancé.")
            return
        try:
            proton.game_command(g)  # vérifie l'exe avant de partir dans un fil
        except (OSError, RuntimeError) as e:
            self.toast(str(e))
            return

        def work():
            err = None
            try:
                proton.play(g)
            except (OSError, RuntimeError) as e:
                err = e
            GLib.idle_add(done, err)

        def done(err):
            self.running.discard(slug)
            self.refresh()
            if err:
                self.toast(f"{g.name} : {err}")
            return False
        threading.Thread(target=work, daemon=True).start()
        self.running.add(slug)
        self.toast(f"Lancement de {g.name}…")
        self.refresh()

    def _poll_running(self):
        """Repère aussi les jeux lancés depuis le menu K ou Steam (fichier running.pid)."""
        steam_up = steam.is_running()
        if self.steam_was_running and not steam_up:
            self._steam_sync(prompt=False)      # Steam vient de se fermer : on peut écrire
        self.steam_was_running = steam_up
        now = {g.slug for g in library.all_games() if g.status == library.READY and proton.is_running(g)}
        minute = int(time.time() // 60)
        if now != self.running:
            self.running = now
            self.refresh()
        elif self.running and minute != self._last_minute:
            self.refresh()  # la durée de session affichée change à la minute
        self._last_minute = minute
        return True

    def _poll_progress(self):
        """Taille écrite par l'installateur, mesurée en arrière-plan toutes les 2 s."""
        for slug in list(self.installing):
            g = library.get(slug)
            if not g:
                continue

            def measure(g=g, slug=slug):
                n = repack.size([g.prefix / "drive_c"]) if (g.prefix / "drive_c").is_dir() else 0
                act = proton.prefix_activity(g.prefix)
                GLib.idle_add(self._show_progress, slug, n, act)
            threading.Thread(target=measure, daemon=True).start()
        return True

    def _show_progress(self, slug, n, act=(0, 0)):
        entry = self.progress.get(slug)
        if not entry or slug not in self.installing:
            return False
        bar, label, prev, t0 = entry
        now = time.time()
        speed = (n - prev) / max(now - t0, 0.1) if prev else 0
        self.progress[slug] = (bar, label, n, now)
        self._check_stall(slug, n, now, act)
        if bar:
            bar.pulse()
        if label and n:
            text = f"{human_size(n)} écrits"
            if speed > 1_000_000:
                text += f" · {human_size(speed)}/s"
            label.set_label(text)
        return False

    def _check_stall(self, slug, n, now, act=(0, 0)):
        """Installation cachée figée : on l'arrête.

        Sans fenêtre, un installateur figé (erreur de décompression, question inattendue)
        resterait « en cours » pour toujours. L'arrêt mène à « Réessayer avec la fenêtre ».
        Une installation qui n'écrit plus mais travaille encore (vérification finale des
        fichiers, qui relit tout) n'est pas figée : voir proton.stalled.
        """
        size, written_at, active_at, prev = self.stall.get(slug, (0, now, now, None))
        if n > size + 1_000_000:
            size, written_at = n, now
        if proton.busy(prev, act):
            active_at = now
        self.stall[slug] = (size, written_at, active_at, act)
        g = library.get(slug)
        if not g or g.install_mode != "auto" or not proton.stalled(
                written_at, active_at, now, STALL_SECONDS, STALL_HARD_SECONDS):
            return
        if not proton.hidden_wrapper(True):
            return  # fenêtres visibles : l'utilisateur voit lui-même ce qui se passe
        self.stall[slug] = (n, float("inf"), float("inf"), act)  # une seule fois
        with open(g.install_log, "a") as log:
            log.write(f"=== Rien d'écrit ni de travail depuis {STALL_SECONDS // 60} min "
                      f"(ou rien d'écrit depuis {STALL_HARD_SECONDS // 3600} h) : installateur figé, arrêté\n")
        threading.Thread(target=proton.kill_prefix, args=(g,), daemon=True).start()
        self.toast(f"{g.name} : l'installation automatique est figée. Réessaie avec la fenêtre.")

    def _stop(self, slug: str) -> None:
        g = library.get(slug)
        if g:
            threading.Thread(target=proton.kill_prefix, args=(g,), daemon=True).start()
            self.toast(f"Arrêt forcé de {g.name}.")

    def _open_uri(self, path: Path) -> None:
        if not path.exists():
            self.toast(f"{path.name} n'existe pas encore.")
            return
        Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(str(path)).get_uri(), None)

    def _open_dir(self, slug):
        g = library.get(slug)
        if g:
            games = g.prefix / "drive_c" / "Games"
            self._open_uri(games if games.is_dir() else g.dir)

    def _install_log(self, slug):
        g = library.get(slug)
        if g:
            self._open_uri(g.install_log)

    def _run_log(self, slug):
        g = library.get(slug)
        if g:
            self._open_uri(g.run_log)

    # ------------------------------------------------------------- réglages

    def _settings(self, slug: str) -> None:
        g = library.get(slug)
        if not g:
            return
        dlg = Adw.PreferencesDialog(title=f"Réglages — {g.name}")
        page = Adw.PreferencesPage()
        dlg.add(page)

        perf = Adw.PreferencesGroup(title="Affichage et performances")
        page.add(perf)
        mango = Adw.SwitchRow(title="MangoHud", subtitle="Images par seconde, températures, charge",
                              active=g.mangohud)
        perf.add(mango)
        gs = Adw.SwitchRow(title="Gamescope",
                           subtitle="Session dédiée : résolution forcée, mise à l'échelle, VRR",
                           active=g.gamescope)
        perf.add(gs)
        gs_args = Adw.EntryRow(title="Options de Gamescope", text=g.gamescope_args or "")
        gs_args.set_tooltip_text("Exemple : -f -W 2560 -H 1440 -r 240")
        gs.bind_property("active", gs_args, "sensitive", GObject.BindingFlags.SYNC_CREATE)
        perf.add(gs_args)

        comp = Adw.PreferencesGroup(title="Compatibilité")
        page.add(comp)
        protons = config.list_protons()
        default_name = Path(config.find_proton()).name
        names = [f"Par défaut ({default_name})"] + [p.name for p in protons]
        combo = Adw.ComboRow(title="Version de Proton", model=Gtk.StringList.new(names))
        current = next((i + 1 for i, p in enumerate(protons) if str(p) == g.proton), 0)
        combo.set_selected(current)
        comp.add(combo)
        args = Adw.EntryRow(title="Options de lancement du jeu", text=g.launch_args or "")
        args.set_tooltip_text("Passées au .exe, par exemple : -dx11 -skipintro")
        comp.add(args)
        pad_modes = ["auto", "playstation", "xbox"]
        why = proton.playstation_detected(g) if g.exe else ""
        auto = ("Automatique — PlayStation (le jeu la gère)" if why
                else "Automatique — Xbox (le jeu ne gère que les manettes Xbox)")
        pad = Adw.ComboRow(title="Manette PlayStation", model=Gtk.StringList.new(
            [auto, "PlayStation : DualSense native", "Xbox : vue comme une manette Xbox"]))
        pad.set_subtitle("Native : boutons PlayStation et gâchettes adaptatives, si le jeu la gère. "
                         "Xbox : marche partout, boutons Xbox à l'écran. Sans effet depuis Steam.")
        pad.set_selected(pad_modes.index(g.pad_mode) if g.pad_mode in pad_modes else 0)
        comp.add(pad)
        env = Adw.EntryRow(title="Variables d'environnement", text=g.env or "")
        env.set_tooltip_text("Exemple : DXVK_HUD=fps PROTON_ENABLE_NVAPI=1")
        comp.add(env)

        def on_closed(*_):
            fresh = library.get(slug) or g
            fresh.mangohud = mango.get_active()
            fresh.gamescope = gs.get_active()
            fresh.gamescope_args = gs_args.get_text().strip()
            i = combo.get_selected()
            fresh.proton = str(protons[i - 1]) if i > 0 else ""
            fresh.launch_args = args.get_text().strip()
            fresh.env = env.get_text().strip()
            fresh.pad_mode = pad_modes[pad.get_selected()]
            fresh.save()
            self.toast(f"Réglages de {fresh.name} enregistrés (pris en compte au prochain lancement).")
        dlg.connect("closed", on_closed)
        dlg.present(self)

    # --------------------------------------------------------------- Steam

    def _with_steam_closed(self, why: str, work, done, ask: bool = True) -> None:
        """Steam écrase shortcuts.vdf à sa fermeture : il doit être fermé pendant l'écriture.
        Sans `ask`, pas de question : un clic de l'utilisateur vaut déjà accord."""
        def run(restart):
            self.steam_syncing = True           # la détection de fermeture ne doit pas écrire en même temps

            def finish(result, err):
                self.steam_syncing = False
                done(result, err)

            def bg():
                err = result = None
                try:
                    if restart and not steam.shutdown():
                        raise RuntimeError("Steam ne s'est pas fermé à temps.")
                    result = work()
                except Exception as e:  # noqa: BLE001 : le drapeau doit toujours retomber
                    err = e
                if restart:
                    try:
                        steam.start()
                    except Exception as e:  # noqa: BLE001
                        err = err or e
                GLib.idle_add(lambda: (finish(result, err), False)[1])
            threading.Thread(target=bg, daemon=True).start()

        if not steam.is_running():
            run(False)
            return
        if not ask:
            run(True)
            return
        dlg = Adw.AlertDialog(heading="Steam va redémarrer",
                              body=f"{why}\n\nSteam doit être fermé pendant la modification ; "
                                   "il sera fermé puis relancé automatiquement.")
        dlg.add_response("cancel", "Annuler")
        dlg.add_response("go", "Redémarrer Steam")
        dlg.set_response_appearance("go", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_close_response("cancel")
        dlg.connect("response", lambda _d, r: r == "go" and run(True))
        dlg.present(self)

    def _steam_sync(self, prompt: bool) -> None:
        """Ajoute à Steam les jeux en attente. Steam ouvert : on attend sa fermeture, ou un clic."""
        if self.steam_syncing:
            return
        waiting = steamsync.pending()
        if not waiting:
            return
        self.steam_updates = {g.slug for g in waiting if g.steam_shortcut}  # mises à jour, pas des ajouts
        if steam.is_running():
            if prompt:
                self._steam_offer(waiting)
            return
        self.steam_syncing = True

        def bg():
            try:
                added = steamsync.flush_pending()
                err = None
            except Exception as e:  # noqa: BLE001 : le drapeau doit toujours retomber
                added, err = [], e
            GLib.idle_add(self._steam_synced, added, err)
        threading.Thread(target=bg, daemon=True).start()

    def _steam_synced(self, added, err=None) -> bool:
        self.steam_syncing = False
        if err:
            self.toast(f"Steam : {err}")
        elif added:
            self._steam_dismiss_offer()
            self.toast(_steam_done_text(added, self.steam_updates))
        elif steamsync.pending() and not steam.is_running():
            self.toast("Steam : l'ajout a échoué, nouvel essai à la prochaine fermeture de Steam.")
        self.refresh()
        return False

    def _steam_dismiss_offer(self) -> None:
        if self.steam_toast:
            self.steam_toast.dismiss()
            self.steam_toast = None

    def _steam_offer(self, waiting) -> None:
        self.steam_updates = {g.slug for g in waiting if g.steam_shortcut}
        text = _steam_offer_text(waiting, self.steam_updates)
        self._steam_dismiss_offer()
        toast = Adw.Toast(title=GLib.markup_escape_text(text), timeout=0, button_label="Redémarrer Steam")

        def restart(*_):
            self.steam_toast = None
            if self.steam_syncing:
                self.toast("Steam est en cours de mise à jour, réessaie dans un instant.")
                return
            self._with_steam_closed("Ajouter les jeux en attente à ta bibliothèque Steam.",
                                    steamsync.flush_pending, self._steam_synced, ask=False)
        toast.connect("button-clicked", restart)
        toast.connect("dismissed", lambda t: setattr(self, "steam_toast", None)
                      if self.steam_toast is t else None)
        self.steam_toast = toast
        self.toasts.add_toast(toast)

    def _steam_cancel(self, slug: str) -> None:
        g = library.get(slug)
        if not g:
            return
        library.update_fields(g, steam_pending=False)  # le raccourci déjà dans Steam reste
        self.refresh()
        self.toast(f"{g.name} ne sera pas mis à jour dans Steam." if g.steam_shortcut
                   else f"{g.name} ne sera pas ajouté à Steam.")

    def _steam_update(self, slug: str) -> None:
        g = library.get(slug)
        if not g or not g.steam_shortcut:
            return
        if self.steam_syncing:
            self.toast("Steam est en cours de mise à jour, réessaie dans un instant.")
            return

        def done(_appid, err):
            if err:
                self.toast(f"Steam : {err}")
                return
            self.refresh()
            self.toast(f"{g.name} mis à jour dans Steam.")
        self._with_steam_closed(f"Mettre à jour « {g.name} » dans ta bibliothèque Steam "
                                "(nom, images, lancement).", lambda: steamsync.push(g), done)

    def _steam_update_all(self) -> None:
        games = [g for g in library.all_games() if g.status == library.READY and g.steam_shortcut]
        if not games:
            self.toast("Aucun jeu n'est dans Steam.")
            return
        if self.steam_syncing:
            self.toast("Steam est en cours de mise à jour, réessaie dans un instant.")
            return

        def work():
            failed = []
            for g in games:
                try:
                    steamsync.push(g)
                except (OSError, RuntimeError, ValueError):
                    failed.append(g.name)
            return failed

        def done(failed, err):
            if err:
                self.toast(f"Steam : {err}")
                return
            self.refresh()
            ok = len(games) - len(failed)
            self.toast(f"{ok} jeu(x) mis à jour dans Steam." + (f" Échec : {', '.join(failed)}." if failed else ""))
        self._with_steam_closed("Mettre à jour tous les jeux dans ta bibliothèque Steam.", work, done)

    def _steam_toggle(self, slug: str) -> None:
        g = library.get(slug)
        if not g:
            return
        if g.status != library.READY:
            self.toast("Choisis d'abord le .exe du jeu.")
            return
        if self.steam_syncing:
            self.toast("Steam est en cours de mise à jour, réessaie dans un instant.")
            return
        if g.steam_shortcut:
            def work():
                return steam.remove(g.steam_shortcut)

            def done(_res, err):
                if err:
                    self.toast(f"Steam : {err}")
                    return
                fresh = library.get(slug) or g
                fresh.steam_shortcut = 0
                fresh.save()
                self.refresh()
                self.toast(f"{g.name} retiré de Steam.")
            self._with_steam_closed(f"Retirer « {g.name} » de ta bibliothèque Steam.", work, done)
            return

        def work():
            return steamsync.push(g)

        def done(_appid, err):
            if err:
                self.toast(f"Steam : {err}")
                return
            self.refresh()
            self.toast(f"{g.name} ajouté à Steam (jeux non-Steam), jaquette comprise.")
        self._with_steam_closed(f"Ajouter « {g.name} » à ta bibliothèque Steam, "
                                "pour le lancer depuis Big Picture à la manette.", work, done)

    # ---------------------------------------------------------- sauvegardes

    def _backup(self, slug: str, then=None) -> None:
        g = library.get(slug)
        if not g:
            return
        self.busy.add(slug)
        self.refresh()

        def work():
            err, arc = None, None
            try:
                arc = saves.backup(g)
            except OSError as e:
                err = e
            GLib.idle_add(done, arc, err)

        def done(arc, err):
            self.busy.discard(slug)
            self.refresh()
            if err:
                self.toast(f"Sauvegarde impossible : {err}")
            elif arc:
                self.toast(f"Saves de {g.name} sauvegardées ({human_size(arc.stat().st_size)}).")
            else:
                self.toast(f"{g.name} : rien à sauvegarder.")
            if then:
                then(err is None)
            return False
        threading.Thread(target=work, daemon=True).start()

    def _restore(self, slug: str) -> None:
        g = library.get(slug)
        if not g:
            return
        found = saves.backups(slug)
        if not found:
            self.toast(f"Aucune sauvegarde pour {g.name} dans {saves.backup_dir()}.")
            return
        dlg = Adw.AlertDialog(heading=f"Restaurer les saves de « {g.name} » ?",
                              body="Les fichiers de la sauvegarde remplacent ceux du jeu. "
                                   "Ferme le jeu avant.")
        names = Gtk.StringList.new(
            [saves.archive_label(slug, p) + f"  ({human_size(p.stat().st_size)})" for p in found])
        drop = Gtk.DropDown(model=names)
        dlg.set_extra_child(drop)
        dlg.add_response("cancel", "Annuler")
        dlg.add_response("restore", "Restaurer")
        dlg.set_response_appearance("restore", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_close_response("cancel")

        def on_response(_d, resp):
            if resp == "restore":
                self.restore_archive(slug, found[drop.get_selected()])
        dlg.connect("response", on_response)
        dlg.present(self)

    def restore_archive(self, slug: str, archive: Path) -> None:
        g = library.get(slug)
        if not g:
            return
        try:
            saves.restore(g, archive)
        except (OSError, ValueError) as e:
            self.toast(f"Restauration impossible : {e}")
            return
        self.toast(f"Saves de {g.name} restaurées.")

    # -------------------------------------------------------- désinstallation

    def _uninstall(self, slug: str) -> None:
        g = library.get(slug)
        if not g:
            return
        if g.status == library.QUEUED:
            self._queue_remove(slug)
            return
        if slug in self.installing:
            self.toast("Attends la fin de l'installation avant de désinstaller.")
            return
        dlg = Adw.AlertDialog(
            heading=f"Désinstaller « {g.name} » ?",
            body=f"Tout le dossier {g.dir} sera supprimé : le jeu et son environnement Windows. "
                 "L'installateur d'origine n'est pas touché.",
        )
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        keep_saves = Gtk.CheckButton(label=f"Sauvegarder les saves avant (dans {saves.backup_dir().name})",
                                     active=True)
        box.append(keep_saves)
        drop_steam = None
        if g.steam_shortcut:
            drop_steam = Gtk.CheckButton(label="Retirer aussi de Steam", active=True)
            box.append(drop_steam)
        dlg.set_extra_child(box)
        dlg.add_response("cancel", "Annuler")
        dlg.add_response("delete", "Désinstaller")
        dlg.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dlg.set_close_response("cancel")

        def remove_files(ok=True):
            if not ok:
                self.toast("Désinstallation annulée : la sauvegarde des saves a échoué.")
                return
            self.busy.add(slug)
            if self.detail_slug == slug:
                self.nav.pop_to_tag("library")
            self.refresh()

            def work():
                proton.kill_prefix(g)
                err = None
                try:
                    shutil.rmtree(g.dir)
                except OSError as e:
                    err = e
                GLib.idle_add(after, err)

            def after(err):
                self.busy.discard(slug)
                desktop.remove_entry(g)
                self.refresh()
                self.toast(f"Erreur pendant la suppression : {err}" if err else f"{g.name} désinstallé.")
                return False
            threading.Thread(target=work, daemon=True).start()

        def after_steam():
            if keep_saves.get_active():
                self._backup(slug, then=remove_files)
            else:
                remove_files()

        def on_response(_d, resp):
            if resp != "delete":
                return
            if drop_steam is not None and drop_steam.get_active():
                def done(_res, err):
                    if err:
                        self.toast(f"Steam : {err} (raccourci laissé en place)")
                    after_steam()
                self._with_steam_closed(f"Retirer « {g.name} » de Steam.",
                                        lambda: steam.remove(g.steam_shortcut), done)
            else:
                after_steam()
        dlg.connect("response", on_response)
        dlg.present(self)


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.win = None
        self.set_accels_for_action("win.preferences", ["<Control>comma"])
        self.set_accels_for_action("win.search", ["<Control>f"])
        self.set_accels_for_action("win.install", ["<Control>o"])
        self.set_accels_for_action("win.refresh", ["F5"])
        self.set_accels_for_action("app.quit", ["<Control>q"])
        quit_act = Gio.SimpleAction.new("quit", None)
        quit_act.connect("activate", lambda *_: self.quit())
        self.add_action(quit_act)

    def do_startup(self):
        Adw.Application.do_startup(self)
        # La DA est sombre : le thème clair du bureau ne doit pas l'éclaircir à moitié.
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)

    def _window(self) -> Window:
        if not self.win:
            self.win = Window(self)
        self.win.present()
        return self.win

    def do_activate(self):
        self._window()

    def do_open(self, files, n_files, hint):
        win = self._window()
        win.start_installs([Path(f.get_path()) for f in files if f.get_path()])


def run(argv) -> int:
    return App().run(argv)
