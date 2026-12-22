"""Which encoder fits which divider at the speed input of carrier Rev A: speed-levels.svg and the table for README.md.

    python hardware/v1/verification/speed_levels.py

Thresholds of the Schmitt trigger 74LVC1G17 at 3.3 V come from docs/todo/modular-sensor-pcb-v1.1-parts.md (interpolated there between
the 3.0 V and 4.5 V rows of the datasheet, -40 to 85 degC), the fitted divider from carrier/bom.csv. Encoder levels are the assumptions of
the SPICE page. Resistors may be 1 % off, both in the unfavourable direction. Standard library only.
"""
import csv
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PARTS = (ROOT / "docs/todo/modular-sensor-pcb-v1.1-parts.md").read_text("utf8")
RISE, FALL = (tuple(map(float, re.search(rf"\| {name} \| (\d\.\d+)–(\d\.\d+) V \|", PARTS).groups())) for name in ("VT\\+", "VT−"))
FITTED = tuple(float(next(r for r in csv.DictReader((HERE.parent / "carrier/bom.csv").open(encoding="utf8")) if r["Reference"] == ref)["Value or candidate"].split("k")[0]) for ref in ("R16", "R18"))
DIVIDERS = [(22, 100, "22 kΩ / 100 kΩ"), (22, 33, "22 kΩ / 33 kΩ"), (39, 10, "39 kΩ / 10 kΩ")]
VBUS_MIN, DIODE, PULLUP = 4.4, .75, 2.2             # open collector: USB 5 V at its lowest, D8 or D9, R20 or R21 in kOhm
ENCODERS = [("3.3 V push-pull", 2.9, .4), ("5 V push-pull", 4.0, .5), ("Open collector, pulled up to USB 5 V (R20 to R22, D8, D9 added)", None, .5), ("24 V HTL", 20.0, 2.0)]


def thresholds(rs, rb):
    """At the connector: at or below the first value the input surely reads low, at or above the second surely high."""
    share = lambda a, b: b / (a + b)
    return FALL[0] / share(rs * .99, rb * 1.01), RISE[1] / share(rs * 1.01, rb * .99)


def high(level, rs, rb):
    return level if level is not None else (VBUS_MIN - DIODE) * (rs + rb) / (rs + rb + PULLUP)


def draw():
    W, H, L, R = 1000, 612, 250, 760
    X = lambda v: L + (math.log(v) - math.log(.3)) / (math.log(30) - math.log(.3)) * (R - L)
    ink, soft, ok, bad = "#191919", "#666666", "#257de0", "#d63031"
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="system-ui, -apple-system, \'Segoe UI\', Roboto, Helvetica, Arial, sans-serif" font-size="13">',
         "<title>Encoder levels against the switching thresholds of the speed input</title>",
         "<desc>Computed for three dividers. The fitted divider 22 kΩ / 33 kΩ suits 5 V encoders, and open-collector encoders once the pull-up parts are added. 3.3 V encoders miss its upper threshold by 0.19 V, 24 V HTL encoders its "
         "lower one by 0.40 V. 22 kΩ / 100 kΩ suits 3.3 V, 5 V and open-collector encoders, 39 kΩ / 10 kΩ suits 24 V HTL.</desc>",
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
         f'<text x="24" y="30" font-size="17" font-weight="600" fill="{ink}">Which encoder fits which divider at the speed input</text>',
         f'<text x="24" y="50" fill="{soft}">Voltage at P1. Dots: lowest high level and highest low level of the encoder (assumed). Grey: the input may read either way</text>']
    for k, (rs, rb, name) in enumerate(DIVIDERS):
        y, (low, up) = 74 + k * 164, thresholds(rs, rb)
        o.append(f'<text x="24" y="{y+17}" font-size="14" font-weight="600" fill="{ink}">{name}{" (fitted)" if (rs, rb) == FITTED else ""}</text>')
        o.append(f'<rect x="{X(low):.1f}" y="{y+24}" width="{X(up)-X(low):.1f}" height="112" fill="#d9d9d9"/>')
        o.append(f'<path d="M{L} {y+136}H{R}" stroke="#c2c2c2" fill="none"/>')
        o.append(f'<text x="{X(low)-6:.1f}" y="{y+17}" fill="{soft}" text-anchor="end">low below {low:.2f} V</text><text x="{X(up)+6:.1f}" y="{y+17}" fill="{soft}">high above {up:.2f} V</text>')
        for i, (encoder, top, bottom) in enumerate(ENCODERS):
            yy, top = y + 38 + i * 28, high(top, rs, rb)
            for v, fits in ((bottom, bottom <= low), (top, top >= up)):
                o.append(f'<circle cx="{X(v):.1f}" cy="{yy}" r="5.5" fill="{ok if fits else bad}"/>')
            o.insert(-2, f'<path d="M{X(bottom):.1f} {yy}H{X(top):.1f}" stroke="{soft}" stroke-width="1.5" fill="none"/>')
            margin = min(low - bottom, top - up)
            o.append(f'<text x="{L-14}" y="{yy+4}" text-anchor="end" fill="{ink}">{encoder.replace(", pulled up to USB 5 V (R20 to R22, D8, D9 added)", ", USB 5 V")}</text>')
            o.append(f'<text x="{R+18}" y="{yy+4}" fill="{ink if margin >= 0 else bad}">{"fits, " + format(margin, ".2f") + " V to spare" if margin >= 0 else "does not fit, " + format(-margin, ".2f") + " V missing"}</text>')
    y = 74 + 2 * 164 + 136
    for v in (.5, 1, 2, 5, 10, 20):
        o.append(f'<path d="M{X(v):.1f} {y}v5" stroke="{soft}" fill="none"/><text x="{X(v):.1f}" y="{y+20}" text-anchor="middle" fill="{soft}">{v:g}</text>')
    o.append(f'<text x="{(L+R)/2}" y="{y+40}" text-anchor="middle" fill="{ink}">Voltage at the connector (V), logarithmic scale</text></svg>')
    (HERE / "speed-levels.svg").write_text("\n".join(o) + "\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    draw()
    print("| Encoder (assumed levels) |", " | ".join(n for *_, n in DIVIDERS), "|\n| --- |" + " --- |" * 3)
    for encoder, top, bottom in ENCODERS:
        cells = []
        for rs, rb, _ in DIVIDERS:
            low, up = thresholds(rs, rb)
            cells.append(f"{high(top, rs, rb) - up:+.2f} / {low - bottom:+.2f} V".replace("-", "−"))
        print(f"| {encoder} |", " | ".join(cells), "|")
    print([(n, *(round(v, 3) for v in thresholds(a, b))) for a, b, n in DIVIDERS])
