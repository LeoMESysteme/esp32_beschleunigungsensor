import io
import struct
import unittest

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

    def info(self, interval=1):
        body = cx.INFO_BODY.pack(1, 0x7B, 2, -2, 26667, 10000, 10000, 4096, 2048, interval,
                                 0.061e-3 * 9.80665)
        return self.frame(cx.INFO, 0, body)

    def raw(self, index, timestamp):
        return self.frame(cx.RAW, index, cx.RAW_HEAD.pack(0, 3, 64) + DATA, timestamp)

    def status(self, index=128, fifo=0, interrupts=2, diagnostic=b""):
        body = cx.STATUS_BODY.pack(1, 100, 2500, fifo, 0, 0, 0, 7, interrupts) + diagnostic
        return self.frame(cx.STATUS, index, body)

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
        self.assertEqual(result["samples"], 128)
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

    def test_hardware_errors_and_missing_interrupts(self):
        for keywords, reason in (({"fifo": 1}, "FIFO"), ({"interrupts": 0}, "INT1")):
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


if __name__ == "__main__":
    unittest.main()
