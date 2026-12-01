"""Private bank exports -> one sanitized summary for the Finances pillar.

Raw files stay in records/finances/private/, which git ignores:

    bank/*.csv         card and chequing exports, as downloaded
    credit/*.pdf       credit reports (text is extracted with pypdf)
    rules.json         merchant -> group rules, and creditor -> label rules
    annotations.json   labels for single one-off rows
    facts.json         pay stub, goals, milestones and holdings, as the owner wrote them

`python -m site_content.finances` reads them and writes: a private summary and report beside
the raw files, and the six Finances pages, rendered and encrypted, into records/vault/sealed/.
The site build copies that ciphertext, so neither the repository nor the site holds a
readable number. The summary still uses only the fixed labels below and nothing a bank wrote.
"""

from __future__ import annotations

import argparse
import calendar
import csv
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from html import escape
import json
from pathlib import Path
import re
from typing import Any, Iterable

__all__ = [
    "PRIVATE_DIR", "SUMMARY_PATH", "SPEND_GROUPS", "INCOME_GROUPS", "TRANSFER_GROUPS", "OWNER_TEXT_KEYS",
    "assert_public", "build_summary", "finance_score", "import_private", "load_finance_summary",
    "merge_exports", "parse_credit_report", "read_export",
]

PRIVATE_DIR = Path("records/finances/private")
# The summary holds dollar totals, so it stays in the private folder. The site gets the six
# pages rendered from it, encrypted (see site_content/vault.py).
SUMMARY_PATH = PRIVATE_DIR / "finance_summary.json"
LEGACY_PUBLIC_SUMMARY = Path("records/finances/finance_summary.json")

SPEND_GROUPS = (
    "Housing", "Groceries", "Dining & Coffee", "Fuel & Convenience", "Vehicle & Transport", "Insurance",
    "Phone & Internet", "Health & Pharmacy", "Fitness & Sport", "AI & Developer Tools", "Learning & Books",
    "Streaming, Music & Software", "Gaming & Hobbies", "Shopping & Personal", "Travel & Lodging",
    "Financial Services", "Interest & Card Fees", "Vehicle Loan Payment", "Personal Loan Payment",
    "Student Loan Payment", "Family Repayment", "Other",
)
INCOME_GROUPS = ("Employment Pay", "Bonus Pay", "Insurance Settlement", "Refunds & Adjustments", "Other Income")
TRANSFER_GROUPS = ("Card Payment", "Investment Contribution", "Investment Withdrawal")
DEBT_GROUPS = ("Interest & Card Fees", "Vehicle Loan Payment", "Personal Loan Payment", "Student Loan Payment")
CREDIT_BANDS = ((760, "Excellent"), (725, "Very good"), (660, "Good"), (560, "Fair"), (300, "Poor"))
ACCOUNT_TYPES = ("revolving", "mortgage", "installment", "open")
# Keys whose text the owner wrote in facts.json or rules.json. Every other string in the
# summary must be one of the fixed labels above or a date.
OWNER_TEXT_KEYS = frozenset({"label", "title", "status", "when", "account", "valueSource", "linkedReminder", "id", "role"})
FIXED_TEXT = frozenset(SPEND_GROUPS + INCOME_GROUPS + TRANSFER_GROUPS + ACCOUNT_TYPES
                       + tuple(band for _, band in CREDIT_BANDS)
                       + ("In person", "Online", "Subscriptions", "Fixed, bills & debt")
                       + ("card", "chequing", "weekly", "biweekly", "monthly", "CAD", "Interest", "Card fees"))

# The bank's own category column, used only when no private rule matches.
BANK_CATEGORY_GROUPS = {
    "shopping": "Shopping & Personal", "clothing": "Shopping & Personal", "hairdresser": "Shopping & Personal",
    "renovations": "Shopping & Personal", "home supplies": "Shopping & Personal", "office supplies": "Shopping & Personal",
    "alcohol/bars": "Shopping & Personal",
    "gas & fuel": "Fuel & Convenience",
    "groceries": "Groceries",
    "fast food": "Dining & Coffee", "restaurants": "Dining & Coffee", "coffee shops": "Dining & Coffee", "food & dining": "Dining & Coffee",
    "parts & service": "Vehicle & Transport", "auto & transport": "Vehicle & Transport", "car rentals & taxis": "Vehicle & Transport",
    "parking": "Vehicle & Transport",
    "bills & utilities": "Phone & Internet", "utilities": "Phone & Internet",
    "gym": "Fitness & Sport", "health & fitness": "Fitness & Sport",
    "pharmacy": "Health & Pharmacy", "doctor": "Health & Pharmacy", "dentist": "Health & Pharmacy",
    "internet hosting": "AI & Developer Tools",
    "books": "Learning & Books", "education": "Learning & Books",
    "electronics and software": "Streaming, Music & Software", "cable": "Streaming, Music & Software",
    "entertainment": "Streaming, Music & Software", "music": "Streaming, Music & Software", "movies": "Streaming, Music & Software",
    "toys": "Gaming & Hobbies",
    "hotel": "Travel & Lodging", "travel": "Travel & Lodging",
    "taxes": "Financial Services", "my business": "Financial Services",
    "home insurance": "Insurance",
    "mortgage & rent": "Housing",
    "student loan": "Student Loan Payment",
    "car payment": "Vehicle Loan Payment",
}

