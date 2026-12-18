"""PC timing probe for the interval energy study. See bench.md."""

import platform
import re
import sys
import unittest
from pathlib import Path
from time import perf_counter_ns

import numpy as np
import scipy
from scipy import fft, signal

HANN = np.hanning(4097)[:-1].astype(np.float32)


def resample(samples, taps):
    """Three seconds of XYZ. Start with zero history and stop before the tail."""
    history = np.pad(samples, ((0, 0), (134, 0)))
    windows = np.lib.stride_tricks.sliding_window_view(history, 135, axis=-1)
    dtype = np.int64 if taps.dtype == np.int16 else taps.dtype
    result = np.empty((3, 30000), dtype=dtype)
    for offset in range(3):
        first, phase = divmod(8 * offset, 3)
        kernel = taps[phase::3][::-1].copy()
        result[:, offset::3] = np.einsum(
            "ijk,k->ij", windows[:, first::8], kernel, dtype=dtype
        )
    return result


def welch(samples, real):
    """Return one-sided amplitude per second, axis and bin."""
    windows = np.lib.stride_tricks.sliding_window_view(samples, 4096, axis=-1)
    frames = windows[:, ::2048] * HANN
    if real:
        bins = fft.rfft(frames, workers=1)
    else:
        bins = fft.fft(frames.astype(np.complex64), workers=1)[..., :2049]
    power = bins.real ** 2 + bins.imag ** 2
    # 13 complete segments per axis. The first 3 end before 1 s, the next 5 before 2 s.
    average = np.stack([block.mean(axis=1) for block in np.split(power, [3, 8], axis=1)])
    amplitude = np.sqrt(average) / HANN.sum()
    amplitude[..., 1:-1] *= 2
    return amplitude


class KernelChecks(unittest.TestCase):
    def test_all_phases_and_widening(self):
        # Maximum counts expose accidental 16- or 32-bit accumulation.
        x = np.full((3, 80000), 32767, np.int16)
        x[1, 200:] = -32768
        x[2, ::3] = 0
        h = np.arange(405, dtype=np.int16) + 30000
        expected = signal.upfirdn(h.astype(float), x, up=3, down=8)[:, :30000]
        np.testing.assert_array_equal(resample(x, h), expected)
        np.testing.assert_allclose(resample(x.astype(np.float32), h.astype(np.float32)),
                                   expected, rtol=2e-6, atol=10000)

    def test_amplitudes_and_edges(self):
        t = np.arange(30000)
        data = np.array([np.ones_like(t), 2 * np.cos(2 * np.pi * t / 16),
                         3 * (-1.) ** t], np.float32)
        for real in (False, True):
            spectrum = welch(data, real)
            self.assertEqual(spectrum.shape, (3, 3, 2049))
            np.testing.assert_allclose(spectrum[:, 0, 0], 1, atol=1e-6)
            np.testing.assert_allclose(spectrum[:, 1, 256], 2, atol=1e-6)
            np.testing.assert_allclose(spectrum[:, 2, -1], 3, atol=1e-6)

    def test_cross_boundary_segment_is_counted_by_end(self):
        # Sample 9000 belongs to two Hann windows, ending at 10240 and 12288.
        x = np.zeros((3, 30000), np.float32)
        x[0, 9000] = 1
        weights = np.sin(np.pi * np.array([2856, 808]) / 4096) ** 2
        expected = np.sqrt(np.sum(weights ** 2) / 5) / 2048
        values = welch(x, True)
        np.testing.assert_allclose(values[:, 0, 0], [0, expected, 0], rtol=1e-6)


def benchmark():
    path = Path(__file__).resolve().parents[3] / "main/resampler_taps.hpp"
    values = re.findall(r"([-+.\deE]+)f\b", path.read_text(encoding="utf-8"))
    taps = np.asarray(values, np.float32)
    if taps.shape != (405,) or np.max(np.abs(taps)) >= 1:
        raise ValueError("Check firmware filter length and Q15 range")
    quantized = np.rint(taps * 32768).astype(np.int16)
    counts = np.random.default_rng(42).integers(-8192, 8192, (3, 80000), dtype=np.int16)
    floats = counts.astype(np.float32)
    reference = signal.upfirdn(taps.astype(float), counts, up=3, down=8)[:, :30000]
    samples = resample(floats, taps)
    fixed = resample(counts, quantized) / 32768
    print("Python", platform.python_version(), "NumPy", np.__version__, "SciPy", scipy.__version__)
    for label, output in [("float32", samples), ("Q15", fixed)]:
        error = output - reference
        print(f"{label} RMS {np.sqrt(np.mean(error**2)):.6f}, "
              f"max {np.max(np.abs(error)):.6f} counts")
    print("Worst Q15 accumulator bound", 32768 * max(
        np.abs(quantized[p::3].astype(np.int64)).sum() for p in range(3)))
    real = welch(samples, True)
    full = welch(samples, False)
    np.testing.assert_allclose(real, full, rtol=1e-5, atol=1e-4)
    print(f"Max amplitude difference {np.max(np.abs(real - full)):.6f} counts")
    cases = {
        "float32 FIR": lambda: resample(floats, taps),
        "Q15 FIR": lambda: resample(counts, quantized),
        "complex FFT Welch": lambda: welch(samples, False),
        "real FFT Welch": lambda: welch(samples, True),
    }
    results = {name: [] for name in cases}
    for iteration in range(36):
        for name, run in cases.items():
            start = perf_counter_ns()
            run()
            elapsed = perf_counter_ns() - start
            if iteration >= 5:
                results[name].append(elapsed / 3e6)
    for name, timings in results.items():
        median, p90 = np.percentile(timings, [50, 90])
        print(f"{name:18} median {median:.3f}, p90 {p90:.3f} ms per signal second")


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        unittest.main(argv=[sys.argv[0]])
    else:
        benchmark()
