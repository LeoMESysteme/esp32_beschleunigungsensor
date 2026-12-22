"""Check the replay of real recordings on synthetic records, so no data set is needed.

    python -I test_replay_real.py        (under a minute, one process)
"""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np                                      # noqa: E402
from scipy import io, signal                            # noqa: E402
from scipy.io import wavfile                            # noqa: E402

import make_signals as ms                               # noqa: E402
import real_data as rd                                  # noqa: E402
import replay_real as rr                                # noqa: E402
from signals import impacts, simulate                   # noqa: E402
from test_make_signals import node, resonance           # noqa: E402

FAULTS = {"98": None, "106": "BPFI", "131": "BPFO", "145": "BPFO"}


def files(folder):
    """Four files in the CWRU format with a known fault, at 12 or 48 kHz and in odd levels."""
    for k, (name, part) in enumerate(FAULTS.items()):
        rpm, fs = 1772.0, rd.CWRU[name][0]
        x, _ = simulate(None, 10.1, rpm, rpm, 1, 40 + k, shaft_g=0.02)
        if part:
            x = x + 0.2*impacts(rd.orders(rd.CWRU_6205)[part], 10.1, rpm, rpm, slip_sigma=0.005,
                                band_limited=True, seed=40 + k)
        x = signal.resample_poly(x, fs//2000, 5)*(0.05, 30, 4, 1)[k]
        io.savemat(folder/f"{name}.mat", {f"X{int(name):03d}_DE_time": x[:, None],
                                          f"X{int(name):03d}RPM": np.array([[rpm]])})


class RealReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.root = Path(cls.folder.name)
        files(cls.root)
        cls.records = rr.RECORDS["cwru"]
        rr.RECORDS["cwru"] = [f"{n}.mat" for n in FAULTS]
        rr.write(cls.root/"out", {"cwru": cls.root})
        cls.manifest = json.loads((cls.root/"out"/"replay.json").read_text(encoding="utf-8"))
        cls.playlist = cls.manifest["playlists"][0]
        cls.rate, cls.pcm = wavfile.read(cls.root/"out"/"cwru.wav")
        cls.drive = cls.pcm[:, 0]/32767*cls.manifest["full_scale_g"]

    @classmethod
    def tearDownClass(cls):
        rr.RECORDS["cwru"] = cls.records
        cls.folder.cleanup()

    def test_level_and_manifest(self):
        self.assertEqual((self.rate, self.pcm.dtype), (48000, np.int16))
        starts = [round(r["at_s"]*ms.RATE) for r in self.playlist["records"]] + [len(self.drive)]
        for r, a, b in zip(self.playlist["records"], starts, starts[1:]):
            self.assertAlmostEqual(abs(self.drive[a:b]).max(), rr.PEAK_G, delta=0.1)
            self.assertEqual(r["geometry"], rd.CWRU_6205)
        gains = [r["gain"] for r in self.playlist["records"]]
        self.assertGreater(max(gains)/min(gains), 20)           # very different originals, same peak
        self.assertIn("licence", self.playlist)

    def test_same_verdicts_through_the_chain(self):
        # Slow and fast sensor clock, early and late start of the recording.
        for error, shift in ((0.013, 0.4), (-0.02, 14.0)):
            rows = rr.compare(node(self.drive, rate_error=error, shift=shift, noise=125e-6), self.playlist)
            for row, part in zip(rows, FAULTS.values()):
                self.assertTrue(row["same"], row)
                self.assertEqual(part in row["got"]["suspects"], part is not None)
                self.assertLess(max(map(abs, row["delta_db"].values())), 2.5)

    def test_bad_recordings_are_noticed(self):
        # Noise far above the damage: the verdicts must change, not pass.
        rows = rr.compare(node(self.drive*0.02, noise=2e-3), self.playlist)
        self.assertFalse(all(r.get("same") for r in rows[1:]))
        # Playback stopped after two of four records: the rest is reported as missing.
        rows = rr.compare(node(self.drive[:len(self.drive)//2]), self.playlist)
        self.assertEqual([r["got"] is None for r in rows], [False, False, True, True])

    def test_refusals(self):
        with self.assertRaisesRegex(ValueError, "CC BY-NC"):
            rr.write(self.root/"mixed", {"cwru": self.root, "paderborn": self.root})
        with self.assertRaisesRegex(ValueError, "not empty"):
            rr.write(self.root/"out", {"cwru": self.root})
        with self.assertRaisesRegex(ValueError, "peak"):
            rr.write(self.root/"loud", {"cwru": self.root}, peak_g=5)

    def test_response_correction(self):
        """With a resonance in the band, the corrected file gives the flat table motion back."""
        rec = rd.load_cwru(self.root/"131.mat")
        plant = resonance(2600, 6)
        f = np.linspace(10, 4900, 3000)
        _, h = signal.freqz(*plant, worN=f, fs=ms.RATE)
        plain, _, entry = rr.convert(rec, "131", "nominal", 1.0, 2.0)
        drive, _, fixed = rr.convert(rec, "131", "nominal", 1.0, 2.0, (f, abs(h), np.unwrap(np.angle(h))))
        self.assertEqual(entry["reference"], fixed["reference"])
        ff, a = signal.welch(signal.lfilter(*plant, drive), ms.RATE, nperseg=8192)
        _, b = signal.welch(plain, ms.RATE, nperseg=8192)
        band = (ff > 2000) & (ff < 4000)
        self.assertLess(abs(10*np.log10(a[band]/b[band])).max(), 1.0)


if __name__ == "__main__":
    unittest.main()
