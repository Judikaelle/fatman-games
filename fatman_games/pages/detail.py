"""Page de détail d'un jeu : en-tête, informations, Steam, saves, réglages et actions avancées.

Ne dépend pas de ui.py au chargement (import circulaire) : les aides d'image sont importées
à l'intérieur des fonctions, les actions passent par les `win.*` déjà enregistrées.
"""

import threading
import time
from pathlib import Path

from gi.repository import Adw, Gdk, GLib, Gtk

from .. import config, installqueue, library, saves, stats, timefmt
from ..detect import human_size

HERO_H = 260
MAX_SAVES = 5


def _mtime(p: Path) -> float:
    try:
        return p.stat().st_mtime
    except OSError:
        return 0.0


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


def _signature(win, g: library.Game) -> tuple:
    """Tout ce que la page affiche : si rien ne change, inutile de la reconstruire."""
    return (g.name, g.status, g.slug in win.running, int(g.playtime // 60), g.last_played, g.installed_at,
            g.steam_shortcut, g.steam_pending, g.proton, g.fail_reason,
            installqueue.position(g.dir.parent, g.slug) if g.status == library.QUEUED else 0, g.disk_size, tuple(p.name for p in saves.backups(g.slug)[:MAX_SAVES]),
            _mtime(g.hero), _mtime(g.cover), _mtime(g.logo), _mtime(g.dir / stats.SESSIONS))


def _target(g: library.Game) -> GLib.Variant:
    return GLib.Variant("s", g.slug)


def _row(g: library.Game, title: str, action: str, subtitle: str = "", icon: str = "go-next-symbolic",
         css: str | None = None) -> Adw.ActionRow:
    """Ligne cliquable qui déclenche `win.<action>` pour ce jeu."""
    row = Adw.ActionRow(title=title, subtitle=subtitle, activatable=True)
    row.set_action_name(f"win.{action}")
    row.set_action_target_value(_target(g))
    if icon:
        row.add_suffix(Gtk.Image(icon_name=icon))
    if css:
        row.add_css_class(css)
    return row


def _header(win, page, g: library.Game) -> Gtk.Widget:
    key = _mtime(g.hero), _mtime(g.cover)
    cache = getattr(page, "hero_cache", None)
    if cache and cache[0] == key:
        tex = cache[1]
    else:
        tex = _hero_texture(g, win.get_scale_factor())
        page.hero_cache = key, tex
    if tex:
        base = Gtk.Picture(paintable=tex, can_shrink=True, content_fit=Gtk.ContentFit.COVER,
                           height_request=HERO_H)
    else:
        base = Gtk.Box(css_classes=["cover-fallback"], height_request=HERO_H)
    overlay = Gtk.Overlay(child=base, css_classes=["hero"], overflow=Gtk.Overflow.HIDDEN)
    overlay.add_overlay(Gtk.Box(css_classes=["hero-scrim"]))
    info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, valign=Gtk.Align.END,
                   halign=Gtk.Align.START, margin_start=32, margin_bottom=28, margin_end=32)
    if g.logo.exists():
        logo = Gtk.Picture.new_for_filename(str(g.logo))
        logo.set_can_shrink(True)
        logo.set_content_fit(Gtk.ContentFit.CONTAIN)
        logo.set_halign(Gtk.Align.START)
        logo.set_size_request(-1, 120)
        info.append(logo)
    else:
        info.append(Gtk.Label(label=g.name, xalign=0, wrap=True, css_classes=["hero-title"]))
    if g.status == library.READY:
        running = g.slug in win.running
        btn = Gtk.Button(action_name="win.stop" if running else "win.play", action_target=_target(g),
                         halign=Gtk.Align.START, margin_top=6)
        btn.set_child(Adw.ButtonContent(label="Arrêter" if running else "Jouer",
                                        icon_name="media-playback-stop-symbolic" if running
                                        else "media-playback-start-symbolic"))
        btn.add_css_class("destructive-action" if running else "suggested-action")
        btn.add_css_class("hero-play")
        info.append(btn)
    overlay.add_overlay(info)
    return overlay


def _facts(g: library.Game) -> Gtk.Widget:
    from ..ui import _date
    facts = []
    if g.status == library.QUEUED:
        facts.append(installqueue.position_label(installqueue.position(g.dir.parent, g.slug)).replace(
            "dans la file", "dans la file d'installation"))
    if g.playtime >= 60:
        facts.append(f"{timefmt.duration(g.playtime)} de jeu")
    if g.last_played:
        facts.append(f"Dernière partie {timefmt.since(g.last_played)}")
    if g.installed_at:
        facts.append(f"Installé le {_date(g.installed_at)}")
    if g.disk_size:
        facts.append(f"{human_size(g.disk_size)} sur le disque")
    facts.append(f"Proton : {Path(g.proton).name}" if g.proton
                 else f"Proton : par défaut ({Path(config.find_proton()).name})")
    return Gtk.Label(label=" · ".join(facts), xalign=0, wrap=True, css_classes=["dim-label"])


def _activity_group(win, g: library.Game) -> Adw.PreferencesGroup:
    """« Activité » : semaine et 12 mois du jeu, calculés dans un fil ; masqué sans aucune session."""
    from .stats import histogram
    grp = Adw.PreferencesGroup(title="Activité", visible=False)
    if not stats.load(g.dir):
        return grp
    week_row = Adw.ActionRow(title="Cette semaine")
    grp.add(week_row)
    holder = Gtk.Box(margin_top=6)
    grp.add(holder)

    def work():
        data = stats.game_summary(g, time.time())

        def show():
            week_row.set_title(f"Cette semaine : {timefmt.duration(data['week']) or '0 min'}")
            holder.append(histogram(data["months"], 120))
            grp.set_visible(True)
        GLib.idle_add(lambda: show() or False)

    threading.Thread(target=work, daemon=True).start()
    return grp


