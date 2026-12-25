#!/usr/bin/env python3
"""Generate docs/assets/system-overview.svg: what the node does with the signal, and how much data leaves it.

The numbers come from the firmware sources, so the figure follows the code. The data rates are computed from the frame
sizes of the data port (docs/usb-schnittstellen.md, section 4.1). Standard library only.
"""

import argparse
from pathlib import Path
import re

from generate_wiring_diagrams import Drawing

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "docs" / "assets" / "system-overview.svg"
INK, SOFT, LINE = "#0f172a", "#475569", "#64748b"
RAW, MEASURED = "#1f77b4", "#00837e"     # blue: raw samples, green: computed values


def constant(file, name):
    text = (ROOT / "main" / file).read_text(encoding="utf-8")
    match = re.search(rf"\b{name}\s*(?:=\s*|\{{)([\d']+)", text)
    if not match:
        raise SystemExit(f"{name} not found in main/{file}")
    return int(match[1].replace("'", ""))


RATE = constant("xyz_capture.hpp", "nominal_rate_hz")
BLOCK = constant("xyz_capture.hpp", "samples_per_block")
RING = constant("xyz_capture.hpp", "ring_blocks")
OUTPUT = constant("processing.hpp", "output_rate_hz")
WINDOW = constant("processing.hpp", "window_samples")
FFT = constant("processing.hpp", "fft_size")
EVENT_BLOCK = BLOCK * 3 // 8  # while an event runs, a frame carries the 10 kHz samples of one sensor block
PORT = constant("tcp_port.hpp", "port_number")
CLOCK = constant("iis3dwb.hpp", "default_clock_hz")
ENVELOPE = constant("frames.hpp", "envelope_bytes") + constant("frames.hpp", "header_bytes")
CHUNK = constant("frame_builder.hpp", "spectrum_chunk_bins")
CHANNELS = 9


