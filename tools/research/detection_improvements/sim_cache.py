"""Simulated regression set: cache the envelope order spectra of study.py's
geometry runs and signature runs, then re-score them with any rule variant.

Every rule change of the detection study must leave these tables no worse.
The spectra come from the unchanged chain (analysis.analyse), so a variant
that works on the envelope order spectrum alone is scored in seconds.

    python -I sim_cache.py build --background <stage3-quiet60-20261204.xyz> --cache <folder>
    python -I sim_cache.py check --cache <folder>      # baseline reproduces study.py

Sets: confirm (seeds 5000, all ten geometries, the final package R run),
fresh (seeds 6000, all ten geometries, never run before this study) and
signatures (default bearing, seeds 100/300/500 as in signatures.csv).
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
import pickle
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"order_analysis"))
sys.path.insert(0, str(HERE))

import numpy as np                  # noqa: E402
import analysis                     # noqa: E402
import study                        # noqa: E402
from inputs import load             # noqa: E402

SETS = dict(confirm=5000, fresh=6000)
ALL = {**study.GEOMETRIES, **study.UNSEEN}


def _record(name, first, repeats, background, geometry):
    """Run study.geometries for one geometry and keep each window's spectrum."""
    calls, tables = [], []
    real = study.analyse

    def recorder(x, p, ppr, geometry=analysis.GEOMETRY, **kw):
        r = real(x, p, ppr, geometry=geometry, **kw)
        s = r["spectrum"]
        calls.append(None if not s else (np.asarray(s["envelope_g"], np.float32),
                                         int(round(1/s["step"]))))
        return r

    study.analyse = recorder
    study.table = lambda n, head, rows: tables.append((head, rows))
    try:
        if name == "signatures":
            study.signatures(background, repeats)
        else:
            study.geometries(background, repeats, first, True, {geometry: ALL[geometry]})
    finally:
        study.analyse = real
    head, rows = tables[0]
    return dict(head=head, rows=rows, calls=calls, repeats=repeats)


def _job(args):
    name, first, repeats, path, geometry = args
    background = load(path) if path else None
    return name, geometry, _record(name, first, repeats, background, geometry)


def build(background, cache, repeats=20, workers=11):
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    jobs = [(n, f, repeats, str(background), g) for n, f in SETS.items() for g in ALL]
    jobs.append(("signatures", 0, repeats, str(background), "default"))
    with ProcessPoolExecutor(workers) as pool:
        for name, geometry, out in pool.map(_job, jobs):
            safe = geometry.replace(" ", "_").replace("=", "eq").replace("+", "plus")
            with open(cache/f"sim_{name}_{safe}.pkl", "wb") as f:
                pickle.dump(dict(name=name, geometry=geometry, **out), f)
            print(name, geometry, len(out["calls"]), flush=True)


def plans(cache):
    for p in sorted(Path(cache).glob("sim_*.pkl")):
        with open(p, "rb") as f:
            yield pickle.load(f)


def rescore(cache, scorer=None, sets=("confirm", "fresh")):
    """Re-score cached windows. scorer(envelope, rev, nominal, geometry) returns
    {component: {suspect: bool, ...}}; default package R. Returns rows with
    set, group, geometry, case, expected, valid, exact, wrong, missed and
    suspect counts, in the columns of geometries_confirm.csv."""
    scorer = scorer or (lambda env, rev, nominal, g: analysis.indicators(env, rev, nominal))
    out = []
    for plan in plans(cache):
        if plan["name"] not in sets:
            continue
        geometry = ALL[plan["geometry"]] if plan["name"] != "signatures" else analysis.GEOMETRY
        nominal = analysis.orders(geometry)
        n = plan["repeats"]
        for i, row in enumerate(plan["rows"]):
            calls = plan["calls"][i*n:(i+1)*n]
            if plan["name"] == "signatures":
                group, case, amp, expected = row[0], row[1], row[2], row[3]
                case = f"{case} {amp} g"
                g = "default"
            else:
                group, g, case, expected = row[:4]
            counts, valid, exact, wrong, missed = Counter(), 0, 0, 0, 0
            for c in calls:
                if c is None:
                    continue
                env, rev = c
                s = scorer(np.asarray(env, float), rev, nominal, geometry)
                found = [k for k in nominal if s[k]["suspect"]]
                valid += 1
                counts.update(found)
                exact += found == [k for k in nominal if k in expected.split()]
                wrong += any(k not in expected.split() for k in found)
                missed += any(k not in found for k in expected.split())
            out.append(dict(set=plan["name"], group=group, geometry=g, case=case,
                            expected=expected, windows=n, valid=valid,
                            **{f"suspect_{k}": counts[k] for k in nominal},
                            exact=exact, wrong=wrong, missed=missed))
    return out


def totals(rows):
    """Per set and geometry: valid windows, wrong, missed, healthy windows
    with a suspect."""
    t = {}
    for r in rows:
        k = (r["set"], r["geometry"])
        a = t.setdefault(k, Counter())
        a["valid"] += r["valid"]
        a["wrong"] += r["wrong"]
        a["missed"] += r["missed"]
        if r["group"] == "healthy":
            a["healthy_valid"] += r["valid"]
            a["healthy_false"] += r["wrong"]
    return t


def compare(base, new):
    """Text table of wrong / missed / healthy false per set and geometry."""
    a, b = totals(base), totals(new)
    lines = [f"{'set':10} {'geometry':22} {'valid':>6} {'wrong':>11} {'missed':>11} {'healthy':>11}"]
    for k in sorted(a):
        x, y = a[k], b.get(k, Counter())
        lines.append(f"{k[0]:10} {k[1]:22} {x['valid']:6} {x['wrong']:4} -> {y['wrong']:4} "
                     f"{x['missed']:4} -> {y['missed']:4} {x['healthy_false']:4} -> {y['healthy_false']:4}")
    return "\n".join(lines)


def check(cache):
    """The package R rescoring must reproduce geometries_confirm.csv."""
    rows = [r for r in rescore(cache, sets=("confirm",))]
    ref = {}
    with open(HERE.parent/"order_analysis"/"geometries_confirm.csv", newline="") as f:
        for r in csv.DictReader(f):
            ref[(r["geometry"], r["case"])] = (int(r["valid"]), int(r["exact"]), int(r["wrong"]),
                                               int(r["missed"]))
    bad = [(r["geometry"], r["case"]) for r in rows
           if ref.get((r["geometry"], r["case"])) != (r["valid"], r["exact"], r["wrong"], r["missed"])]
    print(f"{len(rows)} rows, {len(bad)} differ from geometries_confirm.csv", bad[:5])
    return not bad


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=("build", "check"))
    p.add_argument("--background")
    p.add_argument("--cache", required=True)
    p.add_argument("--workers", type=int, default=11)
    a = p.parse_args()
    if a.command == "build":
        build(a.background, a.cache, workers=a.workers)
    else:
        sys.exit(0 if check(a.cache) else 1)


if __name__ == "__main__":
    main()
