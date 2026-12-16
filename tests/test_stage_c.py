import unittest

try:
    import numpy as np
    from scripts import events
    from scripts.research import stage_c as sc
except ImportError:  # NumPy lives in the project virtual environment.
    np = None

LEARN = 600


def healthy(windows, seed=0):
    """Quiet-like windows: RMS 0.05 (0.7 % spread), peak 0.2 (7 %), kurtosis 3 (0.05)."""
    rng = np.random.default_rng(seed)
    rms = 0.05 * (1 + 0.007 * rng.standard_normal((windows, 3)))
    peak = 0.2 * np.exp(0.07 * rng.standard_normal((windows, 3)))
    kurt = 3 + 0.05 * rng.standard_normal((windows, 3))
    out = np.empty((windows, 9), np.float32)
    out[:, 0::3], out[:, 1::3], out[:, 2::3] = rms, peak, kurt
    return out


@unittest.skipIf(np is None, "numpy not installed")
class ReferenceTest(unittest.TestCase):
    def test_reference_matches_the_stage_a_band_statistics(self):
        values = healthy(LEARN)
        params = sc.Params(learn_s=LEARN)
        ref = sc.freeze(values, params)
        for c in range(9):
            center, spread, lo, hi = events.band_stats(values[:, c], params.quantile)
            self.assertEqual((ref.center[c], ref.spread[c], ref.lo[c], ref.hi[c]),
                             (center, spread, lo, hi))
        self.assertEqual(ref.scale[0], np.float32(np.float32(0.05) * ref.center[0]))
        self.assertEqual(ref.scale[1], ref.spread[1])  # peak spread is above 5 %
        self.assertEqual(ref.bias.dtype, np.int32)
        self.assertTrue((np.abs(ref.bias) < sc.Q // 4).all())

    def test_quantise_rounds_to_even_clamps_and_ignores_nan(self):
        center = np.full(9, 1.0, np.float32)
        inv = np.full(9, 1.0, np.float32)
        values = np.array([[1 + 2.5 / 256, 1 + 3.5 / 256, 1 - 2.5 / 256, 100, -100, np.nan,
                            1, 1, 1]], np.float32)
        z = sc.quantise(values, center, inv, 2048)[0]
        self.assertEqual(z.tolist()[:6], [2, 4, -2, 2048, -2048, 0])
        self.assertEqual(z.dtype, np.int32)

    def test_division_truncates_toward_zero_like_c(self):
        self.assertEqual(sc.cdiv(-7, 2), -3)
        self.assertEqual(sc.cdiv(7, 2), 3)


@unittest.skipIf(np is None, "numpy not installed")
class DetectorTest(unittest.TestCase):
    params = sc.Params(learn_s=LEARN)

    def run_case(self, values, params=None):
        return sc.run_stage_c(values, params or self.params)

    def test_quiet_series_raises_no_notice(self):
        _, notices, _ = self.run_case(healthy(4 * 3600))
        self.assertEqual(notices, [])

    def test_step_up_is_found_by_the_cusum_with_its_size(self):
        values = healthy(3600)
        onset = 1200
        injected, _ = sc.inject_step(values, onset, 0.3)
        _, notices, _ = self.run_case(injected)
        rms = [n for n in notices if n.channel == 0]
        self.assertEqual(len(rms), 1)
        # 30 % / 5 % = 6 scale units, allowance 4: h 120 / 2 = 60 windows
        self.assertTrue(55 <= rms[0].window - onset + 1 <= 70, rms[0].window - onset)
        self.assertEqual(rms[0].detector, "cusum")
        self.assertEqual(rms[0].direction, 1)
        self.assertAlmostEqual(rms[0].change, 0.30, delta=0.03)

    def test_step_down_is_a_fall_notice_unless_falls_are_off(self):
        injected, _ = sc.inject_step(healthy(2400), 1200, -0.3)
        _, notices, _ = self.run_case(injected)
        self.assertTrue(any(n.channel == 0 and n.direction == -1 for n in notices))
        _, notices, _ = self.run_case(injected, sc.Params(learn_s=LEARN, falls=False))
        self.assertEqual(notices, [])

    def test_small_step_below_the_limit_stays_silent(self):
        injected, _ = sc.inject_step(healthy(4 * 3600), 1200, 0.12)
        _, notices, _ = self.run_case(injected)
        self.assertEqual(notices, [])

    def test_linear_drift_is_found_by_the_ewma_near_the_limit(self):
        values = healthy(8 * 3600)
        onset = 1200
        injected, change = sc.inject_linear(values, onset, per_day=1.0)
        _, notices, _ = self.run_case(injected)
        rms = [n for n in notices if n.channel == 0]
        self.assertTrue(rms)
        self.assertEqual(rms[0].detector, "ewma")
        injected_change = change[rms[0].window]
        self.assertTrue(0.19 <= injected_change <= 0.24, injected_change)

    def test_knocks_every_three_seconds_do_not_build_a_notice(self):
        values = healthy(2 * 3600)
        values[1200::3, 1::3] *= 20  # a hard knock in the peak of every third window
        values[1200::3, 2::3] = 40
        values[1200::3, 0::3] *= 1.5
        _, notices, _ = self.run_case(values)
        self.assertEqual(notices, [])

    def test_a_notice_ends_once_the_level_is_back_and_does_not_chatter(self):
        values = healthy(3 * 3600)
        values[1200:3000, 0::3] *= 1.3
        _, notices, _ = self.run_case(values)
        rms = [n for n in notices if n.channel == 0]
        self.assertEqual(len(rms), 1)
        self.assertIsNotNone(rms[0].end)
        self.assertTrue(3000 <= rms[0].end <= 3000 + 600, rms[0].end)

    def test_nan_windows_leave_the_state_alone(self):
        values = healthy(LEARN + 10)
        ref = sc.freeze(values[:LEARN], self.params)
        detector = sc.Detector(self.params, ref)
        detector.step(values[LEARN], LEARN)
        before = (list(detector.accumulator), list(detector.up), list(detector.down))
        detector.step(np.full(9, np.nan, np.float32), LEARN + 1)
        self.assertEqual((detector.accumulator, detector.up, detector.down), before)

    def test_state_equals_an_independent_int32_implementation(self):
        rng = np.random.default_rng(3)
        values = healthy(LEARN + 2000, seed=3)
        values[LEARN:, 0::3] *= np.float32(1 + 0.4 * rng.random((2000, 3)) - 0.2)
        params = self.params
        ref = sc.freeze(values[:LEARN], params)
        detector = sc.Detector(params, ref)
        q = params.quantised()
        z = sc.quantise(values[LEARN:], ref.center, ref.inv, q["clip_q"])
        acc = np.zeros(9, np.int32)
        up = np.zeros(9, np.int32)
        down = np.zeros(9, np.int32)
        shift, k, cap = np.int32(params.shift), np.int32(q["k_q"]), np.int32(2 * q["h_q"])
        for j in range(len(z)):
            u = (z[j] - ref.bias).astype(np.int32)
            acc = (acc + u - (acc >> shift)).astype(np.int32)
            up = np.clip(up + u - k, 0, cap).astype(np.int32)
            down = np.clip(down - u - k, 0, cap).astype(np.int32)
            detector.step(values[LEARN + j], LEARN + j)
            self.assertEqual(detector.accumulator, acc.tolist())
            self.assertEqual(detector.up, up.tolist())
            self.assertEqual(detector.down, down.tolist())
        self.assertTrue((acc < 0).any())  # the arithmetic shift of negative states was used


@unittest.skipIf(np is None, "numpy not installed")
class HelpersTest(unittest.TestCase):
    def test_resonance_doubles_the_rms_and_lowers_the_kurtosis(self):
        values = healthy(4000)
        out, change = sc.inject_resonance(values, 100, axis=1, rms_gain=2.0, after_s=3000,
                                          doubling_s=600)
        ratio = np.median(out[3090:3110, 3]) / np.median(values[:100, 3])
        self.assertAlmostEqual(float(ratio), 2.0, delta=0.05)
        self.assertAlmostEqual(float(change[3100]), 1.0, places=6)
        self.assertLess(np.median(out[3090:3110, 5]), 2.5)
        np.testing.assert_array_equal(out[:, :3], values[:, :3])

    def test_stage_a_runner_arms_and_fires_on_a_step(self):
        values, _ = sc.inject_step(healthy(1200), 900, 0.3)
        result = sc.run_stage_a(values, sc.stage_a_settings(learn_s=LEARN))
        self.assertFalse(any(start >= 900 for start, _, _ in result.starts))  # below the floors
        result = sc.run_stage_a(values, sc.stage_a_settings(learn_s=LEARN, floors=False))
        self.assertIsNotNone(result.ready_at)
        self.assertGreaterEqual(result.ready_at, LEARN)
        self.assertTrue(any(start >= 900 for start, _, _ in result.starts))

    def test_cost_is_small(self):
        cost = sc.cost()
        self.assertEqual(cost["ram_bytes"], 9 * 52)
        self.assertLess(cost["cpu_share_at_1Hz"], 1e-5)


if __name__ == "__main__":
    unittest.main()
