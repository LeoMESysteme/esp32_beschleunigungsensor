"""Compare the variants of a timing build from its job log.

    python tools/research/fifo_peaks/variants.py jobs.txt [--json result.json]
    python tools/research/fifo_peaks/variants.py day_jobs.txt --names "24 h,1 h,no work" --skip 29

jobs.txt comes from band_job.patch (base d2dd68a): where the band task sorts one hour of values.
day_jobs.txt comes from day_job.patch (base 4525720): a band from 24 h or from one hour.
The logs of the same build over Wi-Fi are day_jobs_wifi_before.txt and, with the faster search of
main/monitor_learned_set.cpp, day_jobs_wifi_after.txt and day_jobs_usb_after.txt.

One line per band computation: "job <start us> <length us> <variant> <FIFO level> <longest block
us> <all blocks us> <blocks>". The last four are what the capture task saw after the start: in the
45 ms after it with band_job.patch, in 900 ms with day_job.patch, so the two logs do not compare.
The node draws the variant at random, so the differences are tested by permutation.
"""
import argparse
import json
import re
from pathlib import Path

import numpy as np

NAMES = ("PSRAM", "internal", "no work")
PAIRS = ((0, 1), (0, 2), (1, 2))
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
    parser.add_argument("--names", default=",".join(NAMES), help="of the variants 0, 1 and 2")
    parser.add_argument("--skip", type=int, default=2, help="jobs at the start to leave out")
    args = parser.parse_args()
    names = args.names.split(",")
    rows = np.array([line.split()[1:] for line in args.jobs.read_text().splitlines()
                     if re.fullmatch(r"job( \d+){7}", line.strip())], dtype=float)
    # Without the fill of the learned set or a trial run, and without a job cut off by the end.
    rows = rows[args.skip:-1]
    values = {"FIFO level": rows[:, 3], f"level over {HIGH}": (rows[:, 3] > HIGH).astype(float),
              "longest block us": rows[:, 4], "mean block us": rows[:, 5] / np.maximum(rows[:, 6], 1)}
    groups = [rows[:, 2] == variant for variant in range(3)]
    rng = np.random.default_rng(1)
    out = {"jobs": {name: int(g.sum()) for name, g in zip(names, groups)},
           "job_ms": {name: float(np.median(rows[g, 1]) / 1000) for name, g in zip(names, groups)},
           "longest_job_ms": {name: float(rows[g, 1].max() / 1000) for name, g in zip(names, groups)},
           "highest": {name: float(rows[g, 3].max()) for name, g in zip(names, groups)}}
    print(out)
    print(f"{'mean of':18s}" + "".join(f"{n:>10s}" for n in names)
          + "".join(f"  p {names[i]}/{names[j]}" for i, j in PAIRS))
    for name, value in values.items():
        groups_of = [value[g] for g in groups]
        p = [p_value(groups_of[i], groups_of[j], rng) for i, j in PAIRS]
        out[name] = {"mean": [float(v.mean()) for v in groups_of], "p": p}
        print(f"{name:18s}" + "".join(f"{v.mean():10.3f}" for v in groups_of)
              + "".join(f"{x:{len(names[i]) + len(names[j]) + 5}.5f}" for x, (i, j) in zip(p, PAIRS)))
    if args.json:
        args.json.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
