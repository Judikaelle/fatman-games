"""Jaquettes : cherche le jeu sur la boutique Steam (nom seulement) et garde l'image dans son dossier."""

import json
import re
import shutil
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import library
from .library import Game, update_fields

LIBRARYCACHE = Path.home() / ".local/share/Steam/appcache/librarycache"  # images déjà chargées par Steam

UA = {"User-Agent": "fatman-games/1.0"}
SEARCH = "https://store.steampowered.com/api/storesearch/?term={q}&l=french&cc=FR"
CDN = "https://shared.steamstatic.com/store_item_assets/"
ASSETS = CDN + "steam/apps/{id}/{name}"
# Les jeux récents rangent leurs images sous un dossier à empreinte (…/<hash>/library_capsule.jpg) :
# seule l'API de la boutique donne le chemin exact.
ITEMS = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/?input_json={q}"
# Portrait d'abord ; à défaut la bannière (recadrée par la carte).
ASSET_KEYS = ["library_capsule_2x", "library_capsule", "header"]
# Anciens jeux : chemins sans empreinte, si l'API ne répond pas.
FILES = ["library_600x900_2x.jpg", "library_600x900.jpg", "header.jpg"]


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def _get(url: str, timeout: float = 10) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def find_appid(name: str) -> int:
    want = _norm(name)
    # La recherche Steam ne trouve rien avec certains signes (« STAR WARS - Galactic Racer ») :
    # on réessaie alors avec le nom nettoyé (« star wars galactic racer »).
    for query in dict.fromkeys([name, want]):
        data = json.loads(_get(SEARCH.format(q=urllib.parse.quote(query))))
        items = data.get("items") or []
        for it in items:                       # nom identique
            if _norm(it.get("name", "")) == want:
                return int(it["id"])
        for it in items:                       # « Nom: Édition Deluxe » commence par le nom voulu
            if _norm(it.get("name", "")).startswith(want + " "):
                return int(it["id"])
    return 0


def search(term: str) -> list[dict]:
    """Jeux de la boutique Steam dont le nom correspond : [{"appid", "name", "image"}]. [] hors ligne."""
    try:
        data = json.loads(_get(SEARCH.format(q=urllib.parse.quote(term))))
        return [{"appid": int(it["id"]), "name": it.get("name", ""), "image": it.get("tiny_image", "")}
                for it in data.get("items") or []]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _assets(appid: int) -> tuple[str, dict]:
    """(asset_url_format, assets) de la boutique Steam, ou ("", {}) sans réponse."""
    try:
        q = json.dumps({"ids": [{"appid": appid}], "context": {"language": "french", "country_code": "FR"},
                        "data_request": {"include_assets": True}})
        data = json.loads(_get(ITEMS.format(q=urllib.parse.quote(q))))
        assets = data["response"]["store_items"][0].get("assets") or {}
        return assets.get("asset_url_format", ""), assets
    except (OSError, ValueError, KeyError, IndexError):
        return "", {}


def _urls(appid: int, keys: list[str], legacy: list[str]) -> list[str]:
    fmt, assets = _assets(appid)
    urls = [CDN + fmt.replace("${FILENAME}", assets[k]) for k in keys
            if assets.get(k) and "${FILENAME}" in fmt]
    return urls + [ASSETS.format(id=appid, name=f) for f in legacy]


def image_urls(appid: int) -> list[str]:
    """Adresses des jaquettes candidates, de la meilleure à la moins bonne."""
    return _urls(appid, ASSET_KEYS, FILES)


def header_urls(appid: int) -> list[str]:
    """Adresses de la bannière horizontale (« capsule »), de la meilleure à la moins bonne."""
    return _urls(appid, ["header_2x", "header", "main_capsule_2x", "main_capsule"], ["header.jpg"])


class Offline(OSError):
    """Aucune réponse du réseau (ni même une erreur HTTP) : rien n'a pu être vérifié."""


class _Stale(Exception):
    """Le jeu a changé pendant le téléchargement : l'image reçue ne lui correspond plus."""


def _still_wanted(game: Game, was: int, cover: bool = True) -> bool:
    """Vrai si, sur le disque, le jeu attend toujours cette image : même jeu Steam qu'au départ
    (`was`) et, pour la jaquette, pas de jaquette perso posée entre-temps."""
    fresh = library.get(game.slug, game.dir.parent)
    if fresh is None or fresh.steam_appid != was:
        return False
    return not (cover and fresh.cover_custom)


def _download(urls: list[str], dest: Path, magic: bytes = b"\xff\xd8\xff", keep=None) -> bool:
    """Télécharge la première adresse qui donne une vraie image. `keep()` est revérifié juste avant
    de remplacer `dest` ; faux → `_Stale`, rien n'est écrit. Lève `Offline` si aucune adresse n'a
    répondu du tout (erreurs HTTP comprises : le serveur, lui, a répondu)."""
    reached = not urls
    for url in urls:
        try:
            img = _get(url)
        except urllib.error.HTTPError:
            reached = True
            continue
        except OSError:
            continue
        reached = True
        if img.startswith(magic):  # vrai JPEG (ou PNG pour le logo)
            tmp = Path(str(dest) + ".tmp")
            tmp.write_bytes(img)
            if keep and not keep():
                tmp.unlink(missing_ok=True)
                raise _Stale
            tmp.replace(dest)
            return True
    if not reached:
        raise Offline("Pas de connexion.")
    return False