CARD_HEADER = ("Date", "card Number", "Description", "Category", "Debit", "Credit")
CHEQUING_HEADER = ("Date", "Description", "Category", "Debit", "Credit", "Balance")
_CARD_FEES = re.compile(r"\binterest\b|overlimit fee|annual fee|finance charges", re.I)
_DATE = re.compile(r"^\d{4}-\d{2}(-\d{2})?$")


def _cents(text: str, where: str) -> int:
    try:
        return int((Decimal(text.strip() or "0") * 100).to_integral_value())
    except InvalidOperation:
        raise ValueError(f"{where}: amount is not a number") from None


def _dollars(cents: int) -> float:
    return round(cents / 100, 2)


def read_export(path: Path) -> list[dict[str, Any]]:
    """One bank CSV as rows in file order (the bank lists newest first)."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter=";")
        header = tuple(cell.strip() for cell in next(reader, ()))
        if header == CARD_HEADER:
            account = "card"
        elif header == CHEQUING_HEADER:
            account = "chequing"
        else:
            raise ValueError(f"{path.name}: columns are not a card or chequing export this importer knows")
        rows = []
        for line, raw in enumerate(reader, 2):
            if not any(cell.strip() for cell in raw):
                continue
            where = f"{path.name} line {line}"
            if len(raw) != len(header):
                raise ValueError(f"{where}: expected {len(header)} columns, found {len(raw)}")
            item = dict(zip(header, raw))
            try:
                day = date.fromisoformat(item["Date"].strip()).isoformat()
            except ValueError:
                raise ValueError(f"{where}: date is not YYYY-MM-DD") from None
            rows.append({
                "account": account, "date": day, "description": item["Description"].strip(),
                "bankCategory": item["Category"].strip(), "debit": _cents(item["Debit"], where),
                "credit": _cents(item["Credit"], where),
                "balance": _cents(item["Balance"], where) if account == "chequing" else None,
                "card": item.get("card Number", "").strip(), "order": line,
            })
    return rows


def merge_exports(exports: Iterable[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Oldest-first rows for one account. A day covered by two exports is taken from the later one only."""
    kept: list[dict[str, Any]] = []
    covered: list[tuple[str, str]] = []
    for rows in sorted((rows for rows in exports if rows), key=lambda rows: max(r["date"] for r in rows), reverse=True):
        span = (min(r["date"] for r in rows), max(r["date"] for r in rows))
        kept += [dict(row, source=len(covered)) for row in rows if not any(a <= row["date"] <= b for a, b in covered)]
        covered.append(span)
    return sorted(kept, key=lambda row: (row["date"], row["source"], -row["order"]))


