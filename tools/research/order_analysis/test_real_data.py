"""Tests of real_data.py on synthetic files. Set REAL_BEARING_DATA to the
folder with cwru/ and paderborn/extracted/ for the optional checks on the
real records."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))   # also under python -I

import numpy as np  # noqa: E402
from scipy import io  # noqa: E402
from analysis import analyse, orders, geometry_warnings
from signals import simulate
import real_data as rd


class Loading(unittest.TestCase):
    def test_mat_version(self):
        with tempfile.TemporaryDirectory() as folder:
            v5 = Path(folder)/"106.mat"
            io.savemat(v5, {"X106_DE_time": np.zeros((5, 1)), "X106RPM": np.array([[1772]])})
            self.assertEqual(rd.mat_version(v5), "5")
            hdf = Path(folder)/"new.mat"
            hdf.write_bytes(b"MATLAB 7.3 MAT-file".ljust(128, b" ") + b"\x89HDF")
            self.assertEqual(rd.mat_version(hdf), "7.3")
            with self.assertRaises(ValueError):
                rd._checked(hdf)

    def test_cwru_reads_the_drive_end_and_the_file_speed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"106.mat"
            x = np.arange(12000.)[:, None]
            io.savemat(path, {"X106_DE_time": x, "X106_FE_time": -x, "X106RPM": np.array([[1771]])})
            rec = rd.load_cwru(path)
            self.assertEqual((rec["rpm"], rec["rpm_source"], rec["expected"]), (1771, "file", "BPFI"))
            np.testing.assert_array_equal(rec["x"], x.ravel())
            io.savemat(path, {"X050_DE_time": x})   # 3007.mat names its channel X050
            self.assertEqual(rd.load_cwru(path)["rpm_source"], "index")

    def test_paderborn_struct(self):
        with tempfile.TemporaryDirectory() as folder:
            stem = "N09_M07_F10_KA04_3"
            names = ("force", "speed", "vibration_1")
            data = (np.ones(16001), np.full(16001, 900.), np.arange(256001.))
            y = np.zeros((1, 3), dtype=[("Name", "O"), ("Data", "O")])
            for i, (n, d) in enumerate(zip(names, data)):
                y[0, i] = (n, d[None, :])
            io.savemat(Path(folder)/f"{stem}.mat", {stem: {"Y": y}})
            rec = rd.load_paderborn(Path(folder)/f"{stem}.mat")
            self.assertEqual((rec["bearing"], rec["condition"], rec["measurement"], rec["rpm"],
                              rec["expected"]), ("KA04", "N09_M07_F10", 3, 900, "BPFO"))
            self.assertEqual(len(rec["x"]), 256001)


    def test_ottawa_encoder_gives_pulses_per_turn(self):
        with tempfile.TemporaryDirectory() as folder:
            fs, seconds = 200_000, 2
            t = np.arange(fs*seconds)/fs
            turns = 10*t + 2.5*t**2           # 10 to 20 rev/s
            ttl = 4.4*(np.sin(2*np.pi*rd.ENCODER*turns) > 0)
            io.savemat(Path(folder)/"O-B-2.mat", {"Channel_1": np.zeros((len(t), 1)),
                                                  "Channel_2": ttl[:, None]})
            rec = rd.load_ottawa(Path(folder)/"O-B-2.mat")
            self.assertEqual((rec["expected"], rec["condition"], rec["measurement"]),
                             ("BPFO", "profile B", 2))
            self.assertAlmostEqual(rec["rpm"], 60*15, delta=2)
            low, high = rd.encoder_range(rec)
            self.assertAlmostEqual(low, 60*(10+5*.125), delta=5)     # 0.25 s steps
            self.assertAlmostEqual(high, 60*(10+5*1.625), delta=5)
            n = round((seconds - 2*rd.TRIM)*10_000)
            p1, p4 = rd.encoder(rec, n, 1), rd.encoder(rec, n, 4)
            self.assertAlmostEqual(len(p4)/len(p1), 4, delta=.1)
            # Each pulse is a whole turn: turns(t) is an integer there.
            whole = 10*(p1+rd.TRIM) + 2.5*(p1+rd.TRIM)**2
            np.testing.assert_allclose(whole - whole[0], np.arange(len(p1)), atol=1e-3)

    def test_uored_reads_column_0_and_the_rpm(self):
        with tempfile.TemporaryDirectory() as folder:
            a = np.zeros((420000, 5))
            a[:, 0] = np.arange(420000)
            a[7, 2] = 1790
            io.savemat(Path(folder)/"I_3_2.mat", {"I_3_2": a})
            rec = rd.load_uored(Path(folder)/"I_3_2.mat")
            self.assertEqual((rec["bearing"], rec["condition"], rec["expected"], rec["rpm"]),
                             ("I_3", "faulty", "BPFI", 1790))
            io.savemat(Path(folder)/"H_3_0.mat", {"H_3_0": a})
            self.assertIsNone(rd.load_uored(Path(folder)/"H_3_0.mat")["expected"])


class Chain(unittest.TestCase):
    def test_geometries_match_the_sources(self):
        self.assertEqual(orders(rd.CWRU_6205),
                         dict(BPFO=3.584785, BPFI=5.415215, BSF=2.356748, FTF=0.398309))
        self.assertEqual(geometry_warnings(rd.CWRU_6205), [])
        warned = [w["component"] for w in geometry_warnings(rd.KAT_6203)]
        self.assertEqual(warned, ["BPFO", "BPFI", "BSF", "2xBSF"])

    def test_resampling_keeps_a_tone(self):
        t = np.arange(64000)/64000
        y = rd.to_node_rate(np.sin(2*np.pi*1000*t), 64000)
        self.assertEqual(len(y), 10000 - 2*round(rd.TRIM*10000))
        spectrum = abs(np.fft.rfft(y*np.hanning(len(y))))
        self.assertAlmostEqual(np.argmax(spectrum)*10000/len(y), 1000, delta=2)

    def test_measured_speed_gives_one_pulse_per_turn(self):
        rec = dict(speed=np.full(16001, 1500.))
        p = rd.measured(rec, 39000)
        np.testing.assert_allclose(np.diff(p), .04, atol=1e-9)

    def test_default_band_is_unchanged_and_checked(self):
        x, p = simulate(3.6, 5, 1500, 1500, 12, 5, slip=.016, amplitude=.05)
        self.assertEqual(analyse(x, p, 12), analyse(x, p, 12, band=(2000, 4000)))
        with self.assertRaises(ValueError):
            analyse(x, p, 12, band=(4000, 6000))

    def test_kurtosis_finds_the_resonance(self):
        # The synthetic impacts ring at 3 kHz.
        x, _ = simulate(3.6, 5, 1500, 1500, 12, 5, slip=.016, amplitude=.2)
        band, k = rd.kurtosis_band(x)
        self.assertTrue(band[0] < 3000 < band[1])
        self.assertGreater(k, 1)

    def test_a_shifted_band_keeps_the_envelope(self):
        # Impacts that ring at 9 kHz, beyond the node's band, at 64 kHz.
        fs, rpm, order = 64000, 1500, 3.6*1.016
        t = np.arange(4*fs)/fs
        x = np.random.default_rng(1).normal(0, .01, len(t))
        for onset in np.arange(0, 4, 60/(rpm*order)):
            k = np.arange(round(onset*fs), min(len(t), round(onset*fs)+int(.005*fs)))
            d = t[k]-onset
            x[k] += .3*np.exp(-d/.0007)*np.cos(2*np.pi*9000*d)
        y, band = rd.shifted(x, fs, (8000, 10000))
        self.assertEqual(band, (2000, 4000))
        r = analyse(y, rd.uniform(len(y), rpm), 1, band=band)
        self.assertEqual([k for k, c in r["components"].items() if c["suspect"]], ["BPFO"])


class Notch(unittest.TestCase):
    def setUp(self):
        x, p = simulate(3.6, 5, 1500, 1500, 12, 5, slip=.016, amplitude=.05)
        r = analyse(x, p, 12)
        self.rev = round(1/r["spectrum"]["step"])
        self.env = np.array(r["spectrum"]["envelope_g"])
        self.nominal = {k: c["order"] for k, c in r["components"].items()}

    def test_without_notch_it_is_the_reference(self):
        from analysis import indicators
        self.assertEqual(rd.indicators_notched(self.env, self.rev, self.nominal, set()),
                         indicators(self.env, self.rev, self.nominal))

    def test_a_line_on_order_4_is_left_to_the_shaft(self):
        from analysis import indicators
        nominal = orders(rd.KAT_6203)
        rev = 100
        env = np.random.default_rng(3).uniform(.5, 1, 12*rev+1)*1e-3
        env[4*rev] = .05    # healthy K001: a lone line at exactly 4.000
        self.assertTrue(indicators(env, rev, nominal)["BSF"]["suspect"])
        notched = rd.indicators_notched(env, rev, nominal, rd.notch_keys(rd.KAT_6203))
        self.assertFalse(any(c["suspect"] for c in notched.values()))
        env[round(3.054*rev)] = .05     # an outer race line off the whole order stays
        notched = rd.indicators_notched(env, rev, nominal, rd.notch_keys(rd.KAT_6203))
        self.assertEqual([k for k, c in notched.items() if c["suspect"]], ["BPFO"])


DATA = os.environ.get("REAL_BEARING_DATA")


@unittest.skipUnless(DATA, "REAL_BEARING_DATA is not set")
class RealRecords(unittest.TestCase):
    def test_cwru_inner_race(self):
        rec = rd.load_cwru(Path(DATA)/"cwru"/"106.mat")
        x = rd.to_node_rate(rec["x"], rec["fs"])
        row = rd.evaluate(rec, x, rd.uniform(len(x), rec["rpm"]), rd.FIXED, "nominal", "fixed")
        self.assertIn("BPFI", row["suspects"].split())

    def test_paderborn_outer_race(self):
        rec = rd.load_paderborn(Path(DATA)/"paderborn"/"extracted"/"KA04"/"N15_M07_F10_KA04_1.mat")
        x = rd.to_node_rate(rec["x"], rec["fs"])
        row = rd.evaluate(rec, x, rd.measured(rec, len(x)), rd.FIXED, "measured", "fixed")
        self.assertEqual(row["suspects"], "BPFO")


if __name__ == "__main__":
    unittest.main()
