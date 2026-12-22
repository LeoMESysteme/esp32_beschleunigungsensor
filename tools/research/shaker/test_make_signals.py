"""Run the replay files in memory through a model of the sensor and the node's own resampler.

    python -I test_make_signals.py        (about a minute, one process)
"""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2]))

import numpy as np                                      # noqa: E402
from scipy import signal                                # noqa: E402
from scipy.io import wavfile                            # noqa: E402

import make_signals as ms                               # noqa: E402
from scripts import window_stats                        # noqa: E402

TAPS = window_stats.header_taps()


def node(drive_g, *, rate_error=0.013, noise=110e-6, shift=0.37, plant=None, seed=0, range_g=4):
    """Drive in g at 48 kHz to the 10 kHz axis in g that the firmware computes.

    The sensor clock is 1.3 % fast, inside the +-2 % of the datasheet. The Z axis has
    110 ug/sqrt(Hz) typical noise, 1 g of gravity and 16 bit counts. plant is an optional
    (b, a) filter at 48 kHz for the shaker.
    """
    x = np.r_[np.zeros(round(shift*ms.RATE)), drive_g, np.zeros(ms.RATE//2)]
    if plant is not None:
        x = signal.lfilter(*plant, x)
    fine = signal.resample_poly(x, 4, 1).astype(np.float32)
    rate = window_stats.INPUT_RATE_HZ*(1 + rate_error)
    at = np.arange(int(len(x)/ms.RATE*rate))*(4*ms.RATE/rate)
    k = at.astype(np.int64)
    y = fine[k] + (at - k)*(fine[k + 1] - fine[k])
    y += 1 + np.random.default_rng(seed).normal(0, noise*np.sqrt(window_stats.INPUT_RATE_HZ/2), len(y))
    lsb = 0.061e-3*(range_g//2)
    counts = np.clip(np.round(y/lsb), -32768, 32767)
    return window_stats.resample(counts, TAPS, lsb)


def resonance(f0, q, rate=ms.RATE):
    """Second order peak (unity at low frequency) as a stand-in for shaker and plate."""
    w = 2*np.pi*f0
    return signal.bilinear([w*w], [1, w/q, w*w], rate)


class Replay(unittest.TestCase):
    def test_list_through_the_chain(self):
        level = ms.full_scale()
        print()
        for case in ms.test_list():
            with self.subTest(case["name"]):
                left, right, entry = ms.build(case, level)
                m = entry["peaks"]
                line = (f"{case['name']:18s} {m['displacement_m']*1e3:6.3f} mm {m['velocity_ms']*1e3:6.1f} mm/s "
                        f"{m['acceleration_g']:5.2f} g {m['force_n']:5.2f} N")
                self.assertLess(m["displacement_m"], 1.25e-3)
                self.assertLess(m["velocity_ms"], 0.5)
                self.assertLess(m["force_n"], 30)
                self.assertLess(m["acceleration_g"], level)
                self.assertLess(abs(left[:10]).max(), 1e-4)
                self.assertLess(abs(left[-10:]).max(), 1e-4)
                if case["kind"] != "bearing":
                    print(line)
                    continue
                x = node(left, seed=case["seed"])
                growth = case["name"] == "growth-outer"
                for mode in ("remove",) if growth else ("keep", "remove"):
                    results = ms.evaluate(x, entry, mode)
                    self.assertTrue(all(r["quality"]["state"] == "ok" for r in results))
                    found = [ms.suspects(r) for r in results]
                    if growth:
                        self.assertEqual(len(found), 11)
                        self.assertEqual(found[:3], [[]]*3)
                        self.assertEqual(found[-4:], [["BPFO"]]*4)
                        self.assertTrue(all(f in ([], ["BPFO"]) for f in found))
                    elif case["judged"]:
                        self.assertEqual(found, [case["expect"]]*2)
                    else:                   # 0.02 g is at the limit: a miss is fine, a wrong part is not
                        self.assertTrue(all(f in ([], case["expect"]) for f in found))
                scores = [max(c["score_db"] for c in r["components"].values()) for r in results]
                names = [",".join(f) or "-" for f in found]
                print(f"{line}  top score {' '.join(f'{s:.1f}' for s in scores)} dB  {' '.join(names)}")

    def test_unbalance_line(self):
        case = next(c for c in ms.test_list() if c["name"].startswith("unbalance"))
        left, _, entry = ms.build(case, ms.full_scale())
        s = ms.evaluate(node(left), entry)[0]["spectrum"]
        raw = np.array(s["raw_g"])
        self.assertAlmostEqual(np.argmax(raw)*s["step"], 1, delta=0.02)
        self.assertAlmostEqual(raw.max(), 0.3, delta=0.03)

    def test_highpass_and_limits(self):
        level = ms.full_scale()
        self.assertEqual(level, 2.0)
        self.assertLess(ms.full_scale(moving_kg=1.67), level)
        t = np.arange(4*ms.RATE)/ms.RATE
        window = signal.windows.tukey(len(t), 0.5)
        x = window*np.sin(2*np.pi*50*t)
        m = ms.motion(x)
        self.assertAlmostEqual(m["displacement_m"], ms.G/(2*np.pi*50)**2, delta=2e-6)
        self.assertAlmostEqual(m["velocity_ms"], ms.G/(2*np.pi*50), delta=5e-4)
        for bad in (window*np.sin(2*np.pi*8*t), 2.1*x):       # stroke, level
            with self.assertRaises(ValueError):
                ms.check_limits(bad, bad, level)
        with self.assertRaises(ValueError):                    # 3 g impacts
            ms.build(ms.bearing("loud", 3, "BPFO", 3.0), level)
        left, _, _ = ms.build(ms.bearing("h", 3, shaft_g=0.3, rpm=(300, 300)), level)
        f, p = signal.welch(left, ms.RATE, nperseg=ms.RATE)
        self.assertLess(p[f == 5][0], 1e-6*0.3**2)             # the 5 Hz shaft line is gone

    def test_pulse_track(self):
        _, right, entry = ms.build(ms.bearing("p", 5), ms.full_scale())
        k = np.flatnonzero((right[:-1] < 0.45) & (right[1:] >= 0.45))
        times = (k + (0.45 - right[k])/(right[k + 1] - right[k]))/ms.RATE
        np.testing.assert_allclose(times, entry["pulses_s"], atol=2e-6)
        self.assertGreaterEqual(right.min(), 0)

    def test_response_and_inverse(self):
        level = ms.full_scale()
        noise = next(c for c in ms.test_list() if c["kind"] == "noise")
        left, _, entry = ms.build(noise, level)
        plant = resonance(2600, 6)                             # +15.6 dB inside the envelope band
        f, h, phase, coherence = ms.estimate_response(node(left, plant=plant), left, entry)
        _, truth = signal.freqz(*plant, worN=f, fs=ms.RATE)
        use = (f > 100) & (f < 4400)
        error = 20*np.log10(h[use]/abs(truth[use]))
        print(f"\nresponse error {error.min():.2f} to {error.max():.2f} dB, coherence from {coherence[use].min():.2f}")
        self.assertLess(abs(error).max(), 1.5)

        case = ms.bearing("o", 6, "BPFO", 0.1)
        drive, _, entry = ms.build(case, level, (f, h, phase))
        target, _, _ = ms.build(case, level)
        got = signal.lfilter(*plant, drive)
        # The estimate has no absolute delay, so compare spectra.
        ff, a = signal.welch(got, ms.RATE, nperseg=8192)
        _, b = signal.welch(target, ms.RATE, nperseg=8192)
        band = (ff > 2000) & (ff < 4000)
        ripple = 10*np.log10(a[band]/b[band])
        print(f"after correction {ripple.min():.2f} to {ripple.max():.2f} dB in 2 to 4 kHz")
        self.assertLess(abs(ripple).max(), 1.5)
        self.assertEqual([ms.suspects(r) for r in ms.evaluate(node(drive, plant=plant), entry)], [["BPFO"]]*2)

        # A deep notch must not turn into a large drive.
        f = np.linspace(20, 4500, 500)
        h = np.where(abs(f - 3000) < 100, 0.001, 1.0)
        x = np.sin(2*np.pi*3000*np.arange(ms.FS)/ms.FS)
        self.assertLess(abs(ms.inverse(x, (f, h, 0*f))).max(), 10**(12.1/20))

    def test_files_and_blind_key(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            cases = ms.blind_list(5, 99)
            with self.assertRaises(ValueError):
                ms.write(folder/"b", cases, key=folder/"b"/"key.json")
            digest = ms.write(folder/"b", cases, key=folder/"sealed"/"key.json", secret_seed=99)
            public = (folder/"b"/"manifest.json").read_text()
            for word in ("truth", "expect", "level_g", "order", "slip", "peaks", "secret_seed", "BPF"):
                self.assertNotIn(word, public)
            self.assertEqual(json.loads(public)["key_sha256"], digest)
            sealed = (folder/"sealed"/"key.json").read_bytes()
            self.assertEqual(hashlib.sha256(sealed).hexdigest(), digest)
            key = {e["name"]: e["truth"] for e in json.loads(sealed)["files"]}
            self.assertEqual(len({p.stat().st_size for p in (folder/"b").glob("*.wav")}), 1)
            for entry in json.loads(public)["files"]:
                rate, pcm = wavfile.read(folder/"b"/f"{entry['name']}.wav")
                self.assertEqual((rate, pcm.dtype, pcm.shape[1]), (48000, np.int16, 2))
                x = node(pcm[:, 0]/32767*entry["full_scale_g"], seed=4)
                truth = key[entry["name"]]
                self.assertEqual([ms.suspects(r) for r in ms.evaluate(x, entry)], [truth["expect"]]*2, truth)


if __name__ == "__main__":
    unittest.main()
