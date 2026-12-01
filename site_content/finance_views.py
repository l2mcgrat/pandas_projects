"""The six Finances pages as HTML fragments: static SVG, escaped text, no scripts.

Each function takes the private summary and returns the page content. The fragments are
encrypted by site_content.finances before they reach the repository; the site shows a lock
screen until the vault is opened. The summary holds group totals only, so nothing here can
show a merchant or an account number. Each chart has a table with the same values.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from .athletics_views import _chart, _e, _hero, _metrics, _section, _table
from .finances import finance_score
from . import tax_estimate

__all__ = ["FINANCE_PAGES", "pillar_fragment", "sealed_finance_pages"]

GREEN, PALE_GREEN, RED, AMBER, BLUE, GREY, VIOLET = "#8fe0a8", "#4f8f6a", "#ff8f8f", "#f7ab65", "#5ec2f7", "#8d93a5", "#bba1ff"
BASE = "Overall-Performance/Finances"
LEAVES = (
    ("Cash-Flow-and-Budgeting", "Cash flow"),
    ("Savings-and-Net-Worth", "Net worth"),
    ("Investing-and-Portfolio", "Investing"),
    ("Income-and-Compensation", "Income"),
    ("Tax-and-Cost-Optimization", "Tax and costs"),
    ("Financial-Goals-and-Milestones", "Goals"),
)


def _usd(value: float, cents: bool = True, signed: bool = False) -> str:
    text = f"{abs(value):,.2f}" if cents else f"{abs(value):,.0f}"
    sign = "−" if value < 0 else ("+" if signed and value > 0 else "")
    return f"{sign}${text}"


def _month_name(month: str) -> str:
    return f"{date(int(month[:4]), int(month[5:7]), 1):%B %Y}"


def _short_month(month: str) -> str:
    return f"{date(int(month[:4]), int(month[5:7]), 1):%b} ’{month[2:4]}"


def _span(flow: dict[str, Any]) -> str:
    end = date.fromisoformat(flow["through"])
    return f"{end:%b} 1 to {end.day}, {end.year}" if not flow["complete"] else _month_name(flow["month"])


def _nav(active: str) -> str:
    links = "".join(
        f'<a class="button {"primary" if slug == active else "ghost"}" href="../{slug}/index.html"'
        f'{" aria-current=page" if slug == active else ""}>{_e(label)}</a>' for slug, label in LEAVES)
    return f'<nav class="toolbar finance-nav" aria-label="Finances pages">{links}</nav>'


def _hbars(chart_id: str, title: str, desc: str, rows: list[tuple[str, float, str, str]], fmt=_usd) -> str:
    """Horizontal bars: (label, value, colour, note). Negative values draw left of the zero line."""
    left, right = 300.0, 700.0
    low, high = min(0.0, min(v for _, v, _, _ in rows)), max(0.0, max(v for _, v, _, _ in rows))
    span = (high - low) or 1.0
    zero = left + (0 - low) / span * (right - left)
    parts = [f'<line class="chart-grid" x1="{zero:.1f}" x2="{zero:.1f}" y1="14" y2="{22 + len(rows) * 30}"/>']
    for index, (label, value, colour, note) in enumerate(rows):
        y = 22 + index * 30
        end = left + (value - low) / span * (right - left)
        x, width = min(zero, end), max(1.5, abs(end - zero))
        parts.append(f'<text x="{left - 12:.1f}" y="{y + 15}" text-anchor="end">{_e(label)}</text>'
                     f'<rect x="{x:.1f}" y="{y}" width="{width:.1f}" height="20" rx="3" fill="{colour}" opacity=".88">'
                     f'<title>{_e(label)}: {_e(fmt(value))}{" · " + _e(note) if note else ""}</title></rect>'
                     f'<text x="{max(zero, end) + 8:.1f}" y="{y + 15}">{_e(fmt(value))}{" · " + _e(note) if note else ""}</text>')
    return _chart(chart_id, title, desc, "".join(parts), 36 + len(rows) * 30)


def _columns(chart_id: str, title: str, desc: str, labels: list[str], series: list[tuple[str, str, list[float]]]) -> str:
    """Grouped vertical bars, one group per label, with a legend row above the plot."""
    left, right, top, bottom = 80.0, 870.0, 50.0, 270.0
    high = max(max(values) for _, _, values in series) or 1.0
    step = 10 ** (len(str(int(high))) - 1)
    step = step / 2 if high / step < 3 else step
    ticks = [step * i for i in range(int(high / step) + 2)]
    high = ticks[-1]
    y_of = lambda v: bottom - max(0.0, v) / high * (bottom - top)
    parts = [f'<line class="chart-grid" x1="{left}" x2="{right}" y1="{y_of(t):.1f}" y2="{y_of(t):.1f}"/>'
             f'<text x="{left - 8}" y="{y_of(t) + 4:.1f}" text-anchor="end">{_e(_usd(t, cents=False))}</text>' for t in ticks]
    group = (right - left) / len(labels)
    bar = group * 0.78 / len(series)
    for index, label in enumerate(labels):
        gx = left + index * group
        parts.append(f'<text x="{gx + group / 2:.1f}" y="{bottom + 18}" text-anchor="middle">{_e(label)}</text>')
        for number, (name, colour, values) in enumerate(series):
            value = values[index]
            parts.append(f'<rect x="{gx + group * 0.11 + number * bar:.1f}" y="{y_of(value):.1f}" width="{max(1.0, bar - 1):.1f}" '
                         f'height="{bottom - y_of(value):.1f}" rx="2" fill="{colour}" opacity=".88">'
                         f'<title>{_e(label)} · {_e(name)}: {_e(_usd(value))}</title></rect>')
    for number, (name, colour, _) in enumerate(series):
        lx = left + number * 250
        parts.append(f'<rect x="{lx}" y="14" width="12" height="12" rx="3" fill="{colour}"/><text x="{lx + 18}" y="25">{_e(name)}</text>')
    return _chart(chart_id, title, desc, "".join(parts), 300)


def _line(chart_id: str, title: str, desc: str, points: list[tuple[str, float]], marks: list[tuple[str, str]]) -> str:
    """One line over months, with named months called out."""
    left, right, top, bottom = 80.0, 860.0, 30.0, 270.0
    high = max(v for _, v in points)
    step = 20000 if high > 60000 else 10000 if high > 20000 else 5000
    ticks = [step * i for i in range(int(high / step) + 2)]
    high = ticks[-1]
    x_of = lambda i: left + (right - left) * i / max(1, len(points) - 1)
    y_of = lambda v: bottom - v / high * (bottom - top)
    parts = [f'<line class="chart-grid" x1="{left}" x2="{right}" y1="{y_of(t):.1f}" y2="{y_of(t):.1f}"/>'
             f'<text x="{left - 8}" y="{y_of(t) + 4:.1f}" text-anchor="end">{_e(_usd(t, cents=False))}</text>' for t in ticks]
    januaries = [index for index, (month, _) in enumerate(points) if month.endswith("-01")]
    for index, (month, _) in enumerate(points):
        if month.endswith("-01") or (index == 0 and (not januaries or januaries[0] > 3)):
            parts.append(f'<text x="{x_of(index):.1f}" y="{bottom + 18}" text-anchor="middle">{_e(month[:4] if month.endswith("-01") else _short_month(month))}</text>')
    path = " ".join(f"{'M' if i == 0 else 'L'}{x_of(i):.1f} {y_of(v):.1f}" for i, (_, v) in enumerate(points))
    parts.append(f'<path d="{path} L{x_of(len(points) - 1):.1f} {bottom} L{left} {bottom} Z" fill="{BLUE}" opacity=".13"/>'
                 f'<path d="{path}" fill="none" stroke="{BLUE}" stroke-width="2.4"/>')
    lookup = {month: index for index, (month, _) in enumerate(points)}
    for month, text in marks:
        index = lookup[month]
        value = points[index][1]
        anchor = "end" if index > len(points) * 0.8 else "start" if index < len(points) * 0.2 else "middle"
        parts.append(f'<circle cx="{x_of(index):.1f}" cy="{y_of(value):.1f}" r="4.5" fill="{AMBER}" stroke="#0d101b" stroke-width="1.2">'
                     f'<title>{_e(_month_name(month))}: {_e(_usd(value, cents=False))}</title></circle>'
                     f'<text x="{x_of(index):.1f}" y="{y_of(value) - 11:.1f}" text-anchor="{anchor}" fill="{AMBER}" font-weight="700">{_e(text)}</text>')
    return _chart(chart_id, title, desc, "".join(parts), 300)


def _stat_card(items: list[tuple[str, str]]) -> str:
    classes = ("split-Chest", "split-Back", "split-Shoulders")
    return ('<div class="athletics-split-card" aria-hidden="true">'
            + "".join(f'<span class="{classes[i % 3]}"><strong>{_e(value)}</strong>{_e(label)}</span>' for i, (value, label) in enumerate(items))
            + "</div>")


def _notes(items: list[str]) -> str:
    return '<ul class="sports-note finance-notes">' + "".join(f"<li>{_e(item)}</li>" for item in items) + "</ul>"


def _page(slug: str, hero: str, scope: str, metrics: str, sections: list[str]) -> str:
    """The page's content as one fragment. It is encrypted before it reaches the site, so it has no downloads."""
    return f'{hero}<p class="sports-scope">{_e(scope)}</p>{_nav(slug)}{metrics}{"".join(sections)}'


