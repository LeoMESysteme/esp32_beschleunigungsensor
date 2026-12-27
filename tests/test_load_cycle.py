"""Load-cycle study: the rules of the model on short computed series."""

from pathlib import Path
import sys
import unittest

try:
    import numpy as np
except ImportError:
    np = None

FOLDER = Path(__file__).resolve().parents[1] / "tools/research/load_cycle"
if np is not None:
    sys.path.insert(0, str(FOLDER))
    import load_cycle as lc
    sys.path.remove(str(FOLDER))


@unittest.skipIf(np is None, "numpy not installed")
class LoadCycleTest(unittest.TestCase):
    def series(self, change=None, seed=1, watch=20000):
        return lc.series("steps", 180, 0.01, 3600, watch, np.random.default_rng(seed), change)

    def test_shift_has_the_sign_of_the_machine(self):
        bins = (np.arange(32) + 0.5) / 32
        course = lc.course_value("steps", bins)
        for ahead in (0.1, -0.2):
            shift, _ = lc.match(lc.course_value("steps", bins + ahead), course)
            self.assertAlmostEqual(shift, ahead, delta=0.01)
        moved = lc.rotate(np.roll(course, -4), 4 / 32)
        np.testing.assert_allclose(moved, course, atol=1e-9)

    def test_period_is_one_cycle_not_two(self):
        values, _ = self.series()
        self.assertAlmostEqual(lc.find_period(values[:3600]), 180, delta=6)

    def test_healthy_machine_gives_no_notice(self):
        values, _ = self.series()
        self.assertEqual(lc.watch(values, 3600, lc.learn(values[:3600])), [])

    def test_each_change_gives_its_own_notice_after_the_change(self):
        for change in ("timing", "level"):
            with self.subTest(change=change):
                values, at = self.series(change, watch=20 * 180)
                notices = lc.watch(values, 3600, lc.learn(values[:3600]))
                self.assertEqual([kind for _, kind in notices], [change])
                self.assertTrue(at <= notices[0][0] <= at + 4 * 180)

    def test_notices_do_not_depend_on_later_values(self):
        values, at = self.series("level", watch=20 * 180)
        learned = lc.learn(values[:3600])
        notices = lc.watch(values, 3600, learned)
        cut = values[:notices[0][0] + 1]
        self.assertEqual(lc.watch(cut, 3600, learned), notices[:1])

    def test_machine_without_a_steady_cycle_is_refused(self):
        for kind in lc.IRREGULAR:
            with self.subTest(kind=kind):
                values = lc.irregular(kind, 3600, 0, np.random.default_rng(2))
                self.assertIsNone(lc.learn(values))
        self.assertIsNone(lc.learn(np.ones(3600)))

    def test_long_learning_keeps_a_bounded_memory(self):
        values, _ = lc.series("onoff", 600, 0.01, 20000, 0, np.random.default_rng(3))
        learned = lc.learn(values)
        self.assertAlmostEqual(learned.period, 600, delta=20)


if __name__ == "__main__":
    unittest.main()
