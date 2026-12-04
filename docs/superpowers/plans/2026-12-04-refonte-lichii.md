# Refonte « façon Lichii » — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refaire la bibliothèque de FatMan (en-tête, bandeau, grille qui remplit la largeur) dans une palette sombre unique, avec la police Bowlby One et la nouvelle icône.

**Architecture:** Les calculs purs (colonnes, largeur de carte, couleur de la ligne d'état, taille des jaquettes) vont dans un nouveau module `fatman_games/layout.py`, testable sans GTK. Le style global (palette, couleurs nommées libadwaita, thème sombre forcé, police) va dans `fatman_games/theme.py`. Les widgets de la bibliothèque (en-tête, bandeau, carte, grille) quittent `ui.py` pour `fatman_games/library_view.py` ; `ui.py` garde la fenêtre, les actions et l'installation.

**Tech Stack:** Python 3, GTK4, libadwaita ≥ 1.6, PyGObject, fontconfig (ctypes), `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-04-refonte-lichii-design.md`

## Global Constraints

- GTK4 + libadwaita ≥ 1.6 ; aucune nouvelle dépendance Python.
- Thème sombre forcé : `Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)`.
- Palette exacte : fond `#141019` ; surfaces `#1e1826` ; bordures `#2c2436` ; texte `#f6f1f9` ; texte secondaire `#9a8fa6` (`#b3a9be` sur les surfaces) ; accent dégradé 120° `#ff9a4d` → `#ff4f6d` 55 % → `#d9338f` ; accent uni `#ff4f6d` ; « en cours » `#ffb547` ; « à faire » `#ff9db0`.
- Bowlby One seulement pour le logotype « FatMan » et le titre du bandeau ; repli silencieux sur la police système en gras.
- Tailles de jaquette de base : petite 140, moyenne 170, grande 210 px ; ratio 3:4 ; coins 14 px ; gouttière 20 px ; rangées 24 px.
- `Adw.Clamp` : `maximum_size=1600`, `tightening_threshold=1600`.
- Contour de focus/survol : 2,5 px `#ff4f6d`, décalé de 3 px.
- Aucune action perdue : chaque entrée actuelle du menu de carte et chaque bouton actuel de carte restent accessibles.
- Raccourcis inchangés : Ctrl+F, Ctrl+O, F5, Ctrl+Q, Ctrl+,.
- Pas de `clipPath` dans les SVG.
- Tests : `python3 -m unittest discover -s tests` doit rester vert (96 tests actuels + nouveaux). Les tests n'importent jamais `gi`.
- Tout sur `main`, commits en français, se terminant par `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Jamais de push.
- GTK ne tourne pas dans l'environnement de Claude : chaque tâche UI se termine par `python3 -m py_compile` sur les fichiers touchés et une liste de contrôle visuel pour l'utilisatrice.

## Review Focus

1. **Fenêtre très étroite (moins de 2 colonnes de base)** : la grille garde au moins 2 colonnes, les cartes rétrécissent sans descendre sous 110 px, rien ne déborde à droite. Test : `test_columns_minimum_two`.
2. **Simple clic puis double-clic sur une carte** : le simple clic ouvre la page de détail seulement après le délai de double-clic ; un double-clic lance le jeu sans pousser la page de détail. Contrôle visuel en tâche 6.
3. **Jeu sans jaquette** : la jaquette de repli (dégradé + nom) prend la même taille que les autres et suit la largeur calculée. Contrôle visuel en tâche 6.
4. **`cover_size` invalide dans config.json** (ancienne valeur, faute de frappe) : retombe sur « medium ». Test : `test_cover_size_unknown_falls_back`.
5. **Filtre sauvegardé `todo` sans jeu correspondant** : la pastille « À configurer » reste sélectionnée, le compteur affiche « aucun jeu », la case « Installer un jeu » reste visible. Test : `test_install_cell_always_passes_filter` (fonction pure `layout.cell_visible`).

---

### Task 1: Police, palette et thème sombre

**Files:**
- Create: `data/fonts/BowlbyOne-Regular.ttf`, `data/fonts/OFL.txt` (téléchargés)
- Create: `fatman_games/theme.py`
- Modify: `fatman_games/ui.py` (appel de `theme.apply()` dans `App.do_startup` ou au premier `_window`, retrait du chargement CSS du constructeur de `Window`)
- Modify: `fatman_games/pages/stats.py:26-27` (couleur des barres)
- Test: `tests/test_core.py` (classe `ThemeTests`)

**Interfaces:**
- Produces: `theme.ACCENT = "#ff4f6d"`, `theme.ACCENT_RGBA = (1.0, 0x4f/255, 0x6d/255)`, `theme.FONT_FILE: Path`, `theme.load_font() -> bool`, `theme.apply() -> None`, `theme.CSS: bytes` (toutes les règles de style de l'app, y compris celles que les tâches suivantes ajoutent).

- [ ] **Step 1: Télécharger la police** (accord donné par l'utilisatrice)

```bash
mkdir -p data/fonts
curl -fsSL -o data/fonts/BowlbyOne-Regular.ttf https://raw.githubusercontent.com/google/fonts/main/ofl/bowlbyone/BowlbyOne-Regular.ttf
curl -fsSL -o data/fonts/OFL.txt https://raw.githubusercontent.com/google/fonts/main/ofl/bowlbyone/OFL.txt
file data/fonts/BowlbyOne-Regular.ttf
```
Expected: `TrueType Font data`, taille autour de 60 Ko.

- [ ] **Step 2: Écrire les tests**

```python
class ThemeTests(unittest.TestCase):
    def test_font_file_shipped(self):
        from fatman_games import theme
        self.assertTrue(theme.FONT_FILE.is_file())

    def test_css_defines_palette(self):
        from fatman_games import theme
        css = theme.CSS.decode()
        for name, value in [("window_bg_color", "#141019"), ("view_bg_color", "#141019"),
                            ("card_bg_color", "#1e1826"), ("accent_bg_color", "#ff4f6d"),
                            ("accent_color", "#ff4f6d"), ("window_fg_color", "#f6f1f9")]:
            self.assertIn(f"@define-color {name} {value};", css)
```
`theme.py` ne doit importer `gi` que dans `load_font()` et `apply()`, pour que ces tests tournent sans GTK.

- [ ] **Step 3: Lancer, vérifier l'échec** — `python3 -m unittest tests.test_core.ThemeTests -v` → `ModuleNotFoundError: fatman_games.theme`.

- [ ] **Step 4: Implémenter `theme.py`**
  - `FONT_FILE = Path(__file__).resolve().parent.parent / "data/fonts/BowlbyOne-Regular.ttf"`.
  - `load_font()` : `ctypes.CDLL("libfontconfig.so.1")`, `FcConfigAppFontAddFile(None, path_bytes)` ; renvoie `False` sans exception si la bibliothèque ou le fichier manque.
  - `CSS` : les `@define-color` de la palette (`window_bg_color`, `window_fg_color`, `view_bg_color`, `view_fg_color`, `headerbar_bg_color` = `#141019`, `headerbar_fg_color`, `card_bg_color` = `#1e1826`, `popover_bg_color` = `#1e1826`, `dialog_bg_color` = `#1e1826`, `accent_bg_color`, `accent_color`, `accent_fg_color` = `#ffffff`, `borders` = `#2c2436`), puis les classes `.brand` (Bowlby One 22px) et `.display` (Bowlby One), puis les classes existantes de `ui.CSS` déplacées telles quelles (les pages détail et cover_picker utilisent `.hero`, `.hero-scrim`, `.hero-title`, `.hero-play`, `.cover-fallback`).
  - `apply()` : `FORCE_DARK`, `load_font()`, `Gtk.CssProvider` avec `CSS` au niveau `STYLE_PROVIDER_PRIORITY_APPLICATION`.
- [ ] **Step 5:** `ui.py` : supprimer `CSS` et le chargement du provider dans `Window.__init__` ; appeler `theme.apply()` une fois avant la création de la première fenêtre.
- [ ] **Step 6:** `pages/stats.py` : remplacer `get_accent_color_rgba()` (accent du système, pas celui du CSS) par `theme.ACCENT_RGBA`.
- [ ] **Step 7: Vérifier** — `python3 -m unittest discover -s tests` vert ; `python3 -m py_compile fatman_games/theme.py fatman_games/ui.py fatman_games/pages/stats.py`.
- [ ] **Step 8: Commit** — `git add data/fonts fatman_games/theme.py fatman_games/ui.py fatman_games/pages/stats.py tests/test_core.py` ; message « Thème : palette sombre FatMan, police Bowlby One ».

Contrôle visuel : toute l'app est sombre (fond `#141019`), boutons « suggested » roses, graphique des statistiques rose.

---

### Task 2: Calculs de mise en page et réglage `cover_size`

**Files:**
- Create: `fatman_games/layout.py`
- Modify: `fatman_games/config.py` (`DEFAULTS["cover_size"] = "medium"`)
- Test: `tests/test_core.py` (classe `LayoutTests`)

**Interfaces:**
- Produces:
  - `layout.COVER_SIZES = {"small": ("Petite", 140), "medium": ("Moyenne", 170), "large": ("Grande", 210)}`
  - `layout.GUTTER = 20`, `layout.ROW_GAP = 24`, `layout.MIN_CARD = 110`
  - `layout.cover_size(cfg: dict) -> str` — clé valide, sinon `"medium"`
  - `layout.grid_columns(avail: int, base: int, gutter: int = GUTTER) -> tuple[int, int]` — `(colonnes, largeur_carte)`
  - `layout.cover_height(width: int) -> int` — `round(width * 4 / 3)`
  - `layout.width_bucket(width: int) -> int` — arrondi au multiple de 10 supérieur
  - `layout.status_tone(game, running: bool, installing: bool, busy: bool) -> str` — `"muted" | "progress" | "todo"`
  - `layout.cell_visible(kind: str, matches: bool, query: str) -> bool` — `kind` vaut `"game"` ou `"install"`
  - `layout.FILTER_PILLS = {"all": "Tous", "never": "Jamais lancés", "todo": "À configurer"}`

- [ ] **Step 1: Écrire les tests**

```python
class LayoutTests(unittest.TestCase):
    def test_columns_fill_width(self):
        # 5*170 + 4*20 = 930 ≤ 1000 < 6 colonnes ; (1000 - 4*20) // 5 = 184
        self.assertEqual(layout.grid_columns(1000, 170), (5, 184))
        self.assertEqual(layout.grid_columns(1600, 140), (10, 142))

    def test_columns_minimum_two(self):
        cols, w = layout.grid_columns(200, 170)
        self.assertEqual(cols, 2)
        self.assertEqual(w, 110)                 # (200-20)/2 = 90 → plancher MIN_CARD

    def test_cover_height_and_bucket(self):
        self.assertEqual(layout.cover_height(180), 240)
        self.assertEqual(layout.width_bucket(171), 180)
        self.assertEqual(layout.width_bucket(180), 180)

    def test_cover_size_unknown_falls_back(self):
        self.assertEqual(layout.cover_size({"cover_size": "huge"}), "medium")
        self.assertEqual(layout.cover_size({"cover_size": "small"}), "small")
        self.assertEqual(layout.cover_size({}), "medium")

    def test_status_tone(self):
        G = lambda status: library.Game(...)  # construire comme dans LibraryTests
        self.assertEqual(layout.status_tone(G(library.READY), False, False, False), "muted")
        self.assertEqual(layout.status_tone(G(library.INSTALLING), False, True, False), "progress")
        self.assertEqual(layout.status_tone(G(library.FAILED), False, False, False), "todo")
        self.assertEqual(layout.status_tone(G(library.NEEDS_EXE), False, False, False), "todo")
        self.assertEqual(layout.status_tone(G(library.QUEUED), False, False, False), "todo")
        self.assertEqual(layout.status_tone(G(library.INSTALLING), False, False, False), "todo")  # interrompue
        self.assertEqual(layout.status_tone(G(library.READY), False, False, True), "progress")    # Patiente…

    def test_install_cell_always_passes_filter(self):
        self.assertTrue(layout.cell_visible("install", False, ""))
        self.assertFalse(layout.cell_visible("install", True, "zelda"))   # masquée pendant une recherche
        self.assertFalse(layout.cell_visible("game", False, ""))
        self.assertTrue(layout.cell_visible("game", True, ""))
```
Le test `test_status_tone` crée les `Game` avec le même constructeur que `LibraryTests` (lire `library.Game` pour les champs obligatoires) ; remplacer la lambda par cette construction.

Règle de `grid_columns` : `cols = max(2, (avail + gutter) // (base + gutter))`, `w = max(MIN_CARD, (avail - (cols - 1) * gutter) // cols)`.

- [ ] **Step 2: Lancer, vérifier l'échec** — `python3 -m unittest tests.test_core.LayoutTests -v`.
- [ ] **Step 3: Implémenter `layout.py`** (aucun import `gi`) et la valeur par défaut dans `config.DEFAULTS`.
- [ ] **Step 4: Vérifier** — suite complète verte.
- [ ] **Step 5: Commit** — « Bibliothèque : calculs de grille et taille des jaquettes ».

---

### Task 3: Jaquettes à largeur variable, avec cache

**Files:**
- Modify: `fatman_games/ui.py:111-138` (`_cover_texture`, `_CoverArt`) — déplacés dans `fatman_games/library_view.py` (créé ici)

**Interfaces:**
- Consumes: `layout.cover_height`, `layout.width_bucket`
- Produces:
  - `library_view.cover_texture(path: Path, width: int, scale: int) -> Gdk.Texture | None` — recadrage centré au ratio 3:4, rendu à `width_bucket(width) * scale` px de large ; cache `dict[(str(path), mtime, bucket, scale)] -> texture`, vidé pour un chemin quand son mtime change.
  - `library_view.CoverArt(Gtk.Widget)` avec `set_card_width(width: int)` : mesure `width × cover_height(width)` ; dessine la texture avec coins de 14 px (`snapshot.push_rounded_clip`), redemande une texture au cache si le palier change.
  - `library_view.FallbackCover(Gtk.Box)` avec le même `set_card_width`.

- [ ] **Step 1:** Créer `library_view.py` avec `cover_texture`, `CoverArt`, `FallbackCover` ; garder le commentaire HiDPI de `_CoverArt` (largeur naturelle ≠ taille de la texture).
- [ ] **Step 2:** Dans `ui.py`, `_cover` utilise ces classes à largeur fixe 170 en attendant la tâche 6 ; supprimer `CARD_W`, `CARD_H`, `_cover_texture`, `_CoverArt`.
- [ ] **Step 3: Vérifier** — `py_compile` + suite verte.
- [ ] **Step 4: Commit** — « Jaquettes : taille variable, coins arrondis, cache par palier ».

Contrôle visuel : jaquettes nettes en HiDPI, coins arrondis, aucune étirée.

---

### Task 4: En-tête de la bibliothèque

**Files:**
- Modify: `fatman_games/library_view.py` (ajout de `build_header`)
- Modify: `fatman_games/ui.py:181-205` (remplacement de la `Adw.HeaderBar` de la page Bibliothèque), `:405-427` (`_sort_menu` ne garde que `library.SORTS` ; `_set_filter` met à jour les pastilles)
- Modify: `fatman_games/theme.py` (styles `.app-header`, `.pill`, `.pill:checked`, `.round-btn`, `.search-field`, `.kbd-hint`)

**Interfaces:**
- Consumes: `layout.FILTER_PILLS`, `theme` (classes CSS)
- Produces: `library_view.build_header(win) -> tuple[Gtk.Widget, Gtk.SearchEntry, dict[str, Gtk.ToggleButton]]` — l'en-tête, le champ de recherche (remplace `win.search`) et les pastilles par clé de filtre.

Contenu, de gauche à droite (spec, « En-tête ») :
1. `Gtk.Image` de `data/fatman-games.svg` à 36 px + `Gtk.Label("FatMan", css_classes=["brand"])`.
2. Trois `Gtk.ToggleButton` groupés (`set_group`), classe `pill`, `action_name="win.filter"`, cible = clé ; infobulle = texte long de `library.FILTERS`.
3. Espace flexible.
4. `Gtk.SearchEntry` arrondi (`search-field`), placeholder « Rechercher un jeu » ; une étiquette `kbd-hint` « Ctrl F » en suffixe (`Gtk.Overlay` ou boîte), visible seulement quand le texte est vide.
5. Boutons ronds (`circular`, `round-btn`) : *Installer un jeu* (`list-add-symbolic`, `win.install`, classe `suggested-action`), *Statistiques* (`win.stats`), *Préférences* (`win.preferences`), puis `Gtk.MenuButton` « … » (`view-more-symbolic`) avec *Actualiser* (`win.refresh`) et *Mettre à jour tous les jeux dans Steam* (`win.steam-update-all`).

L'en-tête est un `Adw.HeaderBar` avec `show_title=False` dont on remplit `pack_start` / `title_widget` / `pack_end`, pour garder le déplacement de fenêtre et les boutons de fenêtre ; son fond prend `#141019` sans bordure basse.

- [ ] **Step 1:** Implémenter `build_header` et le CSS.
- [ ] **Step 2:** Brancher dans `Window.__init__` ; `set_key_capture_widget` reste sur la vue Bibliothèque ; les pages détail, Statistiques et Préférences gardent leur `Adw.HeaderBar` (aucun changement dans `pages/`).
- [ ] **Step 3:** `_sort_menu` : une seule section « Trier par ». Le bouton *Trier* rejoint la barre de bibliothèque en tâche 6 ; d'ici là il reste à sa place actuelle.
- [ ] **Step 4: Vérifier** — `py_compile` + suite verte ; `grep -n "win.stats\|win.preferences\|win.refresh\|win.steam-update-all\|win.install" fatman_games/library_view.py` montre les cinq actions.
- [ ] **Step 5: Commit** — « Bibliothèque : nouvel en-tête (logo, filtres en pastilles, recherche) ».

Contrôle visuel : logo + « FatMan » en Bowlby One, pastille active claire, Ctrl F visible dans le champ vide, la fenêtre se déplace en tirant l'en-tête.

---

### Task 5: Bandeau « Reprendre »

**Files:**
- Modify: `fatman_games/ui.py:576-612` (`_show_hero`) → `library_view.build_hero(win, game, kicker, running) -> Gtk.Widget`
- Modify: `fatman_games/theme.py` (`.hero-card`, `.hero-pill`, `.hero-facts`, `.hero-name`, `.play-pill`, `.hero-cover`)

**Interfaces:**
- Consumes: `library_view.cover_texture`, `win._hero_game` (inchangé)
- Produces: `library_view.build_hero(win, game: library.Game, kicker: str, running: bool) -> Gtk.Widget`

Mise en page (spec, « Bandeau ») : boîte horizontale sur fond `#1e1826`, coins 24 px. À gauche : pastille d'état (`kicker` ou « En cours de jeu »), ligne de faits (même texte qu'aujourd'hui), titre `display` ~54 px sur deux lignes au plus (`lines=2`, `ellipsize=END`), puis le bouton *Jouer*/*Arrêter* en pilule `play-pill` (fond `linear-gradient(120deg, #ff9a4d, #ff4f6d 55%, #d9338f)`) et un `Gtk.MenuButton` rond « … » avec le menu du jeu (réutiliser la construction du menu de carte, extraite en `ui.Window._game_menu(g) -> Gio.Menu` dans cette tâche). À droite : `CoverArt` de largeur 172 (hauteur 230) avec ombre. Plus d'image floutée : `_hero_texture` est supprimé ; le bandeau s'affiche dès qu'un jeu `READY` existe, même sans jaquette (repli `FallbackCover`).

- [ ] **Step 1:** Extraire `_game_menu(g)` de `_card` (même contenu exact qu'aujourd'hui, plus *Réessayer avec la fenêtre* pour `FAILED` et *Choisir le .exe* pour `NEEDS_EXE`/`INSTALLING` interrompu, en première section).
- [ ] **Step 2:** Implémenter `build_hero` ; `_show_hero` le place dans `hero_slot` ; visibilité inchangée (masqué pendant une recherche, absent sans jeu prêt).
- [ ] **Step 3: Vérifier** — `py_compile` + suite verte ; `grep -n "_hero_texture" -r fatman_games` ne renvoie rien.
- [ ] **Step 4: Commit** — « Bibliothèque : bandeau Reprendre redessiné ».

Contrôle visuel : titre en Bowlby One, bouton Jouer en dégradé, jaquette à droite, « … » ouvre le menu du jeu.

---

### Task 6: Grille qui remplit la largeur, cartes et interactions

**Files:**
- Modify: `fatman_games/library_view.py` (ajout de `GridHost`, `build_card`, `build_install_cell`)
- Modify: `fatman_games/ui.py` (`refresh`, `_card` → `build_card`, `_filter`, `_on_card_key`, barre de bibliothèque, `Adw.Clamp` 1600)
- Modify: `fatman_games/theme.py` (`.card-name`, `.status-muted`, `.status-progress`, `.status-todo`, `.cover-action`, `.cover-play`, `.install-cell`, `.grad-progress`, focus)

**Interfaces:**
- Consumes: `layout.grid_columns`, `layout.COVER_SIZES`, `layout.cover_size`, `layout.status_tone`, `layout.cell_visible`, `CoverArt.set_card_width`, `win._game_menu`
- Produces:
  - `library_view.GridHost(Gtk.Widget)` : contient le `Gtk.FlowBox` ; dans `do_size_allocate`, calcule `grid_columns(width, base)` et, si le résultat change, fixe `min/max_children_per_line = cols` et appelle `set_card_width(w)` sur chaque carte via `GLib.idle_add` (jamais pendant l'allocation). `set_base(base: int)` relance le calcul.
  - `library_view.build_card(win, g) -> Gtk.Widget` avec `set_card_width(w)`.
  - `library_view.build_install_cell(win) -> Gtk.Widget` avec `set_card_width(w)`.

Carte (spec, « Grille ») — aucun fond de carte :
- `Gtk.Overlay` sur la jaquette : pastilles existantes (« Patiente… », « Installation », « En attente », « Échec », « En jeu », attente Steam) en bas à gauche ; barre de progression fine `grad-progress` en bas pendant l'installation (les `self.progress` existants pointent sur cette barre et sur la ligne d'état) ;
- **boutons visibles** : `FAILED` → bouton *Réessayer* (`win.retry-install`) ; `NEEDS_EXE` ou installation interrompue → *Choisir le .exe* (`win.change-exe`), tous deux en bas de la jaquette, toujours visibles ; jeu prêt → bouton rond Jouer centré (`cover-play`, opacité 0, 1 au survol de la carte et au focus) ; jeu en cours → bouton rond Arrêter au même endroit, toujours visible ;
- bouton « … » au survol en haut à droite de la jaquette (`Gtk.MenuButton`, `win._game_menu(g)`), opacité 0 hors survol/focus ;
- clic droit sur la carte : ouvre le même menu (`Gtk.PopoverMenu` attaché à la carte) ;
- dessous : nom (`card-name`, une ligne, `ellipsize=END`, infobulle = nom), puis ligne d'état colorée par `status_tone` avec les textes actuels de `_card`.

Interactions :
- simple clic sur la carte : page de détail, différée de `Gtk.Settings.get_default().props.gtk_double_click_time` ms ; un second clic dans ce délai annule la page et lance `win.play` si le jeu est prêt et arrêté ;
- `_on_card_key` : inchangé (Entrée = jouer, Espace = détail) ;
- focus clavier et survol : `outline: 2.5px solid #ff4f6d; outline-offset: 3px;` sur la jaquette.

Dernière case : `build_install_cell`, bordure pointillée `#2c2436`, icône `list-add-symbolic` et « Installer un jeu », même ratio que les jaquettes ; activation → `win.install`. Son `FlowBoxChild` porte `cell_kind = "install"` ; `_filter` utilise `layout.cell_visible`. Elle n'est pas comptée dans le nombre de jeux.

Barre de bibliothèque : « Bibliothèque » + compteur, puis à droite `Gtk.MenuButton` *Trier* (libellé = `library.SORTS[sort_key]`, menu `_sort_menu`) et `Gtk.MenuButton` *Taille* (actions `win.cover-size` à état, valeurs `small`/`medium`/`large`, libellés de `COVER_SIZES`) ; changer la taille enregistre `config.set_value("cover_size", key)` et appelle `GridHost.set_base`.

`refresh` : supprime `set_max_children_per_line(len(games))` ; `Adw.Clamp(maximum_size=1600, tightening_threshold=1600)` ; FlowBox `homogeneous=True`, `halign=FILL`, `column_spacing=layout.GUTTER`, `row_spacing=layout.ROW_GAP`.

- [ ] **Step 1:** Implémenter `GridHost`, `build_card`, `build_install_cell` et le CSS.
- [ ] **Step 2:** Brancher dans `ui.py` (barre, `refresh`, `_filter`, `_update_count`, action `cover-size`) ; supprimer `_card` et le CSS devenu mort.
- [ ] **Step 3: Vérifier l'absence d'action perdue** — pour chaque action de la liste `for name, cb in [...]` de `Window.__init__`, `grep` montre au moins un point d'accès dans `library_view.py`, `ui.py` (`_game_menu`) ou `pages/detail.py`.
- [ ] **Step 4: Vérifier** — `py_compile` + suite verte.
- [ ] **Step 5: Commit** — « Bibliothèque : grille pleine largeur, nouvelles cartes, case Installer un jeu ».

Contrôle visuel (utilisatrice) :
- fenêtre 1100 px, puis plein écran, puis très étroite : aucune marge vide à droite, au moins 2 colonnes ;
- *Taille* petite/moyenne/grande change le nombre de colonnes et survit à un redémarrage ;
- jeu sans jaquette : même taille que les autres ;
- simple clic → détail après un court délai ; double-clic → le jeu se lance sans ouvrir la page ;
- jeu en échec : bouton *Réessayer* visible ; jeu sans .exe : *Choisir le .exe* visible ;
- survol d'un jeu prêt : bouton Jouer rond au centre et « … » en haut à droite ;
- Tab au clavier : contour rose sur la carte ciblée ;
- filtre « À configurer » sans jeu : « aucun jeu », case Installer un jeu visible.

---

### Task 7: Icône, documentation et contrôle final

**Files:**
- Commit: `data/fatman-games.svg` (déjà modifié), `docs/superpowers/specs/2026-12-04-refonte-lichii-design.md`, ce plan
- Modify: `README.md` si la bibliothèque y est décrite (captures ou texte « Trier et filtrer »)

- [ ] **Step 1:** `grep -n "clipPath" data/fatman-games.svg` → aucune ligne.
- [ ] **Step 2:** `grep -rn "Trier et filtrer\|CARD_W\|_hero_texture" fatman_games README.md` → aucune ligne ; corriger sinon.
- [ ] **Step 3:** Suite complète verte.
- [ ] **Step 4: Commit** — « Nouvelle icône FatMan et documents de la refonte ».
- [ ] **Step 5:** Demander à l'utilisatrice de lancer `./install.sh` puis l'app, et de parcourir les contrôles visuels des tâches 1 à 6.
