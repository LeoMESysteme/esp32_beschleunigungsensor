"""Baseline v2 stage A: band group decoding (capture_xyz.py) and the band model (events.py)."""

import math
import unittest

from scripts import capture_xyz as cx
from tests.test_capture_xyz import Stream

try:
    import numpy as np
    from scripts import events
except ImportError:  # numpy lives in the project .venv
    np = None

WINDOW = 10000


def band_header(stream, index=0, phase=2, state=cx.BAND_DROP, learned=40, size=40):
    body = cx.BAND_HEADER_BODY.pack(cx.STATUS_BAND_HEADER, phase, state, 1, learned, 30, 3600,
                                    size, 3.0, 0.99, 0.1, 0.5, 6.0, 0, 0)
    return stream.frame(cx.STATUS, index, body)


def band_channel(stream, channel, index=0, verdict=cx.VERDICT_LEARNED, on=0.4, hi=0.3):
    inf = math.inf
    body = cx.BAND_CHANNEL_BODY.pack(cx.STATUS_BAND_CHANNEL, channel, verdict, 255,
                                     on, 0.35, -inf, -inf, 0.2, 0.01, 0.1, hi,
                                     math.nan, math.nan, 0)
    return stream.frame(cx.STATUS, index, body)


def band_group(stream, index=0, **kwargs):
    return band_header(stream, index) + b"".join(
        band_channel(stream, c, index, **kwargs) for c in range(cx.BAND_CHANNELS))


class BandGroupTest(unittest.TestCase):
    def test_groups_are_decoded_and_counted(self):
        stream = Stream()
        recording = (stream.monitor_info() + stream.stats() + band_group(stream)
                     + stream.stats(WINDOW) + band_group(stream, WINDOW) + stream.monitor_status())
        session = cx.Session()
        session.feed(recording)
        report = session.report()
        self.assertEqual((report["band_groups"], report["incomplete_band_groups"]), (2, 0))
        group = session.bands[0]
        self.assertEqual((group["phase"], group["drop"], group["fixed"]), ("armed", True, False))
        self.assertAlmostEqual(group["k"], 3.0)
        self.assertAlmostEqual(group["channels"][4]["hi"], 0.3)
        self.assertTrue(math.isnan(group["channels"][0]["reference"]))

    def test_hybrid_header_preserves_the_layout_and_identifies_the_learned_set(self):
        stream = Stream()
        recording = (stream.monitor_info() + stream.stats() + band_header(stream, state=64)
                     + b"".join(band_channel(stream, c) for c in range(cx.BAND_CHANNELS)))
        session = cx.Session()
        session.feed(recording)
        self.assertTrue(session.bands[0]["hybrid"])

    def test_frames_fit_older_parsers(self):
        # Older tools skip a non-final STATUS with a body of 41 to 104 bytes.
        for body in (cx.BAND_HEADER_BODY, cx.BAND_CHANNEL_BODY):
            self.assertGreaterEqual(body.size, 41)
            self.assertLessEqual(body.size, 104)
        self.assertEqual((cx.BAND_HEADER_BODY.size, cx.BAND_CHANNEL_BODY.size), (48, 60))

    def test_a_missing_channel_counts_as_incomplete(self):
        stream = Stream()
        recording = stream.monitor_info() + stream.stats() + band_header(stream)
        recording += b"".join(band_channel(stream, c) for c in range(8))
        recording += stream.stats(WINDOW) + band_group(stream, WINDOW)
        session = cx.Session()
        session.feed(recording)
        self.assertEqual(len(session.bands), 1)
        self.assertEqual(session.incomplete_bands, 1)

    def test_header_must_follow_its_stats_frame(self):
        stream = Stream()
        recording = stream.monitor_info() + stream.stats() + band_header(stream, WINDOW)
        with self.assertRaisesRegex(cx.CaptureError, "does not follow its STATS"):
            cx.Session().feed(recording)

    def test_thresholds_must_be_ordered(self):
        stream = Stream()
        recording = (stream.monitor_info() + stream.stats() + band_header(stream)
                     + band_channel(stream, 0, hi=0.5, on=0.4))
        with self.assertRaisesRegex(cx.CaptureError, "not ordered"):
            cx.Session().feed(recording)


