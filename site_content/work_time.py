"""Work time, measured: a sealed page built from the owner's own totals in the work time tracker.

The source is records/vault/private/work_time.json, typed in by hand from the tracker's
dashboard: hours per bucket and per day, and (at the owner's request) the project, ad hoc and
meeting names with the hours the dashboard labels. Names exist only in that private file and in
the encrypted page. `python -B -m site_content.work_time` renders the page and encrypts it into
records/vault/sealed/; the site shows a lock until the vault opens.
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
from pathlib import Path
from typing import Any

from .athletics_views import _chart, _e, _hero, _metrics, _section, _table
from .finance_views import AMBER, BLUE, GREEN, GREY, VIOLET, _hbars, _notes, _stat_card
from .vault import PRIVATE, seal_page

__all__ = ["SEALED_NAME", "SOURCE", "render_work_time", "seal_work_time"]

SOURCE = PRIVATE / "work_time.json"
SEALED_NAME = "time/work"
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _h(value: float) -> str:
    return f"{value:.1f} h"


def _week_label(week_of: str, days: int) -> str:
    start = date.fromisoformat(week_of)
    end = start + timedelta(days=days - 1)
    return f"{start:%b} {start.day} to {end.day}" if start.month == end.month else f"{start:%b} {start.day} to {end:%b} {end.day}"


def _known(values: list[float | None]) -> float:
    return sum(v for v in values if v is not None)


def _week_columns(weeks: list[dict[str, Any]]) -> str:
    """Grouped bars per week: hours worked, in meetings, and on projects (as far as the bars could be read)."""
    left, right, top, bottom = 80.0, 860.0, 50.0, 250.0
    high = max(week["actual"] for week in weeks)
    ticks = [10 * i for i in range(int(high // 10) + 2)]
    y_of = lambda v: bottom - v / ticks[-1] * (bottom - top)
    parts = [f'<line class="chart-grid" x1="{left}" x2="{right}" y1="{y_of(t):.1f}" y2="{y_of(t):.1f}"/>'
             f'<text x="{left - 8}" y="{y_of(t) + 4:.1f}" text-anchor="end">{t} h</text>' for t in ticks]
    series = (("Worked", BLUE, lambda w: w["actual"]), ("In meetings", VIOLET, lambda w: _known(w["meetings"])),
              ("On projects (bars that could be read)", GREEN, lambda w: _known(w["project"])))
    for number, (name, colour, _) in enumerate(series):
        lx = left + number * 190
        parts.append(f'<rect x="{lx}" y="14" width="12" height="12" rx="3" fill="{colour}"/><text x="{lx + 18}" y="25">{_e(name)}</text>')
    group = (right - left) / len(weeks)
    for index, week in enumerate(weeks):
        gx = left + index * group
        label = _week_label(week["weekOf"], week["days"])
        parts.append(f'<text x="{gx + group / 2:.1f}" y="{bottom + 18}" text-anchor="middle">{_e(label)}</text>')
        for number, (name, colour, value_of) in enumerate(series):
            value = value_of(week)
            x = gx + group * 0.14 + number * group * 0.24
            parts.append(f'<rect x="{x:.1f}" y="{y_of(value):.1f}" width="{group * 0.22:.1f}" height="{bottom - y_of(value):.1f}" rx="2" fill="{colour}" opacity=".88">'
                         f'<title>{_e(label)} · {_e(name)}: {_e(_h(value))}</title></rect>'
                         f'<text x="{x + group * 0.11:.1f}" y="{y_of(value) - 6:.1f}" text-anchor="middle">{_e(_h(value))}</text>')
    return _chart("work-weeks", "Hours per week: worked, in meetings and on projects (h)",
                  "Three bars per week. Project hours leave out any day whose bar label could not be read from the photo.",
                  "".join(parts), 280)


def render_work_time(data: dict[str, Any]) -> str:
    period, totals, weeks = data["period"], data["totals"], data["weeks"]
    named = sum(b["hours"] for b in data["buckets"])
    other = round(totals["logged"] - named, 1)
    other_overtime = round(totals["overtime"] - sum(b["overtime"] for b in data["buckets"]), 1)
    buckets = data["buckets"] + [{"bucket": "Everything else", "hours": other, "overtime": other_overtime}]
    project = next(b for b in data["buckets"] if b["bucket"] == "Project")
    meetings = next(b for b in data["buckets"] if b["bucket"] == "Meetings")
    start, end = date.fromisoformat(period["from"]), date.fromisoformat(period["to"])
    span = f"{start:%b} {start.day} to {end:%b} {end.day}, {end.year}"
    first, last = weeks[0], weeks[-1]
    deck = (f"{span}: {_h(totals['logged'])} logged over {period['daysLogged']} days. Projects took {project['hours'] / totals['logged'] * 100:.0f}% "
            f"and meetings {meetings['hours'] / totals['logged'] * 100:.0f}%.")
    hero = _hero("Time / Deep work", span, "The work day,<br><em>measured.</em>", deck,
                 '<a class="button primary" href="#work-buckets-title">By bucket</a>'
                 '<a class="button ghost" href="#work-weeks-title">Week by week</a>'
                 '<a class="button ghost" href="../../Time-Tracker/index.html">Time Tracker ↗</a>',
                 _stat_card([(_h(totals["perDay"]), "per logged day"), (f"{project['hours'] / totals['logged'] * 100:.0f}%", "on projects"),
                             (_h(totals["overtime"]), "overtime")]))
    metrics = _metrics([
        ("Logged", _h(totals["logged"]), f"{period['daysLogged']} days · {_h(totals['perDay'])} a day"),
        ("Projects", _h(project["hours"]), f"{project['hours'] / totals['logged'] * 100:.1f}% of logged time · {_h(project['overtime'])} of it overtime"),
        ("Meetings", _h(meetings["hours"]), f"{meetings['hours'] / totals['logged'] * 100:.1f}% of logged time"),
        ("Overtime", _h(totals["overtime"]), f"{totals['overtime'] / totals['logged'] * 100:.0f}% of logged time"),
    ])
    colours = {"Project": GREEN, "Meetings": VIOLET, "Ad hoc": AMBER, "Everything else": GREY}
    bucket_chart = _hbars("work-buckets", f"Hours by bucket, {span} (h)", "Logged hours in each bucket, with the share of all logged time.",
                          [(b["bucket"], b["hours"], colours[b["bucket"]], f"{b['hours'] / totals['logged'] * 100:.0f}%") for b in buckets], fmt=_h)
    bucket_table = _table("Hours by bucket, regular and overtime.", ["Bucket", "Hours", "Share", "Overtime", "Overtime share of the bucket"],
                          [[b["bucket"], _h(b["hours"]), f"{b['hours'] / totals['logged'] * 100:.1f}%", _h(b["overtime"]),
                            f"{b['overtime'] / b['hours'] * 100:.0f}%" if b["hours"] else "—"] for b in buckets], "work-buckets-table")
    week_rows = []
    for week in weeks:
        read = sum(v is not None for v in week["project"])
        week_rows.append([_week_label(week["weekOf"], week["days"]), _h(week["actual"]), f"{week['actual'] - data['assumedWeek']:+.1f} h",
                          _h(_known(week["meetings"])), f"{_known(week['meetings']) / week['actual'] * 100:.0f}%",
                          _h(_known(week["project"])) + ("" if read == len(week["project"]) else f" ({read} of {len(week['project'])} days read)"),
                          _h(week["scheduledMeetings"]), _h(week["freeInShift"])])
    week_table = _table(f"Each week. The public ledger assumes {data['assumedWeek']:g} h of work a week.",
                        ["Week", "Worked", "Against the assumption", "In meetings", "Meeting share", "On projects", "Meetings on the calendar", "Free in shift"],
                        week_rows, "work-weeks-table")
    day_rows = []
    for week in weeks:
        monday = date.fromisoformat(week["weekOf"])
        for index, (p, m) in enumerate(zip(week["project"], week["meetings"])):
            day = monday + timedelta(days=index)
            day_rows.append([f"{WEEKDAYS[day.weekday()]} {day:%b} {day.day}", _h(p) if p is not None else "not readable",
                             _h(m) if m is not None else "not readable"])
    day_table = _table("Project and meeting hours per day, as far as the photo could be read.", ["Day", "Projects", "Meetings"], day_rows, "work-days-table")
    notes = [
        f"Meeting hours went from {_h(_known(first['meetings']))} in the week of {_week_label(first['weekOf'], first['days'])} to "
        f"{_h(_known(last['meetings']))} in the week of {_week_label(last['weekOf'], last['days'])}, while readable project hours went from "
        f"{_h(_known(first['project']))} to {_h(_known(last['project']))}.",
        f"Everything else is {data['otherBuckets'].lower()}; the photos did not show how those split.",
        "The numbers were read from photos of a screen, so a digit may be off; the totals at the top are the tracker's own.",
        "Project, task and meeting names appear only on this locked page; the public site shows bucket totals at most.",
    ]
    sections = [
        _section("01", "Buckets", "Where the logged hours went.", "work-buckets-title", bucket_chart + bucket_table),
        _section("02", "Weeks", "Worked, in meetings and on projects.", "work-weeks-title", _week_columns(weeks) + week_table + _notes(notes)),
        _section("03", "Days", "Projects and meetings, day by day.", "work-days-title", day_table),
    ]
    sections += _named_sections(data)
    voice = data.get("voiceNotes")
    if voice:
        minutes = voice["minutes"] if "minutes" in voice else voice["words"] / voice["wordsPerMinute"]
        basis = "Length read from the audio files" if "minutes" in voice else f"{voice['words']:,} words at an assumed {voice['wordsPerMinute']} words a minute"
        sections.append(_section(f"{len(sections) + 1:02d}", "Doubling up", "Voice notes recorded while driving.", "work-voice-title", _table(
            "Time that did two jobs at once.", ["What", "Count", "Length", "Basis"],
            [["Voice notes while driving", voice["recordings"], f"{minutes:.0f} min", basis]], "work-voice-table")
            + _notes(["Every voice note, with its title, is on the locked list in the Time Allocation Ledger."])))
    return (f'{hero}<p class="sports-scope">{_e(data["source"])}. This page is stored encrypted and opens only with the vault passphrase.</p>'
            f'{metrics}{"".join(sections)}')


def _named_sections(data: dict[str, Any]) -> list[str]:
    """Projects, tools, ad hoc work, meetings and admin, when the private file names them."""
    found = []
    projects, tools, adhoc, meetings, admin = (data.get(key) for key in ("projects", "tools", "adhoc", "meetings", "admin"))
    if projects:
        listed = sum(p["hours"] for p in projects["items"])
        rows = [(p["name"], p["hours"], GREEN, f"{p['hours'] / projects['total'] * 100:.0f}% of project time") for p in projects["items"]]
        rows.append((f"{len(projects['others'])} other projects", round(projects["total"] - listed, 1), GREY, ", ".join(projects["others"])))
        chart = _hbars("work-projects", f"Project hours by project, {projects['total']:g} h in all (h)",
                       "The labelled projects from the tracker, then everything else together.", rows, fmt=_h)
        tool_table = ""
        if tools:
            tool_table = _table("Project hours by the tool used (rest: not applicable).", ["Tool", "Hours"],
                                [[t["name"], _h(t["hours"])] for t in tools["items"]], "work-tools-table")
        found.append(_section("04", "Projects", "Which projects took the time.", "work-projects-title",
                              chart + tool_table + _notes([f"Read from {projects['source']}; the smaller projects' hours were not labelled."])))
    if adhoc:
        listed = sum(a["hours"] for a in adhoc["items"])
        rows = [[a["name"], _h(a["hours"])] for a in adhoc["items"]] + [[", ".join(adhoc["others"]), _h(round(adhoc["total"] - listed, 1))]]
        found.append(_section("05", "Ad hoc", "Unplanned work that cut into project time.", "work-adhoc-title",
                              _table(f"Ad hoc hours, {adhoc['total']:g} h in all.", ["What", "Hours"], rows, "work-adhoc-table")))
    if meetings or admin:
        parts = []
        if admin:
            parts.append(_table("Admin hours per week, from the planner's hours-by-type legend (approximate).", ["Week", "Admin"],
                                [[_week_label(w["weekOf"], 5), _h(w["hours"])] for w in admin["weeks"]], "work-admin-table"))
        if meetings:
            parts.append(_table(f"Meetings, {meetings['total']:g} h in all.", ["Kind", "Meetings"],
                                [["Recurring", ", ".join(meetings["recurring"])], ["One-off or project", ", ".join(meetings["others"])]],
                                "work-meetings-table"))
        found.append(_section("06", "Meetings & admin", "Meetings by name and admin by week.", "work-meetings-title", "".join(parts)))
    return found


def seal_work_time(root: Path) -> Path | None:
    """Render and encrypt the page; None when this computer has no work-time file."""
    path = root / SOURCE
    if not path.is_file():
        return None
    return seal_page(root, SEALED_NAME, render_work_time(json.loads(path.read_text(encoding="utf-8"))))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    sealed = seal_work_time(args.root)
    print("Sealed the work-time page into records/vault/sealed/." if sealed else f"No {SOURCE.as_posix()} on this computer; nothing sealed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
