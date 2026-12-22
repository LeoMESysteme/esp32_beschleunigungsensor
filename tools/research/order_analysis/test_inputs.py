"""Run with python -m unittest discover -s tools/research/order_analysis."""
import os
from pathlib import Path
import tempfile
import unittest

import numpy as np
from scipy import signal

if __package__:
    from . import inputs, signals
else:
    import inputs
    import signals


class Recordings(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.csv = Path(directory.name) / "legacy.csv"

    def test_metadata_axis_and_units(self):
        self.csv.write_text("# dataset_id=bench3\n# rate_hz=10000\n# unit=m/s^2\n0,9.80665\n1,-4.903325\n")
        self.assertEqual(inputs.metadata(self.csv)["dataset_id"], "bench3")
        np.testing.assert_allclose(inputs.load(self.csv, axis=1), [1, -0.5])

    def test_explicit_rate_and_upsampling(self):
        self.csv.write_text("# unit=mg\n" + "500\n" * 100)
        y = inputs.load(self.csv, 5000)
        self.assertEqual(y.shape, (200,))
        np.testing.assert_allclose(y, 0.5, atol=1e-4)

    def test_anti_aliasing_preserves_the_lower_tone(self):
        t = 2 * np.pi * np.arange(24000) / 24000
        np.savetxt(self.csv, np.sin(7000*t) + np.sin(2000*t), header="unit=g\nrate_hz=24000")
        y = inputs.load(self.csv)
        self.assertEqual(len(y), 10000)
        expected = np.sin(2 * np.pi * np.arange(10000) * 0.2)
        np.testing.assert_allclose(y[100:-100], expected[100:-100], atol=0.001)

    def test_invalid_or_ambiguous_data(self):
        for head, values, rate, axis in [
            ("unit=psi", "0", 10000, 0), ("sensor=A", "0", 10000, 0),
            ("unit=g", "1", None, 0), ("unit=g", "1", 0, 0),
            ("unit=g\n# rate_hz=10000", "1", 8000, 0), ("unit=g", "NaN", 8000, 0),
            ("unit=g", "0", 10000, -1), ("unit=g", "0", 10000, 1),
            ("unit=g\n# unit=mg", "1", 10000, 0),
        ]:
            with self.subTest(head=head, values=values, rate=rate, axis=axis):
                self.csv.write_text(f"# {head}\n{values}\n")
                with self.assertRaises(ValueError):
                    inputs.load(self.csv, rate, axis)

    @unittest.skipUnless(os.getenv("ORDER_QUIET_XYZ"), "optional local stage3-quiet60 fixture")
    def test_xyz_against_device_first_stats(self):
        y = inputs.load(os.environ["ORDER_QUIET_XYZ"])
        self.assertEqual(y.shape, (601440,))
        self.assertAlmostEqual(y[:10000].std() * 9.80665, 0.05043106, places=5)
        self.assertAlmostEqual(y[:10000].mean() * 9.80665, 0.75888824, places=5)


class Simulation(unittest.TestCase):
    def test_rising_and_falling_ramps_integrate_to_expected_pulses(self):
        for first, last in [(600, 1800), (1800, 600)]:
            y, times = signals.simulate(None, 1, first, last, 4, 17)
            self.assertEqual(y.shape, (10000,))
            turns = (first * times + 0.5 * (last-first) * times**2) / 60
            np.testing.assert_allclose(turns, np.arange(81)/4, atol=1e-10)
            t = np.arange(10000) / 10000
            shaft = np.sin(2*np.pi*(first*t + 0.5*(last-first)*t**2)/60)
            self.assertAlmostEqual((y - 0.02 * shaft).std(), 0.01, delta=0.0003)

    def test_hit_pattern_load_zone_and_random_slip(self):
        args = (2, 1, 600, 600)
        plain = signals.impacts(*args)
        peaks = np.flatnonzero(plain > 0.9)
        np.testing.assert_equal(np.diff(peaks), 500)
        y, _ = signals.simulate(2, 1, 600, 600, 4, 3, shaft_g=0)
        quiet, _ = signals.simulate(None, 1, 600, 600, 4, 3, shaft_g=0)
        np.testing.assert_allclose(y-quiet, plain, atol=1e-12)
        halves = signals.impacts(*args, hits=(1, .5))
        np.testing.assert_allclose(halves[peaks[:4]], [1, .5, 1, .5])
        # One turn takes 0.1 s. A 120 degree zone is open for a third of it.
        zone = signals.impacts(20, 1, 600, 600, zone=(1, 120))
        first = zone[:1000].reshape(20, 50)[:, 0]
        np.testing.assert_allclose(first[[0, 5, 10]], [1, 0, 0], atol=1e-9)
        self.assertEqual((first > 0.01).sum(), 7)
        smooth = signals.impacts(20, 1, 600, 600, zone=(1, 360))
        np.testing.assert_allclose(smooth[:1000].reshape(20, 50)[[0, 5, 10], 0], [1, .5, 0], atol=1e-3)
        walk = signals.impacts(*args, slip_sigma=.01, seed=4)
        again = signals.impacts(*args, slip_sigma=.01, seed=4)
        np.testing.assert_array_equal(walk, again)
        loud = np.flatnonzero(abs(walk) > 0.2)
        spread = np.diff(loud[np.r_[True, np.diff(loud) > 100]])
        self.assertEqual(len(spread), 19)
        self.assertTrue(470 < spread.min() < spread.max() < 530 and spread.std() > 1)
        for bad in (dict(hits=()), dict(hits=(-1,)), dict(zone=(0, 120)), dict(zone=(1, 400)),
                    dict(slip_sigma=-1)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                signals.impacts(*args, **bad)

    def test_smooth_modulation(self):
        args = (2, 1, 600, 600)
        full = signals.impacts(*args, modulation=(1, 1))
        np.testing.assert_allclose(full, signals.impacts(*args, zone=(1, 360)), atol=1e-12)
        shallow = signals.impacts(*args, modulation=(.5, .4))
        # 20 impacts in one second; the tenth sits half a modulation turn in.
        self.assertAlmostEqual(shallow[0], 1)
        self.assertAlmostEqual(shallow[5000], .6)
        for bad in ((0, .5), (1, 1.5)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                signals.impacts(*args, modulation=bad)

    def test_band_limited_impacts(self):
        args = (3.6, 2, 3000, 3000)
        abrupt = signals.impacts(*args, slip=.016)
        smooth = signals.impacts(*args, slip=.016, band_limited=True)
        self.assertEqual(len(smooth), len(abrupt))
        self.assertAlmostEqual(smooth.std()/abrupt.std(), 1, delta=.2)
        # Without slip the impacts repeat every 55.56 samples, so the abrupt
        # model repeats exactly only after 500 samples (nine impacts): a 20 Hz
        # pattern below the impact rate of 180 Hz. The low-pass leaves a
        # small part of it in the band-limited model.
        def beat(y):
            envelope = abs(signal.hilbert(y))[2000:-2000]
            spectrum = abs(np.fft.rfft(envelope*np.hanning(len(envelope))))
            return spectrum[[32, 64, 128, 160]].max()/spectrum[288]   # 0.625 Hz per bin
        abrupt = signals.impacts(*args)
        smooth = signals.impacts(*args, band_limited=True)
        self.assertGreater(beat(abrupt), 4*beat(smooth))

    def test_pulse_offset(self):
        _, at_zero = signals.simulate(None, 1, 600, 600, 4, 17)
        _, moved = signals.simulate(None, 1, 600, 600, 4, 17, pulse_offset=.5)
        self.assertEqual(at_zero[0], 0)
        np.testing.assert_allclose(moved, at_zero[:-1]+.0125, atol=1e-12)
        with self.assertRaises(ValueError):
            signals.simulate(None, 1, 600, 600, 4, 17, pulse_offset=1)

    def test_shaft_line_amplitude(self):
        y, _ = signals.simulate(None, 1, 600, 600, 4, 17, shaft_g=0)
        self.assertAlmostEqual(y.std(), 0.01, delta=0.0003)
        strong, _ = signals.simulate(None, 1, 600, 600, 4, 17, shaft_g=0.2)
        self.assertAlmostEqual(abs(np.fft.rfft(strong-y)[10])/5000, 0.2, places=6)

    def test_slip_and_resonance_independent_of_tach_errors(self):
        args = (1, 600, 600, 20, 42)
        quiet, clean = signals.simulate(None, *args)
        y, pulses = signals.simulate(2, *args, slip=0.25, amplitude=0.4,
                                     missing=0.2, jitter_us=20)
        self.assertTrue(120 < len(pulses) < len(clean))
        self.assertTrue(np.all(np.diff(pulses) > 0))
        self.assertGreater((pulses - np.round(pulses, 3)).std(), 1e-5)
        response = y - quiet
        peaks = np.flatnonzero(response > 0.39)
        self.assertEqual(len(peaks), 25)
        np.testing.assert_equal(np.diff(peaks), np.full(24, 400))
        self.assertAlmostEqual(response[peaks[0]+5], -0.4*np.exp(-5/7), places=6)

    def test_background_preserves_variation_without_gravity(self):
        args = (None, 0.1, 600, 600, 2, 1)
        quiet, _ = signals.simulate(*args)
        background = np.tile([0.98, 1.02], 500)
        y, _ = signals.simulate(*args, background=background)
        np.testing.assert_allclose(y-quiet, background-1)
        with self.assertRaises(ValueError):
            signals.simulate(*args, background=background[:-1])

    def test_fractional_impact_time_on_a_ramp(self):
        # Shaft turns = 10t + 10t². The next order-2 impact occurs at 47.7226 ms.
        args = (1, 600, 1800, 4, 17)
        plain, _ = signals.simulate(None, *args)
        y, edges = signals.simulate(2, *args, missing=1)
        self.assertEqual(len(edges), 0)
        self.assertAlmostEqual(y[477] - plain[477], 0)
        lag = 0.0478 - 0.047722557505166
        expected = np.exp(-lag / 0.0007) * np.cos(2 * np.pi * 3000 * lag)
        self.assertAlmostEqual(y[478] - plain[478], expected, places=7)

    def test_invalid_parameters(self):
        for kwargs in [dict(jitter_us=-1), dict(missing=1.1), dict(slip=-1), dict(shaft_g=-1),
                       dict(amplitude=np.nan), dict(background=np.full(10000, np.inf))]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                signals.simulate(1, 1, 600, 1000, 2, 42, **kwargs)
