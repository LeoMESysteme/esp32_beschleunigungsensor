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

    def running(self, count, first=0):
        """A running machine: RMS well above its floor, peak and kurtosis below theirs."""
        rng = np.random.default_rng(2)
        return [((first + i) * WINDOW, stats(rms=0.3, peak=0.4,
                                             jitter=float(np.float32(rng.uniform(0, 0.004)))))
                for i in range(count)]

    def test_drop_below_the_baseline_triggers_and_ends(self):
        windows = self.running(120)
        model = self.learned(windows)
        # A narrow spread: half the median is the lower of the two drop levels.
        self.assertEqual(model.drop_on[0], np.float32(0.5) * model.median[0])
        self.assertEqual(model.drop_on[1], -np.inf)  # peak median below its floor: no drops
        windows.append((120 * WINDOW, stats(rms=0.05, peak=0.4)))  # the machine stops
        start = event(1, 64, 0, 0, 1, 120 * WINDOW, model, "drop_on", 0.05, 118 * WINDOW)
        windows += [((121 + i) * WINDOW, stats(rms=0.3, peak=0.4)) for i in range(3)]
        end = event(2, 64, 0, 0, 1, 123 * WINDOW, model, "drop_off", 0.05, 118 * WINDOW,
                    123 * WINDOW)
        _, result = events.replay(windows, signal(windows), [start, end], self.settings)
        self.assertEqual((result["window_triggers"], result["ends"]), (1, 1))

        no_drop = events.Settings(learn_s=120, drop=False)
        with self.assertRaisesRegex(events.CheckError, "Unexpected window trigger"):
            events.replay(windows, signal(windows), [start, end], no_drop)
        start["flags"] = end["flags"] = 0
        with self.assertRaisesRegex(events.CheckError, "direction"):
            events.replay(windows, signal(windows), [start, end], self.settings)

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

    def provisional_case(self):
        windows = quiet_windows(124)
        model = self.learned(windows[:121])
        chunk = 121 * WINDOW + 3000
        crossing = chunk + 17
        # The x axis crosses first; the larger z peak later decides the start frame's axis.
        reference = signal(windows, [(0, crossing, 0.6), (2, chunk + 400, 0.9)])
        windows[121][1]["axes"]["z"]["peak"] = 0.9
        note = event(3, 1, 0, 1, 1, crossing, model, "on", 0.6, 0)
        start = event(1, 1, 2, 1, 1, chunk, model, "on", 0.9, 121 * WINDOW - 17000)
        end = event(2, 1, 2, 1, 1, 124 * WINDOW, model, "off", 0.9, start["raw_first"],
                    124 * WINDOW)
        return windows, reference, model, [note, start, end]

    def test_provisional_frame_at_the_first_crossing(self):
        windows, reference, _, frames = self.provisional_case()
        _, result = events.replay(windows, reference, frames, self.settings)
        self.assertEqual((result["fast_triggers"], result["provisional"]), (1, 1))
        self.assertEqual(result["ambiguous_decisions"], 0)
        _, result = events.replay(windows, None, frames, self.settings)  # monitoring recording
        self.assertEqual(result["provisional"], 1)

    def test_provisional_frame_with_a_wrong_crossing_fails(self):
        windows, reference, _, frames = self.provisional_case()
        frames[0]["index"] += 383  # the z crossing at chunk + 400
        with self.assertRaisesRegex(events.CheckError, "Provisional frame 1: crossing"):
            events.replay(windows, reference, frames, self.settings)
        windows, reference, _, frames = self.provisional_case()
        frames[0]["axis"] = 2
        with self.assertRaisesRegex(events.CheckError, "axis"):
            events.replay(windows, reference, frames, self.settings)

    def test_provisional_frame_must_precede_its_start(self):
        windows, reference, _, frames = self.provisional_case()
        frames[0], frames[1] = frames[1], frames[0]
        with self.assertRaisesRegex(events.CheckError, "does not precede"):
            events.replay(windows, reference, frames, self.settings)

    def test_orphan_provisional_frame_fails_except_after_the_last_window(self):
        windows, reference, model, frames = self.provisional_case()
        orphan = event(3, 1, 1, 1, 2, 122 * WINDOW, model, "on", 0.6, 0)
        with self.assertRaisesRegex(events.CheckError, "no fast-path start"):
            events.replay(windows, reference, frames + [orphan], self.settings)
        orphan["index"] = 124 * WINDOW + 50  # the session ended inside this chunk
        _, result = events.replay(windows, reference, frames + [orphan], self.settings)
        self.assertEqual(result["provisional"], 1)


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
