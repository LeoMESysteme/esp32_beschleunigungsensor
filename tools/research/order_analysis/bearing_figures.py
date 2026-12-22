"""Write the own figures of docs/bearing-diagnosis.md as SVG.

No plotting library. envelope-chain.svg needs NumPy and SciPy, because it runs
the simulator and the filters of the study. Run from any folder:

    python bearing_figures.py

It reuses the SVG helpers and colours of figures.py and writes five files to
docs/assets/bearing/:

    impact-train.svg            step (a): a spot gives an impact train
    fault-orders.svg            step (b): impacts per shaft revolution per part
    envelope-chain.svg          step (c): raw signal, envelope, order spectrum
    shaft-vs-bearing-comb.svg   what mimics a bearing fault: the shaft comb
    geometries-wrong.svg        wrong components per geometry, package R

The first two are schematic. The signals of the first three are simulated;
they are no measurement. The comb figure uses the orders of orders() in
analysis.py. The geometry chart reads the final package R run,
geometries_confirm.csv; the numbers of the first rules on the same seeds are
in docs/firmware/order-analysis-design.md only.
"""
import math
import random

import figures
from figures import (AXIS, COLOUR, GRID, HEALTHY, INK, INK2, NAME, Scale, Svg, frame,
                     num)

figures.OUT = figures.HERE.parents[2] / "docs" / "assets" / "bearing"

SHAFT_HZ = 25.0                      # 1500 rpm
ORDERS = dict(BPFO=3.6, BPFI=5.4, BSF=2.4, FTF=0.4)   # default geometry
RING_HZ, DECAY_S = 3000.0, 0.0007    # simulated resonance and decay, as signals.py
SPOT = "#d63b3b"


def geometry_orders(n, d, pitch, angle_deg):
    """orders() of analysis.py: BPFO, BPFI, BSF, FTF."""
    a = d / pitch * math.cos(math.radians(angle_deg))
    return dict(BPFO=n / 2 * (1 - a), BPFI=n / 2 * (1 + a),
                BSF=pitch / (2 * d) * (1 - a * a), FTF=(1 - a) / 2)


def bearing_sketch(svg, cx, cy, scale=1.0, spot=None, highlight=None):
    """Front view of a deep-groove ball bearing: outer ring, inner ring, balls."""
    r_out, r_or, r_ir, r_in, r_pitch, r_ball = (88, 70, 42, 26, 56, 13)
    r_out, r_or, r_ir, r_in, r_pitch, r_ball = (v * scale for v in
                                                (r_out, r_or, r_ir, r_in, r_pitch, r_ball))
    ring = "#dadada"
    hi = lambda key: (mix_light(COLOUR[key]) if highlight == key else ring)
    svg.body.append(f'<circle cx="{num(cx)}" cy="{num(cy)}" r="{num((r_out + r_or) / 2)}" '
                    f'fill="none" stroke="{hi("BPFO")}" stroke-width="{num(r_out - r_or)}"/>')
    svg.body.append(f'<circle cx="{num(cx)}" cy="{num(cy)}" r="{num((r_ir + r_in) / 2)}" '
                    f'fill="none" stroke="{hi("BPFI")}" stroke-width="{num(r_ir - r_in)}"/>')
    cage = COLOUR["FTF"] if highlight == "FTF" else "#b5b5b5"
    svg.body.append(f'<circle cx="{num(cx)}" cy="{num(cy)}" r="{num(r_pitch)}" fill="none" '
                    f'stroke="{cage}" stroke-width="{2 if highlight == "FTF" else 1}" '
                    f'stroke-dasharray="3 3"/>')
    for k in range(9):
        a = math.radians(90 + 20 + k * 40)
        fill = mix_light(COLOUR["BSF"]) if highlight == "BSF" else "#9a9a9a"
        svg.circle(cx + r_pitch * math.cos(a), cy + r_pitch * math.sin(a), r_ball, fill,
                   stroke="#ffffff", width=1.5)
    svg.circle(cx, cy, r_in - 1, "#f1f1f1", stroke=AXIS, width=1)
    if spot == "BPFO":
        svg.body.append(f'<rect x="{num(cx - 7 * scale)}" y="{num(cy + r_or - 1)}" '
                        f'width="{num(14 * scale)}" height="{num(5 * scale)}" fill="{SPOT}" rx="1"/>')


