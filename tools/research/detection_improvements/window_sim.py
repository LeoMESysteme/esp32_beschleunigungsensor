"""Topic A in simulation: weak faults against window length, up to two cycles.

    python -I window_sim.py --background <stage3-quiet60-20261204.xyz> [--repeats 10]

study.tally() of the order analysis study (default bearing, 1500 rpm,
constant speed, bench background, seeds from 100) for windows of 2, 5,
10.65 and 21.3 s and impact sizes around the detection limit. A signal-level
question, so the cached simulated spectra cannot answer it; this is a
reduced seed set. Writes results/window_sim.csv.
"""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I leaves the script folder off sys.path
from window_util import write_csv           # noqa: E402
import study                                # noqa: E402
from inputs import load                     # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--background", required=True)
    p.add_argument("--repeats", type=int, default=10)
    a = p.parse_args()
    background = load(a.background)
    rows = []
    for seconds in (2, 5, study.WINDOW, 2*study.WINDOW):
        for amplitude in (.007, .01, .014, .02):
            t = dict(zip(study.TALLY, study.tally(background, a.repeats, seconds=seconds,
                                                  ramp_rpm=0, amplitude=amplitude)))
            rows.append(dict(seconds=round(seconds, 2), amplitude_g=amplitude, **t))
            print(rows[-1], flush=True)
    write_csv("window_sim.csv", rows)


if __name__ == "__main__":
    main()
