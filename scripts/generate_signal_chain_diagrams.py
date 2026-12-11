#!/usr/bin/env python3
"""Generate the signal chain diagrams in docs/assets without third-party packages.

The constants mirror the firmware (main/xyz_capture.hpp, main/processing.hpp). The page that
explains the diagrams is docs/firmware/datenpfad-und-verarbeitung.md. Drawing helpers and
colours come from generate_performance_charts.py, so both sets of figures look alike.
"""

import argparse
import math

from generate_performance_charts import ASSETS, Chart, inside_label

# --- Firmware constants ----------------------------------------------------------------------

SAMPLES_PER_BLOCK = 64
RING_BLOCKS = 128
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
        "samples of 6 bytes. The ring holds 128 blocks. The capture task writes at write_block, "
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

    # The ring as two rows of 64 slots.
    ry, slot_w, slot_h, gap = 196, 12.5, 34, 1.5
    read, write = 118, 18  # example: 28 blocks queued, wrapped around the end
    chart.text(
        24, ry - 14, "Capture ring, 128 blocks = 48 KiB, about 307 ms of data", size=13, weight=600
    )
    for slot in range(RING_BLOCKS):
        row, column = divmod(slot, 64)
        x = 24 + column * slot_w
        y = ry + row * (slot_h + 30)
        queued = (slot - read) % RING_BLOCKS < (write - read) % RING_BLOCKS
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
    chart.text(rx, ry + 2 * slot_h + 30 + 42, "read_block % 128", size=12, anchor="middle",
               weight=600)
    chart.text(wx, ry + slot_h + 40, "write_block % 128", size=12, anchor="middle", weight=600)

    ly = 380
    chart.swatch(24, ly, "s1", "queued: written by the capture task, not yet sent")
    chart.swatch(440, ly, "track", "free")
    chart.text(
        24,
        ly + 26,
        "queued = write_block − read_block. Both counters only grow, the slot is counter % 128. "
        "Full ring (queued = 128): recording stops with dropped_blocks.",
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


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args()
    ASSETS.mkdir(parents=True, exist_ok=True)
    capture_ring()
    resampler()
    welch()
    print(f"Wrote 3 diagrams to {ASSETS}")


if __name__ == "__main__":
    main()
