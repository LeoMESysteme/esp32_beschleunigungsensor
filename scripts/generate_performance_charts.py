#!/usr/bin/env python3
"""Generate the resource and performance charts in docs/assets without third-party packages.

All numbers live in the constants below, each with its source. Update them after a new
measurement and run this script again. The page that explains the charts is
docs/firmware/ressourcen-und-optimierung.md.
"""

import argparse
from html import escape
from pathlib import Path

import capture_cycle as cycle

ASSETS = Path(__file__).resolve().parents[1] / "docs" / "assets"
KIB = 1024

# --- Measured and derived values -------------------------------------------------------------

BLOCKS_PER_S = 26667 / 64  # FIFO watermark of 64 samples at 26.667 kHz
SPI_BURST_MS = (1 + 64 * 7) * 8 / 5e6 * 1e3  # command byte + 64 FIFO entries at 5 MHz
SPI_POLL_OVERHEAD_MS = 0.017  # per polling transaction with DMA (IDF docs)
SPI_PERCENT = (SPI_BURST_MS + SPI_POLL_OVERHEAD_MS) * BLOCKS_PER_S / 10  # calculated
STATUS_PERCENT = 1.5  # one or two short polling transactions per block, calculated
DSP_STAGE1_PERCENT = 11.44  # shell `stats`, 114.4 ms per 1 s window, measured
WELCH_PERCENT = 16.4 - DSP_STAGE1_PERCENT  # stage 2 `stats`, 164 ms per window, measured
USB_BYTES_PER_MS = 19 * 64  # full speed: at most 19 bulk packets of 64 bytes per 1 ms frame
RAW_FRAME_BYTES = 7 + 24 + 4 + 384  # envelope, header, RAW head, block (main/frames.hpp)

# Core 1 from the `Core 1` line of `status` (busy %, SPI %) and the `DSP` and `Split` lines of
# `stats` (ms per 1 s window), stage 3 firmware at 5 MHz, measured on 2026-12-04.
STAGE3_POLL = (57.4, 34.3)  # polling burst, -Og
STAGE3_DMA = (29.5, 5.4)  # DMA burst, -Og, 30 s capture. The 1 h run stayed at 29.1 to 29.4 %
O2 = (27.8, 4.3)  # DMA, -O2, plain resampler loop, without the split counters
O2_PLAIN_RESAMPLER_MS = 96.1  # -O2, plain loop, `Split` line, A/B run on one firmware
O2_DSP = (23.0, 4.5)  # DMA, -O2, ESP-DSP resampler
O2_DSP_SPLIT_MS = {"resampler": 39.1, "statistics": 10.5, "spectrum": 58.3, "monitor": 25.2}
O2_DSP_DSP_MS = 156.7  # `DSP` line: all processing, including per-block overhead
DSP_BLOCK_MS = O2_DSP_DSP_MS / BLOCKS_PER_S  # average processing time per block today

# Forecasts made before each change, in points of core 1 (None: no figure was given).
CPU_FORECAST_VS_ACTUAL = (  # (label, forecast, actual, actual label)
    ("Interrupt/DMA SPI", 30, STAGE3_POLL[0] - STAGE3_DMA[0], "27.9, measured"),
    ("SPI at 10 MHz, polling", 15, STAGE3_POLL[0] - 42.1, "15.3, measured"),
    ("-O2 instead of -Og", None, 29.1 - O2[0], "1.3 (29.1 → 27.8 %)"),
    ("ESP-DSP in the resampler", None, (O2_PLAIN_RESAMPLER_MS - O2_DSP_SPLIT_MS["resampler"]) / 10,
     "5.7 (resampler 96 → 39 ms)"),
)

# Static DIRAM from build/esp32s3_iis3dwb.map, in bytes, read with esp_idf_size and nm.
DIRAM_TOTAL = 341760
DIRAM_STAGE2 = 307007  # stage 2, d9787b9
DIRAM_STAGE3 = 208763  # stage 3 with PSRAM, DMA, -O2 and ESP-DSP (11e416f)
DIRAM_DEC11 = 205067  # capture ring in PSRAM, Wi-Fi code included (4fda08e, esp_idf_size)
DIRAM_DEC16 = 170759  # smaller Wi-Fi and TinyUSB buffers, Wi-Fi code out of IRAM (c264d27, esp_idf_size)
BUFFERS = (  # (label, class, bytes in DIRAM in stage 2, in stage 3, on Dec 11, on Dec 16), 0 = in PSRAM or not there
    ("Capture ring", "s1", 0xC000, 0xC000, 0, 0),
    ("Spectrum ring", "s2", 0xCC00, 0, 0, 0),
    ("Spectrum slot", "s3", 0x6028, 0, 0, 0),
    ("Power sums", "s4", 0x600C, 0, 0, 0),
    ("Hann window", "s5", 0x4000, 0, 0, 0),
    ("FFT work buffer", "s6", 0x8000, 0x8000, 0x8000, 0x8000),
    ("TinyUSB CDC buffers", "s7", 0x81E8, 0x81E8, 0x81E8, 0x21E8 + 0x2000),
    ("Resampler taps, aligned", "deep", 0, 0x1A40, 0x1A40, 0x1A40),
)

# Free internal heap from the `Memory` line of `status`, in KiB: (free, largest block).
HEAP_STAGE1 = (274, 224)
HEAP_STAGE2 = (98, 52)
HEAP_STAGE3 = (199, 152)  # PSRAM enabled, 2026-12-03
HEAP_NOW = (194, 144)  # DMA, -O2 and ESP-DSP, 2026-12-04
WIFI_PEAK_KIB = (10 + 32 + 32) * 1600 / KIB  # static RX + dynamic RX + dynamic TX, defaults

