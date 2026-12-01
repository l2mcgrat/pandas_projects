"""Time Allocation Ledger: hours per week in Work, Maintenance and Leisure, from logs that already exist.

Nothing here is a timer. Each number is either read from a log (sleep hours) or derived from
a log with a stated assumption (metres swum -> minutes). ASSUMPTIONS lists every one and who
set it, and whatever the logs do not cover is reported as "not captured" rather than guessed.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
import re
import subprocess
from typing import Any

__all__ = ["ALONGSIDE", "ASSUMPTIONS", "CATEGORIES", "NOT_CAPTURED", "load_time_ledger", "rap_commit_log", "time_rows"]

WEEK_HOURS = 168.0
# key: (label, value, unit, who set it)
ASSUMPTIONS: dict[str, tuple[str, float, str, str]] = {
    "workday": ("Day job, each weekday", 9.5, "h", "Liam's whiteboard"),
    "swim": ("Swimming, with rest and stretching", 5.5, "min per 200 m", "Liam: 5 to 6 min"),
    "eating": ("Eating", 30.0, "min per 1,500 kcal", "Liam"),
    "rap_write": ("Writing one song, split evenly over its lyric commits", 3.0, "h", "Liam: 1 h per minute of beat; 3 min assumed"),
    "rap_open": ("A lyric commit on a song not finished yet", 1.0, "h", "Placeholder"),
    "rap_practice": ("Practising a song, on the day it is finished", 1.0, "h", "Liam: 1 h minimum"),
    "lift_rep": ("Lifting: time under the bar", 3.0, "s per rep", "Placeholder"),
    "lift_rest": ("Lifting: rest after a set", 120.0, "s per set", "Placeholder"),
    "lift_setup": ("Lifting: warm-up and changeovers", 10.0, "min per session", "Placeholder"),
    "run_rest": ("Intervals: rest between repeats", 3.0, "min", "Placeholder"),
    "run_setup": ("Running: warm-up and cool-down", 10.0, "min per run", "Placeholder"),
    "whiteboard": ("One weekly theme whiteboard, counted on the day before its week starts", 30.0, "min", "Liam: about 30 min a board; the day is assumed"),
}
# key: (label, bucket, basis)
CATEGORIES: dict[str, tuple[str, str, str]] = {
    "work": ("Day job", "Work", "Assumed: 9.5 h on weekdays"),
    "sleep": ("Sleep", "Maintenance", "Sleep log, hours as written"),
    "eating": ("Eating", "Maintenance", "Diet log calories × the eating assumption"),
    "admin": ("Life admin (REABS)", "Maintenance", "Hours logged when a reminder is completed"),
    "lifting": ("Weightlifting", "Leisure & goals", "Lifting log sets and reps × the lifting assumptions"),
    "swimming": ("Swimming", "Leisure & goals", "Swimming log metres × the swim assumption"),
    "running": ("Running", "Leisure & goals", "Logged run times + rest and warm-up assumptions"),
    "gaming": ("Video games", "Leisure & goals", "Steam's hourly playtime log, or the reported sessions on days where they are higher"),
    "whiteboard": ("Whiteboard", "Leisure & goals", "Weekly theme boards in the Workbench × the whiteboard assumption"),
    "rap": ("Rap writing and practice", "Leisure & goals", "Lyric commits in the music repository × the rap assumptions"),
}
BUCKETS = ("Work", "Maintenance", "Leisure & goals")
# Measured, but shown beside the 168 hours instead of inside them: YouTube often plays while
# cooking, eating or driving, and a voice note is usually recorded on the road.
ALONGSIDE: dict[str, tuple[str, str]] = {
    "youtube": ("YouTube while awake", "Watch history: each play credited the gap to the next one; plays in the sleep window left out"),
    "youtubeLearning": ("of it STEM, business and learning", "The same plays, channels sorted into kinds of video"),
    "voiceNotes": ("Voice notes", "Length of each recording, read from the audio file"),
    "voiceDriving": ("of it while driving", "Recordings whose transcript talks about driving, or marked by hand"),
}
# What the ledger cannot see yet, and the source that would fill it.
NOT_CAPTURED = (
    ("Commuting, driving and errands", "Maintenance", "The Time Tracker"),
    ("Cooking and meditation", "Maintenance", "The Time Tracker"),
    ("Day job actual hours, overtime, and the split by project, meeting, admin and ad hoc", "Work",
     "Measured in the work time tracker; kept on the locked Deep Work page"),
    ("Website and coding work", "Leisure & goals", "The prompt log and commit times"),
    ("Reading: manga, light novels and books", "Leisure & goals", "The Time Tracker"),
    ("Whiteboards other than the weekly theme boards", "Leisure & goals", "The Time Tracker"),
    ("Recording, mixing and mastering", "Leisure & goals", "A marker for a finished recording in the music repository"),
)


def rap_commit_log(repo: Path) -> dict[str, Any]:
    """Each song's lyric-commit dates and finish date, read from the music repository's history."""
    done = subprocess.run(
        ["git", "-C", str(repo), "log", "--reverse", "--date=format:%Y-%m-%d", "--pretty=format:@%ad|%s", "--name-status"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True)
    return parse_rap_log(done.stdout)


def parse_rap_log(text: str) -> dict[str, Any]:
    songs: dict[str, dict[str, Any]] = {}
    commits = []
    for block in re.split(r"^@", text, flags=re.M):
        lines = [line for line in block.splitlines() if line.strip()]
        if not lines or "|" not in lines[0]:
            continue
        day, subject = lines[0].split("|", 1)
        commits.append((day, subject, [line.split("\t") for line in lines[1:]]))
    for day, subject, files in commits:
        touched = []
        for parts in files:
            status, paths = parts[0], parts[1:]
            if not paths or not paths[-1].lower().endswith(".txt") or "/" not in paths[-1]:
                continue
            if status.startswith("R") and len(paths) == 2 and paths[0] in songs:
                songs[paths[1]] = songs.pop(paths[0])
            album, name = paths[-1].rsplit("/", 1)
            song = songs.setdefault(paths[-1], {"album": album, "lyricCommits": [], "finishedOn": None})
            song["album"], song["song"] = album, name[:-4].replace("_", " ")
            if status[0] in "AMR":
                song["lyricCommits"].append(day)
                touched.append(song)
        if re.search(r"\bfinish", subject, re.I):
            named = [s for s in touched if s["song"].lower() in subject.lower().replace("_", " ")]
            for song in named or (touched if len(touched) == 1 else []):
                song["finishedOn"] = song["finishedOn"] or day
    return {"songs": sorted(songs.values(), key=lambda s: (s["lyricCommits"][0], s["song"])),
            "commits": len(commits),
            "methodology": "Lyric .txt files inside an album folder; a song is finished on the first commit whose message names it and says finished."}


def _rap_hours(log: dict[str, Any]) -> dict[str, float]:
    write, opened, practice = ASSUMPTIONS["rap_write"][1], ASSUMPTIONS["rap_open"][1], ASSUMPTIONS["rap_practice"][1]
    hours: dict[str, float] = defaultdict(float)
    for song in log.get("songs", []):
        commits = song["lyricCommits"]
        if song.get("finishedOn"):
            for day in commits:
                hours[day] += write / len(commits)
            hours[song["finishedOn"]] += practice
        else:
            for index, day in enumerate(commits):
                hours[day] += opened if (index + 1) * opened <= write else 0.0
    return hours


def load_time_ledger(athletics: dict[str, Any], health: dict[str, Any], workbench: dict[str, Any],
                     rap_log: dict[str, Any] | None = None, gaming: dict[str, Any] | None = None,
                     youtube: dict[str, Any] | None = None, voice: dict[str, Any] | None = None) -> dict[str, Any]:
    """Whole Monday-to-Sunday weeks covered by the sleep log, with hours per category for each day and week."""
    value = lambda key: ASSUMPTIONS[key][1]
    daily: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    beside: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    reported: dict[str, float] = defaultdict(float)
    measured: dict[str, float] = defaultdict(float)
    for session in (gaming or {}).get("sessions", []):
        reported[session["date"]] += float(session["hours"])
    for entry in ((gaming or {}).get("measured") or {}).get("days", []):
        measured[entry["date"]] += float(entry["hours"])
    for day in set(reported) | set(measured):
        daily[day]["gaming"] += max(reported[day], measured[day])
    for day in (youtube or {}).get("days", []):
        beside[day["date"]]["youtube"] += day.get("hours", 0.0)
        beside[day["date"]]["youtubeLearning"] += day.get("learning", 0.0)
    for day in (voice or {}).get("days", []):
        beside[day["date"]]["voiceNotes"] += day["minutes"] / 60.0
        beside[day["date"]]["voiceDriving"] += day["drivingMinutes"] / 60.0
    for board in workbench.get("whiteboardThemes", []):
        try:
            drawn = date.fromisoformat(str(board.get("weekOf", ""))) - timedelta(days=1)
        except ValueError:
            continue
        daily[drawn.isoformat()]["whiteboard"] += value("whiteboard") / 60.0
    for night in health["sleep"]["nights"]:
        if night.get("hours") is not None:
            daily[night["date"]]["sleep"] += float(night["hours"])
    for day in health["diet"]["days"]:
        if day.get("consumption"):
            daily[day["date"]]["eating"] += float(day["consumption"]) / 1500.0 * value("eating") / 60.0
    for item in workbench.get("reabsReminders", []):
        if item.get("completedOn") and float(item.get("hoursSpent") or 0) > 0:
            daily[item["completedOn"]]["admin"] += float(item["hoursSpent"])
    for session in athletics["weightlifting"]["sessions"]:
        seconds = session["reps"] * value("lift_rep") + session["sets"] * value("lift_rest") + value("lift_setup") * 60
        daily[session["date"]]["lifting"] += seconds / 3600.0
    for session in athletics["swimming"]["sessions"]:
        daily[session["date"]]["swimming"] += session["meters"] / 200.0 * value("swim") / 60.0
    for session in athletics["running"]["sessions"]:
        moving = sum(i["seconds"] for i in session["intervals"])
        rests = max(0, len(session["intervals"]) - 1) * value("run_rest") * 60
        daily[session["date"]]["running"] += (moving + rests + value("run_setup") * 60) / 3600.0
    for run in athletics["tempo"]["runs"]:
        daily[run["date"]]["running"] += (run["timeSeconds"] + value("run_setup") * 60) / 3600.0
    for day, hours in _rap_hours(rap_log or {}).items():
        daily[day]["rap"] += hours

    nights = sorted(n["date"] for n in health["sleep"]["nights"] if n.get("hours") is not None)
    weeks, days = [], []
    if nights:
        first, last = date.fromisoformat(nights[0]), date.fromisoformat(nights[-1])
        monday = first + timedelta(days=(7 - first.weekday()) % 7)
        while monday + timedelta(days=6) <= last:
            totals: dict[str, float] = defaultdict(float)
            extra: dict[str, float] = defaultdict(float)
            logged_nights = 0
            for offset in range(7):
                current = monday + timedelta(days=offset)
                iso = current.isoformat()
                row = dict(daily.get(iso, {}))
                if current.weekday() < 5:
                    row["work"] = value("workday")
                logged_nights += "sleep" in row
                for key, hours in row.items():
                    totals[key] += hours
                for key in ALONGSIDE:
                    extra[key] += beside.get(iso, {}).get(key, 0.0)
                days.append({"date": iso, "weekday": f"{current:%a}",
                             **{key: round(row.get(key, 0.0), 2) for key in CATEGORIES},
                             **{key: round(beside.get(iso, {}).get(key, 0.0), 2) for key in ALONGSIDE}})
            hours = {key: round(totals.get(key, 0.0), 1) for key in CATEGORIES}
            buckets = {bucket: round(sum(h for key, h in hours.items() if CATEGORIES[key][1] == bucket), 1) for bucket in BUCKETS}
            captured = round(sum(buckets.values()), 1)
            weeks.append({"weekOf": monday.isoformat(), "hours": hours, "buckets": buckets, "captured": captured,
                          "notCaptured": round(WEEK_HOURS - captured, 1), "nightsLogged": logged_nights,
                          "alongside": {key: round(extra[key], 1) for key in ALONGSIDE}})
            monday += timedelta(days=7)
    count = len(weeks) or 1
    average = {key: round(sum(w["hours"][key] for w in weeks) / count, 1) for key in CATEGORIES}
    average_buckets = {bucket: round(sum(w["buckets"][bucket] for w in weeks) / count, 1) for bucket in BUCKETS}
    captured = round(sum(w["captured"] for w in weeks) / count, 1)
    return {
        "weeks": weeks, "days": days,
        "average": {"hours": average, "buckets": average_buckets, "captured": captured,
                    "notCaptured": round(WEEK_HOURS - captured, 1) if weeks else WEEK_HOURS,
                    "alongside": {key: round(sum(w["alongside"][key] for w in weeks) / count, 1) for key in ALONGSIDE}},
        "firstDate": days[0]["date"] if days else "", "lastDate": days[-1]["date"] if days else "",
        "categories": [{"key": key, "label": label, "bucket": bucket, "basis": basis} for key, (label, bucket, basis) in CATEGORIES.items()],
        "alongside": [{"key": key, "label": label, "basis": basis} for key, (label, basis) in ALONGSIDE.items()],
        "assumptions": [{"key": key, "label": label, "value": number, "unit": unit, "setBy": who}
                        for key, (label, number, unit, who) in ASSUMPTIONS.items()],
        "notCaptured": [{"activity": activity, "bucket": bucket, "plannedSource": source} for activity, bucket, source in NOT_CAPTURED],
        "rapSongs": len((rap_log or {}).get("songs", [])),
    }


def time_rows(ledger: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    weeks = [{"weekOf": w["weekOf"], **w["hours"], **{f"bucket {b}": h for b, h in w["buckets"].items()},
              "captured": w["captured"], "notCaptured": w["notCaptured"], "nightsLogged": w["nightsLogged"],
              **{f"alongside {k}": h for k, h in w.get("alongside", {}).items()}} for w in ledger["weeks"]]
    return {"time-ledger-weeks": weeks, "time-ledger-days": ledger["days"], "time-ledger-assumptions": ledger["assumptions"]}
