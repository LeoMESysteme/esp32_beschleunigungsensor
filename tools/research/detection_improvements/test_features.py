"""Tests of features_chain.py on synthetic signals; no data set needed.

    python -I test_features.py
"""
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"order_analysis"))
sys.path.insert(0, str(HERE))

import numpy as np                      # noqa: E402
import analysis                         # noqa: E402
from signals import impacts, simulate   # noqa: E402
import features_chain as fc             # noqa: E402

FS = analysis.FS
G6203 = dict(balls=8, ball_mm=6.747, pitch_mm=28.5, angle_deg=0)


def constant(seconds=8., rpm=1500., seed=1, noise=.01):
    """Noise at constant speed with one pulse per revolution."""
    rng = np.random.default_rng(seed)
    n = round(seconds*FS)
    x = rng.normal(0, noise, n)
    pulses = np.arange(.013, seconds, 60/rpm)
    return x, pulses, np.arange(n)/FS


def spectrum_of(result):
    return np.asarray(result["spectrum"]["envelope_g"]), round(1/result["spectrum"]["step"])


def at(result, order):
    env, rev = spectrum_of(result)
    return analysis.contrast(env, np.arange(len(env))/rev, rev, order)["score_db"]


class Defaults(unittest.TestCase):
    def test_defaults_equal_the_package_r_chain(self):
        for seed, order in ((3, 3.6), (4, None), (5, 5.4)):
            x, p = simulate(order, 6, 1200, 1700, 12, seed, slip=.01, jitter_us=20, missing=.003,
                            amplitude=.08)
            a = analysis.analyse(x, p, 12)
            b = fc.analyse_v2(x, p, 12)
            self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_invalid_window_keeps_the_reason(self):
        x, p, _ = constant(2.)
        r = fc.analyse_v2(x, p[:5], 1, whiten=True, tsa="both")
        self.assertEqual(r["quality"]["state"], "invalid")
        self.assertEqual(r["quality"]["reason"],
                         analysis.analyse(x, p[:5], 1)["quality"]["reason"])

    def test_unknown_option_is_refused(self):
        x, p, _ = constant(2.)
        with self.assertRaises(ValueError):
            fc.analyse_v2(x, p, 1, tsa="angle")

    def test_wider_spectrum_keeps_the_scores(self):
        x, p = simulate(3.6, 6, 1500, 1500, 1, 7, amplitude=.08)
        a = fc.analyse_v2(x, p, 1)
        b = fc.analyse_v2(x, p, 1, orders_max=24)
        self.assertGreater(len(b["spectrum"]["envelope_g"]), len(a["spectrum"]["envelope_g"]))
        self.assertEqual(a["components"], b["components"])


class Whitening(unittest.TestCase):
    def test_spectrum_is_flat_and_length_kept(self):
        x, _, t = constant(1.)
        y = fc.prewhiten(x + .5*np.sin(2*np.pi*3000*t))
        self.assertEqual(len(y), len(x))
        mag = np.abs(np.fft.rfft(y))[1:-1]
        self.assertLess(np.ptp(mag), 1e-6)

    def test_impacts_survive_and_a_discrete_carrier_does_not_mask_them(self):
        # An amplitude-modulated tone in the band puts a line at order 4.2 into
        # the envelope; whitening removes the tone. The impact train, with the
        # random slip of a real bearing (1 % per interval), stays.
        x, p, t = constant()
        tone = .3*(1 + .5*np.sin(2*np.pi*4.2*25*t))*np.sin(2*np.pi*2800*t)
        hits = impacts(3.6, 8., 1500, 1500, amplitude=.08, seed=2, slip_sigma=.01)
        plain = fc.analyse_v2(x+tone+hits, p, 1)
        white = fc.analyse_v2(x+tone+hits, p, 1, whiten=True)
        self.assertGreater(at(plain, 4.2), 30)
        self.assertLess(at(white, 4.2), at(plain, 4.2)-20)
        self.assertTrue(white["components"]["BPFO"]["suspect"])

    def test_block_form_whitens_and_keeps_the_fault(self):
        x, p, t = constant()
        tone = .3*(1 + .5*np.sin(2*np.pi*4.2*25*t))*np.sin(2*np.pi*2800*t)
        hits = impacts(3.6, 8., 1500, 1500, amplitude=.08, seed=2, slip_sigma=.01)
        y = fc.prewhiten(x+tone+hits, 4096)
        self.assertEqual(len(y), len(x))
        white = fc.analyse_v2(x+tone+hits, p, 1, whiten=4096)
        self.assertLess(at(white, 4.2), 16)
        self.assertTrue(white["components"]["BPFO"]["suspect"])
        with self.assertRaises(ValueError):
            fc.prewhiten(x, 1000)

    def test_limit_exactly_periodic_impacts_are_removed_too(self):
        # Known limit: at constant speed and without slip an impact train is a
        # set of discrete lines, and whitening flattens it like any other.
        x, p, _ = constant()
        hits = impacts(3.6, 8., 1500, 1500, amplitude=.08, seed=2)
        self.assertTrue(fc.analyse_v2(x+hits, p, 1)["components"]["BPFO"]["suspect"])
        self.assertFalse(fc.analyse_v2(x+hits, p, 1, whiten=True)["components"]["BPFO"]["suspect"])


