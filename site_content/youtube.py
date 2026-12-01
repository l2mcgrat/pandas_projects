"""YouTube watch history: what Liam watches, when, and roughly for how long, from Google Takeout.

Import a Takeout export once (or whenever a new one is downloaded):

    python -B -m site_content.youtube --takeout "C:/Users/.../Takeout"

That writes the parsed history to records/youtube/private/ (git-ignored: titles, channels,
searches and comments never leave this computer), then rebuilds two outputs:

* records/youtube/youtube_summary.json — public. Hours per category per month and per day,
  Shorts vs long videos, and the hour-of-day profile. No titles, channels or searches.
* records/vault/sealed/time-youtube.json — the channel-level detail, encrypted with the vault.

Takeout has no video lengths, so watch time is estimated from the gap to the next thing
watched (ASSUMPTIONS). Anything played while Liam was asleep is counted separately and left
out of his awake hours: the sleep window runs from bedtime (never later than 23:00) to his
wake-up time (05:20 on weekdays).
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
import html
import json
from pathlib import Path
import re
from typing import Any, Iterable
from zoneinfo import ZoneInfo

__all__ = [
    "ASSUMPTIONS", "CATEGORIES", "FAMILIES", "PRIVATE_DIR", "SEALED_NAME", "SUMMARY", "classify", "estimate_minutes", "import_takeout",
    "load_youtube_summary", "night_window", "parse_watch_history", "read_channel_map", "refresh", "summarize", "youtube_body",
    "youtube_rows",
]

PRIVATE_DIR = Path("records/youtube/private")
EVENTS = PRIVATE_DIR / "watch_events.json"
EXTRAS = PRIVATE_DIR / "takeout_extras.json"
CHANNELS = PRIVATE_DIR / "channel_categories.txt"
SUMMARY = Path("records/youtube/youtube_summary.json")
SEALED_NAME = "time/youtube"
TORONTO = ZoneInfo("America/Toronto")
# Takeout labels every timestamp "EST", summer included, so it is read as a fixed UTC-5 clock.
TAKEOUT_CLOCK = timezone(timedelta(hours=-5))

# key: (label, family). Families match the site's first-layer sections.
CATEGORIES: dict[str, tuple[str, str]] = {
    "science": ("Science, space & maths", "STEM"),
    "tech": ("Tech, AI & engineering", "STEM"),
    "business": ("Business & economics", "Business & Economics"),
    "news": ("News, politics & law", "Learning"),
    "history": ("History, geography & documentary", "Learning"),
    "ideas": ("Philosophy, psychology & podcasts", "Learning"),
    "nature": ("Nature & animals", "Learning"),
    "mysteries": ("Mysteries, horror & icebergs", "Entertainment"),
    "gaming": ("Gaming & Smash", "Entertainment"),
    "anime": ("Anime & manga", "Entertainment"),
    "reality": ("Big Brother & Survivor", "Entertainment"),
    "tv": ("TV, film & cartoons", "Entertainment"),
    "comedy": ("Comedy & sketches", "Entertainment"),
    "streamers": ("Streamers & creator culture", "Entertainment"),
    "music": ("Music & hip-hop", "Entertainment"),
    "lifestyle": ("Food, travel & lifestyle", "Entertainment"),
    "sports": ("Sports & fitness", "Sports"),
    "sleep": ("Sleep & ambient", "Sleep"),
    "other": ("Not sorted yet", "Other"),
    "removed": ("Removed or private videos", "Other"),
}
LEARNING = {"science", "tech", "business", "news", "history", "ideas", "nature"}
FAMILIES = ("STEM", "Business & Economics", "Learning", "Entertainment", "Sports", "Sleep", "Other")

# key: (label, value, unit, who set it)
ASSUMPTIONS: dict[str, tuple[str, float, str, str]] = {
    "short_gap": ("A play followed by another within this many seconds is a Short (or a skip)", 60, "s", "Assumed"),
    "session_break": ("A gap longer than this ends a viewing session", 45, "min", "Assumed"),
    "last_video": ("The last video of a session is credited this long", 12, "min", "Assumed: a typical long video"),
    "bedtime_latest": ("Latest bedtime", 23.0, "h (23:00)", "Liam: never after 11 pm"),
    "wake_weekday": ("Wake-up time, Monday to Friday", 5 + 20 / 60, "h (05:20)", "Liam"),
    "sleep_default": ("Hours slept when the sleep log has no entry", 7.5, "h", "Assumed"),
}
_ENTRY = re.compile(
    r'body-1">(?P<verb>Watched|Viewed)\s*(?P<what>.*?)<br>(?:(?P<channel>(?:(?!<br>).)*?)<br>)?'
    r'(?P<when>[A-Z][a-z]{2} \d{1,2}, \d{4}, \d{1,2}:\d\d:\d\d\s[AP]M) [A-Z]{3,4}<br>', re.S)
_TAG = re.compile(r"<[^>]+>")
_VIDEO_ID = re.compile(r"[?&]v=([\w-]{11})")


def _text(fragment: str) -> str:
    return html.unescape(_TAG.sub("", fragment)).strip()


def parse_watch_history(text: str) -> list[dict[str, Any]]:
    """Every play, oldest first, with the Toronto wall-clock time, video id, title and channel."""
    plays = []
    for match in _ENTRY.finditer(text):
        what = match["what"]
        link = re.search(r'href="([^"]+)"', what)
        url = html.unescape(link.group(1)) if link else ""
        title = _text(what)
        removed = not title or title == url or title.startswith("https://")
        stamp = datetime.strptime(match["when"].replace("\u202f", " "), "%b %d, %Y, %I:%M:%S %p")
        local = stamp.replace(tzinfo=TAKEOUT_CLOCK).astimezone(TORONTO).replace(tzinfo=None)
        video = _VIDEO_ID.search(url)
        plays.append({
            "at": local.isoformat(timespec="seconds"),
            "id": video.group(1) if video else "",
            "kind": "post" if match["verb"] == "Viewed" else "video",
            "title": "" if removed else title,
            "channel": "" if removed else _text(match["channel"] or ""),
        })
    plays.sort(key=lambda p: p["at"])
    return plays


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def parse_extras(youtube_dir: Path) -> dict[str, Any]:
    """Searches, comments, playlists and subscriptions: kept private, shown only inside the vault."""
    searches = []
    search_file = youtube_dir / "history" / "search-history.html"
    if search_file.is_file():
        for match in re.finditer(r'body-1">Searched for\s*(.*?)<br>(?P<when>[A-Z][a-z]{2} \d{1,2}, \d{4}, [\d:]+\s[AP]M) [A-Z]{3,4}',
                                 search_file.read_text(encoding="utf-8"), re.S):
            stamp = datetime.strptime(match["when"].replace("\u202f", " "), "%b %d, %Y, %I:%M:%S %p")
            searches.append({"at": stamp.replace(tzinfo=TAKEOUT_CLOCK).astimezone(TORONTO).replace(tzinfo=None).isoformat(timespec="seconds"),
                             "query": _text(match.group(1))})
    comments = []
    for row in _read_csv(youtube_dir / "comments" / "comments.csv"):
        when = row.get("Comment Create Timestamp") or row.get("Comment Create Time") or ""
        body = row.get("Comment Text") or ""
        try:
            body = "".join(part.get("text", "") for part in json.loads("[" + body + "]") if isinstance(part, dict))
        except json.JSONDecodeError:
            pass
        comments.append({"at": when[:19], "video": row.get("Video ID", ""), "text": body})
    playlists = []
    for row in _read_csv(youtube_dir / "playlists" / "playlists.csv"):
        title = (row.get("Playlist Title (Original)") or row.get("Playlist Title") or "").strip()
        if not title:
            continue
        name = re.sub(r"[^\w ]", "_", title)
        items = []
        for candidate in (f"{title}-videos.csv", f"{name}-videos.csv", f"{name.replace(' ', '_')}-videos.csv"):
            items = _read_csv(youtube_dir / "playlists" / candidate)
            if items:
                break
        playlists.append({"title": title, "visibility": row.get("Playlist Visibility", ""),
                          "videos": [{"id": i.get("Video ID", "").strip(), "added": (i.get("Playlist Video Creation Timestamp") or "")[:10]}
                                     for i in items]})
    subscriptions = [row.get("Channel Title", "") for row in _read_csv(youtube_dir / "subscriptions" / "subscriptions.csv")]
    return {"searches": sorted(searches, key=lambda s: s["at"]), "comments": sorted(comments, key=lambda c: c["at"]),
            "playlists": playlists, "subscriptions": sorted(filter(None, subscriptions), key=str.lower)}


def classify(play: dict[str, Any], channels: dict[str, str]) -> str:
    if not play["channel"] and not play["title"]:
        return "removed"
    category = channels.get(play["channel"])
    if category in CATEGORIES:
        return category
    title = play["title"].lower()
    for words, key in _TITLE_RULES:
        if any(word in title for word in words):
            return key
    return "other"


# Fallback for channels that are not in the hand-sorted list: words in the video title.
_TITLE_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("for sleep", "sleep to", "fall asleep", "asleep", "rain sounds", "ambient", "white noise", "relaxing music"), "sleep"),
    (("nba", "nfl", "nhl", "ufc", "mma", "basketball", "football", "soccer", "tennis", "olympic", "workout", "gym ", "lifting", "marathon"), "sports"),
    (("economy", "economic", "stock", "market", "inflation", "investing", "money", "business", "company", "billion", "startup", "bank"), "business"),
    (("space", "universe", "galaxy", "planet", "black hole", "physics", "quantum", "chemistry", "biology", "science", "star "), "science"),
    ((" ai ", "ai ", "gpt", "artificial intelligence", "robot", "coding", "programming", "python", "engineer", "computer", "tech"), "tech"),
    (("history", "war", "empire", "ancient", "medieval", "civilization", "documentary", "country", "map"), "history"),
    (("anime", "manga", "one piece", "naruto", "jujutsu", "demon slayer", "animation"), "anime"),
    (("minecraft", "smash", "zelda", "pokemon", "mario", "speedrun", "gameplay", "game", "hollow knight", "elden ring"), "gaming"),
    (("official video", "music video", "lyrics", "(audio)", "official audio", "remix", "album", " ft. ", "feat."), "music"),
    (("animal", "shark", "dinosaur", "species", "wildlife", "insect", "creature"), "nature"),
    (("podcast", "philosophy", "psychology", "motivation", "discipline", "self improvement"), "ideas"),
    (("funny", "comedy", "sketch", "prank", "meme", "react"), "comedy"),
)


def night_window(morning: date, slept: float | None) -> tuple[datetime, datetime]:
    """The sleep window that ends on the given morning: bedtime the evening before, to waking up."""
    hours = slept if slept else ASSUMPTIONS["sleep_default"][1]
    latest_bed = datetime.combine(morning - timedelta(days=1), time(23))
    if morning.weekday() < 5:
        wake = datetime.combine(morning, time(5, 20))
        bed = min(latest_bed, wake - timedelta(hours=hours))
    else:
        bed = latest_bed
        wake = bed + timedelta(hours=hours)
    return bed, wake


def _sleep_by_morning(nights: Iterable[dict[str, Any]]) -> dict[str, float]:
    # The sleep log dates each night by the morning it ends (Saturday- and Sunday-dated nights are the long ones).
    return {night["date"]: float(night["hours"]) for night in nights if night.get("hours") is not None}


def _asleep(moment: datetime, slept: dict[str, float]) -> bool:
    for morning in (moment.date(), moment.date() + timedelta(days=1)):
        bed, wake = night_window(morning, slept.get(morning.isoformat()))
        if bed <= moment < wake:
            return True
    return False


def estimate_minutes(plays: list[dict[str, Any]]) -> list[tuple[float, bool]]:
    """(minutes credited, is short-form) for each play, from the gap to the next one."""
    short_gap = ASSUMPTIONS["short_gap"][1]
    session_break = ASSUMPTIONS["session_break"][1] * 60
    last = ASSUMPTIONS["last_video"][1]
    stamps = [datetime.fromisoformat(p["at"]) for p in plays]
    found = []
    for index, play in enumerate(plays):
        gap = (stamps[index + 1] - stamps[index]).total_seconds() if index + 1 < len(plays) else None
        if play["kind"] == "post" or (gap is not None and gap <= short_gap):
            found.append(((gap if gap is not None and gap <= short_gap else short_gap) / 60.0, True))
        elif gap is None or gap > session_break:
            found.append((last, False))
        else:
            found.append((gap / 60.0, False))
    return found


def read_channel_map(path: Path) -> dict[str, str]:
    """`key: channel | channel` lines; `\\|` is a literal bar inside a channel name."""
    found: dict[str, str] = {}
    if not path.is_file():
        return found
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, names = line.partition(":")
        key = key.strip()
        if key not in CATEGORIES:
            raise ValueError(f"{path.name} line {number}: {key!r} is not a category ({', '.join(CATEGORIES)})")
        for name in re.split(r"(?<!\\)\|", names):
            name = name.strip().replace("\\|", "|")
            if name:
                found[name] = key
    return found


def _hours(minutes: float) -> float:
    return round(minutes / 60.0, 2)


def summarize(plays: list[dict[str, Any]], channels: dict[str, str], sleep_nights: Iterable[dict[str, Any]],
              extras: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """(public summary, private detail). The public half has hours and counts only."""
    slept = _sleep_by_morning(sleep_nights)
    timing = estimate_minutes(plays)
    rows = []
    for play, (minutes, short) in zip(plays, timing):
        moment = datetime.fromisoformat(play["at"])
        rows.append({**play, "moment": moment, "minutes": minutes, "short": short,
                     "asleep": _asleep(moment, slept), "category": classify(play, channels)})
    last_day = rows[-1]["moment"].date() if rows else date.today()

    months: dict[str, dict[str, Any]] = {}
    days: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    hour_profile = [[0, 0] for _ in range(24)]
    for row in rows:
        month = months.setdefault(row["moment"].strftime("%Y-%m"), {
            "plays": 0, "nightPlays": 0, "awake": 0.0, "asleep": 0.0, "short": 0.0, "shortPlays": 0, "categories": defaultdict(float)})
        month["plays"] += 1
        if (last_day - row["moment"].date()).days < 365:
            hour_profile[row["moment"].hour][1 if row["asleep"] else 0] += 1
        if row["asleep"]:
            month["nightPlays"] += 1
            month["asleep"] += row["minutes"]
            continue
        month["awake"] += row["minutes"]
        month["categories"][row["category"]] += row["minutes"]
        if row["short"]:
            month["short"] += row["minutes"]
            month["shortPlays"] += 1
        if (last_day - row["moment"].date()).days < 200:
            day = days[row["moment"].date().isoformat()]
            day["hours"] += row["minutes"] / 60
            day["plays"] += 1
            day["learning"] += row["minutes"] / 60 if row["category"] in LEARNING else 0.0
            day["short"] += row["minutes"] / 60 if row["short"] else 0.0
            day["stem"] += row["minutes"] / 60 if CATEGORIES[row["category"]][1] == "STEM" else 0.0
            day["business"] += row["minutes"] / 60 if row["category"] == "business" else 0.0

    def window_share(start: date, end: date) -> dict[str, float]:
        minutes: dict[str, float] = defaultdict(float)
        for row in rows:
            if not row["asleep"] and start <= row["moment"].date() <= end:
                minutes[row["category"]] += row["minutes"]
        total = sum(minutes.values()) or 1.0
        return {key: round(value / total * 100, 1) for key, value in minutes.items()}

    recent_start = last_day - timedelta(days=89)
    windows = {"last90": window_share(recent_start, last_day),
               "yearBefore": window_share(recent_start - timedelta(days=365), last_day - timedelta(days=365)),
               "allTime": window_share(date.min, last_day)}
    awake_rows = [r for r in rows if not r["asleep"]]
    weeks_back = [r for r in awake_rows if (last_day - r["moment"].date()).days < 28]
    public = {
        "generatedOn": last_day.isoformat(),
        "firstDate": rows[0]["moment"].date().isoformat() if rows else "",
        "lastDate": last_day.isoformat(),
        "totals": {
            "plays": len(rows), "removed": sum(r["category"] == "removed" for r in rows),
            "nightPlays": sum(r["asleep"] for r in rows), "shortPlays": sum(r["short"] and not r["asleep"] for r in rows),
            "awakeHours": round(sum(r["minutes"] for r in awake_rows) / 60, 1),
            "asleepHours": round(sum(r["minutes"] for r in rows if r["asleep"]) / 60, 1),
            "shortHours": round(sum(r["minutes"] for r in awake_rows if r["short"]) / 60, 1),
            "sorted": round(sum(r["category"] not in ("other", "removed") for r in rows) / max(1, len(rows)) * 100, 1),
            "last28Hours": round(sum(r["minutes"] for r in weeks_back) / 60, 1),
            "last28Learning": round(sum(r["minutes"] for r in weeks_back if r["category"] in LEARNING) / 60, 1),
            "last28Short": round(sum(r["minutes"] for r in weeks_back if r["short"]) / 60, 1),
            "playlists": len((extras or {}).get("playlists", [])), "searches": len((extras or {}).get("searches", [])),
            "comments": len((extras or {}).get("comments", [])), "subscriptions": len((extras or {}).get("subscriptions", [])),
        },
        "months": [{"month": key, "plays": m["plays"], "nightPlays": m["nightPlays"], "shortPlays": m["shortPlays"],
                    "awakeHours": _hours(m["awake"]), "asleepHours": _hours(m["asleep"]), "shortHours": _hours(m["short"]),
                    "categories": {c: _hours(v) for c, v in sorted(m["categories"].items())}}
                   for key, m in sorted(months.items())],
        "days": [{"date": key, **{k: round(v, 2) for k, v in sorted(d.items())}} for key, d in sorted(days.items())],
        "hourOfDay": [{"hour": h, "awakePlays": a, "asleepPlays": s} for h, (a, s) in enumerate(hour_profile)],
        "shares": windows,
        "categories": [{"key": key, "label": label, "family": family} for key, (label, family) in CATEGORIES.items()],
        "assumptions": [{"key": key, "label": label, "value": value, "unit": unit, "setBy": who}
                        for key, (label, value, unit, who) in ASSUMPTIONS.items()],
    }

    def top(selected: list[dict[str, Any]], count: int) -> list[dict[str, Any]]:
        tally: dict[str, list[float]] = defaultdict(lambda: [0, 0.0])
        for row in selected:
            if row["channel"]:
                tally[row["channel"]][0] += 1
                tally[row["channel"]][1] += row["minutes"]
        ranked = sorted(tally.items(), key=lambda kv: (-kv[1][1], kv[0]))[:count]
        return [{"channel": ch, "category": channels.get(ch) or classify({"channel": "", "title": ch}, {}), "plays": int(p),
                 "hours": round(m / 60, 1)} for ch, (p, m) in ranked]

    year_ago = last_day - timedelta(days=364)
    titles = {r["id"]: (r["title"], r["channel"]) for r in rows if r["id"] and r["title"]}
    extras = extras or {}
    search_years = Counter(s["at"][:4] for s in extras.get("searches", []))
    detail = {
        "lastDate": last_day.isoformat(),
        "recentTop": top([r for r in awake_rows if r["moment"].date() >= recent_start], 25),
        "allTimeTop": top(awake_rows, 25),
        "familyTop": {family: top([r for r in awake_rows if r["moment"].date() >= year_ago and CATEGORIES[r["category"]][1] == family], 8)
                      for family in ("STEM", "Business & Economics", "Learning")},
        "asleepTop": top([r for r in rows if r["asleep"] and r["moment"].date() >= year_ago], 12),
        "unsorted": top([r for r in awake_rows if r["category"] == "other" and r["moment"].date() >= year_ago], 30),
        "searchYears": sorted(search_years.items()),
        "recentSearches": extras.get("searches", [])[-40:][::-1],
        "comments": extras.get("comments", [])[-12:][::-1],
        "commentYears": sorted(Counter(c["at"][:4] for c in extras.get("comments", []) if c["at"]).items()),
        "playlists": [{"title": p["title"], "videos": [{"added": v["added"], "title": titles.get(v["id"], ("", ""))[0] or f"video {v['id']}",
                                                         "channel": titles.get(v["id"], ("", ""))[1]} for v in p["videos"]][::-1]}
                      for p in extras.get("playlists", [])],
        "subscriptions": len(extras.get("subscriptions", [])),
    }
    return public, detail


FAMILY_COLOURS = {"STEM": "#5ec2f7", "Business & Economics": "#8fe0a8", "Learning": "#bba1ff", "Entertainment": "#f7ab65",
                  "Sports": "#ff8f8f", "Sleep": "#4f8f6a", "Other": "#8d93a5"}


def load_youtube_summary(root: Path) -> dict[str, Any]:
    path = root / SUMMARY
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def youtube_rows(summary: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    if not summary:
        return {}
    months = [{"month": m["month"], "plays": m["plays"], "awakeHours": m["awakeHours"], "shortHours": m["shortHours"],
               "asleepHours": m["asleepHours"], **{CATEGORIES[k][0]: m["categories"].get(k, 0.0) for k in CATEGORIES}}
              for m in summary["months"]]
    return {"youtube-months": months, "youtube-days": summary["days"]}


def _family_hours(month: dict[str, Any]) -> dict[str, float]:
    found: dict[str, float] = defaultdict(float)
    for key, hours in month["categories"].items():
        found[CATEGORIES.get(key, ("", "Other"))[1]] += hours
    return found


def _month_stack(summary: dict[str, Any]) -> str:
    from .athletics_views import _chart, _e
    months = summary["months"]
    left, right, top_, bottom = 60.0, 880.0, 40.0, 260.0
    high = max(m["awakeHours"] for m in months) or 1.0
    step = 20 if high > 60 else 10
    ticks = [step * i for i in range(int(high // step) + 2)]
    y_of = lambda v: bottom - v / ticks[-1] * (bottom - top_)
    parts = [f'<line class="chart-grid" x1="{left}" x2="{right}" y1="{y_of(t):.1f}" y2="{y_of(t):.1f}"/>'
             f'<text x="{left - 8}" y="{y_of(t) + 4:.1f}" text-anchor="end">{t} h</text>' for t in ticks]
    legend_x = left
    for family in FAMILIES:
        parts.append(f'<rect x="{legend_x:.0f}" y="10" width="11" height="11" rx="3" fill="{FAMILY_COLOURS[family]}"/>'
                     f'<text x="{legend_x + 16:.0f}" y="20">{_e(family)}</text>')
        legend_x += 30 + 7.2 * len(family)
    width = (right - left) / len(months)
    for index, month in enumerate(months):
        x = left + index * width
        base = 0.0
        families = _family_hours(month)
        for family in FAMILIES:
            value = families.get(family, 0.0)
            if value <= 0:
                continue
            parts.append(f'<rect x="{x + width * 0.1:.1f}" y="{y_of(base + value):.1f}" width="{max(1.0, width * 0.8):.1f}" '
                         f'height="{y_of(base) - y_of(base + value):.1f}" fill="{FAMILY_COLOURS[family]}">'
                         f'<title>{_e(month["month"])} · {_e(family)}: {value:.1f} h</title></rect>')
            base += value
        if month["month"].endswith("-01"):
            parts.append(f'<text x="{x + width / 2:.1f}" y="{bottom + 16}" text-anchor="middle">{_e(month["month"][:4])}</text>')
    return _chart("youtube-months", "Awake YouTube hours per month, by kind of video (h)",
                  "One bar per month since the history starts, stacked by family. Plays while asleep are left out.", "".join(parts), 280)


def _hour_profile(summary: dict[str, Any]) -> str:
    from .athletics_views import _chart, _e
    hours = summary["hourOfDay"]
    left, right, top_, bottom = 60.0, 880.0, 30.0, 220.0
    high = max(h["awakePlays"] + h["asleepPlays"] for h in hours) or 1
    width = (right - left) / 24
    parts = [f'<rect x="{left}" y="8" width="11" height="11" rx="3" fill="#5ec2f7"/><text x="{left + 16}" y="18">Awake</text>'
             f'<rect x="{left + 90}" y="8" width="11" height="11" rx="3" fill="#4f8f6a"/><text x="{left + 106}" y="18">While asleep (left out)</text>']
    for item in hours:
        x = left + item["hour"] * width
        awake_h = item["awakePlays"] / high * (bottom - top_)
        asleep_h = item["asleepPlays"] / high * (bottom - top_)
        parts.append(f'<rect x="{x + 3:.1f}" y="{bottom - awake_h:.1f}" width="{width - 6:.1f}" height="{awake_h:.1f}" fill="#5ec2f7">'
                     f'<title>{item["hour"]:02d}:00 · {item["awakePlays"]} plays awake</title></rect>'
                     f'<rect x="{x + 3:.1f}" y="{bottom - awake_h - asleep_h:.1f}" width="{width - 6:.1f}" height="{asleep_h:.1f}" fill="#4f8f6a">'
                     f'<title>{item["hour"]:02d}:00 · {item["asleepPlays"]} plays while asleep</title></rect>'
                     f'<text x="{x + width / 2:.1f}" y="{bottom + 16}" text-anchor="middle">{item["hour"]:02d}</text>')
    return _chart("youtube-hours", "Plays by hour of the day, last 12 months",
                  "Bars per clock hour. The dark part is plays inside the sleep window, which are not counted as watched.", "".join(parts), 250)


def youtube_body(summary: dict[str, Any], lead: str, depth: int) -> str:
    """The public page: aggregates only, plus the vault slot for the channel-level detail."""
    from .athletics_views import _downloads, _e, _hero, _metrics, _section, _table
    from .finance_views import _hbars, _notes, _stat_card
    from .vault_views import locked_slot
    if not summary:
        return (f'<main id="main-content" class="collection-page sports-page athletics-page">{lead}'
                + _hero("Time / Screen time", "No export yet", "YouTube,<br><em>measured.</em>",
                        "No Google Takeout watch history has been imported yet.", "", "") + "</main>")
    totals, shares = summary["totals"], summary["shares"]
    per_week = totals["last28Hours"] / 4
    learning_share = totals["last28Learning"] / totals["last28Hours"] * 100 if totals["last28Hours"] else 0.0
    short_share = totals["last28Short"] / totals["last28Hours"] * 100 if totals["last28Hours"] else 0.0
    first, last = date.fromisoformat(summary["firstDate"]), date.fromisoformat(summary["lastDate"])
    deck = (f"{totals['plays']:,} plays from {first:%b %Y} to {last:%b %d, %Y}. Over the last four weeks: about {per_week:.1f} hours a week while awake, "
            f"{learning_share:.0f}% of it learning (STEM, business, history, news, ideas, nature) and {short_share:.0f}% of it on Shorts.")
    hero = _hero("Time / Screen time & friction", "YouTube watch history", "YouTube,<br><em>measured.</em>", deck,
                 '<a class="button primary" href="#youtube-shift-title">How interests shift</a>'
                 '<a class="button ghost" href="#youtube-months-title">Month by month</a>'
                 f'<a class="button ghost" href="{"../" * (depth - 1)}Time/Time-Allocation-Ledger/index.html">Time ledger ↗</a>',
                 _stat_card([(f"{per_week:.1f} h", "a week, awake"), (f"{learning_share:.0f}%", "learning"), (f"{short_share:.0f}%", "of time on Shorts")]))
    metrics = _metrics([
        ("Watched while awake", f"{totals['awakeHours']:,.0f} h", f"since {first:%b %Y} · estimated from gaps between plays"),
        ("Played while asleep", f"{totals['nightPlays']:,} plays", f"{totals['asleepHours']:,.0f} h of autoplay left out of every total"),
        ("Shorts and posts", f"{totals['shortPlays']:,} plays", f"{totals['shortHours']:,.0f} h · plays under {ASSUMPTIONS['short_gap'][1]:g} s"),
        ("Channels sorted", f"{totals['sorted']:.0f}%", f"of plays; {totals['removed']:,} plays are removed or private videos"),
    ])
    label = {key: lbl for key, (lbl, _) in CATEGORIES.items()}
    keys = [k for k in CATEGORIES if any(shares[w].get(k) for w in shares)]
    keys.sort(key=lambda k: -shares["last90"].get(k, 0.0))
    shift_rows = []
    for key in keys:
        now, before, ever = (shares[w].get(key, 0.0) for w in ("last90", "yearBefore", "allTime"))
        shift_rows.append([label[key], CATEGORIES[key][1], f"{now:.1f}%", f"{before:.1f}%", f"{now - before:+.1f} pts", f"{ever:.1f}%"])
    shift_table = _table("Share of awake watch time by kind of video. Change is the last 90 days against the same 90 days a year earlier.",
                         ["Kind of video", "Section", "Last 90 days", "Same days a year ago", "Change", "All time"], shift_rows, "youtube-shift-table")
    family_bars = []
    for family in FAMILIES:
        now = sum(v for k, v in shares["last90"].items() if CATEGORIES.get(k, ("", "Other"))[1] == family)
        before = sum(v for k, v in shares["yearBefore"].items() if CATEGORIES.get(k, ("", "Other"))[1] == family)
        if now or before:
            family_bars.append((family, now, FAMILY_COLOURS[family], f"{now - before:+.1f} pts on a year ago"))
    shift_chart = _hbars("youtube-families", "Share of awake watch time, last 90 days (%)", "One bar per section of the site, with the change on a year earlier.",
                         family_bars, fmt=lambda v: f"{v:.0f}%")
    recent = summary["months"][-13:]
    month_table = _table("The last 13 months.", ["Month", "Plays", "Awake hours", "Shorts hours", "Learning hours", "Plays while asleep"],
                         [[m["month"], f"{m['plays']:,}", f"{m['awakeHours']:.1f} h", f"{m['shortHours']:.1f} h",
                           f"{sum(v for k, v in m['categories'].items() if k in LEARNING):.1f} h", f"{m['nightPlays']:,}"] for m in recent[::-1]],
                         "youtube-months-table")
    assumptions = _table("How watch time is estimated.", ["Assumption", "Value", "Set by"],
                         [[a["label"], f"{a['value']:g} {a['unit']}", a["setBy"]] for a in summary["assumptions"]], "youtube-assumptions-table")
    notes = _notes([
        "Google's export lists each play with a time but no length, so a play is credited the gap until the next play, up to the session break.",
        "The sleep window on a weekday morning runs from 05:20 minus the hours in the sleep log (never later than 23:00) to 05:20. "
        "On weekends it runs from 23:00 for the logged hours. Nights before the sleep log use 7.5 hours.",
        "Takeout stamps every play in Eastern Standard Time, summer included; plays are shifted to Toronto time before the sleep window is applied.",
        "Kinds of video come from a hand-sorted list of about 560 channels, then from words in the title. Channel names, titles, searches and "
        "comments stay on Liam's computer; the locked section below has them.",
    ])
    locked = locked_slot(SEALED_NAME, depth, "Channels, searches and playlists are locked",
                         "Which channels, what was searched and the playlists open with the vault passphrase.")
    return (f'<main id="main-content" class="collection-page sports-page athletics-page">{lead}{hero}{metrics}'
            + _section("01", "Interests", "How interests shift.", "youtube-shift-title", shift_chart + shift_table)
            + _section("02", "Months", "Month by month since 2019.", "youtube-months-title", _month_stack(summary) + month_table)
            + _section("03", "Clock", "When it gets watched.", "youtube-hours-title", _hour_profile(summary))
            + _section("04", "Method", "Every assumption.", "youtube-method-title", assumptions + notes)
            + _section("05", "Locked", "Channels, searches and playlists.", "youtube-locked-title", locked)
            + _section("··", "Data", "Download the numbers.", "youtube-data-title",
                       _downloads(depth, [("youtube-months.csv", "Months (CSV)"), ("youtube-days.csv", "Days (CSV)")]))
            + "</main>")


def render_detail(detail: dict[str, Any]) -> str:
    """The sealed fragment: channel names, searches, comments and playlists."""
    from .athletics_views import _e, _section, _table
    from .finance_views import _notes
    label = lambda key: CATEGORIES.get(key, (key, ""))[0]

    def channel_table(caption: str, items: list[dict[str, Any]], ident: str) -> str:
        return _table(caption, ["#", "Channel", "Kind", "Plays", "Hours"],
                      [[i, c["channel"], label(c["category"]), c["plays"], f"{c['hours']:.1f} h"] for i, c in enumerate(items, 1)], ident)

    family = "".join(channel_table(f"{name}: top channels over the last 12 months.", items, f"yt-family-{i}")
                     for i, (name, items) in enumerate(detail["familyTop"].items()) if items)
    playlists = "".join(_table(f"Playlist: {p['title']} ({len(p['videos'])} videos, newest first).", ["Added", "Video", "Channel"],
                               [[v["added"], v["title"], v["channel"]] for v in p["videos"]], f"yt-playlist-{i}")
                        for i, p in enumerate(detail["playlists"]) if p["videos"])
    searches = _table("The 40 most recent searches.", ["When", "Search"],
                      [[s["at"].replace("T", " ")[:16], s["query"]] for s in detail["recentSearches"]], "yt-searches")
    search_years = ", ".join(f"{year}: {count:,}" for year, count in detail["searchYears"])
    comments = _table("The 12 most recent comments.", ["When", "Comment"],
                      [[c["at"][:10], c["text"][:160] + ("…" if len(c["text"]) > 160 else "")] for c in detail["comments"]], "yt-comments")
    return (_section("A", "Channels", "Most watched, last 90 days.", "yt-recent-title",
                     channel_table(f"Top channels from the 90 days to {detail['lastDate']}, awake only.", detail["recentTop"], "yt-recent"))
            + _section("B", "Learning", "STEM, business and learning channels.", "yt-family-title", family)
            + _section("C", "All time", "Most watched since 2019.", "yt-alltime-title", channel_table("Top channels of all time.", detail["allTimeTop"], "yt-alltime"))
            + _section("D", "Asleep", "What plays after bedtime.", "yt-asleep-title",
                       channel_table("Channels playing inside the sleep window, last 12 months (left out of every total).", detail["asleepTop"], "yt-asleep"))
            + _section("E", "Playlists", "Favourites and watch later.", "yt-playlists-title", playlists)
            + _section("F", "Searches", "What was searched.", "yt-searches-title", f'<p class="sports-scope">Searches per year: {_e(search_years)}.</p>' + searches)
            + _section("G", "Comments", "What was said.", "yt-comments-title", comments)
            + _section("H", "To sort", "Channels not sorted yet.", "yt-unsorted-title",
                       channel_table("Most watched channels in the last 12 months that are not in the sorted list. Add them to "
                                     "records/youtube/private/channel_categories.txt.", detail["unsorted"], "yt-unsorted")
                       + _notes([f"Subscribed to {detail['subscriptions']} channels."])))


def refresh(root: Path, sleep_nights: Iterable[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """Rebuild the public summary and the sealed detail from the private files. None when they are missing."""
    events = root / EVENTS
    if not events.is_file():
        return None
    if sleep_nights is None:
        sleep_nights = _sleep_nights(root)
    plays = json.loads(events.read_text(encoding="utf-8"))
    extras = json.loads((root / EXTRAS).read_text(encoding="utf-8")) if (root / EXTRAS).is_file() else {}
    public, detail = summarize(plays, read_channel_map(root / CHANNELS), sleep_nights, extras)
    (root / SUMMARY).parent.mkdir(parents=True, exist_ok=True)
    (root / SUMMARY).write_text(json.dumps(public, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    from .vault import seal_page
    seal_page(root, SEALED_NAME, render_detail(detail))
    return public


def _sleep_nights(root: Path) -> list[dict[str, Any]]:
    from .health import load_health
    return load_health(root)["sleep"]["nights"]


def import_takeout(root: Path, takeout: Path) -> int:
    """Parse a Takeout folder (the one holding "YouTube and YouTube Music") into the private files."""
    youtube = takeout / "YouTube and YouTube Music" if (takeout / "YouTube and YouTube Music").is_dir() else takeout
    history = youtube / "history" / "watch-history.html"
    if not history.is_file():
        raise FileNotFoundError(f"No watch-history.html under {youtube}")
    plays = parse_watch_history(history.read_text(encoding="utf-8"))
    (root / PRIVATE_DIR).mkdir(parents=True, exist_ok=True)
    (root / EVENTS).write_text(json.dumps(plays, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (root / EXTRAS).write_text(json.dumps(parse_extras(youtube), ensure_ascii=False, indent=1), encoding="utf-8")
    return len(plays)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--takeout", type=Path, help="A Takeout folder to import first; without it the private files are re-summarized")
    args = parser.parse_args()
    if args.takeout:
        print(f"Imported {import_takeout(args.root, args.takeout):,} plays into {PRIVATE_DIR.as_posix()}/.")
    public = refresh(args.root)
    if public is None:
        print(f"No {EVENTS.as_posix()} on this computer; run with --takeout first.")
        return 1
    totals = public["totals"]
    print(f"Wrote {SUMMARY.as_posix()} and sealed {SEALED_NAME}: {totals['plays']:,} plays, {totals['awakeHours']:,.0f} h awake, "
          f"{totals['nightPlays']:,} plays while asleep, {totals['sorted']:.0f}% of plays sorted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
