"""Holistic Human Performance Dashboard for Overall-Performance/index.html (1st Layer).

Turns the 1st-layer landing page into a dashboard: the six-pillar hexagon stays in the
hero, and below it the page synthesizes live
Athletics, Health, Sleep, Diet, Coin-Flip, REABS, and Cognitive Daily Tracker telemetry
alongside brainstormed placeholder frameworks for Finances, Stability, and Time, with
direct hyperlinked controls to all 6 2nd-layer topics and 36 3rd-layer destinations.
"""

from __future__ import annotations

import csv
from html import escape
import math
from pathlib import Path
from statistics import mean, pstdev
from typing import Any

from .athletics_views import _chart, _day, _downloads, _e, _metrics, _num, _section
from .atlas import NODES, anchor
from .atlas_views import hex_map
from .coin_flip import mario_coin_floating_badge_html
from .icons import icon_svg
from .vault_views import locked_inline

__all__ = ["load_human_performance", "overall_performance_body", "performance_rows"]


# Brainstormed 3rd-layer KPI & capture ideas across all 6 pillars (explicitly flagged as
# customizable placeholders where live logs do not yet exist).
PILLAR_BLUEPRINT: dict[str, dict[str, tuple[str, str, str]]] = {
    "Overall-Performance/Finances": {
        "Cash-Flow-and-Budgeting": (
            "Placeholder Idea",
            "Net Savings Margin (%) & Monthly Burn Ratio (%)",
            "Track fixed vs. discretionary share of net inflow (no raw dollar exposure required on public site).",
        ),
        "Savings-and-Net-Worth": (
            "Placeholder Idea",
            "Liquid Emergency Runway (months) & Net Worth YoY (%)",
            "Months of baseline living expenses covered by liquid reserves plus quarterly indexed net-worth growth (100 = baseline).",
        ),
        "Investing-and-Portfolio": (
            "Placeholder Idea",
            "Contribution Cadence (%) & Benchmark Alpha (bps)",
            "Share of planned TFSA/FHSA/RRSP contributions executed on schedule and portfolio return vs. global equity index.",
        ),
        "Income-and-Compensation": (
            "Placeholder Idea",
            "Effective Hourly Return ($/h idx) & Career Comp Growth (%)",
            "Indexed compensation growth across engineering roles, consulting, and high-leverage skill investments.",
        ),
        "Tax-and-Cost-Optimization": (
            "Placeholder Idea",
            "Recurring Drag Cut (%/yr) & Tax-Advantaged Share (%)",
            "Subscription/leakage audits, cost-per-hour-of-joy on major purchases, and sheltered account utilization.",
        ),
        "Financial-Goals-and-Milestones": (
            "Placeholder Idea",
            "Milestone Completion (%) & Time-to-Target (months)",
            "Progress bars toward relocation/Europe fund, hardware upgrades, and long-horizon independence checkpoints.",
        ),
    },
    "Overall-Performance/Stability": {
        "Daily-Routines-and-Habits": (
            "Partial Telemetry",
            "Anchor Habit Streak (days) & Routine Hit Rate (%)",
            "Morning/evening anchor completion rate paired with training & dietary log consistency streaks.",
        ),
        "Environment-and-Living": (
            "Placeholder Idea",
            "Workspace Friction Score (1–10) & Reset Cadence (days)",
            "Room/desk orderliness, lighting/ergonomics setup, and commute/errand friction minimization.",
        ),
        "Social-and-Relationships": (
            "Partial Telemetry",
            "Social Fluidity (/10) & Meaningful Touchpoints (hrs/wk)",
            "Combines logged Social Fluidity from daily tracker with intentional time spent with close friends & family.",
        ),
        "Emotional-Regulation": (
            "Partial Telemetry",
            "Composure Index (/10) & Gut-Check Clarity (%)",
            "Derived from inverse Irritability (10 − Irritability), Determination (/10), and Coin-Flip revealed-preference clarity.",
        ),
        "Risk-and-Contingency": (
            "Partial Telemetry",
            "REABS Clearance Rate (%) & Overdue Admin Load (tasks)",
            "Active vs. completed REABS life-admin obligations, document backups, and preventative health/maintenance checks.",
        ),
        "Life-Equilibrium": (
            "Live Composite",
            "6-Pillar Balance Index (0–100 pts) & Pillar Spread (σ pts)",
            "Penalizes extreme neglect in any single life domain so peak output stays sustainable over years.",
        ),
    },
    "Overall-Performance/Time": {
        "Time-Allocation-Ledger": (
            "Partial Telemetry",
            "168-Hour Weekly Partition (h/wk & % of week)",
            "Full accounting of all 168 h/wk across sleep, engineering work, deep study, athletics, REABS admin, and recovery.",
        ),
        "Deep-Work-and-Focus": (
            "Partial Telemetry",
            "Focus Score (/10) & Uninterrupted Deep Blocks (h/day)",
            "Combines daily Focus rating with count of ≥90-minute distraction-free engineering, research, or writing blocks.",
        ),
        "Weekly-Rhythm-and-Blocks": (
            "Partial Telemetry",
            "Planned vs. Actual Block Adherence (%)",
            "Alignment between ideal weekly calendar template (lifting splits, runs, swims, study nights) and logged execution.",
        ),
        "Screen-Time-and-Friction": (
            "Partial Telemetry",
            "Creation-to-Consumption Ratio (×) & Info Friction (/10)",
            "Ratio of active building/writing hours to passive scrolling, paired with logged Information Friction.",
        ),
        "Deadlines-and-Commitments": (
            "Partial Telemetry",
            "On-Time Delivery (%) & REABS Hours Logged (h)",
            "Tracks commitments shipped on schedule and cumulative hours invested clearing administrative backlog.",
        ),
        "Rest-and-Recovery-Balance": (
            "Partial Telemetry",
            "Deliberate Recovery Ratio (%) & Tiredness Inverse (/10)",
            "Guilt-free rest windows, soreness/tiredness recovery curves after heavy training days, and burnout prevention.",
        ),
    },
    "Overall-Performance/Athletics": {
        "Running": (
            "Live Dashboard",
            "Interval Pace (min/km), Velocity (m/s) & Volume (km)",
            "Live I1 interval loops and Tempo Run logs synced from Google Docs with pace, spread, and route tracking.",
        ),
        "Swimming": (
            "Live Dashboard",
            "Session Distance (m / yd) & Cumulative Pool Volume (m)",
            "Live pool sessions across Fly, Back, Breast, and Free converted at 1 yd = 0.9144 m.",
        ),
        "Weightlifting": (
            "Live Dashboard",
            "Mechanical Volume (lb), Top Sets (lb) & Energy (kcal)",
            "Live working sets across Chest, Back, and Shoulders with 190 cm wingspan biomechanical kcal conversion.",
        ),
        "Training-Schedule": (
            "Placeholder Idea",
            "Weekly Split Compliance (%) & ACWR Workload Ratio",
            "7-day acute-to-28-day-chronic workload ratio across lifting + cardio to peak without overtraining.",
        ),
        "History": (
            "Partial Telemetry",
            "All-Time PR Benchmarks (lb / s / min/km)",
            "Longitudinal archive comparing current block output against all-time high-school and university peaks.",
        ),
        "Future-Events": (
            "Placeholder Idea",
            "Target Race / Meet Countdown (days) & Readiness (%)",
            "Upcoming races, swim time-trials, lifting milestones, and conditioning peaking blocks.",
        ),
    },
    "Overall-Performance/Memory": {
        "Names-and-Places": (
            "Placeholder Idea",
            "Recall Accuracy (%) & Spaced-Review Streak (days)",
            "Active retention of people, geography, and spatial mental maps tested at 7-day and 30-day intervals.",
        ),
        "Scientific-Concepts": (
            "Partial Telemetry",
            "Mental Map Equations & Destinations Populated (leaves)",
            "First-principles recall across physics, chemistry, nanoengineering, and economics in the 216-node Mental Map.",
        ),
        "Techniques": (
            "Placeholder Idea",
            "Memory Palace Loci Count & Encoding Speed (s/item)",
            "Method-of-loci, chunking, and Feynman derivation drills benchmarked for speed and durability.",
        ),
        "Meditation-Study": (
            "Placeholder Idea",
            "Mindfulness Sessions (min/wk) & Attention Stability (/10)",
            " Breath-focus / stillness sessions and their measured effect on next-day cognitive bandwidth.",
        ),
        "Quiz-Analytics": (
            "Placeholder Idea",
            "Retrieval Score (%) & Forgetting-Curve Half-Life (days)",
            "Self-quizzing accuracy across Mental Map sections and LeetCode algorithmic patterns.",
        ),
        "Information-Theory": (
            "Partial Telemetry",
            "Pattern Recognition (/10) & Compression Gain (bits/cue)",
            "Daily Pattern Recognition & Cognitive Bandwidth telemetry paired with information-theoretic synthesis.",
        ),
    },
    "Overall-Performance/Health": {
        "Sleep": (
            "Live Dashboard",
            "Duration (h/night), Regularity (±h) & Dream Polarity",
            "Live nightly sleep hours, sleep consistency, dream recall rate, and VADER motif polarity.",
        ),
        "Diet": (
            "Live Dashboard",
            "Intake/Expenditure (kcal/day), Net Deficit & Macros (g)",
            "Live daily calorie ledger against 2,050 kcal BMR + NEAT/training burn and 500 kcal/day cut target.",
        ),
        "Mentality": (
            "Partial Telemetry",
            "Determination (/10), Creativity (/10) & Drive-Discipline",
            "Tracks high-discipline execution even on low-drive days using daily cognitive/vitality check-ins.",
        ),
        "Information-Consumption": (
            "Partial Telemetry",
            "Signal-to-Noise Diet (/10) & Gemini → Atlas Notes Mapped",
            "Curates high-signal books, papers, and Gemini explorations routed into concrete website sections.",
        ),
        "Analytics": (
            "Partial Telemetry",
            "Lagged Sleep → Lift / Focus Correlation (r)",
            "Cross-domain regressions linking prior-night sleep & macro intake to lifting volume and cognitive focus.",
        ),
        "Struggles-and-Setbacks": (
            "Placeholder Idea",
            "Recovery Bounce-Back Time (days) & Root-Cause Log",
            "Honest post-mortems on injuries, illness, missed weeks, or slumps—measuring resilience and adaptation speed.",
        ),
    },
}


