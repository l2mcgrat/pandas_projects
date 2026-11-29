"""Multi-subsection Theory & Application mapping, Whiteboard themes, and bidirectional 3rd-layer hyperlinks.

Keeps Theory and Application distinct from empirical data Studies:
  - A Theory entry (TH-XX) captures first-principles foundations, governing equations, and spatial/temporal
    boundary conditions (from a Google Doc, a linked Gemini chat GM-XX, or direct authoring) and maps onto
    ONE OR MORE 3rd-layer subsections simultaneously.
  - Every mapped 3rd-layer webpage renders its Theory & Application cards alongside direct bidirectional
    hyperlinks to all sibling and cross-field 3rd-layer subsections sharing that Theory or Application.
  - Whiteboard Weekly & Monthly Themes (S&E and B&E) surface on Workbench and on the Science & Engineering
    and Business & Economics field pages.
"""

from __future__ import annotations

from html import escape
import re
from typing import Any

from .atlas import NODES, ROOT as ATLAS_ROOT, lineage, walk
from .gemini_log import DOMAIN_HINTS, resolve_atlas_path

THEORY_DOMAIN_HINTS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (
        ("continuity equation", "divergence", "flux", "gauss", "surface integral", "volume integral", "boundary", "surfaces", "conservation law"),
        (
            "Science-and-Engineering/Mathematics/Calculus-and-Vectors",
            "Career-and-Education/Educational-Favourites/Continuum-Mechanics",
            "Career-and-Education/Educational-Favourites/Vector-Calculus",
            "Science-and-Engineering/Physics/Electromagnetism",
            "Science-and-Engineering/Physics/Quantum-Mechanics",
            "Science-and-Engineering/Physics/Thermodynamics",
        ),
    ),
    (
        ("ai capabilit", "economic stability", "labor displacement", "task automation", "iceberg", "macroeconomic stab"),
        (
            "Business-and-Economics/Emerging-Industries/Artificial-Intelligence",
            "Business-and-Economics/Macroeconomics/Business-Cycles",
            "Business-and-Economics/Macroeconomics/Economic-Growth",
            "Business-and-Economics/Macroeconomics/Monetary-Policy",
            "Business-and-Economics/Macroeconomics/Fiscal-Policy",
            "Science-and-Engineering/Computer-Science/Artificial-Intelligence",
        ),
    ),
    (
        ("nernst", "butler-volmer", "intercalation", "overpotential", "chemical potential", "redox"),
        (
            "Science-and-Engineering/Chemistry/Electrochemistry",
            "Science-and-Engineering/Chemistry/Physical-Chemistry",
            "Science-and-Engineering/Physics/Thermodynamics",
            "Science-and-Engineering/Chemistry/Materials-Chemistry",
        ),
    ),
    (
        ("clausius-clapeyron", "bowen ratio", "humidity", "diurnal", "boundary-layer", "radiative"),
        (
            "Science-and-Engineering/Chemistry/Physical-Chemistry",
            "Science-and-Engineering/Physics/Thermodynamics",
        ),
    ),
    (
        ("nash", "supergame", "bertrand", "cournot", "collusion", "grim-trigger", "replicator"),
        (
            "Business-and-Economics/Microeconomics/Game-Theory",
            "Business-and-Economics/Microeconomics/Market-Structures",
            "Science-and-Engineering/Computer-Science/Simulations",
        ),
    ),
)

_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "into", "about", "what", "when", "where",
    "which", "how", "why", "does", "have", "been", "were", "will", "would", "could", "should",
    "their", "there", "your", "theory", "application", "notes", "note", "some", "more", "than",
})


def _e(val: Any) -> str:
    return escape(str(val if val is not None else ""), quote=True)


def _tokens(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]{3,}", text.lower()) if w not in _STOPWORDS]


