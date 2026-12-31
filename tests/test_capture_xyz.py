import io
from itertools import count
from pathlib import Path
import socket
import struct
import sys
from tempfile import TemporaryDirectory
import threading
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

    def stats(self, index=0, timestamp=0):
        body = cx.STATS_HEAD.pack(10000, 1234, 0) + cx.STATS_VALUES.pack(*range(18))
        return self.frame(cx.STATS, index, body, timestamp)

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
    def test_shadow_values_are_separate_from_the_stage_a_band_group(self):
        from tests.test_band_v2 import band_group

        stream = Stream()
        values = tuple(i / 16 for i in range(12))
        body = struct.pack(">4B5H12fHfHfHf", 16, 1, 1, 0, 3, 0, 0, 0, 0,
                           *values, 41, 0.125, 246, 0.25, 2048, 0.5)
        shadow = stream.monitor_info() + stream.stats() + band_group(stream)
        shadow += stream.frame(cx.STATUS, 0, body, timestamp=900_000)
        shadow += stream.stats(10000) + band_group(stream, 10000)
        # A dropped optional frame leaves an index gap without invalidating the capture.
        shadow += stream.stats(20000) + stream.frame(cx.STATUS, 20000, body, timestamp=2_900_000)
        shadow += stream.status(index=80000, wakeups=1250, last_us=3_000_000)
        session = cx.Session()
        session.feed(shadow)
        report = session.report()
        self.assertEqual(report["band_groups"], 2)
        self.assertEqual(report["shadow_band_windows"], 2)
        first = session.shadow_bands[0]
        self.assertEqual((first["index"], first["timestamp_us"], first["segments"]), (0, 900_000, 3))
        self.assertEqual(first["values"], values)
        self.assertEqual(first["peak_bin"], (41, 246, 2048))
        self.assertEqual(first["peak_amplitude"], (0.125, 0.25, 0.5))
        self.assertEqual(session.shadow_bands[1]["index"], 20000)

    def test_rejects_truncated_or_duplicate_shadow_values(self):
        body = struct.pack(">4B5H12fHfHfHf", 16, 1, 1, 0, 3, 0, 0, 0, 0,
                           *([0] * 12), 2, 0, 2, 0, 2, 0)
        stream = Stream()
        session = cx.Session()
        session.feed(stream.info(interval=0))
        with self.assertRaisesRegex(cx.CaptureError, "Shadow band length"):
            session.feed(stream.frame(cx.STATUS, 0, body[:-1]))
        session.feed(stream.frame(cx.STATUS, 0, body))
        with self.assertRaisesRegex(cx.CaptureError, "Shadow band index"):
            session.feed(stream.frame(cx.STATUS, 0, body))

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

    def test_the_sequence_goes_on_at_zero_after_32_bits(self):
        stream = Stream()
        session = cx.Session()
        session.feed(stream.info())
        session.sequence = 0xFFFFFFFE
        stream.sequence = 0xFFFFFFFF
        session.feed(stream.raw(0, 100))
        self.assertEqual(session.sequence, 0xFFFFFFFF)
        stream.sequence = 0
        session.feed(stream.raw(64, 2500))
        self.assertEqual(session.sequence, 0)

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
        bad = cx.EVENT_BODY.pack(3, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0)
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

    def test_the_versioned_stream_start_is_skipped(self):
        # main/frame_builder.cpp: a STATUS that is not final, flags 32, layout 1, 48 bytes.
        stream = Stream()
        body = bytes([32, 1, 2, 1]) + bytes.fromhex("0123456789ab")
        body += struct.pack(">IIQQ", 0x0A1B2C3D, 3, 0, 0) + bytes(14)
        self.assertEqual(len(body), 48)
        recording = stream.monitor_info() + stream.frame(cx.STATUS, 0, body)
        recording += stream.stats(0, 1_000_000) + stream.stats(10000, 2_000_000)
        recording += stream.monitor_status()
        session = cx.Session(keep_samples=True)
        session.feed(recording)
        report = session.report(min_seconds=1.99)
        self.assertEqual((report["profile"], report["stats_windows"]), ("monitoring", 2))
        self.assertEqual(report["acquired_samples"], 53376)

    def joined_recording(self, end_before_join=True, wakeups=900):
        """A program that joined the autonomous capture (board check F4/9), then sent STOP."""
        stream = Stream()
        before, window = 888_576, 330_000
        body = bytes([32, 1, 2, 1]) + bytes.fromhex("0123456789ab")
        body += struct.pack(">IIQQ", 0x0A1B2C3D, 8, window, before) + bytes(14)
        recording = stream.monitor_info() + stream.frame(cx.STATUS, window, body)
        recording += stream.stats(window, 13_000_000)
        if end_before_join:
            # The end of an event that began before the join; its raw data is not sent.
            recording += stream.event(cx.EVENT_END, 3, window + 1000, 300_000, window + 1000)
        recording += stream.stats(window + 10000, 14_003_000)
        # The final STATUS carries the totals of the capture since its start.
        acquired = before + 53_376
        last_us = 100 + round((acquired - 64) / 26587.0 * 1e6)
        final = cx.STATUS_BODY.pack(1, 100, last_us, 0, 0, 0, 0, 0, wakeups)
        return recording + stream.frame(cx.STATUS, acquired, final)

    def test_a_joined_recording_checks_the_totals_of_the_capture(self):
        report = cx.verify(io.BytesIO(self.joined_recording()), min_seconds=1.99)
        self.assertTrue(report["joined"])
        # The file holds two windows, although the capture has been running for 35 s.
        self.assertGreater(report["duration_s"], 35)
        with self.assertRaisesRegex(cx.CaptureError, "Joined recording holds 2.0"):
            cx.verify(io.BytesIO(self.joined_recording()), min_seconds=20)
        self.assertEqual(report["acquired_before_samples"], 888_576)
        self.assertEqual(report["acquired_samples"], 888_576 + 53_376)
        self.assertEqual((report["stats_windows"], report["events"]), (2, 0))
        self.assertEqual(report["events_open_at_join"], 1)
        self.assertAlmostEqual(report["measured_hz"], 26587.0, delta=1)
        # A capture of its own has no stream start.
        own = cx.verify(io.BytesIO(Stream().session()))
        self.assertFalse(own["joined"])
        self.assertIsNone(own["acquired_before_samples"])
        # The board defect D1: a final STATUS without FIFO wake-ups is still refused.
        with self.assertRaisesRegex(cx.CaptureError, "No FIFO reads"):
            cx.verify(io.BytesIO(self.joined_recording(wakeups=0)))

    def test_stop_of_a_joined_stream_may_cut_an_event(self):
        window = 330_000
        start = window + 9_000
        for name, end, raw_samples, expected in (
                ("open", None, 0, (1, 1, 0)),
                ("without raw data", start + 900, 0, (1, 0, 1)),
                ("with part of its raw data", start + 900, 600, (1, 0, 1)),
                ("complete", start + 900, 900, (1, 0, 0))):
            for joined in (1, 0):
                with self.subTest(name, joined=joined):
                    stream = Stream()
                    body = bytes([32, 1, 2, joined]) + bytes.fromhex("0123456789ab")
                    body += struct.pack(">IIQQ", 0x0A1B2C3D, 8, window, 888_576) + bytes(14)
                    recording = stream.monitor_info() + stream.frame(cx.STATUS, window, body)
                    recording += stream.stats(window)
                    recording += stream.event(cx.EVENT_START, 3, start + 200, start)
                    if end is not None:
                        recording += stream.event(cx.EVENT_END, 3, end, start, end)
                    for first in range(start, start + raw_samples, 300):
                        recording += stream.event_raw(first, 300)
                    acquired = 941_952
                    last_us = 100 + round((acquired - 64) / 26587.0 * 1e6)
                    final = cx.STATUS_BODY.pack(1, 100, last_us, 0, 0, 0, 0, 0, 900)
                    recording += stream.frame(cx.STATUS, acquired, final)
                    if not joined and name != "complete":
                        # A capture of its own ends with its events and their raw data.
                        with self.assertRaisesRegex(cx.CaptureError, "EVENT end|raw missing"):
                            cx.verify(io.BytesIO(recording))
                        continue
                    report = cx.verify(io.BytesIO(recording))
                    self.assertEqual((report["events"], report["open_events"],
                                      report["events_with_cut_raw"]), expected)

    def test_a_joined_stream_may_not_lose_raw_data_before_its_end(self):
        window = 330_000
        for windows, accepted in ((5, True), (30, False)):
            with self.subTest(windows=windows):
                stream = Stream()
                body = bytes([32, 1, 2, 1]) + bytes.fromhex("0123456789ab")
                body += struct.pack(">IIQQ", 0x0A1B2C3D, 8, window, 888_576) + bytes(14)
                recording = stream.monitor_info() + stream.frame(cx.STATUS, window, body)
                recording += stream.stats(window)
                recording += stream.event(cx.EVENT_START, 3, window + 200, window)
                recording += stream.event(cx.EVENT_END, 3, window + 900, window, window + 900)
                for i in range(1, windows):
                    recording += stream.stats(window + i * 10_000)
                acquired = 888_576 + windows * 26_688
                last_us = 100 + round((acquired - 64) / 26587.0 * 1e6)
                final = cx.STATUS_BODY.pack(1, 100, last_us, 0, 0, 0, 0, 0, 900)
                recording += stream.frame(cx.STATUS, acquired, final)
                if accepted:
                    self.assertEqual(cx.verify(io.BytesIO(recording))["events_with_cut_raw"], 1)
                else:
                    with self.assertRaisesRegex(cx.CaptureError, "Event raw missing"):
                        cx.verify(io.BytesIO(recording))

    def test_a_joined_stream_may_not_lose_most_of_a_long_event(self):
        window, end = 330_000, 330_000 + 600_000
        stream = Stream()
        body = bytes([32, 1, 2, 1]) + bytes.fromhex("0123456789ab")
        body += struct.pack(">IIQQ", 0x0A1B2C3D, 8, window, 888_576) + bytes(14)
        recording = stream.monitor_info() + stream.frame(cx.STATUS, window, body)
        recording += stream.event(cx.EVENT_START, 3, window + 200, window)
        for index in range(window, end, 10_000):
            recording += stream.stats(index)
        recording += stream.event(cx.EVENT_END, 3, end, window, end)
        acquired = 888_576 + 60 * 26_688
        last_us = 100 + round((acquired - 64) / 26587.0 * 1e6)
        final = cx.STATUS_BODY.pack(1, 100, last_us, 0, 0, 0, 0, 0, 900)
        recording += stream.frame(cx.STATUS, acquired, final)
        with self.assertRaisesRegex(cx.CaptureError, "Event raw missing"):
            cx.verify(io.BytesIO(recording))

    def test_an_event_may_begin_in_the_window_that_ran_at_the_join(self):
        # Without samples before the trigger its raw data begins after the window of the join.
        window = 330_000
        for first, accepted in ((window + 9_000, True), (window + 10_000, False)):
            with self.subTest(first=first):
                stream = Stream()
                body = bytes([32, 1, 2, 1]) + bytes.fromhex("0123456789ab")
                body += struct.pack(">IIQQ", 0x0A1B2C3D, 8, window, 888_576) + bytes(14)
                recording = stream.monitor_info() + stream.frame(cx.STATUS, window, body)
                recording += stream.stats(window) + stream.stats(window + 10_000)
                recording += stream.event(cx.EVENT_END, 3, window + 15_000, first, window + 15_000)
                acquired = 888_576 + 2 * 26_688
                last_us = 100 + round((acquired - 64) / 26587.0 * 1e6)
                final = cx.STATUS_BODY.pack(1, 100, last_us, 0, 0, 0, 0, 0, 900)
                recording += stream.frame(cx.STATUS, acquired, final)
                if accepted:
                    self.assertEqual(cx.verify(io.BytesIO(recording))["events_open_at_join"], 1)
                else:
                    with self.assertRaisesRegex(cx.CaptureError, "Invalid monitoring EVENT end"):
                        cx.verify(io.BytesIO(recording))

    def test_only_a_joined_stream_may_begin_with_an_event_end(self):
        stream = Stream()
        recording = (stream.monitor_info() + stream.stats()
                     + stream.event(cx.EVENT_END, 3, 1000, 0, 1000) + stream.stats(10000)
                     + stream.monitor_status())
        with self.assertRaisesRegex(cx.CaptureError, "Invalid monitoring EVENT end"):
            cx.verify(io.BytesIO(recording))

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


