"""Tests of ext_checks.py and the window helpers on synthetic inputs.

    python -I test_ext.py        (or python -m unittest test_ext from this folder)
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I leaves the script folder off sys.path
import numpy as np                      # noqa: E402
import ext_checks as ec                 # noqa: E402
import window_util as wu                # noqa: E402
import signals                          # noqa: E402

FS = 10_000


def noise(seconds=4., seed=0, sigma=.1):
    return np.random.default_rng(seed).normal(0, sigma, int(seconds*FS))


def pulses(seconds=4., rpm=1500):
    return np.arange(0, seconds, 60/rpm)


class UsableCycle(unittest.TestCase):
    def test_clean_noise_is_usable(self):
        for seed in range(5):
            x = noise(seed=seed)
            self.assertEqual(ec.usable_cycle(x, FS, pulses(), reference_rms=.1), [])

    def test_periodic_impacts_are_not_a_knock(self):
        # A strong bearing fault: many blocks are high, so nothing stands alone.
        x = noise(seed=1, sigma=.01) + signals.impacts(3.6, 4., 1500, 1500, amplitude=1.,
                                                       slip=.013, slip_sigma=.01)
        self.assertEqual(ec.usable_cycle(x, FS, pulses()), [])
        # A wheel flat at 300 rpm hits only every fourth 50 ms block.
        x = noise(seed=2, sigma=.01) + signals.impacts(1., 4., 300, 300, amplitude=1.,
                                                       slip_sigma=.002)
        self.assertEqual(ec.usable_cycle(x, FS, pulses(rpm=300)), [])

    def test_flat_top_test_needs_the_full_scale_for_identical_impacts(self):
        # Known limit: without the full scale the largest sample stands in for
        # the rail, and impacts that repeat exactly (only in simulation) look
        # clipped. The node knows its full scale and passes it.
        x = noise(seed=1, sigma=.01) + signals.impacts(3.6, 4., 1500, 1500, amplitude=1.)
        self.assertEqual(ec.usable_cycle(x, FS), ["signal: clipped"])
        self.assertEqual(ec.usable_cycle(x, FS, full_scale=16.), [])

    def test_clipping(self):
        x = noise()
        top = np.abs(x).max()
        self.assertIn("signal: clipped", ec.usable_cycle(np.clip(x, -top/2, top/2), FS))
        # With a known full scale a signal far below the rail is fine, at the rail it is not.
        self.assertEqual(ec.usable_cycle(x, FS, full_scale=16.), [])
        self.assertIn("signal: clipped", ec.usable_cycle(np.clip(300*x, -16, 16), FS, full_scale=16.))

    def test_dropout_and_flat(self):
        x = noise()
        x[10_000:10_050] = x[9_999]
        self.assertIn("signal: dropout", ec.usable_cycle(x, FS))
        self.assertEqual(ec.usable_cycle(np.zeros(1000), FS), ["signal: flat"])
        self.assertEqual(ec.longest_flat(np.array([0., 1, 1, 1, 2, 2]), 0), 3)

    def test_low_level_needs_a_reference(self):
        x = noise()/100
        self.assertEqual(ec.usable_cycle(x, FS), [])
        self.assertIn("signal: far below the learned level",
                      ec.usable_cycle(x, FS, reference_rms=.1))

    def test_single_knock(self):
        x = noise()
        t = np.arange(200)/FS
        x[20_000:20_200] += 10*np.abs(x).max()*np.exp(-t/.002)*np.cos(2*np.pi*3000*t)
        self.assertIn("signal: single knock", ec.usable_cycle(x, FS))

    def test_speed(self):
        p = pulses()
        self.assertEqual(ec.speed_reasons(p, 4.), [])
        self.assertEqual(ec.speed_reasons(p, 4., rpm_range=(600, 1200)),
                         ["speed: outside the configured range"])
        self.assertTrue(ec.speed_reasons(np.r_[p[:20], p[25:]], 4.)[0].startswith("speed: "))
        self.assertEqual(ec.speed_reasons(pulses(rpm=200), 4.),
                         ["speed: fewer than 16 revolutions"])
        self.assertIn("speed: outside the configured range",
                      ec.usable_cycle(noise(), FS, p, rpm_range=(600, 1200)))

    def test_invalid_samples(self):
        x = noise()
        x[5] = np.nan
        self.assertEqual(ec.usable_cycle(x, FS), ["signal: invalid samples"])


class Trend(unittest.TestCase):
    def spectrum(self, amplitude, rev=100):
        rng = np.random.default_rng(3)
        env = rng.rayleigh(.0002, 12*rev+1)
        env[round(3.6*rev)] = amplitude
        return env, rev

    def test_line_and_rise(self):
        nominal = dict(BPFO=3.6, BPFI=5.4, BSF=2.4, FTF=.4)
        env0, rev = self.spectrum(.002)
        env1, _ = self.spectrum(.02)
        healthy = ec.trend_quantities(env0, rev, nominal)
        now = ec.trend_quantities(env1, rev, nominal, healthy)
        self.assertAlmostEqual(now["BPFO"]["line"], .02)
        self.assertAlmostEqual(now["BPFO"]["rise_db"], 20, places=6)
        self.assertGreater(now["BPFO"]["score_rise_db"], 15)
        self.assertAlmostEqual(now["BPFI"]["rise_db"], 0, places=6)


class ShaftLines(unittest.TestCase):
    def test_lines_and_indicator(self):
        rev = 100
        raw = np.full(12*rev+1, 1e-4)
        raw[rev], raw[2*rev+1], raw[3*rev] = .01, .004, .002     # 2x one step off
        lines = ec.shaft_lines(raw, rev)
        self.assertEqual(lines, {1: .01, 2: .004, 3: .002})
        same = ec.shaft_indicator(lines, lines)
        self.assertEqual((same["unbalance_db"], same["misalignment_db"]), (0, 0))
        more = ec.shaft_indicator({1: .02, 2: .004, 3: .002}, lines)
        self.assertAlmostEqual(more["unbalance_db"], 6.02, places=2)
        self.assertAlmostEqual(more["misalignment_db"], -6.02, places=2)
        bent = ec.shaft_indicator({1: .01, 2: .016, 3: .002}, lines)
        self.assertAlmostEqual(bent["misalignment_db"], 12.04, places=2)


class WheelFlat(unittest.TestCase):
    def run_once(self, amplitude, rpm=600, seed=0, order=1.):
        x, p = signals.simulate(order if amplitude else None, 10., rpm, rpm, 1, seed,
                                amplitude=amplitude, shaft_g=.02)
        return ec.once_per_rev(ec.band_envelope(x, FS), FS, p)

    def test_quiet_without_impacts(self):
        for seed in range(5):
            r = self.run_once(0, seed=seed)
            self.assertFalse(r["suspect"], r)
            self.assertLess(r["ratio"], 1.3)

    def test_finds_one_impact_per_revolution(self):
        r = self.run_once(.1)
        self.assertTrue(r["suspect"])
        self.assertGreater(r["z"], 20)
        self.assertLessEqual(r["width_bins"], 4)
        self.assertEqual(r["revolutions"], 99)
        self.assertEqual(len(r["profile"]), 64)

    def test_ignores_impacts_that_are_not_locked_to_the_shaft(self):
        # An outer race fault at 3.57 per revolution averages out over the revolutions.
        self.assertFalse(self.run_once(.1, order=3.57)["suspect"])

    def test_angle_follows_the_pulse_position(self):
        x, p = signals.simulate(1., 10., 600, 600, 1, 0, amplitude=.2, pulse_offset=.5)
        r = ec.once_per_rev(ec.band_envelope(x, FS), FS, p)
        self.assertAlmostEqual(r["angle_deg"], 180, delta=12)

    def test_needs_revolutions(self):
        with self.assertRaises(ValueError):
            ec.once_per_rev(np.ones(10_000), FS, np.arange(0, 1, .2))


class WindowHelpers(unittest.TestCase):
    def test_sub_windows(self):
        self.assertEqual(wu.sub_windows(10., None), [(0., 10.)])
        self.assertEqual(wu.sub_windows(10., 4), [(0, 4), (4, 4)])
        two = wu.sub_windows(3.91, 2)       # Paderborn: two windows, a little short
        self.assertEqual(len(two), 2)
        self.assertAlmostEqual(two[1][0] + two[1][1], 3.91)
        self.assertEqual(wu.sub_windows(3.91, 8), [(0., 3.91)])

    def test_cut_revs_gives_whole_revolutions(self):
        x, p = signals.simulate(3.6, 6., 1500, 1500, 1, 0, amplitude=.1, pulse_offset=.3)
        for first in (0, 50):
            xs, ps = wu.cut_revs(x, p, first, 60)
            state, _, r = wu.run(xs, ps, wu.analysis.GEOMETRY)
            self.assertEqual(state, "ok")
            self.assertEqual(round(1/r["spectrum"]["step"]), 60)

    def test_accumulate(self):
        a = np.array([3., 0, 1])
        b = np.array([4., 0, 1])
        np.testing.assert_allclose(wu.accumulate([a, b]), [np.sqrt(12.5), 0, 1])
        np.testing.assert_allclose(wu.accumulate([a]), a)      # one spectrum: unchanged
        with self.assertRaises(ValueError):
            wu.accumulate([])

    def test_energy_model_scales_with_the_window(self):
        self.assertGreater(wu.days(measure_s=5), wu.days(measure_s=10.6496))
        self.assertGreater(wu.days(axes=1), wu.days(axes=3))
        self.assertGreater(wu.days(), wu.days(extra_cpu_s=1.))


if __name__ == "__main__":
    unittest.main()
