#!/usr/bin/env python3
"""Figure of docs/diagnostics/shaker-results.md, drawn from the tables of evaluate_series.py.

    python results_figure.py results/2026-12-22 ../../../docs/diagnostics/shaker-results.svg
"""
import csv
import math
import sys
from pathlib import Path

INK, SOFT, GRID = "#191919", "#666666", "#e4e4e4"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
W, H = 1200, 470


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def text(x, y, s, size=13, fill=INK, anchor="start", weight=400, extra=""):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}"{extra}>{s}</text>'


class Panel:
    def __init__(self, x, w, title, sub, xr, yr, xt, yt, xl, yl, log=False):
        self.x, self.y, self.w, self.h, self.xr, self.yr, self.log = x, 104, w, 282, xr, yr, log
        o = self.o = [text(x - 44, 44, title, 16, weight=600), text(x - 44, 64, sub, 13, SOFT)]
        for v in yt:
            o.append(f'<line x1="{x}" x2="{x+w}" y1="{self.py(v):.1f}" y2="{self.py(v):.1f}" stroke="{GRID}"/>')
            o.append(text(x - 8, self.py(v) + 4, str(v).replace("-", "−"), 12, SOFT, "end"))
        for v in xt:
            o.append(text(self.px(v), self.y + self.h + 20, f"{v:,}".replace("-", "−"), 12, SOFT, "middle"))
        o.append(text(x + w/2, self.y + self.h + 42, xl, 12, SOFT, "middle"))
        o.append(text(x - 44, 92, yl, 12, SOFT))

    def px(self, v):
        a, b = self.xr
        return self.x + self.w*((math.log(v/a)/math.log(b/a)) if self.log else (v - a)/(b - a))

    def py(self, v):
        a, b = self.yr
        return self.y + self.h*(1 - (v - a)/(b - a))

    def line(self, pts, color, dots=False):
        self.o.append('<polyline fill="none" stroke-linejoin="round" stroke-linecap="round" stroke-width="2" stroke="%s" points="%s"/>'
                      % (color, " ".join(f"{self.px(a):.1f},{self.py(b):.1f}" for a, b in pts)))
        for a, b in pts if dots else ():
            self.dot(a, b, color)

    def dot(self, a, b, color, title=""):
        self.o.append(f'<circle cx="{self.px(a):.1f}" cy="{self.py(b):.1f}" r="4.5" fill="{color}" stroke="#fff" stroke-width="1.5"><title>{title}</title></circle>')

    def level(self, v, label, anchor="start"):
        y = self.py(v)
        self.o.append(f'<line x1="{self.x}" x2="{self.x+self.w}" y1="{y:.1f}" y2="{y:.1f}" stroke="{SOFT}" stroke-width="1.5" stroke-dasharray="6 4"/>')
        self.o.append(text(self.x + (4 if anchor == "start" else self.w - 4), y - 6, label, 12, SOFT, anchor))

    def key(self, x, y, color, label):
        self.o.append(f'<circle cx="{x}" cy="{y-4}" r="4.5" fill="{color}"/>' + text(x + 10, y, label, 12, INK))


def main(folder, target):
    folder = Path(folder)
    auto = [r for r in rows(folder/"windows.csv") if r["name"] == "growth-outer"]
    hand = rows(folder/"by-hand"/"windows.csv")
    a = Panel(64, 320, "Growing outer race damage", "Outer race score of every 10.65 s window", (0, 122), (0, 50),
              (0, 40, 80, 120), (0, 10, 20, 30, 40, 50), "time in the file, s", "dB")
    x0, x1 = a.px(2.05), a.px(42.05)
    a.o.append(f'<rect x="{x0:.1f}" y="{a.y}" width="{x1-x0:.1f}" height="{a.h}" fill="{SOFT}" opacity=".08"/>' + text(x0 + 6, a.y + 78, "nearly healthy", 12, SOFT))
    a.level(16, "suspect from 16 dB")
    mid = lambda r: float(r["from_s"]) + 5.3                # noqa: E731
    a.line([(mid(r), float(r["model_BPFO_db"])) for r in auto], AQUA, True)
    a.line([(mid(r), float(r["BPFO_db"])) for r in hand], BLUE, True)
    a.line([(mid(r), float(r["BPFO_db"])) for r in auto], ORANGE, True)
    for k, (c, s) in enumerate(((AQUA, "model"), (BLUE, "played by hand"), (ORANGE, "automatic, about 9 dB quieter"))):
        a.key(a.x + 10, a.y + 14 + 18*k, c, s)

    b = Panel(476, 290, "36 recordings of real bearings", "Four scores each: original file against the shaker", (0, 60), (0, 60),
              (0, 20, 40, 60), (0, 20, 40, 60), "score of the original file, dB", "score after the shaker, dB")
    b.o.append(f'<line x1="{b.px(0)}" y1="{b.py(0)}" x2="{b.px(60)}" y2="{b.py(60)}" stroke="{SOFT}" stroke-width="1.5" stroke-dasharray="6 4"/>')
    b.o.append(text(b.px(43), b.py(48.5), "no change", 12, SOFT, "end"))
    n = tipped = 0
    for r in rows(folder/"records.csv"):
        changed = set(r["original"].split("+")) ^ set(r["got"].split("+"))
        for p in ("BPFO", "BPFI", "BSF", "FTF"):
            if r[f"original_{p}_db"] and r[f"{p}_db"]:
                u, v = float(r[f"original_{p}_db"]), float(r[f"{p}_db"])
                hit = p in changed
                n, tipped = n + 1, tipped + hit
                b.dot(max(0, u), max(0, v), ORANGE if hit else BLUE, f"{r['set']} {r['name']}, {p}: {u:.1f} to {v:.1f} dB")
    b.key(b.x + 10, b.y + 14, BLUE, "same verdict")
    b.key(b.x + 10, b.y + 32, ORANGE, f"tipped at the 16 dB limit ({tipped} of {n})")

    c = Panel(862, 316, "What the set-up passes on", "Table over drive, 1 = 0 dB, mean of three runs", (50, 4500), (-20, 5),
              (100, 300, 1000, 3000), (-20, -15, -10, -5, 0, 5), "frequency, Hz", "dB", log=True)
    x0, x1 = c.px(2000), c.px(4000)
    c.o.append(f'<rect x="{x0:.1f}" y="{c.y}" width="{x1-x0:.1f}" height="{c.h}" fill="{SOFT}" opacity=".08"/>' + text(x0 + 4, c.y + 16, "2–4 kHz", 12, SOFT))
    for name, color in (("response-mean", BLUE), ("response-tracked-mean", ORANGE)):
        r = [(float(q["hz"]), 20*math.log10(float(q["magnitude"]))) for q in rows(folder/f"{name}.csv")]
        c.line([(f, max(-20, v)) for f, v in r if f >= 50], color)
    c.key(c.x + 10, c.y + c.h - 30, BLUE, "one clock for 30 s")
    c.key(c.x + 10, c.y + c.h - 12, ORANGE, "clock drift removed")

    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Segoe UI, Helvetica Neue, Arial, sans-serif" role="img">'
           "<title>Shaker results of 2026-12-22: growing damage, real recordings and frequency response</title>"
           f'<rect width="{W}" height="{H}" fill="#fff"/>' + "".join(a.o + b.o + c.o) + "</svg>\n")
    Path(target).write_text(svg, "utf-8", newline="\n")
    print(n, "scores,", tipped, "tipped")


main(*sys.argv[1:3])
