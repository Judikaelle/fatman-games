"""Widgets de la bibliothèque : jaquettes à largeur variable (GTK)."""

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Graphene, Gsk, Gtk  # noqa: E402

from .layout import cover_height, width_bucket  # noqa: E402

COVER_RADIUS = 14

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
