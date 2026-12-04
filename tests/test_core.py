import json
import os
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fatman_games import config, disk, installqueue, layout, library, proton, repack, saves, stats, watch  # noqa: E402
from fatman_games.detect import (Candidate, dll_overrides, clean_name, find_executables, guess_name,  # noqa: E402
                                 installer_kind, obvious_exe, slugify)


def make_file(p: Path, size: int) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "wb") as f:
        f.truncate(size)


class NameTests(unittest.TestCase):
    def test_clean_names(self):
        cases = {
            "Elden Ring - Shadow of the Erdtree Deluxe Edition [Repack]":
                "Elden Ring - Shadow of the Erdtree Deluxe Edition",
            "Cyberpunk 2077 v2.31 + All DLCs + Bonus Content [Repack]": "Cyberpunk 2077",
            "Celeste - SomeGroup Repack": "Celeste",
            "Elden Ring Repack": "Elden Ring",
            "Hollow_Knight_v1.5.78_+_2_DLCs_-_SomeGroup_Repack": "Hollow Knight",
            "Hades II (v1.0.1)": "Hades II",
            "Stardew Valley": "Stardew Valley",
        }
        for raw, want in cases.items():
            self.assertEqual(clean_name(raw), want, raw)

    def test_guess_from_folder_when_setup(self):
        p = Path("/x/Hades II [Repack]/setup.exe")
        self.assertEqual(guess_name(p), "Hades II")

    def test_guess_from_exe_name(self):
        self.assertEqual(guess_name(Path("/dl/Celeste_v1.4.exe")), "Celeste")

    def test_slug(self):
        self.assertEqual(slugify("Elden Ring: Nightreign!"), "elden-ring-nightreign")
        self.assertEqual(slugify("¤¤"), "jeu")


class DetectTests(unittest.TestCase):
    def test_picks_game_over_junk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game = root / "Games/Hollow Knight"
            make_file(game / "hollow_knight.exe", 650_000)
            make_file(game / "UnityCrashHandler64.exe", 1_400_000)
            make_file(game / "unins000.exe", 3_000_000)
            make_file(game / "_CommonRedist/vcredist_x64.exe", 15_000_000)
            make_file(root / "windows/system32/notepad.exe", 5_000_000)
            make_file(game / "tiny.exe", 10_000)
            c = find_executables(root, "Hollow Knight")
            self.assertEqual([x.path.name for x in c], ["hollow_knight.exe"])

    def test_unreal_shipping_beats_bootstrap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Games/Stray"
            make_file(root / "Stray.exe", 300_000)
            make_file(root / "Hk_project/Binaries/Win64/Stray-Win64-Shipping.exe", 90_000_000)
            make_file(root / "Engine/Binaries/Win64/CrashReportClient.exe", 30_000_000)
            c = find_executables(Path(tmp), "Stray")
            self.assertEqual(c[0].path.name, "Stray-Win64-Shipping.exe")
            self.assertEqual(len(c), 2)

    def test_name_match_beats_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Games/Celeste"
            make_file(root / "Celeste.exe", 2_000_000)
            make_file(root / "FNA3D_tool.exe", 20_000_000)
            c = find_executables(Path(tmp), "Celeste")
            self.assertEqual(c[0].path.name, "Celeste.exe")


