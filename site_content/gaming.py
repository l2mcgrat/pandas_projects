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

__all__ = ["STEAM_SOURCE", "load_steam_measured", "load_steam_sessions", "steam_body", "steam_rows"]

STEAM_SOURCE = Path("records/gaming/steam_sessions.json")
STEAM_LIBRARY = Path("records/gaming/steam_library.json")
STEAM_PLAYTIME = Path("records/gaming/steam_playtime.jsonl")
COMPANY = ("solo", "friends", "family")


def load_steam_measured(root: Path) -> dict[str, Any]:
    """The Steam library, and play measured from the hourly playtime log: hours per game per day.

    A change between two log lines is counted on the Toronto date half an hour before the later
    line, since the hourly check reads totals that moved during the hour before it.
    """
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    library = json.loads((root / STEAM_LIBRARY).read_text(encoding="utf-8")) if (root / STEAM_LIBRARY).is_file() else {"games": []}
    names = {str(g["appid"]): g["name"] for g in library["games"]}
    path = root / STEAM_PLAYTIME
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.is_file() else []
    totals: dict[str, int] = {}
    days: dict[tuple[str, str], float] = defaultdict(float)
    for index, line in enumerate(lines):
        if index:
            moment = datetime.strptime(line["at"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=ZoneInfo("UTC"))
            day = (moment - timedelta(minutes=30)).astimezone(ZoneInfo("America/Toronto")).date().isoformat()
            for appid, minutes in line["minutes"].items():
                gained = minutes - totals.get(appid, minutes)
                if gained > 0:
                    days[(day, names.get(appid, appid))] += gained / 60.0
        totals.update(line["minutes"])
    two_weeks = lines[0].get("twoWeeks", {}) if lines else {}
    first_read = ""
    if lines:
        first_read = (datetime.strptime(lines[0]["at"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=ZoneInfo("UTC"))
                      .astimezone(ZoneInfo("America/Toronto")).date().isoformat())
    return {
        "library": library["games"], "updatedAt": library.get("updatedAt", ""),
        "since": first_read,
        "days": [{"date": day, "game": game, "hours": round(hours, 2)} for (day, game), hours in sorted(days.items())],
        "twoWeeksBefore": sorted(({"game": names.get(a, a), "hours": round(m / 60, 1)} for a, m in two_weeks.items()), key=lambda g: -g["hours"]),
        "lifetimeHours": round(sum(g["minutes"] for g in library["games"]) / 60, 1),
    }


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
        "measured": load_steam_measured(root),
    }


def steam_rows(data: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    measured = data.get("measured") or {}
    return {"steam-sessions": data["sessions"],
            "steam-library": [{"game": g["name"], "hours": round(g["minutes"] / 60, 1),
                               "lastPlayed": date.fromtimestamp(g["lastPlayed"]).isoformat() if g.get("lastPlayed") else ""}
                              for g in measured.get("library", [])],
            "steam-measured-days": measured.get("days", [])}


def _library_section(measured: dict[str, Any], sessions: list[dict[str, Any]]) -> str:
    library = [g for g in measured.get("library", []) if g["minutes"]]
    if not library:
        return ""
    chart = _hbars("steam-library", "Lifetime hours per game, from Steam (h)", "Steam's own playtime counter for every game played at least once.",
                   [(g["name"], g["minutes"] / 60, BLUE, f"last played {date.fromtimestamp(g['lastPlayed']):%b %d, %Y}" if g["lastPlayed"] else "")
                    for g in library], fmt=lambda v: f"{v:,.0f} h")
    recent = measured.get("twoWeeksBefore", [])
    reported: dict[str, float] = defaultdict(float)
    for session in sessions:
        reported[session["game"]] += session["hours"]
    lifetime = {g["name"]: g["minutes"] / 60 for g in measured.get("library", [])}
    checks = []
    for game, hours in sorted(reported.items()):
        steam_name = next((name for name in lifetime if name.rstrip("?").lower() == game.rstrip("?").lower()), None)
        if steam_name is not None:
            checks.append([game, f"{hours:g} h", f"{lifetime[steam_name]:.1f} h"])
    notes = [f"Steam counts {measured['lifetimeHours']:,.0f} hours across {len(library)} games played since the account was made. "
             "Idle time with a game open counts too, so the biggest totals include games left running."]
    if recent:
        notes.append(f"In the two weeks before {_day(measured['since'])}: " + ", ".join(f"{g['game']} {g['hours']:g} h" for g in recent) + ".")
    table = ""
    if checks:
        table = _table("Hours Liam reported against Steam's lifetime counter for the same game.", ["Game", "Reported (all sessions)", "Steam, lifetime"],
                       checks, "steam-check-table")
        notes.append("Where the reported hours are higher than Steam's lifetime total, the reported sessions were rounded up.")
    return chart + table + _notes(notes)


def _measured_section(measured: dict[str, Any]) -> str:
    days = measured.get("days", [])
    if not measured.get("since"):
        return ""
    if not days:
        return _notes([f"Steam's totals were first read on {_day(measured['since'])}. Every change an hourly check finds after that is play, "
                       "and it shows up here and in the Time Allocation Ledger. Nothing has been measured yet."])
    table = _table("Play measured from Steam's hourly totals.", ["Date", "Game", "Hours"],
                   [[_day(d["date"]), d["game"], f"{d['hours']:.1f} h"] for d in days[::-1]], "steam-measured-table")
    return table + _notes(["Measured hours replace the reported ones on any day where Steam saw more play."])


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
    measured = data.get("measured") or {}
    library, live = _library_section(measured, sessions), _measured_section(measured)
    downloads = [("steam-sessions.csv", "Sessions (CSV)")] + ([("steam-library.csv", "Library (CSV)")] if measured.get("library") else [])
    return (f'<main id="main-content" class="collection-page sports-page athletics-page">{lead}{hero}'
            f'<p class="sports-scope">{_e(data["about"])}</p>{metrics}'
            + _section("01", "Games", "Hours by game.", "steam-games-title", chart)
            + _section("02", "Sessions", "Every session, in order.", "steam-sessions-title", table + notes)
            + (_section("03", "Library", "What Steam has counted.", "steam-library-title", library) if library else "")
            + (_section("04", "Measured", "Play measured hour by hour.", "steam-measured-title", live) if live else "")
            + _section("··", "Data", "Download the log.", "steam-data-title", _downloads(3, downloads))
            + "</main>")