# Stage 2 forecast for the move to PSRAM: capture ring, spectrum ring, slot and power sums,
# plus 16 KiB for the Hann window.
PSRAM_FORECAST_KIB = (0xC000 + 0xCC00 + 0x6028 + 0x600C) / KIB
HANN_FORECAST_KIB = 16
RAM_FORECAST_VS_ACTUAL = (  # (label, forecast, actual, actual label)
    ("Buffers to PSRAM, free heap", PSRAM_FORECAST_KIB + HANN_FORECAST_KIB,
     HEAP_STAGE3[0] - HEAP_STAGE2[0], "+101, measured"),
    ("Aligned taps for ESP-DSP", 0, -0x1A40 / KIB, "costs 6.6"),
)

# Planned optimisations, projected internal RAM freed in KiB.
PLANNED_RAM = (  # (label, KiB, class, shown)
    ("Half-size real FFT", 24, "s5", "≈ 24"),
)

# Measured on 2026-12-11 with baseline v2 stage A, full profile (`status`, `stats`).
STAGE_A = (22.4, 3.2)  # core 1 busy %, SPI %, firmware executing from flash
STAGE_A_MONITOR_MS = 29.0  # `Split` line, monitor part
STAGE_A_XIP = (18.9, 2.6)  # same firmware family, executing from PSRAM (XIP), during a flash
#                            erase stress test with 64 sector erases and no FIFO error
HEAP_STAGE_A = (184, 136)  # free internal heap while recording, KiB
HEAP_XIP = (172, 128)  # with XIP, NVS and the store task, while recording

# Measured on 2026-12-11 with main + feature/psram-buffers (Wi-Fi code included), `status`
# after a full-rate capture over USB, Wi-Fi off unless noted. Free internal heap and largest
# block in KiB.
HEAP_WIFI_CODE = (135, 92)  # capture ring still internal, after 30 s
HEAP_RING_PSRAM = (183, 136)  # capture ring in PSRAM (4fda08e), after 60 s
HEAP_WIFI_TCP = (103, 62)  # same, Wi-Fi connected at -65 dBm, streaming over TCP
TCP_BUSY = 22.8  # core 1 busy %, same run as HEAP_WIFI_SMALL
HEAP_WIFI_SMALL = (166, 124)  # 2026-12-16: smaller Wi-Fi and TinyUSB buffers, no Wi-Fi IRAM code
WIFI_STATION_KIB = HEAP_RING_PSRAM[0] - HEAP_WIFI_TCP[0]  # about 80, the connected station
RAM_FORECAST_VS_ACTUAL += (
    ("Capture ring to PSRAM", 0xC000 / KIB, HEAP_RING_PSRAM[0] - HEAP_WIFI_CODE[0],
     "+48, measured"),
)

# Optimisation catalogue: (label, effort 0..2, benefit 0..2, class, done). Effort: small,
# medium, large change. Benefit for the field node: low, medium, high. The page
# docs/firmware/optimierungen.md explains every entry. Done entries are not drawn.
CATALOGUE = (
    ("Capture ring to PSRAM", 0, 2, "s7", True),
    ("Half-size real FFT", 1, 1, "s7", False),
    ("TinyUSB buffers 2 KB", 0, 1, "s7", True),
    ("USB task notification", 0, 0, "s2", False),
    ("Hybrid learned set", 1, 2, "s5", True),
    ("Larger capture ring", 0, 2, "s6", False),
    ("Spectrum as fp16", 1, 1, "s3", False),
    ("INT1 back (after SPI fix)", 2, 1, "s2", False),
    ("Band task cost measured", 0, 1, "s2", False),
    ("Recover from FIFO overrun", 2, 2, "s6", False),
)

# --- Drawing ---------------------------------------------------------------------------------

LIGHT = {
    "surface": "#ffffff",
    "plane": "#f9f9f9",
    "ink": "#191919",
    "ink2": "#666666",
    "grid": "#e7e7e7",
    "axis": "#c2c2c2",
    "track": "#efefef",
    "other": "#a3a3a3",
    "deep": "#1757ac",
    "s1": "#257de0",
    "s2": "#f47230",
    "s3": "#00b894",
    "s4": "#f2a600",
    "s5": "#ee7fac",
    "s6": "#008a17",
    "s7": "#6a4ce2",
}
DARK = {
    "surface": "#191919",
    "plane": "#0b0b0b",
    "ink": "#efefef",
    "ink2": "#9c9c9c",
    "grid": "#303030",
    "axis": "#474747",
    "track": "#2a2a2a",
    "other": "#6b6b6b",
    "deep": "#84b9f3",
    "s1": "#338ced",
    "s2": "#e76624",
    "s3": "#00a888",
    "s4": "#d28e05",
    "s5": "#e24d8b",
    "s6": "#0aac23",
    "s7": "#9887ef",
}
FILLS = ("track", "other", "deep", "s1", "s2", "s3", "s4", "s5", "s6", "s7")


