"""Threshold study for recurring impacts: select on synthetic windows, then confirm.

    python tools/research/impact_threshold/study.py                      selection.csv
    python tools/research/impact_threshold/study.py --confirm <folder>   validation.csv, recordings.csv
    python tools/research/impact_threshold/study.py --confirm <folder> --round 1 (or 2)
    python tools/research/impact_threshold/study.py --histogram          histogram.csv

The selection uses seeds 0 to 3 and all candidate rules. The confirmation reports the reference
rules, the two earlier frozen rules and the final rule on new seeds, on cases that the selection
never saw, and on the local recordings in <folder>. The rule was revised after round 1 (seeds
500 to 505, validation_round1.csv) and again after the review of round 2 (seeds 700 to 705,
validation_round2.csv). The default round 3 uses seeds 900 to 905 and further cases and writes
validation.csv. Every run appends its time and the hashes of the code to runs.csv. Output
files hold aggregate numbers only.
"""
import argparse
import csv
import hashlib
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from datasets import _steps, recorded, strike, synthetic
from rules import FLOORS, RULES, fit_channel, replay

HERE = Path(__file__).resolve().parent
ARMED = 3600  # armed windows per synthetic run
AMPLITUDES = (0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1, 1.5, 2, 3, 5, 8, 12, 20, 30, 50)
FROZEN = "cluster_z4_run"  # the rule frozen for the confirmation runs (third form, v3):
# chosen from selection.csv as cluster_z4_run_v1, revised after round 1 (_v2) and after the
# review of round 2. The study recommends cluster_z4_run_v2; v3 was rejected in review.
CONFIRM_RULES = ("stage_a", "q999_k10", "tail2", "cluster_z4_run_v1", "cluster_z4_run_v2",
                 FROZEN, "cluster_z3_run", "gap_z4_tol1_run")
RECORDINGS = (("v2a-quiet-70min", 600), ("abnahme-a-fensterprobe-20261216-134700", 30),
              ("abnahme-a-fensterprobe-20261216-134832", 30),
              ("abnahme-a-klopfen-20261216-135050", 120))
MODES = {"cont120": (120, False), "fixed120": (120, True), "cont600": (600, False),
         "fixed600": (600, True), "cont3600": (3600, False)}  # 3600 s: firmware default
IMPACTS = [(period, cv) for period in (3, 5, 8) for cv in (0.33, 0.5, 0.65)]
HUMAN = [(period, cv) for period in (3.1, 5.3, 8.4) for cv in (0.33, 0.5, 0.65)]


