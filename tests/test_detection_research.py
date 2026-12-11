import unittest

try:
    import numpy as np
    from scripts.research import detection
except ModuleNotFoundError as error:
    if error.name not in {"numpy", "scipy"}:
        raise
    np = None


@unittest.skipIf(np is None, "Install NumPy and SciPy for detection replay tests")
class DetectionResearchTest(unittest.TestCase):
    def test_welch_band_power_has_physical_units(self):
        time = np.arange(20_000) / 10_000
        tone = 2 * np.sin(2 * np.pi * 500 * time)
        energies = detection.band_rms(tone, ((450, 550), (700, 800)))
        np.testing.assert_allclose(energies[:, 0], np.sqrt(2), rtol=0.005)
        self.assertTrue((energies[:, 1] < 0.001).all())

    def test_envelope_recovers_modulation_frequency(self):
        time = np.arange(10_000) / 10_000
        carrier = (1 + 0.5 * np.sin(2 * np.pi * 105 * time)) * np.sin(2 * np.pi * 2700 * time)
        features = detection.envelope_scores(carrier, (2400, 3200), ((102, 108), (130, 140)))
        self.assertGreater(features[0, 0], 10 * features[0, 1])

    def test_order_tracks_phase_during_acceleration(self):
        time = np.arange(10_000) / 10_000
        turns = 8 * time + 6 * time**2
        angle_locked = np.cos(2 * np.pi * turns)
        self.assertGreater(detection.order_score(angle_locked, turns, 1)[0], 0.9)
        self.assertLess(detection.order_score(angle_locked, turns, 2)[0], 0.2)

    def test_alarm_scoring_counts_episodes_not_windows(self):
        reports = detection.summarize(
            [1, 2, 3, 5, 6, 8, 9], [(5, 6), (11, 12)], 10, 2,
        )
        self.assertEqual(reports["hits"], 1)
        self.assertEqual(reports["targets"], 2)
        self.assertEqual(reports["false_episodes"], 2)
        self.assertEqual(reports["latency_s"], [0.0])

    def test_context_calibration_has_separate_thresholds(self):
        states = np.repeat([0, 1], 40)
        values = np.column_stack((states * 10 + np.tile(np.linspace(0, 1, 40), 2),))
        limits = detection.context_limits(values, states, np.ones(80, dtype=bool), np.zeros(1))
        self.assertLess(limits[0][0], 3)
        self.assertGreater(limits[1][0], 10)
        self.assertNotIn(2, limits)

    def test_mahalanobis_regularizes_correlated_channels(self):
        values = np.column_stack((np.linspace(-1, 1, 100), np.linspace(-1, 1, 100)))
        scores = detection.mahalanobis(values, np.array([[0, 0], [1, -1]]))
        self.assertAlmostEqual(scores[0], 0)
        self.assertGreater(scores[1], 10)


if __name__ == "__main__":
    unittest.main()
