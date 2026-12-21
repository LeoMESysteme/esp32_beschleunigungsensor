"""Helpers of the rule study: load the cached spectra, score a variant of
rules_variant.indicators_r2() on the records and on the simulated set."""
from collections import Counter
import json
from pathlib import Path
import pickle
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent/"order_analysis"))

import numpy as np                      # noqa: E402
import analysis                         # noqa: E402
import common                           # noqa: E402
import sim_cache                        # noqa: E402
import rules_variant as rv              # noqa: E402

KEYS = common.KEYS


def load_records(cache):
    """[(meta, envelope, rev)] of every cached record; envelope None when the
    chain rejected the record."""
    out = []
    for path in sorted(Path(cache).glob("*.json")):
        meta = json.loads(path.read_text())
        env = None
        if meta["state"] != "invalid":
            with np.load(path.with_suffix(".npz")) as z:
                env = np.asarray(z["envelope_g"], float)
        out.append((meta, env, meta.get("revolutions")))
    return out


def score_records(records, scorer):
    """scorer(envelope, rev, nominal, geometry, meta) -> indicators. Returns
    rows for common.summarise / common.paired."""
    rows = []
    for meta, env, rev in records:
        row = dict(id=meta["id"], dataset=meta["dataset"], fault_type=meta["fault_type"],
                   split=meta["split"], bearing=meta["bearing"], condition=meta["condition"],
                   expected=meta["expected"])
        if env is None:
            row.update(outcome="invalid", suspects=[], scores={})
        else:
            s = scorer(env, rev, analysis.orders(meta["geometry"]), meta["geometry"], meta)
            suspects = common.suspects_of(s)
            row.update(outcome=common.outcome(suspects, meta["expected"]), suspects=suspects,
                       scores={k: s[k]["score_db"] for k in KEYS})
        rows.append(row)
    return rows


def variant(**options):
    """Record scorer of indicators_r2 with fixed options. mains_hz adds the
    mains harmonics of the record's own speed to fixed_orders; fixed_hz adds
    lines given in Hz."""
    mains = options.pop("mains_hz", None)
    hz = tuple(options.pop("fixed_hz", ()))

    def scorer(env, rev, nominal, geometry, meta=None):
        o = dict(options)
        if (mains or hz) and meta is not None:
            rate = meta["speed_rpm"]/60
            top = len(env)/rev
            o["fixed_orders"] = ([f/rate for f in hz]
                                 + (rv.mains_orders(mains, rate, top) if mains else []))
        return rv.indicators_r2(env, rev, nominal, geometry, **o)
    return scorer


def baseline(env, rev, nominal, geometry, meta=None):
    return analysis.indicators(env, rev, nominal)


def table(rows, split, title=""):
    return common.fmt_summary(common.summarise([r for r in rows if r["split"] == split]), title)


def side_by_side(base, new, split):
    """Text table per dataset and fault type: baseline -> variant."""
    a = {(r["dataset"], r["fault_type"]): r
         for r in common.summarise([r for r in base if r["split"] == split])}
    b = {(r["dataset"], r["fault_type"]): r
         for r in common.summarise([r for r in new if r["split"] == split])}
    lines = [f"{'dataset':10} {'type':9} {'n':>3}  found(alone)        wrong    missed   false"
             f"    rate% [CI] -> rate% [CI]"]
    for k in sorted(a):
        x, y = a[k], b[k]
        lines.append(f"{k[0]:10} {k[1]:9} {x['n']:3}  {x['found']:2}({x['alone']:2}) -> "
                     f"{y['found']:2}({y['alone']:2})  {x['wrong']:2} -> {y['wrong']:2} "
                     f"{x['missed']:2} -> {y['missed']:2} {x['false']:2} -> {y['false']:2}   "
                     f"{x['rate_pct']} [{x['ci_low']}, {x['ci_high']}] -> "
                     f"{y['rate_pct']} [{y['ci_low']}, {y['ci_high']}]")
    p = common.paired([r for r in base if r["split"] == split],
                      [r for r in new if r["split"] == split])
    lines.append(f"paired: {p}")
    return "\n".join(lines)


# ---------------------------------------------------------------- simulation
_PLANS = {}
_REAL_PLANS = sim_cache.plans


def sim_plans(cache):
    if cache not in _PLANS:
        _PLANS[cache] = list(_REAL_PLANS(cache))
    return _PLANS[cache]


def sim_rescore(cache, scorer=None, sets=("confirm", "fresh")):
    """sim_cache.rescore() on plans kept in memory."""
    real = sim_cache.plans
    sim_cache.plans = lambda c: sim_plans(cache)
    try:
        return sim_cache.rescore(cache, scorer, sets)
    finally:
        sim_cache.plans = real


def sim_sum(rows):
    """Totals over all geometries per set: valid, wrong, missed, healthy false."""
    t = sim_cache.totals(rows)
    out = {}
    for (s, g), c in t.items():
        a = out.setdefault(s, Counter())
        a.update(c)
    return {s: dict(c) for s, c in out.items()}


def sim_scorer(**options):
    return lambda env, rev, nominal, geometry: rv.indicators_r2(env, rev, nominal, geometry,
                                                               **options)