def cases(round_):
    """(case, mode, generator options) of every scenario of the selection (0) or of a
    confirmation round. Levels are multiples of the quiet bench noise of 0.05 m/s² RMS."""
    out = []
    for level in (1, 10, 100):
        for swing in (0, 0.08):
            out.append(("steady", "cont120", dict(period=None, vibration=level, swing=swing)))
    for mode in list(MODES)[:4]:
        for period, cv in IMPACTS:
            out.append(("regular", mode, dict(period=period, spread=cv)))
    for mode in ("cont120", "fixed120"):
        for period, cv in HUMAN:
            out.append(("jitter", mode, dict(period=period, spread=cv, jitter=0.15)))
    for period, cv in IMPACTS:
        out.append(("slip", "cont120", dict(period=period, spread=cv)))
    for period in (3, 5, 8):
        out.append(("gamma", "cont120", dict(period=period, spread=0.5, law="gamma")))
    out.append(("dense", "cont120", dict(period=2, spread=0.5, jitter=0.15)))
    for level in (2, 10):
        out.append(("load", "cont120", dict(period=None, vibration=level, load_step=True)))
        out.append(("load", "cont120", dict(period=3, spread=0.5, vibration=level,
                                            load_step=True)))
    if round_ >= 1:  # cases that played no part in the selection
        for period in (3.1, 5.3, 8.4):
            out.append(("mix", "cont120", dict(period=period, spread=0.65, law="mix",
                                               jitter=0.15)))
        for period in (1.5, 2.4):
            out.append(("dense", "cont120", dict(period=period, spread=0.5, jitter=0.15)))
        for period in (20, 60):
            out.append(("sparse", "cont600", dict(period=period, spread=0.5)))
        for period, cv in IMPACTS:
            out.append(("loud", "cont120", dict(period=period, spread=cv, vibration=10,
                                                strength=20)))
    if round_ >= 2:  # cases added for the second confirmation
        for period in (3.1, 5.3, 8.4):
            out.append(("mix3", "cont120", dict(period=period, spread=0.65, law="mix3",
                                                jitter=0.15)))
            out.append(("uniform", "cont120", dict(period=period, spread=0.5, law="uniform",
                                                   jitter=0.15)))
    if round_ >= 3:  # cases added for the third confirmation, most of them from the review
        timed = dict(period=3.1, jitter=0.15)
        for share in (0.01, 0.02, 0.05):  # a rare group of hard impacts, three times as hard
            for mode in ("cont120", "cont600", "cont3600"):
                out.append((f"hard{round(100 * share)}", mode,
                            dict(timed, spread=0.0, law=("hard", share, 3.0))))
        for mode in ("cont600", "cont3600"):  # the same on impacts that vary, and a wider gap
            out.append(("hard2v", mode, dict(timed, spread=0.33, law=("hard", 0.02, 4.0))))
            out.append(("hard5far", mode, dict(period=8.4, jitter=0.15, spread=0.33,
                                               law=("hard", 0.05, 8.0))))
        for dof in (5, 3):  # heavier tails than log-normal
            for mode in ("cont120", "cont3600"):
                out.append((f"logt{dof}", mode, dict(timed, spread=0.5, law=("logt", dof))))
        out.append(("drift", "cont120", dict(timed, spread=0.33, drift=(0.3, 600))))
        out.append(("drift", "cont120", dict(period=5.3, jitter=0.15, spread=0.5,
                                             drift=(0.5, 900))))
        for period, cv in IMPACTS:  # the default learning time of the firmware
            out.append(("regular", "cont3600", dict(period=period, spread=cv)))
        for period, cv in HUMAN:
            out.append(("jitter", "cont3600", dict(period=period, spread=cv, jitter=0.15)))
        for period in (20, 60):
            out.append(("sparse", "cont3600", dict(period=period, spread=0.5)))
        for period, cv in IMPACTS[:3]:
            out.append(("loud", "cont3600", dict(period=period, spread=cv, vibration=10,
                                                 strength=20)))
        out.append(("dense", "cont3600", dict(period=1.5, spread=0.5, jitter=0.15)))
        impacts = dict(timed, spread=0.5, vibration=2)
        for factor in (1.3, 1.5):  # smaller steps, a slower process and a step back
            out.append(("step", "cont120", dict(impacts, load_step=((0.5, factor),))))
        out.append(("step", "cont120", dict(impacts, period=8.4, load_step=((0.5, 2.0),))))
        out.append(("step", "cont120", dict(impacts, load_step=((0.4, 2.0), (0.6, 1.0),
                                                                (0.8, 2.0)))))
    return out


def strikes(row, axis=0):
    """Variants of a window with one added impact of each probe amplitude on one axis."""
    out = np.tile(row, (len(AMPLITUDES), 1))
    part = slice(3 * axis, 3 * axis + 3)
    for j, amplitude in enumerate(AMPLITUDES):
        out[j, part] = strike(row[part], amplitude)
    return out


FIXED = 12  # leading entries of a summary before the hits per amplitude


