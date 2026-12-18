import unittest

import numpy as np
from analysis import analyse
from signals import simulate
import tacholess


class Tacholess(unittest.TestCase):
    def test_constant_speed_from_the_shaft_line(self):
        # Slip keeps the impact period off a whole number of samples (see the design note).
        x, _ = simulate(3.6, 5, 1500, 1500, 12, 5, slip=.016, amplitude=.12)
        r = analyse(x, tacholess.constant(x, (1020, 2025)), 1)
        self.assertAlmostEqual(r["speed_rpm"], 1500, delta=1.5)
        self.assertEqual([k for k, c in r["components"].items() if c["suspect"]], ["BPFO"])

    def test_only_the_tracked_phase_follows_a_ramp(self):
        x, _ = simulate(3.6, 5, 1050, 1950, 12, 5, amplitude=.12)
        fixed = analyse(x, tacholess.constant(x, (1020, 2025)), 1)
        pulses = tacholess.tracked(x, (1020, 2025))
        np.testing.assert_allclose(60/np.diff(pulses)[[10, -10]], [1150, 1850], rtol=.03)
        follow = analyse(x, pulses, 1)
        self.assertTrue(follow["components"]["BPFO"]["suspect"])
        # The fixed speed smears the line over the ramp and loses most of it.
        self.assertLess(fixed["components"]["BPFO"]["score_db"],
                        follow["components"]["BPFO"]["score_db"]-10)

    def test_speed_range_must_exclude_the_second_harmonic(self):
        x = np.zeros(20000)
        for bad in ((0, 100), (1000, 2000), (2000, 1000), (6000, 9000)):
            with self.assertRaises(ValueError):
                tacholess.constant(x, bad)
            with self.assertRaises(ValueError):
                tacholess.tracked(x, bad)