def mix_light(colour):
    return figures.mix(colour, "#ffffff", 0.35)


def burst_signal(times, impact_times, amp=1.0):
    """Sum of decaying 3 kHz rings that start at the impact times."""
    out = []
    j = 0
    for t in times:
        v = 0.0
        for ti in impact_times:
            dt = t - ti
            if 0 <= dt < 8 * DECAY_S:
                v += amp * math.exp(-dt / DECAY_S) * math.sin(2 * math.pi * RING_HZ * dt)
        out.append(v)
    return out


def envelope_of(times, impact_times, amp=1.0):
    out = []
    for t in times:
        v = 0.0
        for ti in impact_times:
            dt = t - ti
            if 0 <= dt < 8 * DECAY_S:
                v += amp * math.exp(-dt / DECAY_S)
        out.append(v)
    return out


# ---------------------------------------------------------------- step (a)

def impact_train():
    svg = Svg(760, 366, "A damaged spot produces an impact train",
              "Left: a ball bearing with a spot on the outer race. Right: a synthetic "
              "acceleration signal with one short ringing impact every 11.1 ms, which is "
              "one impact per ball pass at 3.6 impacts per revolution and 1500 rpm.")
    svg.text(20, 24, "(a) A damaged spot gives one impact every time a ball rolls over it",
             size=14, fill=INK, weight=600)
    svg.text(20, 44, "Schematic, synthetic signal (not a measurement): spot on the outer race, "
             "default bearing, 1500 rpm.")
    bearing_sketch(svg, 120, 178, spot="BPFO")
    svg.text(120, 292, "spot on the fixed outer race", anchor="middle", fill=INK)
    svg.text(120, 308, "9 balls pass it 3.6 times per turn", anchor="middle")
    # time signal
    left, right, top, bottom = 290, 740, 84, 268
    t_end = 0.05
    x = Scale(0, t_end * 1000, left, right)
    y = Scale(-1.15, 1.15, bottom, top)
    period = 1 / (ORDERS["BPFO"] * SHAFT_HZ)
    impacts = [0.004 + k * period for k in range(6) if 0.004 + k * period < t_end]
    rng = random.Random(3)
    times = [i / 40000 for i in range(int(t_end * 40000))]
    sig = burst_signal(times, impacts)
    sig = [v + rng.gauss(0, 0.05) for v in sig]
    env = envelope_of(times, impacts)
    frame(svg, x, y, [0, 10, 20, 30, 40, 50], [], xlabel="Time (ms)")
    svg.line(left, y(0), right, y(0), GRID)
    svg.polyline([(x(t * 1000), y(v)) for t, v in zip(times, sig)], COLOUR["BPFO"], 0.8)
    svg.polyline([(x(t * 1000), y(v)) for t, v in zip(times, env)], INK2, 1.2)
    svg.text(left - 8, y(0) + 4, "0", anchor="end")
    svg.text(left - 30, (top + bottom) / 2, "Acceleration", anchor="middle", rotate=-90)
    # period marker between impacts 2 and 3
    a, b = impacts[1], impacts[2]
    yy = top + 2
    svg.line(x(a * 1000), yy, x(b * 1000), yy, INK, 1)
    svg.line(x(a * 1000), yy - 5, x(a * 1000), yy + 5, INK, 1)
    svg.line(x(b * 1000), yy - 5, x(b * 1000), yy + 5, INK, 1)
    svg.text((x(a * 1000) + x(b * 1000)) / 2, yy - 8,
             f"{period * 1000:.1f} ms = 1 / (3.6 × 25 Hz)", anchor="middle", fill=INK)
    svg.text(20, bottom + 68, "Each impact rings a structural resonance at a few kHz "
             "(here 3 kHz) and dies away within about a millisecond.", size=11, fill=INK)
    svg.text(20, bottom + 84, "Gray line: the envelope, the height of the ringing. It rises "
             "once per impact.", size=11)
    svg.save("impact-train.svg")