class TcpReportTest(unittest.TestCase):
    def test_tcp_url_parsing(self):
        self.assertEqual(cx.parse_tcp("tcp://iis3dwb-d98a98.local:5001"),
                         ("iis3dwb-d98a98.local", 5001))
        self.assertEqual(cx.parse_tcp("TCP://192.168.1.20:5001/"), ("192.168.1.20", 5001))
        self.assertEqual(cx.parse_tcp("tcp://[::1]:5001"), ("::1", 5001))
        self.assertIsNone(cx.parse_tcp("COM12"))
        for bad in ("tcp://host", "tcp://:5001", "tcp://host:0", "tcp://host:99999",
                    "tcp://host:port", "tcp://host:5001/path", "tcp://user@host:5001"):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(cx.CaptureError, "tcp://host:port"):
                    cx.parse_tcp(bad)

    def test_missing_trailer_is_accepted_for_tcp_and_rejected_for_usb(self):
        stream = Stream()
        recording = stream.info() + stream.raw(0, 100) + stream.raw(64, 2500)
        with self.assertRaisesRegex(cx.CaptureError, "incomplete"):
            cx.verify(io.BytesIO(recording))
        report = cx.verify(io.BytesIO(recording + stream.raw(128, 4900)[:-3]), tcp=True)
        self.assertEqual(report["trailer"], "missing (tcp)")
        self.assertEqual((report["samples"], report["acquired_samples"]), (128, 128))
        self.assertIsNone(report["fifo_wakeups"])
        self.assertAlmostEqual(report["duration_s"], 0.0024)
        self.assertAlmostEqual(report["measured_hz"], 64e6 / 2400)
        self.assertEqual(report["discarded_tail_bytes"], len(stream.raw(192, 0)) - 3)
        with self.assertRaisesRegex(cx.CaptureError, "duration"):
            cx.verify(io.BytesIO(recording), min_seconds=1, tcp=True)

    def test_usb_report_marks_the_trailer_and_tcp_flag_keeps_its_checks(self):
        recording = Stream().session()
        self.assertEqual(cx.verify(io.BytesIO(recording))["trailer"], "final STATUS")
        self.assertEqual(cx.verify(io.BytesIO(recording), tcp=True)["trailer"], "final STATUS")
        stream = Stream()
        failed = stream.info() + stream.raw(0, 100) + stream.raw(64, 2500) + stream.status(fifo=1)
        with self.assertRaisesRegex(cx.CaptureError, "FIFO overrun"):
            cx.verify(io.BytesIO(failed), tcp=True)

    def test_frame_types_are_counted_with_bytes_and_rate(self):
        stream = Stream()
        info, raw0, raw1, status = stream.info(), stream.raw(0, 100), stream.raw(64, 2500), stream.status()
        report = cx.verify(io.BytesIO(info + raw0 + raw1 + status))
        self.assertEqual(report["frame_types"]["RAW"]["frames"], 2)
        self.assertEqual(report["frame_types"]["RAW"]["bytes"], len(raw0) + len(raw1))
        self.assertEqual(report["frame_types"]["INFO"], {
            "frames": 1, "bytes": len(info), "bytes_per_s": len(info) / 0.0024})
        self.assertEqual(set(report["frame_types"]), {"INFO", "RAW", "STATUS"})
        total = len(info + raw0 + raw1 + status)
        self.assertEqual(report["total_bytes"], total)
        self.assertAlmostEqual(report["bytes_per_s"], total / 0.0024)

    def test_tcp_monitoring_uses_stats_times_and_accepts_a_cut_event(self):
        stream = Stream()
        recording = (stream.monitor_info() + stream.stats(0, 1_000_000)
                     + stream.event(cx.EVENT_START, 7, 10100, 10000)
                     + stream.event(cx.EVENT_END, 7, 10200, 10000, 10200)
                     + stream.event_raw(10000, 200)
                     + stream.stats(10000, 2_000_000)
                     + stream.event(cx.EVENT_START, 8, 15100, 15000)
                     + stream.event(cx.EVENT_END, 8, 15200, 15000, 15200)
                     + stream.event_raw(15000, 120)  # the rest of event 8 is cut off
                     + stream.stats(20000, 3_000_000)
                     + stream.event(cx.EVENT_START, 9, 25100, 25000))  # still open
        report = cx.verify(io.BytesIO(recording), min_seconds=2, tcp=True)
        self.assertEqual(report["trailer"], "missing (tcp)")
        self.assertEqual(report["profile"], "monitoring")
        self.assertIsNone(report["acquired_samples"])
        self.assertAlmostEqual(report["duration_s"], 2.0)
        self.assertAlmostEqual(report["measured_hz"], 20000 * 8 / 3 / 2)
        self.assertEqual((report["events"], report["open_events"], report["events_with_cut_raw"]),
                         (3, 1, 1))
        self.assertEqual(report["frame_types"]["STATS"]["frames"], 3)
        with self.assertRaisesRegex(cx.CaptureError, "incomplete"):
            cx.verify(io.BytesIO(recording))

    def test_tcp_monitoring_still_rejects_raw_gaps_inside_the_capture(self):
        stream = Stream()
        recording = (stream.monitor_info() + stream.stats(0, 1_000_000)
                     + stream.event(cx.EVENT_START, 7, 10100, 10000)
                     + stream.event(cx.EVENT_END, 7, 10200, 10000, 10200)
                     + stream.event_raw(10050, 150)
                     + stream.stats(10000, 2_000_000))
        with self.assertRaisesRegex(cx.CaptureError, "missing"):
            cx.verify(io.BytesIO(recording), tcp=True)


