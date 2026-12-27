"""Study of one band per operating state: the rules of the model on short computed series."""

from pathlib import Path
import sys
import unittest

try:
    import numpy as np
except ImportError:
    np = None

FOLDER = Path(__file__).resolve().parents[1] / "tools/research/state_bands"
if np is not None:
    sys.path.insert(0, str(FOLDER))
    import state_bands as sb
    sys.path.remove(str(FOLDER))


@unittest.skipIf(np is None, "numpy not installed")
class StateBandsTest(unittest.TestCase):
    def series(self, kind="compressor", level=None, watch=20000, period=1700, start=20400):
        return sb.series(kind, period, 0.0, start, watch, np.random.default_rng(1), level)

    def test_finds_the_levels_of_the_machine(self):
        learned = sb.learn(self.series()[0][:20400])
        centers = [np.exp(np.median(level)) - learned.offset for level in learned.levels]
        np.testing.assert_allclose(centers, sb.LEVELS["compressor"], rtol=0.06)

    def test_one_level_leaves_the_model_off(self):
        for kind in sb.SINGLE:
            with self.subTest(kind=kind):
                self.assertIsNone(sb.learn(self.series(kind)[0][:3600]))

    def test_healthy_machine_gives_no_notice(self):
        values, _ = self.series()
        self.assertEqual(sb.watch(values, 20400, sb.learn(values[:20400])), [])

    def test_each_raised_level_is_found_after_the_change(self):
        for level in range(3):
            with self.subTest(level=level):
                values, at, member = self.series(level=level)
                hits = sb.watch(values, 20400, sb.learn(values[:20400]))
                self.assertTrue(at <= hits[0] <= sb.visits_end(member, at))

    def test_notices_do_not_depend_on_later_values(self):
        """Every notice is there with the values up to its own window and not one window earlier."""
        values, _ = self.series()
        place = np.arange(len(values)) - 20400
        # A slow rise moves the bands from block to block, short jumps give notices.
        values = values * (1 + 0.1 * np.clip(place / 20000, 0, 1)) * np.where((place > 0) & (place % 2500 < 60), 1.5, 1)
        learned = sb.learn(values[:20400])
        hits = sb.watch(values, 20400, learned)
        self.assertGreater(len(hits), 3)
        for number, hit in enumerate(hits):
            self.assertEqual(sb.watch(values[:hit + 1], 20400, learned), hits[:number + 1])
            self.assertEqual(sb.watch(values[:hit], 20400, learned), hits[:number])

    def two_levels(self, run):
        """Machine without scatter: levels 1 and 3, `run` windows at 2 while watching."""
        values = np.tile(np.repeat([1.0, 3.0], 60), 40)
        values[3700:3700 + run] = 2.0
        return values

    def test_a_run_outside_may_last_three_windows(self):
        learned = sb.learn(self.two_levels(0)[:3600])
        self.assertEqual(learned.allowed_run, 3)
        self.assertEqual(sb.watch(self.two_levels(3), 3600, learned), [])
        self.assertEqual(sb.watch(self.two_levels(4), 3600, learned), [3703])

    def test_a_notice_comes_when_the_run_is_known_to_go_on(self):
        values = self.two_levels(3)
        values[3704] = 2.0      # 3703 lies inside: the run is only known to be longer one window later
        self.assertEqual(sb.watch(values, 3600, sb.learn(values[:3600])), [3704])

    def test_a_block_is_judged_before_it_is_learned(self):
        values = self.two_levels(0)
        learned = sb.learn(values[:3600])
        values[3600:][values[3600:] == 1.0] = 1.03
        for first in (3730, 4330):
            values[first:first + 4] = 1.09
        self.assertEqual(sb.watch(values, 3600, learned), [3733])

    def test_memory_is_bounded(self):
        learned = sb.learn(np.tile(self.two_levels(0), 3))
        self.assertEqual([len(level) for level in learned.levels], [sb.HORIZON] * 2)

    def test_a_learned_transition_may_last_half_as_long_again(self):
        values = np.tile(np.concatenate([np.full(60, 1.0), np.linspace(1.2, 2.8, 8), np.full(52, 3.0)]), 30)
        self.assertEqual(sb.learn(values).allowed_run, 12)

    def test_margin_is_at_least_six_percent(self):
        values = self.two_levels(0)
        learned = sb.learn(values[:3600])
        for size, hits in ((1.05, 0), (1.09, 1)):
            values[3720:3780] = size
            self.assertEqual(len(sb.watch(values, 3600, learned)), hits)

    def test_transitions_do_not_widen_the_bands(self):
        """Ramps of 24 s: without the filter for steady windows they would belong to a level."""
        values, _ = self.series("onoff", watch=0, period=600, start=7200)
        low, high = sb.bands(sb.learn(values).levels, sb.Settings())
        offset = sb.learn(values).offset
        self.assertLess(np.exp(low[1] + low[2]) - offset, 0.36)
        self.assertGreater(np.exp(high[0] - high[2]) - offset, 0.75)

    def test_sixth_visit_ends_the_search(self):
        member = np.tile([False, True, True], 10)
        self.assertEqual(sb.visits_end(member, 0), 17)
        self.assertEqual(sb.visits_end(member, 24), 29)
        self.assertIsNone(sb.visits_end(np.zeros(5, bool), 0))

    def test_slow_rise_is_learned_and_not_reported(self):
        """Known limit: the bands follow a rise by 20 % over 24 h."""
        values, _ = self.series("pauses", watch=90000, period=180, start=3600)
        values[3600:] *= np.linspace(1, 1.2, 90000)
        self.assertEqual(sb.watch(values, 3600, sb.learn(values[:3600])), [])

    def test_level_that_moves_onto_its_neighbour_is_missed(self):
        """Known limit: 1.2 lies inside the band around 1.3."""
        values, _, _ = self.series("steps", 1, 7200, 180, 3600)
        self.assertEqual(sb.watch(values, 3600, sb.learn(values[:3600])), [])

    def test_a_single_window_inside_does_not_end_a_run(self):
        self.assertEqual(sb.runs(np.array([0, 1, 1, 0, 1, 0, 0, 1], bool)), [(1, 4), (7, 7)])

    def test_episodes_need_a_quiet_hour_between_them(self):
        self.assertEqual(sb.episodes([10, 3000, 6000, 9600, 9700]), [10, 9600])


if __name__ == "__main__":
    unittest.main()
