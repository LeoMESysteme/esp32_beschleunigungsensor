"""Four SVG figures of the detection improvement report, drawn without a
plotting library (NumPy and SciPy only).

    python -I report_figures.py --cache <record cache>

The cache is the folder that build_cache.py writes (records stay outside
Git; run with python -I). Writes to docs/research/figures/detection-improvements/:

    heldout-outcomes.svg        held-out records, package R against whole orders removed
    simulated-wrong-missed.svg  simulated windows per geometry (results/whole_order_sim.csv)
    paderborn-100hz-line.svg    healthy K001: the 100 Hz mains line against 2 x BSF
    ottawa-outer-race.svg       Ottawa outer race: carrier near 3.4 and its +2 sideband

and the counts of the first figure to results/report_heldout.csv.
Paderborn data are under CC BY-NC 4.0 (non-commercial).
"""
import argparse
from collections import Counter
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ORDER = HERE.parent/"order_analysis"
sys.path.insert(0, str(ORDER))   # -I leaves the script folders off sys.path
sys.path.insert(0, str(HERE))

import numpy as np                                     # noqa: E402
from scipy import signal                               # noqa: E402
import analysis                                        # noqa: E402
import common                                          # noqa: E402
import figures as fg                                   # noqa: E402
from figures import Svg, Scale, frame, legend, INK, INK2, GRID  # noqa: E402

ROOT = HERE.parents[2]
fg.OUT = ROOT/"docs"/"research"/"figures"/"detection-improvements"
RESULTS = HERE/"results"

# Okabe-Ito based, safe for the common colour vision deficiencies.
BLUE, SKY, VERMILLION, ORANGE, GREY, LIGHT = (
    "#0072b2", "#56b4e9", "#d55e00", "#e69f00", "#b8b8b8", "#eeeeee")
OUTCOMES = ("found_alone", "found_extra", "wrong", "missed", "false", "quiet", "invalid")
SHADE = dict(found_alone=BLUE, found_extra=SKY, wrong=VERMILLION, missed=GREY,
             false=VERMILLION, quiet=BLUE, invalid=LIGHT)
LABEL = dict(found_alone="right part only", found_extra="right part and another",
             wrong="wrong part only", missed="no suspect", false="false call",
             quiet="quiet (no suspect)", invalid="invalid")
WHITE_TEXT = {"found_alone", "wrong", "false", "quiet"}
TYPES = ("outer", "inner", "ball", "cage", "combined", "healthy")
TYPE_NAME = dict(outer="outer race", inner="inner race", ball="rolling element", cage="cage",
                 combined="combined", healthy="healthy")
DATASET_NAME = dict(CWRU="CWRU", Ottawa="Ottawa", UORED="UORED",
                    Paderborn="Paderborn (CC BY-NC, non-commercial)")
RUNS = (("package R", "package R"), ("removed", "whole orders removed"))


# ---------------------------------------------------------------- figure 1
def heldout_rows(cache):
    """One row per test record and run: dataset, fault_type, run, outcome."""
    out = []
    for meta, arrays in common.load_cached(cache, split="test"):
        base = dict(id=meta["id"], dataset=meta["dataset"], fault_type=meta["fault_type"])
        out.append(dict(base, run="package R", outcome=meta["outcome"]))
        r = analysis.analyse(arrays["x"], arrays["pulses"], 1, geometry=meta["geometry"],
                             whole_orders="remove")
        state = r["quality"]["state"]
        sus = [k for k in common.KEYS if r["components"][k]["suspect"]]
        out.append(dict(base, run="removed", outcome=common.outcome(sus, meta["expected"], state)))
    return out


def heldout_counts(data):
    """[(dataset, fault_type, run, Counter)] in figure order."""
    groups = {}
    for r in data:
        groups.setdefault((r["dataset"], r["fault_type"], r["run"]), Counter())[r["outcome"]] += 1
    out = []
    for d in common.DATASETS:
        for t in TYPES:
            for run, _ in RUNS:
                if (d, t, run) in groups:
                    out.append((d, t, run, groups[(d, t, run)]))
    return out


