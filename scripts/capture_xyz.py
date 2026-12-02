"""Record and independently verify IIS3DWB XYZ1 sessions on Windows."""

import argparse
import json
from pathlib import Path
import struct
import sys
import time
import zlib

HEADER = struct.Struct("<4sBHQ")
CRC = struct.Struct("<I")
START = struct.Struct("<BIb")
END = struct.Struct("<QQ6I")
SAMPLES_PER_BLOCK = 64
# STATS: rate, window size, busy time and dropped windows (u32), then 3 axes x 6 float32.
STATS_SIZE = 4 * 4 + 3 * 6 * 4
PAYLOAD_SIZES = {1: START.size, 2: 6 * SAMPLES_PER_BLOCK, 3: END.size, 5: STATS_SIZE}


class CaptureError(Exception):
    pass


class Session:
    def __init__(self, keep_samples=False):
        self.pending = bytearray()
        self.raw = bytearray() if keep_samples else None
        self.stats = []
        self.samples = 0
        self.metadata = None
        self.trailer = None
        self.diagnostic = ""

    def feed(self, chunk):
        self.pending.extend(chunk)
        while self.pending:
            if self.trailer is not None:
                raise CaptureError("Unexpected bytes after END")
            if len(self.pending) < HEADER.size:
                return
            magic, kind, size, index = HEADER.unpack_from(self.pending)
            if magic != b"XYZ1" or (
                size != PAYLOAD_SIZES.get(kind) and not (kind == 4 and 0 < size <= 64)
                and not (kind == 3 and END.size < size <= END.size + 63)
            ):
                raise CaptureError("Invalid XYZ1 frame header")
            payload_end = HEADER.size + size
            frame_end = payload_end + CRC.size
            if len(self.pending) < frame_end:
                return
            if CRC.unpack_from(self.pending, payload_end)[0] != zlib.crc32(self.pending[:payload_end]):
                raise CaptureError("CRC error")
            payload = self.pending[HEADER.size:payload_end]
            self._accept(kind, index, payload)
            del self.pending[:frame_end]

    def _accept(self, kind, index, payload):
        if kind == 4:
            raise CaptureError(f"Device: {payload.decode('ascii', errors='replace')}")
        if kind == 1:
            if self.metadata is not None or index != 0:
                raise CaptureError("Unexpected START")
            self.metadata = START.unpack(payload)
        elif self.metadata is None:
            raise CaptureError("Missing START")
        elif kind == 2:
            if index != self.samples:
                raise CaptureError(f"Sample index {index}, expected {self.samples}")
            self.samples += SAMPLES_PER_BLOCK
            if self.raw is not None:
                self.raw.extend(payload)
        elif kind == 5:
            self.stats.append((index, bytes(payload)))
        else:
            if index != self.samples:
                raise CaptureError(f"END sample count {index}, file contains {self.samples}")
            self.trailer = END.unpack_from(payload)
            self.diagnostic = payload[END.size:].decode("ascii", errors="replace")

    def report(self, min_seconds=0):
        if self.trailer is None:
            raise CaptureError("Capture incomplete: missing or truncated END")
        first, last, fifo, spi, tag, dropped, high_water, interrupts = self.trailer
        for count, label in ((fifo, "FIFO overrun"), (spi, "SPI errors"),
                             (tag, "FIFO tag errors"), (dropped, "dropped blocks")):
            if count:
                suffix = f" ({self.diagnostic})" if self.diagnostic else ""
                raise CaptureError(f"{label}: {count}{suffix}")
        if not interrupts:
            raise CaptureError("No INT1 watermark interrupts received")
        if self.samples < 2 * SAMPLES_PER_BLOCK or last <= first:
            raise CaptureError("Capture too short to measure the sample rate")
        full_scale, nominal, fine = self.metadata
        if full_scale != 2 or nominal != 26667:
            raise CaptureError("Unexpected sensor range or nominal sample rate")
        duration = (last - first) / 1e6
        if duration < min_seconds:
            raise CaptureError(f"Capture duration {duration:.3f}s is under {min_seconds:g}s")
        estimated = nominal * (1 + 0.0015 * fine)
        measured = (self.samples - SAMPLES_PER_BLOCK) / duration
        if abs(measured / estimated - 1) > 0.01:
            raise CaptureError(f"Sample rate {measured:.2f} Hz differs from {estimated:.2f} Hz by over 1%")
        return {
            "samples": self.samples,
            "duration_s": duration,
            "full_scale_g": full_scale,
            "nominal_hz": nominal,
            "internal_freq_fine": fine,
            "estimated_sensor_hz": estimated,
            "measured_hz": measured,
            "ring_high_water_blocks": high_water,
            "watermark_interrupts": interrupts,
            "stats_windows": len(self.stats),
        }


def verify(stream, min_seconds=0):
    session = Session()
    while chunk := stream.read(65536):
        session.feed(chunk)
    return session.report(min_seconds)


def record(port, output, seconds):
    import serial

    if output.exists():
        raise CaptureError(f"Output already exists: {output}")
    partial = output.with_name(output.name + ".partial")
    session = Session()
    with partial.open("xb") as recording, serial.Serial(
        port, baudrate=115200, timeout=0.02, write_timeout=1, xonxoff=False, rtscts=False
    ) as connection:
        # The device starts a session when the port opens. Keep its START frame in the
        # input buffer. The START command only matters for older firmware.
        connection.write(b"START\n")
        deadline = time.monotonic() + 5
        stop_at = None
        stop_sent = False
        next_report = time.monotonic() + 60
        try:
            while session.trailer is None:
                now = time.monotonic()
                if stop_at is not None and now >= stop_at and not stop_sent:
                    connection.write(b"STOP\n")
                    stop_sent = True
                    deadline = now + 10
                chunk = connection.read(8192)
                if chunk:
                    recording.write(chunk)
                    session.feed(chunk)
                    if not stop_sent:
                        deadline = now + 5
                    if stop_at is None and session.samples:
                        # Give the device a full interval between acquired block timestamps.
                        stop_at = now + seconds + 0.1
                elif now >= deadline:
                    raise CaptureError("Capture incomplete: timed out waiting for the ESP32")
                if now >= next_report:
                    print(f"{session.samples:,} XYZ samples received", file=sys.stderr, flush=True)
                    next_report = now + 60
        finally:
            if not stop_sent:
                try:
                    connection.write(b"STOP\n")
                except serial.SerialException:
                    pass
    with partial.open("rb") as recording:
        result = verify(recording, min_seconds=seconds)
    partial.rename(output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("record")
    capture.add_argument("port")
    capture.add_argument("output", type=Path)
    capture.add_argument("--seconds", type=float, default=3600)
    check = commands.add_parser("verify")
    check.add_argument("input", type=Path)
    check.add_argument("--min-seconds", type=float, default=0)
    args = parser.parse_args()
    try:
        if args.command == "record":
            if not 0 < args.seconds < float("inf"):
                parser.error("--seconds must be finite and positive")
            result = record(args.port, args.output, args.seconds)
        else:
            with args.input.open("rb") as recording:
                result = verify(recording, args.min_seconds)
    except (CaptureError, OSError, ImportError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
