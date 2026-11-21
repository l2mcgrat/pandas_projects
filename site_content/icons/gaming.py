"""Overall Performance icons: finances, stability, time, athletics, memory and health."""

import math


def _burst(cx: float, cy: float, inner: float, outer: float, count: int, start: float = 0) -> str:
    lines = []
    for i in range(count):
        angle = math.radians(start + i * 360 / count)
        c, s = math.cos(angle), math.sin(angle)
        lines.append(f"M{cx + inner * c:.1f} {cy + inner * s:.1f}L{cx + outer * c:.1f} {cy + outer * s:.1f}")
    return "".join(lines)


def _star(cx: float, cy: float, outer: float, inner: float) -> str:
    return " ".join(f"{cx + (outer if i % 2 == 0 else inner) * math.cos(math.radians(-90 + i * 36)):.1f},"
                    f"{cy + (outer if i % 2 == 0 else inner) * math.sin(math.radians(-90 + i * 36)):.1f}" for i in range(10))


def _grid(x0: int, y0: int, columns: int, rows: int, size: int, gap: int) -> str:
    return "".join(f"M{x0 + c * (size + gap)} {y0 + r * (size + gap)}h{size}v{size}h-{size}z" for r in range(rows) for c in range(columns))


ICONS = {
    "Overall-Performance/Finances": {
        "draw": '<ellipse cx="22" cy="46" rx="11" ry="4"/><path d="M11 40c0 2.2 5 4 11 4s11-1.8 11-4M11 34c0 2.2 5 4 11 4s11-1.8 11-4"/>'
                '<ellipse cx="22" cy="28" rx="11" ry="4"/><path d="M11 28v18M33 28v18"/>'
                '<path class="a" pathLength="1" stroke-dasharray="1" d="M36 44l7-9 5 4 8-19"/><path class="b" d="M51 19h6v6"/>',
        "parts": (("a", "0%,7%{stroke-dashoffset:1}67%,100%{stroke-dashoffset:0}", "46px 32px", "2.1s", "ease-out"),
                  ("b", "0%,56%{transform:scale(.6);opacity:.25}78%{transform:scale(1.18);opacity:1}100%{transform:scale(1);opacity:.85}", "54px 22px", "2.1s", "ease-out")),
    },
    "Overall-Performance/Stability": {
        "draw": '<path d="M32 10v42M20 52h24"/><g class="a"><path d="M12 22h40"/><path d="M14 22l-5 12a6 6 0 0 0 10 0zM50 22l-5 12a6 6 0 0 0 10 0z"/></g>'
                '<circle class="b" cx="32" cy="14" r="2.8" fill="currentColor" stroke="none"/>',
        "parts": (("a", "0%,100%{transform:rotate(0deg)}27%{transform:rotate(-5.5deg)}58%{transform:rotate(3.5deg)}82%{transform:rotate(-1.2deg)}", "32px 22px", "2.7s", "ease-in-out"),
                  ("b", "0%,100%{transform:scale(1);opacity:.9}51%{transform:scale(1.32);opacity:.45}", "32px 14px", "2.7s", "ease-in-out")),
    },
    "Overall-Performance/Time": {
        "draw": '<circle cx="32" cy="34" r="20"/><path d="M26 8h12M32 8v6M47 17l4-4"/>'
                '<path opacity=".45" d="M32 18v3M48 34h-3M32 50v-3M16 34h3"/>'
                '<path class="a" d="M32 34V21"/><path class="b" d="M32 34l10 6"/>',
        "parts": (("a", "0%{transform:rotate(0deg)}25%{transform:rotate(90deg)}75%{transform:rotate(270deg)}100%{transform:rotate(360deg)}", "32px 34px", "3.8s", "linear"),
                  ("b", "0%,100%{transform:rotate(0deg)}49%{transform:rotate(32deg)}", "32px 34px", "3.8s", "ease-in-out")),
    },
    "Overall-Performance/Athletics": {
        "draw": '<path d="M22 20h20a12 12 0 0 1 0 24H22a12 12 0 0 1 0-24z"/>'
                '<path opacity=".45" stroke-dasharray="2 3" d="M22 26h20a6 6 0 0 1 0 12H22a6 6 0 0 1 0-12z"/><path opacity=".6" d="M32 14v8"/>'
                '<circle class="a" cx="32" cy="20" r="2.6" fill="currentColor" stroke="none"/>',
        "parts": (("a", "0%{transform:translate(0px,0px)}9%{transform:translate(10px,0px)}17%{transform:translate(18.5px,3.5px)}25%{transform:translate(22px,12px)}"
                        "33%{transform:translate(18.5px,20.5px)}41%{transform:translate(10px,24px)}59%{transform:translate(-10px,24px)}67%{transform:translate(-18.5px,20.5px)}"
                        "75%{transform:translate(-22px,12px)}83%{transform:translate(-18.5px,3.5px)}91%{transform:translate(-10px,0px)}100%{transform:translate(0px,0px)}",
                   "32px 20px", "3.6s", "linear"),),
    },
    "Overall-Performance/Memory": {
        "draw": '<rect x="12" y="14" width="30" height="22" rx="2" transform="rotate(-8 27 25)"/>'
                '<g class="a"><rect x="20" y="24" width="32" height="24" rx="2"/><path d="M33 31c0-3 6-3 6 0s-3 3-3 5M36 41v.5"/></g>'
                '<path class="b" d="M52 10l1.2 2.8 2.8 1.2-2.8 1.2L52 18l-1.2-2.8-2.8-1.2 2.8-1.2z"/>',
        "parts": (("a", "0%,40%,100%{transform:scaleX(1)}55%{transform:scaleX(0)}70%{transform:scaleX(-1)}85%{transform:scaleX(0)}", "36px 36px", "3s", "ease-in-out"),
                  ("b", "0%,100%{opacity:.3;transform:scale(.8)}50%{opacity:1;transform:scale(1.2)}", "52px 14px", "1.5s", "ease-in-out")),
    },
    "Overall-Performance/Health": {
        "draw": '<path class="b" d="M32 54C18 44 8 34 8 22a12 12 0 0 1 24-4 12 12 0 0 1 24 4c0 12-10 22-24 32z"/>'
                '<path class="a" pathLength="1" stroke-dasharray="1" d="M12 32h10l3-6 4 12 4-16 4 10h15"/>',
        "parts": (("a", "0%{stroke-dashoffset:1}55%,85%{stroke-dashoffset:0}100%{stroke-dashoffset:-1}", "32px 30px", "1.8s", "linear"),
                  ("b", "0%,100%{transform:scale(1)}12%{transform:scale(1.06)}24%{transform:scale(.99)}36%{transform:scale(1.04)}", "32px 34px", "1.8s", "ease-out")),
    },
    "Overall-Performance/Finances/Cash-Flow-and-Budgeting": {
        "draw": '<rect x="14" y="18" width="36" height="28" rx="4"/><circle cx="32" cy="32" r="5"/>'
                '<g class="a"><path d="M10 12h18M23 8l5 4-5 4"/></g>'
                '<g class="b"><path d="M54 52H36M41 48l-5 4 5 4"/></g>',
        "parts": (("a", "0%,100%{transform:translateX(-3px);opacity:.45}47%{transform:translateX(5px);opacity:1}", "19px 12px", "1.9s", "ease-in-out"),
                  ("b", "0%,100%{transform:translateX(3px);opacity:.45}53%{transform:translateX(-5px);opacity:1}", "45px 52px", "1.9s", "ease-in-out")),
    },
    "Overall-Performance/Finances/Savings-and-Net-Worth": {
        "draw": '<rect x="12" y="16" width="40" height="36" rx="5"/><path d="M20 52v4M44 52v4M24 16v-4h16v4"/>'
                '<g class="a"><circle cx="32" cy="34" r="9"/><path d="M32 25v5M32 38v5M23 34h5M36 34h5"/></g>'
                '<circle class="b" cx="32" cy="34" r="2.2" fill="currentColor" stroke="none"/>',
        "parts": (("a", "0%,14%{transform:rotate(0deg)}56%,100%{transform:rotate(120deg)}", "32px 34px", "2.6s", "ease-in-out"),
                  ("b", "0%,48%,100%{opacity:.4;transform:scale(.85)}68%{opacity:1;transform:scale(1.28)}", "32px 34px", "2.6s", "ease-out")),
    },
    "Overall-Performance/Finances/Investing-and-Portfolio": {
        "draw": '<circle cx="28" cy="34" r="18"/><path d="M28 16v18h18"/><path d="M15 47l13-13"/>'
                '<g class="a"><path d="M31 31V13a18 18 0 0 1 18 18z"/></g>'
                '<path class="b" d="M46 12l6-4m0 0v5m0-5h-5"/>',
        "parts": (("a", "0%,100%{transform:translate(0px,0px)}44%{transform:translate(3.5px,-3.5px)}76%{transform:translate(2px,-2px)}", "36px 25px", "2.2s", "ease-in-out"),
                  ("b", "0%,30%,100%{opacity:.35;transform:translate(0px,0px)}62%{opacity:1;transform:translate(2px,-2px)}", "49px 10px", "2.2s", "ease-out")),
    },
    "Overall-Performance/Finances/Income-and-Compensation": {
        "draw": '<path d="M8 54h48"/><rect x="12" y="38" width="8" height="16" rx="1"/><rect x="24" y="30" width="8" height="24" rx="1"/>'
                '<rect x="36" y="22" width="8" height="32" rx="1"/><rect class="a" x="48" y="14" width="6" height="40" rx="1"/>'
                '<circle class="b" cx="18" cy="18" r="6"/>',
        "parts": (("a", "0%,100%{transform:scaleY(.72)}52%{transform:scaleY(1.06)}", "51px 54px", "2.1s", "ease-in-out"),
                  ("b", "0%,100%{transform:translateY(0px) scale(1)}46%{transform:translateY(-3.5px) scale(1.12)}", "18px 18px", "2.1s", "ease-in-out")),
    },
    "Overall-Performance/Finances/Tax-and-Cost-Optimization": {
        "draw": '<path d="M16 10h28v44l-5-3-5 3-4-3-4 3-5-3-5 3z"/><path d="M22 20h16M22 27h12M22 34h16"/>'
                '<g class="a"><path d="M40 36l14-10M40 26l14 10"/></g>'
                '<circle class="b" cx="25" cy="42" r="2.2" fill="currentColor" stroke="none"/>',
        "parts": (("a", "0%,100%{transform:rotate(0deg) scale(1)}36%{transform:rotate(-16deg) scale(1.08)}68%{transform:rotate(8deg) scale(.95)}", "47px 31px", "1.7s", "ease-in-out"),
                  ("b", "0%,100%{opacity:.45}54%{opacity:1}", "25px 42px", "1.7s", "ease-in-out")),
    },
    "Overall-Performance/Finances/Financial-Goals-and-Milestones": {
        "draw": '<path d="M8 54l16-24 10 12 14-22 8 34z"/><path d="M20 36l5 3 5-3"/>'
                '<g class="a"><path d="M48 20V8"/><path d="M48 8l9 3.5L48 15"/></g>'
                f'<polygon class="b" points="{_star(22, 16, 4.8, 2.1)}"/>',
        "parts": (("a", "0%,100%{transform:skewY(0deg)}41%{transform:skewY(7deg)}73%{transform:skewY(-4deg)}", "48px 14px", "1.9s", "ease-in-out"),
                  ("b", "0%,100%{transform:scale(.82) rotate(0deg);opacity:.45}52%{transform:scale(1.18) rotate(24deg);opacity:1}", "22px 16px", "1.9s", "ease-in-out")),
    },
    "Overall-Performance/Stability/Daily-Routines-and-Habits": {
        "draw": '<path d="M8 42h48"/><path d="M18 42a14 14 0 0 1 28 0"/>'
                '<g class="a"><path d="M32 22v-8M18 28l-5-5M46 28l5-5"/></g>'
                '<path class="b" d="M16 50l4 4 8-8M36 50l4 4 8-8"/>',
        "parts": (("a", "0%,100%{transform:translateY(2px);opacity:.45}48%{transform:translateY(-2.5px);opacity:1}", "32px 24px", "2.4s", "ease-in-out"),
                  ("b", "0%,26%{opacity:.3;transform:scale(.92)}64%,100%{opacity:1;transform:scale(1.04)}", "32px 50px", "2.4s", "ease-out")),
    },
    "Overall-Performance/Stability/Environment-and-Living": {
        "draw": '<path d="M10 30 32 12l22 18"/><path d="M16 26v26h32V26"/><rect x="27" y="38" width="10" height="14" rx="1"/>'
                '<g class="a"><path d="M46 52c0-7 4-12 8-14-1 7-3 12-8 14z"/></g>'
                '<circle class="b" cx="32" cy="24" r="2.6"/>',
        "parts": (("a", "0%,100%{transform:rotate(0deg)}43%{transform:rotate(-9deg)}77%{transform:rotate(4deg)}", "46px 52px", "2.5s", "ease-in-out"),
                  ("b", "0%,100%{opacity:.5;transform:scale(.9)}51%{opacity:1;transform:scale(1.22)}", "32px 24px", "2.5s", "ease-in-out")),
    },
    "Overall-Performance/Stability/Social-and-Relationships": {
        "draw": '<circle class="a" cx="25" cy="32" r="13"/><circle class="b" cx="39" cy="32" r="13"/>'
                '<circle cx="32" cy="32" r="2.5" fill="currentColor" stroke="none"/>',
        "parts": (("a", "0%,100%{transform:translateX(-2.5px)}49%{transform:translateX(1.8px)}", "25px 32px", "2.3s", "ease-in-out"),
                  ("b", "0%,100%{transform:translateX(2.5px)}49%{transform:translateX(-1.8px)}", "39px 32px", "2.3s", "ease-in-out")),
    },
    "Overall-Performance/Stability/Emotional-Regulation": {
        "draw": '<path opacity=".35" stroke-dasharray="2 3" d="M8 32h48"/>'
                '<path class="a" d="M8 32q6-14 12 0t12 0q6-5 12 0t12 0"/>'
                '<circle class="b" cx="52" cy="32" r="3"/>',
        "parts": (("a", "0%,100%{transform:scaleY(1)}46%{transform:scaleY(.42)}78%{transform:scaleY(.72)}", "32px 32px", "2.8s", "ease-in-out"),
                  ("b", "0%,100%{transform:scale(.88);opacity:.55}46%{transform:scale(1.24);opacity:1}", "52px 32px", "2.8s", "ease-in-out")),
    },
    "Overall-Performance/Stability/Risk-and-Contingency": {
        "draw": '<path class="b" d="M32 8l20 8v14c0 13-8 21-20 26-12-5-20-13-20-26V16z"/>'
                '<path class="a" pathLength="1" stroke-dasharray="1" d="M23 32l6 6 12-13"/>',
        "parts": (("a", "0%,11%{stroke-dashoffset:1}63%,100%{stroke-dashoffset:0}", "32px 32px", "2.2s", "ease-out"),
                  ("b", "0%,100%{transform:scale(1)}34%{transform:scale(1.045)}68%{transform:scale(.985)}", "32px 32px", "2.2s", "ease-in-out")),
    },
    "Overall-Performance/Stability/Life-Equilibrium": {
        "draw": '<path d="M24 54h16l-8-10z"/><g class="a"><rect x="20" y="34" width="24" height="8" rx="3"/>'
                '<rect x="23" y="25" width="18" height="8" rx="3"/><circle cx="32" cy="18" r="5"/></g>'
                '<path class="b" d="M12 20h6M46 20h6"/>',
        "parts": (("a", "0%,100%{transform:rotate(0deg) translateY(0px)}33%{transform:rotate(3.2deg) translateY(-.8px)}69%{transform:rotate(-2.8deg) translateY(-.5px)}",
                   "32px 42px", "2.9s", "ease-in-out"),
                  ("b", "0%,100%{opacity:.28}50%{opacity:.95}", "32px 20px", "2.9s", "ease-in-out")),
    },
    "Overall-Performance/Time/Time-Allocation-Ledger": {
        "draw": f'<path d="{_grid(10, 12, 4, 3, 9, 3)}"/>'
                '<rect class="a" x="10" y="12" width="9" height="9" fill="currentColor" fill-opacity=".45"/>'
                '<path class="b" d="M10 52h44"/>',
        "parts": (("a", "0%,18%{transform:translate(0px,0px)}24%,44%{transform:translate(12px,0px)}50%,70%{transform:translate(24px,12px)}76%,94%{transform:translate(36px,24px)}100%{transform:translate(0px,0px)}",
                   "14.5px 16.5px", "3.4s", "steps(1,end)"),
                  ("b", "0%,100%{opacity:.4;transform:scaleX(.94)}53%{opacity:1;transform:scaleX(1.02)}", "32px 52px", "3.4s", "ease-in-out")),
    },
    "Overall-Performance/Time/Deep-Work-and-Focus": {
        "draw": '<circle cx="32" cy="32" r="20"/><circle class="a" cx="32" cy="32" r="11"/>'
                '<path d="M32 6v8M32 50v8M6 32h8M50 32h8"/>'
                '<circle class="b" cx="32" cy="32" r="3.2" fill="currentColor" stroke="none"/>',
        "parts": (("a", "0%,100%{transform:scale(1.14);opacity:.55}52%{transform:scale(.78);opacity:1}", "32px 32px", "2.4s", "ease-in-out"),
                  ("b", "0%,100%{transform:scale(.85)}52%{transform:scale(1.3)}", "32px 32px", "2.4s", "ease-in-out")),
    },
    "Overall-Performance/Time/Weekly-Rhythm-and-Blocks": {
        "draw": '<path d="M8 52h48"/><rect x="10" y="34" width="4" height="18"/><rect x="17" y="24" width="4" height="28"/>'
                '<rect x="24" y="28" width="4" height="24"/><rect x="31" y="18" width="4" height="34"/><rect x="38" y="26" width="4" height="26"/>'
                '<rect x="45" y="36" width="4" height="16"/><rect x="52" y="40" width="4" height="12"/>'
                '<circle class="a" cx="12" cy="12" r="2.8" fill="currentColor" stroke="none"/>',
        "parts": (("a", "0%,11%{transform:translateX(0px)}15%,26%{transform:translateX(7px)}30%,41%{transform:translateX(14px)}45%,56%{transform:translateX(21px)}"
                        "60%,71%{transform:translateX(28px)}75%,86%{transform:translateX(35px)}90%,100%{transform:translateX(42px)}", "12px 12px", "3.3s", "steps(1,end)"),),
    },
    "Overall-Performance/Time/Screen-Time-and-Friction": {
        "draw": '<rect x="18" y="8" width="28" height="48" rx="4"/><path d="M28 13h8M30 50h4"/>'
                '<path class="a" d="M10 14l44 36"/><circle class="b" cx="32" cy="31" r="6"/>',
        "parts": (("a", "0%,100%{transform:scale(.94);opacity:.75}47%{transform:scale(1.05);opacity:1}", "32px 32px", "2s", "ease-in-out"),
                  ("b", "0%,100%{opacity:.85;transform:scale(1)}47%{opacity:.22;transform:scale(.76)}", "32px 31px", "2s", "ease-in-out")),
    },
    "Overall-Performance/Time/Deadlines-and-Commitments": {
        "draw": '<rect x="10" y="12" width="44" height="42" rx="3"/><path d="M10 22h44M20 8v8M44 8v8"/>'
                '<g class="a"><circle cx="32" cy="37" r="9"/><path d="M32 37v-5l4 4"/></g>'
                '<circle class="b" cx="46" cy="29" r="2.2" fill="currentColor" stroke="none"/>',
        "parts": (("a", "0%,100%{transform:rotate(0deg)}38%{transform:rotate(18deg)}74%{transform:rotate(-8deg)}", "32px 37px", "1.8s", "ease-in-out"),
                  ("b", "0%,44%,100%{opacity:1;transform:scale(1)}66%{opacity:.2;transform:scale(1.45)}", "46px 29px", "1.8s", "ease-out")),
    },
    "Overall-Performance/Time/Rest-and-Recovery-Balance": {
        "draw": '<path d="M10 24v18M54 24v18"/><path class="a" d="M10 30q22 14 44 0"/>'
                '<path class="b" d="M26 18c2-4 6-4 8 0s6 4 8 0"/>',
        "parts": (("a", "0%,100%{transform:rotate(-3.5deg)}50%{transform:rotate(3.5deg)}", "32px 33px", "3.1s", "ease-in-out"),
                  ("b", "0%,100%{transform:translateY(2px);opacity:.3}50%{transform:translateY(-3px);opacity:.95}", "34px 18px", "3.1s", "ease-in-out")),
    },
    "Overall-Performance/Athletics/Running": {
        "draw": '<g class="a"><circle cx="38" cy="12" r="4"/><path d="M36 18l-6 14M34 22l8 4M34 22l-8 2M30 32l8 8-2 10M30 32l-8 6-6-2"/></g>'
                '<path class="b" d="M8 24h10M6 32h12M10 40h8"/>',
        "parts": (("a", "0%,100%{transform:translateY(0px) rotate(0deg)}25%{transform:translateY(-2px) rotate(2deg)}50%{transform:translateY(0px) rotate(0deg)}75%{transform:translateY(-2px) rotate(-1deg)}",
                   "32px 32px", "0.7s", "linear"),
                  ("b", "0%{transform:translateX(4px);opacity:0}40%{opacity:1}100%{transform:translateX(-4px);opacity:0}", "12px 32px", "0.7s", "linear")),
    },
    "Overall-Performance/Athletics/Swimming": {
        "draw": '<circle cx="22" cy="28" r="4.5"/><path class="a" d="M26 30c4-10 14-12 20-4"/>'
                '<path class="b" d="M8 40q5-4 10 0t10 0 10 0 10 0 10 0"/><path opacity=".5" d="M10 48q5-3 10 0t10 0 10 0 10 0"/>',
        "parts": (("a", "0%{transform:rotate(-20deg)}50%{transform:rotate(25deg)}100%{transform:rotate(-20deg)}", "26px 30px", "1.2s", "ease-in-out"),
                  ("b", "0%,100%{transform:translateX(0px)}50%{transform:translateX(-4px)}", "33px 40px", "1.2s", "ease-in-out")),
    },
    "Overall-Performance/Athletics/Weightlifting": {
        "draw": '<path opacity=".5" d="M8 56h48"/><g class="a"><path d="M8 30h48"/><path stroke-width="3" d="M12 22v16M17 20v20M47 20v20M52 22v16"/></g>'
                '<path class="b" d="M26 46l-3 3M38 46l3 3M32 47v4"/>',
        "parts": (("a", "0%,100%{transform:translateY(12px)}40%,60%{transform:translateY(-4px)}", "32px 30px", "2s", "ease-in-out"),
                  ("b", "0%,30%,70%,100%{opacity:0}45%,55%{opacity:1}", "32px 48px", "2s", "linear")),
    },
    "Overall-Performance/Athletics/Training-Schedule": {
        "draw": '<rect x="8" y="16" width="48" height="32" rx="2"/><path d="M8 24h48M18 12v8M46 12v8"/>'
                '<path opacity=".5" d="M14.9 24v24M21.7 24v24M28.6 24v24M35.4 24v24M42.3 24v24M49.1 24v24"/>'
                '<path class="a" d="M9.5 35l2 2 3-4"/>',
        "parts": (("a", "0%{transform:translateX(0px)}14%{transform:translateX(6.86px)}28%{transform:translateX(13.71px)}42%{transform:translateX(20.57px)}"
                        "57%{transform:translateX(27.43px)}71%{transform:translateX(34.29px)}85%,100%{transform:translateX(41.14px)}", "12px 35px", "3.5s", "steps(1,end)"),),
    },
    "Overall-Performance/Athletics/History": {
        "draw": '<path d="M24 12h16M26 12c-8 6-8 20 0 26h12c8-6 8-20 0-26M28 38v6h8v-6M24 50h16v-6H24z"/><path d="M22 18h-4a4 4 0 0 0 4 8M42 18h4a4 4 0 0 1-4 8"/>'
                '<path class="a" d="M28 18l-2 10"/><path class="b" d="M18 54c4-1 6-3 6-6M46 54c-4-1-6-3-6-6"/>',
        "parts": (("a", "0%{transform:translateX(-2px);opacity:0}40%{opacity:1}70%{transform:translateX(10px);opacity:0}100%{transform:translateX(10px);opacity:0}", "27px 23px", "2.4s", "ease-in-out"),
                  ("b", "0%,100%{transform:scaleX(1)}50%{transform:scaleX(1.12)}", "32px 52px", "2.4s", "ease-in-out")),
    },
    "Overall-Performance/Athletics/Future-Events": {
        "draw": '<circle opacity=".3" cx="32" cy="32" r="18"/><circle class="a" cx="32" cy="32" r="18" pathLength="1" stroke-dasharray="1" transform="rotate(-90 32 32)"/>'
                '<path d="M30 40V22"/><path class="b" d="M30 22h10l-2.5 3 2.5 3H30"/>',
        "parts": (("a", "0%{stroke-dashoffset:0}100%{stroke-dashoffset:1}", "32px 32px", "4s", "linear"),
                  ("b", "0%,100%{transform:skewY(0deg) scaleX(1)}50%{transform:skewY(6deg) scaleX(.85)}", "30px 25px", "1.3s", "ease-in-out")),
    },
    "Overall-Performance/Memory/Names-and-Places": {
        "draw": '<g class="a"><path d="M22 54c-8-10-12-16-12-22a12 12 0 0 1 24 0c0 6-4 12-12 22z"/><circle cx="22" cy="32" r="4"/></g>'
                '<g class="b"><path d="M36 14h20v14H36l-4-7z"/><path d="M40 19h10M40 23h7"/></g>',
        "parts": (("a", "0%,100%{transform:translateY(0px)}20%{transform:translateY(-8px)}35%{transform:translateY(0px)}45%{transform:translateY(-2px)}55%{transform:translateY(0px)}",
                   "22px 54px", "2s", "ease-out"),
                  ("b", "0%,100%{transform:rotate(0deg)}30%{transform:rotate(6deg)}60%{transform:rotate(-4deg)}", "32px 21px", "2s", "ease-in-out")),
    },
    "Overall-Performance/Memory/Scientific-Concepts": {
        "draw": '<path d="M18 40a14 14 0 0 1-4-26 14 14 0 0 1 24-6 12 12 0 0 1 14 18 10 10 0 0 1-12 14z"/><circle cx="16" cy="48" r="3"/><circle cx="10" cy="55" r="2"/>'
                '<g class="a"><circle cx="32" cy="24" r="3.5"/><circle cx="24" cy="30" r="2.5"/><circle cx="41" cy="28" r="2.5"/><circle cx="33" cy="15" r="2.5"/>'
                '<path d="M29 26l-3 2M35 25l4 2M32 21l.5-3.5"/></g>',
        "parts": (("a", "0%{transform:rotate(0deg) translate(0px,0px)}50%{transform:rotate(180deg) translate(0px,-1px)}100%{transform:rotate(360deg) translate(0px,0px)}",
                   "32px 25px", "4s", "linear"),),
    },
    "Overall-Performance/Memory/Techniques": {
        "draw": '<path d="M10 28 32 10l22 18v26H10z"/><path d="M32 28v26M10 41h44M10 28h44"/><path opacity=".6" d="M28 54v-6h-6v6"/>'
                '<circle class="a" cx="21" cy="34.5" r="2.5" fill="currentColor" stroke="none"/>',
        "parts": (("a", "0%,20%{transform:translate(0px,0px)}25%,45%{transform:translate(22px,0px)}50%,70%{transform:translate(22px,13px)}75%,95%{transform:translate(0px,13px)}"
                        "100%{transform:translate(0px,0px)}", "21px 34.5px", "4s", "ease-in-out"),),
    },
    "Overall-Performance/Memory/Meditation-Study": {
        "draw": '<path class="b" d="M44 14A20 20 0 1 0 52 30"/><circle class="a" cx="32" cy="32" r="8"/>',
        "parts": (("a", "0%,100%{transform:scale(.7);opacity:.6}50%{transform:scale(1.1);opacity:1}", "32px 32px", "5s", "ease-in-out"),
                  ("b", "0%,100%{transform:rotate(-8deg)}50%{transform:rotate(8deg)}", "32px 32px", "5s", "ease-in-out")),
    },
    "Overall-Performance/Memory/Quiz-Analytics": {
        "draw": '<rect x="10" y="8" width="30" height="46" rx="2"/><circle cx="17" cy="18" r="3"/><circle cx="17" cy="28" r="3"/><circle cx="17" cy="38" r="3"/>'
                '<path d="M23 18h11M23 28h11M23 38h11"/><circle class="a" cx="17" cy="18" r="1.4" fill="currentColor" stroke="none"/>'
                '<path opacity=".35" stroke-width="5" d="M48 54V24"/><path class="b" stroke-width="5" d="M48 54V24"/>',
        "parts": (("a", "0%,25%{transform:translateY(0px)}35%,60%{transform:translateY(10px)}70%,100%{transform:translateY(20px)}", "17px 18px", "2.4s", "ease-in-out"),
                  ("b", "0%{transform:scaleY(.2)}70%,100%{transform:scaleY(1)}", "48px 54px", "2.4s", "ease-out")),
    },
    "Overall-Performance/Memory/Information-Theory": {
        "draw": '<path opacity=".5" d="M6 20h52M6 44h52"/>'
                '<g class="a"><path d="M10 26v12M26 26v12M34 26v12M50 26v12"/><ellipse cx="18" cy="32" rx="3" ry="6"/><ellipse cx="42" cy="32" rx="3" ry="6"/></g>'
                '<path class="b" d="M10 52l3-3 3 3 3-3 3 3 3-3 3 3"/>',
        "parts": (("a", "0%{transform:translateX(4px);opacity:.4}50%{opacity:1}100%{transform:translateX(-4px);opacity:.4}", "30px 32px", "1.2s", "linear"),
                  ("b", "0%,100%{opacity:.2}35%{opacity:.8}65%{opacity:.35}", "19px 50px", "0.9s", "linear")),
    },
    "Overall-Performance/Health/Sleep": {
        "draw": '<path class="b" d="M40 14a16 16 0 1 0 14 24 13 13 0 0 1-14-24z"/><path class="a" d="M12 18h7l-7 7h7M22 8h5l-5 5h5"/>',
        "parts": (("a", "0%{transform:translate(0px,4px) scale(.8);opacity:0}40%{opacity:1}100%{transform:translate(-3px,-4px) scale(1.1);opacity:0}", "18px 18px", "2.4s", "ease-out"),
                  ("b", "0%,100%{transform:rotate(0deg)}50%{transform:rotate(-6deg)}", "40px 32px", "4s", "ease-in-out")),
    },
    "Overall-Performance/Health/Diet": {
        "draw": '<g class="b"><path d="M32 20c-6-4-16-2-16 10 0 12 8 22 16 18 8 4 16-6 16-18 0-12-10-14-16-10z"/><path d="M32 20c0-4 2-7 4-8"/></g>'
                '<path class="a" d="M35 15c4-4 10-4 12-2-2 4-8 5-12 2z"/>',
        "parts": (("a", "0%,100%{transform:rotate(0deg)}50%{transform:rotate(-12deg)}75%{transform:rotate(3deg)}", "35px 15px", "1.8s", "ease-in-out"),
                  ("b", "0%,100%{transform:scale(1,1)}50%{transform:scale(1.04,.97)}", "32px 48px", "1.8s", "ease-in-out")),
    },
    "Overall-Performance/Health/Mentality": {
        "draw": '<path d="M38 54V44h6l2-8 4-2-4-6c0-10-8-18-18-18S12 18 12 30c0 7 4 12 8 15v9"/>'
                f'<circle class="b" cx="29" cy="29" r="4.5"/><path class="a" d="{_burst(29, 29, 7, 10, 8)}"/>',
        "parts": (("a", "0%,100%{transform:rotate(0deg) scale(1)}50%{transform:rotate(22.5deg) scale(1.08)}", "29px 29px", "3s", "ease-in-out"),
                  ("b", "0%,100%{transform:scale(.95)}50%{transform:scale(1.18)}", "29px 29px", "3s", "ease-in-out")),
    },
    "Overall-Performance/Health/Information-Consumption": {
        "draw": '<path d="M10 12h44L38 32v14l-12 6V32z"/>'
                '<g class="a"><rect x="18" y="2" width="6" height="6" rx="1"/><rect x="30" y="1" width="6" height="6" rx="1"/><rect x="42" y="3" width="5" height="5" rx="1"/></g>'
                '<circle class="b" cx="32" cy="56" r="2" fill="currentColor" stroke="none"/>',
        "parts": (("a", "0%{transform:translateY(-2px);opacity:0}25%{opacity:1}80%{transform:translateY(14px) scale(.7);opacity:0}100%{opacity:0}", "32px 8px", "2s", "ease-in"),
                  ("b", "0%,70%{transform:translateY(-4px);opacity:0}85%{opacity:1}100%{transform:translateY(2px);opacity:0}", "32px 56px", "2s", "ease-in")),
    },
    "Overall-Performance/Health/Analytics": {
        "draw": '<rect x="20" y="18" width="24" height="28" rx="5"/><path d="M24 18l2-10h12l2 10M24 46l2 10h12l2-10M44 28h2v6h-2"/>'
                '<path class="a" pathLength="1" stroke-dasharray="1" d="M23 33h5l2-4 3 8 2-6 2 2h4"/>'
                '<circle class="b" cx="32" cy="24" r="1.3" fill="currentColor" stroke="none"/>',
        "parts": (("a", "0%{stroke-dashoffset:1}50%,75%{stroke-dashoffset:0}100%{stroke-dashoffset:-1}", "32px 33px", "1.6s", "linear"),
                  ("b", "0%,100%{opacity:1}40%{opacity:.2}", "32px 24px", "0.8s", "ease-in-out")),
    },
    "Overall-Performance/Health/Struggles-and-Setbacks": {
        "draw": '<g class="b"><circle cx="44" cy="18" r="6"/><path d="M44 8V6M52 12l1.5-1.5M54 20h2"/></g>'
                '<path d="M16 38a8 8 0 0 1 2-15.7A11 11 0 0 1 39 20a8 8 0 0 1 3 16z"/><path class="a" d="M20 44l-2 5M28 44l-2 5M36 44l-2 5"/>',
        "parts": (("a", "0%{transform:translateY(-3px);opacity:0}30%{opacity:1}100%{transform:translateY(6px);opacity:0}", "28px 46px", "0.9s", "linear"),
                  ("b", "0%,100%{transform:translate(0px,2px)}50%{transform:translate(2px,-2px)}", "44px 18px", "3s", "ease-in-out")),
    },
}
