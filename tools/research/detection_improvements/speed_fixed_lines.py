"""Fixed-frequency lines in healthy records: mains-locked or shaft-locked?

    python -I speed_fixed_lines.py --cache <cache>

Per healthy record: contrast and frequency of the strongest envelope line
(2-4 kHz band, spectrum in Hz) within 0.4 Hz of k * mains / 2 for k = 1..6,
and the order that line has at the record's main speed path. A line that
keeps its frequency when the speed changes is not a shaft or bearing line.
Writes results/speed_fixed_lines.csv.
"""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common                                           # noqa: E402
from common import np                                   # noqa: E402
import speed_estimate as se                             # noqa: E402

MAINS = dict(Paderborn=50., CWRU=60., Ottawa=60., UORED=60.)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    a = p.parse_args()
    rows = []
    for meta, arrays in common.load_cached(a.cache):
        if meta["fault_type"] != "healthy" or meta["dataset"] == "Ottawa":
            continue
        x = arrays["x"].astype(float)
        hz, db = se.contrast_spectrum(se.slow(se.envelope(x)), se.FS/se.STEP)
        rate = meta["rpm"]/60
        row = dict(id=meta["id"], dataset=meta["dataset"], condition=meta["condition"],
                   split=meta["split"], rate_hz=round(rate, 3), suspects=" ".join(meta["suspects"]))
        for k in range(1, 7):
            f = k*MAINS[meta["dataset"]]/2
            near = np.flatnonzero(abs(hz-f) <= .4)
            i = near[np.argmax(db[near])]
            row[f"k{k}_hz"] = round(float(hz[i]), 2)
            row[f"k{k}_db"] = round(float(db[i]), 1)
            row[f"k{k}_order"] = round(float(hz[i])/rate, 3)
        rows.append(row)
    with open(HERE/"results"/"speed_fixed_lines.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    g = defaultdict(list)
    for r in rows:
        g[(r["dataset"], r["condition"] if r["dataset"] == "Paderborn" else "", r["split"])].append(r)
    print("group n | per k = 1..6 (k * mains / 2): records with a line of 12 dB or more, median Hz")
    for key, rs in sorted(g.items()):
        cells = []
        for k in range(1, 7):
            hit = [r for r in rs if r[f"k{k}_db"] >= 12]
            cells.append(f"{len(hit):2}" + (f" @{np.median([r[f'k{k}_hz'] for r in hit]):6.2f}" if hit else "        "))
        print(f"{' '.join(key):28} {len(rs):3} | " + " | ".join(cells))


if __name__ == "__main__":
    main()
