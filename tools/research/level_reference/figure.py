"""Figure of docs/research/level-reference.md.

    python -I figure.py data "<docs/lokal/datasets>"   writes results/figure_mill.csv
    python -I figure.py                                draws the SVG from the tables in results/
"""
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "factory_data")]

import figures                                                              # noqa: E402
from figures import AQUA, BLUE, GRID, INK, ORANGE, PALE, Sheet, num         # noqa: E402


def data(folder):
    """Ratio over the days for the two bearings of machine 9, new at the start."""
    import reference as rf
    np, rows = rf.np, []
    for s in rf.chain.load_sca(Path(folder), 9, "train"):
        good = (s["label"] == 0) & (s["rpm"] > 0)
        good &= np.abs(s["rpm"] / np.median(s["rpm"][good]) - 1) <= 0.05
        places = np.flatnonzero(good)
        rms = np.array([np.std(s["x"][i]) for i in places])
        days = np.array([(figures.day(s["time"][i]) - figures.day(s["time"][places[0]])).total_seconds() / 86400 for i in places])
        for i in range(11, len(rms) + 1, 4):
            rows.append(dict(side=s["side"], day=round(float(days[i - 1]), 1), ratio=round(float(np.median(rms[i - 10:i]) / np.median(rms[:10])), 3)))
    rf.write("figure_mill.csv", rows)


def table(name):
    with open(HERE / "results" / name, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def draw():
    s = Sheet(1200, 520)
    s.head(24, 32, "Level against its fixed reference", "ratio over the days since the reference was learned")
    x0, x1, top, bottom = 70, 720, 84, 440
    x = lambda day: x0 + (x1 - x0) * day / 500                              # noqa: E731
    y = lambda ratio: bottom - (bottom - top) * (min(max(ratio, 0.6), 2.2) - 0.6) / 1.6     # noqa: E731
    s.rect(x0, y(1.15), x1 - x0, y(1 / 1.15) - y(1.15), "#e8f7f3")
    for v in (0.6, 1.0, 1.4, 1.8, 2.2):
        s.line(x0, y(v), x1, y(v), GRID)
        s.text(x0 - 10, y(v) + 4, num(v, 1), anchor="end")
    for day in (0, 120, 240, 360, 480):
        s.text(x(day), bottom + 20, f"{day} d", anchor="middle")
    s.text(x(330), y(1 / 1.15) - 6, "±15 %", 12, AQUA, "start", 600)
    daily = table("compressor_daily.csv")
    for level, color in (("idle", INK), ("loaded", BLUE)):
        part = [r for r in daily if r["level"] == level]
        first = float(part[0]["median"])
        s.path([(x(float(r["day"]) - float(part[0]["day"])), y(float(r["median"]) / first)) for r in part], color, 1.6)
    mill = table("figure_mill.csv")
    for side, color in (("DS", ORANGE), ("FS", PALE)):
        s.path([(x(float(r["day"])), y(float(r["ratio"]))) for r in mill if r["side"] == side], color, 1.8)
    for i, (color, words) in enumerate(((INK, "compressor, idle"), (BLUE, "compressor, loaded"), (ORANGE, "mill machine 9, drive side"), (PALE, "mill machine 9, free side"))):
        place = x0 + (0, 130, 275, 465)[i]
        s.rect(place, bottom + 36, 11, 11, color)
        s.text(place + 17, bottom + 46, words, 12)

    s.head(790, 32, "Which limit separates?", "bearings of the pulp mill with a lasting rise beyond the limit")
    sites = table("mill.csv")
    groups = (("new bearing", AQUA, [r for r in sites if r["kind"] == "healthy" and "train" in r["unit"]]),
              ("other healthy", PALE, [r for r in sites if r["kind"] == "healthy" and "test" in r["unit"]]),
              ("damaged", BLUE, [r for r in sites if r["kind"] == "damaged"]))
    for i, limit in enumerate(("1.15", "1.2", "1.3", "1.5", "2.0")):
        line = 90 + i * 72
        s.text(850, line + 35, f"x {limit}", fill=INK, anchor="end", weight=600)
        for j, (_, color, part) in enumerate(groups):
            hits = sum(int(r[f"rise_{limit}"]) for r in part)
            width = max(1.5, 230 * hits / len(part))
            s.rect(864, line + 2 + j * 20, width, 16, color)
            s.text(872 + width, line + 15 + j * 20, f"{hits} of {len(part)}", 12, INK)
    for j, (words, color, _) in enumerate(groups):
        s.rect(864 + 115 * j, bottom + 36, 11, 11, color)
        s.text(881 + 115 * j, bottom + 46, words, 12)
    figures.OUT = HERE.parents[2] / "docs/research/figures"
    s.save("level-reference.svg", "Level of a compressor and of a mill machine against a fixed reference, and the limits that separate damaged bearings")


if __name__ == "__main__":
    if sys.argv[1:2] == ["data"]:
        data(sys.argv[2])
    draw()
