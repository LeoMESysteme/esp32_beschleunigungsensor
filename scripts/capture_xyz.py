"""Record and independently verify IIS3DWB data port sessions (frame format v1) on Windows.

Every frame: 0xAA, type (u8), payload length (u16), payload, CRC-16/MODBUS over type, length
and payload (u16), 0x85. Integers and floats are big-endian. Every payload starts with
configuration number (u32), sequence (u32), sample index (u64) and uptime in us (u64).
"""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import struct
import sys
import time

PREFIX = 0xAA
SUFFIX = 0x85
PROTOCOL_VERSION = 1
INFO, RAW, STATS, SPECTRUM, STATUS, ERROR, EVENT = range(0xE0, 0xE7)
TYPE_NAMES = {INFO: "INFO", RAW: "RAW", STATS: "STATS", SPECTRUM: "SPECTRUM", STATUS: "STATUS",
              ERROR: "ERROR", EVENT: "EVENT"}

ENVELOPE = struct.Struct(">BBH")
COMMON = struct.Struct(">IIQQ")
# version, sensor id, full scale g, frequency trim, sensor Hz, output Hz, window samples,
# FFT size, FFT hop, spectrum interval s, m/s^2 per count
INFO_BODY = struct.Struct(">BBBbIIIHHIf")
RAW_HEAD = struct.Struct(">BBH")
STATS_HEAD = struct.Struct(">III")
STATS_VALUES = struct.Struct(">18f")
# axis, kind, first bin, bins, total bins, segments, period samples, bin width Hz, dropped
SPECTRUM_HEAD = struct.Struct(">BBHHHHIfI")
STATUS_BODY = struct.Struct(">BQQ6I")
STATUS_FINAL = 1
# kind (1 start, 2 end), flags, axis, feature, event id, value, median, MAD, threshold,
# first raw sample, end of the raw samples (0 in the start frame)
EVENT_BODY = struct.Struct(">BBBBIffffQQ")
EVENT_START, EVENT_END = 1, 2
RAW_SENSOR, RAW_EVENT = 0, 1
MAX_EVENT_RAW = 682  # samples per RAW frame of stream 1, so the payload stays below 4096
SAMPLES_PER_BLOCK = 64
MAX_PAYLOAD = 4096
FIXED_SIZES = {
    INFO: COMMON.size + INFO_BODY.size,
    STATS: COMMON.size + STATS_HEAD.size + STATS_VALUES.size,
    EVENT: COMMON.size + EVENT_BODY.size,
}


def _crc_table():
    table = []
    for byte in range(256):
        crc = byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
        table.append(crc)
    return table


CRC_TABLE = _crc_table()


def crc16(data):
    """CRC-16/MODBUS: init 0xFFFF, reflected polynomial 0xA001."""
    crc = 0xFFFF
    for byte in data:
        crc = (crc >> 8) ^ CRC_TABLE[(crc ^ byte) & 0xFF]
    return crc


def encode(kind, config, sequence, index, timestamp_us, body=b""):
    """One frame. Used by the tests and as executable documentation of the format."""
    payload = COMMON.pack(config, sequence, index, timestamp_us) + body
    checked = struct.pack(">BH", kind, len(payload)) + payload
    return bytes([PREFIX]) + checked + struct.pack(">H", crc16(checked)) + bytes([SUFFIX])


@dataclass
class Frame:
    kind: int
    config: int
    sequence: int
    index: int
    timestamp_us: int
    body: bytes


class CaptureError(Exception):
    pass