def parse_atlas_path_list(raw: str | list[str] | None) -> list[str]:
    """Parse a comma/semicolon/pipe-separated string or list into canonical deduplicated Atlas paths."""
    if not raw:
        return []
    parts = raw if isinstance(raw, list) else re.split(r"[,;|\n]+", str(raw))
    out: list[str] = []
    seen: set[str] = set()
    for part in parts:
        tok = str(part).strip()
        if not tok or re.match(r"^(?:ST|TH|AP|GM|WB|TD|RL|VN|RB)-\d", tok, re.I):
            continue
        resolved = resolve_atlas_path(tok)
        if resolved and resolved not in seen and NODES[resolved].depth >= 2:
            seen.add(resolved)
            out.append(resolved)
    return out


def entry_atlas_paths(entry: dict[str, Any]) -> list[str]:
    """Return all deduplicated Atlas paths mapped to a Theory or Application (primary first)."""
    out: list[str] = []
    seen: set[str] = set()
    for candidate in (
        [entry.get("atlasPath", "")]
        + parse_atlas_path_list(entry.get("secondaryPaths", ""))
        + parse_atlas_path_list(entry.get("atlasPaths", []))
        + parse_atlas_path_list(entry.get("linkages", ""))
    ):
        if candidate and candidate in NODES and candidate not in seen and NODES[candidate].depth >= 2:
            seen.add(candidate)
            out.append(candidate)
    return out


def suggest_multi_atlas_paths(title: str, body: str = "", equation: str = "", limit: int = 5) -> list[str]:
    """Deterministically suggest 1..limit matching 3rd-layer subsections for a Theory or Application."""
    combined_low = f"{title}\n{body}\n{equation}".lower()
    scores: dict[str, float] = {}

    for phrases, targets in THEORY_DOMAIN_HINTS:
        hits = sum(combined_low.count(p) for p in phrases if p in combined_low)
        if hits:
            for rank, target in enumerate(targets):
                if target in NODES:
                    scores[target] = scores.get(target, 0.0) + hits * (8.0 - rank * 0.5)

    for phrases, target in DOMAIN_HINTS:
        if target in NODES:
            hits = sum(combined_low.count(p) for p in phrases if p in combined_low)
            if hits:
                scores[target] = scores.get(target, 0.0) + hits * 5.0

    title_toks = set(_tokens(title))
    body_toks = _tokens(body)
    for node in walk(ATLAS_ROOT):
        if node.depth != 3:
            continue
        node_words = set(_tokens(node.title.replace("&", " ") + " " + node.path.replace("/", " ").replace("-", " ")))
        tag_words = set(_tokens(node.tagline))
        sc = scores.get(node.path, 0.0)
        sc += len(title_toks & node_words) * 4.5
        for bt in body_toks:
            if bt in node_words:
                sc += 1.4
            elif bt in tag_words:
                sc += 0.6
        if sc > 0:
            scores[node.path] = sc

    ranked = [p for p, _ in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0])) if NODES[p].depth == 3]
    if not ranked:
        ranked = ["Science-and-Engineering/Mathematics/Calculus-and-Vectors"]
    return ranked[: max(1, limit)]


def _leaf_pill_link(path: str, prefix: str, *, is_current: bool = False) -> str:
    if path not in NODES:
        return ""
    node = NODES[path]
    chain = lineage(node)
    branch_lbl = f"{chain[2].title} · {node.title}" if len(chain) > 2 else node.title
    if is_current:
        return (
            f'<span class="wb-linkage-pill wb-theory-leaf-pill is-current" aria-current="page">'
            f'📍 {_e(branch_lbl)} <small>(this page)</small></span>'
        )
    return (
        f'<a class="wb-linkage-pill wb-theory-leaf-pill" href="{_e(prefix + node.url)}">'
        f'↗ {_e(branch_lbl)}</a>'
    )