class DllOverrideTests(unittest.TestCase):
    def test_proxy_dlls_next_to_exe(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for f in ("Game.exe", "winmm.dll", "xgameruntime.dll", "dxgi.dll", "Party.dll"):
                make_file(d / f, 10)
            self.assertEqual(dll_overrides(d / "Game.exe"), ["winmm", "xgameruntime"])

    def test_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_file(Path(tmp) / "Game.exe", 10)
            self.assertEqual(dll_overrides(Path(tmp) / "Game.exe"), [])


class RepackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        cfg = self.root / "cfg"
        cfg.mkdir()
        (cfg / "config.json").write_text('{"games_dir": "%s"}' % (self.root / "games"))
        self.old = config.CONFIG_FILE
        config.CONFIG_FILE = cfg / "config.json"

    def tearDown(self):
        config.CONFIG_FILE = self.old
        self.tmp.cleanup()

    def test_whole_repack_folder(self):
        d = self.root / "dl/Mixtape [Repack]"
        for f in ("setup.exe", "fg-01.bin", "fg-02.bin", "MD5/bins.md5"):
            make_file(d / f, 1000)
        self.assertEqual(repack.targets(d / "setup.exe"), [d])
        self.assertEqual(repack.size([d]), 4000)
        repack.delete([d])
        self.assertFalse(d.exists())
        self.assertTrue((self.root / "dl").exists())

    def test_loose_in_protected_folder_only_removes_repack_files(self):
        with tempfile.TemporaryDirectory() as t:
            # setup.exe en vrac dans un dossier protégé (ex. Téléchargements) → pas tout le dossier
            d = Path(t)
            for f in ("setup.exe", "fg-01.bin", "photo.jpg"):
                make_file(d / f, 10)
            old = repack._protected
            repack._protected = lambda: {d}
            try:
                got = repack.targets(d / "setup.exe")
            finally:
                repack._protected = old
            self.assertEqual(got, [d / "setup.exe", d / "fg-01.bin"])

    def test_custom_watch_dir_is_protected(self):
        d = self.root / "mes-dl"
        for f in ("setup.exe", "fg-01.bin", "autre-jeu/data.bin"):
            make_file(d / f, 10)
        cfg = json.loads(config.CONFIG_FILE.read_text())
        cfg["watch_dir"] = str(d)
        config.CONFIG_FILE.write_text(json.dumps(cfg))
        self.assertEqual(repack.targets(d / "setup.exe"), [d / "setup.exe", d / "fg-01.bin"])

    def test_not_a_repack_folder(self):
        d = self.root / "dl/Tools"
        make_file(d / "setup.exe", 10)
        make_file(d / "readme.txt", 10)
        self.assertEqual(repack.targets(d / "setup.exe"), [d / "setup.exe"])

    def test_missing(self):
        self.assertEqual(repack.targets(self.root / "nope/setup.exe"), [])


class SavesTests(unittest.TestCase):
    def test_backup_skips_caches_and_restores(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfgf = root / "config.json"
            cfgf.write_text('{"games_dir": "%s"}' % (root / "games"))
            old, config.CONFIG_FILE = config.CONFIG_FILE, cfgf
            try:
                g = library.create("Jeu", "/x/setup.exe", root / "games")
                prof = g.prefix / "drive_c/users/steamuser"
                make_file(prof / "Documents/My Games/Jeu/save1.sav", 100)
                make_file(prof / "AppData/Local/Jeu/Saved/SaveGames/slot.sav", 50)
                make_file(prof / "AppData/Local/Temp/huge.tmp", 5000)
                make_file(prof / "AppData/Local/D3DSCache/x/cache.bin", 5000)
                arc = saves.backup(g)
                self.assertEqual(saves.backups(g.slug), [arc])
                import tarfile
                names = tarfile.open(arc).getnames()
                self.assertIn("steamuser/Documents/My Games/Jeu/save1.sav", names)
                self.assertFalse(any("Temp" in n or "D3DSCache" in n for n in names))
                import shutil
                shutil.rmtree(prof)
                saves.restore(g, arc)
                self.assertTrue((prof / "AppData/Local/Jeu/Saved/SaveGames/slot.sav").exists())
            finally:
                config.CONFIG_FILE = old


class EnvTests(unittest.TestCase):
    def test_parse_env(self):
        from fatman_games.proton import parse_env
        self.assertEqual(parse_env('DXVK_HUD=fps A="deux mots" junk 1BAD-=x'),
                         {"DXVK_HUD": "fps", "A": "deux mots"})
        self.assertEqual(parse_env('A="pas fermé'), {"A": '"pas'})


class SteamTests(unittest.TestCase):
    def test_vdf_round_trip_and_shortcut(self):
        from fatman_games import steam
        with tempfile.TemporaryDirectory() as tmp:
            ud = Path(tmp) / "userdata/123"
            (ud / "config").mkdir(parents=True)
            old = steam.user_dir
            steam.user_dir = lambda: ud
            try:
                cover = Path(tmp) / "c.jpg"
                cover.write_bytes(b"\xff\xd8\xffjpeg")
                a = steam.add("Jeu A", '"/bin/launcher"', '"/games/a"', art={"portrait": cover}, launch_options="--play a")
                b = steam.add("Jeu B", '"/bin/launcher2"', '"/games/b"')
                again = steam.add("Jeu A", '"/bin/launcher"', '"/games/a"', art={"portrait": cover})
                self.assertEqual(a, again)
                raw = (ud / "config/shortcuts.vdf").read_bytes()
                data = steam.loads(raw)
                self.assertEqual(steam.dumps(data), raw)
                self.assertEqual([v["AppName"] for v in data["shortcuts"].values()], ["Jeu A", "Jeu B"])
                self.assertTrue((ud / f"config/grid/{a}p.jpg").exists())
                self.assertTrue(steam.remove(a))
                data = steam.loads((ud / "config/shortcuts.vdf").read_bytes())
                self.assertEqual(list(data["shortcuts"]), ["0"])
                self.assertEqual(data["shortcuts"]["0"]["appid"], b)
                for tpl in steam.GRID.values():
                    self.assertFalse((ud / "config/grid" / tpl.format(id=a)).exists())
            finally:
                steam.user_dir = old

    def test_add_updates_in_place(self):
        from unittest import mock
        from fatman_games import steam
        with tempfile.TemporaryDirectory() as tmp:
            ud = Path(tmp) / "userdata/123"
            (ud / "config").mkdir(parents=True)
            p, h, l = (Path(tmp) / n for n in ("p.jpg", "h.jpg", "l.png"))
            for f in (p, h, l):
                f.write_bytes(b"x")
            with mock.patch.object(steam, "user_dir", return_value=ud):
                a = steam.add("Jeu", '"/bin/l"', '"/g"', art={"portrait": p, "hero": h, "logo": l},
                              last_played=1700000000)
                data = steam.loads((ud / "config/shortcuts.vdf").read_bytes())
                (entry,) = data["shortcuts"].values()
                self.assertEqual(entry["LastPlayTime"], 1700000000)
                self.assertEqual(entry["tags"], {"0": "FatMan"})
                grid = ud / "config/grid"
                for n in (f"{a}p.jpg", f"{a}_hero.jpg", f"{a}_logo.png"):
                    self.assertTrue((grid / n).exists(), n)
                b = steam.add("Jeu", '"/bin/l"', '"/g"', art={"portrait": p})
                self.assertEqual(a, b)
                data = steam.loads((ud / "config/shortcuts.vdf").read_bytes())
                self.assertEqual(len(data["shortcuts"]), 1)
                # l'illustration de l'utilisateur n'est jamais supprimée par add
                self.assertTrue((grid / f"{a}_hero.jpg").exists())
                self.assertTrue((grid / f"{a}_logo.png").exists())
                self.assertTrue((grid / f"{a}p.jpg").exists())
                self.assertTrue(steam.remove(a))
                self.assertFalse((grid / f"{a}_hero.jpg").exists())

    def test_add_keeps_user_fields_on_update(self):
        from unittest import mock
        from fatman_games import steam
        with tempfile.TemporaryDirectory() as tmp:
            ud = Path(tmp) / "userdata/123"
            (ud / "config").mkdir(parents=True)
            with mock.patch.object(steam, "user_dir", return_value=ud):
                a = steam.add("Jeu", '"/bin/l"', '"/g"')
                vdf = ud / "config/shortcuts.vdf"
                data = steam.loads(vdf.read_bytes())
                e = data["shortcuts"]["0"]
                e.update({"tags": {"0": "Favoris"}, "IsHidden": 1, "AllowOverlay": 0,
                          "AllowDesktopConfig": 0, "OpenVR": 1, "LaunchOptions": "x", "LastPlayTime": 1})
                vdf.write_bytes(steam.dumps(data))
                self.assertEqual(steam.add("Jeu", '"/bin/l"', '"/g"', launch_options="--play a", last_played=5), a)
                e = steam.loads(vdf.read_bytes())["shortcuts"]["0"]
                self.assertEqual(e["tags"], {"0": "Favoris", "1": "FatMan"})
                self.assertEqual((e["IsHidden"], e["AllowOverlay"], e["AllowDesktopConfig"], e["OpenVR"]), (1, 0, 0, 1))
                self.assertEqual((e["LaunchOptions"], e["LastPlayTime"]), ("--play a", 5))
                steam.add("Jeu", '"/bin/l"', '"/g"')
                e = steam.loads(vdf.read_bytes())["shortcuts"]["0"]
                self.assertEqual(e["tags"], {"0": "Favoris", "1": "FatMan"})


class LibraryTests(unittest.TestCase):
    def test_create_save_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            g = library.create("Hades II", "/dl/setup.exe", root)
            g2 = library.create("Hades II", "/dl/setup.exe", root)
            self.assertEqual((g.slug, g2.slug), ("hades-ii", "hades-ii-2"))
            g.status, g.exe, g.last_played = library.READY, "pfx/drive_c/Games/Hades II/Hades2.exe", 5
            g.save()
            games = library.all_games(root)
            self.assertEqual([x.slug for x in games], ["hades-ii", "hades-ii-2"])
            got = library.get("hades-ii", root)
            self.assertEqual(got.status, library.READY)
            self.assertEqual(got.exe_path, root / "hades-ii/pfx/drive_c/Games/Hades II/Hades2.exe")

    def test_ignores_foreign_dirs_and_bad_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "other").mkdir()
            (root / "broken").mkdir()
            (root / "broken" / library.META).write_text("{oops")
            self.assertEqual(library.all_games(root), [])

    def test_steam_fields_roundtrip(self):
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            self.assertEqual((g.auto_steam, g.steam_pending), (False, False))
            self.assertEqual((g.header.name, g.logo.name), ("header.jpg", "logo.png"))
            g.auto_steam, g.steam_pending = True, True
            g.save()
            g2 = library.get(g.slug, Path(t))
            self.assertEqual((g2.auto_steam, g2.steam_pending), (True, True))
            data = json.loads((g.dir / "game.json").read_text())
            del data["auto_steam"], data["steam_pending"]
            (g.dir / "game.json").write_text(json.dumps(data))
            g3 = library.get(g.slug, Path(t))
            self.assertEqual((g3.auto_steam, g3.steam_pending), (False, False))


class SilentInstallTests(unittest.TestCase):
    def test_installer_kind(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            samples = {
                "inno.exe": b"MZ" + b"\0" * 5000 + b'<assemblyIdentity name="JR.Inno.Setup"/>',
                "nsis.exe": b"MZ" + b"\0" * 100 + b"Nullsoft.NSIS.exehead",
                "other.exe": b"MZ" + b"\0" * 100,
                "notpe.exe": b"hello Inno Setup Setup Data",
            }
            for name, data in samples.items():
                (t / name).write_bytes(data)
            (t / "pkg.msi").write_bytes(b"x")
            self.assertEqual(installer_kind(t / "inno.exe"), "inno")
            self.assertEqual(installer_kind(t / "nsis.exe"), "nsis")
            self.assertEqual(installer_kind(t / "other.exe"), "")
            self.assertEqual(installer_kind(t / "notpe.exe"), "")
            self.assertEqual(installer_kind(t / "pkg.msi"), "msi")
            self.assertEqual(installer_kind(t / "absent.exe"), "")

    def test_install_command(self):
        target = "C:\\Games\\Hades II"
        inno = proton.install_command(Path("/d/setup.exe"), "inno", target, True)
        self.assertEqual(inno, ["/d/setup.exe", "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-",
                                "/DIR=C:\\Games\\Hades II"])
        self.assertEqual(proton.install_command(Path("/d/setup.exe"), "inno", target, False),
                         ["/d/setup.exe", "/DIR=C:\\Games\\Hades II"])
        nsis = proton.install_command(Path("/d/s.exe"), "nsis", target, True)
        self.assertEqual(nsis[1], "/S")
        self.assertEqual(nsis[-1], "/D=C:\\Games\\Hades II")  # /D doit rester le dernier
        msi = proton.install_command(Path("/d/a.msi"), "msi", target, True)
        self.assertEqual(msi[:3], ["msiexec", "/i", "Z:\\d\\a.msi"])
        self.assertIn("/qn", msi)
        # type inconnu : jamais d'option silencieuse
        self.assertEqual(proton.install_command(Path("/d/x.exe"), "", target, True),
                         ["/d/x.exe", "/DIR=C:\\Games\\Hades II"])

    def test_hidden_wrapper(self):
        from unittest import mock
        with mock.patch.object(proton.shutil, "which", return_value="/usr/bin/gamescope"), \
             mock.patch.object(proton.config, "load", return_value={"hide_installer_windows": True}):
            self.assertEqual(proton.hidden_wrapper(True)[:3], ["/usr/bin/gamescope", "--backend", "headless"])
            self.assertEqual(proton.hidden_wrapper(True)[-1], "--")
            self.assertEqual(proton.hidden_wrapper(False), [])  # « avec la fenêtre » : jamais caché
        with mock.patch.object(proton.shutil, "which", return_value=None):
            self.assertEqual(proton.hidden_wrapper(True), [])   # pas de Gamescope : fenêtres visibles

    def test_cover_urls(self):
        from unittest import mock
        from fatman_games import covers
        api = (b'{"response":{"store_items":[{"assets":{"asset_url_format":"steam/apps/9/${FILENAME}?t=1",'
               b'"library_capsule":"abc/library_capsule.jpg","header":"def/header.jpg"}}]}}')
        with mock.patch.object(covers, "_get", return_value=api):
            urls = covers.image_urls(9)
        self.assertEqual(urls[0], covers.CDN + "steam/apps/9/abc/library_capsule.jpg?t=1")
        self.assertEqual(urls[1], covers.CDN + "steam/apps/9/def/header.jpg?t=1")
        self.assertTrue(urls[-1].endswith("/9/header.jpg"))  # repli : ancien chemin sans empreinte
        with mock.patch.object(covers, "_get", side_effect=OSError):
            self.assertEqual(len(covers.image_urls(9)), len(covers.FILES))

    def test_header_and_logo(self):
        from unittest import mock
        from fatman_games import covers
        api = (b'{"response":{"store_items":[{"assets":{"asset_url_format":"steam/apps/9/${FILENAME}?t=1",'
               b'"header_2x":"d/header_2x.jpg"}}]}}')
        with mock.patch.object(covers, "_get", return_value=api):
            urls = covers.header_urls(9)
        self.assertEqual(urls[0], covers.CDN + "steam/apps/9/d/header_2x.jpg?t=1")
        self.assertTrue(urls[-1].endswith("/9/header.jpg"))
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            g.steam_appid = 9
            with mock.patch.object(covers, "_get", return_value=b"\x89PNG\r\nxx"):
                self.assertTrue(covers.fetch_logo(g))
            self.assertTrue(g.logo.exists())
            g.logo.unlink()
            cache = Path(t) / "librarycache/9/abc"
            cache.mkdir(parents=True)
            (cache / "logo.png").write_bytes(b"\x89PNGlocal")
            with mock.patch.object(covers, "_get", side_effect=OSError), \
                    mock.patch.object(covers, "LIBRARYCACHE", Path(t) / "librarycache"):
                self.assertTrue(covers.fetch_logo(g))
            self.assertEqual(g.logo.read_bytes(), b"\x89PNGlocal")

    def test_ensure_art_offline_and_skips_existing(self):
        from unittest import mock
        from fatman_games import covers
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            with mock.patch.object(covers, "_get", side_effect=OSError):
                covers.ensure_art(g)   # ne lève pas
            g.steam_appid = 9
            for f in (g.cover, g.hero, g.header, g.logo):
                f.write_bytes(b"x")
            g.cover_checked = True
            with mock.patch.object(covers, "_get", side_effect=AssertionError("réseau")):
                covers.ensure_art(g)

    def test_installer_muted(self):
        from fatman_games import audio
        env = audio.tag_env({"PULSE_PROP": "a=b"}, "mkw")
        self.assertEqual(env["PULSE_PROP"], "a=b fatman.install=mkw")
        names = audio.installer_names(Path("/d/setup.exe"))
        streams = [
            {"index": 1, "mute": False, "properties": {"application.name": "Zen"}},
            {"index": 2, "mute": False, "properties": {"application.name": "setup.tmp"}},
            {"index": 3, "mute": False, "properties": {"application.name": "x", "fatman.install": "mkw"}},
            {"index": 4, "mute": True, "properties": {"application.name": "setup.tmp"}},
            {"index": 5, "mute": False, "properties": {"application.name": "y", "fatman.install": "autre"}},
        ]
        self.assertEqual(audio.to_mute(streams, "mkw", names), [2, 3])

    def test_block_web_and_hosts(self):
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            old = config.load
            try:
                config.load = lambda: {**config.DEFAULTS, "games_dir": t, "proton": "/p"}
                ov = proton.installer_environment(g)["WINEDLLOVERRIDES"]
                self.assertIn("winebrowser.exe=d", ov)
                self.assertIn("quicksfv.exe,dxwebsetup.exe=d", ov)
                self.assertNotIn("winebrowser", proton.environment(g).get("WINEDLLOVERRIDES", ""))
                etc = g.prefix / "drive_c/windows/system32/drivers/etc"
                etc.mkdir(parents=True)
                (etc / "hosts").write_text("127.0.0.1 localhost\n1.2.3.4 fitgirl-x.net # Fake FitGirl site\n")
                (etc / "hosts.rollback").write_text("x")
                self.assertEqual(proton.clean_hosts(g), 1)
                self.assertEqual((etc / "hosts").read_text(), "127.0.0.1 localhost\n")
                self.assertFalse((etc / "hosts.rollback").exists())
            finally:
                config.load = old

    def test_obvious_exe(self):
        a, b = Candidate(Path("a.exe"), 1, 40.0), Candidate(Path("b.exe"), 1, 25.0)
        self.assertIs(obvious_exe([a, b]), a)
        self.assertIs(obvious_exe([a]), a)
        self.assertIsNone(obvious_exe([a, Candidate(Path("c.exe"), 1, 38.0)]))
        self.assertIsNone(obvious_exe([]))

    def test_new_fields_roundtrip(self):
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            g.install_mode, g.delete_installer, g.status = "auto", True, library.FAILED
            g.save()
            g2 = library.get(g.slug, Path(t))
            self.assertEqual((g2.install_mode, g2.delete_installer, g2.status), ("auto", True, "failed"))


class PadTests(unittest.TestCase):
    def _env(self, game, steam):
        from unittest import mock
        environ = {"PATH": "/usr/bin"} | ({"SteamGameId": "123"} if steam else {})
        with mock.patch.dict(proton.os.environ, environ, clear=True), \
             mock.patch.object(proton, "_umu", return_value="/usr/bin/umu-run"), \
             mock.patch.object(proton, "proton_path", return_value="/p"):
            return proton.game_command(game)[1]

    def test_pad_auto(self):
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            (g.dir / "jeu.exe").write_bytes(b"MZ")
            g.exe = "jeu.exe"
            self.assertEqual(g.pad_mode, "auto")
            # Jeu XInput seul : manette Xbox par SDL, sauf depuis Steam (Steam Input s'en charge)
            self.assertEqual(self._env(g, steam=False).get("PROTON_PREFER_SDL"), "1")
            self.assertNotIn("PROTON_PREFER_SDL", self._env(g, steam=True))
            g.env = "PROTON_PREFER_SDL=0"  # une variable manuelle garde le dernier mot
            self.assertEqual(self._env(g, steam=False)["PROTON_PREFER_SDL"], "0")
            g.env = ""
            # Jeu qui gère la DualSense : elle lui est donnée telle quelle
            (g.dir / "jeu.exe").write_bytes(b"MZ....scePadReadState....")
            self.assertNotIn("PROTON_PREFER_SDL", self._env(g, steam=False))
            self.assertIn("scePadReadState", library.get(g.slug, Path(t)).pad_scan)  # en cache
            g.pad_mode = "xbox"  # choix forcé dans les réglages
            self.assertEqual(self._env(g, steam=False).get("PROTON_PREFER_SDL"), "1")
            g.pad_mode = "playstation"
            (g.dir / "jeu.exe").write_bytes(b"MZ")
            self.assertNotIn("PROTON_PREFER_SDL", self._env(g, steam=False))

    def test_playstation_support(self):
        from fatman_games.detect import playstation_support
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "Jeu.exe").write_bytes(b"MZ D\0u\0a\0l\0S\0e\0n\0s\0e\0")  # UTF-16 : dans tout Unreal
            self.assertEqual(playstation_support(d / "Jeu.exe"), "")
            win = d / "Jeu" / "Binaries" / "Win64"
            win.mkdir(parents=True)
            (win / "Jeu-Win64-Shipping.exe").write_bytes(b"MZ DualSense")
            self.assertIn("Jeu-Win64-Shipping.exe", playstation_support(d / "Jeu.exe"))
            (d / "SDL2.dll").write_bytes(b"MZ")
            self.assertEqual(playstation_support(d / "Jeu.exe"), "SDL2.dll")

    def test_old_game_json_gets_auto(self):
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Ancien", "/x/setup.exe", Path(t))
            data = json.loads((g.dir / "game.json").read_text())
            del data["pad_mode"]
            data["xinput_pad"] = False  # ancien réglage : ignoré, tout passe en automatique
            (g.dir / "game.json").write_text(json.dumps(data))
            self.assertEqual(library.get(g.slug, Path(t)).pad_mode, "auto")


class TimeFmtTests(unittest.TestCase):
    def test_date(self):
        from fatman_games.timefmt import date
        self.assertEqual(date(0), "")
        ts = time.mktime((2026, 12, 4, 15, 30, 0, 0, 0, -1))
        self.assertEqual(date(ts), "04/12/2026")

    def test_duration(self):
        from fatman_games.timefmt import duration
        self.assertEqual(duration(45 * 60), "45 min")
        self.assertEqual(duration(3 * 3600 + 5 * 60), "3 h 05")
        self.assertEqual(duration(9 * 3600 + 59 * 60), "9 h 59")
        self.assertEqual(duration(12 * 3600 + 30 * 60), "12 h")
        self.assertEqual(duration(30), "")
        self.assertEqual(duration(10 * 3600 + 5 * 60), "10 h")
        self.assertEqual(duration(3600), "1 h 00")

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


class SteamSyncTests(unittest.TestCase):
    def setUp(self):
        from unittest import mock
        self.mock = mock
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "games"
        self.ud = Path(tmp.name) / "userdata/123"
        (self.ud / "config").mkdir(parents=True)
        self.vdf = self.ud / "config/shortcuts.vdf"

    def _game(self, name="Jeu", status=library.READY, pending=True, cover=True):
        g = library.create(name, "setup.exe", self.root)
        g.status, g.steam_pending = status, pending
        g.save()
        if cover:
            g.cover.write_bytes(b"\xff\xd8\xffjpeg")
        return g

    def _patch(self, running=False, ud="default", art=True):
        from fatman_games import covers, steam
        patches = [self.mock.patch.object(steam, "is_running", return_value=running),
                   self.mock.patch.object(steam, "user_dir", return_value=self.ud if ud == "default" else ud)]
        if art:
            patches.append(self.mock.patch.object(covers, "ensure_art"))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_flush_adds_pending(self):
        from fatman_games import steamsync
        self._patch()
        g = self._game()
        done = steamsync.flush_pending(self.root)
        self.assertEqual([d.slug for d in done], [g.slug])
        fresh = library.get(g.slug, self.root)
        self.assertNotEqual(fresh.steam_shortcut, 0)
        self.assertFalse(fresh.steam_pending)
        self.assertTrue((self.ud / f"config/grid/{fresh.steam_shortcut}p.jpg").exists())

    def test_flush_skips_when_steam_running(self):
        from fatman_games import steamsync
        self._patch(running=True)
        g = self._game()
        self.assertEqual(steamsync.flush_pending(self.root), [])
        self.assertFalse(self.vdf.exists())
        self.assertTrue(library.get(g.slug, self.root).steam_pending)

    def test_flush_without_steam_account(self):
        from fatman_games import steamsync
        self._patch(ud=None)
        self._game()
        self.assertEqual(steamsync.flush_pending(self.root), [])

    def test_flush_ignores_not_ready_and_cancelled(self):
        from fatman_games import steamsync
        self._patch()
        self._game("Sans exe", status=library.NEEDS_EXE)
        self._game("Pas en attente", pending=False)
        self.assertEqual(steamsync.flush_pending(self.root), [])
        self.assertFalse(self.vdf.exists())

    def test_push_without_network(self):
        from fatman_games import covers, steam, steamsync
        self._patch(art=False)
        g = self._game(cover=False)
        g.icon.write_bytes(b"\x89PNG")
        with self.mock.patch.object(covers, "_get", side_effect=OSError("hors ligne")):
            appid = steamsync.push(g)
        entry = next(iter(steam.loads(self.vdf.read_bytes())["shortcuts"].values()))
        self.assertEqual(entry["appid"], appid)
        self.assertEqual(entry["icon"], str(g.icon))

    def test_push_keeps_concurrent_playtime(self):
        from fatman_games import covers, steam, steamsync
        self._patch(art=False)
        g = self._game()

        def play(*_a, **_k):  # proton.play écrit pendant le travail de push
            other = library.get(g.slug, self.root)
            other.playtime, other.last_played = 4242.0, 99.0
            other.save()
        real_add = steam.add

        def add(*a, **k):
            play()
            return real_add(*a, **k)
        with self.mock.patch.object(covers, "ensure_art", side_effect=play), \
                self.mock.patch.object(steam, "add", side_effect=add):
            steamsync.push(g)
        disk = library.get(g.slug, self.root)
        self.assertEqual((disk.playtime, disk.last_played), (4242.0, 99.0))
        self.assertFalse(disk.steam_pending)
        self.assertNotEqual(disk.steam_shortcut, 0)

    def test_flush_continues_after_failure(self):
        from fatman_games import steam, steamsync
        self._patch()
        a = self._game("Aaa")
        b = self._game("Bbb")
        real_add = steam.add

        def add(name, *args, **kw):
            if name == "Aaa":
                raise OSError("disque plein")
            return real_add(name, *args, **kw)
        with self.mock.patch.object(steam, "add", side_effect=add):
            done = steamsync.flush_pending(self.root)
        self.assertEqual([d.slug for d in done], [b.slug])
        self.assertTrue(library.get(a.slug, self.root).steam_pending)
        self.assertFalse(library.get(b.slug, self.root).steam_pending)

    def test_push_aborts_if_steam_opens_meanwhile(self):
        from fatman_games import steam, steamsync
        self._patch()
        g = self._game()
        with self.mock.patch.object(steam, "is_running", return_value=True):
            with self.assertRaises(RuntimeError):
                steamsync.push(g)
        self.assertFalse(self.vdf.exists())
        self.assertTrue(library.get(g.slug, self.root).steam_pending)

    def test_push_removes_shortcut_of_uninstalled_game(self):
        import shutil
        from fatman_games import steam, steamsync
        self._patch()
        g = self._game()
        real_add = steam.add

        def add(*a, **k):
            appid = real_add(*a, **k)
            shutil.rmtree(g.dir)  # désinstallé pendant l'écriture
            return appid
        with self.mock.patch.object(steam, "add", side_effect=add):
            with self.assertRaises(RuntimeError):
                steamsync.push(g)
        self.assertEqual(steam.loads(self.vdf.read_bytes())["shortcuts"], {})

    def test_queued_push_skips_cancelled_game(self):
        from fatman_games import steam, steamsync
        self._patch()
        g = self._game()
        cancel = lambda *_a: library.update_fields(library.get(g.slug, self.root), steam_pending=False)  # noqa: E731
        with self.mock.patch.object(steamsync.covers, "ensure_art", side_effect=cancel):
            self.assertEqual(steamsync.flush_pending(self.root), [])
        self.assertFalse(self.vdf.exists())
        self.assertEqual(library.get(g.slug, self.root).steam_shortcut, 0)

    def test_cover_fetch_keeps_concurrent_changes(self):
        from fatman_games import covers
        self._patch(art=False)
        g = self._game(cover=False)  # chargé ici, périmé ensuite
        other = library.get(g.slug, self.root)
        other.playtime, other.steam_pending = 777.0, True
        other.save()
        with self.mock.patch.object(covers, "find_appid", return_value=42), \
                self.mock.patch.object(covers, "_download", return_value=True):
            self.assertTrue(covers.fetch(g))
        disk = library.get(g.slug, self.root)
        self.assertEqual((disk.playtime, disk.steam_pending), (777.0, True))
        self.assertEqual((disk.steam_appid, disk.cover_checked), (42, True))
        self.assertEqual((g.steam_appid, g.cover_checked), (42, True))
        other.playtime, other.steam_appid = 888.0, 42
        other.save()
        g.steam_appid = 42
        with self.mock.patch.object(covers, "_download", return_value=False):
            covers.fetch_hero(g)
        disk = library.get(g.slug, self.root)
        self.assertEqual((disk.playtime, disk.hero_checked), (888.0, True))

    def test_ensure_art_steps_are_independent(self):
        from fatman_games import covers
        g = self._game(cover=False)
        g.steam_appid = 5
        calls = []

        def boom(name):
            def f(_g):
                calls.append(name)
                raise ValueError("json")
            return f
        with self.mock.patch.object(covers, "fetch", boom("cover")), \
                self.mock.patch.object(covers, "fetch_hero", boom("hero")), \
                self.mock.patch.object(covers, "fetch_header", boom("header")), \
                self.mock.patch.object(covers, "fetch_logo", boom("logo")):
            covers.ensure_art(g)
        self.assertEqual(calls, ["cover", "hero", "header", "logo"])


class CoverPickTests(unittest.TestCase):
    from unittest import mock

    def test_find_appid_retries_with_clean_name(self):
        from fatman_games import covers
        hit = {"items": [{"id": 4078430, "name": "STAR WARS: Galactic Racer™"}]}
        replies = {"STAR%20WARS%20-%20Galactic%20Racer": {"items": []},
                   "star%20wars%20galactic%20racer": hit}
        get = lambda url: json.dumps(next(v for k, v in replies.items() if k in url)).encode()  # noqa: E731
        with self.mock.patch.object(covers, "_get", side_effect=get) as m:
            self.assertEqual(covers.find_appid("STAR WARS - Galactic Racer"), 4078430)
        self.assertEqual(m.call_count, 2)
        with self.mock.patch.object(covers, "_get", return_value=json.dumps(hit).encode()) as m:
            self.assertEqual(covers.find_appid("STAR WARS: Galactic Racer"), 4078430)
        self.assertEqual(m.call_count, 1)  # trouvé du premier coup : pas de 2e requête

    def test_custom_cover_survives_fetch(self):
        from fatman_games import covers
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            covers.use_custom_cover(g, b"\xff\xd8\xffperso")
            self.assertIn(b"perso", g.cover.read_bytes())
            self.assertTrue(library.get(g.slug, Path(t)).cover_custom)
            g.steam_appid = 9
            with self.mock.patch.object(covers, "_get", return_value=b"\xff\xd8\xffautre"):
                covers.fetch(g)
                covers.ensure_art(g)
            self.assertIn(b"perso", g.cover.read_bytes())

    def test_custom_cover_rejects_non_jpeg(self):
        from fatman_games import covers
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            with self.assertRaises(ValueError):
                covers.use_custom_cover(g, b"PNG...")
            self.assertFalse(g.cover.exists())
            self.assertFalse(library.get(g.slug, Path(t)).cover_custom)

    def test_set_appid_replaces_all_art(self):
        from fatman_games import covers
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            for custom in (False, True):
                library.update_fields(g, cover_custom=custom, cover_checked=True, hero_checked=True)
                for f in (g.cover, g.hero, g.header, g.logo):
                    f.write_bytes(b"x")
                with self.mock.patch.object(covers, "ensure_art") as ensure:
                    covers.set_appid(g, 42)
                ensure.assert_called_once_with(g)
                fresh = library.get(g.slug, Path(t))
                self.assertEqual(fresh.steam_appid, 42)
                self.assertFalse(fresh.cover_checked)
                self.assertFalse(fresh.hero_checked)
                self.assertEqual(g.cover.exists(), custom)
                for f in (g.hero, g.header, g.logo):
                    self.assertFalse(f.exists())

    def test_reset_cover(self):
        from fatman_games import covers
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            covers.use_custom_cover(g, b"\xff\xd8\xffperso")
            with self.mock.patch.object(covers, "fetch", return_value=True) as fetch:
                self.assertTrue(covers.reset_cover(g))
            fetch.assert_called_once_with(g)
            self.assertFalse(g.cover.exists())
            self.assertFalse(library.get(g.slug, Path(t)).cover_custom)

    def test_reset_cover_offline_keeps_custom(self):
        from fatman_games import covers
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            covers.use_custom_cover(g, b"\xff\xd8\xffperso")
            with self.mock.patch.object(covers, "_get", side_effect=OSError("hors ligne")):
                with self.assertRaises(covers.Offline):
                    covers.reset_cover(g)
            self.assertIn(b"perso", g.cover.read_bytes())
            self.assertFalse(Path(str(g.cover) + ".custom-bak").exists())
            fresh = library.get(g.slug, Path(t))
            self.assertTrue(fresh.cover_custom)
            self.assertTrue(fresh.cover_checked)

    def test_reset_cover_offline_known_appid(self):
        from fatman_games import covers
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            library.update_fields(g, steam_appid=5)
            covers.use_custom_cover(g, b"\xff\xd8\xffperso")
            with self.mock.patch.object(covers, "_get", side_effect=OSError("hors ligne")):
                with self.assertRaises(covers.Offline):
                    covers.reset_cover(g)
            self.assertIn(b"perso", g.cover.read_bytes())
            self.assertTrue(library.get(g.slug, Path(t)).cover_custom)

    def test_reset_cover_no_match(self):
        from fatman_games import covers
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            covers.use_custom_cover(g, b"\xff\xd8\xffperso")
            with self.mock.patch.object(covers, "_get", return_value=b'{"items":[]}'):
                self.assertFalse(covers.reset_cover(g))
            self.assertFalse(g.cover.exists())
            self.assertFalse(Path(str(g.cover) + ".custom-bak").exists())
            fresh = library.get(g.slug, Path(t))
            self.assertFalse(fresh.cover_custom)
            self.assertTrue(fresh.cover_checked)

    def test_reset_cover_success_replaces_file(self):
        from fatman_games import covers
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            library.update_fields(g, steam_appid=5)
            covers.use_custom_cover(g, b"\xff\xd8\xffperso")
            with self.mock.patch.object(covers, "_get", return_value=b"\xff\xd8\xffsteam"):
                self.assertTrue(covers.reset_cover(g))
            self.assertIn(b"steam", g.cover.read_bytes())
            self.assertFalse(Path(str(g.cover) + ".custom-bak").exists())
            self.assertFalse(library.get(g.slug, Path(t)).cover_custom)

    def test_custom_cover_set_during_download_survives(self):
        from fatman_games import covers
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            library.update_fields(g, steam_appid=5)
            stale = library.get(g.slug, Path(t))  # chargé avant le choix perso

            def get(url, timeout=10):
                covers.use_custom_cover(library.get(g.slug, Path(t)), b"\xff\xd8\xffperso")
                return b"\xff\xd8\xffsteam"
            with self.mock.patch.object(covers, "_get", side_effect=get):
                self.assertFalse(covers.fetch(stale))
            self.assertIn(b"perso", g.cover.read_bytes())
            self.assertFalse(Path(str(g.cover) + ".tmp").exists())
            self.assertTrue(library.get(g.slug, Path(t)).cover_custom)

    def test_hero_not_written_after_appid_change(self):
        from fatman_games import covers
        with tempfile.TemporaryDirectory() as t:
            g = library.create("Jeu", "/x/setup.exe", Path(t))
            library.update_fields(g, steam_appid=5)
            stale = library.get(g.slug, Path(t))

            def get(url, timeout=10):
                with self.mock.patch.object(covers, "ensure_art"):
                    covers.set_appid(library.get(g.slug, Path(t)), 9)
                return b"\xff\xd8\xffvieux"
            with self.mock.patch.object(covers, "_get", side_effect=get):
                self.assertFalse(covers.fetch_hero(stale))
            self.assertFalse(g.hero.exists())
            self.assertFalse(Path(str(g.hero) + ".tmp").exists())
            fresh = library.get(g.slug, Path(t))
            self.assertEqual(fresh.steam_appid, 9)
            self.assertFalse(fresh.hero_checked)

    def test_search(self):
        from fatman_games import covers
        api = b'{"items":[{"id":7,"name":"Jeu","tiny_image":"https://x/t.jpg"}]}'
        with self.mock.patch.object(covers, "_get", return_value=api):
            self.assertEqual(covers.search("Jeu"),
                             [{"appid": 7, "name": "Jeu", "image": "https://x/t.jpg"}])

    def test_search_offline(self):
        from fatman_games import covers
        with self.mock.patch.object(covers, "_get", side_effect=OSError):
            self.assertEqual(covers.search("Jeu"), [])


class ConfigTests(unittest.TestCase):
    def test_set_value(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as t:
            with mock.patch.object(config, "CONFIG_DIR", Path(t)), \
                    mock.patch.object(config, "CONFIG_FILE", Path(t) / "config.json"):
                cfg = config.set_value("auto_steam", False)
                self.assertIs(cfg["auto_steam"], False)
                loaded = config.load()
                self.assertIs(loaded["auto_steam"], False)
                self.assertEqual(loaded["mute_installer"], config.DEFAULTS["mute_installer"])


class StatsTests(unittest.TestCase):
    @staticmethod
    def ts(y, m, d, h=0, mi=0, s=0):
        return time.mktime((y, m, d, h, mi, s, 0, 0, -1))

    def test_record_and_load(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            stats.record(d, 100.0, 200.0)
            stats.record(d, 300.0, 450.5)
            self.assertEqual(stats.load(d), [(100.0, 200.0), (300.0, 450.5)])

    def test_sessions_skip_bad_lines(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            self.assertEqual(stats.load(d), [])
            (d / stats.SESSIONS).write_text(
                '{"start": 1, "end": 2}\n{"start": 5\n{"start": 10, "end": 3}\n{"start": 20, "end": 30}\n')
            self.assertEqual(stats.load(d), [(1, 2), (20, 30)])

    def test_overlap_splits_at_midnight_between_months(self):
        sess = [(self.ts(2026, 10, 31, 23), self.ts(2026, 11, 1, 1))]
        nov = self.ts(2026, 11, 1)
        self.assertEqual(stats.overlap(sess, self.ts(2026, 10, 1), nov), 3600)
        self.assertEqual(stats.overlap(sess, nov, self.ts(2026, 12, 1)), 3600)

    def test_week_and_month_start(self):
        now = self.ts(2026, 11, 18, 15)
        self.assertEqual(stats.week_start(now), self.ts(2026, 11, 16))
        self.assertEqual(stats.month_start(now), self.ts(2026, 11, 1))

    def test_months_labels(self):
        ms = stats.months(self.ts(2026, 3, 15))
        self.assertEqual(len(ms), 12)
        self.assertEqual(ms[0][0], "avr.")
        self.assertEqual(ms[0][1], self.ts(2025, 4, 1))
        self.assertEqual(ms[-1][0], "mars")
        self.assertEqual(ms[-1][2], self.ts(2026, 4, 1))
        for a, b in zip(ms, ms[1:]):
            self.assertEqual(a[2], b[1])

    def test_summary_top5_and_total(self):
        now = self.ts(2026, 11, 18, 15)
        day = 86400
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            games = []
            for i in range(7):
                g = library.create(f"Jeu {i}", "x.exe", root)
                g.playtime = 1000 * (i + 1)
                g.save()
                games.append(g)
            for i in range(6):  # i+1 heures sur les 30 derniers jours
                stats.record(games[i].dir, now - 2 * day, now - 2 * day + 3600 * (i + 1))
            stats.record(games[6].dir, now - 40 * day, now - 40 * day + 3600)
            s = stats.summary(games, now)
            self.assertEqual(s["total"], sum(g.playtime for g in games))
            self.assertEqual(len(s["top"]), 5)
            self.assertEqual([g.slug for g, _ in s["top"]], [games[i].slug for i in (5, 4, 3, 2, 1)])
            self.assertEqual([x for _, x in s["top"]], [3600 * n for n in (6, 5, 4, 3, 2)])
            self.assertEqual(s["week"], 3600 * 21)
            self.assertEqual(len(s["months"]), 12)
            gs = stats.game_summary(games[0], now)
            self.assertEqual(gs["week"], 3600)
            self.assertEqual(gs["months"][-1][1], 3600)



class AutoSaveTests(unittest.TestCase):
    def setUp(self):
        from unittest import mock
        self.mock = mock
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = self.tmp / "games"
        cfgf = self.tmp / "config.json"
        cfgf.write_text('{"games_dir": "%s"}' % self.root)
        p = mock.patch.object(config, "CONFIG_FILE", cfgf)
        p.start()
        self.addCleanup(p.stop)

    def test_auto_backup_name_and_listing(self):
        g = library.create("Jeu", "/x/setup.exe", self.root)
        make_file(g.prefix / "drive_c/users/steamuser/Documents/a.sav", 10)
        stamps = iter(["20261129-100000", "20261129-110000"])
        with self.mock.patch.object(saves.time, "strftime", lambda fmt: next(stamps)):
            manual = saves.backup(g)
            auto = saves.backup(g, auto=True)
        self.assertEqual(manual.name, "jeu-20261129-100000.tar.gz")
        self.assertEqual(auto.name, "jeu-20261129-110000-auto.tar.gz")
        self.assertEqual(saves.backups(g.slug), [auto, manual])
        self.assertFalse(saves.is_auto(manual))
        self.assertTrue(saves.is_auto(auto))
        self.assertEqual(saves.taken_at(g.slug, auto),
                         time.mktime(time.strptime("20261129-110000", "%Y%m%d-%H%M%S")))
        with self.assertRaises(ValueError):
            saves.taken_at(g.slug, self.tmp / "autre.tar.gz")

    def test_failed_backup_leaves_no_tmp(self):
        g = library.create("Jeu", "/x/setup.exe", self.root)
        make_file(g.prefix / "drive_c/users/steamuser/Documents/a.sav", 10)
        with self.mock.patch.object(saves.tarfile.TarFile, "add", side_effect=OSError("disque plein")):
            with self.assertRaises(OSError):
                saves.backup(g, auto=True)
        self.assertEqual(list(saves.backup_dir().glob("*.tmp")), [])

    def test_prune_auto_spares_manual_and_other_games(self):
        d = saves.backup_dir()
        d.mkdir(parents=True)
        names = [f"jeu-20261129-1{i}0000-auto.tar.gz" for i in range(7)]
        names += ["jeu-20261128-100000.tar.gz", "jeu-20261128-110000.tar.gz",
                  "jeu-2-20261129-100000.tar.gz", "jeu-2-20261129-100000-auto.tar.gz",
                  "jeu-auto-20261129-100000.tar.gz"]
        for n in names:
            (d / n).write_bytes(b"")
        gone = saves.prune_auto("jeu", 5)
        self.assertEqual(sorted(p.name for p in gone), sorted(names[:2]))
        self.assertEqual(sorted(p.name for p in d.iterdir()), sorted(names[2:]))

    def test_backups_ignores_impossible_dates(self):
        d = saves.backup_dir()
        d.mkdir(parents=True)
        (d / "jeu-20261399-000000.tar.gz").write_bytes(b"")
        ok = d / "jeu-20261129-100000.tar.gz"
        ok.write_bytes(b"")
        self.assertEqual(saves.backups("jeu"), [ok])

    def _ready_game(self):
        g = library.create("Jeu", "/x/setup.exe", self.root)
        g.status, g.exe = library.READY, "game.exe"
        g.save()
        make_file(g.dir / "game.exe", 1)
        make_file(g.prefix / "drive_c/users/steamuser/Documents/a.sav", 10)
        return g

    def _play(self, g, seconds, backup_error=None):
        import subprocess
        clock = [1_800_000_000.0]

        class FakeProc:
            pid = 4242

            def wait(self_):
                clock[0] += seconds
                return 0

        patches = [
            self.mock.patch.object(proton.time, "time", lambda: clock[0]),
            self.mock.patch.object(proton, "game_command", return_value=(["x"], {}, [])),
            self.mock.patch.object(subprocess, "Popen", lambda *a, **k: FakeProc()),
        ]
        if backup_error:
            patches.append(self.mock.patch.object(saves, "backup", side_effect=backup_error))
        for p in patches:
            p.start()
        try:
            return proton.play(g)
        finally:
            for p in patches:
                p.stop()

    def _autos(self):
        d = saves.backup_dir()
        return [p for p in d.iterdir() if saves.is_auto(p)] if d.is_dir() else []

    def test_play_auto_backup_after_two_minutes(self):
        g = self._ready_game()
        self._play(g, 130)
        self.assertEqual(len(self._autos()), 1)
        self.assertAlmostEqual(library.get(g.slug, self.root).playtime, 130, delta=1)
        self.assertEqual(len((g.dir / stats.SESSIONS).read_text().splitlines()), 1)
        self.assertIn("Saves sauvegardées", g.run_log.read_text())

    def test_play_no_backup_under_two_minutes(self):
        g = self._ready_game()
        self._play(g, 60)
        self.assertEqual(self._autos(), [])
        self.assertAlmostEqual(library.get(g.slug, self.root).playtime, 60, delta=1)

    def test_play_auto_backup_disabled(self):
        g = self._ready_game()
        config.set_value("auto_backup", False)
        self._play(g, 130)
        self.assertEqual(self._autos(), [])

    def test_play_auto_backup_error_keeps_playtime(self):
        g = self._ready_game()
        self._play(g, 130, backup_error=OSError("disque plein"))
        self.assertAlmostEqual(library.get(g.slug, self.root).playtime, 130, delta=1)
        log = g.run_log.read_text()
        self.assertIn("Sauvegarde automatique impossible", log)
        self.assertIn("disque plein", log)


class SortFilterTests(unittest.TestCase):
    def _games(self):
        a = library.Game("a", "banane", status=library.READY, playtime=10, installed_at=300, last_played=0)
        b = library.Game("b", "Cerise", status=library.READY, playtime=300, installed_at=100, last_played=50)
        c = library.Game("c", "abricot", status=library.READY, playtime=100, installed_at=200, last_played=90)
        return [a, b, c]

    def test_sort_games(self):
        games = self._games()
        names = lambda key: [g.slug for g in library.sort_games(games, key)]
        self.assertEqual(names("recent"), ["c", "b", "a"])
        self.assertEqual(names("name"), ["c", "a", "b"])
        self.assertEqual(names("playtime"), ["b", "c", "a"])
        self.assertEqual(names("installed"), ["a", "c", "b"])
        self.assertEqual(names("inconnu"), ["c", "b", "a"])

    def test_filters(self):
        games = [
            library.Game("new", "Neuf", status=library.READY),
            library.Game("old", "Vieux", status=library.READY, last_played=5),
            library.Game("exe", "Sans exe", status=library.NEEDS_EXE),
            library.Game("bad", "Raté", status=library.FAILED),
        ]
        pick = lambda flt: [g.slug for g in games if library.matches(g, flt)]
        self.assertEqual(pick("never"), ["new"])
        self.assertEqual(pick("todo"), ["exe", "bad"])
        self.assertEqual(len(pick("all")), 4)
        self.assertEqual(len(pick("inconnu")), 4)
        self.assertEqual(config.DEFAULTS["sort"], "recent")
        self.assertEqual(config.DEFAULTS["filter"], "all")


class DiskTests(unittest.TestCase):
    def setUp(self):
        from unittest import mock
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = self.tmp / "games"
        cfgf = self.tmp / "config.json"
        cfgf.write_text('{"games_dir": "%s"}' % self.root)
        p = mock.patch.object(config, "CONFIG_FILE", cfgf)
        p.start()
        self.addCleanup(p.stop)

    def test_low_space(self):
        self.assertTrue(disk.low_space(100, 40))
        self.assertFalse(disk.low_space(100, 39))
        self.assertFalse(disk.low_space(0, 0))

    def test_save_survives_stale_tmp_and_two_objects(self):
        g = library.create("Jeu", "/x/setup.exe", self.root)
        (g.dir / "game.json.tmp").write_text("reste")
        other = library.get(g.slug, self.root)
        g.playtime = 5
        g.save()
        other.disk_size = 7
        other.save()
        self.assertEqual(library.get(g.slug, self.root).disk_size, 7)
        self.assertEqual([p.name for p in g.dir.glob("game.json.*.*tmp")], [])

    def test_footer(self):
        a = library.Game("a", "A", disk_size=1024 ** 3)
        b = library.Game("b", "B", disk_size=2 * 1024 ** 3)
        free = 5 * 1024 ** 4
        self.assertEqual(disk.footer([a, b], free), "3,0 Go utilisés · 5,0 To libres")
        self.assertEqual(disk.footer([library.Game("c", "C")], free), "5,0 To libres")

    def test_measure_writes_disk_size(self):
        g = library.create("Jeu", "/x/setup.exe", self.root)
        make_file(g.dir / "data.bin", 1000)
        n = disk.measure(g)
        self.assertGreaterEqual(n, 1000)
        self.assertEqual(library.get(g.slug, self.root).disk_size, n)

    def test_free_space_missing_dir(self):
        self.assertGreater(disk.free_space(self.tmp / "n" / "existe" / "pas"), 0)


class QueueTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.root = self.tmp / "games"
        self.root.mkdir()

    def _queued(self, name, installer="/x/setup.exe", at=None):
        g = library.create(name, installer, self.root)
        installqueue.enqueue(g, silent=True)
        if at is not None:
            library.update_fields(g, queued_at=at)
        return g

    def test_queue_order_and_position(self):
        a = self._queued("A", at=100)
        b = self._queued("B", at=200)
        c = self._queued("C", at=300)
        self.assertEqual([g.slug for g in installqueue.waiting(self.root)], [a.slug, b.slug, c.slug])
        self.assertEqual([installqueue.position(self.root, g.slug) for g in (a, b, c)], [1, 2, 3])
        installqueue.promote(library.get(c.slug, self.root), self.root)
        self.assertEqual(installqueue.position(self.root, c.slug), 1)
        self.assertEqual(installqueue.position(self.root, a.slug), 2)
        self.assertEqual(installqueue.position(self.root, "inconnu"), 0)

    def test_take_next_skips_missing_installer(self):
        a = self._queued("A", installer=str(self.tmp / "absent.exe"), at=100)
        real = self.tmp / "setup.exe"
        real.write_bytes(b"MZ")
        b = self._queued("B", installer=str(real), at=200)
        got = installqueue.take_next(self.root)
        self.assertEqual(got.slug, b.slug)
        again = library.get(a.slug, self.root)
        self.assertEqual(again.status, library.FAILED)
        self.assertEqual(again.fail_reason, "Installateur introuvable")
        self.assertIn("=== Installateur introuvable", again.install_log.read_text())

    def test_take_next_empty(self):
        self.assertIsNone(installqueue.take_next(self.root))

    def test_queue_survives_reload(self):
        g = self._queued("A", at=123.0)
        again = library.get(g.slug, self.root)
        self.assertEqual(again.status, "queued")
        self.assertEqual(again.install_mode, "auto")
        self.assertEqual(again.queued_at, 123.0)

    def test_position_label(self):
        self.assertEqual(installqueue.position_label(1), "1ᵉʳ dans la file")
        self.assertEqual(installqueue.position_label(2), "2ᵉ dans la file")


class WatchTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.dir = self.tmp / "dl"
        self.dir.mkdir()
        self.seen = self.tmp / "seen.json"

    def _file(self, rel, size=100):
        p = self.dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * size)
        return p

    def test_watch_two_levels_only(self):
        a = self._file("a/setup.exe")
        root = self._file("setup.exe")
        self._file("a/b/setup.exe")
        self.assertEqual(sorted(watch.installers(self.dir)), sorted([a, root]))

    def test_watch_ignores_unrelated_exe(self):
        self._file("a/readme.exe")
        self.assertEqual(watch.installers(self.dir), [])

    def test_watch_waits_for_complete_download(self):
        p = self._file("a/setup.exe")
        part = self._file("a/setup-1.bin.!qB", 10)
        w = watch.Watcher(self.seen)
        self.assertEqual(w.scan(self.dir, set()), [])
        self.assertEqual(w.scan(self.dir, set()), [])
        part.unlink()
        self.assertEqual(w.scan(self.dir, set()), [p])
        p.write_bytes(b"x" * 200)
        self.assertEqual(w.scan(self.dir, set()), [])

    def test_watch_skips_used_and_ignored(self):
        p = self._file("a/setup.exe")
        w = watch.Watcher(self.seen)
        w.scan(self.dir, set())
        self.assertEqual(w.scan(self.dir, {str(p.resolve())}), [])
        self.assertEqual(w.scan(self.dir, set()), [p])
        w.ignore(p)
        w2 = watch.Watcher(self.seen)
        w2.scan(self.dir, set())
        self.assertEqual(w2.scan(self.dir, set()), [])

    def test_watch_keeps_non_setup_exe_via_kind(self):
        p = self._file("a/jeu.exe")
        with unittest.mock.patch.object(watch, "installer_kind", return_value="inno"):
            self.assertEqual(watch.installers(self.dir), [p])

    def test_watch_partial_at_root(self):
        p = self._file("setup.exe")
        part = self._file("setup.exe.part", 10)
        self.assertTrue(watch.partial(p, self.dir))
        part.unlink()
        self.assertFalse(watch.partial(p, self.dir))

    def test_watch_partial_uppercase(self):
        p = self._file("a/setup.exe")
        self._file("a/data.bin.CRDOWNLOAD", 10)
        self.assertTrue(watch.partial(p, self.dir))

    def test_seen_file_corrupt(self):
        self.seen.write_text("{")
        w = watch.Watcher(self.seen)
        self.assertFalse(w.notified(self.dir / "setup.exe"))
        p = self._file("setup.exe")
        w.mark_notified(p)
        self.assertTrue(watch.Watcher(self.seen).notified(p))


class VcRedistTests(unittest.TestCase):
    def test_missing_vc_redists(self):
        with tempfile.TemporaryDirectory() as d:
            g = library.Game(slug="t", name="T", dir=Path(d))
            redist = g.prefix / "drive_c/Games/T/_Redist"
            for n in ("vc_redist.x64.exe", "VC_redist.x86.exe", "dxwebsetup.exe"):
                make_file(redist / n, 10)
            names = [p.name for p in proton.missing_vc_redists(g)]
            self.assertEqual(names, ["vc_redist.x64.exe", "VC_redist.x86.exe"])
            (g.prefix / "system.reg").write_text(
                '"DisplayName"="Microsoft Visual C++ 2015-2022 Redistributable (x64) - 14.44.35211"\n')
            self.assertEqual([p.name for p in proton.missing_vc_redists(g)], ["VC_redist.x86.exe"])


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
        self.assertIn("--window-bg-color: #141019", css)
        self.assertIn("--accent-bg-color: #ff4f6d", css)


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

    def test_cover_size_default_config(self):
        self.assertEqual(config.DEFAULTS["cover_size"], "medium")

    def test_status_tone(self):
        G = lambda status: library.Game(slug="x", name="X", status=status)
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


if __name__ == "__main__":
    unittest.main()


class StallTests(unittest.TestCase):
    """Garde-fou de l'installation cachée : figée seulement si elle n'écrit plus ET ne travaille plus."""

    def test_writing_is_never_stalled(self):
        self.assertFalse(proton.stalled(written_at=1000, active_at=0, now=1000 + 599))

    def test_quiet_installer_is_stalled_after_ten_minutes(self):
        self.assertTrue(proton.stalled(written_at=0, active_at=0, now=600))

    def test_final_check_reading_files_is_not_stalled(self):
        # Plus rien d'écrit depuis 15 min mais encore actif il y a 2 s (relecture des fichiers).
        self.assertFalse(proton.stalled(written_at=0, active_at=898, now=900))

    def test_stalled_ten_minutes_after_activity_stops(self):
        self.assertFalse(proton.stalled(written_at=0, active_at=1000, now=1599))
        self.assertTrue(proton.stalled(written_at=0, active_at=1000, now=1600))

    def test_hard_limit_even_when_busy(self):
        self.assertTrue(proton.stalled(written_at=0, active_at=7199, now=7200))

    def test_busy_thresholds(self):
        self.assertFalse(proton.busy(None, (500, 0)))
        self.assertFalse(proton.busy((100, 0), (149, 1024)))
        self.assertTrue(proton.busy((100, 0), (150, 0)))
        self.assertTrue(proton.busy((100, 0), (100, 20 * 1024 ** 2)))

    def test_prefix_activity_sums_only_this_prefix(self):
        with tempfile.TemporaryDirectory() as d:
            proc = Path(d)

            def fake(pid, prefix, utime, stime, rchar):
                p = proc / str(pid)
                p.mkdir()
                (p / "environ").write_bytes(b"HOME=/h\0WINEPREFIX=" + prefix.encode() + b"\0X=1\0")
                fields = ["S"] + ["0"] * 10 + [str(utime), str(stime)] + ["0"] * 5
                (p / "stat").write_text(f"{pid} (setup.tmp (x)) " + " ".join(fields))
                (p / "io").write_text(f"rchar: {rchar}\nwchar: 5\n")

            fake(10, "/jeux/a/pfx", 100, 20, 1000)
            fake(11, "/jeux/a/pfx", 5, 5, 24)
            fake(12, "/jeux/b/pfx", 999, 999, 999)
            (proc / "self").mkdir()
            (proc / "13").mkdir()  # processus sans fichiers lisibles : ignoré
            self.assertEqual(proton.prefix_activity(Path("/jeux/a/pfx"), proc), (130, 1024))
            self.assertEqual(proton.prefix_activity(Path("/jeux/c/pfx"), proc), (0, 0))
