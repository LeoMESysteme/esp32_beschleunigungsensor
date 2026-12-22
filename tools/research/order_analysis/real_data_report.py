"""Tables and figures of docs/research/real-bearing-data.md from the CSV
files that real_data.py writes.

    python real_data_report.py [--paderborn <folder with K001/ KA04/ KI18/>]

Prints the Markdown tables. Writes the SVG figures to docs/research/figures/real-bearings/.
With --paderborn it also draws example envelope order spectra, which needs
the records (they stay outside Git; run with python -I).
Paderborn figures and tables are under CC BY-NC 4.0 (non-commercial).
"""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # -I leaves the script folder off sys.path

import figures as fg                                  # noqa: E402
from figures import Svg, Scale, frame, legend, INK, INK2, GRID, COLOUR, NAME  # noqa: E402

fg.OUT = HERE.parents[2] / "docs" / "research" / "figures" / "real-bearings"
KEYS = ("BPFO", "BPFI", "BSF", "FTF")
OUTCOMES = ("correct", "correct+extra", "wrong", "missed", "false", "quiet", "invalid")
SHADE = {"correct": "#00b894", "correct+extra": "#7fd8c3", "wrong": "#e0533d",
         "missed": "#b8b8b8", "false": "#e0533d", "quiet": "#00b894", "invalid": "#eeeeee"}
LABEL = {"correct": "right part only", "correct+extra": "right part and another",
         "wrong": "wrong part only", "missed": "no suspect", "false": "false call",
         "quiet": "no suspect (correct)", "invalid": "invalid"}
HELD_OUT = range(11, 21)    # Paderborn measurements kept out of every choice


DATA = HERE/"real_data"


