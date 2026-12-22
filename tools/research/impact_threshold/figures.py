"""Figures of docs/firmware/impact-threshold-explained.md as plain SVG.

    python tools/research/impact_threshold/figures.py              all figures
    python tools/research/impact_threshold/figures.py --csv-only   only the figures from CSVs
    python tools/research/impact_threshold/figures.py --option-c   recompute OPTION_C_V2
    python tools/research/impact_threshold/figures.py --fault-check   growing fault, 4 seeds

Five figures read the committed result files of the study (selection.csv,
validation_round1.csv, validation_round2.csv, validation.csv, validation_detail.csv).
They need only the Python standard library.

Three figures replay short synthetic runs with the study code (rules.replay and
datasets.synthetic, unchanged) and need NumPy, as the study does. Their settings are the
constants below; the run prints the counts that the explainer quotes. The whole script
takes about one to two minutes.

  knock-timeline.svg, learned-set-lines.svg   one knock-like run: seed KNOCK_SEED, an
      impact every 3.1 s with 0.15 s jitter, spread 0.5, 2 min of learning, 5 min armed
  v3-growing-fault.svg   seed FAULT_SEED, 1 h of learning, 2 h armed, impacts every 3.1 s
      with spread 0.33, plus one fault impact per minute that starts at the mean impact
      and grows by 2 % per minute up to ten times. This rebuilds the reviewer's case of
      section 6.7 of the study note with this repository's generator; it is not the
      reviewer's own code.

OPTION_C_V2 holds option C in the form the decision table means (v2 rules, z = 3), which the
result files do not hold; `--option-c` recomputes it in a few minutes and prints it.

The thresholds over time are read from the replay without changing it: every armed
window outside an event is probed with a fine grid of added values, and the smallest value
that triggers is the line in force. The probe only judges copies of the window.
"""
import argparse
import csv
import math
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[2] / "docs" / "firmware" / "figures" / "impact-threshold"

KNOCK_SEED, KNOCK_LEARN, KNOCK_ARMED = 4, 120, 300
KNOCK = dict(period=3.1, jitter=0.15, spread=0.5)
FAULT_SEED, FAULT_LEARN, FAULT_ARMED = 12000, 3600, 7200
FAULT = dict(period=3.1, jitter=0.15, spread=0.33)
FAULT_GROWTH, FAULT_MAX, FAULT_EVERY = 1.02, 10.0, 60  # per minute, cap, windows

# Case families with a recurring impact process, as pooled in section 6.3 of the study.
RECURRING = ("regular", "jitter", "slip", "gamma", "mix", "mix3", "uniform", "sparse",
             "loud", "drift")
ROUNDS = (("Selection", "selection", "seeds 0-3"), ("Round 1", "validation_round1",
          "seeds 500-505"), ("Round 2", "validation_round2", "seeds 700-705"),
          ("Round 3", "validation", "seeds 900-905"))
FROZEN = {"selection": None, "validation_round1": "cluster_z4_run_v1",
          "validation_round2": "cluster_z4_run_v2", "validation": "cluster_z4_run"}

# Colour slots of the repository's charts (light, dark), see docs/assets/*.svg.
PALETTE = {
    "bg": ("#f9f9f9", "#0b0b0b"), "card": ("#ffffff", "#191919"),
    "ink": ("#191919", "#efefef"), "ink2": ("#666666", "#9c9c9c"),
    "grid": ("#e7e7e7", "#303030"), "axis": ("#c2c2c2", "#474747"),
    "other": ("#a3a3a3", "#6b6b6b"), "track": ("#efefef", "#2a2a2a"),
    "s1": ("#257de0", "#338ced"), "s2": ("#f47230", "#e76624"),
    "s3": ("#00b894", "#00a888"), "s4": ("#f2a600", "#d28e05"),
    "s5": ("#ee7fac", "#e24d8b"), "s7": ("#6a4ce2", "#9887ef"),
    "s8": ("#ec4647", "#eb6263"), "good": ("#0aac23", "#0aac23"),
    "bad": ("#dc3c3d", "#dc3c3d"),
}
RULE_STYLE = {  # rule: (label, colour slot, marker)
    "stage_a": ("Stage A today", "s2", "square"),
    "q999_k10": ("Q99.9, k = 10", "s7", "diamond"),
    "tail2": ("tail2", "s4", "triangle"),
    "cluster_z4_run_v1": ("v1 (first frozen)", "s5", "triangle_down"),
    "cluster_z4_run_v2": ("v2, z = 4 (recommended)", "s1", "circle"),
    "cluster_z4_run": ("v3 (rejected)", "s8", "cross"),
    "cluster_z3_run": ("v3 form, z = 3", "s3", "circle_open"),
}
OPTIONS = (  # option, rule column, marker
    ("A", "stage_a", "square"), ("B", "cluster_z4_run_v2", "circle"),
    ("C", "cluster_z3_run", "triangle"), ("D", "q999_k10", "diamond"))
FONT = "system-ui, -apple-system, Segoe UI, sans-serif"


# --- SVG helpers ----------------------------------------------------------------------------

