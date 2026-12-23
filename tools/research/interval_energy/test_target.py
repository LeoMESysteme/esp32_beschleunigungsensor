"""Checks of target.py. Run from this folder: python -B -m unittest test_target"""
import unittest

from budget import TUNED, Scenario, runtime_days
from target import MAH, TARGET_DAYS, allowed_ma, interval_mah, rev_a_days, steps


class Target(unittest.TestCase):
    def test_allowed_load_and_runtime_agree(self):
        # A scenario whose load is scaled to the allowed one lasts exactly as long as the target.
        s = Scenario(**TUNED)
        days = runtime_days(s, MAH)
        self.assertAlmostEqual(allowed_ma(days) / 6, interval_mah(s), places=9)

    def test_path_ends_with_the_tuned_firmware(self):
        path = steps()
        # The LoRa and waiting settings of TUNED have no effect on this Wi-Fi path.
        tuned = Scenario(**TUNED, send_every=6, alarms_per_day=0.1)
        self.assertAlmostEqual(runtime_days(path[-2][1], MAH), runtime_days(tuned, MAH))
        self.assertGreater(runtime_days(path[-2][1], MAH), TARGET_DAYS)
        self.assertLess(runtime_days(path[-1][1], MAH), TARGET_DAYS)

    def test_rev_a_supply_costs_runtime(self):
        s = Scenario(**TUNED, send_every=6, alarms_per_day=0.1)
        self.assertLess(rev_a_days(s), runtime_days(s, MAH))


if __name__ == "__main__":
    unittest.main()
