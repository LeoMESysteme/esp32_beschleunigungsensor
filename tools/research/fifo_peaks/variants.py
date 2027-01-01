"""Compare the variants of the timing build (band_job.patch) from its job log.

    python tools/research/fifo_peaks/variants.py jobs.txt [--json result.json]

One line per band computation: "job <start us> <length us> <variant> <FIFO level> <longest block
us> <all blocks us> <blocks>". The last four are what the capture task saw in the 45 ms after the
start. The node draws the variant at random, so the differences are tested by permutation.
"""
import argparse
import json
import re
from pathlib import Path

import numpy as np

NAMES = ("PSRAM", "internal", "no work")
HIGH = 300
ROUNDS = 20000


def p_value(a, b, rng):
    """Two-sided, for the difference of the means."""
    both = np.concatenate([a, b])
    seen = abs(a.mean() - b.mean())
    order = rng.permuted(np.tile(both, (ROUNDS, 1)), axis=1)
    drawn = order[:, :len(a)].mean(axis=1) - order[:, len(a):].mean(axis=1)
    return float((np.sum(np.abs(drawn) >= seen - 1e-12) + 1) / (ROUNDS + 1))


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("jobs", type=Path)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    rows = np.array([line.split()[1:] for line in args.jobs.read_text().splitlines()
                     if re.fullmatch(r"job( \d+){7}", line.strip())], dtype=float)
    rows = rows[2:-1]  # the fill of the learned set, and a job cut off by the end
    values = {"FIFO level": rows[:, 3], f"level over {HIGH}": (rows[:, 3] > HIGH).astype(float),
              "longest block us": rows[:, 4], "mean block us": rows[:, 5] / np.maximum(rows[:, 6], 1)}
    groups = [rows[:, 2] == variant for variant in range(3)]
    rng = np.random.default_rng(1)
    out = {"jobs": {name: int(g.sum()) for name, g in zip(NAMES, groups)},
           "job_ms": {name: float(np.median(rows[g, 1]) / 1000) for name, g in zip(NAMES, groups)},
           "highest": {name: float(rows[g, 3].max()) for name, g in zip(NAMES, groups)}}
    print(out)
    print(f"{'mean of':18s}" + "".join(f"{n:>10s}" for n in NAMES)
          + "   p PSRAM/internal  p PSRAM/none  p internal/none")
    for name, value in values.items():
        a, b, c = (value[g] for g in groups)
        p = [p_value(a, b, rng), p_value(a, c, rng), p_value(b, c, rng)]
        out[name] = {"mean": [float(v.mean()) for v in (a, b, c)], "p": p}
        print(f"{name:18s}" + "".join(f"{v.mean():10.3f}" for v in (a, b, c))
              + f"{p[0]:18.5f}{p[1]:14.5f}{p[2]:17.5f}")
    if args.json:
        args.json.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
