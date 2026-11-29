"""REABS cloud scheduler: exact-time queueing, no double sends, phone replies written back."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from site_content import reabs_notify as reabs
from site_content.workbench import DEFAULT_SEED, validate_workbench

EST = timezone(timedelta(hours=-5), "EST")
ROOT = Path(__file__).resolve().parents[2]


def reminder(**changes):
    item = {
        "id": "RB-04", "createdOn": "2026-11-28", "title": "Pick Up Prescription", "urgency": "High",
        "scheduleText": "10am Daily", "daysOfWeek": "Mon,Tue,Wed,Thu,Fri,Sat,Sun", "timeOfDay": "10:00",
        "phoneNumber": "N/A", "phoneSource": "na", "reasoning": "It is waiting.",
        "defaultEmail": "owner@example.org", "extraEmails": "", "smsEnabled": 1, "remindersEnabled": 1,
        "status": "active", "completedOn": None, "hoursSpent": 0.0,
    }
    item.update(changes)
    return item


def at(day, hour, minute=0):
    return datetime(2026, 11, day, hour, minute, tzinfo=EST)  # Nov 28, 2026 is a Saturday


def reply(text, when, **extra):
    return {"event": "message", "message": text, "time": int(when.timestamp()), **extra}


class ScheduleTests(unittest.TestCase):
    def test_toronto_offset_follows_the_daylight_saving_rule(self):
        for moment, hours in (
            (datetime(2026, 3, 8, 6, 59, tzinfo=timezone.utc), -5),  # 01:59 EST, second Sunday of March
            (datetime(2026, 3, 8, 7, 0, tzinfo=timezone.utc), -4),
            (datetime(2026, 11, 1, 5, 59, tzinfo=timezone.utc), -4),  # 01:59 EDT, first Sunday of November
            (datetime(2026, 11, 1, 6, 0, tzinfo=timezone.utc), -5),
            (datetime(2026, 11, 24, 15, 0, tzinfo=timezone.utc), -5),  # the day a 10:00 reminder was missed
        ):
            with self.subTest(moment=moment):
                self.assertEqual(reabs.toronto_offset(moment), timedelta(hours=hours))
        self.assertEqual(reabs.toronto_now(datetime(2026, 11, 28, 15, 0, tzinfo=timezone.utc)).hour, 10)

    def test_occurrences_cover_three_hours_ahead_and_three_hours_late(self):
        daily = reminder()
        ten = at(28, 10)
        self.assertEqual(reabs.occurrences(daily, at(28, 6, 30)), [])  # more than 3 h ahead
        self.assertEqual(reabs.occurrences(daily, at(28, 7)), [ten])
        self.assertEqual(reabs.occurrences(daily, at(28, 12, 59)), [ten])  # late run still sends it
        self.assertEqual(reabs.occurrences(daily, at(28, 13, 1)), [])
        late_night = reminder(timeOfDay="23:00")
        self.assertEqual(reabs.occurrences(late_night, at(29, 0, 30)), [at(28, 23)])  # across midnight

    def test_days_start_date_and_status_are_respected(self):
        self.assertEqual(reabs.occurrences(reminder(daysOfWeek="Mon,Thu", timeOfDay="08:00"), at(28, 7)), [])
        self.assertEqual(reabs.occurrences(reminder(daysOfWeek="Mon,Thu", timeOfDay="08:00"), at(30, 7)), [at(30, 8)])
        later = reminder(id="RB-05", timeOfDay="18:00", startOn="2026-12-02")
        self.assertEqual(reabs.occurrences(later, datetime(2026, 12, 1, 17, tzinfo=EST)), [])
        self.assertEqual(reabs.occurrences(later, datetime(2026, 12, 2, 16, tzinfo=EST)),
                         [datetime(2026, 12, 2, 18, tzinfo=EST)])
        for off in ({"status": "completed"}, {"status": "muted"}, {"remindersEnabled": 0}, {"timeOfDay": "25:00"}):
            self.assertEqual(reabs.occurrences(reminder(**off), at(28, 9)), [])


class RunTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.path = self.root / reabs.WORKBENCH_JSON
        self.path.parent.mkdir(parents=True)
        self.sent = []

    def write(self, *items):
        self.path.write_text(json.dumps({"reabsReminders": list(items)}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def run_at(self, now, fetch=lambda topic, scheduled=False: [], **options):
        options.setdefault("email", True)
        return reabs.run(self.root, now=now, fetch=fetch, send=self.sent.append, log=lambda line: None, **options)

    def test_a_future_occurrence_is_queued_for_its_exact_time_once(self):
        self.write(reminder())
        report = self.run_at(at(28, 8))
        (push,) = self.sent  # the email copy waits: ntfy cannot delay an email
        self.assertEqual(len(report["queued"]), 1)
        self.assertEqual((push["topic"], push["priority"], push["delay"]), (reabs.PUSH_TOPIC, 5, str(int(at(28, 10).timestamp()))))
        self.assertEqual([action["body"] for action in push["actions"]], ["DONE RB-04 0.5h", "DONE RB-04 1.0h", "OFF RB-04"])

        def queued(topic, scheduled=False):
            return [m for m in self.sent if m["topic"] == topic] if scheduled else []

        # The next hourly run sees the push waiting on ntfy and sends nothing.
        again = self.run_at(at(28, 9), fetch=queued)
        self.assertEqual((len(self.sent), again["queued"], len(again["already"])), (1, [], 1))
        # The first run after 10:00 sends the email copy, undelayed, and the push is not repeated.
        due = self.run_at(at(28, 10, 7), fetch=queued)
        email = self.sent[1]
        self.assertEqual((len(self.sent), len(due["queued"]), len(due["already"])), (2, 1, 1))
        self.assertEqual((email["topic"], email["email"], "delay" in email), (reabs.EMAIL_TOPIC, "owner@example.org", False))
        last = self.run_at(at(28, 11, 7), fetch=queued)
        self.assertEqual((len(self.sent), last["queued"], len(last["already"])), (2, [], 2))
        self.assertEqual(reabs.slots_seen([push]), {"RB-04@20261128T1000"})

    def test_without_a_token_email_is_skipped_and_reported(self):
        self.write(reminder())
        lines = []
        report = reabs.run(self.root, now=at(28, 10, 7), email=False, fetch=lambda topic, scheduled=False: [],
                           send=self.sent.append, log=lines.append)
        self.assertEqual([m["topic"] for m in self.sent], [reabs.PUSH_TOPIC])
        self.assertEqual((len(report["skipped"]), report["failed"]), (1, []))
        self.assertTrue(any("NTFY_TOKEN" in line for line in lines))
        message = reabs.push_message(reminder(), at(28, 10), at(28, 10))
        self.assertNotIn("Authorization", reabs.build_request(message).headers)
        self.assertEqual(reabs.build_request(message, "tk_example").get_header("Authorization"), "Bearer tk_example")

    def test_a_missed_occurrence_is_sent_at_once_and_muted_channels_are_skipped(self):
        self.write(reminder(smsEnabled=0, extraEmails="second@example.org, owner@example.org"))
        self.run_at(at(28, 11, 30))
        self.assertEqual([m["email"] for m in self.sent], ["owner@example.org", "second@example.org"])
        self.assertTrue(all("delay" not in m and m["topic"] == reabs.EMAIL_TOPIC for m in self.sent))

    def test_unknown_queue_state_waits_while_there_is_time_but_never_drops_a_due_reminder(self):
        self.write(reminder())

        def offline(topic, scheduled=False):
            raise OSError("ntfy unreachable")

        early = self.run_at(at(28, 8), fetch=offline)
        self.assertEqual((self.sent, len(early["failed"])), ([], 1))  # the push is retried by the next run
        self.run_at(at(28, 10, 20), fetch=offline)
        self.assertEqual(len(self.sent), 2)  # already late: a possible duplicate beats a miss

    def test_dry_run_and_force(self):
        self.write(reminder(), reminder(id="RB-06", status="muted"))
        before = self.path.read_text(encoding="utf-8")
        report = self.run_at(at(28, 8), dry_run=True,
                             fetch=lambda topic, scheduled=False: [reply("DONE RB-04 2h", at(28, 7))])
        self.assertEqual((self.sent, self.path.read_text(encoding="utf-8")), ([], before))
        self.assertEqual(report["replies"], ["RB-04 completed (2 h)"])
        self.run_at(at(28, 3), force=True)
        self.assertEqual({m["topic"] for m in self.sent}, {reabs.PUSH_TOPIC, reabs.EMAIL_TOPIC})
        self.assertTrue(all("RB-04" in m["title"] and "delay" not in m for m in self.sent))

    def test_a_done_reply_is_written_back_and_stops_the_reminder(self):
        self.write(reminder(), reminder(id="RB-01", timeOfDay="09:30"))

        def history(topic, scheduled=False):
            return [] if scheduled or topic != reabs.PUSH_TOPIC else [reply("DONE RB-04 0.5h", at(28, 8, 45))]

        report = self.run_at(at(28, 9), fetch=history)
        self.assertEqual(report["replies"], ["RB-04 completed (0.5 h)"])
        self.assertEqual({m["title"].split(":")[0] for m in self.sent}, {"REABS RB-01"})  # only RB-01's push; RB-04 is done
        text = self.path.read_text(encoding="utf-8")
        saved = json.loads(text)
        self.assertEqual(text, json.dumps(saved, indent=2, ensure_ascii=False) + "\n")  # same layout as the build
        done = saved["reabsReminders"][0]
        self.assertEqual((done["status"], done["remindersEnabled"], done["hoursSpent"], done["completedOn"]),
                         ("completed", 0, 0.5, "2026-11-28"))
        self.assertEqual(done["updatedAt"], "2026-11-28T13:45:00Z")


class ReplyTests(unittest.TestCase):
    def test_commands_apply_in_order_and_only_once(self):
        items = [reminder(id="RB-01"), reminder(id="RB-02"), reminder(id="RB-03")]
        history = [
            reply("OFF RB-02", at(28, 9)),
            reply("done rb-1 1.5 hrs", at(28, 9, 5)),
            reply("HOURS RB-01 99", at(28, 9, 10)),
            reply("ON RB-02", at(28, 9, 15)),
            reply("DONE RB-03", at(28, 9, 20)),
        ]
        self.assertEqual(reabs.apply_replies(items, history), [
            "RB-02 muted", "RB-01 completed (1.5 h)", "RB-01 hours set to 24", "RB-02 switched back on", "RB-03 completed (1 h)"])
        self.assertEqual([(i["status"], i["remindersEnabled"], i["hoursSpent"]) for i in items],
                         [("completed", 0, 24.0), ("active", 1, 0.0), ("completed", 0, 1.0)])
        self.assertEqual(reabs.apply_replies(items, history), [])  # the same ntfy history, read again an hour later

    def test_only_exact_commands_for_known_reminders_count(self):
        item = reminder(updatedAt="2026-11-28T14:00:00Z")  # edited by hand at 09:00 EST
        ignored = [
            reply('[REABS HIGH] RB-04: Pick Up Prescription\nReply "DONE RB-04 1h" or tap a button below:', at(28, 10),
                  title="REABS RB-04: Pick Up Prescription"),  # the scheduler's own notification
            reply("1", at(28, 10)), reply("DONE", at(28, 10)), reply("DONE RB-99 1h", at(28, 10)),
            reply('{"app":"liam_reabs_state_v1","list":[]}', at(28, 10)),
            reply("DONE RB-04 1h", at(28, 8, 59)),  # older than the manual edit
            {"event": "open", "time": int(at(28, 10).timestamp())},
        ]
        self.assertEqual(reabs.apply_replies([item], ignored), [])
        self.assertEqual(item["status"], "active")
        self.assertEqual(reabs.apply_replies([item], [reply("DONE RB-04 1h", at(28, 10, 30))]), ["RB-04 completed (1 h)"])


class CanonicalFileTests(unittest.TestCase):
    def test_every_stored_reminder_can_be_scheduled(self):
        stored = json.loads((ROOT / reabs.WORKBENCH_JSON).read_text(encoding="utf-8"))["reabsReminders"]
        self.assertTrue(stored)
        for item in stored:
            if reabs.is_armed(item):
                first = datetime.fromisoformat(item.get("startOn") or "2026-12-07").replace(tzinfo=EST)
                week = [first + timedelta(days=day, hours=hour) for day in range(7) for hour in range(0, 24, 3)]
                with self.subTest(reminder=item["id"]):
                    self.assertTrue(any(reabs.occurrences(item, now) for now in week))

    def test_an_unreadable_schedule_stops_the_build(self):
        for field, value, message in (("timeOfDay", "10am", "timeOfDay"), ("daysOfWeek", "Monday", "daysOfWeek"),
                                      ("timeOfDay", "24:00", "timeOfDay")):
            broken = {**DEFAULT_SEED, "reabsReminders": [{**DEFAULT_SEED["reabsReminders"][0], field: value}]}
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, message):
                validate_workbench(broken)
        with self.assertRaises(ValueError):
            validate_workbench({**DEFAULT_SEED, "reabsReminders": [{**DEFAULT_SEED["reabsReminders"][0], "startOn": "Dec 2"}]})


if __name__ == "__main__":
    unittest.main()