def rates():
    """Bytes per second on the data port, from the payload sizes of frame format v1."""
    bins = FFT // 2 + 1
    chunks = -(-bins // CHUNK)
    return {
        "spi": RATE * 7,
        "raw": RATE / BLOCK * (ENVELOPE + 4 + 6 * BLOCK),
        "spectra": 3 * (chunks * (ENVELOPE + 22) + 4 * bins),
        "values": (ENVELOPE + 84) + (ENVELOPE + 48) + CHANNELS * (ENVELOPE + 60),
        "event": OUTPUT / EVENT_BLOCK * (ENVELOPE + 4 + 6 * EVENT_BLOCK),
    }


def kilobytes(value):
    return f"{value / 1000:.0f} kB/s" if value >= 10_000 else f"{value / 1000:.1f} kB/s"


def draw():
    rate = rates()
    full = rate["raw"] + rate["spectra"] + rate["values"]
    drawing = Drawing(
        1040, 730, "What the node does with the signal",
        f"The IIS3DWB sends {RATE} samples per second and axis over SPI, {kilobytes(rate['spi'])}. On core 1 the capture task "
        f"reads blocks of {BLOCK} samples. The raw samples pass a ring of {RING} blocks to the data task on core 0. The same "
        f"blocks are resampled to {OUTPUT} Hz, reduced to statistics per second and spectra, and judged by the monitor "
        f"against a learned band. The data port sends everything, {kilobytes(full)}, or values and events only, "
        f"{kilobytes(rate['values'])}, over USB or TCP port {PORT}. A second USB port carries the shell. Settings and the "
        "band are kept in flash. The monitor includes rule B for machines with recurring impacts. The node can start measuring "
        "without a PC. A bearing diagnosis runs in the background on trial. Health trend, envelope analysis, the recording store "
        "and the steps of interval mode are compiled but not connected. Interval mode with sleep, updates over Wi-Fi and LoRa are planned.",
    )
    text, box = drawing.text, drawing.box

    def dashed(x, y, width, height):
        drawing.shape("rect", x=x, y=y, width=width, height=height, rx=6, fill="#ffffff", stroke=LINE, stroke_dasharray="6 4")

    def block(x, y, width, height, title, lines, stroke=LINE):
        box(x, y, width, height, "#ffffff", stroke)
        text(x + 12, y + 23, title, size=15, weight=700, fill=INK)
        for row, line in enumerate(lines):
            text(x + 12, y + 43 + 17 * row, line, size=13, weight=400, fill=SOFT)

    def ribbon(points, value, colour):
        """A flow whose width is its data rate: 200 kB/s is 24 units, never thinner than 2."""
        drawing.path(points, colour, max(2, round(value / 200_000 * 24, 1)))

    text(24, 40, "What the node does with the signal", size=20, weight=700, fill=INK)
    text(24, 64, "Blue: raw samples. Green: computed values. The width of a flow is its data rate.", size=13, weight=400, fill=SOFT)

    # The frame of the board first, then the flows, then the blocks on top of their ends.
    box(204, 84, 566, 444, "#ffffff", "#334155")
    text(218, 107, "XIAO ESP32S3", size=15, weight=700, fill=INK)
    text(332, 107, "in the firmware, runs on the bench today", size=13, weight=400, fill=SOFT)

    ribbon([(150, 186), (226, 186)], rate["spi"], RAW)
    ribbon([(330, 166), (660, 166)], rate["raw"], RAW)
    ribbon([(330, 292), (370, 292)], rate["raw"], RAW)
    ribbon([(500, 240), (660, 240)], rate["spectra"], MEASURED)
    ribbon([(500, 298), (540, 298)], rate["values"], MEASURED)
    ribbon([(620, 298), (660, 298)], rate["values"], MEASURED)
    ribbon([(750, 158), (806, 158)], full, RAW)
    ribbon([(750, 270), (806, 270)], rate["values"], MEASURED)

    block(24, 124, 132, 214, "Sensor", [
        "IIS3DWB, X Y Z", f"{RATE / 1000:.3f} kHz", "±2 to ±16 g", "16 bit per value", "", "Today: ST boards", "and jumper wires.",
        "Next: Rev A", "with a cable"], MEASURED)
    text(180, 164, "SPI", size=13, weight=700, fill=INK, anchor="middle")
    text(180, 215, f"{CLOCK / 1e6:.0f} MHz", size=12, weight=400, fill=SOFT, anchor="middle")

    block(218, 124, 120, 214, "Capture", [
        "Core 1", "FIFO read", "every 4 ms", f"in blocks of {BLOCK}", "samples (2.4 ms)", "by SPI and DMA", "", "Stops rather than", "skip a sample"], INK)
    block(364, 124, 144, 88, "Capture ring", [
        f"{RING} blocks, {RING * BLOCK * 6 // 1024} KiB", f"bridges {RING * BLOCK / RATE:.1f} s", "if the PC is late"], INK)
    block(364, 226, 144, 112, "Processing", [
        f"to {OUTPUT // 1000} kHz, then per", f"{WINDOW // OUTPUT} s window RMS,", "peak, kurtosis", "and a spectrum"], INK)
    block(534, 254, 92, 84, "Monitor", ["learned band", "and rule B", "find events"], INK)
    block(652, 124, 104, 214, "Data task", [
        "Core 0", "builds frames", "with CRC and", "counters", "", "Profile:", "full rate or", "monitoring"], INK)
    block(218, 352, 254, 74, "Flash (NVS)", ["Settings, preset and learned band", "survive a restart and a reflash"])
    block(486, 352, 270, 74, "Event memory (PSRAM)", [
        f"last {(1 << 18) // OUTPUT} s at {OUTPUT // 1000} kHz, so an event", "carries up to 10 s before its trigger"])
    block(218, 440, 254, 74, "Bearing diagnosis, on trial", ["In the background after \"bearing on\",", "changes no trigger, sends cycle frames"])
    block(486, 440, 270, 74, "Start without a PC", ["By command or at every boot, monitoring.", "Settings also from the setup page"])

    block(800, 112, 216, 92, "Full rate", [
        f"{kilobytes(full)}, {full * 3600 / 1e9:.2f} GB per hour", "every sample, spectra, values", "recorder, live view"], RAW)
    block(800, 216, 216, 108, "Monitoring", [
        f"{kilobytes(rate['values'])}, {rate['values'] * 3600 / 1e6:.1f} MB per hour", "values and band every second,",
        f"raw data only in an event", f"(then {kilobytes(rate['event'])} more)"], MEASURED)
    block(800, 336, 216, 104, "Ports", [
        f"USB data port or TCP {PORT}", "USB shell port: commands", "UART0 pads: log messages", "Text for GSVmulti, 10 Hz"])

    text(24, 564, "Not running yet", size=15, weight=700, fill=INK)
    text(148, 564, "nothing below runs on the node today", size=13, weight=400, fill=SOFT)
    for x, width, title, lines in (
        (24, 488, "Compiled, but not connected", [
            "Health trend against a fixed reference (slow wear)", "Envelope analysis, healthy reference of a bearing",
            "Recording store for an SD NAND, without a driver", "Order of the steps in interval mode"]),
        (528, 488, "Planned", [
            "Interval mode: measure, send, sleep 10 min to 1 h", "Speed and load sensors, SD NAND as recorder",
            "CAN Edge gateway, updates and settings over Wi-Fi", "LoRa as an option with very low priority"])):
        dashed(x, 578, width, 118)
        text(x + 14, 602, title, size=14, weight=700, fill=INK)
        for row, line in enumerate(lines):
            text(x + 14, 624 + 19 * row, line, size=13, weight=400, fill=SOFT)
    text(24, 718, "Data rates computed from the frame sizes at the nominal sample rate, spectra every second, no event.", size=12, weight=400, fill=SOFT)
    return drawing.output().replace("generate_wiring_diagrams.py", "generate_system_overview.py")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if the SVG needs regeneration.")
    args = parser.parse_args()
    content = draw().encode("utf-8")
    if args.check:
        if not TARGET.is_file() or TARGET.read_bytes() != content:
            parser.exit(1, "Regenerate docs/assets/system-overview.svg\n")
    else:
        TARGET.write_bytes(content)
    print(f"{'Checked' if args.check else 'Generated'} {TARGET.name}: " + ", ".join(f"{k} {v:,.0f} B/s" for k, v in rates().items()))


if __name__ == "__main__":
    main()
