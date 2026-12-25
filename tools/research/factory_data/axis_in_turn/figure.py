"""Figure of the axis-in-turn section of docs/research/factory-bearing-data.md, from the tables beside this file.

    python -I figure.py        writes docs/research/figures/factory-data/axis-in-turn.svg
"""
import csv
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from figures import BLUE, GRID, INK, NAME, ORANGE, PALE, SOFT, Sheet, num     # noqa: E402

COLOR = {"every": PALE, "turn": ORANGE, "focus": BLUE}
WORDS = {"every": "all axes, as today", "turn": "one axis in turn", "focus": "in turn, with a repeat on a finding"}


def rows(name):
    with open(HERE/name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    s = Sheet(1200, 496)
    s.head(24, 32, "Seven damaged bearings, recorded", "cycles later than today; one dot per place of the axis in the turn")
    x0, x1, top, step, most = 190, 590, 100, 44, 15
    at = lambda v: x0+(x1-x0)*v/most        # noqa: E731
    recorded = [r for r in rows("recorded.csv") if r["set"] == "damaged"]
    cases = [r["case"] for r in recorded if r["schedule"] == "every" and r["found"] == "1"]
    bottom = top+step*len(cases)
    for v in range(0, most+1, 3):
        s.line(at(v), top-8, at(v), bottom, GRID)
        s.text(at(v), bottom+20, num(v), anchor="middle")
    for i, case in enumerate(cases):
        y = top+step*i+14
        some = [r for r in recorded if r["case"] == case]
        s.text(24, y+4, f"Case {case}, {NAME[some[0]['part']]}", fill=INK)
        for schedule, dy in (("turn", -7), ("focus", 7)):
            seen = {}
            for r in (r for r in some if r["schedule"] == schedule):
                n = seen[r["delay"]] = seen.get(r["delay"], -1)+1      # equal delays side by side
                s.dot(at(float(r["delay"]))+n*9, y+dy, COLOR[schedule], f"case {case}, {WORDS[schedule]}, place {int(r['place'])+1}: {r['delay']} cycles, "
                      f"voted in {r['voted']} of {r['labelled']} labelled measurements", hollow=r["found"] != "1", r=4)
    s.text((x0+x1)/2, bottom+42, "delay of the lasting alarm in cycles", anchor="middle")
    s.dot(30, bottom+66, SOFT, hollow=True, r=4)
    s.text(42, bottom+70, "voted in fewer than half of the labelled measurements: counts as not found")

    s.head(660, 32, "Computed: from the start of a damage to the alarm", "mean in cycles, thin line up to the 95th percentile")
    left, right, base, high, peak = 700, 1170, bottom, top-8, 50
    up = lambda v: base-(base-high)*v/peak   # noqa: E731
    for v in range(0, peak+1, 10):
        s.line(left, up(v), right, up(v), GRID)
        s.text(left-8, up(v)+4, num(v), anchor="end")
    delay = {(r["schedule"], r["p"]): r for r in rows("delay.csv")}
    group = (right-left)/4
    for i, p in enumerate(("1.0", "0.9", "0.7", "0.5")):
        for j, schedule in enumerate(("every", "turn", "focus")):
            r, x = delay[schedule, p], left+group*i+16+j*30
            mean = float(r["mean"])
            s.rect(x, up(mean), 24, base-up(mean), COLOR[schedule])
            s.line(x+12, up(mean), x+12, up(float(r["p95"])), SOFT)
            s.text(x+(9 if schedule == "every" else 15), up(mean)-5, num(mean+1e-9, 1), 11.5, INK, "end" if schedule == "every" else "start")
        s.text(left+group*i+57, base+20, f"{num(100*float(p))} %", anchor="middle")
    s.text((left+right)/2, base+42, "share of measurements that name the damaged race", anchor="middle")
    x = 660
    for schedule, width in (("every", 145), ("turn", 135), ("focus", 0)):
        s.rect(x, base+60, 11, 11, COLOR[schedule])
        s.text(x+17, base+70, WORDS[schedule])
        x += width
    s.save("axis-in-turn.svg", "Delay of the bearing alarm when only one axis is diagnosed per cycle")


if __name__ == "__main__":
    main()