def values(rms=0.2, jitter=0.0):
    """Nine channel values of one window: rms, peak, kurtosis per axis."""
    return np.array([rms + jitter, 1.0 + jitter, 3.0 + jitter] * 3, np.float32)


@unittest.skipIf(np is None, "numpy not installed")
class BandModelTest(unittest.TestCase):
    def run_windows(self, model, rows, first=0):
        for number, row in enumerate(rows, first):
            model.begin_window(number, False)
            model.judge(row, None)
            model.learn_window(row, number)
        return model

    def test_hybrid_band_request_keeps_short_horizons_exact_and_uses_hourly_blocks(self):
        from scripts.research.compact_learned_set import BinBlocks

        series = np.linspace(1, 2, 3601, dtype=np.float32)
        hybrid = events.Band(events.Settings(horizon_s=3600), hybrid=True)
        exact = events.Band(events.Settings(horizon_s=3600))
        prototype = BinBlocks(8, 3600, 3600, 320)
        prototype.extend(series)
        for value in series:
            hybrid.rings[0].append(value)
            exact.rings[0].append(value)
        hybrid.request(3601)
        exact.request(3601)
        np.testing.assert_array_equal(hybrid.job["stats"][0], exact.job["stats"][0])

        hybrid.settings.horizon_s = exact.settings.horizon_s = 3601
        hybrid.job = exact.job = None
        hybrid.request(3602)
        exact.request(3602)
        expected = events.band_stats(prototype.values(3601), hybrid.settings.quantile)
        np.testing.assert_array_equal(hybrid.job["stats"][0], expected)
        self.assertNotEqual(hybrid.job["stats"][0][0], exact.job["stats"][0][0])

    def test_hybrid_band_keeps_the_latest_full_raw_hour_at_a_block_boundary(self):
        series = np.concatenate((np.ones(3600, np.float32), np.full(3600, 3.0, np.float32)))
        model = events.Band(events.Settings(horizon_s=7200), hybrid=True)
        for value in series:
            model.rings[0].append(value)
        model.request(7200)
        self.assertEqual(model.job["stats"][0][3], np.float32(3.0))

    def test_quantile_matches_numpy_linear(self):
        rng = np.random.default_rng(3)
        for count in (1, 2, 31, 100):
            data = rng.normal(size=count).astype(np.float32)
            ordered = np.sort(data)
            for q in (0.5, 0.99, np.float32(1) - np.float32(0.99)):
                expected = np.quantile(data.astype(np.float64), float(np.float32(q)))
                self.assertAlmostEqual(float(events.quantile32(ordered, q)), expected, places=6)

    def test_arms_two_windows_after_the_learning_time(self):
        model = events.Band(events.Settings(k=3.0, learn_s=30))
        rng = np.random.default_rng(4)
        rows = [values(jitter=float(rng.uniform(0, 0.01))) for _ in range(40)]
        for number, row in enumerate(rows):
            model.begin_window(number, False)
            # Requested at window 29 (the 30th learned window), applied at window 31.
            self.assertEqual(model.ready(), number >= 31, number)
            model.judge(row, None)
            model.learn_window(row, number)
        self.assertGreaterEqual(model.size, 30)

    def test_thresholds_follow_the_design(self):
        model = events.Band(events.Settings(k=3.0, learn_s=30, floor=(0.1, 0.5, 6.0)))
        rows = [values(jitter=0.001 * (i % 10)) for i in range(40)]
        self.run_windows(model, rows)
        c = 0  # x rms: values 0.200 to 0.209
        self.assertAlmostEqual(float(model.lo[c]), 0.2, places=4)
        self.assertAlmostEqual(float(model.hi[c]), 0.209, places=4)
        margin = 3 * float(model.spread[c])
        self.assertAlmostEqual(float(model.on[c]), float(model.hi[c]) + margin, places=6)
        self.assertAlmostEqual(float(model.off[c]), float(model.hi[c]) + margin / 2, places=6)
        self.assertAlmostEqual(float(model.drop_on[c]), float(model.lo[c]) - margin, places=6)
        self.assertEqual(float(model.on[2]), 6.0)  # kurtosis 3: the floor wins
        self.assertEqual(float(model.drop_on[2]), -np.inf)  # and it is below its floor

    def test_continuous_mode_skips_values_outside_the_end_lines(self):
        model = events.Band(events.Settings(k=3.0, learn_s=30))
        self.run_windows(model, [values(jitter=0.001 * (i % 10)) for i in range(40)])
        sizes = [len(ring) for ring in model.rings]
        loud = values(rms=5.0)
        model.begin_window(40, False)
        model.judge(loud, None)
        self.assertTrue(model.verdicts[0] & events.VERDICT_OUTSIDE)
        model.learn_window(loud, 40)
        self.assertEqual(len(model.rings[0]), sizes[0])  # rms outside: not learned
        self.assertEqual(len(model.rings[1]), sizes[1] + 1)  # peak inside: learned

    def test_fixed_mode_stops_learning_once_armed(self):
        model = events.Band(events.Settings(k=3.0, learn_s=30, fixed=True))
        self.run_windows(model, [values(jitter=0.001 * (i % 10)) for i in range(40)])
        self.assertTrue(model.ready())
        learned = model.learned
        self.run_windows(model, [values()] * 5, first=40)
        self.assertEqual(model.learned, learned)

    def test_a_held_band_applies_after_the_event(self):
        model = events.Band(events.Settings(k=3.0, learn_s=30))
        self.run_windows(model, [values(jitter=0.001 * (i % 10)) for i in range(39)])
        model.request(39)
        job = model.job
        model.begin_window(41, True)  # due, but an event holds the band
        self.assertIs(model.job, job)
        model.begin_window(42, False)
        self.assertIsNone(model.job)

    def test_a_restored_band_arms_at_once_and_waits_for_a_full_learning_time(self):
        trained = events.Band(events.Settings(k=3.0, learn_s=30))
        self.run_windows(trained, [values(jitter=0.001 * (i % 10)) for i in range(40)])
        group = {"set_size": trained.size, "channels": [
            {name: float(getattr(trained, name)[c]) for name in ("center", "spread", "lo", "hi")}
            for c in range(events.CHANNELS)]}
        model = events.Band(events.Settings(k=3.0, learn_s=30))
        model.restore(group)
        model.begin_window(0, False)
        self.assertTrue(model.ready())
        np.testing.assert_array_equal(model.on, trained.on)
        quiet = [values(jitter=0.0005 * (i % 10)) for i in range(29)]
        self.run_windows(model, quiet)
        self.assertIsNone(model.job)  # no request before 30 new learned windows
        self.assertTrue(model.restored)
        self.run_windows(model, [values()] * 3, first=29)
        self.assertFalse(model.restored)  # requested at window 29, applied at window 31
        self.assertEqual(model.basis, 30)

    def test_a_short_recompute_does_not_replace_a_restored_band(self):
        model = events.Band(events.Settings(k=3.0, learn_s=30))
        model.restore({"set_size": 40, "channels": [
            {"center": 1.0, "spread": 0.1, "lo": 0.9, "hi": 1.1}] * events.CHANNELS})
        self.run_windows(model, [values()] * 5)
        model.request(5)  # as after a horizon or quantile change
        model.begin_window(7, False)
        self.assertIsNone(model.job)
        self.assertEqual(float(model.center[0]), 1.0)


if __name__ == "__main__":
    unittest.main()
