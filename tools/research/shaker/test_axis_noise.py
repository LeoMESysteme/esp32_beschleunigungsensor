"""python -I test_axis_noise.py   White noise of a known density comes out as that density, a moved axis stands out."""
from pathlib import Path
import sys
import unittest

import numpy as np
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axis_noise import FREQUENCIES, G, density      # noqa: E402

FS, SCALE = 26_800, .061e-3*G


class AxisNoise(unittest.TestCase):
    def test_density(self):
        rng = np.random.default_rng(1)
        known = np.array([75, 75, 110])
        counts = rng.standard_normal((60*FS, 3))*known*1e-6*np.sqrt(FS/2)*G/SCALE
        for row, want in zip(density(counts, FS, SCALE), known):
            np.testing.assert_allclose(row, want, rtol=.15)
        shake = signal.sosfilt(signal.butter(2, (80, 160), "bandpass", fs=FS, output="sos"), rng.standard_normal(len(counts)))
        counts[:, 2] += shake*500e-6*np.sqrt(FS/2)*G/SCALE       # 500 µg/√Hz between 80 and 160 Hz
        moved = density(counts, FS, SCALE)
        self.assertAlmostEqual(moved[2][FREQUENCIES.index(100)], np.hypot(500, 110), delta=60)
        self.assertLess(moved[2][FREQUENCIES.index(3500)], 130)
        self.assertLess(max(moved[0]), 90)


if __name__ == "__main__":
    unittest.main()
