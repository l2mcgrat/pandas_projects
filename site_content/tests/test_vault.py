"""The vault: sealing, the passphrase wrap, signed records and the repository-side check."""

from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from site_content import vault, vault_ingest
from site_content.vault_views import app_mount, locked_inline, locked_slot

PASSPHRASE = "a throwaway test passphrase"


def record(number: int, kind: str = "time.entry", key: str = "k1", op: str = "put", **data) -> dict:
    return {"id": f"{number:09d}-{number:012x}", "at": f"2031-03-0{number}T10:00:00.000Z", "dev": "test", "kind": kind, "key": key,
            "op": op, "data": data}


class VaultTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.root = Path(cls.folder.name)
        vault.init_vault(cls.root, PASSPHRASE)
        cls.key = vault.load_key(cls.root)
        cls.ring = json.loads((cls.root / vault.KEYRING).read_text(encoding="utf-8"))
        cls.public = vault.unb64(cls.ring["signing"]["public"])

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_only_the_passphrase_unwraps_the_key(self):
        from cryptography.exceptions import InvalidTag

        self.assertEqual(vault.unwrap(self.root, PASSPHRASE), self.key)
        self.assertEqual(vault.unwrap(self.root, f"  {PASSPHRASE}\n"), self.key)  # stray spaces from a phone keyboard
        with self.assertRaises(InvalidTag):
            vault.unwrap(self.root, PASSPHRASE + "!")
        text = (self.root / vault.KEYRING).read_text(encoding="utf-8")
        self.assertNotIn(vault.b64(self.key), text)
        self.assertNotIn(PASSPHRASE, text)
        self.assertFalse(vault.init_vault(self.root, "another"))  # never replaces existing keys
        self.assertEqual(vault.load_key(self.root), self.key)

    def test_a_new_passphrase_keeps_everything_sealed_readable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vault.init_vault(root)  # generated passphrase, written to the private folder
            first = (root / vault.PRIVATE / "PASSPHRASE.txt").read_text(encoding="utf-8").splitlines()[0]
            self.assertRegex(first, r"^[a-z2-9]{5}(-[a-z2-9]{5}){3}$")
            vault.seal_page(root, "finance/Example", "<p>hello</p>")
            topic = json.loads((root / vault.KEYRING).read_text(encoding="utf-8"))["events"]["topic"]
            with self.assertRaisesRegex(ValueError, "at least 12"):
                vault.rewrap(root, "short")
            vault.rewrap(root, "a much longer phrase")
            self.assertEqual(vault.unwrap(root, "a much longer phrase"), vault.load_key(root))
            self.assertEqual(vault.read_sealed(root, "finance/Example"), "<p>hello</p>")
            self.assertEqual(json.loads((root / vault.KEYRING).read_text(encoding="utf-8"))["events"]["topic"], topic)
            self.assertNotIn(first, (root / vault.PRIVATE / "PASSPHRASE.txt").read_text(encoding="utf-8"))

    def test_half_a_vault_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vault.init_vault(root, PASSPHRASE)
            (root / vault.KEYRING).unlink()
            with self.assertRaisesRegex(FileExistsError, "unreadable"):
                vault.init_vault(root, PASSPHRASE)

    def test_sealing_is_repeatable_and_bound_to_the_page_name(self):
        from cryptography.exceptions import InvalidTag

        first = vault.seal_page(self.root, "finance/Cash-Flow", "<h1>$1,234.56</h1>").read_text(encoding="utf-8")
        second = vault.seal_page(self.root, "finance/Cash-Flow", "<h1>$1,234.56</h1>").read_text(encoding="utf-8")
        self.assertEqual(first, second)  # an unchanged page leaves no diff
        self.assertNotIn("1,234", first)
        self.assertEqual(vault.sealed_names(self.root)["finance/Cash-Flow"], "finance-cash-flow.json")
        self.assertEqual(vault.read_sealed(self.root, "finance/Cash-Flow"), "<h1>$1,234.56</h1>")
        blob = json.loads(first)
        with self.assertRaises(InvalidTag):  # a sealed file cannot be passed off as another page
            vault.open_blob(self.key, blob, "page/finance/Other")
        with self.assertRaises(InvalidTag):
            vault.open_blob(bytes(32), blob, "page/finance/Cash-Flow")

    def test_signed_records_pass_the_repository_check_and_forgeries_do_not(self):
        line = vault.seal_event(self.root, record(1, minutes=90, activity="Reading"))
        text = json.dumps(line)
        self.assertEqual(vault_ingest.parse_line(text, self.public), line)
        self.assertNotIn("Reading", text)
        tampered = dict(line, ct=line["ct"][:-4] + ("AAA=" if not line["ct"].endswith("AAA=") else "BBB="))
        self.assertIsNone(vault_ingest.parse_line(json.dumps(tampered), self.public))
        self.assertIsNone(vault_ingest.parse_line(json.dumps(dict(line, extra="x")), self.public))
        self.assertIsNone(vault_ingest.parse_line(json.dumps(dict(line, id="../../etc")), self.public))
        self.assertIsNone(vault_ingest.parse_line("not json", self.public))
        self.assertIsNone(vault_ingest.parse_line(text + " " * vault_ingest.MAX_LINE, self.public))
        with tempfile.TemporaryDirectory() as tmp:  # a line signed by a different vault
            vault.init_vault(Path(tmp), PASSPHRASE)
            other = vault.seal_event(Path(tmp), record(1, minutes=5))
        self.assertIsNone(vault_ingest.parse_line(json.dumps(other), self.public))
        self.assertFalse(vault_ingest.verify(self.public, b"message", bytes(64)))
        self.assertFalse(vault_ingest.verify(b"\x04" + bytes(64), b"message", vault.unb64(line["sig"])))

    def test_ingest_appends_each_valid_line_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vault.init_vault(root, PASSPHRASE)
            lines = [json.dumps(vault.seal_event(root, record(n, key=f"k{n}", minutes=n))) for n in (2, 1)]
            logs = []
            report = vault_ingest.run(root, fetch=lambda topic: lines + ["junk", lines[0]], log=logs.append)
            self.assertEqual(report, {"added": 2, "known": 1, "rejected": 1})
            stored = (root / vault.EVENTS).read_text(encoding="utf-8")
            self.assertTrue(stored.endswith("\n"))
            self.assertEqual([json.loads(text)["id"][:9] for text in stored.splitlines()], ["000000001", "000000002"])
            again = vault_ingest.run(root, fetch=lambda topic: lines, log=logs.append)
            self.assertEqual((again["added"], again["known"]), (0, 2))
            self.assertEqual((root / vault.EVENTS).read_text(encoding="utf-8"), stored)
            dry = vault_ingest.run(root, dry_run=True, log=logs.append,
                                   fetch=lambda topic: [json.dumps(vault.seal_event(root, record(3, key="k3")))])
            self.assertEqual(dry["added"], 1)
            self.assertEqual((root / vault.EVENTS).read_text(encoding="utf-8"), stored)
            self.assertEqual(vault_ingest.run(Path(tmp) / "nowhere", fetch=lambda topic: [], log=logs.append)["added"], 0)

    def test_latest_record_wins_and_sqlite_gets_the_current_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vault.init_vault(root, PASSPHRASE)
            events = [
                record(1, "time.entry", "a", date="2031-03-01", minutes=60, bucket="Leisure & goals", activity="Book", note="first"),
                record(2, "time.entry", "a", date="2031-03-01", minutes=75, bucket="Leisure & goals", activity="Book", note="edited"),
                record(3, "time.entry", "b", date="2031-03-02", minutes=30, bucket="Maintenance", activity="Cooking"),
                record(4, "time.entry", "b", op="del"),
                record(5, "web.person", "p1", name="Example Person", group="University friends", strength=7),
                record(6, "web.note", "n1", person="p1", date="2031-03-05", strength=8, text="Called"),
            ]
            lines = [json.dumps(vault.seal_event(root, item), separators=(",", ":")) for item in events]
            (root / vault.EVENTS).write_text("\n".join(lines + ["{broken", json.dumps({"id": "x", "iv": "AAAA", "ct": "AAAA"})]) + "\n", encoding="utf-8")
            self.assertEqual(len(vault.read_events(root)), 6)
            current = vault.current_records(vault.read_events(root))
            self.assertEqual(current[("time.entry", "a")]["data"]["note"], "edited")
            self.assertNotIn(("time.entry", "b"), current)
            counts = vault.materialize(root)
            self.assertEqual(counts, {"time_entries": 1, "people": 1, "links": 0, "notes": 1, "events": 6})
            with closing(sqlite3.connect(root / vault.PRIVATE / "vault.db")) as db:
                self.assertEqual(db.execute("SELECT minutes, note FROM time_entries").fetchall(), [(75, "edited")])
                self.assertEqual(db.execute('SELECT name, "group", strength FROM people').fetchall(), [("Example Person", "University friends", 7)])

    def test_lock_markup_names_the_sealed_file_and_carries_nothing_else(self):
        slot = locked_slot("finance/Cash-Flow-and-Budgeting", 3, "Cash flow is locked", "Owner only <b>")
        self.assertIn('data-vault-slot="finance/Cash-Flow-and-Budgeting"', slot)
        self.assertIn('data-vault-src="../../../assets/vault/finance-cash-flow-and-budgeting.json"', slot)
        self.assertIn("Owner only &lt;b&gt;", slot)
        self.assertIn('data-vault-src="../assets/vault/finance-pillar.json"', locked_inline("finance/pillar", 1, "Locked"))
        self.assertIn('data-vault-app="time-tracker"', app_mount("time-tracker", "Locked", "Unlock to log time"))


if __name__ == "__main__":
    unittest.main()
