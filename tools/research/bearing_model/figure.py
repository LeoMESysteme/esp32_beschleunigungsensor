#!/usr/bin/env python3
"""Figure of docs/diagnostics/artificial-damage.md, drawn from the result tables.

    python figure.py results ../../../docs/diagnostics/artificial-damage.svg

Plain Python. Helpers and colours are those of ../order_analysis/figures.py; site/charts.py reads the axes.
"""
import csv
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "order_analysis"))
import figures                                                  # noqa: E402
from figures import GRID, INK, INK2, PLANE, Scale, Svg, frame   # noqa: E402

BLUE, ORANGE, AQUA, VIOLET, GRAY = "#257de0", "#f47230", "#00b894", "#6a4ce2", "#8a8a8a"


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def signed(v):
    return f"{v:+g}".replace("-", "−") if v else "0"


def share_found(svg, folder):
    """Share of the healthy recordings in which added damage is named, over all hosts, with the rule of the firmware."""
    x, y = Scale(-24, 4, 70, 370), Scale(0, 100, 330, 112)
    svg.text(20, 60, "1. Damage added to healthy recordings", size=14, fill=INK, weight=600)
    svg.text(20, 78, "Share of up to 73 recordings in which it is named.")
    frame(svg, x, y, range(-24, 5, 4), range(0, 101, 20), xfmt=signed, xlabel="Damage against the machine (dB)", ylabel="Named (%)")
    table = [r for r in rows(folder / "injected-summary.csv") if r["shape"] == "simple" and r["rule"] == "remove"]
    out = {}
    for i, (fault, colour, label) in enumerate((("outer", BLUE, "outer race"), ("inner", ORANGE, "inner race"), ("ball", AQUA, "rolling element"))):
        points = []
        for db in range(-24, 5, 4):
            g = [r for r in table if r["fault"] == fault and int(r["level_db"]) == db]
            points.append((db, sum(int(r["found"]) for r in g), sum(int(r["usable"]) for r in g)))
        svg.polyline([(x(a), y(100 * k / n)) for a, k, n in points], colour)
        svg.line(84, 126 + 20 * i, 102, 126 + 20 * i, colour, 2.5, cap="round")
        svg.text(110, 130 + 20 * i, label, fill=INK)
        out[label] = points
    return out


def level_error(svg, folder):
    """Error of the level that each model predicts for six CWRU files after it was fitted to file 131."""
    left, right, y = 470, 740, Scale(-30, 30, 330, 112)
    svg.text(414, 60, "2. Predicting six CWRU files from one", size=14, fill=INK, weight=600)
    for i, (colour, label) in enumerate(((VIOLET, "physical model"), (GRAY, "simple simulator"))):
        svg.circle(420 + 130 * i, 88, 4.5, colour)
        svg.text(430 + 130 * i, 92, label, fill=INK)
    svg.rect(left, y(6), right - left, y(-6) - y(6), PLANE)
    for v in range(-30, 31, 10):
        svg.line(left, y(v), right, y(v), GRID)
        svg.text(left - 6, y(v) + 4, signed(v), anchor="end")
    svg.text(left - 46, 221, "Error of the level (dB)", anchor="middle", rotate=-90)
    svg.text(right - 4, y(6) - 5, "allowed: ±6 dB", size=11, anchor="end")
    table = [r for r in rows(folder / "cwru-comparison.csv") if r["use"] == "prediction"]
    names = {"235": ("outer", "0.53 mm"), "145": ("outer", "at 90°"), "106": ("inner", "0.18 mm"), "210": ("inner", "0.53 mm"), "223": ("ball", "0.53 mm"), "3007": ("ball", "0.71 mm")}
    for i, (name, (part, size)) in enumerate(names.items()):
        x = left + (right - left) * (i + .5) / len(names)
        svg.text(x, 347, part, anchor="middle", fill=INK, size=11)
        svg.text(x, 361, size, anchor="middle", size=10)
        spread = [float(r["level_error_db"]) for r in table if r["file"] == name and r["kind"] == "model"]
        svg.line(x - 6, y(min(spread)), x - 6, y(max(spread)), VIOLET, 2)
        for kind, colour, dx in (("model", VIOLET, -6), ("simple", GRAY, 6)):
            v = next(float(r["level_error_db"]) for r in table if r["file"] == name and r["kind"] == kind and r["seed"] == "1" and not r["change"])
            svg.circle(x + dx, y(v), 4.5, colour)
    svg.text(414, 383, "Bar: other loads and clearances. 145: pit at 90° from the load.", size=11)


