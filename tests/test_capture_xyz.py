import io
from itertools import count
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import capture_xyz as cx

DATA = bytes(range(192)) * 2


class Stream:
    """Builds a frame sequence as the firmware sends it."""

    def __init__(self, config=1):
        self.config = config
        self.sequence = 0

    def frame(self, kind, index, body, timestamp=0, config=None):
        data = cx.encode(kind, self.config if config is None else config, self.sequence, index,
                         timestamp, body)
        self.sequence += 1
        return data

    def info(self, interval=1, version=1, extension=b""):
        body = cx.INFO_BODY.pack(version, 0x7B, 2, -2, 26667, 10000, 10000, 4096, 2048,
                                 interval, 0.061e-3 * 9.80665)
        return self.frame(cx.INFO, 0, body + extension)

    def monitor_info(self):
        return self.info(interval=0, version=2, extension=b"\x01")

    def raw(self, index, timestamp):
        return self.frame(cx.RAW, index, cx.RAW_HEAD.pack(0, 3, 64) + DATA, timestamp)

    def stats(self, index=0):
        body = cx.STATS_HEAD.pack(10000, 1234, 0) + cx.STATS_VALUES.pack(*range(18))
        return self.frame(cx.STATS, index, body)

    def event(self, kind, event_id, index, first, end=0):
        body = cx.EVENT_BODY.pack(kind, 1, 2, 1, event_id, 0.9, 0.08, 0.001, 0.5, first, end)
        return self.frame(cx.EVENT, index, body)

    def event_raw(self, index, count):
        return self.frame(cx.RAW, index, cx.RAW_HEAD.pack(1, 3, count) + bytes(count * 6))

    def baseline(self, index=0, phase=2, mad=0.01, options=0):
        values = [v for channel in range(9) for v in (0.05 * (channel + 1), mad)]
        body = cx.BASELINE_BODY.pack(cx.STATUS_BASELINE, phase, 3, 180, 3600, 6.0,
                                     0.1, 0.5, 6.0, *values, options)
        return self.frame(cx.STATUS, index, body)

    def status(self, index=128, fifo=0, wakeups=2, diagnostic=b"", last_us=2500):
        body = cx.STATUS_BODY.pack(1, 100, last_us, fifo, 0, 0, 0, 7, wakeups) + diagnostic
        return self.frame(cx.STATUS, index, body)

    def monitor_status(self):
        return self.status(index=53376, wakeups=834, last_us=2_000_000)

    def session(self):
        return self.info() + self.raw(0, 100) + self.raw(64, 2500) + self.status()


class FragmentedFile(io.BytesIO):
    def read(self, size=-1):
        return super().read(min(5, size) if size >= 0 else size)


