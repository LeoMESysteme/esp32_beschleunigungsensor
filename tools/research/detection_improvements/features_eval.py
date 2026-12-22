"""Features study: tune and score signal-level variants on the public records.

    python -I features_eval.py --cache <record cache> --grid <grid.pkl> --phase tune
    python -I features_eval.py --cache <record cache> --grid <grid.pkl> --phase test

Phase tune prints and writes only numbers of the tune part: every fixed
(pre-processing, band, envelope average) combination, the band selection
criteria and the leave-one-data-set-out choice. Phase test scores the
variants named in FROZEN on the test part, next to the baseline, and writes
results/features_test.csv, features_lodo.csv and features_records.csv.

Pre-processing: none, cpw (cepstrum pre-whitening), tsa (raw synchronous
average removed), tsacpw. sync = 1: per-revolution average of the envelope
removed before the FFT.
"""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path
import pickle
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common                                               # noqa: E402
import features_build as fb                                 # noqa: E402

RESULTS = HERE/"results"
BASE = ("none", (2000, 4000), 0)
RACES = ("BPFO", "BPFI")
NC = " (CC BY-NC; clarify with KAt before product use)"


def label(dataset):
    return dataset + (NC if dataset in common.NONCOMMERCIAL else "")


# ---------------------------------------------------------------- variants
def fixed(key):
    """Variant: one (pre, band, sync) for every record."""
    return lambda meta, g, env: key


def per_record(pre, stat, direction, sync=0):
    """Variant: the band with the largest or smallest statistic of the record."""
    sign = 1 if direction == "max" else -1

    def choose(meta, g, env):
        band = max(fb.BANDS, key=lambda b: (sign*value(g[(pre, b, 0)], stat), b == BASE[1]))
        return (pre, band, sync)
    return choose


def value(entry, stat):
    if stat == "infogram":
        return (entry["negentropy_time"] + entry["negentropy_spectrum"])/2
    return entry[stat]


def learning_ids(meta, metas):
    """Healthy records that stand for the learning recording of the
    installation of `meta` (never from the test part, except where a data set
    has no other healthy record: CWRU 98 and the UORED _0 record of the same
    bearing)."""
    d = meta["dataset"]
    if d == "CWRU":
        return [m["id"] for m in metas if m["dataset"] == d and not m["expected"]]
    if d == "UORED":
        n = meta["bearing"].split("_")[1]
        return [m["id"] for m in metas if m["dataset"] == d and not m["expected"]
                and m["bearing"].split("_")[1] == n]
    return [m["id"] for m in metas if m["dataset"] == d and not m["expected"]
            and m["condition"] == meta["condition"] and m["split"] == "tune"]


def per_installation(pre, stat, direction, grid, metas, sync=0):
    """Variant: the band whose statistic, averaged over the healthy learning
    records of the installation, is largest or smallest."""
    sign = 1 if direction == "max" else -1
    cache = {}

    def choose(meta, g, env):
        ids = tuple(i for i in learning_ids(meta, metas) if grid[i].get((pre, BASE[1], 0)))
        if not ids:
            return (pre, BASE[1], sync)
        if ids not in cache:
            mean = {b: sum(value(grid[i][(pre, b, 0)], stat) for i in ids)/len(ids) for b in fb.BANDS}
            cache[ids] = max(fb.BANDS, key=lambda b: (sign*mean[b], b == BASE[1]))
        return (pre, cache[ids], sync)
    return choose


def races_only(inner):
    """Variant on top of another: rolling element and cage never raise a
    suspect on their own (low-confidence policy)."""
    def choose(meta, g, env):
        key = inner(meta, g, env)
        return ("policy", key)
    return choose


def run(variant, metas, grid):
    """One row per record: id, dataset, fault_type, split, outcome, suspects,
    noted (low-confidence components that package R would have raised)."""
    rows = []
    for meta in metas:
        g = grid[meta["id"]]
        row = dict(id=meta["id"], dataset=meta["dataset"], fault_type=meta["fault_type"],
                   split=meta["split"], band="", noted="")
        if g.get("none", 0) is None:
            rows.append(dict(row, outcome="invalid", suspects=""))
            continue
        key = variant(meta, g, None)
        policy = key[0] == "policy"
        if policy:
            key = key[1]
        suspects = list(g[key]["suspects"])
        if policy:
            row["noted"] = " ".join(k for k in suspects if k not in RACES)
            suspects = [k for k in suspects if k in RACES]
        row.update(outcome=common.outcome(suspects, meta["expected"]), suspects=" ".join(suspects),
                   band=f"{key[0]} {key[1][0]}-{key[1][1]} sync={key[2]}")
        rows.append(row)
    return rows