def summary(result, first, last, mask=None, steps=(), end=None):
    """Counts of one replay between the windows `first` and `last`. `steps` are the windows
    of level rises; events are also counted from `last` to `end`, and the probes of the last
    1,800 windows before `last` a second time."""
    starts = [s for s in result["starts"] if first <= s[0] < last]
    features = np.bincount([3 if s[2] else s[1] % 3 for s in starts], minlength=4)
    probed = [p for p in result["probed"] if first <= p[0] < last
              and (mask is None or not mask[p[0]])]
    late = [p for p in probed if p[0] >= last - 1800]
    empty = np.zeros(len(AMPLITUDES), int)
    hits = np.sum([p[2] for p in probed], axis=0) if probed else empty
    late_hits = np.sum([p[2] for p in late], axis=0) if late else empty
    found = sum(any(step <= s[0] < step + 6 for s in result["starts"]) for step in steps)
    after = sum(last <= s[0] < (end or last) for s in result["starts"])
    return np.concatenate(([last - first, len(starts)], features,
                           [len(probed), sum(p[1] for p in probed), found, len(steps), after,
                            len(late)], hits, late_hits))


def simulate(job):
    case, mode, options, seed, names = job
    learn, fixed = MODES[mode]
    options = dict(options)
    strength = options.pop("strength", 1)
    level = options.get("vibration", 1)
    total = learn + APPLY_SLACK + ARMED
    if strength != 1:  # scale impacts by generating at a lower background and scaling back
        options["vibration"] = options.get("vibration", 1) / strength
    rows, mask = synthetic(seed, total, noise="gaussian", hits=True, **options)
    rows = rows * [strength, strength, 1]
    first = learn + APPLY_SLACK
    if case == "slip":  # every later impact comes one window late
        at = first + 1200
        rows[at:], mask[at:] = np.roll(rows[at:], 1, axis=0), np.roll(mask[at:], 1)
    rises = [start for start, factor in _steps(options.get("load_step"), total) if factor > 1]
    last = rises[0] if rises else total
    probes = set(range(first, last, 7))
    out = []
    for name in names:
        result = replay(rows, RULES[name], learn, fixed, probes=probes, probe=strikes)
        out.append((name, summary(result, first, last, mask, rises, total)))
    label = options.get("load_step")
    if label not in (None, True):  # tell the step scenarios apart in the detail file
        level = f"{level} x" + "/".join(str(factor) for _, factor in label)
    return case, mode, options.get("period"), options.get("spread"), level, out


APPLY_SLACK = 1  # windows from the end of learning to the first armed window


def minimum(hits, count):
    """Smallest amplitude from which at least 95 % of the probes trigger, also for all larger."""
    best = "NA"
    for amplitude, hit in zip(reversed(AMPLITUDES), reversed(list(hits))):
        if not count or hit < 0.95 * count:
            break
        best = amplitude
    return best


HEAD = ["windows", "events", "per_hour", "ev_rms", "ev_peak", "ev_kurt", "ev_run", "worst_run",
        "step_found", "events_after_step", "min95", "min95_late", "found_at_0.5", "found_at_2",
        "probes", "expected_share"]


def line(total, worst):
    (windows, events, rms, peak, kurt, run, probes, expected, found, steps, after,
     late) = total[:FIXED]
    hits = total[FIXED:FIXED + len(AMPLITUDES)]
    return [windows, events, round(events * 3600 / windows, 2), rms, peak, kurt, run, worst,
            f"{found}/{steps}", after, minimum(hits, probes),
            minimum(total[FIXED + len(AMPLITUDES):], late),
            round(hits[AMPLITUDES.index(0.5)] / max(probes, 1), 3),
            round(hits[AMPLITUDES.index(2)] / max(probes, 1), 3), probes,
            round(expected / max(probes, 1), 3)]


STEMS = ("selection", "validation_round1", "validation_round2", "validation")
SEEDS = (0, 500, 700, 900)


def log(stem, seeds):
    """Appends the time of a run and the hashes of the code that produced its files."""
    path = HERE / "runs.csv"
    new = not path.exists()
    with path.open("a", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        if new:
            writer.writerow(["utc", "output", "seeds", "rules_sha256", "datasets_sha256",
                             "study_sha256"])
        writer.writerow([time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), stem, seeds]
                        + [hashlib.sha256((HERE / name).read_bytes()).hexdigest()[:16]
                           for name in ("rules.py", "datasets.py", "study.py")])


