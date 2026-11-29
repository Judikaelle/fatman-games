# Ajout automatique à Steam et temps de jeu lisible — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un jeu installé par FatMan arrive tout seul dans Steam avec toutes ses images (en attente si Steam est ouvert), et le temps de jeu se lit directement sur les cartes.

**Architecture:** `steam.py` reste la couche bas niveau (VDF, grille). Un nouveau module `steamsync.py` décide quoi envoyer et vide la file d'attente (`steam_pending` dans `game.json`). `covers.py` télécharge en plus la bannière et le logo. Le formatage des durées sort de `ui.py` vers `timefmt.py` pour être testable.

**Tech Stack:** Python 3, GTK4 / libadwaita (PyGObject), unittest.

**Spec:** `docs/superpowers/specs/2026-11-29-steam-auto-ajout-design.md`

## Global Constraints

- Textes d'interface en français, ton du README (tutoiement).
- Aucune nouvelle dépendance.
- On n'écrit `shortcuts.vdf` que Steam fermé (`steam.is_running()` faux) ; FatMan ne ferme jamais Steam sans un clic de l'utilisateur.
- Écriture atomique et copie `shortcuts.vdf.fatman-bak` conservées (`steam._save`).
- Noms de grille Steam : `<appid>p.jpg` (portrait), `<appid>.jpg` (bannière), `<appid>_hero.jpg`, `<appid>_logo.png`.
- Collection : `tags = {"0": "FatMan"}`.
- Durées : `45 min`, `3 h 05`, `12 h` à partir de 10 h ; moins d'une minute → pas de durée.
- Tests : `python3 -m unittest discover -s tests`.

## Review Focus

- Steam ouvert pendant toute la session FatMan : le jeu reste « En attente de Steam », rien n'est écrit, rien ne plante → test `test_flush_skips_when_steam_running` (Task 5).
- Pas de réseau à la fin de l'installation : l'ajout se fait quand même avec les images déjà présentes (icône, éventuellement aucune jaquette) → `test_push_without_network` (Task 5).
- Aucun compte Steam sur le PC : `flush_pending` laisse les jeux en attente et ne lève pas d'exception → `test_flush_without_steam_account` (Task 5).
- Jeu désinstallé ou retiré de Steam alors qu'il était en attente : il ne doit jamais être écrit → `test_flush_ignores_not_ready_and_cancelled` (Task 5).
- Mise à jour d'un jeu déjà dans Steam : même appid, pas de doublon, anciennes images remplacées → `test_add_updates_in_place` (Task 4).

---

### Task 1: Formatage du temps de jeu

**Files:**
- Create: `fatman_games/timefmt.py`
- Modify: `fatman_games/ui.py:31-52` (supprimer `_since` et `_duration`, importer depuis `timefmt`)
- Test: `tests/test_core.py` (nouvelle classe `TimeFmtTests`)

**Interfaces:**
- Produces: `since(ts: float, now: float | None = None) -> str` (déplacé tel quel depuis `ui._since`, avec `MONTHS`) ; `duration(sec: float) -> str` ; `card_line(playtime: float, last_played: float, now: float | None = None) -> str` ; `session_line(started: float, playtime: float, now: float | None = None) -> str`.

- [ ] **Step 1: Écrire les tests**

```python
class TimeFmtTests(unittest.TestCase):
    def test_duration(self):
        from fatman_games.timefmt import duration
        self.assertEqual(duration(45 * 60), "45 min")
        self.assertEqual(duration(3 * 3600 + 5 * 60), "3 h 05")
        self.assertEqual(duration(9 * 3600 + 59 * 60), "9 h 59")
        self.assertEqual(duration(12 * 3600 + 30 * 60), "12 h")
        self.assertEqual(duration(30), "")

    def test_card_line(self):
        import time
        from fatman_games.timefmt import card_line
        now = time.mktime((2026, 11, 29, 12, 0, 0, 0, 0, -1))
        yesterday = now - 86400
        self.assertEqual(card_line(3 * 3600 + 5 * 60, yesterday, now), "3 h 05 · hier")
        self.assertEqual(card_line(20, yesterday, now), "hier")
        self.assertEqual(card_line(0, 0, now), "Jamais lancé")

    def test_session_line(self):
        from fatman_games.timefmt import session_line
        self.assertEqual(session_line(1000, 12 * 3600, now=1000 + 25 * 60), "En jeu depuis 25 min · 12 h au total")
        self.assertEqual(session_line(1000, 0, now=1010), "Lancé à l'instant")
        self.assertEqual(session_line(1000, 0, now=1000 + 5 * 60), "En jeu depuis 5 min")
```

