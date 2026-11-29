"""Statistiques de jeu : sessions enregistrées dans sessions.jsonl, puis sommes par période."""
import json
import time
from pathlib import Path

from .library import Game

SESSIONS = "sessions.jsonl"
MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
DAY = 86400


def record(game_dir: Path, start: float, end: float) -> None:
    """Ajoute une session (début, fin) au journal du jeu. Ne lève jamais : le temps de jeu prime."""
    try:
        with open(Path(game_dir) / SESSIONS, "a", encoding="utf-8") as f:
            f.write(json.dumps({"start": start, "end": end}) + "\n")
    except (OSError, TypeError, ValueError):
        pass


def load(game_dir: Path) -> list[tuple[float, float]]:
    """Sessions valides (deux nombres, fin après début). Lignes illisibles ignorées, fichier absent : []."""
    out: list[tuple[float, float]] = []
    try:
        lines = (Path(game_dir) / SESSIONS).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            d = json.loads(line)
            a, b = d["start"], d["end"]
        except (ValueError, KeyError, TypeError):
            continue
        if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (a, b)) and b > a:
            out.append((a, b))
    return out


def overlap(sessions, a: float, b: float) -> float:
    """Secondes jouées dans [a, b) ; les sessions qui débordent sont coupées."""
    return sum(max(0.0, min(e, b) - max(s, a)) for s, e in sessions)


def week_start(now: float) -> float:
    """Lundi 00:00, heure locale."""
    t = time.localtime(now)
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday - t.tm_wday, 0, 0, 0, 0, 0, -1))


def month_start(now: float) -> float:
    """Le 1er du mois à 00:00, heure locale."""
    t = time.localtime(now)
    return time.mktime((t.tm_year, t.tm_mon, 1, 0, 0, 0, 0, 0, -1))


def months(now: float, n: int = 12) -> list[tuple[str, float, float]]:
    """(libellé, début, fin) des n derniers mois, du plus ancien au mois en cours."""
    t = time.localtime(now)
    idx = t.tm_year * 12 + (t.tm_mon - 1)
    out = []
    for i in range(idx - n + 1, idx + 1):
        y, m = divmod(i, 12)
        y2, m2 = divmod(i + 1, 12)
        out.append((MONTHS[m], time.mktime((y, m + 1, 1, 0, 0, 0, 0, 0, -1)),
                    time.mktime((y2, m2 + 1, 1, 0, 0, 0, 0, 0, -1))))
    return out


def _periods(sessions, now: float) -> dict:
    return {"week": overlap(sessions, week_start(now), now + 1),
            "months": [(lab, overlap(sessions, a, b)) for lab, a, b in months(now)]}


def summary(games: list[Game], now: float) -> dict:
    """Semaine, mois, total, top 5 des 30 derniers jours et 12 mois, tous jeux confondus."""
    ms = months(now)
    week = month = 0.0
    top = []
    per_month = [0.0] * len(ms)
    ws, mst = week_start(now), month_start(now)
    for g in games:
        sess = load(g.dir)
        week += overlap(sess, ws, now + 1)
        month += overlap(sess, mst, now + 1)
        for i, (_, a, b) in enumerate(ms):
            per_month[i] += overlap(sess, a, b)
        recent = overlap(sess, now - 30 * DAY, now)
        if recent > 0:
            top.append((g, recent))
    top.sort(key=lambda x: x[1], reverse=True)
    return {"week": week, "month": month, "total": sum(g.playtime for g in games),
            "top": top[:5], "months": [(lab, per_month[i]) for i, (lab, _, _) in enumerate(ms)]}


def game_summary(game: Game, now: float) -> dict:
    """Semaine et 12 mois pour un seul jeu."""
    return _periods(load(game.dir), now)
