"""Habits, Steam sessions, measured work time, and the public shells of the vault pages."""

from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile
import unittest

from bs4 import BeautifulSoup

from site_content.atlas import NODES
from site_content.atlas_views import BRANCH_ACTIONS, CONNECTIONS, DEEP_WORK, HABITS, HOSTED, STEAM, TIME_TRACKER, branch_body
from site_content.gaming import STEAM_SOURCE, load_steam_sessions, steam_body
from site_content.habits import _streaks, habits_body, load_habits
from site_content.vault_pages import connections_body, deep_work_body, time_tracker_body
from site_content.work_time import render_work_time

ROOT = Path(__file__).resolve().parents[2]

WORK = {
    "source": "Typed in from the tracker", "period": {"from": "2031-03-03", "to": "2031-03-14", "daysLogged": 10},
    "totals": {"logged": 90.0, "perDay": 9.0, "overtime": 10.0},
    "buckets": [{"bucket": "Project", "hours": 45.0, "overtime": 6.0}, {"bucket": "Meetings", "hours": 27.0, "overtime": 1.0},
                {"bucket": "Ad hoc", "hours": 9.0, "overtime": 1.0}],
    "otherBuckets": "Admin and breaks",
    "weeks": [
        {"weekOf": "2031-03-03", "days": 5, "actual": 48.0, "scheduledMeetings": 20.0, "freeInShift": 15.0,
         "project": [6.0, 6.0, None, 5.0, 4.0], "meetings": [1.0, 2.0, 2.0, 1.0, 0.0]},
        {"weekOf": "2031-03-10", "days": 5, "actual": 42.0, "scheduledMeetings": 25.0, "freeInShift": 12.0,
         "project": [3.0, 3.0, 2.0, 2.0, 2.0], "meetings": [4.0, 4.0, 5.0, 4.0, 4.0]},
    ],
    "voiceNotes": {"recordings": 2, "words": 3000, "wordsPerMinute": 150, "note": "Two recordings"},
    "assumedWeek": 47.5,
}


def _ledger() -> tuple[dict, dict]:
    """Two invented weeks: sleep on every night but one, training Mon/Wed/Fri, a song, a game."""
    days = []
    for index in range(14):
        day = f"2031-03-{3 + index:02d}"
        weekday = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[index % 7]
        days.append({"date": day, "weekday": weekday, "work": 9.5 if index % 7 < 5 else 0.0, "sleep": 0.0 if index == 4 else 6.5 if index % 7 == 1 else 8.0,
                     "eating": 1.0, "admin": 0.0, "lifting": 1.0 if index % 7 in (0, 4) else 0.0, "swimming": 0.9 if index % 7 == 2 else 0.0, "running": 0.0,
                     "gaming": 3.0 if index == 5 else 0.0, "whiteboard": 0.0, "rap": 1.5 if index in (1, 2, 3) else 0.0})
    weeks = [{"weekOf": "2031-03-03", "hours": {"lifting": 2.0, "swimming": 0.9, "running": 0.0, "rap": 4.5, "gaming": 3.0}},
             {"weekOf": "2031-03-10", "hours": {"lifting": 2.0, "swimming": 0.9, "running": 0.0, "rap": 0.0, "gaming": 0.0}}]
    health = {
        "sleep": {"nights": [{"date": d["date"], "hours": d["sleep"]} for d in days if d["sleep"]]},
        "diet": {"summary": {"targetDeficit": 500},
                 "days": [{"date": d["date"], "deficit": None if i == 13 else 600 if i % 2 == 0 else 200} for i, d in enumerate(days)]},
    }
    return {"days": days, "weeks": weeks}, health