class SynchronousAverage(unittest.TestCase):
    def test_raw_average_removes_a_shaft_locked_tone_only(self):
        x, p, t = constant()
        locked = .2*np.sin(2*np.pi*120*25*t)          # order 120 = 3 kHz, locked to the shaft
        free = .2*np.sin(2*np.pi*3333.3*t)
        turns = analysis.phase(p, 1, len(x)/FS)[0]
        angle = fc.shaft_angle(len(x), p, turns)
        bins = fc.tsa_bins(4000, 25)
        self.assertEqual(bins, 1024)
        rest, mean = fc.remove_synchronous(locked+free, angle, bins)
        self.assertEqual(len(mean), bins)
        self.assertLess(np.std(rest-free), .1*np.std(locked))
        rest, _ = fc.remove_synchronous(free, angle, bins)
        self.assertGreater(np.std(rest), .95*np.std(free))

    def test_envelope_average_removes_a_whole_order_line_and_keeps_its_neighbour(self):
        points, rev = 128, 60
        k = np.arange(points*rev)/points
        y = 1 + .5*np.cos(2*np.pi*4*k) + .3*np.cos(2*np.pi*3.05*k)
        z = fc.remove_revolution_mean(y, points)
        spec = np.abs(np.fft.rfft(z*np.hanning(len(z))))*2/np.hanning(len(z)).sum()
        self.assertLess(spec[4*rev-2:4*rev+3].max(), 1e-3)
        self.assertAlmostEqual(spec[round(3.05*rev)], .3, delta=.01)

    def test_spectrum_recipe_for_the_node_matches(self):
        # 123.2 points per revolution, as after zero padding to a power of two.
        rev, n = 60, 7392
        k = np.arange(n)*rev/n
        rng = np.random.default_rng(5)
        y = 1 + .5*np.cos(2*np.pi*4*k+1) + .3*np.cos(2*np.pi*3.05*k) + rng.normal(0, .01, n)
        got = fc.spectrum_without_whole_orders(y, rev, 12*rev+1)
        self.assertLess(got[4*rev-2:4*rev+3].max(), 2e-3)
        self.assertAlmostEqual(got[round(3.05*rev)], .3, delta=.01)
        # With a whole number of points per revolution it equals the time-domain route.
        points = 128
        k = np.arange(points*rev)/points
        y = 1 + .5*np.cos(2*np.pi*4*k+1) + .3*np.cos(2*np.pi*3.05*k) + rng.normal(0, .01, len(k))
        z = fc.remove_revolution_mean(y, points)
        w = np.hanning(len(z))
        ref = np.abs(np.fft.rfft((z-z.mean())*w))[:12*rev+1]*2/w.sum()
        np.testing.assert_allclose(fc.spectrum_without_whole_orders(y, rev, 12*rev+1)[1:],
                                   ref[1:], atol=2e-4)

    def test_shaft_modulated_noise_no_longer_raises_the_rolling_element(self):
        # 6203-like: twice the rolling element order is 3.99. Band noise
        # modulated four times per revolution puts a line at exactly 4.
        x, p, t = constant(seed=11)
        x = x*(1 + .6*np.cos(2*np.pi*4*25*(t-.013)))
        base = fc.analyse_v2(x, p, 1, geometry=G6203)
        sync = fc.analyse_v2(x, p, 1, geometry=G6203, tsa="envelope")
        raw = fc.analyse_v2(x, p, 1, geometry=G6203, tsa="raw")
        self.assertTrue(base["components"]["BSF"]["suspect"])
        self.assertFalse(any(c["suspect"] for c in sync["components"].values()))
        # The raw average cannot remove it: the carrier is random.
        self.assertTrue(raw["components"]["BSF"]["suspect"])

    def test_outer_race_fault_is_kept(self):
        o = analysis.orders(G6203)
        x, p, _ = constant(seed=12)
        x = x + impacts(o["BPFO"], 8., 1500, 1500, amplitude=.08, seed=3)
        for mode in ("raw", "envelope", "both"):
            r = fc.analyse_v2(x, p, 1, geometry=G6203, tsa=mode)
            self.assertTrue(r["components"]["BPFO"]["suspect"], mode)
            self.assertGreater(r["components"]["BPFO"]["score_db"],
                               fc.analyse_v2(x, p, 1, geometry=G6203)["components"]["BPFO"]["score_db"]-1)


