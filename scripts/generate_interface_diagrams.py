#!/usr/bin/env python3
"""Generate the figures and the example frames of the interface pages in docs/assets/interfaces.

frames   simulates a 44 s full-rate session: a machine that vibrates at 120 Hz, the default band
         settings with 30 s of learning, one knock. Statistics, spectra, bands and the event come
         from the reference models (window_stats.py, events.py). The session has to pass
         capture_xyz.py verify, window_stats.py check and events.py check. Then one frame of each
         kind goes into example-frames.json with its bytes, field layout and values.
figures  draws one frame byte by byte, the trigger lines of the presets (main/presets.cpp), the
         data rate of the output modes and the TCP runs (table in docs/wifi-tcp.md).

The interactive versions on the website (site/theme/widgets) take their numbers from here: this
script writes the line that starts with "const DATA" in each of them.

Needs numpy. Use the project's .venv. Drawing helpers: generate_performance_charts.py.
"""

import argparse
import json
import math
from pathlib import Path
import re
import struct
import sys
import tempfile

import numpy as np

import generate_performance_charts as performance
from generate_performance_charts import Chart

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import capture_xyz as cx, events, window_stats as ws  # noqa: E402

OUT = ROOT / "docs/assets/interfaces"
WIDGETS = ROOT / "site/theme/widgets"

# --- Field layouts ---------------------------------------------------------------------------
# (name, type, unit, meaning). The order and the types are those of main/frame_builder.cpp.
# "x3" and "xn" repeat the type to the end of the body.

ENVELOPE_FRONT = [
    ("Prefix", "u8", "", "start of a frame, always 0xAA"),
    ("Type", "u8", "", "kind of frame"),
    ("Payload length", "u16", "bytes", "common header plus body, at most 4096"),
]
HEADER = [
    ("Configuration number", "u32", "", "announced by the last INFO"),
    ("Sequence", "u32", "", "0 for the first frame of a session, then +1 per frame"),
    ("Sample index", "u64", "samples", "meaning depends on the type"),
    ("Timestamp", "u64", "µs", "uptime of the node"),
]
ENVELOPE_BACK = [
    ("CRC", "u16", "", "CRC-16/MODBUS over type, length and payload"),
    ("Suffix", "u8", "", "end of the frame, always 0x85"),
]
INFO = [
    ("Protocol version", "u8", "", "1 = full rate, 2 = monitoring"),
    ("Sensor ID", "u8", "", "WHO_AM_I, 0x7B for the IIS3DWB"),
    ("Range", "u8", "g", "full scale, 2, 4, 8 or 16"),
    ("Frequency trim", "i8", "", "INTERNAL_FREQ_FINE, 0.15 % of the rate per step"),
    ("Sensor rate", "u32", "Hz", "nominal rate of RAW stream 0"),
    ("Output rate", "u32", "Hz", "rate of the resampled signal"),
    ("Window samples", "u32", "samples", "length of a STATS window at the output rate"),
    ("FFT size", "u16", "samples", "length of a spectrum segment"),
    ("FFT hop", "u16", "samples", "advance between two segments"),
    ("Spectrum interval", "u32", "s", "0 = no spectra, always 0 in monitoring"),
    ("Gain", "f32", "m/s² per count", "factor from raw counts to acceleration"),
]
RAW = [
    ("Stream", "u8", "", "0 = sensor samples, 1 = 10 kHz samples of an event"),
    ("Axes", "u8", "", "always 3"),
    ("Samples", "u16", "", "XYZ samples in this frame"),
    ("X, Y, Z per sample", "i16 xn", "counts", "x, y, z of the first sample, then of the next"),
]
STATS = [
    ("Window samples", "u32", "samples", "length of the window"),
    ("Processing time", "u32", "µs", "CPU time spent on this window"),
    ("Dropped windows", "u32", "", "windows lost since the session began"),
] + [(f"{axis} {name}", "f32", "" if name == "kurtosis" else "m/s²", meaning)
     for axis in "XYZ" for name, meaning in (
         ("mean", "average, contains gravity"), ("min", "smallest value"),
         ("max", "largest value"), ("RMS", "root mean square after removing the mean"),
         ("peak", "largest distance from the mean"),
         ("kurtosis", "3 for a normal distribution, NaN without variance"))]