class HabitsTest(unittest.TestCase):
    def test_streaks_stop_at_a_miss_or_a_gap(self):
        self.assertEqual(_streaks([True, True, False, True, True, True]), (3, 3))
        self.assertEqual(_streaks([True, True, True, None, True]), (1, 3))
        self.assertEqual(_streaks([False, None]), (0, 0))

    def test_rules_rates_and_weekdays(self):
        ledger, health = _ledger()
        habits = load_habits(ledger, health)
        by_key = {h["key"]: h for h in habits["habits"]}
        # Sleep: 13 logged nights (one missing), two Tuesdays at 6.5 h.
        self.assertEqual((by_key["sleep7"]["daysWithData"], by_key["sleep7"]["daysHit"]), (13, 11))
        self.assertIsNone(habits["grid"][4]["sleep7"])
        # Training on Mon, Wed and Fri of both weeks; never two days running.
        self.assertEqual((by_key["trained"]["daysHit"], by_key["trained"]["longestStreak"], habits["trainingDaysPerWeek"]), (6, 1, 3.0))
        # Deficit: 13 logged days, the even-numbered ones on target; the last day has no entry yet.
        self.assertEqual((by_key["deficit"]["daysWithData"], by_key["deficit"]["daysHit"]), (13, 7))
        self.assertEqual((by_key["song"]["daysHit"], by_key["song"]["longestStreak"], by_key["song"]["currentStreak"]), (3, 3, 0))
        self.assertEqual(by_key["played"]["daysHit"], 1)
        monday, tuesday = habits["weekdays"][0], habits["weekdays"][1]
        self.assertEqual((monday["days"], monday["trained"], monday["lifting"], monday["swimming"]), (2, 1.0, 1.0, 0.0))
        self.assertEqual((tuesday["trained"], tuesday["sleepMean"], tuesday["song"]), (0.0, 6.5, 0.5))
        rap = next(s for s in habits["steadiness"] if s["activity"] == "rap")
        self.assertEqual((rap["weeksActive"], rap["weeks"], rap["lowest"], rap["highest"]), (1, 2, 0.0, 4.5))
        self.assertEqual((habits["sleep"]["weekdayMean"], habits["sleep"]["weekendMean"]), (7.67, 8.0))

    def test_page_renders_and_an_empty_ledger_says_so(self):
        ledger, health = _ledger()
        soup = BeautifulSoup(habits_body(load_habits(ledger, health)), "html.parser")
        ids = [tag["id"] for tag in soup.find_all(id=True)]
        self.assertEqual(len(ids), len(set(ids)))
        grid = soup.select_one("svg.sports-chart")
        self.assertEqual(len(grid.select("rect")), 5 * 14)
        self.assertEqual(len(grid.select('rect[stroke-dasharray]')), 2)  # one night and one diet day without an entry
        self.assertEqual(len(soup.select("#habits-table tbody tr")), 5)
        self.assertEqual(len(soup.select("#habits-weekdays-table tbody tr")), 7)
        self.assertFalse(re.search(r"\b(?:nan|inf|None)\b", soup.get_text(" ")))
        self.assertIn("once the sleep log covers a whole week", habits_body(load_habits({"days": [], "weeks": []}, health)))

    def test_real_logs_build_a_page(self):
        from site_content.athletics import load_athletics
        from site_content.health import load_health
        from site_content.time_ledger import load_time_ledger
        from site_content.workbench import load_workbench

        health = load_health(ROOT)
        ledger = load_time_ledger(load_athletics(ROOT), health, load_workbench(ROOT), None, load_steam_sessions(ROOT))
        habits = load_habits(ledger, health)
        self.assertEqual(habits["days"], len(ledger["days"]))
        for habit in habits["habits"]:
            self.assertLessEqual(habit["daysHit"], habit["daysWithData"])
            self.assertLessEqual(habit["currentStreak"], habit["longestStreak"])
        self.assertTrue(BeautifulSoup(habits_body(habits), "html.parser").select("svg.sports-chart"))


class SteamTest(unittest.TestCase):
    def test_sessions_total_by_game_and_company(self):
        data = load_steam_sessions(ROOT)
        self.assertGreaterEqual(data["summary"]["sessions"], 4)
        self.assertAlmostEqual(sum(g["hours"] for g in data["games"]), data["summary"]["hours"])
        self.assertAlmostEqual(sum(s["hours"] for s in data["sessions"] if s["with"] != "solo"), data["summary"]["sharedHours"])
        november = [s for s in data["sessions"] if s["date"] <= "2026-11-22"]
        self.assertEqual([(s["date"], s["game"], s["hours"], s["with"]) for s in november], [
            ("2026-11-14", "RV There Yet", 5.0, "friends"), ("2026-11-21", "N++", 3.0, "solo"),
            ("2026-11-22", "N++", 2.0, "solo"), ("2026-11-22", "RV There Yet", 3.0, "friends")])
        soup = BeautifulSoup(steam_body(data), "html.parser")
        self.assertEqual(len(soup.select("#steam-sessions-table tbody tr")), data["summary"]["sessions"])
        self.assertTrue(soup.select("svg.sports-chart rect"))

    def test_an_unreadable_session_stops_the_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / STEAM_SOURCE).parent.mkdir(parents=True)
            self.assertEqual(load_steam_sessions(root)["summary"]["sessions"], 0)
            self.assertIn("No play sessions", steam_body(load_steam_sessions(root)))
            for bad, message in (({"date": "14/11/2026", "game": "X", "hours": 1}, "session 1: needs a date"),
                                 ({"date": "2026-11-14", "game": "X", "hours": 30}, "hours between 0 and 24"),
                                 ({"date": "2026-11-14", "game": "X", "hours": 1, "with": "everyone"}, "solo, friends or family")):
                (root / STEAM_SOURCE).write_text(json.dumps({"sessions": [bad]}), encoding="utf-8")
                with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                    load_steam_sessions(root)