class Svg:
    def __init__(self, width, height, title, desc):
        self.width, self.height, self.title, self.desc = width, height, title, desc
        self.items = []

    def add(self, item):
        self.items.append(item)

    def text(self, x, y, s, size=12, cls="ink2", anchor="start", weight=400, halo=False,
             rotate=None):
        extra = f' transform="rotate({rotate} {x:.1f} {y:.1f})"' if rotate else ""
        halo_cls = " halo" if halo else ""
        self.add(f'<text class="{cls}{halo_cls}" x="{x:.1f}" y="{y:.1f}" font-size="{size}" '
                 f'font-weight="{weight}" text-anchor="{anchor}"{extra}>{escape(s)}</text>')

    def line(self, x1, y1, x2, y2, cls="t-axis", width=1.0, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<line class="{cls}" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                 f'stroke-width="{width}"{d}/>')

    def rect(self, x, y, w, h, cls="card", rx=0, stroke=None, opacity=None):
        s = f' class="{cls}"' + (f' rx="{rx}"' if rx else "")
        if opacity is not None:
            s += f' fill-opacity="{opacity}"'
        if stroke:
            s += f' stroke-width="{stroke}"'
        self.add(f'<rect{s} x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}"/>')

    def polyline(self, points, cls, width=2.0, dash=None):
        if len(points) < 2:
            return
        d = f' stroke-dasharray="{dash}"' if dash else ""
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
        self.add(f'<polyline class="{cls}" fill="none" stroke-width="{width}" '
                 f'stroke-linejoin="round" points="{pts}"{d}/>')

    def marker(self, x, y, kind, slot, size=8.0):
        """A filled marker with a card-coloured ring, so overlapping marks stay apart."""
        r = size / 2
        ring = 'class="f-{0} s-card" stroke-width="1.5"'.format(slot)
        if kind == "circle":
            self.add(f'<circle {ring} cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}"/>')
        elif kind == "circle_open":
            self.add(f'<circle class="f-card t-{slot}" stroke-width="2" cx="{x:.1f}" '
                     f'cy="{y:.1f}" r="{r - 0.5:.1f}"/>')
        elif kind == "square":
            self.add(f'<rect {ring} x="{x - r:.1f}" y="{y - r:.1f}" width="{size:.1f}" '
                     f'height="{size:.1f}" rx="1.5"/>')
        elif kind in ("triangle", "triangle_down"):
            s = 1 if kind == "triangle" else -1
            pts = (f"{x:.1f},{y - s * r * 1.15:.1f} {x - r * 1.1:.1f},{y + s * r * 0.8:.1f} "
                   f"{x + r * 1.1:.1f},{y + s * r * 0.8:.1f}")
            self.add(f'<polygon {ring} points="{pts}"/>')
        elif kind == "diamond":
            r *= 1.2
            pts = f"{x:.1f},{y - r:.1f} {x + r:.1f},{y:.1f} {x:.1f},{y + r:.1f} {x - r:.1f},{y:.1f}"
            self.add(f'<polygon {ring} points="{pts}"/>')
        elif kind == "cross":
            self.add(f'<path class="t-{slot}" stroke-width="2.5" stroke-linecap="round" '
                     f'd="M{x - r:.1f},{y - r:.1f}L{x + r:.1f},{y + r:.1f}M{x - r:.1f},'
                     f'{y + r:.1f}L{x + r:.1f},{y - r:.1f}"/>')

    def heading(self, title, subtitle=None):
        self.text(24, 34, title, 17, "ink", weight=600)
        if subtitle:
            self.text(24, 56, subtitle, 13, "ink2")

    def save(self, name):
        light = "\n".join(f"      .f-{k}{{fill:{v[0]}}} .t-{k}{{stroke:{v[0]}}} "
                          f".s-{k}{{stroke:{v[0]}}}" for k, v in PALETTE.items())
        dark = "\n".join(f"      .f-{k}{{fill:{v[1]}}} .t-{k}{{stroke:{v[1]}}} "
                         f".s-{k}{{stroke:{v[1]}}}" for k, v in PALETTE.items())
        style = (f"      .bg{{fill:{PALETTE['bg'][0]}}} .card{{fill:{PALETTE['card'][0]}}}\n"
                 f"      .ink{{fill:{PALETTE['ink'][0]}}} .ink2{{fill:{PALETTE['ink2'][0]}}}\n"
                 f"      .halo{{stroke:{PALETTE['card'][0]};stroke-width:4px;"
                 f"paint-order:stroke;stroke-linejoin:round}}\n{light}\n"
                 f"      @media (prefers-color-scheme: dark) {{\n"
                 f"      .bg{{fill:{PALETTE['bg'][1]}}} .card{{fill:{PALETTE['card'][1]}}}\n"
                 f"      .ink{{fill:{PALETTE['ink'][1]}}} .ink2{{fill:{PALETTE['ink2'][1]}}}\n"
                 f"      .halo{{stroke:{PALETTE['card'][1]}}}\n{dark}\n      }}")
        body = "\n    ".join(self.items)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" '
               f'height="{self.height}" viewBox="0 0 {self.width} {self.height}" role="img" '
               f'aria-labelledby="title description">\n'
               f'  <!-- Generated by tools/research/impact_threshold/figures.py -->\n'
               f'  <title id="title">{escape(self.title)}</title>\n'
               f'  <desc id="description">{escape(self.desc)}</desc>\n'
               f'  <style>\n{style}\n  </style>\n'
               f'  <rect class="bg" width="{self.width}" height="{self.height}"/>\n'
               f'  <rect class="card" x="8" y="8" width="{self.width - 16}" '
               f'height="{self.height - 16}" rx="10"/>\n'
               f'  <g font-family="{FONT}">\n    {body}\n  </g>\n</svg>\n')
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / name).write_text(svg, encoding="utf-8", newline="\n")
        print("wrote", (OUT / name).relative_to(HERE.parents[2]).as_posix())


class Axis:
    """Maps values to pixels, linear or logarithmic."""

    def __init__(self, lo, hi, a, b, log=False):
        self.lo, self.hi, self.a, self.b, self.log = lo, hi, a, b, log

    def __call__(self, v):
        v = min(max(v, self.lo), self.hi)
        if self.log:
            t = (math.log10(v) - math.log10(self.lo)) / (math.log10(self.hi) - math.log10(self.lo))
        else:
            t = (v - self.lo) / (self.hi - self.lo)
        return self.a + t * (self.b - self.a)


def fmt(v):
    if v >= 1 and float(v).is_integer():
        return f"{int(v):,}".replace(",", " ")
    return f"{v:g}"


def log_ticks(lo, hi, steps=(1, 2, 5)):
    out = []
    for e in range(math.floor(math.log10(lo)) - 1, math.ceil(math.log10(hi)) + 1):
        for s in steps:
            v = s * 10 ** e
            if lo * 0.999 <= v <= hi * 1.001:
                out.append(round(v, 6))
    return out


def frame(svg, xa, ya, xticks, yticks, xlabel, ylabel, xfmt=fmt, yfmt=fmt, grid_x=False):
    """Grid, axes and labels of one plot area."""
    x0, x1, y0, y1 = xa.a, xa.b, ya.a, ya.b  # y0 is the bottom
    for v in yticks:
        y = ya(v)
        svg.line(x0, y, x1, y, "t-grid")
        svg.text(x0 - 8, y + 4, yfmt(v), 11, anchor="end")
    for v in xticks:
        x = xa(v)
        if grid_x:
            svg.line(x, y0, x, y1, "t-grid")
        svg.line(x, y0, x, y0 + 4, "t-axis")
        svg.text(x, y0 + 18, xfmt(v), 11, anchor="middle")
    svg.line(x0, y0, x1, y0, "t-axis")
    svg.line(x0, y0, x0, y1, "t-axis")
    if xlabel:
        svg.text((x0 + x1) / 2, y0 + 38, xlabel, 12, "ink2", anchor="middle")
    if ylabel:
        svg.text(x0 - 46, (y0 + y1) / 2, ylabel, 12, "ink2", anchor="middle", rotate=-90)


def legend(svg, x, y, entries, gap=22):
    """entries: (label, slot, kind) with kind a marker name, 'line' or 'dash'."""
    for label, slot, kind in entries:
        if kind in ("line", "dash"):
            svg.line(x, y - 4, x + 22, y - 4, f"t-{slot}", 2.5, "5 3" if kind == "dash" else None)
            tx = x + 30
        else:
            svg.marker(x + 6, y - 4, kind, slot, 9)
            tx = x + 18
        svg.text(tx, y, label, 12, "ink")
        y += gap
    return y


# --- Data from the result files -------------------------------------------------------------

def read(stem):
    with (HERE / f"{stem}.csv").open(newline="") as f:
        return list(csv.DictReader(f))


def pooled(rows, rule, cases=RECURRING, modes=None):
    sel = [r for r in rows if r["rule"] == rule and r["case"] in cases
           and (modes is None or r["mode"] in modes)]
    events = sum(int(r["events"]) for r in sel)
    hours = sum(int(r["windows"]) for r in sel) / 3600
    return events, hours


def min95(value):
    return 75.0 if value == "NA" else float(value)  # NA: not found up to 50 m/s²


# --- Figure: study flow ---------------------------------------------------------------------

