"""Time Allocation Ledger dashboard: static SVG, escaped text, no scripts.

Pass load_time_ledger(...) and the atlas location bar. Every chart has a table with the same values.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .athletics_views import _chart, _downloads, _e, _hero, _metrics, _section, _table
from .finance_views import AMBER, BLUE, GREEN, GREY, VIOLET, _hbars, _notes, _stat_card
from .time_ledger import BUCKETS, WEEK_HOURS

__all__ = ["time_ledger_body"]

BUCKET_COLOURS = {"Work": BLUE, "Maintenance": VIOLET, "Leisure & goals": GREEN}
LEISURE = (("lifting", AMBER), ("swimming", BLUE), ("running", VIOLET), ("gaming", "#ff8f8f"), ("whiteboard", "#ffd166"), ("rap", GREEN))


def _week_label(week_of: str) -> str:
    start = date.fromisoformat(week_of)
    end = start + timedelta(days=6)
    return f"{start:%b} {start.day} to {end:%b} {end.day}"


def _hours(value: float) -> str:
    return f"{value:.1f} h"


def _stacked_weeks(weeks: list[dict[str, Any]]) -> str:
    left, right = 170.0, 760.0
    x_of = lambda hours: left + hours / WEEK_HOURS * (right - left)
    parts = []
    for tick in range(0, 169, 24):
        parts.append(f'<line class="chart-grid" x1="{x_of(tick):.1f}" x2="{x_of(tick):.1f}" y1="44" y2="{56 + len(weeks) * 34}"/>'
                     f'<text x="{x_of(tick):.1f}" y="38" text-anchor="middle">{tick} h</text>')
    for number, (bucket, colour) in enumerate(list(BUCKET_COLOURS.items()) + [("Not captured", "none")]):
        lx = left + number * 150
        box = (f'<rect x="{lx}" y="6" width="12" height="12" rx="3" fill="{colour}"/>' if colour != "none"
               else f'<rect x="{lx}" y="6" width="12" height="12" rx="3" fill="none" stroke="#ffffff66" stroke-dasharray="3 2"/>')
        parts.append(f'{box}<text x="{lx + 18}" y="17">{_e(bucket)}</text>')
    for index, week in enumerate(weeks):
        y = 52 + index * 34
        label = _week_label(week["weekOf"])
        parts.append(f'<text x="{left - 10:.1f}" y="{y + 16}" text-anchor="end">{_e(label)}</text>')
        at = 0.0
        for bucket in BUCKETS:
            hours = week["buckets"][bucket]
            parts.append(f'<rect x="{x_of(at):.1f}" y="{y}" width="{max(0.0, x_of(at + hours) - x_of(at)):.1f}" height="22" '
                         f'fill="{BUCKET_COLOURS[bucket]}" opacity=".88"><title>{_e(label)} · {_e(bucket)}: {_e(_hours(hours))}</title></rect>')
            at += hours
        parts.append(f'<rect x="{x_of(at):.1f}" y="{y}" width="{max(0.0, x_of(WEEK_HOURS) - x_of(at)):.1f}" height="22" fill="none" '
                     f'stroke="#ffffff66" stroke-dasharray="4 3"><title>{_e(label)} · Not captured: {_e(_hours(week["notCaptured"]))}</title></rect>'
                     f'<text x="{x_of(WEEK_HOURS) + 8:.1f}" y="{y + 16}">{_e(_hours(week["captured"]))} captured</text>')
    return _chart("time-ledger-weeks", "Hours per week by bucket, out of 168 (h)",
                  "One bar per week, Monday to Sunday. Solid segments are Work, Maintenance, and Leisure and goals; "
                  "the dashed remainder is time no log covers yet.", "".join(parts), 66 + len(weeks) * 34)


def _leisure_weeks(weeks: list[dict[str, Any]], labels: dict[str, str]) -> str:
    left, right, top, bottom = 70.0, 870.0, 50.0, 260.0
    high = max([sum(week["hours"][key] for key, _ in LEISURE) for week in weeks] + [1.0])
    step = 5 if high > 10 else 2
    ticks = [step * i for i in range(int(high / step) + 2)]
    y_of = lambda hours: bottom - hours / ticks[-1] * (bottom - top)
    parts = [f'<line class="chart-grid" x1="{left}" x2="{right}" y1="{y_of(t):.1f}" y2="{y_of(t):.1f}"/>'
             f'<text x="{left - 8}" y="{y_of(t) + 4:.1f}" text-anchor="end">{t} h</text>' for t in ticks]
    for number, (key, colour) in enumerate(LEISURE):
        lx = left + number * 130
        parts.append(f'<rect x="{lx}" y="14" width="12" height="12" rx="3" fill="{colour}"/><text x="{lx + 18}" y="25">{_e(labels[key])}</text>')
    group = (right - left) / len(weeks)
    for index, week in enumerate(weeks):
        gx, at = left + index * group, 0.0
        label = _week_label(week["weekOf"])
        for key, colour in LEISURE:
            hours = week["hours"][key]
            parts.append(f'<rect x="{gx + group * 0.2:.1f}" y="{y_of(at + hours):.1f}" width="{group * 0.6:.1f}" '
                         f'height="{y_of(at) - y_of(at + hours):.1f}" fill="{colour}" opacity=".88">'
                         f'<title>{_e(label)} · {_e(labels[key])}: {_e(_hours(hours))}</title></rect>')
            at += hours
        parts.append(f'<text x="{gx + group / 2:.1f}" y="{y_of(at) - 6:.1f}" text-anchor="middle">{_e(_hours(at))}</text>'
                     f'<text x="{gx + group / 2:.1f}" y="{bottom + 18}" text-anchor="middle">{_e(label)}</text>')
    return _chart("time-ledger-leisure", "Leisure and goals: hours per week by activity (h)",
                  "Stacked bars, one per week: weightlifting, swimming, running, video games, whiteboards, and rap writing and practice.", "".join(parts), 290)


def _alongside(ledger: dict[str, Any]) -> str:
    from .vault_views import locked_slot
    from .voice_notes import SEALED_NAME as VOICE_SEALED
    weeks, info = ledger["weeks"], ledger.get("alongside", [])
    if not info:
        return ""
    keys = [item["key"] for item in info]
    labels = {item["key"]: item["label"] for item in info}
    table = _table("Measured time that runs beside the 168 hours, per week.", ["Week"] + [labels[k] for k in keys],
                   [[_week_label(w["weekOf"])] + [_hours(w["alongside"].get(k, 0.0)) for k in keys] for w in weeks], "time-ledger-alongside-table")
    basis = _table("Where these hours come from.", ["Measure", "Basis"], [[item["label"], item["basis"]] for item in info], "time-ledger-alongside-basis")
    average = ledger["average"].get("alongside", {})
    links = ('<p class="sports-scope"><a href="../Screen-Time-and-Friction/index.html">YouTube in full: interests by month since 2019 ↗</a></p>')
    locked = locked_slot(VOICE_SEALED, 3, "The voice-note list is locked", "Titles and lengths of every voice note open with the vault passphrase.")
    note = _notes([f"On average {average.get('youtube', 0.0):.1f} h a week of YouTube while awake, "
                   f"{average.get('youtubeLearning', 0.0):.1f} h of it learning, and {average.get('voiceNotes', 0.0) * 60:.0f} min of voice notes."])
    return table + note + basis + links + locked


def time_ledger_body(ledger: dict[str, Any], lead: str = "") -> str:
    weeks, average = ledger["weeks"], ledger["average"]
    labels = {c["key"]: c["label"] for c in ledger["categories"]}
    basis = {c["key"]: c["basis"] for c in ledger["categories"]}
    bucket_of = {c["key"]: c["bucket"] for c in ledger["categories"]}
    span = f"{_week_label(weeks[0]['weekOf']).split(' to ')[0]} to {_week_label(weeks[-1]['weekOf']).split(' to ')[1]}" if weeks else "no weeks yet"
    share = average["captured"] / WEEK_HOURS * 100
    deck = (f"{len(weeks)} weeks, {span}. The logs account for {average['captured']:.0f} of the 168 hours in an average week; "
            f"{average['notCaptured']:.0f} hours are not captured yet.")
    hero = _hero("Time / Allocation ledger", f"{len(weeks)} weeks", "168 hours,<br>and where they <em>went.</em>", deck,
                 '<a class="button primary" href="#ledger-weeks-title">Week by week</a>'
                 '<a class="button ghost" href="#ledger-assumptions-title">The assumptions</a>'
                 '<a class="button ghost" href="#ledger-missing-title">What is missing</a>'
                 '<a class="button ghost" href="../../Time-Tracker/index.html">Time Tracker ↗</a>',
                 _stat_card([(f"{average['buckets']['Work']:.0f} h", "work"), (f"{average['buckets']['Maintenance']:.0f} h", "maintenance"),
                             (f"{average['buckets']['Leisure & goals']:.0f} h", "leisure and goals")]))
    metrics = _metrics([
        ("Captured", f"{average['captured']:.1f} h/wk", f"{share:.0f}% of 168 h · {average['notCaptured']:.1f} h not captured"),
        ("Work", f"{average['buckets']['Work']:.1f} h/wk", "Assumed 9.5 h each weekday; not measured"),
        ("Maintenance", f"{average['buckets']['Maintenance']:.1f} h/wk", f"Sleep {average['hours']['sleep']:.1f} h · eating {average['hours']['eating']:.1f} h"),
        ("Leisure and goals", f"{average['buckets']['Leisure & goals']:.1f} h/wk",
         f"Training {average['hours']['lifting'] + average['hours']['swimming'] + average['hours']['running']:.1f} h · rap {average['hours']['rap']:.1f} h"),
    ])
    keys = list(labels)
    week_table = _table("Hours per week by activity.", ["Week"] + [labels[k] for k in keys] + ["Captured", "Not captured", "Nights logged"],
                        [[_week_label(w["weekOf"])] + [_hours(w["hours"][k]) for k in keys]
                         + [_hours(w["captured"]), _hours(w["notCaptured"]), f"{w['nightsLogged']}/7"] for w in weeks], "time-ledger-weeks-table")
    average_chart = _hbars("time-ledger-average", "The average week by activity (h per week)",
                           "Hours per week averaged over the weeks shown, largest first, with the time not captured at the end.",
                           [(labels[k], average["hours"][k], BUCKET_COLOURS[bucket_of[k]], bucket_of[k])
                            for k in sorted(keys, key=lambda k: -average["hours"][k])]
                           + [("Not captured yet", average["notCaptured"], GREY, "")], fmt=_hours)
    basis_table = _table("Where each activity's hours come from.", ["Activity", "Bucket", "Average week", "Basis"],
                         [[labels[k], bucket_of[k], _hours(average["hours"][k]), basis[k]] for k in keys], "time-ledger-basis-table")
    assumptions = _table("Every assumption behind the hours.", ["Assumption", "Value", "Set by"],
                         [[a["label"], f"{a['value']:g} {a['unit']}", a["setBy"]] for a in ledger["assumptions"]], "time-ledger-assumptions-table")
    missing = _table("Time the ledger cannot see yet, and what would fill it.", ["Activity", "Bucket", "Planned source"],
                     [[m["activity"], m["bucket"], m["plannedSource"]] for m in ledger["notCaptured"]], "time-ledger-missing-table")
    notes = _notes([
        "Work hours are the same assumed figure every weekday, so this page cannot show overtime or a day off.",
        "Rap hours follow commit dates. Lyrics written earlier and uploaded later land on the upload day.",
        "Values marked Placeholder were chosen to get a first number and have not been timed.",
        "YouTube and voice notes are measured but kept out of the 168 hours, because they mostly run alongside cooking, eating or driving; "
        "they are in the Alongside section instead.",
    ])
    files = [("time-ledger.json", "Ledger (JSON)"), ("time-ledger-weeks.csv", "Weeks (CSV)"), ("time-ledger-days.csv", "Days (CSV)"),
             ("time-ledger-assumptions.csv", "Assumptions (CSV)")]
    sections = [
        _section("01", "Weeks", "Each week against 168 hours.", "ledger-weeks-title", (_stacked_weeks(weeks) if weeks else "") + week_table),
        _section("02", "Average", "The average week, activity by activity.", "ledger-average-title", average_chart + basis_table),
        _section("03", "Leisure and goals", "Training and rap, week by week.", "ledger-leisure-title", _leisure_weeks(weeks, labels) if weeks else ""),
        _section("04", "Alongside", "YouTube and voice notes, running beside everything else.", "ledger-alongside-title", _alongside(ledger)),
        _section("05", "Assumptions", "How logs become hours.", "ledger-assumptions-title", assumptions + notes),
        _section("06", "Missing", "What is not captured yet.", "ledger-missing-title", missing),
        _section("··", "Data", "Download the ledger.", "ledger-data-title", _downloads(3, files)),
    ]
    return (f'<main id="main-content" class="collection-page sports-page athletics-page time-page">{lead}{hero}'
            '<p class="sports-scope">Derived from the sleep, diet, training and reminder logs and the music repository. '
            'No timer runs: hours are logged values or logged quantities times a stated assumption.</p>'
            f'{metrics}{"".join(sections)}</main>')