def run(round_, workers, first=None, folder=HERE):
    names = CONFIRM_RULES if round_ else tuple(RULES)
    first = SEEDS[round_] if first is None else first
    seeds = range(first, first + (6 if round_ else 4))
    # Every scenario gets its own seeds, so that its runs are independent of the others.
    jobs = [(case, mode, options, 1000 * seed + number, names)
            for number, (case, mode, options) in enumerate(cases(round_))
            for seed in seeds]
    if folder == HERE:
        log(STEMS[round_], f"{seeds[0]}-{seeds[-1]}")
    with ProcessPoolExecutor(workers) as pool:
        results = list(pool.map(simulate, jobs, chunksize=2))
    for detail in (False, True):
        totals, worst, runs = {}, {}, {}
        for case, mode, period, cv, level, out in results:
            for name, counts in out:
                key = (case, mode, period, cv, level, name) if detail else (case, mode, name)
                totals[key] = totals.get(key, 0) + counts
                worst[key] = max(worst.get(key, 0), int(counts[1]))
                runs[key] = runs.get(key, 0) + 1
        path = folder / (STEMS[round_] + ("_detail" if detail else "") + ".csv")
        with path.open("w", newline="") as out:
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow((["case", "mode", "period", "cv", "level", "rule"] if detail
                             else ["case", "mode", "rule"]) + ["runs"] + HEAD)
            for key in totals:
                writer.writerow(list(key) + [runs[key]] + line(totals[key], worst[key]))


def recordings(folder):
    """Nine-channel replay of the bench recordings with the settings they were recorded with."""
    log("recordings", "")
    with (HERE / "recordings.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["recording", "rule", "learn"] + HEAD)
        for name, learn in RECORDINGS:
            rows = recorded(folder / (name + ".xyz"), per_axis=True)
            rows = rows.reshape(len(rows), 9)
            for rule in CONFIRM_RULES:
                result = replay(rows, RULES[rule], learn,
                                probes=set(range(learn, len(rows), 3)), probe=strikes)
                first = result["armed_at"]
                counts = summary(result, first, len(rows))
                writer.writerow([name, rule, learn] + line(counts, int(counts[1])))


def histograms():
    """Lines of the frozen rule from the hybrid learned set against the exact values, for a
    horizon of four hours (one exact hour and three hourly histograms)."""
    from scripts.learned_set import HybridLearnedSet
    names = ("trigger", "end", "body_trigger", "body_end", "split")
    log("histogram", "900")
    with (HERE / "histogram.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["period", "cv", "level", "feature", "members"]
                        + [name + "_change_percent" for name in names])
        for period, cv, level in ((3, 0.33, 1), (3, 0.65, 1), (8, 0.5, 1), (3, 0.5, 4),
                                  (5.3, 0.5, 2)):
            rows = synthetic(900, 4 * 3600, period, cv, level, noise="gaussian",
                             jitter=0.15 if period % 1 else 0.0)
            for c, feature in enumerate(("rms", "peak", "kurtosis")):
                hybrid = HybridLearnedSet()
                for value in rows[:, c]:
                    hybrid.append(np.float32(value))
                exact = np.array(fit_channel(rows[:, c].astype(np.float32), FLOORS[c],
                                             RULES[FROZEN], c))
                binned = np.array(fit_channel(hybrid.values(len(rows)), FLOORS[c],
                                              RULES[FROZEN], c))
                writer.writerow([period, cv, level, feature, int(binned[5])]
                                + [round(100 * (b / e - 1), 3)
                                   for b, e in zip(binned[:5], exact[:5])])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--confirm", type=Path, help="folder with the local recordings")
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--round", type=int, choices=(1, 2, 3), default=3,
                        help="confirmation round, see above")
    parser.add_argument("--histogram", action="store_true",
                        help="only compare the hybrid learned set with exact values")
    args = parser.parse_args()
    if args.histogram:
        histograms()
        raise SystemExit
    run(args.round if args.confirm else 0, args.workers)
    if args.confirm and args.round == 3:
        recordings(args.confirm)