def atlas_whiteboard_banner_html(field_path: str, workbench: dict[str, Any] | None, prefix: str) -> str:
    """Render the active Weekly & Monthly Whiteboard Theme banner on S&E and B&E 1st-layer field pages."""
    if not workbench or field_path not in ("Science-and-Engineering", "Business-and-Economics"):
        return ""
    track = "S&E" if field_path == "Science-and-Engineering" else "B&E"
    themes = [
        t for t in workbench.get("whiteboardThemes", [])
        if t.get("track") == track and t.get("status", "active") in ("active", "upcoming")
    ]
    if not themes:
        return ""

    cards = []
    for item in themes:
        paths = parse_atlas_path_list(item.get("atlasPaths", ""))
        pills = "".join(_leaf_pill_link(p, prefix) for p in paths)
        eq_raw = str(item.get("equationLatex") or "").strip()
        eq_html = (
            f'<div class="wb-whiteboard-eq" aria-label="Whiteboard governing equation">\\[{escape(eq_raw)}\\]</div>'
            if eq_raw
            else ""
        )
        sub_raw = str(item.get("subtitle") or "").strip()
        sub_badge = f' · <span class="wb-channel">{_e(sub_raw)}</span>' if sub_raw else ""
        linked_tokens = [tok.strip() for tok in str(item.get("linkedIds") or "").split(",") if tok.strip()]
        linked_str = (
            " · ".join(f"<code>{_e(tok)}</code>" for tok in linked_tokens)
            if linked_tokens
            else ""
        )
        cards.append(
            f'<article class="study-reg-card wb-whiteboard-card" data-whiteboard-card="{_e(item["id"])}">'
            f'<div class="study-reg-head">'
            f'<div><span class="eyebrow">📋 Whiteboard Weekly Theme · {_e(item.get("monthLabel", ""))} · Week of {_e(item.get("weekOf", ""))}{sub_badge}</span>'
            f'<h3 style="margin:4px 0 0;">{_e(item["title"])}</h3></div>'
            f'<div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;">'
            f'<a class="button ghost" href="{_e(prefix)}Workbench/index.html#wb-whiteboard-themes">Whiteboard &amp; Theory Mapper ↗</a>'
            f'</div></div>'
            f'{eq_html}'
            f'<p style="margin:8px 0 0;color:#e5e9f7;line-height:1.6;">{_e(item.get("ideaNotes", ""))}</p>'
            + (
                f'<div class="wb-crosslink-bar">'
                f'<span class="wb-crosslink-label">🔗 Connected 3rd-Layer Subsections:</span>'
                f'<div class="wb-crosslink-pills">{pills}</div>'
                + (f'<small style="color:#9aa3bf;">Linked Workbench items: {linked_str}</small>' if linked_str else "")
                + '</div>'
                if pills
                else ""
            )
            + "</article>"
        )

    track_name = "Science & Engineering" if track == "S&E" else "Business & Economics"
    return (
        f'<section class="atlas-features wb-whiteboard-banner" id="whiteboard-theme-{_e(field_path.lower())}" '
        f'aria-labelledby="whiteboard-heading-{_e(field_path.lower())}">'
        f'<h2 id="whiteboard-heading-{_e(field_path.lower())}">Current Whiteboard Theme · {_e(track_name)}</h2>'
        f'<div style="display:grid;gap:14px;">{"".join(cards)}</div>'
        f'</section>'
    )


