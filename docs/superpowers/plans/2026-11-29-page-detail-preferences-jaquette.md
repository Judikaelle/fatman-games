# Page de détail, préférences, choix de la jaquette — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Une page par jeu (clic sur la jaquette), une fenêtre Préférences pour tout `config.json`, et le choix de la jaquette depuis l'appli.

**Architecture:** La logique testable (recherche boutique, changement d'appid, jaquette personnalisée, écriture d'un réglage) va dans `covers.py`, `library.py` et `config.py`. Les vues GTK vont dans un nouveau paquet `fatman_games/pages/` (`detail.py`, `preferences.py`, `cover_picker.py`) qui reçoit la fenêtre et passe par ses actions `win.*`. La fenêtre devient un `Adw.NavigationView` : la bibliothèque est la page racine, la page du jeu glisse par-dessus.

**Tech Stack:** Python 3, GTK4 / libadwaita ≥ 1.6 (déjà requis : `Adw.Spinner`), PyGObject, unittest.

**Spec:** `docs/superpowers/specs/2026-11-29-page-detail-preferences-jaquette-design.md`

## Global Constraints

- Textes d'interface en français, tutoiement, ton du README.
- Aucune nouvelle dépendance.
- Seul le texte cherché est envoyé à la boutique Steam (`storesearch`), comme aujourd'hui.
- Toute écriture de `game.json` depuis un fil d'arrière-plan passe par `library.update_fields` (jamais `save()` d'un objet chargé plus tôt).
- GTK seulement sur le fil principal (`GLib.idle_add` depuis les fils).
- Rien ne se perd du menu ⋮ : chaque action retirée du menu est sur la page de détail.
- Le bouton « Jouer » reste sur la carte.
- Le GTK ne démarre pas dans l'environnement d'agent : vérification par `python3 -m py_compile` ; l'utilisateur fait le contrôle visuel.
- Tests : `python3 -m unittest discover -s tests`.

## Reporté au plan 4-10

- Taille sur le disque dans la ligne d'informations (champ `disk_size`, point 7).
- Groupe *Saves* des Préférences (sauvegarde automatique, point 8).
- Entrée = Jouer sur une carte (point 6) : ici Entrée/Espace ouvrent la page du jeu.

## Review Focus

- Jaquette personnalisée puis « Mettre à jour dans Steam » ou relance de l'appli : `cover.jpg` personnalisée n'est jamais réécrite → `test_custom_cover_survives_fetch` (Task 1).
- Changement d'appid vers un jeu sans logo ni illustration : les anciens `logo.png`/`hero.jpg`/`header.jpg` disparaissent, aucun mélange de deux jeux → `test_set_appid_replaces_all_art` (Task 1).
- Recherche boutique sans réseau ou réponse vide : liste vide, aucune exception → `test_search_offline` (Task 1).
- Changement du dossier des jeux vers un dossier inexistant : il est créé à la première installation, la bibliothèque s'affiche vide sans erreur → vérification manuelle (Task 3).
- Page de détail ouverte sur un jeu désinstallé ou renommé entre-temps : retour à la bibliothèque sans exception → Task 2 Step 5.

---

### Task 1: Logique de la jaquette et des réglages

**Files:**
- Modify: `fatman_games/library.py` (champ), `fatman_games/covers.py`, `fatman_games/config.py`
- Test: `tests/test_core.py` (nouvelle classe `CoverPickTests`, `ConfigTests`)