def rules(palette):
    lines = [
        f".bg{{fill:{palette['plane']}}}",
        f".card{{fill:{palette['surface']};stroke:{palette['grid']}}}",
        f".ink{{fill:{palette['ink']}}}",
        f".ink2{{fill:{palette['ink2']}}}",
        f".grid{{stroke:{palette['grid']}}}",
        f".axis{{stroke:{palette['axis']}}}",
        f".rule{{stroke:{palette['ink']}}}",
        f".gap{{stroke:{palette['surface']}}}",
        f".hatchline{{stroke:{palette['surface']}}}",
        f".halo{{stroke:{palette['surface']};stroke-width:4px;paint-order:stroke;"
        "stroke-linejoin:round}",
    ]
    lines += [f".{name}{{fill:{palette[name]}}}" for name in FILLS]
    lines += [f".t-{name}{{stroke:{palette[name]}}}" for name in FILLS]
    return "\n      ".join(lines)


def text_width(value, size):
    return len(value) * size * 0.56


class Chart:
    def __init__(self, width, height, title, description):
        self.width = width
        self.height = height
        self.items = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title description">',
            "  <!-- Generated by scripts/generate_performance_charts.py -->",
            f'  <title id="title">{escape(title)}</title>',
            f'  <desc id="description">{escape(description)}</desc>',
            "  <style>",
            f"      {rules(LIGHT)}",
            "      @media (prefers-color-scheme: dark) {",
            f"      {rules(DARK)}",
            "      }",
            "  </style>",
            "  <defs>",
            '    <pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" '
            'patternTransform="rotate(45)">',
            '      <line class="hatchline" x1="0" y1="0" x2="0" y2="6" stroke-width="2" '
            'stroke-opacity="0.5"/>',
            "    </pattern>",
            "  </defs>",
            '  <g font-family="system-ui, -apple-system, Segoe UI, sans-serif">',
        ]
        self.items.append(
            f'    <rect class="card" x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" '
            'rx="12"/>'
        )

    def add(self, markup):
        self.items.append("    " + markup)

    def text(self, x, y, value, *, size=13, weight=400, cls="ink", anchor="start", halo=False):
        if halo:
            cls += " halo"
        self.add(
            f'<text class="{cls}" x="{x:.1f}" y="{y:.1f}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(value)}</text>'
        )

    def heading(self, title, subtitle):
        self.text(24, 34, title, size=17, weight=600)
        self.text(24, 56, subtitle, size=13, cls="ink2")

    def rect(self, x, y, width, height, cls, *, hatch=False, rounded_end=False):
        if width <= 0:
            return
        if rounded_end and width > 4:
            r = 4
            path = (
                f"M{x:.1f},{y:.1f} h{width - r:.1f} a{r},{r} 0 0 1 {r},{r} "
                f"v{height - 2 * r:.1f} a{r},{r} 0 0 1 -{r},{r} h-{width - r:.1f} z"
            )
            self.add(f'<path class="{cls}" d="{path}"/>')
            if hatch:
                self.add(f'<path fill="url(#hatch)" d="{path}"/>')
        else:
            shape = f'x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="{height:.1f}"'
            self.add(f'<rect class="{cls}" {shape}/>')
            if hatch:
                self.add(f'<rect fill="url(#hatch)" {shape}/>')

    def line(self, x1, y1, x2, y2, cls, width=1):
        self.add(
            f'<line class="{cls}" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke-width="{width}"/>'
        )

    def swatch(self, x, y, cls, label, *, hatch=False):
        self.rect(x, y - 10, 12, 12, cls, hatch=hatch)
        self.text(x + 18, y, label, size=12, cls="ink2")
        return x + 18 + text_width(label, 12) + 22

    def axis(self, x0, x1, y_top, y_bottom, maximum, ticks, unit):
        for tick in ticks:
            x = x0 + (x1 - x0) * tick / maximum
            self.line(x, y_top, x, y_bottom, "grid")
            self.text(x, y_bottom + 18, f"{tick:g}{unit}", size=12, cls="ink2", anchor="middle")
        self.line(x0, y_top, x0, y_bottom, "axis")

    def save(self, name):
        self.items += ["  </g>", "</svg>", ""]
        (ASSETS / name).write_text("\n".join(self.items), encoding="utf-8", newline="\n")


def inside_label(chart, x, y, label, cls):
    """White label on a filled mark, with a halo in the fill colour so hatching stays behind it."""
    ink = "#0b0b0b" if cls == "s4" else "#ffffff"
    chart.add(
        f'<text class="t-{cls}" x="{x:.1f}" y="{y:.1f}" font-size="12" font-weight="600" '
        f'fill="{ink}" stroke-width="3" paint-order="stroke" stroke-linejoin="round">'
        f"{escape(label)}</text>"
    )


def stacked_row(chart, x0, x1, y, height, maximum, segments, *, track=True):
    """Draw segments (cls, value, hatch, label) left to right with 2 px surface gaps."""
    scale = (x1 - x0) / maximum
    if track:
        chart.rect(x0, y, x1 - x0, height, "track")
    x = x0
    for index, (cls, value, hatch, label) in enumerate(segments):
        width = value * scale
        last = index == len(segments) - 1
        chart.rect(x, y, max(width - 2, 1), height, cls, hatch=hatch, rounded_end=last)
        if label and text_width(label, 12) + 14 < width:
            inside_label(chart, x + 7, y + height / 2 + 4, label, cls)
        x += width
    return x


# --- Charts ----------------------------------------------------------------------------------


