"""Formatage lisible du temps de jeu et des dates (« 3 h 05 », « hier »…)."""

import time

MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
          "septembre", "octobre", "novembre", "décembre"]


def date(ts: float) -> str:
    """« 04/12/2026 » ; chaîne vide sans date."""
    return time.strftime("%d/%m/%Y", time.localtime(ts)) if ts else ""


def since(ts: float, now: float | None = None) -> str:
    """« aujourd'hui », « hier », « il y a 3 jours », « le 4 novembre » (année si différente)."""
    now = now or time.time()
    day = time.localtime(ts)
    today = time.localtime(now)
    days = (time.mktime(today[:3] + (0, 0, 0, 0, 0, -1)) - time.mktime(day[:3] + (0, 0, 0, 0, 0, -1)))
    days = round(days / 86400)
    if days <= 0:
        return "aujourd'hui"
    if days == 1:
        return "hier"
    if days < 7:
        return f"il y a {days} jours"
    text = f"le {day.tm_mday} {MONTHS[day.tm_mon - 1]}"
    return text if day.tm_year == today.tm_year else f"{text} {day.tm_year}"


def duration(sec: float) -> str:
    """« 45 min », « 3 h 05 » ; dès 10 h les heures seules (« 12 h ») ; vide sous une minute."""
    m = int(sec // 60)
    if m < 1:
        return ""
    if m < 60:
        return f"{m} min"
    h, rest = divmod(m, 60)
    return f"{h} h" if h >= 10 else f"{h} h {rest:02d}"


def card_line(playtime: float, last_played: float, now: float | None = None) -> str:
    """Ligne de carte : « 3 h 05 · hier », « hier » ou « Jamais lancé »."""
    if not last_played:
        return "Jamais lancé"
    return " · ".join(p for p in (duration(playtime), since(last_played, now)) if p)


def session_line(started: float, playtime: float, now: float | None = None) -> str:
    """Ligne d'une partie en cours : « En jeu depuis 25 min · 12 h au total »."""
    now = now or time.time()
    elapsed = duration(now - started)
    if not elapsed:
        return "Lancé à l'instant"
    text = f"En jeu depuis {elapsed}"
    total = duration(playtime)
    return f"{text} · {total} au total" if total else text