class Scoring(unittest.TestCase):
    def spectrum(self, lines, rev=100, orders=24, seed=0):
        rng = np.random.default_rng(seed)
        env = rng.uniform(.9, 1.1, orders*rev+1)*1e-3
        for order, amplitude in lines:
            env[round(order*rev)] = amplitude
        return env, rev

    def test_defaults_equal_indicators(self):
        nominal = analysis.orders(analysis.GEOMETRY)
        env, rev = self.spectrum([(3.6, .05), (7.2, .03), (2.4, .02)])
        self.assertEqual(fc.indicators_variant(env, rev, nominal),
                         analysis.indicators(env, rev, nominal))

    def test_low_confidence_policy(self):
        nominal = analysis.orders(analysis.GEOMETRY)
        env, rev = self.spectrum([(4.8, .05), (3.6, .05)])
        base = analysis.indicators(env, rev, nominal)
        low = fc.indicators_variant(env, rev, nominal, low_confidence=("BSF", "FTF"))
        self.assertTrue(base["BSF"]["suspect"] and base["BPFO"]["suspect"])
        self.assertFalse(low["BSF"]["suspect"])
        self.assertTrue(low["BSF"]["noted"])
        self.assertLessEqual(low["BSF"]["confidence"], .25)
        self.assertEqual(low["BSF"]["score_db"], base["BSF"]["score_db"])
        self.assertEqual(low["BPFO"], base["BPFO"])
        self.assertFalse(low["FTF"]["noted"])

    def test_harmonic_sum_or_and(self):
        nominal = analysis.orders(analysis.GEOMETRY)
        # Three weak outer race harmonics, each about 12 dB: below the single-line threshold.
        weak, rev = self.spectrum([(3.6, .004), (7.2, .004), (10.8, .004)])
        self.assertFalse(analysis.indicators(weak, rev, nominal)["BPFO"]["suspect"])
        family = fc.family_scores(weak, rev, nominal)
        self.assertGreater(family["BPFO"], 10)
        self.assertLess(family["BPFI"], 6)
        got = fc.indicators_variant(weak, rev, nominal, harmonic=dict(threshold=10, mode="or"))
        self.assertTrue(got["BPFO"]["suspect"])
        self.assertFalse(got["BPFI"]["suspect"])
        # One strong lone line: a suspect for package R, not with the "and" mode.
        lone, rev = self.spectrum([(3.6, .05)])
        self.assertTrue(analysis.indicators(lone, rev, nominal)["BPFO"]["suspect"])
        got = fc.indicators_variant(lone, rev, nominal, harmonic=dict(threshold=14, mode="and"))
        self.assertFalse(got["BPFO"]["suspect"])

    def test_harmonic_score_kinds(self):
        self.assertAlmostEqual(fc.harmonic_score([10, 20], "mean"), 15)
        self.assertAlmostEqual(fc.harmonic_score([20, 20], "power"), 20)
        self.assertEqual(fc.harmonic_score([9, 10, 30], "count"), 2)
        self.assertEqual(fc.harmonic_score([], "mean"), 0)


class Bands(unittest.TestCase):
    def test_statistics_tell_impacts_from_noise(self):
        x, _, _ = constant(4.)
        hits = impacts(3.6, 4., 1500, 1500, amplitude=.2, seed=2)
        s = fc.band_statistics(x, [(2000, 4000)])[(2000, 4000)]
        h = fc.band_statistics(x+hits, [(2000, 4000)])[(2000, 4000)]
        self.assertLess(abs(s["kurtosis"]), .3)
        self.assertGreater(h["kurtosis"], 3)
        self.assertGreater(h["negentropy_time"], s["negentropy_time"])
        self.assertGreater(h["negentropy_spectrum"], s["negentropy_spectrum"])

    def test_choose_band(self):
        table = {(500, 1500): dict(k=3.), (2000, 4000): dict(k=1.), (3000, 4000): dict(k=1.)}
        self.assertEqual(fc.choose_band(table, ("k", "max")), (500, 1500))
        self.assertEqual(fc.choose_band(table, ("k", "min")), (2000, 4000))   # tie: the default
        self.assertEqual(fc.choose_band({}, ("k", "max")), (2000, 4000))

    def test_envelope_spectra_match_the_chain(self):
        x, p = simulate(3.6, 6, 1500, 1500, 1, 7, amplitude=.08)
        table, rev, upper = fc.envelope_spectra(x, p, 1, analysis.GEOMETRY, [(2000, 4000)],
                                                orders_max=None)
        r = fc.analyse_v2(x, p, 1)
        np.testing.assert_allclose(table[(2000, 4000)]["env"], r["spectrum"]["envelope_g"],
                                   rtol=1e-5, atol=1e-9)
        s = fc.analyse_v2(x, p, 1, tsa="envelope")
        np.testing.assert_allclose(table[(2000, 4000)]["env_sync"], s["spectrum"]["envelope_g"],
                                   rtol=1e-5, atol=1e-9)


if __name__ == "__main__":
    unittest.main()
