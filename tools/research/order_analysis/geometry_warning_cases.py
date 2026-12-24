"""Write the expected geometry warnings for tests/bearing_test.cpp.

    python geometry_warning_cases.py

The cases are the bearings named in the documentation and random ones with a fixed seed. One
line holds balls, ball mm, pitch mm, angle, the number of warnings and per warning: kind (0 whole,
1 races), component (0 BPFO, 1 BPFI, 2 BSF), doubled, order, near.
"""
from pathlib import Path
import math
import random

from analysis import geometry_warnings

TARGET = Path(__file__).resolve().parents[3]/"tests/fixtures/bearing/geometry_warnings.csv"
NAMED = [(9, 8, 40, 0), (9, 7.94, 39.04, 0), (8, 6.747, 28.5, 0), (8, 17.46, 72.5, 0),
         (12, 7.938, 34, 15), (13, 7.5, 38.5, 25), (13, 9.525, 46, 40), (10, 8, 40, 0),
         (8, 5, 40, 0)]
COMPONENT = {"BPFO": (0, 0), "BPFI": (1, 0), "BSF": (2, 0), "2xBSF": (2, 1)}


def geometries():
    yield from NAMED
    source = random.Random(20261224)
    for _ in range(400):
        balls = source.randint(3, 30)
        pitch = round(source.uniform(15, 200), 2)
        largest = pitch*math.sin(math.pi/balls)
        yield (balls, round(source.uniform(.3, .95)*largest, 3), pitch,
               source.choice((0, 0, 0, 15, 25, 30, 40)))


def text():
    lines = ["balls,ball_mm,pitch_mm,angle_deg,warnings,kind,component,doubled,order,near"]
    for g in geometries():
        found = geometry_warnings(dict(zip(("balls", "ball_mm", "pitch_mm", "angle_deg"), g)))
        cells = [*g, len(found)]
        for w in found:
            cells += [int(w["kind"] == "races"), *COMPONENT[w["component"]],
                      f"{w['order']:.6f}", f"{w['near']:.6f}"]
        lines.append(",".join(map(str, cells)))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    TARGET.write_text(text(), encoding="utf-8", newline="\n")
    print(f"wrote {TARGET.name}")