def fetch_hero(game: Game) -> bool:
    """Grande illustration horizontale (bibliothèque Steam) pour le bandeau « Reprendre »."""
    appid = game.steam_appid
    if not appid:
        return False
    try:
        ok = _download(_urls(appid, ["library_hero"], ["library_hero.jpg"]), game.hero,
                       keep=lambda: _still_wanted(game, appid, cover=False))
    except _Stale:
        return False
    except (OSError, ValueError):
        return False
    if not _still_wanted(game, appid, cover=False):
        return False  # autre jeu Steam choisi entre-temps : ne pas marquer l'ancien
    update_fields(game, hero_checked=True)
    return ok


def fetch(game: Game) -> bool:
    """Télécharge cover.jpg si possible. Marque le jeu comme vérifié dans tous les cas, sauf hors
    ligne (False sans `cover_checked`) ou si le jeu a changé pendant le téléchargement (jaquette
    perso, autre jeu Steam) : alors rien n'est écrit."""
    if game.cover_custom:
        return False  # jaquette choisie par l'utilisateur : on n'y touche pas
    was = game.steam_appid
    ok = False
    try:
        appid = was or find_appid(game.name)
        if appid:
            ok = _download(image_urls(appid), game.cover, keep=lambda: _still_wanted(game, was))
    except _Stale:
        return False
    except (OSError, ValueError):
        return False  # pas de réseau : on réessaiera au prochain lancement
    if not _still_wanted(game, was):
        return False
    update_fields(game, steam_appid=appid, cover_checked=True)
    return ok


def fetch_header(game: Game) -> bool:
    """Bannière horizontale (header.jpg), pour la vignette « large » de Steam."""
    if not game.steam_appid:
        return False
    try:
        return _download(header_urls(game.steam_appid), game.header)
    except (OSError, ValueError):
        return False


def fetch_logo(game: Game) -> bool:
    """Logo transparent (logo.png) : boutique Steam, sinon copie du cache local de Steam."""
    if not game.steam_appid:
        return False
    png = b"\x89PNG"
    try:
        if _download([ASSETS.format(id=game.steam_appid, name="logo.png")], game.logo, png):
            return True
    except OSError:
        pass
    try:
        found = next((LIBRARYCACHE / str(game.steam_appid)).rglob("logo.png"), None)
        if found and found.read_bytes().startswith(png):
            shutil.copyfile(found, game.logo)
            return True
    except OSError:
        pass
    return False


def ensure_art(game: Game) -> None:
    """Complète les images manquantes (jaquette, illustration, bannière, logo). Ne lève jamais.

    Chaque étape est tentée seule : un échec n'empêche pas les suivantes."""
    steps = [
        (lambda: not game.cover_custom and not game.cover.exists() and not game.cover_checked, fetch),
        (lambda: not game.hero.exists() and not game.hero_checked, fetch_hero),
        (lambda: not game.header.exists(), fetch_header),
        (lambda: not game.logo.exists(), fetch_logo),
    ]
    for needed, step in steps:
        try:
            if needed():
                step(game)
        except (OSError, ValueError):
            pass


def set_appid(game: Game, appid: int) -> None:
    """Change le jeu Steam associé : les images viennent alors du nouveau jeu (sauf la jaquette perso)."""
    update_fields(game, steam_appid=appid, cover_checked=False, hero_checked=False)
    for f in (game.hero, game.header, game.logo) + (() if game.cover_custom else (game.cover,)):
        f.unlink(missing_ok=True)
    ensure_art(game)


def use_custom_cover(game: Game, jpeg: bytes) -> None:
    """Pose une jaquette choisie par l'utilisateur ; lève ValueError si ce n'est pas un JPEG."""
    if not jpeg.startswith(b"\xff\xd8\xff"):
        raise ValueError("pas un JPEG")
    tmp = Path(str(game.cover) + ".tmp")
    tmp.write_bytes(jpeg)
    tmp.replace(game.cover)
    update_fields(game, cover_custom=True, cover_checked=True)


def reset_cover(game: Game) -> bool:
    """Reprend la jaquette de Steam à la place de celle choisie.

    La jaquette perso reste de côté (`cover.jpg.custom-bak`) le temps de la recherche :
    - réussite : la jaquette de Steam la remplace, la copie est supprimée, renvoie True ;
    - aucune correspondance : drapeau perso levé, pas d'image (la carte reprend le dégradé),
      renvoie False sans erreur ;
    - hors ligne : la jaquette perso et son drapeau sont rétablis, lève `Offline`."""
    bak = Path(str(game.cover) + ".custom-bak")
    if game.cover.exists():
        game.cover.replace(bak)
    update_fields(game, cover_custom=False, cover_checked=False)

    def restore():
        if bak.exists():
            bak.replace(game.cover)
            update_fields(game, cover_custom=True, cover_checked=True)
    try:
        ok = fetch(game)
        fresh = library.get(game.slug, game.dir.parent)
    except BaseException:
        restore()
        raise
    if ok:
        bak.unlink(missing_ok=True)
        return True
    if fresh is not None and fresh.cover_custom:  # une autre jaquette perso a été posée entre-temps
        bak.unlink(missing_ok=True)
        return False
    if fresh is not None and not fresh.cover_checked:  # fetch n'a rien vérifié : hors ligne
        restore()
        raise Offline("Pas de connexion.")
    bak.unlink(missing_ok=True)
    return False
