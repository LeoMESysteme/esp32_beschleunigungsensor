"""Full simulated regression set for the two whole-order fixes side by side:
the spectrum-level notch (rules_variant.indicators_r2, RECOMMENDED) and the
envelope revolution mean removed before the FFT (features_chain.analyse_v2,
tsa="envelope"), alone and together.

    python -I whole_order_sim.py build --background <xyz> --cache <sim cache> --out <tsa sim cache>
    python -I whole_order_sim.py compare --cache <sim cache> --out <tsa sim cache>

build re-runs the confirm and fresh sets through analyse_v2(tsa="envelope")
(same seeds, same plan as sim_cache.py) and stores the spectra; compare
prints wrong / missed / healthy-false per geometry and writes
results/whole_order_sim.csv.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
import functools
from pathlib import Path
import pickle
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import sim_cache                    # noqa: E402
import study                        # noqa: E402
from features_chain import analyse_v2   # noqa: E402
from rules_variant import indicators_r2, RECOMMENDED   # noqa: E402
from inputs import load             # noqa: E402
import analysis                     # noqa: E402


def _job(args):
    name, first, repeats, path, geometry = args
    study.analyse = functools.partial(analyse_v2, tsa="envelope")
    out = sim_cache._record(name, first, repeats, load(path), geometry)
    return name, geometry, out


def build(background, out, workers):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    jobs = [(n, f, 20, str(background), g) for n, f in sim_cache.SETS.items() for g in sim_cache.ALL]
    with ProcessPoolExecutor(workers) as pool:
        for name, geometry, rec in pool.map(_job, jobs):
            safe = geometry.replace(" ", "_").replace("=", "eq").replace("+", "plus")
            with open(out/f"sim_{name}_{safe}.pkl", "wb") as f:
                pickle.dump(dict(name=name, geometry=geometry, **rec), f)
            print(name, geometry, flush=True)


def notch(env, rev, nominal, g):
    return indicators_r2(env, rev, nominal, g, **RECOMMENDED)


def compare(cache, out):
    variants = {
        "package R": sim_cache.rescore(cache),
        "notch": sim_cache.rescore(cache, notch),
        "envelope mean removed": sim_cache.rescore(out),
        "both": sim_cache.rescore(out, notch),
    }
    base = variants["package R"]
    rows = []
    for name, v in variants.items():
        print(f"\n== {name}\n" + sim_cache.compare(base, v))
        for (s, g), t in sorted(sim_cache.totals(v).items()):
            rows.append(dict(variant=name, set=s, geometry=g, warning=bool(
                [w for w in analysis.geometry_warnings(sim_cache.ALL[g]) if w["kind"] == "whole"]),
                **{k: t[k] for k in ("valid", "wrong", "missed", "healthy_valid", "healthy_false")}))
    with open(HERE/"results"/"whole_order_sim.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    total = Counter()
    for r in rows:
        for k in ("valid", "wrong", "missed", "healthy_false"):
            total[(r["variant"], r["set"], k)] += r[k]
    for name in variants:
        print(name, {s: {k: total[(name, s, k)] for k in ("valid", "wrong", "missed", "healthy_false")}
                     for s in sim_cache.SETS})


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=("build", "compare"))
    p.add_argument("--background")
    p.add_argument("--cache", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--workers", type=int, default=10)
    a = p.parse_args()
    if a.command == "build":
        build(a.background, a.out, a.workers)
    else:
        compare(a.cache, a.out)


if __name__ == "__main__":
    main()
