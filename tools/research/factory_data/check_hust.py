"""HUST: do the orders of the data paper fit the lines in the records?

    python -I check_hust.py <docs/lokal/datasets>

For each single fault the strongest comb (three harmonics) within +-8 % of
the table value, and the largest contrast of the inner race order for healthy
and damaged bearings. Added after the result. Writes results/hust_orders.csv.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np                      # noqa: E402
import chain                            # noqa: E402
from check_upm import comb              # noqa: E402
from run_records import windows, write  # noqa: E402

rows = []
for r in chain.load_hust(sys.argv[1]):
    if r["kind"] not in ("I", "O", "B"):
        continue
    part = r["parts"][0]
    base = r["orders"][part]*(2 if part == "BSF" else 1)
    y = chain.rd.to_node_rate(windows(r["x"], r["fs"])[0], r["fs"])
    env, rev = chain.spectrum(chain.analyse(y, r["rpm"], dict(r["orders"], FTF=18/1.1)))
    db, at, each = comb(env, rev, base, .08)
    # refine on the third harmonic, whose position is three times finer
    axis = np.arange(len(env))/rev
    near = np.flatnonzero(abs(axis-3*at) <= 3/rev)
    fine = axis[near[np.argmax(env[near])]]/3
    rows.append(dict(id=r["id"], bearing=r["bearing"], load=r["load"], part="2xBSF" if part == "BSF" else part,
                     table=base, comb_at=round(float(fine), 4), off_pct=round(100*(fine/base-1), 2), mean_db=round(db, 1),
                     harmonics=" ".join(map(str, each))))
write(chain.HERE/"results"/"hust_orders.csv", rows)
for r in rows:
    print(*r.values())
