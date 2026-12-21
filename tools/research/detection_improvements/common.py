"""Shared harness for the detection improvement study.

Fixes the held-out split before any tuning, caches every public record at the
node's 10 kHz with its speed pulses and the package R baseline result, and
scores a variant against that baseline with Wilson intervals.

The records are untrusted and stay outside Git: pass the folders as
arguments and run every script with python -I. The cache holds derived
signals only and lives outside the repository (default: a folder given by
--cache or the DETECTION_CACHE environment variable).
"""
from collections import Counter, defaultdict
import json
import math
import os
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ORDER = HERE.parent/"order_analysis"
sys.path.insert(0, str(ORDER))
sys.path.insert(0, str(HERE))

import numpy as np                                      # noqa: E402
import analysis                                         # noqa: E402
import real_data as rd                                  # noqa: E402

KEYS = ("BPFO", "BPFI", "BSF", "FTF")
DATASETS = ("CWRU", "Ottawa", "UORED", "Paderborn")
NONCOMMERCIAL = {"Paderborn"}   # CC BY-NC 4.0: label "clarify with KAt before product use"

# ---------------------------------------------------------------- split
# Fixed on 2026-12-21 before any variant was scored. Do not change it after
# results have been seen; report a new split as a new run.
#
#   Paderborn  measurements 1-10 tune, 11-20 test (same three bearings in both)
#   Ottawa     trials 1-2 tune, trial 3 test (one bearing per fault type)
#   UORED      bearings 4, 5, 9, 10, 14, 15, 19, 20 test with their healthy
#              records (_0); the other 12 bearings tune
#   CWRU       eight files, one healthy: never tuned on, test only
#
# Cross-dataset: a parameter fitted on the tune parts of three data sets is
# scored on the test part of the fourth (leave one data set out).
UORED_TEST = {4, 5, 9, 10, 14, 15, 19, 20}


def split_of(meta):
    d = meta["dataset"]
    if d == "CWRU":
        return "test"
    if d == "Paderborn":
        return "test" if int(meta["measurement"]) >= 11 else "tune"
    if d == "Ottawa":
        return "test" if int(meta["measurement"]) == 3 else "tune"
    if d == "UORED":
        n = int(meta["bearing"].split("_")[1])
        return "test" if n in UORED_TEST else "tune"
    raise ValueError(d)


def fault_type(meta):
    """Short label for tables: healthy, outer, inner, ball, cage, combined."""
    e = meta["expected"]
    return {"": "healthy", "BPFO": "outer", "BPFI": "inner", "BSF": "ball", "FTF": "cage"}.get(
        e, "combined")


# ---------------------------------------------------------------- cache
def cache_dir(path=None):
    p = Path(path or os.environ.get("DETECTION_CACHE", ""))
    if not str(p):
        raise SystemExit("Pass --cache or set DETECTION_CACHE")
    return p


def record_id(meta):
    return f"{meta['dataset']}__{meta['bearing']}__{meta['condition'].replace(' ', '-')}__{meta['measurement']}"


def load_cached(folder, dataset=None, split=None):
    """Yield (meta, arrays) per cached record; arrays has x, pulses and, where
    present, pulses_measured, envelope_g, raw_g."""
    folder = Path(folder)
    for meta_path in sorted(folder.glob("*.json")):
        meta = json.loads(meta_path.read_text())
        if dataset and meta["dataset"] != dataset:
            continue
        if split and meta["split"] != split:
            continue
        with np.load(meta_path.with_suffix(".npz")) as z:
            arrays = {k: z[k] for k in z.files}
        yield meta, arrays


def metas(folder):
    return [json.loads(p.read_text()) for p in sorted(Path(folder).glob("*.json"))]


# ---------------------------------------------------------------- outcome
def outcome(suspects, expected, state="ok"):
    """found_alone, found_extra, wrong, missed, false, quiet or invalid."""
    if state == "invalid":
        return "invalid"
    s = set(suspects)
    exp = set(expected.split()) if expected else set()
    if not exp:
        return "false" if s else "quiet"
    if exp & s:
        return "found_alone" if s <= exp else "found_extra"
    return "wrong" if s else "missed"


def wilson(k, n, z=1.96):
    """95 % Wilson interval of k of n as (low, high) in percent."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = k/n
    centre = (p + z*z/(2*n))/(1 + z*z/n)
    half = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))/(1 + z*z/n)
    return (100*max(0, centre-half), 100*min(1, centre+half))


def summarise(rows, by=("dataset", "fault_type")):
    """rows: dicts with dataset, fault_type, outcome. Returns one dict per
    group with n, found (alone + extra), alone, wrong, missed, false, quiet,
    invalid and Wilson intervals of found (faulty) or false (healthy)."""
    groups = defaultdict(Counter)
    for r in rows:
        groups[tuple(r[k] for k in by)][r["outcome"]] += 1
    out = []
    for key, c in sorted(groups.items()):
        n = sum(c.values())
        valid = n - c["invalid"]
        found = c["found_alone"] + c["found_extra"]
        row = dict(zip(by, key), n=n, valid=valid, found=found, alone=c["found_alone"],
                   wrong=c["wrong"], missed=c["missed"], false=c["false"], quiet=c["quiet"],
                   invalid=c["invalid"])
        k = c["false"] if key[-1] == "healthy" else found
        lo, hi = wilson(k, valid)
        row["rate_pct"] = round(100*k/valid, 1) if valid else float("nan")
        row["ci_low"], row["ci_high"] = round(lo, 1), round(hi, 1)
        out.append(row)
    return out


def fmt_summary(rows, title=""):
    lines = [title] if title else []
    lines.append(f"{'dataset':10} {'type':9} {'n':>4} {'found':>5} {'alone':>5} {'wrong':>5} "
                 f"{'missed':>6} {'false':>5} {'inval':>5}  rate [95% CI]")
    for r in rows:
        lines.append(f"{r['dataset']:10} {r['fault_type']:9} {r['n']:4} {r['found']:5} {r['alone']:5} "
                     f"{r['wrong']:5} {r['missed']:6} {r['false']:5} {r['invalid']:5}  "
                     f"{r['rate_pct']}% [{r['ci_low']}, {r['ci_high']}]")
    return "\n".join(lines)


def paired(base_rows, new_rows):
    """Per-record change between two runs keyed by record id: counts of
    better, worse and unchanged outcomes. Better means healthy quiet instead
    of false, or found instead of not found, or alone instead of extra."""
    rank = dict(found_alone=3, found_extra=2, wrong=0, missed=0, quiet=1, false=0, invalid=-1)
    base = {r["id"]: r for r in base_rows}
    c = Counter()
    for r in new_rows:
        b = base.get(r["id"])
        if not b:
            continue
        d = rank[r["outcome"]] - rank[b["outcome"]]
        c["better" if d > 0 else "worse" if d < 0 else "same"] += 1
    return dict(c)


# ---------------------------------------------------------------- spectra
def suspects_of(scored):
    return [k for k in KEYS if scored[k]["suspect"]]


def baseline_scores(arrays, meta):
    """Package R indicators from the cached envelope order spectrum."""
    env = arrays["envelope_g"]
    rev = int(meta["revolutions"])
    nominal = analysis.orders(meta["geometry"])
    return analysis.indicators(env, rev, nominal)


def axis_of(env, rev):
    return np.arange(len(env))/rev