SPECTRUM = [
    ("Axis", "u8", "", "0 = X, 1 = Y, 2 = Z"),
    ("Kind", "u8", "", "0 = peak amplitude"),
    ("First bin", "u16", "", "bin of the first value in this frame"),
    ("Bins", "u16", "", "values in this frame, at most 1000"),
    ("Total bins", "u16", "", "values of the whole spectrum"),
    ("Segments", "u16", "", "averaged FFT segments"),
    ("Period samples", "u32", "samples", "length of the averaging period"),
    ("Bin width", "f32", "Hz", "frequency of bin n = n × bin width"),
    ("Dropped spectra", "u32", "", "spectra lost since the session began"),
    ("Amplitudes", "f32 xn", "m/s²", "peak amplitude per bin"),
]
STATUS_FINAL = [
    ("Flags", "u8", "", "1 = final STATUS"),
    ("First block time", "u64", "µs", "uptime when the first block was read"),
    ("Last block time", "u64", "µs", "uptime when the last block was read"),
    ("FIFO overruns", "u32", "", "0 in a sound recording"),
    ("SPI errors", "u32", "", "0 in a sound recording"),
    ("Tag errors", "u32", "", "0 in a sound recording"),
    ("Dropped blocks", "u32", "", "0 in a sound recording"),
    ("Ring high-water mark", "u32", "blocks", "of 2048, 0 in monitoring"),
    ("FIFO wake-ups", "u32", "", "timed wake-ups that read at least one block"),
    ("Diagnostic", "text", "", "up to 63 ASCII characters, usually empty"),
]
BAND_HEADER = [
    ("Flags", "u8", "", "4 = band header"),
    ("Phase", "u8", "", "0 off, 1 learning, 2 armed, 3 event"),
    ("State", "u8", "", "bit field, see the table of state bits"),
    ("Layout", "u8", "", "1"),
    ("Learned windows", "u32", "windows", "since the last reset"),
    ("Learning time", "u32", "windows", "needed before the first trigger"),
    ("Horizon", "u32", "windows", "memory of the band"),
    ("Set size", "u32", "windows", "smallest learned set of the band in use"),
    ("k", "f32", "", "margin beyond the normal range, in spreads"),
    ("Quantile", "f32", "", "upper quantile q of the normal range"),
    ("RMS floor", "f32", "m/s²", "lowest trigger level"),
    ("Peak floor", "f32", "m/s²", "lowest trigger level"),
    ("Kurtosis floor", "f32", "", "lowest trigger level"),
    ("Adoptions", "u32", "", "always 0, reserved for stage B"),
    ("Reference age", "u32", "s", "always 0, reserved for stage C"),
]
BAND_CHANNEL = [
    ("Flags", "u8", "", "8 = band channel"),
    ("Channel", "u8", "", "axis × 3 + feature, 0 = X RMS to 8 = Z kurtosis"),
    ("Verdict", "u8", "", "bit field, see the table of verdict bits"),
    ("Health", "u8", "", "255 = no reference"),
    ("Trigger", "f32", "unit of the channel", "a value above it starts an event"),
    ("End", "f32", "unit of the channel", "an event ends at or below it"),
    ("Drop end", "f32", "unit of the channel", "a drop event ends at or above it"),
    ("Drop trigger", "f32", "unit of the channel", "a value below it starts a drop event"),
    ("Center", "f32", "unit of the channel", "median of the learned values"),
    ("Spread", "f32", "unit of the channel", "1.4826 × MAD of the learned values"),
    ("lo", "f32", "unit of the channel", "quantile 1 − q"),
    ("hi", "f32", "unit of the channel", "quantile q"),
    ("Reference center", "f32", "unit of the channel", "always NaN, reserved for stage C"),
    ("Health ratio", "f32", "", "always NaN, reserved for stage C"),
    ("Pending windows", "u32", "", "always 0, reserved for stage B"),
    # Impact rule B, all 0 while it is off
    ("Body trigger", "f32", "unit of the channel", "rule B: a window above it counts as a run"),
    ("Body end", "f32", "unit of the channel", "rule B: a sustained rise ends at or below it"),
    ("Cluster size", "u16", "windows", "rule B: impact windows in the learned set, 0 = no cluster"),
    ("Run", "u8", "windows", "rule B: in a row above the body trigger, at most 255"),
    ("Longest run", "u8", "windows", "rule B: longest learned run, at most 255"),
]
EVENT = [
    ("Kind", "u8", "", "1 = start, 2 = end"),
    ("Flags", "u8", "", "bit field, see the table of event flags"),
    ("Axis", "u8", "", "0 = X, 1 = Y, 2 = Z"),
    ("Feature", "u8", "", "0 = RMS, 1 = peak, 2 = kurtosis"),
    ("Event ID", "u32", "", "counts from 1 since boot"),
    ("Value", "f32", "unit of the channel", "start: triggering value, end: extreme value"),
    ("Median", "f32", "unit of the channel", "center of the band"),
    ("MAD", "f32", "unit of the channel", "spread of the band / 1.4826"),
    ("Threshold", "f32", "unit of the channel", "start: trigger, end: end line"),
    ("First raw sample", "u64", "samples", "10 kHz index where the event raw data starts"),
    ("End of raw samples", "u64", "samples", "one past the last one, 0 in the start frame"),
]
ERROR = [("Message", "text", "", "ASCII, at most 64 bytes")]

CODES = {"u8": "B", "i8": "b", "u16": "H", "i16": "h", "u32": "I", "u64": "Q", "f32": "f"}


