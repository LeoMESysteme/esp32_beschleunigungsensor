"""Write the figures of docs/firmware/order-analysis-explained.md as SVG.

Plain Python, no plotting library. Run from any folder:

    python figures.py
        Nine figures from the CSV files and examples/*.json of this folder.

    python figures.py --simulate --background <stage3-quiet60-20261204.xyz>
        Also the two figures that run signals.py and analysis.py, which need
        NumPy and SciPy: spectrum-patterns.svg and review-ball-2x.svg. They
        rebuild cases of study.signatures with its held-out seeds 500 to 519.
        The background defaults to ORDER_QUIET_XYZ. Without one the signal has
        white noise only, the figure says so, and the numbers differ from
        signatures.csv.

The SVG files go to docs/firmware/figures/order-analysis/.
"""
import argparse
import csv
import json
import math
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[2] / "docs" / "firmware" / "figures" / "order-analysis"

INK, INK2, GRID, AXIS, PLANE = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#f6f6f6"
FONT = "system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
KEYS = ("BPFO", "BPFI", "BSF", "FTF")
COLOUR = dict(BPFO="#257de0", BPFI="#f47230", BSF="#00b894", FTF="#6a4ce2")
NAME = dict(BPFO="Outer race", BPFI="Inner race", BSF="Rolling element", FTF="Cage")
HEALTHY = "#8a8a8a"
# Ordinal blue steps for ordered categories (window lengths), light to dark.
ORDINAL = ("#84b9f3", "#519ced", "#2370cd", "#0e3d7e")
SUSPECT_DB, EVIDENCE_DB = 16, 10   # analysis.SUSPECT_DB and EVIDENCE_DB
WINDOW = 10.6496                   # study.WINDOW


# ---------------------------------------------------------------- SVG basics

def num(v):
    text = f"{v:.1f}"
    return text[:-2] if text.endswith(".0") else text


def seconds(w):
    """Window length as text: 10.6496 s is the 10.65 s cycle window."""
    w = float(w)
    return "10.65" if abs(w - WINDOW) < 1e-6 else num(w)


def esc(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def attrs(**values):
    return "".join(f' {k.rstrip("_").replace("_", "-")}="{v}"'
                   for k, v in values.items() if v is not None)


def mix(a, b, t):
    """Blend two hex colours: t = 0 gives a, t = 1 gives b."""
    ca = [int(a[i:i+2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i+2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y-x)*t):02x}" for x, y in zip(ca, cb))


class Svg:
    def __init__(self, width, height, title, desc):
        self.width, self.height, self.title, self.desc = width, height, title, desc
        self.body = []

    def line(self, x1, y1, x2, y2, stroke=AXIS, width=1, dash=None, opacity=None, cap=None):
        self.body.append(f"<line{attrs(x1=num(x1), y1=num(y1), x2=num(x2), y2=num(y2), stroke=stroke, stroke_width=width, stroke_dasharray=dash, stroke_opacity=opacity, stroke_linecap=cap)}/>")

    def rect(self, x, y, w, h, fill, rx=None, stroke=None, opacity=None):
        self.body.append(f"<rect{attrs(x=num(x), y=num(y), width=num(w), height=num(h), rx=rx, fill=fill, fill_opacity=opacity, stroke=stroke)}/>")

    def circle(self, cx, cy, r, fill, stroke="#ffffff", width=1.5):
        self.body.append(f"<circle{attrs(cx=num(cx), cy=num(cy), r=r, fill=fill, stroke=stroke, stroke_width=width)}/>")

    def polyline(self, points, stroke, width=2, opacity=None):
        path = " ".join(f"{num(x)},{num(y)}" for x, y in points)
        self.body.append(f"<polyline{attrs(points=path, fill='none', stroke=stroke, stroke_width=width, stroke_opacity=opacity, stroke_linejoin='round', stroke_linecap='round')}/>")

    def polygon(self, points, fill):
        path = " ".join(f"{num(x)},{num(y)}" for x, y in points)
        self.body.append(f"<polygon{attrs(points=path, fill=fill)}/>")

    def text(self, x, y, content, size=12, fill=INK2, anchor=None, weight=None, rotate=None):
        transform = f"rotate({rotate} {num(x)} {num(y)})" if rotate else None
        self.body.append(f"<text{attrs(x=num(x), y=num(y), font_size=size, fill=fill, text_anchor=anchor, font_weight=weight, transform=transform)}>{esc(content)}</text>")

    def arrow(self, points, stroke="#9a9a9a"):
        self.polyline(points, stroke, 1.5)
        (x0, y0), (x1, y1) = points[-2], points[-1]
        a = math.atan2(y1-y0, x1-x0)
        tip = [(x1, y1), (x1-8*math.cos(a-.4), y1-8*math.sin(a-.4)),
               (x1-8*math.cos(a+.4), y1-8*math.sin(a+.4))]
        self.polygon(tip, stroke)

    def save(self, name):
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" '
                f'viewBox="0 0 {self.width} {self.height}" role="img" aria-labelledby="title desc" '
                f'font-family="{FONT}">\n<title id="title">{esc(self.title)}</title>\n'
                f'<desc id="desc">{esc(self.desc)}</desc>\n'
                f'<rect width="{self.width}" height="{self.height}" fill="#ffffff"/>\n')
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT/name).write_text(head + "\n".join(self.body) + "\n</svg>\n", encoding="utf-8",
                              newline="\n")
        print("wrote", (OUT/name).relative_to(HERE.parents[2]).as_posix())


class Scale:
    def __init__(self, d0, d1, r0, r1, log=False):
        self.d0, self.d1, self.r0, self.r1, self.log = d0, d1, r0, r1, log

    def __call__(self, v):
        f = math.log10 if self.log else (lambda u: u)
        return self.r0 + (f(v)-f(self.d0))/(f(self.d1)-f(self.d0))*(self.r1-self.r0)


def frame(svg, x, y, xticks, yticks, xfmt=num, yfmt=num, xlabel="", ylabel="", ylabel_dx=46,
          xgrid=False):
    """Hairline grid, baseline, tick labels and axis titles of one plot area."""
    left, right = sorted((x.r0, x.r1))
    top, bottom = sorted((y.r0, y.r1))
    for t in yticks:
        svg.line(left, y(t), right, y(t), GRID)
        svg.text(left-6, y(t)+4, yfmt(t), anchor="end")
    for t in xticks:
        if xgrid:
            svg.line(x(t), top, x(t), bottom, GRID)
        svg.line(x(t), bottom, x(t), bottom+4, AXIS)
        svg.text(x(t), bottom+17, xfmt(t), anchor="middle")
    svg.line(left, bottom, right, bottom, AXIS)
    if xlabel:
        svg.text((left+right)/2, bottom+35, xlabel, anchor="middle")
    if ylabel:
        svg.text(left-ylabel_dx, (top+bottom)/2, ylabel, anchor="middle", rotate=-90)


