#!/usr/bin/env python3
"""Draw the time to the fault of all bench runs of the SPI and FIFO fault, read from the tables of the log.

The numbers stand only in docs/diagnostics/spi-fifo-debugging.md. This script reads its tables, so a corrected value there
changes the figure.

    python scripts/generate_spi_fault_runs.py
"""

import math
import re
from pathlib import Path

from generate_performance_charts import ASSETS, Chart

LOG = Path(__file__).resolve().parents[1] / "docs" / "diagnostics" / "spi-fifo-debugging.md"
RATE = 26_667  # samples per second, for the runs that recorded samples instead of a time
PHASES = (  # (first run, last run, what was changed)
    (1, 30, ("wires, cable, pads,", "SPI mode")),
    (31, 95, ("every part swapped", "in turn")),
    (96, 120, ("USB load", "on and off")),
    (121, 138, ("USB", "gate")),
    (139, 160, ("quiet bursts,", "SPI clock")),
    (161, 173, ("INT1", "on, off")),
)


def number(text):
    return float(text.replace(",", ""))


def runs():
    """{run: (seconds, clean, INT1 output on)}. Runs whose length was not read are missing."""
    log = LOG.read_text(encoding="utf-8")
    log = log[log.index("### 9.2 "):]
    found = {}
    for line in log.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.startswith("|") or not re.fullmatch(r"\d+", cells[0]) or int(cells[0]) in found:
            continue
        run, rest = int(cells[0]), cells[1:]
        clean = any("clean" in c for c in rest)
        off = run >= 161 and rest[0] == "off"
        count = next((c for c in rest if re.fullmatch(r"\d[\d,]*", c) and number(c) >= 64), None)
        ms = next((m for c in rest for m in [re.search(r"(\d[\d.,]*) ms", c)] if m), None)
        if count and run >= 101:
            found[run] = (number(count) / RATE, clean, not off)
        elif ms and run < 101:
            found[run] = (number(ms[1]) / 1e3, clean, True)
    mode3 = re.search(r"Time to the fault, in ms: ([\d., ]+)\.\n", log)
    found.update({21 + i: (number(v) / 1e3, False, True) for i, v in enumerate(mode3[1].split(", "))})
    for first, last, values in re.findall(r"^\| [A-F] \| (\d+)-(\d+) \| ([\d., ]+) \|", log, re.M):
        values = values.split(", ")
        assert len(values) == int(last) - int(first) + 1
        found.update({int(first) + i: (number(v) / 1e3, False, True) for i, v in enumerate(values)})
    self_test = re.search(r"\| 96-100 \|.*?([\d,]+) samples each", log)
    found.update({run: (number(self_test[1]) / RATE, True, True) for run in range(96, 101)})
    long_runs = log[log.index("### 16.6 "):]
    found[172] = (number(re.search(r"([\d,]+) samples", long_runs)[1]) / RATE, True, False)
    found[173] = (number(re.search(r"\| Samples \| ([\d,]+)", long_runs)[1]) / RATE, True, False)
    return dict(sorted(found.items()))


def main():
    data = runs()
    missing = [r for r in range(1, 174) if r not in data]
    failed_on = sum(not clean for _, clean, on in data.values() if on)
    clean_on = sum(clean for _, clean, on in data.values() if on)
    clean_off = sum(clean for _, clean, on in data.values() if not on)
    failed_off = sum(not clean for _, clean, on in data.values() if not on)
    chart = Chart(
        880,
        470,
        "Every bench run of the SPI fault",
        f"Time until the fault or the end of the run, logarithmic, for {len(data)} of 173 runs. With the INT1 output on, "
        f"{failed_on + len(missing)} runs failed ({len(missing)} of them not drawn) and {clean_on} ran clean to their planned end. With the output off, {clean_off} runs ran "
        f"clean and {failed_off} failed, the last one for one hour.",
    )
    chart.heading(
        f"INT1 output on: {failed_on + len(missing)} of {failed_on + len(missing) + clean_on} runs failed. Output off: {failed_off} of {failed_off + clean_off}.",
        "Measured. Each mark is one capture on the bench. Height: time until the fault or until the planned end.",
    )
    x0, x1, top, bottom = 84, 856, 128, 372
    low, high = math.log10(0.0018), math.log10(6000)
    px = lambda run: x0 + (x1 - x0) * (run - 0.5) / 174
    y = lambda s: bottom - (bottom - top) * (math.log10(s) - low) / (high - low)
    for seconds, label in ((0.01, "10 ms"), (0.1, "100 ms"), (1, "1 s"), (10, "10 s"), (60, "1 min"), (600, "10 min"), (3600, "1 h")):
        chart.line(x0, y(seconds), x1, y(seconds), "grid")
        chart.text(x0 - 8, y(seconds) + 4, label, size=12, cls="ink2", anchor="end")
    for first, last, words in PHASES:
        left, right = px(first) - 2, px(last) + 2
        chart.line(left, top - 8, right, top - 8, "axis", 2)
        chart.line(left, top - 8, left, bottom, "grid")
        for i, word in enumerate(words):
            chart.text((left + right) / 2, top - 32 + 15 * i, word, size=12, cls="ink2", anchor="middle")
    for run, (seconds, clean, on) in data.items():
        cx, cy = px(run), y(seconds)
        if clean:
            cls = "s1" if on else "s3"
            chart.add(f'<circle class="{cls}" cx="{cx:.1f}" cy="{cy:.1f}" r="4.5"/>')
        else:
            chart.add(f'<path class="t-s2" fill="none" stroke-width="2" d="M{cx - 3:.1f},{cy - 3:.1f} l6,6 m0,-6 l-6,6"/>')
    chart.text(px(173) - 8, y(data[173][0]) + 4, "acceptance", size=12, weight=600, anchor="end")
    for run in (1, 20, 40, 60, 80, 100, 120, 140, 160, 173):
        chart.text(px(run), bottom + 18, str(run), size=12, cls="ink2", anchor="middle")
    chart.text((x0 + x1) / 2, bottom + 38, "Run number, 2026-12-04 to 2026-12-09", size=12, cls="ink2", anchor="middle")
    ly = 440
    chart.add(f'<path class="t-s2" fill="none" stroke-width="2" d="M27,{ly - 7} l6,6 m0,-6 l-6,6"/>')
    chart.text(42, ly, "INT1 output on, tag fault", size=12, cls="ink2")
    chart.add(f'<circle class="s1" cx="240" cy="{ly - 4}" r="4.5"/>')
    chart.text(252, ly, "INT1 output on, clean: little or no USB traffic", size=12, cls="ink2")
    chart.add(f'<circle class="s3" cx="560" cy="{ly - 4}" r="4.5"/>')
    chart.text(572, ly, "INT1 output off, clean", size=12, cls="ink2")
    chart.text(24, 460, f"Not drawn, failed without a recorded length: runs {', '.join(map(str, missing))}.", size=12, cls="ink2")
    chart.save("spi-fault-runs.svg")
    print(f"Wrote spi-fault-runs.svg: {len(data)} runs, missing {missing}, on {failed_on}/{clean_on}, off {failed_off}/{clean_off}")
    return data


if __name__ == "__main__":
    main()
