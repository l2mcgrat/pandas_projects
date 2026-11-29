"""Daily Routines & Habits: which habits held on which days, from the logs the time ledger already reads.

load_habits(ledger, health) works on the ledger's whole weeks. A habit is hit, missed or,
when its log has no entry for the day, not logged; rates use only the days with data.
habits_body renders static SVG and tables, no scripts.
"""

from __future__ import annotations

from datetime import date
from statistics import mean, pstdev
from typing import Any

from .athletics_views import _chart, _downloads, _e, _hero, _metrics, _section, _table
from .finance_views import AMBER, BLUE, GREEN, _hbars, _notes, _stat_card

__all__ = ["HABITS", "habit_rows", "habits_body", "load_habits"]

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
# key, label, the log it reads
HABITS = (
    ("sleep7", "Slept 7 hours or more", "Sleep log"),
    ("trained", "Trained (lift, swim or run)", "Lifting, swimming and running logs"),
    ("deficit", "Hit the calorie-deficit target", "Diet log"),
    ("song", "Worked on a song", "Lyric commits in the music repository"),
    ("played", "Played a game", "Steam session log"),
)
ACTIVITIES = ("lifting", "swimming", "running", "rap", "gaming")


def _streaks(states: list[bool | None]) -> tuple[int, int]:
    """(current, longest) run of hits. A day without data ends a run."""
    longest = run = 0
    for state in states:
        run = run + 1 if state else 0
        longest = max(longest, run)
    return run, longest


def load_habits(ledger: dict[str, Any], health: dict[str, Any]) -> dict[str, Any]:
    days = ledger["days"]
    target = health["diet"]["summary"]["targetDeficit"]
    deficits = {d["date"]: d.get("deficit") for d in health["diet"]["days"]}
    slept = {n["date"] for n in health["sleep"]["nights"] if n.get("hours") is not None}
    grid = []
    for day in days:
        deficit = deficits.get(day["date"])
        grid.append({
            "date": day["date"], "weekday": day["weekday"],
            "sleep7": (day["sleep"] >= 7.0) if day["date"] in slept else None,
            "trained": day["lifting"] + day["swimming"] + day["running"] > 0,
            "deficit": (deficit >= target) if deficit is not None else None,
            "song": day["rap"] > 0,
            "played": day.get("gaming", 0.0) > 0,
        })
    habits = []
    for key, label, source in HABITS:
        states = [row[key] for row in grid]
        known = [s for s in states if s is not None]
        current, longest = _streaks(states)
        habits.append({"key": key, "label": label, "source": source, "daysWithData": len(known), "daysHit": sum(known),
                       "rate": sum(known) / len(known) if known else None, "currentStreak": current, "longestStreak": longest})
    weekdays = []
    for index, name in enumerate(WEEKDAYS):
        rows = [(day, row) for day, row in zip(days, grid) if date.fromisoformat(day["date"]).weekday() == index]
        nights = [day["sleep"] for day, row in rows if row["sleep7"] is not None]
        weekdays.append({
            "weekday": name, "days": len(rows),
            "sleepMean": round(mean(nights), 2) if nights else None,
            "sleepSpread": round(pstdev(nights), 2) if len(nights) > 1 else None,
            "trained": sum(row["trained"] for _, row in rows) / len(rows) if rows else 0.0,
            **{activity: sum(day.get(activity, 0.0) > 0 for day, _ in rows) / len(rows) if rows else 0.0 for activity in ("lifting", "swimming", "running")},
            "song": sum(row["song"] for _, row in rows) / len(rows) if rows else 0.0,
        })
    weeks = ledger["weeks"]
    steadiness = []
    for activity in ACTIVITIES:
        hours = [week["hours"].get(activity, 0.0) for week in weeks]
        steadiness.append({"activity": activity, "weeksActive": sum(h > 0 for h in hours), "weeks": len(hours),
                           "meanHours": round(mean(hours), 1) if hours else 0.0, "lowest": min(hours, default=0.0), "highest": max(hours, default=0.0)})
    all_nights = [day["sleep"] for day, row in zip(days, grid) if row["sleep7"] is not None]
    work_nights = [day["sleep"] for day, row in zip(days, grid) if row["sleep7"] is not None and date.fromisoformat(day["date"]).weekday() < 5]
    rest_nights = [day["sleep"] for day, row in zip(days, grid) if row["sleep7"] is not None and date.fromisoformat(day["date"]).weekday() >= 5]
    return {
        "firstDate": days[0]["date"] if days else "", "lastDate": days[-1]["date"] if days else "", "days": len(days), "weeks": len(weeks),
        "grid": grid, "habits": habits, "weekdays": weekdays, "steadiness": steadiness,
        "trainingDaysPerWeek": round(sum(row["trained"] for row in grid) / len(weeks), 1) if weeks else 0.0,
        "sleep": {"spread": round(pstdev(all_nights), 2) if len(all_nights) > 1 else None,
                  "weekdayMean": round(mean(work_nights), 2) if work_nights else None,
                  "weekendMean": round(mean(rest_nights), 2) if rest_nights else None},
    }