def rows(name):
    with open(DATA/name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def pick(data, **want):
    return [r for r in data if all(r.get(k) == str(v) for k, v in want.items())]


def counts(data):
    c = Counter(r["outcome"] for r in data)
    return c, len(data)


def cell(c, n, healthy=False):
    if healthy:
        return f"{c['false']} of {n}"
    return f"{c['correct']} / {c['correct+extra']} / {c['wrong']} / {c['missed']}"


def table(head, body):
    out = ["| " + " | ".join(head) + " |",
           "| " + " | ".join("---" if i == 0 else "---:" for i in range(len(head))) + " |"]
    out += ["| " + " | ".join(str(v) for v in r) + " |" for r in body]
    return "\n".join(out)


# ---------------------------------------------------------------- CWRU
def cwru_tables(data):
    out = []
    body = []
    for r in pick(data, speed_method="nominal", band_method="fixed", rule="R"):
        k = pick(data, bearing=r["bearing"], speed_method="nominal", band_method="kurtosis",
                 rule="R")[0]
        t = pick(data, bearing=r["bearing"], speed_method="tacholess_constant",
                 band_method="fixed", rule="R")
        t = t[0] if t else {}
        exp = r["expected"]
        body.append([r["bearing"], r["fault"], f"{float(r['rpm']):.0f}", r["window_s"],
                     exp or "none",
                     r["suspects"] or "none", f"{float(r[f'db_{exp}']):.1f}" if exp else "",
                     r["outcome"], f"{k['band']} Hz: {k['suspects'] or 'none'} ({k['outcome']})",
                     f"{float(t['rpm']):.0f} rpm: {t['outcome']}" if t.get("rpm") else t.get("reason", "")])
    out.append(table(["File", "Fault", "rpm", "Window s", "Expected", "Suspects, 2–4 kHz",
                      "Expected dB", "Outcome", "Kurtosis band", "Tacholess (constant)"], body))
    return "\n".join(out)


# ---------------------------------------------------------------- Paderborn
CONDITIONS = ("N15_M07_F10", "N09_M07_F10", "N15_M01_F10", "N15_M07_F04")


def paderborn_tables(data):
    out = []
    for speed in ("nominal", "measured", "refined", "tacholess", "tacholess_constant"):
        for band in ("fixed", "kurtosis"):
            for rule in ("R", "notch"):
                sel = pick(data, speed_method=speed, band_method=band, rule=rule)
                if not sel:
                    continue
                body = []
                for cond in CONDITIONS + ("all",):
                    line = [cond.replace("_", " ")]
                    for b in ("KA04", "KI18", "K001"):
                        part = [r for r in sel if r["bearing"] == b and cond in (r["condition"], "all")]
                        c, n = counts(part)
                        line.append(cell(c, n, b == "K001") + (f" ({c['invalid']} invalid)" if c["invalid"] else ""))
                    body.append(line)
                out.append(f"\n**speed {speed}, band {band}, rules {rule}**  (right only / right + other / wrong / none; healthy: false calls)\n")
                out.append(table(["Condition", "KA04 outer", "KI18 inner", "K001 healthy"], body))
    return "\n".join(out)


def suspects_by_component(data, **want):
    c = Counter()
    for r in pick(data, **want):
        c.update(r["suspects"].split())
    return c


def modulation(data):
    """Lines on whole orders: which suspects lie there, per bearing."""
    out = []
    body = []
    for b in ("K001", "KA04", "KI18"):
        for rule in ("R", "notch"):
            sel = pick(data, bearing=b, speed_method="nominal", band_method="fixed", rule=rule)
            n = len(sel)
            s = Counter()
            for r in sel:
                for k in r["suspects"].split():
                    s[k + (" on whole order" if r[f"whole_{k}"] == "1" else "")] += 1
            low = [sorted(float(r[f"db_order{k}"]) for r in sel) for k in (1, 2, 3)]
            med = " / ".join(f"{v[len(v)//2]:.0f}" for v in low)
            body.append([b, rule, n, med, ", ".join(f"{k} {v}" for k, v in sorted(s.items())) or "none"])
    out.append(table(["Bearing", "Rules", "Records", "Median dB at orders 1 / 2 / 3", "Suspects"], body))
    return "\n".join(out)


def shaft(data, label):
    """How often the shaft comb owns a component, and the expected one."""
    body = []
    for b in sorted({r["bearing"] for r in data}):
        sel = pick(data, bearing=b, speed_method="nominal", band_method="fixed", rule="R")
        owned = Counter()
        expected_owned = 0
        for r in sel:
            o = json.loads(r["owners"]) if r.get("owners") else {}
            for k, v in o.items():
                if v == "shaft":
                    owned[k] += 1
                    expected_owned += k == r["expected"]
        body.append([b, len(sel), ", ".join(f"{k} {v}" for k, v in sorted(owned.items())) or "none",
                     expected_owned])
    return table([label, "Records", "Components owned by the shaft comb", "Of these the faulty part"], body)


def grid(data, healthy, faults, held_out=None):
    """Per band: right part only, and false calls on the healthy bearing."""
    bands = sorted({r["band"] for r in data}, key=lambda b: tuple(map(int, b.split("-"))))
    res = {}
    for band in bands:
        sel = [r for r in data if r["band"] == band]
        if held_out is not None:
            sel = [r for r in sel if (int(r["measurement"]) in HELD_OUT) == held_out]
        line = {}
        for b in faults:
            c, n = counts([r for r in sel if r["bearing"] == b])
            line[b] = (c["correct"], c["correct"]+c["correct+extra"], n)
        c, n = counts([r for r in sel if r["bearing"] in healthy])
        line["healthy"] = (c["false"], n)
        res[band] = line
    return res


def grid_choice(res, faults):
    """Band with the most right-only calls minus false calls (selection half)."""
    def value(line):
        return sum(line[b][0]/line[b][2] for b in faults)/len(faults) - line["healthy"][0]/line["healthy"][1]
    return max(res, key=lambda band: value(res[band]))


def grid_table(res, faults):
    body = []
    for band, line in res.items():
        body.append([band] + [f"{line[b][0]} ({line[b][1]}) of {line[b][2]}" for b in faults]
                    + [f"{line['healthy'][0]} of {line['healthy'][1]}"])
    return table(["Band Hz"] + [f"{b} right only (right at all)" for b in faults] + ["Healthy false calls"], body)


def native(data):
    body = []
    for b in sorted({r["bearing"] for r in data}):
        sel = [r for r in data if r["bearing"] == b]
        c = Counter(r["best_band"] for r in sel)
        k = sorted(float(r["kurtosis_best"]) for r in sel)
        f = sorted(float(r["kurtosis_2_4k"]) for r in sel)
        body.append([b, len(sel), ", ".join(f"{band} ({n})" for band, n in c.most_common(3)),
                     f"{k[len(k)//2]:.2f}", f"{f[len(f)//2]:.2f}"])
    return table(["Bearing", "Records", "Most impulsive band at the original rate (count)",
                  "Median kurtosis there", "Median kurtosis 2–4 kHz"], body)


# ---------------------------------------------------------------- generic
def top(r):
    """The strongest suspect is (one of) the damaged part(s)."""
    return bool(r.get("verdict")) and r["verdict"] in r.get("expected", "").split()


def matrix(data, rows_key, cols_key, row_order, col_order):
    """Outcome counts per cell: right only / right + other / wrong / none
    [top], or false calls for healthy cells."""
    body = []
    for rv in row_order:
        line = [rv]
        for cv in col_order:
            part = [r for r in data if r[rows_key] == rv and r[cols_key] == cv]
            if not part:
                line.append("")
                continue
            c, n = counts(part)
            if not part[0]["expected"]:
                text = f"{c['false']} of {n}"
            else:
                text = cell(c, n) + f" [{sum(top(r) for r in part)}]"
            if c["invalid"]:
                text += f" ({c['invalid']} invalid)"
            line.append(text)
        body.append(line)
    return body


def setups(data, speeds, bands=("fixed", "kurtosis"), rules=("R", "notch")):
    for speed in speeds:
        for band in bands:
            for rule in rules:
                sel = pick(data, speed_method=speed, band_method=band, rule=rule)
                if sel:
                    yield f"speed {speed}, band {band}, rules {rule}", sel


def ottawa_tables(data):
    out = []
    faults = [f for f in "HIOBC" if any(r["bearing"] == f for r in data)]
    for title, sel in setups(data, ("encoder", "encoder2", "encoder4", "encoder8", "encoder16",
                                    "nominal", "tacholess", "tacholess_constant"), rules=("R",)):
        out.append(f"\n**{title}** (per profile, 3 trials: right only / right + other / wrong / none [strongest suspect right]; healthy: false calls)\n")
        out.append(table(["Fault"] + [f"profile {p}" for p in "ABCD"],
                         matrix(sel, "bearing", "condition", faults, [f"profile {p}" for p in "ABCD"])))
    return "\n".join(out)


def uored_tables(data):
    out = []
    for r in data:
        r["kind"] = r["bearing"].split("_")[0] if r["expected"] else "H"
    for title, sel in setups(data, ("nominal", "refined", "tacholess", "tacholess_constant")):
        out.append(f"\n**{title}** (5 bearings per fault: right only / right + other / wrong / none [strongest suspect right]; healthy: false calls of 20)\n")
        out.append(table(["Fault", "healthy (_0)", "developing (_1)", "faulty (_2)"],
                         matrix(sel, "kind", "condition", ["H", "I", "O", "B", "C"],
                                ["healthy", "developing", "faulty"])))
    return "\n".join(out)


def speed_check(data, label):
    """Tacholess speed against the reference speed of each record."""
    method = "encoder" if pick(data, speed_method="encoder") else "nominal"
    ref = {(r["bearing"], r["condition"], r["measurement"]): float(r["rpm"])
           for r in pick(data, speed_method=method, band_method="fixed", rule="R") if r.get("rpm")}
    body = []
    for method in ("refined", "tacholess", "tacholess_constant"):
        sel = pick(data, speed_method=method, band_method="fixed", rule="R")
        if not sel:
            continue
        err = [abs(float(r["rpm"])/ref[(r["bearing"], r["condition"], r["measurement"])]-1)*100
               for r in sel if r.get("rpm") and (r["bearing"], r["condition"], r["measurement"]) in ref]
        invalid = sum(r["outcome"] == "invalid" for r in sel)
        err.sort()
        body.append([method, len(sel), invalid,
                     f"{err[len(err)//2]:.2f}" if err else "", sum(e > 1 for e in err)])
    return table([label, "Records", "Invalid", "Median speed error %", "Error above 1 %"], body)


# ---------------------------------------------------------------- figures
def outcome_figure(data):
    """Stacked bars: Paderborn outcomes per bearing for four set-ups."""
    setups = [("nominal", "fixed", "R", "Package R, 2–4 kHz"),
              ("nominal", "fixed", "notch", "With whole-order notch, 2–4 kHz"),
              ("nominal", "kurtosis", "R", "Package R, kurtosis band"),
              ("nominal", "kurtosis", "notch", "Notch, kurtosis band")]
    bearings = [("KA04", "Outer ring pitting (KA04)"), ("KI18", "Inner ring pitting (KI18)"),
                ("K001", "Healthy (K001)")]
    left, width, bar, gap, top = 250, 470, 16, 6, 96
    height = top + len(bearings)*(len(setups)*(bar+gap)+34) + 70
    svg = Svg(760, height, "Paderborn 6203: outcome per record, 80 records per bearing",
              "Stacked bars per bearing and set-up. Speed from the condition name. "
              "Data: Paderborn KAt data set, CC BY-NC 4.0.")
    svg.text(20, 24, "Paderborn 6203, real damage: what the diagnosis said in each 3.9 s record",
             size=14, fill=INK, weight=600)
    svg.text(20, 44, "80 records per bearing (4 operating conditions × 20), speed from the "
             "condition name. Non-commercial data (CC BY-NC 4.0).")
    x = Scale(0, 80, left, left+width)
    y = top
    mark = len(svg.body)     # grid lines go below the bars
    for b, title in bearings:
        svg.text(20, y+4, title, size=13, fill=INK, weight=600)
        y += 14
        for speed, band, rule, label in setups:
            sel = pick(data, bearing=b, speed_method=speed, band_method=band, rule=rule)
            c = Counter(r["outcome"] for r in sel)
            svg.text(left-8, y+bar-4, label, anchor="end")
            pos = 0
            for o in OUTCOMES:
                if c[o]:
                    svg.rect(x(pos), y, x(pos+c[o])-x(pos), bar, SHADE[o])
                    if c[o] >= 4:
                        svg.text((x(pos)+x(pos+c[o]))/2, y+bar-4, c[o], size=11, anchor="middle",
                                 fill="#ffffff" if o in ("correct", "wrong", "false", "quiet") else INK)
                    pos += c[o]
            y += bar+gap
        y += 20
    body, svg.body = svg.body, []
    for t in (0, 20, 40, 60, 80):
        svg.line(x(t), top+8, x(t), y-14, GRID)
        svg.text(x(t), y, t, anchor="middle")
    svg.body = body[:mark] + svg.body + body[mark:]
    svg.text(x(40), y+18, "Records", anchor="middle")
    items = [(LABEL[o], SHADE[o]) for o in ("correct", "correct+extra", "wrong", "missed")]
    items[2] = ("wrong part only, or false call (healthy)", SHADE["wrong"])
    legend(svg, 20, height-14, items, marker="box")
    svg.save("paderborn-outcomes.svg")


def open_figure(cw, ot, uo):
    """Stacked bars in per cent: outcomes on the three openly licensed data sets."""
    faults = (("BPFI", "inner race"), ("BPFO", "outer race"), ("BSF", "ball"), ("FTF", "cage"))
    groups = [("CWRU 6205, seeded faults, constant speed, file speed", cw,
               dict(speed_method="nominal", band_method="fixed", rule="R"),
               [("faulty files", lambda r: r["expected"]), ("normal file", lambda r: not r["expected"])]),
              ("Ottawa ER16K, seeded faults, varying speed, encoder 1 pulse/rev", ot,
               dict(speed_method="encoder", band_method="fixed", rule="R"),
               [(name, lambda r, k=k: r["expected"] == k) for k, name in faults[:3]] +
               [("combined", lambda r: " " in r["expected"]), ("healthy", lambda r: not r["expected"])]),
              ("Ottawa, same records, mean speed instead of the encoder", ot,
               dict(speed_method="nominal", band_method="fixed", rule="R"),
               [("all faulty", lambda r: r["expected"])]),
              ("UORED 6203 (assumed), faults developed in operation, file speed", uo,
               dict(speed_method="nominal", band_method="fixed", rule="R"),
               [(name, lambda r, k=k: r["expected"] == k) for k, name in faults] +
               [("healthy", lambda r: not r["expected"])])]
    left, width, bar, gap, top = 200, 520, 16, 6, 84
    n_rows = sum(len(g[3]) for g in groups)
    height = top + n_rows*(bar+gap) + len(groups)*34 + 70
    svg = Svg(760, height, "Outcome per record on CWRU, Ottawa and UORED",
              "Stacked bars in per cent of the records per row, record counts on the bars. "
              "Band 2-4 kHz, package R rules.")
    svg.text(20, 24, "Openly licensed data: what the diagnosis said per record (2–4 kHz, package R)",
             size=14, fill=INK, weight=600)
    svg.text(20, 44, "Share of the records in each row; the numbers on the bars are record counts. "
             "Healthy rows: green is quiet, red a false call.")
    x = Scale(0, 100, left, left+width)
    y = top
    mark = len(svg.body)
    for title, data, want, parts in groups:
        svg.text(20, y+4, title, size=13, fill=INK, weight=600)
        y += 14
        sel = pick(data, **want)
        for label, test in parts:
            c = Counter(r["outcome"] for r in sel if test(r))
            n = sum(c.values())
            svg.text(left-8, y+bar-4, f"{label} ({n})", anchor="end")
            pos = 0
            for o in OUTCOMES:
                if c[o]:
                    w = 100*c[o]/n
                    svg.rect(x(pos), y, x(pos+w)-x(pos), bar, SHADE[o])
                    if w >= 6:
                        svg.text(x(pos+w/2), y+bar-4, c[o], size=11, anchor="middle",
                                 fill=INK if o in ("correct+extra", "missed", "invalid") else "#ffffff")
                    pos += w
            y += bar+gap
        y += 20
    body, svg.body = svg.body, []
    for t in (0, 25, 50, 75, 100):
        svg.line(x(t), top+8, x(t), y-14, GRID)
        svg.text(x(t), y, f"{t} %", anchor="middle")
    svg.body = body[:mark] + svg.body + body[mark:]
    items = [(LABEL[o], SHADE[o]) for o in ("correct", "correct+extra", "wrong", "missed", "invalid")]
    items[2] = ("wrong part only, or false call", SHADE["wrong"])
    legend(svg, 20, height-14, items, marker="box")
    svg.save("open-data-outcomes.svg")


def spectra_figure(folder, data):
    """Envelope order spectra of three held-out records with the score windows.
    For each bearing the first held-out record at 1500 rpm, 0.7 Nm, 1000 N
    where the package R rules give the typical outcome of the bearing."""
    import numpy as np
    import real_data as rd
    from analysis import analyse
    cases = [("K001", "false", "Healthy (K001): a lone line at exactly 4.000 inside the rolling element window"),
             ("KA04", "correct", "Outer ring pitting (KA04): line at 3.052, harmonics at 6.10 and 9.16"),
             ("KI18", "correct+extra", "Inner ring pitting (KI18): 4.93 with shaft sidebands, lines on 1, 2 and 3")]
    chosen = {}
    for b, outcome, _ in cases:
        for r in sorted(pick(data, bearing=b, condition="N15_M07_F10", speed_method="nominal",
                             band_method="fixed", rule="R"), key=lambda r: int(r["measurement"])):
            if int(r["measurement"]) in HELD_OUT and r["outcome"] == outcome:
                chosen[b] = r["measurement"]
                break
    panel, gap, top = 120, 70, 140
    svg = Svg(760, top + 3*panel + 2*gap + 70,
              "Envelope order spectra of three Paderborn records",
              "Envelope order spectra, 2–4 kHz band, condition N15_M07_F10, held-out measurements, "
              "log amplitude. Coloured bands are the score windows. Data: Paderborn KAt, CC BY-NC 4.0.")
    svg.text(20, 24, "Envelope order spectra of three real records (6203, 1500 rpm, 3.9 s)",
             size=14, fill=INK, weight=600)
    svg.text(20, 44, "Band 2–4 kHz, speed from the condition name, measurement " +
             ", ".join(f"{chosen[b]} ({b})" for b, _, _ in cases) + ". Non-commercial data (CC BY-NC 4.0).")
    left, right = 74, 740
    x = Scale(0, 11, left, right)
    lx = 20
    for k in ("BPFO", "BPFI", "BSF"):
        svg.rect(lx, 62, 12, 12, COLOUR[k], rx=2, opacity=.35)
        svg.text(lx+18, 72, f"{NAME[k]} window", fill=INK)
        lx += 150
    svg.line(lx, 68, lx+18, 68, INK2, 1, dash="3 3")
    svg.text(lx+24, 72, "whole shaft order", fill=INK)
    for i, (b, _, title) in enumerate(cases):
        path = Path(folder)/b/f"N15_M07_F10_{b}_{chosen[b]}.mat"
        rec = rd.load_paderborn(path)
        xs = rd.to_node_rate(rec["x"], rec["fs"])
        r = analyse(xs, rd.uniform(len(xs), rec["rpm"]), 1, geometry=rec["geometry"])
        env = np.asarray(r["spectrum"]["envelope_g"])
        rev = round(1/r["spectrum"]["step"])
        y0 = top + i*(panel+gap)
        floor = float(np.median(env[env > 0]))
        lo, hi = floor/3, float(env.max())*2
        y = Scale(lo, hi, y0+panel, y0, log=True)
        for k in ("BPFO", "BPFI", "BSF"):
            o = r["components"][k]["order"]
            for m in ((1, 2) if k == "BSF" else (1,)):
                half = max(.025*m*o, .65/rev)
                svg.rect(x(m*o-half), y0, x(m*o+half)-x(m*o-half), panel, COLOUR[k], opacity=.25)
        for w in range(1, 12):
            svg.line(x(w), y0, x(w), y0+panel, INK2, .8, dash="3 3", opacity=.6)
        frame(svg, x, y, range(12) if i == 2 else [], [],
              xlabel="Order (multiples of shaft speed)" if i == 2 else "")
        pts = [(x(j/rev), y(max(v, lo))) for j, v in enumerate(env) if j/rev <= 11]
        svg.polyline(pts, INK, 1)
        svg.text(left, y0-24, title, size=13, fill=INK, weight=600)
        sus = [k for k in KEYS if r["components"][k]["suspect"]]
        note = ("Package R suspects: " + ", ".join(
            f"{NAME[k].lower()} {r['components'][k]['score_db']:.1f} dB" for k in sus)) if sus \
            else "Package R: no suspect"
        notched = pick(data, bearing=b, condition="N15_M07_F10", measurement=chosen[b],
                       speed_method="nominal", band_method="fixed", rule="notch")[0]
        named = ", ".join(NAME[k].lower() for k in notched["suspects"].split())
        note += f". With the notch: {named or 'no suspect'}."
        svg.text(left, y0-8, note)
    svg.save("paderborn-spectra.svg")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--paderborn", help="folder with K001/, KA04/, KI18/ for the spectra figure")
    parser.add_argument("--data", default=str(HERE/"real_data"), help="folder with the CSV files")
    args = parser.parse_args()
    global DATA
    DATA = Path(args.data)
    cw, pb = rows("cwru_records.csv"), rows("paderborn_records.csv")
    print("## CWRU\n")
    print(cwru_tables(cw))
    print("\n## Paderborn (CC BY-NC 4.0)\n")
    print(paderborn_tables(pb))
    print("\n## Modulation lines, Paderborn\n")
    print(modulation(pb))
    print("\n## Shaft comb\n")
    print(shaft(cw, "CWRU file"))
    print()
    print(shaft(pb, "Paderborn bearing"))
    print("\n## Band grid\n")
    g_pb = [r for r in pb if r["band_method"] == "grid"]
    sel = grid(g_pb, ("K001",), ("KA04", "KI18"), held_out=False)
    test = grid(g_pb, ("K001",), ("KA04", "KI18"), held_out=True)
    best = grid_choice(sel, ("KA04", "KI18"))
    print("Paderborn, selection half (measurements 1–10):\n")
    print(grid_table(sel, ("KA04", "KI18")))
    print(f"\nChosen on the selection half: {best} Hz. Held-out half (11–20):\n")
    print(grid_table(test, ("KA04", "KI18")))
    g_cw = [r for r in cw if r["band_method"] == "grid"]
    print("\nCWRU (in-sample, 8 files):\n")
    print(grid_table(grid(g_cw, ("98",), ("106", "210", "131", "235", "145", "223", "3007")),
                     ("106", "210", "131", "235", "145", "223", "3007")))
    print("\n## Kurtogram at the original rate\n")
    print(native(rows("cwru_native.csv")))
    print()
    print(native(rows("paderborn_native.csv")))
    nat = [r for r in pb + cw if r.get("band_method", "").startswith("native")]
    if nat:
        print("\nShifted native band, nominal speed:\n")
        for b in sorted({r["bearing"] for r in nat}):
            c = Counter(r["outcome"] for r in nat if r["bearing"] == b)
            print(f"- {b}: {dict(c)}")
    for name, fn in (("ottawa", ottawa_tables), ("uored", uored_tables)):
        if (DATA/f"{name}_records.csv").exists():
            d = rows(f"{name}_records.csv")
            print(f"\n## {name}\n")
            print(fn([r for r in d if r.get("band_method") != "grid"]))
            print()
            print(speed_check(d, name))
            print()
            print(shaft(d, name))
            print()
            print(native(rows(f"{name}_native.csv")))
            g = [r for r in d if r.get("band_method") == "grid"]
            faulty = sorted({r["bearing"] for r in g if r["expected"]})
            healthy = sorted({r["bearing"] for r in g if not r["expected"]})
            if name == "uored":
                for r in g:
                    if not r["expected"]:
                        r["bearing"] = "healthy"
                faulty = sorted({r["bearing"].split("_")[0] for r in g if r["expected"]})
                for r in g:
                    if r["expected"]:
                        r["bearing"] = r["bearing"].split("_")[0]
                healthy = ["healthy"]
            print(f"\n{name} band grid (in-sample):\n")
            print(grid_table(grid(g, healthy, faulty), faulty))
    print("\n## CWRU strongest suspect right:", sum(top(r) for r in pick(cw, speed_method="nominal", band_method="fixed", rule="R")))
    for b in ("KA04", "KI18"):
        sel = pick(pb, bearing=b, speed_method="nominal", band_method="fixed", rule="R")
        print(f"Paderborn {b} strongest suspect right (R, fixed, nominal): {sum(top(r) for r in sel)} of {len(sel)}")
    outcome_figure(pb)
    if (DATA/"ottawa_records.csv").exists() and (DATA/"uored_records.csv").exists():
        open_figure(cw, rows("ottawa_records.csv"), rows("uored_records.csv"))
    if args.paderborn:
        spectra_figure(args.paderborn, pb)


if __name__ == "__main__":
    main()