def core_budget():
    resampler_o2 = O2_PLAIN_RESAMPLER_MS / 10
    resampler_dsp = O2_DSP_SPLIT_MS["resampler"] / 10
    rows = (
        (
            "Stage 1",
            "estimate",
            (
                ("s1", DSP_STAGE1_PERCENT, False, "DSP 11 %"),
                ("s3", SPI_PERCENT, True, f"SPI busy-wait {SPI_PERCENT:.0f} %"),
                ("s4", STATUS_PERCENT, True, ""),
            ),
        ),
        (
            "Stage 2",
            "estimate, plus Welch",
            (
                ("s1", DSP_STAGE1_PERCENT, False, "DSP 11 %"),
                ("s2", WELCH_PERCENT, False, "5 %"),
                ("s3", SPI_PERCENT, True, f"SPI busy-wait {SPI_PERCENT:.0f} %"),
                ("s4", STATUS_PERCENT, True, ""),
            ),
        ),
        (
            "Stage 3, polling",
            "measured, -Og",
            (
                ("s1", STAGE3_POLL[0] - STAGE3_POLL[1], False, "processing 23 %"),
                ("s3", STAGE3_POLL[1], False, f"SPI {STAGE3_POLL[1]:.0f} %"),
            ),
        ),
        (
            "+ DMA burst",
            "measured, -Og",
            (
                ("s1", STAGE3_DMA[0] - STAGE3_DMA[1], False, "processing 24 %"),
                ("s3", STAGE3_DMA[1], False, ""),
            ),
        ),
        (
            "+ -O2",
            "measured",
            (
                ("deep", resampler_o2, False, "res. 10 %"),
                ("s1", O2[0] - O2[1] - resampler_o2, False, "other 14 %"),
                ("s3", O2[1], False, ""),
            ),
        ),
        (
            "+ ESP-DSP",
            "measured, 2026-12-04",
            (
                ("deep", resampler_dsp, False, ""),
                ("s1", O2_DSP[0] - O2_DSP[1] - resampler_dsp, False, "other 15 %"),
                ("s3", O2_DSP[1], False, ""),
            ),
        ),
        (
            "Baseline v2 stage A",
            "measured, code in flash",
            (
                ("s1", STAGE_A[0] - STAGE_A[1], False, "processing 19 %"),
                ("s3", STAGE_A[1], False, ""),
            ),
        ),
        (
            "+ code in PSRAM",
            "measured, 2026-12-11",
            (
                ("s1", STAGE_A_XIP[0] - STAGE_A_XIP[1], False, "processing 16 %"),
                ("s3", STAGE_A_XIP[1], False, ""),
            ),
        ),
        (
            "Full rate over TCP",
            "measured, 2026-12-16",
            (("other", TCP_BUSY, False, "all parts 23 %"),),
        ),
    )
    height = 112 + len(rows) * 62 + 72
    chart = Chart(
        880,
        height,
        "Core 1 time budget",
        "Share of core 1 per 1 s window. Stage 1 and 2 were estimated at about 44 and 49 percent. "
        "Stage 3 measured 57 percent with the polling burst, 30 percent with the DMA burst, "
        "28 percent with -O2 and 23 percent with the ESP-DSP resampler. Baseline v2 stage A "
        "measured 22 percent with the code in flash and 19 percent with the code in PSRAM. Full "
        "rate over TCP measured 23 percent on 2026-12-16.",
    )
    chart.heading(
        "Core 1 time budget at 240 MHz",
        "DMA, -O2 and ESP-DSP took stage 3 from 57 % to 23 %. Code in PSRAM: 19 % with stage A.",
    )
    x = 24
    for cls, label, hatch in (
        ("deep", "Resampler alone", False),
        ("s1", "Processing", False),
        ("s2", "Welch spectrum", False),
        ("s3", "SPI and status reads", True),
        ("s4", "FIFO status reads", True),
    ):
        x = chart.swatch(x, 88, cls, label, hatch=hatch)
    chart.swatch(x, 88, "other", "Hatched: calculated", hatch=True)

    x0, x1, top = 230, 800, 112
    chart.axis(x0, x1, top, top + len(rows) * 62 - 10, 100, (0, 25, 50, 75, 100), " %")
    for index, (name, note, segments) in enumerate(rows):
        y = top + 14 + index * 62
        chart.text(24, y + 13, name, size=14, weight=600)
        chart.text(24, y + 30, note, size=12, cls="ink2")
        end = stacked_row(chart, x0, x1, y, 24, 100, segments)
        total = sum(value for _, value, _, _ in segments)
        chart.text(end + 8, y + 17, f"≈ {total:.0f} %", size=13, weight=600)
    chart.text(
        24,
        height - 34,
        "Stage 1 and 2: SPI calculated, 449 bytes at 5 MHz = 0.72 ms per block, 417 blocks/s. "
        "Stage 3 and A: shell commands status and stats.",
        size=12,
        cls="ink2",
    )
    chart.text(
        24,
        height - 16,
        "The resampler share of the -O2 row comes from the A/B run with the plain loop "
        "(resampler plain) on the same firmware.",
        size=12,
        cls="ink2",
    )
    chart.save("perf-core1-budget.svg")