- [ ] **Step 2: Lancer, vérifier l'échec** — `python3 -m unittest tests.test_core.TimeFmtTests -v` → `ModuleNotFoundError: fatman_games.timefmt`.
- [ ] **Step 3: Écrire `timefmt.py`** ; `card_line` = `"Jamais lancé"` si `last_played` est nul, sinon `duration` et `since` joints par `" · "` en omettant une durée vide. Remplacer dans `ui.py` les usages de `_since`/`_duration` par `timefmt.since`/`timefmt.duration`.
- [ ] **Step 4: Tous les tests passent** — `python3 -m unittest discover -s tests` → `OK`.
- [ ] **Step 5: Commit** — `git commit -m "Temps de jeu : formatage dans timefmt.py"`.

### Task 2: Temps de jeu visible sur les cartes

**Files:**
- Modify: `fatman_games/ui.py` (`sub` dans la construction de carte ~l.425-470, `_poll_running` ~l.843, CSS)

**Interfaces:**
- Consumes: `timefmt.card_line`, `timefmt.session_line`, `timefmt.duration` (Task 1).

- [ ] **Step 1: Carte au repos** : la ligne `sub` devient une boîte horizontale : icône `preferences-system-time-symbolic` (16 px, classe `card-sub`, visible seulement si `g.playtime >= 60`) + libellé `card_line(g.playtime, g.last_played)`. L'infobulle ne garde que `Installé le …`.
- [ ] **Step 2: Carte en cours** : libellé `session_line(g.last_played, g.playtime)` (`proton.play` écrit `last_played` au lancement : c'est le début de la session).
- [ ] **Step 3: Bandeau « Reprendre »** : remplacer `_duration` par `timefmt.duration` ; le texte ne change pas sinon.
- [ ] **Step 4: Rafraîchissement** : dans `_poll_running`, s'il y a un jeu en cours et que la minute (`int(time.time() // 60)`) a changé depuis le dernier passage, appeler `self.refresh()`.
- [ ] **Step 5: Vérifier dans l'appli** : `./fatman-games`, carte d'un jeu joué → `3 h 05 · hier` avec l'horloge ; lancer un jeu → `Lancé à l'instant`, puis `En jeu depuis 1 min` au bout d'une minute. Tests : `python3 -m unittest discover -s tests` → `OK`.
- [ ] **Step 6: Commit** — `git commit -m "Cartes : temps de jeu et durée de la session visibles"`.

### Task 3: Champs du jeu et option par défaut

**Files:**
- Modify: `fatman_games/library.py` (dataclass `Game`), `fatman_games/config.py` (`DEFAULTS`)
- Test: `tests/test_core.py` (`LibraryTests`)

**Interfaces:**
- Produces: `Game.auto_steam: bool = False`, `Game.steam_pending: bool = False`, propriétés `Game.header -> Path` (`header.jpg`) et `Game.logo -> Path` (`logo.png`) ; `config.DEFAULTS["auto_steam"] = True`.

- [ ] **Step 1: Test** `test_steam_fields_roundtrip` : créer un jeu, poser `auto_steam=True, steam_pending=True`, sauver, relire → mêmes valeurs ; `g.header.name == "header.jpg"`, `g.logo.name == "logo.png"` ; un `game.json` sans ces clés se relit avec `False`.
- [ ] **Step 2: Échec attendu** — `AttributeError`.
- [ ] **Step 3: Ajouter les champs, les propriétés et la clé de configuration** (commentée comme les autres).
- [ ] **Step 4: Tests** → `OK`.
- [ ] **Step 5: Commit** — `git commit -m "Jeu : champs auto_steam et steam_pending"`.

### Task 4: Steam reçoit toutes les images, la dernière partie et la collection

**Files:**
- Modify: `fatman_games/steam.py` (`add`, `remove`), `fatman_games/covers.py`
- Test: `tests/test_core.py` (`SteamTests`, `test_cover_urls`)

**Interfaces:**
- Consumes: `Game.header`, `Game.logo` (Task 3).
- Produces:
  - `steam.GRID = {"portrait": "{id}p.jpg", "wide": "{id}.jpg", "hero": "{id}_hero.jpg", "logo": "{id}_logo.png"}`
  - `steam.add(name, exe, start_dir, icon="", art: dict[str, Path] | None = None, launch_options="", last_played: int = 0, collection: str = "FatMan") -> int` — remplace le paramètre `cover` ; `LastPlayTime=last_played`, `tags={"0": collection}` ; copie chaque image de `art` existante vers son nom `GRID` ; ne supprime jamais une image absente de `art` (celles de l'utilisateur restent, seul `remove` les supprime).
  - `steam.remove(appid)` supprime les quatre fichiers `GRID`.
  - `covers.header_urls(appid) -> list[str]` (clés `header_2x`, `header`, `main_capsule_2x`, `main_capsule` ; repli `header.jpg`) ; `covers.fetch_header(game) -> bool` ; `covers.fetch_logo(game) -> bool` ; `covers.ensure_art(game) -> None`.

- [ ] **Step 1: Tests**
  - `test_add_updates_in_place` : `add` avec `art={"portrait": p, "hero": h, "logo": l}` et `last_played=1700000000` → entrée avec `LastPlayTime == 1700000000`, `tags == {"0": "FatMan"}`, fichiers `{a}p.jpg`, `{a}_hero.jpg`, `{a}_logo.png` présents ; deuxième `add` même nom/exe avec `art={"portrait": p}` → même appid, une seule entrée, `{a}_hero.jpg` toujours présent.
  - `test_vdf_round_trip_and_shortcut` adapté (`cover=` → `art={"portrait": cover}`) ; après `remove`, aucun des quatre fichiers.
  - `test_header_and_logo` : API simulée avec `"header_2x":"d/header_2x.jpg"` → `header_urls(9)[0] == CDN + "steam/apps/9/d/header_2x.jpg?t=1"` ; `fetch_logo` avec `_get` renvoyant `b"\x89PNG..."` écrit `logo.png` ; avec `_get` levant `OSError` et un faux `librarycache/<id>/x/logo.png` (via `covers.LIBRARYCACHE` patché) → copie locale.
- [ ] **Step 2: Échec attendu** (`TypeError` sur `art`, `AttributeError` sur `header_urls`).
- [ ] **Step 3: Implémenter.** `_download(urls, dest, magic=b"\xff\xd8\xff")` accepte un autre en-tête (`b"\x89PNG"` pour le logo). `fetch_logo` : URL `ASSETS.format(id=appid, name="logo.png")`, puis `covers.LIBRARYCACHE = steam_root/appcache/librarycache` (`<id>/**/logo.png`). `ensure_art(game)` : télécharge seulement ce qui manque (`cover` via `fetch` si `not cover_checked`, `hero` via `fetch_hero`, `header`, `logo`), avale `OSError`/`ValueError`.
- [ ] **Step 4: Tests** → `OK`.
- [ ] **Step 5: Commit** — `git commit -m "Steam : bannière, illustration, logo, dernière partie et collection"`.

### Task 5: File d'attente Steam (`steamsync.py`)

**Files:**
- Create: `fatman_games/steamsync.py`
- Modify: `fatman_games/ui.py` (`_steam_toggle` : le `work()` d'ajout appelle `steamsync.push`)
- Test: `tests/test_core.py` (nouvelle classe `SteamSyncTests`)

**Interfaces:**
- Consumes: `steam.add`, `steam.is_running`, `steam.user_dir`, `covers.ensure_art`, `desktop.launcher_command`, champs de Task 3.
- Produces:
  - `steamsync.art(game) -> dict[str, Path]` : `portrait`=`cover`, `wide`=`header`, `hero`=`hero`, `logo`=`logo`, seulement les fichiers existants.
  - `steamsync.push(game, fetch: bool = True) -> int` : `ensure_art` si `fetch`, puis `steam.add(game.name, f'"{launcher}"', f'"{game.dir}"', icon=…, art=art(game), launch_options=f"--play {game.slug}", last_played=int(game.last_played))`, met `steam_shortcut`, `steam_pending=False`, sauve, renvoie l'appid.
  - `steamsync.pending(root: Path | None = None) -> list[Game]` : jeux `READY` avec `steam_pending`.
  - `steamsync.flush_pending(root: Path | None = None) -> list[Game]` : rien si `steam.is_running()` ou pas de `steam.user_dir()` ; sinon `push` de chaque jeu en attente, un échec (`OSError`, `RuntimeError`, `ValueError`) laisse ce jeu en attente ; renvoie les jeux ajoutés.

- [ ] **Step 1: Tests** (faux `userdata` comme `test_vdf_round_trip_and_shortcut`, `steam.is_running` et `covers.ensure_art` patchés) :
  - `test_flush_adds_pending` : un jeu `READY` en attente avec `cover.jpg` → renvoyé, `steam_shortcut != 0`, `steam_pending` faux après relecture, `<id>p.jpg` présent.
  - `test_flush_skips_when_steam_running` : `is_running` vrai → `[]`, `shortcuts.vdf` absent, jeu toujours en attente.
  - `test_flush_without_steam_account` : `user_dir` renvoie `None` → `[]`, pas d'exception.
  - `test_flush_ignores_not_ready_and_cancelled` : jeu `NEEDS_EXE` en attente et jeu `READY` sans attente → rien d'écrit.
  - `test_push_without_network` : `ensure_art` non patché, `covers._get` lève `OSError`, seul `icon.png` présent → appid renvoyé, entrée écrite avec `icon`.
- [ ] **Step 2: Échec attendu** — `ModuleNotFoundError`.
- [ ] **Step 3: Implémenter `steamsync.py`** et brancher `_steam_toggle` dessus (`push` dans `work()`).
- [ ] **Step 4: Tests** → `OK`.
- [ ] **Step 5: Commit** — `git commit -m "Steam : file d'attente des ajouts"`.

### Task 6: Ajout automatique dans l'interface

**Files:**
- Modify: `fatman_games/ui.py`, `README.md`

**Interfaces:**
- Consumes: `steamsync.pending`, `steamsync.flush_pending`, `steamsync.push`, `Game.auto_steam`, `Game.steam_pending`, `config["auto_steam"]`.

- [ ] **Step 1: Fenêtre « Installer un jeu »** : troisième `Adw.SwitchRow(title="Ajouter à Steam", subtitle="Raccourci avec jaquette et illustrations, pour jouer depuis Steam")`, état `cfg.get("auto_steam", True)`, retenu dans `config`, copié dans `g.auto_steam`.
- [ ] **Step 2: Jeu prêt** : dans `set_exe`, si le jeu vient d'être installé (`slug in self.fresh`), `g.auto_steam` et `not g.steam_shortcut` → `g.steam_pending = True`, sauver, `self._steam_sync(prompt=True)`.
- [ ] **Step 3: `_steam_sync(prompt: bool)`** : rien si `steamsync.pending()` est vide ou si `self.steam_syncing`. Steam fermé → `flush_pending` dans un thread, puis toast `« <nom> ajouté à Steam. »` (ou `« N jeux ajoutés à Steam. »`) et `refresh`. Steam ouvert et `prompt` → `Adw.Toast` (timeout 0) « <nom> sera ajouté à Steam à sa fermeture. » avec le bouton « Redémarrer Steam », qui appelle `_with_steam_closed(..., ask=False)` avec `flush_pending` comme `work`. Ajouter le paramètre `ask: bool = True` à `_with_steam_closed` (sans boîte de dialogue quand `ask` est faux : le clic sur le toast vaut accord).
- [ ] **Step 4: Détection de la fermeture** : `self.steam_was_running = steam.is_running()` à l'initialisation ; dans `_poll_running`, passage ouvert → fermé ⇒ `_steam_sync(prompt=False)`. À l'ouverture de la fenêtre, `_steam_sync(prompt=False)`.
- [ ] **Step 5: Carte et menu** : badge `En attente de Steam` (classe `warn`) sur une carte `READY` avec `steam_pending`. Menu ⋮ : `Annuler l'ajout à Steam` si en attente (remet `steam_pending` à faux, sans toucher à Steam) ; `Retirer de Steam` + nouvelle action `steam-update` « Mettre à jour dans Steam » si `steam_shortcut` ; sinon `Ajouter à Steam`. `steam-update` passe par `_with_steam_closed` avec `steamsync.push`.
- [ ] **Step 6: Mise à jour globale** : `Gtk.MenuButton` `open-menu-symbolic` en `pack_end` de l'`Adw.HeaderBar`, entrée « Mettre à jour tous les jeux dans Steam » : pour chaque jeu avec `steam_shortcut`, `push` dans un seul `_with_steam_closed`.
- [ ] **Step 7: README** : option dans « Utilisation » (étape 3), section « Steam » mise à jour (images envoyées, attente si Steam est ouvert, mise à jour, collection), phrase sur le temps de jeu non visible dans Steam mais compté par FatMan ; `steamsync.py` et `timefmt.py` dans « Développement ».
- [ ] **Step 8: Vérifier dans l'appli** : Steam fermé, installer un petit jeu avec l'option → ajouté sans question, quatre images dans `userdata/<id>/config/grid/` ; Steam ouvert → badge et toast, puis fermeture de Steam → ajout dans les 3 s ; Steam relancé → jeu dans la collection « FatMan » (sinon, noter dans le README que la collection n'est pas prise en charge et retirer `tags`). Tests → `OK`.
- [ ] **Step 9: Commit** — `git commit -m "Ajout automatique à Steam à la fin de l'installation"`.
