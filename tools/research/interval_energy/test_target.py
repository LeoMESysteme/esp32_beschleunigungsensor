"""Checks of target.py. Run from this folder: python -B -m unittest test_target"""
import unittest

from budget import TUNED, Scenario, runtime_days
from target import (COMBINATIONS, MAH, PLANS, TARGET_DAYS, allowed_ma, compute_while_recording_mah,
                    interval_mah, rev_a_days, steps, three_axes)


class Target(unittest.TestCase):
    def test_allowed_load_and_runtime_agree(self):
        # A scenario whose load is scaled to the allowed one lasts exactly as long as the target.
        s = Scenario(**TUNED)
        days = runtime_days(s, MAH)
        self.assertAlmostEqual(allowed_ma(days) / 6, interval_mah(s), places=9)

    def test_path_passes_the_tuned_firmware_and_misses_the_target(self):
        path = dict(steps())
        # The LoRa and waiting settings of TUNED have no effect on this Wi-Fi path.
        tuned = Scenario(**TUNED, send_every=6, alarms_per_day=0.1)
        self.assertAlmostEqual(runtime_days(path["Boot in 0.15 s"], MAH), runtime_days(tuned, MAH))
        three = three_axes(dict(COMBINATIONS)["Wi-Fi, every 6th cycle"])
        self.assertAlmostEqual(runtime_days(path["Order analysis on three axes"], MAH), runtime_days(three, MAH))
        # With the computing times measured on 2026-12-23 no step of the path reaches the target.
        self.assertEqual([label for label, s in steps() if runtime_days(s, MAH) > TARGET_DAYS], [])

    def test_plans_that_reach_the_target(self):
        radio, plans = dict(COMBINATIONS)["Wi-Fi, every 6th cycle"], dict(PLANS)
        def days(label):
            return runtime_days(three_axes(radio, **plans[label]), MAH)
        self.assertLess(days("Both cores, connect in 1 s"), TARGET_DAYS)
        self.assertGreater(days("Both cores, connect in 1 s, diagnosis of one axis in turn"), TARGET_DAYS)
        self.assertGreater(days("One axis per cycle in turn, features and diagnosis"), TARGET_DAYS)

    def test_computing_while_recording(self):
        # The measured slowdown beside a capture costs more than the shared time saves.
        s = three_axes({})
        self.assertLess(compute_while_recording_mah(s), 0)
        self.assertGreater(compute_while_recording_mah(s, slower=False), 0)

    def test_rev_a_supply_costs_runtime(self):
        s = Scenario(**TUNED, send_every=6, alarms_per_day=0.1)
        self.assertLess(rev_a_days(s), runtime_days(s, MAH))


if __name__ == "__main__":
    unittest.main()
