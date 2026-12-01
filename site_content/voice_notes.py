"""Voice notes from Google Recorder: when they were recorded, how long they ran, and what kind they were.

    python -B -m site_content.voice_notes --recorder "C:/Users/.../Takeout/Recorder"

Every file in a Recorder export has the same file date, so the recording time is read from inside
the audio: the .m4a header holds the moment recording stopped (UTC) and the length. A title that
carries its own time ("Dec 5 at 8_42 a.m.") wins, because a paused recording stops long after it
started. Titles, transcripts and the per-recording list stay in records/vault/private/ and in a
sealed page; records/time/voice_notes_summary.json (public) holds minutes per month and per day.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import shutil
import struct
from typing import Any
from zoneinfo import ZoneInfo

__all__ = ["KINDS", "PRIVATE", "SEALED_NAME", "SUMMARY", "classify_note", "import_recorder", "load_voice_notes", "m4a_times",
           "refresh", "render_notes", "title_time"]

PRIVATE = Path("records/vault/private/voice_notes.json")
TRANSCRIPTS = Path("records/vault/private/voice_notes")
SUMMARY = Path("records/time/voice_notes_summary.json")
SEALED_NAME = "time/voice-notes"
TORONTO = ZoneInfo("America/Toronto")
MP4_EPOCH = datetime(1904, 1, 1, tzinfo=timezone.utc)
KINDS = {
    "rap": "Rap verse or song idea",
    "idea": "Business & economics idea",
    "planning": "Planning, data & this site",
    "reflection": "Reflection & journal",
    "untitled": "Untitled",
}
# Titles are matched lower-case; the first rule that matches wins.
_KIND_RULES = (
    ("idea", ("economic organism", "economy", "business", "market")),
    ("rap", ("(v1", "(v2", "verse", "song", "skrillin")),
    ("planning", ("dashboard", "metric", "analysis", "hierarchy", "time tracking", "report", "schedule")),
    ("reflection", ("sober", "drink", "rant", "worry", "scary", "illegal", "trigger", "reflection", "podcast", "suffering")),
)
_DRIVING_WORDS = re.compile(r"\b(driving|drive|traffic|highway|the car|my car|red light|lane|exit|intersection|steering|parking)\b", re.I)
_TITLE_TIME = re.compile(r"([A-Z][a-z]{2}) (\d{1,2}) at (\d{1,2})_(\d{2})\W*([ap])\.?m", re.I)


def _atoms(handle, start: int, end: int):
    handle.seek(start)
    while handle.tell() < end:
        position = handle.tell()
        header = handle.read(8)
        if len(header) < 8:
            return
        size, kind = struct.unpack(">I4s", header)
        offset = 8
        if size == 1:
            size, offset = struct.unpack(">Q", handle.read(8))[0], 16
        elif size == 0:
            size = end - position
        yield kind, position + offset, position + size
        handle.seek(position + size)


def m4a_times(path: Path) -> tuple[datetime, float]:
    """(moment recording stopped, in UTC; length in seconds) from the movie header."""
    with path.open("rb") as handle:
        for kind, start, end in list(_atoms(handle, 0, path.stat().st_size)):
            if kind != b"moov":
                continue
            for inner, body, _ in list(_atoms(handle, start, end)):
                if inner == b"mvhd":
                    handle.seek(body)
                    version = handle.read(4)[0]
                    if version == 1:
                        created, _, scale, length = struct.unpack(">QQIQ", handle.read(28))
                    else:
                        created, _, scale, length = struct.unpack(">IIII", handle.read(16))
                    return MP4_EPOCH + timedelta(seconds=created), length / scale
    raise ValueError(f"{path.name}: no movie header")


def title_time(title: str, near: datetime) -> datetime | None:
    """The local time written in a title like "Dec 5 at 8_42 a.m.", in the year of the recording."""
    match = _TITLE_TIME.search(title.replace("\u202f", " "))
    if not match:
        return None
    month, day, hour, minute, half = match.groups()
    hour = int(hour) % 12 + (12 if half.lower() == "p" else 0)
    for year in (near.year, near.year - 1):
        try:
            found = datetime.strptime(f"{year} {month} {day} {hour}:{minute}", "%Y %b %d %H:%M")
        except ValueError:
            return None
        if timedelta(0) <= near - found <= timedelta(days=2):
            return found
    return None


def classify_note(title: str) -> str:
    lowered = title.lower()
    for kind, words in _KIND_RULES:
        if any(word in lowered for word in words):
            return kind
    return "untitled" if _TITLE_TIME.search(title.replace("\u202f", " ")) else "reflection"


def import_recorder(root: Path, folder: Path) -> list[dict[str, Any]]:
    """Read every .m4a (and its transcript) into the private list, keeping notes already imported."""
    path = root / PRIVATE
    known = {n["file"]: n for n in json.loads(path.read_text(encoding="utf-8"))} if path.is_file() else {}
    (root / TRANSCRIPTS).mkdir(parents=True, exist_ok=True)
    for audio in sorted(folder.glob("*.m4a")):
        stopped, seconds = m4a_times(audio)
        stopped_local = stopped.astimezone(TORONTO).replace(tzinfo=None)
        title = audio.stem.replace("\u202f", " ")
        started = title_time(title, stopped_local) or (stopped_local - timedelta(seconds=seconds))
        transcript = audio.with_name(audio.stem + "_summary.txt")
        text = transcript.read_text(encoding="utf-8") if transcript.is_file() else ""
        if text:
            shutil.copyfile(transcript, root / TRANSCRIPTS / transcript.name.replace("\u202f", " "))
        previous = known.get(audio.name, {})
        known[audio.name] = {
            "file": audio.name, "title": title, "start": started.isoformat(timespec="minutes"),
            "minutes": round(seconds / 60, 1), "words": len(text.split()),
            "kind": previous.get("kind") or classify_note(title),
            "driving": previous.get("driving", len(_DRIVING_WORDS.findall(text)) >= 2),
        }
    notes = sorted(known.values(), key=lambda n: n["start"])
    path.write_text(json.dumps(notes, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return notes


def summarize_notes(notes: list[dict[str, Any]]) -> dict[str, Any]:
    months: dict[str, dict[str, Any]] = {}
    days: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for note in notes:
        month = months.setdefault(note["start"][:7], {"notes": 0, "minutes": 0.0, "drivingMinutes": 0.0, "kinds": defaultdict(float)})
        month["notes"] += 1
        month["minutes"] += note["minutes"]
        month["drivingMinutes"] += note["minutes"] if note["driving"] else 0.0
        month["kinds"][note["kind"]] += note["minutes"]
        day = days[note["start"][:10]]
        day["minutes"] += note["minutes"]
        day["drivingMinutes"] += note["minutes"] if note["driving"] else 0.0
    return {
        "notes": len(notes), "minutes": round(sum(n["minutes"] for n in notes), 1),
        "drivingMinutes": round(sum(n["minutes"] for n in notes if n["driving"]), 1),
        "firstDate": notes[0]["start"][:10] if notes else "", "lastDate": notes[-1]["start"][:10] if notes else "",
        "kinds": KINDS,
        "months": [{"month": key, "notes": m["notes"], "minutes": round(m["minutes"], 1), "drivingMinutes": round(m["drivingMinutes"], 1),
                    "kinds": {k: round(v, 1) for k, v in sorted(m["kinds"].items())}} for key, m in sorted(months.items())],
        "days": [{"date": key, "minutes": round(d["minutes"], 1), "drivingMinutes": round(d["drivingMinutes"], 1)} for key, d in sorted(days.items())],
    }


def load_voice_notes(root: Path) -> dict[str, Any]:
    path = root / SUMMARY
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def render_notes(notes: list[dict[str, Any]]) -> str:
    from .athletics_views import _section, _table
    from .finance_views import _notes
    rows = [[datetime.fromisoformat(n["start"]).strftime("%a %b %d, %Y %H:%M"), n["title"], KINDS[n["kind"]], f"{n['minutes']:.1f} min",
             f"{n['words']:,}", "Yes" if n["driving"] else ""] for n in notes[::-1]]
    return _section("A", "Voice notes", "Every recording, newest first.", "voice-notes-list-title",
                    _table("Recordings with their titles. Driving is a guess from the transcript's wording.",
                           ["Recorded", "Title", "Kind", "Length", "Words", "Driving?"], rows, "voice-notes-list")
                    + _notes(["Change a kind or the driving flag in records/vault/private/voice_notes.json; a re-import keeps the change.",
                              "Transcripts are copied to records/vault/private/voice_notes/ and are not published anywhere."]))


def refresh(root: Path) -> dict[str, Any] | None:
    path = root / PRIVATE
    if not path.is_file():
        return None
    notes = json.loads(path.read_text(encoding="utf-8"))
    summary = summarize_notes(notes)
    (root / SUMMARY).parent.mkdir(parents=True, exist_ok=True)
    (root / SUMMARY).write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    from .vault import seal_page
    seal_page(root, SEALED_NAME, render_notes(notes))
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--recorder", type=Path, help="A Takeout Recorder folder to import first")
    args = parser.parse_args()
    if args.recorder:
        print(f"Read {len(import_recorder(args.root, args.recorder))} voice notes.")
    summary = refresh(args.root)
    if summary is None:
        print(f"No {PRIVATE.as_posix()} on this computer; run with --recorder first.")
        return 1
    print(f"Wrote {SUMMARY.as_posix()} and sealed {SEALED_NAME}: {summary['notes']} notes, {summary['minutes']:.0f} min, "
          f"{summary['drivingMinutes']:.0f} min likely while driving.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
