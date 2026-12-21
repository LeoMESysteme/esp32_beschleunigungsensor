"""Topic B: sampling rate and envelope band, from the raw records.

    python -I window_band.py --data <docs/lokal/datasets> [--workers 3]

Each raw record is resampled from its original rate to 10 kHz (control,
must reproduce the cache), 13.333 kHz and 26.667 kHz with the polyphase
filter of inputs.py, and goes through analysis.analyse() with its rate
constant set to that rate (no other change) and the envelope band of the
variant. The IIS3DWB's own response above 6 kHz is NOT modelled, so no band
reaches beyond 6 kHz. CWRU fault files are recorded at 12 kHz: their content
above about 5 kHz is already shaped by the original anti-aliasing filter.

The band is chosen on the tune part only, by one criterion fixed before the
test part was scored (see choose()), and leave-one-dataset-out.

Writes results/window_band_records.csv, window_band_summary.csv,
window_band_choice.csv.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I leaves the script folder off sys.path
from window_util import analysis, common, np, row, summary_rows, write_csv, KEYS  # noqa: E402
import build_cache                                          # noqa: E402
from scipy import signal                                    # noqa: E402

rd = common.rd
RATES = {"10k": Fraction(10000), "13.3k": Fraction(40000, 3), "26.7k": Fraction(80000, 3)}
VARIANTS = [("10k", (2000, 4000)), ("10k", (2000, 4900)), ("10k", (3000, 4900)),
            ("13.3k", (2000, 4000)), ("13.3k", (2000, 5000)), ("13.3k", (3000, 5000)),
            ("13.3k", (2000, 6000)), ("13.3k", (3000, 6000)), ("13.3k", (4000, 6000)),
            ("26.7k", (2000, 4000)), ("26.7k", (2000, 6000)), ("26.7k", (4000, 6000))]
BASE = "10k 2-4 kHz"


def vname(rate, band):
    return f"{rate} {band[0]/1000:g}-{band[1]/1000:g} kHz"


def to_rate(x, fs_in, fs_out):
    """real_data.to_node_rate for another output rate (a Fraction in Hz)."""
    ratio = fs_out/Fraction(fs_in)
    y = signal.resample_poly(x - np.mean(x), ratio.numerator, ratio.denominator,
                             window=("kaiser", 8.0), padtype="edge")
    cut = round(rd.TRIM*float(fs_out))
    return y[cut:-cut]


def pulses_at(rec, n, fs):
    """The main speed path of the cache on the time base of n samples at fs."""
    if rec["dataset"] == "Ottawa":
        t = rec["edges"][::rd.ENCODER] - rd.TRIM
        return t[(t >= 0) & (t <= n/fs)]
    return np.arange(0, n/fs, 60/rec["rpm"])


def analyse_at(x, pulses, fs, geometry, band):
    """analysis.analyse() with its sample rate constant set to fs. The code
    of the chain is unchanged; only the constant differs for the call."""
    old = analysis.FS
    analysis.FS = fs
    try:
        return analysis.analyse(x, pulses, 1, geometry=geometry, band=band)
    finally:
        analysis.FS = old


def one(job):
    dataset, path = job
    rec = build_cache.LOAD[dataset](Path(path))
    meta = dict(dataset=dataset, bearing=rec["bearing"], condition=rec["condition"],
                measurement=rec["measurement"], expected=rec["expected"] or "")
    meta["split"] = common.split_of(meta)
    meta["fault_type"] = common.fault_type(meta)
    meta["id"] = common.record_id(meta)
    out = []
    for rate, fs in RATES.items():
        x = to_rate(rec["x"], rec["fs"], fs)
        p = pulses_at(rec, len(x), float(fs))
        for r_, band in VARIANTS:
            if r_ != rate:
                continue
            r = analyse_at(x, p, float(fs), rec["geometry"], band)
            state = "invalid" if r["quality"]["state"] == "invalid" else "ok"
            suspects = [k for k in KEYS if r["components"][k]["suspect"]] if state == "ok" else []
            exp = meta["expected"].split()
            out.append(row(meta, common.outcome(suspects, meta["expected"], state), suspects,
                           variant=vname(rate, band), fs_original=rec["fs"],
                           expected_db=(max(r["components"][e]["score_db"] for e in exp)
                                        if exp and state == "ok" else ""),
                           top_db=(max(r["components"][k]["score_db"] for k in KEYS)
                                   if state == "ok" else "")))
    return out


def criterion(rows):
    """Mean over the data sets present of (found rate on damaged records
    minus false call rate on healthy records); invalid counts as not found."""
    total, n = 0., 0
    for d in common.DATASETS:
        sel = [r for r in rows if r["dataset"] == d]
        faulty = [r for r in sel if r["fault_type"] != "healthy"]
        healthy = [r for r in sel if r["fault_type"] == "healthy"]
        if not faulty or not healthy:
            continue
        found = sum(r["outcome"].startswith("found") for r in faulty)/len(faulty)
        false = sum(r["outcome"] == "false" for r in healthy)/len(healthy)
        total, n = total + found - false, n + 1
    return total/n if n else float("nan")


def choose(rows, leave_out=None):
    """Variant with the best criterion on the tune part (without one data set)."""
    tune = [r for r in rows if r["split"] == "tune" and r["dataset"] != leave_out]
    score = {v: criterion([r for r in tune if r["variant"] == v])
             for v in sorted({r["variant"] for r in tune})}
    return max(score, key=score.get), score


def report(rows):
    out, lines = [], []
    best, score = choose(rows)
    for v, s in sorted(score.items(), key=lambda kv: -kv[1]):
        out.append(dict(kind="tune criterion, three data sets", variant=v, value=round(s, 4)))
    lines.append(f"chosen on the tune part: {best}")
    for d in common.DATASETS:
        pick, _ = choose(rows, leave_out=d)
        for v in (BASE, pick):
            test = [r for r in rows if r["split"] == "test" and r["dataset"] == d
                    and r["variant"] == v]
            for s in common.summarise(test):
                out.append(dict(kind=f"leave out {d}: test part of {d}", variant=v,
                                chosen=pick, **s))
        lines.append(f"leave out {d}: chosen {pick}")
    return out, lines


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--data", required=True)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--cache", help="check the 10 kHz control against this record cache")
    a = p.parse_args()
    jobs = build_cache.jobs(a.data)
    with ProcessPoolExecutor(min(a.workers, 3)) as pool:
        rows = [r for part in pool.map(one, jobs, chunksize=4) for r in part]
    write_csv("window_band_records.csv", rows)
    write_csv("window_band_summary.csv", summary_rows(rows, "variant"))
    if a.cache:
        cached = {m["id"]: m for m in common.metas(a.cache)}
        diff = [r["id"] for r in rows if r["variant"] == BASE
                and (r["outcome"] != cached[r["id"]]["outcome"]
                     or r["suspects"].split() != cached[r["id"]]["suspects"])]
        print(f"10 kHz control against the cache: {len(diff)} of {len(cached)} differ", diff[:5])
    for split in ("tune", "test"):
        base = [r for r in rows if r["split"] == split and r["variant"] == BASE]
        for rate, band in VARIANTS:
            v = vname(rate, band)
            sel = [r for r in rows if r["split"] == split and r["variant"] == v]
            print(common.fmt_summary(common.summarise(sel), f"\n{split}, {v}"))
            print("  paired against", BASE, common.paired(base, sel))
    choice, lines = report(rows)
    write_csv("window_band_choice.csv", choice,
              head="kind variant chosen value dataset fault_type n valid found alone wrong missed "
                   "false quiet invalid rate_pct ci_low ci_high".split())
    print("\n".join(lines))
    for c in choice:
        print(c)


if __name__ == "__main__":
    main()