def fig_flow():
    cards = (
        ("Selection", "seeds 0-3", ["steady, regular, jitter,", "slip, gamma, dense, load"],
         "16 candidate rules", "chose v1", None),
        ("Round 1", "seeds 500-505", ["+ mix, dense 1.5/2.4 s,", "sparse, loud"],
         "tests v1", "failed: mix 29.17/h", ("fixed as v2:", "spread from two quantiles")),
        ("Round 2", "seeds 700-705", ["+ mix3, uniform"], "tests v2",
         "passed: 6 events in 516 h", None),
        ("Review 1", "seeds 9100-9105, 9200-9203", ["rare hard group,", "1-5 % of the impacts"],
         "tests v2", "failed: up to 59/h", ("fixed as v3: anchor R,", "learns recurring levels")),
        ("Round 3", "seeds 900-905", ["+ hard groups, heavy tails,", "drift, steps, 1 h learning"],
         "tests v3", "passed: 10 events in 666 h", None),
        ("Review 2", "seeds 12000-12003, 12100-12103", ["growing fault, bursts,", "late groups"],
         "tests v3", "failed: fault to 10x learned", ("decision:", "back to v2")),
    )
    w, h = 1000, 380
    svg = Svg(w, h, "How the rule was chosen and tested",
              "Six steps from left to right. The selection on seeds 0 to 3 chose rule v1. Round 1 "
              "on seeds 500 to 505 with new cases failed it in the case mix, and v1 became v2. Round 2 "
              "on seeds 700 to 705 passed v2. The first review failed v2 with a rare hard group, and "
              "v2 became v3. Round 3 on seeds 900 to 905 passed v3. The second review failed v3 with a "
              "growing fault that it learned silently, and the recommendation went back to v2.")
    svg.heading("How the rule was chosen and tested",
                "Each step uses seeds that no earlier step saw. A rule is frozen before the step that "
                "tests it.")
    cw, gap, top = 148, 14, 86
    for i, (name, seeds, cases, test, outcome, fix) in enumerate(cards):
        x = 24 + i * (cw + gap)
        review = name.startswith("Review")
        svg.rect(x, top, cw, 250, "f-track", rx=8)
        svg.text(x + 10, top + 22, name, 14, "ink", weight=600)
        svg.text(x + 10, top + 40, seeds if len(seeds) < 22 else seeds.split(", ")[0] + ",", 11)
        if len(seeds) >= 22:
            svg.text(x + 10, top + 54, seeds.split(", ")[1], 11)
        y = top + 76
        svg.text(x + 10, y, "Data", 11, "ink", weight=600)
        for line in cases:
            y += 15
            svg.text(x + 10, y, line, 11)
        y = top + 140
        svg.text(x + 10, y, test, 12, "ink", weight=600)
        if outcome.startswith(("passed", "chose")):
            slot = "good" if outcome.startswith("passed") else "other"
        else:
            slot = "bad"
        svg.rect(x + 8, y + 10, cw - 16, 24, f"f-{slot}", rx=5)
        svg.add(f'<text x="{x + cw / 2:.1f}" y="{y + 26:.1f}" font-size="11" font-weight="600" '
                f'text-anchor="middle" fill="#ffffff">{escape(outcome)}</text>')
        if fix:
            svg.text(x + 10, y + 52, fix[0], 11, "ink", weight=600)
            svg.text(x + 10, y + 67, fix[1], 11, "ink", weight=600)
        if review:
            svg.text(x + 10, top + 240, "numbers not in the result files", 10, "ink2")
        if i < len(cards) - 1:
            ax = x + cw + 2
            svg.add(f'<path class="t-ink2" fill="none" stroke-width="1.5" '
                    f'd="M{ax:.1f},{top + 107}l{gap - 4},0m-4,-4l4,4l-4,4"/>')
    svg.text(24, 360, "Recommended: v2 (cluster_z4_run_v2) with its known limit. Selection = "
             "selection.csv, rounds 1 to 3 = validation_round1.csv, validation_round2.csv, "
             "validation.csv.", 11)
    svg.save("study-flow.svg")


# --- Figure: false alarms per round ---------------------------------------------------------

def fig_rounds():
    rules = ("stage_a", "q999_k10", "tail2", "cluster_z4_run_v1", "cluster_z4_run_v2",
             "cluster_z4_run", "cluster_z3_run")
    data = {stem: read(stem) for _, stem, _ in ROUNDS}
    w, h = 980, 520
    svg = Svg(w, h, "False events per hour with recurring impacts, per rule and round",
              "Pooled events per hour over all rows with a recurring impact process. Stage A "
              "stays near 100 per hour in every round, Q99.9 with k 10 near 30 and tail2 near 65. "
              "v1 failed round 1 with 1.1 per hour, all of it from the case mix. v2 and v3 stay at "
              "0.004 to 0.015 per hour in every round, below the target of 0.1 per hour.")
    svg.heading("False events per hour with recurring impacts of varying strength",
                "Events per hour of armed time, pooled over every recurring-impact row of a round "
                "(log scale). Ringed: the rule that was frozen for that round.")
    xa = Axis(0, 4, 110, 700)
    ya = Axis(0.001, 300, 450, 90, log=True)
    yt = [0.001, 0.01, 0.1, 1, 10, 100]
    frame(svg, xa, ya, [], yt, None, "false events per hour (log)")
    svg.line(xa.a, ya(0.1), xa.b, ya(0.1), "t-ink", 1.2, "6 4")
    svg.text(xa.b - 4, ya(0.1) - 6, "target: 0.1 per hour", 11, "ink", anchor="end", halo=True)
    offsets = {r: (i - (len(rules) - 1) / 2) * 16 for i, r in enumerate(rules)}
    printed = []
    for j, (label, stem, seeds) in enumerate(ROUNDS):
        cx = xa(j + 0.5)
        hours = pooled(data[stem], "stage_a")[1]
        svg.text(cx, 470, label, 12, "ink", anchor="middle", weight=600)
        svg.text(cx, 486, f"{seeds}, {hours:.0f} h", 11, anchor="middle")
        for rule in rules:
            if not any(r["rule"] == rule for r in data[stem]):
                continue
            events, hours = pooled(data[stem], rule)
            rate = events / hours
            _, slot, kind = RULE_STYLE[rule]
            x, y = cx + offsets[rule], ya(max(rate, 0.001))
            if FROZEN[stem] == rule:
                svg.add(f'<circle class="t-ink" fill="none" stroke-width="1.5" cx="{x:.1f}" '
                        f'cy="{y:.1f}" r="9"/>')
            svg.marker(x, y, kind, slot, 9)
            printed.append((label, rule, events, round(hours), round(rate, 3)))
        if j:
            svg.line(xa(j), 90, xa(j), 450, "t-grid")
    legend(svg, 730, 110, [(RULE_STYLE[r][0], RULE_STYLE[r][1], RULE_STYLE[r][2])
                           for r in rules])
    svg.text(730, 290, "Pooled cases: regular, jitter, slip,", 11)
    svg.text(730, 305, "gamma, mix, mix3, uniform, sparse,", 11)
    svg.text(730, 320, "loud, drift (each where the round", 11)
    svg.text(730, 335, "has it). Not pooled: steady, dense,", 11)
    svg.text(730, 350, "load, step, hard groups, heavy tails.", 11)
    svg.text(730, 380, "v1 in round 1: 543 events, 525 of", 11)
    svg.text(730, 395, "them in mix (29.17 per hour there).", 11)
    svg.save("false-alarms-by-round.svg")
    return printed