def _load_daily_tracker(root: Path) -> list[dict[str, Any]]:
    path = root / "records" / "gemini_daily_tracker" / "q2_data.csv"
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    num_fields = (
        "Creativity", "Sleep", "Soreness", "Tiredness", "Determination", "Focus",
        "Cognitive_Bandwidth", "Information_Friction", "Pattern_Recognition",
        "Dietary_Precision", "Social_Fluidity", "Irritability", "Est_Cal_Output",
    )
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for raw in csv.DictReader(handle):
            dt = str(raw.get("Date") or "").strip()
            if not dt:
                continue
            item: dict[str, Any] = {
                "date": dt,
                "day": str(raw.get("Day") or "").strip(),
                "workoutNotes": str(raw.get("Workout_Notes") or "").strip(),
                "highlights": str(raw.get("Key_Highlights") or "").strip(),
            }
            for nf in num_fields:
                val_str = str(raw.get(nf) or "").strip()
                try:
                    item[nf] = float(val_str) if val_str else None
                except ValueError:
                    item[nf] = None
            rows.append(item)
    return rows


def _avg_metric(rows: list[dict[str, Any]], key: str, default: float) -> float:
    vals = [float(r[key]) for r in rows if r.get(key) is not None]
    return round(mean(vals), 2) if vals else default


