"""Figure of docs/research/load-cycle-model.md.

python figure.py data "<MetroPT3(AirCompressor).csv>"   writes results/figure_*.csv
python figure.py                                        draws the SVG from these tables
"""
import csv
import pathlib
import sys

import numpy as np

import load_cycle as lc

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "factory_data"))
import figures                                                              # noqa: E402
from figures import BLUE, GRID, INK, ORANGE, PALE, SOFT, Sheet, num         # noqa: E402

SHOWN = (("2020-03-01 04:00", "accepted: 2 timing notices in the 24 h that follow"),
         ("2020-02-26 04:23", "refused: the pauses vary"))


def phases():
    """Phase error over 24 h: sine course, 180 s, 1 % scatter, seed 5000. The true phase comes from the generator."""
    period, start = 180, 3600
    key = [0, period, 10, 5000, 0]
    true = {}
    original = lc.course_value

    def spy(kind, phase):
        true["phase"] = phase
        return original(kind, phase)

    lc.course_value = spy
    values, _ = lc.series("sine", period, 0.01, start, 86400, np.random.default_rng(key))
    lc.course_value = original
    learned = lc.learn(values[:start])
    tracker, at, rows = lc.Tracker(learned.course, learned.period, learned.phase, lc.Settings()), start, []
    offset = (learned.phase - true["phase"][start - 1])
    while at + tracker.step() <= len(values):
        step = tracker.step()
        at += step
        tracker.update(values[max(0, at - 400):at], at - 1, step)
        now = true["phase"][at - 1]
        wrapped = (tracker.phase - now - offset + 0.5) % 1.0 - 0.5
        frozen = learned.phase + (at - start) / learned.period - now - offset
        rows.append(dict(hours=round((at - start) / 3600, 3), frozen=round(frozen, 4), tracked=round(wrapped, 4)))
    return rows[::4]


def data(path):
    import recorded
    from run import write
    write(HERE / "results/figure_phase.csv", phases())
    rows = []
    for begin, block in recorded.blocks(*recorded.read(path)):
        name = recorded.datetime.datetime.fromtimestamp(begin, recorded.datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
        if name in dict(SHOWN):
            rows += [dict(block=name, minutes=round(i / 6, 2), current=round(v, 3)) for i, v in enumerate(block[:6 * 60 * 4])]
    write(HERE / "results/figure_current.csv", rows)


def table(name):
    with open(HERE / "results" / name, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def draw():
    s = Sheet(1200, 640)
    rows = table("figure_phase.csv")
    s.head(24, 32, "Where the model believes the machine is", "error in cycles over 24 h; computed machine with a cycle of about 180 s")
    x0, x1, top, bottom = 80, 560, 80, 270
    least = min(float(r["frozen"]) for r in rows)
    most = max(float(r["frozen"]) for r in rows)
    low, high = np.floor(least - 0.2), np.ceil(most + 0.2)
    x, y = lambda h: x0 + (x1 - x0) * h / 24, lambda v: bottom - (bottom - top) * (v - low) / (high - low)
    for v in np.arange(low, high + 0.1, max(1, round((high - low) / 5))):
        s.line(x0, y(v), x1, y(v), GRID)
        s.text(x0 - 10, y(v) + 4, num(v), anchor="end")
    for h in range(0, 25, 6):
        s.text(x(h), bottom + 20, f"{h} h", anchor="middle")
    s.path([(x(float(r["hours"])), y(float(r["frozen"]))) for r in rows], ORANGE)
    s.path([(x(float(r["hours"])), y(float(r["tracked"]))) for r in rows], BLUE)
    s.rect(x0, bottom + 34, 11, 11, ORANGE)
    s.text(x0 + 17, bottom + 44, "period and phase frozen after learning")
    s.rect(x0 + 270, bottom + 34, 11, 11, BLUE)
    s.text(x0 + 287, bottom + 44, "phase followed")

    s.head(640, 32, "A lasting change, found in time", "share of 540 computed runs per change: a quarter cycle within 4, 20 % within 6 cycles")
    runs = table("regular.csv")
    share = lambda part, key: 100 * np.mean([int(r[key]) for r in part])        # noqa: E731
    steady = [r for r in runs if float(r["jitter"]) <= 0.01]
    wide = [r for r in runs if float(r["jitter"]) > 0.01]
    bars = [("Timing, cycles scatter by 0 or 1 %", share(steady, "timing_found"), share(steady, "timing_flat")),
            ("Timing, cycles scatter by 3 %", share(wide, "timing_found"), share(wide, "timing_flat")),
            ("Level +20 %, all runs", share(runs, "level_found"), share(runs, "level_flat"))]
    for i, (name, new, flat) in enumerate(bars):
        line = 96 + i * 62
        s.text(640, line, name, fill=INK)
        for j, (value, color) in enumerate(((new, BLUE), (flat, PALE))):
            s.rect(640, line + 8 + j * 16, max(1.5, 4.6 * value), 13, color)
            s.text(648 + max(1.5, 4.6 * value), line + 19 + j * 16, f"{num(value)} %", 12, INK)
    s.rect(640, bottom + 34, 11, 11, BLUE)
    s.text(657, bottom + 44, "phase followed")
    s.rect(790, bottom + 34, 11, 11, PALE)
    s.text(807, bottom + 44, "one band without a phase, as in the firmware")

    s.head(24, 368, "Real compressor on a train", "motor current in A, the first 4 h of two learning times")
    for i, (block, words) in enumerate(SHOWN):
        top, bottom = 432 + i * 100, 492 + i * 100
        part = [r for r in table("figure_current.csv") if r["block"] == block]
        s.text(80, top - 12, f"{block[:10]}, {words}", fill=INK)
        for v in (0, 5, 10):
            s.line(80, bottom - 6 * v, 1170, bottom - 6 * v, GRID)
            s.text(70, bottom - 6 * v + 4, num(v), 12, anchor="end")
        s.path([(80 + 1090 * float(r["minutes"]) / 240, bottom - 6 * float(r["current"])) for r in part], INK, 1)
    for m in range(0, 241, 60):
        s.text(80 + 1090 * m / 240, 612, f"{m // 60} h", anchor="middle")
    figures.OUT = HERE.parents[2] / "docs/research/figures"
    s.save("load-cycle-model.svg", "Load-cycle model with a followed phase: computed machines and a real compressor")


if __name__ == "__main__":
    if sys.argv[1:2] == ["data"]:
        data(sys.argv[2])
    draw()