def latency():
    result = cycle.run()
    pairs = cycle.sample_ages(result)
    ages = [new + (old - new) * (i + 0.5) / 8 for old, new in pairs for i in range(8)]
    median, most, longest = cycle.percentile(ages, 0.5), cycle.percentile(ages, 0.95), max(old for old, _ in pairs)
    wake_level = sum(result["levels_at_wake"]) / len(result["levels_at_wake"])
    wire = RAW_FRAME_BYTES / USB_BYTES_PER_MS
    chart = Chart(
        880,
        512,
        "Age of a sample and room in the sensor FIFO",
        f"Computed with the model of the capture loop. Half of all samples are younger than {median:.1f} ms "
        f"when their block reaches the capture ring, 95 percent younger than {most:.1f} ms, the oldest "
        f"{longest:.0f} ms. A wake finds {wake_level:.0f} FIFO entries on average. The FIFO fills up to "
        f"{result['max_level']} of 512 entries.",
    )
    chart.heading(
        f"Half of the samples reach the capture ring within {median:.1f} ms",
        "Computed from the model of the capture loop (scripts/capture_cycle.py), 60 s at full rate. Not a measured latency.",
    )
    x0, x1, top, bottom, width = 96, 856, 104, 240, 0.5
    bins = [0] * 40
    for age in ages:
        bins[min(39, int(age / width))] += 1
    share = [100 * n / len(ages) for n in bins]
    px = lambda ms: x0 + (x1 - x0) * ms / 20
    y = lambda percent: bottom - (bottom - top) * percent / 11
    for percent in (0, 5, 10):
        chart.line(x0, y(percent), x1, y(percent), "grid")
        chart.text(x0 - 8, y(percent) + 4, f"{percent} %", size=12, cls="ink2", anchor="end")
    for index, value in enumerate(share):
        if value > 0.005:
            chart.rect(px(index * width), y(value), px(width) - x0 - 2, bottom - y(value), "s1")
    for value, label in ((median, f"median {median:.1f} ms"), (most, f"95 % within {most:.1f} ms"), (longest, f"oldest {longest:.0f} ms")):
        chart.line(px(value), top - 12, px(value), bottom, "rule", 1.5)
        chart.text(px(value) + 5, top - 6, label, size=12, weight=600)
    for ms in range(0, 21, 2):
        chart.text(px(ms), bottom + 18, f"{ms}", size=12, cls="ink2", anchor="middle")
    chart.text((x0 + x1) / 2, bottom + 38, "Age of a sample when its block is published, ms (share of samples per 0.5 ms)", size=12, cls="ink2", anchor="middle")
    chart.text(
        24, bottom + 62,
        f"Then up to 1 ms until the next tick of data_stream, and at least {wire:.2f} ms on the USB bus for the {RAW_FRAME_BYTES} bytes of a RAW frame.",
        size=12, cls="ink2",
    )

    top2 = 348
    per_ms = cycle.RATE
    chart.text(24, top2, "How long may the capture task be held up?", size=15, weight=600)
    chart.text(24, top2 + 20, f"The FIFO holds 512 entries = {512 / per_ms:.1f} ms of samples. What is left when the task is late:", size=12, cls="ink2")
    bar_y, left = top2 + 44, 230
    scale = (x1 - left) / (512 / per_ms)
    for row, (name, note, level, cls) in enumerate((
        ("At a wake, on average", f"{wake_level:.0f} entries", wake_level, "s1"),
        ("Highest level, FFT running", f"{result['max_level']} entries", result["max_level"], "s2"),
    )):
        yy = bar_y + row * 46
        used = level / per_ms
        chart.text(24, yy + 11, name, size=13, weight=600)
        chart.text(24, yy + 28, note, size=12, cls="ink2")
        chart.rect(left, yy, x1 - left, 26, "track")
        chart.rect(left, yy, used * scale, 26, cls)
        inside_label(chart, left + 8, yy + 17, f"{used:.1f} ms used", cls)
        chart.text(left + used * scale + 10, yy + 17, f"{512 / per_ms - used:.1f} ms left", size=12, weight=600)
    chart.text(24, 498, "The FFT time is an upper limit, so the second bar is on the safe side.", size=12, cls="ink2")
    chart.save("perf-latency.svg")


def static_ram():
    total_kib = DIRAM_TOTAL / KIB
    rows = (
        ("Stage 2", "d9787b9", DIRAM_STAGE2, 2),
        ("Stage 3", "PSRAM, DMA, -O2, DSP", DIRAM_STAGE3, 3),
        ("2026-12-11", "ring in PSRAM, with Wi-Fi", DIRAM_DEC11, 4),
        ("2026-12-16", "smaller buffers, current", DIRAM_DEC16, 5),
    )
    chart = Chart(
        880,
        518,
        "Static internal RAM",
        f"Static DIRAM: {DIRAM_STAGE2 / KIB:.0f} of {total_kib:.0f} KiB used after stage 2, "
        f"{DIRAM_STAGE3 / KIB:.0f} KiB after stage 3, {DIRAM_DEC11 / KIB:.0f} KiB on 2026-12-11 and "
        f"{DIRAM_DEC16 / KIB:.0f} KiB since 2026-12-16. Spectrum ring, spectrum slot, power sums and Hann "
        "window moved to PSRAM in stage 3, the capture ring on 2026-12-11. On 2026-12-16 the TinyUSB "
        "buffers were halved and the Wi-Fi driver code left the IRAM.",
    )
    chart.heading(
        f"Static internal RAM: {DIRAM_STAGE2 / KIB:.0f} → {DIRAM_DEC16 / KIB:.0f} of "
        f"{total_kib:.0f} KiB",
        "Five buffers moved to PSRAM. Since 2026-12-16 the Wi-Fi code runs from there too.",
    )
    x0, x1 = 230, 856
    for index, (name, note, used, column) in enumerate(rows):
        y = 92 + index * 58
        buffers = [b for b in BUFFERS if b[column]]
        other = (used - sum(b[column] for b in buffers)) / KIB
        segments = [(b[1], b[column] / KIB, False, "") for b in buffers]
        segments.append(("other", other, False, ""))
        chart.text(24, y + 15, name, size=14, weight=600)
        chart.text(24, y + 32, note, size=12, cls="ink2")
        stacked_row(chart, x0, x1, y, 30, total_kib, segments)
        free = (DIRAM_TOTAL - used) / KIB
        chart.text(x1, y + 48, f"{used / KIB:.0f} KiB used · {free:.0f} KiB free", size=12,
                   weight=600, anchor="end")

    legend_y = 354
    chart.text(24, legend_y - 22, "Buffer", size=12, cls="ink2")
    for offset in (0, 430):
        chart.text(24 + offset + 300, legend_y - 22, "Stage 2", size=12, cls="ink2", anchor="end")
        chart.text(24 + offset + 390, legend_y - 22, "Now", size=12, cls="ink2", anchor="end")
    for index, (label, cls, stage2, _, _, now) in enumerate(BUFFERS):
        column, row = divmod(index, 4)
        lx = 24 + column * 430
        ly = legend_y + row * 26
        chart.rect(lx, ly - 11, 12, 12, cls)
        chart.text(lx + 20, ly, label, size=13)
        chart.text(lx + 300, ly, f"{stage2 / KIB:.1f} KiB" if stage2 else "–", size=13, weight=600,
                   anchor="end")
        chart.text(lx + 390, ly, f"{now / KIB:.1f} KiB" if now else "PSRAM", size=13,
                   weight=600 if now else 400, cls="ink" if now else "ink2", anchor="end")
    chart.text(
        24,
        478,
        "Other (grey): code in IRAM, driver data, stacks and small buffers. "
        "PSRAM also holds the learned set and event raw ring.",
        size=12,
        cls="ink2",
    )
    chart.text(
        24,
        498,
        "Source: build/esp32s3_iis3dwb.map of the builds named on the left, read with esp_idf_size and nm. "
        "1 KiB = 1024 bytes.",
        size=12,
        cls="ink2",
    )
    chart.save("perf-static-ram.svg")