# ---------------------------------------------------------------- step (b)

def fault_orders():
    revs = 5
    svg = Svg(760, 392, "Impacts per shaft revolution for each bearing part",
              "Ticks mark impacts during five shaft revolutions for a spot on each part of "
              "the default bearing: outer race 3.6, inner race 5.4, rolling element 2.4 "
              "(two hits per spin, so 4.8 impacts), cage 0.4 per revolution.")
    svg.text(20, 24, "(b) The geometry fixes how often per shaft revolution each part is hit",
             size=14, fill=INK, weight=600)
    svg.text(20, 44, "Default bearing of the study: 9 balls, ball d = 8 mm, pitch D = 40 mm, "
             "contact angle α = 0°, so a = d/D · cos α = 0.2.")
    left, right, top, pitch = 300, 740, 92, 64
    x = Scale(0, revs, left, right)
    rows = [
        ("BPFO", "n/2 · (1 − a)", ORDERS["BPFO"], 1, "3.6 per turn"),
        ("BPFI", "n/2 · (1 + a)", ORDERS["BPFI"], 1, "5.4 per turn"),
        ("BSF", "D/(2d) · (1 − a²)", ORDERS["BSF"], 2, "2.4 spins per turn, 2 hits each"),
        ("FTF", "(1 − a)/2", ORDERS["FTF"], 1, "0.4 per turn: 2 in 5 turns"),
    ]
    bottom = top + len(rows) * pitch
    for r in range(revs + 1):
        svg.line(x(r), top - 14, x(r), bottom - 8, GRID)
    for r in range(revs):
        svg.text((x(r) + x(r + 1)) / 2, top - 20, f"turn {r + 1}", anchor="middle")
    for i, (key, formula, order, hits, note) in enumerate(rows):
        base = top + (i + 1) * pitch - 14
        svg.line(left, base, right, base, AXIS)
        svg.text(20, base - 30, f"{NAME[key]} ({key})", size=13, fill=INK, weight=600)
        svg.text(20, base - 14, f"{key} = {formula} = {num(order)}", size=12, fill=INK)
        svg.text(20, base + 2, note, size=11)
        rate = order * hits
        k, count = 0, 0
        while True:
            at = 0.06 + k / rate
            if at > revs:
                break
            tall = 34 if (hits == 1 or k % 2 == 0) else 24
            svg.line(x(at), base, x(at), base - tall, COLOUR[key], 2.5, cap="round")
            k += 1
            count += 1
        svg.text(right, base + 16, f"{count} impacts in {revs} turns", anchor="end", size=11)
    svg.text(20, bottom + 20, "The values are orders: impacts per shaft revolution. At "
             "1500 rpm (25 turns per second) they are 90, 135, 60 and 10 Hz.", size=11)
    svg.text(20, bottom + 36, "A ball spall hits the outer and the inner race once per spin, "
             "so its impacts come at twice the spin order (tall and short ticks).", size=11)
    svg.save("fault-orders.svg")


# ---------------------------------------------------------------- step (c)