def write_counts(counts):
    path = RESULTS/"report_heldout.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["dataset", "fault_type", "run", "n"] + list(OUTCOMES))
        for d, t, run, c in counts:
            w.writerow([d, t, dict(RUNS)[run], sum(c.values())] + [c[o] for o in OUTCOMES])
    print("wrote", path.relative_to(ROOT).as_posix())


def heldout_figure(counts):
    left, width, bar, pair_gap, type_gap, top = 300, 420, 14, 3, 12, 96
    datasets = [d for d in common.DATASETS if any(c[0] == d for c in counts)]
    types = [(d, t) for d in datasets for t in TYPES if any(c[:2] == (d, t) for c in counts)]
    height = top + len(types)*(2*bar+pair_gap+type_gap) + len(datasets)*30 + 90
    n_rec = sum(sum(c.values()) for _, _, run, c in counts if run == "package R")
    summary = []
    for d, t, run, c in counts:
        n = sum(c.values())
        if t == "healthy":
            summary.append(f"{d} healthy, {dict(RUNS)[run]}: {c['false']} false calls of {n}")
        else:
            summary.append(f"{d} {TYPE_NAME[t]}, {dict(RUNS)[run]}: {c['found_alone']} right only, "
                           f"{c['found_extra']} right and another, {c['wrong']} wrong, "
                           f"{c['missed']} no suspect of {n}"
                           + (f", {c['invalid']} invalid" if c["invalid"] else ""))
    svg = Svg(760, height, "Held-out records: package R against whole orders removed",
              f"Stacked bars in per cent of the {n_rec} held-out (test split) whole records per "
              "data set and fault type, for package R and for analyse with whole_orders='remove'. "
              "Numbers on the bars are record counts. " + "; ".join(summary) + ". "
              "Paderborn data: CC BY-NC 4.0, non-commercial.")
    svg.text(20, 24, "Held-out records: what each run said per record (2–4 kHz band, whole records)",
             size=14, fill=INK, weight=600)
    svg.text(20, 44, f"Test split only, {n_rec} records. Upper bar package R, lower bar with the "
             "per-revolution envelope mean removed.")
    svg.text(20, 62, "Share of the records in each row; numbers on the bars are record counts. "
             "Healthy rows: blue quiet, vermillion a false call.")
    x = Scale(0, 100, left, left+width)
    y = top
    mark = len(svg.body)
    for d in datasets:
        svg.text(20, y+4, DATASET_NAME[d], size=13, fill=INK, weight=600)
        y += 16
        for dd, t in types:
            if dd != d:
                continue
            rows_ = [c for c in counts if c[:2] == (d, t)]
            n = sum(rows_[0][3].values())
            svg.text(20, y+bar+pair_gap/2+4, f"{TYPE_NAME[t]} ({n})", fill=INK)
            for _, _, run, c in rows_:
                svg.text(left-8, y+bar-3, dict(RUNS)[run], size=11, anchor="end")
                pos = 0
                for o in OUTCOMES:
                    if c[o]:
                        w = 100*c[o]/n
                        svg.rect(x(pos), y, x(pos+w)-x(pos), bar, SHADE[o],
                                 stroke="#c2c2c2" if o == "invalid" else None)
                        if w >= 5:
                            svg.text(x(pos+w/2), y+bar-3, c[o], size=10, anchor="middle",
                                     fill="#ffffff" if o in WHITE_TEXT else INK)
                        pos += w
                y += bar+pair_gap
            y += type_gap
        y += 14
    body, svg.body = svg.body, []
    for t in (0, 25, 50, 75, 100):
        svg.line(x(t), top+8, x(t), y-14, GRID)
        svg.text(x(t), y, f"{t} %", anchor="middle")
    svg.body = body[:mark] + svg.body + body[mark:]
    items = [(LABEL[o], SHADE[o]) for o in ("found_alone", "found_extra", "wrong", "missed")]
    legend(svg, 20, y+36, items, marker="box")
    items = [("false call (healthy)", SHADE["false"]), ("quiet (healthy)", SHADE["quiet"])]
    if any(c["invalid"] for *_, c in counts):
        items.append(("invalid", LIGHT))
    legend(svg, 20, y+58, items, marker="box")
    svg.height = y+74
    svg.save("heldout-outcomes.svg")


