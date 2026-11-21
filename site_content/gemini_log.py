"""Parse Gemini phone 'Export to Docs' logs and auto-map topics to the 259-node Site Atlas.

Supports both:
  1. Zero-token deterministic parsing & keyword/outline routing from ``records/workbench/Gemini_Interests_Log.txt``
     (synced from Google Docs just like Health & Athletics logs via ``site_content.log_sync`` and browser sync).
  2. Structured overrides (``Atlas: <path>``, ``Intent: <kind>``) or interactive Workbench re-routing / Gemini API refinement.
"""

from __future__ import annotations

from datetime import date
from html import escape
from pathlib import Path
import re
from typing import Any

from .atlas import NODES, walk, ROOT as ATLAS_ROOT

GEMINI_LOG_SOURCE = "records/workbench/Gemini_Interests_Log.txt"
GEMINI_LOG_COPY = "LiamMs_PandasProjects/Workbench/Gemini_Interests_Log.txt"
GEMINI_LOG_HEADER = "Gemini Interests & Chat Log"

VALID_INTENTS = (
    "mental-map-note",
    "study-seed",
    "theory-note",
    "application-idea",
    "interest-spark",
)

INTENT_LABELS = {
    "mental-map-note": "🧠 Mental Map Note",
    "study-seed": "📊 Study Queue Seed",
    "theory-note": "📐 Theory Framework",
    "application-idea": "⚙️ Engineering App",
    "interest-spark": "✨ Interest & Chat",
}

# Domain synonym boosts so raw phone chats without explicit [Atlas: ...] tags land on the sharpest leaf.
DOMAIN_HINTS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("smash", "byleth", "ridley", "matchup", "stock", "1v1"), "Sports-and-Entertainment/Gaming/Smash-Bros"),
    (("steam", "valve", "indie", "pc game", "hollow knight"), "Sports-and-Entertainment/Gaming/Steam"),
    (("nintendo", "switch", "zelda", "mario", "gamecube"), "Sports-and-Entertainment/Gaming/Nintendo"),
    (("game review", "metacritic", "tier list", "rating"), "Sports-and-Entertainment/Gaming/Ratings-and-Reviews"),
    (("game industry", "console war", "aaa", "game studio"), "Sports-and-Entertainment/Gaming/Industry"),
    (("budget", "cash flow", "expense", "burn rate"), "Overall-Performance/Finances/Cash-Flow-and-Budgeting"),
    (("net worth", "emergency fund", "runway", "savings"), "Overall-Performance/Finances/Savings-and-Net-Worth"),
    (("tfsa", "fhsa", "rrsp", "etf", "index fund", "portfolio", "stock market"), "Overall-Performance/Finances/Investing-and-Portfolio"),
    (("salary", "compensation", "income", "hourly rate"), "Overall-Performance/Finances/Income-and-Compensation"),
    (("tax", "subscription", "cost per use", "deduction"), "Overall-Performance/Finances/Tax-and-Cost-Optimization"),
    (("habit", "morning routine", "streak", "consistency"), "Overall-Performance/Stability/Daily-Routines-and-Habits"),
    (("irritability", "composure", "stress", "emotional", "calm"), "Overall-Performance/Stability/Emotional-Regulation"),
    (("deep work", "pomodoro", "context switch", "focus block"), "Overall-Performance/Time/Deep-Work-and-Focus"),
    (("168", "time budget", "calendar", "time allocation"), "Overall-Performance/Time/Time-Allocation-Ledger"),
    (("screen time", "doomscroll", "phone pickup", "attention"), "Overall-Performance/Time/Screen-Time-and-Friction"),
    (("deadlift", "squat", "bench", "hypertrophy", "lifting", "reps"), "Overall-Performance/Athletics/Weightlifting"),
    (("interval", "tempo", "vo2", "pace", "running", "stride"), "Overall-Performance/Athletics/Running"),
    (("swim", "freestyle", "butterfly", "pool", "laps"), "Overall-Performance/Athletics/Swimming"),
    (("sleep", "rem", "circadian", "dream", "melatonin"), "Overall-Performance/Health/Sleep"),
    (("calorie", "protein", "macro", "deficit", "bmr", "neat", "diet"), "Overall-Performance/Health/Diet"),
    (("memory palace", "loci", "spaced repetition", "anki"), "Overall-Performance/Memory/Techniques"),
    (("quantum", "wavefunction", "schrodinger", "hamiltonian", "orbital"), "Science-and-Engineering/Physics/Quantum-Mechanics"),
    (("thermodynamics", "entropy", "boltzmann", "free energy", "phase"), "Science-and-Engineering/Physics/Thermodynamics"),
    (("battery", "electrochemistry", "anode", "cathode", "sodium", "lithium"), "Science-and-Engineering/Chemistry/Electrochemistry"),
    (("semiconductor", "bandgap", "pn junction", "mosfet", "wafer"), "Career-and-Education/Educational-Favourites/Semiconductor-Physics"),
    (("inflation", "central bank", "interest rate", "monetary"), "Business-and-Economics/Macroeconomics/Monetary-Policy"),
    (("fiscal", "deficit", "generational", "public debt"), "Business-and-Economics/Macroeconomics/Fiscal-Policy"),
    (("oligopoly", "nash", "bertrand", "collusion", "game theory"), "Business-and-Economics/Microeconomics/Game-Theory"),
    (("leetcode", "dynamic programming", "memoization"), "Language-and-Programming/LeetCode/Dynamic-Programming"),
    (("rap", "rhyme", "verse", "syllable", "bars"), "Language-and-Programming/Rap/Future-Projects"),
    (("anime", "manga", "sakuga", "studio"), "Sports-and-Entertainment/Anime-and-Manga"),
    (("survivor", "big brother", "alliance", "jury"), "Sports-and-Entertainment/Big-Brother-and-Survivor"),
)

