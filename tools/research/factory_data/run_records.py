"""Measure every record of the three new sets.

    python -I run_records.py --data <docs/lokal/datasets> --set sca --band A2
    python -I run_records.py --data ... --set hust | upm

Bands of SCA: "node" (2 to 4 kHz, part A) or A, B, C of part B. Writes
results/records_<set>[_<band>].csv. One worker process per case, at most 4.
"""
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import chain                            # noqa: E402

RESULTS = chain.HERE/"results"
LOWER = dict(A=(1/2, 1), B=(1/4, 1/2), C=(1/4, 1))


def lower_band(fs, name):
    lo, hi = LOWER[name]
    fmax = fs/2.56
    return lo*fmax, hi*fmax


def sca_case(job):
    data, case, part, band = job
    out = []
    for s in chain.load_sca(data, case, part):
        top = max(s["fs"])
        for i, x in enumerate(s["x"]):
            fs, rpm = s["fs"][i], s["rpm"][i]
            row = dict(case=case, machine=s["machine"], file=part, side=s["side"], bearing=s["bearing"],
                       damaged=int(s["damaged"]), index=i, time=s["time"][i], label=int(s["label"][i]), fs=int(fs))
            if band == "node":
                if fs < 8000:
                    continue
                limits = (2000, 4000)
            else:       # one band per machine: case 11 at 12.8 kHz uses that of its 5.12 kHz part
                base = {8: 5120, 11: 5120}.get(case, top)
                if fs < base:
                    continue
                limits = lower_band(base, band)
            row["band"] = f"{limits[0]:.0f}-{limits[1]:.0f}"
            if row["label"] < 0 or rpm <= 0:
                row.update(state="off", reason="label -1 or no speed")
            else:
                row.update(chain.measure(x, fs, rpm, s["orders"], limits))
            out.append(row)
    return out


def windows(x, fs):
    n = round((chain.WINDOW + 2*chain.rd.TRIM)*fs)
    return [x] if len(x) <= n else [x[i:i+n] for i in range(0, len(x)-n+1, n)]


def lab(data, name, standin=False):
    for r in (chain.load_hust if name == "hust" else chain.load_upm)(data):
        if standin:
            r["orders"] = dict(chain.UPM_STANDIN)
        for w, x in enumerate(windows(r["x"], r["fs"])):
            row = {k: v for k, v in r.items() if k not in ("x", "orders", "parts")}
            yield dict(row, parts=" ".join(r["parts"]), window=w,
                       **{k: v for k, v in chain.measure(x, r["fs"], r["rpm"], r["orders"]).items()})


def write(path, rows):
    fields = []
    for r in rows:
        fields += [k for k in r if k not in fields]
    path.parent.mkdir(exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows({k: f"{v:.6g}" if isinstance(v, float) else v for k, v in r.items()} for r in rows)
    print(path, len(rows))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--data", required=True)
    p.add_argument("--set", choices=("sca", "hust", "upm"), required=True)
    p.add_argument("--band", choices=("node", "A", "B", "C"), default="node")
    p.add_argument("--cases", type=int, nargs="*")
    p.add_argument("--name", default="")
    p.add_argument("--standin", action="store_true", help="Madrid with the orders of the first run")
    a = p.parse_args()
    if a.set != "sca":
        write(RESULTS/f"records_{a.set}{'_standin' if a.standin else ''}.csv", list(lab(a.data, a.set, a.standin)))
    else:
        cases = a.cases or ((4, 5, 11) if a.band == "node" else ())
        jobs = [(a.data, c, f, a.band) for c in cases for f in ("train", "test")]
        with ProcessPoolExecutor(4) as pool:
            rows = [r for part in pool.map(sca_case, jobs) for r in part]
        write(RESULTS/f"records_sca_{a.name or a.band}.csv", rows)