def envelope_chain():
    """The study's own steps on one simulated window. site/theme/widgets/bearing-chain.js shows the same with controls."""
    import numpy as np
    from scipy import signal
    import analysis
    import signals

    peak, rpm = 0.05, 1500
    x, pulses = signals.simulate(ORDERS["BPFO"], figures.WINDOW, rpm, rpm, 1, 1, slip=0.004, amplitude=peak, band_limited=True)
    band = signal.butter(4, [2000, 4000], btype="bandpass", fs=analysis.FS, output="sos")
    env = abs(signal.hilbert(signal.sosfiltfilt(band, x)))
    result = analysis.analyse(x, pulses, 1)
    spec, c = result["spectrum"], result["components"]
    if [k for k in c if c[k]["suspect"]] != ["BPFO"]:
        raise SystemExit("The example does not name the outer race alone")
    score = c["BPFO"]["score_db"]

    svg = Svg(760, 640, "From the raw signal to the line of the damaged part",
              "Three panels of one simulated window with an outer race fault of 0.05 g at 1500 rpm. Top: 80 ms of raw acceleration with a shaft line, noise and "
              f"short impacts. Middle: the envelope between 2 and 4 kHz with one pulse per impact, 11.1 ms apart. Bottom: the envelope order spectrum with lines at "
              f"3.6, 7.2 and 10.8 orders, {score:.0f} dB above the noise beside them.")
    svg.text(20, 24, "(c) Three steps turn a train of impacts into a line that names the part", size=14, fill=INK, weight=600)
    svg.text(20, 44, f"Simulated: outer race fault with impacts of {peak} g, 1500 rpm, white noise of 0.01 g RMS, one window of 10.65 s.")
    left, right, view = 90, 740, 0.08
    n = int(view * analysis.FS) + 1
    ms = [i * 1000 / analysis.FS for i in range(n)]
    x1 = Scale(0, view * 1000, left, right)
    limit = 0.08

    def heading(y, text, below=None):
        svg.text(left, y, text, size=13, fill=INK, weight=600)

    heading(76, "1. Raw acceleration: shaft line, noise and the impacts")
    y1 = Scale(-limit * 1000, limit * 1000, 200, 86)
    frame(svg, x1, y1, [0, 20, 40, 60, 80], [-80, -40, 0, 40, 80], ylabel="mg", xlabel="", xgrid=True)
    svg.polyline([(x1(t), y1(max(-limit, min(limit, v)) * 1000)) for t, v in zip(ms, x)], HEALTHY, 0.9)

    heading(248, "2. Band-pass 2 to 4 kHz, then the height of the ringing: the envelope")
    top = 5 * math.ceil(max(env[:n]) * 1000 / 5)
    y2 = Scale(0, top, 346, 258)
    frame(svg, x1, y2, [0, 20, 40, 60, 80], [0, 20, 40], ylabel="mg", xlabel="Time (ms)", xgrid=True)
    svg.polyline([(x1(t), y2(v * 1000)) for t, v in zip(ms, env)], COLOUR["BPFO"], 1.3)
    first = [math.ceil(k / 3.6 / 1.004 / 25 * 1000) for k in (2, 3)]
    a, b = (max(range(m * 10 - 12, m * 10 + 25), key=lambda i: env[i]) / 10 for m in first)
    svg.line(x1(a), 262, x1(b), 262, INK)
    for m in (a, b):
        svg.line(x1(m), 258, x1(m), 266, INK)
    svg.text((x1(a) + x1(b)) / 2, 276, "11.1 ms", anchor="middle", fill=INK, size=11)

    heading(412, "3. Spectrum of the envelope over shaft angle: a line where the outer race has its order")
    rev = round(1 / spec["step"])
    lines = spec["envelope_g"]
    high = max(lines[round(0.2 * rev):]) * 1000
    x3, y3 = Scale(0, 12, left, right), Scale(0, 1.25 * high, 584, 446)
    step = next(m for m in (0.5, 1, 2, 5) if 1.25 * high / m <= 5)
    for key, order in figures.scored_orders():
        half = figures.tolerance(order, rev)
        svg.rect(x3(order - half), 446, max(2, x3(order + half) - x3(order - half)), 138, COLOUR[key], opacity=.18)
    for i, (label, order) in enumerate((("cage", .4), ("ball", 2.4), ("outer race", 3.6), ("2 × ball", 4.8), ("inner race", 5.4))):
        svg.text(x3(order), 440 - 12 * (i % 2), label, size=11, anchor="middle", fill=INK)
    frame(svg, x3, y3, range(13), [step * k for k in range(int(1.25 * high / step) + 1)], ylabel="mg", xlabel="Order (events per shaft turn)")
    svg.polyline(figures.spectrum_points(lines, rev, x3, y3, 12, 0), INK, 1.2)
    for m in (2, 3):
        o = 3.6 * m
        a = max(lines[round((o - .1) * rev):round((o + .1) * rev)]) * 1000
        svg.text(x3(o) + 6, y3(a) + 6, f"{m} × 3.6", fill=INK, size=11)
    svg.text(x3(3.6) + 10, y3(high) + 6, f"{score:.0f} dB above the noise", fill=INK, size=11)
    svg.save("envelope-chain.svg")