def heap_vs_wifi():
    planned = sum(kib for _, kib, _, _ in PLANNED_RAM)
    psram_forecast = HEAP_STAGE2[0] + PSRAM_FORECAST_KIB + HANN_FORECAST_KIB
    rows = (
        ("Stage 1", "measured", HEAP_STAGE1[0], HEAP_STAGE1[1], False),
        ("Stage 2", "measured", HEAP_STAGE2[0], HEAP_STAGE2[1], False),
        ("Stage 2 + PSRAM", "forecast in stage 2", psram_forecast, None, True),
        ("Stage 3 with PSRAM", "measured", HEAP_STAGE3[0], HEAP_STAGE3[1], False),
        ("DMA, -O2, ESP-DSP", "measured, 2026-12-04", HEAP_NOW[0], HEAP_NOW[1], False),
        ("Stage A", "measured, while recording", HEAP_STAGE_A[0], HEAP_STAGE_A[1], False),
        ("+ PSRAM code, NVS", "measured, while recording", HEAP_XIP[0], HEAP_XIP[1], False),
        ("+ Wi-Fi code", "measured, after recording", HEAP_WIFI_CODE[0], HEAP_WIFI_CODE[1],
         False),
        ("Ring in PSRAM", "measured, 2026-12-11", HEAP_RING_PSRAM[0], HEAP_RING_PSRAM[1],
         False),
        ("Wi-Fi on, TCP stream", "measured, 2026-12-11", HEAP_WIFI_TCP[0], HEAP_WIFI_TCP[1],
         False),
        ("Now: small buffers", "Wi-Fi on, TCP, 2026-12-16", HEAP_WIFI_SMALL[0],
         HEAP_WIFI_SMALL[1], False),
        ("Planned RAM steps", "projection, Wi-Fi on", HEAP_WIFI_SMALL[0] + planned, None, True),
    )
    height = 124 + len(rows) * 50 + 70
    chart = Chart(
        880,
        height,
        "Free heap and Wi-Fi demand",
        f"Free heap fell from {HEAP_STAGE1[0]} to {HEAP_STAGE2[0]} KiB in stage 2. The forecast "
        f"for PSRAM was about {psram_forecast:.0f} KiB, stage 3 measured {HEAP_STAGE3[0]} KiB. "
        f"After DMA, -O2 and ESP-DSP {HEAP_NOW[0]} KiB were free, with baseline v2 stage A, "
        f"code in PSRAM and the NVS store {HEAP_XIP[0]} KiB while recording. The Wi-Fi code "
        f"lowered it to {HEAP_WIFI_CODE[0]} KiB, the capture ring in PSRAM raised it to "
        f"{HEAP_RING_PSRAM[0]} KiB. With Wi-Fi connected and the full stream over TCP "
        f"{HEAP_WIFI_TCP[0]} KiB stayed free, largest block {HEAP_WIFI_TCP[1]} KiB. Smaller Wi-Fi "
        f"and TinyUSB buffers raised that to {HEAP_WIFI_SMALL[0]} KiB, largest block "
        f"{HEAP_WIFI_SMALL[1]} KiB. The default "
        f"Wi-Fi buffers were estimated at about {WIFI_PEAK_KIB:.0f} KiB, the station measured "
        f"about {WIFI_STATION_KIB} KiB.",
    )
    chart.heading(
        "Free internal heap against the Wi-Fi demand",
        f"With Wi-Fi connected and TCP streaming, {HEAP_WIFI_SMALL[0]} KiB stay free, up from "
        f"{HEAP_WIFI_TCP[0]} KiB.",
    )
    x = 24
    x = chart.swatch(x, 88, "s1", "Free heap")
    x = chart.swatch(x, 88, "deep", "Largest free block")
    chart.swatch(x, 88, "s1", "Hatched: forecast or projection", hatch=True)

    x0, x1, top, maximum = 230, 700, 124, 300
    bottom = top + len(rows) * 50
    chart.axis(x0, x1, top, bottom, maximum, (0, 50, 100, 150, 200, 250, 300), "")
    chart.text((x0 + x1) / 2, bottom + 38, "Internal heap in KiB", size=12, cls="ink2",
               anchor="middle")
    scale = (x1 - x0) / maximum
    wifi_x = x0 + WIFI_PEAK_KIB * scale
    chart.line(wifi_x, top - 6, wifi_x, bottom, "rule", 2)
    chart.text(
        wifi_x + 6,
        top - 4,
        f"Wi-Fi driver peak ≈ {WIFI_PEAK_KIB:.0f} KiB (estimate)",
        size=13,
        weight=600,
        halo=True,
    )
    for index, (name, note, free, largest, projected) in enumerate(rows):
        y = top + 12 + index * 50
        chart.text(24, y + 12, name, size=14, weight=600)
        chart.text(24, y + 29, note, size=12, cls="ink2")
        chart.rect(x0, y, free * scale - 2, 26, "s1", hatch=projected, rounded_end=True)
        if largest:
            chart.rect(x0, y + 9, largest * scale - 2, 8, "deep", rounded_end=True)
        label = f"{free:.0f} KiB" + (f" · largest {largest} KiB" if largest else "")
        chart.text(x0 + free * scale + 8, y + 18, label, size=13, weight=600, halo=True)
    chart.text(
        24,
        height - 14,
        "Estimate: 10 static RX + 32 dynamic RX + 32 dynamic TX buffers of 1600 bytes (IDF "
        "defaults). Planned: real FFT.",
        size=12,
        cls="ink2",
    )
    chart.save("perf-heap-vs-wifi.svg")