SOURCE_NOTE = ("Built on the owner's computer from bank exports, a credit report, a pay stub and a T4. This page is stored "
               "encrypted and opens only with the vault passphrase. It shows totals per group: no merchants, no account numbers.")


def cash_flow_body(fin: dict[str, Any]) -> str:
    flow, window = fin["cashFlow"][-1], fin["cardWindow"]
    one_in = sum(r["amount"] for r in flow["inflows"] if r["oneOff"])
    one_out = sum(r["amount"] for r in flow["outflows"] if r["oneOff"])
    interest = next((r["amount"] for r in flow["outflows"] if r["group"] == "Interest & Card Fees"), 0.0)
    went = flow["whereItWent"]
    deck = (f"{_span(flow)}: {_usd(flow['inflowTotal'])} came in and {_usd(flow['outflowTotal'])} went out. "
            f"Take out the one-off items and the month ran {_usd(flow['coreNet'], signed=True)}.")
    hero = _hero("Finances / Cash flow", _span(flow), "Money in,<br>money <em>out.</em>", deck,
                 '<a class="button primary" href="#cash-month-title">This month</a>'
                 '<a class="button ghost" href="#cash-card-title">The card, month by month</a>',
                 _stat_card([(_usd(flow["net"], cents=False, signed=True), "net, all items"),
                             (_usd(flow["coreNet"], cents=False, signed=True), "net, core only"),
                             (_usd(went["cardPaydown"], cents=False), "card paid down")]))
    bonus = flow.get("bonus", 0.0)
    metrics = _metrics([
        ("Net cash flow", _usd(flow["net"], signed=True), f"{_usd(flow['inflowTotal'])} in · {_usd(flow['outflowTotal'])} out"),
        ("Core cash flow", _usd(flow["coreNet"], signed=True),
         f"Without {_usd(one_in)} one-off income and {_usd(one_out)} one-off spending"
         + (f" · {_usd(flow['coreNetWithoutBonus'], signed=True)} without the {_usd(bonus)} bonus" if bonus else "")),
        ("Card interest and fees", _usd(interest), f"{interest / flow['coreInflow'] * 100:.1f}% of core income this month"),
        ("Debt payments", _usd(flow["debtPayments"]), "Card interest plus vehicle, personal and student loan payments"),
    ])
    rows = ([(r["group"] + (" (one-off)" if r["oneOff"] else ""), r["amount"], PALE_GREEN if r["oneOff"] else GREEN, "in")
             for r in sorted(flow["inflows"], key=lambda r: -r["amount"])]
            + [(r["group"] + (" (one-off)" if r["oneOff"] else ""), -r["amount"], GREY if r["oneOff"] else RED, "")
               for r in sorted(flow["outflows"], key=lambda r: -r["amount"])])
    month_chart = _hbars("finance-cash-month", f"Money in and out by group, {_span(flow)} ($)",
                         "Bars right of the line are income; bars left of it are spending. One-off items are muted. "
                         "Card purchases count when they are made, so card payments are not counted again.",
                         [(label, value, colour, "") for label, value, colour, _ in rows])
    month_table = _table(f"Income and spending by group, {_span(flow)}.", ["Group", "Direction", "Amount", "One-off"],
                         [[r["group"], "In", _usd(r["amount"]), "Yes" if r["oneOff"] else "No"] for r in flow["inflows"]]
                         + [[r["group"], "Out", _usd(r["amount"]), "Yes" if r["oneOff"] else "No"] for r in flow["outflows"]],
                         "finance-cash-month-table")
    went_chart = _hbars("finance-cash-went", "Where the month's net cash went ($)",
                        "The net of income and spending equals the card balance paid down, plus the change in chequing, plus money invested.",
                        [("Card balance paid down", went["cardPaydown"], BLUE, ""), ("Left in chequing", went["chequingChange"], BLUE, ""),
                         ("Invested", went["invested"], BLUE, "")]
                        + ([("Card payments not yet posted", went["paymentsInTransit"], GREY, "")] if went["paymentsInTransit"] else []))
    months = fin["cardMonths"]
    card_chart = _columns("finance-card-months", "Card: purchases, interest and fees, and payments by month ($)",
                          "Three bars per month: purchases, interest and fees charged, and payments made. "
                          "A month where payments are shorter than the other two bars added to the balance.",
                          [_short_month(m["month"]) + ("" if m["complete"] else "*") for m in months],
                          [("Purchases", BLUE, [m["purchases"] for m in months]),
                           ("Interest and fees", RED, [m["interest"] + m["fees"] for m in months]),
                           ("Payments", GREEN, [m["payments"] for m in months])])
    card_table = _table("Card by month. * marks a month the export covers only in part.",
                        ["Month", "Purchases", "Interest", "Fees", "Payments", "Change in balance"],
                        [[_month_name(m["month"]) + ("" if m["complete"] else " *"), _usd(m["purchases"]), _usd(m["interest"]),
                          _usd(m["fees"]), _usd(m["payments"]), _usd(m["netChange"], signed=True)] for m in months],
                        "finance-card-months-table")
    total = sum(r["amount"] for r in window["groups"])
    groups = sorted(window["groups"], key=lambda r: -r["amount"])
    group_chart = _hbars("finance-card-groups", f"Card spending by group, {window['from']} to {window['to']} ($)",
                         "Twelve months of card charges by group, largest first, with each group's share of the total.",
                         [(r["group"], r["amount"], RED if r["group"] == "Interest & Card Fees" else VIOLET,
                           f"{r['amount'] / total * 100:.0f}%") for r in groups])
    rule_met = flow["coreNet"] >= 0
    rule = (f'<p><strong>Budget rule:</strong> core cash flow should not be negative. {_e(_span(flow))}: '
            f'<strong>{_e(_usd(flow["coreNet"], signed=True))}</strong>, so the rule was {"met" if rule_met else "missed"}.</p>')
    notes = _notes([
        "Core cash flow leaves out items marked one-off: the insurance settlement, a refunded loan payment and a family repayment.",
        *([f"The twice-yearly bonus ({_usd(bonus)}) counts as core income. Without it the month ran {_usd(flow['coreNetWithoutBonus'], signed=True)}."] if bonus else []),
        "Loan payments are counted in full as spending; the split between principal and interest is not in the exports.",
        "Rent and the family repayment are e-Transfers; the owner confirmed both labels.",
        f"The chequing export starts {fin['window']['chequingFrom']}, so earlier months show the card only.",
    ])
    return _page("Cash-Flow-and-Budgeting", hero, SOURCE_NOTE, metrics, [
        _section("01", "This month", "What came in and what went out.", "cash-month-title", month_chart + month_table),
        _section("02", "The surplus", "Where the net cash ended up.", "cash-went-title", went_chart),
        _section("03", "The card", "Purchases, interest and payments, month by month.", "cash-card-title", card_chart + card_table),
        _section("04", "Twelve months", "Card spending by group.", "cash-groups-title", group_chart),
        *([_section("05", "How it was paid", "In person, online, subscriptions and fixed bills.", "cash-channels-title", _channels_view(fin["channels"]))]
          if fin.get("channels", {}).get("channels") else []),
        _section("06", "Budget", "The rule, and how the numbers are counted.", "cash-rule-title", rule + notes),
    ])