# ---------------------------------------------------------------- shaft comb

def shaft_vs_bearing_comb():
    svg = Svg(760, 428, "Shaft comb versus bearing comb",
              "Top: looseness or rubbing gives lines at whole orders 1, 2, 3 and so on. "
              "Middle: an outer race fault on the default bearing gives lines at 3.6, 7.2. "
              "Bottom: score windows of the default and a 6203-like bearing over the shaft "
              "comb; the 6203-like windows contain whole orders.")
    svg.text(20, 24, "A shaft comb sits on whole orders, a bearing comb does not",
             size=14, fill=INK, weight=600)
    svg.text(20, 44, "Schematic line positions. Order = events per shaft revolution.")
    left, right = 250, 740
    x = Scale(0, 8, left, right)
    shaft = [(k, 30 * 0.88 ** (k - 1)) for k in range(1, 9)]

    def track(base, title, note):
        svg.line(left, base, right, base, AXIS)
        svg.text(20, base - 22, title, size=13, fill=INK, weight=600)
        svg.text(20, base - 6, note, size=11)

    base = 108
    track(base, "Looseness, rubbing, coupling", "1 or 2 impacts per turn: whole orders")
    for k, h in shaft:
        svg.line(x(k), base, x(k), base - h, INK2, 2.5, cap="round")
    base = 178
    track(base, "Outer race fault, default bearing", "3.6 and its harmonics")
    for m in (1, 2):
        svg.line(x(3.6 * m), base, x(3.6 * m), base - (30 if m == 1 else 20), COLOUR["BPFO"],
                 2.5, cap="round")
        svg.text(x(3.6 * m), base - (34 if m == 1 else 24), num(3.6 * m), anchor="middle",
                 size=11, fill=INK)

    def windows(base, title, note, orders):
        track(base, title, note)
        for k, h in shaft:
            svg.line(x(k), base, x(k), base - 0.6 * h, "#c9c9c9", 2, cap="round")
        for j, (key, label, o) in enumerate(orders):
            half = 0.025 * o
            hit = any(abs(o - k) <= half for k in range(1, 9))
            svg.rect(x(o - half), base - 34, max(3, x(o + half) - x(o - half)), 34,
                     COLOUR[key], opacity=.28)
            svg.text(x(o), base - 40 - 13 * (j % 2), f"{label} {o:.3f}".rstrip("0").rstrip("."),
                     anchor="middle", size=10, fill=INK if hit else INK2)
        return base

    d = ORDERS
    windows(272, "Default bearing: score windows", "no window holds a whole order",
            [("BSF", "BSF", d["BSF"]), ("BPFO", "BPFO", d["BPFO"]),
             ("BSF", "2×BSF", 2 * d["BSF"]), ("BPFI", "BPFI", d["BPFI"])])
    g = geometry_orders(8, 6.747, 28.5, 0)
    windows(360, "6203-like bearing: score windows", "every window holds a whole order",
            [("BSF", "BSF", g["BSF"]), ("BPFO", "BPFO", g["BPFO"]),
             ("BSF", "2×BSF", 2 * g["BSF"]), ("BPFI", "BPFI", g["BPFI"])])
    for k in range(9):
        svg.text(x(k), 378, str(k), anchor="middle")
    svg.text((left + right) / 2, 396, "Order", anchor="middle")
    svg.text(20, 416, "Coloured bands: ±2.5 % score windows. Gray lines: the shaft comb from the "
             "top row. A whole order inside a window looks like a bearing fault.", size=11)
    svg.save("shaft-vs-bearing-comb.svg")


