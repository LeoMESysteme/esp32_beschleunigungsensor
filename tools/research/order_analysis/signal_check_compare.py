"""Compares the C++ signal check with the Python prototype and tests its limits at the sensor rate.

    scripts/check_setup.ps1 -Keep      builds build-host/signal_check_replay.exe
    python -I signal_check_compare.py --datasets <folder with cwru/ ottawa-v2/ ...>
    python -I signal_check_compare.py --recordings <.xyz files or folders>

The limits were chosen at 10 kHz (docs/research/bearing-detection-improvements.md, section 2.2).
The node applies them to raw counts at 26.67 kHz, where the band above 5 kHz takes part. Written
on 2026-12-22 before the first run:
  1. C++ and Python agree on the problems of every window.
  2. At most 2.2 % of the clean windows are rejected (upper bound of the study).
  3. At least 90 % are rejected for clipping from half of the peak, a detached sensor, a value held
     for 5 ms or more, and one knock of ten times the peak. A knock of five times is reported only.

Public recordings: healthy and damaged ones whose native rate is at least 42 kHz, resampled to
the sensor rate and scaled to a peak of half the full scale. They stay outside Git and are
untrusted, so run with -I. No signal is written. Recordings of the node: whole windows of 10.65 s,
all three axes, raw counts.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT)]

import numpy as np                              # noqa: E402
from scipy import signal                        # noqa: E402
import real_data                                # noqa: E402
import signal_check_cases as cases              # noqa: E402

RATE, FULL = cases.RATE, cases.FULL
WINDOW = round(10.6496*RATE)
MUST = ("clipped at half of the peak", "detached", "held 5 ms", "held 20 ms", "held 100 ms", "knock 10x")


def variants(y, rng):
    """name -> (counts, reference RMS) from one clean window with a peak of half the full scale."""
    top, rms, n = np.abs(y).max(), float(np.std(y)), len(y)
    out = {"clean": (y, 0.), "clean with its own reference": (y, rms),
           "clipped at half of the peak": (y*4, 0.),
           "detached": (y/100 + rng.normal(0, .03*rms, n), rms)}
    at = int(rng.integers(n//10, 9*n//10))
    t = np.arange(min(n-at, int(.02*RATE)))/RATE
    for k in (5, 10):
        z = y/k             # room for the knock below the rail, so that only the knock rule can act
        z[at:at+len(t)] += top*np.exp(-t/.002)*np.cos(2*np.pi*3000*t)
        out[f"knock {k}x"] = (z, 0.)
    for ms in (5, 20, 100):
        z, m = y.copy(), int(ms*RATE/1000)
        z[at:at+m] = z[at-1]
        out[f"held {ms} ms"] = (z, 0.)
    return {k: (cases.counts(v), r) for k, (v, r) in out.items()}


def public(job):
    dataset, path = job
    load = {"cwru": real_data.load_cwru, "ottawa-v2": real_data.load_ottawa, "uored-v5": real_data.load_uored,
            "paderborn": real_data.load_paderborn}[dataset]
    try:
        rec = load(path)
    except ValueError:      # not in the tables of real_data.py
        return []
    if rec["fs"] < 42000:
        return []
    x = signal.resample_poly(rec["x"]-np.mean(rec["x"]), 80000//np.gcd(80000, 3*rec["fs"]), 3*rec["fs"]//np.gcd(80000, 3*rec["fs"]))
    x = x[200:-200][:WINDOW]
    rng = np.random.default_rng(zlib.crc32(Path(path).stem.encode()))
    return [(dataset, name, Path(path).stem, c, r) for name, (c, r) in variants(x*FULL/2/np.abs(x).max(), rng).items()]


def recorded(job):
    _, path = job
    from scripts import window_stats
    try:
        counts, _ = window_stats.read_recording(Path(path))
    except Exception as error:      # noqa: BLE001  a broken file is reported, not hidden
        return [("unreadable", type(error).__name__, Path(path).stem, None, 0.)]
    out = []
    for w in range(len(counts)//WINDOW):
        for axis in range(3):
            out.append(("node", Path(path).parent.name, f"{Path(path).stem} window {w+1} {'XYZ'[axis]}",
                        counts[w*WINDOW:(w+1)*WINDOW, axis].astype(np.int16), 0.))
    return out


def run(job):
    exe, make, item = job
    batch = make(item)
    rows = [dict(group=b[0], variant=b[1], name=b[2], unreadable=True) for b in batch if b[3] is None]
    batch = [b for b in batch if b[3] is not None]
    if not batch:
        return rows
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/"cases.bin"
        path.write_bytes(cases.pack([(b[2], b[3], b[4]) for b in batch]))
        text = subprocess.run([exe, str(path)], capture_output=True, text=True, check=True).stdout
    for b, line in zip(batch, text.splitlines(), strict=True):
        got = [float(v) for v in line.split(",")]
        want = cases.expect(b[3], b[4])
        rows.append(dict(group=b[0], variant=b[1], name=b[2], problems=int(got[0]), ratio=got[6], blocks=int(got[4]), run=int(got[3]),
                         same=got[0] == want[0], exact=got[1:5] == list(map(float, want[1:5])),
                         off=max(abs(g-w)/max(abs(w), 1e-12) for g, w in zip(got[5:], want[5:]))))
    return rows


def names(bits):
    return " + ".join(t.split(": ")[1] for i, t in enumerate(cases.TEXTS) if bits >> i & 1)


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--datasets", type=Path)
    a.add_argument("--recordings", type=Path, nargs="*", default=[])
    a.add_argument("--exe", default=str(ROOT/"build-host"/"signal_check_replay.exe"))
    a.add_argument("--jobs", type=int, default=4)
    a = a.parse_args()
    jobs = []
    if a.datasets:
        for d in ("cwru", "ottawa-v2", "uored-v5", "paderborn"):
            jobs += [(a.exe, public, (d, str(p))) for p in sorted((a.datasets/d).rglob("*.mat"))]
    for source in a.recordings:
        jobs += [(a.exe, recorded, ("node", str(p))) for p in (sorted(source.rglob("*.xyz")) if source.is_dir() else [source])]
    with ProcessPoolExecutor(a.jobs) as pool:
        rows = [r for part in pool.map(run, jobs, chunksize=2) for r in part]
    for r in rows:
        if r.get("unreadable"):
            print("not used:", r["name"], r["variant"])
    rows = [r for r in rows if not r.get("unreadable")]
    if not rows:
        sys.exit("no windows")
    print(f"C++ and Python: {sum(r['same'] for r in rows)} of {len(rows)} windows with equal problems, "
          f"{sum(r['exact'] for r in rows)} with equal counts, largest relative difference {max(r['off'] for r in rows):.1e}")
    groups = defaultdict(list)
    for r in rows:
        groups[r["group"], r["variant"]].append(r)
    total = defaultdict(lambda: [0, 0])
    for (group, variant), g in groups.items():
        bad = [r for r in g if r["problems"]]
        total[variant][0] += len(bad)
        total[variant][1] += len(g)
        print(f"{group:10} {variant:32} rejected {len(bad):4} of {len(g):4}  largest ratio {max(r['ratio'] for r in g):6.1f}  "
              f"longest run {max(r['run'] for r in g):5}  {dict(Counter(names(r['problems']) for r in bad))}")
    for variant, (bad, n) in total.items():
        if a.datasets and not a.recordings:
            ok = bad <= .022*n if variant.startswith("clean") else bad >= .9*n if variant in MUST else None
            print(f"all: {variant:32} {bad} of {n} = {100*bad/n:.1f} %  {'' if ok is None else 'met' if ok else 'NOT MET'}")
    for r in rows:
        if r["problems"] and (r["group"] == "node" or r["variant"].startswith("clean")):
            print("  rejected:", r["group"], r["variant"], r["name"], names(r["problems"]), f"ratio {r['ratio']:.1f} blocks {r['blocks']} run {r['run']}")
        if not r["same"]:
            print("  differs:", r["group"], r["variant"], r["name"])


if __name__ == "__main__":
    main()
