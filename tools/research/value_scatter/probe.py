"""Checks added after the run. No criterion rests on them.

    python -I probe.py      reads results/life.csv and results/finding.csv, writes results/probe.csv
"""
from concurrent.futures import ProcessPoolExecutor
import itertools
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "state_bands"), str(HERE.parent / "load_cycle")]

import csv                              # noqa: E402
import numpy as np                      # noqa: E402
import scatter                          # noqa: E402
import importlib.util                   # noqa: E402

sys.path.insert(0, str(HERE.parent / "state_bands"))     # order_analysis has a study.py too
_spec = importlib.util.spec_from_file_location("state_probe", HERE.parent / "state_bands/probe.py")
state_probe = importlib.util.module_from_spec(_spec)
sys.modules["state_probe"] = state_probe
_spec.loader.exec_module(state_probe)


def found(job):
    size, sigma, level, seed = job
    return state_probe.found((3.0, size, sigma, 0.03, level, seed))


def one_level(sigma):
    """The finding test of scatter.py on computed values without wander, 400 series."""
    rng = np.random.default_rng([90, round(1000 * sigma)])
    series = [np.exp(rng.normal(0, sigma, scatter.LEARN + scatter.JUDGE)) for _ in range(400)]
    return {f: float(np.mean([scatter.finding(v)[f] for v in series])) for f in (1.0, 1.2, 1.3)}


def rows(name):
    with open(HERE / "results" / name, newline="", encoding="utf-8") as f:
        return [{k: v if k in ("rig", "unit") else float(v) for k, v in r.items()} for r in csv.DictReader(f)]


def main():
    out = []
    lives = [r for r in rows("life.csv")]
    for rig in ("XJTU", "IMS"):
        for words, least in (("all bearings", 0), ("series of at least 100 values", 100)):
            units = scatter.per_unit([r for r in lives if r["rig"] == rig and r["values"] >= least], ("short", "block"))
            wander = [max(0, u["block"] ** 2 - u["short"] ** 2) ** 0.5 for u in units]
            out += [dict(check=f"{rig}, {words}: {what}", units=len(units), value=round(float(np.median(v)), 2)) for what, v in
                    (("scatter in a block, %", [u["block"] for u in units]), ("of it wander, which averaging keeps, %", wander))]
    tested = [u["block"] for u in scatter.per_unit([r for r in lives if r["rig"] == "XJTU" and r["values"] >= 150], ("block",))]
    out.append(dict(check="XJTU, bearings of the finding test: scatter in a block, %", units=len(tested), value=round(float(np.median(tested)), 2)))
    for sigma in (0.02, 0.03, 0.035, 0.04, 0.045, 0.05):
        for f, v in one_level(sigma).items():
            out.append(dict(check=f"finding test, computed: scatter {100 * sigma:g} %, x {f}, share with a notice", units=400, value=round(v, 3)))
    jobs = list(itertools.product((1.2, 1.3, 1.5), (0.01, 0.02, 0.03, 0.04, 0.05), (False, True), state_probe.SEEDS))
    with ProcessPoolExecutor(6) as pool:
        hits = list(pool.map(found, jobs, chunksize=5))
    for size, sigma in itertools.product((1.2, 1.3, 1.5), (0.01, 0.02, 0.03, 0.04, 0.05)):
        part = [h for h, j in zip(hits, jobs) if j[:2] == (size, sigma)]
        out.append(dict(check=f"state bands, computed: scatter {100 * sigma:.0f} %, one level x {size}, share found",
                        units=len(part), value=round(float(np.mean(part)), 3)))
    scatter.write(HERE / "results/probe.csv", out)
    for r in out:
        print(*r.values(), sep=" | ")


if __name__ == "__main__":
    main()