# ---------------------------------------------------------------- figure 2
VARIANTS = (("package R", "#7a7a7a"), ("notch", ORANGE), ("envelope mean removed", BLUE))


def simulated_figure():
    with open(RESULTS/"whole_order_sim.csv", newline="", encoding="utf-8") as f:
        data = list(csv.DictReader(f))
    geoms = list(dict.fromkeys(r["geometry"] for r in data))
    warn = {r["geometry"]: r["warning"] == "True" for r in data}
    tot = {}
    for r in data:
        if r["set"] not in ("confirm", "fresh"):
            continue
        k = (r["variant"], r["geometry"])
        v = tot.setdefault(k, Counter())
        for c in ("valid", "wrong", "missed"):
            v[c] += int(r[c])
    per_variant = {v: sum(tot[(v, g)]["valid"] for g in geoms) for v, _ in VARIANTS}
    sums = {v: (sum(tot[(v, g)]["wrong"] for g in geoms), sum(tot[(v, g)]["missed"] for g in geoms))
            for v, _ in VARIANTS}
    bar, gap, group_gap, top = 9, 1, 14, 112
    label_w, panel_w, mid = 190, 245, 40
    height = top + len(geoms)*(3*bar+2*gap+group_gap) + 80
    desc = ("Grouped horizontal bars per simulated geometry, sets confirm and fresh summed, "
            f"{per_variant['package R']:,} windows per variant. Left: windows with a wrong component "
            "among the suspects; right: windows where the fault was missed. "
            + "; ".join(f"{v}: {w} wrong, {m} missed in total" for v, (w, m) in sums.items())
            + ". Geometries marked whole-order warning have a scored order or twice the rolling "
            "element order within 2.5 % of a whole shaft order, or races one whole order apart. "
            + "; ".join(f"{g}: " + ", ".join(f"{v} {tot[(v, g)]['wrong']} wrong / "
                                             f"{tot[(v, g)]['missed']} missed" for v, _ in VARIANTS)
                        for g in geoms) + ".")
    svg = Svg(760, height, "Simulated windows: wrong components and missed faults per geometry", desc)
    svg.text(20, 24, "Simulated windows per geometry: wrong components and missed faults",
             size=14, fill=INK, weight=600)
    svg.text(20, 44, f"Sets confirm + fresh, {per_variant['package R']:,} windows per variant "
             "(no healthy window raised a call in any variant).")
    legend(svg, 20, 70, [(v, c) for v, c in VARIANTS], marker="box")
    x0 = label_w
    x1 = x0 + panel_w + mid
    wmax = max(tot[k]["wrong"] for k in tot)
    mmax = max(tot[k]["missed"] for k in tot)
    xw = Scale(0, 160 if wmax <= 160 else wmax*1.05, x0, x0+panel_w)
    xm = Scale(0, 200 if mmax <= 200 else mmax*1.05, x1, x1+panel_w)
    svg.text(x0, top-12, "Windows with a wrong component", size=13, fill=INK, weight=600)
    svg.text(x1, top-12, "Windows with a missed fault", size=13, fill=INK, weight=600)
    y_end = top + len(geoms)*(3*bar+2*gap+group_gap)
    for xs, ticks in ((xw, range(0, 161, 40)), (xm, range(0, 201, 50))):
        for t in ticks:
            svg.line(xs(t), top-4, xs(t), y_end-group_gap+4, GRID)
            svg.text(xs(t), y_end+8, t, anchor="middle")
        svg.line(xs(0), top-4, xs(0), y_end-group_gap+4, "#c2c2c2")
    svg.text(xw(80), y_end+26, "Windows", anchor="middle")
    svg.text(xm(100), y_end+26, "Windows", anchor="middle")
    y = top
    for g in geoms:
        h = 3*bar+2*gap
        n = tot[("package R", g)]["valid"]
        if warn[g]:
            svg.text(20, y+h/2-2, g, fill=INK)
            svg.text(20, y+h/2+12, f"{n:,} windows, whole-order warning", size=10, fill=VERMILLION)
        else:
            svg.text(20, y+h/2-2, g, fill=INK)
            svg.text(20, y+h/2+12, f"{n:,} windows", size=10)
        for i, (v, colour) in enumerate(VARIANTS):
            yy = y + i*(bar+gap)
            for xs, key in ((xw, "wrong"), (xm, "missed")):
                val = tot[(v, g)][key]
                svg.rect(xs(0), yy, xs(val)-xs(0), bar, colour)
                svg.text(xs(val)+3, yy+bar-1, val, size=9, fill=INK2)
        y += h + group_gap
    svg.text(20, height-14, "Whole-order warning: analysis.geometry_warnings flags the geometry "
             "(2.5 % tolerance).", size=11)
    svg.save("simulated-wrong-missed.svg")