_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "into", "about", "what", "when", "where",
    "which", "how", "why", "does", "have", "been", "were", "will", "would", "could", "should",
    "their", "there", "your", "chat", "gemini", "google", "notes", "note", "some", "more", "than",
})

_SEP_RE = re.compile(r"^(?:={3,}|-{3,}|\*{3,})$")
_DATE_LINE_RE = re.compile(r"^(?:Date\s*:\s*)?(?:(\d{4})-(\d{1,2})-(\d{1,2})|(\d{1,2})[/.\-](\d{1,2})[/.\-](20\d{2}))(?:\s*[-–—|·]\s*(.+))?$", re.I)
_HEADING_RE = re.compile(r"^#{1,3}\s+(.+)$")
_META_RE = re.compile(r"^(Atlas|Section|Destination|Route|Intent|Type|Title|Topic|Summary|Linkages)\s*:\s*(.+)$", re.I)


def _e(val: Any) -> str:
    return escape(str(val if val is not None else ""), quote=True)


def _tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]{3,}", text.lower()) if w not in _STOPWORDS]


def resolve_atlas_path(raw: str) -> str | None:
    """Resolve an exact path, slash/arrow breadcrumb, or fuzzy node title to a canonical NODES key."""
    cand = raw.strip().strip("/").replace("->", "/").replace("→", "/").replace(">", "/")
    cand_compact = "/".join(part.strip() for part in cand.split("/") if part.strip())
    if cand_compact in NODES and cand_compact != "root":
        return cand_compact
    low = cand_compact.lower()
    for key, node in NODES.items():
        if key == "root":
            continue
        if key.lower() == low or node.title.lower() == low:
            return key
    # Try slugified segments
    slug_try = "/".join("-".join(re.findall(r"[A-Za-z0-9]+", seg.replace("&", " and "))) for seg in cand_compact.split("/"))
    if slug_try in NODES and slug_try != "root":
        return slug_try
    return None


def auto_map_atlas_path(title: str, body: str) -> str:
    """Deterministically map a Gemini conversation topic + text to the best-matching Atlas destination (0 tokens)."""
    combined_low = f"{title}\n{body}".lower()
    best_path = "Language-and-Programming/Learning-Progress/Natural-Sciences"
    best_score = 0.0

    hint_bonuses: dict[str, float] = {}
    for phrases, target in DOMAIN_HINTS:
        if target not in NODES:
            continue
        hits = sum(combined_low.count(p) for p in phrases if p in combined_low)
        if hits:
            hint_bonuses[target] = hint_bonuses.get(target, 0.0) + hits * 6.0

    title_toks = set(_tokens(title))
    body_toks = _tokens(body)

    for node in walk(ATLAS_ROOT):
        if node.depth < 2:
            continue
        node_words = set(_tokens(node.title.replace("&", " ") + " " + node.path.replace("/", " ").replace("-", " ")))
        tagline_words = set(_tokens(node.tagline))
        score = hint_bonuses.get(node.path, 0.0)
        if node.depth == 3:
            score += 0.4  # Prefer concrete 3rd-layer destinations when tied
        overlap_title = len(title_toks & node_words)
        score += overlap_title * 5.0
        for bt in body_toks:
            if bt in node_words:
                score += 1.4
            elif bt in tagline_words:
                score += 0.5
        if score > best_score:
            best_score = score
            best_path = node.path

    return best_path