class CaptureTest(unittest.TestCase):
    def test_crc_matches_the_modbus_check_value(self):
        self.assertEqual(cx.crc16(b"123456789"), 0x4B37)

    def test_fragmented_reads_preserve_samples_and_metadata(self):
        result = cx.verify(FragmentedFile(Stream().session()))
        self.assertEqual(result["profile"], "full")
        self.assertEqual(result["samples"], 128)
        self.assertEqual(result["acquired_samples"], 128)
        self.assertEqual(result["transmitted_samples"], 128)
        self.assertEqual(result["sensor_id"], "0x7B")
        self.assertAlmostEqual(result["estimated_sensor_hz"], 26667 * 0.997)
        self.assertAlmostEqual(result["measured_hz"], 64e6 / 2400)
        self.assertEqual(result["ring_high_water_blocks"], 7)
        self.assertEqual(result["frames"], 4)

    def test_crc_error_and_lost_sync(self):
        recording = bytearray(Stream().session())
        recording[40] ^= 0x80
        with self.assertRaisesRegex(cx.CaptureError, "CRC"):
            cx.verify(io.BytesIO(recording))
        with self.assertRaisesRegex(cx.CaptureError, "sync"):
            cx.verify(io.BytesIO(b"\x00" + Stream().session()))

    def test_sequence_and_index_gaps(self):
        stream = Stream()
        recording = stream.info() + stream.raw(0, 100)
        stream.sequence += 1
        with self.assertRaisesRegex(cx.CaptureError, "Sequence"):
            cx.verify(io.BytesIO(recording + stream.raw(64, 2500)))
        stream = Stream()
        with self.assertRaisesRegex(cx.CaptureError, "index"):
            cx.verify(io.BytesIO(stream.info() + stream.raw(64, 100)))

    def test_missing_and_truncated_status(self):
        stream = Stream()
        prefix = stream.info() + stream.raw(0, 100)
        for suffix in (b"", stream.status()[:-1]):
            with self.subTest(suffix=len(suffix)):
                with self.assertRaisesRegex(cx.CaptureError, "incomplete"):
                    cx.verify(io.BytesIO(prefix + suffix))

    def test_hardware_errors_and_missing_fifo_wakeups(self):
        for keywords, reason in (({"fifo": 1}, "FIFO overrun"), ({"wakeups": 0}, "FIFO wake-ups")):
            stream = Stream()
            recording = stream.info() + stream.raw(0, 100) + stream.raw(64, 2500)
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(cx.CaptureError, reason):
                    cx.verify(io.BytesIO(recording + stream.status(**keywords)))

    def test_device_diagnostic_is_kept_with_the_failed_recording(self):
        stream = Stream()
        recording = stream.info() + stream.status(index=0, fifo=1, diagnostic=b"tag=0xFF")
        with self.assertRaisesRegex(cx.CaptureError, "tag=0xFF"):
            cx.verify(io.BytesIO(recording))

    def test_device_error_frame(self):
        frame = cx.encode(cx.ERROR, 0, 0, 0, 0, b"sensor unavailable")
        with self.assertRaisesRegex(cx.CaptureError, "sensor unavailable"):
            cx.verify(io.BytesIO(frame))

    def test_rejects_mismatched_status_and_short_run(self):
        stream = Stream()
        prefix = stream.info() + stream.raw(0, 100) + stream.raw(64, 2500)
        with self.assertRaisesRegex(cx.CaptureError, "count"):
            cx.verify(io.BytesIO(prefix + stream.status(index=64)))
        with self.assertRaisesRegex(cx.CaptureError, "duration"):
            cx.verify(io.BytesIO(Stream().session()), min_seconds=3600)

    def test_stats_and_spectrum_frames_are_kept_with_the_samples(self):
        stream = Stream()
        stats = cx.STATS_HEAD.pack(10000, 1234, 0) + cx.STATS_VALUES.pack(*range(18))
        spectra = stream.info() + stream.raw(0, 100) + stream.frame(cx.STATS, 0, stats)
        for axis in range(3):
            for first, bins in ((0, 1000), (1000, 1000), (2000, 49)):
                head = cx.SPECTRUM_HEAD.pack(axis, 0, first, bins, 2049, 3, 10000, 10000 / 4096, 0)
                spectra += stream.frame(cx.SPECTRUM, 0, head + struct.pack(f">{bins}f",
                                                                           *range(bins)))
        recording = spectra + stream.raw(64, 2500) + stream.status()
        session = cx.Session(keep_samples=True)
        session.feed(recording)
        report = session.report()
        self.assertEqual(report["stats_windows"], 1)
        self.assertEqual(report["spectra"], 1)
        self.assertEqual(session.stats, [(0, stats)])
        self.assertEqual(bytes(session.raw), DATA * 2)
        with self.assertRaisesRegex(cx.CaptureError, "header"):
            cx.verify(io.BytesIO(Stream().info() + cx.encode(cx.STATS, 1, 1, 0, 0, stats[:-4])))

    def test_configuration_change_needs_a_new_info(self):
        stream = Stream()
        recording = stream.info() + stream.raw(0, 100)
        with self.assertRaisesRegex(cx.CaptureError, "without INFO"):
            raw = cx.encode(cx.RAW, 2, 2, 64, 2500, cx.RAW_HEAD.pack(0, 3, 64) + DATA)
            cx.verify(io.BytesIO(recording + raw))
        stream.config = 2
        recording += stream.info(interval=10) + stream.raw(64, 2500) + stream.status()
        report = cx.verify(io.BytesIO(recording))
        self.assertEqual([c["spectrum_interval_s"] for c in report["configurations"]], [1, 10])

    def test_event_frames_and_event_raw_are_kept(self):
        stream = Stream()
        start = cx.EVENT_BODY.pack(cx.EVENT_START, 1, 2, 1, 7, 0.9, 0.08, 0.001, 0.5, 30, 0)
        end = cx.EVENT_BODY.pack(cx.EVENT_END, 1, 2, 1, 7, 1.2, 0.08, 0.001, 0.4, 30, 130)
        raw = bytes(range(60)) * 10  # 100 samples
        recording = (stream.info() + stream.raw(0, 100) + stream.frame(cx.EVENT, 50, start)
                     + stream.frame(cx.RAW, 30, cx.RAW_HEAD.pack(1, 3, 100) + raw)
                     + stream.frame(cx.EVENT, 130, end) + stream.raw(64, 2500) + stream.status())
        session = cx.Session(keep_samples=True)
        session.feed(recording)
        report = session.report()
        self.assertEqual((report["events"], report["event_raw_samples"]), (1, 100))
        self.assertEqual((report["samples"], report["transmitted_samples"]), (128, 228))
        self.assertEqual(session.event_raw, [(30, raw)])
        self.assertEqual(bytes(session.raw), DATA * 2)  # stream 1 is not mixed into the samples
        first, last = session.events
        self.assertEqual((first["kind"], first["axis"], first["feature"], first["id"]),
                         (cx.EVENT_START, 2, 1, 7))
        self.assertEqual((first["index"], last["raw_first"], last["raw_end"]), (50, 30, 130))
        self.assertAlmostEqual(last["value"], 1.2, places=6)

    def test_event_raw_must_not_overlap_and_events_must_be_valid(self):
        stream = Stream()
        info = stream.info()
        raw = stream.frame(cx.RAW, 30, cx.RAW_HEAD.pack(1, 3, 2) + bytes(12))
        again = stream.frame(cx.RAW, 31, cx.RAW_HEAD.pack(1, 3, 2) + bytes(12))
        with self.assertRaisesRegex(cx.CaptureError, "overlaps"):
            cx.verify(io.BytesIO(info + raw + again))
        stream = Stream()
        bad = cx.EVENT_BODY.pack(4, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0)
        with self.assertRaisesRegex(cx.CaptureError, "Invalid EVENT"):
            cx.verify(io.BytesIO(stream.info() + stream.frame(cx.EVENT, 0, bad)))

    def test_rejects_bytes_after_the_final_status(self):
        with self.assertRaisesRegex(cx.CaptureError, "after the final STATUS"):
            cx.verify(io.BytesIO(Stream().session() + b"log"))

    def test_quiet_monitoring_uses_status_to_verify_acquisition_without_raw(self):
        stream = Stream()
        recording = stream.monitor_info() + stream.stats() + stream.stats(10000)
        recording += stream.monitor_status()
        session = cx.Session(keep_samples=True)
        for byte in recording:
            session.feed(bytes([byte]))
        report = session.report(min_seconds=1.99)
        self.assertEqual(report["profile"], "monitoring")
        self.assertEqual(report["acquired_samples"], 53376)
        self.assertEqual(report["transmitted_samples"], 0)
        self.assertEqual((report["stats_windows"], report["events"], report["spectra"]), (2, 0, 0))
        self.assertEqual(session.samples, 0)
        self.assertEqual(bytes(session.raw), b"")
        self.assertAlmostEqual(report["duration_s"], 1.9999)
        self.assertAlmostEqual(report["measured_hz"], 53312 / 1.9999)
        with self.assertRaisesRegex(cx.CaptureError, "duration"):
            session.report(min_seconds=2.1)

    def test_baseline_status_is_decoded_once_per_window(self):
        stream = Stream()
        recording = (stream.monitor_info() + stream.stats() + stream.baseline()
                     + stream.stats(10000) + stream.baseline(10000, phase=1, mad=0.0, options=1)
                     + stream.monitor_status())
        session = cx.Session()
        session.feed(recording)
        report = session.report()
        self.assertEqual(report["baseline_frames"], 2)
        first, second = session.baselines
        self.assertEqual((first["phase"], first["minutes"], first["learned_windows"]),
                         ("armed", 3, 180))
        x_rms, x_peak = first["channels"][:2]
        self.assertAlmostEqual(x_rms["on"], 0.05 + 6 * 1.4826 * 0.01, places=5)
        self.assertAlmostEqual(x_rms["off"], 0.05 + 3 * 1.4826 * 0.01, places=5)
        self.assertAlmostEqual(x_peak["on"], 0.5)  # floor wins
        self.assertAlmostEqual(x_peak["off"], 0.4)
        self.assertEqual((second["phase"], second["rhythm"]), ("learning", True))
        self.assertIsNone(x_rms["drop_on"])  # drop triggers off in this frame

    def test_baseline_status_with_drop_triggers(self):
        stream = Stream()
        recording = stream.monitor_info() + stream.baseline(options=cx.BASELINE_DROP)
        session = cx.Session()
        session.feed(recording)
        band = session.baselines[0]
        self.assertTrue(band["drop"])
        x_rms, x_peak, y_rms = (band["channels"][c] for c in (0, 1, 3))
        self.assertAlmostEqual(y_rms["drop_on"], 0.1, places=6)  # median 0.2: half the median
        self.assertAlmostEqual(y_rms["drop_off"], 0.15, places=6)  # three quarters of it
        self.assertIsNone(x_rms["drop_on"])  # median 0.05 is below the RMS floor 0.1
        self.assertIsNone(x_peak["drop_on"])  # median 0.1 is below the peak floor 0.5

        # A parser that predates the frame ignores it: a non-final STATUS of at least 41 bytes.
        self.assertGreaterEqual(cx.BASELINE_BODY.size, cx.STATUS_BODY.size)
        self.assertLessEqual(cx.BASELINE_BODY.size, 41 + 63)  # XYZ Live accepts up to 104

    def test_baseline_status_must_start_a_new_window(self):
        for later in (5000, 0):
            stream = Stream()
            recording = (stream.monitor_info() + stream.baseline() + stream.baseline(later))
            with self.assertRaisesRegex(cx.CaptureError, "not a new window start"):
                cx.Session().feed(recording)
        stream = Stream()
        bad = stream.monitor_info() + stream.frame(cx.STATUS, 0, bytes([2]) + bytes(60))
        with self.assertRaisesRegex(cx.CaptureError, "Baseline STATUS length"):
            cx.Session().feed(bad)

    def test_monitoring_clip_keeps_pretrigger_and_allows_gaps_between_events(self):
        stream = Stream()
        recording = (stream.monitor_info() + stream.stats()
                     + stream.event(cx.EVENT_START, 7, 10100, 10000)
                     + stream.event_raw(10000, 150)
                     + stream.event(cx.EVENT_END, 7, 10200, 10000, 10200)
                     + stream.event_raw(10150, 50)
                     + stream.event(cx.EVENT_START, 8, 15100, 15000)
                     + stream.event(cx.EVENT_END, 8, 15200, 15000, 15200)
                     + stream.event_raw(15000, 200) + stream.monitor_status())
        session = cx.Session(keep_samples=True)
        session.feed(recording)
        report = session.report()
        self.assertEqual(report["events"], 2)
        self.assertEqual(report["event_raw_samples"], 400)
        self.assertEqual(report["transmitted_samples"], 400)
        self.assertEqual(report["samples"], 0)
        self.assertEqual(session.event_raw[0], (10000, bytes(900)))
        self.assertEqual(session.events[0]["index"], 10100)
        self.assertEqual(bytes(session.raw), b"")

    def test_monitoring_provisional_event_precedes_its_start(self):
        def recording(note_id, note_index, start=True):
            stream = Stream()
            frames = stream.monitor_info() + stream.event(cx.EVENT_PROVISIONAL, note_id, note_index, 0)
            if start:
                frames += (stream.event(cx.EVENT_START, 7, 10000, 9000)
                           + stream.event(cx.EVENT_END, 7, 10200, 9000, 10200)
                           + stream.event_raw(9000, 600) + stream.event_raw(9600, 600))
            return frames + stream.monitor_status()

        session = cx.Session()
        session.feed(recording(7, 10017))
        self.assertEqual(session.report()["provisional_events"], 1)
        for note_id, note_index, start, reason in ((8, 10017, True, "does not match"),
                                                   (7, 11000, True, "does not match"),
                                                   (7, 10017, False, "no start frame")):
            with self.subTest(note_id=note_id, note_index=note_index, start=start):
                with self.assertRaisesRegex(cx.CaptureError, reason):
                    cx.verify(io.BytesIO(recording(note_id, note_index, start)))

    def test_monitoring_rejects_missing_or_undeclared_event_raw(self):
        for first, length, reason in ((10001, 199, "missing"), (10000, 199, "missing"),
                                      (9999, 201, "outside"), (10000, 201, "outside")):
            with self.subTest(first=first, length=length):
                stream = Stream()
                recording = (stream.monitor_info() + stream.event(cx.EVENT_START, 7, 10100, 10000)
                             + stream.event_raw(first, length)
                             + stream.event(cx.EVENT_END, 7, 10200, 10000, 10200)
                             + stream.monitor_status())
                with self.assertRaisesRegex(cx.CaptureError, reason):
                    cx.verify(io.BytesIO(recording))
        stream = Stream()
        recording = stream.monitor_info() + stream.event_raw(10000, 20) + stream.monitor_status()
        with self.assertRaisesRegex(cx.CaptureError, "outside"):
            cx.verify(io.BytesIO(recording))

    def test_monitoring_rejects_unpaired_or_out_of_bounds_event_ranges(self):
        for event_id, last in ((8, 10200), (7, 20017)):
            with self.subTest(event_id=event_id, last=last):
                stream = Stream()
                recording = (stream.monitor_info() + stream.event(cx.EVENT_START, 7, 10100, 10000)
                             + stream.event(cx.EVENT_END, event_id, last, 10000, last)
                             + stream.monitor_status())
                with self.assertRaisesRegex(cx.CaptureError, "EVENT"):
                    cx.verify(io.BytesIO(recording))
        stream = Stream()
        recording = (stream.monitor_info() + stream.event(cx.EVENT_START, 7, 10100, 10000)
                     + stream.monitor_status())
        with self.assertRaisesRegex(cx.CaptureError, "EVENT"):
            cx.verify(io.BytesIO(recording))

    def test_monitoring_requires_consistent_info_and_does_not_allow_full_frames(self):
        for invalid in (
            lambda s: s.info(version=2, interval=0),
            lambda s: s.info(version=2, interval=0, extension=b"\x00"),
            lambda s: s.info(version=2, interval=1, extension=b"\x01"),
            lambda s: s.info(version=1, interval=0, extension=b"\x01"),
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(cx.CaptureError, "INFO"):
                    cx.verify(io.BytesIO(invalid(Stream())))
        for invalid in (
            lambda s: s.raw(0, 100),
            lambda s: s.frame(cx.SPECTRUM, 0, cx.SPECTRUM_HEAD.pack(0, 0, 0, 1, 1, 1, 1, 1, 0)
                              + bytes(4)),
        ):
            with self.subTest(invalid=invalid):
                stream = Stream()
                with self.assertRaisesRegex(cx.CaptureError, "monitoring"):
                    cx.verify(io.BytesIO(stream.monitor_info() + invalid(stream)))

    def test_profile_cannot_change_within_a_session(self):
        for profile in ("full", "monitoring"):
            with self.subTest(profile=profile):
                stream = Stream()
                recording = stream.info() if profile == "full" else stream.monitor_info()
                stream.config = 2
                recording += stream.monitor_info() if profile == "full" else stream.info()
                with self.assertRaisesRegex(cx.CaptureError, "profile changed"):
                    cx.verify(io.BytesIO(recording))


class FixtureSerial:
    """Delivers one fixture prefix, then the trailer in response to STOP."""

    def __init__(self, prefix, trailer):
        self.prefix = prefix
        self.trailer = trailer
        self.commands = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def write(self, data):
        self.commands.append(data)
        return len(data)

    def read(self, size):
        if self.prefix:
            prefix, self.prefix = self.prefix, b""
            return prefix
        if self.commands[-1] == b"STOP\n":
            trailer, self.trailer = self.trailer, b""
            return trailer
        return b""


class RecordTest(unittest.TestCase):
    def run_recorder(self, fixture, output, **kwargs):
        fake_serial = SimpleNamespace(Serial=lambda *a, **k: fixture, SerialException=OSError)
        with patch.dict(sys.modules, serial=fake_serial):
            with patch.object(cx.time, "monotonic", side_effect=count()):
                return cx.record("fixture", output, 0.001, **kwargs)

    def test_recorder_requests_full_by_default_and_accepts_a_legacy_session(self):
        stream = Stream()
        prefix = stream.info() + stream.raw(0, 100) + stream.raw(64, 2500)
        trailer = stream.status()
        fixture = FixtureSerial(prefix, trailer)
        with TemporaryDirectory() as directory:
            output = Path(directory) / "legacy.xyz"
            result = self.run_recorder(fixture, output)
            self.assertEqual(output.read_bytes(), prefix + trailer)
        self.assertEqual(fixture.commands, [b"FULL\nSTART\n", b"STOP\n"])
        self.assertEqual(result["profile"], "full")

    def test_recorder_stops_quiet_monitoring_and_saves_verified_file(self):
        stream = Stream()
        prefix = stream.monitor_info() + stream.stats()
        trailer = stream.monitor_status()
        fixture = FixtureSerial(prefix, trailer)
        with TemporaryDirectory() as directory:
            output = Path(directory) / "quiet.xyz"
            result = self.run_recorder(fixture, output, profile="monitoring")
            self.assertEqual(output.read_bytes(), prefix + trailer)
        self.assertEqual(fixture.commands, [b"MONITOR\n", b"STOP\n"])
        self.assertEqual(result["profile"], "monitoring")
        self.assertEqual(result["transmitted_samples"], 0)

    def test_recorder_stops_wrong_profile_and_keeps_partial(self):
        stream = Stream()
        prefix = stream.info() + stream.raw(0, 100)
        fixture = FixtureSerial(prefix, b"")
        with TemporaryDirectory() as directory:
            output = Path(directory) / "wrong.xyz"
            partial = output.with_name("wrong.xyz.partial")
            with self.assertRaisesRegex(cx.CaptureError, "monitoring.*full"):
                self.run_recorder(fixture, output, profile="monitoring")
            self.assertFalse(output.exists())
            self.assertEqual(partial.read_bytes(), prefix)
        self.assertEqual(fixture.commands, [b"MONITOR\n", b"STOP\n"])


if __name__ == "__main__":
    unittest.main()