# ---------------------------------------------------------------- figure 3
def envelope_hz(x, fs=common.analysis.FS):
    sos = signal.butter(4, [2000, 4000], btype="bandpass", fs=fs, output="sos")
    env = np.abs(signal.hilbert(signal.sosfiltfilt(sos, x)))
    env = env - env.mean()
    w = np.hanning(len(env))
    a = np.abs(np.fft.rfft(env*w))*2/w.sum()
    return np.fft.rfftfreq(len(env), 1/fs), a


def find(cache, dataset, bearing, condition, measurement):
    for meta, arrays in common.load_cached(cache, dataset=dataset):
        if (meta["bearing"], meta["condition"], int(meta["measurement"])) == \
                (bearing, condition, measurement):
            return meta, arrays
    raise SystemExit(f"{dataset} {bearing} {condition} {measurement} not in the cache")


def paderborn_figure(cache):
    cases = [("N15_M07_F10", "1500 rpm (25 Hz shaft)"), ("N09_M07_F10", "900 rpm (15 Hz shaft)")]
    panel, gap, top = 170, 84, 126
    left, right = 74, 740
    height = top + 2*panel + gap + 70
    found = []
    for cond, _ in cases:
        meta, arrays = find(cache, "Paderborn", "K001", cond, 5)
        f, a = envelope_hz(arrays["x"])
        shaft = float(meta["rpm"])/60
        two_bsf = 2*analysis.orders(meta["geometry"])["BSF"]
        sel = (f >= 95) & (f <= 105)
        peak = float(f[sel][np.argmax(a[sel])])
        found.append((meta, f, a, shaft, two_bsf, peak))
    desc = ("Envelope spectra in Hz, 0 to 200 Hz, of the healthy Paderborn bearing K001, "
            "measurement 5 (tune split), band 2-4 kHz, Hann window. "
            + "; ".join(f"{m['condition']}: shaft {s:g} Hz, 2 x BSF = {o:.3f} orders = {o*s:.1f} Hz, "
                        f"window {o*s*.975:.1f} to {o*s*1.025:.1f} Hz, strongest line near 100 Hz at "
                        f"{p:.2f} Hz = order {p/s:.3f}" for m, _, _, s, o, p in found)
            + ". At 1500 rpm the 100 Hz line (twice the 50 Hz mains) lies inside the window of "
            "twice the rolling element order; at 900 rpm it is order 6.67 and lies on no scored "
            "window. Data: Paderborn KAt, CC BY-NC 4.0, non-commercial.")
    svg = Svg(760, height, "Healthy Paderborn K001: the 100 Hz line against twice the rolling element order",
              desc)
    svg.text(20, 24, "Healthy bearing K001: a 100 Hz line, twice the 50 Hz mains, in the envelope",
             size=14, fill=INK, weight=600)
    svg.text(20, 44, "Envelope spectrum in Hz, 2–4 kHz band, measurement 5 at two speeds. "
             "Non-commercial data (CC BY-NC 4.0).")
    svg.rect(20, 62, 12, 12, BSF_FILL, rx=2, opacity=.35)
    svg.text(38, 72, "window of 2 × rolling element order (3.993 orders ± 2.5 %)", fill=INK)
    svg.line(420, 68, 438, 68, VERMILLION, 1.5, dash="4 3")
    svg.text(444, 72, "100 Hz = 2 × 50 Hz mains", fill=INK)
    x = Scale(0, 200, left, right)
    for i, ((meta, f, a, shaft, two_bsf, peak), (_, title)) in enumerate(zip(found, cases)):
        y0 = top + i*(panel+gap)
        sel = f <= 200
        amax = float(a[sel & (f >= 5)].max())
        y = Scale(0, amax*1.1, y0+panel, y0)
        lo, hi = two_bsf*shaft*.975, two_bsf*shaft*1.025
        svg.rect(x(lo), y0, x(hi)-x(lo), panel, BSF_FILL, opacity=.3)
        step = nice(amax/4)
        ticks = [k*step for k in range(int(amax*1.1/step)+1)]
        frame(svg, x, y, range(0, 201, 25), ticks, yfmt=lambda v: f"{v*1000:.0f}",
              xlabel="Frequency in the envelope (Hz)" if i == 1 else "",
              ylabel="Amplitude (mg)", ylabel_dx=50)
        svg.line(x(100), y0, x(100), y0+panel, VERMILLION, 1.5, dash="4 3")
        pts = [(x(fv), y(min(av, amax*1.1))) for fv, av in zip(f[sel], a[sel])]
        svg.polyline(pts, INK, 1)
        svg.text(left, y0-26, f"{title}, condition {meta['condition']}", size=13, fill=INK, weight=600)
        if i == 0:
            note = (f"Window {lo:.1f}–{hi:.1f} Hz holds the 100 Hz line ({peak:.2f} Hz = order "
                    f"{peak/shaft:.3f}): a false rolling element call.")
        else:
            note = (f"Window {lo:.1f}–{hi:.1f} Hz; the 100 Hz line ({peak:.2f} Hz) is order "
                    f"{peak/shaft:.2f} and lies on no scored window.")
        svg.text(left, y0-9, note)
        print(f"{meta['id']}: 100 Hz peak at {peak:.3f} Hz = order {peak/shaft:.3f}, "
              f"2xBSF window {lo:.2f}-{hi:.2f} Hz")
    svg.save("paderborn-100hz-line.svg")


