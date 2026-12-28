"""A fixed reference per operating state, see PROTOCOL.md.

    python -I reference.py "<docs/lokal/datasets>"      writes results/

PC study. Nothing here runs in the firmware.
"""
from concurrent.futures import ProcessPoolExecutor
import csv
import itertools
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "factory_data")]

import numpy as np                      # noqa: E402
from scipy.signal import lfilter        # noqa: E402
import chain                            # noqa: E402

sys.path[:0] = [str(HERE.parent / "state_bands"), str(HERE.parent / "load_cycle")]
import recorded                         # noqa: E402
import state_bands as sb                # noqa: E402

LIMIT, LIMITS, IN_A_ROW = 1.15, (1.1, 1.15, 1.2, 1.3, 1.5, 2.0), 3
HOUR, DAY = 3600, 86400
CSV = "metropt3/x/MetroPT3(AirCompressor).csv"
MACHINES = (("pauses", 180), ("compressor", 1700), ("steps", 600))


# ---------------------------------------------------------------- rule
def follow(values, start, learned, settings=sb.Settings(), apart=False):
    """Ratio center / reference of each level at every check, one row per 600 windows; NaN for a level near zero.
    `apart`: a level learns only windows that are closer to its own center than to another one."""
    logs = np.log(np.maximum(values[start:], 0) + learned.offset)
    levels = [level.copy() for level in learned.levels]
    real = lambda level: float(np.exp(np.median(level)) - learned.offset)       # noqa: E731
    first = np.array([real(level) for level in levels])
    first[first < learned.offset] = np.nan
    rows = []
    for begin in range(0, len(logs) - sb.BLOCK + 1, sb.BLOCK):
        part = logs[begin:begin + sb.BLOCK]
        own = np.argmin(np.abs(part[:, None] - [np.median(level) for level in levels]), axis=1)
        for i, limit in enumerate(sb.bands(levels, settings)):
            near = ~sb.outside(part, [limit], 0.5) & ((own == i) | (not apart))
            levels[i] = np.concatenate([levels[i], part[near]])[-sb.HORIZON:]
        rows.append([real(level) for level in levels])
    return np.array(rows) / first


def single(values, start):
    """The same with one reference for all windows."""
    reference = np.median(values[max(0, start - sb.HORIZON):start])
    ends = range(start + sb.BLOCK, len(values) + 1, sb.BLOCK)
    return np.array([[np.median(values[max(0, end - sb.HORIZON):end])] for end in ends]) / reference


def notice(ratios, limit=LIMIT, in_a_row=IN_A_ROW, rises_only=False):
    """Number of the first check at which one level was outside `in_a_row` times, or None."""
    logs = np.log(ratios)
    away = (logs if rises_only else np.abs(logs)) > np.log(limit)
    count = np.zeros(ratios.shape[1], int)
    for i, row in enumerate(away):
        count = np.where(row, count + 1, 0)
        if count.max() >= in_a_row:
            return i
    return None


# ---------------------------------------------------------------- computed machines
def scatter(count, rng, sigma):
    """The scatter of the load-cycle study, without its slow loop."""
    noise = rng.normal(size=count + 50)
    return sigma * np.sqrt(0.75) * lfilter([1], [1, -0.5], noise)[50:]


def steps(count, rng):
    """Three steps with a mean period of 600 s that scatters by 5 %."""
    course, place = np.empty(count), 0
    while place < count:
        length = 600 * (1 + 0.05 * rng.normal())
        for value in (0.6, 1.0, 1.3):
            course[place:place + round(length / 3)] = value
            place += round(length / 3)
    return np.convolve(np.pad(course, 1, mode="edge"), np.ones(3) / 3, mode="valid")


def machine(kind, sigma, ramp, watch, seed, level=None, size=1.2):
    """Values and end of learning. `level` rises by `size` over `ramp` seconds, from 6 h after learning on."""
    period = dict(MACHINES)[kind]
    start = max(HOUR, 12 * period)
    count = start + watch
    rng = np.random.default_rng([81, [k for k, _ in MACHINES].index(kind), int(1000 * sigma), int(ramp), seed])
    course = steps(count, rng) if kind == "steps" else sb.demand(kind, count, rng)
    if level is not None:
        nearest = np.argmin(np.abs(course[:, None] - np.array(sb.LEVELS[kind])), axis=1)
        rise = 1 + (size - 1) * np.clip((np.arange(count) - start - 6 * HOUR) / ramp, 0, 1)
        course = np.where(nearest == level, rise * course, course)
    wander = 1 + 0.03 * np.sin(2 * np.pi * np.arange(count) / 32400 + rng.uniform(0, 2 * np.pi))
    return course * wander * (1 + scatter(count, rng, sigma)), start


