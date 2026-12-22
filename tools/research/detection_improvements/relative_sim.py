"""Simulated regression of the relative verdict.

    python -I relative_sim.py build --background <stage3-quiet60-20261204.xyz> --out <file outside Git>
    python -I relative_sim.py check --healthy <that file> --cache <simcache>

The cached geometry runs (sim_cache) have no plain healthy window: their
"healthy" cases carry shaft orders or impacts once or twice per revolution.
`build` therefore runs a small simulation of its own: 30 healthy windows
(background and sensor noise only, seeds 7000-7029, the same generator
settings as study.geometries) analysed with each of the nine geometries.
Seeds 7000-7009 are the learning cycles of a geometry, 7010-7029 are held-out
healthy cycles. `check` then re-scores the cached sets confirm (seeds 5000)
and fresh (seeds 6000) against that reference with sim_cache.rescore.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import pickle
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent/"order_analysis"))

import numpy as np                  # noqa: E402
import analysis                     # noqa: E402
import relative_alarm as ra         # noqa: E402
import sim_cache                    # noqa: E402
import study                        # noqa: E402
from inputs import load             # noqa: E402

SEEDS = range(7000, 7030)
LEARN = 10
RESULTS = HERE/"results"


def _window(args):
    seed, path = args
    background = load(path)
    x, p = study.simulate(None, study.WINDOW, 1050, 1950, 12, seed, jitter_us=20, missing=.003,
                          background=background, pulse_offset=study.offset(seed))
    out = {}
    for name, geometry in sim_cache.ALL.items():
        r = analysis.analyse(x, p, 12, geometry=geometry)
        s = r["spectrum"]
        out[name] = None if not s else (np.asarray(s["envelope_g"], np.float32),
                                        int(round(1/s["step"])))
    return seed, out


def build(background, out):
    with ProcessPoolExecutor(3) as pool:
        got = dict(pool.map(_window, [(s, str(background)) for s in SEEDS]))
    with open(out, "wb") as f:
        pickle.dump(got, f)
    print(len(got), "healthy windows x", len(sim_cache.ALL), "geometries")


def key_of(geometry):
    return tuple(sorted(geometry.items()))


def check(healthy_path, cache, frozen):
    with open(healthy_path, "rb") as f:
        healthy = pickle.load(f)
    refs, held = {}, {}
    for name, geometry in sim_cache.ALL.items():
        nominal = analysis.orders(geometry)
        comps = [(seed, ra.components(*healthy[seed][name], nominal)) for seed in sorted(healthy)
                 if healthy[seed][name] is not None]
        refs[key_of(geometry)] = ra.learn_reference([c for _, c in comps[:LEARN]])
        held[name] = [c for _, c in comps[LEARN:]]

    def scorer(spec):
        def score(envelope, rev, nominal, geometry):
            comp = ra.components(envelope, rev, nominal)
            suspects = ra.verdict(comp, refs[key_of(geometry)], **spec)["suspects"]
            return {k: dict(comp[k], suspect=k in suspects) for k in nominal}
        return score

    variants = {"(ii) rise only [final step 1]": frozen["final"]["changed"],
                "(iii) rise and pattern [final step 2]": frozen["final"]["part"],
                "(iii) rise and pattern, score_db dB": frozen["main"]["rise_and_pattern/score_db/db"]["spec"]}
    base = sim_cache.rescore(cache)
    rows = [dict(variant="(i) absolute 16 dB package R", **r) for r in base]
    lines = []
    for name, spec in variants.items():
        new = sim_cache.rescore(cache, scorer(spec))
        rows += [dict(variant=name, **r) for r in new]
        lines += [f"\n{name}: {spec}", sim_cache.compare(base, new)]
        tb, tn = sim_cache.totals(base), sim_cache.totals(new)
        for s in ("confirm", "fresh"):
            lines.append(f"  {s}: wrong {sum(v['wrong'] for k, v in tb.items() if k[0] == s)} -> "
                         f"{sum(v['wrong'] for k, v in tn.items() if k[0] == s)}, missed "
                         f"{sum(v['missed'] for k, v in tb.items() if k[0] == s)} -> "
                         f"{sum(v['missed'] for k, v in tn.items() if k[0] == s)}, healthy cases with a "
                         f"suspect {sum(v['healthy_false'] for k, v in tb.items() if k[0] == s)} -> "
                         f"{sum(v['healthy_false'] for k, v in tn.items() if k[0] == s)} of "
                         f"{sum(v['healthy_valid'] for k, v in tb.items() if k[0] == s)}")
    # Held-out plain healthy windows (seeds 7010-7029) against the learned reference.
    plain = []
    for name, geometry in sim_cache.ALL.items():
        ref = refs[key_of(geometry)]
        row = dict(geometry=name, windows=len(held[name]),
                   absolute=sum(any(c[k]["suspect"] for k in ra.KEYS) for c in held[name]))
        for vname, spec in variants.items():
            row[vname] = sum(bool(ra.verdict(c, ref, **spec)["suspects"]) for c in held[name])
        plain.append(row)
    lines.append("\nplain healthy windows (seeds 7010-7029) with a suspect, per geometry:")
    lines += [f"  {r}" for r in plain]
    import csv
    RESULTS.mkdir(exist_ok=True)
    for fname, table in (("relative_sim.csv", rows), ("relative_sim_plain_healthy.csv", plain)):
        with open(RESULTS/fname, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, list(table[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(table)
    print("\n".join(lines))


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=("build", "check"))
    p.add_argument("--background")
    p.add_argument("--out")
    p.add_argument("--healthy")
    p.add_argument("--cache")
    a = p.parse_args()
    if a.command == "build":
        build(a.background, a.out)
    else:
        check(a.healthy, a.cache, json.loads((RESULTS/"relative_frozen.json").read_text()))


if __name__ == "__main__":
    main()