# --- Figure: rare hard groups ---------------------------------------------------------------

def fig_hard():
    rows = read("validation")
    order = [("hard1", "cont120"), ("hard1", "cont600"), ("hard1", "cont3600"),
             ("hard2", "cont120"), ("hard2", "cont600"), ("hard2", "cont3600"),
             ("hard5", "cont120"), ("hard5", "cont600"), ("hard5", "cont3600"),
             ("hard2v", "cont600"), ("hard2v", "cont3600"),
             ("hard5far", "cont600"), ("hard5far", "cont3600")]
    names = {"hard1": "1 % three times as hard", "hard2": "2 % three times as hard",
             "hard5": "5 % three times as hard", "hard2v": "2 % four times, impacts vary",
             "hard5far": "5 % eight times, every 8.4 s"}
    learn = {"cont120": "2 min", "cont600": "10 min", "cont3600": "1 h"}
    rules = ("stage_a", "cluster_z4_run_v2", "cluster_z4_run")
    w, h = 980, 560
    svg = Svg(w, h, "False events per hour with a rare group of harder impacts, round 3",
              "Thirteen rows of round 3. Stage A gives 42 to 102 events per hour. The recommended "
              "rule v2 gives 0 to 38: 0 only for a group of 5 % after 1 h of learning, 13 and 22 per "
              "hour for groups of 1 and 2 % after 1 h. The rejected v3 gives 0 to 3 per hour, because "
              "it learns the group after three events.")
    svg.heading("The known limit: a rare group of harder impacts",
                "Round 3 (validation.csv), 6 runs of 1 h armed per row. Impacts every 3.1 s unless "
                "stated. Zero is drawn at the left edge.")
    top, step = 96, 30
    xa = Axis(0.1, 200, 330, 900, log=True)
    ybottom = top + step * len(order)
    ya = Axis(0, 1, ybottom, top)
    xt = [0.1, 0.3, 1, 3, 10, 30, 100]
    frame(svg, xa, ya, xt, [], "false events per hour (log); 0 drawn at the left edge", None,
          xfmt=lambda v: "0 or 0.1" if v == 0.1 else fmt(v), grid_x=True)
    printed = []
    for i, (case, mode) in enumerate(order):
        y = top + step * (i + 0.5)
        if i % 3 == 0 and i < 9 or i in (9, 11):
            svg.text(24, y + 4, names[case], 12, "ink", weight=600)
        svg.text(310, y + 4, learn[mode] + " learning", 11, anchor="end")
        svg.line(xa.a, y, xa.b, y, "t-track", 1)
        for k, rule in enumerate(rules):
            r = next(r for r in rows if r["case"] == case and r["mode"] == mode
                     and r["rule"] == rule)
            rate = float(r["per_hour"])
            _, slot, kind = RULE_STYLE[rule]
            svg.marker(xa(max(rate, 0.1)), y + (k - 1) * 8, kind, slot, 9)
            printed.append((case, mode, rule, rate))
    lx = 330
    for rule in rules:
        label, slot, kind = RULE_STYLE[rule]
        svg.marker(lx + 6, ybottom + 62, kind, slot, 9)
        svg.text(lx + 18, ybottom + 66, label, 12, "ink")
        lx += 190
    svg.save("hard-groups.svg")
    return printed


# --- Options A to D -------------------------------------------------------------------------

# Option C as the decision table means it, the recommended form (v2) with z = 3, is not in the
# result files: their column cluster_z3_run is the v3 form with z = 3. These numbers come from
# `figures.py --option-c` on 2026-12-18: the round 3 scenarios regular and jitter (seeds
# 900-905, 54 runs each) replayed with rules.Rule(z=3, run=True). Per mode: (events, armed
# windows) per case, and min95 per spread for the periods 3, 5, 8 s then 3.1, 5.3, 8.4 s.
OPTION_C_V2 = {
    "cont3600": ({"regular": (64, 194400), "jitter": (67, 194400)},
                 {"0.33": [3, 3, 3, 3, 3, 3], "0.5": [5, 5, 5, 5, 5, 5],
                  "0.65": [8, 8, 8, 8, 8, 8]}),
    "cont120": ({"regular": (67, 194400), "jitter": (79, 194400)},
                {"0.33": [3, 5, 5, 3, 3, 5], "0.5": [5, 8, 8, 5, 8, 8],
                 "0.65": [8, 8, 12, 8, 12, 8]}),
}
OPTION_LABELS = {"A": "A  stage A today", "B": "B  v2, z = 4 (recommended)",
                 "C": "C  z = 3, v3 form (files)",
                 "C'": "C'  z = 3, v2 form (check run)", "D": "D  Q99.9, k = 10"}
OPTION_SLOTS = {"A": ("s2", "square"), "B": ("s1", "circle"), "C": ("s3", "triangle"),
                "C'": ("s3", "triangle_down"), "D": ("s7", "diamond")}


def option_data(mode, rows=None, detail=None):
    """{option: (per-case rates, events, hours, {spread: six min95 values})} for one mode."""
    rows = rows or read("validation")
    detail = detail or read("validation_detail")
    out = {}
    for opt, rule, _ in OPTIONS:
        rates = [float(r["per_hour"]) for r in rows if r["rule"] == rule and r["mode"] == mode
                 and r["case"] in ("regular", "jitter")]
        events, hours = pooled(rows, rule, ("regular", "jitter"), (mode,))
        cells = {cv: [min95(r["min95"]) for r in detail if r["rule"] == rule
                      and r["mode"] == mode and r["cv"] == cv
                      and r["case"] in ("regular", "jitter")] for cv in ("0.33", "0.5", "0.65")}
        out[opt] = (rates, events, hours, cells)
        if opt == "C":
            counts, cells = OPTION_C_V2[mode]
            rates = [round(e * 3600 / n, 2) for e, n in counts.values()]
            events = sum(e for e, _ in counts.values())
            hours = sum(n for _, n in counts.values()) / 3600
            out["C'"] = (rates, events, hours, cells)
    return {k: out[k] for k in ("A", "B", "C", "C'", "D")}


# --- Figure: weakest detected single impact by spread ---------------------------------------