def pack(layout, values):
    """Body of one frame. Repeated types take a flat list, text takes bytes."""
    body = b""
    for (_, kind, _, _), value in zip(layout, values, strict=True):
        base, _, repeat = kind.partition(" ")
        if base == "text":
            body += value
        elif repeat:
            body += struct.pack(f">{len(value)}{CODES[base]}", *value)
        else:
            body += struct.pack(">" + CODES[base], value)
    return body


def plain(value):
    if isinstance(value, float) and not math.isfinite(value):
        return "NaN" if math.isnan(value) else "-inf" if value < 0 else "inf"
    return value


def describe(frame, layout):
    """All fields of an encoded frame with offset, size and value, read back from its bytes."""
    fields, offset = [], 0
    end = len(frame) - 3
    parts = (("envelope", ENVELOPE_FRONT), ("header", HEADER), ("body", layout),
             ("envelope", ENVELOPE_BACK))
    for part, entries in parts:
        for name, kind, unit, meaning in entries:
            base, _, repeat = kind.partition(" ")
            size = end - offset if base == "text" or repeat else struct.calcsize(">" + CODES[base])
            data = frame[offset:offset + size]
            if base == "text":
                value = data.decode("ascii")
            elif repeat:
                value = [plain(v) for v in
                         struct.unpack(f">{size // struct.calcsize(CODES[base])}{CODES[base]}", data)]
            else:
                value = plain(struct.unpack(">" + CODES[base], data)[0])
            fields.append({"part": part, "name": name, "type": kind, "offset": offset,
                           "size": size, "unit": unit, "meaning": meaning, "value": value})
            offset += size
    assert offset == len(frame)
    return fields


# --- Simulated session -----------------------------------------------------------------------

SEED = 4711
BLOCK = cx.SAMPLES_PER_BLOCK
RANGE_G, TRIM, INTERVAL = 2, 3, 1
GAIN = ws.m_s2_per_count(RANGE_G)
SECONDS, KNOCK_S = 44, 40.35
BOOT_US = 12_000_000
SETTINGS = events.Settings(True, 3.0, (0.1, 0.5, 6.0), 30, 2, 2, 30, True, False, 3600, 0.99)
STATE = cx.BAND_DROP | cx.BAND_HYBRID


def simulate_counts():
    """Counts of a machine at 120 Hz with sensor noise and one damped knock. Not a measurement."""
    blocks = math.ceil((SECONDS + 0.05) * ws.INPUT_RATE_HZ / BLOCK)
    t = np.arange(blocks * BLOCK) / ws.INPUT_RATE_HZ
    rng = np.random.default_rng(SEED)
    slow = 1 + 0.04 * np.sin(2 * np.pi * t / 7.3)
    x = 0.60 * slow * np.sin(2 * np.pi * 120 * t)
    y = 0.35 * slow * np.sin(2 * np.pi * 240 * t + 0.8)
    z = 9.80665 + 0.30 * slow * np.sin(2 * np.pi * 120 * t + 1.9)
    after = np.clip(t - KNOCK_S, 0, None)
    knock = np.where(t >= KNOCK_S, np.exp(-after / 0.006) * np.sin(2 * np.pi * 900 * after), 0)
    signal = np.stack([x + 1.1 * knock, y + 0.8 * knock, z + 4.6 * knock], axis=1)
    signal += rng.normal(0, 0.055, signal.shape)
    return np.clip(np.round(signal / GAIN), -32768, 32767).astype(np.int64)


class Wire:
    """Collects frame bodies with a time and an order, then numbers and encodes them."""

    def __init__(self):
        self.items = []

    def add(self, time_us, order, kind, layout, index, values, stamp=None):
        self.items.append((time_us, order, len(self.items), kind, layout, index,
                           pack(layout, values), time_us if stamp is None else stamp))

    def frames(self):
        for number, item in enumerate(sorted(self.items, key=lambda i: i[:3])):
            _, _, _, kind, layout, index, body, stamp = item
            yield kind, layout, index, cx.encode(kind, 1, number, index, stamp, body)