def real_damage(svg, folder):
    """The strength of the real faults on the same scale."""
    lanes = [("CWRU", "BPFO", "outer race"), ("CWRU", "BPFI", "inner race"), ("CWRU", "BSF", "ball"), ("Ottawa", "BPFO", "outer race"), ("Ottawa", "BPFI", "inner race"),
             ("Ottawa", "BSF", "ball"), ("UORED", "BPFO", "outer race"), ("UORED", "BPFI", "inner race"), ("UORED", "BSF", "ball"), ("Paderborn", "BPFO", "outer race"), ("Paderborn", "BPFI", "inner race")]
    left, right, top, pitch, louder = 150, 660, 482, 24, -12
    x, bottom = Scale(louder, 42, left, right), top + pitch * len(lanes)
    svg.text(20, 426, "3. Real damage on the same scale", size=14, fill=INK, weight=600)
    svg.text(20, 442, "Level of each damaged recording above the healthy one, 2 to 4 kHz. At the left edge: not louder than healthy.")
    for i, (hollow, label) in enumerate(((False, "damaged part named"), (True, "not named"))):
        svg.circle(26 + 160 * i, 460, 4.5, "none" if hollow else BLUE, stroke=ORANGE if hollow else "#ffffff")
        svg.text(36 + 160 * i, 464, label, fill=INK)
    svg.text(740, 470, "named", size=11, anchor="end")
    for v in (-10, 0, 10, 20, 30, 40):
        svg.line(x(v), top, x(v), bottom, GRID)
        svg.text(x(v), bottom + 17, signed(v), anchor="middle")
    svg.line(x(-8), top, x(-8), bottom, INK2, 1.5, dash="6 4")
    svg.text(x(-8) + 5, top - 5, "−8 dB: most added race damage is found from here on", size=11)
    svg.text((left + right) / 2, bottom + 36, "Level above the healthy recording (dB)", anchor="middle")
    real = rows(folder / "real-strength.csv")
    for i, (data, part, label) in enumerate(lanes):
        y = top + pitch * (i + .5)
        svg.line(20, y + pitch / 2, 740, y + pitch / 2, GRID)
        svg.text(left - 10, y + 4, f"{data} {label}", anchor="end", fill=INK)
        group = sorted((r for r in real if r["dataset"] == data and r["expected"] == part), key=lambda r: r["record"])
        for j, r in enumerate(group):
            v = float(r["strength_db"]) if r["strength_db"] else louder
            named = r["found"] == "1"
            svg.circle(x(max(louder, v)), y + (j % 7 - 3) * 2.4, 3.6, BLUE if named else "none", stroke="#ffffff" if named else ORANGE, width=1 if named else 1.4)
        svg.text(740, y + 4, f"{sum(r['found'] == '1' for r in group)} of {len(group)}", anchor="end", fill=INK, size=11)
    return bottom


def main(folder, target):
    folder, target = Path(folder), Path(target).resolve()
    svg = Svg(760, 800, "How weak may bearing damage be, and can a model predict it?", "")
    svg.text(20, 28, "How weak may damage be before the diagnosis misses it?", size=15, fill=INK, weight=600)
    found = share_found(svg, folder)
    level_error(svg, folder)
    real_damage(svg, folder)
    at = {k: {db: f"{n} of {of}" for db, n, of in v} for k, v in found.items()}
    svg.desc = (f"Three charts. 1: added damage is not named at -16 dB; at -8 dB the outer race is named in {at['outer race'][-8]} recordings, the inner race in {at['inner race'][-8]} "
                f"and the rolling element in {at['rolling element'][-8]}; at -4 dB in {at['outer race'][-4]}, {at['inner race'][-4]} and {at['rolling element'][-4]}. "
                "2: the physical model misses the level of six CWRU files by up to 28 dB, the simple simulator stays within 6 dB for five of them. "
                "3: nearly all real faults lie right of -8 dB; all Ottawa ball faults do and none is named, and no Ottawa outer race recording is louder than a healthy one.")
    figures.OUT = target.parent
    svg.save(target.name)
    print(at)


main(*sys.argv[1:3])
