"""Two figures about the public recordings, and the data of their interactive versions.

    python score_figures.py

Plain Python. Reads real_data/explorer.csv (written by real_data_scores.py),
real_data/*_records.csv and the tables of ../detection_improvements/results.
Writes

    docs/research/figures/real-bearings/scores-per-record.svg
    docs/firmware/figures/order-analysis/speed-error.svg

and the line "const DATA = ..." of site/theme/widgets/bearing-records.js and
bearing-tolerance.js, so that both versions show the same numbers.
"""
import csv
import json
import math
import re

import figures
from figures import AXIS, COLOUR, GRID, HERE, INK, INK2, NAME, PLANE, Scale, Svg, num

ROOT = HERE.parents[2]
BLUE, WARM, GRAY, TEAL, VIOLET = "#257de0", "#f47230", "#8a8a8a", "#00b894", "#6a4ce2"
SETS = {"CWRU": "CWRU 6205, seeded faults", "Ottawa": "Ottawa ER16K, seeded faults, varying speed",
        "UORED": "UORED, faults grown in operation", "Paderborn": "Paderborn 6203, real pitting (CC BY-NC 4.0)"}
PARTS = {"healthy": "healthy", "outer": "outer race", "inner": "inner race", "ball": "rolling element", "cage": "cage",
         "combined": "all three together"}
KEYS = figures.KEYS


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def verdict(r, limit=16.):
    """(score that decides, parts named, damaged part named) of one row of explorer.csv."""
    free = {k: float(r[k]) for k in KEYS if k not in r["owned"].split()}
    wanted = r["expected"].split()
    every = {k: float(r[k]) for k in KEYS}
    named = [k for k, v in free.items() if v >= limit]
    score = max(every[k] for k in wanted) if wanted else max(free.values(), default=0.)
    return score, named, bool(set(named) & set(wanted))


def scores_per_record(table):
    study = [r for r in table if r["evaluation"] == "study"]
    lanes = [(d, f, [r for r in study if r["dataset"] == d and r["fault"] == f]) for d in SETS for f in PARTS]
    lanes = [lane for lane in lanes if lane[2]]
    left, right, top, pitch, gap = 176, 590, 104, 23, 30
    height = top + len(lanes) * pitch + len(SETS) * gap + 72
    count = lambda d: sum(len(g) for s, _, g in lanes if s == d)      # noqa: E731
    svg = Svg(760, height, "Score of every public recording, by data set and damaged part",
              "One dot per recording, 368 in all, on a scale from 0 to 60 dB with the limit at 16 dB. Damaged races of CWRU, UORED and Paderborn "
              "and the Ottawa inner race lie right of the limit. Ottawa outer race and ball faults and the UORED cage faults lie left of it. "
              "Healthy bearings of UORED and half of those of Paderborn lie right of the limit too.")
    svg.text(20, 24, "A fixed limit of 16 dB finds most damaged races, but accuses healthy bearings too", size=14, fill=INK, weight=600)
    svg.text(20, 44, "One dot per recording. Damaged: score of the damaged part. Healthy: highest score of any part.")
    x = Scale(0, 60, left, right)
    y, bottom = top, height - 64
    for v in range(0, 61, 10):
        svg.text(x(v), bottom + 17, str(v), anchor="middle")
    svg.text((left + right) / 2, bottom + 36, "Score (dB)", anchor="middle")
    svg.text(x(16) + 5, top - 15, "limit 16 dB", size=11)
    svg.text(740, top - 15, "result", size=11, anchor="end")
    legend = [(BLUE, True, "damaged part named"), (WARM, False, "not named"), (WARM, True, "healthy bearing accused"), (GRAY, False, "healthy, quiet")]
    lx = 20
    for colour, full, text in legend:
        svg.circle(lx + 5, 62, 4, colour if full else "none", stroke="#ffffff" if full else colour)
        svg.text(lx + 14, 66, text, fill=INK)
        lx += 26 + 6.4 * len(text)
    last = None
    for d, fault, group in lanes:
        if d != last:
            y += gap
            svg.text(20, y - 8, f"{SETS[d]}, {count(d)} recordings", fill=INK, weight=600)
            last = d
            for v in (*range(0, 61, 10), 16):
                span = sum(s == d for s, _, _ in lanes) * pitch
                svg.line(x(v), y, x(v), y + span, INK2 if v == 16 else GRID, 1.5 if v == 16 else 1, dash="5 4" if v == 16 else None)
        mid = y + pitch / 2
        svg.line(left, y + pitch, right, y + pitch, GRID)
        svg.text(left - 12, mid + 4, PARTS[fault], anchor="end", fill=INK)
        good = invalid = 0
        for i, r in enumerate(sorted(group, key=lambda r: r["id"])):
            if r["state"] == "invalid":
                invalid += 1
                continue
            score, named, hit = verdict(r)
            hit = bool(named) if fault == "healthy" else hit
            good += hit
            colour = WARM if hit == (fault == "healthy") else BLUE if fault != "healthy" else GRAY
            svg.circle(x(min(60, score)), mid + ((i * 5) % 7 - 3) * 2.3, 3.4, colour if hit else "none", stroke="#ffffff" if hit else colour, width=1 if hit else 1.4)
        words = f"{good} of {len(group)} {'accused' if fault == 'healthy' else 'named'}" + (f", {invalid} rejected" if invalid else "")
        svg.text(740, mid + 4, words, anchor="end", fill=INK, size=11)
        y += pitch
    svg.text(20, height - 4, "Hollow right of the limit: the rules give this line to the pattern of another part. Rejected: the speed changed too much.", size=11)
    figures.OUT = ROOT / "docs/research/figures/real-bearings"
    svg.save("scores-per-record.svg")