def fig_spread():
    w, h = 980, 520
    svg = Svg(w, h, "Smallest single impact detected in the learned impact state, options A to D",
              "Two panels, 1 h and 2 min of learning. Learned impacts have a mean peak of 1 m/s². For "
              "each option and spread of the learned impacts the bar spans the min95 values of six "
              "run groups (periods 3, 5, 8 s and 3.1, 5.3, 8.4 s with jitter). With 1 h of learning "
              "A needs 1.5 to 3 m/s², B 5 to 20, C 3 to 12, C' 3 to 8 and D 3 to 5. All options "
              "detect 0.4 m/s² on a quiet machine.")
    svg.heading("Weakest single impact that is still detected, after impacts were learned",
                "min95 in m/s² (log), round 3 (validation_detail.csv; C' from a check run), cases "
                "regular and jitter. Learned impacts: mean peak 1 m/s².")
    spreads = ("0.33", "0.5", "0.65")
    printed = []
    for p, (mode, title) in enumerate((("cont3600", "1 h learning (default)"),
                                       ("cont120", "2 min learning"))):
        data = option_data(mode)
        x0 = 100 + p * 440
        xa = Axis(0, 3, x0, x0 + 380)
        ya = Axis(0.3, 60, 420, 100, log=True)
        frame(svg, xa, ya, [], [0.3, 0.5, 1, 2, 3, 5, 10, 20, 50], None,
              "smallest detected impact, m/s² (log)" if p == 0 else None)
        svg.text(x0, 88, title, 13, "ink", weight=600)
        svg.line(xa.a, ya(0.4), xa.b, ya(0.4), "t-ink2", 1, "4 3")
        svg.text(xa.b, ya(0.4) - 5, "quiet machine: 0.4", 10, anchor="end", halo=True)
        svg.line(xa.a, ya(1), xa.b, ya(1), "t-ink2", 1, "2 3")
        svg.text(xa.b, ya(1) - 5, "mean learned impact: 1", 10, anchor="end", halo=True)
        for j, cv in enumerate(spreads):
            cx = xa(j + 0.5)
            svg.text(cx, 440, f"spread {round(float(cv) * 100)} %", 11, anchor="middle")
            for k, (opt, (_, _, _, cells)) in enumerate(data.items()):
                lo, hi = min(cells[cv]), max(cells[cv])
                x = cx + (k - 2) * 19
                slot, kind = OPTION_SLOTS[opt]
                svg.line(x, ya(lo), x, ya(min(hi, 60)), f"t-{slot}", 3)
                svg.marker(x, ya(min(hi, 60)), kind, slot, 9)
                if lo != hi:
                    svg.marker(x, ya(lo), kind, slot, 6)
                printed.append((mode, cv, opt, lo, hi))
        svg.text(x0 + 190, 458, "spread of the learned impact peaks", 12, anchor="middle")
    lx = 100
    for opt in ("A", "B", "C", "C'", "D"):
        slot, kind = OPTION_SLOTS[opt]
        svg.marker(lx + 6, 486, kind, slot, 9)
        svg.text(lx + 18, 490, OPTION_LABELS[opt], 12, "ink")
        lx += {"A": 150, "B": 200, "C": 180, "C'": 215}.get(opt, 0)
    svg.text(100, 508, "Bar from the best to the worst of the six run groups; large marker: worst. "
             "Not detected up to 50 m/s² is drawn at the top edge.", 10)
    svg.save("weakest-impact-by-spread.svg")
    return printed


# --- Figure: trade-off ----------------------------------------------------------------------

def fig_tradeoff():
    w, h = 980, 540
    svg = Svg(w, h, "Trade-off between false events and the weakest detected single impact",
              "Options as points: false events per hour on the x axis (log) and the smallest single "
              "impact detected in the learned impact state on the y axis (log), 1 h of "
              "learning. A sits at about 62 per hour and 1.5 to 3 m/s², D at 7 per hour "
              "and 3 to 5, C at 0.5 per hour and 3 to 12, C' at 1.2 per hour and 3 to 8, B at 0.03 "
              "per hour and 5 to 20. Fewer false events cost sensitivity.")
    svg.heading("Fewer false events cost sensitivity: options A to D",
                "Round 3, 1 h learning, cases regular and jitter (C' from a check run). Point: pooled "
                "rate and median min95. Bars: ranges.")
    xa = Axis(0.01, 300, 110, 700, log=True)
    ya = Axis(1, 60, 450, 100, log=True)
    frame(svg, xa, ya, [0.01, 0.1, 1, 10, 100], [1, 2, 3, 5, 10, 20, 50],
          "false events per hour of armed time (log)", "smallest detected impact, m/s² (log)",
          grid_x=True)
    svg.line(xa(0.1), ya.a, xa(0.1), ya.b, "t-ink", 1.2, "6 4")
    svg.text(xa(0.1) + 6, ya.b + 14, "target 0.1 per hour", 11, "ink", halo=True)
    printed = []
    for mode, filled in (("cont3600", True),):
        for opt, (rates, events, hours, cells) in option_data(mode).items():
            slot, kind = OPTION_SLOTS[opt]
            rate = events / hours
            vals = sorted(v for cell in cells.values() for v in cell)
            med = (vals[8] + vals[9]) / 2
            x, y = xa(max(rate, 0.01)), ya(med)
            width, dash = (2.5, None) if filled else (1.5, "3 2")
            svg.line(xa(max(min(rates), 0.01)), y, xa(max(rates)), y, f"t-{slot}", width, dash)
            svg.line(x, ya(vals[0]), x, ya(min(vals[-1], 60)), f"t-{slot}", width, dash)
            if filled:
                svg.marker(x, y, kind, slot, 12)
            else:
                svg.add(f'<circle class="f-card t-{slot}" stroke-width="2" cx="{x:.1f}" '
                        f'cy="{y:.1f}" r="5"/>')
            left = opt in ("A", "C")
            svg.text(x + (-10 if left else 10), y - 8 if filled else y + 16,
                     opt + ("" if filled else " 2 min"), 13 if filled else 11, "ink",
                     "end" if left else "start", 600 if filled else 400, halo=True)
            printed.append((opt, mode, events, round(hours), round(rate, 3), min(rates),
                            max(rates), vals[0], med, vals[-1]))
    notes = {"A": "about 62 per hour", "B": "0 to 0.06 per hour", "C": "0.44 to 0.56 per hour",
             "C'": "1.19 to 1.24 per hour", "D": "6.9 to 7.3 per hour"}
    y = 112
    for opt in ("A", "B", "C", "C'", "D"):
        slot, kind = OPTION_SLOTS[opt]
        svg.marker(732, y - 4, kind, slot, 10)
        svg.text(746, y, OPTION_LABELS[opt], 12, "ink", weight=600)
        svg.text(746, y + 16, f"{notes[opt]}, 1 h learning", 11)
        y += 42
    svg.text(732, y + 4, "B: 0 per hour in regular, 0.06 in", 11)
    svg.text(732, y + 20, "jitter; 0 is drawn at the left edge.", 11)
    svg.text(732, y + 44, "Lower left would be better. No option", 11, "ink")
    svg.text(732, y + 60, "gets there: a single impact as large", 11)
    svg.text(732, y + 76, "as the learned ones looks like a", 11)
    svg.text(732, y + 92, "learned window.", 11)
    svg.save("trade-off.svg")
    return printed


