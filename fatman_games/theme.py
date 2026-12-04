"""Thème FatMan : palette sombre, police Bowlby One et feuille de style de l'application.

`gi` n'est importé que dans `apply()` (et `load_font` n'en a pas besoin) : le module reste
importable sans GTK pour les tests.
"""

import ctypes
from pathlib import Path

ACCENT = "#ff4f6d"
ACCENT_RGBA = (1.0, 0x4f / 255, 0x6d / 255)
FONT_FILE = Path(__file__).resolve().parent.parent / "data/fonts/BowlbyOne-Regular.ttf"

CSS = b"""
:root {
  --window-bg-color: #141019; --window-fg-color: #f6f1f9;
  --view-bg-color: #141019; --view-fg-color: #f6f1f9;
  --headerbar-bg-color: #141019; --headerbar-fg-color: #f6f1f9;
  --card-bg-color: #1e1826; --popover-bg-color: #1e1826; --dialog-bg-color: #1e1826;
  --accent-bg-color: #ff4f6d; --accent-color: #ff4f6d; --accent-fg-color: #ffffff;
  --border-color: #2c2436;
}
@define-color window_bg_color #141019;
@define-color window_fg_color #f6f1f9;
@define-color view_bg_color #141019;
@define-color view_fg_color #f6f1f9;
@define-color headerbar_bg_color #141019;
@define-color headerbar_fg_color #f6f1f9;
@define-color card_bg_color #1e1826;
@define-color popover_bg_color #1e1826;
@define-color dialog_bg_color #1e1826;
@define-color accent_bg_color #ff4f6d;
@define-color accent_color #ff4f6d;
@define-color accent_fg_color #ffffff;
@define-color borders #2c2436;
.brand { font-family: "Bowlby One", sans-serif; font-weight: normal; font-size: 22px; }
.display { font-family: "Bowlby One", sans-serif; font-weight: normal; }
.library { padding: 32px 48px 48px 48px; }
.cover-art { border-radius: 14px; }
.hero { border-radius: 20px; box-shadow: 0 12px 32px alpha(black, 0.35); }
.hero-scrim {
  background: linear-gradient(to top, alpha(black, 0.88), alpha(black, 0.45) 45%, alpha(black, 0) 80%);
}
.hero-title { color: white; font-size: 26pt; font-weight: 800; letter-spacing: -0.5px; }
.hero-play { border-radius: 999px; font-weight: 800; font-size: 12pt; padding: 10px 28px; }
.hero-card { background: #1e1826; border-radius: 24px; padding: 28px 32px; box-shadow: 0 12px 32px alpha(black, 0.35); }
.hero-pill { background: alpha(#ff4f6d, 0.16); color: #ff9db0; border-radius: 999px; padding: 4px 14px;
  font-size: 10.5pt; font-weight: 700; }
.hero-pill.live { background: alpha(#ffb547, 0.16); color: #ffb547; }
.hero-facts { color: #b3a9be; font-size: 10.5pt; }
.hero-name { color: #f6f1f9; font-size: 54px; }
.play-pill { background: linear-gradient(120deg, #ff9a4d, #ff4f6d 55%, #d9338f); color: white; border-radius: 999px;
  font-weight: 800; font-size: 12pt; padding: 10px 30px; box-shadow: none; }
.play-pill:hover { background: linear-gradient(120deg, #ffad6e, #ff6b85 55%, #e855a3); }
.play-pill:active { background: linear-gradient(120deg, #e68a40, #e6435f 55%, #bf2c7e); }
.play-pill.stop { background: #2c2436; color: #f6f1f9; }
.play-pill.stop:hover { background: #3a3046; }
.play-pill.stop:active { background: #231c2b; }
.hero-cover { border-radius: 14px; box-shadow: 0 10px 28px alpha(black, 0.5); }
.section-title { font-size: 13pt; font-weight: 800; margin-top: 28px; margin-bottom: 14px; }
.section-count { font-size: 10.5pt; opacity: 0.55; margin-top: 28px; margin-bottom: 14px; }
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
.section-bar { margin-top: 28px; margin-bottom: 14px; }
.section-bar .section-title, .section-bar .section-count { margin-top: 0; margin-bottom: 0; }
.card-cover { border-radius: 14px; }
.game-card:hover .card-cover,
.game-grid > flowboxchild:focus-visible .card-cover {
  outline: 2.5px solid #ff4f6d; outline-offset: 3px;
}
.cover-fallback {
  border-radius: 14px;
  background: linear-gradient(160deg, #e8507a, #5b2a86);
}
.cover-fallback label { color: white; font-weight: 800; font-size: 15pt; }
.card-name { color: #f6f1f9; font-weight: 800; font-size: 10.5pt; }
.card-status { font-size: 9pt; }
.status-muted { color: #9a8fa6; }
.status-progress { color: #ffb547; }
.status-todo { color: #ff9db0; }
.cover-play, .cover-action {
  opacity: 0;
  transition: opacity 140ms ease;
}
.game-card:hover .cover-play, .game-card:hover .cover-action,
.game-card:focus-within .cover-play, .game-card:focus-within .cover-action,
.game-grid > flowboxchild:focus-visible .cover-play,
.game-grid > flowboxchild:focus-visible .cover-action { opacity: 1; }
.cover-play {
  min-width: 56px; min-height: 56px; padding: 0; color: white; border: none;
  background: linear-gradient(120deg, #ff9a4d, #ff4f6d 55%, #d9338f);
  box-shadow: 0 6px 18px alpha(black, 0.45);
}
.cover-play:hover { background: linear-gradient(120deg, #ffad6e, #ff6b85 55%, #e855a3); }
.cover-play:active { background: linear-gradient(120deg, #e68a40, #e6435f 55%, #bf2c7e); }
.cover-stop {
  min-width: 56px; min-height: 56px; padding: 0; color: #f6f1f9; border: 1px solid #2c2436;
  background: alpha(#141019, 0.85); box-shadow: 0 6px 18px alpha(black, 0.45);
}
.cover-action > button {
  min-width: 32px; min-height: 32px; padding: 0; color: white; background: alpha(#141019, 0.72);
}
.cover-button {
  border-radius: 999px; padding: 4px 12px; min-height: 0; font-weight: 700; font-size: 9.5pt;
  color: #141019; background: #ff9db0; box-shadow: none;
}
.cover-button:hover { background: #ffb3c2; }
.grad-progress > trough { min-height: 4px; border-radius: 999px; background: alpha(black, 0.55); }
.grad-progress > trough > progress {
  min-height: 4px; border-radius: 999px;
  background-image: linear-gradient(120deg, #ff9a4d, #ff4f6d 55%, #d9338f);
}
.install-cell {
  border: 2px dashed #2c2436; border-radius: 14px; color: #9a8fa6; font-weight: 700;
}
.game-grid > flowboxchild:hover .install-cell { color: #f6f1f9; border-color: #ff4f6d; }
.game-grid > flowboxchild:focus-visible .install-cell { outline: 2.5px solid #ff4f6d; outline-offset: 3px; }
.badge {
  background: alpha(black, 0.65); color: white;
  border-radius: 999px; padding: 4px 10px; font-size: 9pt; font-weight: 700;
}
.badge.warn { background: alpha(#c64600, 0.9); }
.badge.live { background: alpha(#26a269, 0.92); }
.badge.error { background: alpha(#c01c28, 0.92); }
.app-header { background: #141019; box-shadow: none; border-bottom: none; padding: 10px 20px 4px 20px; }
.pill {
  border-radius: 999px; padding: 6px 16px; min-height: 0; font-weight: 700; font-size: 10pt;
  background: #1e1826; color: #b3a9be; border: 1px solid #2c2436; box-shadow: none;
}
.pill:hover { color: #f6f1f9; }
.pill:checked { background: #f6f1f9; color: #141019; border-color: #f6f1f9; }
button.round-btn, menubutton.round-btn > button {
  min-width: 36px; min-height: 36px; padding: 0; background: #1e1826; color: #f6f1f9; border: 1px solid #2c2436;
}
button.round-btn.suggested-action { background: #ff4f6d; color: white; border-color: #ff4f6d; }
.search-field { border-radius: 999px; background: #1e1826; border: 1px solid #2c2436; min-height: 36px; padding: 0 14px; }
.kbd-hint {
  color: #9a8fa6; font-size: 8.5pt; font-weight: 700; margin-right: 14px;
  border: 1px solid #2c2436; border-radius: 6px; padding: 1px 6px;
}
"""


def load_font() -> bool:
    """Enregistre Bowlby One auprès de fontconfig pour ce processus. Faux (sans exception)
    si la bibliothèque ou le fichier manque : l'interface retombe sur la police système."""
    try:
        if not FONT_FILE.is_file():
            return False
        fc = ctypes.CDLL("libfontconfig.so.1")
        fc.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        fc.FcConfigAppFontAddFile.restype = ctypes.c_int
        return bool(fc.FcConfigAppFontAddFile(None, str(FONT_FILE).encode()))
    except (OSError, AttributeError):
        return False


def apply() -> None:
    """Thème sombre forcé, police et feuille de style. À appeler avant la première fenêtre."""
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gtk

    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    load_font()
    css = Gtk.CssProvider()
    css.load_from_data(CSS, -1)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                              Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
