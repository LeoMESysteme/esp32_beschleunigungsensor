"""Figure of docs/research/health-limits.md, drawn from the tables in results/.

    python -I figure.py
"""
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "factory_data")]

import figures                                                              # noqa: E402
from figures import AQUA, BLUE, GRID, INK, ORANGE, PALE, Sheet, num         # noqa: E402
from afterwards import WARN, table                                               # noqa: E402

LOW, HIGH = 0.8, 45
TICKS = (1, 2, 4, 8, 16, 32)


def groups():
    sites, rigs = table("mill.csv"), table("rigs.csv")
    return (("mill, new", AQUA, False, [r for r in sites if r["kind"] == "new"]),
            ("mill, other healthy", PALE, False, [r for r in sites if r["kind"] == "other healthy"]),
            ("mill, damaged", BLUE, False, [r for r in sites if r["kind"] == "damaged"]),
            ("rig, documented fault", ORANGE, False, [r for r in rigs if r["fault"] == "1"]),
            ("rig, no fault documented", ORANGE, True, [r for r in rigs if r["fault"] == "0"]))


def panel(s, left, name, title, below):
    size, top = 460, 84
    part = lambda ratio: math.log(min(max(ratio, LOW), HIGH) / LOW) / math.log(HIGH / LOW)      # noqa: E731
    x = lambda ratio: left + size * part(ratio)                             # noqa: E731
    y = lambda ratio: top + size * (1 - part(ratio))                        # noqa: E731
    s.head(left - 40, 32, title, below)
    for v in TICKS:
        s.line(left, y(v), left + size, y(v), GRID)
        s.line(x(v), top, x(v), top + size, GRID)
        s.text(left - 10, y(v) + 4, num(v), anchor="end")
        s.text(x(v), top + size + 20, num(v), anchor="middle")
    s.line(x(LOW), y(LOW), x(HIGH), y(HIGH), PALE, ' stroke-dasharray="4 4"')
    s.line(x(WARN["rms"]), top, x(WARN["rms"]), top + size, INK, ' stroke-dasharray="6 4"')
    s.line(left, y(WARN[name]), left + size, y(WARN[name]), INK, ' stroke-dasharray="6 4"')
    place, anchor = (x(WARN["rms"]) + 6, "start") if name == "kurtosis" else (left + size, "end")
    s.text(place, y(WARN[name]) - 7, f"{name} x {num(WARN[name], 1)}", 12, INK, anchor, 600)
    s.text(x(WARN["rms"]) + 6, top + 14, "RMS x 2.0", 12, INK, "start", 600)
    s.text(left + size / 2, top + size + 42, "RMS, highest lasting ratio to the reference", anchor="middle")
    for words, color, hollow, rows in groups():
        for r in rows:
            a, b = float(r["rms_lasting"]), float(r[f"{name}_lasting"])
            s.dot(x(a), y(b), color, f"{r['unit']}, {words}: RMS x {num(a, 2)}, {name} x {num(b, 2)}", hollow, 4.4)


def draw():
    s = Sheet(1120, 640)
    panel(s, 64, "peak", "Peak rises together with the RMS", "one dot per bearing; dashed lines: planned warnings; diagonal: both rise alike")
    panel(s, 624, "kurtosis", "Kurtosis hardly rises", "the same bearings; many damaged ones stay below the limit")
    place = 64
    for words, color, hollow, rows in groups():
        s.dot(place + 5, 612, color, hollow=hollow, r=5)
        s.text(place + 16, 616, f"{words} ({len(rows)})", 12)
        place += 205
    figures.OUT = HERE.parents[2] / "docs/research/figures"
    s.save("health-limits.svg", "Highest lasting ratio of peak and kurtosis against that of the RMS for 69 bearing recordings, with the planned warning limits")


if __name__ == "__main__":
    draw()