BSF_FILL = "#009e73"


def nice(v):
    """A round tick step near v."""
    e = 10**np.floor(np.log10(v))
    for m in (1, 2, 2.5, 5, 10):
        if m*e >= v:
            return float(m*e)
    return float(10*e)


# ---------------------------------------------------------------- figure 4
def ottawa_figure(cache):
    cases = [("O", "Outer race fault (O)"), ("H", "Healthy (H)")]
    panel, gap, top = 160, 84, 126
    left, right = 74, 740
    height = top + 2*panel + gap + 70
    loaded = [find(cache, "Ottawa", b, "profile A", 1) for b, _ in cases]
    o = analysis.orders(loaded[0][0]["geometry"])
    env, rev = loaded[0][1]["envelope_g"], int(loaded[0][0]["revolutions"])
    axis = np.arange(len(env))/rev
    sel = (axis >= 3.2) & (axis <= 3.5)
    carrier = float(axis[sel][np.argmax(env[sel])])
    near = (axis >= carrier+2-.15) & (axis <= carrier+2+.15)
    side = float(axis[near][np.argmax(env[near])])
    desc = ("Envelope order spectra (cached, 2-4 kHz band, encoder speed, log amplitude) of the "
            "Ottawa ER16K records O (outer race fault) and H (healthy), profile A, trial 1, "
            "orders 0 to 12. Shaded: kinematic outer race window "
            f"{o['BPFO']:.3f} ± 2.5 % and inner race window {o['BPFI']:.3f} ± 2.5 %. The outer race "
            f"record has its strongest line between orders 3.2 and 3.5 at {carrier:.3f}, below the "
            f"outer race window, with sidebands at {carrier-2:.3f} and {carrier+2:.3f}; the strongest "
            f"line near the upper one lies at {side:.3f}, inside the inner race window. The healthy "
            "record is drawn with the same windows for comparison.")
    svg = Svg(760, height, "Ottawa outer race fault: the line lies below the kinematic window", desc)
    svg.text(20, 24, "Ottawa outer race fault: the line sits at order "
             f"{carrier:.2f}, below the kinematic {o['BPFO']:.3f}", size=14, fill=INK, weight=600)
    svg.text(20, 44, "Envelope order spectra, profile A, trial 1, 2–4 kHz band, encoder speed. "
             "The line in the inner race window is its +2 sideband.")
    svg.rect(20, 62, 12, 12, BLUE, rx=2, opacity=.35)
    svg.text(38, 72, "outer race window ± 2.5 %", fill=INK)
    svg.rect(220, 62, 12, 12, ORANGE, rx=2, opacity=.45)
    svg.text(238, 72, "inner race window ± 2.5 %", fill=INK)
    svg.line(420, 68, 438, 68, VERMILLION, 1.5, dash="4 3")
    svg.text(444, 72, "observed line and its ± 2 order sidebands", fill=INK)
    x = Scale(0, 12, left, right)
    for i, ((meta, arrays), (_, title)) in enumerate(zip(loaded, cases)):
        e = arrays["envelope_g"]
        r = int(meta["revolutions"])
        ax = np.arange(len(e))/r
        y0 = top + i*(panel+gap)
        keep = ax <= 12
        floor = float(np.median(e[keep & (e > 0)]))
        lo, hi = floor/3, float(e[keep & (ax > .5)].max())*2
        y = Scale(lo, hi, y0+panel, y0, log=True)
        for key, colour, op in (("BPFO", BLUE, .3), ("BPFI", ORANGE, .4)):
            c = o[key]
            svg.rect(x(c*.975), y0, x(c*1.025)-x(c*.975), panel, colour, opacity=op)
        decades = [10.0**k for k in range(int(np.ceil(np.log10(lo))), int(np.floor(np.log10(hi)))+1)]
        frame(svg, x, y, range(13), decades, yfmt=lambda v: f"{v:g}",
              xlabel="Order (multiples of shaft speed)" if i == 1 else "",
              ylabel="Amplitude (g, log)", ylabel_dx=56)
        if i == 0:
            for pos, text in ((carrier-2, "−2"), (carrier, f"{carrier:.2f}"), (carrier+2, "+2")):
                svg.line(x(pos), y0, x(pos), y0+panel, VERMILLION, 1.2, dash="4 3")
                svg.text(x(pos)-3, y0+12, text, size=11, fill=VERMILLION, anchor="end")
        pts = [(x(v), y(max(a, lo))) for v, a in zip(ax[keep], e[keep])]
        svg.polyline(pts, INK, 1)
        svg.text(left, y0-26, f"{title}, mean {float(meta['rpm']):.0f} rpm", size=13, fill=INK,
                 weight=600)
        if i == 0:
            note = (f"Strongest line between 3.2 and 3.5 at order {carrier:.3f}; "
                    f"its +2 sideband ({side:.3f}) falls in the inner race window.")
        else:
            note = "Healthy bearing, same profile and trial, same windows."
        svg.text(left, y0-9, note)
    print(f"Ottawa O profile A trial 1: carrier at order {carrier:.3f}, -2 at {carrier-2:.3f}, "
          f"+2 at {carrier+2:.3f} (strongest line near +2: {side:.3f}); "
          f"BPFO {o['BPFO']:.3f}, BPFI {o['BPFI']:.3f}")
    svg.save("ottawa-outer-race.svg")
    return carrier


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cache", required=True, help="record cache from build_cache.py")
    args = parser.parse_args()
    cache = common.cache_dir(args.cache)
    counts = heldout_counts(heldout_rows(cache))
    write_counts(counts)
    for d, t, run, c in counts:
        print(f"{d:10} {t:9} {dict(RUNS)[run]:22} n={sum(c.values()):3} "
              + " ".join(f"{o}={c[o]}" for o in OUTCOMES if c[o]))
    heldout_figure(counts)
    simulated_figure()
    paderborn_figure(cache)
    ottawa_figure(cache)


if __name__ == "__main__":
    main()
