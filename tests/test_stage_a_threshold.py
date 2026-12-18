import unittest

import numpy as np

from scripts import events
from scripts.research import stage_a_threshold as study


class ThresholdTests(unittest.TestCase):
    def test_tail_uses_middle_of_burst_distribution(self):
        ordered = np.asarray([1] * 70 + [4] * 15 + [8] * 12 + [100] * 3, np.float32)
        self.assertAlmostEqual(study.tail_width(ordered, center=1, spread=0.1), 4.0)

    def test_sparse_outliers_do_not_turn_on_tail_margin(self):
        ordered = np.asarray([1] * 90 + [8] * 9 + [100], np.float32)
        self.assertEqual(study.tail_width(ordered, center=1, spread=0.1), 0)

    def test_upper_tail_changes_trigger_and_release_without_widening_drop(self):
        settings = events.Settings(k=3, learn_s=100, fixed=True)
        values = np.ones((100, 9), np.float32)
        values[70:85] = 4
        values[85:] = 8
        baseline = events.Band(settings, hybrid=True)
        candidate = study.TailBand(settings, gain=2)
        for band in (baseline, candidate):
            for number, row in enumerate(values):
                band.begin_window(number, False)
                band.judge(row, None)
                band.learn_window(row, number)
            band.begin_window(101, False)
        np.testing.assert_array_equal(candidate.on, baseline.on + 8)
        np.testing.assert_array_equal(candidate.off, baseline.off + 4)
        np.testing.assert_array_equal(candidate.drop_on, baseline.drop_on)
        np.testing.assert_array_equal(candidate.drop_off, baseline.drop_off)


class ReplayTests(unittest.TestCase):
    def test_fast_check_precedes_band_update_and_scores_chunk_completion(self):
        values = np.tile([0.05, 0.25, 3.0] * 3, (37, 1)).astype(np.float32)
        peaks = np.full((37, 10, 3), 0.25)
        peaks[31, 1, 0] = 1.0  # band installs at the END of this window
        peaks[32, 4, 0] = 1.0
        peaks[33, 6, 0] = 0.45  # above release, below trigger
        peaks[34, 1, 0] = 1.0   # still part of the same event
        peaks[36, 1, 0] = 1.0   # a quiet window ended the event
        settings = events.Settings(k=3, learn_s=30, fixed=True, post_s=1)
        result = study.replay(values, peaks, settings, study.Rule("default"))
        self.assertEqual(result.armed_from, 32)
        self.assertEqual([(e.sample, e.decision, e.path, e.channel) for e in result.starts],
                         [(324000, 325000, "fast", 1), (361000, 362000, "fast", 1)])

    def test_window_detection_is_timed_at_window_completion(self):
        values = np.tile([0.05, 0.25, 3.0] * 3, (34, 1)).astype(np.float32)
        values[32, 2] = 10
        peaks = np.full((34, 10, 3), 0.25)
        result = study.replay(values, peaks, events.Settings(k=3, learn_s=30),
                              study.Rule("default"))
        self.assertEqual([(e.sample, e.decision, e.path, e.channel) for e in result.starts],
                         [(320000, 330000, "window", 2)])

    def test_chunk_peaks_use_previous_mean(self):
        signal = np.zeros((2 * events.RATE, 3))
        signal[10000:11000, 0] = -3
        means = np.asarray([[1, 0, 0], [20, 0, 0]])
        result = study.chunk_peaks(signal, means)
        np.testing.assert_array_equal(result[1, :2, 0], [4, 1])
        self.assertTrue(np.isnan(result[0]).all())

    def test_monitoring_extrema_recover_fast_peak_relative_to_previous_mean(self):
        stats = [{"axes": dict.fromkeys(events.AXES, {"min": 0, "max": 2, "mean": 1})},
                 {"axes": dict.fromkeys(events.AXES, {"min": -3, "max": 6, "mean": 2})}]
        result = study.window_peaks(stats)
        np.testing.assert_array_equal(result[1, 0], [5, 5, 5])
        self.assertTrue(np.isnan(result[0]).all())

    def test_matches_never_reuse_an_event_for_two_impacts(self):
        starts = [study.Start(1, 1000, "fast", 1), study.Start(2000, 3000, "fast", 1)]
        self.assertEqual(study.matched(starts, [100, 1100], before=0, after=1000),
                         ([0.09, None], 1))

    def test_synthetic_impulse_can_cross_window_boundary_at_requested_scale(self):
        background = np.zeros((20000, 3))
        values, peaks = study.synthetic(background, 2, [(9999, [1.0, 0.5, 0.0])])
        self.assertEqual(values[0, 1], 0.0)  # sine starts at zero
        self.assertGreater(values[1, 1], 0.95)
        self.assertAlmostEqual(values[1, 4], values[1, 1] / 2)
        self.assertEqual(peaks[1, 0, 2], 0)

    def test_recurring_impacts_use_three_second_spacing_and_vary_in_force(self):
        impacts = study.recurring(21)
        times, amplitudes = zip(*impacts)
        np.testing.assert_array_equal(np.diff(times), [3 * events.RATE] * 79)
        self.assertGreater(np.std(np.asarray(amplitudes)[:, 0]), 0.1)

    def test_candidate_choice_uses_recurring_counts_then_sensitivity(self):
        synthetic = {
            "stage-a": {"recurring": {"1": {"starts": 6}},
                        "singles": {"quiet": {"1": {"hits": 3}}, "learned": {"1": {"hits": 3}}}},
            "q99.9": {"recurring": {"1": {"starts": 0}},
                      "singles": {"quiet": {"1": {"hits": 2}}, "learned": {"1": {"hits": 3}}}},
            "tail-1": {"recurring": {"1": {"starts": 0}},
                       "singles": {"quiet": {"1": {"hits": 3}}, "learned": {"1": {"hits": 2}}}},
        }
        self.assertEqual(study.choose(synthetic, {"q99.9": 0, "tail-1": 0}), "tail-1")


if __name__ == "__main__":
    unittest.main()
