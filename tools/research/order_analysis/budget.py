"""ESP32-S3 time and memory estimate for one axis, scaled from board measurements.

Measured inputs are from docs/firmware/ressourcen-und-optimierung.md, section 2
(2026-12-04, -O2, ESP-DSP, three axes, per 1 s window). Everything marked
"assumed" has not been measured on the board.

The estimate is for a streaming implementation: causal filters block by
block, so only the envelope and the low-passed raw signal at SLOW_HZ are kept
for the window. The Python prototype filters forward and backward over the
whole window at 10 kHz instead; one such buffer is the whole_window_kib column
and is not part of work_kib. The prototype's FFT has points_per_rev *
revolutions points (prototype_points); the estimate spreads the next power of
two over the same revolutions. The two real spectra could share one complex
FFT, which would halve fft_ms. Writes budget.csv:

    python budget.py
"""
import csv
import math
from pathlib import Path

RESAMPLER_MS = 39.1         # measured: 3 axes, 10,000 outputs each, 135 taps per output
WELCH_MS = 58.3             # measured: 3 axes, 4096-point complex FFT every 2048 samples
TAP_NS = RESAMPLER_MS*1e6/(3*10_000*135)
FFT_NS = WELCH_MS*1e6/(3*10_000/2048*4096*12)   # per point and stage, with window and sums
ENVELOPE_MS = 55            # assumed: upper D4 estimate per second (feature/xyz-setup, unmeasured)
DECIMATOR_TAPS = 64         # assumed: FIR low-pass before the 2.5 kHz raw path
POINT_NS = 200              # assumed: one linear interpolation in PSRAM
PSRAM_FACTOR = 2            # assumed: FFT in PSRAM against the measured FFT in internal RAM
POINTS_PER_REV = 64         # smallest grid that test_fewer_points_per_revolution accepts
RAW_BYTES = 26_667*6        # capture: three int16 axes at the sensor rate
SLOW_HZ = 2500              # assumed: rate of the stored envelope and raw signal
ORDERS = 12                 # scored range; covers twice the ball spin order of the default geometry
MARGIN = 2.2                # sample rate over the highest kept frequency


def max_rpm(rate_hz=None, passband_hz=None):
    """Highest speed whose ORDERS still pass an envelope path."""
    return 60*(passband_hz if passband_hz else rate_hz/MARGIN)/ORDERS


def estimate(rpm, seconds, ppr):
    revolutions = math.floor(rpm/60*seconds)
    points = 2**math.ceil(math.log2(POINTS_PER_REV*revolutions))
    resample = RESAMPLER_MS/3*seconds
    envelope = ENVELOPE_MS*seconds
    decimate = SLOW_HZ*seconds*DECIMATOR_TAPS*TAP_NS/1e6
    angle = 2*points*POINT_NS/1e6
    fft = 2*points*math.log2(points)*FFT_NS*PSRAM_FACTOR/1e6
    work = 2*SLOW_HZ*4*seconds + 8*points + 4*points + 4*rpm/60*ppr*seconds
    return [rpm, seconds, ppr, revolutions, POINTS_PER_REV*revolutions, points,
            round(MARGIN*ORDERS*rpm/60), round(4*10_000*seconds/1024),
            round(resample), round(envelope),
            round(decimate, 1), round(angle, 1), round(fft),
            round(resample+envelope+decimate+angle+fft),
            round(RAW_BYTES*seconds/1024), round(work/1024)]


def tacholess(seconds):
    """Extra work of tacholess.tracked: 128-tap decimator to 500 Hz (assumed),
    then a forward and an inverse FFT for the analytic signal."""
    points = 2**math.ceil(math.log2(500*seconds))
    time = 500*seconds*128*TAP_NS/1e6 + 2*points*math.log2(points)*FFT_NS/1e6
    return points, time, 8*points/1024


if __name__ == "__main__":
    points, time, kib = tacholess(10.6496)
    print(f"tacholess phase, 10.65 s: {points}-point FFT twice, {time:.0f} ms, {kib:.0f} KiB")
    print(f"highest speed for {ORDERS} orders: {max_rpm(passband_hz=400):.0f} rpm with the D4 envelope "
          f"(400 Hz low-pass, 1 kHz output), {max_rpm(rate_hz=SLOW_HZ):.0f} rpm at {SLOW_HZ} Hz, "
          f"{max_rpm(passband_hz=1800):.0f} rpm in the prototype (1.8 kHz)")
    print(f"pulse times, 10.65 s at 1500 rpm and 12 pulses: {4*25*12*10.6496/1024:.1f} KiB")
    print(f"per tap {TAP_NS:.2f} ns, per FFT point and stage {FFT_NS:.1f} ns, "
          f"4096-point FFT {4096*12*FFT_NS/1e6:.2f} ms")
    with open(Path(__file__).parent/"budget.csv", "w", newline="", encoding="utf-8") as out:
        w = csv.writer(out, lineterminator="\n")
        w.writerow("rpm seconds ppr revolutions prototype_points fft_points needed_rate_hz "
                   "whole_window_kib resample_ms envelope_ms decimate_ms "
                   "angle_ms fft_ms total_ms raw_xyz_kib work_kib".split())
        for case in ((120, 10.6496, 12), (1500, 5, 12), (1500, 10.6496, 12), (3000, 10.6496, 12),
                     (3000, 10.6496, 60), (1500, 30, 12)):
            w.writerow(estimate(*case))
