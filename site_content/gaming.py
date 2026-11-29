"""Steam play sessions: a small log of what was played, for how long and with whom.

records/gaming/steam_sessions.json holds sessions as Liam reports them. The Steam page
charts them, and the time ledger counts them as leisure.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
import json
from pathlib import Path
from typing import Any

from .athletics_views import _day, _downloads, _e, _hero, _metrics, _section, _table
from .finance_views import BLUE, GREEN, _hbars, _notes, _stat_card

__all__ = ["STEAM_SOURCE", "load_steam_sessions", "steam_body", "steam_rows"]

STEAM_SOURCE = Path("records/gaming/steam_sessions.json")
COMPANY = ("solo", "friends", "family")


def load_steam_sessions(root: Path) -> dict[str, Any]:
    """Sessions oldest first, with totals. Fails with the entry number when a session is unreadable."""
    path = root / STEAM_SOURCE
    raw = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"sessions": []}
    sessions = []
    for number, item in enumerate(raw.get("sessions", []), 1):
        where = f"{STEAM_SOURCE.as_posix()} session {number}"
        try:
            day = date.fromisoformat(str(item["date"])).isoformat()
            hours = float(item["hours"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"{where}: needs a date (YYYY-MM-DD) and hours") from None
        game, company = str(item.get("game", "")).strip(), str(item.get("with", "solo")).strip().lower()
        if not game or not 0 < hours <= 24 or company not in COMPANY:
            raise ValueError(f"{where}: needs a game, hours between 0 and 24, and with = solo, friends or family")
        sessions.append({"date": day, "game": game, "hours": hours, "with": company})
    sessions.sort(key=lambda s: (s["date"], s["game"]))
    games: dict[str, dict[str, Any]] = defaultdict(lambda: {"hours": 0.0, "sessions": 0, "shared": 0.0})
    for session in sessions:
        entry = games[session["game"]]
        entry["hours"] += session["hours"]
        entry["sessions"] += 1
        entry["shared"] += session["hours"] if session["with"] != "solo" else 0.0
    total = sum(s["hours"] for s in sessions)
    shared = sum(s["hours"] for s in sessions if s["with"] != "solo")
    return {
        "sessions": sessions,
        "games": [{"game": game, **values} for game, values in sorted(games.items(), key=lambda kv: -kv[1]["hours"])],
        "summary": {"sessions": len(sessions), "hours": total, "games": len(games), "sharedHours": shared,
                    "days": len({s["date"] for s in sessions}),
                    "firstDate": sessions[0]["date"] if sessions else "", "lastDate": sessions[-1]["date"] if sessions else ""},
        "about": str(raw.get("about", "")),
    }


def steam_rows(data: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    return {"steam-sessions": data["sessions"]}


def steam_body(data: dict[str, Any], lead: str = "") -> str:
    summary, sessions = data["summary"], data["sessions"]
    if not sessions:
        return (f'<main id="main-content" class="collection-page sports-page athletics-page">{lead}'
                + _hero("Gaming / Steam", "No sessions yet", "Steam,<br>session by <em>session.</em>", "No play sessions have been logged yet.", "", "")
                + "</main>")
    share = summary["sharedHours"] / summary["hours"] * 100
    deck = (f"{summary['sessions']} sessions on {summary['days']} days since {_day(summary['firstDate'])}: {summary['hours']:g} hours across "
            f"{summary['games']} games, {share:.0f}% of it with friends.")
    hero = _hero("Gaming / Steam", "Play sessions", "Steam,<br>session by <em>session.</em>", deck,
                 '<a class="button primary" href="#steam-games-title">Hours by game</a><a class="button ghost" href="#steam-sessions-title">Every session</a>',
                 _stat_card([(f"{summary['hours']:g} h", "played"), (str(summary["games"]), "games"), (f"{share:.0f}%", "with friends")]))
    metrics = _metrics([
        ("Sessions", str(summary["sessions"]), f"{_day(summary['firstDate'])} to {_day(summary['lastDate'])}"),
        ("Hours played", f"{summary['hours']:g} h", f"{summary['hours'] / summary['sessions']:.1f} h a session"),
        ("With friends", f"{summary['sharedHours']:g} h", f"{share:.0f}% of the hours"),
        ("Solo", f"{summary['hours'] - summary['sharedHours']:g} h", f"{100 - share:.0f}% of the hours"),
    ])
    chart = _hbars("steam-games", "Hours played per game (h)", "One bar per game, longest first, with how much of it was with friends.",
                   [(g["game"], g["hours"], GREEN if g["shared"] else BLUE,
                     f"{g['sessions']} session{'s' if g['sessions'] != 1 else ''}" + (f" · {g['shared']:g} h with friends" if g["shared"] else " · solo"))
                    for g in data["games"]], fmt=lambda v: f"{v:g} h")
    table = _table("Every play session.", ["Date", "Game", "Hours", "With"],
                   [[_day(s["date"]), s["game"], f"{s['hours']:g} h", s["with"].capitalize()] for s in sessions], "steam-sessions-table")
    notes = _notes(["Hours are the ones Liam reported, not playtime read from Steam.",
                    "These sessions also count as Video games in the Time Allocation Ledger."])
    return (f'<main id="main-content" class="collection-page sports-page athletics-page">{lead}{hero}'
            f'<p class="sports-scope">{_e(data["about"])}</p>{metrics}'
            + _section("01", "Games", "Hours by game.", "steam-games-title", chart)
            + _section("02", "Sessions", "Every session, in order.", "steam-sessions-title", table + notes)
            + _section("··", "Data", "Download the log.", "steam-data-title", _downloads(3, [("steam-sessions.csv", "Sessions (CSV)")]))
            + "</main>")
