"""Run the study of PROTOCOL.md: python study.py dev|final ["<MetroPT3(AirCompressor).csv>"]"""
import datetime
import itertools
import json
import pathlib
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import state_bands as sb
from state_bands import lc
from recorded import LEARN, STEP, blocks, read, seconds
from run import write

HERE = pathlib.Path(__file__).resolve().parent
DAY = 86400
REGULAR = list(itertools.product(("onoff", "steps"), (47, 180, 600), (0.0, 0.01, 0.03, 0.05, 0.10, 0.25)))
DEMAND = [("pauses", 180, 0.0), ("compressor", 1700, 0.0)]
SINGLE = [(kind, 180, 0.01) for kind in sb.SINGLE]
RARE = [("rare", 180, 0.0)]
KINDS = list(sb.LEVELS) + list(sb.SINGLE)
SPLIT = seconds("2020-04-15 00:00:00")


def both(values, start, gap=sb.EPISODE_GAP):
    learned = sb.learn(values[:start])
    hits = sb.watch(values, start, learned) if learned else []
    return learned, sb.episodes(hits, gap), sb.episodes(lc.flat_events(values, start), gap)


def computed(job):
    (kind, period, jitter), seed = job
    start = max(3600, 12 * period)
    key = [77, KINDS.index(kind), period, int(1000 * jitter), seed]
    values, _ = sb.series(kind, period, jitter, start, DAY, np.random.default_rng(key + [0]))
    learned, new, flat = both(values, start)
    row = dict(kind=kind, period=period, jitter=jitter, seed=seed,
               levels=len(learned.levels) if learned else 1, allowed_run=learned.allowed_run if learned else "",
               false_states=len(new), false_flat=len(flat))
    changes = []
    if kind in sb.LEVELS and kind != "rare":
        for level in range(len(sb.LEVELS[kind])):
            values, at, member = sb.series(kind, period, jitter, start, 40 * period,
                                           np.random.default_rng(key + [1 + level]), level)
            end = sb.visits_end(member, at)
            _, new, flat = both(values, start)
            changes.append(dict(kind=kind, period=period, jitter=jitter, seed=seed, level=sb.LEVELS[kind][level],
                                found_states=int(any(at <= n <= end for n in new)),
                                found_flat=int(any(at <= n <= end for n in flat)),
                                early_states=sum(n < at for n in new)))
    return row, changes


def recorded(job):
    number, begin, block = job
    gap = sb.EPISODE_GAP // STEP
    learned, new, flat = both(block, LEARN, gap)
    name = datetime.datetime.fromtimestamp(begin, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
    row = dict(begin=name, watched_h=round((len(block) - LEARN) * STEP / 3600, 2),
               levels=len(learned.levels) if learned else 1, allowed_run=learned.allowed_run if learned else "",
               false_states=len(new), false_flat=len(flat))
    changes = []
    state = np.digitize(block, [1.5, 4.7])
    at = LEARN + int(np.random.default_rng([78, number]).uniform(0, 0.5) * (len(block) - LEARN))
    for level, words in ((1, "idle"), (2, "loaded")):
        end = sb.visits_end(state == level, at)
        if end is None:
            continue
        values = np.where((state == level) & (np.arange(len(block)) >= at), 1.2 * block, block)
        _, new_changed, flat_changed = both(values, LEARN, gap)
        within = lambda hits: int(any(at <= n <= end for n in hits))            # noqa: E731
        changes.append(dict(begin=name, level=words, found_states=within(new_changed), found_flat=within(flat_changed),
                            unchanged_states=within(new), unchanged_flat=within(flat)))
    return row, changes


def mean(rows, name):
    return round(float(np.mean([r[name] for r in rows])), 4) if rows else None


def summarise(rows, changes):
    cyclic = [r for r in rows if r["kind"] in ("onoff", "steps", "pauses", "compressor")]
    cells = {}
    for r in cyclic:
        cells.setdefault((r["kind"], r["period"], r["jitter"]), []).append(r["false_states"])
    worst = max(cells, key=lambda c: np.mean(cells[c]))
    result = dict(days=len(cyclic), false_per_day=mean(cyclic, "false_states"), false_per_day_flat=mean(cyclic, "false_flat"),
                  worst_cell=[*worst, round(float(np.mean(cells[worst])), 3)],
                  switched_on=round(float(np.mean([r["levels"] > 1 for r in cyclic])), 4),
                  changes=len(changes), found=mean(changes, "found_states"), found_flat=mean(changes, "found_flat"))
    result["found_by_level"] = {f"{k} {v}": [mean(part, "found_states"), mean(part, "found_flat")]
                                for k in sb.LEVELS for v in sb.LEVELS[k]
                                if (part := [c for c in changes if c["kind"] == k and c["level"] == v])}
    for name in (*sb.SINGLE, "rare"):
        part = [r for r in rows if r["kind"] == name]
        result[name] = dict(switched_on=round(float(np.mean([r["levels"] > 1 for r in part])), 4),
                            per_day=mean(part, "false_states"), per_day_flat=mean(part, "false_flat"))
    result["passed"] = {
        "1 quiet": result["false_per_day"] <= 0.1 and result["worst_cell"][-1] <= 1,
        "3 finds": result["found"] >= 0.9 and result["found"] - result["found_flat"] >= 0.3,
        "5 single": all(result[name]["per_day"] <= 0.1 for name in sb.SINGLE)}
    return result


def summarise_recorded(rows, changes):
    days = sum(r["watched_h"] for r in rows) / 24
    new, flat = sum(r["false_states"] for r in rows), sum(r["false_flat"] for r in rows)
    result = dict(blocks=len(rows), watched_days=round(days, 1), switched_on=sum(r["levels"] > 1 for r in rows),
                  episodes=new, episodes_flat=flat, per_day=round(new / days, 3), per_day_flat=round(flat / days, 3))
    names = ("found_states", "found_flat", "unchanged_states", "unchanged_flat")
    for level in ("idle", "loaded"):
        part = [c for c in changes if c["level"] == level]
        result[level] = dict(blocks=len(part), **{n: mean(part, n) for n in names})
    result["passed"] = {
        "2 quiet": new / days <= 0.1 and new <= flat,
        "4 finds": all(result[x]["found_states"] - result[x]["found_flat"] >= 0.3 for x in ("idle", "loaded"))}
    return result


def main():
    final = sys.argv[1] == "final"
    seeds = range(5000, 5020) if final else range(6)
    out = HERE / ("results" if final else "build")
    out.mkdir(exist_ok=True)
    with ProcessPoolExecutor() as pool:
        done = list(pool.map(computed, itertools.product(REGULAR + DEMAND + SINGLE + RARE, seeds)))
        real = []
        if len(sys.argv) > 2:
            jobs = [(i, *b) for i, b in enumerate(blocks(*read(sys.argv[2]))) if (b[0] >= SPLIT) == final]
            real = list(pool.map(recorded, jobs))
    for name, part, summary in (("computed", done, summarise), ("recorded", real, summarise_recorded)):
        if not part:
            continue
        rows, changes = [p[0] for p in part], [c for p in part for c in p[1]]
        write(out / f"{name}.csv", rows)
        write(out / f"{name}_changes.csv", changes)
        text = json.dumps(summary(rows, changes), indent=2)
        (out / f"{name}.json").write_text(text + "\n", encoding="utf-8", newline="\n")
        print(text)


if __name__ == "__main__":
    main()
