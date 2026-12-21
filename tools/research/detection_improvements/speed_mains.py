"""Mains-locked lines: re-score the cached spectra with indicators_mains().

    python -I speed_mains.py --cache <cache> [--sim <simcache>]

Variants: package R (baseline), mains harmonics masked (divisor 1), mains/2
harmonics masked (divisor 2: synchronous speed of a four-pole motor), each
also with the whole-order notch prototype for comparison. Mains: 50 Hz for
Paderborn, 60 Hz for the North American sets. Records with a speed ratio
over 1.05 within the window are scored without the mask. Writes
results/speed_mains.csv and results/speed_mains_summary.csv.
"""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common                                           # noqa: E402
from common import analysis, np, rd, KEYS               # noqa: E402
import speed_estimate as se                             # noqa: E402

MAINS = dict(Paderborn=50., CWRU=60., Ottawa=60., UORED=60.)
VARIANTS = ("baseline", "mains1", "mains2", "notch")


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    p.add_argument("--sim")
    a = p.parse_args()
    rows = []
    for meta, arrays in common.load_cached(a.cache):
        if "envelope_g" not in arrays:
            continue
        env, rev = arrays["envelope_g"], int(meta["revolutions"])
        nominal = analysis.orders(meta["geometry"])
        steady = meta["rpm_high"] <= 1.05*meta["rpm_low"]
        rate = meta["speed_rpm"]/60 if steady else None
        for v in VARIANTS:
            if v == "notch":
                s = rd.indicators_notched(env, rev, nominal, rd.notch_keys(meta["geometry"]))
            else:
                s = se.indicators_mains(env, rev, nominal, rate if v != "baseline" else None,
                                        MAINS[meta["dataset"]], divisor=2 if v == "mains2" else 1)
            sus = [k for k in KEYS if s[k]["suspect"]]
            rows.append(dict(id=meta["id"], dataset=meta["dataset"], split=meta["split"],
                             fault_type=meta["fault_type"], condition=meta["condition"], variant=v,
                             suspects=" ".join(sus), outcome=common.outcome(sus, meta["expected"])))
    out = HERE/"results"
    with open(out/"speed_mains.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    groups = defaultdict(list)
    for r in rows:
        groups[(r["split"], r["variant"])].append(r)
    summary = []
    for (split, v), rs in sorted(groups.items()):
        pair = common.paired(groups[(split, "baseline")], rs)
        for s in common.summarise(rs):
            summary.append(dict(split=split, variant=v, **s))
        print(f"{split} {v}: paired vs baseline {pair}")
        print("\n".join(common.fmt_summary(common.summarise(rs)).split("\n")[1:]))
    with open(out/"speed_mains_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(summary[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(summary)
    if a.sim:
        import sim_cache
        base = sim_cache.rescore(a.sim)
        for divisor in (1, 2):
            # the simulated windows carry no mains line; assume 1500 rpm and
            # 50 Hz, the worst case: mains/2 lies on every whole order
            new = sim_cache.rescore(a.sim, lambda env, rev, nominal, g: se.indicators_mains(
                env, rev, nominal, 25., 50., divisor=divisor))
            print(f"simulated regression, mask assumed at 25 rev/s, 50 Hz, divisor {divisor}")
            print(sim_cache.compare(base, new))


if __name__ == "__main__":
    main()
