"""FIFO level of a full-rate recording, per block, sorted by its place between two band requests.

    python tools/research/fifo_peaks/fifo_levels.py recording.xyz [--json result.json]

The node does not send its FIFO level. It is computed here: samples the sensor has produced since
the start, minus samples read. The sample rate comes from a fit, the zero from the lowest level
around each block. The time stamp of a block is that of the end of its burst, so the level is
about 40 entries above the one that `status` reports.

The node requests a new band after every 10 learned windows and the task on core 0 computes it at
once. The phase of the 10 windows is not in the recording: the table shows all ten places.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import capture_xyz  # noqa: E402

BLOCK = capture_xyz.SAMPLES_PER_BLOCK
PERIOD = 10  # monitor::recompute_every


class Times(capture_xyz.Session):
    def __init__(self):
        super().__init__()
        self.block_us = []
        self.window_us = []

    def _accept(self, frame):
        before = self.samples
        super()._accept(frame)
        if self.samples != before:
            self.block_us.append(frame.timestamp_us)
        elif frame.kind == capture_xyz.STATS:
            self.window_us.append(frame.timestamp_us)


def load(path):
    session = Times()
    with open(path, "rb") as source:
        while chunk := source.read(1 << 20):
            session.feed(chunk)
    return np.array(session.block_us, float), np.array(session.window_us, float)


def levels(block_us):
    """Entries in the FIFO before each burst."""
    read = BLOCK * np.arange(1, len(block_us) + 1, dtype=float)
    t = block_us - block_us[0]
    rate, offset = np.polyfit(t, read, 1)
    left = rate * t + offset - read
    # The rate drifts a little with temperature, so the zero is local: blocks of about 2.4 s.
    span = 1000
    low = np.array([left[i:i + span].min() for i in range(0, len(left), span)])
    centre = np.minimum(np.arange(len(low)) * span + span / 2, len(left) - 1)
    return left - np.interp(np.arange(len(left)), centre, low) + BLOCK, rate * 1e6


def analyse(path):
    block_us, window_us = load(path)
    level, rate = levels(block_us)
    window = np.searchsorted(window_us, block_us, side="right") - 1
    inside = window >= 0
    since_ms = (block_us - window_us[np.maximum(window, 0)]) / 1000
    places = []
    for place in range(PERIOD):
        here = inside & (window % PERIOD == place)
        peaks = [level[here & (window == w)].max() for w in np.unique(window[here])]
        places.append({"place": place, "windows": len(peaks), "median": float(np.median(level[here])),
                       "p99": float(np.percentile(level[here], 99)),
                       "median_window_peak": float(np.median(peaks)), "highest": float(max(peaks))})
    top = np.argsort(level)[::-1][:20]
    return {"recording": Path(path).name, "seconds": float((block_us[-1] - block_us[0]) / 1e6),
            "rate_hz": float(rate), "highest": float(level.max()), "places": places,
            "top": [{"level": float(level[i]), "window": int(window[i]),
                     "place": int(window[i] % PERIOD), "ms_after_window": float(since_ms[i])}
                    for i in top]}


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recording", nargs="+", type=Path)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    results = [analyse(path) for path in args.recording]
    for result in results:
        print(f"{result['recording']}: {result['seconds']:.1f} s, {result['rate_hz']:.1f} Hz, "
              f"highest level {result['highest']:.0f}")
        print("  place  windows  median    p99  median peak  highest")
        for p in result["places"]:
            print(f"  {p['place']:5d}  {p['windows']:7d}  {p['median']:6.0f} {p['p99']:6.0f}"
                  f"  {p['median_window_peak']:11.0f}  {p['highest']:7.0f}")
        print("  top: " + ", ".join(f"{t['level']:.0f} (window {t['window']}, place {t['place']}, "
                                    f"{t['ms_after_window']:.0f} ms)" for t in result["top"][:10]))
    if args.json:
        args.json.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
