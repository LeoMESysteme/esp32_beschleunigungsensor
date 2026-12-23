#!/usr/bin/env python3
"""Figure of docs/diagnostics/shaker-results.md, drawn from the tables of evaluate_series.py.

    python results_figure.py results/2026-12-22 ../../../docs/diagnostics/shaker-results.svg

Plain Python. The helpers and colours are those of ../order_analysis/figures.py. The website reads the axes of this
figure (site/charts.py): keep the tick labels of a panel in one row of their own, the axis titles beside them, one colour per
series, and marks of the legend outside the panel or drawn as lines.
"""
import csv
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "order_analysis"))
import figures                                                                      # noqa: E402
from figures import GRID, INK, INK2, PLANE, Scale, Svg, frame                       # noqa: E402

BLUE, ORANGE, AQUA, VIOLET, RED = "#257de0", "#f47230", "#00b894", "#6a4ce2", "#ec4647"
WINDOW = 10.65                          # length of a cycle window, s
MINUS = lambda v: f"{v:g}".replace("-", "−")                                        # noqa: E731


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def dashed(svg, x1, y1, x2, y2, colour=INK2):
    svg.line(x1, y1, x2, y2, colour, 1.5, dash="6 4")


def key(svg, x, y, colour, label, dot=False):
    if dot:
        svg.circle(x + 6, y - 4, 4.5, colour)
    else:
        svg.line(x - 6, y - 4, x + 12, y - 4, colour, 2.5, cap="round")
    svg.text(x + 20, y, label, fill=INK)


def growth(svg, folder):
    auto = [r for r in rows(folder / "windows.csv") if r["name"] == "growth-outer"]
    hand = rows(folder / "by-hand" / "windows.csv")
    x, y = Scale(0, 120, 74, 520), Scale(0, 50, 312, 96)
    svg.text(20, 60, "1. Outer race damage that grows", size=14, fill=INK, weight=600)
    svg.text(20, 78, "Score of the outer race in every window of 10.65 s. Dots stand at the middle of the window.")
    svg.rect(x(2.05), 96, x(42.05) - x(2.05), 216, PLANE)
    frame(svg, x, y, range(0, 121, 20), range(0, 51, 10), xlabel="Time in the file (s)", ylabel="Score (dB)")
    dashed(svg, 74, y(16), 520, y(16))
    svg.text(80, y(16) - 7, "named from 16 dB", size=11)
    svg.text(80, 112, "nearly healthy: 3 mg impacts", size=11)
    for table, column, colour in ((auto, "model_BPFO_db", AQUA), (hand, "BPFO_db", BLUE), (auto, "BPFO_db", ORANGE)):
        points = [(x(float(r["from_s"]) + WINDOW / 2), y(float(r[column]))) for r in table]
        svg.polyline(points, colour)
        for p in points:
            svg.circle(*p, 4.5, colour)
    for i, (colour, label, more) in enumerate(((AQUA, "model", "what the file should give"), (BLUE, "played by hand", "about 9 dB louder, 2 to 4 kHz"),
                                               (ORANGE, "automatic series", "named one window later"))):
        key(svg, 552, 126 + 44 * i, colour, label)
        svg.text(572, 142 + 44 * i, more, size=11)
    first = lambda table: next(r for r in table if float(r["BPFO_db"]) >= 16)         # noqa: E731
    return [(name, first(t)["window"]) for name, t in (("hand", hand), ("auto", auto))]


def recordings(svg, folder):
    x, y = Scale(0, 60, 74, 384), Scale(0, 60, 722, 452)
    svg.text(20, 396, "2. 36 recordings of real bearings", size=14, fill=INK, weight=600)
    svg.text(20, 414, "Four scores each, before and after the shaker.")
    frame(svg, x, y, range(0, 61, 10), range(0, 61, 10), xlabel="Score of the original file (dB)", ylabel="Score after the shaker (dB)", xgrid=True)
    dashed(svg, x(0), y(0), x(60), y(60))
    n = tipped = 0
    dots = {VIOLET: [], RED: []}
    for r in rows(folder / "records.csv"):
        changed = set(r["original"].split("+")) ^ set(r["got"].split("+"))
        for p in figures.KEYS:
            if r[f"original_{p}_db"] and r[f"{p}_db"]:
                n, tipped = n + 1, tipped + (p in changed)
                dots[RED if p in changed else VIOLET].append((max(0, float(r[f"original_{p}_db"])), max(0, float(r[f"{p}_db"]))))
    for colour, points in dots.items():                 # the tipped ones on top
        for a, b in points:
            svg.circle(x(a), y(b), 4 if colour == VIOLET else 5, colour, width=1)
    key(svg, 74, 436, VIOLET, "same verdict", True)
    key(svg, 188, 436, RED, f"tipped at 16 dB ({tipped} of {n})", True)
    return n, tipped


def response(svg, folder):
    x, y = Scale(100, 4500, 468, 740, log=True), Scale(-20, 5, 716, 452)
    svg.text(414, 396, "3. What the set-up passes on", size=14, fill=INK, weight=600)
    svg.text(414, 414, "Motion of the table over drive, 160 Hz near 0 dB.")
    svg.rect(x(2000), 452, x(4000) - x(2000), 264, PLANE)
    frame(svg, x, y, (100, 200, 500, 1000, 2000, 4000), range(-20, 6, 5), xfmt=lambda v: f"{v:,}", yfmt=MINUS, xlabel="Frequency (Hz, log scale)", ylabel="Level (dB)")
    svg.text(x(2828), 466, "searched band", size=11, anchor="middle")
    ends = {}
    for name, colour in (("response-mean", BLUE), ("response-tracked-mean", ORANGE)):
        columns = {}                                    # mean of the lines that share a pixel column
        for q in rows(folder / f"{name}.csv"):
            if 100 <= float(q["hz"]) <= 4500:
                columns.setdefault(round(x(float(q["hz"]))), []).append((float(q["hz"]), 20 * math.log10(float(q["magnitude"]))))
        curve = [[sum(v) / len(v) for v in zip(*c)] for _, c in sorted(columns.items())]
        svg.polyline([(x(f), y(max(-20, v))) for f, v in curve], colour, 1.6)
        ends[name] = min(v for f, v in curve if 2000 <= f <= 4000)
    key(svg, 484, 678, BLUE, "one clock for 30 s")
    key(svg, 484, 698, ORANGE, "clock drift removed")
    return ends


def main(folder, target):
    folder, target = Path(folder), Path(target).resolve()
    svg = Svg(760, 770, "Shaker results of 2026-12-22", "")
    svg.text(20, 28, "Simulated and recorded bearing damage, played into the sensor on a shaker", size=15, fill=INK, weight=600)
    first, (n, tipped), low = growth(svg, folder), recordings(svg, folder), response(svg, folder)
    svg.desc = (f"Three charts. 1: the outer race score over a file with growing damage follows the model and passes 16 dB in window {first[0][1]} by hand and window "
                f"{first[1][1]} in the automatic series. 2: {n} scores of 36 real recordings lie near the line of no change, {tipped} tipped at the limit of 16 dB. "
                "3: the table passes 160 Hz unchanged and the band from 2 to 4 kHz several dB too low.")
    figures.OUT = target.parent
    svg.save(target.name)
    print(n, "scores,", tipped, "tipped,", first, low)


main(*sys.argv[1:3])