# ------------------------------------------------------------ wrong speed, slip and geometry

ER16K = dict(balls=9, ball_mm=7.94, pitch_mm=38.52, angle_deg=0)
STUDY = dict(balls=9, ball_mm=8, pitch_mm=40, angle_deg=0)


def orders(g):
    a = g["ball_mm"] / g["pitch_mm"] * math.cos(math.radians(g["angle_deg"]))
    return dict(BPFO=g["balls"] / 2 * (1 - a), BPFI=g["balls"] / 2 * (1 + a), BSF=(1 - a * a) * g["pitch_mm"] / (2 * g["ball_mm"]), FTF=(1 - a) / 2)


def ottawa_outer():
    """Order of the strongest line near the outer race order in every valid Ottawa outer race record."""
    return {r["id"].split("__", 1)[1].replace("__", ", ").replace("profile-", "profile "): float(r["carrier"])
            for r in read(HERE.parent / "detection_improvements/results/speed_ottawa_slip.csv") if r["bearing"] == "O"}


def tolerance_curve():
    """Held-out recordings against a constant error of the speed: races named, healthy Paderborn bearings accused, with and without the notch."""
    table = [r for r in read(HERE.parent / "detection_improvements/results/speed_tolerance_summary.csv") if r["split"] == "test" and r["kind"] == "const"]
    out = []
    for e in sorted({float(r["error_pct"]) for r in table}):
        races = [r for r in table if float(r["error_pct"]) == e and r["fault_type"] in ("outer", "inner") and r["dataset"] == "Paderborn"]
        well = [r for r in table if float(r["error_pct"]) == e and r["fault_type"] == "healthy" and r["dataset"] == "Paderborn"]
        total = lambda g, k: sum(int(r[k]) for r in g)       # noqa: E731
        out.append([e, total(races, "found"), total(races, "notch_found"), total(races, "n"), total(well, "false"), total(well, "notch_false"), total(well, "n")])
    return out


