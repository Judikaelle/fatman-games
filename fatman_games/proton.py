"""Lancer l'installateur ou le jeu dans le préfixe Proton du jeu, via umu-run."""

import os
import re
import shlex
import shutil
import subprocess
import tarfile
import time
from pathlib import Path

from . import audio, config, library, saves, stats
from .detect import dll_overrides, installer_kind, playstation_support
from .library import Game


def proton_path(game: Game) -> str:
    if game.proton and (Path(game.proton) / "proton").exists():
        return game.proton
    return config.find_proton()


def parse_env(text: str) -> dict:
    """« A=1 B="deux mots" » → {"A": "1", "B": "deux mots"} ; ignore ce qui n'a pas de « = »."""
    out = {}
    try:
        parts = shlex.split(text or "")
    except ValueError:
        parts = (text or "").split()
    for p in parts:
        if "=" in p:
            k, v = p.split("=", 1)
            if k.replace("_", "").isalnum():
                out[k] = v
    return out


def environment(game: Game) -> dict:
    env = dict(os.environ)
    env.update({
        "WINEPREFIX": str(game.prefix),
        "PROTONPATH": proton_path(game),
        "GAMEID": "umu-default",
        "STORE": "none",
        "PROTON_LOG": "0",
    })
    return env


def _umu() -> str:
    umu = shutil.which("umu-run")
    if not umu:
        raise RuntimeError("umu-run est introuvable (paquet umu-launcher).")
    return umu


def windows_dir(game: Game) -> str:
    name = "".join(c for c in game.name if c not in '<>:"/\\|?*').strip() or game.slug
    return f"C:\\Games\\{name}"


# Programmes que les repacks lancent en fin d'installation et qu'on empêche de démarrer
# (Wine répond « module introuvable », l'installateur continue).
INSTALLER_EXTRAS = ["quicksfv.exe", "dxwebsetup.exe"]


def _add_overrides(env: dict, rule: str) -> None:
    env["WINEDLLOVERRIDES"] = ";".join(x for x in (env.get("WINEDLLOVERRIDES"), rule) if x)


def installer_environment(game: Game) -> dict:
    env = environment(game)
    cfg = config.load()
    if cfg.get("mute_installer", True):
        audio.tag_env(env, game.slug)  # repérage du flux audio à couper (voir audio.py)
    if cfg.get("block_installer_web", True):
        # Sans winebrowser, « ouvrir le site » en fin d'installation échoue sans rien ouvrir.
        _add_overrides(env, "winebrowser.exe=d")
    if cfg.get("skip_installer_extras", True):
        _add_overrides(env, ",".join(INSTALLER_EXTRAS) + "=d")
    return env


def clean_hosts(game: Game) -> int:
    """Retire du hosts du préfixe les lignes ajoutées par les repacks (blocage de faux sites).

    Ce fichier ne concerne que les programmes Windows du jeu, jamais Linux.
    """
    if not config.load().get("block_installer_web", True):
        return 0
    etc = game.prefix / "drive_c/windows/system32/drivers/etc"
    hosts = etc / "hosts"
    try:
        lines = hosts.read_bytes().decode("utf-8", "replace").splitlines(keepends=True)
    except OSError:
        return 0
    kept = [l for l in lines if "fitgirl" not in l.lower()]
    removed = len(lines) - len(kept)
    if removed:
        hosts.write_text("".join(kept))
    (etc / "hosts.rollback").unlink(missing_ok=True)
    return removed


def install_command(installer: Path, kind: str, target: str, silent: bool) -> list[str]:
    """Arguments passés à umu-run pour cet installateur.

    Inno Setup (repacks) : /VERYSILENT n'affiche rien et prend les options par défaut.
    NSIS : /S, et /D doit être le dernier argument. MSI : msiexec /qn.
    Type inconnu : l'installateur s'ouvre normalement (on propose quand même /DIR, sans effet ailleurs).
    """
    installer = Path(installer)
    if kind == "msi":
        args = ["msiexec", "/i", "Z:" + str(installer.resolve()).replace("/", "\\")]
        if silent:
            args += ["/qn", f"TARGETDIR={target}", f"INSTALLDIR={target}"]
        return args
    if kind == "nsis":
        return [str(installer), *(["/S"] if silent else []), f"/D={target}"]
    args = [str(installer)]
    if silent and kind == "inno":
        args += ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-"]
    return args + [f"/DIR={target}"]


