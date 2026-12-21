"""Varying speed limit: the 2.4 speed ratio of analyse(), a wider angular
filter and a shorter, steadier analysis window.

    python -I speed_window.py --cache <cache>

Variants per record: full (baseline), stable5 / stable7 (the steadiest 5 s or
7 s of the record, always), fallback5 (the steadiest 5 s only when the full
window is invalid), wide48 (angular low-pass at 48 instead of 32 times the
lowest speed: ratio limit 3.6). Writes results/speed_window.csv and
results/speed_window_summary.csv.
"""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common                                           # noqa: E402
from common import analysis, np, KEYS                   # noqa: E402
import speed_estimate as se                             # noqa: E402

VARIANTS = ("full", "stable5", "stable7", "fallback5", "wide48")


def chain(x, pulses, geometry, expected, cutoff=32.):
    state, reason, scored, rev, _ = se.analyse_wide(x, pulses, 1, geometry, cutoff_orders=cutoff)
    if state == "invalid":
        return "invalid", "", reason
    s = [k for k in KEYS if scored[k]["suspect"]]
    return common.outcome(s, expected), " ".join(s), ""


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    a = p.parse_args()
    rows = []
    for meta, arrays in common.load_cached(a.cache):
        x, pulses = arrays["x"].astype(float), arrays["pulses"]
        seconds = len(x)/analysis.FS
        r = se.rates(pulses)
        full = chain(x, pulses, meta["geometry"], meta["expected"])
        assert full[0] == meta["outcome"], (meta["id"], full, meta["outcome"])
        for v in VARIANTS:
            ratio, start, length = float(r.max()/r.min()), 0., seconds
            if v == "full":
                out = full
            elif v == "wide48":
                out = chain(x, pulses, meta["geometry"], meta["expected"], 48.)
            elif v == "fallback5" and full[0] != "invalid":
                out = full
            else:
                length = min(seconds, 7. if v == "stable7" else 5.)
                start, ratio = se.stable_window(pulses, length, seconds)
                xs, ps = se.cut(x, pulses, start, length)
                out = chain(xs, ps, meta["geometry"], meta["expected"])
            rows.append(dict(id=meta["id"], dataset=meta["dataset"], split=meta["split"],
                             fault_type=meta["fault_type"], condition=meta["condition"], variant=v,
                             start_s=round(start, 2), window_s=round(length, 2),
                             speed_ratio=round(ratio, 3), outcome=out[0], suspects=out[1],
                             reason=out[2]))
    out = HERE/"results"
    with open(out/"speed_window.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    groups = defaultdict(list)
    for r in rows:
        groups[(r["split"], r["variant"])].append(r)
    base = {s: groups[(s, "full")] for s in ("tune", "test")}
    summary = []
    for (split, v), rs in sorted(groups.items()):
        pair = common.paired(base[split], rs)
        for s in common.summarise(rs):
            summary.append(dict(split=split, variant=v, **s))
        print(f"{split} {v}: paired vs full {pair}")
        print(common.fmt_summary([s for s in common.summarise(rs) if s["dataset"] != "Paderborn"]))
    with open(out/"speed_window_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(summary[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(summary)


if __name__ == "__main__":
    main()
