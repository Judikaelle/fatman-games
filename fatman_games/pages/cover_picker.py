"""Choix de la jaquette d'un jeu : recherche Steam, image perso, retour à l'automatique.

Ne dépend pas de ui.py (import circulaire) : la fenêtre principale est passée à `present`.
"""

import threading

from gi.repository import Adw, GdkPixbuf, Gdk, Gio, GLib, Gtk

from .. import covers, library

SEARCH_DELAY_MS = 400


def _texture(data: bytes):
    try:
        return Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
    except GLib.Error:
        return None


def _result_row(item: dict) -> Adw.ActionRow:
    row = Adw.ActionRow(title=GLib.markup_escape_text(item["name"]), activatable=True)
    row.appid = int(item["appid"])
    row.thumb = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, width_request=96, height_request=45,
                            can_shrink=True, valign=Gtk.Align.CENTER)
    row.thumb.add_css_class("card")
    row.add_prefix(row.thumb)
    return row


class _Picker:
    def __init__(self, win, slug: str, game: library.Game):
        self.win, self.slug, self.name = win, slug, game.name
        self.gen = 0          # numéro de la dernière recherche : les résultats plus anciens sont ignorés
        self.timer = 0
        self.busy = False
        self.last_term = None  # dernier terme cherché : évite de relancer la même recherche

        self.dialog = Adw.Dialog(title=f"Jaquette de {game.name}", content_width=520, content_height=600)
        self.entry = Gtk.SearchEntry(placeholder_text="Nom du jeu", text=game.name, hexpand=True)
        self.entry.connect("search-changed", self._on_changed)
        self.status = Gtk.Label(wrap=True, xalign=0.5, margin_top=24, visible=False)
        self.status.add_css_class("dim-label")
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list.add_css_class("boxed-list")
        self.list.connect("row-activated", self._on_row)

        self.file_btn = Gtk.Button(label="Choisir une image…")
        self.file_btn.connect("clicked", self._choose_file)
        self.reset_btn = Gtk.Button(label="Revenir à l'automatique", visible=game.cover_custom)
        self.reset_btn.connect("clicked", self._reset)
        actions = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        actions.append(self.file_btn)
        actions.append(self.reset_btn)

        self.spinner = Adw.Spinner(visible=False, halign=Gtk.Align.CENTER)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                      margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        box.append(self.entry)
        box.append(actions)
        box.append(self.spinner)
        box.append(self.status)
        box.append(self.list)
        scroll = Gtk.ScrolledWindow(child=box, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        view = Adw.ToolbarView(content=scroll)
        view.add_top_bar(Adw.HeaderBar())
        self.dialog.set_child(view)
        self.dialog.set_focus(self.entry)
        self.dialog.connect("closed", self._on_closed)

    # --- recherche ---

    def _on_closed(self, *_):
        self.gen += 1
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def _on_changed(self, *_):
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(SEARCH_DELAY_MS, self._start_search)

    def _clear(self) -> None:
        while (row := self.list.get_first_child()):
            self.list.remove(row)

    def _show_status(self, text: str) -> None:
        self.status.set_label(text)
        self.status.set_visible(bool(text))

    def start(self) -> None:
        self._start_search()

    def _start_search(self) -> bool:
        self.timer = 0
        term = self.entry.get_text().strip()
        if term == self.last_term:  # ex. « search-changed » du texte initial, déjà cherché
            return False
        self.last_term = term
        self.gen += 1
        gen = self.gen
        self._clear()
        if not term:
            self._show_status("Tape le nom du jeu.")
            self.spinner.set_visible(False)
            return False
        self._show_status("")
        self.spinner.set_visible(True)

        def work():
            try:
                found = covers.search(term)
            except Exception:
                found = []
            GLib.idle_add(self._results, gen, found)
        threading.Thread(target=work, daemon=True).start()
        return False

    def _results(self, gen: int, found: list) -> bool:
        if gen != self.gen:
            return False
        self.spinner.set_visible(False)
        if not found:
            self._show_status("Aucun résultat, ou pas de connexion.")
            return False
        rows = []
        for item in found:
            row = _result_row(item)
            self.list.append(row)
            rows.append((row, item.get("image", "")))
        self.list.set_sensitive(not self.busy)

        def load():
            for row, url in rows:
                if gen != self.gen:
                    return
                try:
                    data = covers._get(url) if url else b""
                except Exception:
                    continue
                if data:
                    GLib.idle_add(self._thumb, gen, row, data)
        threading.Thread(target=load, daemon=True).start()
        return False

    def _thumb(self, gen: int, row, data: bytes) -> bool:
        if gen == self.gen:
            tex = _texture(data)
            if tex:
                row.thumb.set_paintable(tex)
        return False

    # --- actions ---

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        for w in (self.entry, self.list, self.file_btn, self.reset_btn):
            w.set_sensitive(not busy)
        self.spinner.set_visible(busy)

    def _run(self, job) -> None:
        """Lance `job(game)` dans un fil avec un jeu rechargé ; ok → suite commune, sinon message."""
        if self.busy:
            return
        self._set_busy(True)
        slug = self.slug

        def work():
            err = ""
            try:
                g = library.get(slug)
                if g is None:
                    err = "Jeu introuvable."
                else:
                    job(g)
            except covers.Offline:
                err = "Pas de connexion : la jaquette n'a pas changé."
            except Exception:
                err = "Impossible de changer la jaquette."
            GLib.idle_add(self._done, err)
        threading.Thread(target=work, daemon=True).start()

    def _done(self, err: str) -> bool:
        self._set_busy(False)
        if err:
            self.win.refresh()  # l'état affiché doit refléter le disque, même après un échec
            self.win.toast(err)
            return False
        g = library.get(self.slug)
        if g and g.steam_shortcut:
            library.update_fields(g, steam_pending=True)
            self.win._steam_sync(prompt=True)
        self.win.refresh()
        self.win.toast(f"Jaquette de {self.name} mise à jour.")
        self.dialog.close()
        return False

    def _on_row(self, _lst, row) -> None:
        appid = getattr(row, "appid", 0)
        if appid:
            self._run(lambda g: covers.set_appid(g, appid))

    def _reset(self, *_):
        def job(g):
            covers.reset_cover(g)  # sans correspondance : la carte reprend le dégradé, pas une erreur
        self._run(job)

    def _choose_file(self, *_):
        images = Gtk.FileFilter(name="Images")
        for mime in ("image/png", "image/jpeg", "image/webp"):
            images.add_mime_type(mime)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(images)
        dlg = Gtk.FileDialog(title="Choisir une image", filters=filters, default_filter=images)
        dlg.open(self.win, None, self._file_chosen)

    def _file_chosen(self, dlg, res) -> None:
        try:
            path = dlg.open_finish(res).get_path()
        except Exception:  # annulé
            return
        try:
            pix = GdkPixbuf.Pixbuf.new_from_file(path)
            ok, data = pix.save_to_bufferv("jpeg", ["quality"], ["92"])
            if not ok:
                raise GLib.Error("encodage")
        except Exception:
            self.win.toast("Image illisible.")
            return
        self._run(lambda g: covers.use_custom_cover(g, bytes(data)))


def present(win, slug: str) -> None:
    game = library.get(slug)
    if game is None:
        return
    picker = _Picker(win, slug, game)
    picker.dialog.present(win)
    picker.start()
