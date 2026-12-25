"""Noise density of each axis in full-rate recordings: is the sensor at rest, or does its support move?

    python -I axis_noise.py quiet.xyz [...] [--seconds 60] [--csv table.csv]

Prints the median noise density in µg/√Hz around some frequencies. A resting IIS3DWB shows a flat
line of about 75 on X and Y and 110 on Z (typical, datasheet page 5). A hump on one axis means
that something moves the sensor along it, or that its supply or the sensor itself is disturbed.
The recording may be cut off or longer than needed: only its first seconds are read.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from functools import partial
from pathlib import Path
import sys

import numpy as np
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from scripts import capture_xyz, window_stats       # noqa: E402

G = 9.80665
FREQUENCIES = (20, 50, 100, 200, 500, 1000, 3500)


def density(counts, fs, scale):
    """µg/√Hz per axis and frequency; median over ±10 % around it, so that single lines do not count."""
    f, p = signal.welch(counts-counts.mean(0), fs, nperseg=16384, axis=0)
    p = np.sqrt(p)*scale/G*1e6
    return [[float(np.median(p[(f > q*.9) & (f < q*1.1), axis])) for q in FREQUENCIES] for axis in range(3)]


def read(path, seconds):
    session = capture_xyz.Session(keep_samples=True)
    with open(path, "rb") as f:
        while session.samples < seconds*27000 and (block := f.read(1 << 16)):
            session.feed(block)
    counts = np.frombuffer(bytes(session.raw), ">i2").reshape(-1, 3).astype(float)
    if len(counts) < 60_000:
        raise ValueError("less than about 2 s of full-rate samples")
    fs = len(counts)/((session.last_block_us-session.first_block_us)/1e6)
    return counts, fs, window_stats.session_scale(session)


def table(path, seconds):
    try:
        counts, fs, scale = read(path, seconds)
    except (ValueError, capture_xyz.CaptureError) as error:
        return path, str(error)
    mean = counts.mean(0)*scale/G
    return path, [dict(recording=Path(path).name, seconds=round(len(counts)/fs, 1), axis="xyz"[a], mean_g=round(float(mean[a]), 3),
                       **{f"{q}_hz": round(v) for q, v in zip(FREQUENCIES, row)}) for a, row in enumerate(density(counts, fs, scale))]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recordings", nargs="+")
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    rows, failed = [], False
    with ProcessPoolExecutor(min(4, len(args.recordings))) as pool:
        for path, result in pool.map(partial(table, seconds=args.seconds), args.recordings):
            if isinstance(result, str):
                print(f"{Path(path).name}: {result}")
                failed = True
                continue
            for r in result:
                print(*r.values())
            rows += result
    if args.csv and rows:
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    return failed


if __name__ == "__main__":
    sys.exit(main())
