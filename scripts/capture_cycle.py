"""Model of the capture loop in main/xyz_capture.cpp: when it reads the sensor FIFO and what each step takes.

Computed, not recorded. The loop and its constants come from the firmware, the durations from the measurements named below.
site/theme/widgets/capture-cycle.js holds the same model for the interactive figure, site/widget-tests/capture-cycle.mjs
compares both. Times are in ms.

    python scripts/capture_cycle.py      # print the key figures of the model beside the measured ones
"""

import math
import re
from pathlib import Path

MAIN = Path(__file__).resolve().parents[1] / "main"


def constant(file, pattern):
    match = re.search(pattern, (MAIN / file).read_text(encoding="utf-8"))
    if not match:
        raise SystemExit(f"{file}: {pattern} not found")
    return int(match[1].replace("'", ""))


# --- Firmware --------------------------------------------------------------------------------
SAMPLES = constant("xyz_capture.hpp", r"samples_per_block = (\d+)")
ENTRY_BYTES = constant("iis3dwb.hpp", r"fifo_entry_bytes = (\d+)")
FIFO_ENTRIES = constant("xyz_capture.cpp", r"FIFO_CAPACITY = (\d+)")
POLL_MS = constant("xyz_capture.cpp", r"FIFO_POLL_TICKS = pdMS_TO_TICKS\((\d+)\)")
CLOCK_MHZ = constant("iis3dwb.hpp", r"default_clock_hz = ([\d']+)") / 1e6
FFT_SIZE = constant("processing.hpp", r"fft_size = (\d+)")
FFT_HOP = FFT_SIZE // 2
OUTPUTS_PER_BLOCK = SAMPLES * 3 // 8

# --- Measured --------------------------------------------------------------------------------
# One-hour run 173 of 2026-12-09 (docs/diagnostics/spi-fifo-debugging.md, section 16.6).
RATE = 96_335_808 / 3600.18 / 1e3  # samples per ms, the real rate of this sensor
MEASURED = {"wakes_per_s": 136, "blocks_per_wake": 3.1}
CORE1_BUSY, CORE1_SPI = 22.5, 3.0  # percent of core 1
SPI_PER_BLOCK = 0.072  # CPU time in SPI driver calls
# Shell command `stats` on 2026-12-04, ms of processing per 1 s window (docs/firmware/ressourcen-und-optimierung.md).
DSP, SPECTRUM = 156.7, 58.3

# --- Derived ---------------------------------------------------------------------------------
BLOCKS_PER_S = RATE * 1e3 / SAMPLES
# A block costs one call that starts the burst and 1 + 1 / 3.1 status reads.
SPI_CALL = SPI_PER_BLOCK / (2 + 1 / MEASURED["blocks_per_wake"])
PROCESS = (DSP - SPECTRUM) / BLOCKS_PER_S  # resampler, statistics, monitor
UNPACK = (CORE1_BUSY - CORE1_SPI - DSP / 10) * 10 / BLOCKS_PER_S  # tag check, copy, bookkeeping
# One axis of a Welch segment. Upper limit: the whole spectrum time shared by the transforms of a second.
FFT = SPECTRUM / (10_000 / FFT_HOP * 3)
# A wait of 4 ticks should end after 3 to 4 ms. The measured 136 wakes per second need 4 to 5 ms, see main().
WAIT_TICKS = POLL_MS + 1


def burst_ms(clock_mhz):
    return (1 + SAMPLES * ENTRY_BYTES) * 8 / clock_mhz / 1e3


