"""Figure of docs/research/state-bands.md.

python figure.py data "<MetroPT3(AirCompressor).csv>"   writes results/figure_*.csv
python figure.py                                        draws the SVG from the tables in results/
"""
import csv
import datetime
import json
import pathlib
import sys

import numpy as np

import state_bands as sb
from recorded import LEARN, blocks, read
from run import write

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "factory_data"))
import figures                                                              # noqa: E402
from figures import BLUE, GRID, INK, ORANGE, PALE, SHADE, Sheet, num        # noqa: E402

SHOWN = "2020-05-21 19:28"   # the block with the median lower limit of the loaded band, so neither a good nor a bad case
HOURS = 3


def data(path):
    for begin, block in blocks(*read(path)):
        name = datetime.datetime.fromtimestamp(begin, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
        learned = sb.learn(block[:LEARN])
        if name == SHOWN:
            break
    else:
        raise SystemExit("block not found")
    part = block[LEARN:LEARN + HOURS * 360]
    write(HERE / "results/figure_current.csv", [dict(minutes=round(i / 6, 2), current=round(v, 3)) for i, v in enumerate(part)])
    back = lambda v: round(float(np.exp(v) - learned.offset), 3)                # noqa: E731
    rows = [dict(band=f"level {i + 1}", low=back(low - m), high=back(high + m))
            for i, (low, high, m) in enumerate(sb.bands(learned.levels, sb.Settings()))]
    low, high, m = sb.lc.band(block[:LEARN])
    rows.append(dict(band="single", low=round(low - m, 3), high=round(high + m, 3)))
    write(HERE / "results/figure_bands.csv", rows)


def table(name):
    with open(HERE / "results" / name, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def draw():
    s = Sheet(1200, 660)
    computed = json.loads((HERE / "results/computed.json").read_text(encoding="utf-8"))
    recorded = json.loads((HERE / "results/recorded.json").read_text(encoding="utf-8"))
    s.head(24, 32, "Real compressor: three levels, three bands", f"motor current in A, the first {HOURS} h after learning on {SHOWN[:10]}")
    x0, x1, top, bottom = 70, 1170, 76, 296
    limits = table("figure_bands.csv")
    single = next(r for r in limits if r["band"] == "single")
    y = lambda v: bottom - (bottom - top) * v / 12                              # noqa: E731
    s.rect(x0, y(min(12, float(single["high"]))), x1 - x0, y(max(0, float(single["low"]))) - y(min(12, float(single["high"]))), SHADE)
    for r in limits[:-1]:
        s.rect(x0, y(float(r["high"])), x1 - x0, max(3, y(max(0, float(r["low"]))) - y(float(r["high"]))), "#cfe2f9")
    for v in (0, 4, 8, 12):
        s.line(x0, y(v), x1, y(v), GRID)
        s.text(x0 - 10, y(v) + 4, num(v), anchor="end")
    s.path([(x0 + (x1 - x0) * float(r["minutes"]) / (60 * HOURS), y(float(r["current"]))) for r in table("figure_current.csv")], INK, 1.2)
    for h in range(HOURS + 1):
        s.text(x0 + (x1 - x0) * h / HOURS, bottom + 20, f"{h} h", anchor="middle")
    for x, color, words in ((x0, "#cfe2f9", "band of each level"), (x0 + 190, SHADE, "single band, reaches beyond the chart")):
        s.rect(x, bottom + 32, 11, 11, color)
        s.text(x + 17, bottom + 42, words)

    s.head(24, 384, "One level rises by 20 %, found within 6 visits", "share of the runs or blocks; blue: one band per level, grey: single band")
    by = computed["found_by_level"]
    bars = [("Computed, all levels", computed["found"], computed["found_flat"]),
            ("of these: 1.0 to 1.2, next level at 1.3", *by["steps 1.0"]),
            ("Compressor, idle", recorded["idle"]["found_states"], recorded["idle"]["found_flat"]),
            ("Compressor, loaded", recorded["loaded"]["found_states"], recorded["loaded"]["found_flat"])]
    for i, (name, new, flat) in enumerate(bars):
        line = 440 + i * 52
        s.text(300, line + 20, name, fill=INK, anchor="end")
        for j, (value, color) in enumerate(((new, BLUE), (flat, PALE))):
            s.rect(312, line + 2 + j * 16, max(1.5, 230 * value), 13, color)
            s.text(320 + max(1.5, 230 * value), line + 13 + j * 16, f"{num(100 * value)} %", 12, INK)

    s.head(640, 384, "How much the values may scatter", "share found, +20 % on machines with pauses on demand and levels 1 and 3")
    probe = {(r["case"], r["check"]): float(r["value"]) for r in table("probe.csv")}
    for i, scatter in enumerate((2, 5, 10)):
        line = 440 + i * 52
        s.text(850, line + 20, f"scatter of the values {scatter} %", fill=INK, anchor="end")
        for j, (level, color) in enumerate((("lower", BLUE), ("higher", ORANGE))):
            value = probe[(f"ratio 3.0, scatter {scatter} %, wander 3 %", f"{level} level x 1.2, share found")]
            s.rect(862, line + 2 + j * 16, max(1.5, 230 * value), 13, color)
            s.text(870 + max(1.5, 230 * value), line + 13 + j * 16, f"{num(100 * value)} %", 12, INK)
    for x, color, words in ((862, BLUE, "lower level"), (980, ORANGE, "higher level")):
        s.rect(x, 604, 11, 11, color)
        s.text(x + 17, 614, words)
    figures.OUT = HERE.parents[2] / "docs/research/figures"
    s.save("state-bands.svg", "One band per operating state: real compressor, found changes and the effect of scatter")


if __name__ == "__main__":
    if sys.argv[1:2] == ["data"]:
        data(sys.argv[2])
    draw()