def _compile(rules: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for section in ("card", "chequing", "creditors"):
        out[section] = []
        for index, rule in enumerate(rules.get(section, []), 1):
            where = f"rules.json {section} rule {index}"
            item = dict(rule, pattern=re.compile(str(rule.get("match", "")), re.I))
            if not rule.get("match"):
                raise ValueError(f"{where}: needs a 'match' pattern")
            if section == "creditors":
                if not str(rule.get("label", "")).strip():
                    raise ValueError(f"{where}: needs a public 'label'")
            elif rule.get("group") not in SPEND_GROUPS + INCOME_GROUPS + TRANSFER_GROUPS:
                raise ValueError(f"{where}: group is not one of the public groups in finances.py")
            out[section].append(item)
    return out


def _classify(row: dict[str, Any], rules: dict[str, list[dict[str, Any]]], notes: dict[tuple, dict[str, Any]]) -> dict[str, Any]:
    """kind (income, expense, transfer or ignore), public group, private detail, and one-off flag for a row."""
    side = "credit" if row["credit"] > row["debit"] else "debit"
    amount = abs(row["credit"] - row["debit"])
    if amount == 0:
        return {"kind": "ignore", "group": "", "detail": "", "oneOff": False, "item": ""}
    category = row["bankCategory"].lower()
    text = row["description"]
    note = notes.get((row["account"], row["date"], amount, side))
    if note:
        return {"kind": note["kind"], "group": note["group"], "detail": note.get("note", ""),
                "oneOff": bool(note.get("oneOff")), "item": ""}
    if row["account"] == "card":
        if category == "credit card payment":
            return {"kind": "transfer", "group": "Card Payment", "detail": "Payment received", "oneOff": False, "item": ""}
        if _CARD_FEES.search(text):
            detail = "Interest" if re.search(r"\binterest\b", text, re.I) else "Card fees"
            return {"kind": "expense", "group": "Interest & Card Fees", "detail": detail, "oneOff": False, "item": ""}
        for rule in rules["card"]:
            if rule["pattern"].search(text):
                return {"kind": "expense", "group": rule["group"], "detail": rule.get("detail", ""), "oneOff": False,
                        "item": rule.get("public", "")}
        group = BANK_CATEGORY_GROUPS.get(category, "Other")
        return {"kind": "expense", "group": group, "detail": row["bankCategory"] or "Uncategorised", "oneOff": False, "item": ""}
    for rule in rules["chequing"]:
        if rule.get("side", side) == side and rule["pattern"].search(text):
            return {"kind": rule.get("kind", "expense"), "group": rule["group"], "detail": rule.get("detail", ""),
                    "oneOff": False, "item": ""}
    if category == "credit card payment":
        return {"kind": "transfer", "group": "Card Payment", "detail": "Paid to the card", "oneOff": False, "item": ""}
    if category == "investments":
        group = "Investment Withdrawal" if side == "credit" else "Investment Contribution"
        return {"kind": "transfer", "group": group, "detail": "Brokerage transfer", "oneOff": False, "item": ""}
    if side == "credit":
        return {"kind": "income", "group": "Other Income", "detail": row["bankCategory"], "oneOff": False, "item": ""}
    if re.search(r"personal loan", text, re.I):
        return {"kind": "expense", "group": "Personal Loan Payment", "detail": "Loan payment", "oneOff": False, "item": ""}
    return {"kind": "expense", "group": BANK_CATEGORY_GROUPS.get(category, "Other"),
            "detail": row["bankCategory"] or "Uncategorised", "oneOff": False, "item": ""}


def _signed(entry: dict[str, Any]) -> int:
    """Cents out of pocket for an expense (refunds negative); cents received for income."""
    return entry["credit"] - entry["debit"] if entry["kind"] == "income" else entry["debit"] - entry["credit"]


CHANNELS = ("In person", "Online", "Subscriptions", "Fixed, bills & debt")
FIXED_GROUPS = ("Housing", "Insurance", "Phone & Internet", "Family Repayment") + DEBT_GROUPS
_ONLINE = re.compile(r"amazon|uber|\.com|anthropic|openai|google|steam|nintendo|microsoft|github|coursera|leetcode|spotify|youtube|"
                     r"crunchyroll|paramount|netflix|onlyfans|namecheap|curiosity|studio one|apple|playstation|xbox|patreon|ebay|paypal", re.I)


def spending_channels(entries: list[dict[str, Any]], overrides: dict[str, str] | None = None) -> dict[str, Any]:
    """Spending split by how it was paid: at a till, online, by subscription, or as a fixed bill or debt.

    A merchant charged the same amount (within a dollar) in three or more months is a subscription.
    Known online merchants are online; housing, insurance, phone, family repayment and debt are
    fixed; everything else on the card was paid in person. `overrides` (rules.json "channels")
    maps a lower-case piece of a description to a channel, and wins.
    """
    overrides = {key.lower(): value for key, value in (overrides or {}).items() if value in CHANNELS}
    spend = [e for e in entries if e["kind"] == "expense" and _signed(e) > 0]
    charges: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for entry in spend:
        charges[entry["description"].lower()].append((entry["date"][:7], _signed(entry)))
    recurring = set()
    for merchant, items in charges.items():
        months = {month for month, _ in items}
        amounts = sorted(cents for _, cents in items)
        if len(months) >= 3 and amounts[-1] - amounts[0] <= 100:
            recurring.add(merchant)

    def channel_of(entry: dict[str, Any]) -> str:
        text = entry["description"].lower()
        for piece, channel in overrides.items():
            if piece in text:
                return channel
        if entry["group"] in FIXED_GROUPS:
            return "Fixed, bills & debt"
        if text in recurring:
            return "Subscriptions"
        return "Online" if _ONLINE.search(text) else "In person"

    tagged = [(channel_of(e), e) for e in spend]
    months = sorted({e["date"][:7] for _, e in tagged})
    result = []
    for channel in CHANNELS:
        items = [e for c, e in tagged if c == channel]
        if not items:
            continue
        amounts = sorted(_signed(e) for e in items)
        middle = len(amounts) // 2
        median = amounts[middle] if len(amounts) % 2 else (amounts[middle - 1] + amounts[middle]) // 2
        by_month: dict[str, int] = defaultdict(int)
        for entry in items:
            by_month[entry["date"][:7]] += _signed(entry)
        result.append({
            "channel": channel, "count": len(items), "total": _dollars(sum(amounts)),
            "average": _dollars(sum(amounts) // len(amounts)), "median": _dollars(median),
            "months": [{"month": month, "amount": _dollars(by_month.get(month, 0))} for month in months],
            "groups": _money_rows(_sum_groups(items), SPEND_GROUPS),
        })
    shared = []
    for group in SPEND_GROUPS:
        person = [_signed(e) for c, e in tagged if c == "In person" and e["group"] == group]
        online = [_signed(e) for c, e in tagged if c == "Online" and e["group"] == group]
        if person and online:
            shared.append({"group": group, "inPersonCount": len(person), "inPersonAverage": _dollars(sum(person) // len(person)),
                           "onlineCount": len(online), "onlineAverage": _dollars(sum(online) // len(online))})
    return {"from": min((e["date"] for e in spend), default=""), "to": max((e["date"] for e in spend), default=""),
            "channels": result, "sameGroup": shared}


def _month_end(month: str) -> str:
    year, mon = int(month[:4]), int(month[5:7])
    return f"{month}-{calendar.monthrange(year, mon)[1]:02d}"


def _sum_groups(entries: Iterable[dict[str, Any]]) -> dict[str, int]:
    totals: dict[str, int] = defaultdict(int)
    for entry in entries:
        totals[entry["group"]] += _signed(entry)
    return dict(totals)


def _money_rows(totals: dict[str, int], order: tuple[str, ...]) -> list[dict[str, Any]]:
    return [{"group": group, "amount": _dollars(totals[group])} for group in order if totals.get(group)]


def parse_credit_report(text: str, creditor_rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Score, accounts and month-by-month balances from the text of a consumer credit report."""
    text = text.replace("\ufb01", "fi").replace("\ufb00", "ff").replace("\ufb02", "fl")
    requested = re.search(r"Credit Report Request Date (\d{4})/(\d{2})/(\d{2})", text)
    score = re.search(r"Credit Score as of \d{4}/\d{2}/\d{2}\s+(\d{3})\b", text)
    if not requested or not score:
        raise ValueError("credit report: the request date or the score was not found; the layout may have changed")
    lines = [line.strip() for line in text.splitlines()]
    accounts: list[dict[str, Any]] = []
    section, current = "", None
    for index, line in enumerate(lines):
        if line == "Inquiries":
            break
        heading = re.match(r"Accounts - (Revolving|Mortgage|Installment|Open)\b", line)
        if heading:
            section, current = heading[1].lower(), None
            continue
        if line == "Overview" and section and index:
            name = lines[index - 1]
            rule = next((r for r in creditor_rules if r["pattern"].search(name)), None)
            if rule is None:
                raise ValueError(f"credit report: {section} account {len(accounts) + 1} has no label in rules.json 'creditors'")
            current = {"label": rule["label"], "role": rule.get("role", ""), "type": section, "balance": None, "limit": None,
                       "opened": "", "reported": "", "closed": "", "payment": None, "history": {}}
            accounts.append(current)
            continue
        if current is None:
            continue
        found = re.match(r"Balance \$([\d,]+) Opened (\d{4})/(\d{2})/\d{2}", line)
        if found and current["balance"] is None:
            current["balance"], current["opened"] = int(found[1].replace(",", "")), f"{found[2]}-{found[3]}"
        found = re.match(r"Credit Limit \$([\d,]+)", line)
        if found:
            current["limit"] = int(found[1].replace(",", ""))
        found = re.search(r"Reported (\d{4})/(\d{2})/(\d{2})", line)
        if found and not current["reported"]:
            current["reported"] = "-".join(found.groups())
        found = re.search(r"Date Closed (\d{4})/(\d{2})/(\d{2})", line)
        if found:
            current["closed"] = "-".join(found.groups())
        found = re.match(r"Payment Due \$([\d,]+)", line)
        if found:
            current["payment"] = int(found[1].replace(",", ""))
        found = re.match(r"(\d{2})/(\d{4}) (\$[\d,]+|N/A)", line)
        if found:
            value = None if found[3] == "N/A" else int(found[3][1:].replace(",", ""))
            current["history"][f"{found[2]}-{found[1]}"] = value
    if not accounts or any(account["balance"] is None for account in accounts):
        raise ValueError("credit report: an account has no balance line; the layout may have changed")
    value = int(score[1])
    return {"asOf": "-".join(requested.groups()), "score": value,
            "band": next(band for floor, band in CREDIT_BANDS if value >= floor), "accounts": accounts}


def _months(first: str, last: str) -> list[str]:
    year, mon = int(first[:4]), int(first[5:7])
    out = []
    while f"{year}-{mon:02d}" <= last:
        out.append(f"{year}-{mon:02d}")
        year, mon = (year + 1, 1) if mon == 12 else (year, mon + 1)
    return out


def _debt_history(accounts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Total reported balance per month. A month a lender skipped keeps that lender's last reported balance.

    The series starts once every account that was already open has a reported balance, so the first
    months are not understated, and ends at the last month any lender reported.
    """
    reported = {id(a): sorted(m for m, v in a["history"].items() if v is not None) for a in accounts}
    if not any(reported.values()):
        return []
    late = [months[0] for a in accounts
            if (months := reported[id(a)]) and (not a["opened"] or _months(a["opened"], months[0])[6:])]
    first = max(late) if late else min(months[0] for months in reported.values() if months)
    out = []
    for month in _months(first, max(months[-1] for months in reported.values() if months)):
        total, carried = 0, 0
        for account in accounts:
            known = [m for m in reported[id(account)] if m <= month]
            if not known or (account["closed"] and account["closed"][:7] < month):
                continue
            latest = known[-1]
            total += account["history"][latest]
            carried += latest != month and account["history"][latest] > 0
        out.append({"month": month, "total": total, "carriedAccounts": carried})
    return out


def build_summary(card_rows: list[dict[str, Any]], chequing_rows: list[dict[str, Any]], rules: dict[str, Any],
                  annotations: dict[str, Any], facts: dict[str, Any], credit_text: str = "",
                  generated_on: str = "") -> tuple[dict[str, Any], dict[str, Any]]:
    """(public summary, private detail). Raises when the chequing balances do not chain from row to row."""
    compiled = _compile(rules)
    notes: dict[tuple, dict[str, Any]] = {}
    for index, note in enumerate(annotations.get("rows", []), 1):
        if note.get("group") not in SPEND_GROUPS + INCOME_GROUPS + TRANSFER_GROUPS or note.get("kind") not in ("income", "expense", "transfer"):
            raise ValueError(f"annotations.json row {index}: needs a public group and a kind of income, expense or transfer")
        notes[(note["account"], note["date"], int(round(float(note["amount"]) * 100)), note["side"])] = note
    entries = [dict(row, **_classify(row, compiled, notes)) for row in card_rows + chequing_rows]
    entries = [entry for entry in entries if entry["kind"] != "ignore"]
    card = [e for e in entries if e["account"] == "card"]
    chequing = [e for e in entries if e["account"] == "chequing"]
    unused = set(notes) - {(e["account"], e["date"], abs(e["credit"] - e["debit"]), "credit" if e["credit"] > e["debit"] else "debit")
                           for e in entries}
    if unused:
        raise ValueError(f"annotations.json: {len(unused)} row label(s) match no transaction; check the date and amount")

    summary: dict[str, Any] = {"schema": 1, "generatedOn": generated_on or date.today().isoformat(), "currency": "CAD"}
    window = {}
    if card:
        window["cardFrom"], window["cardTo"] = card[0]["date"], card[-1]["date"]
    if chequing:
        window["chequingFrom"], window["chequingTo"] = chequing[0]["date"], chequing[-1]["date"]
    summary["window"] = window

    # Card, month by month.
    card_months = []
    for month in sorted({e["date"][:7] for e in card}):
        rows = [e for e in card if e["date"][:7] == month]
        spend = [e for e in rows if e["kind"] == "expense"]
        interest = sum(_signed(e) for e in spend if e["detail"] == "Interest")
        fees = sum(_signed(e) for e in spend if e["group"] == "Interest & Card Fees") - interest
        purchases = sum(_signed(e) for e in spend if e["group"] != "Interest & Card Fees")
        payments = sum(e["credit"] - e["debit"] for e in rows if e["kind"] == "transfer")
        card_months.append({
            "month": month, "complete": f"{month}-01" >= window["cardFrom"] and _month_end(month) <= window["cardTo"],
            "purchases": _dollars(purchases), "interest": _dollars(interest), "fees": _dollars(fees),
            "payments": _dollars(payments), "netChange": _dollars(purchases + interest + fees - payments),
            "groups": _money_rows(_sum_groups(spend), SPEND_GROUPS),
        })
    summary["cardMonths"] = card_months
    spend_all = [e for e in card if e["kind"] == "expense"]
    interest_all = sum(_signed(e) for e in spend_all if e["detail"] == "Interest")
    fees_all = sum(_signed(e) for e in spend_all if e["group"] == "Interest & Card Fees") - interest_all
    summary["cardWindow"] = {
        "from": window.get("cardFrom", ""), "to": window.get("cardTo", ""),
        "purchases": _dollars(sum(_signed(e) for e in spend_all if e["group"] != "Interest & Card Fees")),
        "interest": _dollars(interest_all), "fees": _dollars(fees_all),
        "payments": _dollars(sum(e["credit"] - e["debit"] for e in card if e["kind"] == "transfer")),
        "groups": _money_rows(_sum_groups(spend_all), SPEND_GROUPS),
    }
    tools = [e for e in spend_all if e["group"] == "AI & Developer Tools"]
    by_item: dict[str, int] = defaultdict(int)
    by_month: dict[str, int] = defaultdict(int)
    for entry in tools:
        by_item[entry["item"] or "Other developer tools"] += _signed(entry)
        by_month[entry["date"][:7]] += _signed(entry)
    summary["aiTools"] = {
        "total": _dollars(sum(by_item.values())),
        "items": [{"label": label, "amount": _dollars(cents)} for label, cents in sorted(by_item.items(), key=lambda kv: -kv[1])],
        "months": [{"month": month, "amount": _dollars(by_month.get(month, 0))} for month in (m["month"] for m in card_months)],
    }

    # Cash flow for each month the chequing export covers from its first day.
    flows = []
    for previous, row in zip(chequing_rows, chequing_rows[1:]):
        if previous["balance"] + row["credit"] - row["debit"] != row["balance"]:
            raise ValueError(f"chequing {row['date']}: the balance does not equal the previous balance plus this row; "
                             "a row is missing or two exports overlap")
    for month in sorted({e["date"][:7] for e in chequing}):
        through = min(_month_end(month), window["chequingTo"], window.get("cardTo", "9999"))
        before = [r for r in chequing_rows if r["date"] < f"{month}-01"]
        inside = [r for r in chequing_rows if r["date"][:7] == month and r["date"] <= through]
        if not before or not inside:
            continue
        opening, closing = before[-1]["balance"], inside[-1]["balance"]
        cheq = [e for e in chequing if e["date"][:7] == month and e["date"] <= through]
        on_card = [e for e in card if e["date"][:7] == month and e["date"] <= through]
        income = [e for e in cheq if e["kind"] == "income"]
        expense = [e for e in cheq + on_card if e["kind"] == "expense"]
        paid_out = sum(e["debit"] - e["credit"] for e in cheq if e["group"] == "Card Payment")
        received = sum(e["credit"] - e["debit"] for e in on_card if e["kind"] == "transfer")
        invested = sum(e["debit"] - e["credit"] for e in cheq if e["group"].startswith("Investment"))
        card_spend = sum(_signed(e) for e in on_card if e["kind"] == "expense")
        inflow, outflow = sum(map(_signed, income)), sum(map(_signed, expense))
        core_in = sum(_signed(e) for e in income if not e["oneOff"])
        core_out = sum(_signed(e) for e in expense if not e["oneOff"])
        debt_cost = sum(_signed(e) for e in expense if e["group"] in DEBT_GROUPS)
        bonus = sum(_signed(e) for e in income if e["group"] == "Bonus Pay")
        one_off = _sum_groups(e for e in income + expense if e["oneOff"])
        flows.append({
            "month": month, "through": through, "complete": through == _month_end(month),
            "inflows": [dict(row, oneOff=row["group"] in one_off) for row in _money_rows(_sum_groups(income), INCOME_GROUPS)],
            "outflows": [dict(row, oneOff=row["group"] in one_off) for row in _money_rows(_sum_groups(expense), SPEND_GROUPS)],
            "inflowTotal": _dollars(inflow), "outflowTotal": _dollars(outflow), "net": _dollars(inflow - outflow),
            "coreInflow": _dollars(core_in), "coreOutflow": _dollars(core_out), "coreNet": _dollars(core_in - core_out),
            "bonus": _dollars(bonus), "coreNetWithoutBonus": _dollars(core_in - core_out - bonus),
            "debtPayments": _dollars(debt_cost),
            "payDeposits": [{"date": e["date"], "amount": _dollars(_signed(e)), "bonus": e["group"] == "Bonus Pay"}
                            for e in income if e["group"] in ("Employment Pay", "Bonus Pay")],
            "whereItWent": {"cardPaydown": _dollars(received - card_spend), "chequingChange": _dollars(closing - opening),
                            "invested": _dollars(invested), "paymentsInTransit": _dollars(paid_out - received)},
            "chequingOpening": _dollars(opening), "chequingClosing": _dollars(closing),
            "investmentContributions": _dollars(sum(e["debit"] for e in cheq if e["group"] == "Investment Contribution")),
            "investmentWithdrawals": _dollars(sum(e["credit"] for e in cheq if e["group"] == "Investment Withdrawal")),
        })
    summary["cashFlow"] = flows
    summary["channels"] = spending_channels(entries, rules.get("channels", {}))

    credit = None
    if credit_text:
        credit = parse_credit_report(credit_text, compiled["creditors"])
        credit["debtHistory"] = _debt_history(credit["accounts"])
        for account in credit["accounts"]:
            account["history"] = [{"month": month, "balance": value} for month, value in sorted(account["history"].items())]
        card_account = next((a for a in credit["accounts"] if a["role"] == "card"), None)
        if card_account and card:
            since = [e for e in card if e["date"] > card_account["reported"]]
            moved = sum(_signed(e) for e in since if e["kind"] == "expense") - sum(e["credit"] - e["debit"] for e in since if e["kind"] == "transfer")
            credit["cardEstimate"] = {"asOf": window["cardTo"], "reportedOn": card_account["reported"],
                                      "balance": _dollars(card_account["balance"] * 100 + moved), "limit": card_account["limit"]}
    summary["credit"] = credit

    public_facts = {key: value for key, value in facts.items() if not key.startswith(("_", "private"))}
    summary["payStub"] = public_facts.get("payStub")
    summary["taxSlips"] = public_facts.get("taxSlips", [])
    summary["goals"] = public_facts.get("goals", [])
    summary["milestones"] = public_facts.get("milestones", [])
    summary["holdings"] = public_facts.get("holdings", [])

    detail = {"entries": entries, "unclassified": [e for e in entries if e["kind"] == "expense" and e["group"] == "Other"]}
    assert_public(summary, card_rows + chequing_rows)
    return summary, detail


def _strings(value: Any, key: str = "") -> Iterable[tuple[str, str]]:
    if isinstance(value, dict):
        for name, inner in value.items():
            yield from _strings(inner, name)
    elif isinstance(value, list):
        for inner in value:
            yield from _strings(inner, key)
    elif isinstance(value, str):
        yield key, value


def assert_public(summary: dict[str, Any], rows: Iterable[dict[str, Any]] = ()) -> None:
    """Fail unless every string is a fixed label, a date, or owner-written text free of bank text and card digits."""
    owner_text = []
    for key, text in _strings(summary):
        if text == "" or _DATE.match(text) or text in FIXED_TEXT:
            continue
        if key not in OWNER_TEXT_KEYS:
            raise ValueError(f"finance summary: unexpected text under '{key}'; only fixed labels and dates may appear there")
        owner_text.append(text.upper())
    blob = "\n".join(owner_text)
    for row in rows:
        merchant = " ".join(re.sub(r"[^A-Za-z&' ]", " ", row["description"]).upper().split())
        if len(merchant) >= 5 and merchant in blob:
            raise ValueError("finance summary: owner-written text repeats a bank description; reword it in facts.json")
        digits = re.sub(r"\D", "", row.get("card") or "")
        if digits and digits in re.sub(r"[^0-9\n]", "", blob):
            raise ValueError("finance summary: owner-written text contains card digits")


def load_finance_summary(root: Path) -> dict[str, Any] | None:
    """The private summary, checked again before anything renders from it; None when this computer has none."""
    path = root / SUMMARY_PATH
    if not path.is_file():
        return None
    summary = json.loads(path.read_text(encoding="utf-8"))
    if summary.get("schema") != 1:
        raise ValueError(f"{SUMMARY_PATH.as_posix()}: unknown schema; re-run python -m site_content.finances")
    assert_public(summary)
    return summary


def finance_score(summary: dict[str, Any] | None) -> dict[str, Any] | None:
    """Five equally weighted 0-100 parts, each a straight line between a stated worst and best value."""
    if not summary or not summary.get("cashFlow"):
        return None
    flow = summary["cashFlow"][-1]
    credit = summary.get("credit") or {}
    parts = []

    def part(name: str, value: float, worst: float, best: float, reading: str) -> None:
        points = max(0.0, min(100.0, (value - worst) / (best - worst) * 100.0))
        parts.append({"name": name, "points": round(points, 1), "reading": reading,
                      "scale": f"0 pts at {worst:g}, 100 pts at {best:g}"})

    margin = flow["coreNet"] / flow["coreInflow"] * 100 if flow["coreInflow"] else 0.0
    part("Core cash-flow margin (%)", margin, -20, 20, f"{margin:+.1f}% of core income left after core spending")
    interest = next((row["amount"] for row in flow["outflows"] if row["group"] == "Interest & Card Fees"), 0.0)
    drag = interest / flow["coreInflow"] * 100 if flow["coreInflow"] else 0.0
    part("Card interest and fees (% of core income)", drag, 10, 0, f"{drag:.1f}% of core income went to card interest and fees")
    estimate = credit.get("cardEstimate")
    if estimate and estimate.get("limit"):
        used = estimate["balance"] / estimate["limit"] * 100
        part("Card utilisation (%)", used, 100, 10, f"{used:.0f}% of the card limit in use (estimate)")
    if credit.get("score"):
        part("Credit score (300 to 900)", credit["score"], 300, 900, f"{credit['score']} ({credit['band']})")
    goal = next((g for g in summary.get("goals", []) if g.get("target")), None)
    if goal:
        done = (goal.get("current") or 0.0) / goal["target"] * 100
        part("Savings goal progress (%)", done, 0, 100, f"{done:.0f}% of the first savings goal")
    return {"score": round(sum(p["points"] for p in parts) / len(parts)), "parts": parts, "month": flow["month"]}


def _report_html(summary: dict[str, Any], detail: dict[str, Any]) -> str:
    """Private report: the same totals with the detail the public summary leaves out."""
    entries = detail["entries"]
    money = lambda cents: f"${cents / 100:,.2f}"
    by_detail: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    by_merchant: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for entry in entries:
        if entry["kind"] != "expense":
            continue
        for table, key in ((by_detail, (entry["group"], entry["detail"])),
                           (by_merchant, (entry["group"], " ".join(entry["description"].split()[:3])))):
            table[key][0] += _signed(entry)
            table[key][1] += 1

    def table(title: str, head: tuple[str, ...], rows: list[tuple]) -> str:
        body = "".join("<tr>" + "".join(f"<td>{escape(str(cell))}</td>" for cell in row) + "</tr>" for row in rows)
        return f"<h2>{escape(title)}</h2><table><tr>{''.join(f'<th>{escape(h)}</th>' for h in head)}</tr>{body}</table>"

    parts = [
        table("Spending by private detail (whole window)", ("Public group", "Private detail", "Total", "Rows"),
              [(g, d, money(v[0]), v[1]) for (g, d), v in sorted(by_detail.items(), key=lambda kv: -kv[1][0])]),
        table("Top 60 merchants (whole window)", ("Public group", "Merchant", "Total", "Rows"),
              [(g, m, money(v[0]), v[1]) for (g, m), v in sorted(by_merchant.items(), key=lambda kv: -kv[1][0])[:60]]),
        table("Chequing rows and how each was labelled", ("Date", "Description", "Kind", "Group", "One-off", "Amount", "Note"),
              [(e["date"], e["description"], e["kind"], e["group"], "yes" if e["oneOff"] else "", money(e["credit"] - e["debit"]), e["detail"])
               for e in entries if e["account"] == "chequing"]),
        table("Card rows left in Other (add a rule to rules.json)", ("Date", "Description", "Bank category", "Amount"),
              [(e["date"], e["description"], e["bankCategory"], money(_signed(e))) for e in detail["unclassified"]]),
    ]
    return ("<!doctype html><html lang=en><meta charset=utf-8><title>Private finance report</title>"
            "<style>body{font:14px system-ui;margin:2rem;max-width:70rem}table{border-collapse:collapse;margin-bottom:2rem}"
            "td,th{border:1px solid #bbb;padding:.25rem .5rem;text-align:left}</style>"
            f"<h1>Private finance report · {escape(summary['generatedOn'])}</h1>"
            "<p>This file stays in records/finances/private/ and is never committed or published.</p>" + "".join(parts) + "</html>\n")


def import_private(root: Path, generated_on: str = "", seal: bool = True) -> dict[str, Any]:
    """Read the private folder; write the private summary and report; seal the six pages for the site."""
    private = root / PRIVATE_DIR
    if not private.is_dir():
        raise FileNotFoundError(f"{PRIVATE_DIR.as_posix()} does not exist; put the bank exports in its bank/ folder")
    exports: dict[str, list[list[dict[str, Any]]]] = {"card": [], "chequing": []}
    for path in sorted((private / "bank").glob("*.csv")):
        rows = read_export(path)
        if rows:
            exports[rows[0]["account"]].append(rows)
    load = lambda name: json.loads((private / name).read_text(encoding="utf-8")) if (private / name).is_file() else {}
    credit_text = ""
    reports = sorted((private / "credit").glob("*.pdf")) if (private / "credit").is_dir() else []
    if reports:
        from pypdf import PdfReader  # only the local import needs it

        credit_text = "\n".join(page.extract_text() or "" for page in PdfReader(str(reports[-1])).pages)
    summary, detail = build_summary(merge_exports(exports["card"]), merge_exports(exports["chequing"]),
                                    load("rules.json"), load("annotations.json"), load("facts.json"), credit_text, generated_on)
    (private / "report.html").write_text(_report_html(summary, detail), encoding="utf-8")
    target = root / SUMMARY_PATH
    target.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    (root / LEGACY_PUBLIC_SUMMARY).unlink(missing_ok=True)  # written in the open before the vault existed
    if seal:
        from .finance_views import sealed_finance_pages
        from .vault import seal_page

        for name, html in sealed_finance_pages(summary).items():
            seal_page(root, name, html)
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Turn the private bank exports into the sealed Finances pages.")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--date", default="", help="generatedOn date (YYYY-MM-DD); today when omitted")
    args = parser.parse_args(argv)
    summary = import_private(args.root, args.date)
    flow = summary["cashFlow"][-1] if summary["cashFlow"] else None
    # Totals are not printed: this output can end up in a terminal log.
    print(f"Sealed the Finances pages into records/vault/sealed/ and wrote the private summary and report"
          + (f" ({flow['month']} through {flow['through']})." if flow else "."))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