# Écran virtuel sans affichage : les fenêtres Windows y existent mais ne s'ouvrent nulle part.
HIDDEN_DISPLAY = ["--backend", "headless", "-w", "1280", "-h", "720", "--"]


def hidden_wrapper(silent: bool) -> list[str]:
    """Préfixe de commande qui cache les fenêtres de l'installateur ([] si rien à faire)."""
    if not silent or not config.load().get("hide_installer_windows", True):
        return []
    gamescope = shutil.which("gamescope")
    return [gamescope, *HIDDEN_DISPLAY] if gamescope else []


def hidden_command(game: Game, wrapper: list[str], cmd: list[str]) -> list[str]:
    """Dans Gamescope, attendre aussi la fin de tout le préfixe (wineserver -w) avant de fermer
    l'écran virtuel : des processus lancés par l'installateur peuvent survivre à umu-run et
    planteraient en perdant leur affichage."""
    if not wrapper:
        return cmd
    ws = Path(proton_path(game)) / "files/bin/wineserver"
    if not ws.exists():
        return [*wrapper, *cmd]
    script = 'rc=0; "$@" || rc=$?; "$0" -w; exit $rc'
    return [*wrapper, "sh", "-c", script, str(ws), *cmd]


def start_installer(game: Game, installer: Path, silent: bool = False) -> subprocess.Popen:
    """Démarre l'installateur dans le préfixe du jeu, dans C:\\Games\\<nom>."""
    game.prefix.mkdir(parents=True, exist_ok=True)
    kind = installer_kind(installer)
    silent = silent and bool(kind)
    args = install_command(installer, kind, windows_dir(game), silent)
    wrapper = hidden_wrapper(silent)
    log = open(game.install_log, "ab")
    log.write(f"\n=== Installation {time.ctime()} : {installer}\n".encode())
    log.write(f"=== Type : {kind or 'inconnu'} · mode : {'automatique' if silent else 'fenêtre'}\n".encode())
    log.write(f"=== Arguments : {' '.join(args[1:])}\n".encode())
    if config.load().get("mute_installer", True):
        log.write("=== Musique de l'installateur coupée (sourdine PipeWire)\n".encode())
    if config.load().get("block_installer_web", True):
        log.write("=== Ouverture de pages web bloquée (winebrowser désactivé)\n".encode())
    if wrapper:
        log.write("=== Fenêtres de l'installateur cachées (Gamescope sans affichage)\n".encode())
    if config.load().get("skip_installer_extras", True):
        log.write(f"=== Extras de fin d'installation non lancés : {', '.join(INSTALLER_EXTRAS)}\n".encode())
    log.flush()
    return subprocess.Popen(
        hidden_command(game, wrapper, [_umu(), *args]),
        cwd=str(Path(installer).parent),
        env=installer_environment(game),
        stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        start_new_session=True,
    )


# Runtimes Visual C++ 2015-2022 : livrés dans le dossier du jeu (_Redist, Redist…), normalement
# lancés par l'installateur en toute fin. Si celui-ci a été arrêté avant (garde-fou « figé »,
# fenêtre fermée), le jeu refuse de démarrer (« composant Visual C++ requis »).
VC_REDIST_NAME = re.compile(r"^vc_?redist[._-]?(x64|x86)\.exe$", re.IGNORECASE)


def vc_runtime_installed(game: Game, arch: str) -> bool:
    try:
        reg = (game.prefix / "system.reg").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return f"Microsoft Visual C++ 2015-2022 Redistributable ({arch})" in reg


def missing_vc_redists(game: Game) -> list[Path]:
    """vc_redist livrés avec le jeu dont le runtime n'est pas enregistré dans le préfixe (x64 d'abord)."""
    games = game.prefix / "drive_c" / "Games"
    found: dict[str, Path] = {}
    if games.is_dir():
        for p in sorted(games.rglob("*.exe")):
            m = VC_REDIST_NAME.match(p.name)
            if m and m.group(1).lower() not in found:
                found[m.group(1).lower()] = p
    return [found[a] for a in ("x64", "x86") if a in found and not vc_runtime_installed(game, a)]


