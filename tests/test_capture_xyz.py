import io
import struct
import unittest
import zlib

from scripts import capture_xyz

HEADER = struct.Struct("<4sBHQ")
DATA = bytes(range(192)) * 2


def frame(kind, index, body):
    block = HEADER.pack(b"XYZ1", kind, len(body), index) + body
    return block + struct.pack("<I", zlib.crc32(block))


def start():
    return frame(1, 0, struct.pack("<BIb", 2, 26667, -2))


def end(index=128, fifo=0, interrupts=2):
    return frame(3, index, struct.pack("<QQ6I", 100, 2500, fifo, 0, 0, 0, 7, interrupts))


class FragmentedFile(io.BytesIO):
    def read(self, size=-1):
        return super().read(min(5, size) if size >= 0 else size)


class CaptureTest(unittest.TestCase):
    def test_fragmented_reads_preserve_samples_and_metadata(self):
        recording = FragmentedFile(start() + frame(2, 0, DATA) + frame(2, 64, DATA) + end())
        result = capture_xyz.verify(recording)
        self.assertEqual(result["samples"], 128)
        self.assertEqual(result["full_scale_g"], 2)
        self.assertAlmostEqual(result["estimated_sensor_hz"], 26667 * 0.997)
        self.assertAlmostEqual(result["measured_hz"], 64e6 / 2400)
        self.assertEqual(result["ring_high_water_blocks"], 7)

    def test_crc_error(self):
        corrupted = bytearray(frame(2, 0, DATA))
        corrupted[21] ^= 0x80
        with self.assertRaisesRegex(capture_xyz.CaptureError, "CRC"):
            capture_xyz.verify(io.BytesIO(start() + corrupted))

    def test_index_gap(self):
        with self.assertRaisesRegex(capture_xyz.CaptureError, "index"):
            capture_xyz.verify(io.BytesIO(start() + frame(2, 64, DATA) + end()))

    def test_missing_and_truncated_end(self):
        for suffix in (b"", end()[:-1]):
            with self.subTest(suffix=len(suffix)):
                with self.assertRaisesRegex(capture_xyz.CaptureError, "incomplete"):
                    capture_xyz.verify(io.BytesIO(start() + frame(2, 0, DATA) + suffix))

    def test_hardware_errors_and_missing_interrupts(self):
        prefix = start() + frame(2, 0, DATA) + frame(2, 64, DATA)
        for trailer, reason in ((end(fifo=1), "FIFO"), (end(interrupts=0), "INT1")):
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(capture_xyz.CaptureError, reason):
                    capture_xyz.verify(io.BytesIO(prefix + trailer))

    def test_device_diagnostic_is_kept_with_the_failed_recording(self):
        trailer = struct.pack("<QQ6I", 100, 2500, 0, 0, 1, 0, 7, 2)
        recording = start() + frame(3, 0, trailer + b"tag=0xFF expected slot=1")
        with self.assertRaisesRegex(capture_xyz.CaptureError, "tag=0xFF"):
            capture_xyz.verify(io.BytesIO(recording))

    def test_rejects_mismatched_trailer_and_short_run(self):
        prefix = start() + frame(2, 0, DATA) + frame(2, 64, DATA)
        with self.assertRaisesRegex(capture_xyz.CaptureError, "count"):
            capture_xyz.verify(io.BytesIO(prefix + end(index=64)))
        with self.assertRaisesRegex(capture_xyz.CaptureError, "duration"):
            capture_xyz.verify(io.BytesIO(prefix + end()), min_seconds=3600)

    def test_stats_frames_are_kept_with_the_samples(self):
        stats = struct.pack("<4I", 10000, 10000, 1234, 0) + struct.pack("<18f", *range(18))
        recording = start() + frame(2, 0, DATA) + frame(5, 0, stats) + frame(2, 64, DATA) + end()
        session = capture_xyz.Session(keep_samples=True)
        session.feed(recording)
        self.assertEqual(session.report()["stats_windows"], 1)
        self.assertEqual(session.stats, [(0, stats)])
        self.assertEqual(bytes(session.raw), DATA * 2)
        with self.assertRaisesRegex(capture_xyz.CaptureError, "header"):
            capture_xyz.verify(io.BytesIO(start() + frame(5, 0, stats[:-4])))

    def test_rejects_bytes_after_the_end(self):
        recording = start() + frame(2, 0, DATA) + frame(2, 64, DATA) + end() + b"log"
        with self.assertRaisesRegex(capture_xyz.CaptureError, "after END"):
            capture_xyz.verify(io.BytesIO(recording))


if __name__ == "__main__":
    unittest.main()