def computed(job, apart=False):
    kind, sigma, days, level, seed = job
    values, start = machine(kind, sigma, days * DAY, int((days + 1.25) * DAY), seed, level)
    learned = sb.learn(values[:start])
    ratios = follow(values, start, learned, apart=apart) if learned else None
    row = dict(kind=kind, scatter=sigma, days=days, level="none" if level is None else sb.LEVELS[kind][level], seed=seed,
               levels=len(learned.levels) if learned else 1)
    one = single(values, start)
    for limit in LIMITS:
        row[f"per_level_{limit}"] = int(ratios is not None and notice(ratios, limit) is not None)
        row[f"single_{limit}"] = int(notice(one, limit) is not None)
    return row


# ---------------------------------------------------------------- recorded machines
def joined(path):
    """Healthy blocks of the compressor in order of time: time and current."""
    parts = list(recorded.blocks(*recorded.read(path)))
    times = np.concatenate([begin + recorded.STEP * np.arange(len(block)) for begin, block in parts])
    return times, np.concatenate([block for _, block in parts])


def compressor(job, apart=False):
    """One reference, followed to the end. Levels are named by the current of the reference."""
    times, values, begin = job
    start = begin + recorded.LEARN
    learned = sb.learn(values[begin:start])
    if learned is None:
        return []
    centers = [np.exp(np.median(level)) - learned.offset for level in learned.levels]
    names = ["off" if c < 1.5 else "idle" if c < 4.7 else "loaded" for c in centers]
    ratios = follow(values[begin:], recorded.LEARN, learned, apart=apart)
    rows = []
    for i, row in enumerate(ratios):
        at = start + (i + 1) * sb.BLOCK - 1
        rows += [dict(reference_day=round((times[begin] - times[0]) / DAY, 2), age_days=round((times[at] - times[start]) / DAY, 2),
                      level=name, ratio=round(float(r), 4)) for name, r in zip(names, row) if name != "off" and np.isfinite(r)]
    return rows