# Shown in place of the placeholder blueprint once the sealed Finances pages or the time ledger exist.
LIVE_BLUEPRINT: dict[str, tuple[str, str, str]] = {
    "Overall-Performance/Finances/Cash-Flow-and-Budgeting": (
        "Locked Dashboard", "Net and Core Cash Flow ($/month) & Card Spend by Group ($)",
        "Money in and out for the month from the bank exports, with one-off items separated from core cash flow."),
    "Overall-Performance/Finances/Savings-and-Net-Worth": (
        "Locked Dashboard", "Reported Debt ($), Credit Score & Card Utilisation (%)",
        "Month-by-month balances from the credit report, and today's counted assets and debts."),
    "Overall-Performance/Finances/Investing-and-Portfolio": (
        "Locked Dashboard", "Invested at Cost ($), Estimated Value ($) & TFSA Balance ($)",
        "Holdings as reported by the owner and transfers to and from the brokerage."),
    "Overall-Performance/Finances/Income-and-Compensation": (
        "Locked Dashboard", "Hourly Rate ($/h), Gross and Take-Home ($/week)",
        "The latest pay stub from gross to deposit, and each pay deposit in the month."),
    "Overall-Performance/Finances/Tax-and-Cost-Optimization": (
        "Locked Dashboard", "Card Interest and Fees ($/month), Payroll Tax (% of gross) & AI Tools ($)",
        "What the card balance costs each month, payroll deductions, and AI and developer tool charges."),
    "Overall-Performance/Finances/Financial-Goals-and-Milestones": (
        "Locked Dashboard", "Savings Goal Progress (%) & Finances Pillar Score (pts)",
        "The savings goal, the budget rule, dated milestones, and how the pillar score is built."),
    "Overall-Performance/Time/Time-Allocation-Ledger": (
        "Live Dashboard", "Hours per Week by Bucket (h/wk) & Hours Not Captured (h/wk)",
        "Work, Maintenance and Leisure hours derived from the sleep, diet, training and music logs with stated assumptions."),
    "Overall-Performance/Time/Deep-Work-and-Focus": (
        "Locked Dashboard", "Project, Meeting and Ad Hoc Hours (h) & Overtime (h)",
        "The owner's own totals from the work time tracker, week by week and project by project. Names appear only inside the vault."),
    "Overall-Performance/Time/Screen-Time-and-Friction": (
        "Live Dashboard", "Awake YouTube Hours (h/wk), Learning Share (%) & Shorts Share (%)",
        "The full YouTube watch history since 2019, sorted by kind of video, with plays inside the sleep window left out."),
    "Overall-Performance/Stability/Daily-Routines-and-Habits": (
        "Live Dashboard", "Habit Hit Rate (%), Streaks (days) & Training Days per Week",
        "Rules applied to the sleep, diet, training, music and Steam logs: which habits held on which days, by weekday and week to week."),
    "Overall-Performance/Stability/Social-and-Relationships": (
        "Locked App", "Tie Strength (1–10) per Person & Dated Notes",
        "A web of people and groups with weighted ties, edited from the phone or laptop and stored encrypted."),
}


def _blueprint_for(perf: dict[str, Any], pillar_key: str, leaf_path: str) -> tuple[str, str, str]:
    if leaf_path in perf.get("liveLeaves", ()):
        return LIVE_BLUEPRINT[leaf_path]
    return PILLAR_BLUEPRINT.get(pillar_key, {}).get(leaf_path.rsplit("/", 1)[1], ("Placeholder Idea", "Custom KPI", "Open for definition."))