def paired_panel(chart, left, top, title, rows, maximum, ticks):
    """Forecast (thin hatched bar) above the measured value (thick bar) for each row."""
    x0, x1 = left + 180, left + 380
    chart.text(left, top - 16, title, size=14, weight=600)
    chart.axis(x0, x1, top, top + len(rows) * 52, maximum, ticks, "")
    scale = (x1 - x0) / maximum
    for index, (label, forecast, actual, shown) in enumerate(rows):
        y = top + 10 + index * 52
        chart.text(left, y + 18, label, size=13)
        if forecast is None:
            chart.text(x0 + 6, y + 8, "no figure given", size=11, cls="ink2")
        elif forecast > 0:
            chart.rect(x0, y, forecast * scale - 2, 9, "other", hatch=True, rounded_end=True)
            chart.text(x0 + forecast * scale + 6, y + 9, f"{forecast:.0f}", size=11, cls="ink2")
        else:
            chart.text(x0 + 6, y + 8, "not expected", size=11, cls="ink2")
        if actual > 0:
            chart.rect(x0, y + 13, actual * scale - 2, 16, "s1", rounded_end=True)
            chart.text(x0 + actual * scale + 6, y + 26, shown, size=12, weight=600)
        else:
            chart.rect(x0 - 2 + actual * scale, y + 13, -actual * scale, 16, "s2")
            chart.text(x0 + 6, y + 26, shown, size=12, weight=600)


def forecast_vs_actual():
    chart = Chart(
        880,
        430,
        "Forecast and measured effect of the optimisations",
        "Core 1 points freed: DMA SPI forecast 30, measured 27.9. 10 MHz forecast 15, measured "
        "15.3. -O2 measured 1.3 and ESP-DSP 5.7, both without a forecast figure. Free heap with "
        "PSRAM: forecast about 163 KiB more, measured 101 KiB more. The aligned ESP-DSP taps cost "
        "6.6 KiB. Capture ring to PSRAM: forecast 48 KiB, measured 48 KiB more.",
    )
    chart.heading(
        "Forecast against measurement",
        "Thin hatched bar: forecast before the change. Thick bar: measured on the board.",
    )
    x = chart.swatch(24, 88, "other", "Forecast", hatch=True)
    x = chart.swatch(x, 88, "s1", "Measured")
    chart.swatch(x, 88, "s2", "Cost")
    paired_panel(chart, 24, 142, "Core 1 time freed (% points)", CPU_FORECAST_VS_ACTUAL, 40,
                 (0, 10, 20, 30, 40))
    paired_panel(chart, 454, 142, "Internal heap freed (KiB)", RAM_FORECAST_VS_ACTUAL, 180,
                 (0, 60, 120, 180))
    chart.text(
        24,
        394,
        "PSRAM forecast: four buffers (147 KiB) plus the Hann window. Stage 3 kept the capture "
        "ring internal and added",
        size=12,
        cls="ink2",
    )
    chart.text(
        24,
        412,
        "its own internal data. -O2 is small because the hot loops wait on memory: "
        "resampler taps in flash, spectrum and monitor in PSRAM.",
        size=12,
        cls="ink2",
    )
    chart.save("perf-forecast-vs-actual.svg")


