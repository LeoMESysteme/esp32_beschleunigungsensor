"""First threshold crossing of the 100 ms fast path (sensor node plan, package C)."""

import unittest

try:
    import numpy as np
    from scripts import events
except ImportError:  # numpy lives in the project .venv
    np = None

CHUNK = 1000


def stream(length=3 * CHUNK, noise=0.0, seed=5):
    rng = np.random.default_rng(seed)
    return [rng.normal(0.0, noise, length) if noise else np.zeros(length) for _ in range(3)]


@unittest.skipIf(np is None, "numpy not installed")
class FirstCrossingTest(unittest.TestCase):
    means = [0.0, 0.0, 0.0]
    on = np.array([0.5, 0.5, 0.5])

    def test_impulse_on_the_first_sample_of_a_chunk(self):
        values = stream()
        values[1][CHUNK] = 0.8
        self.assertEqual(events.first_crossing(values, self.means, self.on, CHUNK), (CHUNK, 1))

    def test_impulse_on_the_last_sample_of_a_chunk(self):
        values = stream()
        values[0][2 * CHUNK - 1] = -0.9  # a negative swing counts like a positive one
        self.assertEqual(events.first_crossing(values, self.means, self.on, CHUNK),
                         (2 * CHUNK - 1, 0))

    def test_a_crossing_belongs_to_its_own_chunk_at_a_boundary(self):
        values = stream()
        values[2][CHUNK - 1] = 0.7
        self.assertIsNone(events.first_crossing(values, self.means, self.on, CHUNK))
        self.assertEqual(events.first_crossing(values, self.means, self.on, 0), (CHUNK - 1, 2))

    def test_quiet_noise_does_not_cross(self):
        values = stream(noise=0.05)
        for first in range(0, 3 * CHUNK, CHUNK):
            self.assertIsNone(events.first_crossing(values, self.means, self.on, first))

    def test_repeated_crossings_keep_the_earliest(self):
        values = stream()
        for index, axis in ((CHUNK + 600, 0), (CHUNK + 250, 2), (CHUNK + 900, 1)):
            values[axis][index] = 1.0
        self.assertEqual(events.first_crossing(values, self.means, self.on, CHUNK),
                         (CHUNK + 250, 2))

    def test_the_threshold_itself_does_not_cross(self):
        values = stream()
        values[0][CHUNK + 10] = 0.5
        self.assertIsNone(events.first_crossing(values, self.means, self.on, CHUNK))

    def test_the_window_mean_is_the_reference(self):
        values = stream()
        values[0][:] = 2.0
        values[0][CHUNK + 5] = 2.6
        self.assertEqual(events.first_crossing(values, [2.0, 0.0, 0.0], self.on, CHUNK),
                         (CHUNK + 5, 0))

    def test_crossing_exists_exactly_when_the_chunk_peak_triggers(self):
        rng = np.random.default_rng(7)
        for trial in range(50):
            values = stream(noise=0.15, seed=trial)
            means = list(rng.normal(0.0, 0.05, 3))
            peaks = events.chunk_peaks(values, means, CHUNK)
            crossing = events.first_crossing(values, means, self.on, CHUNK)
            self.assertEqual(crossing is not None, bool((peaks > self.on).any()), trial)


if __name__ == "__main__":
    unittest.main()