def habit_rows(habits: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    return {"habits-days": habits["grid"], "habits-summary": habits["habits"], "habits-weekdays": habits["weekdays"]}


def _day_label(iso: str) -> str:
    day = date.fromisoformat(iso)
    return f"{day:%b} {day.day}"


def _grid_svg(habits: dict[str, Any]) -> str:
    grid = habits["grid"]
    left, top, row_h = 215.0, 44.0, 26.0
    cell = min(15.0, (890.0 - left) / max(1, len(grid)))
    parts = []
    for index, row in enumerate(grid):
        if date.fromisoformat(row["date"]).weekday() == 0:
            x = left + index * cell
            parts.append(f'<text x="{x:.1f}" y="{top - 20:.1f}">{_e(_day_label(row["date"]))}</text>'
                         f'<line class="chart-grid" x1="{x - 1:.1f}" x2="{x - 1:.1f}" y1="{top - 12:.1f}" y2="{top + len(HABITS) * row_h:.1f}"/>')
    for number, (key, label, _) in enumerate(HABITS):
        y = top + number * row_h
        parts.append(f'<text x="{left - 10:.1f}" y="{y + 15:.1f}" text-anchor="end">{_e(label)}</text>')
        for index, row in enumerate(grid):
            state = row[key]
            x = left + index * cell
            title = f'{_day_label(row["date"])} ({row["weekday"]}) · {label}: ' + ("yes" if state else "not logged" if state is None else "no")
            if state is None:
                parts.append(f'<rect x="{x:.1f}" y="{y + 3:.1f}" width="{cell - 2:.1f}" height="{row_h - 8:.1f}" rx="2" fill="none" stroke="#ffffff33" stroke-dasharray="2 2"><title>{_e(title)}</title></rect>')
            else:
                parts.append(f'<rect x="{x:.1f}" y="{y + 3:.1f}" width="{cell - 2:.1f}" height="{row_h - 8:.1f}" rx="2" fill="{GREEN if state else "#ffffff1c"}"><title>{_e(title)}</title></rect>')
    height = int(top + len(HABITS) * row_h + 14)
    return _chart("habits-grid", "Habits by day", f"One row per habit and one square per day, {_day_label(habits['firstDate'])} to {_day_label(habits['lastDate'])}. "
                  "A filled square is a day the habit held; a dashed square is a day its log has no entry. Week starts are labelled.", "".join(parts), height)


def habits_body(habits: dict[str, Any], lead: str = "") -> str:
    if not habits["days"]:
        return (f'<main id="main-content" class="collection-page sports-page athletics-page">{lead}'
                + _hero("Stability / Habits", "No weeks yet", "Routines,<br>day by <em>day.</em>", "This page fills in once the sleep log covers a whole week.", "", "")
                + "</main>")
    by_key = {h["key"]: h for h in habits["habits"]}
    sleep, trained = by_key["sleep7"], by_key["trained"]
    span = f"{_day_label(habits['firstDate'])} to {_day_label(habits['lastDate'])}"
    rate = lambda h: f"{h['rate'] * 100:.0f}%" if h["rate"] is not None else "—"
    deck = (f"{habits['days']} days, {span}. Slept 7 hours or more on {sleep['daysHit']} of {sleep['daysWithData']} logged nights and trained on "
            f"{trained['daysHit']} days, {habits['trainingDaysPerWeek']:g} a week.")
    hero = _hero("Stability / Habits", f"{habits['weeks']} weeks", "Routines,<br>day by <em>day.</em>", deck,
                 '<a class="button primary" href="#habits-grid-title">The grid</a>'
                 '<a class="button ghost" href="#habits-weekdays-title">By weekday</a>'
                 '<a class="button ghost" href="../../Time/Time-Allocation-Ledger/index.html">Time ledger ↗</a>',
                 _stat_card([(rate(sleep), "nights of 7 h or more"), (f"{habits['trainingDaysPerWeek']:g}", "training days a week"),
                             (str(trained["longestStreak"]), "longest training streak, days")]))
    spread = habits["sleep"]
    metrics = _metrics([
        ("Sleep, 7 h or more", rate(sleep), f"{sleep['daysHit']} of {sleep['daysWithData']} logged nights · longest run {sleep['longestStreak']} nights"),
        ("Training days", f"{habits['trainingDaysPerWeek']:g} a week", f"{trained['daysHit']} of {habits['days']} days · longest run {trained['longestStreak']} days"),
        ("Deficit target", rate(by_key["deficit"]), f"{by_key['deficit']['daysHit']} of {by_key['deficit']['daysWithData']} logged days"),
        ("Sleep, night to night", f"±{spread['spread']:.2f} h" if spread["spread"] is not None else "—",
         f"Weeknights {spread['weekdayMean']:.1f} h · weekends {spread['weekendMean']:.1f} h" if spread["weekdayMean"] is not None and spread["weekendMean"] is not None else ""),
    ])
    habit_table = _table("Each habit over the period.", ["Habit", "Read from", "Days with data", "Days it held", "Rate", "Run now", "Longest run"],
                         [[h["label"], h["source"], h["daysWithData"], h["daysHit"], rate(h), h["currentStreak"], h["longestStreak"]] for h in habits["habits"]],
                         "habits-table")
    weekday_chart = _hbars("habits-weekdays", "Share of weeks with training, by weekday (%)",
                           "One bar per weekday: the share of weeks in which that day had a lift, swim or run, with the average sleep the night before.",
                           [(w["weekday"], w["trained"] * 100, BLUE if index < 5 else AMBER,
                             f"sleep {w['sleepMean']:.1f} h" if w["sleepMean"] is not None else "") for index, w in enumerate(habits["weekdays"])],
                           fmt=lambda v: f"{v:.0f}%")
    pct = lambda value: f"{value * 100:.0f}%"
    weekday_table = _table("Each weekday: how often each thing happened, and sleep the night before.",
                           ["Weekday", "Days", "Lifted", "Swam", "Ran", "Any training", "Worked on a song", "Sleep, mean", "Sleep, spread"],
                           [[w["weekday"], w["days"], pct(w["lifting"]), pct(w["swimming"]), pct(w["running"]), pct(w["trained"]), pct(w["song"]),
                             f"{w['sleepMean']:.1f} h" if w["sleepMean"] is not None else "—",
                             f"±{w['sleepSpread']:.1f} h" if w["sleepSpread"] is not None else "—"] for w in habits["weekdays"]], "habits-weekdays-table")
    names = {"lifting": "Weightlifting", "swimming": "Swimming", "running": "Running", "rap": "Rap writing and practice", "gaming": "Video games"}
    steady_table = _table("Week to week: how many weeks had each activity, and how much the hours moved.",
                          ["Activity", "Weeks with it", "Mean week", "Lightest week", "Heaviest week"],
                          [[names[s["activity"]], f"{s['weeksActive']} of {s['weeks']}", f"{s['meanHours']:.1f} h", f"{s['lowest']:.1f} h", f"{s['highest']:.1f} h"]
                           for s in habits["steadiness"]], "habits-steadiness-table")
    notes = _notes([
        "Hours behind these habits are the time ledger's: logged values, or logged quantities times a stated assumption.",
        "Meditation, reading, errands, cooking and time with people are not here yet. They start counting once they are logged in the Time Tracker.",
        "A song counts on the day its lyric file was committed, which can be later than the day it was written.",
    ])
    files = [("habits-days.csv", "Days (CSV)"), ("habits-summary.csv", "Habits (CSV)"), ("habits-weekdays.csv", "Weekdays (CSV)")]
    return (f'<main id="main-content" class="collection-page sports-page athletics-page habits-page">{lead}{hero}'
            '<p class="sports-scope">Read from the sleep, diet, training, music and Steam logs. No habit is self-rated: each is a rule applied to a log.</p>'
            f'{metrics}'
            + _section("01", "Grid", "Every habit, every day.", "habits-grid-title", _grid_svg(habits) + habit_table)
            + _section("02", "Weekdays", "What a typical week looks like.", "habits-weekdays-title", weekday_chart + weekday_table)
            + _section("03", "Week to week", "How steady each activity is.", "habits-steady-title", steady_table + notes)
            + _section("··", "Data", "Download the tables.", "habits-data-title", _downloads(3, files))
            + "</main>")
