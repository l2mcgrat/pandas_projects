"""Finances: the private import, the public summary and the six dashboards.

Every transaction here is invented. The real exports never enter the repository, and
one test checks that git cannot see the folder they live in.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from bs4 import BeautifulSoup

from site_content import tax_estimate, vault
from site_content.finance_views import FINANCE_PAGES, sealed_finance_pages
from site_content.finances import (LEGACY_PUBLIC_SUMMARY, PRIVATE_DIR, SPEND_GROUPS, SUMMARY_PATH, assert_public, build_summary, finance_score,
                                   import_private, load_finance_summary, merge_exports, parse_credit_report, read_export, _compile)

ROOT = Path(__file__).resolve().parents[2]

CARD = """Date;"card Number";Description;Category;Debit;Credit
2031-03-25;************9042;Zorblax Vapes 123;Shopping;40.00;0
2031-03-18;************9042;Payment received thank you!;Credit card payment;0;500.00
2031-03-15;************9042;Mastercard interest;Fees;25.50;0
2031-03-10;************9042;Quixotic Grocer;Groceries;120.25;0
2031-03-09;************9042;Quixotic Grocer;Groceries;0;20.25
2031-03-05;************9042;Nebulon Code Host;Internet hosting;30.00;0
2031-02-27;************9042;Quixotic Grocer;Groceries;80.00;0
2031-02-13;************9042;Overlimit fee;Fees;29.00;0
"""
CHEQUING = """Date;Description;Category;Debit;Credit;Balance
2031-03-25;Brightwater Brokerage;Investments;300.00;0;2235.00
2031-03-21;INTERAC e-Transfer;Mortgage & rent;900.00;0;2535.00
2031-03-19;Skyline Assurance;Car payment;0;4000.00;3435.00
2031-03-18;Mastercard payment;Credit card payment;500.00;0;-565.00
2031-03-14;Fixed monthly fees;Fees;0;0;-65.00
2031-03-14;Personal loan payment;Transfer;200.00;0;-65.00
2031-03-07;Acme Robotics;Auto & transport;0;1500.00;135.00
2031-03-02;INTERAC e-Transfer;Mortgage & rent;1000.00;0;-1365.00
2031-02-27;Acme Robotics;Auto & transport;0;1500.00;-365.00
"""
RULES = {
    "card": [{"match": "VAPES", "group": "Shopping & Personal", "detail": "Vape & nicotine"},
             {"match": "NEBULON", "group": "AI & Developer Tools", "detail": "Nebulon", "public": "AI coding assistant"}],
    "chequing": [{"match": "^ACME ROBOTICS$", "side": "credit", "kind": "income", "group": "Employment Pay", "detail": "Pay"}],
    "creditors": [{"match": "FIRST GALACTIC M C", "label": "Credit card", "role": "card"},
                  {"match": "ORBIT AUTO", "label": "Vehicle loan", "role": "vehicle"}],
}
NOTES = {"rows": [
    {"account": "chequing", "date": "2031-03-19", "amount": 4000.00, "side": "credit", "kind": "income",
     "group": "Insurance Settlement", "oneOff": True, "note": "Skyline paid out"},
    {"account": "chequing", "date": "2031-03-21", "amount": 900.00, "side": "debit", "kind": "expense",
     "group": "Family Repayment", "oneOff": True, "note": "Paid back a relative"},
]}
FACTS = {
    "payStub": {"payDate": "2031-11-28", "frequency": "weekly", "regularHours": 40.0, "regularRate": 50.0, "regularPay": 2000.0,
                "overtimeHours": 2.0, "overtimeRate": 75.0, "overtimePay": 150.0, "gross": 2150.0,
                "taxes": [{"label": "Income tax (one line)", "amount": 400.0}, {"label": "CPP", "amount": 123.9}, {"label": "EI", "amount": 35.05}],
                "otherDeductions": [{"label": "Cafeteria", "amount": 91.05}], "net": 1500.0},
    "taxSlips": [{"year": 2029, "employmentIncome": 90000.0, "incomeTaxDeducted": 18000.0, "cpp": 4000.0, "ei": 1000.0,
                  "pensionContributions": 2500.0, "pensionAdjustment": 8000.0}],
    "goals": [{"id": "tfsa", "title": "First savings goal", "target": 5000.0, "current": 1250.0, "unit": "CAD", "status": "Started",
               "due": "", "linkedReminder": ""}],
    "milestones": [{"when": "2031-04", "title": "Open the account", "done": False}],
    "holdings": [{"label": "Index fund", "account": "Non-registered", "cost": 300.0, "value": 330.0,
                  "valuedOn": "2031-03-26", "valueSource": "Owner's estimate", "paysDistribution": False}],
    "privateNotes": ["Never published: Zorblax"],
}
REPORT = """Credit Report Request Date 2031/03/26
Credit Score as of 2031/03/26
701
Accounts - Revolving
FIRST GALACTIC M C
Overview
***042 800-555-
0100 $2,000 650ON00001 R1 Revolving - Paid as agreed
Balance $1,000 Opened 2025/01/15
Credit Limit $2,000 Last
Reported 2031/03/01
Payment Due $50 Last Payment 2031/02/20
Payment History
03/2031 $1,000 $2,000 $1,400 $0 $50
02/2031 N/A
01/2031 $1,400 $2,000 $1,400 $0 $50
Accounts - Installment
ORBIT AUTO
Overview
Balance $9,000 Opened 2030/12/10
Credit Limit Last
Reported 2031/02/28
Payment History
02/2031 $9,000 N/A $10,000 $0 $300
01/2031 $9,500 N/A $10,000 $0 $300
Inquiries
2031/01/02 000AA00000 SOMEONE ELSE 800-555-0199 No
"""
SECRETS = ("ZORBLAX", "QUIXOTIC", "NEBULON", "ACME", "SKYLINE", "BRIGHTWATER", "9042", "RELATIVE", "PAID OUT")


def _exports(folder: Path, card: str = CARD, chequing: str = CHEQUING) -> tuple[list, list]:
    (folder / "card.csv").write_text(card, encoding="utf-8")
    (folder / "chequing.csv").write_text(chequing, encoding="utf-8")
    return merge_exports([read_export(folder / "card.csv")]), merge_exports([read_export(folder / "chequing.csv")])


class FinanceImportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.card, cls.chequing = _exports(Path(cls.tmp.name))
        cls.summary, cls.detail = build_summary(cls.card, cls.chequing, RULES, NOTES, FACTS, REPORT, "2031-03-26")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_month_reconciles_and_separates_one_offs(self):
        flow = self.summary["cashFlow"][-1]
        self.assertEqual((flow["month"], flow["through"], flow["complete"]), ("2031-03", "2031-03-25", False))
        self.assertEqual((flow["chequingOpening"], flow["chequingClosing"]), (-365.0, 2235.0))
        # In: pay 1500 + settlement 4000. Out: rent 1000 + repayment 900 + loan 200 + card charges 40 + 25.50 + 100 + 30.
        self.assertEqual((flow["inflowTotal"], flow["outflowTotal"], flow["net"]), (5500.0, 2295.5, 3204.5))
        self.assertEqual((flow["coreInflow"], flow["coreOutflow"], flow["coreNet"]), (1500.0, 1395.5, 104.5))
        went = flow["whereItWent"]
        self.assertEqual(went, {"cardPaydown": 304.5, "chequingChange": 2600.0, "invested": 300.0, "paymentsInTransit": 0.0})
        self.assertAlmostEqual(sum(went.values()), flow["net"], places=2)
        groups = {row["group"]: row for row in flow["outflows"]}
        self.assertEqual(groups["Groceries"]["amount"], 100.0)  # a refund nets against the purchase
        self.assertEqual(groups["Personal Loan Payment"]["amount"], 200.0)
        self.assertTrue(groups["Family Repayment"]["oneOff"])
        self.assertFalse(groups["Housing"]["oneOff"])
        self.assertEqual(flow["debtPayments"], 225.5)
        self.assertEqual(flow["payDeposits"], [{"date": "2031-03-07", "amount": 1500.0, "bonus": False}])
        self.assertEqual((flow["bonus"], flow["coreNetWithoutBonus"]), (0.0, 104.5))

    def test_a_bonus_is_core_income_and_is_reported_on_its_own(self):
        bonus = {"account": "chequing", "date": "2031-03-07", "amount": 1500.00, "side": "credit", "kind": "income",
                 "group": "Bonus Pay", "oneOff": False, "note": "Twice a year"}
        summary, _ = build_summary(self.card, self.chequing, RULES, {"rows": NOTES["rows"] + [bonus]}, FACTS)
        flow = summary["cashFlow"][-1]
        self.assertEqual([row["group"] for row in flow["inflows"]], ["Bonus Pay", "Insurance Settlement"])
        self.assertEqual((flow["coreNet"], flow["bonus"], flow["coreNetWithoutBonus"]), (104.5, 1500.0, -1395.5))
        self.assertEqual(flow["payDeposits"], [{"date": "2031-03-07", "amount": 1500.0, "bonus": True}])

    def test_card_months_and_tools(self):
        months = {m["month"]: m for m in self.summary["cardMonths"]}
        self.assertEqual((months["2031-02"]["purchases"], months["2031-02"]["fees"], months["2031-02"]["complete"]), (80.0, 29.0, False))
        march = months["2031-03"]
        self.assertEqual((march["purchases"], march["interest"], march["fees"], march["payments"], march["netChange"]),
                         (170.0, 25.5, 0.0, 500.0, -304.5))
        self.assertEqual(self.summary["aiTools"]["items"], [{"label": "AI coding assistant", "amount": 30.0}])
        self.assertEqual(self.summary["cardWindow"]["interest"] + self.summary["cardWindow"]["fees"], 54.5)

    def test_credit_report_is_read_and_card_estimate_follows_transactions(self):
        credit = self.summary["credit"]
        self.assertEqual((credit["asOf"], credit["score"], credit["band"]), ("2031-03-26", 701, "Good"))
        card, loan = credit["accounts"]
        self.assertEqual((card["label"], card["type"], card["balance"], card["limit"], card["opened"], card["reported"], card["payment"]),
                         ("Credit card", "revolving", 1000, 2000, "2025-01", "2031-03-01", 50))
        self.assertEqual(card["history"][1], {"month": "2031-02", "balance": None})
        self.assertEqual((loan["label"], loan["type"], loan["balance"], loan["limit"]), ("Vehicle loan", "installment", 9000, None))
        # February: the card did not report, so January's 1,400 is carried. March: the loan is carried.
        self.assertEqual(credit["debtHistory"], [
            {"month": "2031-01", "total": 10900, "carriedAccounts": 0},
            {"month": "2031-02", "total": 10400, "carriedAccounts": 1},
            {"month": "2031-03", "total": 10000, "carriedAccounts": 1},
        ])
        # Reported 1,000 on Mar 1, then every later card row: +30 +100 +25.50 +40 -500.
        self.assertEqual(credit["cardEstimate"], {"asOf": "2031-03-25", "reportedOn": "2031-03-01", "balance": 695.5, "limit": 2000})
        self.assertNotIn("SOMEONE ELSE", json.dumps(credit))

    def test_summary_carries_no_bank_text(self):
        blob = json.dumps(self.summary).upper()
        for secret in SECRETS:
            self.assertNotIn(secret, blob)
        assert_public(self.summary, self.card + self.chequing)
        self.assertNotIn("privateNotes", self.summary)
        pages = json.dumps(sealed_finance_pages(self.summary)).upper()
        for secret in SECRETS:
            self.assertNotIn(secret, pages)

    def test_assert_public_rejects_leaks(self):
        leaked = json.loads(json.dumps(self.summary))
        leaked["cashFlow"][-1]["outflows"][0]["group"] = "Zorblax Vapes"
        with self.assertRaisesRegex(ValueError, "unexpected text"):
            assert_public(leaked)
        repeated = json.loads(json.dumps(self.summary))
        repeated["goals"][0]["title"] = "Spend less at Quixotic Grocer"
        with self.assertRaisesRegex(ValueError, "repeats a bank description"):
            assert_public(repeated, self.card)
        digits = json.loads(json.dumps(self.summary))
        digits["goals"][0]["status"] = "Card ending 9042 paid"
        with self.assertRaisesRegex(ValueError, "card digits"):
            assert_public(digits, self.card)

    def test_bad_inputs_fail_with_a_reason(self):
        folder = Path(self.tmp.name)
        with self.assertRaisesRegex(ValueError, "chequing 2031-03-21: the balance does not equal the previous balance"):
            card, chequing = _exports(folder, chequing=CHEQUING.replace(";2535.00", ";2536.00"))
            build_summary(card, chequing, RULES, NOTES, FACTS)
        (folder / "other.csv").write_text("Date;Amount\n2031-01-01;5\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not a card or chequing export"):
            read_export(folder / "other.csv")
        (folder / "bad.csv").write_text(CARD.replace("40.00;0", "forty;0"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "line 2: amount is not a number"):
            read_export(folder / "bad.csv")
        with self.assertRaisesRegex(ValueError, "match no transaction"):
            build_summary(self.card, self.chequing, RULES, {"rows": [dict(NOTES["rows"][0], amount=4000.01)]}, FACTS)
        with self.assertRaisesRegex(ValueError, "not one of the public groups"):
            build_summary(self.card, self.chequing, {"card": [{"match": "X", "group": "Vape shops"}]}, {}, FACTS)
        with self.assertRaisesRegex(ValueError, "has no label"):
            parse_credit_report(REPORT.replace("ORBIT AUTO", "UNKNOWN LENDER"), _compile(RULES)["creditors"])
        with self.assertRaisesRegex(ValueError, "layout may have changed"):
            parse_credit_report("nothing useful", [])

    def test_overlapping_exports_do_not_double_count(self):
        folder = Path(self.tmp.name)
        older = "\n".join(CARD.splitlines()[:1] + CARD.splitlines()[5:]) + "\n"  # rows up to Mar 9 only
        (folder / "older.csv").write_text(older, encoding="utf-8")
        merged = merge_exports([read_export(folder / "older.csv"), read_export(folder / "card.csv")])
        self.assertEqual(len(merged), len(self.card))
        self.assertEqual([row["date"] for row in merged], sorted(row["date"] for row in merged))

    def test_import_leaves_only_ciphertext_outside_the_private_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            private = root / PRIVATE_DIR
            (private / "bank").mkdir(parents=True)
            (private / "bank" / "card.csv").write_text(CARD, encoding="utf-8")
            (private / "bank" / "chequing.csv").write_text(CHEQUING, encoding="utf-8")
            for name, data in (("rules.json", RULES), ("annotations.json", NOTES), ("facts.json", FACTS)):
                (private / name).write_text(json.dumps(data), encoding="utf-8")
            (root / LEGACY_PUBLIC_SUMMARY).write_text("{}", encoding="utf-8")  # as left by the build before the vault
            vault.init_vault(root, "a throwaway test passphrase")
            summary = import_private(root, "2031-03-26")
            self.assertIsNone(summary["credit"])
            self.assertEqual(load_finance_summary(root), summary)
            self.assertFalse((root / LEGACY_PUBLIC_SUMMARY).exists())
            hidden = (private, root / vault.PRIVATE)
            outside = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and not any(h in p.parents for h in hidden))
            self.assertEqual(outside, ["records/vault/keyring.json"] + sorted(
                f"records/vault/sealed/finance-{slug.lower()}.json" for slug in list(FINANCE_PAGES) + ["pillar"]))
            # Nothing readable outside: no amount, no label, no heading.
            public = "".join((root / path).read_text(encoding="utf-8") for path in outside)
            for readable in ("5500", "5,500", "Groceries", "Money in", "First savings goal", "Zorblax"):
                self.assertNotIn(readable, public)
            page = vault.read_sealed(root, "finance/Cash-Flow-and-Budgeting")
            self.assertIn("$5,500.00", page)
            self.assertEqual(vault.unwrap(root, "a throwaway test passphrase"), vault.load_key(root))
            self.assertIn("Zorblax", (private / "report.html").read_text(encoding="utf-8"))
            self.assertIsNone(load_finance_summary(root / "nowhere"))

    def test_score_is_the_mean_of_bounded_parts(self):
        score = finance_score(self.summary)
        self.assertEqual([p["name"].split(" (")[0] for p in score["parts"]],
                         ["Core cash-flow margin", "Card interest and fees", "Card utilisation", "Credit score", "Savings goal progress"])
        for part in score["parts"]:
            self.assertTrue(0 <= part["points"] <= 100)
        self.assertEqual(score["score"], round(sum(p["points"] for p in score["parts"]) / 5))
        self.assertEqual(score["parts"][4]["points"], 25.0)
        self.assertIsNone(finance_score(None))


class FinancePagesTest(unittest.TestCase):
    """The six pages, rendered from the invented summary."""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            card, chequing = _exports(Path(tmp))
        cls.summary, _ = build_summary(card, chequing, RULES, NOTES, FACTS, REPORT, "2031-03-26")

    def test_six_pages_render_as_fragments(self):
        pages = sealed_finance_pages(self.summary)
        self.assertEqual(sorted(pages), sorted([f"finance/{slug}" for slug in FINANCE_PAGES] + ["finance/pillar"]))
        for slug in FINANCE_PAGES:
            with self.subTest(page=slug):
                html = pages[f"finance/{slug}"]
                self.assertNotIn("<main", html)
                self.assertNotIn("download", html)
                soup = BeautifulSoup(html, "html.parser")
                ids = [tag["id"] for tag in soup.find_all(id=True)]
                self.assertEqual(len(ids), len(set(ids)))
                charts = soup.select("svg.sports-chart")
                self.assertTrue(charts)
                for svg in charts:
                    self.assertRegex(svg["viewbox"], r"^0 0 900 \d+$")
                    self.assertTrue(svg.find_all(["rect", "path"]))
                    for ref in svg["aria-labelledby"].split():
                        self.assertIn(ref, ids)
                    self.assertNotRegex(str(svg), r'(?:width|height|x|y)="-')
                self.assertTrue(soup.select("table caption"))
                self.assertFalse(re.search(r"\b(?:nan|inf|None)\b", soup.get_text(" ")))
                self.assertEqual(len(soup.select("nav.finance-nav a")), 6)
                self.assertEqual(len(soup.select('nav.finance-nav a[aria-current="page"]')), 1)

    def test_income_and_tax_pages_use_the_stub_the_slip_and_the_holding(self):
        pages = sealed_finance_pages(self.summary)
        income = BeautifulSoup(pages["finance/Income-and-Compensation"], "html.parser").get_text(" ")
        self.assertIn("2029 · Employment income (box 14)", income)
        self.assertIn("$90,000.00", income)
        tax = BeautifulSoup(pages["finance/Tax-and-Cost-Optimization"], "html.parser")
        formula = tax_estimate.pay_period(2150.0, 123.9, 35.05)
        self.assertIn(f"${formula['federal']:,.2f} federal", tax.get_text(" "))
        # Full EI on a Nov 28 pay: the year tops out at the EI ceiling plus four more pays.
        self.assertIn(f"${68900 + 4 * 2150:,.0f}", tax.select_one("#finance-tax-year-table").get_text(" "))
        self.assertEqual(len(tax.select("#finance-overtime-table tbody tr")), 3)
        investing = BeautifulSoup(pages["finance/Investing-and-Portfolio"], "html.parser").get_text(" ")
        self.assertIn("$330.00", investing)
        self.assertIn("+10.0%", investing)
        self.assertIn("pts", pages["finance/pillar"])


class TaxEstimateTest(unittest.TestCase):
    def test_published_worked_examples(self):
        ontario = tax_estimate.PARAMETERS[2026]["ontario"]
        basic = tax_estimate._bracket_tax(125_000, ontario["brackets"]) - 0.0505 * ontario["basicPersonal"]
        self.assertAlmostEqual(basic, 8918.05, places=2)
        self.assertAlmostEqual(sum(rate * max(0, basic - floor) for floor, rate in ontario["surtax"]), 1149.95, places=2)
        self.assertEqual([tax_estimate.health_premium(x) for x in (20_000, 45_000, 48_300, 80_000, 250_000)], [0.0, 450, 525.0, 750, 900])

    def test_a_year_adds_up_and_ceilings_hold(self):
        high = tax_estimate.annual(200_000)
        self.assertEqual((high["cpp"], high["ei"]), (4646.45, 1123.07))
        for income in (30_000, 78_000, 120_000):
            year = tax_estimate.annual(income)
            self.assertAlmostEqual(year["federal"] + year["ontario"], year["incomeTax"], places=2)
            self.assertAlmostEqual(year["income"] - year["incomeTax"] - year["cpp"] - year["ei"], year["net"], places=2)
        self.assertEqual(tax_estimate.annual(10_000)["incomeTax"], 0.0)
        self.assertLess(tax_estimate.marginal_rates(78_000)["incomeTax"], tax_estimate.marginal_rates(121_000)["incomeTax"])
        # Above every ceiling the next dollar bears income tax only.
        rates = tax_estimate.marginal_rates(121_000)
        self.assertEqual(rates["incomeTax"], rates["allDeductions"])

    def test_one_pay_is_taxed_as_if_the_year_repeated_it(self):
        week = tax_estimate.pay_period(2324.86, 134.40, 37.90)
        self.assertAlmostEqual(week["federal"] + week["ontario"], week["total"], places=2)
        self.assertAlmostEqual(week["annualTaxable"], 52 * (2324.86 - 134.40 / 5.95), places=1)
        self.assertGreater(week["total"] * 52, tax_estimate.annual(78_000)["incomeTax"])


class LockedFinanceTest(unittest.TestCase):
    """What the repository and the built site hold."""

    def test_private_folders_are_ignored_and_untracked(self):
        for folder in (PRIVATE_DIR, vault.PRIVATE):
            ignored = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", f"{folder.as_posix()}/anything.json"])
            self.assertEqual(ignored.returncode, 0, f"{folder.as_posix()}/ must stay in .gitignore")
            tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", folder.as_posix()], capture_output=True, text=True)
            self.assertEqual(tracked.stdout.strip(), "", f"nothing under {folder.as_posix()}/ may be committed")

    def test_no_readable_finance_file_is_tracked_or_built(self):
        tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "records/finances", "LiamMs_PandasProjects/assets/data"],
                                 capture_output=True, text=True).stdout.split()
        # A file deleted but not yet committed is still listed by git; what matters is that none is left on disk.
        self.assertEqual([path for path in tracked if "finance" in path.lower() and (ROOT / path).exists()], [])
        self.assertFalse((ROOT / LEGACY_PUBLIC_SUMMARY).exists())
        site = ROOT / "LiamMs_PandasProjects"
        self.assertEqual(sorted(path.name for path in (site / "assets/data").glob("finance*")), [])

    def test_sealed_files_are_ciphertext_and_the_keyring_holds_no_key(self):
        names = vault.sealed_names(ROOT)
        for slug in FINANCE_PAGES:
            self.assertIn(f"finance/{slug}", names)
        for file_name in names.values():
            blob = json.loads((ROOT / vault.SEALED / file_name).read_text(encoding="utf-8"))
            self.assertEqual(sorted(blob), ["ct", "iv", "name", "v"])
            self.assertNotRegex(vault.unb64(blob["ct"]).decode("latin-1"), r"Money in|Groceries|sports-chart")
        ring = json.loads((ROOT / vault.KEYRING).read_text(encoding="utf-8"))
        self.assertEqual(sorted(ring), ["events", "kdf", "signing", "v", "wrappedKey"])
        self.assertGreaterEqual(ring["kdf"]["iterations"], 600_000)
        key = vault.load_key(ROOT)
        if key is None:
            self.skipTest("the vault key is not on this computer")
        self.assertNotIn(vault.b64(key), (ROOT / vault.KEYRING).read_text(encoding="utf-8"))
        page = vault.read_sealed(ROOT, "finance/Cash-Flow-and-Budgeting")
        self.assertIn("sports-chart", page)

    def test_built_pages_show_a_lock_and_no_figures(self):
        site = ROOT / "LiamMs_PandasProjects"
        for slug in FINANCE_PAGES:
            html = (site / "Overall-Performance/Finances" / slug / "index.html").read_text(encoding="utf-8")
            soup = BeautifulSoup(html, "html.parser")
            slot = soup.select_one("[data-vault-slot]")
            self.assertEqual(slot["data-vault-slot"], f"finance/{slug}")
            self.assertTrue((site / "Overall-Performance/Finances" / slug / slot["data-vault-src"]).resolve().is_file())
            self.assertEqual(soup.select("svg.sports-chart, .sports-metric, table"), [])
            self.assertNotRegex(soup.select_one("main").get_text(" "), r"\$\s?\d")
            self.assertIn("assets/vault.js", html)

    def test_overall_performance_keeps_finances_out_of_public_numbers(self):
        from site_content.athletics import load_athletics
        from site_content.coin_flip import load_coin_flip
        from site_content.health import load_health
        from site_content.performance_views import load_human_performance, overall_performance_body, performance_rows
        from site_content.workbench import load_workbench

        perf = load_human_performance(ROOT, load_athletics(ROOT), load_health(ROOT), load_coin_flip(ROOT), load_workbench(ROOT),
                                      finance_locked=True)
        self.assertIsNone(perf["pillars"][0]["score"])
        self.assertEqual(perf["scoredPillars"], 5)
        soup = BeautifulSoup(overall_performance_body(perf, {}), "html.parser")
        card = soup.select_one('.op-pillar-card[data-op-pillar="finances"]')
        self.assertIn("Locked", card.get_text())
        self.assertEqual(card.select_one("[data-vault-slot]")["data-vault-slot"], "finance/pillar")
        self.assertNotRegex(card.get_text(" "), r"\$\s?\d|credit score \d")
        states = {row["atlasPath"]: row["dataState"] for row in performance_rows(perf)["overall-performance-blueprint"]}
        self.assertEqual({states[path] for path in states if "/Finances/" in path}, {"Locked Dashboard"})
        built = (ROOT / "LiamMs_PandasProjects/assets/data/overall-performance.json").read_text(encoding="utf-8")
        self.assertNotRegex(built, r"core cash flow|reported debt|credit score \d")


if __name__ == "__main__":
    unittest.main()
