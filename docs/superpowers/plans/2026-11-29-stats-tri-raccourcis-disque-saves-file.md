# Statistiques, tri, raccourcis, espace disque, saves auto, file d'installation, dossier surveillé — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Les propositions 4 à 10 : historique et statistiques de jeu, tri et filtres de la bibliothèque, raccourcis clavier, espace disque, sauvegarde automatique des saves, file d'installation, dossier de téléchargements surveillé. S'y ajoutent les trois points reportés du plan 1-3 : taille sur la page du jeu, groupe *Saves* des Préférences, Entrée = Jouer.

**Architecture:** Toute la logique testable va dans des modules sans GTK :
- `stats.py` : sessions et calculs ;
- `disk.py` : tailles et espace libre ;
- `installqueue.py` : file d'installation ;
- `watch.py` : dossier surveillé ;
- ajouts dans `saves.py`, `library.py`, `config.py` et `proton.play`.

Les vues GTK restent dans `ui.py` et `fatman_games/pages/`, la nouvelle page étant `pages/stats.py`. Elles appellent ces modules depuis des fils d'arrière-plan.

**Tech Stack:** Python 3, GTK4 / libadwaita ≥ 1.6, PyGObject, Cairo (déjà fourni par GTK), unittest.

**Spec:** `docs/superpowers/specs/2026-11-29-stats-tri-raccourcis-disque-saves-file-design.md`

## Global Constraints

- **Textes et dépendances**
  - Textes d'interface en français, avec le tutoiement et le ton du README.
  - Aucune nouvelle dépendance. L'histogramme est dessiné avec Cairo dans un `Gtk.DrawingArea`.
- **Concurrence**
  - Toute écriture de `game.json` depuis un fil d'arrière-plan ou un autre processus passe par `library.update_fields`, jamais par `save()` d'un objet chargé plus tôt. `proton.play` relit le jeu avant d'écrire, comme aujourd'hui.
  - GTK seulement sur le fil principal (`GLib.idle_add` depuis les fils).
- **Temps de jeu**
  - Le total de jeu reste `game.playtime`. `sessions.jsonl` ne sert qu'aux périodes (semaine, mois, 12 mois, top 5).
- **Saves automatiques**
  - Une sauvegarde automatique est faite après une partie d'au moins **120 s**, si `auto_backup` est vrai.
  - On garde les `auto_backup_keep` dernières (5 par défaut). Les sauvegardes manuelles et celles d'avant désinstallation ne sont jamais supprimées.
  - Une erreur est notée dans `last-run.log` et n'empêche jamais le temps de jeu d'être compté.
