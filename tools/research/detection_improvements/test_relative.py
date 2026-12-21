"""Unit tests of relative_alarm.py on synthetic spectra (no data set needed).

    python -I test_relative.py
"""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent/"order_analysis"))

import numpy as np                  # noqa: E402
import analysis                     # noqa: E402
import relative_alarm as ra         # noqa: E402

REV = 200
NOMINAL = analysis.orders(analysis.GEOMETRY)    # 3.6, 5.4, 2.4, 0.4


def spectrum(seed, lines=()):
    """Rayleigh floor of about 1e-4 g with Hann-shaped lines (order, g)."""
    rng = np.random.default_rng(seed)
    e = rng.rayleigh(1e-4, 12*REV + 1)
    for order, amplitude in lines:
        i = round(order*REV)
        e[i-1:i+2] = np.maximum(e[i-1:i+2], amplitude*np.array([.5, 1, .5]))
    return e


def cycle(seed, lines=()):
    return ra.components(spectrum(seed, lines), REV, NOMINAL)


class Components(unittest.TestCase):
    def test_equals_package_r(self):
        for seed, lines in ((1, ()), (2, ((3.6, 3e-3),)), (3, ((5.4, 2e-3), (4.4, 1.5e-3), (6.4, 1.5e-3))),
                            (4, ((0.4, 2e-3), (0.8, 2e-3), (1.2, 2e-3), (3.6, 2e-3), (3.2, 2e-3), (4.0, 2e-3)))):
            e = spectrum(seed, lines)
            want = analysis.indicators(e, REV, NOMINAL)
            got = ra.components(e, REV, NOMINAL)
            for key in NOMINAL:
                for field in ("score_db", "confidence", "suspect"):
                    self.assertEqual(got[key][field], want[key][field])

    def test_line_amplitude(self):
        c = cycle(2, ((3.6, 3e-3),))
        self.assertAlmostEqual(c["BPFO"]["line_db"], 20*np.log10(3e-3/1e-6), places=2)
        self.assertAlmostEqual(c["BPFO"]["line_db"] - c["BPFO"]["floor_db"], c["BPFO"]["own_db"], places=2)
        self.assertTrue(c["BPFO"]["suspect"])
        self.assertIsNone(c["BPFO"]["owner"])

    def test_owner_is_reported(self):
        # A complete cage comb around the outer race line owns it.
        lines = [(0.4*k, 3e-3) for k in range(1, 11)]
        c = cycle(5, lines)
        self.assertEqual(c["BPFO"]["owner"], "FTF")
        self.assertFalse(c["BPFO"]["suspect"])


class Reference(unittest.TestCase):
    def setUp(self):
        self.cycles = [cycle(seed) for seed in range(10, 16)]

    def test_mean_and_spread(self):
        ref = ra.learn_reference(self.cycles)
        v = [c["BPFI"]["line_db"] for c in self.cycles]
        self.assertEqual(ref["n"], 6)
        self.assertAlmostEqual(ref["BPFI"]["line_db"][0], np.mean(v))
        self.assertAlmostEqual(ref["BPFI"]["line_db"][1], np.std(v, ddof=1))

    def test_single_cycle_has_no_spread(self):
        ref = ra.learn_reference(self.cycles[:1])
        self.assertEqual(ref["BSF"]["score_db"][1], 0.)

    def test_running_form_equals_batch(self):
        state = None
        for i, c in enumerate(self.cycles):
            state = ra.update_reference(state, c, level=60. + i)
        a = ra.reference_of(state)
        b = ra.learn_reference(self.cycles, levels=[60. + i for i in range(6)])
        for key in ra.KEYS:
            for f in ra.FEATURES:
                np.testing.assert_allclose(a[key][f], b[key][f], atol=1e-6)
        np.testing.assert_allclose(a["level"], b["level"], atol=1e-6)

    def test_pack_is_40_bytes_and_round_trips(self):
        ref = ra.learn_reference(self.cycles, levels=[61.2]*6)
        data = ra.pack_reference(ref, state_id=3)
        self.assertEqual(len(data), 40)
        back = ra.unpack_reference(data)
        self.assertEqual(back["n"], 6)
        for key in ra.KEYS:
            for f in ra.FEATURES:
                np.testing.assert_allclose(back[key][f], ref[key][f], atol=.006)
        self.assertAlmostEqual(back["level"][0], 61.2, places=2)
        self.assertIsNone(ra.unpack_reference(ra.pack_reference(ra.learn_reference(self.cycles)))["level"])

    def test_rejects_empty_and_missing(self):
        with self.assertRaises(ValueError):
            ra.learn_reference([])
        bad = {k: dict(v) for k, v in self.cycles[0].items()}
        bad["BPFO"]["line_db"] = float("nan")
        with self.assertRaises(ValueError):
            ra.learn_reference([bad])