def fig_learning_time():
    """The same options with both learning times, the drawn version of the interactive figure."""
    w, h = 980, 500
    data = {mode: option_data(mode) for mode in ("cont3600", "cont120")}
    said = "; ".join(
        f"{name}: " + ", ".join(f"{opt} {fmt(round(events / hours, 2))} per hour"
                                for opt, (_, events, hours, _) in data[mode].items())
        for mode, name in (("cont3600", "1 h of learning"), ("cont120", "2 min of learning")))
    svg = Svg(w, h, "Options A to D after 1 h and after 2 min of learning",
              "Two panels with false events per hour against the smallest single impact that is "
              f"found, both log. {said}.")
    svg.heading("Short learning costs options A and D the most quiet, option B the most sensitivity",
                "Simulated machine that knocks with 1 m/s² on average. Point: median of 18 cases. "
                "Bar: all cases.")
    printed = []
    for p, (mode, title) in enumerate((("cont3600", "1 h of learning (default)"),
                                       ("cont120", "2 min of learning"))):
        x0 = 90 + p * 450
        xa = Axis(0.01, 400, x0, x0 + 390, log=True)
        ya = Axis(1, 40, 390, 110, log=True)
        frame(svg, xa, ya, [0.01, 0.1, 1, 10, 100], [1, 2, 5, 10, 20, 40],
              "false events per hour", "smallest impact found, m/s²" if p == 0 else None, grid_x=True)
        svg.text(x0, 96, title, 13, "ink", weight=600)
        for opt, (_, events, hours, cells) in data[mode].items():
            slot, kind = OPTION_SLOTS[opt]
            vals = sorted(v for cell in cells.values() for v in cell)
            x, y = xa(max(events / hours, 0.01)), ya((vals[8] + vals[9]) / 2)
            svg.line(x, ya(vals[0]), x, ya(vals[-1]), f"t-{slot}", 2.5)
            svg.marker(x, y, kind, slot, 12)
            left = opt in ("A", "C")
            svg.text(x + (-11 if left else 11), y + 4, opt, 13, "ink", "end" if left else "start",
                     600, halo=True)
            printed.append((mode, opt, round(events / hours, 3), vals[0], vals[-1]))
    lx = 90
    for opt in ("A", "B", "C", "C'", "D"):
        slot, kind = OPTION_SLOTS[opt]
        svg.marker(lx + 6, 466, kind, slot, 9)
        svg.text(lx + 18, 470, OPTION_LABELS[opt], 12, "ink")
        lx += {"A": 150, "B": 200, "C": 180, "C'": 215}.get(opt, 0)
    svg.save("trade-off-learning-time.svg")
    return printed


def _inject_option_c():
    import sys
    sys.path.insert(0, str(HERE))
    import rules
    rules.RULES["cluster_z3_run_v2form"] = rules.Rule(z=3, run=True)


def option_c_check(workers=None):
    """Replays the round 3 scenarios regular and jitter (cont3600, cont120) with the v2 form at
    z = 3 and prints what OPTION_C_V2 holds. Takes a few minutes on all cores."""
    from concurrent.futures import ProcessPoolExecutor
    _inject_option_c()
    import study
    jobs = [(case, mode, options, 1000 * seed + number, ("cluster_z3_run_v2form",))
            for number, (case, mode, options) in enumerate(study.cases(3))
            if case in ("regular", "jitter") and mode in OPTION_C_V2
            for seed in range(900, 906)]
    with ProcessPoolExecutor(workers, initializer=_inject_option_c) as pool:
        results = list(pool.map(study.simulate, jobs, chunksize=1))
    totals = {}
    for case, mode, period, cv, _, out in results:
        for key in ((mode, case), (mode, case, period, cv)):
            totals[key] = totals.get(key, 0) + out[0][1]
    for key in sorted(totals, key=str):
        line = study.line(totals[key], 0)
        print("option C'", *key, "windows", line[0], "events", line[1], "per_hour", line[2],
              "min95", line[10])


# --- Runs with the study code ---------------------------------------------------------------

def study_code():
    import sys
    sys.path.insert(0, str(HERE))
    import numpy as np
    import datasets
    import rules
    return np, datasets, rules


def trace_replay(np, rules, rows, rule, learn, probes, variants):
    """Replay and read the line in force at the windows `probes` that are armed and outside an
    event. `variants(row)` returns copies of the row with an added impact of each value of
    `variants.grid`, in ascending order; the first copy that triggers gives the line.
    Returns (result, [(window, value)])."""
    result = rules.replay(rows, rules.RULES[rule], learn, probes=probes, probe=variants)
    line = []
    for window, _, hits in result["probed"]:
        hit = np.flatnonzero(hits)
        line.append((window, float(variants.grid[hit[0]]) if len(hit) else math.inf))
    return result, line


def make_strike_variants(np, datasets, grid):
    def variants(row):
        return datasets._add_impacts(np.tile(row, (len(grid), 1)), grid)
    variants.grid = grid
    return variants


def lognormal_above(t, spread):
    """Share of impacts of the generator's log-normal law (mean 1) above t."""
    s = math.sqrt(math.log1p(spread ** 2))
    return 0.5 * math.erfc((math.log(t) + s * s / 2) / (s * math.sqrt(2)))