def _channels_view(data: dict[str, Any]) -> str:
    """Spending by how it was paid, with average ticket size, and the same group bought both ways."""
    colours = {"In person": GREEN, "Online": BLUE, "Subscriptions": VIOLET, "Fixed, bills & debt": GREY}
    channels = data["channels"]
    total = sum(c["total"] for c in channels) or 1.0
    chart = _hbars("finance-channels", f"Spending by how it was paid, {data['from']} to {data['to']} ($)",
                   "Card and chequing spending split four ways, with the share of the total and the typical charge.",
                   [(c["channel"], c["total"], colours[c["channel"]], f"{c['total'] / total * 100:.0f}% · {c['count']} charges · median {_usd(c['median'])}")
                    for c in channels])
    table = _table("Each way of paying: how often, how much in all, and how big a typical charge was.",
                   ["How it was paid", "Charges", "Total", "Average charge", "Median charge", "Largest group"],
                   [[c["channel"], c["count"], _usd(c["total"]), _usd(c["average"]), _usd(c["median"]),
                     max(c["groups"], key=lambda g: g["amount"])["group"] if c["groups"] else ""] for c in channels], "finance-channels-table")
    months = channels[0]["months"]
    month_chart = _columns("finance-channel-months", "Spending each month by how it was paid ($)", "One group of bars per month.",
                           [_short_month(m["month"]) for m in months],
                           [(c["channel"], colours[c["channel"]], [m["amount"] for m in c["months"]]) for c in channels])
    same = data.get("sameGroup", [])
    compare = ""
    notes = ["In person means the card or debit was used at a till; that is every charge that is not a subscription, a known online "
             "merchant, or a fixed bill or debt payment.",
             "A subscription is a merchant charged the same amount, within a dollar, in three or more months.",
             "Uber rides and Uber Eats count as online: they are paid in an app, not at a till.",
             "Correct any merchant with a \"channels\" entry in records/finances/private/rules.json."]
    if same:
        compare = _table("The same kind of purchase made in person and online: count and average charge.",
                         ["Group", "In person: charges", "In person: average", "Online: charges", "Online: average"],
                         [[g["group"], g["inPersonCount"], _usd(g["inPersonAverage"]), g["onlineCount"], _usd(g["onlineAverage"])] for g in same],
                         "finance-channels-same")
        cheaper = [g for g in same if g["inPersonAverage"] < g["onlineAverage"]]
        notes.insert(0, f"In {len(cheaper)} of {len(same)} groups bought both ways, the average in-person charge was smaller than the online one.")
    return chart + table + month_chart + compare + _notes(notes)


def _holding_value(holding: dict[str, Any]) -> float:
    if holding.get("value") is not None:
        return float(holding["value"])
    return round(holding["cost"] * (1 + holding.get("reportedChangePct", 0.0) / 100), 2)


def _holding_date(holding: dict[str, Any]) -> str:
    return holding.get("valuedOn") or holding.get("reportedOn") or ""


def _position(fin: dict[str, Any]) -> dict[str, Any]:
    """Counted assets and debts today, each with the basis for its number."""
    credit, flow = fin["credit"], fin["cashFlow"][-1]
    estimate = credit.get("cardEstimate")
    assets = [("Chequing", flow["chequingClosing"], f"Balance on {flow['through']}")]
    for holding in fin["holdings"]:
        value = _holding_value(holding)
        assets.append((holding["label"], value,
                       f"Cost {_usd(holding['cost'])}, {(value / holding['cost'] - 1) * 100:+.1f}% on {_holding_date(holding)}: {holding['valueSource'].lower()}"))
    debts = []
    for account in credit["accounts"]:
        if not account["balance"]:
            continue
        if account["role"] == "card" and estimate:
            debts.append((account["label"], estimate["balance"],
                          f"Estimate: {_usd(account['balance'], cents=False)} reported {estimate['reportedOn']}, then every card row to {estimate['asOf']}"))
        else:
            debts.append((account["label"], float(account["balance"]), f"As reported {account['reported']}"))
    return {"assets": assets, "debts": debts, "net": sum(v for _, v, _ in assets) - sum(v for _, v, _ in debts)}


