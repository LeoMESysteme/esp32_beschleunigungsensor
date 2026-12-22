"""Speed tolerance: how much speed error the diagnosis survives.

    python -I speed_tolerance.py --cache <cache> [--workers 3]

Every cached record is analysed again with its main speed path multiplied by
1 + e (constant error) and with a linear drift of the error across the
window. Writes results/speed_tolerance.csv (one row per record and error) and
results/speed_tolerance_summary.csv (per split, dataset, fault type, error).
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common                                           # noqa: E402
from common import analysis, np, rd, KEYS               # noqa: E402
import speed_estimate as se                             # noqa: E402

ERRORS = (.0005, .001, .002, .005, .01, .02)
CASES = ([("const", 0.)] + [("const", s*e) for e in ERRORS for s in (-1, 1)]
         + [("drift", d) for d in (.001, .002, .005, .01, .02, .04)])


def run(meta, arrays):
    x = arrays["x"].astype(float)
    seconds = len(x)/analysis.FS
    ppr = 16 if "pulses16" in arrays else 1
    source = arrays["pulses16"] if ppr == 16 else arrays["pulses"]
    rows = []
    for kind, value in CASES:
        p = se.drifted(source, seconds, error=value if kind == "const" else 0.,
                       drift=value if kind == "drift" else 0., ppr=ppr)
        r = analysis.analyse(x, p, 1, geometry=meta["geometry"])
        ok = r["quality"]["state"] != "invalid"
        suspects = [k for k in KEYS if r["components"][k]["suspect"]] if ok else []
        exp = meta["expected"].split()
        score = max((r["components"][k]["score_db"] for k in exp), default=None) if ok else None
        notched = []
        if ok:      # the whole-order notch prototype on the same spectrum
            n = rd.indicators_notched(np.asarray(r["spectrum"]["envelope_g"]),
                                      int(round(1/r["spectrum"]["step"])),
                                      analysis.orders(meta["geometry"]), rd.notch_keys(meta["geometry"]))
            notched = [k for k in KEYS if n[k]["suspect"]]
        state = "ok" if ok else "invalid"
        rows.append(dict(id=meta["id"], dataset=meta["dataset"], split=meta["split"],
                         fault_type=meta["fault_type"], condition=meta["condition"], kind=kind,
                         error_pct=round(100*value, 3), suspects=" ".join(suspects),
                         expected_score_db=score,
                         outcome=common.outcome(suspects, meta["expected"], state),
                         suspects_notch=" ".join(notched),
                         outcome_notch=common.outcome(notched, meta["expected"], state)))
    return rows


def part(args):
    cache, ids = args
    out = []
    for meta, arrays in common.load_cached(cache):
        if meta["id"] in ids:
            out += run(meta, arrays)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    p.add_argument("--workers", type=int, default=3)
    a = p.parse_args()
    ids = [m["id"] for m in common.metas(a.cache)]
    chunks = [set(ids[i::a.workers]) for i in range(a.workers)]
    with ProcessPoolExecutor(a.workers) as pool:
        rows = [r for chunk in pool.map(part, [(a.cache, c) for c in chunks]) for r in chunk]
    rows.sort(key=lambda r: (r["id"], r["kind"], r["error_pct"]))
    out = HERE/"results"
    with open(out/"speed_tolerance.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    groups = defaultdict(list)
    for r in rows:
        groups[(r["split"], r["kind"], r["error_pct"])].append(r)
    summary = []
    for (split, kind, err), rs in sorted(groups.items()):
        notch = {(n["dataset"], n["fault_type"]): n for n in common.summarise(
            [dict(r, outcome=r["outcome_notch"]) for r in rs])}
        for s in common.summarise(rs):
            n = notch[(s["dataset"], s["fault_type"])]
            s.update(notch_found=n["found"], notch_alone=n["alone"], notch_false=n["false"])
            scores = [r["expected_score_db"] for r in rs if r["dataset"] == s["dataset"]
                      and r["fault_type"] == s["fault_type"] and r["expected_score_db"] is not None]
            summary.append(dict(split=split, kind=kind, error_pct=err, **s,
                                median_expected_score_db=round(float(np.median(scores)), 1) if scores else ""))
    with open(out/"speed_tolerance_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(summary[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(summary)
    print(len(rows), "rows")


if __name__ == "__main__":
    main()
