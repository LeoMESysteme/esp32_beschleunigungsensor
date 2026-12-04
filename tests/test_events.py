import unittest

try:
    import numpy as np
    from scripts import capture_xyz, events
except ImportError:  # numpy lives in the project .venv
    np = None

WINDOW = 10000


def stats(rms=0.02, peak=0.08, kurtosis=3.0, jitter=0.0):
    axis = {"mean": 0.0, "min": -peak, "max": peak, "rms": rms + jitter, "peak": peak + jitter,
            "kurtosis": kurtosis + jitter}
    return {"axes": {name: dict(axis) for name in ("x", "y", "z")}}


def quiet_windows(count, first=0):
    rng = np.random.default_rng(1)
    return [((first + i) * WINDOW, stats(jitter=float(np.float32(rng.uniform(0, 0.004)))))
            for i in range(count)]


def signal(windows, spikes=()):
    """Reference 10 kHz values: quiet noise below every peak threshold plus spikes."""
    length = (windows[-1][0] + WINDOW) if windows else 0
    values = [np.zeros(length) for _ in range(3)]
    for axis, index, value in spikes:
        values[axis][index] = value
    return values


def event(kind, flags, axis, feature, event_id, index, model, threshold, value, raw_first,
          raw_end=0):
    channel = axis * 3 + feature
    return {"kind": kind, "flags": flags, "axis": axis, "feature": feature, "id": event_id,
            "value": float(np.float32(value)), "median": float(model.median[channel]),
            "mad": float(model.mad[channel]),
            "threshold": float(getattr(model, threshold)[channel]), "raw_first": raw_first,
            "raw_end": raw_end, "index": index, "timestamp_us": 0}


@unittest.skipIf(np is None, "numpy not installed")
class EventModelTest(unittest.TestCase):
    def setUp(self):
        self.settings = events.Settings(learn_s=120)

    def learned(self, windows):
        model = events.Baseline(self.settings)
        for _, window in windows:
            model.learn(events.window_values(window))
        return model

    def test_median_matches_numpy(self):
        for values in ([3.0, 1.0, 2.0], [4.0, 1.0, 3.0, 2.0], [0.1, 0.2]):
            self.assertEqual(events.median32(values), np.float32(np.median(np.float32(values))))

    def test_baseline_needs_two_minutes_and_the_learning_time(self):
        model = self.learned(quiet_windows(119))
        self.assertEqual(len(model.ring), 1)
        self.assertFalse(model.ready())
        model.learn(events.window_values(stats()))
        self.assertTrue(model.ready())
        # Floors apply while the spread is small: rms 0.1, peak 0.5, kurtosis 6 trigger levels.
        self.assertEqual(model.on[0], np.float32(0.1))
        self.assertEqual(model.on[1], np.float32(0.5))
        self.assertEqual(model.on[2], np.float32(6.0))
        self.assertEqual(model.off[1], np.float32(0.8) * np.float32(0.5))

    def test_thresholds_follow_median_and_mad(self):
        model = events.Baseline(events.Settings(k=2.0, floor=(0.0, 0.0, 0.0)))
        model.ring.extend(np.full(9, v, np.float32) for v in (1.0, 2.0, 4.0))
        model.minute = [np.zeros(9, np.float32)] * 59
        model.learn(np.zeros(9, np.float32))  # adds a minute of zeros: ring 1, 2, 4, 0
        self.assertEqual(model.median[0], np.float32(1.5))
        self.assertEqual(model.mad[0], np.float32(1.0))
        self.assertAlmostEqual(float(model.on[0]), 1.5 + 2 * 1.4826, places=5)
        self.assertAlmostEqual(float(model.off[0]), 1.5 + 1.4826, places=5)

    def window_event(self):
        windows = quiet_windows(120)
        model = self.learned(windows)
        loud = stats(rms=0.5)
        windows.append((120 * WINDOW, loud))
        start = event(1, 0, 0, 0, 1, 120 * WINDOW, model, "on", 0.5, 118 * WINDOW)
        windows += quiet_windows(3, first=121)
        end = event(2, 0, 0, 0, 1, 123 * WINDOW, model, "off", 0.5, 118 * WINDOW, 123 * WINDOW)
        return windows, [start, end]

    def test_window_trigger_and_end_match_the_model(self):
        windows, frames = self.window_event()
        model, result = events.replay(windows, signal(windows), frames, self.settings)
        self.assertEqual((result["window_triggers"], result["ends"]), (1, 1))
        self.assertEqual(model.learned, 121)  # 120 before, 1 after: the trigger and event windows do not learn

    def test_missed_and_wrong_triggers_fail(self):
        windows, frames = self.window_event()
        with self.assertRaisesRegex(events.CheckError, "Missed window trigger"):
            events.replay(windows, signal(windows), frames[1:], self.settings)
        frames[0]["threshold"] *= 1.01
        with self.assertRaisesRegex(events.CheckError, "threshold"):
            events.replay(windows, signal(windows), frames, self.settings)

    def test_event_that_does_not_end_when_quiet_fails(self):
        windows, frames = self.window_event()
        with self.assertRaisesRegex(events.CheckError, "did not end"):
            events.replay(windows, signal(windows), frames[:1], self.settings)

    def test_fast_path_trigger_from_a_100_ms_peak(self):
        windows = quiet_windows(124)
        model = self.learned(windows[:121])
        spike = 121 * WINDOW + 3 * 1000 + 17
        reference = signal(windows, [(2, spike, 0.9)])
        windows[121][1]["axes"]["z"]["peak"] = 0.9  # the window sees the spike too
        start = event(1, 1, 2, 1, 1, 121 * WINDOW + 3000, model, "on", 0.9, 121 * WINDOW - 17000)
        end = event(2, 1, 2, 1, 1, 124 * WINDOW, model, "off", 0.9, start["raw_first"],
                    124 * WINDOW)
        _, result = events.replay(windows, reference, [start, end], self.settings)
        self.assertEqual((result["fast_triggers"], result["ends"]), (1, 1))
        with self.assertRaisesRegex(events.CheckError, "Missed fast-path trigger"):
            events.replay(windows, reference, [], self.settings)


@unittest.skipIf(np is None, "numpy not installed")
class EventRawTest(unittest.TestCase):
    def test_event_raw_matches_the_reference_within_one_count(self):
        session = capture_xyz.Session()
        reference = [np.arange(1000) * events.window_stats.M_S2_PER_COUNT for _ in range(3)]
        counts = np.stack([np.arange(100, 600)] * 3, axis=1).astype(">i2")
        session.event_raw = [(100, counts.tobytes())]
        start = {"id": 1, "raw_first": 100}
        end = {"id": 1, "raw_end": 600}
        result = events.check_event_raw(session, reference, {1: start}, {1: end})
        self.assertEqual(result["event_raw_samples"], 500)
        self.assertEqual(result["event_raw_missing"], 0)
        end["raw_end"] = 700
        self.assertEqual(events.check_event_raw(session, reference, {1: start}, {1: end})
                         ["event_raw_missing"], 100)
        counts[10, 1] += 2
        session.event_raw = [(100, counts.tobytes())]
        with self.assertRaisesRegex(events.CheckError, "differs by 2"):
            events.check_event_raw(session, reference, {1: start}, {1: end})


if __name__ == "__main__":
    unittest.main()
