import json
import unittest

try:
    import numpy as np
    from scripts.events import Settings
except ImportError:  # NumPy lives in the project virtual environment.
    np = None


@unittest.skipIf(np is None, "numpy not installed")
class DriftResearchTest(unittest.TestCase):
    def test_fixed_rms_floor_blocks_subfloor_increase(self):
        from scripts.research.trends import replay_rms_band

        values = np.r_[np.full(32, 0.01), 0.03]
        replay = replay_rms_band(values, Settings(learn_s=30, fixed=True))
        self.assertAlmostEqual(float(replay.trigger[32]), 0.10)
        self.assertEqual(replay.starts, [])

    def test_fixed_band_restarts_events_after_max_duration(self):
        from scripts.research.trends import replay_rms_band

        values = np.r_[np.full(32, 1.0), np.full(7, 1.1)]
        settings = Settings(learn_s=30, fixed=True, max_s=3)
        self.assertEqual(replay_rms_band(values, settings).starts, [32, 35, 38])

    def test_slow_ramp_follows_the_continuous_band(self):
        from scripts.research.trends import replay_rms_band

        quiet = 1.0 + np.tile([-0.02, 0.02], 60)
        values = np.r_[quiet, 1.0 + np.tile([-0.02, 0.02], 300)
                      + np.arange(600) * 0.0002]
        fixed = replay_rms_band(values, Settings(k=3.0, learn_s=120, fixed=True))
        continuous = replay_rms_band(values, Settings(k=3.0, learn_s=120, horizon_s=60))
        self.assertTrue(fixed.starts)
        self.assertEqual(continuous.starts, [])
        self.assertGreater(float(continuous.center[-1]), 1.10)

    def test_trend_scores_respond_to_a_persistent_rise(self):
        from scripts.research.trends import trend_scores

        values = np.r_[np.zeros(720), np.arange(1, 721) * 0.005]
        scores = trend_scores(values)
        self.assertEqual(set(scores), {"ewma", "cusum", "page_hinkley", "mann_kendall"})
        for name, score in scores.items():
            with self.subTest(detector=name):
                self.assertEqual(float(score[719]), 0.0)
                self.assertGreater(float(score[-1]), 0.8)

    def test_drift_experiment_json_reports_held_out_quiet_and_onset(self):
        from scripts.research.trends import drift_experiment

        values = 0.03 + np.random.default_rng(42).normal(0, 0.0001, 3660)
        report = drift_experiment(values)
        json.dumps(report, allow_nan=False)
        self.assertEqual(report["quiet"]["seconds"], 60)
        self.assertEqual(report["settings"]["drift_duration_s"], 10800)
        self.assertEqual(len(report["band_sweep"]), 24)
        self.assertEqual(len(report["fixed_reference"]), 3)


if __name__ == "__main__":
    unittest.main()
