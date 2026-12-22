#!/usr/bin/env python3
"""Generate the figures of docs/firmware/can-edge-protocol.md and print its volume table.

    python scripts/generate_can_edge_figures.py

Offsets come from the structures of cycle_reader.py, sizes and example values from the test
files in tests/fixtures/cycle_frames. Drawing helpers come from generate_performance_charts.py.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import struct

import cycle_reader as cr
from generate_performance_charts import Chart

ROOT = Path(__file__).resolve().parents[1]
FRAMES = ROOT / "tests/fixtures/cycle_frames"
OUT = "can-edge"
NOW = datetime(2026, 12, 22, 18, tzinfo=timezone.utc)
TAGS = {"protocol": "esp", "input_name": "vibration", "source": "node.local:5001", "device": "21"}

# Field names in wire order. The sizes come from the structures, see fields().
HEADER = ["configuration no.", "sequence", "sample index", "uptime in µs"]
AXIS_FEATURES = ["mean", "RMS", "peak", "crest", "kurtosis", "velocity RMS"]
FIXED = {
    "A": ["lay.", "kind", "fixed len.", "flags", "algorithm", "node ID", "firmware", "boot ID",
          "cycle number", "configuration ID", "UTC or clock", "sync age", "window samples",
          "sensor rate", "FFT", "vel. FFT", "g", "qual.", "clipped", "lost", "bus err."],
    "B": ["speed", "speed variation", "load", "unit", "state", "map vers.", "temperature",
          "battery", "%", "res."],
    "C": [f"{axis} {name}" for axis in "XYZ" for name in AXIS_FEATURES],
    "D": [name for axis in "XYZ" for name in (f"{axis} bin", f"{axis} line")] + ["segments"],
    "E": ["stat.", "res.", "notices", "reference rev.", "baseline rev."]
         + [f"{axis} Δ{name}" for axis in "XYZ" for name in ("RMS", "peak", "kurtosis")],
    "F": ["low Hz", "high Hz", "envelope RMS", "repetition", "evid.", "verd.", "reserved"],
}
BEARING_HEAD = ["head", "axis", "line", "axes", "lines", "no.", "method", "rules", "pulses",
                "balls", "low Hz", "high Hz", "reserved", "ball mm", "pitch mm", "angle °"]
BEARING_AXIS = ["axis", "state", "reas.", "prob.", "revolut.", "repaired"]
BEARING_LINE = ["part", "stat.", "own.", "%", "order", "score dB"]
PARTS = {"head": "envelope and header", "A": "identity, window", "B": "operating state",
         "C": "features", "D": "spectrum", "E": "health", "F": "envelope, verdict",
         "G": "bands", "S": "section 1, bearing", "end": "CRC, suffix"}
SHOWN = {"node ID": "1a2b3c4d", "boot ID": "5eed0001", "firmware": "0.9.2"}


def fields(names, structure, data, offset, part):
    """[(name, first byte, size, example value, part)] of one structure at `offset`."""
    codes = "".join(code * int(count or 1)
                    for count, code in re.findall(r"(\d*)([A-Za-z])", structure.format))
    values = structure.unpack_from(data, offset)
    assert len(codes) == len(names) == len(values), (part, len(codes), len(names))
    result = []
    for name, code, value in zip(names, codes, values):
        size = struct.calcsize(">" + code)
        if isinstance(value, float):
            value = cr._real(value)
        text = "NaN" if value is None else f"{value:.{6 if value > 999 else 4}g}" if isinstance(value, float) else str(value)
        result.append((name, offset, size, SHOWN.get(name, text), part))
        offset += size
    return result


def frame_fields():
    data = (FRAMES / "bearing.bin").read_bytes()
    result = [("0xAA", 0, 1, "", "head"), ("0xE7", 1, 1, "", "head"),
              ("length", 2, 2, str(len(data) - 7), "head")]
    result += fields(HEADER, cr.HEADER, data, 4, "head")
    body = 4 + cr.HEADER.size
    fixed = fields([n for part in FIXED.values() for n in part], cr.FIXED, data, body, "A")
    owners = [part for part, names in FIXED.items() for _ in names]
    result += [(*field[:4], owner) for field, owner in zip(fixed, owners)]
    at = body + cr.FIXED.size
    bands = data[at + 1]
    result += fields(["set", "n"] + ["edge Hz"] * (bands + 1)
                     + [f"{axis} band {band}" for axis in "XYZ" for band in range(bands)],
                     struct.Struct(f">BB{bands + 1}H{3 * bands}f"), data, at, "G")
    at += 2 + 2 * (bands + 1) + 12 * bands
    result += fields(["ID", "vers.", "length"], cr.SECTION, data, at, "S")
    at += cr.SECTION.size
    result += fields(BEARING_HEAD, cr.BEARING_HEAD, data, at, "S")
    axes, lines = data[at + 3], data[at + 4]
    at += cr.BEARING_HEAD.size
    for _ in range(axes):
        result += fields(BEARING_AXIS, cr.BEARING_AXIS, data, at, "S")
        at += cr.BEARING_AXIS.size
        for _ in range(lines):
            result += fields(BEARING_LINE, cr.BEARING_LINE, data, at, "S")
            at += cr.BEARING_LINE.size
    result += [("CRC", at, 2, data[at:at + 2].hex(), "end"), ("0x85", at + 2, 1, "", "end")]
    assert at + 3 == len(data)
    end = 0
    for _, first, size, _, _ in result:
        assert first == end, "the fields must cover every byte once"
        end += size
    return result, len(data)


def save(chart, name):
    chart.items[1] = "  <!-- Generated by scripts/generate_can_edge_figures.py -->"
    chart.save(f"{OUT}-{name}.svg")


def frame_layout():
    all_fields, total = frame_fields()
    per_row, cell, x0, row_h = 28, 27.4, 100, 37
    rows = -(-total // per_row)
    top = 150
    height = top + rows * row_h + 62
    chart = Chart(890, height, "Cycle frame with a bearing section, byte by byte",
                  f"All {total} bytes of the test file bearing.bin in rows of {per_row}. Each box is "
                  "one field with its name and its value in this file. The bearing section follows "
                  "the bands; without it the frame has 327 bytes.")
    chart.heading("Cycle frame with a bearing section, byte by byte",
                  f"{total} bytes of the test file bearing.bin, {per_row} per row, with the values "
                  "in this file")

    # The whole frame to scale.
    starts = {}
    for _, first, size, _, part in all_fields:
        a, b = starts.get(part, (first, first))
        starts[part] = (a, first + size)
    scale = per_row * cell / total
    for part, (a, b) in starts.items():
        cls = {"S": "s2", "head": "other", "end": "other"}.get(part, "s1")
        x, w = x0 + a * scale, (b - a) * scale
        chart.rect(x, 78, max(w - 1.5, 1), 8, cls)
        label = {"head": "header", "S": "bearing", "end": ""}.get(part, part)
        chart.text(x, 102, label, size=12, weight=600)
        if label:
            chart.text(x, 117, f"{b - a} B", size=11, cls="ink2")
    chart.text(24, 87, "to scale", size=11, cls="ink2")
    chart.text(24, top - 8, "frame", size=11, cls="ink2")
    chart.text(62, top - 8, "body", size=11, cls="ink2")

    for row in range(rows):
        y = top + row * row_h
        chart.text(24, y + 20, str(row * per_row), size=11)
        if row:
            chart.text(62, y + 20, str((row - 1) * per_row), size=11, cls="ink2")
    previous = None
    for name, first, size, value, part in all_fields:
        cls = {"S": "s2", "head": "other", "end": "other"}.get(part, "s1")
        at, left = first, size
        while left:
            row, column = divmod(at, per_row)
            here = min(left, per_row - column)
            x, y, w = x0 + column * cell, top + row * row_h, here * cell
            chart.rect(x + 0.5, y, w - 1, row_h - 5, "card")
            chart.rect(x + 0.5, y, w - 1, 3, cls)
            if at == first:
                if part != previous and part in FIXED | {"G": 0}:
                    chart.text(x + w - 4, y + 28, part, size=12, weight=700, anchor="end")
                chart.text(x + 3, y + 15, name, size=10)
                chart.text(x + 3, y + 27, value, size=10, cls="ink2")
            else:
                chart.text(x + 3, y + 15, "…", size=10, cls="ink2")
            at += here
            left -= here
        previous = part
    y = top + rows * row_h + 20
    x = chart.swatch(24, y, "other", "envelope and common header")
    x = chart.swatch(x, y, "s1", "body of every cycle: fixed part A to F, bands G")
    chart.swatch(x, y, "s2", "optional section")
    chart.text(24, y + 22, "The letter stands at the first field of a part. A box that ends with "
               "the row goes on in the next one (…).", size=12, cls="ink2")
    save(chart, "frame")


def message_flow():
    size = {name: (FRAMES / f"{name}.bin").stat().st_size for name in ("normal", "bearing")}
    count = {}
    for name in size:
        payload = (FRAMES / f"{name}.bin").read_bytes()[4:-3]
        count[name] = len(cr.points(cr.decode_payload(payload), TAGS, NOW, "node", payload=payload))
    xn, xg, xs = 270, 600, 800
    steps = [
        ("phase", "Cycle 7", "normal, one result still waiting"),
        ("work", "measure 10.65 s, compute", 34),
        ("up", "connect, TLS with both certificates", True),
        ("up", "hello: configuration 17, reference 3, 2 results", True),
        ("up", f"0xE7 cycle 6, {size['normal']} B", False),
        ("store", f"{count['normal']} points"),
        ("up", f"0xE7 cycle 7, {size['bearing']} B", False),
        ("store", f"{count['bearing']} points"),
        ("down", "ack for 6 and 7, UTC", True),
        ("down", "apply: profile version 3, trial of 3 contacts", True),
        ("up", "reply: accepted as configuration 18", True),
        ("down", "done", True),
        ("sleep", "deep sleep until the next cycle"),
        ("phase", "Cycle 8", "no connection"),
        ("work", "measure, compute", 24),
        ("lost_up", "connect fails", True),
        ("sleep", "keeps 8, sleeps on time"),
        ("phase", "Cycle 9", "the link breaks before the ack"),
        ("work", "measure, compute", 24),
        ("up", "0xE7 cycle 8, 0xE7 cycle 9", False),
        ("store", "8, 9 stored"),
        ("lost_down", "ack for 8 and 9", True),
        ("sleep", "keeps 8 and 9"),
        ("phase", "Cycle 10", "repeated results"),
        ("work", "measure, compute", 24),
        ("up", "0xE7 cycle 8, 9 and 10", False),
        ("store", "8, 9 known, 10 stored"),
        ("down", "ack for 8, 9 and 10", True),
        ("down", "confirm configuration 18", True),
        ("sleep", "keeps the new settings"),
    ]
    heights = {"phase": 40, "work": 0, "store": 6, "sleep": 34}
    y = 128
    placed = []
    for step in steps:
        placed.append((y, step))
        y += step[2] + 12 if step[0] == "work" else heights.get(step[0], 27)
    height = y + 58
    chart = Chart(890, height, "Messages between node and gateway in four cycles",
                  "The node connects after each measurement, sends its results oldest first and "
                  "waits for an acknowledgement. A failed connection and a lost acknowledgement "
                  "lead to repeated frames, which the gateway recognises by node, boot and cycle "
                  "number. Settings are applied on trial and confirmed later.")
    chart.heading("Messages between node and gateway in four cycles",
                  "Solid: specified and tested with files. Dashed: proposal, not coded")
    for x, name, below in ((xn, "Sensor node", "asleep most of the time"),
                           (xg, "CAN Edge", "always on"), (xs, "Point spool", "then InfluxDB")):
        chart.text(x, 88, name, size=14, weight=600, anchor="middle")
        chart.text(x, 105, below, size=12, cls="ink2", anchor="middle")
        chart.line(x, 114, x, height - 52, "axis")

    def arrow(x1, x2, y, label, dashed, lost=False):
        direction = 1 if x2 > x1 else -1
        end = x1 + direction * abs(x2 - x1) * 0.62 if lost else x2 - direction * 6
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        chart.add(f'<line class="t-{"other" if lost else "s1"}" x1="{x1 + direction * 6:.1f}" '
                  f'y1="{y:.1f}" x2="{end - direction * 6:.1f}" y2="{y:.1f}" '
                  f'stroke-width="1.6"{dash}/>')
        if lost:
            for sign in (1, -1):
                chart.line(end - 5, y - 5 * sign, end + 5, y + 5 * sign, "t-s2", 2)
        else:
            chart.add(f'<path class="s1" d="M{end:.1f},{y:.1f} l{-8 * direction},-4.5 l0,9 z"/>')
        chart.text((x1 + (x2 if not lost else end - 20 * direction)) / 2, y - 6, label, size=12,
                   anchor="middle")

    for y, step in placed:
        kind = step[0]
        if kind == "phase":
            chart.line(24, y - 4, 866, y - 4, "grid")
            chart.text(24, y + 16, step[1], size=13, weight=600)
            chart.text(24, y + 32, step[2], size=12, cls="ink2")
        elif kind == "work":
            chart.rect(xn - 6, y - 26, 12, step[2], "s1")
            chart.text(xn + 16, y - 26 + step[2] / 2 + 4, step[1], size=12, cls="ink2")
        elif kind == "sleep":
            chart.text(xn - 14, y - 4, step[1], size=12, cls="ink2", anchor="end")
            chart.rect(xn - 4, y - 14, 8, 18, "track")
        elif kind == "store":
            chart.text((xg + xs) / 2, y - 31, step[1], size=11, cls="ink2", anchor="middle")
            chart.line(xg + 6, y - 27, xs - 12, y - 27, "t-s1", 1.6)
            chart.add(f'<path class="s1" d="M{xs - 6},{y - 27} l-8,-4.5 l0,9 z"/>')
        elif kind in ("up", "lost_up"):
            arrow(xn, xg, y, step[1], step[2], kind == "lost_up")
        else:
            arrow(xg, xn, y, step[1], step[2], kind == "lost_down")
    chart.text(24, height - 28, "One result has 327 B, with the diagnosis of one axis 419 B. "
               "Sizes and points are those of normal.bin and bearing.bin.", size=12, cls="ink2")
    save(chart, "flow")


def volume_table():
    print("| Frame | Bytes | per day, 10 min | per year | per day, 60 min | per year | Points | Spool |")
    for name in ("normal", "bearing", "bearing-hint"):
        data = (FRAMES / f"{name}.bin").read_bytes()
        made = cr.points(cr.decode_payload(data[4:-3]), TAGS, NOW, "node",
                         payload=data[4:-3])
        spool = sum(len(p["measurement"]) + len(p["ts"].isoformat())
                    + len(json.dumps({**p["tags"], "instance": "edge-01"}))
                    + len(json.dumps(p["fields"])) for p in made)
        size = len(data)
        print(f"| {name} | {size} | {size * 144 / 1e3:.1f} kB | {size * 52560 / 1e6:.1f} MB "
              f"| {size * 24 / 1e3:.1f} kB | {size * 8760 / 1e6:.1f} MB | {len(made)} "
              f"| {spool / 1e3:.1f} kB, {spool * 52560 / 1e6:.0f} MB/a |")


if __name__ == "__main__":
    frame_layout()
    message_flow()
    volume_table()
