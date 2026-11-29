"""Fenêtre Préférences : réglages globaux, enregistrés dans config.json à chaque changement.

Ne dépend pas de ui.py (import circulaire) : la fenêtre principale est passée à `present`.
"""

from pathlib import Path

from gi.repository import Adw, Gio, Gtk

from .. import config

SWITCHES = [
    ("auto_install", "Installation automatique", "Lance l'installateur sans fenêtre quand c'est possible"),
    ("delete_installer", "Supprimer l'installateur à la fin", "Libère de la place une fois le jeu installé"),
    ("auto_steam", "Ajouter à Steam", "Ajoute chaque jeu installé aux jeux non-Steam"),
    ("mute_installer", "Couper la musique des installateurs", "Le son de l'installateur est coupé"),
    ("block_installer_web", "Bloquer les pages web de l'installateur", "Pas de page de pub à la fin"),
    ("skip_installer_extras", "Ne pas lancer QuickSFV ni DirectX", "Évite deux étapes inutiles sous Proton"),
    ("hide_installer_windows", "Cacher les fenêtres de l'installateur", "Elles restent ouvertes en arrière-plan"),
]


def _library_group(win, cfg: dict) -> Adw.PreferencesGroup:
    group = Adw.PreferencesGroup(title="Bibliothèque")
    row = Adw.ActionRow(title="Dossier des jeux", subtitle=str(config.games_dir(cfg)))
    row.set_subtitle_selectable(True)
    btn = Gtk.Button(label="Changer…", valign=Gtk.Align.CENTER)
    row.add_suffix(btn)
    group.add(row)

    def chosen(dlg, res):
        try:
            folder = dlg.select_folder_finish(res)
        except Exception:  # annulé
            return
        path = folder.get_path()
        if not path:
            return
        config.set_value("games_dir", path)
        row.set_subtitle(path)
        win.toast("Les jeux déjà installés restent dans l'ancien dossier.")
        win.refresh()

    def choose(*_):
        dlg = Gtk.FileDialog(title="Dossier des jeux")
        start = config.games_dir()
        if start.is_dir():
            dlg.set_initial_folder(Gio.File.new_for_path(str(start)))
        dlg.select_folder(win, None, chosen)

    btn.connect("clicked", choose)

    # Dossier où un autre outil (qBittorrent, navigateur…) dépose les installateurs.
    wrow = Adw.ActionRow(title="Dossier de téléchargements surveillé")
    wrow.set_subtitle_selectable(True)
    wchoose = Gtk.Button(label="Choisir…", valign=Gtk.Align.CENTER)
    woff = Gtk.Button(label="Désactiver", valign=Gtk.Align.CENTER)
    wrow.add_suffix(wchoose)
    wrow.add_suffix(woff)
    group.add(wrow)

    def show_watch(path: str) -> None:
        wrow.set_subtitle(path or "Désactivé")
        woff.set_visible(bool(path))

    def set_watch(path: str) -> None:
        config.set_value("watch_dir", path)
        show_watch(path)
        win.watch_now()

    def wchosen(dlg, res):
        try:
            folder = dlg.select_folder_finish(res)
        except Exception:  # annulé
            return
        if folder.get_path():
            set_watch(folder.get_path())

    def wchoose_cb(*_):
        dlg = Gtk.FileDialog(title="Dossier de téléchargements surveillé")
        current = config.load().get("watch_dir", "")
        if current and Path(current).is_dir():
            dlg.set_initial_folder(Gio.File.new_for_path(current))
        dlg.select_folder(win, None, wchosen)

    wchoose.connect("clicked", wchoose_cb)
    woff.connect("clicked", lambda *_: set_watch(""))
    show_watch(cfg.get("watch_dir", ""))
    return group


def _proton_group(cfg: dict) -> Adw.PreferencesGroup:
    group = Adw.PreferencesGroup(title="Proton")
    protons = config.list_protons()
    auto = Path(config.find_proton({**cfg, "proton": ""})).name
    names = [f"Automatique ({auto})"] + [p.name for p in protons]
    combo = Adw.ComboRow(title="Proton par défaut", model=Gtk.StringList.new(names))
    current = next((i + 1 for i, p in enumerate(protons) if str(p) == cfg.get("proton")), 0)
    combo.set_selected(current)

    def changed(c, _pspec):
        i = c.get_selected()
        config.set_value("proton", str(protons[i - 1]) if 0 < i <= len(protons) else "")
    combo.connect("notify::selected", changed)
    group.add(combo)
    return group


def _install_group(cfg: dict) -> Adw.PreferencesGroup:
    group = Adw.PreferencesGroup(title="Installation")
    for key, title, subtitle in SWITCHES:
        row = Adw.SwitchRow(title=title, subtitle=subtitle, active=bool(cfg.get(key)))
        row.connect("notify::active", lambda r, _p, key=key: config.set_value(key, r.get_active()))
        group.add(row)
    return group


def _saves_group(cfg: dict) -> Adw.PreferencesGroup:
    group = Adw.PreferencesGroup(title="Saves")
    switch = Adw.SwitchRow(title="Sauvegarde automatique", subtitle="Après chaque partie d'au moins 2 minutes",
                           active=bool(cfg.get("auto_backup")))
    keep = Adw.SpinRow.new_with_range(1, 50, 1)
    keep.set_title("Sauvegardes automatiques gardées par jeu")
    keep.set_value(int(cfg.get("auto_backup_keep", 5)))
    keep.set_sensitive(switch.get_active())

    def toggled(r, _p):
        config.set_value("auto_backup", r.get_active())
        keep.set_sensitive(r.get_active())
    switch.connect("notify::active", toggled)
    keep.connect("notify::value", lambda r, _p: config.set_value("auto_backup_keep", int(r.get_value())))
    group.add(switch)
    group.add(keep)
    return group


def present(win) -> None:
    cfg = config.load()
    dlg = Adw.PreferencesDialog(title="Préférences")
    page = Adw.PreferencesPage()
    page.add(_library_group(win, cfg))
    page.add(_proton_group(cfg))
    page.add(_install_group(cfg))
    page.add(_saves_group(cfg))
    dlg.add(page)
    dlg.present(win)