def net_worth_body(fin: dict[str, Any]) -> str:
    credit = fin.get("credit")
    if not credit:
        hero = _hero("Finances / Net worth", "No credit report yet", "What is owed,<br>what is <em>owned.</em>",
                     "This page fills in once a credit report has been imported.", "", "")
        return _page("Savings-and-Net-Worth", hero, SOURCE_NOTE, "", [_section(
            "01", "Waiting", "No credit report has been imported.", "worth-empty-title",
            '<p class="sports-note">Put a credit report PDF in records/finances/private/credit/ and run the finance import again.</p>')])
    history = credit["debtHistory"]
    peak, last, first = max(history, key=lambda r: r["total"]), history[-1], history[0]
    estimate = credit["cardEstimate"]
    card = next(a for a in credit["accounts"] if a["role"] == "card")
    position = _position(fin)
    used_now, used_then = estimate["balance"] / estimate["limit"] * 100, card["balance"] / card["limit"] * 100
    deck = (f"Reported debt was {_usd(peak['total'], cents=False)} at its peak in {_month_name(peak['month'])} and "
            f"{_usd(last['total'], cents=False)} in {_month_name(last['month'])}. Savings start from zero.")
    hero = _hero("Finances / Net worth", f"Credit report of {credit['asOf']}", "What is owed,<br>what is <em>owned.</em>", deck,
                 '<a class="button primary" href="#worth-history-title">Debt since 2020</a>'
                 '<a class="button ghost" href="#worth-position-title">Position today</a>',
                 _stat_card([(str(credit["score"]), f"credit score · {credit['band']}"),
                             (_usd(last["total"], cents=False), "reported debt"),
                             (f"{used_now:.0f}%", "card limit in use")]))
    metrics = _metrics([
        ("Reported debt", _usd(last["total"], cents=False), f"{_month_name(last['month'])} · {_usd(last['total'] - peak['total'], cents=False, signed=True)} since the peak"),
        ("Credit score", f"{credit['score']} · {credit['band']}", f"Equifax, as of {credit['asOf']}"),
        ("Card limit in use", f"{used_now:.0f}%", f"Estimate for {estimate['asOf']}; the report showed {used_then:.0f}%"),
        ("Counted net position", _usd(position["net"], cents=False, signed=True), "Counted assets minus counted debts; vehicles left out"),
    ])
    chart = _line("finance-debt-history", "Total reported debt by month ($)",
                  f"Sum of the balances lenders reported each month, from {_month_name(first['month'])} to {_month_name(last['month'])}.",
                  [(r["month"], r["total"]) for r in history],
                  [(first["month"], _usd(first["total"], cents=False)), (peak["month"], f"Peak {_usd(peak['total'], cents=False)}"),
                   (last["month"], _usd(last["total"], cents=False))])
    yearly = [r for r in history if r["month"].endswith("-12") or r is last or r is peak]
    history_table = _table("Reported debt at each year end, at the peak and in the latest month.", ["Month", "Total reported", "Lenders carried forward"],
                           [[_month_name(r["month"]), _usd(r["total"], cents=False), r["carriedAccounts"] or "—"] for r in yearly],
                           "finance-debt-history-table")
    accounts = _table(f"Accounts on the credit report of {credit['asOf']}.",
                      ["Account", "Type", "Balance", "Limit", "Scheduled payment", "Opened", "Last reported"],
                      [[a["label"], a["type"].capitalize(), _usd(a["balance"], cents=False), _usd(a["limit"], cents=False) if a["limit"] else "—",
                        _usd(a["payment"], cents=False) if a["payment"] else "—", a["opened"], a["reported"]] for a in credit["accounts"]],
                      "finance-accounts-table")
    position_chart = _hbars("finance-position", "Counted assets and debts today ($)",
                            "Assets are drawn right of the line and debts left of it.",
                            [(label, value, GREEN, "") for label, value, _ in position["assets"]]
                            + [(label, -value, RED, "") for label, value, _ in position["debts"]])
    position_table = _table("Counted position and the basis for each number.", ["Item", "Side", "Amount", "Basis"],
                            [[label, "Asset", _usd(value), basis] for label, value, basis in position["assets"]]
                            + [[label, "Debt", _usd(value), basis] for label, value, basis in position["debts"]]
                            + [["Net of counted items", "", _usd(position["net"], signed=True), "Assets minus debts above"]],
                            "finance-position-table")
    previous = next((a for a in credit["accounts"] if a["role"] == "previous-vehicle" and a["balance"]), None)
    notes = _notes(([f"The loan on the previous car stays at its reported {_usd(previous['balance'], cents=False)} until the next credit report. "
                     "A payment was refunded after the insurance settlement, which suggests the loan is closed."]
                    if previous else [])
                   + ["Financing on the current vehicle is not on this credit report, so it is not counted until the next one. Neither vehicle is counted as an asset.",
                      "A month a lender did not report keeps that lender's last reported balance; the table shows how many were carried.",
                      "The card estimate applies every purchase, charge and payment dated after the report to the reported balance."])
    return _page("Savings-and-Net-Worth", hero, SOURCE_NOTE, metrics, [
        _section("01", "History", "Reported debt since 2020.", "worth-history-title", chart + history_table),
        _section("02", "Accounts", "What each lender reported.", "worth-accounts-title", accounts),
        _section("03", "Today", "Counted position, with the basis for each number.", "worth-position-title", position_chart + position_table + notes),
    ])


def investing_body(fin: dict[str, Any]) -> str:
    flow, holdings = fin["cashFlow"][-1], fin["holdings"]
    cost = sum(h["cost"] for h in holdings)
    value = sum(_holding_value(h) for h in holdings)
    goal = next((g for g in fin["goals"] if g.get("target")), None)
    deck = (f"{_usd(cost, cents=False)} invested so far, in {len(holdings)} holding{'s' if len(holdings) != 1 else ''}. "
            "No registered account is open yet; opening the TFSA is the next step.")
    hero = _hero("Finances / Investing", "Starting point", "A first position,<br>and an empty <em>TFSA.</em>", deck,
                 '<a class="button primary" href="#invest-holdings-title">Holdings</a>'
                 '<a class="button ghost" href="../Financial-Goals-and-Milestones/index.html">Goals ↗</a>',
                 _stat_card([(_usd(cost, cents=False), "cost"), (_usd(value, cents=False), "estimated value"),
                             (_usd(goal["current"] or 0, cents=False) if goal else "—", "in the TFSA")]))
    metrics = _metrics([
        ("Invested at cost", _usd(cost), f"{len(holdings)} holding{'s' if len(holdings) != 1 else ''}"),
        ("Estimated value", _usd(value), f"{(value / cost - 1) * 100:+.1f}% · owner's reading, not a statement" if cost else "No holdings"),
        ("Sent to the brokerage", _usd(flow["investmentContributions"]), f"{_span(flow)} · {_usd(flow['investmentWithdrawals'])} came back"),
        ("TFSA", f"{_usd(goal['current'] or 0, cents=False)} of {_usd(goal['target'], cents=False)}" if goal else "—", goal["status"] if goal else ""),
    ])
    table = _table("Holdings, as the owner reported them.", ["Holding", "Account", "Cost", "Value", "Change", "Valued on", "Pays a distribution"],
                   [[h["label"], h["account"], _usd(h["cost"]), _usd(_holding_value(h)), f"{(_holding_value(h) / h['cost'] - 1) * 100:+.1f}%",
                     _holding_date(h), "Yes" if h.get("paysDistribution") else "No"] for h in holdings], "finance-holdings-table")
    flows = _hbars("finance-invest-flows", f"Transfers between chequing and the brokerage, {_span(flow)} ($)",
                   "Money sent to the brokerage, money returned to chequing, and the net amount that stayed invested.",
                   [("Sent to the brokerage", flow["investmentContributions"], BLUE, ""),
                    ("Returned to chequing", -flow["investmentWithdrawals"], GREY, ""),
                    ("Stayed invested", flow["whereItWent"]["invested"], GREEN, "")])
    notes = _notes(["Values are the owner's own reading until a brokerage statement is imported; distributions received are not counted yet.",
                    "Once the TFSA is open, contributions, room used and the balance will be tracked here month by month."])
    return _page("Investing-and-Portfolio", hero, SOURCE_NOTE, metrics, [
        _section("01", "Holdings", "What is held, and what it cost.", "invest-holdings-title", table),
        _section("02", "Flows", "What moved in and out this month.", "invest-flows-title", flows + notes),
    ])