class Rise(unittest.TestCase):
    def test_db_and_z_with_floor(self):
        ref = dict(n=4, features=["line_db"], level=None,
                   **{k: {"line_db": (50., .5)} for k in ra.KEYS})
        scores = {k: {"line_db": 50.} for k in ra.KEYS}
        scores["BPFI"]["line_db"] = 60.
        self.assertAlmostEqual(ra.rise(scores, ref, "line_db", "db")["BPFI"], 10.)
        # spread .5 is below the floor 2: z = 10 / (2 * sqrt(1 + 1/4))
        self.assertAlmostEqual(ra.rise(scores, ref, "line_db", "z", 2.)["BPFI"], 10/(2*1.25**.5))
        ref["BPFI"]["line_db"] = (50., 4.)
        self.assertAlmostEqual(ra.rise(scores, ref, "line_db", "z", 2.)["BPFI"], 10/(4*1.25**.5))

    def test_fewer_cycles_need_a_larger_rise(self):
        scores = {k: {"line_db": 56.} for k in ra.KEYS}
        z = [ra.rise(scores, dict(n=n, features=["line_db"], level=None,
                                  **{k: {"line_db": (50., 0.)} for k in ra.KEYS}))["BPFO"]
             for n in (1, 3, 10)]
        self.assertTrue(z[0] < z[1] < z[2])


class Verdict(unittest.TestCase):
    """A machine whose healthy spectrum has a fixed line in the inner race
    window, as the whole-order line of the Paderborn 6203 or the shaft and
    cage lines of CWRU."""
    fixed = ((5.4, 1.5e-3),)

    def setUp(self):
        self.ref = ra.learn_reference([cycle(s, self.fixed) for s in range(20, 25)],
                                      levels=[60.]*5)

    def test_fixed_healthy_line_is_no_alarm(self):
        c = cycle(30, self.fixed)
        self.assertEqual(ra.verdict(c, None)["suspects"], ["BPFI"])          # nothing learned
        self.assertEqual(ra.verdict(c, self.ref, rule="absolute")["suspects"], ["BPFI"])
        for rule in ("rise", "rise_and_pattern", "rise_no_owner", "rise_or_absolute"):
            v = ra.verdict(c, self.ref, rule=rule)
            self.assertEqual(v["suspects"], [], rule)
            self.assertFalse(v["changed"])

    def test_new_line_is_found(self):
        c = cycle(31, self.fixed + ((3.6, 3e-3),))
        for rule in ("rise", "rise_and_pattern", "rise_no_owner", "rise_or_absolute"):
            v = ra.verdict(c, self.ref, rule=rule)
            self.assertEqual(v["suspects"], ["BPFO"], rule)
            self.assertTrue(v["changed"])

    def test_grown_fixed_line_is_found(self):
        c = cycle(32, ((5.4, 6e-3),))
        self.assertEqual(ra.verdict(c, self.ref)["suspects"], ["BPFI"])

    def test_rise_without_pattern_changes_but_names_nothing(self):
        # A weak new line: risen, but below the pattern's 16 dB.
        c = cycle(33, self.fixed + ((3.6, 6.5e-4),))
        self.assertFalse(c["BPFO"]["suspect"])
        v = ra.verdict(c, self.ref)
        self.assertEqual(v["suspects"], [])
        self.assertTrue(v["changed"])
        self.assertEqual(ra.verdict(c, self.ref, rule="rise")["suspects"], ["BPFO"])

    def test_owned_line_is_not_named(self):
        lines = [(0.4*k, 3e-3) for k in range(1, 11)]
        c = cycle(34, lines)
        self.assertEqual(c["BPFO"]["owner"], "FTF")
        self.assertNotIn("BPFO", ra.verdict(c, self.ref, rule="rise_no_owner")["suspects"])
        self.assertNotIn("BPFO", ra.verdict(c, self.ref)["suspects"])
        self.assertIn("BPFO", ra.verdict(c, self.ref, rule="rise")["suspects"])

    def test_high_absolute_overrides_missing_rise(self):
        c = cycle(30, self.fixed)
        v = ra.verdict(c, self.ref, rule="rise_or_absolute", high_absolute_db=18.)
        self.assertEqual(v["suspects"], ["BPFI"])

    def test_level_rules(self):
        c = cycle(30, self.fixed)
        self.assertEqual(ra.verdict(c, self.ref, rule="level_and_pattern", level_db=60.5)["suspects"], [])
        v = ra.verdict(c, self.ref, rule="level_and_pattern", level_db=64.)
        self.assertEqual(v["suspects"], ["BPFI"])
        self.assertAlmostEqual(v["level_rise"], 4.)
        self.assertEqual(ra.verdict(c, self.ref, rule="any_rise_and_pattern", level_db=64.)["suspects"],
                         ["BPFI"])
        with self.assertRaises(ValueError):
            ra.verdict(c, self.ref, rule="level_and_pattern")

    def test_min_cycles_and_unknown_rule(self):
        c = cycle(30, self.fixed)
        v = ra.verdict(c, self.ref, min_cycles=10)
        self.assertEqual((v["suspects"], v["learned"], v["rule"]), (["BPFI"], False, "absolute"))
        with self.assertRaises(ValueError):
            ra.verdict(c, self.ref, rule="other")

    def test_defaults_are_the_frozen_candidate(self):
        self.assertEqual(ra.DEFAULTS, dict(rule="rise_and_pattern", feature="line_db", mode="z",
                                           threshold=2.5, spread_floor=2.0))
        c = cycle(31, self.fixed + ((3.6, 3e-3),))
        self.assertEqual(ra.verdict(c, self.ref), ra.verdict(c, self.ref, **ra.DEFAULTS))