def legend(svg, x, y, items, marker="line"):
    """Items (label, colour) in one row. Returns the end x."""
    for label, colour in items:
        if marker == "line":
            svg.line(x, y-4, x+18, y-4, colour, 2.5, cap="round")
            x += 24
        else:
            svg.rect(x, y-10, 12, 12, colour, rx=2)
            x += 18
        svg.text(x, y, label, fill=INK)
        x += 6.4*len(label) + 18
    return x


# ---------------------------------------------------------------- data

def rows(name):
    with open(HERE/name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def example(name):
    return json.loads((HERE/"examples"/f"{name}.json").read_text(encoding="utf-8"))


def nominal():
    """Orders of the default geometry, from an example file."""
    return {k: c["order"] for k, c in example("healthy")["components"].items()}


def tolerance(order, rev):
    """Half width of the window the score searches (contract.md, Contrast)."""
    return max(.025*order, .65/rev)


def scored_orders():
    o = nominal()
    return [("FTF", o["FTF"]), ("BSF", o["BSF"]), ("BSF", 2*o["BSF"]), ("BPFO", o["BPFO"]),
            ("BPFI", o["BPFI"])]


def bands(svg, x, y, rev, x_max):
    top, bottom = sorted((y.r0, y.r1))
    for key, order in scored_orders():
        if order < x_max:
            half = tolerance(order, rev)
            left, right = x(order-half), x(order+half)
            svg.rect(left, top, max(2, right-left), bottom-top, COLOUR[key], opacity=.16)


def band_key(svg, x, y_text, rev):
    """Label the score windows once, above the first panel."""
    labels = dict(zip([o for _, o in scored_orders()], ("FTF", "BSF", "2×BSF", "BPFO", "BPFI")))
    for (key, order), label in zip(scored_orders(), labels.values()):
        svg.rect(x(order)-1, y_text+4, 2, 6, COLOUR[key])
        svg.text(x(order), y_text, label, size=11, anchor="middle", fill=INK)


def spectrum_points(env, rev, x, y, x_max, floor):
    """Largest line per pixel column, so narrow lines survive the decimation."""
    columns = {}
    for i, a in enumerate(env):
        order = i/rev
        if i == 0 or order > x_max:
            continue
        px = round(x(order))
        columns[px] = max(columns.get(px, 0), a*1000)
    return [(px, y(max(v, floor))) for px, v in sorted(columns.items())]


def peak_near(env, rev, centre, half):
    best = max((i for i in range(len(env)) if abs(i/rev-centre) <= half), key=lambda i: env[i])
    return best/rev, env[best]*1000


# ---------------------------------------------------------------- figures

def pipeline():
    svg = Svg(780, 300, "Processing steps of one window",
              "Speed pulses become a shaft angle. The acceleration becomes an envelope, is "
              "resampled at equal angle steps and turned into an order spectrum, which is "
              "scored at the four bearing orders and checked against the pattern rules.")
    w, h, gap, left = 166, 50, 30, 20

    def box(col, row, title, detail, accent=None):
        x0, y0 = left + col*(w+gap), 24 + row*92
        svg.rect(x0, y0, w, h, PLANE, rx=6, stroke="#d6d6d6")
        if accent:
            svg.rect(x0, y0, 4, h, accent, rx=2)
        svg.text(x0+12, y0+20, title, size=12.5, fill=INK, weight=600)
        svg.text(x0+12, y0+38, detail, size=11)
        return x0, y0

    box(0, 0, "Speed pulses", "track A, 1 to 12 per turn", "#9a9a9a")
    box(1, 0, "Pulse check", "repair single gaps")
    box(2, 0, "Shaft angle", "turns over time")
    box(0, 1, "Acceleration", "one axis, 10 kHz", "#9a9a9a")
    box(1, 1, "Envelope", "band-pass 2–4 kHz, magnitude")
    box(2, 1, "Low-pass", "32 orders, at most 2 kHz")
    box(3, 1, "Angle resampling", "128 points per turn")
    box(0, 2, "Order spectrum", "Hann window and FFT")
    box(1, 2, "Score", "line against local floor")
    box(2, 2, "Pattern rules", "comb, sideband, modulation")
    box(3, 2, "Result bearing/1", "suspect, confidence, score", "#9a9a9a")
    for row in (0, 1, 2):
        for col in range(2 if row == 0 else 3):
            x0 = left + col*(w+gap) + w
            yy = 24 + row*92 + h/2
            svg.arrow([(x0+2, yy), (x0+gap-3, yy)])
    # Shaft angle feeds the resampler; the resampler feeds the spectrum.
    xa = left + 2*(w+gap) + w
    svg.arrow([(xa+2, 24+h/2), (left+3*(w+gap)+w/2, 24+h/2), (left+3*(w+gap)+w/2, 24+92-3)])
    xr = left + 3*(w+gap) + w/2
    svg.arrow([(xr, 24+92+h+2), (xr, 24+92+h+20), (left+w/2, 24+92+h+20),
               (left+w/2, 24+184-3)])
    svg.text(20, 290, "Gray accent: input or output. Parameters are those of the Python "
             "prototype (analysis.py).", size=11)
    svg.save("pipeline.svg")


def order_map():
    o = nominal()
    svg = Svg(760, 372, "Fault orders of the default bearing geometry",
              "Lines that each fault produces between order 0 and 12: fault orders, harmonics "
              "and sidebands, with the score windows as gray bands.")
    left, right, top, pitch = 200, 740, 70, 60
    x = Scale(0, 12, left, right)
    svg.text(20, 24, "Where each fault puts its lines (default geometry: 9 balls, 8 mm, "
             "pitch 40 mm, 0°)", size=14, fill=INK, weight=600)
    svg.text(20, 44, "Order = events per shaft revolution. At 1500 rpm, order 1 is 25 Hz.")
    bottom = top + 4*pitch
    for _, order in scored_orders():
        half = tolerance(order, 266)
        svg.rect(x(order-half), top-6, max(2, x(order+half)-x(order-half)), bottom-top+6,
                 "#000000", opacity=.07)
    tracks = [
        ("BPFO", "fixed ring: every ball rolls over it",
         [(o["BPFO"], "main", num(o["BPFO"])), (2*o["BPFO"], "harm", "2×"),
          (3*o["BPFO"], "harm", "3×")]),
        ("BPFI", "turning ring; load zone adds ±1, ±2",
         [(o["BPFI"], "main", num(o["BPFI"])), (2*o["BPFI"], "harm", "2×")]
         + [(o["BPFI"]+n, "side", f"{n:+d}".replace("-", "−")) for n in (-2, -1, 1, 2)]),
        ("BSF", "spin; a spall hits both races: 2×",
         [(o["BSF"], "main", num(o["BSF"])), (2*o["BSF"], "main", "2× " + num(2*o["BSF"])),
          (3*o["BSF"], "harm", "3×"), (4*o["BSF"], "harm", "4×")]
         + [(2*o["BSF"]+s*o["FTF"], "side", None) for s in (-1, 1)]),
        ("FTF", "cage: one turn of the ball set",
         [(o["FTF"], "main", num(o["FTF"]))]
         + [(k*o["FTF"], "harm", {6: "6× = BSF", 9: "9× = BPFO"}.get(k))
            for k in range(2, int(12/o["FTF"]+1e-9)+1)]),
    ]
    size = dict(main=30, harm=17, side=10)
    for i, (key, plain, marks) in enumerate(tracks):
        base = top + (i+1)*pitch - 12
        svg.line(left, base, right, base, GRID)
        svg.text(20, base-18, f"{NAME[key]} ({key})", size=13, fill=INK, weight=600)
        svg.text(20, base-2, plain, size=11)
        for value, kind, label in marks:
            if value > 12:
                continue
            svg.line(x(value), base, x(value), base-size[kind], COLOUR[key],
                     3 if kind == "main" else 2, opacity=1 if kind != "side" else .7, cap="round")
            if label:
                lift = 14 if label.startswith("9×") else 0
                svg.text(x(value), base-size[kind]-5-lift, label, size=11, anchor="middle",
                         fill=INK if kind == "main" else INK2)
    for t in range(13):
        svg.text(x(t), bottom+16, str(t), anchor="middle")
    svg.text((left+right)/2, bottom+36, "Order (events per shaft revolution)", anchor="middle")
    svg.text(20, 364, "Tall mark: fault order. Medium: harmonic. Short: sideband. Gray bands: "
             "the ±2.5 % windows the score searches (rolling element at 1× and 2×).", size=11)
    svg.save("order-map.svg")


def spectrum_examples():
    cases = [("healthy", "No fault", HEALTHY),
             ("BPFO", "Outer race fault, impacts of 0.12 g", COLOUR["BPFO"]),
             ("FTF", "Cage fault, impacts of 0.12 g", COLOUR["FTF"])]
    panel, gap, top = 132, 74, 124
    svg = Svg(760, top + 3*panel + 2*gap + 60, "Envelope order spectra: healthy, outer race and cage",
              "Three envelope order spectra from the example files on a log scale. The outer "
              "race fault shows lines at 3.6, 7.2 and 10.8 orders. The cage fault shows a comb "
              "every 0.4 orders whose 6th and 9th lines fall on the rolling element and outer "
              "race orders.")
    left, right = 74, 740
    x = Scale(0, 12, left, right)
    svg.text(20, 24, "Envelope order spectrum of one window, healthy and with a fault",
             size=14, fill=INK, weight=600)
    svg.text(20, 44, "Example files: 2 s, 1200 to 1800 rpm, 12 pulses per turn, white noise "
             "only. Coloured bands: score windows.")
    first = example("healthy")["spectrum"]
    rev = round(1/first["step"])
    band_key(svg, x, 68, rev)
    for i, (name, title, colour) in enumerate(cases):
        d = example(name)
        env, comps = d["spectrum"]["envelope_g"], d["components"]
        y0 = top + i*(panel+gap)
        y = Scale(.01, 30, y0+panel, y0, log=True)
        bands(svg, x, y, rev, 12)
        frame(svg, x, y, range(13) if i == 2 else [], [.01, .1, 1, 10],
              yfmt=lambda v: f"{v:g}", ylabel="Amplitude (mg)" if i == 1 else "",
              xlabel="Order (multiples of shaft speed)" if i == 2 else "")
        svg.polyline(spectrum_points(env, rev, x, y, 12, .01), colour, 1.3)
        svg.text(left, y0-26, title, size=13, fill=INK, weight=600)
        suspects = [k for k in KEYS if comps[k]["suspect"]]
        if suspects:
            k = suspects[0]
            note = (f"Suspect: {NAME[k].lower()}, {comps[k]['score_db']:.1f} dB, "
                    f"confidence {comps[k]['confidence']:.2f}.")
            owned = [f"{j} {comps[j]['score_db']:.1f} dB" for j in KEYS
                     if not comps[j]["suspect"] and comps[j]["score_db"] >= SUSPECT_DB]
            if owned:
                note += " " + " and ".join(owned) + " are lines of its comb, not suspects."
        else:
            k = max(KEYS, key=lambda j: comps[j]["score_db"])
            note = f"No suspect. Highest score {comps[k]['score_db']:.1f} dB ({k})."
        svg.text(left, y0-9, note)
        if name != "healthy":
            fault = nominal()[name]
            marks = [(m*fault, f"{m}×") for m in (1, 2, 3)] if name == "BPFO" else \
                [(fault, "1×"), (6*fault, "6×"), (9*fault, "9×")]
            for centre, label in marks:
                at, amp = peak_near(env, rev, centre, .08)
                svg.text(x(at), y(amp)-6, label, size=11, anchor="middle", fill=INK)
    svg.save("spectrum-examples.svg")


def resolution():
    data = rows("resolution.csv")
    windows = ["1", "2", "5", "10.6496"]
    ramps = ["0", "30", "150", "900"]
    svg = Svg(760, 330, "Line height and width with and without angle resampling",
              "Outer race line of 0.3 g at 1500 rpm on average. At a fixed assumed speed the "
              "line loses height and widens as the speed changes within the window. With "
              "angle resampling it stays 1.6 spectrum steps wide.")
    svg.text(20, 24, "Why the speed pulses matter: a speed ramp smears a line unless the "
             "signal is resampled by angle", size=14, fill=INK, weight=600)
    svg.text(20, 44, "Clean outer race line (0.3 g, no background), 1500 rpm mean. "
             "Source: resolution.csv.")
    cats = Scale(0, 3, 0, 1)

    def xs(left, right):
        return lambda i: left + 14 + cats(i)*(right-left-28)

    # Left: height at fixed speed relative to the resampled line of the same row.
    left, right, top, bottom = 76, 350, 84, 270
    x = xs(left, right)
    y = Scale(0, 100, bottom, top)
    for t in (0, 25, 50, 75, 100):
        svg.line(left, y(t), right, y(t), GRID)
        svg.text(left-6, y(t)+4, f"{t}", anchor="end")
    svg.line(left, bottom, right, bottom, AXIS)
    for i, r in enumerate(ramps):
        svg.text(x(i), bottom+17, f"{int(r)/15:g} %", anchor="middle")
    svg.text((left+right)/2, bottom+36, "Speed change within the window", anchor="middle")
    svg.text(left-44, (top+bottom)/2, "Line height (% of resampled)", anchor="middle", rotate=-90)
    svg.text(left, top-14, "Height at a fixed assumed speed", size=12.5, fill=INK, weight=600)
    for w, colour in zip(windows, ORDINAL):
        pts = []
        for i, r in enumerate(ramps):
            row = next(d for d in data if d["seconds"] == w and d["ramp_rpm"] == r)
            pts.append((x(i), y(100*float(row["fixed_peak_g"])/float(row["peak_g"]))))
        svg.polyline(pts, colour, 2)
        for p in pts:
            svg.circle(*p, 4, colour)
    ends = []
    for w in windows:
        row = next(d for d in data if d["seconds"] == w and d["ramp_rpm"] == "900")
        ends.append([y(100*float(row["fixed_peak_g"])/float(row["peak_g"])), w])
    ends.sort()
    for i in range(1, len(ends)):   # keep end labels 12 px apart
        ends[i][0] = max(ends[i][0], ends[i-1][0] + 12)
    for yy, w in ends:
        svg.text(x(3)+8, yy+4, f"{seconds(w)} s", size=11, fill=INK)

    # Right: width in spectrum steps, log scale.
    left, right = 450, 724
    x = xs(left, right)
    y = Scale(.5, 300, bottom, top, log=True)
    for t in (1, 3, 10, 30, 100, 300):
        svg.line(left, y(t), right, y(t), GRID)
        svg.text(left-6, y(t)+4, f"{t}", anchor="end")
    svg.line(left, bottom, right, bottom, AXIS)
    for i, r in enumerate(ramps):
        svg.text(x(i), bottom+17, f"{int(r)/15:g} %", anchor="middle")
    svg.text((left+right)/2, bottom+36, "Speed change within the window", anchor="middle")
    svg.text(left-40, (top+bottom)/2, "Line width (spectrum steps)", anchor="middle", rotate=-90)
    svg.text(left, top-14, "Half-power width", size=12.5, fill=INK, weight=600)
    for w, colour in zip(windows, ORDINAL):
        fixed, resampled = [], []
        for i, r in enumerate(ramps):
            row = next(d for d in data if d["seconds"] == w and d["ramp_rpm"] == r)
            fixed.append((x(i), y(float(row["fixed_width_order"])/float(row["fixed_step_order"]))))
            resampled.append((x(i), y(float(row["width_order"])/float(row["step_order"]))))
        svg.polyline(resampled, HEALTHY, 1.5)
        svg.polyline(fixed, colour, 2)
        for p in fixed:
            svg.circle(*p, 4, colour)
    svg.text(x(0), y(1.6)+16, "with pulses: 1.6 steps in every window", size=11, fill=INK)
    end = legend(svg, 76, 318, [(f"{seconds(w)} s", c) for w, c in zip(windows, ORDINAL)])
    svg.text(end-8, 318, "at a fixed assumed speed", fill=INK)
    legend(svg, end+170, 318, [("with pulses", HEALTHY)])
    svg.save("resolution.svg")


def detection_matrix():
    data = [r for r in rows("trials.csv") if r["ramp_rpm"] == "900"]
    windows = ["1", "2", "5", "10.6496"]
    amps = ["0.01", "0.02", "0.04", "0.08"]
    cell_w, cell_h, group_gap, left, top = 38, 34, 22, 168, 96
    width = left + 4*(4*cell_w + group_gap) + 10
    svg = Svg(width, top + 4*cell_h + 76, "Detection against window length and impact size",
              "Share of valid windows in which the right component was a suspect, per "
              "component, window length and impact peak, with a speed ramp of 900 rpm.")
    svg.text(20, 24, "Detection: windows with a suspect on the right component", size=14,
             fill=INK, weight=600)
    svg.text(20, 44, "Even impact train, ramp 1050 to 1950 rpm, bench noise background. "
             "Source: trials.csv, ramp_rpm 900.")
    for g, w in enumerate(windows):
        gx = left + g*(4*cell_w + group_gap)
        svg.text(gx + 2*cell_w, top-30, f"{seconds(w)} s window", size=12.5, fill=INK,
                 anchor="middle", weight=600)
        for a_i, a in enumerate(amps):
            svg.text(gx + a_i*cell_w + cell_w/2, top-10, a, size=11, anchor="middle")
            row = next(r for r in data if r["seconds"] == w and r["amplitude_g"] == a)
            valid = int(row["valid"])//4
            for k_i, key in enumerate(KEYS):
                hits = int(row[f"hit_{dict(BPFO='outer', BPFI='inner', BSF='ball', FTF='cage')[key]}"])
                share = hits/valid
                fill = "#f1f1f1" if hits == 0 else mix("#ffffff", "#1757ac", .14 + .86*share)
                cx, cy = gx + a_i*cell_w, top + k_i*cell_h
                svg.rect(cx+1, cy+1, cell_w-2, cell_h-2, fill, rx=3)
                svg.text(cx + cell_w/2, cy + cell_h/2 + 4, f"{hits}", size=11.5, anchor="middle",
                         fill="#ffffff" if share > .5 else INK)
    for k_i, key in enumerate(KEYS):
        cy = top + k_i*cell_h + cell_h/2 + 4
        svg.rect(20, cy-10, 4, 12, COLOUR[key], rx=1)
        svg.text(30, cy, f"{NAME[key]} ({key})", fill=INK)
    yb = top + 4*cell_h
    svg.text(left, yb+20, "Column heads: impact peak in g. Cell: windows with the right suspect, "
             "out of 20 valid (17 at 10.65 s).", size=11)
    svg.text(left, yb+36, "Darker = larger share. No suspect in any healthy window; one fault "
             "window of 2,464 had an extra component (10.65 s, 0.04 g).", size=11)
    svg.save("detection-matrix.svg")


def scores_vs_amplitude():
    trials, healthy = rows("trials.csv"), rows("healthy.csv")
    amps = [.01, .02, .04, .08]
    svg = Svg(760, 400, "Median score against impact size",
              "Median component score of valid windows for 5 s and 10.65 s windows, against "
              "the suspect threshold of 16 dB and the range of healthy windows.")
    svg.text(20, 24, "Score against impact size, compared with the threshold and healthy "
             "windows", size=14, fill=INK, weight=600)
    svg.text(20, 44, "Median score of the right component over the valid windows, ramp "
             "1050 to 1950 rpm. Sources: trials.csv, healthy.csv.")
    col = dict(BPFO="outer", BPFI="inner", BSF="ball", FTF="cage")
    panels = [("5", 78, 352), ("10.6496", 452, 726)]
    for w, left, right in panels:
        top, bottom = 90, 312
        x = Scale(math.log2(.01), math.log2(.08), left+16, right-64)
        y = Scale(0, 45, bottom, top)
        h = next(r for r in healthy if r["seconds"] == w)
        svg.rect(left, y(float(h["max_db"])), right-left, y(float(h["median_db"]))
                 - y(float(h["max_db"])), "#000000", opacity=.07)
        for t in range(0, 46, 10):
            svg.line(left, y(t), right, y(t), GRID)
            svg.text(left-6, y(t)+4, str(t), anchor="end")
        svg.line(left, bottom, right, bottom, AXIS)
        svg.line(left, y(SUSPECT_DB), right, y(SUSPECT_DB), INK, 1.2, dash="5 4")
        svg.text(right, y(SUSPECT_DB)+14, "suspect from 16 dB", size=11, fill=INK, anchor="end")
        for a in amps:
            svg.text(x(math.log2(a)), bottom+17, f"{a:g}", anchor="middle")
        svg.text((left+right-48)/2, bottom+36, "Impact peak (g)", anchor="middle")
        svg.text(left-40, (top+bottom)/2, "Score (dB)", anchor="middle", rotate=-90)
        svg.text(left, top-16, f"{seconds(w)} s window", size=12.5, fill=INK, weight=600)
        ends = []
        for key in KEYS:
            pts = []
            for a in amps:
                row = next(r for r in trials if r["seconds"] == w and r["ramp_rpm"] == "900"
                           and float(r["amplitude_g"]) == a)
                pts.append((x(math.log2(a)), y(float(row[f"db_{col[key]}"]))))
            svg.polyline(pts, COLOUR[key], 2)
            for p in pts:
                svg.circle(*p, 4, COLOUR[key])
            ends.append([pts[-1][1], key])
        ends.sort()
        for i in range(1, len(ends)):   # keep end labels 13 px apart
            ends[i][0] = max(ends[i][0], ends[i-1][0] + 13)
        for yy, key in ends:
            svg.text(x(math.log2(.08))+9, yy+4, key, size=11, fill=INK)
    legend(svg, 78, 364, [(f"{NAME[k]} ({k})", COLOUR[k]) for k in KEYS])
    svg.rect(78, 376, 18, 12, "#000000", opacity=.07)
    svg.text(102, 386, "healthy windows of the same length, median to maximum (healthy.csv)",
             fill=INK)
    svg.save("scores-vs-amplitude.svg")


def healthy_scores():
    data = rows("healthy.csv")
    svg = Svg(760, 300, "Largest score of healthy windows against the threshold",
              "Median, 99th percentile and maximum of the largest component score per healthy "
              "window for 1 s, 5 s and 10.65 s windows. All stay below the threshold of 16 dB.")
    svg.text(20, 24, "No fault: the largest of the four scores in each window", size=14,
             fill=INK, weight=600)
    svg.text(20, 44, "500 windows per length, fresh seeds, ramp 1050 to 1950 rpm, bench noise. "
             "Only these quantiles are stored. Source: healthy.csv.")
    left, right, top = 120, 600, 78
    x = Scale(0, 20, left, right)
    pitch = 46
    bottom = top + 3*pitch
    for t in range(0, 21, 2):
        svg.line(x(t), top-8, x(t), bottom, GRID)
        svg.text(x(t), bottom+17, str(t), anchor="middle")
    svg.line(left, bottom, right, bottom, AXIS)
    svg.text((left+right)/2, bottom+36, "Largest component score in the window (dB)",
             anchor="middle")
    svg.line(x(SUSPECT_DB), top-14, x(SUSPECT_DB), bottom, INK, 1.2, dash="5 4")
    svg.text(x(SUSPECT_DB)+4, top-16, "suspect from 16 dB", size=11, fill=INK)
    svg.line(x(EVIDENCE_DB), top-14, x(EVIDENCE_DB), bottom, INK2, 1, dash="2 3")
    svg.text(x(EVIDENCE_DB)-4, top-16, "confidence starts at 10 dB", size=11, anchor="end")
    for i, r in enumerate(data):
        yy = top + i*pitch + pitch/2
        med, p99, mx = float(r["median_db"]), float(r["p99_db"]), float(r["max_db"])
        svg.text(20, yy+4, f"{seconds(r['seconds'])} s window", fill=INK)
        svg.line(x(med), yy, x(mx), yy, HEALTHY, 2)
        svg.circle(x(med), yy, 5, "#ffffff", HEALTHY, 2)
        svg.circle(x(p99), yy, 3.5, HEALTHY)
        svg.circle(x(mx), yy, 5, INK)
        svg.text(x(mx)+9, yy+4, f"max {mx:g}", size=11, fill=INK)
        svg.text(610, yy+4, f"≥ 16 dB: {r['over_16_db']} of {r['valid']}", size=11, fill=INK)
        svg.text(610, yy+18, f"≥ 12 dB: {r['over_12_db']}", size=11)
    row = data[-1]
    yy = top + 2*pitch + pitch/2 + 12
    svg.line(x(float(row["max_db"])), yy, x(SUSPECT_DB), yy, INK, 1)
    for end in (float(row["max_db"]), SUSPECT_DB):
        svg.line(x(end), yy-3, x(end), yy+3, INK, 1)
    svg.text(x(SUSPECT_DB)+5, yy+4, f"margin {SUSPECT_DB-float(row['max_db']):.1f} dB",
             size=11, fill=INK)
    legend_y = bottom + 58
    svg.circle(left+6, legend_y-4, 5, "#ffffff", HEALTHY, 2)
    svg.text(left+16, legend_y, "median", size=11)
    svg.circle(left+76, legend_y-4, 3.5, HEALTHY)
    svg.text(left+84, legend_y, "99 %", size=11)
    svg.circle(left+130, legend_y-4, 5, INK)
    svg.text(left+140, legend_y, "maximum. The windows reuse one 60 s recording and are not "
             "independent.", size=11)
    svg.save("healthy-scores.svg")


def confusion():
    sig = [r for r in rows("signatures.csv") if r["seeds"] == "held_out"]
    geo = rows("geometries.csv")
    healthy = next(r for r in rows("healthy.csv") if r["seconds"] == "10.6496")
    col = dict(BPFO="suspect_outer", BPFI="suspect_inner", BSF="suspect_ball", FTF="suspect_cage")

    def tally(selected, expected):
        n = sum(int(r["valid"]) for r in selected)
        flags = {k: sum(int(r[col[k]]) for r in selected) for k in KEYS}
        if not expected:
            missed = None
        elif "missed" in (selected[0] if selected else {}):
            missed = sum(int(r["missed"]) for r in selected)
        else:   # signatures.csv: one expected component per row
            missed = sum(int(r["valid"]) - int(r[col[expected]]) for r in selected)
        return n, flags, missed

    def single(r):
        return " " not in r["expected"]

    default = [
        ("Outer race", "BPFO", tally([r for r in sig if r["expected"] == "BPFO"], "BPFO")),
        ("Outer race, shaft-modulated*", "BPFO",
         tally([r for r in geo if r["group"] == "outer at shaft order" and r["geometry"] == "default"], "BPFO")),
        ("Inner race", "BPFI", tally([r for r in sig if r["expected"] == "BPFI"], "BPFI")),
        ("Rolling element", "BSF", tally([r for r in sig if r["expected"] == "BSF"], "BSF")),
        ("Cage", "FTF", tally([r for r in sig if r["expected"] == "FTF"], "FTF")),
        ("No fault, bench noise", "", (int(healthy["valid"]), {k: 0 for k in KEYS}, None)),
        ("No fault, shaft lines*", "",
         tally([r for r in geo if r["group"] == "healthy" and r["geometry"] == "default"], "")),
    ]
    others = [r for r in geo if r["geometry"] != "default"]
    other = [
        ("Outer race", "BPFO", tally([r for r in others if r["group"] == "geometry" and r["expected"] == "BPFO"], "BPFO")),
        ("Outer race, shaft-modulated", "BPFO",
         tally([r for r in others if r["group"] == "outer at shaft order"], "BPFO")),
        ("Inner race", "BPFI", tally([r for r in others if r["group"] == "geometry" and r["expected"] == "BPFI"], "BPFI")),
        ("Rolling element", "BSF", tally([r for r in others if r["group"] == "geometry" and r["expected"] == "BSF"], "BSF")),
        ("Cage", "FTF", tally([r for r in others if r["group"] == "geometry" and r["expected"] == "FTF"], "FTF")),
        ("No fault, bench noise", "", None),
        ("No fault, shaft lines", "", tally([r for r in others if r["group"] == "healthy"], "")),
    ]
    assert all(single(r) for r in sig if r["expected"] in KEYS)
    cw, ch, label_w = 56, 32, 232
    head, block = 150, 7*32 + 84
    svg = Svg(760, head + block + 7*ch + 76, "Reported against true component",
              "Two matrices of windows in which each component was flagged, for each true "
              "fault: the default geometry with held-out seeds, and four other geometries.")
    svg.text(20, 24, "Reported against true component: clean on the default geometry, not "
             "on others", size=14, fill=INK, weight=600)
    svg.text(20, 44, "Cell: windows in which the column's component was a suspect, out of N "
             "valid windows. Several flags per window are possible.")
    svg.text(20, 62, "Blue: right component. Orange: wrong component. Gray: true component "
             "not flagged. 10.65 s, 1050 to 1950 rpm.")
    columns = [*KEYS, "missed"]
    x0 = 20
    for p, (title, source, table) in enumerate([
            ("Default geometry", "Rows without *: held-out seeds 500–519 (signatures.csv) and "
             "healthy.csv. Rows with *: geometries.csv, seeds 700–719.", default),
            ("Four other geometries", "geometries.csv, seeds 700–719: 6205-like, 13 balls at "
             "25°, inner = outer + 1, inner = outer + 2, pooled.", other)]):
        top = head + p*block
        svg.text(x0, top-50, title, size=13, fill=INK, weight=600)
        svg.text(x0, top-34, source, size=11)
        for c_i, c in enumerate(columns):
            cx = x0 + label_w + c_i*cw + cw/2
            svg.text(cx, top-10, c, size=11, anchor="middle", fill=INK)
            if c in COLOUR:
                svg.rect(cx-10, top-6, 20, 3, COLOUR[c])
        for r_i, (label, truth, result) in enumerate(table):
            cy = top + r_i*ch
            svg.text(x0, cy + ch/2 + 4, label, fill=INK)
            if result is None:
                svg.text(x0 + label_w + 2.5*cw, cy + ch/2 + 4, "not simulated", size=11,
                         anchor="middle")
                continue
            n, flags, missed = result
            svg.text(x0 + label_w - 8, cy + ch/2 + 4, f"N {n}", size=11, anchor="end")
            for c_i, c in enumerate(columns):
                value = missed if c == "missed" else flags[c]
                cx = x0 + label_w + c_i*cw
                if value is None:
                    svg.text(cx + cw/2, cy + ch/2 + 4, "–", size=11, anchor="middle")
                    continue
                share = value/n if n else 0
                base = "#666666" if c == "missed" else "#1757ac" if c == truth else "#c4501a"
                fill = "#f1f1f1" if value == 0 else mix("#ffffff", base, .16 + .84*share)
                svg.rect(cx+1, cy+1, cw-2, ch-2, fill, rx=3)
                svg.text(cx + cw/2, cy + ch/2 + 4, str(value), size=11.5, anchor="middle",
                         fill="#ffffff" if share > .5 else INK)
    yb = head + block + 7*ch
    svg.text(20, yb+24, "Shaft-modulated: unbalance or a zone that turns with the shaft. Shaft "
             "lines: shaft orders 1 to 6, or 1 or 2 impacts per turn.", size=11)
    svg.text(20, yb+40, "Only single-fault cases: two-fault cases have two true components. "
             "Missed: the true component was not a suspect.", size=11)
    svg.save("confusion.svg")


def speed_range():
    budget_rows = rows("budget.csv")
    assert budget_rows   # the envelope limits below follow budget.py
    orders_scored, margin = 12, 2.2           # budget.ORDERS and budget.MARGIN
    limits = [("D4 envelope, 400 Hz", 60*400/orders_scored),
              ("2.5 kHz envelope", 60*2500/margin/orders_scored),
              ("prototype, 1.8 kHz", 60*1800/orders_scored)]
    windows = [1, 2, 5, WINDOW]
    tested = {}   # window: {rpm: valid?}
    for r in rows("ppr.csv"):
        w = float(r["seconds"])
        tested.setdefault(w, {})
        tested[w][int(r["rpm"])] = tested[w].get(int(r["rpm"]), False) or int(r["valid"]) > 0
    for r in rows("trials.csv"):
        tested.setdefault(float(r["seconds"]), {})[1500] = True
    tested.setdefault(2, {})[600] = any(int(r["valid"]) for r in rows("fast_ramp.csv"))
    svg = Svg(760, 372, "Speed range per window length",
              "Lowest speed from 17 revolutions per window, highest speed from the envelope "
              "path, and the speeds tested in the study.")
    svg.text(20, 24, "Speed range: the window sets the lowest speed, the envelope path the "
             "highest", size=14, fill=INK, weight=600)
    svg.text(20, 44, "Lowest: 17 revolutions in the window (min_speed.csv). Highest: 12 orders "
             "through the envelope path (budget.py).")
    svg.text(20, 60, "Dots: speeds tested in the study (ppr.csv, trials.csv, fast_ramp.csv).")
    left, right, top, pitch = 130, 736, 100, 44
    x = Scale(50, 12000, left, right, log=True)
    bottom = top + 4*pitch
    for t in (50, 100, 200, 500, 1000, 2000, 5000, 10000):
        svg.line(x(t), top-10, x(t), bottom, GRID)
        svg.text(x(t), bottom+17, f"{t:,}", anchor="middle")
    svg.line(left, bottom, right, bottom, AXIS)
    svg.text((left+right)/2, bottom+36, "Shaft speed (rpm, log scale)", anchor="middle")
    shades = ("#1757ac", "#6aabf1", "#cce3fd")
    for i, w in enumerate(windows):
        yy = top + i*pitch + pitch/2
        low = 17/w*60
        svg.text(20, yy+4, f"{seconds(w)} s window", fill=INK)
        start = low
        for (label, high), shade in zip(limits, shades):
            svg.rect(x(start), yy-7, x(high)-x(start)-2, 14, shade, rx=3)
            start = high
        svg.text(x(low)-6, yy+4, f"{low:.0f}", size=11, anchor="end", fill=INK)
        for rpm, valid in sorted(tested.get(w, {}).items()):
            if valid:
                svg.circle(x(rpm), yy, 4, INK)
            else:
                svg.circle(x(rpm), yy, 4, "#ffffff", INK, 1.5)
    for (label, high), shade in zip(limits, shades):
        svg.text(x(high)-4, top-14, f"{high:.0f}", size=11, anchor="end", fill=INK)
    legend(svg, left, 334, [(f"to {limits[0][1]:.0f} rpm: {limits[0][0]}", shades[0]),
                            (f"to {limits[1][1]:.0f}: {limits[1][0]}", shades[1]),
                            (f"to {limits[2][1]:.0f}: {limits[2][0]}", shades[2])],
           marker="box")
    svg.circle(left+5, 358-4, 4, INK)
    svg.text(left+15, 358, "tested, windows valid", size=11)
    svg.circle(left+165, 358-4, 4, "#ffffff", INK, 1.5)
    svg.text(left+175, 358, "tested, all rejected (fewer than 16 revolutions)", size=11)
    svg.save("speed-range.svg")


# ------------------------------------------------- figures that need NumPy

def simulated(background):
    import numpy as np
    import analysis
    from signals import impacts, simulate
    import study

    o = analysis.orders(analysis.GEOMETRY)

    def window(seed, order, amplitude, **fault):
        x, p = simulate(None, WINDOW, 1050, 1950, 12, seed, jitter_us=20, missing=.003,
                        background=background, pulse_offset=study.offset(seed))
        x = x + impacts(order, WINDOW, 1050, 1950, amplitude=amplitude,
                        slip=.016*(-1)**seed, seed=seed, **fault)
        return analysis.analyse(x, p, 12)

    def owners(result):
        """The owner table of analysis.indicators(), which it does not return."""
        sp = result["spectrum"]
        rev = round(1/sp["step"])
        env = np.asarray(sp["envelope_g"])
        axis = np.arange(len(env))/rev
        found = {k: dict(order=c["order"], **analysis.contrast(env, axis, rev, c["order"]))
                 for k, c in result["components"].items()}
        ball = found["BSF"]
        once = ball["score_db"]
        twice = analysis.contrast(env, axis, rev, 2*ball["order"])
        ball["carriers"] = [(ball["at"], ball["peak"]), (twice["at"], twice["peak"])]
        if twice["score_db"] > ball["score_db"]:
            ball.update(twice)
        return analysis.explain(env, axis, rev, found), once

    return o, window, owners


def spectrum_patterns(background, label):
    o, window, owners = simulated(background)
    seed, slip = 500, 1.016
    cases = [
        ("Inner race fault in a load zone of 120°, 0.08 g", "BPFI",
         dict(order=o["BPFI"], zone=(1, 120)),
         [(o["BPFI"]*slip, "BPFI")] + [(o["BPFI"]*slip+n, f"{n:+d}".replace("-", "−"))
                                       for n in (-2, -1, 1, 2)]),
        ("Rolling element fault, hits 1 : 0.5 in a load zone of 120°, 0.08 g", "BSF",
         dict(order=2*o["BSF"], hits=(1, .5), zone=(o["FTF"], 120)),
         [(2*o["BSF"]*slip, "2×BSF"), (2*o["BSF"]*slip-o["FTF"], "−FTF"),
          (2*o["BSF"]*slip+o["FTF"], "+FTF"), (o["BSF"]*slip, "1×BSF"), (o["FTF"], "FTF")]),
        ("Rolling element fault, two equal hits per spin, 0.08 g", "BSF",
         dict(order=2*o["BSF"]), [(2*o["BSF"]*slip, "2×BSF"), (4*o["BSF"]*slip, "4×BSF")]),
    ]
    panel, gap, top = 130, 80, 124
    svg = Svg(760, top + 3*panel + 2*gap + 54, "Envelope order spectra with sidebands",
              "Three simulated faults with the lines that the sideband and modulation rules "
              "assign to the fault.")
    left, right, x_max = 74, 740, 10
    x = Scale(0, x_max, left, right)
    svg.text(20, 24, "Load zones and rolling elements: sidebands and the line at twice the "
             "spin order", size=14, fill=INK, weight=600)
    svg.text(20, 44, f"10.65 s, 1050 to 1950 rpm, 12 pulses per turn, seed {seed} "
             f"(first held-out seed), slip +1.6 %, {label}.")
    for i, (title, key, fault, marks) in enumerate(cases):
        fault = dict(fault)
        r = window(seed, fault.pop("order"), .08, **fault)
        sp, comps = r["spectrum"], r["components"]
        rev = round(1/sp["step"])
        env = sp["envelope_g"]
        own, once = owners(r)
        if i == 0:
            band_key(svg, x, 68, rev)
        y0 = top + i*(panel+gap)
        y = Scale(.03, 100, y0+panel, y0, log=True)
        bands(svg, x, y, rev, x_max)
        frame(svg, x, y, range(x_max+1) if i == 2 else [], [.1, 1, 10],
              yfmt=lambda v: f"{v:g}", ylabel="Amplitude (mg)" if i == 1 else "",
              xlabel="Order (multiples of shaft speed)" if i == 2 else "")
        svg.polyline(spectrum_points(env, rev, x, y, x_max, .03), COLOUR[key], 1.2)
        svg.text(left, y0-28, title, size=13, fill=INK, weight=600)
        suspects = [k for k in KEYS if comps[k]["suspect"]]
        note = "Suspect: " + ", ".join(f"{NAME[k].lower()} {comps[k]['score_db']:.1f} dB"
                                       for k in suspects) if suspects else "No suspect"
        if own:
            note += ". Owned lines: " + ", ".join(
                f"{k} {comps[k]['score_db']:.1f} dB → {v}" for k, v in own.items())
        if i == 2:
            note += f". Score at 1×BSF alone: {once:.1f} dB"
        svg.text(left, y0-10, note + ".")
        for centre, label in marks:
            if centre > x_max:
                continue
            at, amp = peak_near(env, rev, centre, 2/rev)
            if label == "1×BSF" or amp < .3:
                svg.text(x(centre), y(max(amp, .03))-8, label, size=11, anchor="middle",
                         fill=INK2)
            else:
                lift = 0 if label.startswith(("+", "−")) else 14
                svg.text(x(at), y(amp)-6-lift, label, size=11, anchor="middle", fill=INK)
        if i == 2:
            svg.text(x(o["BSF"]*slip), y(.3), "no line at 1×BSF", size=11, anchor="middle",
                     fill=INK)
    svg.save("spectrum-patterns.svg")


def review_ball(background, label):
    o, window, owners = simulated(background)
    svg = Svg(760, 300, "Rolling element score before and after the 2× fix",
              "For each held-out window, the score at 1×BSF alone (before the fix) and the "
              "score that takes the larger of 1× and 2× (after).")
    svg.text(20, 24, "Review finding 2: a rolling element spall is only visible at twice "
             "the spin order", size=14, fill=INK, weight=600)
    svg.text(20, 44, f"Two equal hits per spin, seeds 500–519 as in signatures.csv, {label}. "
             "One dot per valid window.")
    left, right, top, pitch = 200, 560, 80, 40
    x = Scale(0, 50, left, right)
    bottom = top + 4*pitch
    for t in range(0, 51, 10):
        svg.line(x(t), top-10, x(t), bottom, GRID)
        svg.text(x(t), bottom+17, str(t), anchor="middle")
    svg.line(left, bottom, right, bottom, AXIS)
    svg.text((left+right)/2, bottom+36, "Rolling element score (dB)", anchor="middle")
    svg.line(x(SUSPECT_DB), top-14, x(SUSPECT_DB), bottom, INK, 1.2, dash="5 4")
    svg.text(x(SUSPECT_DB)+4, top-16, "suspect from 16 dB", size=11, fill=INK)
    row = 0
    for amplitude in (.04, .08):
        before, after = [], []
        for seed in range(500, 520):
            r = window(seed, 2*o["BSF"], amplitude)
            if not r["spectrum"]:
                continue
            before.append(owners(r)[1])
            after.append(r["components"]["BSF"]["score_db"])
        for name, values, colour in (("before: 1× only", before, HEALTHY),
                                     ("after: max(1×, 2×)", after, COLOUR["BSF"])):
            yy = top + row*pitch + pitch/2
            svg.text(20, yy+4, f"{amplitude:g} g, {name}", fill=INK)
            for v in values:
                svg.circle(x(v), yy, 4, colour, "#ffffff", 1)
            hit = sum(v >= SUSPECT_DB for v in values)
            median = sorted(values)[len(values)//2] if len(values) % 2 else \
                sum(sorted(values)[len(values)//2-1:len(values)//2+1])/2
            svg.text(right+16, yy+4, f"{hit} of {len(values)} suspect, median "
                     f"{median:.1f} dB", size=11, fill=INK)
            print(f"  {amplitude} g {name}: {hit} of {len(values)}, median {median:.1f} dB")
            row += 1
    svg.text(20, 290, "Before the fix the rolling element was scored at 1×BSF only. The "
             "score function is today's (analysis.contrast).", size=11)
    svg.save("review-ball-2x.svg")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--simulate", action="store_true",
                        help="also run the analysis for two figures (NumPy, SciPy)")
    parser.add_argument("--background", type=Path, default=os.environ.get("ORDER_QUIET_XYZ"),
                        help="stage3-quiet60-20261204.xyz, default ORDER_QUIET_XYZ")
    args = parser.parse_args()
    pipeline()
    order_map()
    spectrum_examples()
    resolution()
    detection_matrix()
    scores_vs_amplitude()
    healthy_scores()
    confusion()
    speed_range()
    if args.simulate:
        os.chdir(HERE)
        import sys
        sys.path.insert(0, str(HERE))
        background, label = None, "white noise only, no bench recording"
        if args.background:
            from inputs import load
            background, label = load(Path(args.background)), "bench noise background"
        spectrum_patterns(background, label)
        review_ball(background, label)


if __name__ == "__main__":
    main()
