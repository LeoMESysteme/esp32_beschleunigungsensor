#!/usr/bin/env python3
"""Compare the cycle results that a node sent with the same windows computed on the PC.

    python tools/research/order_analysis/shadow_check.py <recording.xyz> --rpm 1500 [--replay xyz_replay.exe]

The recording must be a full-rate capture with the bearing diagnosis switched on and test pulses at a
constant speed (shell: bearing test 1500). For every cycle frame the raw samples of the same window are
taken from the recording.

- Features, spectra and bands: tools/xyz_replay.cpp runs the same C++ code on the PC (--replay).
- Bearing scores: analyse(..., whole_orders="remove") of analysis.py, the Python reference. The pulses are
  rebuilt from their speed and from the block times in the recording. Only their phase is unknown. It is
  the one free value of the comparison and is searched; the scores of all parts and axes have to fit at once.
- Sensor rate: from all block times of the recording, against the rate the node measured in its window.
"""

import argparse
import csv
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "scripts"), str(Path(__file__).parent)]
import analysis  # noqa: E402
import capture_xyz  # noqa: E402
import cycle_reader  # noqa: E402
import window_stats  # noqa: E402

BLOCK, PREROLL, PARTS = 64, 64, ("bpfo", "bpfi", "bsf", "ftf")


def recording(path):
    """Raw counts, block read times in s and the cycle frames of a recording."""
    times = []

    class Session(capture_xyz.Session):
        def _raw(self, frame):
            super()._raw(frame)
            if frame.body[0] == capture_xyz.RAW_SENSOR:
                times.append(frame.timestamp_us / 1e6)

    session = Session(keep_samples=True)
    session.feed(Path(path).read_bytes())
    counts = np.frombuffer(bytes(session.raw), ">i2").reshape(-1, 3)
    return session, counts, np.array(times)


def frames(path):
    data = json.loads(subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts/cycle_reader.py"), str(path)],
                                     capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    return data["frames"]


def replay(exe, path, block, folder):
    out = Path(folder) / "cycle.csv"
    subprocess.run([str(exe), str(path), "--no-verify", "--quiet", "--offset", repr(block * BLOCK * 3 / 80000),
                    "--interval", "100000", "--csv", str(out)], check=True, capture_output=True)
    return next(csv.DictReader(out.open(encoding="utf-8")))


def scores(result):
    return [result["components"][p.upper()]["score_db"] for p in PARTS]


def compare(record, counts, times, rate, scale, taps, rpm):
    """Largest score difference in dB at the best phase, for all diagnosed axes together."""
    first_index = record["header"]["first_index"]
    count = record["window"]["samples"]
    block = (first_index - PREROLL) // 24
    # The resampler starts at the first sample of the window's block, as on the node.
    last = block * BLOCK + math.ceil((count + PREROLL) * 8 / 3) + BLOCK
    raw = counts[block * BLOCK:last]
    outputs = np.stack([window_stats.resample(raw[:, k], taps, scale)[PREROLL:PREROLL + count] for k in range(3)], 1)
    axes = record["bearings"][0]["axes"]
    node = [[axes[a]["lines"][p]["score_db"] for p in PARTS] for a in axes]
    # One turn on the 10 kHz clock of the signal.
    period = 60 / rpm * rate * 3 / 8 / 10000
    bearing = record["bearings"][0]
    geometry = dict(balls=bearing["rolling_elements"], **{k: round(bearing[k], 6) for k in ("ball_mm", "pitch_mm", "angle_deg")})

    def difference(phase):
        pulses = np.arange(phase * period, count / 10000, period)
        python = [scores(analysis.analyse(outputs[:, "xyz".index(a)] / 9.80665, pulses, 1, geometry,
                                          whole_orders="remove")) for a in axes]
        return max(abs(n - p) for n, p in zip(np.ravel(node), np.ravel(python))), python

    coarse = min(np.arange(0, 1, 1 / 16), key=lambda q: difference(q)[0])
    fine = min(coarse + np.arange(-8, 9) / 128, key=lambda q: difference(q % 1)[0]) % 1
    worst, python = difference(fine)
    return dict(phase=round(float(fine), 4), worst_db=round(worst, 3), node=node, python=python)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recording")
    parser.add_argument("--rpm", type=float, required=True)
    parser.add_argument("--replay", help="built tools/xyz_replay.cpp")
    args = parser.parse_args()
    session, counts, times = recording(args.recording)
    x = np.arange(len(times))
    rate = BLOCK / np.polyfit(x, times - times[0], 1)[0]
    scale = session.info["m_s2_per_count"]
    taps = window_stats.header_taps()
    print(f"{len(times)} blocks, sensor rate over the whole recording {rate:.2f} Hz")
    for record in frames(args.recording):
        own = record["window"]["sensor_rate_hz"]
        speed = record["state"]["speed_rpm"]
        print(f"cycle {record['cycle']}: rate {own:.2f} Hz, {100 * (own / rate - 1):+.4f} % ; speed "
              + (f"{speed:.3f} rpm, {100 * (speed / args.rpm - 1):+.4f} %" if speed else "none"))
        if args.replay:
            with tempfile.TemporaryDirectory() as folder:
                row = replay(args.replay, args.recording, (record["header"]["first_index"] - PREROLL) // 24, folder)
            worst, compared = 0.0, 0
            for axis, values in record["axes"].items():
                for name, value in values.items():
                    column = f"{axis}_{name.replace('_rms_mm', '_mm')}"
                    worst = max(worst, abs(float(row[column]) / value - 1))
                    compared += 1
            print(f"  features against the replay: {compared} values, largest relative difference {worst:.1e}")
        if any(a["state"] != "invalid" for a in record["bearings"][0]["axes"].values()):
            result = compare(record, counts, times, rate, scale, taps, args.rpm)
            print(f"  bearing scores against Python: largest difference {result['worst_db']} dB at phase {result['phase']}")
            for axis, n, p in zip(record["bearings"][0]["axes"], result["node"], result["python"]):
                print(f"    {axis}  node " + " ".join(f"{v:6.2f}" for v in n) + "   python " + " ".join(f"{v:6.2f}" for v in p))


if __name__ == "__main__":
    main()