def objective(rows):
    """Tune objective, fixed before any variant was scored: per data set the
    mean of (found among valid faulty records) and (quiet among valid healthy
    records); then the mean over the data sets. 1 is perfect."""
    per = defaultdict(Counter)
    for r in rows:
        if r["outcome"] == "invalid":
            continue
        c = per[r["dataset"]]
        if r["fault_type"] == "healthy":
            c["healthy"] += 1
            c["quiet"] += r["outcome"] == "quiet"
        else:
            c["faulty"] += 1
            c["found"] += r["outcome"].startswith("found")
            c["alone"] += r["outcome"] == "found_alone"
    parts = [(c["found"]/c["faulty"] + c["quiet"]/c["healthy"])/2 for c in per.values()
             if c["faulty"] and c["healthy"]]
    return sum(parts)/len(parts) if parts else float("nan"), per


def short(per):
    return "  ".join(f"{d[:3]} found {c['found']}/{c['faulty']} alone {c['alone']} "
                     f"false {c['healthy']-c['quiet']}/{c['healthy']}" for d, c in sorted(per.items()))


def part(rows, split, without=None, only=None):
    return [r for r in rows if r["split"] == split and r["dataset"] != without
            and (only is None or r["dataset"] == only)]


# ---------------------------------------------------------------- candidates
def candidates(metas, grid):
    c = {}
    for pre in fb.PRE:
        for band in fb.BANDS:
            for sync in (0, 1):
                c[f"fixed {pre} {band[0]}-{band[1]} sync={sync}"] = fixed((pre, band, sync))
    for pre in ("none", "cpw"):
        for sync in (0, 1):
            for stat in ("kurtosis", "negentropy_time", "negentropy_spectrum", "infogram", "peak"):
                c[f"record max {stat} {pre} sync={sync}"] = per_record(pre, stat, "max", sync)
            for stat, direction in (("kurtosis", "min"), ("negentropy_spectrum", "min"),
                                    ("peak", "min"), ("kurtosis", "max")):
                c[f"installation {direction} {stat} {pre} sync={sync}"] = per_installation(
                    pre, stat, direction, grid, metas, sync)
    return c


FAMILIES = {   # groups of candidates with a fitted choice, for leave-one-data-set-out
    "fixed band, no pre-processing": lambda n: n.startswith("fixed none") and n.endswith("sync=0"),
    "fixed band, envelope average removed": lambda n: n.startswith("fixed none") and n.endswith("sync=1"),
    "fixed band and pre-processing, any": lambda n: n.startswith("fixed"),
    "fixed band, CPW": lambda n: n.startswith("fixed cpw "),
    "band criterion per record": lambda n: n.startswith("record"),
    "band criterion per installation": lambda n: n.startswith("installation"),
}

