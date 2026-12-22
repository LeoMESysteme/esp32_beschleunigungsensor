#!/usr/bin/env python3
"""Generate docs/assets/fault-places.svg: where a recording can break and which message names the place.

Buffer sizes and times come from the firmware sources. The messages are those of main/shell_commands.cpp and
scripts/capture_xyz.py; site/widget-tests/status-check.mjs checks the page against them. Standard library only.
"""

import argparse
from pathlib import Path

from generate_system_overview import BLOCK, INK, LINE, RATE, RING, SOFT, constant
from generate_wiring_diagrams import Drawing

TARGET = Path(__file__).resolve().parents[1] / "docs" / "assets" / "fault-places.svg"
FIFO = constant("xyz_capture.cpp", "FIFO_CAPACITY")
STALL = constant("xyz_capture.cpp", "FIFO_STALL_US") // 1000
RED = "#b91c1c"

# Place, what is there, what status or the recorder says, what it means and the first thing to do.
PLACES = (
    ("Wires, supply", ["six signals", "3.3 V"], ["id not 0x7B", "State unavailable"],
     ["The sensor does", "not answer."], ["Power off, check", "the wires, press", "RESET."]),
    ("Sensor FIFO", [f"{FIFO} samples", f"full in {FIFO / RATE * 1000:.0f} ms"], ["fifo 1"],
     ["The XIAO read", "too late."], ["Record again. If it", "returns, report it", "with status."]),
    ("SPI transfer", [f"{BLOCK} samples", "per burst"], ["spi 1"],
     ["Transfer failed or", f"no data for {STALL} ms."], ["Shorten the wires,", "check supply, use", "spi clock 3."]),
    ("Check on core 1", ["tag, parity,", "order"], ["tag 1"],
     ["A sample arrived", "damaged."], ["Check firmware", "and wires. INT1", "must stay off."]),
    ("Capture ring", [f"{RING} blocks", f"full in {RING * BLOCK / RATE * 1000:.0f} ms"], ["dropped 1"],
     ["The receiver took", "no data for too long."], ["Free the PC, no hub.", "Wi-Fi: move closer", "or mode monitor."]),
    ("USB or Wi-Fi", ["frames with", "CRC and counter"], ["CRC error", "Sequence …"],
     ["Bytes lost or", "damaged on the way."], ["Other cable or port,", "one program only."]),
    ("PC program", ["recorder,", "live view"], ["could not open port", "timed out"],
     ["Port taken, wrong", "port or no data."], ["Close other programs,", "use the data port", "MI_00."]),
)


def draw():
    drawing = Drawing(
        1066, 384, "Where a recording can break",
        "Seven places from the wires to the PC program. " + " ".join(
            f"{name}: {', '.join(signs)}. {' '.join(meaning)} {' '.join(first)}" for name, _, signs, meaning, first in PLACES),
    )
    text = drawing.text
    text(24, 40, "Where a recording can break", size=20, weight=700, fill=INK)
    text(24, 64, "The first five signs come from status on the shell, the last two from the program on the PC.", size=13, weight=400, fill=SOFT)
    width, gap, left = 136, 10, 24
    for row, label in ((196, "You see"), (258, "It means"), (314, "Do first")):
        drawing.path([(left, row - 18), (left + 7 * width + 6 * gap, row - 18)], "#cbd5e1", 1)
    for index, (name, facts, signs, meaning, first) in enumerate(PLACES):
        x = left + index * (width + gap)
        drawing.box(x, 84, width, 78, "#ffffff", LINE)
        text(x + 10, 106, name, size=14, weight=700, fill=INK)
        for line, fact in enumerate(facts):
            text(x + 10, 126 + 17 * line, fact, size=13, weight=400, fill=SOFT)
        if index:
            drawing.path([(x - gap, 123), (x, 123)], LINE, 2)
        for line, sign in enumerate(signs):
            text(x + 2, 200 + 18 * line, sign, size=14, weight=700, fill=RED)
        for line, part in enumerate(meaning):
            text(x + 2, 262 + 17 * line, part, size=13, weight=400, fill=INK)
        for line, part in enumerate(first):
            text(x + 2, 318 + 17 * line, part, size=13, weight=400, fill=SOFT)
    return drawing.output().replace("generate_wiring_diagrams.py", "generate_fault_places.py")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if the SVG needs regeneration.")
    args = parser.parse_args()
    content = draw().encode("utf-8")
    if args.check:
        if not TARGET.is_file() or TARGET.read_bytes() != content:
            parser.exit(1, "Regenerate docs/assets/fault-places.svg\n")
    else:
        TARGET.write_bytes(content)
    print(f"{'Checked' if args.check else 'Generated'} {TARGET.name}")


if __name__ == "__main__":
    main()