def gains():
    parts = (  # (label, % of core 1, class)
        ("SPI and status reads", O2_DSP[1], "s3"),
        ("Spectrum", O2_DSP_SPLIT_MS["spectrum"] / 10, "s2"),
        ("Monitor", O2_DSP_SPLIT_MS["monitor"] / 10, "s4"),
        ("Resampler", O2_DSP_SPLIT_MS["resampler"] / 10, "deep"),
        ("Statistics", O2_DSP_SPLIT_MS["statistics"] / 10, "s6"),
        (
            "Per-block rest",
            O2_DSP[0] - O2_DSP[1] - sum(O2_DSP_SPLIT_MS.values()) / 10,
            "other",
        ),
    )
    chart = Chart(
        880,
        400,
        "Planned optimisations and where core 1 spends its time",
        "Planned internal RAM gain: half-size real FFT about 24 KiB. The capture ring moved to "
        "PSRAM on 2026-12-11, the TinyUSB buffers shrank on 2026-12-16. Core 1 at 23 percent: SPI 4.5, spectrum 5.8, "
        "monitor 2.5, resampler 3.9, statistics 1.1 percent and per-block rest.",
    )
    chart.heading(
        "What is left to optimise",
        "RAM: projection for the planned step. CPU: measured split of the 23 % of 2026-12-04, the last split on record.",
    )
    x = chart.swatch(24, 88, "s7", "Small change")
    chart.swatch(x, 88, "s5", "Medium change")

    # Left: planned RAM gains.
    left, top = 24, 142
    x0, x1 = left + 180, left + 380
    maximum = 60
    chart.text(left, top - 16, "Internal RAM freed (KiB, projected)", size=14, weight=600)
    chart.axis(x0, x1, top, top + len(PLANNED_RAM) * 44, maximum, (0, 20, 40, 60), "")
    scale = (x1 - x0) / maximum
    for index, (label, kib, cls, shown) in enumerate(PLANNED_RAM):
        y = top + 10 + index * 44
        chart.text(left, y + 14, label, size=13)
        chart.rect(x0, y, kib * scale - 2, 20, cls, hatch=True, rounded_end=True)
        chart.text(x0 + kib * scale + 6, y + 14, shown, size=12, weight=600)

    # Right: measured split of core 1.
    left = 454
    x0, x1 = left + 180, left + 380
    maximum = 8
    chart.text(left, top - 16, "Core 1 on 2026-12-04 (% of 1 s, measured)", size=14, weight=600)
    chart.axis(x0, x1, top, top + len(parts) * 30, maximum, (0, 2, 4, 6, 8), "")
    scale = (x1 - x0) / maximum
    for index, (label, value, cls) in enumerate(parts):
        y = top + 8 + index * 30
        chart.text(left, y + 13, label, size=13)
        chart.rect(x0, y, value * scale - 2, 18, cls, rounded_end=True)
        chart.text(x0 + value * scale + 6, y + 13, f"{value:.1f}", size=12, weight=600)
    chart.text(
        24,
        362,
        "Real FFT: half the work buffer and twiddle table. Per-block rest: unpacking, ring "
        "bookkeeping and the split counters themselves.",
        size=12,
        cls="ink2",
    )
    chart.text(
        24,
        380,
        "The spectrum is the largest processing part. A real FFT would also roughly halve "
        "the FFT share of it (projection: about 1 point).",
        size=12,
        cls="ink2",
    )
    chart.save("perf-gains.svg")


def catalogue():
    chart = Chart(
        880,
        470,
        "Open optimisations by effort and benefit",
        "Matrix of the open optimisations. Small effort, high benefit: larger capture ring. "
        "Large effort, high benefit: recover from a FIFO overrun. Small effort, medium benefit: "
        "measuring the band task. The page optimierungen.md explains each one.",
    )
    chart.heading(
        "Open optimisations: effort against benefit",
        "Benefit for a field node on Wi-Fi. Colour: what the step frees or improves.",
    )
    x = chart.swatch(24, 88, "s7", "Internal RAM")
    x = chart.swatch(x, 88, "s2", "Latency and CPU")
    x = chart.swatch(x, 88, "s3", "Bandwidth")
    chart.swatch(x, 88, "s6", "Robustness")
    left, top, cell_w, cell_h = 150, 112, 240, 100
    efforts = ("Small change", "Medium change", "Large change")
    benefits = ("High benefit", "Medium benefit", "Low benefit")
    for column, label in enumerate(efforts):
        chart.text(left + column * cell_w + cell_w / 2, top + 3 * cell_h + 22, label, size=13,
                   weight=600, anchor="middle")
    for row, label in enumerate(benefits):
        chart.text(left - 12, top + row * cell_h + cell_h / 2 + 4, label, size=13, weight=600,
                   anchor="end")
    for column in range(3):
        for row in range(3):
            cls = "track" if (column + (2 - row)) % 2 == 0 else "bg"
            chart.rect(left + column * cell_w + 1, top + row * cell_h + 1, cell_w - 2,
                       cell_h - 2, cls)
    filled = {}
    for label, effort, benefit, cls, done in CATALOGUE:
        if done:
            continue
        slot = filled.get((effort, benefit), 0)
        filled[(effort, benefit)] = slot + 1
        x = left + effort * cell_w + 14
        y = top + (2 - benefit) * cell_h + 26 + slot * 26
        chart.add(f'<circle class="{cls}" cx="{x + 6:.1f}" cy="{y - 4:.1f}" r="6"/>')
        chart.text(x + 18, y, label, size=13)
    chart.text(24, top + 3 * cell_h + 52, "Projections, not measurements. Done: DMA SPI, PSRAM "
               "buffers, -O2, ESP-DSP, 8 MB flash, code in PSRAM, hybrid learned set, small buffers.",
               size=12, cls="ink2")
    chart.save("opt-catalogue.svg")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args()
    ASSETS.mkdir(parents=True, exist_ok=True)
    core_budget()
    latency()
    static_ram()
    heap_vs_wifi()
    forecast_vs_actual()
    gains()
    catalogue()
    print(f"Wrote 7 charts to {ASSETS}")


if __name__ == "__main__":
    main()