class OverCycles(unittest.TestCase):
    def test_votes(self):
        self.assertEqual(ra.votes([["BPFO"], ["BPFO", "BSF"], []], 2), ["BPFO"])
        self.assertEqual(ra.votes([["BPFO"], [], []], 2), [])

    def test_mean_scores(self):
        a, b = cycle(40, ((3.6, 3e-3),)), cycle(41, ((3.6, 3e-3),))
        m = ra.mean_scores([a, b])
        self.assertAlmostEqual(m["BPFO"]["line_db"], (a["BPFO"]["line_db"] + b["BPFO"]["line_db"])/2)
        self.assertTrue(m["BPFO"]["suspect"])
        self.assertFalse(ra.mean_scores([a, cycle(42)])["BPFO"]["suspect"])    # 1 of 2 is no majority

    def test_mean_spectrum_on_a_common_order_axis(self):
        a = np.zeros(12*200 + 1)
        b = np.zeros(12*190 + 1)
        a[round(3.6*200)] = 1.
        b[round(3.6*190)] = 1.
        mean, rev = ra.mean_spectrum([a, b], [200, 190])
        self.assertEqual(rev, 190)
        self.assertEqual(len(mean), 12*190 + 1)
        self.assertEqual(int(np.argmax(mean)), round(3.6*190))
        self.assertGreater(mean.max(), .75)
        with self.assertRaises(ValueError):
            ra.mean_spectrum([a, b])
        np.testing.assert_allclose(ra.mean_spectrum([a, a]), a)

    def test_cusum(self):
        self.assertIsNone(ra.cusum([1, 2, 3, 2, 1, 3] * 5, allowance=4, limit=8))
        self.assertEqual(ra.cusum([1, 1, 7, 7, 7, 7], allowance=4, limit=8), 4)
        self.assertEqual(ra.cusum([20], allowance=4, limit=8), 0)


class Probability(unittest.TestCase):
    def test_fit_separates_and_is_monotone(self):
        rng = np.random.default_rng(0)
        x = np.r_[rng.normal(0, 1, 200), rng.normal(5, 1.5, 200)]
        y = np.r_[np.zeros(200), np.ones(200)]
        a, b = ra.fit_probability(x, y)
        self.assertGreater(b, 0)
        self.assertLess(ra.probability(0, a, b), .1)
        self.assertGreater(ra.probability(5, a, b), .9)
        self.assertAlmostEqual(ra.probability(1e6, a, b), 1.)


if __name__ == "__main__":
    unittest.main()