# ---------------------------------------------------------------- geometries

# Order and names of the chart, configuration warning, and windows with a wrong part under the first rules (design note, section 3.9).
GEOMETRIES = [
    ("default", "default", "none", 20), ("6205-like", "6205-like", "none", 69), ("13 balls at 40 deg", "13 balls at 40°", "races", 87),
    ("13 balls at 25 deg", "13 balls at 25°", "whole", 60), ("inner = outer + 2", "inner = outer + 2", "whole, races", 95),
    ("inner = outer + 1", "inner = outer + 1", "whole, races", 247), ("6203-like", "6203-like", "whole", 183),
    ("6309-like", "6309-like", "whole, races", 172), ("12 balls at 15 deg", "12 balls at 15°", "whole", 194),
]


def final_run():
    """[(name, warning, wrong with package R, wrong with the first rules, valid windows)]"""
    table = figures.rows("geometries_confirm.csv")
    total = lambda key, column: sum(int(r[column]) for r in table if r["geometry"] == key)      # noqa: E731
    return [(name, warn, total(key, "wrong"), old, total(key, "valid")) for key, name, warn, old in GEOMETRIES]


def geometries_wrong():
    rowh = 34
    top = 92
    svg = Svg(760, top + len(GEOMETRIES) * rowh + 70,
              "Windows with a wrong component per bearing geometry",
              "Horizontal bars per geometry: share of windows with a wrong component with the "
              "first rules and with the package R rules, final run, simulated. Package R stays "
              "at about 10 percent or less; the highest are 12 balls at 15 degrees (71 of 702) "
              "and 6309-like (49 of 702).")
    svg.text(20, 24, "Wrong component named, per bearing geometry (simulation)", size=14, fill=INK, weight=600)
    svg.text(20, 44, "Final run, seeds 5000 to 5019, slip drawn within ±2.5 %. Case groups per "
             "geometry differ, so the window counts differ.")
    left, right = 250, 650
    x = Scale(0, 50, left, right)
    bottom = top + len(GEOMETRIES) * rowh
    for t in (0, 10, 20, 30, 40, 50):
        svg.line(x(t), top - 8, x(t), bottom, GRID)
        svg.text(x(t), bottom + 16, f"{t} %", anchor="middle")
    svg.text((left + right) / 2, bottom + 34, "Windows with a wrong component", anchor="middle")
    svg.text(20, top - 14, "Geometry (configuration warning)", size=11)
    old_c, new_c = "#c2c2c2", COLOUR["BPFO"]
    for i, (name, warn, new, old, valid) in enumerate(final_run()):
        y0 = top + i * rowh
        svg.text(20, y0 + 15, name, size=12, fill=INK)
        svg.text(20, y0 + 28, f"warning: {warn}", size=10)
        po, pn = 100 * old / valid, 100 * new / valid
        svg.rect(left, y0 + 4, max(1, x(po) - left), 10, old_c, rx=2)
        svg.rect(left, y0 + 16, max(2, x(pn) - left), 10, new_c, rx=2)
        svg.text(x(po) + 6, y0 + 13, f"{old} of {valid}", size=10)
        svg.text(x(pn) + 6, y0 + 25, f"{new} of {valid}", size=10, fill=INK)
    ly = bottom + 56
    svg.rect(left, ly - 10, 12, 10, old_c, rx=2)
    svg.text(left + 18, ly - 1, "first rules", fill=INK)
    svg.rect(left + 110, ly - 10, 12, 10, new_c, rx=2)
    svg.text(left + 128, ly - 1, "package R rules", fill=INK)
    svg.save("geometries-wrong.svg")


def main():
    impact_train()
    fault_orders()
    envelope_chain()
    shaft_vs_bearing_comb()
    geometries_wrong()


if __name__ == "__main__":
    main()
