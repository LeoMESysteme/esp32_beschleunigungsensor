"""Madrid: the order check of PROTOCOL.md on the deepest race faults only.

    python -I check_upm.py <docs/lokal/datasets>

For the outer and inner race fault F4: the strongest comb (mean contrast of
the first three harmonics) with its order free within +-10 % of the stand-in
order, in the node band and, for information, in bands the node cannot
measure. The healthy records show what chance gives. Writes results/upm_orders.csv.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np                      # noqa: E402
import chain                            # noqa: E402
from run_records import windows, write  # noqa: E402

BANDS = ((2000, 4000), (4000, 6000), (6000, 8000), (6100, 8100), (8000, 10000), (10000, 12000))


def comb(env, rev, centre, reach=.10):
    axis = np.arange(len(env))/rev
    best = (-np.inf, centre, ())
    for o in np.arange(centre*(1-reach), centre*(1+reach), .5/rev):
        s = []
        for m in (1, 2, 3):
            half = 1/rev
            near = np.abs(axis-m*o) <= half
            side = (np.abs(axis-m*o) > half+2/rev) & (np.abs(axis-m*o) < half+1.5) & (axis > .1)
            if not near.any() or not side.any():
                break
            s.append(20*np.log10(max(env[near].max(), 1e-12)/max(np.median(env[side]), 1e-12)))
        if len(s) == 3 and np.mean(s) > best[0]:
            best = (float(np.mean(s)), float(o), tuple(round(v, 1) for v in s))
    return best


def main(data):
    rows = []
    for r in chain.load_upm(data):
        if (r["kind"], r["level"]) not in (("OR", "F4"), ("IR", "F4"), ("EE", "F0")):
            continue
        x = windows(r["x"], r["fs"])[0]
        for band in BANDS:
            if band == (2000, 4000):
                y, limits = chain.rd.to_node_rate(x, r["fs"]), band
            else:
                y, limits = chain.rd.shifted(x - x.mean(), r["fs"], band)
            # 3 x BPFI = 25 orders: ask the chain for a longer spectrum by a dummy order
            table = chain.UPM_STANDIN
            orders = dict(table, FTF=27/1.1)
            env, rev = chain.spectrum(chain.analyse(y, r["rpm"], orders, limits))
            for part in ("BPFO", "BPFI"):
                score, at, each = comb(env, rev, table[part])
                rows.append(dict(id=r["id"], band=f"{band[0]}-{band[1]}", part=part, table=table[part],
                                 comb_at=round(at, 3), off_pct=round(100*(at/table[part]-1), 2),
                                 mean_db=round(score, 1), harmonics=" ".join(map(str, each))))
    write(chain.HERE/"results"/"upm_orders.csv", rows)
    for r in rows:
        print(*r.values())


if __name__ == "__main__":
    main(sys.argv[1])
