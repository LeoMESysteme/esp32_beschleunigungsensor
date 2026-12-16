"""Frequency-band shadow channels: band arithmetic, shadow judgement and the frame proposal."""

from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import capture_xyz, events, window_stats  # noqa: E402
from scripts.research import band_energy as be  # noqa: E402
from tests.test_band_v2 import band_group  # noqa: E402
from tests.test_capture_xyz import Stream  # noqa: E402

try:  # on branch research/stage-c-prototype until that is merged
    from scripts.research import stage_c
except ImportError:
    stage_c = None

F32 = np.float32
EDGES = be.MOUNTS["machine"]


def sine(hz, amplitude, seconds=3, offset=0.0):
    t = np.arange(seconds * be.RATE) / be.RATE
    return offset + amplitude * np.sin(2 * np.pi * hz * t)


class SpectrumTest(unittest.TestCase):
    def test_fft_matches_numpy(self):
        rng = np.random.default_rng(1)
        rows = rng.normal(0, 1, (3, be.N)).astype(F32)
        re, im = be.fft32(rows)
        exact = np.fft.rfft(rows.astype(np.float64), axis=1)
        self.assertEqual((re.dtype, im.dtype), (F32, F32))
        self.assertLess(np.abs(re + 1j * im - exact).max() / np.abs(exact).max(), 1e-6)

    def test_segments_belong_to_the_window_they_end_in(self):
        members = be.window_segments(4)
        self.assertEqual(len(members[0]), 3)
        self.assertTrue(all(len(m) in (4, 5) for m in members[1:]))
        self.assertEqual(np.concatenate(members).tolist(), list(range(sum(map(len, members)))))
        values = sine(700, 1, 4)
        for w, member in enumerate(members):
            self.assertEqual(window_stats.welch_amplitude(values, w * be.WINDOW, be.WINDOW)[1],
                             len(member))

    def test_bands_share_edges_and_avoid_gravity(self):
        for edges in be.MOUNTS.values():
            bins = be.band_bins(edges)
            self.assertEqual(len(bins), be.BANDS)
            self.assertTrue(all(a[1] == b[0] for a, b in zip(bins, bins[1:])))
            self.assertGreaterEqual(bins[0][0], 2)
            for (first, end), low, high in zip(bins, edges, edges[1:]):
                width = be.RATE / be.N
                self.assertTrue(low <= first * width < low + width)
                self.assertTrue(high - width <= (end - 1) * width < high)
        for bad in ((10, 20, 30, 40), (0, 20, 30, 40, 50), (10, 10, 30, 40, 50),
                    (10, 20, 30, 40, 5100)):
            with self.assertRaises(ValueError):
                be.band_bins(bad)

    def test_sine_shows_as_its_rms_in_one_band(self):
        quiet = np.zeros(3 * be.RATE)
        for band, hz in enumerate((100, 500, 1700, 3000)):
            result = be.spectral([sine(hz, 0.5, offset=9.81), quiet, quiet], EDGES)
            x = result.values[1, :be.BANDS]
            self.assertAlmostEqual(float(x[band]), 0.5 / np.sqrt(2), delta=2e-4)
            self.assertLess(np.delete(x, band).max(), 2e-3)
            self.assertAlmostEqual(int(result.peak_bin[1, 0]) * be.RATE / be.N, hz, delta=1.3)
        self.assertEqual(result.values[1, be.BANDS:].max(), 0)

    def test_band_squares_add_up_to_the_signal_power(self):
        rng = np.random.default_rng(2)
        noise = rng.normal(0, 0.05, 20 * be.RATE)
        powers = be.segment_power(noise)
        total = np.add.accumulate(powers, axis=0, dtype=F32)[-1]
        full = be.bands_from_power(total, len(powers), [(1, be.BINS - 1)])[0]
        self.assertAlmostEqual(float(full) / 0.05, 1, delta=0.01)
        parts = be.bands_from_power(total, len(powers), [(1, 300), (300, be.BINS - 1)])
        self.assertAlmostEqual(float((parts ** 2).sum() / full ** 2), 1, delta=1e-5)

    def test_matches_the_float64_reference_under_gravity(self):
        rng = np.random.default_rng(3)
        axes = [rng.normal(offset, 0.05, 3 * be.RATE) for offset in (0, 9.81, -9.81)]
        power = be.spectral(axes, EDGES).values
        segments = be.spectral(axes, EDGES, "segments").values
        np.testing.assert_allclose(segments, power, rtol=3e-6)
        for axis in range(3):
            for w in range(3):
                exact, _ = window_stats.welch_amplitude(axes[axis], w * be.WINDOW, be.WINDOW)
                reference = [np.sqrt((exact[a:b] ** 2).sum() / 3) for a, b in be.band_bins(EDGES)]
                np.testing.assert_allclose(power[w, axis * be.BANDS:(axis + 1) * be.BANDS],
                                           reference, rtol=3e-5)


