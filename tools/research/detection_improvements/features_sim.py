"""Reduced simulation for signal-level variants of the features study.

The simulated regression cache holds envelope spectra of the unchanged chain,
so whitening, synchronous averaging and band changes cannot use it. This
script runs study.geometries() itself on a reduced plan (default: 10 seeds
from 6000 on the default, 6205-like and 6203-like geometries, random slip, as
the `fresh` set) and scores every window with the unchanged chain and with
each variant on the same signal.

    python -I features_sim.py --background <stage3-quiet60-20261204.xyz> --out results/features_sim.csv
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"order_analysis"))
sys.path.insert(0, str(HERE))

import analysis                     # noqa: E402
import study                        # noqa: E402
from inputs import load             # noqa: E402
import sim_cache                    # noqa: E402
import features_chain as fc         # noqa: E402

ALL = {**study.GEOMETRIES, **study.UNSEEN}
LOW = ("BSF", "FTF")


def _low(envelope, rev, nominal, geometry):
    return fc.indicators_variant(envelope, rev, nominal, geometry, low_confidence=LOW)


# name: keywords of analyse_v2. "R" must equal analysis.analyse.
VARIANTS = {
    "R": dict(),
    "envelope average removed": dict(tsa="envelope"),
    "raw average removed": dict(tsa="raw"),
    "both averages removed": dict(tsa="both"),
    "CPW 2-4 kHz": dict(whiten=True),
    "CPW 0.5-4.9 kHz": dict(whiten=True, band=fc.FULL_BAND),
    "CPW 2-4 kHz, envelope average removed": dict(whiten=True, tsa="envelope"),
    "block CPW (4096) 2-4 kHz, envelope average removed": dict(whiten=4096, tsa="envelope"),
    "0.5-4.9 kHz": dict(band=fc.FULL_BAND),
    "2.5-3.5 kHz": dict(band=(2500, 3500)),
    "low confidence ball and cage": dict(scorer=_low),
    "envelope average removed, low confidence ball and cage": dict(tsa="envelope", scorer=_low),
}


def run(args):
    geometry, first, repeats, path, names = args
    variants = {n: VARIANTS[n] for n in names}
    background = load(path)
    calls, tables = [], []
    real = study.analyse

    def recorder(x, p, ppr, geometry=analysis.GEOMETRY, **kw):
        r = real(x, p, ppr, geometry=geometry, **kw)
        entry = {}
        for name, options in variants.items():
            v = fc.analyse_v2(x, p, ppr, geometry=geometry, **options)
            entry[name] = (None if not v["spectrum"] else
                           [k for k, c in v["components"].items() if c["suspect"]])
        base = None if not r["spectrum"] else [k for k, c in r["components"].items() if c["suspect"]]
        if entry["R"] != base:
            raise AssertionError("analyse_v2 defaults differ from analysis.analyse")
        calls.append(entry)
        return r

    study.analyse = recorder
    study.table = lambda n, head, rows: tables.append((head, rows))
    try:
        study.geometries(background, repeats, first, True, {geometry: ALL[geometry]})
    finally:
        study.analyse = real
    rows = []
    keys = list(analysis.orders(ALL[geometry]))
    for i, row in enumerate(tables[0][1]):
        group, g, case, expected = row[:4]
        want = expected.split()
        for name in variants:
            counts, valid, exact, wrong, missed = Counter(), 0, 0, 0, 0
            for entry in calls[i*repeats:(i+1)*repeats]:
                found = entry[name]
                if found is None:
                    continue
                valid += 1
                counts.update(found)
                exact += found == [k for k in keys if k in want]
                wrong += any(k not in want for k in found)
                missed += any(k not in found for k in want)
            rows.append(dict(variant=name, set=f"seeds {first}", group=group, geometry=g, case=case,
                             expected=expected, windows=repeats, valid=valid,
                             **{f"suspect_{k}": counts[k] for k in keys},
                             exact=exact, wrong=wrong, missed=missed))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--background", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--geometries", nargs="+", default=["default", "6205-like", "6203-like"])
    p.add_argument("--first", type=int, default=6000)
    p.add_argument("--repeats", type=int, default=10)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--variants", nargs="+", default=list(VARIANTS), help="names from VARIANTS")
    a = p.parse_args()
    names = ["R"] + [n for n in a.variants if n != "R"]
    jobs = [(g, a.first, a.repeats, a.background, names) for g in a.geometries]
    with ProcessPoolExecutor(min(a.workers, 3)) as pool:
        rows = [r for part in pool.map(run, jobs) for r in part]
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    base = [r for r in rows if r["variant"] == "R"]
    for name in names:
        if name != "R":
            print(f"\n{name} (R -> variant)")
            print(sim_cache.compare(base, [r for r in rows if r["variant"] == name]))
            ball = [r for r in rows if r["variant"] == name and "BSF" in r["expected"].split()
                    or r["variant"] == name and r["expected"] == "FTF"]
            b0 = [r for r in base if "BSF" in r["expected"].split() or r["expected"] == "FTF"]
            print("   windows with an expected rolling element or cage:",
                  sum(r["valid"] for r in b0), "missed", sum(r["missed"] for r in b0), "->",
                  sum(r["missed"] for r in ball))


if __name__ == "__main__":
    main()
