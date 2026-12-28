"""Figure of docs/research/value-scatter.md, drawn from the tables in results/.

    python -I figure.py
"""
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "factory_data")]

import csv                                                                  # noqa: E402
import statistics                                                           # noqa: E402
import figures                                                              # noqa: E402
from figures import AQUA, BLUE, GRID, INK, ORANGE, Sheet, num               # noqa: E402


def rows(name):
    with open(HERE / "results" / name, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def units(table, column, key=("rig", "unit")):
    """Median of a column per unit: {unit: value}."""
    parts = {}
    for r in table:
        parts.setdefault(tuple(r[k] for k in key), []).append(float(r[column]))
    return {" ".join(dict.fromkeys(k)): statistics.median(v) for k, v in parts.items()}


def main():
    s = Sheet(1200, 560)
    seconds, life = rows("seconds.csv"), rows("life.csv")
    own = [r for r in rows("own.csv") if "calibration" in r["recording"] and r["axis"] == "z"]
    lanes = [
        ("Own chain, 160 Hz tone", "2 recordings, 34 s", {r["recording"]: float(r["hour"]) for r in own}, INK),
        ("Laboratory, neighbouring seconds", "5 rigs", units([r for r in seconds if "laboratory" in r["view"]], "short"), BLUE),
        ("Factory, neighbouring seconds", "6 machines", units([r for r in seconds if "factory" in r["view"]], "short", ("rig",)), ORANGE),
        ("IMS rig, 100 values in 17 h", "12 bearings", units([r for r in life if r["rig"] == "IMS"], "block"), BLUE),
        ("XJTU-SY rig, up to 100 min", "15 bearings", units([r for r in life if r["rig"] == "XJTU"], "block"), BLUE),
        ("Factory, days to months", "9 machines", units(rows("months.csv"), "scatter", ("machine",)), ORANGE),
    ]
    s.head(24, 32, "Scatter of the 1 s values", "one dot per bearing or machine, black bar: median; logarithmic scale")
    x0, x1, top, step = 270, 690, 84, 66
    x = lambda v: x0 + (x1 - x0) * math.log(v / 0.1) / math.log(500)       # noqa: E731
    bottom = top + step * len(lanes)
    s.rect(x(0.1), top, x(2) - x(0.1), bottom - top, "#e8f7f3")
    for v in (0.1, 0.5, 1, 2, 5, 10, 50):
        s.line(x(v), top, x(v), bottom, AQUA if v == 2 else GRID)
        s.text(x(v), bottom + 20, f"{v:g} %", anchor="middle")
    s.text(x(2) - 6, top - 8, "assumed until now: 2 %", 12, AQUA, "end", 600)
    for i, (name, below, values, color) in enumerate(lanes):
        y = top + step * (i + 0.5)
        s.text(24, y - 2, name, fill=INK)
        s.text(24, y + 16, below, 12)
        for j, (unit, v) in enumerate(sorted(values.items(), key=lambda p: p[1])):
            s.dot(x(v), y + (j % 3 - 1) * 9, color, f"{unit}: {v:.2f} %", hollow=True)
        middle = statistics.median(values.values())
        s.rect(x(middle) - 1.5, y - 20, 3, 40, INK)
        s.text(x(middle), y - 24, f"{num(middle, 1)} %", 12, INK, "middle", 600)

    s.head(760, 32, "Which rise does the band notice?", "share of the blocks with a notice, 100 values learned, 50 judged")
    result = json.loads((HERE / "results/summary.json").read_text(encoding="utf-8"))["finding"]
    left, right = 820, 1160
    factors = ("1.0", "1.1", "1.2", "1.3", "1.5", "2.0")
    place = lambda i: left + (right - left) * i / (len(factors) - 1)       # noqa: E731
    height = lambda v: bottom - (bottom - top) * v                         # noqa: E731
    for v in (0, 0.25, 0.5, 0.75, 1):
        s.line(left, height(v), right, height(v))
        s.text(left - 10, height(v) + 4, f"{num(100 * v)} %", anchor="end")
    for i, f in enumerate(factors):
        s.text(place(i), bottom + 20, "none" if f == "1.0" else f"+{round(100 * (float(f) - 1))} %", anchor="middle")
    for rig, color, words, anchor in (("IMS", BLUE, "IMS rig", "end"), ("XJTU", ORANGE, "XJTU-SY rig", "start")):
        points = [(place(i), height(result[rig][f"x{f}"])) for i, f in enumerate(factors)]
        s.path(points, color, 2.2)
        for f, (px, py) in zip(factors, points):
            s.dot(px, py, color, f"{words}, x {f}: {num(100 * result[rig][f'x{f}'], 1)} %")
        px, py = points[2]
        s.text(px + (12 if anchor == "start" else -12), py + 5, f"{words} {num(100 * result[rig]["x1.2"])} %", 12, color, anchor, 600)
    s.text(24, bottom + 56, "Data: XJTU-SY, IMS (NASA), SCA pulp mill, HUST, UPM/CITEF Madrid, UORED, Paderborn, CWRU. Healthy bearings or the first third of their life.", 12)
    figures.OUT = HERE.parents[2] / "docs/research/figures"
    s.save("value-scatter.svg", "Scatter of 1 s vibration values of real machines and the rises that a learned band notices")


if __name__ == "__main__":
    main()
