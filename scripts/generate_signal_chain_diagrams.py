#!/usr/bin/env python3
"""Generate the signal chain diagrams in docs/assets without third-party packages.

The constants mirror the firmware (main/xyz_capture.hpp, main/processing.hpp), the filter taps are
read from main/resampler_taps.hpp and the time line comes from capture_cycle.py. The page that
explains the diagrams is docs/firmware/datenpfad-und-verarbeitung.md. Drawing helpers and
colours come from generate_performance_charts.py, so both sets of figures look alike.
"""

import argparse
import cmath
import math
import random
import re

import capture_cycle as cycle
from generate_performance_charts import ASSETS, Chart, inside_label

# --- Firmware constants ----------------------------------------------------------------------

SAMPLES_PER_BLOCK = 64
RING_BLOCKS = 2048
SHOWN_BLOCKS = 128  # the figure shows the first slots
INTERP = 3
DECIM = 8
TAPS_PER_PHASE = 135
OUTPUT_RATE_HZ = 10000
WINDOW_SAMPLES = 10000
FFT_SIZE = 4096
FFT_HOP = FFT_SIZE // 2


# --- Capture ring ----------------------------------------------------------------------------


def capture_ring():
    chart = Chart(
        880,
        430,
        "From FIFO entry to ring block",
        "A FIFO burst of 64 entries of 7 bytes is checked and unpacked into a ring block of 64 "
        "samples of 6 bytes. The ring holds 2048 blocks, the first 128 are drawn. The capture task writes at write_block, "
        "the USB data task reads at read_block, and the blocks in between are queued.",
    )
    chart.heading(
        "From FIFO entry to ring block",
        "One SPI burst = 64 FIFO entries. The tag byte is checked and dropped.",
    )

    # One FIFO entry: tag + X, Y, Z as little-endian int16.
    x0, y0, cell = 24, 92, 46
    chart.text(x0, y0 - 10, "FIFO entry, 7 bytes", size=12, cls="ink2")
    entry = (
        ("s4", "TAG"),
        ("s1", "X L"),
        ("s1", "X H"),
        ("s3", "Y L"),
        ("s3", "Y H"),
        ("s2", "Z L"),
        ("s2", "Z H"),
    )
    for index, (cls, label) in enumerate(entry):
        x = x0 + index * cell
        chart.rect(x, y0, cell - 3, 30, cls)
        inside_label(chart, x + 6, y0 + 19, label, cls)
    chart.text(
        x0,
        y0 + 52,
        "tag bits 7..3 = 0x02 (accelerometer), bits 2..1 = slot 0,1,2,3,0, ..., bit 0 = parity",
        size=12,
        cls="ink2",
    )

    # Arrow to the block.
    ax = x0 + 7 * cell + 16
    chart.line(ax, y0 + 15, ax + 60, y0 + 15, "axis", 2)
    chart.add(f'<path class="other" d="M{ax + 60},{y0 + 9} l10,6 l-10,6 z"/>')
    chart.text(ax + 2, y0 + 5, "check+unpack", size=11, cls="ink2")

    bx = ax + 84
    chart.text(bx, y0 - 10, "block sample, 6 bytes", size=12, cls="ink2")
    for index, (cls, label) in enumerate(entry[1:]):
        x = bx + index * cell
        chart.rect(x, y0, cell - 3, 30, cls)
        inside_label(chart, x + 6, y0 + 19, label, cls)
    chart.text(bx, y0 + 52, "64 samples = 384 bytes = one block", size=12, cls="ink2")

    # The first slots of the ring as two rows of 64.
    ry, slot_w, slot_h, gap = 196, 12.5, 34, 1.5
    read, write = 50, 78  # example: 28 blocks queued
    chart.text(
        24, ry - 14, "Capture ring, 2048 blocks = 768 KiB, about 4.9 s of data. Slots 0 to 127:", size=13, weight=600
    )
    for slot in range(SHOWN_BLOCKS):
        row, column = divmod(slot, 64)
        x = 24 + column * slot_w
        y = ry + row * (slot_h + 30)
        queued = read <= slot < write
        chart.rect(x, y, slot_w - gap, slot_h, "s1" if queued else "track")
        if slot % 16 == 0:
            chart.text(x, y + slot_h + 15, str(slot), size=11, cls="ink2")

    def marker(slot, cls, below):
        row, column = divmod(slot, 64)
        x = 24 + column * slot_w + (slot_w - gap) / 2
        y = ry + row * (slot_h + 30)
        if below:
            chart.line(x, y + slot_h + 2, x, y + slot_h + 26, cls, 2)
        else:
            chart.line(x, y - 2, x, y - 10, cls, 2)
        return x

    rx = marker(read, "rule", True)
    wx = marker(write, "rule", True)
    chart.text(rx, ry + 2 * slot_h + 30 + 42, "read_block % 2048", size=12, anchor="middle",
               weight=600)
    chart.text(wx, ry + slot_h + 40, "write_block % 2048", size=12, anchor="middle", weight=600)

    ly = 380
    chart.swatch(24, ly, "s1", "queued: written by the capture task, not yet sent")
    chart.swatch(440, ly, "track", "free")
    chart.text(
        24,
        ly + 26,
        "queued = write_block − read_block. Both counters only grow, the slot is counter % 2048. "
        "Full ring (queued = 2048): recording stops with dropped_blocks.",
        size=12,
        cls="ink2",
    )
    chart.save("chain-capture-ring.svg")


