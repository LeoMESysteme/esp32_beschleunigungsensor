"""Checks added after the review of the final run. They show how far the results carry; no criterion rests on them.

python probe.py        writes results/probe.csv
"""
import itertools
import pathlib
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import load_cycle as lc
from run import COURSES, DAY, JITTERS, PERIODS, learning_time, write

SEEDS = range(8000, 8020)
CHANGES = (("timing", 0.25), ("timing", -0.25), ("timing", 0.15), ("level", 1.2), ("level", 0.8), ("level", 1.1))
WANDER = ((0.01, 0.03), (0.0, 0.03), (0.0, 0.0))


def rng(course, period, *more):
    return np.random.default_rng([31, COURSES.index(course), period, *more])


def healthy(job):
    jitter, course, period, seed = job
    start = learning_time(period)
    values, _ = lc.series(course, period, jitter, start, DAY, rng(course, period, int(1000 * jitter), seed))
    learned = lc.learn(values[:start])
    return learned is not None, len(lc.watch(values, start, learned)) if learned else 0


def changed(job):
    (change, size), course, period, jitter, seed = job
    start = learning_time(period)
    values, at = lc.series(course, period, jitter, start, 20 * period,
                           rng(course, period, int(1000 * jitter), seed, 1), change, size)
    learned = lc.learn(values[:start])
    limit = at + (4 if change == "timing" else 6) * period
    return bool(learned) and any(k == change and at <= n <= limit for n, k in lc.watch(values, start, learned))


def frozen(job):
    (wander, slow), period, seed = job
    start = learning_time(period)
    values, _ = lc.series("sine", period, 0.0, start, DAY, rng("sine", period, seed, 2), wander=wander, slow_level=slow)
    return len(lc.frozen_events(values, start) or [])


def main():
    rows = []
    with ProcessPoolExecutor() as pool:
        for jitter in (0.03, 0.04, 0.05, 0.10):
            result = list(pool.map(healthy, itertools.product([jitter], COURSES, PERIODS, SEEDS)))
            rows.append(dict(check="healthy, false notices per day", case=f"scatter {100 * jitter:.0f} %", runs=len(result),
                             value=round(np.mean([n for _, n in result]), 3), accepted=round(np.mean([a for a, _ in result]), 3)))
        for change in CHANGES:
            for name, jitters in (("scatter 0 or 1 %", JITTERS[:2]), ("scatter 3 %", JITTERS[2:])):
                found = list(pool.map(changed, itertools.product([change], COURSES, PERIODS, jitters, SEEDS)))
                rows.append(dict(check=f"{change[0]} {change[1]}, share found", case=name, runs=len(found),
                                 value=round(np.mean(found), 3), accepted=""))
        for wander in WANDER:
            for period in PERIODS:
                events = list(pool.map(frozen, itertools.product([wander], [period], SEEDS[:8])))
                rows.append(dict(check="frozen sine, median false events per day",
                                 case=f"period {period} s, wander {100 * wander[0]:.0f} %, level {100 * wander[1]:.0f} %",
                                 runs=len(events), value=float(np.median(events)), accepted=""))
    write(pathlib.Path(__file__).parent / "results/probe.csv", rows)


if __name__ == "__main__":
    main()