- **Espace disque et file**
  - Avertissement d'espace si `libre < 2,5 × taille de l'installateur`. Il ne bloque jamais.
  - Un seul installateur tourne à la fois. La file est sur le disque (état `queued`) et reprend au lancement suivant.
- **Dossier surveillé**
  - Désactivé par défaut (`watch_dir` vide). Passage toutes les **30 s**, sur deux niveaux. Fichiers partiels : `.!qB`, `.part`, `.crdownload` (comparaison en minuscules).
- **Réglages et vérifications**
  - Nouvelles clés de `config.json` : `auto_backup` (True), `auto_backup_keep` (5), `sort` ("recent"), `filter` ("all"), `watch_dir` ("").
  - Le GTK ne démarre pas dans l'environnement d'agent : vérification par `python3 -m py_compile` ; l'utilisateur fait le contrôle visuel.
  - Tests : `python3 -m unittest discover -s tests` (tout dans `tests/test_core.py`, avec la convention existante de `config.CONFIG_FILE` patché vers un dossier temporaire).
- **Git**
  - Messages de commit en français.
  - Jamais `git add -A`, `git add .` ni `-f`. Rien sous `.superpowers/`.

## Décision prise en écrivant le plan (s'écarte de la spec)

La spec nomme les sauvegardes automatiques `<id>-auto-AAAAMMJJ-HHMMSS.tar.gz`. Ce nom pose un problème : les sauvegardes manuelles d'un jeu dont l'identifiant serait `<id>-auto` (par exemple `jeu-auto-20261129-120000.tar.gz`) seraient prises pour des sauvegardes automatiques de `<id>`, puis supprimées par le nettoyage.

On utilise donc `<id>-AAAAMMJJ-HHMMSS-auto.tar.gz`. Aucun identifiant de jeu ne finit par un horodatage, donc ce nom ne peut pas se confondre avec celui d'un autre jeu. Rien d'autre ne change : seul le nom du fichier diffère.

## Review Focus

- **`sessions.jsonl` tronqué** (le jeu ou le PC s'arrête pendant l'écriture) : la ligne abîmée est ignorée et les statistiques des autres sessions restent justes. → `test_sessions_skip_bad_lines` (Task 1)
- **Sauvegarde automatique qui échoue** (disque plein, profil absent) : le temps de jeu est quand même ajouté et l'erreur est dans `last-run.log`. → `test_play_auto_backup_error_keeps_playtime` (Task 2)
- **Nettoyage des sauvegardes automatiques** : il ne supprime jamais une sauvegarde manuelle, ni celle d'un autre jeu dont l'identifiant commence pareil (`jeu` / `jeu-2` / `jeu-auto`). → `test_prune_auto_spares_manual_and_other_games` (Task 2)
- **Installateur supprimé ou déplacé avant son tour** : le jeu passe en *Échec* avec « Installateur introuvable » et le suivant démarre. → `test_take_next_skips_missing_installer` (Task 6)
- **Téléchargement en cours dans le dossier surveillé** (taille qui change, fichier `.!qB` à côté) : rien n'est proposé avant la fin. → `test_watch_waits_for_complete_download` (Task 7)

---

### Task 1: Sessions et calculs de statistiques

**Files:**
- Create: `fatman_games/stats.py`
- Modify: `fatman_games/proton.py` (`play` enregistre la session)
- Test: `tests/test_core.py` (classe `StatsTests`)

**Interfaces:**
- Produces:
  - `stats.SESSIONS = "sessions.jsonl"`
  - `stats.record(game_dir: Path, start: float, end: float) -> None` ajoute la ligne `{"start": start, "end": end}` plus `\n` en mode `a`. Elle ne lève pas sur `OSError`.
  - `stats.load(game_dir: Path) -> list[tuple[float, float]]` renvoie les sessions valides (deux nombres, `end > start`). Les lignes illisibles sont ignorées ; un fichier absent donne `[]`.
  - `stats.overlap(sessions, a: float, b: float) -> float` donne les secondes jouées dans `[a, b)`, en coupant les sessions qui débordent.
  - `stats.week_start(now: float) -> float` : lundi 00:00, heure locale.
  - `stats.month_start(now: float) -> float` : le 1ᵉʳ à 00:00, heure locale.
  - `stats.months(now: float, n: int = 12) -> list[tuple[str, float, float]]` : `(libellé, début, fin)` du plus ancien au mois en cours. Les libellés viennent de `MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]`.
  - `stats.summary(games: list[Game], now: float) -> dict` renvoie les clés :
    - `week`, `month` : secondes, tous jeux ;
    - `total` : somme des `playtime` ;
    - `top` : jusqu'à 5 `(Game, secondes)` sur `[now − 30 j, now)`, par ordre décroissant, sans les jeux à 0 ;
    - `months` : 12 `(libellé, secondes)`.
  - `stats.game_summary(game: Game, now: float) -> dict` renvoie les clés `week` et `months` (même format) pour un seul jeu.
  - `proton.play` : dans le `finally`, après la mise à jour de `playtime`, appelle `stats.record(game.dir, started, ended)`, où `ended` est le même `time.time()` que celui qui sert au calcul du temps.

- [ ] **Step 1: Tests**
  Toutes les dates sont construites avec `time.mktime((AAAA, MM, JJ, h, m, s, 0, 0, -1))` pour suivre le fuseau local.
  - `test_record_and_load` : deux `record`, puis `load` renvoie les deux tuples dans l'ordre.
  - `test_sessions_skip_bad_lines` : une ligne valide, puis `{"start": 5`, puis une ligne `{"start": 10, "end": 3}`, puis une ligne valide. `load` renvoie les deux valides.
  - `test_overlap_splits_at_midnight_between_months` : une session du 31/10/2026 23:00 au 01/11/2026 01:00. `overlap` donne `3600` sur octobre et `3600` sur novembre.
  - `test_week_and_month_start` : pour le mercredi 18/11/2026 15:00, `week_start` tombe le lundi 16/11 00:00 et `month_start` le 01/11 00:00.
  - `test_months_labels` : pour `now` = 15/03/2026, 12 entrées. La première est `"avr."` (avril 2025), la dernière `"mars"`. Les bornes se suivent (`fin[i] == début[i+1]`).
  - `test_summary_top5_and_total` :
    - Données : 6 jeux (`library.create` dans un dossier temporaire), chacun avec `playtime` et des sessions dans les 30 derniers jours ; un 7ᵉ n'a qu'une session vieille de 40 jours.
    - `top` a 5 éléments triés, sans le 7ᵉ.
    - `total` = somme des `playtime`, même pour un jeu sans session.
- [ ] **Step 2: Échec attendu** : `ModuleNotFoundError: fatman_games.stats`.
- [ ] **Step 3: Implémenter `stats.py` et l'appel dans `proton.play`.**
- [ ] **Step 4: Tests**, résultat attendu : `OK`.
- [ ] **Step 5: Commit** : `git commit -m "Statistiques : sessions de jeu et calculs (semaine, mois, top 5, 12 mois)"`.

### Task 2: Sauvegarde automatique des saves

**Files:**
- Modify: `fatman_games/saves.py`, `fatman_games/proton.py`, `fatman_games/config.py`, `fatman_games/ui.py` (`_restore` : libellés), `fatman_games/pages/detail.py` (`_archive_label`), `fatman_games/pages/preferences.py` (groupe *Saves*)
- Test: `tests/test_core.py` (classe `AutoSaveTests`)

**Interfaces:**
- Consumes: `proton.play` (Task 1).
- Produces:
  - `config.DEFAULTS["auto_backup"] = True` et `config.DEFAULTS["auto_backup_keep"] = 5`.
  - `saves.AUTO_MIN_SECONDS = 120`.
  - `saves.backup(game, auto: bool = False) -> Path | None`. Avec `auto`, le nom est `<slug>-AAAAMMJJ-HHMMSS-auto.tar.gz` (voir la décision en tête du plan).
  - `saves.backups(slug) -> list[Path]` renvoie les manuelles et les automatiques de ce jeu, de la plus récente à la plus ancienne (tri par horodatage, pas par nom). Motif : `^<slug>-\d{8}-\d{6}(-auto)?\.tar\.gz$`.
  - `saves.is_auto(path: Path) -> bool`.
  - `saves.taken_at(slug: str, path: Path) -> float` donne l'horodatage lu dans le nom. `ValueError` si le nom n'est pas reconnu.
  - `saves.prune_auto(slug: str, keep: int) -> list[Path]` supprime les automatiques au-delà des `keep` plus récentes et renvoie ce qui a été supprimé.
  - `proton.play` : après le temps de jeu et `stats.record`, si `ended - started >= AUTO_MIN_SECONDS` et `config.load()["auto_backup"]` :
    - `saves.backup(fresh, auto=True)`, puis `saves.prune_auto(slug, auto_backup_keep)` ;
    - en cas d'`OSError` ou de `tarfile.TarError`, écrire `=== Sauvegarde automatique impossible : <erreur>` dans le journal du lancement (`log`), sans lever ;
    - si c'est réussi, écrire `=== Saves sauvegardées : <nom>` ;
    - fermer `log` ensuite.
  - Libellés de restauration : `"29/11/2026 à 14:05 · automatique"` ou `"… · manuelle"`. Ils sont utilisés par `ui._restore` et par `detail._archive_label`, et passent par `saves.taken_at`.
  - Préférences, groupe « Saves » :
    - `Adw.SwitchRow` « Sauvegarde automatique », sous-titre « Après chaque partie d'au moins 2 minutes » (`auto_backup`) ;
    - `Adw.SpinRow` « Sauvegardes automatiques gardées par jeu » (`auto_backup_keep`, de 1 à 50), grisé quand l'interrupteur est coupé.

- [ ] **Step 1: Tests** (`CONFIG_FILE` patché, `games_dir` temporaire)
  - `test_auto_backup_name_and_listing` :
    - Préparation : une manuelle et une automatique (`time.strftime` patché pour obtenir deux horodatages différents).
    - `backups` les renvoie toutes deux, la plus récente d'abord.
    - `is_auto` est vrai seulement pour celle qui finit par `-auto.tar.gz`.
  - `test_prune_auto_spares_manual_and_other_games` :
    - Préparation : dans `_sauvegardes`, on crée (fichiers vides) 7 automatiques de `jeu`, 2 manuelles de `jeu`, une manuelle et une automatique de `jeu-2`, et une manuelle de `jeu-auto`.
    - `prune_auto("jeu", 5)` ne supprime que les 2 automatiques les plus anciennes de `jeu`. Tous les autres fichiers sont toujours là.
  - `test_play_auto_backup_after_two_minutes` :
    - Préparation : jeu prêt dont l'exe existe ; `proton.game_command` patché pour renvoyer `(["x"], {}, [])`.
    - Faux `subprocess.Popen` dont `wait()` avance une horloge factice de 130 s (`proton.time.time` patché pour lire cette horloge).
    - Le profil `steamuser` contient un fichier.
    - Après `play` : il existe une sauvegarde automatique, `playtime` vaut environ 130 et `sessions.jsonl` a une ligne.
  - `test_play_no_backup_under_two_minutes` : même chose avec 60 s, donc aucune sauvegarde.
  - `test_play_auto_backup_error_keeps_playtime` :
    - `saves.backup` patché pour lever `OSError("disque plein")`.
    - Résultat : `playtime` vaut environ 130, et `last-run.log` contient `Sauvegarde automatique impossible` et `disque plein`.
- [ ] **Step 2: Échec attendu** : `TypeError` sur `backup(..., auto=True)` ou `AttributeError` sur `prune_auto`.
- [ ] **Step 3: Implémenter.** Vérifier les vues avec `python3 -m py_compile fatman_games/ui.py fatman_games/pages/*.py`.
- [ ] **Step 4: Tests**, résultat attendu : `OK`.
- [ ] **Step 5: Commit** : `git commit -m "Saves : sauvegarde automatique après chaque partie, 5 gardées par jeu"`.

### Task 3: Page Statistiques et activité sur la page du jeu

**Files:**
- Create: `fatman_games/pages/stats.py`
- Modify: `fatman_games/ui.py` (action `win.stats`, entrée de menu), `fatman_games/pages/detail.py` (groupe « Activité »)

**Interfaces:**
- Consumes: `stats.summary`, `stats.game_summary`, `stats.SESSIONS` (Task 1), `ui._cover_texture` (import tardif, comme dans `detail.py`), `timefmt.duration`.
- Produces:
  - `pages.stats.build(win) -> Adw.NavigationPage` (tag `"stats"`, titre « Statistiques »). Les calculs sont faits dans un fil, avec un `Adw.Spinner` en attendant.
  - `pages.stats.histogram(values: list[tuple[str, float]], height: int = 160) -> Gtk.DrawingArea` dessine les barres avec Cairo :
    - couleur d'accent de `Adw.StyleManager.get_default().get_accent_color_rgba()` ;
    - libellés sous les barres, couleur du texte via `widget.get_color()` ;
    - barre du mois en cours pleine, les autres à 60 % d'opacité ;
    - aucun texte quand la valeur est 0.
  - Contenu de la page :
    - trois tuiles « Cette semaine », « Ce mois-ci » et « Au total », valeurs en `timefmt.duration` ou « 0 min » ;
    - « Les plus joués (30 jours) » : jusqu'à 5 lignes avec la miniature de la jaquette, le nom, une `Gtk.LevelBar` proportionnelle au premier et la durée ;
    - « 12 derniers mois » : `histogram`.
    - Sans aucune session, la page montre `Adw.StatusPage` « Pas encore de statistiques » : « Elles commencent avec ta prochaine partie. »
  - Entrées :
    - ☰ menu, section « Préférences » : nouvelle entrée « Statistiques » (`win.stats`) au-dessus de « Préférences » ;
    - `Window.show_stats()` pousse la page (pas deux fois si elle est déjà affichée).
  - Page du jeu : groupe « Activité » après la ligne d'informations, avec « Cette semaine : 2 h 10 » puis `histogram` des 12 mois du jeu. Le groupe est masqué si le jeu n'a aucune session. La signature de la page (`_signature`) inclut l'heure de modification de `sessions.jsonl`.

- [ ] **Step 1: Implémenter.**
- [ ] **Step 2: Vérifier** : `python3 -m py_compile fatman_games/ui.py fatman_games/pages/*.py`, sans sortie. Puis lancer la suite de tests, résultat attendu : `OK`.
- [ ] **Step 3: Commit** : `git commit -m "Page Statistiques et activité sur la page du jeu"`.

### Task 4: Tri, filtres et raccourcis clavier

**Files:**
- Modify: `fatman_games/library.py`, `fatman_games/config.py`, `fatman_games/ui.py`, `README.md`
- Test: `tests/test_core.py` (classe `SortFilterTests`)

**Interfaces:**
- Produces:
  - `config.DEFAULTS["sort"] = "recent"` et `config.DEFAULTS["filter"] = "all"`.
  - `library.SORTS = {"recent": "Dernière partie", "name": "Nom", "playtime": "Temps de jeu", "installed": "Date d'installation"}`.
  - `library.FILTERS = {"all": "Tous", "never": "Jamais lancés", "todo": "À configurer ou en échec"}`.
  - `library.sort_games(games, key: str) -> list[Game]` :
    - `recent` : même ordre qu'aujourd'hui ;
    - `name` : alphabétique, sans tenir compte de la casse ;
    - `playtime` et `installed` : décroissants ;
    - une clé inconnue revient à `recent`.
  - `library.matches(game, flt: str) -> bool` :
    - `never` : prêt et `last_played == 0` ;
    - `todo` : statut `installing`, `needs_exe` ou `failed` ;
    - un filtre inconnu revient à `all`.
  - Interface du tri et des filtres :
    - Un `Gtk.MenuButton` (icône `view-sort-descending-symbolic`, infobulle « Trier et filtrer ») est placé dans `self.section` après le compteur. Son menu a deux sections radio, « Trier par » et « Afficher ».
    - Actions à état `win.sort` et `win.filter` (paramètre `s`). Un changement est enregistré avec `config.set_value`, puis `refresh()`.
    - Le filtre de la `FlowBox` combine filtre et recherche, et le compteur suit les deux.
    - Si le filtre est actif et qu'aucun jeu ne passe, le compteur affiche « aucun jeu ».
  - Raccourcis :
    - Dans `App.__init__`, `set_accels_for_action` pour :
      - `win.search` : `<Control>f` ;
      - `win.install` : `<Control>o` ;
      - `win.refresh` : `F5` ;
      - `app.quit` : `<Control>q`.
      Ces actions sont nouvelles, sans paramètre.
    - `self.search.set_key_capture_widget(<ToolbarView de la bibliothèque>)` : taper au clavier sur la bibliothèque remplit la recherche.
    - `Échap` dans la recherche la vide (comportement natif de `Gtk.SearchEntry`). Sur la page d'un jeu, il ramène à la bibliothèque (natif de `NavigationView`).
    - Chaque `FlowBoxChild` reçoit un `Gtk.EventControllerKey` en phase `CAPTURE` :
      - `Return` ou `KP_Enter` : `win.play` si le jeu est prêt et n'est pas en cours, sinon la page du jeu ;
      - `space` : la page du jeu ;
      - dans les deux cas, renvoyer `True`.
  - README : un tableau des raccourcis, copié de la spec point 6, avec Entrée = Jouer et Espace = page du jeu.

- [ ] **Step 1: Tests**
  - `test_sort_games` : avec trois jeux aux `name`, `playtime`, `installed_at` et `last_played` différents, vérifier l'ordre de chacune des quatre clés et la clé inconnue.
  - `test_filters` : avec un jeu prêt jamais lancé, un jeu prêt déjà lancé, un `needs_exe` et un `failed`, vérifier `never` (1 jeu), `todo` (2 jeux) et `all` (4 jeux).
- [ ] **Step 2: Échec attendu** : `AttributeError: sort_games`.
- [ ] **Step 3: Implémenter**, puis `python3 -m py_compile fatman_games/ui.py`.
- [ ] **Step 4: Tests**, résultat attendu : `OK`.
- [ ] **Step 5: Commit** : `git commit -m "Bibliothèque : tri, filtres et raccourcis clavier"`.

### Task 5: Espace disque

**Files:**
- Create: `fatman_games/disk.py`
- Modify: `fatman_games/library.py` (champ), `fatman_games/ui.py`, `fatman_games/pages/detail.py`
- Test: `tests/test_core.py` (classe `DiskTests`)

**Interfaces:**
- Produces:
  - `Game.disk_size: int = 0` : octets du dossier du jeu, préfixe compris.
  - `disk.measure(game) -> int` : `repack.size([game.dir])`, enregistré avec `update_fields(disk_size=…)`. Renvoie la taille.
  - `disk.free_space(path: Path) -> int` : `shutil.disk_usage` sur le premier parent qui existe, `0` si `OSError`.
  - `disk.installer_size(installer: Path) -> int` : `repack.size(repack.targets(installer))`. C'est le dossier du repack s'il est reconnu, sinon l'installateur et ses `.bin`.
  - `disk.LOW_FACTOR = 2.5`, et `disk.low_space(free: int, installer_bytes: int) -> bool`, vrai si `free < LOW_FACTOR * installer_bytes`.
  - `disk.footer(games, free: int) -> str` : `"412,0 Go utilisés · 1,2 To libres"` avec `human_size`. Si aucun jeu n'a de taille connue, seulement `"1,2 To libres"`.
  - Dans l'interface :
    - Mesure en arrière-plan quand un jeu devient prêt (`set_exe`) et quand sa page s'ouvre (`show_detail`). Ensuite `_refresh_detail()` et le pied de page sont remis à jour.
    - Infobulle de la carte : `"Installé le … · 42,3 Go"` quand `disk_size` est connu.
    - Ligne d'informations de la page du jeu : `"42,3 Go sur le disque"`. `disk_size` fait partie de la signature.
    - Pied de bibliothèque : `Gtk.Label` (classe `section-count`) sous la grille, recalculé dans `refresh()`.
    - Fenêtre « Installer un jeu » : une ligne « Espace libre sur le disque des jeux : 1,2 To ».
    - Si `low_space`, ajouter : « Attention : l'installation peut demander jusqu'à 2,5 fois la taille de l'installateur (≈ 95 Go). » (classe `warning`). Le bouton « Installer » reste actif.

- [ ] **Step 1: Tests**
  - `test_low_space` : `low_space(100, 40)` est vrai, `low_space(100, 39)` est faux.
  - `test_footer` : deux jeux de 1 Gio et 2 Gio avec `free = 5 * 1024**4` donnent `"3,0 Go utilisés · 5,0 To libres"`. Avec aucun jeu mesuré : `"5,0 To libres"`.
  - `test_measure_writes_disk_size` : un fichier de 1000 octets dans le dossier du jeu ; `measure(g)` est au moins 1000, et `library.get(...).disk_size` donne la même valeur.
  - `test_free_space_missing_dir` : un chemin `…/n/existe/pas` sous un dossier temporaire donne une valeur supérieure à 0.
- [ ] **Step 2: Échec attendu** : `ModuleNotFoundError: fatman_games.disk`.
- [ ] **Step 3: Implémenter**, puis `py_compile` des vues.
- [ ] **Step 4: Tests**, résultat attendu : `OK`.
- [ ] **Step 5: Commit** : `git commit -m "Espace disque : taille des jeux, espace libre, avertissement avant installation"`.

### Task 6: File d'installation

**Files:**
- Create: `fatman_games/installqueue.py`
- Modify: `fatman_games/library.py`, `fatman_games/ui.py`, `fatman_games/pages/detail.py` (pas de bouton Jouer, ligne d'état pour un jeu en file)
- Test: `tests/test_core.py` (classe `QueueTests`)

**Interfaces:**
- Produces:
  - `library.QUEUED = "queued"`.
  - `Game.queued_at: float = 0.0` et `Game.fail_reason: str = ""`. `install_mode` (« auto » ou « window ») garde le choix fait dans la fenêtre.
  - Fonctions de `installqueue` :
    - `installqueue.enqueue(game, silent: bool) -> None` : `status = QUEUED`, `queued_at = time.time()`, `install_mode`, avec `update_fields`.
    - `installqueue.waiting(root: Path) -> list[Game]` : les jeux `QUEUED`, triés par `queued_at`.
    - `installqueue.position(root, slug) -> int` : position à partir de 1, ou 0 si le jeu n'est pas dans la file.
    - `installqueue.promote(game, root) -> None` : `queued_at` = plus petit `queued_at` de la file − 1.
    - `installqueue.take_next(root) -> Game | None` : premier jeu de la file dont l'installateur existe.
      - Chaque jeu sauté passe en `FAILED` avec `fail_reason = "Installateur introuvable"`.
      - Une ligne `=== Installateur introuvable : <chemin>` est ajoutée à son `install.log`.
  - Dans l'interface :
    - **Mise en file ou démarrage**
      - La validation de la fenêtre « Installer un jeu » et `_retry_install` mettent le jeu en file si un installateur tourne (`self.installing`) ou si la file n'est pas vide. Un toast annonce alors « <nom> : 2ᵉ dans la file d'installation ». Sinon, l'installation démarre comme aujourd'hui.
      - `Window._start_next()` ne fait rien si `self.installing` n'est pas vide. Sinon, il prend `take_next` et lance `_run_installer(g, Path(g.installer), g.install_mode == "auto")`. Si des jeux ont été sautés, il fait `refresh()` et affiche un toast par jeu sauté.
      - `_start_next()` est appelé à la fin de `_installer_done` et à l'ouverture de la fenêtre.
    - **Carte d'un jeu en file**
      - Badge « En attente », ligne `"1ᵉʳ dans la file"` / `"2ᵉ dans la file"` / ….
      - Pas de bouton. Le menu ⋮ propose « Installer maintenant » (`win.queue-first`, puis `promote`) et « Retirer de la file » (`win.queue-remove`, qui supprime le dossier du jeu avec `shutil.rmtree`).
    - Carte en échec : si `fail_reason` est rempli, la ligne l'affiche à la place de « Installation automatique échouée ». `_run_installer` remet `fail_reason` à `""` (nouvel essai).
    - **Dépôt de plusieurs fichiers**
      - `Window.start_installs(paths: list[Path])` ouvre les fenêtres « Installer un jeu » l'une après l'autre. La suivante s'ouvre à la réponse de la précédente, même si c'est « Annuler ».
      - `_on_drop` et `App.do_open` l'utilisent.
      - `start_install(installer, then=None)` reçoit le rappel à appeler après la réponse.
    - Le filtre « À configurer ou en échec » (Task 4) ne montre pas les jeux en file.

- [ ] **Step 1: Tests** (dossier de jeux temporaire, `library.create`)
  - `test_queue_order_and_position` :
    - Préparation : trois `enqueue` avec `queued_at` croissants.
    - `waiting` les renvoie dans l'ordre, et `position` donne 1, 2 et 3.
    - Après `promote(3ᵉ)`, la `position` du 3ᵉ devient 1.
  - `test_take_next_skips_missing_installer` :
    - Préparation : le 1ᵉʳ a un installateur absent, le 2ᵉ un installateur qui existe (fichier temporaire).
    - `take_next` renvoie le 2ᵉ.
    - Le 1ᵉʳ, relu, est `failed` avec `fail_reason == "Installateur introuvable"` et la ligne dans `install.log`.
  - `test_take_next_empty` : une file vide donne `None`.
  - `test_queue_survives_reload` : après `enqueue`, `library.get` relit `status == "queued"`, `install_mode` et `queued_at`.
- [ ] **Step 2: Échec attendu** : `ModuleNotFoundError: fatman_games.installqueue`.
- [ ] **Step 3: Implémenter**, puis `py_compile` des vues.
- [ ] **Step 4: Tests**, résultat attendu : `OK`.
- [ ] **Step 5: Commit** : `git commit -m "File d'installation : un installateur à la fois, reprise au lancement"`.

### Task 7: Dossier de téléchargements surveillé

**Files:**
- Create: `fatman_games/watch.py`
- Modify: `fatman_games/config.py`, `fatman_games/ui.py`, `fatman_games/pages/preferences.py`, `README.md`
- Test: `tests/test_core.py` (classe `WatchTests`)

**Interfaces:**
- Consumes: `detect.installer_kind`, `detect.guess_name`, `disk.installer_size` (Task 5), `Window.start_install(installer, then=None)` (Task 6).
- Produces:
  - `config.DEFAULTS["watch_dir"] = ""`.
  - Constantes et emplacements :
    - `watch.PARTIAL = (".!qb", ".part", ".crdownload")`.
    - `watch.SEEN_FILE = config.CONFIG_DIR / "seen.json"`. Format : `{"ignored": [chemins], "notified": [chemins]}`. Un fichier absent ou illisible vaut `{"ignored": [], "notified": []}`.
  - `watch.installers(watch_dir: Path) -> list[Path]` : fichiers `.exe` dans `watch_dir` et dans ses sous-dossiers directs (deux niveaux, pas plus profond).
    - Sont retenus : `setup*.exe` (sans tenir compte de la casse), ou `installer_kind(p) != ""`.
    - `installer_kind` est mis en cache par `(chemin, taille, mtime)` dans un dict du module.
  - `watch.partial(installer: Path, watch_dir: Path) -> bool` : vrai si un fichier de `PARTIAL` se trouve à côté.
    - Pour un installateur dans un sous-dossier, on cherche dans tout ce sous-dossier.
    - Pour un installateur posé à la racine, on cherche seulement `<nom>` suivi d'un suffixe de `PARTIAL`.
  - `class watch.Watcher` :
    - `__init__(self, seen_file: Path = SEEN_FILE)` ;
    - `scan(self, watch_dir: Path, used: set[str]) -> list[Path]` renvoie les installateurs complets à proposer. Un installateur est retenu si :
      - sa taille est > 0 et identique à celle relevée au passage précédent de ce même `Watcher` ;
      - il n'est pas `partial` ;
      - son chemin résolu n'est ni dans `ignored` ni dans `used`.
    - `ignore(self, path: Path) -> None` et `mark_notified(self, path: Path) -> None` écrivent dans `seen.json` de façon atomique.
    - `notified(self, path: Path) -> bool`.
  - Dans l'interface :
    - `Window.watcher`. Un passage dans un fil au démarrage puis toutes les 30 s (`GLib.timeout_add_seconds(30, …)`), seulement si `watch_dir` est rempli et que le dossier existe.
    - `used` = les `installer` résolus de tous les jeux.
    - Section « À installer » au-dessus de la bibliothèque (sous le bandeau « Reprendre »), en `boxed-list`, masquée si elle est vide.
      - Une ligne par installateur : titre `guess_name`, sous-titre `taille · dossier`.
      - Deux boutons : « Installer », qui appelle `start_install(path)`, et « Ignorer », qui appelle `ignore` puis retire la ligne.
    - Pour chaque nouvel installateur pas encore `notified` : `desktop.notify("Prêt à installer : <nom>", …)`, puis `mark_notified`.
    - Préférences, groupe « Bibliothèque » : ligne « Dossier de téléchargements surveillé », avec en sous-titre le chemin ou « Désactivé ».
      - Boutons « Choisir… » (`Gtk.FileDialog.select_folder`) et « Désactiver » (visible seulement si un dossier est choisi), via `config.set_value("watch_dir", …)`.
      - Le passage suivant tient compte du changement sans redémarrer.
  - README : un paragraphe sur le dossier surveillé.
    - Pour qBittorrent ou un navigateur, indiquer le dossier de téléchargement.
    - FatMan ne télécharge rien lui-même.
    - Il ne regarde le dossier que quand il est ouvert.

- [ ] **Step 1: Tests** (dossier temporaire, `seen.json` temporaire)
  - `test_watch_two_levels_only` : `a/setup.exe`, `setup.exe` à la racine et `a/b/setup.exe` (trop profond). `installers` renvoie les deux premiers.
  - `test_watch_ignores_unrelated_exe` : `a/readme.exe` sans signature d'installateur n'est pas retenu.
  - `test_watch_waits_for_complete_download` :
    - Préparation : `a/setup.exe` de 100 octets, et `a/setup-1.bin.!qB`.
    - Deux `scan`, tous deux vides. On supprime le `.!qB`, puis :
      - le 3ᵉ `scan` renvoie `[a/setup.exe]` (la taille est stable depuis le passage précédent) ;
      - si on fait grossir le fichier avant un nouveau scan, ce scan est vide.
  - `test_watch_skips_used_and_ignored` :
    - Un installateur dans `used` n'est jamais renvoyé.
    - Après `ignore(p)`, un nouveau `Watcher` (relecture de `seen.json`) ne le renvoie plus.
  - `test_seen_file_corrupt` : un `seen.json` qui contient `{` ne fait pas lever d'erreur, et le fichier est considéré comme vide.
- [ ] **Step 2: Échec attendu** : `ModuleNotFoundError: fatman_games.watch`.
- [ ] **Step 3: Implémenter**, puis `py_compile` des vues.
- [ ] **Step 4: Tests**, résultat attendu : `OK`.
- [ ] **Step 5: Commit** : `git commit -m "Dossier de téléchargements surveillé : installateurs proposés à l'installation"`.

### Task 8: README et finitions

**Files:**
- Modify: `README.md`

- [ ] **Step 1:** Mettre à jour le README :
  - statistiques (page et activité par jeu, historique à partir de cette version) ;
  - tri et filtres ;
  - espace disque ;
  - sauvegardes automatiques (2 minutes, 5 gardées, réglables, nom des fichiers) ;
  - file d'installation.
  
  Le tableau des raccourcis (Task 4) et le dossier surveillé (Task 7) sont déjà là : les relire pour vérifier qu'ils sont cohérents.
- [ ] **Step 2: Vérifier** : la suite de tests donne `OK`, et `python3 -m py_compile fatman_games/*.py fatman_games/pages/*.py` ne sort rien.
- [ ] **Step 3: Commit** : `git commit -m "README : statistiques, tri, disque, saves automatiques, file d'installation"`.
