"""Export the two envelope order spectra of the figure on bearing orders.

    python -I figure_spectra.py <docs/lokal/datasets>      writes results/figure_spectra.csv
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np                      # noqa: E402
import chain                            # noqa: E402
from run_records import windows, write  # noqa: E402


def main(data):
    rows = []
    wanted = [(r, 10.) for r in chain.load_upm(data) if r["id"].startswith("13_500_S1_OR_F4")]
    wanted += [(r, 10.) for r in chain.load_hust(data) if r["id"] == "B600"]
    for r, top in wanted:
        y = chain.rd.to_node_rate(windows(r["x"], r["fs"])[0], r["fs"])
        env, rev = chain.spectrum(chain.analyse(y, r["rpm"], r["orders"]))
        axis = np.arange(len(env))/rev
        db = 20*np.log10(np.maximum(env, 1e-12)/np.median(env[axis > .5]))
        step = max(1, round(rev*.04))       # largest line per 0.04 orders
        for i in range(0, int(top*rev), step):
            j = i + int(np.argmax(db[i:i+step]))
            rows.append(dict(id=r["id"], order=round(float(axis[j]), 4), db=round(float(db[j]), 1)))
    write(chain.HERE/"results"/"figure_spectra.csv", rows)


if __name__ == "__main__":
    main(sys.argv[1])