def infer_intent(title: str, body: str, explicit: str = "") -> str:
    low_exp = explicit.strip().lower()
    for valid in VALID_INTENTS:
        if low_exp and (low_exp == valid or low_exp in valid):
            return valid
    if "study" in low_exp or "data" in low_exp:
        return "study-seed"
    if "theory" in low_exp or "equation" in low_exp or "derivation" in low_exp:
        return "theory-note"
    if "app" in low_exp or "build" in low_exp or "system" in low_exp:
        return "application-idea"
    if "map" in low_exp or "note" in low_exp:
        return "mental-map-note"

    combined = f"{title} {body}".lower()
    if any(k in combined for k in ("dataset", "regression", "empirical", "csv", "correlat", "benchmark study")):
        return "study-seed"
    if any(k in combined for k in ("derive", "first principles", "theorem", "equation", "hamiltonian", "proof")):
        return "theory-note"
    if any(k in combined for k in ("prototype", "architecture", "deploy", "workflow", "sensor")):
        return "application-idea"
    if len(body) > 180:
        return "mental-map-note"
    return "interest-spark"


def repair_gemini_log_text(raw_text: str) -> str:
    cleaned = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", raw_text or "").replace("\r\n", "\n").strip()
    if not cleaned:
        return GEMINI_LOG_HEADER + "\n"
    first_line = cleaned.split("\n", 1)[0].strip()
    if first_line.lower() != GEMINI_LOG_HEADER.lower():
        cleaned = f"{GEMINI_LOG_HEADER}\n\n{cleaned}"
    return cleaned + "\n"


def _summarize_block(lines: list[str]) -> tuple[str, list[str]]:
    prose: list[str] = []
    bullets: list[str] = []
    for ln in lines:
        s = ln.strip()
        if not s or re.match(r"^(?:You|User|Prompt|Gemini|Model)\s*:\s*$", s, re.I):
            continue
        s_clean = re.sub(r"^(?:Gemini|Model)\s*:\s*", "", s, flags=re.I)
        if m_bul := re.match(r"^(?:[-*•]|\d+\.)\s+(.+)$", s_clean):
            bullets.append(m_bul[1].strip())
        else:
            prose.append(s_clean)
    summary = prose[0] if prose else (bullets[0] if bullets else "Exported Gemini conversation note.")
    if len(summary) > 280:
        summary = summary[:277].rstrip() + "…"
    takeaways = bullets[:4] if bullets else prose[1:4]
    return summary, takeaways


def parse_gemini_log(text: str) -> dict[str, Any]:
    """Parse ``Gemini_Interests_Log.txt`` (or any raw Google Doc Gemini export) into structured Atlas mappings."""
    repaired = repair_gemini_log_text(text)
    raw_lines = repaired.splitlines()
    body_lines = raw_lines[1:] if raw_lines and raw_lines[0].strip().lower() == GEMINI_LOG_HEADER.lower() else raw_lines

    blocks: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None

    def flush() -> None:
        nonlocal cur
        if not cur:
            return
        content_lines = [ln for ln in cur["lines"] if ln.strip()]
        if not content_lines and not cur.get("title"):
            cur = None
            return
        title = cur.get("title") or content_lines[0].lstrip("#*- ").strip()[:90]
        if content_lines and content_lines[0].lstrip("#*- ").strip() == title:
            content_lines = content_lines[1:]
        raw_body = "\n".join(content_lines).strip()
        summary_auto, takeaways = _summarize_block(content_lines)
        summary = cur.get("summary") or summary_auto
        explicit_atlas = cur.get("atlas") or ""
        resolved_path = resolve_atlas_path(explicit_atlas) if explicit_atlas else None
        atlas_path = resolved_path or auto_map_atlas_path(title, raw_body or summary)
        intent = infer_intent(title, raw_body, cur.get("intent", ""))
        idx = len(blocks) + 1
        blocks.append({
            "id": f"GM-{idx:02d}",
            "createdOn": cur.get("date") or "2026-11-21",
            "title": title,
            "atlasPath": atlas_path,
            "intent": intent,
            "summary": summary,
            "takeaways": takeaways,
            "linkages": cur.get("linkages", ""),
            "rawExcerpt": (raw_body[:700] + ("…" if len(raw_body) > 700 else "")) if raw_body else summary,
            "sourceDoc": "Gemini_Interests_Log.txt",
            "status": "mapped",
        })
        cur = None

    for raw_ln in body_lines:
        ln = raw_ln.strip()
        if _SEP_RE.fullmatch(ln):
            flush()
            continue
        if m_dt := _DATE_LINE_RE.fullmatch(ln):
            flush()
            if m_dt[1]:
                iso_d = date(int(m_dt[1]), int(m_dt[2]), int(m_dt[3])).isoformat()
            else:
                iso_d = date(int(m_dt[6]), int(m_dt[4]), int(m_dt[5])).isoformat()
            cur = {"date": iso_d, "title": (m_dt[7] or "").strip(), "lines": []}
            continue
        if m_hd := _HEADING_RE.fullmatch(ln):
            if cur and cur["lines"]:
                flush()
            if cur is None:
                cur = {"date": "2026-11-21", "title": m_hd[1].strip(), "lines": []}
            elif not cur.get("title"):
                cur["title"] = m_hd[1].strip()
            else:
                cur["lines"].append(ln)
            continue
        if cur is None:
            if not ln:
                continue
            cur = {"date": "2026-11-21", "title": "", "lines": []}
        if m_meta := _META_RE.fullmatch(ln):
            k, v = m_meta[1].lower(), m_meta[2].strip()
            if k in ("atlas", "section", "destination", "route"):
                cur["atlas"] = v
            elif k in ("intent", "type"):
                cur["intent"] = v
            elif k in ("title", "topic") and not cur.get("title"):
                cur["title"] = v
            elif k == "summary":
                cur["summary"] = v
            elif k == "linkages":
                cur["linkages"] = v
            continue
        cur["lines"].append(raw_ln.rstrip())

    flush()
    last_date = max((b["createdOn"] for b in blocks), default="2026-11-21")
    latest_lines = [ln for ln in raw_lines[-12:] if ln.strip()]
    return {
        "entries": blocks,
        "summary": {
            "count": len(blocks),
            "lastDate": last_date,
            "destinationsCovered": len({b["atlasPath"] for b in blocks}),
        },
        "source": {
            "path": GEMINI_LOG_SOURCE,
            "raw": repaired,
            "latestEntry": latest_lines,
        },
    }