def load_human_performance(
    root: Path,
    athletics: dict[str, Any],
    health: dict[str, Any],
    coin_flip: dict[str, Any],
    workbench: dict[str, Any],
    time_ledger: dict[str, Any] | None = None,
    *,
    finance_locked: bool = False,
    live_extra: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Synthesize live cross-domain telemetry and pillar scores for Overall Performance."""
    tracker = _load_daily_tracker(root)

    lift_sum = athletics["weightlifting"]["summary"]
    run_sum = athletics["running"]["summary"]
    tempo_sum = athletics["tempo"]["summary"]
    swim_sum = athletics["swimming"]["summary"]
    sleep_sum = health["sleep"]["summary"]
    diet_sum = health["diet"]["summary"]
    cf_sum = coin_flip["summary"]

    sleep_hours = [float(n["hours"]) for n in health["sleep"]["nights"] if n.get("hours") is not None]
    sleep_sd = round(pstdev(sleep_hours), 2) if len(sleep_hours) > 1 else 0.85
    avg_sleep = float(sleep_sum["averageHours"])

    focus_avg = _avg_metric(tracker, "Focus", 7.5)
    cog_bw_avg = _avg_metric(tracker, "Cognitive_Bandwidth", 6.8)
    pattern_avg = _avg_metric(tracker, "Pattern_Recognition", 7.0)
    creativity_avg = _avg_metric(tracker, "Creativity", 6.8)
    det_avg = _avg_metric(tracker, "Determination", 6.1)
    social_avg = _avg_metric(tracker, "Social_Fluidity", 9.0)
    irrit_avg = _avg_metric(tracker, "Irritability", 4.0)
    diet_prec_avg = _avg_metric(tracker, "Dietary_Precision", 8.5)

    reabs = workbench.get("reabsReminders", [])
    reabs_done = sum(1 for r in reabs if r.get("status") == "completed")
    reabs_hours = round(sum(float(r.get("hoursSpent") or 0.0) for r in reabs), 1)
    studies_pub = int(workbench["summary"].get("studiesPublished", 0))
    gemini_mapped = len(workbench.get("geminiMappings", []))

    # Normalized 0-100 pillar scores (live telemetry where available; transparent baseline for placeholder pillars)
    total_workouts = int(lift_sum["sessions"]) + int(run_sum["sessions"]) + int(tempo_sum["runs"]) + int(swim_sum["sessions"])
    athletics_score = min(96, round(58 + min(28, total_workouts * 0.9) + min(10, lift_sum["volume"] / 45000)))
    sleep_component = max(40.0, min(100.0, (avg_sleep / 8.0) * 100.0 - sleep_sd * 6.0))
    diet_adherence_pct = round((diet_sum["daysOnTarget"] / max(1, diet_sum["days"])) * 100)
    health_score = round(0.52 * sleep_component + 0.48 * max(55.0, min(98.0, 62.0 + diet_adherence_pct * 0.35)))
    memory_score = round(min(95.0, ((focus_avg + cog_bw_avg + pattern_avg + creativity_avg) / 40.0) * 85.0 + min(15.0, studies_pub * 2.2)))
    composure_10 = round((det_avg + social_avg + (10.0 - irrit_avg) + diet_prec_avg) / 4.0, 2)
    stability_score = round(min(94.0, composure_10 * 9.2 + max(0.0, 8.0 - sleep_sd * 4.0)))
    time_score = round(min(92.0, focus_avg * 8.6 + min(14.0, reabs_done * 3.0 + total_workouts * 0.25)))
    # Finances are sealed in the vault: the public page shows no figure, and the public index leaves the pillar out.
    finances_score = None
    deficit = int(diet_sum["averageDeficit"])  # positive = eating below expenditure
    diet_balance = f"{abs(deficit)} kcal/day {'deficit' if deficit >= 0 else 'surplus'}"
    live_leaves = set()
    if finance_locked:
        live_leaves |= {path for path in LIVE_BLUEPRINT if "/Finances/" in path}
        finance_card = {"maturity": "Locked · six dashboards in the vault", "badgeTone": "flat", "liveCount": 6,
                        "primaryKpi": "Locked", "secondaryKpi": "Unlock the vault to see the score and readouts"}
    else:
        finance_card = {"maturity": "Placeholder Blueprint", "badgeTone": "flat", "liveCount": 0,
                        "primaryKpi": "6 sub-ledgers outlined", "secondaryKpi": "Target: ≥30% savings margin · ≥6 mo runway"}
    ledger_weeks = (time_ledger or {}).get("weeks") or []
    if ledger_weeks:
        live_leaves.add("Overall-Performance/Time/Time-Allocation-Ledger")
    live_leaves |= {path for path in live_extra if path in LIVE_BLUEPRINT}

    pillars = [
        {
            "key": "Overall-Performance/Finances",
            "slug": "finances",
            "title": "Finances",
            "order": "01",
            "score": finances_score,
            **finance_card,
            "summary": "Cash flow, savings rate, net worth velocity, portfolio cadence, tax/cost efficiency, and capital milestones.",
        },
        {
            "key": "Overall-Performance/Stability",
            "slug": "stability",
            "title": "Stability",
            "order": "02",
            "score": stability_score,
            "maturity": "Hybrid Telemetry + Placeholders",
            "badgeTone": "warn",
            "primaryKpi": f"{composure_10:.1f} / 10 composure",
            "secondaryKpi": f"±{sleep_sd:.2f} h sleep σ · {cf_sum['totalFlips']} coin-flip checks",
            "summary": "Habit anchors, living environment, social fluidity, emotional regulation, REABS risk buffers, and life equilibrium.",
            "liveCount": 2,
        },
        {
            "key": "Overall-Performance/Time",
            "slug": "time",
            "title": "Time",
            "order": "03",
            "score": time_score,
            "maturity": "Hybrid Telemetry + Placeholders",
            "badgeTone": "warn",
            "primaryKpi": f"{focus_avg:.1f} / 10 focus",
            "secondaryKpi": (f"{time_ledger['average']['captured']:.0f} of 168 h/wk captured · {total_workouts} training blocks"
                             if ledger_weeks else f"{reabs_hours:.1f} h REABS logged · {total_workouts} training blocks"),
            "summary": "168-hour weekly allocation ledger, deep-work focus blocks, weekly rhythm, screen-friction control, and recovery.",
            "liveCount": 3 if ledger_weeks else 2,
        },
        {
            "key": "Overall-Performance/Athletics",
            "slug": "athletics",
            "title": "Athletics",
            "order": "04",
            "score": athletics_score,
            "maturity": "Live Telemetry",
            "badgeTone": "up",
            "primaryKpi": f"{total_workouts} logged workouts",
            "secondaryKpi": f"{_num(lift_sum['volume'])} lb lifted · {tempo_sum['kilometres']} km tempo · {_num(swim_sum['meters'])} m swim",
            "summary": "Live Weightlifting, Running (I1 intervals + tempo), and Swimming dashboards with biomechanical energy (kcal).",
            "liveCount": 3,
        },
        {
            "key": "Overall-Performance/Memory",
            "slug": "memory",
            "title": "Memory",
            "order": "05",
            "score": memory_score,
            "maturity": "Hybrid Telemetry + Output",
            "badgeTone": "warn",
            "primaryKpi": f"{pattern_avg:.1f} / 10 pattern · {cog_bw_avg:.1f} / 10 bandwidth",
            "secondaryKpi": f"{studies_pub} live studies · {gemini_mapped} Gemini notes mapped",
            "summary": "Cognitive bandwidth, pattern recognition, memory palace techniques, spaced retrieval, and Mental Map synthesis.",
            "liveCount": 2,
        },
        {
            "key": "Overall-Performance/Health",
            "slug": "health",
            "title": "Health",
            "order": "06",
            "score": health_score,
            "maturity": "Live Telemetry",
            "badgeTone": "up",
            "primaryKpi": f"{avg_sleep:.2f} h/night · {diet_balance}",
            "secondaryKpi": f"{sleep_sum['nights']} nights ({sleep_sum['dreams']} dreams) · {diet_sum['days']} diet days",
            "summary": "Live Sleep & Dream journal and Diet & Calorie deficit ledger paired with mentality and recovery analytics.",
            "liveCount": 2,
        },
    ]

    scores = [p["score"] for p in pillars if p["score"] is not None]
    overall_index = round(mean(scores), 1)
    pillar_spread = round(pstdev(scores), 1)

    # "hours" is None until a log measures it; targets are placeholders that add up to 168 h.
    training_hours = None
    if ledger_weeks:
        avg_hours = time_ledger["average"]["hours"]
        training_hours = round(avg_hours["lifting"] + avg_hours["swimming"] + avg_hours["running"], 1)
    weekly_hours = [
        {"category": "Sleep & Nightly Recovery", "hours": round(avg_sleep * 7.0, 1), "target": 56.0, "pillar": "Health"},
        {"category": "Engineering, Career & Research", "hours": None, "target": 40.0, "pillar": "Finances / Career"},
        {"category": "Deep Study, Coding & Mental Map", "hours": None, "target": 15.0, "pillar": "Memory / Time"},
        {"category": "Social, Creative (Rap) & Leisure", "hours": None, "target": 24.0, "pillar": "Stability"},
        {"category": "Athletics (Lift, Run, Swim)", "hours": training_hours, "target": 9.0, "pillar": "Athletics"},
        {"category": "REABS, Meals, Commute & Buffer", "hours": None, "target": 24.0, "pillar": "Time / Stability"},
    ]

    return {
        "overallIndex": overall_index,
        "pillarSpread": pillar_spread,
        "scoredPillars": len(scores),
        "liveLeaves": sorted(live_leaves),
        "financeLocked": finance_locked,
        "ledgerWeeks": len(ledger_weeks),
        "totalWorkouts": total_workouts,
        "avgSleepHours": avg_sleep,
        "sleepStdHours": sleep_sd,
        "sleepNights": sleep_sum["nights"],
        "dietBalance": diet_balance,
        "avgDeficitKcal": diet_sum["averageDeficit"],
        "focusAvg": focus_avg,
        "cognitiveBandwidthAvg": cog_bw_avg,
        "patternAvg": pattern_avg,
        "composureAvg": composure_10,
        "pillars": pillars,
        "weeklyHours": weekly_hours,
        "dailyTracker": tracker,
    }


def performance_rows(perf: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    blueprint_rows: list[dict[str, Any]] = []
    for p in perf["pillars"]:
        topic_node = NODES[p["key"]]
        for leaf in topic_node.children:
            state, metric, idea = _blueprint_for(perf, p["key"], leaf.path)
            blueprint_rows.append({
                "pillar": p["title"],
                "destination": leaf.title,
                "atlasPath": leaf.path,
                "dataState": state,
                "proposedKpiAndUnit": metric,
                "captureIdea": idea,
            })
    return {
        "overall-performance-pillars": [
            {
                "order": p["order"],
                "pillar": p["title"],
                "atlasPath": p["key"],
                "scorePts": p["score"],
                "maturity": p["maturity"],
                "primaryKpi": p["primaryKpi"],
                "secondaryKpi": p["secondaryKpi"],
            }
            for p in perf["pillars"]
        ],
        "overall-performance-blueprint": blueprint_rows,
    }


def _short_date(iso: str) -> str:
    try:
        return _day(iso)
    except ValueError:
        return iso


def _checkin_span(tracker: list[dict[str, Any]]) -> str:
    """'May 28 – Jun 3, 2026' for the logged check-ins."""
    dates = sorted(row["date"] for row in tracker)
    if not dates:
        return ""
    first, last = dates[0], dates[-1]
    span = _short_date(first) if first == last else f"{_short_date(first)} – {_short_date(last)}"
    return f"{span}, {last[:4]}"


def _radar_svg(pillars: list[dict[str, Any]], overall_index: float) -> str:
    cx, cy, max_r = 250.0, 190.0, 120.0
    n = len(pillars)

    def point(i: int, radius: float) -> tuple[float, float]:
        angle = -math.pi / 2 + i * 2 * math.pi / n
        return cx + radius * math.cos(angle), cy + radius * math.sin(angle)

    parts: list[str] = []
    for ring in (25, 50, 75, 100):
        radius = ring / 100.0 * max_r
        pts = " ".join("{:.1f},{:.1f}".format(*point(i, radius)) for i in range(n))
        stroke = 'stroke="#f7ab6588" stroke-dasharray="5 3"' if ring == 75 else 'stroke="#ffffff1f"'
        parts.append(f'<polygon points="{pts}" fill="none" stroke-width="1.3" {stroke}/>'
                     f'<text x="{cx + 5:.1f}" y="{cy - radius + 13:.1f}">{ring}</text>')

    scored: list[tuple[float, float, dict[str, Any]]] = []
    for i, p in enumerate(pillars):
        x_end, y_end = point(i, max_r)
        side = x_end - cx
        text_anchor, dx = ("start", 9) if side > 1 else ("end", -9) if side < -1 else ("middle", 0)
        dy = 4 if dx else (-10 if y_end < cy else 18)
        has_score = p["score"] is not None
        label = f'{p["title"]} {p["score"]}' if has_score else f'{p["title"]} · no score'
        dash = "" if has_score else ' stroke-dasharray="3 4"'
        parts.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{x_end:.1f}" y2="{y_end:.1f}" stroke="#ffffff26"{dash}/>'
                     f'<text class="athletics-label" x="{x_end + dx:.1f}" y="{y_end + dy:.1f}" text-anchor="{text_anchor}">{_e(label)}</text>')
        if has_score:
            scored.append((*point(i, p["score"] / 100.0 * max_r), p))

    if len(scored) >= 3:
        outline = " ".join(f"{px:.1f},{py:.1f}" for px, py, _ in scored)
        parts.append(f'<polygon points="{outline}" fill="#69d4cf30" stroke="#69d4cf" stroke-width="2.6"/>')
    for px, py, p in scored:
        parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.8" fill="#69d4cf" stroke="#0d101b" stroke-width="1.5">'
                     f'<title>{_e(p["title"])}: {p["score"]} / 100 pts — {_e(p["primaryKpi"])}</title></circle>')

    parts.append(f'<text class="athletics-label" x="500" y="42">Index {overall_index:.1f} / 100 pts</text>'
                 f'<text x="500" y="60">Mean of the {len(scored)} scored pillars</text>')
    for idx, p in enumerate(pillars):
        y = 98 + idx * 40
        score = f'{p["score"]} pts' if p["score"] is not None else "no score yet"
        parts.append(f'<text class="athletics-label" x="500" y="{y}">{_e(p["order"])} · {_e(p["title"])} — {score}</text>'
                     f'<text x="500" y="{y + 16}">{_e(p["primaryKpi"])}</text>')

    readout = "; ".join(f'{p["title"]} {p["score"]} pts' if p["score"] is not None else f'{p["title"]} not scored'
                        for p in pillars)
    return _chart("overall-performance-radar", "Pillar scores, 0 to 100 points",
                  f"Radar of the six pillars: {readout}. The dashed ring marks 75 points.", "".join(parts), 350)


def _weekly_time_svg(weekly_hours: list[dict[str, Any]]) -> str:
    left, width, max_h = 248.0, 415.0, 60.0  # left + width = 663 leaves room for the value labels
    height = 70 + len(weekly_hours) * 38

    def x_of(hours: float) -> float:
        return left + min(width, hours / max_h * width)

    parts: list[str] = []
    for tick in range(0, 61, 15):
        tx = x_of(tick)
        parts.append(f'<line class="chart-grid" x1="{tx:.1f}" x2="{tx:.1f}" y1="30" y2="{height - 26}"/>'
                     f'<text x="{tx:.1f}" y="20" text-anchor="middle">{tick} h</text>')
    for idx, row in enumerate(weekly_hours):
        y = 40 + idx * 38
        target, hours = float(row["target"]), row["hours"]
        end = x_of(target)
        parts.append(f'<text x="{left - 10:.1f}" y="{y + 15}" text-anchor="end">{_e(row["category"])}</text>'
                     f'<rect x="{left:.1f}" y="{y}" width="{end - left:.1f}" height="22" rx="3" fill="none" stroke="#ffffff66" stroke-dasharray="4 3">'
                     f'<title>{_e(row["category"])}: placeholder target {target:g} h/wk</title></rect>')
        if hours is None:
            parts.append(f'<text x="{end + 8:.1f}" y="{y + 15}">target {target:g} h/wk · not logged yet</text>')
            continue
        logged = x_of(float(hours))
        parts.append(f'<rect class="athletics-bar series-1" x="{left:.1f}" y="{y}" width="{logged - left:.1f}" height="22" rx="3">'
                     f'<title>{_e(row["category"])}: {hours:g} h/wk logged, target {target:g} h/wk</title></rect>'
                     f'<text class="athletics-label" x="{max(end, logged) + 8:.1f}" y="{y + 15}">{hours:g} h/wk logged · target {target:g} h/wk</text>')
    logged_rows = [row["category"] for row in weekly_hours if row["hours"] is not None]
    return _chart("overall-weekly-168h", "Weekly time budget out of 168 hours (h/wk)",
                  "Outlined bars are placeholder targets that add up to 168 hours a week. Solid bars are measured from a log: "
                  f"{', '.join(logged_rows) or 'none yet'}.", "".join(parts), height)


CHECKIN_SERIES = (
    ("Focus", "#69d4cf", "Focus"),
    ("Cognitive_Bandwidth", "#5ec2f7", "Cognitive bandwidth"),
    ("Pattern_Recognition", "#a78bfa", "Pattern recognition"),
    ("Determination", "#f7ab65", "Determination"),
    ("Dietary_Precision", "#8fe0a8", "Dietary precision"),
    ("Sleep", "#ffd166", "Sleep (as logged)"),
)


def _checkins_svg(tracker: list[dict[str, Any]]) -> str:
    if not tracker:
        return ""
    left, right, top, bottom = 60.0, 640.0, 30.0, 240.0
    n = len(tracker)

    def x_of(idx: int) -> float:
        return left + (right - left) * (idx + 0.5) / n

    def y_of(value: float) -> float:
        return bottom - max(0.0, min(10.0, value)) / 10.0 * (bottom - top)

    parts: list[str] = []
    for tick in range(0, 11, 2):
        ty = y_of(tick)
        parts.append(f'<line class="chart-grid" x1="{left:.1f}" x2="{right:.1f}" y1="{ty:.1f}" y2="{ty:.1f}"/>'
                     f'<text x="{left - 8:.1f}" y="{ty + 4:.1f}" text-anchor="end">{tick}</text>')
    every = -(-n // 8)  # at most eight date labels, however long the log gets
    for idx, row in enumerate(tracker):
        if idx % every == 0:
            parts.append(f'<text x="{x_of(idx):.1f}" y="{bottom + 20:.1f}" text-anchor="middle">'
                         f'{_e(_short_date(row["date"]))} ({_e(row["day"][:3])})</text>')
    for row_idx, (field, colour, label) in enumerate(CHECKIN_SERIES):
        points = [(x_of(idx), y_of(row[field]), row) for idx, row in enumerate(tracker) if row.get(field) is not None]
        if len(points) >= 2:
            path = " ".join(f"{'M' if i == 0 else 'L'}{px:.1f} {py:.1f}" for i, (px, py, _) in enumerate(points))
            parts.append(f'<path d="{path}" fill="none" stroke="{colour}" stroke-width="2.3"/>')
        for px, py, row in points:
            parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="{colour}" stroke="#0d101b" stroke-width="1.2">'
                         f'<title>{_e(row["date"])} · {_e(label)}: {row[field]:g} — {_e(row["highlights"])}</title></circle>')
        values = [row[field] for _, _, row in points]
        ly = 50 + row_idx * 28
        summary = f"mean {mean(values):.1f}" if values else "no entries"
        parts.append(f'<rect x="660" y="{ly - 10}" width="12" height="12" rx="3" fill="{colour}"/>'
                     f'<text x="678" y="{ly}">{_e(label)} · {summary}</text>')
    return _chart("overall-daily-checkins", "Daily check-ins, 0 to 10 self-ratings",
                  f"{n} check-ins from {_checkin_span(tracker)}. One line per rating; the legend gives each mean. "
                  "Hover a point for that day's note.", "".join(parts), 280)


def overall_performance_body(perf: dict[str, Any], mental: dict[str, str]) -> str:
    """Render Overall-Performance/index.html: the six-pillar hexagon in the hero, then the dashboard."""
    field_node = NODES["Overall-Performance"]
    root_prefix = "../"
    mm_target = anchor(field_node)
    mm_href = f"{root_prefix}Mental-Map/index.html" + (f"#{mm_target}" if mm_target else "")
    mm_title = mental.get(mm_target, "Overall Performance")
    coin_badge = mario_coin_floating_badge_html(root_prefix)
    pillars = perf["pillars"]
    tracker = perf["dailyTracker"]
    unscored = [p["title"] for p in pillars if p["score"] is None]
    checkins = f"{len(tracker)} check-in{'s' if len(tracker) != 1 else ''} · {_checkin_span(tracker)}" if tracker else "No check-ins logged yet"

    crumbs_html = (
        '<nav class="atlas-crumbs" aria-label="Breadcrumb"><ol>'
        f'<li><a href="{root_prefix}index.html">Home</a></li>'
        f'<li aria-current="page">{_e(field_node.title)}</li>'
        "</ol></nav>"
    )

    kpis = _metrics([
        ("Performance index", f"{perf['overallIndex']:.1f} / 100 pts",
         f"Mean of {perf['scoredPillars']} scored pillars · ±{perf['pillarSpread']:.1f} pts spread"),
        ("Athletics", f"{perf['totalWorkouts']} sessions", "Lifting, running and swimming sessions logged"),
        ("Sleep and diet", f"{perf['avgSleepHours']:.2f} h/night",
         f"±{perf['sleepStdHours']:.2f} h night to night · {perf['dietBalance']}"),
        ("Daily check-ins", f"{perf['focusAvg']:.1f} / 10 focus", checkins),
    ])

    slicer_buttons = ['<button class="wb-bucket-chip is-active" type="button" data-op-filter="all">All 6 pillars</button>']
    for p in pillars:
        score = f' ({p["score"]} pts)' if p["score"] is not None else ""
        slicer_buttons.append(
            f'<button class="wb-bucket-chip" type="button" data-op-filter="{_e(p["slug"])}">'
            f'{_e(p["order"])} · {_e(p["title"])}{score}</button>'
        )
    slicer_bar = ('<div class="wb-bucket-bar op-slicer-bar" role="group" aria-label="Filter by pillar">'
                  + "".join(slicer_buttons) + "</div>")

    pillar_cards: list[str] = []
    blueprint_trs: list[str] = []
    for p in pillars:
        topic_node = NODES[p["key"]]
        topic_rel_url = p["key"].split("/", 1)[1] + "/index.html"
        leaf_links: list[str] = []
        for leaf in topic_node.children:
            leaf_rel_url = leaf.path.split("/", 1)[1] + "/index.html"
            state, metric, idea = _blueprint_for(perf, p["key"], leaf.path)
            state_tone = "up" if "Live" in state else ("warn" if "Partial" in state else "flat")
            leaf_links.append(
                f'<a class="op-leaf-chip atlas-hover" href="{_e(leaf_rel_url)}" title="{_e(state)} · {_e(metric)}">'
                f'{icon_svg(leaf.key)}<span>{_e(leaf.title)}</span></a>'
            )
            blueprint_trs.append(
                f'<tr data-op-pillar="{_e(p["slug"])}">'
                f'<td><a href="{_e(topic_rel_url)}"><strong>{_e(p["order"])} · {_e(p["title"])}</strong></a></td>'
                f'<td><a href="{_e(leaf_rel_url)}">{_e(leaf.title)} ↗</a></td>'
                f'<td><span class="wb-badge wb-{state_tone}">{_e(state)}</span></td>'
                f'<td><code>{_e(metric)}</code></td>'
                f'<td>{_e(idea)}</td>'
                "</tr>"
            )
        locked = p["slug"] == "finances" and perf.get("financeLocked")
        score_badge = (f'<span class="wb-badge wb-{_e(p["badgeTone"])}">{p["score"]} / 100 pts</span>' if p["score"] is not None
                       else '<span class="wb-badge wb-flat">🔒 Locked</span>' if locked
                       else '<span class="wb-badge wb-flat">No score yet</span>')
        # The Finances readout is sealed: the public page carries a lock notice, and the vault swaps the real readout in.
        meta = f'<p class="op-pillar-meta">{score_badge}<span>{_e(p["maturity"])}</span></p>'
        readout = (locked_inline("finance/pillar", 1, "Score and readouts are in the vault.", before=meta) if locked else
                   meta + '<div class="op-pillar-kpis">'
                   f'<div><span>Primary Readout</span><strong>{_e(p["primaryKpi"])}</strong></div>'
                   f'<div><span>Supporting Telemetry / Target</span><strong>{_e(p["secondaryKpi"])}</strong></div>'
                   '</div>')
        pillar_cards.append(
            f'<article class="study-reg-card op-pillar-card" data-op-pillar="{_e(p["slug"])}">'
            f'<div class="op-pillar-head">'
            f'<a class="op-pillar-icon atlas-hover" href="{_e(topic_rel_url)}" aria-label="Open {_e(p["title"])}">{icon_svg(topic_node.key)}</a>'
            f'<div class="op-pillar-title-wrap">'
            f'<span class="eyebrow">Pillar {_e(p["order"])} of 06</span>'
            f'<h3><a href="{_e(topic_rel_url)}">{_e(p["title"])} <span aria-hidden="true">↗</span></a></h3>'
            f'</div></div>'
            f'<p class="op-pillar-desc">{_e(p["summary"])}</p>'
            f'{readout}'
            f'<div class="op-leaf-grid">{"".join(leaf_links)}</div>'
            f'<div class="op-pillar-foot">'
            f'<a class="button primary" href="{_e(topic_rel_url)}">Open {_e(p["title"])} Hexagon &amp; Readers ↗</a>'
            f'</div>'
            f'</article>'
        )

    nav_hub_html = slicer_bar + '<div class="op-pillar-grid" id="op-pillar-grid">' + "".join(pillar_cards) + "</div>"

    blueprint_table = (
        '<div class="sports-table-wrap" role="region" aria-label="Metric ideas for the 36 destinations" tabindex="0">'
        '<table id="op-blueprint-table">'
        '<caption>A proposed metric and unit for each of the 36 destinations. The pillar filter above also filters these rows.</caption>'
        '<thead><tr>'
        '<th scope="col">Pillar</th>'
        '<th scope="col">Destination</th>'
        '<th scope="col">Status</th>'
        '<th scope="col">Proposed metric &amp; unit</th>'
        '<th scope="col">What it would capture</th>'
        '</tr></thead>'
        f'<tbody id="op-blueprint-tbody">{"".join(blueprint_trs)}</tbody>'
        "</table></div>"
    )

    score_note = ("Each score is a provisional 0–100 formula over the logs named on the pillar's card below; "
                  "the formulas are in site_content/performance_views.py. ")
    if unscored and perf.get("financeLocked"):
        score_note += "Finances is locked in the vault, so its score is not shown here and the index leaves it out. "
    elif unscored:
        score_note += (f"{' and '.join(unscored)} {'has' if len(unscored) == 1 else 'have'} no log yet, "
                       "so there is no score and the index leaves it out. ")
    radar_html = _radar_svg(pillars, perf["overallIndex"]) + f'<p class="sports-note">{_e(score_note)}The dashed ring marks 75 pts.</p>'

    if perf.get("ledgerWeeks"):
        week_note = (f'Sleep is the mean of {perf["sleepNights"]} logged nights × 7. Training hours are estimated from the lifting, swimming '
                     f'and running logs over {perf["ledgerWeeks"]} weeks. The other rows are placeholder targets. '
                     '<a href="Time/Time-Allocation-Ledger/index.html">Open the Time Allocation Ledger ↗</a> for every week and every assumption.')
    else:
        week_note = (f'Only sleep is measured so far: the mean of {perf["sleepNights"]} logged nights × 7. '
                     'The other rows are placeholder targets until those hours are logged somewhere.')
    week_html = (
        '<p class="sports-legend"><span class="series-1">■ Logged (h/wk)</span><span>▭ Placeholder target (h/wk)</span>'
        '<span>Targets add up to 168 h</span></p>'
        + _weekly_time_svg(perf["weeklyHours"])
        + f'<p class="sports-note">{week_note}</p>'
    )

    if tracker:
        checkins_html = (
            _checkins_svg(tracker)
            + f'<p class="sports-note">{len(tracker)} check-in{"s" if len(tracker) != 1 else ""} from {_e(_checkin_span(tracker))}, '
              'logged in records/gemini_daily_tracker/q2_data.csv. Every series is plotted on the 0–10 scale exactly as written in the log.</p>'
        )
    else:
        checkins_html = '<p class="sports-note">No check-ins logged yet in records/gemini_daily_tracker/q2_data.csv.</p>'

    downloads = _downloads(1, [("overall-performance-pillars.csv", "6-Pillar summary · CSV"),
                               ("overall-performance-blueprint.csv", "36-Destination blueprint · CSV")])
    live_fin = bool(perf.get("financeLocked"))
    if live_fin:
        blueprint_note = ("Athletics and Health have live dashboards; Finances has six, locked in the vault"
                          + (", and Time has its allocation ledger" if perf.get("ledgerWeeks") else "")
                          + ". The remaining Stability and Time destinations are first outlines: their metrics are placeholder ideas to refine or replace.")
    else:
        blueprint_note = ("Athletics and Health already have live dashboards. Finances, Stability and Time are first "
                          "outlines: their destinations and metrics are placeholder ideas to refine or replace.")
    blueprint_html = f'<p class="sports-note">{_e(blueprint_note)}</p>' + blueprint_table + downloads
    hero_deck = ("Finances, stability, time, athletics, memory and health on one page. "
                 + ("Athletics and health are read from the training, sleep and diet logs. Finances are locked: they open with the owner's vault passphrase. "
                    "Stability and most of time are first outlines with placeholder metrics." if live_fin else
                    "Athletics and health are read from the training, sleep and diet logs; finances, stability and time are first outlines with placeholder metrics."))

    return f'''<main id="main-content" class="collection-page sports-page athletics-page op-dashboard-page tone-gaming" data-overall-performance>{crumbs_html}
      <header class="sports-hero op-hero">
        <div class="sports-hero-copy">
          <p class="eyebrow"><span class="status-dot"></span> Field 05 of 06 · Dashboard</p>
          <h1>Overall Performance.<br>Every human system, <em>connected.</em></h1>
          <p class="sports-deck">{_e(hero_deck)}</p>
          <div class="toolbar home-actions">
            <a class="button primary" href="#op-navigation-title">Go to the six pillars ↓</a>
            <a class="button ghost" href="{_e(mm_href)}">Mental Map: § {_e(mm_title)} ↗</a>
            <a class="button ghost" href="{root_prefix}Updates/index.html">Sync Google Doc Logs ↗</a>
            <a class="button primary" href="Time-Tracker/index.html">Time Tracker</a>
            <a class="button ghost" href="{root_prefix}Reminders/index.html">REABS &amp; Time Queue ↗</a>
            <a class="text-link" href="{root_prefix}Atlas/index.html">Full 259-node Atlas →</a>
            {coin_badge}
          </div>
        </div>
        <div class="op-hero-side">
          <div class="map-column">{hex_map(field_node, mental, field_node.title + " · six paths")}</div>
          <div class="athletics-split-card op-hero-summary" aria-hidden="true">
            <span class="split-Chest"><strong>{perf['overallIndex']:.1f}</strong>index across {perf['scoredPillars']} scored pillars</span>
            <span class="split-Back"><strong>36</strong>destinations in 6 pillars</span>
            <span class="split-Shoulders"><strong>{perf['totalWorkouts']}</strong>workouts logged</span>
          </div>
        </div>
      </header>
      {kpis}
      {_section("01", "Six pillars", "Where each pillar stands.", "op-visuals-title", radar_html)}
      {_section("02", "The week", "168 hours: what is planned, what is logged.", "op-week-title", week_html)}
      {_section("03", "Daily check-ins", "Focus, drive and discipline, day by day.", "op-checkins-title", checkins_html)}
      {_section("04", "Pillars and destinations", "Open a pillar, or go straight to a destination.", "op-navigation-title", nav_hub_html)}
      {_section("05", "Metric ideas", "What each of the 36 destinations could measure.", "op-blueprint-title", blueprint_html)}
    </main>'''
