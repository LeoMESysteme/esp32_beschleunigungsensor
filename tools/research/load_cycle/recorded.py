"""Frozen model on the motor current of a train compressor (MetroPT-3, UCI 791, CC BY 4.0).

python recorded.py "<MetroPT3(AirCompressor).csv>" - the data set is not in the repository.
"""
import csv
import datetime
import json
import pathlib
import sys

import numpy as np

import load_cycle as lc
from run import write

STEP = 10               # seconds per grid step
LEARN, WATCH, SHORTEST = 3600, 8640, 720
FAILURES = [("2020-04-18 00:00:00", "2020-04-18 23:59:59"), ("2020-05-29 23:30:00", "2020-05-30 06:00:00"),
            ("2020-06-05 10:00:00", "2020-06-07 14:30:00"), ("2020-07-15 14:30:00", "2020-07-15 19:00:00")]


def seconds(text):
    return datetime.datetime.fromisoformat(text).replace(tzinfo=datetime.timezone.utc).timestamp()


def read(path):
    with open(path, newline="", encoding="utf-8") as file:
        rows = csv.reader(file)
        header = next(rows)
        time, current = header.index("timestamp"), header.index("Motor_current")
        data = np.array([(seconds(r[time]), float(r[current])) for r in rows])
    return data[:, 0], data[:, 1]


def blocks(times, values):
    borders = np.flatnonzero(np.diff(times) > 60) + 1
    failures = [(seconds(a), seconds(b)) for a, b in FAILURES]
    for part in np.split(np.arange(len(times)), borders):
        grid = np.arange(times[part[0]], times[part[-1]] + 1, STEP)
        series = np.interp(grid, times[part], values[part])
        for first in range(0, len(grid), LEARN + WATCH):
            block = series[first:first + LEARN + WATCH]
            begin, end = grid[first], grid[first] + STEP * len(block)
            if len(block) >= LEARN + SHORTEST and not any(begin <= b and end >= a for a, b in failures):
                yield begin, block


def main():
    rows = []
    for begin, block in blocks(*read(sys.argv[1])):
        learned = lc.learn(block[:LEARN])
        notices = lc.watch(block, LEARN, learned) if learned else []
        kinds = [n[1] for n in notices]
        rows.append(dict(begin=datetime.datetime.fromtimestamp(begin, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M"),
                         watched_h=round((len(block) - LEARN) * STEP / 3600, 2), accepted=int(learned is not None),
                         timing_on=int(learned is not None and np.isfinite(learned.timing_limit)),
                         period_min=round(learned.period * STEP / 60, 2) if learned else "",
                         timing=kinds.count("timing"), level=kinds.count("level"), lost=kinds.count("lost"),
                         flat_events=len(lc.flat_events(block, LEARN))))
    out = pathlib.Path(__file__).parent / "results"
    write(out / "recorded.csv", rows)
    days = sum(r["watched_h"] for r in rows) / 24
    notices = sum(r["timing"] + r["level"] + r["lost"] for r in rows)
    used = [r for r in rows if r["accepted"]]
    summary = dict(blocks=len(rows), watched_days=round(days, 1), accepted=len(used),
                   timing_on=sum(r["timing_on"] for r in rows), notices=notices,
                   notices_per_day=round(notices / days, 3),
                   notices_per_accepted_day=round(notices / (sum(r["watched_h"] for r in used) / 24), 3) if used else None,
                   flat_events_per_day=round(sum(r["flat_events"] for r in rows) / days, 2))
    summary["passed"] = {"6 recorded": notices / days <= 0.1}
    (out / "recorded.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