class FrameServer:
    """A local TCP server that sends a byte string to its first client, then closes."""

    def __init__(self, data):
        self.data = data
        self.received = b""
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.url = f"tcp://127.0.0.1:{self.listener.getsockname()[1]}"
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        client, _ = self.listener.accept()
        with client:
            client.settimeout(0.5)
            client.sendall(self.data)
            try:  # collect anything the recorder sends; the firmware would discard it
                while chunk := client.recv(4096):
                    self.received += chunk
            except (socket.timeout, OSError):
                pass

    def close(self):
        self.thread.join(timeout=5)
        self.listener.close()


class TcpRecordTest(unittest.TestCase):
    def test_tcp_record_stops_on_device_time_and_sends_nothing(self):
        stream = Stream()
        frames = stream.info() + stream.raw(0, 100) + stream.raw(64, 2500)
        server = FrameServer(frames + stream.raw(128, 4900)[:7])
        with TemporaryDirectory() as directory:
            output = Path(directory) / "tcp.xyz"
            result = cx.record(server.url, output, 0.002)
            server.close()
            self.assertEqual(output.read_bytes(), frames)  # cut frame removed
        self.assertEqual(server.received, b"")
        self.assertEqual((result["trailer"], result["transport"]), ("missing (tcp)", "tcp"))
        self.assertEqual(result["profile"], "full")
        self.assertEqual(result["frame_types"]["RAW"]["frames"], 2)

    def test_tcp_record_keeps_partial_when_device_closes_early(self):
        stream = Stream()
        frames = stream.info() + stream.raw(0, 100) + stream.raw(64, 2500)
        server = FrameServer(frames)
        with TemporaryDirectory() as directory:
            output = Path(directory) / "short.xyz"
            with self.assertRaisesRegex(cx.CaptureError, "duration"):
                cx.record(server.url, output, 1.0)
            server.close()
            self.assertFalse(output.exists())
            self.assertEqual(output.with_name("short.xyz.partial").read_bytes(), frames)

    def test_tcp_record_checks_a_requested_profile(self):
        stream = Stream()
        server = FrameServer(stream.info() + stream.raw(0, 100))
        with TemporaryDirectory() as directory:
            with self.assertRaisesRegex(cx.CaptureError, "monitoring.*full"):
                cx.record(server.url, Path(directory) / "wrong.xyz", 1.0, profile="monitoring")
            server.close()

    def test_shell_option_needs_a_tcp_port(self):
        with self.assertRaisesRegex(cx.CaptureError, "--shell"):
            cx.record("COM12", Path("unused.xyz"), 1.0, shell="COM15")


