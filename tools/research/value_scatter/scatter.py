"""Scatter of 1 s RMS values of real machines, see PROTOCOL.md.

    python -I scatter.py "<docs/lokal>"       writes results/*.csv and results/summary.json

Reads recordings and data sets that stay outside Git. Nothing here runs in the firmware.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(HERE.parent / "state_bands"), str(HERE.parent / "factory_data"), str(ROOT)]

import numpy as np                      # noqa: E402
import chain                            # noqa: E402
import real_data as rd                  # noqa: E402
import state_bands as sb                # noqa: E402

LEARN, JUDGE = 100, 50
FACTORS = (1.0, 1.1, 1.2, 1.3, 1.5, 2.0)


# ---------------------------------------------------------------- figures
def spread(logs):
    """Robust scatter in percent."""
    return 100 * float(sb.lc.robust_sigma(logs))


def short(runs):
    """Scatter in percent between neighbours; `runs` are series without a gap."""
    steps = np.concatenate([np.diff(run) for run in runs])
    return spread(steps) / np.sqrt(2)


def windows(x, fs):
    """RMS of each full second."""
    n = int(round(fs))
    parts = np.asarray(x, float)[:len(x) // n * n].reshape(-1, n)
    return np.sqrt(np.mean((parts - parts.mean(1, keepdims=True)) ** 2, axis=1))


def blocks(count):
    """First and last places of the blocks: learned part, then judged part."""
    return [(i, i + LEARN, i + LEARN + JUDGE) for i in range(0, count - LEARN - JUDGE + 1, JUDGE)]


def noticed(learned, judged):
    """Does the band of one level, learned from `learned`, notice a lasting rise in `judged`?"""
    settings = sb.Settings()
    offset = settings.offset * np.quantile(learned, 0.99)
    (low, high, margin), = sb.bands([np.log(learned + offset)], settings)
    above = np.log(judged + offset) > high + margin
    return any(last - first + 1 > settings.least_run for first, last in sb.runs(above))


def finding(values):
    """Share of the blocks with a notice for each factor, or None for a short series."""
    parts = blocks(len(values))
    if not parts:
        return None
    return {f: float(np.mean([noticed(values[a:b], f * values[b:c]) for a, b, c in parts])) for f in FACTORS}


# ---------------------------------------------------------------- sources
def seconds_row(view, rig, unit, records, band):
    """`records`: one array of consecutive 1 s values per record."""
    logs = [np.log(r) for r in records if len(r) >= 2]
    inner = np.sqrt(np.mean([np.var(r, ddof=1) for r in logs]))
    return dict(view=view, rig=rig, unit=unit, band_hz=band, records=len(logs), values=sum(map(len, logs)),
                longest_s=max(map(len, logs)), short=round(short(logs), 2), within=round(100 * float(inner), 2))


def lab_job(job):
    """One laboratory file: name of rig and unit, RMS of its seconds."""
    kind, path = job
    if kind == "UPM":
        m = chain.io.loadmat(path, variable_names=["Rod_1", "Fs"])
        x, fs, unit = np.ravel(m["Rod_1"]).astype(float), int(np.ravel(m["Fs"])[0]), "EE"
    elif kind == "HUST":
        x, fs, unit = np.ravel(chain.io.loadmat(path, variable_names=["data"])["data"]).astype(float), 51200, Path(path).stem[1]
    else:
        rec = {"CWRU": rd.load_cwru, "UORED": rd.load_uored, "Paderborn": rd.load_paderborn}[kind](path)
        x, fs, unit = rec["x"], rec["fs"], rec["bearing"]
    return kind, unit, windows(rd.to_node_rate(x, fs), rd.FS)


def lab(data, pool):
    jobs = [("CWRU", data / "cwru/98.mat")]
    jobs += [("HUST", p) for p in sorted((data / "hust/HUST bearing dataset").glob("N???.mat"))]
    jobs += [("UORED", p) for p in sorted((data / "uored-v5").glob("H_*_0.mat"))]
    jobs += [("Paderborn", p) for p in sorted((data / "paderborn/extracted").glob("K0*/N*.mat"))]
    jobs += [("UPM", p) for p in sorted((data / "upm").glob("*_EE_*.mat"))]
    units = {}
    for kind, unit, values in pool.map(lab_job, jobs, chunksize=4):
        units.setdefault((kind, unit), []).append(values)
    return [seconds_row("seconds, laboratory", kind, unit, records, 5000) for (kind, unit), records in units.items()]


def sca_job(job):
    data, case, part = job
    near, far = [], []
    for s in chain.load_sca(data, case, part):
        name = f"{case} {part} {s['side']}"
        good = (s["label"] == 0) & (s["rpm"] > 0)
        if good.sum() < 20:
            continue
        rate = max(set(s["fs"][good]), key=list(s["fs"][good]).count)
        good &= s["fs"] == rate
        speed = np.median(s["rpm"][good])
        steady = good & (np.abs(s["rpm"] / speed - 1) <= 0.05)
        records = [s["x"][i] for i in np.flatnonzero(steady)]
        base = dict(machine=s["machine"], unit=name, fs=int(rate), rpm=round(float(speed)))
        if min(map(len, records)) >= 3 * rate:
            row = seconds_row("seconds, factory", s["machine"], name, [windows(x, rate) for x in records], int(rate / 2.56))
            near.append(row)
        logs = np.log([np.std(x) for x in records])
        far.append(dict(**base, records=len(logs), share_steady=round(float(steady.sum() / good.sum()), 2),
                        first=s["time"][int(np.flatnonzero(steady)[0])][:10], last=s["time"][int(np.flatnonzero(steady)[-1])][:10],
                        short=round(short([logs]), 2), scatter=round(spread(logs), 2)))
    return near, far


def life(data):
    """Values of the first third of every bearing of XJTU-SY and IMS from the 10 kHz cache."""
    rows, shares = [], []
    for path in sorted((data / "run-to-failure-cache").glob("[st]*/*.npy")):
        raw = np.load(path, mmap_mode="r")
        hours = np.array(json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))["time_h"])
        third = len(raw) // 3
        for axis in range(raw.shape[1]):
            x = np.asarray(raw[:third, axis], float)
            values = x.std(axis=1)
            logs = np.log(values)
            size = min(LEARN, third)
            within = [spread(logs[i:i + size]) for i in range(0, third - size + 1, size)]
            rig = path.stem.split("_")[0].upper()
            base = dict(rig=rig, unit=path.stem, axis=axis)
            rows.append(dict(**base, values=third, hours=round(float(hours[third - 1] - hours[0]), 1),
                             step_min=round(60 * float(np.median(np.diff(hours[:third]))), 1), short=round(short([logs]), 2),
                             block=round(float(np.median(within)), 2), worst_block=round(max(within), 2), whole=round(spread(logs), 2)))
            if (found := finding(values)) is not None:
                shares.append(dict(**base, blocks=len(blocks(third)), **{f"x{f}": round(v, 4) for f, v in found.items()}))
    return rows, shares


def own(local):
    """Floor of the own chain: RMS of the 1 s windows that the node itself computed."""
    from scripts import capture_xyz, window_stats
    files = [local / "ruhetest/quiet-24h-20261211.xyz",
             *sorted((local / "shaker/messungen/2026-12-22").glob("*calibration-160hz*.xyz"))]
    rows = []
    for path in files:
        session = capture_xyz.Session(keep_samples=False)
        with open(path, "rb") as f:
            while chunk := f.read(1 << 20):
                session.feed(chunk)
        axes = [window_stats.decode_stats(body)["axes"] for _, body in session.stats]
        for axis in "xyz":
            logs = np.log([a[axis]["rms"] for a in axes])
            size = min(3600, len(logs))
            hours = [spread(logs[i:i + size]) for i in range(0, len(logs) - size + 1, size)]
            rows.append(dict(recording=path.stem, axis=axis, values=len(logs), rms_mg=round(float(np.exp(np.median(logs))) / 9.80665e-3, 3),
                             short=round(short([logs]), 2), hour=round(float(np.median(hours)), 2)))
    return rows


# ---------------------------------------------------------------- summary
def per_unit(rows, names):
    """Median over the axes of each unit."""
    units = {}
    for r in rows:
        units.setdefault((r["rig"], r["unit"]), []).append(r)
    return [dict(rig=rig, unit=unit, **{n: float(np.median([r[n] for r in part])) for n in names}) for (rig, unit), part in units.items()]


def middle(rows, name):
    values = [r[name] for r in rows]
    return dict(units=len(values), median=round(float(np.median(values)), 2), lowest=round(min(values), 2), highest=round(max(values), 2))


def summarise(near, far, lives, shares):
    result = {"seconds": {}, "life": {}, "finding": {}}
    for rig in dict.fromkeys(r["rig"] for r in near if r["view"] == "seconds, laboratory"):
        result["seconds"][rig] = {n: middle([r for r in near if r["rig"] == rig and "lab" in r["view"]], n) for n in ("short", "within")}
    machines = per_unit([dict(r, unit=r["rig"]) for r in near if "factory" in r["view"]], ("short", "within"))
    result["seconds"]["factory machines"] = {n: middle(machines, n) for n in ("short", "within")}
    names = ("short", "block", "worst_block", "whole")
    for rig in ("XJTU", "IMS"):
        units = per_unit([r for r in lives if r["rig"] == rig], names)
        result["life"][rig] = {n: middle(units, n) for n in names}
        part = per_unit([r for r in shares if r["rig"] == rig], [f"x{f}" for f in FACTORS])
        result["finding"][rig] = dict(units=len(part), **{f"x{f}": round(float(np.mean([r[f"x{f}"] for r in part])), 3) for f in FACTORS})
    months = per_unit([dict(r, rig=r["machine"], unit=r["machine"]) for r in far], ("short", "scatter"))
    result["factory months"] = {n: middle(months, n) for n in ("short", "scatter")}
    result["met"] = {
        "1 two percent": all(result["life"][r]["block"]["median"] <= 2 for r in ("XJTU", "IMS"))
        and result["seconds"]["factory machines"]["short"]["median"] <= 2,
        "2 finds 20 percent": all(result["finding"][r]["x1.2"] >= 0.9 and result["finding"][r]["x1.0"] <= 0.05 for r in ("XJTU", "IMS"))}
    return result


def write(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("local", type=Path)
    args = parser.parse_args()
    data = args.local / "datasets"
    with ProcessPoolExecutor(4) as pool:
        near = lab(data, pool)
        far = []
        jobs = [(data, case, part) for case in range(1, 12) for part in ("train", "test") if (case, part) != (11, "train")]
        for a, b in pool.map(sca_job, jobs):
            near += a
            far += b
    lives, shares = life(data)
    out = HERE / "results"
    for name, rows in (("seconds", near), ("months", far), ("life", lives), ("finding", shares), ("own", own(args.local))):
        write(out / f"{name}.csv", rows)
    text = json.dumps(summarise(near, far, lives, shares), indent=2)
    (out / "summary.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
