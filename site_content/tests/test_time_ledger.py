"""Time Allocation Ledger: commit parsing, the hour assumptions, week totals and the page."""

from __future__ import annotations

from pathlib import Path
import re
import unittest

from bs4 import BeautifulSoup

from site_content.time_ledger import ASSUMPTIONS, CATEGORIES, _rap_hours, load_time_ledger, parse_rap_log, time_rows
from site_content.time_views import time_ledger_body

ROOT = Path(__file__).resolve().parents[2]

GIT_LOG = """@2031-03-03|Comet Started
A\tAlbum/Comet.mp3
A\tAlbum/Comet.txt

@2031-03-04|Comet Continued
M\tAlbum/Comet.txt
M\tAlbum/Orbit.txt

@2031-03-05|Renamed and comet finished
R090\tAlbum/Comet.txt\tAlbum/Comet_Tail.txt

@2031-03-06|Old songs uploaded
A\tAlbum/Dust.txt
A\tAlbum/Orbit.mp3
A\ttools.txt

@2031-03-07|Finished the mix
M\tAlbum/Dust.txt
"""


def _sources(nights: dict[str, float]) -> tuple[dict, dict, dict]:
    athletics = {
        "weightlifting": {"sessions": [{"date": "2031-03-03", "sets": 20, "reps": 200}]},
        "swimming": {"sessions": [{"date": "2031-03-04", "meters": 2000}]},
        "running": {"sessions": [{"date": "2031-03-05", "intervals": [{"seconds": 240}, {"seconds": 240}, {"seconds": 240}]}]},
        "tempo": {"runs": [{"date": "2031-03-06", "timeSeconds": 1200.0}]},
    }
    health = {
        "sleep": {"nights": [{"date": day, "hours": hours} for day, hours in nights.items()]},
        "diet": {"days": [{"date": "2031-03-03", "consumption": 3000}, {"date": "2031-03-04", "consumption": None}]},
    }
    workbench = {"reabsReminders": [{"completedOn": "2031-03-07", "hoursSpent": 1.5}, {"completedOn": None, "hoursSpent": 0}],
                 "whiteboardThemes": [{"weekOf": "2031-03-10"}, {"weekOf": "2031-03-10"}, {"weekOf": "not a date"}]}
    return athletics, health, workbench


GAMING = {"sessions": [{"date": "2031-03-08", "game": "Example", "hours": 2.0, "with": "friends"},
                       {"date": "2031-03-12", "game": "Example", "hours": 9.0, "with": "solo"}]}


class RapLogTest(unittest.TestCase):
    def test_songs_renames_and_finish_dates(self):
        log = parse_rap_log(GIT_LOG)
        songs = {song["song"]: song for song in log["songs"]}
        self.assertEqual(sorted(songs), ["Comet Tail", "Dust", "Orbit"])  # the root-level tools.txt is not a song
        self.assertEqual(songs["Comet Tail"]["lyricCommits"], ["2031-03-03", "2031-03-04", "2031-03-05"])
        self.assertEqual(songs["Comet Tail"]["finishedOn"], "2031-03-05")
        # "Finished the mix" names no song but touches exactly one lyric file.
        self.assertEqual((songs["Dust"]["lyricCommits"], songs["Dust"]["finishedOn"]), (["2031-03-06", "2031-03-07"], "2031-03-07"))
        self.assertEqual((songs["Orbit"]["lyricCommits"], songs["Orbit"]["finishedOn"]), (["2031-03-04"], None))
        self.assertEqual(log["commits"], 5)

    def test_hours_follow_the_stated_assumptions(self):
        hours = _rap_hours(parse_rap_log(GIT_LOG))
        # Comet Tail: 3 h over 3 commits, plus 1 h practice on the finish day. Orbit is open: 1 h per commit.
        self.assertAlmostEqual(hours["2031-03-03"], 1.0)
        self.assertAlmostEqual(hours["2031-03-04"], 2.0)
        self.assertAlmostEqual(hours["2031-03-05"], 2.0)
        self.assertAlmostEqual(hours["2031-03-06"], 1.5)
        self.assertAlmostEqual(hours["2031-03-07"], 2.5)
        open_song = {"songs": [{"song": "Loop", "album": "A", "lyricCommits": ["2031-03-01"] * 5, "finishedOn": None}]}
        self.assertAlmostEqual(_rap_hours(open_song)["2031-03-01"], ASSUMPTIONS["rap_write"][1])  # capped at one song's writing time