class WorkTimeTest(unittest.TestCase):
    def test_page_shows_buckets_weeks_and_unreadable_days(self):
        soup = BeautifulSoup(render_work_time(WORK), "html.parser")
        buckets = {tr.th.get_text(): [td.get_text() for td in tr.select("td")] for tr in soup.select("#work-buckets-table tbody tr")}
        self.assertEqual(buckets["Project"][:2], ["45.0 h", "50.0%"])
        self.assertEqual(buckets["Everything else"], ["9.0 h", "10.0%", "2.0 h", "22%"])  # what the named buckets leave over
        weeks = [[td.get_text() for td in tr.select("th, td")] for tr in soup.select("#work-weeks-table tbody tr")]
        self.assertEqual(weeks[0][:6], ["Mar 3 to 7", "48.0 h", "+0.5 h", "6.0 h", "12%", "21.0 h (4 of 5 days read)"])
        self.assertEqual(weeks[1][:6], ["Mar 10 to 14", "42.0 h", "-5.5 h", "21.0 h", "50%", "12.0 h"])
        days = [[td.get_text() for td in tr.select("th, td")] for tr in soup.select("#work-days-table tbody tr")]
        self.assertEqual((len(days), days[2]), (10, ["Wed Mar 5", "not readable", "2.0 h"]))
        self.assertIn("20 min", soup.select_one("#work-voice-table").get_text(" "))
        self.assertEqual(len(soup.select("svg.sports-chart")), 2)
        self.assertFalse(re.search(r"\b(?:nan|inf|None)\b", soup.get_text(" ")))
        ids = [tag["id"] for tag in soup.find_all(id=True)]
        self.assertEqual(len(ids), len(set(ids)))


class VaultPagesTest(unittest.TestCase):
    def test_public_shells_carry_a_mount_or_a_slot_and_no_private_content(self):
        tracker = BeautifulSoup(time_tracker_body(), "html.parser")
        self.assertEqual(tracker.select_one("[data-vault-app]")["data-vault-app"], "time-tracker")
        web = BeautifulSoup(connections_body(), "html.parser")
        self.assertEqual(web.select_one("[data-vault-app]")["data-vault-app"], "connections")
        work = BeautifulSoup(deep_work_body(), "html.parser")
        self.assertEqual(work.select_one("[data-vault-slot]")["data-vault-slot"], "time/work")
        self.assertIsNone(BeautifulSoup(deep_work_body(sealed=False), "html.parser").select_one("[data-vault-slot]"))
        for soup in (tracker, web, work):
            self.assertEqual(len(soup.select("h1")), 1)
            self.assertEqual(soup.select("table, svg.sports-chart, form"), [])

    def test_routes_are_live_and_the_branch_pages_lead_with_the_apps(self):
        for route in (HABITS, CONNECTIONS, DEEP_WORK, STEAM):
            self.assertIn(route.removesuffix("/index.html"), HOSTED)
        time_page = BeautifulSoup(branch_body(NODES["Overall-Performance/Time"], {}, lambda _: True), "html.parser")
        first = time_page.select_one(".home-actions a")
        self.assertEqual((first["class"], first["href"], first.get_text(strip=True)[:21]), (["button", "primary"], "../../Overall-Performance/Time-Tracker/index.html", "Open the Time Tracker"))
        self.assertEqual(len(time_page.select(".home-actions a.button.primary")), 1)
        self.assertEqual(BRANCH_ACTIONS["Overall-Performance/Time"][1], TIME_TRACKER)
        stability = BeautifulSoup(branch_body(NODES["Overall-Performance/Stability"], {}, lambda _: True), "html.parser")
        self.assertEqual(stability.select_one(".home-actions a")["href"], "../../Overall-Performance/Stability/Social-and-Relationships/index.html")
        other = BeautifulSoup(branch_body(NODES["Overall-Performance/Health"], {}, lambda _: True), "html.parser")
        self.assertIn("Mental Map", other.select_one(".home-actions a.button.primary").get_text())

    def test_built_pages_load_the_vault_and_the_locked_ones_show_nothing(self):
        site = ROOT / "LiamMs_PandasProjects"
        tracker = (site / TIME_TRACKER).read_text(encoding="utf-8")
        self.assertIn("assets/vault.js", tracker)
        self.assertIn("assets/vault-apps.js", tracker)
        work = BeautifulSoup((site / DEEP_WORK).read_text(encoding="utf-8"), "html.parser")
        slot = work.select_one("[data-vault-slot]")
        self.assertTrue((site / DEEP_WORK).parent.joinpath(slot["data-vault-src"]).resolve().is_file())
        self.assertNotRegex(work.select_one("main").get_text(" "), r"\d+\.\d h")
        overall = (site / "Overall-Performance/index.html").read_text(encoding="utf-8")
        self.assertIn('href="Time-Tracker/index.html"', overall)
        ring = json.loads((site / "assets/vault/keyring.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(ring), ["events", "kdf", "signing", "v", "wrappedKey"])


if __name__ == "__main__":
    unittest.main()