def _stub_lines(stub: dict[str, Any]) -> dict[str, float]:
    """Income tax, CPP and EI on the stub, whatever order the lines are in."""
    out = {"incomeTax": 0.0, "cpp": 0.0, "ei": 0.0}
    for line in stub["taxes"]:
        label = line["label"].lower()
        key = "cpp" if label.startswith("cpp") else "ei" if label.startswith("ei") else "incomeTax"
        out[key] += line["amount"]
    return out


def _tax_view(fin: dict[str, Any]) -> dict[str, Any]:
    """Everything the tax estimate needs, worked out once from the pay stub."""
    stub = fin["payStub"]
    lines = _stub_lines(stub)
    periods = {"weekly": 52, "biweekly": 26, "monthly": 12}.get(stub.get("frequency", "weekly"), 52)
    formula = tax_estimate.pay_period(stub["gross"], lines["cpp"], lines["ei"], periods)
    year = int(stub["payDate"][:4])
    ei = tax_estimate.PARAMETERS[2026]["ei"]
    scenarios = [("Regular hours all year, no overtime", stub["regularRate"] * stub["regularHours"] * periods),
                 ("This pay repeated all year", stub["gross"] * periods)]
    ceiling = None
    if lines["ei"] and abs(lines["ei"] - stub["gross"] * ei["rate"]) < 0.02:
        # Full EI on this pay means the year's insurable pay had not reached the ceiling after it.
        left = (date(year, 12, 31) - date.fromisoformat(stub["payDate"])).days // (365 // periods)
        ceiling = ei["ceiling"] + left * stub["gross"]
        scenarios.insert(0, (f"Most {year} can reach, judging by the EI line", ceiling))
    for slip in fin.get("taxSlips", []):
        scenarios.append((f"{slip['year']} T4 income under 2026 rules", slip["employmentIncome"]))
    rows = [(label, tax_estimate.annual(income), tax_estimate.marginal_rates(income)) for label, income in scenarios]
    return {"stub": stub, "lines": lines, "periods": periods, "formula": formula, "rows": rows, "ceiling": ceiling,
            "annualised": tax_estimate.marginal_rates(stub["gross"] * periods),
            "likely": tax_estimate.marginal_rates(ceiling) if ceiling else None}


def _pct(value: float, places: int = 1) -> str:
    return f"{value * 100:.{places}f}%"


def income_body(fin: dict[str, Any]) -> str:
    stub, flow = fin["payStub"], fin["cashFlow"][-1]
    tax = _tax_view(fin)
    taxes = sum(t["amount"] for t in stub["taxes"])
    other = sum(t["amount"] for t in stub["otherDeductions"])
    deposits = flow["payDeposits"]
    bonus = flow.get("bonus", 0.0)
    hours = stub["regularHours"] + stub["overtimeHours"]
    base_year = stub["regularRate"] * stub["regularHours"] * tax["periods"]
    deck = (f"The {stub['payDate']} stub: {hours:g} hours, {_usd(stub['gross'])} gross, {_usd(stub['net'])} deposited. "
            f"{len(deposits)} deposits arrived in {_span(flow)}" + (f", one of them the {_usd(bonus)} bonus." if bonus else "."))
    hero = _hero("Finances / Income", f"Pay stub of {stub['payDate']}", "Gross pay,<br>and what <em>arrives.</em>", deck,
                 '<a class="button primary" href="#income-stub-title">The pay stub</a>'
                 '<a class="button ghost" href="#income-deposits-title">Deposits this month</a>'
                 '<a class="button ghost" href="#income-slips-title">Tax slips</a>',
                 _stat_card([(f"${stub['regularRate']:.2f}", "per hour"), (f"{stub['net'] / stub['gross'] * 100:.0f}%", "of gross kept"),
                             (_usd(sum(d["amount"] for d in deposits), cents=False), "deposited this month")]))
    metrics = _metrics([
        ("Hourly rate", f"${stub['regularRate']:.3f}/h", f"Overtime ${stub['overtimeRate']:.3f}/h ({stub['overtimeRate'] / stub['regularRate']:.1f}×)"),
        ("Gross for the week", _usd(stub["gross"]), f"{stub['regularHours']:g} h regular + {stub['overtimeHours']:g} h overtime"),
        ("Take-home", _usd(stub["net"]), f"{stub['net'] / stub['gross'] * 100:.1f}% of gross · ${stub['net'] / hours:.2f} per hour worked"),
        ("Deposited this month", _usd(sum(d["amount"] for d in deposits)),
         f"{len(deposits)} deposits · {_span(flow)}" + (f" · {_usd(bonus)} of it bonus" if bonus else "")),
    ])
    stub_rows = ([("Regular pay", stub["regularPay"], GREEN, f"{stub['regularHours']:g} h"),
                  ("Overtime pay", stub["overtimePay"], GREEN, f"{stub['overtimeHours']:g} h")]
                 + [(t["label"], -t["amount"], RED, f"{t['amount'] / stub['gross'] * 100:.1f}% of gross") for t in stub["taxes"]]
                 + [(t["label"], -t["amount"], AMBER, f"{t['amount'] / stub['gross'] * 100:.1f}% of gross") for t in stub["otherDeductions"]]
                 + [("Deposited", stub["net"], BLUE, f"{stub['net'] / stub['gross'] * 100:.1f}% of gross")])
    stub_chart = _hbars("finance-stub", f"Pay stub of {stub['payDate']}: pay, deductions and deposit ($)",
                        "Pay is drawn right of the line, deductions left of it, and the deposit last.", stub_rows)
    stub_table = _table(f"Pay stub of {stub['payDate']}.", ["Line", "Amount", "Share of gross"],
                        [[label, _usd(abs(value)), f"{abs(value) / stub['gross'] * 100:.1f}%"] for label, value, _, _ in stub_rows]
                        + [["Income tax, CPP and EI, total", _usd(taxes), f"{taxes / stub['gross'] * 100:.1f}%"],
                           ["Food at work, total", _usd(other), f"{other / stub['gross'] * 100:.1f}%"]], "finance-stub-table")

    def deposit_label(item: dict[str, Any], number: int) -> str:
        day = date.fromisoformat(item["date"])
        return f"{day:%b} {day.day}" + (" (bonus)" if item.get("bonus") else f" ({number})" if number else "")

    deposit_chart = _hbars("finance-deposits", f"Pay deposits, {_span(flow)} ($)",
                           "Each deposit from the employer, in date order. The bonus is drawn in a second colour.",
                           [(deposit_label(d, n), d["amount"], AMBER if d.get("bonus") else GREEN, "") for d, n in _numbered(deposits)])
    slips = fin.get("taxSlips", [])
    slip_rows = []
    for slip in slips:
        income = slip["employmentIncome"]
        kept = income - slip["incomeTaxDeducted"] - slip["cpp"] - slip["ei"] - slip.get("pensionContributions", 0.0)
        slip_rows += [
            [f"{slip['year']} · Employment income (box 14)", _usd(income), "100.0%"],
            [f"{slip['year']} · Income tax deducted (box 22)", _usd(slip["incomeTaxDeducted"]), _pct(slip["incomeTaxDeducted"] / income)],
            [f"{slip['year']} · CPP (box 16)", _usd(slip["cpp"]), _pct(slip["cpp"] / income)],
            [f"{slip['year']} · EI (box 18)", _usd(slip["ei"]), _pct(slip["ei"] / income)],
            [f"{slip['year']} · Pension plan contributions (box 20)", _usd(slip.get("pensionContributions", 0.0)), _pct(slip.get("pensionContributions", 0.0) / income)],
            [f"{slip['year']} · Left after those four", _usd(kept), _pct(kept / income)],
            [f"{slip['year']} · Pension adjustment (box 52)", _usd(slip.get("pensionAdjustment", 0.0)), "Reduces next year's RRSP room"],
        ]
    slip_table = (_table("T4 slips on file.", ["Line", "Amount", "Share of income"], slip_rows, "finance-slips-table")
                  if slip_rows else '<p class="sports-note">No tax slip on file yet.</p>')
    notes = _notes([
        f"At {stub['regularHours']:g} hours a week for {tax['periods']} weeks the regular rate comes to {_usd(base_year, cents=False)} a year before overtime and bonuses. That is arithmetic, not a forecast.",
        f"Both payroll deductions below the taxes are food at work: {_usd(other)} this week.",
        *([f"The {slips[-1]['year']} slip shows {_usd(slips[-1].get('pensionContributions', 0.0))} of pension contributions; the latest stub has no pension line."]
          if slips and slips[-1].get("pensionContributions") else []),
        "The stub's single income-tax line covers federal and Ontario tax together; the Tax and costs page splits it.",
    ])
    return _page("Income-and-Compensation", hero, SOURCE_NOTE, metrics, [
        _section("01", "One week", "From gross pay to the deposit.", "income-stub-title", stub_chart + stub_table),
        _section("02", "The month", "Deposits as they arrived.", "income-deposits-title", deposit_chart),
        _section("03", "Tax slips", "What the last full year looked like.", "income-slips-title", slip_table + notes),
    ])