def install_vc_redists(game: Game, timeout: float = 600) -> list[str]:
    """Installe en silencieux les runtimes Visual C++ manquants. Renvoie les lignes de journal."""
    notes = []
    for exe in missing_vc_redists(game):
        arch = VC_REDIST_NAME.match(exe.name).group(1).lower()
        try:
            rc = subprocess.run([_umu(), str(exe), "/install", "/quiet", "/norestart"],
                                cwd=str(exe.parent), env=environment(game), timeout=timeout,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL).returncode
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
            notes.append(f"Runtime Visual C++ {arch} : échec ({e})")
            continue
        ok = vc_runtime_installed(game, arch)
        notes.append(f"Runtime Visual C++ {arch} installé" if ok
                     else f"Runtime Visual C++ {arch} : non installé (code {rc})")
    return notes


def wait_wineserver(game: Game, timeout: float = 600) -> None:
    """Attend que tout ce qui tourne dans le préfixe soit terminé (décompresseurs en arrière-plan)."""
    ws = Path(proton_path(game)) / "files/bin/wineserver"
    if not ws.exists():
        return
    try:
        subprocess.run([str(ws), "-w"], env=environment(game), timeout=timeout,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        pass


def game_command(game: Game) -> tuple[list[str], dict, list[str]]:
    """Commande, environnement et lignes de journal pour lancer le jeu avec ses réglages."""
    exe = game.exe_path
    if not exe or not exe.exists():
        raise FileNotFoundError(f"Exécutable introuvable : {exe}")
    env = environment(game)
    notes = []
    overrides = dll_overrides(exe)
    if overrides:
        rule = ",".join(overrides) + "=n,b"
        env["WINEDLLOVERRIDES"] = ";".join(x for x in (env.get("WINEDLLOVERRIDES"), rule) if x)
        notes.append(f"DLL du jeu prioritaires sur Wine : {rule}")
    if game.mangohud:
        env["MANGOHUD"] = "1"
        notes.append("MangoHud activé")
    # Hors Steam, Proton donne les manettes PlayStation en HID brut : un jeu qui gère la
    # DualSense la voit telle quelle (boutons PlayStation, gâchettes), un jeu qui ne lit
    # que XInput ne voit rien. Par SDL, Wine en fait une manette Xbox. Lancé depuis Steam,
    # Steam Input s'en charge déjà (et SDL ferait apparaître une 2e manette).
    if "SteamGameId" not in os.environ:
        mode, why = pad_choice(game)
        if mode == "xbox":
            env["PROTON_PREFER_SDL"] = "1"
            notes.append(f"Manette vue comme une manette Xbox (PROTON_PREFER_SDL=1){why}")
        else:
            notes.append(f"Manette PlayStation donnée telle quelle au jeu{why}")
    extra = parse_env(game.env)
    if extra:
        env.update(extra)
        notes.append("Variables : " + " ".join(f"{k}={v}" for k, v in extra.items()))
    cmd = [_umu(), str(exe), *shlex.split(game.launch_args or "")]
    if game.gamescope and shutil.which("gamescope"):
        cmd = ["gamescope", *shlex.split(game.gamescope_args or ""), "--", *cmd]
        notes.append(f"Gamescope : {game.gamescope_args}")
    notes.append(f"Proton : {env['PROTONPATH']}")
    return cmd, env, notes


def playstation_detected(game: Game) -> str:
    """Raison pour laquelle ce jeu gère la DualSense lui-même (« » : non), mise en cache."""
    exe = game.exe_path
    try:
        key = f"{game.exe}|{exe.stat().st_size}|"
    except (OSError, AttributeError):
        return ""
    if game.pad_scan.startswith(key):
        return game.pad_scan[len(key):]
    why = playstation_support(exe)
    game.pad_scan = key + why
    try:
        game.save()
    except OSError:
        pass
    return why


def pad_choice(game: Game) -> tuple[str, str]:
    """(« playstation » ou « xbox », explication pour le journal)."""
    if game.pad_mode in ("playstation", "xbox"):
        return game.pad_mode, " (choisi dans les réglages)"
    why = playstation_detected(game)
    if why:
        return "playstation", f" (le jeu la gère : {why})"
    return "xbox", " (le jeu ne gère que les manettes Xbox)"


def is_running(game: Game) -> bool:
    try:
        pid = int(game.pid_file.read_text().strip())
        os.kill(pid, 0)
    except (OSError, ValueError):
        return False
    return True


def play(game: Game) -> int:
    """Lance le jeu et attend sa fin ; met à jour le temps de jeu. Bloquant."""
    cmd, env, notes = game_command(game)
    exe = game.exe_path
    log = open(game.run_log, "wb")
    log.write(f"=== Lancement {time.ctime()} : {exe}\n".encode())
    for n in notes:
        log.write(f"=== {n}\n".encode())
    log.flush()
    started = time.time()
    proc = subprocess.Popen(cmd, cwd=str(exe.parent), env=env, stdin=subprocess.DEVNULL,
                            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    game.pid_file.write_text(str(proc.pid))
    fresh = library.get(game.slug, game.dir.parent) or game
    fresh.last_played = started
    fresh.save()
    try:
        rc = proc.wait()
    finally:
        game.pid_file.unlink(missing_ok=True)
        try:
            fresh = library.get(game.slug, game.dir.parent) or game  # relu : l'interface a pu l'enregistrer
            ended = time.time()
            fresh.playtime += ended - started
            fresh.save()
            stats.record(game.dir, started, ended)
            try:
                if ended - started >= saves.AUTO_MIN_SECONDS and config.load()["auto_backup"]:
                    arc = saves.backup(fresh, auto=True)
                    saves.prune_auto(fresh.slug, int(config.load()["auto_backup_keep"]))
                    if arc:
                        log.write(f"=== Saves sauvegardées : {arc.name}\n".encode())
            except (OSError, ValueError, tarfile.TarError) as e:
                log.write(f"=== Sauvegarde automatique impossible : {e}\n".encode())
        finally:
            log.close()
    return rc


# Un installateur qui n'écrit plus peut encore travailler : la vérification finale des
# repacks relit tout le jeu sans rien écrire, parfois plus de 10 min. On regarde donc
# aussi le temps processeur et les lectures des processus du préfixe.
ACTIVE_CPU_TICKS = 50               # 0,5 s de processeur entre deux mesures (toutes les 2 s)
ACTIVE_READ_BYTES = 20 * 1024 ** 2  # ou 20 Mo lus


def prefix_activity(prefix: Path, proc: Path = Path("/proc")) -> tuple[int, int]:
    """(ticks de processeur, octets lus) cumulés des processus lancés avec ce WINEPREFIX."""
    want = f"WINEPREFIX={prefix}".encode()
    cpu = read = 0
    for d in proc.iterdir():
        if not d.name.isdigit():
            continue
        try:
            if want not in (d / "environ").read_bytes().split(b"\0"):
                continue
            fields = (d / "stat").read_text().rsplit(")", 1)[1].split()
            cpu += int(fields[11]) + int(fields[12])  # utime + stime (champs 14 et 15)
            for line in (d / "io").read_text().splitlines():
                if line.startswith("rchar:"):
                    read += int(line.split()[1])
        except (OSError, ValueError, IndexError):
            continue  # processus disparu ou illisible
    return cpu, read


def busy(prev: tuple[int, int] | None, cur: tuple[int, int]) -> bool:
    """L'installateur a-t-il travaillé entre deux mesures de prefix_activity ?"""
    if prev is None:
        return False
    return (cur[0] - prev[0] >= ACTIVE_CPU_TICKS) or (cur[1] - prev[1] >= ACTIVE_READ_BYTES)


def stalled(written_at: float, active_at: float, now: float,
            quiet: float = 600, hard: float = 7200) -> bool:
    """Arrêter l'installation ? Rien d'écrit ni de travail depuis `quiet`, ou rien d'écrit
    depuis `hard` même s'il travaille (installateur parti dans une boucle)."""
    idle_write = now - written_at
    return idle_write >= hard or (idle_write >= quiet and now - max(written_at, active_at) >= quiet)


def kill_prefix(game: Game) -> None:
    ws = Path(proton_path(game)) / "files/bin/wineserver"
    if ws.exists():
        subprocess.run([str(ws), "-k"], env=environment(game),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