def physical(times, values):
    """Median current of each level and day by fixed limits, without any model; `all`: every window of the day."""
    day = ((times - times[0]) // DAY).astype(int)
    rows = []
    for d in np.unique(day):
        for name, low, high in (("idle", 1.5, 4.7), ("loaded", 4.7, 99), ("all", -1, 99)):
            part = values[(day == d) & (values >= low) & (values < high)]
            if len(part) >= 60:
                rows.append(dict(day=int(d), level=name, windows=len(part), median=round(float(np.median(part)), 3)))
    return rows


def mill(job):
    """Ratio of the running median of 10 records for every bearing position."""
    data, case, part = job
    rows = []
    for s in chain.load_sca(data, case, part):
        good = (s["label"] >= 0) & (s["rpm"] > 0)
        if good.sum() < 20:
            continue
        rate = max(set(s["fs"][good]), key=list(s["fs"][good]).count)
        good &= s["fs"] == rate
        good &= np.abs(s["rpm"] / np.median(s["rpm"][good]) - 1) <= 0.05
        rms = np.array([np.std(s["x"][i]) for i in np.flatnonzero(good)])
        label, time = s["label"][good], [s["time"][i] for i in np.flatnonzero(good)]
        for kind in ("healthy", "damaged"):
            use = label == 0 if kind == "healthy" else np.ones(len(label), bool)
            if use.sum() < 20 or (kind == "damaged" and not (label > 0).any()):
                continue
            values, when = rms[use], [t for t, u in zip(time, use) if u]
            ratio = np.array([np.median(values[i - 10:i]) for i in range(11, len(values) + 1)]) / np.median(values[:10])
            row = dict(kind=kind, machine=s["machine"], unit=f"{case} {part} {s['side']}", records=len(values), first=when[0][:10],
                       last=when[-1][:10], lowest=round(float(ratio.min()), 3), highest=round(float(ratio.max()), 3),
                       final=round(float(ratio[-1]), 3), healthy_at_start=int((label[:10] == 0).all()))
            row.update({f"notice_{limit}": int(notice(ratio[:, None], limit) is not None) for limit in LIMITS})
            row.update({f"rise_{limit}": int(notice(ratio[:, None], limit, rises_only=True) is not None) for limit in LIMITS})
            rows.append(row)
    return rows


# ---------------------------------------------------------------- summary
def share(rows, name):
    return round(float(np.mean([r[name] for r in rows])), 4) if rows else None


def summarise(runs, drift, sites):
    result = {"computed": {}, "compressor": {}, "mill": {}}
    for sigma in sorted({r["scatter"] for r in runs}):
        part = [r for r in runs if r["scatter"] == sigma]
        changed, healthy = [r for r in part if r["level"] != "none"], [r for r in part if r["level"] == "none"]
        cell = {}
        for rule in ("per_level", "single"):
            cell[rule] = {str(x): dict(found=share(changed, f"{rule}_{x}"), healthy=share(healthy, f"{rule}_{x}")) for x in LIMITS}
        cell["found_by_level"] = {f"{k} {v}": share([r for r in changed if (r["kind"], r["level"]) == (k, v)], f"per_level_{LIMIT}")
                                  for k, _ in MACHINES for v in sb.LEVELS[k]}
        result["computed"][str(sigma)] = cell
    for name in ("idle", "loaded"):
        part = [r for r in drift if r["level"] == name]
        away = np.abs(np.log([r["ratio"] for r in part]))
        ages = np.array([r["age_days"] for r in part])
        result["compressor"][name] = dict(
            checks=len(part), outside={str(x): round(float(np.mean(away > np.log(x))), 4) for x in LIMITS},
            typical_after_days={str(d): round(float(100 * np.expm1(np.median(away[(ages > 0.7 * d) & (ages < 1.3 * d)]))), 1) for d in (1, 7, 30, 90)},
            lowest=min(r["ratio"] for r in part), highest=max(r["ratio"] for r in part))
    for kind in ("healthy", "damaged"):
        part = [r for r in sites if r["kind"] == kind]
        machines = sorted({r["machine"] for r in part})
        result["mill"][kind] = dict(units=len(part), machines=len(machines), notice={
            str(x): dict(units=sum(r[f"notice_{x}"] for r in part),
                         machines=sum(any(r[f"notice_{x}"] for r in part if r["machine"] == m) for m in machines)) for x in LIMITS})
    cells = [c["per_level"][str(LIMIT)] for c in result["computed"].values()]
    result["passed"] = {
        "1 finds, computed": all(c["found"] >= 0.9 and c["healthy"] <= 0.05 for c in cells),
        "2 quiet, compressor": all(result["compressor"][n]["outside"][str(LIMIT)] <= 0.05 for n in ("idle", "loaded")),
        "3 quiet, mill": result["mill"]["healthy"]["notice"][str(LIMIT)]["machines"] <= 2}
    return result


def write(name, rows):
    with open(HERE / "results" / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def jobs(seeds):
    return [(kind, sigma, days, level, seed) for (kind, _), sigma, days, seed in itertools.product(MACHINES, (0.02, 0.04), (1, 7), seeds)
            for level in (None, *range(len(sb.LEVELS[kind])))]


def starts(times, values):
    """First window of a reference every 7 days."""
    week = 7 * DAY
    begins = [int(np.searchsorted(times, times[0] + week * k)) for k in range(int((times[-1] - times[0]) // week) + 1)]
    return [b for b in dict.fromkeys(begins) if len(values) - b >= 2 * recorded.LEARN]


def main():
    data = Path(sys.argv[1])
    files = [(data, case, part) for case in range(1, 12) for part in ("train", "test") if (case, part) != (11, "train")]
    times, values = joined(data / CSV)
    with ProcessPoolExecutor(12) as pool:
        running = pool.map(computed, jobs(range(10)), chunksize=4)
        sites = [r for part in pool.map(mill, files) for r in part]
        drift = [r for part in pool.map(compressor, [(times, values, b) for b in starts(times, values)]) for r in part]
        runs = list(running)
    write("computed.csv", runs)
    write("mill.csv", sites)
    write("compressor_daily.csv", physical(times, values))
    write("compressor.csv", [r for i, r in enumerate(drift) if i % 40 < 2])
    result = summarise(runs, drift, sites)
    result["compressor"]["references"] = len({r["reference_day"] for r in drift})
    text = json.dumps(result, indent=2)
    (HERE / "results/summary.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
