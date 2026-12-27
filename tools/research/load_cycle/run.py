"""Run the study of PROTOCOL.md: python run.py dev|final"""
import csv
import itertools
import json
import pathlib
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import load_cycle as lc

HERE = pathlib.Path(__file__).parent
DAY = 86400
COURSES, PERIODS, JITTERS = ("sine", "onoff", "steps"), (47, 180, 600), (0.0, 0.01, 0.03)


def learning_time(period):
    return max(3600, 12 * period)


def regular(job):
    kind, period, jitter, seed, compare = job
    start = learning_time(period)
    row = dict(course=kind, period=period, jitter=jitter, seed=seed)
    key = [COURSES.index(kind), period, int(jitter * 1000), seed]
    values, _ = lc.series(kind, period, jitter, start, DAY, np.random.default_rng(key + [0]))
    learned = lc.learn(values[:start])
    row["accepted"] = int(learned is not None)
    row["timing_on"] = int(learned is not None and np.isfinite(learned.timing_limit))
    notices = lc.watch(values, start, learned) if learned else []
    for name in ("timing", "level", "lost"):
        row[f"false_{name}"] = sum(n[1] == name for n in notices)
    row["flat_events"] = len(lc.flat_events(values, start))
    frozen = lc.frozen_events(values, start) if compare else None
    row["frozen_events"] = "" if frozen is None else len(frozen)
    for number, change in enumerate(("timing", "level"), 1):
        values, at = lc.series(kind, period, jitter, start, 20 * period,
                               np.random.default_rng(key + [number]), change)
        limit = at + (4 if change == "timing" else 6) * period
        learned = lc.learn(values[:start])
        notices = lc.watch(values, start, learned) if learned else []
        hits = [n[0] for n in notices if n[1] == change and at <= n[0]]
        row[f"{change}_early"] = sum(n[0] < at for n in notices)
        row[f"{change}_found"] = int(bool(hits) and hits[0] <= limit)
        row[f"{change}_delay"] = round((hits[0] - at) / period, 2) if hits else ""
        row[f"{change}_flat"] = int(any(at <= e <= limit for e in lc.flat_events(values, start)))
    return row


def odd(job):
    kind, seed = job
    rng = np.random.default_rng([99, lc.IRREGULAR.index(kind), seed])
    values = lc.irregular(kind, 3600, DAY, rng)
    learned = lc.learn(values[:3600])
    notices = lc.watch(values, 3600, learned) if learned else []
    return dict(kind=kind, seed=seed, accepted=int(learned is not None),
                timing_on=int(learned is not None and np.isfinite(learned.timing_limit)),
                notices=len(notices), kinds=" ".join(sorted({n[1] for n in notices})))


def write(path, rows):
    with open(path, "w", newline="\n", encoding="utf-8") as file:
        writer = csv.DictWriter(file, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def summarise(rows, odds):
    healthy = [r["false_timing"] + r["false_level"] + r["false_lost"] for r in rows]
    cells = {}
    for r, count in zip(rows, healthy):
        cells.setdefault((r["course"], r["period"], r["jitter"]), []).append(count)
    steady = [r for r in rows if r["jitter"] <= 0.01]
    wide = [r for r in rows if r["jitter"] > 0.01]
    share = lambda part, name: round(float(np.mean([r[name] for r in part])), 4)
    irregular = {k: dict(accepted=share([r for r in odds if r["kind"] == k], "accepted"),
                         notices_per_day=share([r for r in odds if r["kind"] == k], "notices"))
                 for k in lc.IRREGULAR}
    worst = max(cells, key=lambda c: np.mean(cells[c]))
    result = dict(
        healthy_days=len(rows), false_per_day=round(float(np.mean(healthy)), 4),
        worst_cell=[*worst, round(float(np.mean(cells[worst])), 3)],
        accepted=share(rows, "accepted"), timing_on_steady=share(steady, "timing_on"),
        timing_on_3_percent=share(wide, "timing_on"),
        timing_found_steady=share(steady, "timing_found"), timing_found_3_percent=share(wide, "timing_found"),
        level_found=share(rows, "level_found"), level_found_flat=share(rows, "level_flat"),
        timing_found_flat=share(rows, "timing_flat"),
        flat_events_per_day=share(rows, "flat_events"),
        frozen_accepted=round(float(np.mean([r["frozen_events"] != "" for r in rows])), 4),
        frozen_events_per_day=round(float(np.mean([r["frozen_events"] for r in rows if r["frozen_events"] != ""] or [np.nan])), 1),
        irregular=irregular)
    result["passed"] = {
        "1 quiet": result["false_per_day"] <= 0.1 and result["worst_cell"][-1] <= 1,
        "2 timing": result["timing_found_steady"] >= 0.95,
        "3 level": result["level_found"] >= 0.95,
        "4 accepts": result["accepted"] >= 0.95,
        "5 irregular": all(v["notices_per_day"] <= 0.1 for v in irregular.values())}
    return result


def main():
    final = sys.argv[1] == "final"
    seeds = range(5000, 5020) if final else range(12)
    out = HERE / ("results" if final else "build")
    out.mkdir(exist_ok=True)
    with ProcessPoolExecutor() as pool:
        rows = list(pool.map(regular, itertools.product(COURSES, PERIODS, JITTERS, seeds, [final])))
        odds = list(pool.map(odd, itertools.product(lc.IRREGULAR, seeds)))
    write(out / "regular.csv", rows)
    write(out / "irregular.csv", odds)
    summary = summarise(rows, odds)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
