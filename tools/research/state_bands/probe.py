"""Checks added after the final run. They show how far the results carry; no criterion rests on them.

python probe.py ["<MetroPT3(AirCompressor).csv>"]        writes results/probe.csv and results/recorded_notices.csv
"""
import datetime
import itertools
import pathlib
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import state_bands as sb
from state_bands import lc
from recorded import LEARN, STEP, blocks, read
from run import write
from study import SPLIT

OUT = pathlib.Path(__file__).resolve().parent / "results"
SEEDS = range(8000, 8020)
START, PERIOD = 3600, 180


def machine(ratio, sigma, slow, watch, seed, level=None, size=1.0):
    """On/off machine with exponential pauses, the higher level `ratio` times the lower one."""
    rng = np.random.default_rng([79, int(1000 * ratio), int(1000 * sigma), int(1000 * slow), seed])
    count = START + watch
    course = 1 + (sb.demand("pauses", count, rng) - 0.3) / 0.7 * (ratio - 1)
    high = course > (1 + ratio) / 2
    at = START + int(5.5 * PERIOD)
    if level is not None:
        course = np.where((high == level) & (np.arange(count) >= at), size * course, course)
    wander = 1 + slow * np.sin(2 * np.pi * np.arange(count) / 32400 + rng.uniform(0, 2 * np.pi))
    return course * wander * (1 + lc.scatter(count, rng, sigma)), at, high


def found(job):
    ratio, size, sigma, slow, level, seed = job
    values, at, high = machine(ratio, sigma, slow, 40 * PERIOD, seed, level, size)
    learned = sb.learn(values[:START])
    end = sb.visits_end(high == level, at)
    return bool(learned) and any(at <= n <= end for n in sb.watch(values, START, learned))


def quiet(job):
    ratio, sigma, slow, seed = job
    values, _, _ = machine(ratio, sigma, slow, 86400, seed)
    learned = sb.learn(values[:START])
    return bool(learned), len(sb.episodes(sb.watch(values, START, learned))) if learned else 0


def slow_rise(job):
    """Compressor-like machine, one level rises by 20 % over `hours` and stays there for 6 h. Any notice counts."""
    hours, level, seed = job
    start, ramp = 20400, int(3600 * hours)
    count = start + 3600 + ramp + 21600
    rng = np.random.default_rng([80, int(10 * hours), level, seed])
    course = sb.demand("compressor", count, rng)
    member = np.argmin(np.abs(course[:, None] - np.array(sb.LEVELS["compressor"])), axis=1) == level
    rise = 1 + 0.2 * np.clip((np.arange(count) - start - 3600) / max(ramp, 1), 0, 1)
    wander = 1 + 0.03 * np.sin(2 * np.pi * np.arange(count) / 32400 + rng.uniform(0, 2 * np.pi))
    values = course * np.where(member, rise, 1) * wander * (1 + lc.scatter(count, rng))
    learned = sb.learn(values[:start])
    return bool(learned) and bool(sb.watch(values, start, learned))


def notices(path):
    rows = []
    for begin, block in blocks(*read(path)):
        learned = sb.learn(block[:LEARN])
        for at in sb.episodes(sb.watch(block, LEARN, learned), sb.EPISODE_GAP // STEP) if learned else []:
            time = datetime.datetime.fromtimestamp(begin + STEP * at, datetime.timezone.utc)
            around = block[max(0, at - 12):at + 7]
            rows.append(dict(part="final" if begin >= SPLIT else "development", time=time.strftime("%Y-%m-%d %H:%M:%S"),
                             hours_after_learning=round((at - LEARN) * STEP / 3600, 2), allowed_run=learned.allowed_run,
                             current=" ".join(f"{v:.2f}" for v in around)))
    write(OUT / "recorded_notices.csv", rows)


def main():
    rows = []
    with ProcessPoolExecutor() as pool:
        for ratio, sigma, slow in [(r, 0.02, 0.03) for r in (1.1, 1.2, 1.3, 1.5, 3.0)] + \
                                  [(3.0, s, 0.03) for s in (0.05, 0.10)] + [(3.0, 0.02, s) for s in (0.10, 0.20)]:
            words = f"ratio {ratio}, scatter {100 * sigma:.0f} %, wander {100 * slow:.0f} %"
            result = list(pool.map(quiet, itertools.product([ratio], [sigma], [slow], SEEDS)))
            rows.append(dict(check="healthy, episodes per day", case=words, runs=len(result),
                             value=round(np.mean([n for _, n in result]), 3), switched_on=np.mean([on for on, _ in result])))
            for size in (0.8, 1.1, 1.2, 1.5):
                for level in (0, 1):
                    result = list(pool.map(found, itertools.product([ratio], [size], [sigma], [slow], [level], SEEDS)))
                    rows.append(dict(check=f"{('lower', 'higher')[level]} level x {size}, share found", case=words,
                                     runs=len(result), value=round(np.mean(result), 3), switched_on=""))
        for hours in (0, 1, 6, 24):
            for level in range(3):
                result = list(pool.map(slow_rise, itertools.product([hours], [level], SEEDS)))
                rows.append(dict(check=f"rise by 20 % over {hours} h, share with a notice",
                                 case=f"compressor-like, level {sb.LEVELS['compressor'][level]}", runs=len(result),
                                 value=round(np.mean(result), 3), switched_on=""))
    write(OUT / "probe.csv", rows)
    if len(sys.argv) > 1:
        notices(sys.argv[1])


if __name__ == "__main__":
    main()