def _numbered(deposits: list[dict[str, Any]]) -> list[tuple[dict[str, Any], int]]:
    """Pair each deposit with 1, 2, ... when its date repeats, else 0, so same-day bars stay distinct."""
    counts: dict[str, int] = {}
    for d in deposits:
        counts[d["date"]] = counts.get(d["date"], 0) + 1
    seen: dict[str, int] = {}
    out = []
    for d in deposits:
        seen[d["date"]] = seen.get(d["date"], 0) + 1
        out.append((d, seen[d["date"]] if counts[d["date"]] > 1 else 0))
    return out


def tax_cost_body(fin: dict[str, Any]) -> str:
    stub, window, months, tools = fin["payStub"], fin["cardWindow"], fin["cardMonths"], fin["aiTools"]
    tax = _tax_view(fin)
    lines, formula = tax["lines"], tax["formula"]
    debt_cost = window["interest"] + window["fees"]
    full = [m for m in months if m["complete"]] or months
    first, last = full[0], months[-1]
    goal = next((g for g in fin["goals"] if g.get("target")), None)
    by_group = {r["group"]: r["amount"] for r in window["groups"]}
    recurring = [(g, by_group.get(g, 0.0)) for g in ("Interest & Card Fees", "Streaming, Music & Software", "Fitness & Sport",
                                                      "Phone & Internet", "AI & Developer Tools", "Financial Services")]
    food = sum(t["amount"] for t in stub["otherDeductions"])
    gap = lines["incomeTax"] - formula["total"]
    deck = (f"Card interest and fees cost {_usd(debt_cost)} in twelve months"
            + (f", about the size of the {_usd(goal['target'], cents=False)} savings goal. " if goal else ". ")
            + f"Income tax took {_pct(lines['incomeTax'] / stub['gross'])} of the latest gross pay, and the next overtime dollar "
              f"is withheld at {_pct(tax['annualised']['incomeTax'])}.")
    hero = _hero("Finances / Tax and costs", f"{window['from']} to {window['to']}", "What it costs<br>to <em>carry</em> it.", deck,
                 '<a class="button primary" href="#cost-tax-title">The tax estimate</a>'
                 '<a class="button ghost" href="#cost-debt-title">Cost of the card</a>'
                 '<a class="button ghost" href="#cost-tools-title">AI and developer tools</a>',
                 _stat_card([(_usd(debt_cost, cents=False), "card interest and fees, 12 months"),
                             (_pct(lines["incomeTax"] / stub["gross"], 0), "of gross to income tax"),
                             (_usd(tools["total"], cents=False), "AI and developer tools, 12 months")]))
    metrics = _metrics([
        ("Income tax on the stub", _usd(lines["incomeTax"]),
         f"Estimate: {_usd(formula['federal'])} federal + {_usd(formula['ontario'])} Ontario = {_usd(formula['total'])}"),
        ("Tax on the next overtime dollar", _pct(tax["annualised"]["incomeTax"]),
         "As withheld, treating this week as the whole year" + (f" · about {_pct(tax['likely']['incomeTax'])} on the year's likely income" if tax["likely"] else "")),
        ("Card interest and fees", _usd(debt_cost), f"Twelve months · {_usd(last['interest'])} in {_month_name(last['month'])}, {_usd(first['interest'])} in {_month_name(first['month'])}"),
        ("AI and developer tools", _usd(tools["total"]), f"Twelve months · {_usd(tools['months'][-1]['amount'])} in {_month_name(months[-1]['month'])}"),
    ])

    # 01 The stub's tax line, split.
    split_chart = _hbars("finance-tax-split", f"Income tax for the {stub['payDate']} pay: estimate and amount withheld ($)",
                         "Federal and Ontario income tax by the payroll formula, their sum, and the single amount the stub shows.",
                         [("Federal (estimate)", formula["federal"], BLUE, _pct(formula["federal"] / stub["gross"]) + " of gross"),
                          ("Ontario (estimate)", formula["ontario"], VIOLET, _pct(formula["ontario"] / stub["gross"]) + " of gross"),
                          ("Estimate, total", formula["total"], GREY, ""),
                          ("Withheld on the stub", lines["incomeTax"], RED, _pct(lines["incomeTax"] / stub["gross"]) + " of gross")])
    split_note = _notes([
        f"The estimate is {_usd(abs(gap))} {'above' if gap < 0 else 'below'} the amount withheld. A gap that size usually means the employer's payroll has a "
        "claim amount above the basic one, or a pre-tax deduction that this stub does not show.",
        f"Payroll taxes one pay as if every pay of the year were the same: {_usd(stub['gross'])} a week is treated as {_usd(formula['annualTaxable'], cents=False)} of taxable income a year.",
        f"CPP was {_usd(lines['cpp'])} and EI {_usd(lines['ei'])}; both stop for the year once their ceilings are reached.",
    ])
    # 02 A year at different incomes.
    year_table = _table("A year of employment income under 2026 rules. Ontario includes the surtax and the health premium.",
                        ["Scenario", "Income", "Federal tax", "Ontario tax", "Income tax", "Average rate", "CPP + EI", "Take-home", "Tax on the next $100"],
                        [[label, _usd(a["income"], cents=False), _usd(a["federal"], cents=False), _usd(a["ontario"], cents=False),
                          _usd(a["incomeTax"], cents=False), _pct(a["averageTaxRate"]), _usd(a["cpp"] + a["ei"], cents=False),
                          _usd(a["net"], cents=False), _pct(m["incomeTax"])] for label, a, m in tax["rows"]], "finance-tax-year-table")
    year_chart = _hbars("finance-tax-year", "Income tax for a year at each income ($)",
                        "Federal plus Ontario income tax for each scenario in the table, with the average rate.",
                        [(label, a["incomeTax"], RED, _pct(a["averageTaxRate"]) + " of income") for label, a, _ in tax["rows"]],
                        fmt=lambda v: _usd(v, cents=False))
    year_notes = []
    if tax["ceiling"]:
        upper = tax["rows"][0][1]
        year_notes.append(
            f"EI was still deducted in full on the {stub['payDate']} pay. It stops at {_usd(tax_estimate.PARAMETERS[2026]['ei']['ceiling'], cents=False)} of insurable pay, "
            f"so this year's pay from this employer is at most about {_usd(tax['ceiling'], cents=False)}. At that income the year's tax is about "
            f"{_usd(upper['incomeTax'], cents=False)} ({_pct(upper['averageTaxRate'])}), while this pay was withheld at {_pct(lines['incomeTax'] / stub['gross'])}.")
        year_notes.append("If most pays this year were withheld like this one, more was withheld than the year's tax, and the difference comes back as a refund. "
                          "The year-to-date figures on the stub would settle the amount.")
    year_notes += ["Disability benefits can be taxable depending on who paid the premiums; they are not in these scenarios.",
                   "An estimate for planning, not a tax return: employment income only, basic personal amounts only."]
    # 03 Overtime.
    rate = stub["overtimeRate"]
    overtime_rows = [["Withheld on the paycheque (this week treated as the whole year)", _pct(tax["annualised"]["incomeTax"]),
                      _usd(rate * (1 - tax["annualised"]["incomeTax"]))]]
    if tax["likely"]:
        overtime_rows += [["Income tax actually owed at the year's likely income", _pct(tax["likely"]["incomeTax"]), _usd(rate * (1 - tax["likely"]["incomeTax"]))],
                          ["The same, with CPP and EI still being deducted", _pct(tax["likely"]["allDeductions"]), _usd(rate * (1 - tax["likely"]["allDeductions"]))]]
    overtime_table = _table(f"What one overtime hour at ${rate:.3f} keeps.", ["Basis", "Rate on the hour", "Kept"], overtime_rows, "finance-overtime-table")
    # 04 onward: the cost of debt, tools and recurring charges.
    debt_chart = _columns("finance-interest-months", "Card interest and fees charged each month ($)",
                          "One pair of bars per month: interest charged, and fees charged.",
                          [_short_month(m["month"]) + ("" if m["complete"] else "*") for m in months],
                          [("Interest", RED, [m["interest"] for m in months]), ("Fees", AMBER, [m["fees"] for m in months])])
    tools_chart = _columns("finance-tools-months", "AI and developer tools on the card each month ($)",
                           "One bar per month: subscriptions and credits for AI assistants, AI APIs, cloud services and domains.",
                           [_short_month(m["month"]) for m in tools["months"]],
                           [("AI and developer tools", VIOLET, [m["amount"] for m in tools["months"]])])
    tools_table = _table("AI and developer tools, twelve months, by kind.", ["Kind", "Twelve months", "Share"],
                         [[i["label"], _usd(i["amount"]), f"{i['amount'] / tools['total'] * 100:.0f}%"] for i in tools["items"]],
                         "finance-tools-table")
    recurring_table = _table("Groups that are mostly recurring charges, twelve months on the card.", ["Group", "Twelve months", "Per month"],
                             [[g, _usd(v), _usd(v / 12)] for g, v in sorted(recurring, key=lambda kv: -kv[1])], "finance-recurring-table")
    notes = _notes([
        f"Food at work came off the paycheque: {_usd(food)} this week. Forty-eight weeks like it would be {_usd(food * 48, cents=False)}.",
        "The card was over its limit when the credit report was pulled; the over-limit and annual fees are in the fee bars.",
        "Paying the balance down is a guaranteed saving at the card's interest rate, which is why it comes before investing in the goals.",
        "Per-prompt cost, model and token counts are not tracked yet; this page shows what was charged to the card.",
    ])
    p = tax_estimate.PARAMETERS[2026]
    brackets = lambda rows: "; ".join(f"{rate * 100:g}% to {_usd(top, cents=False)}" if top != tax_estimate.INF else f"{rate * 100:g}% above"
                                      for top, rate in rows)
    parameter_table = _table("The 2026 figures behind the estimate.", ["Figure", "Value"], [
        ["Federal brackets", brackets(p["federal"]["brackets"])],
        ["Federal basic personal amount", _usd(p["federal"]["basicPersonal"], cents=False)],
        ["Canada employment amount", _usd(p["federal"]["employmentAmount"], cents=False) + " (2025's amount indexed 2.0%; not confirmed)"],
        ["Ontario brackets", brackets(p["ontario"]["brackets"])],
        ["Ontario basic personal amount", _usd(p["ontario"]["basicPersonal"], cents=False)],
        ["Ontario surtax", " and ".join(f"{rate * 100:g}% of basic Ontario tax over {_usd(top, cents=False)}" for top, rate in p["ontario"]["surtax"])],
        ["Ontario Health Premium", "Up to $900 a year, by taxable income band"],
        ["CPP", f"{p['cpp']['rate'] * 100:g}% from {_usd(p['cpp']['exemption'], cents=False)} to {_usd(p['cpp']['ceiling'], cents=False)} (most {_usd(p['cpp']['max'])}); "
                f"then {p['cpp']['secondRate'] * 100:g}% to {_usd(p['cpp']['secondCeiling'], cents=False)} (most {_usd(p['cpp']['secondMax'])})"],
        ["EI", f"{p['ei']['rate'] * 100:g}% to {_usd(p['ei']['ceiling'], cents=False)} (most {_usd(p['ei']['max'])})"],
    ], "finance-tax-parameters-table")
    sources = ('<p class="sports-note">Rates checked on 2026-11-28 against: '
               + "; ".join(f'<a href="{_e(url)}" rel="noopener">{_e(label)}</a>' for label, url in tax_estimate.SOURCES)
               + ". The stub's EI line is exactly 1.63% of gross, which matches the 2026 rate.</p>")
    return _page("Tax-and-Cost-Optimization", hero, SOURCE_NOTE, metrics, [
        _section("01", "Income tax", "The stub's one tax line, split.", "cost-tax-title", split_chart + split_note),
        _section("02", "The year", "Tax at the incomes this year could reach.", "cost-year-title", year_chart + year_table + _notes(year_notes)),
        _section("03", "Overtime", "What an overtime hour keeps.", "cost-overtime-title", overtime_table),
        _section("04", "Debt", "What the card balance costs each month.", "cost-debt-title", debt_chart),
        _section("05", "Tools", "AI and developer tools.", "cost-tools-title", tools_chart + tools_table),
        _section("06", "Recurring", "Groups that repeat every month.", "cost-recurring-title", recurring_table + notes),
        _section("07", "Rates", "The figures the estimate uses.", "cost-rates-title", parameter_table + sources),
    ])