def session():
    """The frames of the simulated session in wire order, checked with the project's tools."""
    counts = simulate_counts()
    rate = 26667 * (1 + 0.0015 * TRIM)
    blocks = len(counts) // BLOCK
    read_us = [BOOT_US + round((b + 1) * BLOCK / rate * 1e6) for b in range(blocks)]
    ready_us = lambda output: read_us[8 * output // 3 // BLOCK]  # noqa: E731
    resampled = [ws.resample(counts[:, a], ws.header_taps(), GAIN) for a in range(3)]
    wire = Wire()
    wire.add(BOOT_US, 0, cx.INFO, INFO, 0, [1, 0x7B, RANGE_G, TRIM, 26667, 10000, 10000, 4096,
                                            2048, INTERVAL, GAIN])
    for b in range(blocks):
        wire.add(read_us[b], 5, cx.RAW, RAW, b * BLOCK,
                 [0, 3, BLOCK, counts[b * BLOCK:(b + 1) * BLOCK].ravel().tolist()])

    model = events.Band(SETTINGS, hybrid=True)
    active, means, quiet, number = None, None, 0, 0
    for window in range(SECONDS):
        first, end = window * ws.WINDOW_SAMPLES, (window + 1) * ws.WINDOW_SAMPLES
        done = ready_us(end - 1)
        stats = [ws.window_statistics(r[first:end]) for r in resampled]
        wire.add(done, 1, cx.STATS, STATS, first,
                 [10000, 143_000 + 137 * (window % 9), 0]
                 + [float(axis[f]) for axis in stats for f in ws.FIELDS])
        values = np.array([axis[f] for axis in stats for f in events.FEATURES], np.float32)
        loud = False
        for chunk in range(first, end, events.CHUNK):  # the 100 ms fast path
            if means is None or not (active or model.ready()):
                continue
            peaks = events.chunk_peaks(resampled, means, chunk).astype(np.float32)
            loud |= bool((peaks > model.off[[1, 4, 7]]).any())
            axis = int(np.argmax(np.where(peaks > model.on[[1, 4, 7]], peaks, 0)))
            if active or not peaks[axis] > model.on[3 * axis + 1]:
                continue
            channel, number = 3 * axis + 1, number + 1
            active = {"channel": channel, "id": number, "largest": peaks[axis],
                      "raw_first": max(chunk - SETTINGS.pre_s * 10000, 0), "live": chunk + 1000}
            wire.add(ready_us(chunk + 999), 2, cx.EVENT, EVENT, chunk, [
                1, events.FLAG_FAST, axis, 1, number, peaks[axis], model.center[channel],
                model.mad[channel], model.on[channel], active["raw_first"], 0])
        means = [float(axis["mean"]) for axis in stats]
        model.begin_window(window, active is not None)
        model.judge(values, None)
        phase = "armed" if model.ready() else "learning"
        if active:
            channel = active["channel"]
            active["largest"] = max(active["largest"], values[channel])
            quiet = quiet + 1 if model.quiet(values) and not loud else 0
            phase = "event"
            if quiet >= SETTINGS.post_s:
                wire.add(done, 2, cx.EVENT, EVENT, end, [
                    2, events.FLAG_FAST, channel // 3, 1, active["id"], active["largest"],
                    model.center[channel], model.mad[channel], model.off[channel],
                    active["raw_first"], end])
                position = active["raw_first"]
                while position < end:  # the stored part in large frames, the live part per block
                    count = min(500 if position < active["live"] else 24, end - position)
                    data = np.stack([r[position:position + count] for r in resampled], axis=1)
                    wire.add(max(ready_us(position + count - 1), ready_us(active["live"])), 6,
                             cx.RAW, RAW, position,
                             [1, 3, count, np.round(data / GAIN).astype(int).ravel().tolist()])
                    position += count
                active, phase = None, "armed"
        else:
            channel, _ = model.strongest(values) if model.ready() else (None, False)
            assert channel is None, "the example has one event, from the fast path"
            model.learn_window(values, window)
        wire.add(done, 3, cx.STATUS, BAND_HEADER, first, [
            4, cx.PHASES.index(phase), STATE | (cx.BAND_HOLDING if phase == "event" else 0), 1,
            model.learned, SETTINGS.learn_s, SETTINGS.horizon_s, model.size, SETTINGS.k,
            SETTINGS.quantile, *SETTINGS.floor, 0, 0])
        for c in range(9):
            wire.add(done, 3, cx.STATUS, BAND_CHANNEL, first, [
                8, c, int(model.verdicts[c]), 255, model.on[c], model.off[c], model.drop_off[c],
                model.drop_on[c], model.center[c], model.spread[c], model.lo[c], model.hi[c],
                math.nan, math.nan, 0, 0, 0, 0, 0, 0])
        for axis, signal in enumerate(resampled):
            amplitude, segments = ws.welch_amplitude(signal, first, 10000)
            for start in range(0, len(amplitude), 1000):
                part = amplitude[start:start + 1000].tolist()
                wire.add(done, 4, cx.SPECTRUM, SPECTRUM, first, [
                    axis, 0, start, len(part), len(amplitude), segments, 10000, 10000 / 4096, 0,
                    part])
    last = read_us[-1]
    wire.add(last + 400, 9, cx.STATUS, STATUS_FINAL, len(counts),
             [1, read_us[0], last, 0, 0, 0, 0, 3, blocks, b""])

    frames = list(wire.frames())
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "example.xyz"
        path.write_bytes(b"".join(frame for _, _, _, frame in frames))
        with path.open("rb") as stream:
            report = cx.verify(stream)
        ws.check(path)
        result = events.check(path, SETTINGS)
    assert (result["events"], result["ends"], result["event_raw_missing"]) == (1, 1, 0), result
    print(f"example session: {report['frames']} frames, {report['bytes_per_s']:.0f} B/s, accepted by "
          "capture_xyz.py verify, window_stats.py check and events.py check")
    return frames


def example_frames():
    frames = session()
    value = lambda frame, layout, name: next(  # noqa: E731
        f["value"] for f in describe(frame, layout) if f["name"] == name)

    def pick(layout, test=lambda *_: True):
        return next(f for _, l, index, f in frames if l is layout and test(index, f))

    knock = int(KNOCK_S * ws.INPUT_RATE_HZ) // BLOCK * BLOCK
    at = 40 * ws.WINDOW_SAMPLES
    monitoring = INFO + [("Profile", "u8", "", "1 = monitoring, only in version 2")]
    info = pack(monitoring, [2, 0x7B, RANGE_G, TRIM, 26667, 10000, 10000, 4096, 2048, 0, GAIN, 1])
    chosen = [
        ("info", "INFO", "Full rate, first frame of the session", INFO, pick(INFO)),
        ("info-monitoring", "INFO v2", "Monitoring profile, one byte longer", monitoring,
         cx.encode(cx.INFO, 2, 0, 0, BOOT_US, info)),
        ("raw", "RAW stream 0", "The sensor block with the knock", RAW,
         pick(RAW, lambda i, f: i == knock and f[28] == 0)),
        ("raw-event", "RAW stream 1", "Event raw data at 10 kHz, one live frame", RAW,
         pick(RAW, lambda i, f: f[28] == 1 and value(f, RAW, "Samples") == 24)),
        ("stats", "STATS", "The window with the knock", STATS, pick(STATS, lambda i, f: i == at)),
        ("spectrum", "SPECTRUM", "Last of the three frames of the Z axis", SPECTRUM,
         pick(SPECTRUM, lambda i, f: i == at and f[28] == 2 and value(f, SPECTRUM, "First bin") == 2000)),
        ("band-header", "STATUS band header", "Band group of the window with the knock",
         BAND_HEADER, pick(BAND_HEADER, lambda i, f: i == at)),
        ("band-channel", "STATUS band channel", "Channel Z peak of the same group", BAND_CHANNEL,
         pick(BAND_CHANNEL, lambda i, f: i == at and f[29] == 7)),
        ("event-start", "EVENT start", "Knock found by the 100 ms path", EVENT,
         pick(EVENT, lambda i, f: f[28] == 1)),
        ("event-end", "EVENT end", "Two quiet windows later", EVENT,
         pick(EVENT, lambda i, f: f[28] == 2)),
        ("status", "STATUS final", "Last frame of the session", STATUS_FINAL, pick(STATUS_FINAL)),
        ("error", "ERROR", "Port opened while the sensor does not answer", ERROR,
         cx.encode(cx.ERROR, 0, 0, 0, 2_350_000, b"sensor unavailable")),
    ]
    cx.Session().feed(chosen[1][4])
    try:
        cx.Session().feed(chosen[-1][4])
    except cx.CaptureError as error:
        assert str(error) == "Device: sensor unavailable"
    result = [{"id": key, "name": name, "note": note, "bytes": len(frame), "hex": frame.hex(),
               "fields": describe(frame, layout)} for key, name, note, layout, frame in chosen]
    rows = [json.dumps(frame, ensure_ascii=False) for frame in result]
    (OUT / "example-frames.json").write_text(
        '{"about": "One frame of every kind of the data port, for tests of a decoder. The bytes come '
        'from a simulated session (scripts/generate_interface_diagrams.py), not from a measurement. '
        'offset counts from the prefix 0xAA.",\n"frames": [\n' + ",\n".join(rows) + "\n]}\n",
        encoding="utf-8", newline="\n")
    return result


# --- Numbers of the other figures ------------------------------------------------------------

G = 9.80665
FRAME = 7 + 24  # envelope and common header
NATIVE_HZ, OUTPUT_HZ, BINS = 80000 / 3, 10000, 2049
RATES = {  # bytes per second, from the layouts above
    "RAW": NATIVE_HZ / BLOCK * (FRAME + 4 + 6 * BLOCK),
    "SPECTRUM": 9 * (FRAME + 22) + 3 * 4 * BINS,  # per spectrum
    "STATS": FRAME + 84,
    "Band group": FRAME + 48 + 9 * (FRAME + 60),
    "Event raw, stored": OUTPUT_HZ / 500 * (FRAME + 4 + 6 * 500),
    "Event raw, live": OUTPUT_HZ / 24 * (FRAME + 4 + 6 * 24),
    "EVENT": 2 * (FRAME + 40),  # per event
    "GSVmulti": 10 * 35,
}
SPREAD = 0.1  # assumed spread of the channel, as a share of its level hi


def presets():
    """The table of main/presets.cpp: name, range and monitor settings."""
    text = (ROOT / "main/presets.cpp").read_text("utf8")
    number = r"([\d.]+)f?"
    pattern = re.compile(
        r'\{"([a-z-]+)",\s*"[^"]*",\s*(?:nullptr|"[^"]*"),\s*(\d+),\s*\{true, ' + number
        + r", \{" + ", ".join([number] * 3) + r"\}, (\d+), (\d+), (\d+), (\d+), " + number
        + r", (true|false), (true|false), (\d+), " + number + r", [\d.]+f\},\s*(\d+)\}")
    result = [{"name": m[1], "range": int(m[2]), "k": float(m[3]),
               "floor": [float(m[4]), float(m[5]), float(m[6])], "learn": int(m[7]),
               "pre": int(m[8]), "post": int(m[9]), "max": int(m[10]), "drop": m[12] == "true",
               "horizon": int(m[14]), "quantile": float(m[15]), "spectrum": int(m[16])}
              for m in pattern.finditer(text)]
    assert len(result) == text.count('{true, '), "main/presets.cpp has another layout"
    return result


def tcp_runs():
    """The runs of the table "Stability at full rate" in docs/wifi-tcp.md."""
    text = (ROOT / "docs/wifi-tcp.md").read_text("utf8")
    rows = re.findall(r"^\| ([\d ]+(?:min|h)) \| (new|before) \| (\d+) \| ([\d.]+) KiB/s \|$",
                      text, re.M)
    assert len(rows) == 11
    return [(run, firmware, int(aborted), float(rate)) for run, firmware, aborted, rate in rows]


# --- Figures ---------------------------------------------------------------------------------

performance.ASSETS = OUT
PART_CLASS = {"envelope": "other", "header": "s1", "body": "s2"}


def save(chart, name):
    chart.items = [line.replace("generate_performance_charts.py", "generate_interface_diagrams.py")
                   for line in chart.items]
    chart.save(name)


def shown(field):
    value, kind = field["value"], field["type"]
    if field["name"] in ("Prefix", "Suffix", "Type", "Sensor ID", "CRC"):
        return f"0x{value:0{2 * field['size']}X}"
    text = f"{value:.7g}" if kind == "f32" and not isinstance(value, str) else f"{value}"
    return text if not field["unit"] else f"{text} {field['unit']}"


def frame_figure(frame):
    fields, row = frame["fields"], 27
    top = 128
    height = top + row * len(fields) + 44
    chart = Chart(880, height, "One INFO frame, byte by byte",
                  f"The {frame['bytes']} bytes of an INFO frame in wire order. Each row is one field "
                  "with its offset, its bytes, its name and type and the decoded value. The first "
                  "three and the last two fields are the envelope, the next four the common header, "
                  "the rest the body of INFO.")
    chart.heading("One INFO frame, byte by byte",
                  f"{frame['bytes']} bytes in wire order, highest byte first. Simulated session, real encoding.")
    x = 24
    for part, label in (("envelope", "Envelope, 7 bytes"), ("header", "Common header, 24 bytes"),
                        ("body", "Body of INFO, 28 bytes")):
        x = chart.swatch(x, 86, PART_CLASS[part], label) + 12
    for x, label in ((24, "Offset"), (76, "Bytes"), (366, "Field"), (560, "Type"), (610, "Value")):
        chart.text(x, top - 12, label, size=12, cls="ink2")
    data = bytes.fromhex(frame["hex"])
    for index, field in enumerate(fields):
        y = top + index * row
        chart.line(24, y - 4, 856, y - 4, "grid")
        chart.text(24, y + 14, str(field["offset"]), size=13, cls="ink2")
        chart.rect(76, y, 4, row - 8, PART_CLASS[field["part"]])
        for i, byte in enumerate(data[field["offset"]:field["offset"] + field["size"]]):
            chart.text(88 + i * 32, y + 14, f"{byte:02X}", size=14, weight=600)
        chart.text(366, y + 14, field["name"], size=13)
        chart.text(560, y + 14, field["type"], size=13, cls="ink2")
        chart.text(610, y + 14, shown(field), size=13, weight=600)
    chart.text(24, height - 16, "The CRC covers the bytes from the type (offset 1) to the last byte "
               "of the payload. Every other frame uses the same envelope and header.",
               size=12, cls="ink2")
    save(chart, "frame-info.svg")


def log_scale(low, high, start, end):
    return lambda v: start + (end - start) * math.log(v / low) / math.log(high / low)


def path(chart, points, cls, width=2.5, dash=""):
    d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in points)
    chart.add(f'<path class="t-{cls}" d="{d}" fill="none" stroke-width="{width}"'
              + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")


PRESET_CLASS = {"machine": "s1", "rail-carbody": "s3", "rail-bogie": "s4", "rail-axlebox": "s2"}


def trigger(preset, feature, level, spread=SPREAD):
    return max(level * (1 + preset["k"] * spread), preset["floor"][feature])


def preset_figure(table):
    chart = Chart(880, 480, "What the presets do with the same vibration",
                  "Left: trigger level of the peak feature against the normal peak level of the "
                  "machine, for the four presets. Each line is flat at the floor of the preset, "
                  "then rises with the level and ends where the range clips. Right: raw data that "
                  "an event keeps before and after the trigger.")
    chart.heading("What the presets do with the same vibration",
                  "Computed from main/presets.cpp for a channel whose spread is 10 % of its normal level hi.")
    x0, x1, y0, y1 = 74, 500, 92, 400
    X, Y = log_scale(0.03, 200, x0, x1), log_scale(0.3, 300, y1, y0)
    for v in (0.1, 1, 10, 100):
        chart.line(X(v), y0, X(v), y1, "grid")
        chart.text(X(v), y1 + 18, f"{v:g}", size=12, cls="ink2", anchor="middle")
    for v in (0.5, 1, 5, 10, 50, 100):
        chart.line(x0, Y(v), x1, Y(v), "grid")
        chart.text(x0 - 8, Y(v) + 4, f"{v:g}", size=12, cls="ink2", anchor="end")
    chart.line(x0, y1, x1, y1, "axis")
    chart.text((x0 + x1) / 2, y1 + 38, "Normal peak level hi of the channel, m/s²", size=12, anchor="middle")
    chart.text(24, y0 - 12, "Trigger level of the peak feature, m/s²", size=12)
    for p in table:
        clip, slope = p["range"] * G, 1 + p["k"] * SPREAD
        knee = p["floor"][1] / slope
        cls = PRESET_CLASS[p["name"]]
        path(chart, [(X(0.03), Y(p["floor"][1])), (X(knee), Y(p["floor"][1])),
                     (X(clip / slope), Y(clip))], cls)
        chart.add(f'<circle class="{cls}" cx="{X(clip / slope):.1f}" cy="{Y(clip):.1f}" r="4"/>')
        chart.text(x0 + 8, Y(p["floor"][1]) - 7, f"{p['name']}, floor {p['floor'][1]:g}", size=12,
                   halo=True)
    chart.text(X(19.6 / 1.3) + 10, Y(19.6) + 5, "±2 g clips", size=12, cls="ink2", halo=True)
    chart.text(X(150), Y(78.5) - 10, "±8 g", size=12, cls="ink2", anchor="end", halo=True)
    chart.text(X(150), Y(157) - 10, "±16 g", size=12, cls="ink2", anchor="end", halo=True)

    a, b = 560, 850
    T = lambda s: a + (s + 5) / 65 * (b - a)  # noqa: E731
    chart.text(a, y0 - 12, "Raw data of one event, s from the trigger", size=12)
    for s in (0, 20, 40, 60):
        chart.line(T(s), y0, T(s), y1, "grid")
        chart.text(T(s), y1 + 18, f"{s}", size=12, cls="ink2", anchor="middle")
    for i, p in enumerate(table):
        y, cls = y0 + 22 + i * 74, PRESET_CLASS[p["name"]]
        chart.text(a, y, p["name"], size=13, weight=600)
        chart.rect(T(-p["pre"]), y + 9, T(0) - T(-p["pre"]) - 1, 16, "other")
        chart.rect(T(0) + 1, y + 9, T(p["max"]) - T(0) - 1, 16, "track")
        chart.rect(T(0) + 1, y + 9, T(p["post"]) - T(0) - 1, 16, cls)
        chart.text(a, y + 42, f"{p['pre']} s before, ends after {p['post']} quiet s, at most {p['max']} s",
                   size=12, cls="ink2")
    x = chart.swatch(24, 460, "other", "before the trigger")
    x = chart.swatch(x, 460, "s1", "shortest end: quiet windows only")
    chart.swatch(x, 460, "track", "up to the maximum length")
    save(chart, "preset-triggers.svg")


def average(profile, per_hour, seconds, interval=1, pre=2):
    """Average bytes per second with `per_hour` events of `seconds` of raw data each."""
    if profile == "gsvmulti":
        return RATES["GSVmulti"]
    rate = RATES["STATS"] + RATES["Band group"]
    if profile == "full":
        rate += RATES["RAW"] + (RATES["SPECTRUM"] / interval if interval else 0)
    clip = min(pre, seconds) * RATES["Event raw, stored"] + max(seconds - pre, 0) * RATES["Event raw, live"]
    return rate + per_hour / 3600 * (clip + RATES["EVENT"])


def rate_figure():
    chart = Chart(880, 452, "Data rate of the output modes",
                  "Average data rate against the number of events per hour, on a logarithmic scale. "
                  "The full-rate profile stays near 200 kB/s. The monitoring profile starts at "
                  "1.0 kB/s without events and rises to 12.9 kB/s with 60 events of 10 s per hour. "
                  "GSVmulti sends 0.35 kB/s.")
    chart.heading("Data rate of the output modes",
                  "Lines: computed from the frame sizes. Points: measured. USB and TCP carry the same frames.")
    x0, x1, y0, y1 = 74, 640, 96, 372
    X = lambda v: x0 + (x1 - x0) * v / 60  # noqa: E731
    Y = log_scale(0.2, 400, y1, y0)
    for v in range(0, 61, 10):
        chart.line(X(v), y0, X(v), y1, "grid")
        chart.text(X(v), y1 + 18, f"{v}", size=12, cls="ink2", anchor="middle")
    for v in (0.5, 1, 5, 10, 50, 100, 200):
        chart.line(x0, Y(v), x1, Y(v), "grid")
        chart.text(x0 - 8, Y(v) + 4, f"{v:g}", size=12, cls="ink2", anchor="end")
    chart.line(x0, y1, x1, y1, "axis")
    chart.text(24, y0 - 12, "Average data rate, kB/s", size=12)
    chart.text((x0 + x1) / 2, y1 + 38, "Events per hour", size=12, anchor="middle")
    lines = (("full", 10, "s1", "", "Full rate"), ("monitoring", 60, "s2", "6 5", "Monitoring, 60 s per event"),
             ("monitoring", 10, "s2", "", "Monitoring, 10 s per event"), ("gsvmulti", 10, "s3", "", "GSVmulti text"))
    for profile, seconds, cls, dash, label in lines:
        path(chart, [(X(n / 4), Y(average(profile, n / 4, seconds) / 1000)) for n in range(241)], cls,
             dash=dash)
        end = average(profile, 60, seconds) / 1000
        chart.text(x1 + 10, Y(end) + 1, label, size=13, weight=600)
        chart.text(x1 + 10, Y(end) + 17, f"{end:.{2 if end < 1 else 1 if end < 100 else 0}f} kB/s at 60 per hour"
                   if profile != "gsvmulti" else "0.35 kB/s", size=12, cls="ink2")
    for value, text, dy in ((1.014, "measured 2026-12-13: 1.01 kB/s over USB, 1.02 over TCP", 22),
                            (196.6 * 1.024, "measured 2026-12-16: 201 kB/s over TCP", 22)):
        chart.add(f'<circle class="ink" cx="{X(0):.1f}" cy="{Y(value):.1f}" r="4.5"/>')
        chart.text(X(0) + 12, Y(value) + dy, text, size=12, halo=True)
    chart.text(24, 436, "Event raw data: 2 s before the trigger in frames of 500 samples, the rest live in frames "
               "of 24 samples. Spectrum interval 1 s.", size=12, cls="ink2")
    save(chart, "data-rate.svg")


def tcp_figure(runs):
    row = 30
    chart = Chart(880, 150 + row * len(runs), "Full rate over TCP on 2026-12-16",
                  "Average throughput and aborted captures of eleven runs, in the order of the test. "
                  "Runs without an abort reach 196 KiB/s. The one-hour run had 87 aborts.")
    chart.heading("Full rate over TCP on 2026-12-16",
                  "Average throughput per run in test order. Runs without an abort reach the full 196 KiB/s.")
    x = chart.swatch(24, 86, "s1", "current firmware, smaller Wi-Fi buffers")
    chart.swatch(x, 86, "s2", "firmware before")
    x0, x1, top = 170, 660, 104
    chart.axis(x0, x1, top, top + row * len(runs), 200, (0, 50, 100, 150, 200), "")
    chart.text((x0 + x1) / 2, top + row * len(runs) + 36, "Average throughput, KiB/s", size=12,
               anchor="middle")
    chart.text(x1 + 70, top - 8, "Aborted captures", size=12, cls="ink2")
    for i, (run, firmware, aborted, rate) in enumerate(runs):
        y = top + 5 + i * row
        chart.text(24, y + 15, f"{run}, {firmware}", size=13, weight=600 if run == "1 h" else 400)
        chart.rect(x0, y, (x1 - x0) * rate / 200, 20, "s1" if firmware == "new" else "s2")
        chart.text(x0 + (x1 - x0) * rate / 200 + 6, y + 15, f"{rate:g}", size=12, halo=True)
        chart.text(x1 + 70, y + 15, "none" if not aborted else str(aborted), size=13, weight=600)
    save(chart, "tcp-stability.svg")


def widget_data(name, data):
    """Writes the line "const DATA = ..." of a widget, if the widget exists."""
    target = WIDGETS / name
    if target.exists():
        text = target.read_text("utf8")
        line = "const DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";"
        text, count = re.subn(r"const DATA = .*;", lambda _: line, text, count=1)
        assert count == 1, name
        target.write_text(text, encoding="utf-8", newline="\n")


def main():
    argparse.ArgumentParser(description=__doc__,
                            formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    frames, table = example_frames(), presets()
    frame_figure(frames[0])
    preset_figure(table)
    rate_figure()
    tcp_figure(tcp_runs())
    keys = ("part", "name", "type", "size", "unit", "meaning")
    widget_data("frame-explorer.js", [
        [f["id"], f["name"], f["note"], f["hex"], [[field[k] for k in keys] for field in f["fields"]]]
        for f in frames])
    widget_data("preset-compare.js", table)
    widget_data("data-rate.js", {name: round(rate, 3) for name, rate in RATES.items()})
    print(f"figures and example-frames.json in {OUT}")


if __name__ == "__main__":
    main()
