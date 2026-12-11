import unittest

try:
    import numpy as np
    from scripts import window_stats
except ImportError:  # numpy lives in the project .venv
    np = None


@unittest.skipIf(np is None, "numpy not installed")
class WindowStatsTest(unittest.TestCase):
    def test_gain_doubles_with_every_range(self):
        gains = [window_stats.m_s2_per_count(g) for g in window_stats.RANGES_G]
        self.assertEqual(gains[0], window_stats.M_S2_PER_COUNT)
        self.assertEqual(gains, [gains[0] * factor for factor in (1, 2, 4, 8)])
        with self.assertRaises(ValueError):
            window_stats.m_s2_per_count(6)

    def test_header_matches_the_design(self):
        np.testing.assert_array_equal(window_stats.header_taps(), window_stats.design_taps())

    def test_filter_meets_its_specification(self):
        report = window_stats.filter_report(window_stats.design_taps())
        self.assertLess(report["passband_ripple_db"], 0.01)
        self.assertGreaterEqual(report["stopband_attenuation_db"], 80.0)

    def test_vectorised_resampler_matches_the_firmware_loop(self):
        # Mirrors processing.cpp: primed doubled ring, reversed phases, newest = 8n / 3.
        taps = window_stats.design_taps().astype(np.float64)
        per_phase = len(taps) // 3
        rng = np.random.default_rng(1)
        x = rng.integers(-2000, 2000, 1000).astype(np.float64) + 16384
        ring = np.full(2 * per_phase, x[0])
        pos = 0
        outputs = []
        for k, value in enumerate(x):
            ring[pos] = ring[pos + per_phase] = value
            pos = (pos + 1) % per_phase
            n = len(outputs)
            if n * 8 // 3 == k:
                phase = taps[n * 8 % 3::3][::-1]
                outputs.append(phase @ ring[pos:pos + per_phase])
        expected = np.array(outputs) * window_stats.M_S2_PER_COUNT
        np.testing.assert_allclose(window_stats.resample(x, taps), expected, rtol=1e-12)

    def test_sine_passes_with_unity_gain(self):
        rate = window_stats.INPUT_RATE_HZ
        t = np.arange(int(rate)) / rate
        counts = 1000 * np.sin(2 * np.pi * 1000 * t)
        y = window_stats.resample(counts, window_stats.design_taps())[2000:]
        amplitude = np.sqrt(2) * y.std() / window_stats.M_S2_PER_COUNT
        self.assertAlmostEqual(amplitude, 1000, delta=1)

    def test_statistics_of_a_known_signal(self):
        values = np.array([1.0, -1.0] * 5000) + 9.81
        stats = window_stats.window_statistics(values)
        self.assertAlmostEqual(stats["mean"], 9.81)
        self.assertAlmostEqual(stats["rms"], 1.0)
        self.assertAlmostEqual(stats["peak"], 1.0)
        self.assertAlmostEqual(stats["kurtosis"], 1.0)

    def test_welch_shows_a_sine_at_its_amplitude(self):
        n = np.arange(30000)
        bin_ = 410  # 1000.98 Hz, exactly on a bin
        values = 9.81 + 0.5 * np.sin(2 * np.pi * bin_ * n / window_stats.FFT_SIZE)
        amplitude, segments = window_stats.welch_amplitude(values, 10000, 10000)
        self.assertEqual(segments, 5)  # segments ending at 10240, 12288, ..., 18432
        self.assertAlmostEqual(amplitude[bin_], 0.5, places=6)
        self.assertAlmostEqual(amplitude[0], 9.81, places=6)
        self.assertEqual(int(np.argmax(amplitude[3:])) + 3, bin_)

    def test_welch_segments_of_the_first_period(self):
        _, segments = window_stats.welch_amplitude(np.zeros(10000), 0, 10000)
        self.assertEqual(segments, 3)  # 4096, 6144, 8192


if __name__ == "__main__":
    unittest.main()
