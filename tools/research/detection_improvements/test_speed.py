"""Synthetic tests of speed_estimate.py. No data set needed.

    python -I -m unittest test_speed      (from this folder)
    python -I test_speed.py
"""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"order_analysis"))
sys.path.insert(0, str(HERE))

import numpy as np                  # noqa: E402
import analysis                     # noqa: E402
import speed_estimate as se         # noqa: E402

FS = 10_000
G6203 = dict(balls=8, ball_mm=6.75, pitch_mm=28.55, angle_deg=0)


def tones(seconds, lines, noise=.02, seed=1):
    """Sum of (hz, amplitude) sines in white noise at 10 kHz."""
    t = np.arange(int(seconds*FS))/FS
    x = np.random.default_rng(seed).normal(0, noise, len(t))
    for hz, amplitude in lines:
        x += amplitude*np.sin(2*np.pi*hz*t + hz)
    return x


def impacts(seconds, turns_of, order, seed=2, noise=.01, amplitude=1.):
    """Decaying 3 kHz bursts every 1/order revolutions; turns_of(t) -> turns."""
    t = np.arange(int(seconds*FS))/FS
    turns = turns_of(t)
    x = np.random.default_rng(seed).normal(0, noise, len(t))
    hits = np.interp(np.arange(0, turns[-1], 1/order), turns, t)
    burst = np.exp(-np.arange(60)/12)*np.sin(2*np.pi*3000*np.arange(60)/FS)
    for h in hits:
        i = int(h*FS)
        n = min(60, len(x)-i)
        x[i:i+n] += amplitude*burst[:n]
    return x, np.interp(np.arange(0, np.floor(turns[-1])+1), turns, t)


class FreeOrders(unittest.TestCase):
    def test_6203_keeps_only_the_shaft_line(self):
        self.assertEqual(se.free_orders(analysis.orders(G6203)), [1])

    def test_default_geometry_keeps_all(self):
        self.assertEqual(se.free_orders(analysis.orders(analysis.GEOMETRY)), list(range(1, 9)))
        self.assertEqual(se.free_orders(None, highest=4), [1, 2, 3, 4])


class CombSpeed(unittest.TestCase):
    def test_finds_a_shaft_comb(self):
        f = 24.31
        x = tones(10, [(f, .05), (2*f, .03), (3*f, .02)])
        r = se.comb_speed(x, 25., sources=("raw",))
        self.assertTrue(r["valid"], r)
        self.assertLess(abs(r["rate_hz"]/f-1), 1e-3)

    def test_noise_is_invalid(self):
        r = se.comb_speed(tones(10, []), 25., sources=("raw",))
        self.assertFalse(r["valid"])
        self.assertEqual(r["reason"], "weak")

    def test_bearing_line_does_not_carry_the_comb(self):
        # 6203: outer race at 3.054 orders. A strong line there and none at
        # the shaft rate must not give a speed of 3.054/3 times the truth.
        f = 25.
        x = tones(10, [(3.054*f, .2), (2*3.054*f, .1)])
        r = se.comb_speed(x, f, sources=("raw",), bearing_orders=analysis.orders(G6203))
        self.assertFalse(r["valid"], r)
        x = tones(10, [(3.054*f, .2), (2*3.054*f, .1), (f, .05)])
        r = se.comb_speed(x, f*1.01, sources=("raw",), bearing_orders=analysis.orders(G6203))
        self.assertTrue(r["valid"], r)
        self.assertLess(abs(r["rate_hz"]/f-1), 2e-3)

    def test_mains_line_is_masked(self):
        # slip 2 %: mains at order 2.04. Without the mask the comb is pulled.
        f = 24.5
        x = tones(10, [(50., .5), (100., .5), (f, .03), (3*f, .03)])
        r = se.comb_speed(x, 25., sources=("raw",), mains_hz=50.)
        self.assertTrue(r["valid"], r)
        self.assertLess(abs(r["rate_hz"]/f-1), 1e-3)

    def test_two_equal_candidates_are_ambiguous(self):
        x = tones(10, [(24.2, .05), (25.4, .05)])
        r = se.comb_speed(x, 25., span=.05, sources=("raw",), harmonics=1)
        self.assertFalse(r["valid"])
        self.assertEqual(r["reason"], "ambiguous")

    def test_envelope_source(self):
        f = 20.
        x, _ = impacts(10, lambda t: f*t, 1.)
        r = se.comb_speed(x, 20.3, sources=("envelope",))
        self.assertTrue(r["valid"], r)
        self.assertLess(abs(r["rate_hz"]/f-1), 1e-3)


class TrackSpeed(unittest.TestCase):
    def sweep(self, low=12., high=27., seconds=10.):
        t = np.arange(int(seconds*FS))/FS
        turns = low*t + (high-low)*t*t/(2*seconds)
        x = np.random.default_rng(3).normal(0, .02, len(t))
        x += .05*np.sin(2*np.pi*turns) + .04*np.sin(4*np.pi*turns+1) + .02*np.sin(6*np.pi*turns)
        return x, t, turns

    def test_follows_a_sweep_over_more_than_a_factor_of_two(self):
        x, t, turns = self.sweep()
        r = se.track_speed(x, 10., 30.)
        self.assertTrue(r["valid"], r["reason"])
        p = r["pulses"]
        inner = p[(p > 1) & (p < 9)]
        est = 1/np.diff(inner)
        true = np.interp((inner[1:]+inner[:-1])/2, t, np.gradient(turns, t))
        self.assertLess(np.median(abs(est/true-1)), .005)
        analysis.phase(p, 1, len(x)/FS)     # the chain accepts the pulses

    def test_noise_is_invalid(self):
        x = np.random.default_rng(4).normal(0, .02, 10*FS)
        self.assertFalse(se.track_speed(x, 10., 30.)["valid"])


