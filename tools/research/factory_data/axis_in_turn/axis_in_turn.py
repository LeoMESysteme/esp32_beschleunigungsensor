"""One axis per cycle instead of all three: delay and false alarms (PROTOCOL.md).

    python -I axis_in_turn.py          reads ../results, writes the tables beside this file

recorded.csv   one row per recorded bearing, schedule and place of its axis in the turn
delay.csv      computed cycles from the start of a damage to the voted alarm
false.csv      computed false alarms when every axis names a wrong race now and then
summary.json   the pass criteria
"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
import json
from pathlib import Path
import random
import statistics

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent/"results"
RACES = ("BPFO", "BPFI")
NEED, OF, REPEATS = 3, 5, 4
SCHEDULES = ("every", "turn", "focus")
RUNS, CYCLES = 20_000, 1_000_000


class Axis:
    """Vote of one axis, per race: hits of the last five valid measurements."""

    def __init__(self):
        self.bits = [0]*len(RACES)

    def add(self, hits):
        self.bits = [(b << 1 | (r in hits)) & (1 << OF)-1 for b, r in zip(self.bits, RACES)]

    def voted(self):
        return tuple(r for b, r in zip(self.bits, RACES) if b.bit_count() >= NEED)


def run(schedule, cycles, measure):
    """Yields (cycle, axis, hits, voted races) per diagnosis. measure(cycle, axis) returns the
    races named, or None for a rejected measurement (then hits is None, the vote unchanged)."""
    axes = [Axis() for _ in range(3)]
    turn, repeats, quiet = 0, None, 0
    for cycle in range(cycles):
        for a in range(3) if schedule == "every" else (turn,):
            hits = measure(cycle, a)
            if hits is not None:
                axes[a].add(hits)
            voted = axes[a].voted()
            yield cycle, a, hits, voted
        if schedule == "every":
            continue
        again = False
        if schedule == "focus":
            if repeats is None:                       # an ordinary measurement of the turn
                again = bool(hits) and not voted
                repeats, quiet = (0, 0) if again else (None, 0)
            else:                                     # one of the repeats
                repeats += 1
                quiet = quiet if hits is None else 0 if hits else quiet+1
                again = not voted and quiet < 2 and repeats < REPEATS
                if not again:
                    repeats = None
        if not again:
            turn = (turn+1) % 3


def sequences():
    out = defaultdict(list)
    for name, cases in (("node", {"4", "5", "11"}), ("lower", {"1", "2", "3", "6", "7", "8", "9", "10"})):
        with open(RESULTS/f"{name}_records.csv", newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["run"] == "primary" and r["case"] in cases:
                    out[r["case"], r["machine"], r["file"], r["side"], r["damaged"]].append(r)
    with open(RESULTS/"node_faults.csv", newline="", encoding="utf-8") as f:
        parts = {(r["case"], r["side"]): r["part"] for r in csv.DictReader(f)}
    with open(RESULTS/"lower_faults.csv", newline="", encoding="utf-8") as f:
        parts.update({(r["case"], r["side"]): r["part"] for r in csv.DictReader(f) if (r["case"], r["side"]) not in parts})
    return out, parts


def recorded():
    rows = []
    groups, parts = sequences()
    for (case, machine, file, side, damaged), seq in sorted(groups.items(), key=lambda g: (int(g[0][0]), g[0][2:])):
        def measure(cycle, axis, place=0):
            if axis != place:
                return ()
            r = seq[cycle]
            return tuple(k for k in r["planned"].split() if k in RACES) if r["valid"] == "1" else None
        first = None
        for schedule in SCHEDULES:
            for place in range(1 if schedule == "every" else 3):
                got = [(c, h, v) for c, a, h, v in run(schedule, len(seq), lambda c, a: measure(c, a, place)) if a == place and h is not None]
                on = [bool(v) for _, _, v in got]
                row = dict(case=case, machine=machine, file=file, side=side, damaged=damaged,
                           set="main" if file == "train" or case == "11" else "damaged" if damaged == "1" else "neighbour",
                           schedule=schedule, place=place, cycles=len(seq), valid=len(got),
                           false_episodes=sum(b and not a for a, b in zip([False]+on, on)),
                           part="", labelled="", voted="", found="", lasting="", delay="")
                if damaged == "1":
                    part = parts[case, side]
                    hit = [part in v for _, _, v in got]
                    inside = [h for h, (c, _, _) in zip(hit, got) if int(seq[c]["label"]) > 0]
                    lasting = next((got[i][0] for i, h in enumerate(hit) if h and 2*sum(hit[i:]) >= len(hit)-i), None)
                    if schedule == "every":
                        first = lasting
                    row.update(part=part, false_episodes="", labelled=len(inside), voted=sum(inside),
                               found=int(bool(inside) and 2*sum(inside) >= len(inside)),
                               lasting="" if lasting is None else lasting,
                               delay="" if None in (first, lasting) else lasting-first)
                rows.append(row)
    return rows


def delay_job(job):
    schedule, p = job
    rng = random.Random(f"{schedule} {p}")
    out = []
    for i in range(RUNS):
        place = i % 3
        for cycle, axis, _, voted in run(schedule, 10_000, lambda c, a: RACES[:1] if a == place and rng.random() < p else ()):
            if axis == place and voted:
                out.append(cycle)
                break
        else:
            raise RuntimeError("no alarm")
    out.sort()
    return dict(schedule=schedule, p=p, runs=RUNS, mean=round(statistics.fmean(out), 2), median=out[RUNS//2],
                p95=out[int(.95*RUNS)], worst=out[-1])


def false_job(job):
    schedule, q = job
    rng = random.Random(f"{schedule} {q}")
    on, episodes, measured = [False]*3, 0, 0
    for _, axis, _, voted in run(schedule, CYCLES, lambda c, a: RACES[:1] if rng.random() < q else ()):
        episodes += bool(voted) and not on[axis]
        on[axis] = bool(voted)
        measured += 1
    return dict(schedule=schedule, q=q, cycles=CYCLES, diagnoses=measured, episodes=episodes,
                per_month_10min=round(episodes/CYCLES*30.44*144, 3))


def write(name, rows):
    with open(HERE/name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main():
    rows = recorded()
    with ProcessPoolExecutor(6) as pool:
        a = pool.map(delay_job, [(s, p) for p in (1., .9, .7, .5) for s in SCHEDULES])
        b = pool.map(false_job, [(s, q) for q in (.01, .03, .10) for s in SCHEDULES])
        delay, false = list(a), list(b)
    write("recorded.csv", rows)
    write("delay.csv", delay)
    write("false.csv", false)

    def pick(schedule, place, kind):
        return [r for r in rows if r["schedule"] == schedule and r["place"] == place and r["set"] == kind]
    summary = {}
    known = {r["case"] for r in pick("every", 0, "damaged") if r["found"]}
    summary["found by every"] = sorted(known, key=int)
    for kind, use in (("false episodes, main set", lambda r: r["machine"] != "2/9"), ("false episodes, machine 2/9", lambda r: r["machine"] == "2/9")):
        summary[kind] = {s: [sum(r["false_episodes"] for r in pick(s, p, "main") if use(r)) for p in range(1 if s == "every" else 3)] for s in SCHEDULES}
    summary["neighbour episodes"] = {s: [sum(r["false_episodes"] for r in pick(s, p, "neighbour")) for p in range(1 if s == "every" else 3)] for s in SCHEDULES}
    for s in ("turn", "focus"):
        summary[f"{s}: missed at place"] = [sorted(known-{r["case"] for r in pick(s, p, "damaged") if r["found"]}, key=int) for p in range(3)]
        summary[f"{s}: 1 finds all"] = not any(summary[f"{s}: missed at place"])
        summary[f"{s}: 2 false episodes"] = all(v <= summary["false episodes, main set"]["every"][0] for v in summary["false episodes, main set"][s])
    mean = {(r["schedule"], r["p"]): r["mean"] for r in delay}
    summary["3 focus at most half the delay"] = {str(p): mean["focus", p] <= mean["turn", p]/2 for p in (.9, .7)}
    summary["3 focus replaces turn"] = summary["focus: 1 finds all"] and summary["focus: 2 false episodes"] and all(summary["3 focus at most half the delay"].values())
    (HERE/"summary.json").write_text(json.dumps(summary, indent=1)+"\n", newline="\n")
    print(json.dumps(summary, indent=1))
    for r in delay+false:
        print(*r.values())
    for r in rows:
        if r["set"] == "damaged":
            print(*[r[k] for k in ("case", "schedule", "place", "part", "labelled", "voted", "found", "lasting", "delay")])


if __name__ == "__main__":
    main()