def goals_body(fin: dict[str, Any]) -> str:
    flow, score = fin["cashFlow"][-1], finance_score(fin)
    goals = fin["goals"]
    savings = next((g for g in goals if g.get("target")), None)
    open_items = [m for m in fin["milestones"] if not m["done"]]
    deck = ((f"First goal: {_usd(savings['target'], cents=False)} in a TFSA before the move abroad. " if savings else "")
            + f"The Finances pillar scores {score['score']} out of 100 on {_month_name(score['month'])}'s numbers.")
    hero = _hero("Finances / Goals", f"{len(open_items)} open milestones", "A first goal,<br>and the <em>rule.</em>", deck,
                 '<a class="button primary" href="#goals-list-title">Goals</a>'
                 '<a class="button ghost" href="#goals-score-title">How the score is built</a>',
                 _stat_card([(f"{score['score']}", "pillar score / 100"),
                             (f"{(savings['current'] or 0) / savings['target'] * 100:.0f}%" if savings else "—", "of the savings goal"),
                             (str(len(open_items)), "open milestones")]))
    metrics = _metrics([
        ("Savings goal", f"{_usd(savings['current'] or 0, cents=False)} of {_usd(savings['target'], cents=False)}" if savings else "—",
         savings["status"] if savings else ""),
        ("Budget rule", "Met" if flow["coreNet"] >= 0 else "Missed", f"Core cash flow {_usd(flow['coreNet'], signed=True)} · {_span(flow)}"),
        ("Finances pillar", f"{score['score']} / 100 pts", f"Mean of {len(score['parts'])} equally weighted parts"),
        ("Open milestones", str(len(open_items)), open_items[0]["title"] if open_items else "None"),
    ])
    goal_rows = []
    for goal in goals:
        if goal.get("target"):
            goal_rows.append([goal["title"], _usd(goal["target"], cents=False), _usd(goal["current"] or 0, cents=False),
                              f"{(goal['current'] or 0) / goal['target'] * 100:.0f}%", goal["status"]])
        else:
            goal_rows.append([goal["title"], "$0 or better", _usd(flow["coreNet"], signed=True), "Met" if flow["coreNet"] >= 0 else "Missed",
                              f"{_span(flow)}"])
    goal_table = _table("Goals and where each stands.", ["Goal", "Target", "Now", "Progress", "Status"], goal_rows, "finance-goals-table")
    milestone_table = _table("Milestones, in order.", ["When", "Milestone", "Done"],
                             [[m["when"], m["title"], "Yes" if m["done"] else "Not yet"] for m in fin["milestones"]], "finance-milestones-table")
    score_chart = _hbars("finance-score-parts", f"Finances pillar score by part, {_month_name(score['month'])} (points out of 100)",
                         "Each part is a straight line between a stated worst and best value. The pillar score is their mean.",
                         [(p["name"], p["points"], GREEN if p["points"] >= 70 else AMBER if p["points"] >= 40 else RED, "") for p in score["parts"]],
                         fmt=lambda v: f"{v:.0f} pts")
    score_table = _table("How each part of the score is read.", ["Part", "Points", "Reading", "Scale"],
                         [[p["name"], f"{p['points']:.1f}", p["reading"], p["scale"]] for p in score["parts"]], "finance-score-table")
    notes = _notes(["The scales and the equal weights are a first draft and are meant to be changed.",
                    "The score uses the latest month only, so one unusual month moves it a lot."])
    return _page("Financial-Goals-and-Milestones", hero, SOURCE_NOTE, metrics, [
        _section("01", "Goals", "What the money is for.", "goals-list-title", goal_table),
        _section("02", "Milestones", "The next steps, in order.", "goals-milestones-title", milestone_table),
        _section("03", "Score", "How the Finances pillar score is built.", "goals-score-title", score_chart + score_table + notes),
    ])