def fig_knock(np, datasets, rules):
    total = KNOCK_LEARN + 1 + KNOCK_ARMED
    rows, mask = datasets.synthetic(KNOCK_SEED, total, noise="gaussian", hits=True, **KNOCK)
    variants = make_strike_variants(np, datasets, np.geomspace(0.1, 100, 400))
    quiet = {i for i in range(KNOCK_LEARN, total) if not mask[i]}  # probe windows without impact
    runs = {}
    for rule in ("stage_a", "cluster_z4_run_v2"):
        runs[rule] = trace_replay(np, rules, rows, rule, KNOCK_LEARN, quiet, variants)
    armed = runs["stage_a"][0]["armed_at"]
    feature = ("RMS", "peak", "kurtosis")
    summary = {rule: [(s[0], feature[s[1] % 3]) for s in res["starts"]]
               for rule, (res, _) in runs.items()}

    w, h = 980, 580
    svg = Svg(w, h, "Knock-like run: stage A against the recommended rule",
              f"Synthetic run, an impact every 3.1 s with a spread of 50 %, 2 min of learning and 5 min "
              f"armed. Dots are the peak of every 1 s window, dark dots hold an impact. Stage A's peak "
              f"trigger lies just above the learned impacts, and {len(summary['stage_a'])} harder "
              f"impacts start events. The recommended rule's trigger lies far above them and starts "
              f"{len(summary['cluster_z4_run_v2'])} events.")
    svg.heading("Why stage A fires on recurring impacts, and what the new line does",
                f"Synthetic knock-like run (seed {KNOCK_SEED}): an impact every 3.1 s, peaks vary by "
                f"50 %, 2 min learning, 5 min armed. Dots: peak of each window.")
    xa = Axis(0, total, 90, 900)
    ya = Axis(0.1, 30, 410, 100, log=True)
    frame(svg, xa, ya, list(range(0, total + 1, 60)), [0.1, 0.2, 0.5, 1, 2, 5, 10, 20],
          "time in s (one window per second)", "window peak, m/s² (log)", grid_x=False)
    svg.rect(xa(0), 100, xa(armed) - xa(0), 310, "f-track", opacity=0.7)
    svg.text(xa(armed / 2), 116, "learning: every window", 11, "ink", anchor="middle")
    svg.text(xa(armed / 2), 130, "is learned", 11, "ink", anchor="middle")
    for i, value in enumerate(rows[:, 1]):
        slot = "ink" if mask[i] else "other"
        svg.add(f'<circle class="f-{slot}" cx="{xa(i):.1f}" cy="{ya(value):.1f}" '
                f'r="{2.6 if mask[i] else 1.8}"/>')
    labels = {"stage_a": "stage A line", "cluster_z4_run_v2": "new rule line (v2)"}
    for rule, (res, line) in runs.items():
        slot = RULE_STYLE[rule][1]
        pts, last = [], None
        for window, value in line:
            if last is not None:
                pts.append((xa(window), ya(last)))
            pts.append((xa(window), ya(value)))
            last = value
        pts.append((xa(total), ya(last)))
        svg.polyline(pts, f"t-{slot}", 2.2)
        svg.text(xa(total) - 4, ya(line[-1][1]) - 7, labels[rule], 12, "ink", "end", 600,
                 halo=True)
    lanes = (("stage_a", 472, "stage A events"), ("cluster_z4_run_v2", 500, "v2 events"))
    for rule, y, label in lanes:
        slot = RULE_STYLE[rule][1]
        svg.text(82, y + 4, label, 11, "ink", "end")
        svg.line(xa(armed), y, xa(total), y, "t-track", 8)
        for window, _ in summary[rule]:
            svg.add(f'<path class="f-{slot}" d="M{xa(window):.1f},{y - 8:.1f}l5,9h-10z"/>')
            svg.line(xa(window), ya.b, xa(window), ya.a, f"t-{slot}", 0.8, "2 3")
        svg.text(xa(total) + 6, y + 4, str(len(summary[rule])), 12, "ink", weight=600)
    svg.text(90, 536, "Line: smallest single impact that would start an event in a window "
             "without impact (any channel), read from the replay with a probe.", 11)
    svg.text(90, 554, "Dark dots: windows with an impact; grey: background only. Triangles: "
             "event starts (stage A: " + ", ".join(f"{n} by {f}" for f, n in
             sorted(count(summary["stage_a"]).items())) + ").", 11)
    svg.save("knock-timeline.svg")

    # Learned set at arming and the lines fitted from it.
    learned = rows[:KNOCK_LEARN, 1]
    ordered = np.sort(learned)
    q = rules.quantile
    center = q(ordered, 0.5)
    spread = 1.4826 * float(np.median(np.abs(ordered - center)))
    hi = q(ordered, 0.99)
    stage_on = rules.fit_channel(learned, 0.5, rules.RULES["stage_a"], 1)[0]
    new = rules.fit_channel(learned, 0.5, rules.RULES["cluster_z4_run_v2"], 1)
    split = center + 6 * spread
    members = int((ordered > split).sum())
    share = members / len(ordered)
    a = q(ordered, 1 - share / 2)
    b = q(ordered, 1 - 0.1587 * share)
    c = q(ordered, 1 - 0.02275 * share)
    sigma = max(math.log(b / a), math.log(c / a) / 2)
    zn = rules.cluster_margin(4, members)
    impact_on = a * math.exp(zn * sigma)
    assert abs(max(stage_on, impact_on) - new[0]) < 1e-9, (stage_on, impact_on, new)
    lines = dict(center=center, spread=spread, hi=hi, stage_on=stage_on, split=split,
                 members=members, median=a, sigma=sigma, zn=zn, impact_on=impact_on,
                 body_on=new[2], above_stage=lognormal_above(stage_on, KNOCK["spread"]),
                 above_new=lognormal_above(impact_on, KNOCK["spread"]))

    w, h = 980, 470
    svg = Svg(w, h, "The learned set at arming and the lines fitted from it",
              f"The {KNOCK_LEARN} learned peak values of the knock-like run as dots on a log axis. The "
              f"quiet windows sit near {center:.2f} m/s², the {members} impact windows between about "
              f"0.4 and 3 m/s². Stage A puts its trigger at Q99 plus 3 spreads, {stage_on:.2f} m/s², "
              f"inside the impacts. The new rule fits a log-normal to the impact cluster and puts the "
              f"trigger {zn:.1f} standard deviations above its median, at {impact_on:.1f} m/s².")
    svg.heading("Where the lines come from: the learned set at arming",
                f"The {KNOCK_LEARN} learned peak values of the run above, one dot per window "
                f"(log axis; vertical scatter only for visibility).")
    xa = Axis(0.1, 30, 90, 900, log=True)
    ya = Axis(0, 1, 330, 170)
    frame(svg, xa, ya, [0.1, 0.2, 0.5, 1, 2, 5, 10, 20], [], "window peak, m/s² (log)", None,
          grid_x=True)
    rng = np.random.default_rng(1)
    for value in learned:
        jitter = rng.random()
        slot = "s1" if value > split else "other"
        svg.add(f'<circle class="f-{slot}" cx="{xa(value):.1f}" cy="{ya(0.1 + 0.8 * jitter):.1f}" '
                f'r="3.2"/>')
    marks = (  # value, slot, text lines, text x offset, first text y, top of the line, dash
        (center, "ink2", ["center " + f"{center:.2f}"], -6, 150, 140, "4 3"),
        (split, "ink2", [f"split = center + 6 spreads = {split:.2f}"], -6, 124, 114, "4 3"),
        (a, "s1", [f"cluster median {a:.2f}"], 6, 124, 114, "4 3"),
        (stage_on, "s2", ["stage A trigger", f"Q99 + 3 spreads = {stage_on:.2f}"], 6, 190, 170,
         None),
        (impact_on, "s1", ["new trigger (v2)", f"median × exp({zn:.1f} × {sigma:.2f}) = "
                           f"{impact_on:.1f}"], 6, 190, 170, None),
    )
    for value, slot, texts, dx, ty, top, dash in marks:
        x = xa(value)
        svg.line(x, top, x, 330, f"t-{slot}", 2 if dash is None else 1.2, dash)
        for k, t in enumerate(texts):
            svg.text(x + dx, ty + 14 * k, t, 11, "ink", "end" if dx < 0 else "start",
                     600 if k == 0 and dash is None else 400, halo=True)

    def share(p):
        return f"{100 * p:.1f} %" if p >= 1e-3 else f"1 in {1 / p:,.0f}".replace(",", " ")
    svg.text(90, 392, f"Cluster: {members} learned impact windows above the split. Spread of "
             f"their log: sigma = {sigma:.2f}; small-cluster margin z_n = 4 × (1 + 17/{members}) "
             f"= {zn:.1f}.", 11, "ink")
    svg.text(90, 410, f"Impacts of the generator's law above the peak line: stage A "
             f"{share(lines['above_stage'])} (about {3600 / 3.1 * lines['above_stage']:.0f} per "
             f"hour at one impact per 3.1 s), new rule {share(lines['above_new'])}.", 11, "ink")
    svg.text(90, 428, "Values from rules.fit_channel on the peak channel; the median, sigma and "
             "z_n are re-derived here with the same formulas (section 5 of the study note).", 11)
    svg.save("learned-set-lines.svg")
    return summary, lines


def count(starts):
    out = {}
    for _, f in starts:
        out[f] = out.get(f, 0) + 1
    return out