**Interfaces:**
- Produces:
  - `Game.cover_custom: bool = False` (jaquette choisie par l'utilisateur : jamais écrasée).
  - `covers.search(term: str) -> list[dict]` : chaque élément `{"appid": int, "name": str, "image": str}` (`image` = `tiny_image` de `storesearch`) ; `[]` sur `OSError`/`ValueError`.
  - `covers.set_appid(game, appid: int) -> None` : `update_fields(steam_appid=appid, cover_checked=False, hero_checked=False)`, supprime `hero.jpg`, `header.jpg`, `logo.png` et `cover.jpg` (sauf si `cover_custom`), puis `ensure_art(game)`.
  - `covers.use_custom_cover(game, jpeg: bytes) -> None` : écrit `cover.jpg` (écriture atomique `.tmp` puis `replace`), `update_fields(cover_custom=True, cover_checked=True)`. Lève `ValueError` si `jpeg` ne commence pas par `b"\xff\xd8\xff"`.
  - `covers.reset_cover(game) -> bool` : `update_fields(cover_custom=False, cover_checked=False)`, supprime `cover.jpg`, puis `fetch(game)` ; renvoie le résultat de `fetch`.
  - `covers.fetch` et l'étape « jaquette » de `ensure_art` ne font rien si `game.cover_custom`.
  - `config.set_value(key: str, value) -> dict` : charge, modifie une clé, enregistre, renvoie la configuration.

- [ ] **Step 1: Tests**
  - `test_custom_cover_survives_fetch` : `use_custom_cover(g, b"\xff\xd8\xffperso")` → `cover.jpg` contient `perso`, `cover_custom` vrai après relecture ; `fetch(g)` avec `_get` patché renvoyant une autre image → `cover.jpg` inchangé ; `ensure_art(g)` idem.
  - `test_custom_cover_rejects_non_jpeg` : `use_custom_cover(g, b"PNG...")` lève `ValueError`, rien d'écrit.
  - `test_set_appid_replaces_all_art` : jeu avec `cover.jpg`, `hero.jpg`, `header.jpg`, `logo.png` ; `ensure_art` patché pour ne rien télécharger → après `set_appid(g, 42)` : `steam_appid == 42` relu sur disque, les quatre fichiers absents, `cover_checked` et `hero_checked` faux. Avec `cover_custom` vrai : `cover.jpg` conservé.
  - `test_reset_cover` : `cover_custom` vrai, `fetch` patché → `reset_cover` supprime le fichier, remet `cover_custom` à faux et appelle `fetch`.
  - `test_search` : `_get` renvoie `{"items":[{"id":7,"name":"Jeu","tiny_image":"https://x/t.jpg"}]}` → `[{"appid": 7, "name": "Jeu", "image": "https://x/t.jpg"}]`.
  - `test_search_offline` : `_get` lève `OSError` → `[]`.
  - `ConfigTests.test_set_value` : `CONFIG_DIR`/`CONFIG_FILE` patchés vers un dossier temporaire ; `set_value("auto_steam", False)` puis `load()["auto_steam"] is False`, les autres clés gardent leur valeur par défaut.
- [ ] **Step 2: Échec attendu** — `AttributeError` (`search`, `set_appid`…).
- [ ] **Step 3: Implémenter.**
- [ ] **Step 4: Tests** → `OK`.
- [ ] **Step 5: Commit** — `git commit -m "Jaquette : recherche, changement de jeu, image personnalisée"`.

### Task 2: Navigation et page de détail

**Files:**
- Create: `fatman_games/pages/__init__.py` (vide), `fatman_games/pages/detail.py`
- Modify: `fatman_games/ui.py`

**Interfaces:**
- Consumes: actions existantes `win.play`, `win.stop`, `win.settings`, `win.steam`, `win.steam-update`, `win.steam-cancel`, `win.backup`, `win.restore`, `win.open-dir`, `win.install-log`, `win.run-log`, `win.change-exe`, `win.delete-repack`, `win.uninstall` ; `_hero_texture` et `timefmt`.
- Produces:
  - `pages.detail.build(win, game) -> Adw.NavigationPage` (tag `"detail"`, titre = nom du jeu).
  - `Window.show_detail(slug: str) -> None` ; action `win.details` (paramètre slug) ; `Window.detail_slug: str | None` (jeu affiché, `None` sur la bibliothèque).
  - `Window.restore_archive(slug: str, archive: Path) -> None` (le contenu de `on_response` de `_restore`, extrait).
  - Action `win.cover-picker` (paramètre slug), enregistrée ici avec un rappel vide remplacé en Task 4 : la page de détail y renvoie.

- [ ] **Step 1: Coquille de navigation** : `self.nav = Adw.NavigationView()` ; la `ToolbarView` actuelle devient l'enfant d'une `Adw.NavigationPage(title="FatMan Games", tag="library")` ajoutée à `self.nav` ; `self.toasts.set_child(self.nav)`. Signal `popped` → `self.detail_slug = None`.
- [ ] **Step 2: Ouverture** : clic simple sur la jaquette (`GestureClick` `released`, `n == 1`) → `show_detail` ; supprimer le double-clic « Jouer » ; `self.grid.connect("child-activated", …)` → `show_detail` du slug de la carte (Entrée/Espace au clavier). Le bouton « Jouer » de la carte ne change pas. Le bouton « précédent » de la souris (bouton 8) sur la page de détail revient en arrière (`Gtk.GestureClick(button=8)` → `self.nav.pop()`).
- [ ] **Step 3: `pages/detail.py`** (une colonne `Adw.Clamp` de 720 px dans un `Gtk.ScrolledWindow`, sous une `Adw.ToolbarView` avec son propre `Adw.HeaderBar`) :
  - En-tête 260 px : `_hero_texture(g)` en `Gtk.Picture` COVER (sinon le dégradé `.cover-fallback`), `logo.png` (hauteur max 120 px) ou le nom en `.hero-title`, et un grand bouton Jouer / Arrêter (`win.play`/`win.stop`) ; pas de bouton si le jeu n'est pas `READY`.
  - Ligne d'informations : `duration` total (si ≥ 60 s), « Dernière partie <since> », « Installé le <date> », Proton (`Path(g.proton).name` ou `Par défaut (<nom>)`).
  - Groupe *Steam* : sous-titre « Dans ta bibliothèque Steam » / « En attente de Steam » / « Pas dans Steam » ; boutons selon l'état (`steam-update` + `steam` « Retirer », `steam-cancel`, ou `steam` « Ajouter »).
  - Groupe *Saves* : `saves.backups(slug)[:5]`, une `Adw.ActionRow` par archive (date lisible, taille) avec bouton « Restaurer » → `win.restore_archive(slug, archive)` (appel direct) après confirmation (`Adw.AlertDialog` « Ferme le jeu avant. ») ; lignes « Sauvegarder maintenant » (`win.backup`) et « Toutes les sauvegardes… » (`win.restore`). Sans sauvegarde : « Aucune sauvegarde pour l'instant ».
  - Groupe *Réglages* : ligne activable → `win.settings`.
  - Groupe *Jaquette* : ligne « Changer la jaquette… » → `win.cover-picker`.
  - Groupe *Avancé* : Ouvrir le dossier, Journal d'installation, Journal du dernier lancement, Changer le .exe…, Forcer l'arrêt, Supprimer l'installateur…, Désinstaller… (classe `error`).
- [ ] **Step 4: Menu ⋮ allégé** : sections `[Réglages…, Ajouter à Steam / Retirer de Steam]`, `[Ouvrir le dossier]`, `[Désinstaller…]`. Pour un jeu en attente, l'entrée Steam est « Annuler l'ajout à Steam ».
- [ ] **Step 5: Mise à jour** : à la fin de `refresh()`, si `self.detail_slug` est défini, reconstruire le contenu de la page (relecture `library.get`) ; si le jeu n'existe plus, `self.nav.pop_to_tag("library")`. Désinstaller depuis la page revient à la bibliothèque.
- [ ] **Step 6: Vérifier** — `python3 -m py_compile fatman_games/ui.py fatman_games/pages/detail.py` ; tests → `OK`.
- [ ] **Step 7: Commit** — `git commit -m "Page de détail du jeu et menu ⋮ allégé"`.

### Task 3: Préférences

**Files:**
- Create: `fatman_games/pages/preferences.py`
- Modify: `fatman_games/ui.py` (menu principal, action, raccourci)

**Interfaces:**
- Consumes: `config.load`, `config.set_value`, `config.list_protons`, `config.find_proton`, `config.games_dir`.
- Produces: `pages.preferences.present(win) -> None` ; action `win.preferences` ; raccourci `<Control>comma` (`app.set_accels_for_action`).

- [ ] **Step 1: Dialogue** `Adw.PreferencesDialog(title="Préférences")`, une page, chaque changement appelle `config.set_value` aussitôt :
  - *Bibliothèque* : `Adw.ActionRow` « Dossier des jeux », sous-titre = chemin, bouton « Changer… » (`Gtk.FileDialog.select_folder`) ; après changement, toast « Les jeux déjà installés restent dans l'ancien dossier. » et `win.refresh()`.
  - *Proton* : `Adw.ComboRow` « Proton par défaut », « Automatique (<nom trouvé>) » puis `list_protons()` ; écrit `""` ou le chemin.
  - *Installation* (`Adw.SwitchRow`, sous-titres courts) : `auto_install` « Installation automatique », `delete_installer` « Supprimer l'installateur à la fin », `auto_steam` « Ajouter à Steam », `mute_installer` « Couper la musique des installateurs », `block_installer_web` « Bloquer les pages web de l'installateur », `skip_installer_extras` « Ne pas lancer QuickSFV ni DirectX », `hide_installer_windows` « Cacher les fenêtres de l'installateur ».
- [ ] **Step 2: Menu principal** : « Préférences » en premier, puis la section existante Steam ; raccourci `Ctrl+,`.
- [ ] **Step 3: Vérifier** — `py_compile` ; tests → `OK`.
- [ ] **Step 4: Commit** — `git commit -m "Fenêtre Préférences"`.

### Task 4: Choisir la jaquette

**Files:**
- Create: `fatman_games/pages/cover_picker.py`
- Modify: `fatman_games/ui.py` (action `win.cover-picker`)

**Interfaces:**
- Consumes: `covers.search`, `covers.set_appid`, `covers.use_custom_cover`, `covers.reset_cover` (Task 1) ; `Window.show_detail`, `Window._steam_sync`, `library.update_fields`.
- Produces: `pages.cover_picker.present(win, slug: str) -> None`.

- [ ] **Step 1: Dialogue** `Adw.Dialog` (titre « Jaquette de <nom> », 520×600) : `Gtk.SearchEntry` pré-rempli avec le nom ; recherche dans un fil 400 ms après la dernière frappe (`GLib.timeout_add`) ; résultats en `Gtk.ListBox` (vignette téléchargée dans le fil avec `covers._get`, nom) ; « Aucun résultat » / « Pas de connexion » si vide.
- [ ] **Step 2: Choix d'un résultat** : dans un fil, `covers.set_appid(g, appid)` ; puis sur le fil principal : si `g.steam_shortcut`, `library.update_fields(g, steam_pending=True)` et `win._steam_sync(prompt=True)` ; `win.refresh()` ; toast « Jaquette de <nom> mise à jour. » ; fermer le dialogue.
- [ ] **Step 3: « Choisir une image… »** : `Gtk.FileDialog` filtré (PNG, JPEG, WebP) ; `GdkPixbuf.Pixbuf.new_from_file` puis `save_to_bufferv("jpeg", ["quality"], ["92"])` → `covers.use_custom_cover` ; même suite que Step 2. Image illisible : toast « Image illisible. »
- [ ] **Step 4: « Revenir à l'automatique »** (visible si `cover_custom`) : `covers.reset_cover` dans un fil, même suite.
- [ ] **Step 5: Vérifier** — `py_compile` ; tests → `OK`.
- [ ] **Step 6: Commit** — `git commit -m "Choix de la jaquette depuis l'appli"`.

### Task 5: README

**Files:**
- Modify: `README.md`

- [ ] **Step 1:** « Les cartes » : clic sur la jaquette = page du jeu (plus de double-clic pour jouer) ; « Jaquette » : changement depuis la page du jeu (résultat de la boutique, image du disque, retour à l'automatique), plus besoin de remplacer `cover.jpg` à la main.
- [ ] **Step 2:** Le tableau « Menu ⋮ » devient « Page du jeu » (toutes les actions) + une ligne sur le menu ⋮ réduit.
- [ ] **Step 3:** « Configuration » : les réglages se changent dans *Préférences* (`Ctrl+,`) ; `config.json` reste possible à la main.
- [ ] **Step 4:** « Développement » : `pages/` (détail, préférences, choix de jaquette).
- [ ] **Step 5: Commit** — `git commit -m "README : page du jeu, préférences, jaquette"`.