FINANCE_PAGES = {
    "Cash-Flow-and-Budgeting": ("Cash flow & budgeting", cash_flow_body),
    "Savings-and-Net-Worth": ("Savings & net worth", net_worth_body),
    "Investing-and-Portfolio": ("Investing & portfolio", investing_body),
    "Income-and-Compensation": ("Income & compensation", income_body),
    "Tax-and-Cost-Optimization": ("Tax & cost optimization", tax_cost_body),
    "Financial-Goals-and-Milestones": ("Financial goals & milestones", goals_body),
}


def pillar_fragment(fin: dict[str, Any]) -> str:
    """The Finances card readout on the Overall Performance page, shown once the vault is open."""
    score, flow, credit = finance_score(fin), fin["cashFlow"][-1], fin.get("credit") or {}
    debt = (credit.get("debtHistory") or [{"total": 0}])[-1]["total"]
    return (f'<p class="op-pillar-meta"><span class="wb-badge wb-{"up" if score["score"] >= 70 else "warn"}">{score["score"]} / 100 pts</span>'
            f'<span>{_e(_month_name(score["month"]))} · shown to you only</span></p>'
            '<div class="op-pillar-kpis">'
            f'<div><span>Core cash flow</span><strong>{_e(_usd(flow["coreNet"], cents=False, signed=True))} · {_e(_span(flow))}</strong></div>'
            f'<div><span>Reported debt · credit score</span><strong>{_e(_usd(debt, cents=False))} · {_e(credit.get("score", "—"))}</strong></div>'
            '</div>')


def sealed_finance_pages(fin: dict[str, Any]) -> dict[str, str]:
    """Vault name -> HTML fragment: the six pages and the pillar readout."""
    pages = {f"finance/{slug}": render(fin) for slug, (_, render) in FINANCE_PAGES.items()}
    pages["finance/pillar"] = pillar_fragment(fin)
    return pages