def atlas_theory_app_cards_html(node_path: str, workbench: dict[str, Any] | None, prefix: str) -> str:
    """Render mapped Theory & Application modules on a 3rd-layer page with bidirectional hyperlinks to all peer 3rd-layer pages."""
    if node_path not in NODES or NODES[node_path].depth != 3:
        return ""
    theory_all = (workbench or {}).get("theoryQueue", [])
    apps_all = (workbench or {}).get("applicationsQueue", [])
    studies_by_id = {s["id"]: s for s in (workbench or {}).get("studyQueue", [])}
    gemini_by_id = {g["id"]: g for g in (workbench or {}).get("geminiMappings", [])}
    theory_by_id = {t["id"]: t for t in theory_all}
    apps_by_id = {a["id"]: a for a in apps_all}

    matched_theory = [t for t in theory_all if node_path in entry_atlas_paths(t)]
    matched_apps = [a for a in apps_all if node_path in entry_atlas_paths(a)]

    # Also pull in any companion Application directly linked to a matched Theory (or vice versa)
    matched_theory_ids = {t["id"] for t in matched_theory}
    matched_app_ids = {a["id"] for a in matched_apps}
    for t in list(matched_theory):
        for tok in re.findall(r"\bAP-\d+\b", str(t.get("linkages", ""))):
            if tok in apps_by_id and tok not in matched_app_ids:
                matched_apps.append(apps_by_id[tok])
                matched_app_ids.add(tok)
    for a in list(matched_apps):
        linked_th_tokens = re.findall(r"\bTH-\d+\b", f"{a.get('theoryId', '')},{a.get('linkages', '')}")
        for tok in linked_th_tokens:
            if tok in theory_by_id and tok not in matched_theory_ids:
                matched_theory.append(theory_by_id[tok])
                matched_theory_ids.add(tok)

    cards: list[str] = []
    all_peer_paths: list[str] = []

    for t in matched_theory:
        t_paths = entry_atlas_paths(t)
        # Include 3rd-layer paths from linked Applications & Studies so Theory <-> Application <-> 3rd-layer pages form a complete graph
        for tok in re.findall(r"\b(?:AP-\d+|ST-\d{2}-\d{2})\b", str(t.get("linkages", ""))):
            if tok in apps_by_id:
                for p in entry_atlas_paths(apps_by_id[tok]):
                    if p not in t_paths:
                        t_paths.append(p)
            elif tok in studies_by_id:
                sp = studies_by_id[tok].get("atlasPath", "")
                if sp in NODES and sp not in t_paths:
                    t_paths.append(sp)
        for p in t_paths:
            if p != node_path and p not in all_peer_paths and NODES[p].depth >= 2:
                all_peer_paths.append(p)

        eq_raw = str(t.get("governingEquation") or "").strip()
        eq_html = (
            f'<div class="wb-whiteboard-eq" aria-label="Governing equation">\\[{escape(eq_raw)}\\]</div>'
            if eq_raw
            else ""
        )
        gem_id = str(t.get("geminiId") or "").strip()
        gem_badge = ""
        if gem_id:
            gem_title = gemini_by_id.get(gem_id, {}).get("title", "Linked Gemini Chat")
            gem_badge = f' · <a href="{_e(prefix)}Workbench/index.html#wb-gemini-mapper" title="{_e(gem_title)}">📲 {_e(gem_id)}</a>'
        doc_url = str(t.get("docUrl") or "").strip()
        doc_badge = (
            f' · <a href="{_e(doc_url)}" target="_blank" rel="noopener noreferrer">📄 Google Doc ↗</a>'
            if doc_url.startswith("http")
            else ""
        )
        cross_pills = "".join(_leaf_pill_link(p, prefix, is_current=(p == node_path)) for p in t_paths)
        cards.append(
            f'<article class="study-reg-card wb-theory-mapped-card" data-theory-card="{_e(t["id"])}">'
            f'<div class="study-reg-head">'
            f'<div><span class="eyebrow"><code>{_e(t["id"])}</code> · 📐 Theory · {_e(t["category"])} · {_e(t["createdOn"])}{gem_badge}{doc_badge}</span>'
            f'<h3 style="margin:3px 0 0;">{_e(t["title"])}</h3></div>'
            f'<a class="button ghost" href="{_e(prefix)}Workbench/index.html#wb-theory-form">Open Theory Mapper ↗</a>'
            f'</div>'
            f'{eq_html}'
            f'<p style="margin:8px 0 0;color:#e5e9f7;line-height:1.6;">{_e(t["scopePrompt"])}</p>'
            + (
                f'<div class="wb-crosslink-bar">'
                f'<span class="wb-crosslink-label">🔗 Connected 3rd-Layer Sections ({len(t_paths)} linked):</span>'
                f'<div class="wb-crosslink-pills">{cross_pills}</div>'
                f'</div>'
                if len(t_paths) > 1 or (t_paths and t_paths[0] != node_path)
                else ""
            )
            + "</article>"
        )

    for a in matched_apps:
        a_paths = entry_atlas_paths(a)
        th_refs = re.findall(r"\bTH-\d+\b", f"{a.get('theoryId', '')},{a.get('linkages', '')}")
        for th_id in th_refs:
            if th_id in theory_by_id:
                for p in entry_atlas_paths(theory_by_id[th_id]):
                    if p not in a_paths:
                        a_paths.append(p)
        for p in a_paths:
            if p != node_path and p not in all_peer_paths and NODES[p].depth >= 2:
                all_peer_paths.append(p)

        th_badge = ""
        if th_refs:
            th_badge = " · Grounded in " + ", ".join(f"<code>{_e(tid)}</code>" for tid in dict.fromkeys(th_refs))
        doc_url = str(a.get("docUrl") or "").strip()
        doc_badge = (
            f' · <a href="{_e(doc_url)}" target="_blank" rel="noopener noreferrer">📄 Google Doc ↗</a>'
            if doc_url.startswith("http")
            else ""
        )
        cross_pills = "".join(_leaf_pill_link(p, prefix, is_current=(p == node_path)) for p in a_paths)
        cards.append(
            f'<article class="study-reg-card wb-app-mapped-card" data-app-card="{_e(a["id"])}">'
            f'<div class="study-reg-head">'
            f'<div><span class="eyebrow"><code>{_e(a["id"])}</code> · ⚙️ Application · {_e(a["domain"])} · {_e(a["createdOn"])}{th_badge}{doc_badge}</span>'
            f'<h3 style="margin:3px 0 0;">{_e(a["title"])}</h3></div>'
            f'<a class="button ghost" href="{_e(prefix)}Workbench/index.html#wb-app-form">Manage Application ↗</a>'
            f'</div>'
            f'<p style="margin:8px 0 0;color:#e5e9f7;line-height:1.58;"><strong>Mechanism &amp; System:</strong> {_e(a["systemDesign"])}</p>'
            f'<p style="margin:6px 0 0;color:#cfd5ea;line-height:1.55;"><strong>Impact &amp; Benefit:</strong> {_e(a["societalBenefit"])}</p>'
            + (
                f'<div class="wb-crosslink-bar">'
                f'<span class="wb-crosslink-label">🔗 Connected 3rd-Layer Sections ({len(a_paths)} linked):</span>'
                f'<div class="wb-crosslink-pills">{cross_pills}</div>'
                f'</div>'
                if len(a_paths) > 1 or (a_paths and a_paths[0] != node_path)
                else ""
            )
            + "</article>"
        )

    peer_summary_bar = ""
    if all_peer_paths:
        peer_pills = "".join(_leaf_pill_link(p, prefix) for p in all_peer_paths)
        peer_summary_bar = (
            f'<nav class="wb-peer-bridge-nav" aria-label="Cross-linked 3rd-layer subsections">'
            f'<span class="wb-crosslink-label">🧭 Jump to Cross-Linked 3rd-Layer Subsections:</span>'
            f'<div class="wb-crosslink-pills">{peer_pills}</div>'
            f'</nav>'
        )

    inner = peer_summary_bar + "".join(cards)
    hidden_attr = "" if cards else " hidden"
    return (
        f'<section class="atlas-features wb-theory-app-section" id="theory-app-{_e(node_path.replace("/", "-"))}" '
        f'data-theory-atlas-slot="{_e(node_path)}" data-theory-prefix="{_e(prefix)}"{hidden_attr}>'
        f'<h2>Connected Theory, Applications &amp; Cross-Section Links</h2>'
        f'<div class="wb-theory-app-list" style="display:grid;gap:14px;">{inner}</div>'
        f'</section>'
    )


def node_has_theory_equation(node_path: str, workbench: dict[str, Any] | None) -> bool:
    """Return True if any Theory module mapped to ``node_path`` carries a LaTeX governing equation."""
    if not workbench:
        return False
    for t in workbench.get("theoryQueue", []):
        if str(t.get("governingEquation") or "").strip() and node_path in entry_atlas_paths(t):
            return True
    return False