# --- Resampler ---------------------------------------------------------------------------


def resampler():
    ticks = 2 * INTERP * DECIM  # two periods of the 80 kHz grid
    width, x0, x1 = 880, 150, 850
    step = (x1 - x0) / ticks
    chart = Chart(
        width,
        400,
        "Polyphase resampler 3/8",
        "On a common 80 kHz grid an input sample arrives every 3 ticks and an output sample is "
        "due every 8 ticks. For output n the newest input is k = floor(8n/3) and the distance "
        "p = 8n mod 3 selects one of three filter phases.",
    )
    chart.heading(
        "Polyphase resampler 26.667 kHz × 3 / 8 = 10 kHz",
        "Both rates lie on a common 80 kHz grid: 8 inputs and 3 outputs every 300 µs.",
    )

    grid_y, in_y, out_y = 110, 190, 300
    chart.text(24, grid_y + 4, "80 kHz grid", size=12, cls="ink2")
    chart.text(24, in_y + 4, "input x[k]", size=12, weight=600)
    chart.text(24, in_y + 20, "26.667 kHz", size=12, cls="ink2")
    chart.text(24, out_y + 4, "output y[n]", size=12, weight=600)
    chart.text(24, out_y + 20, "10 kHz", size=12, cls="ink2")

    for tick in range(ticks + 1):
        x = x0 + tick * step
        chart.line(x, grid_y - 6, x, grid_y + 6, "axis")
        if tick % 8 == 0:
            chart.text(x, grid_y - 12, f"{tick * 12.5:g} µs", size=11, cls="ink2",
                       anchor="middle")
    chart.line(x0, grid_y, x1, grid_y, "axis")
    chart.line(x0, in_y, x1, in_y, "grid")
    chart.line(x0, out_y, x1, out_y, "grid")

    phase_cls = ("s1", "s2", "s3")
    for k in range(ticks // INTERP + 1):
        x = x0 + k * INTERP * step
        chart.line(x, grid_y + 6, x, in_y - 8, "grid")
        chart.add(f'<circle class="ink2" cx="{x:.1f}" cy="{in_y}" r="5"/>')
        chart.text(x, in_y + 22, f"x{k}", size=11, cls="ink2", anchor="middle")

    for n in range(ticks // DECIM + 1):
        k, p = DECIM * n // INTERP, DECIM * n % INTERP
        x = x0 + n * DECIM * step
        xk = x0 + k * INTERP * step
        cls = phase_cls[p]
        chart.line(x, grid_y + 6, x, out_y - 9, "grid")
        if p:
            # Distance from the newest input to the output, in grid ticks.
            chart.line(xk, in_y + 34, x, in_y + 34, f"t-{cls}", 3)
            chart.line(xk, in_y + 28, xk, in_y + 40, f"t-{cls}", 2)
        chart.add(f'<circle class="{cls}" cx="{x:.1f}" cy="{out_y}" r="8"/>')
        chart.text(x, out_y + 28, f"y{n}", size=12, weight=600, anchor="middle")
        chart.text(x, out_y + 44, f"k={k}, p={p}", size=11, cls="ink2", anchor="middle")

    ly = 378
    x = chart.swatch(24, ly, "s1", "phase 0: taps 0, 3, 6, ...")
    x = chart.swatch(x, ly, "s2", "phase 1: taps 1, 4, 7, ...")
    x = chart.swatch(x, ly, "s3", "phase 2: taps 2, 5, 8, ...")
    chart.text(x, ly, f"each {TAPS_PER_PHASE} taps", size=12, cls="ink2")
    chart.save("chain-resampler.svg")


# --- Welch -----------------------------------------------------------------------------------


def welch():
    periods = 3
    total = periods * WINDOW_SAMPLES
    width, x0, x1 = 880, 24, 856
    scale = (x1 - x0) / total
    chart = Chart(
        width,
        310,
        "Welch segments and averaging periods",
        "Segments of 4096 samples start every 2048 samples and overlap by half. Each is "
        "weighted with a Hann window and transformed. A segment belongs to the 1 s period that "
        "contains its last sample. The first period gets 3 segments, later ones 4 or 5.",
    )
    chart.heading(
        "Welch: 4096-sample segments, 50 % overlap, one spectrum per period",
        "Colour = the period that contains the last sample of the segment.",
    )

    top = 96
    period_cls = ("s1", "s2", "s3")
    for period in range(periods):
        xa = x0 + period * WINDOW_SAMPLES * scale
        xb = x0 + (period + 1) * WINDOW_SAMPLES * scale
        chart.rect(xa + 1, top, xb - xa - 2, 24, period_cls[period])
        inside_label(chart, xa + 8, top + 16, f"period {period + 1}: samples "
                     f"{period * WINDOW_SAMPLES}..{(period + 1) * WINDOW_SAMPLES} (1 s)",
                     period_cls[period])
        chart.line(xb, top, xb, 236, "axis")

    row_h, row_gap = 34, 8
    counts = [0] * periods
    segment = 0
    while FFT_SIZE + segment * FFT_HOP <= total:
        start = segment * FFT_HOP
        end = start + FFT_SIZE
        period = (end - 1) // WINDOW_SAMPLES
        counts[period] += 1
        y = top + 48 + (segment % 2) * (row_h + row_gap)
        xa, xb = x0 + start * scale, x0 + end * scale
        cls = period_cls[period]
        chart.rect(xa + 1, y, xb - xa - 2, row_h, "track")
        points = []
        for i in range(0, 65):
            t = i / 64
            hann = 0.5 - 0.5 * math.cos(2 * math.pi * t)
            points.append(f"{xa + t * (xb - xa):.1f},{y + row_h - hann * (row_h - 4):.1f}")
        chart.add(
            f'<polygon class="{cls}" fill-opacity="0.85" '
            f'points="{xa:.1f},{y + row_h} {" ".join(points)} {xb:.1f},{y + row_h}"/>'
        )
        chart.line(xb - 1, y - 2, xb - 1, y + row_h + 2, "rule", 2)
        segment += 1

    for period in range(periods):
        xa = x0 + period * WINDOW_SAMPLES * scale
        chart.text(xa + 8, 260, f"{counts[period]} segments", size=12, weight=600)

    chart.text(
        x0,
        290,
        "Black tick = last sample of a segment. Hop 2048 samples = 204.8 ms. "
        "The first segment needs 4096 samples, so period 1 gets fewer.",
        size=12,
        cls="ink2",
    )
    chart.save("chain-welch.svg")


# --- One capture cycle ---------------------------------------------------------------------------


def cycle_window():
    """40 ms around the Welch segment with the highest FIFO level, starting shortly before a wake."""
    probe = cycle.run(end=1000, window=(0, 1000))
    first_fft, _ = cycle.worst_spectrum()
    wakes = [b for kind, _, b in probe["steps"] if kind == "wait" and b == int(b)]
    start = max(w for w in wakes if w <= first_fft - 7) - 3
    return start, start + 40


def capture_cycle():
    start, end = cycle_window()
    result = cycle.run(end=end + 30, window=(start, end))
    long_run = cycle.run()
    x0, x1 = 176, 856
    scale = (x1 - x0) / (end - start)
    px = lambda t: x0 + (min(max(t, start), end) - start) * scale
    chart = Chart(
        880,
        560,
        "Capture cycle: sensor FIFO, SPI and the tasks over 40 ms",
        "Computed time line of the capture loop. The task wakes every few ms, reads all complete "
        "blocks and processes the previous block while the next burst runs. A Welch segment adds "
        f"three FFTs and lets the FIFO fill further. Shown is the worst segment of a minute. Over 60 s the model gives "
        f"{long_run['wakes_per_s']:.0f} wakes per second with {long_run['blocks_per_wake']:.1f} "
        f"blocks each, the board measured 136 and 3.1. The highest FIFO level is "
        f"{long_run['max_level']} of 512 entries.",
    )
    chart.heading(
        "40 ms of the capture loop",
        "The spectrum with the highest FIFO level in a minute. Computed from firmware constants and measured step times, "
        "not recorded.",
    )

    top, bottom, limit = 96, 256, 560
    y = lambda entries: bottom - (bottom - top) * entries / limit
    for entries in (0, 128, 256, 384):
        chart.line(x0, y(entries), x1, y(entries), "grid")
        chart.text(x0 - 8, y(entries) + 4, str(entries), size=12, cls="ink2", anchor="end")
    chart.line(x0, y(512), x1, y(512), "t-s2", 2)
    chart.text(x0 - 8, y(512) + 4, "512", size=12, cls="ink2", anchor="end")
    chart.text(x1 - 4, y(512) + 16, "FIFO full: overrun, the recording stops", size=12, anchor="end", weight=600)
    chart.text(24, top + 24, "Sensor FIFO", size=13, weight=600)
    chart.text(24, top + 41, "entries waiting", size=12, cls="ink2")
    curve = result["level"]

    def at(t):
        (ta, na), (tb, nb) = next((a, b) for a, b in zip(curve, curve[1:]) if a[0] <= t <= b[0])
        return t, na + (nb - na) * (t - ta) / (tb - ta)

    points = [at(start), *((t, n) for t, n in curve if start < t < end), at(end)]
    line = " ".join(f"{px(t):.1f},{y(n):.1f}" for t, n in points)
    chart.add(f'<polygon class="s1" fill-opacity="0.16" points="{px(points[0][0]):.1f},{bottom} {line} '
              f'{px(points[-1][0]):.1f},{bottom}"/>')
    chart.add(f'<polyline class="t-s1" fill="none" stroke-width="2" points="{line}"/>')

    lanes = (
        (292, "SPI bus", "DMA burst, 449 bytes"),
        (340, "capture", "core 1, priority 8"),
        (388, "Capture ring", "block published"),
        (436, "data_stream", "core 0, priority 4"),
    )
    for lane_y, name, note in lanes:
        chart.text(24, lane_y + 10, name, size=13, weight=600)
        chart.text(24, lane_y + 27, note, size=12, cls="ink2")
        chart.rect(x0, lane_y, x1 - x0, 26, "track")
    published = []
    for kind, a, b in result["steps"]:
        left, width = px(a), max(px(b) - px(a), 0.8)
        if kind == "burst":
            chart.rect(left, 292, width - 1, 26, "s3")
        elif kind == "process":
            chart.rect(left, 340, width, 26, "s1")
        elif kind == "fft":
            chart.rect(left, 340, width - 1, 26, "s2")
            inside_label(chart, left + 6, 357, "FFT", "s2")
        elif kind == "spi":
            chart.rect(left, 340, width, 26, "s3")
        elif kind == "publish" and start <= a <= end:
            published.append(a)
            chart.rect(left - 1, 388, 2.4, 26, "s6")
    for tick in range(int(start), int(end)):
        chart.line(px(tick), 455, px(tick), 462, "axis")
    for tick in sorted({math.floor(t) + 1 for t in published}):
        if tick < end:
            chart.rect(px(tick), 436, 3, 26, "s7")
    chart.line(x0, 484, x1, 484, "axis")
    for ms in range(0, 41, 5):
        chart.line(px(start + ms), 484, px(start + ms), 489, "axis")
        chart.text(px(start + ms), 504, f"{ms} ms", size=12, cls="ink2", anchor="middle")

    x = 24
    for cls, label in (("s3", "SPI burst and driver calls"), ("s1", "Unpack, resample, statistics, monitor"),
                       ("s2", "One FFT axis"), ("track", "Waiting")):
        x = chart.swatch(x, 528, cls, label)
    x = chart.swatch(24, 548, "s6", "Block visible to core 0")
    chart.swatch(x, 548, "s7", "data_stream finds blocks at its next 1 ms tick and sends them")
    chart.save("chain-cycle.svg")


# --- What the filter does to a frequency -----------------------------------------------------------


def firmware_taps():
    text = (cycle.MAIN / "resampler_taps.hpp").read_text(encoding="ascii")
    values = [float(v) for v in re.findall(r"(-?\d[\d.]*(?:e-?\d+)?)f", text.split("resampler_taps{")[1])]
    assert len(values) == INTERP * TAPS_PER_PHASE
    return values


def gain(taps, hz):
    """Amplitude at the output for amplitude 1 at the input."""
    turn = -2j * math.pi * hz / (OUTPUT_RATE_HZ * DECIM)
    return abs(sum(tap * cmath.exp(turn * i) for i, tap in enumerate(taps))) / INTERP


def landing(hz):
    """Frequency at which a vibration appears after sampling at 10 kHz."""
    rest = hz % OUTPUT_RATE_HZ
    return min(rest, OUTPUT_RATE_HZ - rest)


def response():
    taps = firmware_taps()
    chart = Chart(
        880,
        470,
        "What the resampler lets through",
        "Gain of the 405 filter taps in the firmware against the vibration frequency. Up to 4.5 kHz "
        "the gain is 1, at 5 kHz it is one half, from 5.5 kHz on at most 0.0001. Below the curve: the "
        "frequency at which a vibration appears in the 10 kHz data.",
    )
    chart.heading(
        "What the resampler lets through",
        "Computed from the 405 taps in main/resampler_taps.hpp. Without the sensor's own low-pass (−3 dB at 6.3 kHz, typical).",
    )
    x0, x1, top, bottom = 96, 856, 92, 262
    fmax, low = 13333.0, -120.0
    px = lambda hz: x0 + (x1 - x0) * hz / fmax
    y = lambda db: top + (bottom - top) * (6 - db) / (6 - low)
    chart.rect(px(4500), top, px(5500) - px(4500), bottom - top, "track")
    for db in (0, -20, -40, -60, -80, -100, -120):
        chart.line(x0, y(db), x1, y(db), "grid")
        chart.text(x0 - 8, y(db) + 4, f"{db} dB".replace("-", "−"), size=12, cls="ink2", anchor="end")
    points = []
    for i in range(0, 1601):
        hz = fmax * i / 1600
        points.append(f"{px(hz):.1f},{y(max(low, 20 * math.log10(max(gain(taps, hz), 1e-9)))):.1f}")
    chart.add(f'<polyline class="t-s1" fill="none" stroke-width="2" points="{" ".join(points)}"/>')
    chart.text(px(4400), y(-20), "passes unchanged", size=13, weight=600, anchor="end")
    chart.text(px(5650), y(-20), "removed, at least 80 dB", size=13, weight=600)
    chart.text(px(5000), top - 6, "transition", size=12, cls="ink2", anchor="middle")

    t2, b2 = 306, 420
    chart.text(x0, t2 - 14, "Frequency in the 10 kHz data", size=13, weight=600)
    y2 = lambda hz: b2 - (b2 - t2) * hz / 5000
    for hz in (0, 2500, 5000):
        chart.line(x0, y2(hz), x1, y2(hz), "grid")
        chart.text(x0 - 8, y2(hz) + 4, f"{hz / 1000:g} kHz", size=12, cls="ink2", anchor="end")
    chart.line(px(0), y2(0), px(5000), y2(5000), "t-s1", 3)
    folded = " ".join(f"{px(hz):.1f},{y2(landing(hz)):.1f}" for hz in (5000, 10000, fmax))
    chart.add(f'<polyline class="t-s2" fill="none" stroke-width="2" stroke-dasharray="6 5" points="{folded}"/>')
    chart.text(px(7700), y2(3300), "folds back: 7 kHz would look like 3 kHz.", size=12)
    chart.text(px(7700), y2(3300) + 16, "The filter above removes it first.", size=12, cls="ink2")
    for khz in range(0, 14, 1):
        chart.text(px(khz * 1000), b2 + 18, str(khz), size=12, cls="ink2", anchor="middle")
    chart.text((x0 + x1) / 2, b2 + 38, "Frequency of the vibration at the sensor, kHz", size=12, cls="ink2", anchor="middle")
    chart.save("chain-response.svg")


# --- Leakage and averaging ---------------------------------------------------------------------------


def fft(values):
    n = len(values)
    if n == 1:
        return values
    even, odd = fft(values[::2]), fft(values[1::2])
    turned = [cmath.exp(-2j * math.pi * k / n) * odd[k] for k in range(n // 2)]
    return [e + t for e, t in zip(even, turned)] + [e - t for e, t in zip(even, turned)]


def leakage():
    """A strong and a weak sine with noise, seen by one segment without a window, with Hann, and averaged."""
    bin_hz = OUTPUT_RATE_HZ / FFT_SIZE
    strong, weak, weak_a, noise = 410.5 * bin_hz, 430 * bin_hz, 0.01, 0.05
    rng, segments = random.Random(1), 48
    count = FFT_SIZE + (segments - 1) * FFT_HOP
    signal = [math.sin(2 * math.pi * strong * i / OUTPUT_RATE_HZ) + rng.gauss(0, noise)
              + weak_a * math.sin(2 * math.pi * weak * i / OUTPUT_RATE_HZ) for i in range(count)]
    hann = [0.5 - 0.5 * math.cos(2 * math.pi * i / FFT_SIZE) for i in range(FFT_SIZE)]

    def spectrum(window, number):
        power = [0.0] * (FFT_SIZE // 2 + 1)
        for s in range(number):
            part = signal[s * FFT_HOP:s * FFT_HOP + FFT_SIZE]
            for b, value in enumerate(fft([a * w for a, w in zip(part, window)])[:len(power)]):
                power[b] += abs(value) ** 2
        return [2 * math.sqrt(p / number) / sum(window) for p in power]

    panels = (
        ("No window, 1 segment", "leakage hides the weak line", spectrum([1.0] * FFT_SIZE, 1), "s2"),
        ("Hann, 1 segment", "clear peak, rough noise floor", spectrum(hann, 1), "s1"),
        ("Hann, 48 segments (10 s)", "the weak line stands out", spectrum(hann, segments), "s1"),
    )
    chart = Chart(
        880,
        340,
        "Why a window and why averaging",
        "Synthetic signal: a sine of 1 m/s² at 1002.2 Hz, a sine of 0.01 m/s² at 1049.8 Hz and white noise "
        "of 0.05 m/s² RMS. Without a window the strong line leaks over its neighbours and hides the weak "
        "one. With the Hann window it is a narrow peak. Averaging 48 segments smooths the noise floor.",
    )
    chart.heading(
        "Why a window, and why averaging",
        "Synthetic signal: 1 m/s² at 1002 Hz, 0.01 m/s² at 1050 Hz, noise 0.05 m/s² RMS. Same computation as the firmware.",
    )
    first, last, top, bottom = 380, 450, 112, 280
    y = lambda a: bottom - (bottom - top) * (math.log10(max(a, 1e-4)) + 4) / 4.2
    for index, (title, note, values, cls) in enumerate(panels):
        x0 = 80 + index * 268
        x1 = x0 + 240
        px = lambda b: x0 + (x1 - x0) * (b - first) / (last - first)
        chart.text(x0, top - 24, title, size=13, weight=600)
        chart.text(x0, top - 8, note, size=12, cls="ink2")
        for exponent in range(-4, 1):
            chart.line(x0, y(10 ** exponent), x1, y(10 ** exponent), "grid")
            if index == 0:
                chart.text(x0 - 8, y(10 ** exponent) + 4, f"{10 ** exponent:g}", size=12, cls="ink2", anchor="end")
        points = " ".join(f"{px(b):.1f},{y(values[b]):.1f}" for b in range(first, last + 1))
        chart.add(f'<polyline class="t-{cls}" fill="none" stroke-width="2" stroke-linejoin="round" points="{points}"/>')
        chart.line(px(430), bottom, px(430), bottom - 8, "rule", 2)
        for hz in (950, 1000, 1050):
            chart.text(px(hz / bin_hz), bottom + 18, str(hz), size=12, cls="ink2", anchor="middle")
    chart.text(24, 322, "Amplitude in m/s² over the frequency in Hz. The tick at the bottom marks the weak line.", size=12, cls="ink2")
    chart.save("chain-leakage.svg")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args()
    ASSETS.mkdir(parents=True, exist_ok=True)
    capture_ring()
    resampler()
    welch()
    capture_cycle()
    response()
    leakage()
    print(f"Wrote 6 diagrams to {ASSETS}")


if __name__ == "__main__":
    main()
