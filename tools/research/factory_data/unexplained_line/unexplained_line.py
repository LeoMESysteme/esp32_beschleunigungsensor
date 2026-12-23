"""Notice "strong line that fits no part": rule and test of PROTOCOL.md.

    python -I unexplained_line.py <docs/lokal/datasets>

Writes records.csv (strongest unexplained line per record) and summary.csv
beside this file. The signals stay outside Git.
"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import numpy as np                              # noqa: E402
import chain                                    # noqa: E402
from chain import analysis, rd                  # noqa: E402
from run_records import lower_band, windows, write     # noqa: E402

LIMIT_DB, LIMITS = 20., (16., 20., 24.)
FIRST = .9                      # orders, start of the search
MULTIPLES = dict(BPFO=3, BPFI=3, BSF=4, FTF=3)
FACTORS = (.92, .94, 1.06, 1.08)
NEED, OF = 3, 5


def contrast_at(env, axis, rev, i):
    """dB of line i over the median of its surroundings, as analysis.contrast()."""
    q = axis[i]
    half = max(.025*q, .65/rev)
    d = np.abs(axis-q)
    side = (d > half+2/rev) & (d < half+1.5) & (axis > .1)
    floor = max(1e-8, float(np.median(env[side])))
    return 20*math.log10(max(env[i], floor)/floor)


def explained(env, axis, rev, nominal):
    """True for every line that a part or a sideband of it accounts for."""
    known = np.zeros(len(env), bool)
    for part, most in MULTIPLES.items():
        for m in range(1, most+1):
            order = m*nominal[part]
            near = np.abs(axis-order) <= max(.025*order, .65/rev)
            if not near.any():
                continue
            known |= near
            top = int(np.flatnonzero(near)[np.argmax(env[near])])
            if axis[top] <= .1 or contrast_at(env, axis, rev, top) < analysis.EVIDENCE_DB:
                continue
            for step in (1., nominal["FTF"]):
                for n in (-2, -1, 1, 2):
                    known |= np.abs(axis-(axis[top]+n*step)) <= 2/rev
    return known


def strongest(env, rev, nominal):
    """(contrast in dB, order) of the strongest line that fits no part."""
    axis = np.arange(len(env))/rev
    peak = np.zeros(len(env), bool)
    peak[1:-1] = (env[1:-1] > env[:-2]) & (env[1:-1] >= env[2:])
    lines = np.flatnonzero(peak & (axis >= FIRST) & ~explained(env, axis, rev, nominal))
    if not len(lines):
        return 0., 0.
    return max((contrast_at(env, axis, rev, i), float(axis[i])) for i in lines)


def text(order, rev):
    whole = round(order)
    return "speed" if whole and abs(order-whole) <= max(.005*order, 1.5/rev) else "bearing data"


def record(group, unit, name, time, x, fs, rpm, nominal, band=(2000, 4000)):
    m = chain.measure(x, fs, rpm, nominal, band)
    if m["state"] != "ok" or m["usable"]:
        return dict(group=group, unit=unit, id=name, time=time, used=0)
    env, rev = chain.spectrum(chain.analyse(rd.to_node_rate(np.asarray(x, float), int(round(fs))), rpm, nominal, band))
    db, at = strongest(env, rev, nominal)
    named = " ".join(k for k in chain.KEYS if m[f"remove_suspect_{k}"])
    return dict(group=group, unit=unit, id=name, time=time, used=1, revolutions=rev, line_db=round(db, 2),
                order=round(at, 4), notice=int(db >= LIMIT_DB), text=text(at, rev), named=named)


def job(args):
    kind, data, *rest = args
    out = []
    if kind == "sca":
        case, part = rest
        for s in chain.load_sca(data, case, part):
            motor = case == 2
            if motor and s["side"] != "DS":
                continue
            for i, x in enumerate(s["x"]):
                if s["label"][i] < 0 or s["rpm"][i] <= 0 or (not motor and s["fs"][i] < 8000):
                    continue
                unit, name = f"case {case} {part} {s['side']}", f"{case}-{part}-{s['side']}-{i}"
                for group, factor in ((("W3", 1.), ("R4", 1.002)) if motor else (("R1", 1.),)):
                    out.append(record(group, unit, name, s["time"][i], x, s["fs"][i], s["rpm"][i]*factor, s["orders"],
                                      lower_band(5120, "C") if motor else (2000, 4000)))
    elif kind == "hust":
        for r in chain.load_hust(data):
            x, unit = windows(r["x"], r["fs"])[0], r["bearing"]+r["kind"]
            groups = []
            if r["kind"] == "N":
                groups = [("R2", 1.)]
            elif r["kind"] in ("I", "O"):
                groups = [("I1 HUST", 1.)] + [(f"W4 x{f}", f) for f in FACTORS]
            elif r["kind"] == "B" and r["bearing"] == "6206":
                groups = [("W2", 1.)]
            for group, f in groups:
                out.append(record(group, unit, r["id"], "", x, r["fs"], r["rpm"], {k: v*f for k, v in r["orders"].items()}))
    elif kind == "upm":
        for r in chain.load_upm(data):
            x = windows(r["x"], r["fs"])[0]
            if r["kind"] == "EE":
                groups = [("R3", r["orders"])]
            elif r["kind"] in ("OR", "IR") and r["level"] != "F4":
                groups = [("W1", chain.UPM_STANDIN), ("I1 Madrid", r["orders"])]
            else:
                continue
            for group, nominal in groups:
                out.append(record(group, r["kind"]+r["level"], r["id"], "", x, r["fs"], r["rpm"], nominal))
    else:
        for p in sorted((Path(data)/"uored-v5").rglob("H_*_0.mat")):
            r = rd.load_uored(p)
            out.append(record("I2", r["bearing"], p.stem, "", windows(r["x"], r["fs"])[0], r["fs"], r["rpm"],
                              analysis.orders(r["geometry"])))
    return out


def voted(rows, limit):
    """Causal vote per unit over the usable records in time order."""
    total = 0
    units = defaultdict(list)
    for r in rows:
        units[r["unit"]].append(r)
    for seq in units.values():
        hits = [r["line_db"] >= limit for r in sorted(seq, key=lambda r: r["time"])]
        total += sum(sum(hits[max(0, i-OF+1):i+1]) >= NEED for i in range(len(hits)))
    return total


def main(data):
    jobs = [("sca", data, c, p) for c, p in ((4, "train"), (5, "train"), (11, "test"), (2, "train"))]
    jobs += [("hust", data), ("upm", data), ("uored", data)]
    with ProcessPoolExecutor(4) as pool:
        rows = [r for part in pool.map(job, jobs) for r in part]
    rows.sort(key=lambda r: r["group"])         # stable: file order stays
    write(HERE/"records.csv", rows)
    groups = defaultdict(list)
    for r in rows:
        groups[r["group"]].append(r)
    out = []
    for group, all_ in groups.items():
        rs = [r for r in all_ if r["used"]]
        row = dict(group=group, records=len(all_), used=len(rs), units=len({r["unit"] for r in rs}))
        for limit in LIMITS:
            k = sum(r["line_db"] >= limit for r in rs)
            row[f"notice_{limit:.0f}"] = k
            row[f"pct_{limit:.0f}"] = round(100*k/len(rs), 1)
            row[f"voted_{limit:.0f}"] = voted(rs, limit) if group in ("R1", "R4", "W3") else ""
        row["says_speed"] = sum(r["notice"] and r["text"] == "speed" for r in rs)
        row["median_db"] = round(float(np.median([r["line_db"] for r in rs])), 1)
        out.append(row)
    with open(HERE/"summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(out[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    for row in out:
        print(row)


if __name__ == "__main__":
    main(sys.argv[1])