class LedgerTest(unittest.TestCase):
    def test_one_week_adds_up_to_168(self):
        nights = {f"2031-03-{day:02d}": 8.0 for day in range(3, 10)}  # Mon Mar 3 to Sun Mar 9
        nights["2031-03-10"] = 6.0  # the next week is incomplete and is left out
        ledger = load_time_ledger(*_sources(nights), parse_rap_log(GIT_LOG), GAMING)
        self.assertEqual([w["weekOf"] for w in ledger["weeks"]], ["2031-03-03"])
        week = ledger["weeks"][0]
        self.assertEqual(week["hours"], {
            "work": 47.5,       # 5 weekdays × 9.5 h
            "sleep": 56.0,
            "eating": 1.0,      # 3,000 kcal at 30 min per 1,500 kcal
            "admin": 1.5,
            "lifting": 1.0,     # 200 reps × 3 s + 20 sets × 120 s + 10 min = 60 min
            "swimming": 0.9,    # 2,000 m at 5.5 min per 200 m = 55 min
            "running": 1.0,     # intervals 12 + 6 rest + 10 = 28 min; tempo 20 + 10 = 30 min
            "gaming": 2.0,      # the Mar 8 session; Mar 12 is outside the week
            "whiteboard": 1.0,  # two boards for the week of Mar 10, counted on Mar 9 at 30 min each
            "rap": 9.0,
        })
        self.assertEqual(week["buckets"], {"Work": 47.5, "Maintenance": 58.5, "Leisure & goals": 14.9})
        self.assertAlmostEqual(week["captured"] + week["notCaptured"], 168.0)
        self.assertEqual(week["nightsLogged"], 7)
        self.assertEqual(len(ledger["days"]), 7)
        self.assertEqual((ledger["days"][5]["weekday"], ledger["days"][5]["work"]), ("Sat", 0.0))
        self.assertEqual(ledger["average"]["captured"], week["captured"])
        self.assertEqual({c["key"] for c in ledger["categories"]}, set(CATEGORIES))
        rows = time_rows(ledger)
        self.assertEqual(rows["time-ledger-weeks"][0]["bucket Work"], 47.5)
        self.assertEqual(len(rows["time-ledger-assumptions"]), len(ASSUMPTIONS))

    def test_no_whole_week_means_no_weeks(self):
        ledger = load_time_ledger(*_sources({"2031-03-05": 8.0, "2031-03-06": 8.0}))
        self.assertEqual((ledger["weeks"], ledger["days"]), ([], []))
        self.assertEqual(ledger["average"]["notCaptured"], 168.0)
        self.assertIn("no weeks yet", time_ledger_body(ledger))

    def test_page_renders_from_the_real_logs(self):
        from site_content.athletics import load_athletics
        from site_content.health import load_health
        from site_content.workbench import load_workbench

        ledger = load_time_ledger(load_athletics(ROOT), load_health(ROOT), load_workbench(ROOT), parse_rap_log(GIT_LOG))
        self.assertGreaterEqual(len(ledger["weeks"]), 7)
        for week in ledger["weeks"]:
            self.assertAlmostEqual(week["captured"] + week["notCaptured"], 168.0, places=1)
            self.assertGreaterEqual(week["notCaptured"], 0)
        soup = BeautifulSoup(time_ledger_body(ledger), "html.parser")
        ids = [tag["id"] for tag in soup.find_all(id=True)]
        self.assertEqual(len(ids), len(set(ids)))
        charts = soup.select("svg.sports-chart")
        self.assertEqual(len(charts), 3)
        for svg in charts:
            self.assertRegex(svg["viewbox"], r"^0 0 900 \d+$")
            self.assertNotRegex(str(svg), r'(?:width|height)="-')
            for ref in svg["aria-labelledby"].split():
                self.assertIn(ref, ids)
        self.assertEqual(len(soup.select("#time-ledger-weeks-table tbody tr")), len(ledger["weeks"]))
        self.assertEqual(len(soup.select("#time-ledger-assumptions-table tbody tr")), len(ASSUMPTIONS))
        self.assertFalse(re.search(r"\b(?:nan|inf|None)\b", soup.get_text(" ")))


if __name__ == "__main__":
    unittest.main()