class ShadowTest(unittest.TestCase):
    def rows(self, windows=400, channels=9, seed=4):
        return np.random.default_rng(seed).lognormal(-3, 0.05, (windows, channels)).astype(F32)

    def test_equals_stage_a_without_floors_and_drops(self):
        rows = self.rows()
        rows[200:203, 4] *= 3
        settings = events.Settings(k=3.0, learn_s=60, horizon_s=120, drop=False, floor=(0, 0, 0))
        stage_a = events.Band(settings, hybrid=True)
        shadow = be.ShadowBand(9, learn_s=60, horizon_s=120)
        for number, row in enumerate(rows):
            in_event = 300 <= number < 310
            stage_a.begin_window(number, in_event)
            stage_a.judge(row, None)
            above, outside, learned = shadow.step(row, number, in_event)
            if not in_event:
                stage_a.learn_window(row, number)
            v = stage_a.verdicts
            np.testing.assert_array_equal(above, (v & events.VERDICT_ABOVE) > 0)
            np.testing.assert_array_equal(outside, (v & events.VERDICT_OUTSIDE) > 0)
            np.testing.assert_array_equal(learned, (v & events.VERDICT_LEARNED) > 0)
            np.testing.assert_array_equal(shadow.on, stage_a.on)
            np.testing.assert_array_equal(shadow.off, stage_a.off)
        self.assertTrue(shadow.armed)
        self.assertEqual(shadow.learned, stage_a.learned)

    def test_relative_floor_and_event_gate(self):
        rows = self.rows(100, 2)
        band = be.ShadowBand(2, learn_s=30, rel_floor=1.0)
        for number, row in enumerate(rows):
            band.step(row, number)
        center = band.stats[:, 0]
        np.testing.assert_allclose(band.on, 2 * center, rtol=1e-6)
        np.testing.assert_allclose(band.off, 1.5 * center, rtol=1e-6)
        learned = band.learned
        above, outside, learn = band.step(3 * center, 100, in_event=True)
        self.assertTrue(above.all() and outside.all())
        self.assertFalse(learn.any())
        self.assertEqual(band.learned, learned)

    def test_trend_reports_a_step_and_stays_quiet_without_one(self):
        rows = self.rows(900, 12)
        notices, _ = be.run_trend(rows, 300)
        self.assertEqual(notices, [])
        rows[500:, 7] *= F32(1.4)
        notices, _ = be.run_trend(rows, 300)
        self.assertEqual([(c, d) for _, c, d in notices], [(7, 1)])
        self.assertLess(notices[0][0], 600)

    @unittest.skipIf(stage_c is None, "stage C prototype not merged yet")
    def test_trend_equals_stage_c(self):
        rows = self.rows(1500, 9)
        rows[700:1000, 3] *= F32(1.5)
        rows[800:, 5] *= F32(0.6)
        _, expected, _ = stage_c.run_stage_c(rows, stage_c.Params(learn_s=300))
        notices, _ = be.run_trend(rows, 300)
        self.assertTrue(expected)
        self.assertEqual(notices, [(n.window, n.channel, n.direction) for n in expected])


class FrameTest(unittest.TestCase):
    def test_value_frame_round_trip(self):
        values = np.arange(12, dtype=F32) / 7
        above = np.arange(12) == 11
        body = be.pack_values(1, 1, 5, (above, above, ~above, np.zeros(12, bool)), values,
                              (12, 700, 2048), (0.1, 0.2, 0.3))
        fields = be.unpack_values(body)
        np.testing.assert_array_equal(fields["values"], values)
        self.assertEqual((fields["above"], fields["learned"]), (1 << 11, (1 << 11) - 1))
        self.assertEqual(fields["peak_bin"], (12, 700, 2048))

    def test_existing_parser_skips_both_frames(self):
        for size in (be.VALUES_BODY.size, be.CHANNEL_BODY.size):
            self.assertTrue(41 <= size <= 104)  # limits of capture_xyz.py and xyz-live.html
        stream = Stream()
        group = stream.monitor_info() + stream.stats() + band_group(stream)
        shadow = b"".join(stream.frame(capture_xyz.STATUS, 0, body) for body in (
            be.VALUES_BODY.pack(be.STATUS_SHADOW_VALUES, *[0] * 26),
            be.CHANNEL_BODY.pack(be.STATUS_SHADOW_CHANNEL, *[0] * 15)))
        self.assertEqual(len(shadow), be.stream_cost()["values_and_one_channel_per_s"])
        session = capture_xyz.Session()
        session.feed(group + shadow + stream.stats(be.WINDOW) + band_group(stream, be.WINDOW)
                     + stream.monitor_status())
        report = session.report()
        self.assertEqual((report["band_groups"], report["incomplete_band_groups"]), (2, 0))


if __name__ == "__main__":
    unittest.main()
