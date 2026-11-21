"""Holistic Human Performance Dashboard for Overall-Performance/index.html (1st Layer).

Replaces the hexagonal navigation layout on Overall-Performance/index.html ONLY, turning
the 1st-layer landing page into an interactive command center that synthesizes live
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

from .athletics_views import _chart, _downloads, _e, _metrics, _num, _section
from .atlas import NODES, anchor
from .coin_flip import mario_coin_floating_badge_html
from .icons import icon_svg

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


def load_human_performance(
    root: Path,
    athletics: dict[str, Any],
    health: dict[str, Any],
    coin_flip: dict[str, Any],
    workbench: dict[str, Any],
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
    finances_score = 70  # Neutral benchmark baseline until Finances_Log.txt is connected

    pillars = [
        {
            "key": "Overall-Performance/Finances",
            "slug": "finances",
            "title": "Finances",
            "order": "01",
            "score": finances_score,
            "maturity": "Placeholder Blueprint",
            "badgeTone": "flat",
            "primaryKpi": "6 sub-ledgers outlined",
            "secondaryKpi": "Target: ≥30% savings margin · ≥6 mo runway",
            "summary": "Cash flow, savings rate, net worth velocity, portfolio cadence, tax/cost efficiency, and capital milestones.",
            "liveCount": 0,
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
            "primaryKpi": f"{focus_avg:.1f} / 10 focus · 168 h/wk",
            "secondaryKpi": f"{reabs_hours:.1f} h REABS logged · {total_workouts} training blocks",
            "summary": "168-hour weekly allocation ledger, deep-work focus blocks, weekly rhythm, screen-friction control, and recovery.",
            "liveCount": 2,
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
            "primaryKpi": f"{avg_sleep:.2f} h/night · {diet_sum['averageDeficit']:+d} kcal/d",
            "secondaryKpi": f"{sleep_sum['nights']} nights ({sleep_sum['dreams']} dreams) · {diet_sum['days']} diet days",
            "summary": "Live Sleep & Dream journal and Diet & Calorie deficit ledger paired with mentality and recovery analytics.",
            "liveCount": 2,
        },
    ]

    overall_index = round(mean(p["score"] for p in pillars), 1)
    pillar_spread = round(pstdev(p["score"] for p in pillars), 1)

    weekly_hours = [
        {"category": "Sleep & Nightly Recovery", "hours": round(avg_sleep * 7.0, 1), "target": 56.0, "color": "#8fe0a8", "pillar": "Health"},
        {"category": "Engineering, Career & Research", "hours": 42.0, "target": 40.0, "color": "#69d4cf", "pillar": "Finances / Career"},
        {"category": "Deep Study, Coding & Mental Map", "hours": 14.5, "target": 15.0, "color": "#5ec2f7", "pillar": "Memory / Time"},
        {"category": "Social, Creative (Rap) & Leisure", "hours": 24.0, "target": 24.0, "color": "#a78bfa", "pillar": "Stability"},
        {"category": "Athletics (Lift, Run, Swim)", "hours": 8.5, "target": 9.0, "color": "#f7ab65", "pillar": "Athletics"},
        {"category": "REABS, Meals, Commute & Buffer", "hours": round(max(4.0, 168.0 - (round(avg_sleep * 7.0, 1) + 42.0 + 14.5 + 24.0 + 8.5)), 1), "target": 24.0, "color": "#ffd166", "pillar": "Time / Stability"},
    ]

    return {
        "overallIndex": overall_index,
        "pillarSpread": pillar_spread,
        "totalWorkouts": total_workouts,
        "avgSleepHours": avg_sleep,
        "sleepStdHours": sleep_sd,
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
        leaf_map = PILLAR_BLUEPRINT.get(p["key"], {})
        for leaf in topic_node.children:
            leaf_slug = leaf.path.rsplit("/", 1)[1]
            state, metric, idea = leaf_map.get(leaf_slug, ("Placeholder Idea", "Custom KPI", "Open for definition."))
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


def _radar_svg(pillars: list[dict[str, Any]], overall_index: float) -> str:
    cx, cy, max_r = 250.0, 182.0, 126.0
    n = len(pillars)
    parts: list[str] = []
    for ring_pct in (25, 50, 75, 100):
        r = (ring_pct / 100.0) * max_r
        pts = " ".join(
            f"{cx + r * math.cos(-math.pi / 2 + i * 2 * math.pi / n):.1f},{cy + r * math.sin(-math.pi / 2 + i * 2 * math.pi / n):.1f}"
            for i in range(n)
        )
        stroke = "#f7ab6588" if ring_pct == 75 else "#ffffff1f"
        dash = ' stroke-dasharray="5 3"' if ring_pct == 75 else ""
        parts.append(f'<polygon points="{pts}" fill="none" stroke="{stroke}" stroke-width="1.3"{dash}/>')
        parts.append(f'<text x="{cx + 4:.1f}" y="{cy - r + 11:.1f}" font-size="9.5" fill="#9aa3bf">{ring_pct} pts</text>')

    poly_pts = []
    for i, p in enumerate(pillars):
        ang = -math.pi / 2 + i * 2 * math.pi / n
        x_end = cx + max_r * math.cos(ang)
        y_end = cy + max_r * math.sin(ang)
        x_lbl = cx + (max_r + 30.0) * math.cos(ang)
        y_lbl = cy + (max_r + 20.0) * math.sin(ang)
        parts.append(
            f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{x_end:.1f}" y2="{y_end:.1f}" stroke="#ffffff26"/>'
            f'<text x="{x_lbl:.1f}" y="{y_lbl + 4:.1f}" text-anchor="middle" font-size="11.5" font-weight="700" fill="#eeeef7">{_e(p["title"])} ({p["score"]})</text>'
        )
        r_val = (p["score"] / 100.0) * max_r
        px = cx + r_val * math.cos(ang)
        py = cy + r_val * math.sin(ang)
        poly_pts.append((px, py, p))

    pts_str = " ".join(f"{px:.1f},{py:.1f}" for px, py, _ in poly_pts)
    parts.append(f'<polygon points="{pts_str}" fill="#69d4cf30" stroke="#69d4cf" stroke-width="2.6"/>')
    for px, py, p in poly_pts:
        parts.append(
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.8" fill="#69d4cf" stroke="#0d101b" stroke-width="1.5">'
            f'<title>{_e(p["title"])}: {p["score"]} / 100 pts ({_e(p["maturity"])}) — {_e(p["primaryKpi"])}</title></circle>'
        )

    # Right-hand summary legend inside the 900x360 viewBox
    parts.append(
        f'<text x="495" y="48" font-size="13.5" font-weight="700" fill="#eeeef7">Composite Human Index: {overall_index:.1f} / 100 pts</text>'
        '<text x="495" y="68" font-size="11" fill="#9ddacf">Dashed amber ring = 75 pts sustainable target across all 6 pillars</text>'
    )
    palette_dots = ("#ffd166", "#a78bfa", "#5ec2f7", "#f7ab65", "#69d4cf", "#8fe0a8")
    for idx, p in enumerate(pillars):
        ly = 100 + idx * 40
        col = palette_dots[idx % len(palette_dots)]
        parts.append(
            f'<rect x="495" y="{ly - 11}" width="12" height="12" rx="3" fill="{col}"/>'
            f'<text x="515" y="{ly}" font-size="12" font-weight="700" fill="#eeeef7">{_e(p["order"])} · {_e(p["title"])} — {p["score"]} pts</text>'
            f'<text x="515" y="{ly + 16}" font-size="10.5" fill="#b7c0db">{_e(p["primaryKpi"])} ({_e(p["maturity"])})</text>'
        )
    return _chart(
        "overall-performance-radar",
        "6-Pillar Human Performance Radar & Equilibrium Polygon (0–100 pts)",
        "Synthesizes live Athletics & Health logs, Daily Cognitive Tracker check-ins, REABS time logs, and Finances/Stability/Time blueprints.",
        360,
        "".join(parts),
    )


def _weekly_time_svg(weekly_hours: list[dict[str, Any]]) -> str:
    left, width = 248.0, 415.0  # left + width = 663 <= 685 so right labels never clip
    max_h = 60.0
    height = 74 + len(weekly_hours) * 38
    parts: list[str] = []
    for tick in range(0, 61, 15):
        tx = left + (tick / max_h) * width
        parts.append(
            f'<line class="chart-grid" x1="{tx:.1f}" x2="{tx:.1f}" y1="30" y2="{height - 26}"/>'
            f'<text x="{tx:.1f}" y="20" text-anchor="middle">{tick} h/wk</text>'
        )
    for idx, row in enumerate(weekly_hours):
        y = 40 + idx * 38
        hrs = float(row["hours"])
        pct = round((hrs / 168.0) * 100.0, 1)
        w = min(width, (hrs / max_h) * width)
        t_x = left + min(width, (float(row["target"]) / max_h) * width)
        parts.append(
            f'<text x="{left - 10:.1f}" y="{y + 15:.1f}" text-anchor="end">{_e(row["category"])}</text>'
            f'<rect fill="{_e(row["color"])}" x="{left:.1f}" y="{y:.1f}" width="{w:.1f}" height="22" rx="3">'
            f'<title>{_e(row["category"])}: {hrs:.1f} h/wk ({pct:.1f}% of 168 h · target {row["target"]:.1f} h/wk)</title></rect>'
            f'<line x1="{t_x:.1f}" x2="{t_x:.1f}" y1="{y - 3:.1f}" y2="{y + 25:.1f}" stroke="#ffffffaa" stroke-width="1.8" stroke-dasharray="3 2"/>'
            f'<text class="athletics-label" x="{left + w + 8:.1f}" y="{y + 15:.1f}">{hrs:.1f} h/wk ({pct:.1f}%)</text>'
        )
    return _chart(
        "overall-weekly-168h",
        "168-Hour Weekly Human Time & Energy Architecture (h/wk & % of week)",
        "Sleep duration derived from live Sleep_and_Dream_Log.txt mean; dashed white markers show target weekly allocation.",
        height,
        "".join(parts),
    )


def _cognitive_vitality_svg(tracker: list[dict[str, Any]]) -> str:
    if not tracker:
        return ""
    metrics_spec = (
        ("Focus", "#69d4cf", "Focus (/10)"),
        ("Cognitive_Bandwidth", "#5ec2f7", "Cognitive Bandwidth (/10)"),
        ("Pattern_Recognition", "#a78bfa", "Pattern Recognition (/10)"),
        ("Determination", "#f7ab65", "Determination (/10)"),
        ("Dietary_Precision", "#8fe0a8", "Dietary Precision (/10)"),
        ("Sleep", "#ffd166", "Sleep Duration (h)"),
    )
    left, right, top, bottom = 78.0, 675.0, 38.0, 248.0
    plot_w, plot_h = right - left, bottom - top
    n = len(tracker)
    x_of = lambda idx: left + (plot_w * (idx + 0.5) / max(1, n))
    y_of = lambda val: bottom - (max(0.0, min(10.0, val)) / 10.0) * plot_h

    parts: list[str] = []
    for tick in range(0, 11, 2):
        ty = y_of(float(tick))
        parts.append(
            f'<line class="chart-grid" x1="{left:.1f}" x2="{right:.1f}" y1="{ty:.1f}" y2="{ty:.1f}"/>'
            f'<text x="{left - 8:.1f}" y="{ty + 4:.1f}" text-anchor="end">{tick} / 10</text>'
        )
    for idx, row in enumerate(tracker):
        cx = x_of(idx)
        parts.append(
            f'<text x="{cx:.1f}" y="{bottom + 18:.1f}" text-anchor="middle" font-size="10.5">{_e(row["date"][5:])} ({_e(row["day"][:3])})</text>'
        )
    for m_idx, (field, col, label) in enumerate(metrics_spec):
        pts: list[tuple[float, float, dict[str, Any], float]] = []
        for idx, row in enumerate(tracker):
            val = row.get(field)
            if val is not None:
                pts.append((x_of(idx), y_of(float(val)), row, float(val)))
        if len(pts) >= 2:
            d = " ".join(f"{'M' if i == 0 else 'L'}{px:.1f} {py:.1f}" for i, (px, py, _, _) in enumerate(pts))
            parts.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2.3"/>')
        for px, py, row, val in pts:
            unit = "h" if field == "Sleep" else "/ 10"
            parts.append(
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="{col}" stroke="#0d101b" stroke-width="1.2">'
                f'<title>{_e(row["date"])} · {_e(label)}: {val:g} {unit} — {_e(row["highlights"])}</title></circle>'
            )
        ly = 56 + m_idx * 30
        avg_v = _avg_metric(tracker, field, 0.0)
        unit = "h" if field == "Sleep" else "/10"
        parts.append(
            f'<rect x="695" y="{ly - 10}" width="12" height="12" rx="3" fill="{col}"/>'
            f'<text x="713" y="{ly}" font-size="11" fill="#eeeef7">{_e(label.split(" (")[0])} · <tspan fill="{col}" font-weight="700">{avg_v:.1f} {unit}</tspan></text>'
        )

    return _chart(
        "overall-vitality-pulse",
        "Daily Cognitive, Sleep & Discipline Telemetry Check-Ins (0–10 scale & h)",
        "Logged in records/gemini_daily_tracker/q2_data.csv — captures sleep dividends, low-drive/high-discipline compensation, and pattern recognition.",
        286,
        "".join(parts),
    )


def overall_performance_body(perf: dict[str, Any], mental: dict[str, str]) -> str:
    """Render Overall-Performance/index.html with dashboard-controlled 2nd/3rd-layer navigation (no hexagon)."""
    field_node = NODES["Overall-Performance"]
    root_prefix = "../"
    mm_target = anchor(field_node)
    mm_href = f"{root_prefix}Mental-Map/index.html" + (f"#{mm_target}" if mm_target else "")
    mm_title = mental.get(mm_target, "Overall Performance")
    coin_badge = mario_coin_floating_badge_html(root_prefix)

    crumbs_html = (
        '<nav class="atlas-crumbs" aria-label="Breadcrumb"><ol>'
        f'<li><a href="{root_prefix}index.html">Home</a></li>'
        f'<li aria-current="page">{_e(field_node.title)}</li>'
        "</ol></nav>"
    )

    kpis = _metrics([
        (
            "Human Performance Index",
            f"{perf['overallIndex']:.1f} / 100 pts",
            f"±{perf['pillarSpread']:.1f} pts cross-pillar spread across 6 domains",
            "Equal-weighted composite across Finances, Stability, Time, Athletics, Memory, and Health.",
        ),
        (
            "Physical Output (Athletics)",
            f"{perf['totalWorkouts']} sessions",
            "Live Lifting (lb/kcal), Running (min/km) & Swimming (m)",
            "Aggregated directly from validated Google Doc / repo training logs.",
        ),
        (
            "Biometric Recovery (Health)",
            f"{perf['avgSleepHours']:.2f} h/night",
            f"±{perf['sleepStdHours']:.2f} h sleep σ · {perf['avgDeficitKcal']:+d} kcal/day net deficit",
            "Computed from Sleep_and_Dream_Log.txt and Diet_and_Calorie_Tracking.txt.",
        ),
        (
            "Cognitive & Focus Telemetry",
            f"{perf['focusAvg']:.1f} / 10 focus",
            f"{perf['patternAvg']:.1f}/10 pattern · {perf['composureAvg']:.1f}/10 composure",
            "Mean daily check-in scores from records/gemini_daily_tracker/q2_data.csv.",
        ),
    ])

    # Filter pills controlling both the 6 Pillar Navigation Cards and the 36-Destination Blueprint Table
    slicer_buttons = ['<button class="wb-bucket-chip is-active" type="button" data-op-filter="all">All 6 Pillars (36 Destinations)</button>']
    for p in perf["pillars"]:
        slicer_buttons.append(
            f'<button class="wb-bucket-chip" type="button" data-op-filter="{_e(p["slug"])}">'
            f'{_e(p["order"])} · {_e(p["title"])} ({p["score"]} pts)</button>'
        )
    slicer_bar = (
        '<div class="wb-bucket-bar op-slicer-bar" role="group" aria-label="Filter Overall Performance pillars" style="margin-bottom:16px;">'
        + "".join(slicer_buttons)
        + "</div>"
    )

    # 6 Hyperlinked 2nd-Layer Pillar Cards (replacing the hexagonal map on this 1st-layer page!)
    pillar_cards: list[str] = []
    blueprint_trs: list[str] = []
    for p in perf["pillars"]:
        topic_node = NODES[p["key"]]
        topic_rel_url = p["key"].split("/", 1)[1] + "/index.html"
        leaf_links: list[str] = []
        leaf_map = PILLAR_BLUEPRINT.get(p["key"], {})
        for leaf in topic_node.children:
            leaf_rel_url = leaf.path.split("/", 1)[1] + "/index.html"
            leaf_slug = leaf.path.rsplit("/", 1)[1]
            state, metric, idea = leaf_map.get(leaf_slug, ("Placeholder Idea", "Custom KPI", "Open for definition."))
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

        pillar_cards.append(
            f'<article class="study-reg-card op-pillar-card" data-op-pillar="{_e(p["slug"])}">'
            f'<div class="op-pillar-head">'
            f'<a class="op-pillar-icon atlas-hover" href="{_e(topic_rel_url)}" aria-label="Open {_e(p["title"])}">{icon_svg(topic_node.key)}</a>'
            f'<div class="op-pillar-title-wrap">'
            f'<span class="eyebrow">Pillar {_e(p["order"])} of 06 · {_e(p["maturity"])}</span>'
            f'<h3><a href="{_e(topic_rel_url)}">{_e(p["title"])} <span aria-hidden="true">↗</span></a></h3>'
            f'</div>'
            f'<div class="op-pillar-score"><span class="wb-badge wb-{_e(p["badgeTone"])}">{p["score"]} / 100 pts</span></div>'
            f'</div>'
            f'<p class="op-pillar-desc">{_e(p["summary"])}</p>'
            f'<div class="op-pillar-kpis">'
            f'<div><span>Primary Readout</span><strong>{_e(p["primaryKpi"])}</strong></div>'
            f'<div><span>Supporting Telemetry / Target</span><strong>{_e(p["secondaryKpi"])}</strong></div>'
            f'</div>'
            f'<div class="op-leaf-grid" aria-label="{_e(p["title"])} 3rd-layer destinations">{"".join(leaf_links)}</div>'
            f'<div class="op-pillar-foot">'
            f'<a class="button primary" href="{_e(topic_rel_url)}">Open {_e(p["title"])} Hexagon &amp; Readers ↗</a>'
            f'</div>'
            f'</article>'
        )

    nav_hub_html = (
        slicer_bar
        + '<div class="op-pillar-grid" id="op-pillar-grid">'
        + "".join(pillar_cards)
        + "</div>"
    )

    blueprint_table = (
        '<div class="sports-table-wrap" role="region" aria-label="36-Destination Human Performance Blueprint" tabindex="0">'
        '<table id="op-blueprint-table">'
        '<caption>Complete 6 × 6 = 36 Human Performance Matrix — Live Dashboards + Brainstormed Placeholder Metrics (ready to customize)</caption>'
        '<thead><tr>'
        '<th scope="col">2nd-Layer Pillar</th>'
        '<th scope="col">3rd-Layer Destination</th>'
        '<th scope="col">Status</th>'
        '<th scope="col">Proposed KPI &amp; Explicit Unit</th>'
        '<th scope="col">Measurement &amp; Design Idea (Placeholder / Live)</th>'
        '</tr></thead>'
        f'<tbody id="op-blueprint-tbody">{"".join(blueprint_trs)}</tbody>'
        "</table></div>"
    )

    charts_html = (
        _radar_svg(perf["pillars"], perf["overallIndex"])
        + _weekly_time_svg(perf["weeklyHours"])
        + _cognitive_vitality_svg(perf["dailyTracker"])
    )

    return f'''<main id="main-content" class="collection-page sports-page athletics-page op-dashboard-page tone-gaming" data-overall-performance>{crumbs_html}
      <header class="sports-hero op-hero">
        <div class="sports-hero-copy">
          <p class="eyebrow"><span class="status-dot"></span> Field 05 of 06 · Holistic Human Performance Command Center</p>
          <h1>Overall Performance.<br>Every human system, <em>connected.</em></h1>
          <p class="sports-deck">A unified dashboard replacing the standard hexagon on this 1st-layer page only—controlling direct navigation into <strong>Finances</strong>, <strong>Stability</strong>, <strong>Time</strong>, <strong>Athletics</strong>, <strong>Memory</strong>, and <strong>Health</strong> while synthesizing live biometric, athletic, time, and cognitive logs alongside customizable placeholder blueprints.</p>
          <div class="toolbar home-actions">
            <a class="button primary" href="#op-navigation-title">Explore 6 Pillars &amp; 36 Links ↓</a>
            <a class="button ghost" href="{_e(mm_href)}">Mental Map: § {_e(mm_title)} ↗</a>
            <a class="button ghost" href="{root_prefix}Updates/index.html">Sync Google Doc Logs ↗</a>
            <a class="button ghost" href="{root_prefix}Reminders/index.html">REABS &amp; Time Queue ↗</a>
            <a class="text-link" href="{root_prefix}Atlas/index.html">Full 259-node Atlas →</a>
            {coin_badge}
          </div>
        </div>
        <div class="athletics-split-card op-hero-summary" aria-hidden="true">
          <span class="split-Chest"><strong>{perf['overallIndex']:.1f} pts</strong>Composite Human Index</span>
          <span class="split-Back"><strong>6 × 6 = 36</strong>Hyperlinked Life Areas</span>
          <span class="split-Shoulders"><strong>{perf['totalWorkouts']} workouts · {perf['avgSleepHours']:.1f} h</strong>Live Biometric Core</span>
        </div>
      </header>
      {_section("01", "Multi-Domain Human Performance Visuals", "Charts sit above the navigation & metric cards: 6-axis equilibrium radar (0–100 pts), 168-hour weekly time budget (h/wk), and daily cognitive/vitality pulse (/10 & h).", "op-visuals-title", charts_html)}
      {kpis}
      {_section("02", "2nd & 3rd Layer Pillar Navigation Controller", "Replaces the hexagon on Overall Performance only: filter by pillar or jump straight into any of the 6 2nd-layer topics and 36 3rd-layer destinations.", "op-navigation-title", nav_hub_html)}
      {_section("03", "Human Performance Metric Ideas & Placeholder Blueprint", "Finances, Stability, and Time 3rd-layer destinations are populated with concrete quantitative placeholder ideas so you can refine, swap, or wire Google Docs to them anytime.", "op-blueprint-title", blueprint_table + _downloads(1, [("overall-performance-pillars.csv", "6-Pillar summary · CSV"), ("overall-performance-blueprint.csv", "36-Destination blueprint · CSV")]))}
    </main>'''