class Windows(unittest.TestCase):
    def test_stable_window_picks_the_flat_part(self):
        # 5 s ramp from 10 to 25 rev/s, then 5 s constant
        t = np.arange(0, 10, 1e-3)
        speed = np.where(t < 5, 10+3*t, 25.)
        turns = np.cumsum(speed)*1e-3
        pulses = np.interp(np.arange(1, np.floor(turns[-1])), turns, t)
        start, ratio = se.stable_window(pulses, 5., 10.)
        self.assertGreaterEqual(start, 4.75)
        self.assertLess(ratio, 1.02)
        x, p = se.cut(np.zeros(10*FS), pulses, start, 5.)
        self.assertEqual(len(x), 5*FS)
        self.assertTrue((p >= 0).all() and (p <= 5).all())

    def test_drifted(self):
        pulses = np.arange(0, 10, 1/25)
        p = se.scaled(pulses, 10., .01)
        self.assertAlmostEqual((len(p)-1)/(p[-1]-p[0]), 25.25, places=2)
        d = se.drifted(pulses, 10., drift=.02)
        r = se.rates(d)
        self.assertAlmostEqual(r[2]/25, .99, places=2)
        self.assertAlmostEqual(r[-3]/25, 1.01, places=2)
        same = se.drifted(pulses, 10.)
        self.assertLess(abs(same[:200]-pulses[:200]).max(), 1e-6)


class Chain(unittest.TestCase):
    def test_default_reproduces_analyse(self):
        x, pulses = impacts(10, lambda t: 25*t, 3.6)
        r = analysis.analyse(x, pulses, 1)
        state, _, scored, rev, _ = se.analyse_wide(x, pulses, 1, analysis.GEOMETRY)
        self.assertEqual(state, r["quality"]["state"])
        for key, c in r["components"].items():
            self.assertEqual(scored[key]["score_db"], c["score_db"])
            self.assertEqual(scored[key]["suspect"], c["suspect"])
        self.assertTrue(scored["BPFO"]["suspect"])

    def test_wider_filter_accepts_a_ratio_of_three(self):
        seconds = 10.
        x, pulses = impacts(seconds, lambda t: 9*t + 18*t*t/(2*seconds), 3.6)
        self.assertEqual(analysis.analyse(x, pulses, 1)["quality"]["reason"],
                         "Speed range too wide for angular filter")
        state, reason, scored, _, _ = se.analyse_wide(x, pulses, 1, analysis.GEOMETRY,
                                                      cutoff_orders=48)
        self.assertEqual(state, "ok", reason)
        self.assertTrue(scored["BPFO"]["suspect"])
        self.assertEqual(se.analyse_wide(x, pulses, 1, analysis.GEOMETRY, cutoff_orders=120)[1],
                         "Cutoff aliases into the scored orders")


class Mains(unittest.TestCase):
    def spectrum(self, rev, lines):
        env = np.random.default_rng(5).uniform(.8, 1.2, 12*rev+1)*1e-3
        for order, amplitude in lines:
            env[int(round(order*rev))] = amplitude
        return env

    def test_without_mains_it_is_package_r(self):
        rev, nominal = 250, analysis.orders(G6203)
        env = self.spectrum(rev, [(4.0, .05), (3.054, .05)])
        self.assertEqual(se.indicators_mains(env, rev, nominal), analysis.indicators(env, rev, nominal))

    def test_mains_line_in_a_window_is_not_scored(self):
        # 25 rev/s, 50 Hz mains: 100 Hz is order 4.000, inside the window of
        # twice the rolling element order (3.993) of the 6203.
        rev, nominal = 250, analysis.orders(G6203)
        env = self.spectrum(rev, [(4.0, .05)])
        self.assertTrue(analysis.indicators(env, rev, nominal)["BSF"]["suspect"])
        s = se.indicators_mains(env, rev, nominal, rate_hz=25., mains_hz=50.)
        self.assertFalse(any(c["suspect"] for c in s.values()))

    def test_bearing_line_next_to_it_stays(self):
        rev, nominal = 250, analysis.orders(G6203)
        env = self.spectrum(rev, [(4.0, .05), (3.052, .05)])
        s = se.indicators_mains(env, rev, nominal, rate_hz=25., mains_hz=50.)
        self.assertTrue(s["BPFO"]["suspect"])
        self.assertFalse(s["BSF"]["suspect"])

    def test_mains_orders(self):
        np.testing.assert_allclose(se.mains_orders(25., 50., 7), [2, 4, 6])
        np.testing.assert_allclose(se.mains_orders(29.7, 60., 4.2, divisor=2)[:2],
                                   [30/29.7, 60/29.7])


if __name__ == "__main__":
    unittest.main()
