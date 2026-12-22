#!/usr/bin/env python3
"""Figure of docs/diagnostics/artificial-damage.md, drawn from the result tables.

    python figure.py results ../../../docs/diagnostics/artificial-damage.svg
"""
import csv
from pathlib import Path
import sys

INK, SOFT, GRID, SHADE = "#191919", "#666666", "#e4e4e4", "#f3f3f3"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
W, H, TOP, HIGH = 1200, 500, 112, 300


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def text(x, y, s, size=12, fill=SOFT, anchor="start", weight=400):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>'


def rule(x1, y1, x2, y2, color=GRID, extra=""):
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}"{extra}/>'


def dot(x, y, color, title="", hollow=False):
    look = f'fill="#fff" stroke="{color}" stroke-width="2"' if hollow else f'fill="{color}" stroke="#fff" stroke-width="1.2"'
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" {look}><title>{title}</title></circle>'


def num(v):
    return f"{v:+d}".replace("-", "−") if v else "0"


def main(folder, target):
    folder, o = Path(folder), []

    # Left: share found over all hosts, simple damage, rule of the firmware.
    x0, w = 60, 290
    px, py = lambda v: x0+w*(v+24)/28, lambda v: TOP+HIGH*(1-v/100)
    o += [text(20, 44, "Artificial damage in 73 healthy recordings", 16, INK, weight=600), text(20, 64, "share in which the damaged part is newly named", 13), text(20, 96, "%")]
    for v in range(0, 101, 20):
        o += [rule(x0, py(v), x0+w, py(v)), text(x0-8, py(v)+4, str(v), anchor="end")]
    for v in range(-24, 5, 8):
        o.append(text(px(v), TOP+HIGH+20, num(v), anchor="middle"))
    o.append(text(x0+w/2, TOP+HIGH+42, "strength of the damage against the machine, dB", anchor="middle"))
    table = [r for r in rows(folder/"injected-summary.csv") if r["shape"] == "simple" and r["rule"] == "remove"]
    for i, (fault, color, label) in enumerate((("outer", BLUE, "outer race"), ("inner", ORANGE, "inner race"), ("ball", AQUA, "rolling element"))):
        pts = []
        for db in range(-24, 5, 4):
            g = [r for r in table if r["fault"] == fault and int(r["level_db"]) == db]
            pts.append((db, sum(int(r["found"]) for r in g), sum(int(r["usable"]) for r in g)))
        o.append(f'<polyline fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" points="{" ".join(f"{px(a):.1f},{py(100*k/n):.1f}" for a, k, n in pts)}"/>')
        o += [dot(px(a), py(100*k/n), color, f"{label}, {a} dB: {k} of {n}") for a, k, n in pts]
        o += [dot(x0+12, TOP+12+i*18, color), text(x0+22, TOP+16+i*18, label, fill=INK)]
        print(label, pts)

    # Middle: the strength of the real faults on the same scale.
    x0, w = 500, 300
    lo, hi = -12, 42
    qx = lambda v: x0+w*(v-lo)/(hi-lo)          # noqa: E731
    o += [text(412, 44, "Real damage on the same scale", 16, INK, weight=600), text(412, 64, "filled: damaged part named, hollow: not named", 13)]
    o.append(f'<rect x="{qx(lo):.1f}" y="{TOP}" width="{qx(-8)-qx(lo):.1f}" height="{HIGH}" fill="{SHADE}"/>')
    for v in range(0, 41, 10):
        o += [rule(qx(v), TOP, qx(v), TOP+HIGH), text(qx(v), TOP+HIGH+20, num(v), anchor="middle")]
    o += [rule(qx(-8), TOP, qx(-8), TOP+HIGH, SOFT, ' stroke-width="1.5" stroke-dasharray="6 4"'), text(qx(-8), TOP+HIGH+20, "−8", anchor="middle")]
    o.append(text(x0+w/2, TOP+HIGH+42, "excess over the healthy level, 2 to 4 kHz, dB", anchor="middle"))
    real = rows(folder/"real-strength.csv")
    lanes = [("CWRU", "BPFO", "outer"), ("CWRU", "BPFI", "inner"), ("CWRU", "BSF", "ball"), ("Ottawa", "BPFO", "outer"), ("Ottawa", "BPFI", "inner"),
             ("Ottawa", "BSF", "ball"), ("UORED", "BPFO", "outer"), ("UORED", "BPFI", "inner"), ("UORED", "BSF", "ball"), ("Paderborn", "BPFO", "outer"), ("Paderborn", "BPFI", "inner")]
    step = HIGH/len(lanes)
    for i, (d, part, label) in enumerate(lanes):
        y = TOP+step*(i+.5)
        o.append(text(x0-10, y+4, f"{d} {label}", anchor="end", fill=INK))
        g = sorted((r for r in real if r["dataset"] == d and r["expected"] == part), key=lambda r: r["record"])
        for j, r in enumerate(g):
            v = float(r["strength_db"]) if r["strength_db"] else -11
            o.append(dot(qx(max(-11, v)), y+(j % 7-3)*2.6, BLUE, f'{r["record"]}: {r["strength_db"] or "not louder than healthy"}, named {r["suspects"] or "nothing"}', r["found"] != "1"))
    o.append(text(qx(lo), TOP-8, "not louder than healthy"))

    # Right: the level a model predicts for each CWRU file.
    x0, w = 890, 290
    ry = lambda v: TOP+HIGH*(1-(v+48)/78)       # noqa: E731
    o += [text(850, 44, "Predicting six CWRU files from one", 16, INK, weight=600), text(850, 64, "level error in 2 to 4 kHz after fitting file 131", 13), text(850, 96, "dB")]
    o.append(f'<rect x="{x0}" y="{ry(6):.1f}" width="{w}" height="{ry(-6)-ry(6):.1f}" fill="{SHADE}"/>')
    for v in range(-30, 31, 10):
        o += [rule(x0, ry(v), x0+w, ry(v)), text(x0-8, ry(v)+4, num(v), anchor="end")]
    comparison = [r for r in rows(folder/"cwru-comparison.csv") if r["use"] == "prediction"]
    names = {"235": "outer 0.53", "145": "outer 90°", "106": "inner 0.18", "210": "inner 0.53", "223": "ball 0.53", "3007": "ball 0.71"}
    for i, (name, label) in enumerate(names.items()):
        x = x0+w*(i+.5)/len(names)
        kind, size = label.split()
        o += [text(x, TOP+HIGH+20, kind, anchor="middle", fill=INK), text(x, TOP+HIGH+36, size, anchor="middle")]
        m = [float(r["level_error_db"]) for r in comparison if r["file"] == name and r["kind"] == "model"]
        o.append(rule(x-7, ry(min(m)), x-7, ry(max(m)), ORANGE, ' stroke-width="2"'))
        for k, color, dx in (("model", ORANGE, -7), ("simple", BLUE, 7)):
            v = next(float(r["level_error_db"]) for r in comparison if r["file"] == name and r["kind"] == k and r["seed"] == "1" and not r["change"])
            o.append(dot(x+dx, ry(v), color, f"{name}, {k}: {v:+.1f} dB"))
    o.append(text(x0+w/2, TOP+HIGH+58, "damaged part, pit width in mm or place", anchor="middle"))
    o += [dot(x0+10, TOP+HIGH-28, ORANGE), text(x0+20, TOP+HIGH-24, "physical model, bar: load and clearance", fill=INK),
          dot(x0+10, TOP+HIGH-10, BLUE), text(x0+20, TOP+HIGH-6, "simple simulator", fill=INK)]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Segoe UI, Helvetica Neue, Arial, sans-serif" role="img">'
           "<title>Artificial damage found by strength, strength of real damage, and level error of two models</title>"
           f'<rect width="{W}" height="{H}" fill="#fff"/>' + "".join(o) + "</svg>\n")
    Path(target).write_text(svg, "utf-8", newline="\n")


main(*sys.argv[1:3])