def _steam_group(g: library.Game) -> Adw.PreferencesGroup:
    waiting = g.status == library.READY and g.steam_pending
    grp = Adw.PreferencesGroup(title="Steam")
    if waiting:
        sub = "Mise à jour en attente de Steam" if g.steam_shortcut else "En attente de Steam"
    elif g.steam_shortcut:
        sub = "Dans ta bibliothèque Steam"
    else:
        sub = "Pas dans Steam"
    row = Adw.ActionRow(title="Bibliothèque Steam", subtitle=sub)

    def button(label, action, css=None):
        b = Gtk.Button(label=label, action_name=f"win.{action}", action_target=_target(g),
                       valign=Gtk.Align.CENTER)
        if css:
            b.add_css_class(css)
        row.add_suffix(b)

    if waiting:
        button("Annuler la mise à jour" if g.steam_shortcut else "Annuler l'ajout", "steam-cancel")
    elif g.steam_shortcut:
        button("Mettre à jour", "steam-update")
        button("Retirer", "steam")
    else:
        button("Ajouter", "steam", "suggested-action")
    grp.add(row)
    return grp


def _archive_label(g: library.Game, p: Path) -> str:
    return saves.archive_label(g.slug, p)


def _confirm_restore(win, g: library.Game, archive: Path) -> None:
    dlg = Adw.AlertDialog(heading=f"Restaurer les saves de « {g.name} » ?",
                          body="Les fichiers de la sauvegarde remplacent ceux du jeu. Ferme le jeu avant.")
    dlg.add_response("cancel", "Annuler")
    dlg.add_response("restore", "Restaurer")
    dlg.set_response_appearance("restore", Adw.ResponseAppearance.SUGGESTED)
    dlg.set_close_response("cancel")
    dlg.connect("response", lambda _d, resp: resp == "restore" and win.restore_archive(g.slug, archive))
    dlg.present(win)


def _saves_group(win, g: library.Game) -> Adw.PreferencesGroup:
    grp = Adw.PreferencesGroup(title="Saves")
    found = saves.backups(g.slug)[:MAX_SAVES]
    if not found:
        grp.add(Adw.ActionRow(title="Aucune sauvegarde pour l'instant"))
    for p in found:
        try:
            size = human_size(p.stat().st_size)
        except OSError:
            size = ""
        row = Adw.ActionRow(title=_archive_label(g, p), subtitle=size)
        b = Gtk.Button(label="Restaurer", valign=Gtk.Align.CENTER)
        b.connect("clicked", lambda _b, p=p: _confirm_restore(win, g, p))
        row.add_suffix(b)
        grp.add(row)
    grp.add(_row(g, "Sauvegarder maintenant", "backup", icon="document-save-symbolic"))
    if found:
        grp.add(_row(g, "Toutes les sauvegardes…", "restore"))
    return grp


def _content(win, page, g: library.Game) -> Gtk.Widget:
    col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=18, margin_bottom=32,
                  margin_start=18, margin_end=18)
    col.append(_header(win, page, g))
    col.append(_facts(g))
    col.append(_activity_group(win, g))
    queued = g.status == library.QUEUED   # pas encore d'exe ni d'installation : rien à régler ici
    if not queued:
        col.append(_steam_group(g))
    col.append(_saves_group(win, g))
    for title, rows in [
        ("Réglages", [_row(g, "Réglages du jeu…", "settings",
                           "Arguments, Proton, MangoHud, gamescope, manette")]),
        ("Jaquette", [_row(g, "Changer la jaquette…", "cover-picker")]),
        ("Avancé", [
            _row(g, "Ouvrir le dossier", "open-dir"),
            _row(g, "Journal d'installation", "install-log"),
            _row(g, "Journal du dernier lancement", "run-log"),
            *([] if queued else [_row(g, "Changer le .exe…", "change-exe")]),
            _row(g, "Forcer l'arrêt", "stop"),
            *([] if queued else [_row(g, "Supprimer l'installateur…", "delete-repack")]),
            _row(g, "Désinstaller…", "uninstall", css="error"),
        ]),
    ]:
        grp = Adw.PreferencesGroup(title=title)
        for r in rows:
            grp.add(r)
        col.append(grp)
    return Adw.Clamp(child=col, maximum_size=720, tightening_threshold=600)


def build(win, g: library.Game) -> Adw.NavigationPage:
    """Page de détail (tag « detail »). Son contenu se refait avec `update`."""
    view = Adw.ToolbarView()
    view.add_top_bar(Adw.HeaderBar())
    scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
    view.set_content(scroll)
    page = Adw.NavigationPage(title=g.name, tag="detail", child=view)
    page.scroll = scroll
    page.signature = _signature(win, g)
    scroll.set_child(_content(win, page, g))
    # Bouton « précédent » de la souris.
    back = Gtk.GestureClick(button=8)
    back.connect("pressed", lambda *_: win.nav.pop())
    page.add_controller(back)
    return page


def update(win, page: Adw.NavigationPage, g: library.Game) -> None:
    """Remplace le contenu sans animation, si quelque chose a changé ; la position de défilement
    est rétablie à la main (le nouveau contenu la remet à zéro) une fois la page re-mesurée."""
    sig = _signature(win, g)
    if sig == page.signature:
        return
    page.signature = sig
    page.set_title(g.name)
    adj = page.scroll.get_vadjustment()
    pos = adj.get_value()
    page.scroll.set_child(_content(win, page, g))
    GLib.idle_add(lambda: adj.set_value(pos) and False)