# Frozen after phase tune (2026-12-21), before any test number was computed.
# name: (candidate name, low-confidence policy for rolling element and cage)
FROZEN = {
    "envelope average removed": ("fixed none 2000-4000 sync=1", False),
    "raw average removed": ("fixed tsa 2000-4000 sync=0", False),
    "raw and envelope average removed": ("fixed tsa 2000-4000 sync=1", False),
    "CPW, 2-4 kHz": ("fixed cpw 2000-4000 sync=0", False),
    "CPW, 2-4 kHz, envelope average removed": ("fixed cpw 2000-4000 sync=1", False),
    "CPW, 0.5-4.9 kHz": ("fixed cpw 500-4900 sync=0", False),
    "CPW, 0.5-4.9 kHz, envelope average removed": ("fixed cpw 500-4900 sync=1", False),
    "CPW, 1.5-2.5 kHz, envelope average removed (best fixed combination on tune)":
        ("fixed cpw 1500-2500 sync=1", False),
    "2.5-3.5 kHz (best fixed band without pre-processing on tune)":
        ("fixed none 2500-3500 sync=0", False),
    "band per record: largest kurtosis": ("record max kurtosis none sync=0", False),
    "band per record: largest kurtosis, CPW, envelope average removed (best per record on tune)":
        ("record max kurtosis cpw sync=1", False),
    "band per record: infogram, envelope average removed": ("record max infogram none sync=1", False),
    "band per record: largest contrast at the bearing orders, envelope average removed":
        ("record max peak none sync=1", False),
    "band per installation: quietest at the bearing orders, envelope average removed":
        ("installation min peak none sync=1", False),
    "band per installation: quietest at the bearing orders, CPW, envelope average removed "
    "(best per installation on tune)": ("installation min peak cpw sync=1", False),
    "band per installation: least impulsive, envelope average removed":
        ("installation min kurtosis none sync=1", False),
    "low-confidence rolling element and cage": ("fixed none 2000-4000 sync=0", True),
    "envelope average removed, low-confidence rolling element and cage":
        ("fixed none 2000-4000 sync=1", True),
}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    p.add_argument("--grid", required=True)
    p.add_argument("--phase", choices=("tune", "test"), required=True)
    a = p.parse_args()
    RESULTS.mkdir(exist_ok=True)
    metas = common.metas(a.cache)
    with open(a.grid, "rb") as f:
        grid = pickle.load(f)
    cands = candidates(metas, grid)
    rows = {name: run(v, metas, grid) for name, v in cands.items()}
    base = rows["fixed none 2000-4000 sync=0"]
    mismatch = [r["id"] for r, m in zip(base, metas) if r["outcome"] != m["outcome"]]
    print("baseline from the band cache differs from the record cache in", len(mismatch), mismatch)

    if a.phase == "tune":
        table = []
        for name, rs in rows.items():
            score, per = objective(part(rs, "tune"))
            table.append((score, name, per))
        table.sort(key=lambda t: -t[0])
        with open(RESULTS/"features_tune_grid.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow("candidate objective dataset faulty found alone healthy false".split())
            for score, name, per in table:
                for d, c in sorted(per.items()):
                    w.writerow([name, round(score, 4), d, c["faulty"], c["found"], c["alone"],
                                c["healthy"], c["healthy"]-c["quiet"]])
        print("\nTUNE part. objective = mean over data sets of (found rate + quiet rate)/2")
        print("top 25 of", len(table))
        for score, name, per in table[:25]:
            print(f"{score:.3f}  {name:46} {short(per)}")
        print("\nnamed candidates")
        for score, name, per in table:
            if (name.startswith(("record", "installation")) or " 2000-4000 " in name
                    or " 500-4900 " in name or " 2500-3500 " in name):
                print(f"{score:.3f}  {name:46} {short(per)}")
        print("\nbest of each family on the tune part of the data sets left in")
        for family, member in FAMILIES.items():
            for out in (None, "Ottawa", "UORED", "Paderborn"):
                best = max((n for n in rows if member(n)),
                           key=lambda n: (objective(part(rows[n], "tune", without=out))[0],
                                          n == "fixed none 2000-4000 sync=0"))
                print(f"  {family:38} without {str(out):9} -> {best}")
        return

    # ------------------------------------------------------------ test
    out_rows, record_rows = [], []

    def report(name, rs, note=""):
        print(f"\n=== {name} {note}")
        for split in ("tune", "test"):
            print(common.fmt_summary(common.summarise(part(rs, split)), f"-- {split}"))
            print("   paired against the baseline:", common.paired(part(base, split), part(rs, split)))
            for s in common.summarise(part(rs, split)):
                b = [x for x in common.summarise(part(base, split))
                     if (x["dataset"], x["fault_type"]) == (s["dataset"], s["fault_type"])][0]
                pr = common.paired([r for r in part(base, split, only=s["dataset"])
                                    if r["fault_type"] == s["fault_type"]],
                                   [r for r in part(rs, split, only=s["dataset"])
                                    if r["fault_type"] == s["fault_type"]])
                out_rows.append(dict(variant=name, split=split, dataset=label(s["dataset"]),
                                     fault_type=s["fault_type"],
                                     **{k: s[k] for k in ("n", "valid", "found", "alone", "wrong",
                                                          "missed", "false", "invalid", "rate_pct",
                                                          "ci_low", "ci_high")},
                                     base_found=b["found"], base_alone=b["alone"],
                                     base_false=b["false"], base_rate_pct=b["rate_pct"],
                                     base_ci_low=b["ci_low"], base_ci_high=b["ci_high"],
                                     better=pr.get("better", 0), worse=pr.get("worse", 0),
                                     same=pr.get("same", 0)))
        for r in rs:
            record_rows.append(dict(variant=name, **r))

    report("baseline (package R, 2-4 kHz)", base)
    for name, (cand, policy) in FROZEN.items():
        v = cands[cand]
        rs = run(races_only(v) if policy else v, metas, grid)
        report(name, rs, f"[{cand}{', low-confidence policy' if policy else ''}]")

    # leave one data set out: the choice inside a family is fitted on the tune
    # parts of the other data sets and scored on the test part of the one left out
    lodo = []
    print("\n=== leave one data set out")
    for family, member in FAMILIES.items():
        for out in common.DATASETS:
            best = max((n for n in rows if member(n)),
                       key=lambda n: (objective(part(rows[n], "tune", without=out))[0],
                                      n == "fixed none 2000-4000 sync=0"))
            for s in common.summarise(part(rows[best], "test", only=out)):
                b = [x for x in common.summarise(part(base, "test", only=out))
                     if x["fault_type"] == s["fault_type"]][0]
                lodo.append(dict(family=family, left_out=label(out), chosen=best,
                                 fault_type=s["fault_type"], n=s["n"], valid=s["valid"],
                                 found=s["found"], alone=s["alone"], false=s["false"],
                                 rate_pct=s["rate_pct"], ci_low=s["ci_low"], ci_high=s["ci_high"],
                                 base_found=b["found"], base_alone=b["alone"], base_false=b["false"]))
            score, per = objective(part(rows[best], "test", only=out))
            bscore, bper = objective(part(base, "test", only=out))
            print(f"{family:38} {out:9} chosen {best:44} test: {short(per)} | baseline: {short(bper)}")
    for path, data in (("features_test.csv", out_rows), ("features_lodo.csv", lodo),
                       ("features_records.csv", record_rows)):
        with open(RESULTS/path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, list(data[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(data)


if __name__ == "__main__":
    main()