def load_gemini_log(root: Path) -> dict[str, Any]:
    path = root / GEMINI_LOG_SOURCE
    if not path.is_file():
        return parse_gemini_log(GEMINI_LOG_HEADER + "\n")
    text = path.read_text(encoding="utf-8-sig")
    parsed = parse_gemini_log(text)
    copy = root / GEMINI_LOG_COPY
    if copy.is_file() and copy.read_text(encoding="utf-8-sig") != text:
        raise ValueError(
            f"{GEMINI_LOG_COPY} differs from {GEMINI_LOG_SOURCE}, the file the build reads. "
            f"Copy the edited version over {GEMINI_LOG_SOURCE} (or delete the older copy), then rebuild."
        )
    return parsed


def atlas_gemini_cards_html(node_path: str, mappings: list[dict[str, Any]], prefix: str) -> str:
    """Render mapped Gemini phone/chat notes belonging to ``node_path`` (plus a live browser hydration slot)."""
    direct = [
        m for m in mappings
        if m.get("atlasPath") == node_path or (NODES[node_path].depth == 2 and str(m.get("atlasPath", "")).startswith(node_path + "/"))
    ]
    cards = []
    for item in direct:
        intent_lbl = INTENT_LABELS.get(item.get("intent", "interest-spark"), "✨ Interest & Chat")
        takeaways = item.get("takeaways") or []
        if isinstance(takeaways, str):
            takeaways = [t.strip() for t in takeaways.split("||") if t.strip()]
        ul_html = (
            '<ul style="margin:8px 0 0;padding-left:18px;color:#cfd5ea;font-size:13.5px;">'
            + "".join(f"<li>{_e(t)}</li>" for t in takeaways[:4])
            + "</ul>"
            if takeaways
            else ""
        )
        dest_note = ""
        if item.get("atlasPath") != node_path and item.get("atlasPath") in NODES:
            dest_node = NODES[item["atlasPath"]]
            dest_note = f' · <a href="{_e(prefix + dest_node.url)}">{_e(dest_node.title)} ↗</a>'
        cards.append(
            f'<article class="study-reg-card gemini-mapped-card" data-gemini-card="{_e(item["id"])}">'
            f'<div class="study-reg-head">'
            f'<div><span class="eyebrow"><code>{_e(item["id"])}</code> · {_e(item["createdOn"])} · {_e(intent_lbl)}{dest_note}</span>'
            f'<h3 style="margin:3px 0 0;">{_e(item["title"])}</h3></div>'
            f'<a class="button ghost" href="{_e(prefix)}Workbench/index.html#wb-gemini-mapper">Manage in Workbench ↗</a>'
            f'</div>'
            f'<p style="margin:8px 0 0;color:#e5e9f7;line-height:1.58;">{_e(item["summary"])}</p>'
            f'{ul_html}'
            f'</article>'
        )

    inner = "".join(cards)
    hidden_attr = "" if cards else " hidden"
    return (
        f'<section class="atlas-features gemini-mapped-section" id="gemini-mapped-{_e(node_path.replace("/", "-"))}" '
        f'data-gemini-atlas-slot="{_e(node_path)}" data-gemini-prefix="{_e(prefix)}"{hidden_attr}>'
        f'<h2>Mapped from Gemini Chats &amp; Interests</h2>'
        f'<div class="gemini-mapped-list" style="display:grid;gap:14px;">{inner}</div>'
        f'</section>'
    )