class Session:
    def __init__(self, keep_samples=False):
        self.pending = bytearray()
        self.raw = bytearray() if keep_samples else None  # big-endian int16 x, y, z
        self.stats = []  # (sample index at 10 kHz, body)
        self.spectra = []  # decoded SPECTRUM chunks, see _spectrum()
        self.events = []  # decoded EVENT frames
        self.event_raw = []  # (first 10 kHz index, big-endian int16 x, y, z) per RAW stream 1
        self.event_raw_end = 0
        self.infos = []
        self.samples = 0
        self.sequence = None
        self.config = None
        self.first_block_us = None
        self.last_block_us = None
        self.trailer = None
        self.diagnostic = ""

    @property
    def info(self):
        return self.infos[-1] if self.infos else None

    def feed(self, chunk):
        self.pending.extend(chunk)
        while self.pending:
            if self.trailer is not None:
                raise CaptureError("Unexpected bytes after the final STATUS")
            if self.pending[0] != PREFIX:
                raise CaptureError(f"Lost frame sync: byte 0x{self.pending[0]:02X}")
            if len(self.pending) < ENVELOPE.size:
                return
            _, kind, size = ENVELOPE.unpack_from(self.pending)
            expected = FIXED_SIZES.get(kind)
            if kind == RAW and size < COMMON.size + RAW_HEAD.size:
                expected = -1
            if kind not in TYPE_NAMES or size < COMMON.size or size > MAX_PAYLOAD or (
                expected is not None and size != expected
            ):
                raise CaptureError(f"Invalid frame header: type 0x{kind:02X}, length {size}")
            end = ENVELOPE.size + size
            if len(self.pending) < end + 3:
                return
            if self.pending[end + 2] != SUFFIX:
                raise CaptureError("Missing frame suffix 0x85")
            crc = struct.unpack_from(">H", self.pending, end)[0]
            if crc != crc16(self.pending[1:end]):
                raise CaptureError("CRC error")
            config, sequence, index, timestamp = COMMON.unpack_from(self.pending, ENVELOPE.size)
            body = bytes(self.pending[ENVELOPE.size + COMMON.size:end])
            del self.pending[:end + 3]
            self._accept(Frame(kind, config, sequence, index, timestamp, body))

    def _accept(self, frame):
        if frame.kind == ERROR:
            raise CaptureError(f"Device: {frame.body.decode('ascii', errors='replace')}")
        expected = 0 if self.sequence is None else self.sequence + 1
        if frame.sequence != expected:
            raise CaptureError(f"Sequence {frame.sequence}, expected {expected}")
        self.sequence = frame.sequence
        if frame.kind == INFO:
            self._info(frame)
            return
        if self.info is None:
            raise CaptureError("Missing INFO before the first data frame")
        if frame.config != self.config:
            raise CaptureError(f"Configuration {frame.config} without INFO")
        if frame.kind == RAW:
            self._raw(frame)
        elif frame.kind == STATS:
            self.stats.append((frame.index, frame.body))
        elif frame.kind == SPECTRUM:
            self._spectrum(frame)
        elif frame.kind == EVENT:
            self._event(frame)
        else:
            self._status(frame)

    def _info(self, frame):
        fields = INFO_BODY.unpack(frame.body)
        names = ("version", "sensor_id", "full_scale_g", "frequency_trim", "sensor_rate_hz",
                 "output_rate_hz", "window_samples", "fft_size", "fft_hop",
                 "spectrum_interval_s", "m_s2_per_count")
        info = dict(zip(names, fields))
        if info["version"] != PROTOCOL_VERSION:
            raise CaptureError(f"Unsupported protocol version {info['version']}")
        if self.infos and frame.config == self.config:
            raise CaptureError("Repeated INFO without a configuration change")
        info["config"] = frame.config
        info["from_sample"] = self.samples
        self.config = frame.config
        self.infos.append(info)

    def _raw(self, frame):
        stream, axes, count = RAW_HEAD.unpack_from(frame.body)
        if len(frame.body) != RAW_HEAD.size + 6 * count:
            raise CaptureError("RAW length does not match its sample count")
        if stream == RAW_EVENT and axes == 3 and 0 < count <= MAX_EVENT_RAW:
            if frame.index < self.event_raw_end:
                raise CaptureError(f"Event raw index {frame.index} overlaps {self.event_raw_end}")
            self.event_raw.append((frame.index, frame.body[RAW_HEAD.size:]))
            self.event_raw_end = frame.index + count
            return
        if (stream, axes, count) != (RAW_SENSOR, 3, SAMPLES_PER_BLOCK):
            raise CaptureError(f"Unexpected RAW layout {stream}/{axes}/{count}")
        if frame.index != self.samples:
            raise CaptureError(f"Sample index {frame.index}, expected {self.samples}")
        if self.first_block_us is None:
            self.first_block_us = frame.timestamp_us
        self.last_block_us = frame.timestamp_us
        self.samples += SAMPLES_PER_BLOCK
        if self.raw is not None:
            self.raw.extend(frame.body[RAW_HEAD.size:])

    def _spectrum(self, frame):
        head = SPECTRUM_HEAD.unpack_from(frame.body)
        axis, kind, first, bins, total, segments, period, width, dropped = head
        if axis > 2 or kind != 0 or first + bins > total or not bins:
            raise CaptureError(f"Invalid SPECTRUM chunk axis {axis} bins {first}+{bins}/{total}")
        if len(frame.body) != SPECTRUM_HEAD.size + 4 * bins:
            raise CaptureError("SPECTRUM length does not match its bin count")
        self.spectra.append({
            "index": frame.index, "timestamp_us": frame.timestamp_us, "axis": axis,
            "first_bin": first, "bins": bins, "total_bins": total, "segments": segments,
            "period_samples": period, "bin_width_hz": width, "dropped": dropped,
            "data": frame.body[SPECTRUM_HEAD.size:],
        })

    def _event(self, frame):
        fields = EVENT_BODY.unpack(frame.body)
        names = ("kind", "flags", "axis", "feature", "id", "value", "median", "mad",
                 "threshold", "raw_first", "raw_end")
        event = dict(zip(names, fields), index=frame.index, timestamp_us=frame.timestamp_us)
        if event["kind"] not in (EVENT_START, EVENT_END) or event["axis"] > 2 or event["feature"] > 2:
            raise CaptureError(f"Invalid EVENT frame {event}")
        self.events.append(event)

    def _status(self, frame):
        flags, *trailer = STATUS_BODY.unpack_from(frame.body)
        if not flags & STATUS_FINAL:
            return
        if frame.index != self.samples:
            raise CaptureError(f"STATUS sample count {frame.index}, file contains {self.samples}")
        self.trailer = trailer
        self.diagnostic = frame.body[STATUS_BODY.size:].decode("ascii", errors="replace")

    def complete_spectra(self):
        """Number of spectra whose three axes arrived completely."""
        missing = {}
        for chunk in self.spectra:
            axes = missing.setdefault(chunk["index"], [chunk["total_bins"]] * 3)
            axes[chunk["axis"]] -= chunk["bins"]
        return sum(axes == [0, 0, 0] for axes in missing.values())

    def report(self, min_seconds=0):
        if self.trailer is None:
            raise CaptureError("Capture incomplete: missing or truncated final STATUS")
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
        info = self.infos[0]
        if info["full_scale_g"] != 2 or info["sensor_rate_hz"] != 26667:
            raise CaptureError("Unexpected sensor range or nominal sample rate")
        if (first, last) != (self.first_block_us, self.last_block_us):
            raise CaptureError("STATUS block times differ from the RAW frame times")
        duration = (last - first) / 1e6
        if duration < min_seconds:
            raise CaptureError(f"Capture duration {duration:.3f}s is under {min_seconds:g}s")
        estimated = info["sensor_rate_hz"] * (1 + 0.0015 * info["frequency_trim"])
        measured = (self.samples - SAMPLES_PER_BLOCK) / duration
        if abs(measured / estimated - 1) > 0.01:
            raise CaptureError(f"Sample rate {measured:.2f} Hz differs from {estimated:.2f} Hz by over 1%")
        return {
            "samples": self.samples,
            "duration_s": duration,
            "sensor_id": f"0x{info['sensor_id']:02X}",
            "full_scale_g": info["full_scale_g"],
            "nominal_hz": info["sensor_rate_hz"],
            "internal_freq_fine": info["frequency_trim"],
            "estimated_sensor_hz": estimated,
            "measured_hz": measured,
            "ring_high_water_blocks": high_water,
            "watermark_interrupts": interrupts,
            "frames": self.sequence + 1,
            "configurations": [{"config": i["config"], "from_sample": i["from_sample"],
                                "spectrum_interval_s": i["spectrum_interval_s"]}
                               for i in self.infos],
            "stats_windows": len(self.stats),
            "spectra": self.complete_spectra(),
            "events": sum(e["kind"] == EVENT_START for e in self.events),
            "event_raw_samples": sum(len(data) // 6 for _, data in self.event_raw),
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
        # The device starts a session when the port opens. START only matters after a STOP.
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
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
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
