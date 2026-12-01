"""YouTube watch history, voice notes, Steam playtime, spending channels and the ledger's Alongside hours."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

from bs4 import BeautifulSoup

from site_content.atlas_views import HOSTED, SCREEN_TIME, TIME_LEDGER
from site_content.finances import spending_channels
from site_content.gaming import load_steam_measured
from site_content.steam_sync import KEY_FILE, LIBRARY, PLAYTIME, apply_snapshot
from site_content.time_ledger import ALONGSIDE, load_time_ledger
from site_content.voice_notes import classify_note, m4a_times, summarize_notes, title_time
from site_content.youtube import (CATEGORIES, SUMMARY, classify, estimate_minutes, night_window, parse_watch_history,
                                  read_channel_map, summarize, youtube_body)

ROOT = Path(__file__).resolve().parents[2]


def _cell(verb: str, title: str, channel: str | None, when: str, video: str = "abcdefghijk") -> str:
    link = f'<a href="https://www.youtube.com/watch?v={video}">{title}</a>' if title else f'<a href="https://www.youtube.com/watch?v={video}">https://www.youtube.com/watch?v={video}</a>'
    who = f'<a href="https://www.youtube.com/channel/x">{channel}</a><br>' if channel else ""
    return (f'<div class="outer-cell mdl-cell"><div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1">'
            f'{verb} {link}<br>{who}{when}<br></div></div>')


class YouTubeTests(unittest.TestCase):
    def test_takeout_cells_become_toronto_times_with_removed_videos_and_posts(self):
        page = "".join([
            _cell("Watched", "Black Holes &amp; You", "Space Dude", "Jul 4, 2026, 9:00:00\u202fPM EST"),
            _cell("Watched", "", None, "Jan 5, 2026, 7:15:30\u202fAM EST", "removed0001"),
            _cell("Viewed", "A community post", "Big A", "Jan 5, 2026, 7:14:00\u202fAM EST", ""),
        ])
        plays = parse_watch_history(page)
        self.assertEqual([p["at"] for p in plays], ["2026-01-05T07:14:00", "2026-01-05T07:15:30", "2026-07-04T22:00:00"])
        self.assertEqual(plays[0]["kind"], "post")
        self.assertEqual((plays[1]["title"], plays[1]["channel"], plays[1]["id"]), ("", "", "removed0001"))
        self.assertEqual((plays[2]["title"], plays[2]["channel"]), ("Black Holes & You", "Space Dude"))  # summer: EST + 1 h

    def test_sleep_window_ends_at_5_20_on_weekdays_and_starts_no_later_than_23_00(self):
        bed, wake = night_window(date(2026, 11, 24), 7.5)  # a Tuesday
        self.assertEqual((bed, wake), (datetime(2026, 11, 23, 21, 50), datetime(2026, 11, 24, 5, 20)))
        bed, wake = night_window(date(2026, 11, 24), 4.0)
        self.assertEqual(bed, datetime(2026, 11, 23, 23, 0))
        bed, wake = night_window(date(2026, 11, 28), 9.0)  # a Saturday
        self.assertEqual((bed, wake), (datetime(2026, 11, 27, 23, 0), datetime(2026, 11, 28, 8, 0)))

    def test_gaps_decide_shorts_session_ends_and_minutes(self):
        plays = [{"at": t, "kind": "video", "title": "x", "channel": "c", "id": ""} for t in
                 ("2026-11-02T18:00:00", "2026-11-02T18:00:30", "2026-11-02T18:20:30", "2026-11-02T20:00:00")]
        self.assertEqual(estimate_minutes(plays), [(0.5, True), (20.0, False), (12, False), (12, False)])

    def test_channel_map_reads_escaped_bars_and_rejects_unknown_kinds(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "map.txt"
            path.write_text("# note\ntech: Fireship | Species \\| Documenting AGI\nbusiness: Big A\n", encoding="utf-8")
            self.assertEqual(read_channel_map(path), {"Fireship": "tech", "Species | Documenting AGI": "tech", "Big A": "business"})
            path.write_text("cooking: Someone\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                read_channel_map(path)
        self.assertEqual(classify({"channel": "Nobody", "title": "Why the economy is weird"}, {}), "business")
        self.assertEqual(classify({"channel": "", "title": ""}, {}), "removed")

    def test_public_summary_leaves_out_names_and_plays_while_asleep(self):
        plays = [
            {"at": "2026-11-24T19:00:00", "kind": "video", "title": "Secret title one", "channel": "Space Dude", "id": "a"},
            {"at": "2026-11-24T19:30:00", "kind": "video", "title": "Secret title two", "channel": "Big A", "id": "b"},
            {"at": "2026-11-25T02:00:00", "kind": "video", "title": "Secret sleep title", "channel": "Science Before Sleep", "id": "c"},
        ]
        public, detail = summarize(plays, {"Space Dude": "science", "Big A": "business"}, [{"date": "2026-11-25", "hours": 7.0}],
                                   {"searches": [{"at": "2026-11-24T18:00:00", "query": "secret search"}]})
        text = json.dumps(public)
        for secret in ("Secret", "Space Dude", "Big A", "secret search"):
            self.assertNotIn(secret, text)
        self.assertEqual(public["totals"]["nightPlays"], 1)
        self.assertAlmostEqual(public["totals"]["awakeHours"], 0.7)  # 30 min + 12 min
        self.assertEqual(public["months"][0]["categories"], {"business": 0.2, "science": 0.5})
        self.assertEqual(detail["asleepTop"][0]["channel"], "Science Before Sleep")
        page = youtube_body(public, "", 3)
        self.assertIn('data-vault-slot="time/youtube"', page)
        self.assertNotIn("Space Dude", page)

    def test_committed_summary_has_no_channel_or_title_text(self):
        summary = json.loads((ROOT / SUMMARY).read_text(encoding="utf-8"))
        strings = []

        def walk(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    strings.append(key)
                    walk(item)
            elif isinstance(value, list):
                for item in value:
                    walk(item)
            elif isinstance(value, str):
                strings.append(value)
        walk(summary)
        allowed = set(CATEGORIES) | {label for label, _ in CATEGORIES.values()} | {family for _, family in CATEGORIES.values()}
        for item in strings:
            if item in allowed or item[:4].isdigit():
                continue
            self.assertNotRegex(item, r"(?i)space dude|lemmino|big a\b|veritasium", item)


def _m4a(stopped: datetime, seconds: int) -> bytes:
    created = int((stopped - datetime(1904, 1, 1, tzinfo=timezone.utc)).total_seconds())
    mvhd = struct.pack(">I4sB3xIIII", 108, b"mvhd", 0, created, created, 1000, seconds * 1000) + bytes(80)
    return struct.pack(">I4s4sI", 16, b"ftyp", b"M4A ", 0) + struct.pack(">I4s", 8 + len(mvhd), b"moov") + mvhd


class VoiceNoteTests(unittest.TestCase):
    def test_audio_header_gives_the_stop_time_and_length(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "note.m4a"
            path.write_bytes(_m4a(datetime(2026, 11, 27, 10, 53, tzinfo=timezone.utc), 1086))
            stopped, seconds = m4a_times(path)
        self.assertEqual((stopped, seconds), (datetime(2026, 11, 27, 10, 53, tzinfo=timezone.utc), 1086.0))

    def test_titles_give_their_own_time_and_kind(self):
        self.assertEqual(title_time("Dec 5 at 8_42\u202fa.m.", datetime(2025, 12, 5, 9, 0)), datetime(2025, 12, 5, 8, 42))
        self.assertEqual(title_time("Jan 4 at 8_42 p.m.", datetime(2026, 1, 5, 3, 25)), datetime(2026, 1, 4, 20, 42))
        self.assertIsNone(title_time("Economic Organism (v1.0)", datetime(2025, 12, 16)))
        self.assertEqual(classify_note("Economic Organism (v1.2)"), "idea")
        self.assertEqual(classify_note("Strain of the Abyss (v1.0)"), "rap")
        self.assertEqual(classify_note("Dec 3 at 2_44 p.m."), "untitled")

    def test_summary_is_minutes_only(self):
        notes = [{"title": "Private title", "start": "2026-11-22T17:06", "minutes": 26.9, "words": 10, "kind": "planning", "driving": True},
                 {"title": "Another", "start": "2026-11-27T05:35", "minutes": 18.1, "words": 10, "kind": "planning", "driving": False}]
        summary = summarize_notes(notes)
        self.assertNotIn("Private title", json.dumps(summary))
        self.assertEqual((summary["minutes"], summary["drivingMinutes"]), (45.0, 26.9))
        self.assertEqual(summary["days"][0], {"date": "2026-11-22", "minutes": 26.9, "drivingMinutes": 26.9})


class SteamTests(unittest.TestCase):
    GAMES = [{"appid": 230270, "name": "N++", "minutes": 600, "twoWeeks": 120, "lastPlayed": 1},
             {"appid": 3949040, "name": "RV There Yet?", "minutes": 300, "twoWeeks": 0, "lastPlayed": 1}]

    def test_snapshots_log_only_changes_and_become_hours_per_day(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            first = datetime(2026, 12, 5, 20, 7, tzinfo=timezone.utc)
            self.assertTrue(apply_snapshot(root, self.GAMES, first))
            self.assertFalse(apply_snapshot(root, self.GAMES, first + timedelta(hours=1)))
            played = [dict(self.GAMES[0], minutes=690), self.GAMES[1]]
            self.assertTrue(apply_snapshot(root, played, first + timedelta(hours=2)))
            lines = [json.loads(line) for line in (root / PLAYTIME).read_text(encoding="utf-8").splitlines()]
            self.assertEqual(lines[0]["twoWeeks"], {"230270": 120})
            self.assertEqual(lines[1]["minutes"], {"230270": 690})
            measured = load_steam_measured(root)
        self.assertEqual(measured["days"], [{"date": "2026-12-05", "game": "N++", "hours": 1.5}])
        self.assertEqual(measured["since"], "2026-12-05")

    def test_the_api_key_is_ignored_by_git_and_in_no_tracked_file(self):
        ignored = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", KEY_FILE.as_posix()], check=False)
        self.assertEqual(ignored.returncode, 0)
        for path in (ROOT / LIBRARY, ROOT / PLAYTIME):
            if path.is_file():
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"[0-9A-F]{32}")


class ChannelTests(unittest.TestCase):
    def test_recurring_online_fixed_and_in_person(self):
        def entry(day, text, cents, group="Shopping & Personal", account="card"):
            return {"kind": "expense", "date": day, "description": text, "debit": cents, "credit": 0, "group": group, "account": account}
        entries = [entry(f"2026-{m:02d}-03", "Spotify", 1199, "Streaming, Music & Software") for m in (8, 9, 10)]
        entries += [entry("2026-10-10", "Amazon", 5000), entry("2026-10-11", "Walmart", 3000), entry("2026-10-12", "Walmart", 1000),
                    entry("2026-10-13", "Rent e-Transfer", 160000, "Housing", "chequing"),
                    entry("2026-10-14", "Mastercard interest", 40000, "Interest & Card Fees")]
        result = spending_channels(entries, {"walmart": "Online"})
        channels = {c["channel"]: c for c in result["channels"]}
        self.assertEqual(channels["Subscriptions"]["count"], 3)
        self.assertEqual(channels["Online"]["count"], 3)  # Amazon, plus Walmart by override
        self.assertEqual(channels["Fixed, bills & debt"]["total"], 2000.0)
        self.assertNotIn("In person", channels)
        result = spending_channels(entries)
        self.assertEqual({c["channel"]: c["count"] for c in result["channels"]}["In person"], 2)
        self.assertEqual(result["sameGroup"], [{"group": "Shopping & Personal", "inPersonCount": 2, "inPersonAverage": 20.0,
                                                "onlineCount": 1, "onlineAverage": 50.0}])


class LedgerAlongsideTests(unittest.TestCase):
    def test_alongside_hours_stay_out_of_the_168_and_steam_beats_a_lower_report(self):
        monday = date(2031, 3, 3)
        days = [(monday + timedelta(days=i)).isoformat() for i in range(7)]
        athletics = {"weightlifting": {"sessions": []}, "swimming": {"sessions": []}, "running": {"sessions": []}, "tempo": {"runs": []}}
        health = {"sleep": {"nights": [{"date": d, "hours": 8.0} for d in days]}, "diet": {"days": []}}
        gaming = {"sessions": [{"date": days[5], "game": "N++", "hours": 1.0, "with": "solo"}],
                  "measured": {"days": [{"date": days[5], "game": "N++", "hours": 2.5}]}}
        youtube = {"days": [{"date": days[0], "hours": 3.0, "learning": 1.0}]}
        voice = {"days": [{"date": days[1], "minutes": 30.0, "drivingMinutes": 30.0}]}
        plain = load_time_ledger(athletics, health, {}, gaming=gaming)
        full = load_time_ledger(athletics, health, {}, gaming=gaming, youtube=youtube, voice=voice)
        week = full["weeks"][0]
        self.assertEqual(week["hours"]["gaming"], 2.5)
        self.assertEqual(week["captured"], plain["weeks"][0]["captured"])
        self.assertEqual(week["alongside"], {"youtube": 3.0, "youtubeLearning": 1.0, "voiceNotes": 0.5, "voiceDriving": 0.5})
        self.assertEqual(set(full["days"][0]) >= set(ALONGSIDE), True)


class BuiltPageTests(unittest.TestCase):
    def test_screen_time_page_is_hosted_and_its_detail_is_locked(self):
        self.assertIn(SCREEN_TIME.removesuffix("/index.html"), HOSTED)
        site = ROOT / "LiamMs_PandasProjects"
        page = BeautifulSoup((site / SCREEN_TIME).read_text(encoding="utf-8"), "html.parser")
        slot = page.select_one('[data-vault-slot="time/youtube"]')
        self.assertIsNotNone(slot)
        self.assertTrue((site / SCREEN_TIME).parent.joinpath(slot["data-vault-src"]).resolve().is_file())
        self.assertIn("assets/vault.js", str(page))
        ledger = BeautifulSoup((site / TIME_LEDGER).read_text(encoding="utf-8"), "html.parser")
        self.assertIsNotNone(ledger.select_one('[data-vault-slot="time/voice-notes"]'))
        self.assertIsNotNone(ledger.select_one("#time-ledger-alongside-table"))


if __name__ == "__main__":
    unittest.main()