class FakeShell:
    """Answers shell commands with the echoed line, a reply and the prompt."""

    def __init__(self, replies):
        self.replies = replies  # command -> list of replies, used in order
        self.commands = []
        self.answer = b"IIS3DWB shell\r\niis3dwb> "  # greeting

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def write(self, data):
        command = data.decode("ascii").strip()
        self.commands.append(command)
        reply = self.replies[command].pop(0)
        self.answer = f"{command}\r\n{reply}\r\n".encode("ascii") + cx.SHELL_PROMPT
        return len(data)

    def read_until(self, expected):
        answer, self.answer = self.answer, b""
        return answer


class ShellTest(unittest.TestCase):
    def run_with_shell(self, shell, recorder):
        fake_serial = SimpleNamespace(Serial=lambda *a, **k: shell, SerialException=OSError)
        with patch.dict(sys.modules, serial=fake_serial), \
                patch.object(cx, "_record_tcp", side_effect=recorder) as recording, \
                patch.object(cx.time, "sleep"):
            return cx.record("tcp://node.local:5001", Path("x.xyz"), 60, None, shell="COM15"), recording

    def test_shell_selects_tcp_then_returns_to_usb_after_busy(self):
        shell = FakeShell({"output tcp": ["ok output tcp"],
                           "output usb": ["busy close data connection and wait for capture to stop",
                                          "ok output usb"]})

        def recorder(*args):
            self.assertEqual(shell.commands, ["output tcp"])
            return {"trailer": "missing (tcp)"}

        result, recording = self.run_with_shell(shell, recorder)
        self.assertEqual(result, {"trailer": "missing (tcp)"})
        self.assertEqual(shell.commands, ["output tcp", "output usb", "output usb"])
        recording.assert_called_once_with(("node.local", 5001), Path("x.xyz"), 60, None)

    def test_shell_returns_to_usb_when_the_capture_fails_or_is_interrupted(self):
        for error in (cx.CaptureError("CRC error"), KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__):
                shell = FakeShell({"output tcp": ["ok output tcp"], "output usb": ["ok output usb"]})
                with self.assertRaises(type(error)):
                    self.run_with_shell(shell, error)
                self.assertEqual(shell.commands, ["output tcp", "output usb"])

    def test_refused_output_tcp_does_not_record(self):
        shell = FakeShell({"output tcp": ["busy close data connection and wait for capture to stop"]})
        with self.assertRaisesRegex(cx.CaptureError, "refused output tcp: busy"):
            self.run_with_shell(shell, AssertionError("must not record"))
        self.assertEqual(shell.commands, ["output tcp"])

    def test_reply_without_echo_from_older_firmware(self):
        shell = FakeShell({})
        shell.write = lambda data: setattr(shell, "answer", b"ok output usb\r\n" + cx.SHELL_PROMPT)
        self.assertEqual(cx.shell_exchange(shell, "output usb"), "ok output usb")


class CycleFrameTest(unittest.TestCase):
    def test_a_cycle_result_is_kept_and_is_no_final_status(self):
        # Its body begins with layout 1, which would read as the final flag of a STATUS frame.
        body = (Path(__file__).parent / "fixtures/cycle_frames/bearing.bin").read_bytes()[28:-3]
        stream, session = Stream(), cx.Session()
        session.feed(stream.info() + stream.frame(cx.CYCLE, 64, body))
        self.assertIsNone(session.trailer)
        self.assertEqual(session.cycles, [(64, body)])
        self.assertEqual(session.frame_types["CYCLE"][0], 1)


if __name__ == "__main__":
    unittest.main()