def fault_rows(np, datasets, seed):
    """Rows of the growing-fault case, the impact mask and the fault impacts (window, peak).
    A fault impact goes into the middle window of every armed minute."""
    total = FAULT_LEARN + 1 + FAULT_ARMED
    rows, mask = datasets.synthetic(seed, total, noise="gaussian", hits=True, **FAULT)
    first = FAULT_LEARN + 1
    fault = []
    for m in range(FAULT_ARMED // FAULT_EVERY):
        window = first + FAULT_EVERY * m + FAULT_EVERY // 2
        amplitude = min(FAULT_GROWTH ** m, FAULT_MAX)
        rows[window] = datasets._add_impacts(rows[window][None, :], np.array([amplitude]))[0]
        fault.append((window, amplitude))
    return rows, mask, fault


def fault_check(seeds=range(12000, 12004)):
    """Event counts of v2, v3 and stage A in the growing-fault case on several seeds."""
    np, datasets, rules = study_code()
    first = FAULT_LEARN + 1
    for seed in seeds:
        rows, _, fault = fault_rows(np, datasets, seed)
        at = dict(fault)
        for rule in ("cluster_z4_run_v2", "cluster_z4_run", "stage_a"):
            starts = [s[0] for s in rules.replay(rows, rules.RULES[rule], FAULT_LEARN)["starts"]
                      if s[0] >= first]
            on_fault = [w for w in starts if w in at]
            print("fault check", seed, rule, "events", len(starts), "at fault impacts",
                  len(on_fault), "first at", round(at[on_fault[0]], 2) if on_fault else None)


def fig_fault(np, datasets, rules):
    total = FAULT_LEARN + 1 + FAULT_ARMED
    first = FAULT_LEARN + 1
    rows, mask, fault = fault_rows(np, datasets, FAULT_SEED)
    grid = np.geomspace(0.3, 150, 160)
    variants = make_strike_variants(np, datasets, grid)
    probes = {i for i in range(FAULT_LEARN, total, 10) if not mask[i]} - set(dict(fault))
    runs = {rule: trace_replay(np, rules, rows, rule, FAULT_LEARN, probes, variants)
            for rule in ("cluster_z4_run_v2", "cluster_z4_run")}
    at = dict(fault)
    summary = {}
    for rule, (res, line) in runs.items():
        starts = [s[0] for s in res["starts"] if s[0] >= first]
        on_fault = [w for w in starts if w in at]
        summary[rule] = dict(events=len(starts), fault_events=len(on_fault),
                             first_at=at[on_fault[0]] if on_fault else None,
                             line_start=line[0][1], line_end=line[-1][1])

    w, h = 980, 580
    svg = Svg(w, h, "A growing fault: v2 keeps reporting it, v3 learns it silently",
              f"Synthetic run, 1 h learning, 2 h armed, normal impacts every 3.1 s with a mean peak of "
              f"1 m/s², plus one fault impact per minute that grows by 2 % per minute to 10 m/s². "
              f"v2 keeps its detection line near {summary['cluster_z4_run_v2']['line_start']:.0f} m/s² "
              f"and starts {summary['cluster_z4_run_v2']['fault_events']} events at fault impacts, "
              f"the first at {summary['cluster_z4_run_v2']['first_at']:.1f} m/s². v3 raises its line "
              f"with the fault to about {summary['cluster_z4_run']['line_end']:.0f} m/s² and starts "
              f"{summary['cluster_z4_run']['fault_events']} events at fault impacts.")
    svg.heading("Why v3 was rejected: it learns a growing fault without a single event",
                f"Synthetic run (seed {FAULT_SEED}): normal impacts every 3.1 s (mean peak 1 m/s², "
                f"spread 33 %), 1 h learning, then 2 h armed with one growing fault impact per minute.")
    minutes = FAULT_ARMED / 60
    xa = Axis(0, minutes, 90, 900)
    ya = Axis(0.5, 120, 410, 100, log=True)
    frame(svg, xa, ya, list(range(0, int(minutes) + 1, 15)), [0.5, 1, 2, 5, 10, 20, 50, 100],
          "armed time in min", "peak, m/s² (log)")
    to_min = lambda window: (window - first) / 60  # noqa: E731
    normal = rows[first:, 1]
    for i in range(0, len(normal), 9):  # every 9th window keeps the file small
        if normal[i] > 0.4 and first + i not in at:
            svg.add(f'<circle class="f-other" cx="{xa(i / 60):.1f}" cy="{ya(normal[i]):.1f}" '
                    f'r="1.4"/>')
    for window, amplitude in fault:
        svg.add(f'<circle class="f-ink" cx="{xa(to_min(window)):.1f}" '
                f'cy="{ya(amplitude):.1f}" r="2.6"/>')
    names = {"cluster_z4_run_v2": "v2: smallest impact that triggers",
             "cluster_z4_run": "v3: smallest impact that triggers"}
    for rule, (res, line) in runs.items():
        slot = RULE_STYLE[rule][1]
        pts = [(xa(to_min(window)), ya(min(value, 120))) for window, value in line]
        svg.polyline(pts, f"t-{slot}", 2.4)
        last = line[-1][1]
        svg.text(xa(minutes) - 4, ya(min(last, 120)) - 8, names[rule], 12, "ink", "end", 600,
                 halo=True)
    lanes = (("cluster_z4_run_v2", 472, "v2 events"), ("cluster_z4_run", 500, "v3 events"))
    for rule, y, label in lanes:
        slot = RULE_STYLE[rule][1]
        svg.text(82, y + 4, label, 11, "ink", "end")
        svg.line(xa(0), y, xa(minutes), y, "t-track", 8)
        for s in runs[rule][0]["starts"]:
            if s[0] >= first:
                svg.add(f'<path class="f-{slot}" d="M{xa(to_min(s[0])):.1f},{y - 8:.1f}'
                        f'l5,9h-10z"/>')
        svg.text(xa(minutes) + 6, y + 4, str(summary[rule]["events"]), 12, "ink", weight=600)
    svg.text(90, 536, "Black dots: fault impacts (1 per minute, x1.02 per minute, capped at 10 m/s²). "
             "Grey dots: every 9th normal window above 0.4 m/s².", 11)
    svg.text(90, 554, "Lines: smallest single impact that would start an event, probed in every "
             "10th window without impact and outside events (study pulse model).", 11)
    svg.save("v3-growing-fault.svg")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--csv-only", action="store_true",
                        help="only the figures from the committed result files")
    parser.add_argument("--option-c", action="store_true",
                        help="only replay option C in the v2 form and print OPTION_C_V2")
    parser.add_argument("--fault-check", action="store_true",
                        help="only count the events of the growing-fault case on seeds "
                             "12000 to 12003")
    args = parser.parse_args()
    if args.option_c:
        option_c_check()
        raise SystemExit
    if args.fault_check:
        fault_check()
        raise SystemExit
    fig_flow()
    for row in fig_rounds():
        print("rounds", *row)
    fig_hard()
    for row in fig_spread():
        print("min95", *row)
    for row in fig_tradeoff():
        print("tradeoff", *row)
    for row in fig_learning_time():
        print("learning time", *row)
    if not args.csv_only:
        np, datasets, rules = study_code()
        events, lines = fig_knock(np, datasets, rules)
        for rule, starts in events.items():
            print("knock", rule, len(starts), count(starts))
        print("knock lines", {k: round(v, 4) if isinstance(v, float) else v
                              for k, v in lines.items()})
        for rule, values in fig_fault(np, datasets, rules).items():
            print("fault", rule, values)