def speed_error():
    svg = Svg(760, 640, "What a wrong speed, slip or a wrong geometry does to the diagnosis",
              "Top: deviation of the fault line from its expected order. A speed set 2 percent too high moves every line by -2 percent, inside the window of 2.5 percent. "
              "Ten Ottawa outer race recordings have their line 3.4 to 6.7 percent too low, outside the window. Bottom: 120 held-out Paderborn recordings with a "
              "constant speed error. Without the notch the results hardly change within 2 percent; with whole orders masked they hold only within 0.5 percent.")
    svg.text(20, 24, "The line must fall into a window of ±2.5 % around the expected order", size=14, fill=INK, weight=600)
    svg.text(20, 44, "Computed shifts, and lines of real recordings. A speed set too high makes every order look too low.")
    left, right, top, pitch = 330, 740, 92, 27
    svg.circle(25, 62, 4, TEAL)
    svg.text(34, 66, "inside the window", fill=INK)
    svg.circle(165, 62, 4, VIOLET)
    svg.text(174, 66, "outside: the fault is not seen", fill=INK)
    x = Scale(-8, 4, left, right)
    base, turned = orders(STUDY), orders({**STUDY, "angle_deg": 25})
    line = ottawa_outer()
    records = lambda name, key, **want: [float(r[f"at_{key}"]) for r in read(HERE / "real_data" / f"{name}_records.csv")       # noqa: E731
                                         if r["band_method"] == "fixed" and r["rule"] == "R" and all(r[k] == v for k, v in want.items())]
    pct = lambda value, wanted: 100 * (value / wanted - 1)     # noqa: E731
    er = orders(ER16K)
    lanes = [("Computed", None, None),
             ("speed set 1 % too high, all parts", TEAL, [pct(1 / 1.01, 1)]),
             ("speed set 2 % too high, all parts", TEAL, [pct(1 / 1.02, 1)]),
             ("speed set 5 % too high, all parts", VIOLET, [pct(1 / 1.05, 1)]),
             ("contact angle 25° instead of 0°, outer race", TEAL, [pct(turned["BPFO"], base["BPFO"])]),
             ("contact angle 25° instead of 0°, inner race", TEAL, [pct(turned["BPFI"], base["BPFI"])]),
             ("Found in recordings", None, None),
             ("CWRU, 3 outer race files", TEAL, [pct(v, 3.5848) for b in ("131", "145", "235") for v in records("cwru", "BPFO", speed_method="nominal", bearing=b)]),
             ("Ottawa, 12 inner race records", TEAL, [pct(v, er["BPFI"]) for v in records("ottawa", "BPFI", speed_method="encoder", fault="inner race")]),
             (f"Ottawa, {len(line)} outer race records", VIOLET, [pct(v, er["BPFO"]) for v in line.values()])]
    bottom = top + len(lanes) * pitch
    svg.rect(x(-2.5), top - 4, x(2.5) - x(-2.5), bottom - top + 4, PLANE)
    for v in range(-8, 5, 2):
        svg.line(x(v), top - 4, x(v), bottom, GRID)
        svg.text(x(v), bottom + 17, f"{v:+d}".replace("-", "−") if v else "0", anchor="middle")
    svg.text(x(2.5) - 6, top + 10, "searched", size=11, anchor="end")
    svg.text((left + right) / 2, bottom + 36, "Deviation from the expected order (%)", anchor="middle")
    for i, (label, colour, values) in enumerate(lanes):
        y = top + (i + .5) * pitch
        if values is None:
            svg.text(20, y + 4, label, fill=INK, weight=600)
            continue
        svg.text(left - 12, y + 4, label, anchor="end", fill=INK)
        for k, v in enumerate(values):
            svg.circle(x(v), y + (k % 3 - 1) * 3 * (len(values) > 1), 4, colour)
    # Bottom: measured effect of a constant error of the speed
    y0 = bottom + 74
    svg.text(20, y0, "What it did to 120 held-out Paderborn recordings (CC BY-NC 4.0)", size=14, fill=INK, weight=600)
    svg.text(20, y0 + 20, "The same recordings, evaluated again with a speed that is wrong by a constant share.")
    curve = tolerance_curve()
    a, b = Scale(-2, 2, 74, 500), Scale(0, 100, y0 + 220, y0 + 44)
    figures.frame(svg, a, b, [-2, -1, 0, 1, 2], [0, 25, 50, 75, 100], xfmt=lambda v: f"{v:+d}".replace("-", "−") if v else "0", xlabel="Error of the speed (%)", ylabel="Share of the recordings (%)")
    series = [("damaged race named", BLUE, False, lambda r: 100 * r[1] / r[3]), ("the same, whole orders masked", BLUE, True, lambda r: 100 * r[2] / r[3]),
              ("healthy bearing accused", WARM, False, lambda r: 100 * r[4] / r[6]), ("the same, whole orders masked", WARM, True, lambda r: 100 * r[5] / r[6])]
    for i, (label, colour, dashed, share) in enumerate(series):
        points = [(a(r[0]), b(share(r))) for r in curve]
        path = " ".join(f"{num(px)},{num(py)}" for px, py in points)
        svg.body.append(f'<polyline points="{path}" fill="none" stroke="{colour}" stroke-width="2" stroke-linejoin="round"' + (' stroke-dasharray="6 4"' if dashed else "") + "/>")
        ky = y0 + 70 + i * 24
        svg.line(524, ky - 4, 548, ky - 4, colour, 2.5, dash="6 4" if dashed else None)
        svg.text(556, ky, label, fill=INK)
    svg.height = round(y0 + 270)
    figures.OUT = ROOT / "docs/firmware/figures/order-analysis"
    svg.save("speed-error.svg")
    return curve, line


# ------------------------------------------------------------ data of the interactive versions

def put(name, data):
    path = ROOT / "site/theme/widgets" / f"{name}.js"
    if not path.exists():
        return print("no widget", name)
    text = path.read_text("utf-8")
    new, n = re.subn(r"(?m)^  const DATA = .*;$", lambda _: f"  const DATA = {json.dumps(data, separators=(',', ':'))};", text)
    if n != 1:
        raise SystemExit(f"{name}: one line 'const DATA = ...;' expected")
    path.write_text(new, "utf-8", newline="\n")
    print("data of", path.name, len(new), "characters")


def packed(table):
    """{evaluation: {data set: {fault: "record,condition,rpm,BPFO,BPFI,BSF,FTF,owned;..."}}}; scores in 0.01 dB, cut, so that 16 dB stays the limit."""
    out = {}
    for r in table:
        cells = [r["record"], r["condition"] if r["dataset"] in ("Ottawa", "UORED") else "", r["rpm"]]
        cells += [str(math.floor(float(r[k]) * 100 + 1e-6)) for k in KEYS] + [str(sum(1 << i for i, k in enumerate(KEYS) if k in r["owned"].split()))] if r["state"] != "invalid" else []
        group = out.setdefault(r["evaluation"], {}).setdefault(r["dataset"], {})
        group[r["fault"]] = group[r["fault"]] + ";" + ",".join(cells) if r["fault"] in group else ",".join(cells)
    return out


def main():
    table = read(HERE / "real_data/explorer.csv")
    scores_per_record(table)
    curve, line = speed_error()
    put("bearing-records", packed(table))
    put("bearing-tolerance", {"curve": curve, "ottawa": line})


if __name__ == "__main__":
    main()