def run(*, clock=CLOCK_MHZ, dma=True, fft=True, stall=0.0, stall_at=None, end=60_000.0, wait=WAIT_TICKS,
        window=None):
    """Run the loop until `end`. Returns totals and, for `window` = (from, to), what happened in it."""
    burst = burst_ms(clock)
    t, read, outputs, next_segment, axes = 0.0, 0, 0, FFT_SIZE, 0
    pending, woke, stalled = False, True, False
    out = {"wakes": 0, "blocks": 0, "waits": 0.0, "max_level": 0, "overrun": None, "steps": [],
           "level": [(0.0, 0.0)], "ages": [], "levels_at_wake": []}

    def step(kind, a, b):
        if window and b > window[0] and a < window[1]:
            out["steps"].append((kind, a, b))

    def level(at):
        return at * RATE - read

    def mark(at):
        if window and window[0] - 20 < at < window[1] + 20:
            out["level"].append((at, level(at)))

    def process():
        nonlocal t, outputs, next_segment, axes, stalled
        step("process", t, t + UNPACK + PROCESS)
        t += UNPACK + PROCESS
        outputs += OUTPUTS_PER_BLOCK
        if fft and outputs >= next_segment:
            next_segment += FFT_HOP
            axes = 3
        if axes:
            step("fft", t, t + FFT)
            t += FFT
            axes -= 1
        if stall and not stalled and stall_at is not None and t >= stall_at:
            stalled = True
            step("stall", t, t + stall)
            t += stall
        step("publish", t, t)
        out["ages"].append(t)

    while t < end:
        step("spi", t, t + SPI_CALL)
        t += SPI_CALL
        entries = int(level(t))
        out["max_level"] = max(out["max_level"], entries)
        if entries > FIFO_ENTRIES:
            out["overrun"] = t
            break
        if entries < SAMPLES:
            if pending:
                process()
                pending = False
            wake = math.floor(t) + wait
            step("wait", t, wake)
            out["waits"] += wake - t
            t = wake
            woke = True
            out["levels_at_wake"].append(level(t))
            continue
        step("spi", t, t + SPI_CALL)
        t += SPI_CALL
        start = t
        mark(start)
        step("burst", start, start + burst)
        if pending and dma:
            process()
        if t < start + burst:
            step("wait" if dma else "spi", t, start + burst)
            if dma:
                out["waits"] += start + burst - t
            t = start + burst
        read += SAMPLES
        if window and window[0] - 20 < t < window[1] + 20:
            out["level"].append((start + burst, (start + burst) * RATE - read))
        pending = True
        out["blocks"] += 1
        if woke:
            out["wakes"] += 1
            woke = False
        if not dma:
            process()
            pending = False
    seconds = t / 1e3
    out.update(seconds=seconds, wakes_per_s=out["wakes"] / seconds, blocks_per_wake=out["blocks"] / max(1, out["wakes"]),
               busy=100 * (1 - out["waits"] / t))
    return out


def worst_spectrum(end=1000):
    """Start and end of the three FFTs with the highest FIFO level. The first second holds the worst case of a minute."""
    r = run(end=end, window=(0, end))
    ffts = [s for s in r["steps"] if s[0] == "fft"]
    segments = [(ffts[i][1], ffts[i + 2][2]) for i in range(0, len(ffts) - 2, 3)]
    return max(segments, key=lambda s: max(n for t, n in r["level"] if s[0] <= t <= s[1] + 1))


def smallest_stop(at, **options):
    """Shortest extra delay from `at` on that overruns the FIFO, in steps of 0.1 ms."""
    return next(i / 10 for i in range(1, 300) if run(stall=i / 10, stall_at=at, end=at + 80, **options)["overrun"])


def sample_ages(result):
    """Age of the samples when their block is published: list of (oldest, newest) per block, in ms."""
    return [(done - i * SAMPLES / RATE, done - (i + 1) * SAMPLES / RATE) for i, done in enumerate(result["ages"])]


def percentile(values, share):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(share * len(ordered)))]


def main():
    for wait in (POLL_MS, WAIT_TICKS):
        r = run(wait=wait)
        print(f"wait of {wait - 1} to {wait} ms: {r['wakes_per_s']:.0f} wakes/s, {r['blocks_per_wake']:.2f} blocks per wake, "
              f"level at a wake {sum(r['levels_at_wake']) / len(r['levels_at_wake']):.0f}, highest level "
              f"{r['max_level']}, core 1 busy {r['busy']:.1f} %")
    print("measured:", MEASURED, f"core 1 busy {CORE1_BUSY} %")
    r = run()
    pairs = sample_ages(r)
    oldest, middle = [a for a, _ in pairs], [(a + b) / 2 for a, b in pairs]
    print("age at publication, all samples: median %.1f, 95 %% %.1f, longest %.1f ms" % (
        percentile(middle, .5), percentile(middle, .95), max(oldest)))
    print(f"SPI call {SPI_CALL * 1e3:.0f} us, unpack {UNPACK * 1e3:.0f} us, process {PROCESS * 1e3:.0f} us, FFT axis {FFT:.2f} ms, "
          f"burst {burst_ms(CLOCK_MHZ):.3f} ms")
    for clock in (1, 2.5, 5, 10):
        for dma in (True, False):
            r = run(clock=clock, dma=dma)
            print(clock, dma, f"{r['busy']:.1f} % busy, max {r['max_level']}, overrun {r['overrun']}")
    first, last = worst_spectrum()
    print(f"shortest fatal delay: after the FFTs {smallest_stop(last - .01)} ms, before them {smallest_stop(first - 6)} ms, "
          f"monitoring {smallest_stop(last - .01, fft=False)} ms")
    r = run(fft=False)
    print("monitoring", r["wakes_per_s"], r["max_level"], r["busy"])


if __name__ == "__main__":
    main()
