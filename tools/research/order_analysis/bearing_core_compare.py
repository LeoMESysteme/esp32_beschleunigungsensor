"""Compares the C++ bearing core with analysis.py over many windows.

    scripts/check_setup.ps1 -Keep           builds build-host/bearing_replay.exe
    python -I bearing_core_compare.py --simulated 300
    python -I bearing_core_compare.py --datasets <folder with cwru/ ottawa-v2/ ...>

Both sides run whole_orders="remove" on the same float32 samples and the same
pulse times. The public recordings stay outside Git and are untrusted, so run
with -I. The script prints counts and score differences only and writes no
signal: the case files go to a temporary folder and are deleted.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # -I leaves the script folder off sys.path

import numpy as np                                                  # noqa: E402
from analysis import FS                                             # noqa: E402
import bearing_core_cases as cases                                  # noqa: E402
import real_data                                                    # noqa: E402
from signals import simulate                                        # noqa: E402

KEYS = cases.KEYS
GEOMETRIES = (cases.GEOMETRY, cases.G6203, cases.G6205, cases.ER16K, cases.ANGULAR)
BATCH = 24


def simulated(seed):
    """One random window: geometry, fault, speed profile, pulses and noise."""
    rng = np.random.default_rng([2026, seed])
    g = GEOMETRIES[rng.integers(len(GEOMETRIES))]
    key = (None, *KEYS)[rng.integers(5)]
    seconds = float(rng.choice([2, 4, 6, cases.WINDOW/FS]))
    mean = float(np.exp(rng.uniform(np.log(max(17.5*60/seconds, 100)), np.log(3000))))
    ratio = float(rng.choice([1, 1, rng.uniform(1, 1.4)]))
    speeds = [mean/ratio**.5, mean*ratio**.5]
    if rng.random() < .5:
        speeds.reverse()
    ppr = int(rng.choice([1, 2, 4, 12]))
    zone = float(rng.choice([120, 180, 360])) if key and rng.random() < .5 else None
    what = cases.fault(g, key, zone) if key else dict(order=None)
    x, p = simulate(what.pop("order"), seconds, *speeds, ppr, seed, **what,
                    slip=float(rng.uniform(-.016, .016)), amplitude=float(rng.uniform(.01, .2)),
                    pulse_offset=float(rng.uniform(0, .9)),
                    missing=float(rng.choice([0, .002])))
    return [cases.case(f"simulated {seed}", x, p, ppr, g, kind=1)]


def recorded(job):
    """The windows of one recording, with its best available speed."""
    dataset, path = job
    load, methods = {"cwru": (real_data.load_cwru, ("nominal",)),
                     "ottawa-v2": (real_data.load_ottawa, ("encoder", "encoder8")),
                     "uored-v5": (real_data.load_uored, ("nominal",)),
                     "paderborn": (real_data.load_paderborn, ("measured",))}[dataset]
    try:
        rec = load(path)
    except ValueError:      # not in the tables of real_data.py
        return []
    x = real_data.to_node_rate(rec["x"], rec["fs"])[:cases.WINDOW]
    return [cases.case(f"{dataset} {Path(path).stem} {m}", x, real_data.pulses_for(m, rec, x),
                       real_data.ppr_of(m), rec["geometry"], kind=1) for m in methods]


def core(exe, batch):
    """CSV lines of tools/bearing_replay.cpp for a list of cases."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"cases.bin"
        path.write_bytes(cases.pack_signals(batch))
        out = subprocess.run([exe, str(path)], capture_output=True, text=True, check=True).stdout
    rows = []
    for text in out.splitlines():
        f = text.split(",")
        parts = [f[7+5*i:12+5*i] for i in range(4)]
        rows.append(dict(state=int(f[1]), reason=f[2], rpm=float(f[3]), repaired=int(f[4]),
                         revolutions=int(f[5]),
                         components={k: dict(score_db=float(p[1]), confidence=float(p[2]),
                                             suspect=p[3] == "1", owner=int(p[4]))
                                     for k, p in zip(KEYS, parts)}))
    return rows


def compare(job):
    """One record per window: group, equal verdict and the differences."""
    exe, make, items = job
    batch = [c for item in items for c in make(item)]
    if not batch:
        return []
    out = []
    for c, got in zip(batch, core(exe, batch), strict=True):
        want = cases.expect(c)
        same = all(got[k] == want[k] for k in ("state", "reason", "repaired", "revolutions"))
        row = dict(name=c["name"], group=c["name"].split()[0], valid=want["state"] != 2, same=same,
                   verdict=same, owners=same, diffs=[], evidence=[], tipped=[],
                   revolutions=want["revolutions"], speed=0.)
        if same and row["valid"]:
            row["speed"] = abs(got["rpm"]/want["rpm"] - 1)
            for k in KEYS:
                a, b = got["components"][k], want["components"][k]
                d = a["score_db"] - b["score_db"]
                row["diffs"].append(abs(d))
                if b["score_db"] >= 10:
                    row["evidence"].append(abs(d))
                row["owners"] &= a["owner"] == cases.owner_number(want["owners"], k)
                if a["suspect"] != bool(b["suspect"]):
                    row["verdict"] = False
                    row["tipped"].append(f"{k} C++ {a['score_db']:.3f} Python {b['score_db']:.3f}")
        out.append(row)
    return out


def report(rows):
    print("group        windows valid state= verdict= owners= | score difference in dB: "
          "median   p99    max | max from 10 dB | > 0.1 dB")
    for group in sorted({r["group"] for r in rows}):
        g = [r for r in rows if r["group"] == group]
        d = np.array([v for r in g for v in r["diffs"]] or [0.])
        e = [v for r in g for v in r["evidence"]] or [0.]
        print(f"{group:<12} {len(g):7d} {sum(r['valid'] for r in g):5d} "
              f"{sum(r['same'] for r in g):6d} {sum(r['verdict'] for r in g):8d} "
              f"{sum(r['owners'] for r in g):7d} | {np.median(d):30.4f} "
              f"{np.percentile(d, 99):5.3f} {d.max():6.3f} | {max(e):14.3f} | "
              f"{int((d > .1).sum())} of {len(d)}")
    print("largest relative speed difference:", max(r["speed"] for r in rows))
    for r in rows:
        if not (r["verdict"] and r["owners"]):
            print("  differs:", r["name"], f"{r['revolutions']} revolutions", *r["tipped"])
    print("states:", dict(Counter("valid" if r["valid"] else "invalid" for r in rows)))
    worst = sorted(rows, key=lambda r: -max(r["diffs"], default=0))[:5]
    for r in worst:
        print(f"  largest: {r['name']}, {r['revolutions']} revolutions, "
              f"{max(r['diffs'], default=0):.3f} dB")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--exe", default=str(HERE.parents[2]/"build-host"/"bearing_replay.exe"))
    parser.add_argument("--simulated", type=int, default=0, metavar="N")
    parser.add_argument("--datasets", type=Path)
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    jobs = [(args.exe, simulated, range(i, min(i+BATCH, args.simulated)))
            for i in range(0, args.simulated, BATCH)]
    if args.datasets:
        for name in ("cwru", "ottawa-v2", "uored-v5", "paderborn"):
            files = [(name, str(p)) for p in sorted((args.datasets/name).rglob("*.mat"))]
            jobs += [(args.exe, recorded, files[i:i+4]) for i in range(0, len(files), 4)]
    if not jobs:
        parser.error("choose --simulated or --datasets")
    with ProcessPoolExecutor(args.jobs) as pool:
        rows = [r for part in pool.map(compare, jobs) for r in part]
    report(rows)


if __name__ == "__main__":
    main()
