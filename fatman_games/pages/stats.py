"""Page Statistiques : semaine, mois, total, les plus joués et les 12 derniers mois.

Ne dépend pas de ui.py au chargement (import circulaire) : `_cover_texture` est importé
à l'intérieur des fonctions.
"""

import threading
import time

from gi.repository import Adw, GLib, Gtk

from .. import library, stats, timefmt

THUMB_W, THUMB_H = 40, 56


def _dur(sec: float) -> str:
    return timefmt.duration(sec) or "0 min"


def histogram(values: list[tuple[str, float]], height: int = 160) -> Gtk.DrawingArea:
    """Barres (libellé, secondes) dessinées avec Cairo : la dernière est le mois en cours, pleine ;
    les autres sont à 60 % d'opacité. Pas de texte au-dessus d'une barre à 0."""
    area = Gtk.DrawingArea(content_height=height, hexpand=True)

    def draw(widget, cr, width, h):   # accent lu à chaque dessin : suit le thème
        accent = Adw.StyleManager.get_default().get_accent_color_rgba()
        fg = widget.get_color()
        n = len(values)
        if not n:
            return
        top, label_h = 16, 18
        plot_h = max(1.0, h - top - label_h)
        peak = max((v for _, v in values), default=0) or 1.0
        slot = width / n
        bar_w = slot * 0.6
        cr.set_font_size(11)
        for i, (label, v) in enumerate(values):
            x = i * slot + (slot - bar_w) / 2
            bh = plot_h * v / peak
            alpha = 1.0 if i == n - 1 else 0.6
            if v > 0:
                cr.set_source_rgba(accent.red, accent.green, accent.blue, alpha)
                cr.rectangle(x, top + plot_h - bh, bar_w, max(bh, 1.0))
                cr.fill()
                txt = timefmt.duration(v)
                if txt:
                    ext = cr.text_extents(txt)
                    cr.set_source_rgba(fg.red, fg.green, fg.blue, fg.alpha)
                    cr.move_to(i * slot + (slot - ext.width) / 2 - ext.x_bearing,
                               max(ext.height + 1, top + plot_h - bh - 4))
                    cr.show_text(txt)
            ext = cr.text_extents(label)
            cr.set_source_rgba(fg.red, fg.green, fg.blue, fg.alpha * 0.7)
            cr.move_to(i * slot + (slot - ext.width) / 2 - ext.x_bearing, h - 4)
            cr.show_text(label)

    area.set_draw_func(draw)
    return area


def _tile(title: str, seconds: float) -> Gtk.Widget:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True, homogeneous=False,
                  css_classes=["card"])
    box.append(Gtk.Label(label=_dur(seconds), css_classes=["title-2"], margin_top=14))
    box.append(Gtk.Label(label=title, css_classes=["dim-label"], margin_bottom=14))
    return box


def _top_rows(data: dict, scale: int) -> Adw.PreferencesGroup:
    from ..ui import _cover_texture   # import tardif : ui.py importe ce module
    grp = Adw.PreferencesGroup(title="Les plus joués (30 jours)")
    best = data["top"][0][1] if data["top"] else 0
    for g, sec in data["top"]:
        row = Adw.ActionRow(title=GLib.markup_escape_text(g.name))
        tex = _cover_texture(g.cover, scale) if g.cover.exists() else None
        if tex:
            pic = Gtk.Picture(paintable=tex, can_shrink=True, content_fit=Gtk.ContentFit.COVER,
                              width_request=THUMB_W, height_request=THUMB_H, valign=Gtk.Align.CENTER,
                              overflow=Gtk.Overflow.HIDDEN, css_classes=["card"])
            row.add_prefix(pic)
        bar = Gtk.LevelBar(min_value=0, max_value=max(best, 1), value=sec, width_request=120,
                           valign=Gtk.Align.CENTER)
        for name in ("low", "high", "full"):   # même couleur d'accent pour toutes les barres
            bar.remove_offset_value(name)
        row.add_suffix(bar)
        row.add_suffix(Gtk.Label(label=_dur(sec), css_classes=["dim-label"], width_chars=7, xalign=1))
        grp.add(row)
    return grp


def _fill(box: Gtk.Box, data, scale: int) -> None:
    """Remplace le spinner par le contenu (fil principal) ; `data` peut être l'erreur du calcul."""
    while (c := box.get_first_child()):
        box.remove(c)
    if isinstance(data, Exception):
        box.append(Adw.StatusPage(icon_name="dialog-warning-symbolic", title="Statistiques indisponibles",
                                  description=GLib.markup_escape_text(str(data) or type(data).__name__),
                                  vexpand=True))
        return
    empty = not (any(v for _, v in data["months"]) or data["top"] or data["week"]
                 or data["month"] or data["total"] > 0)
    if empty:
        box.append(Adw.StatusPage(icon_name="view-statistics-symbolic", title="Pas encore de statistiques",
                                  description="Elles commencent avec ta prochaine partie.", vexpand=True))
        return
    tiles = Gtk.Box(spacing=12, homogeneous=True)
    for title, key in [("Cette semaine", "week"), ("Ce mois-ci", "month"), ("Au total", "total")]:
        tiles.append(_tile(title, data[key]))
    box.append(tiles)
    if data["top"]:
        box.append(_top_rows(data, scale))
    grp = Adw.PreferencesGroup(title="12 derniers mois")
    grp.add(histogram(data["months"]))
    box.append(grp)


def build(win) -> Adw.NavigationPage:
    """Page « Statistiques » (tag « stats »). Calculs dans un fil, spinner en attendant."""
    view = Adw.ToolbarView()
    view.add_top_bar(Adw.HeaderBar())
    scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
    view.set_content(scroll)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=18, margin_bottom=32,
                  margin_start=18, margin_end=18)
    box.append(Adw.Spinner(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, width_request=48,
                           height_request=48, margin_top=48))
    scroll.set_child(Adw.Clamp(child=box, maximum_size=720, tightening_threshold=600))
    page = Adw.NavigationPage(title="Statistiques", tag="stats", child=view)
    scale = win.get_scale_factor()

    def work():
        try:
            data = stats.summary(library.all_games(), time.time())
        except Exception as e:
            data = e
        GLib.idle_add(lambda: _fill(box, data, scale) or False)

    threading.Thread(target=work, daemon=True).start()
    back = Gtk.GestureClick(button=8)
    back.connect("pressed", lambda *_: win.nav.pop())
    page.add_controller(back)
    return page
