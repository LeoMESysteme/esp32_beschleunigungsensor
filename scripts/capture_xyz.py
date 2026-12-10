"""Record and independently verify IIS3DWB data port sessions on Windows.

Every frame: 0xAA, type (u8), payload length (u16), payload, CRC-16/MODBUS over type, length
and payload (u16), 0x85. Integers and floats are big-endian. Every payload starts with
configuration number (u32), sequence (u32), sample index (u64) and uptime in us (u64).
"""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import math
import struct
import sys
import time

PREFIX = 0xAA
SUFFIX = 0x85
PROTOCOL_VERSION = 1
MONITORING_VERSION = 2
FULL_PROFILE, MONITORING_PROFILE = "full", "monitoring"
PROFILE_COMMANDS = {FULL_PROFILE: b"FULL\nSTART\n", MONITORING_PROFILE: b"MONITOR\n"}
INFO, RAW, STATS, SPECTRUM, STATUS, ERROR, EVENT = range(0xE0, 0xE7)
TYPE_NAMES = {INFO: "INFO", RAW: "RAW", STATS: "STATS", SPECTRUM: "SPECTRUM", STATUS: "STATUS",
              ERROR: "ERROR", EVENT: "EVENT"}

ENVELOPE = struct.Struct(">BBH")
COMMON = struct.Struct(">IIQQ")
# version, sensor id, full scale g, frequency trim, sensor Hz, output Hz, window samples,
# FFT size, FFT hop, spectrum interval s, m/s^2 per count, then profile byte 1 for v2 only
INFO_BODY = struct.Struct(">BBBbIIIHHIf")
INFO_SIZES = (COMMON.size + INFO_BODY.size, COMMON.size + INFO_BODY.size + 1)
RAW_HEAD = struct.Struct(">BBH")
STATS_HEAD = struct.Struct(">III")
STATS_VALUES = struct.Struct(">18f")
# axis, kind, first bin, bins, total bins, segments, period samples, bin width Hz, dropped
SPECTRUM_HEAD = struct.Struct(">BBHHHHIfI")
STATUS_BODY = struct.Struct(">BQQ6I")
STATUS_FINAL = 1
# Non-final STATUS once per 1 s window: flags (2), phase, minutes, learned windows, learn
# windows, k, floor RMS/peak/kurtosis, median and MAD for X, Y, Z x RMS, peak, kurtosis, options
# (bit 0 impact rhythm mode, bit 1 drop triggers)
STATUS_BASELINE = 2
BASELINE_BODY = struct.Struct(">BBHIIf3f18fB")
BASELINE_RHYTHM, BASELINE_DROP = 1, 2
# Baseline v2 band group (docs/firmware/baseline-v2-design.md, section 8.1): one header and
# nine channel frames per window, all non-final STATUS frames with the window's first sample.
STATUS_BAND_HEADER, STATUS_BAND_CHANNEL = 4, 8
BAND_HEADER_BODY = struct.Struct(">BBBBIIIIff3fII")
BAND_CHANNEL_BODY = struct.Struct(">BBBB10fI12x")
BAND_HOLDING, BAND_FIXED, BAND_REFERENCE, BAND_DROP, BAND_RHYTHM = 1, 2, 4, 8, 16
VERDICT_ABOVE, VERDICT_BELOW, VERDICT_OUTSIDE, VERDICT_LEARNED, VERDICT_PENDING, VERDICT_IGNORED = (
    1, 2, 4, 8, 16, 32)
BAND_CHANNELS = 9
PHASES = ("off", "learning", "armed", "event")
SIGMA_PER_MAD = 1.4826
# kind (1 start, 2 end, 3 provisional), flags, axis, feature, event id, value, median, MAD,
# threshold, first raw sample, end of the raw samples (0 in the start and provisional frames)
EVENT_BODY = struct.Struct(">BBBBIffffQQ")
EVENT_START, EVENT_END, EVENT_PROVISIONAL = 1, 2, 3
FAST_CHUNK = 1000  # 10 kHz samples of a fast-path chunk
RAW_SENSOR, RAW_EVENT = 0, 1
MAX_EVENT_RAW = 682  # samples per RAW frame of stream 1, so the payload stays below 4096
SAMPLES_PER_BLOCK = 64
MAX_PAYLOAD = 4096
FIXED_SIZES = {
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
    def __init__(self, keep_samples=False, expected_profile=None):
        self.pending = bytearray()
        self.raw = bytearray() if keep_samples else None  # big-endian int16 x, y, z
        self.stats = []  # (sample index at 10 kHz, body)
        self.spectra = []  # decoded SPECTRUM chunks, see _spectrum()
        self.events = []  # decoded EVENT frames
        self.baselines = []  # decoded baseline STATUS frames, see _baseline()
        self.bands = []  # complete v2 band groups, see _band_header() and _band_channel()
        self.band_group = None  # group being received
        self.incomplete_bands = 0
        self.event_raw = []  # (first 10 kHz index, big-endian int16 x, y, z) per RAW stream 1
        self.event_raw_end = 0
        self.event_raw_samples = 0
        self.infos = []
        self.samples = 0  # native XYZ samples received on RAW stream 0
        self.acquired_samples = 0  # native XYZ sample count from the final STATUS
        self.profile = None
        self.expected_profile = expected_profile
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
            ) or (kind == INFO and size not in INFO_SIZES):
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
            if self.profile == MONITORING_PROFILE:
                raise CaptureError("Unexpected SPECTRUM in monitoring profile")
            self._spectrum(frame)
        elif frame.kind == EVENT:
            self._event(frame)
        else:
            self._status(frame)

    def _info(self, frame):
        fields = INFO_BODY.unpack_from(frame.body)
        names = ("version", "sensor_id", "full_scale_g", "frequency_trim", "sensor_rate_hz",
                 "output_rate_hz", "window_samples", "fft_size", "fft_hop",
                 "spectrum_interval_s", "m_s2_per_count")
        info = dict(zip(names, fields))
        version = info["version"]
        extension = frame.body[INFO_BODY.size:]
        if version == PROTOCOL_VERSION and not extension:
            profile = FULL_PROFILE
        elif version == MONITORING_VERSION and extension == b"\x01":
            profile = MONITORING_PROFILE
            if info["spectrum_interval_s"]:
                raise CaptureError("Monitoring INFO must have a zero spectrum interval")
        else:
            raise CaptureError(f"Unsupported INFO version or profile (v{version}, {extension.hex()})")
        if self.profile is not None and profile != self.profile:
            raise CaptureError(f"Capture profile changed from {self.profile} to {profile}")
        if self.expected_profile is not None and profile != self.expected_profile:
            raise CaptureError(f"Requested {self.expected_profile} profile but device started {profile}")
        if self.infos and frame.config == self.config:
            raise CaptureError("Repeated INFO without a configuration change")
        info["config"] = frame.config
        # A later monitoring INFO does not carry a native sample boundary.
        info["from_sample"] = None if profile == MONITORING_PROFILE and self.infos else self.samples
        self.profile = profile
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
            self.event_raw_samples += count
            return
        if (stream, axes, count) != (RAW_SENSOR, 3, SAMPLES_PER_BLOCK):
            raise CaptureError(f"Unexpected RAW layout {stream}/{axes}/{count}")
        if self.profile == MONITORING_PROFILE:
            raise CaptureError("Unexpected RAW stream 0 in monitoring profile")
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
        if (event["kind"] not in (EVENT_START, EVENT_END, EVENT_PROVISIONAL) or event["axis"] > 2
                or event["feature"] > 2):
            raise CaptureError(f"Invalid EVENT frame {event}")
        self.events.append(event)

    def _status(self, frame):
        if frame.body[:1] == bytes([STATUS_BASELINE]):
            self._baseline(frame)
            return
        if frame.body[:1] == bytes([STATUS_BAND_HEADER]):
            self._band_header(frame)
            return
        if frame.body[:1] == bytes([STATUS_BAND_CHANNEL]):
            self._band_channel(frame)
            return
        flags, *trailer = STATUS_BODY.unpack_from(frame.body)
        if not flags & STATUS_FINAL:
            return
        if self.profile == FULL_PROFILE and frame.index != self.samples:
            raise CaptureError(f"STATUS sample count {frame.index}, file contains {self.samples}")
        self.acquired_samples = frame.index
        self.trailer = trailer
        self.diagnostic = frame.body[STATUS_BODY.size:].decode("ascii", errors="replace")

    def _baseline(self, frame):
        if len(frame.body) != BASELINE_BODY.size:
            raise CaptureError(f"Baseline STATUS length {len(frame.body)}, expected {BASELINE_BODY.size}")
        _, phase, minutes, learned, learn, k, *rest = BASELINE_BODY.unpack(frame.body)
        floors, values, options = rest[:3], rest[3:21], rest[21]
        if phase >= len(PHASES) or options & ~(BASELINE_RHYTHM | BASELINE_DROP):
            raise CaptureError(f"Invalid baseline STATUS phase {phase} options {options}")
        window = self.info["window_samples"]
        previous = self.baselines[-1]["index"] if self.baselines else -1
        if frame.index % window or frame.index <= previous:
            raise CaptureError(f"Baseline STATUS index {frame.index} is not a new window start")
        channels = []
        for channel in range(9):
            median, mad = values[2 * channel:2 * channel + 2]
            floor = floors[channel % 3]
            sigma = SIGMA_PER_MAD * mad
            drops = options & BASELINE_DROP and median >= floor and median > 0
            channels.append({"median": median, "mad": mad,
                             "on": max(median + k * sigma, floor),
                             "off": max(median + k / 2 * sigma, 0.8 * floor),
                             "drop_on": min(median - k * sigma, 0.5 * median) if drops else None,
                             "drop_off": min(median - k / 2 * sigma, 0.75 * median) if drops else None})
        self.baselines.append({
            "index": frame.index, "timestamp_us": frame.timestamp_us, "phase": PHASES[phase],
            "minutes": minutes, "learned_windows": learned, "learn_windows": learn, "k": k,
            "floor": floors, "rhythm": bool(options & BASELINE_RHYTHM),
            "drop": bool(options & BASELINE_DROP), "channels": channels,
        })

    def _band_header(self, frame):
        if len(frame.body) != BAND_HEADER_BODY.size:
            raise CaptureError(f"Band header length {len(frame.body)}, expected {BAND_HEADER_BODY.size}")
        (_, phase, state, layout, learned, learn, horizon, size, k, quantile, *rest) = (
            BAND_HEADER_BODY.unpack(frame.body))
        floors, adoptions, reference_age = rest[:3], rest[3], rest[4]
        if layout != 1 or phase >= len(PHASES):
            raise CaptureError(f"Invalid band header layout {layout} phase {phase}")
        window = self.info["window_samples"]
        previous = self.bands[-1]["index"] if self.bands else -1
        if frame.index % window or frame.index <= previous:
            raise CaptureError(f"Band header index {frame.index} is not a new window start")
        if not self.stats or self.stats[-1][0] != frame.index:
            raise CaptureError(f"Band header index {frame.index} does not follow its STATS frame")
        if self.band_group is not None:
            self.incomplete_bands += 1
        self.band_group = {
            "index": frame.index, "timestamp_us": frame.timestamp_us, "phase": PHASES[phase],
            "holding": bool(state & BAND_HOLDING), "fixed": bool(state & BAND_FIXED),
            "drop": bool(state & BAND_DROP), "rhythm": bool(state & BAND_RHYTHM),
            "learned_windows": learned, "learn_windows": learn, "horizon_windows": horizon,
            "set_size": size, "k": k, "quantile": quantile, "floor": list(floors),
            "adoptions": adoptions, "reference_age_s": reference_age,
            "channels": [None] * BAND_CHANNELS,
        }

    def _band_channel(self, frame):
        if len(frame.body) != BAND_CHANNEL_BODY.size:
            raise CaptureError(
                f"Band channel length {len(frame.body)}, expected {BAND_CHANNEL_BODY.size}")
        _, channel, verdict, health, *values = BAND_CHANNEL_BODY.unpack(frame.body)
        group = self.band_group
        if group is None or frame.index != group["index"] or channel >= BAND_CHANNELS or (
                group["channels"][channel] is not None):
            raise CaptureError(f"Band channel {channel} at {frame.index} without its header")
        on, off, drop_off, drop_on, center, spread, lo, hi, reference, ratio, pending = values
        # Where finite: drop trigger <= drop end <= lo <= center <= hi <= end <= trigger.
        chain = [v for v in (drop_on, drop_off, lo, center, hi, off, on) if math.isfinite(v)]
        if any(a > b * (1 + 1e-6) + 1e-9 for a, b in zip(chain, chain[1:])):
            raise CaptureError(f"Band channel {channel} at {frame.index} is not ordered: {chain}")
        group["channels"][channel] = {
            "verdict": verdict, "health": health, "on": on, "off": off, "drop_on": drop_on,
            "drop_off": drop_off, "center": center, "spread": spread, "lo": lo, "hi": hi,
            "reference": reference, "ratio": ratio, "pending": pending,
        }
        if all(c is not None for c in group["channels"]):
            self.bands.append(group)
            self.band_group = None

    def _check_monitoring_events(self):
        # The device produces exactly 3 outputs per 8 native inputs. STATUS counts full
        # 64-sample blocks, so the final 10 kHz bound is exact.
        output_samples = self.acquired_samples * 3 // 8
        chunks = iter(self.event_raw)
        chunk = next(chunks, None)
        start = None
        provisional = None  # provisional frame waiting for its start frame
        previous_end = 0
        for event in self.events:
            event_id = event["id"]
            first, end = event["raw_first"], event["raw_end"]
            if event["kind"] == EVENT_PROVISIONAL:
                if (start is not None or provisional is not None or first or end
                        or event["feature"] != 1 or event["index"] >= output_samples):
                    raise CaptureError(f"Invalid provisional EVENT for ID {event_id}")
                provisional = event
                continue
            if event["kind"] == EVENT_START:
                if (start is not None or end != 0 or event["index"] >= output_samples
                        or not previous_end <= first <= output_samples):
                    raise CaptureError(f"Invalid monitoring EVENT start for ID {event_id}")
                if provisional is not None and (
                        provisional["id"] != event_id or not event["flags"] & 1
                        or not event["index"] <= provisional["index"] < event["index"] + FAST_CHUNK):
                    raise CaptureError(f"Provisional EVENT {provisional['id']} does not match "
                                       f"the start of ID {event_id}")
                start, provisional = event, None
                continue
            if (start is None or start["id"] != event_id or start["raw_first"] != first
                    or event["index"] != end or not first <= end <= output_samples):
                raise CaptureError(f"Invalid monitoring EVENT end for ID {event_id}")

            position = first
            while position < end:
                if chunk is None or chunk[0] > position:
                    raise CaptureError(f"Event raw missing at 10 kHz index {position} for ID {event_id}")
                chunk_first, data = chunk
                position = chunk_first + len(data) // 6
                if chunk_first < first or position > end:
                    raise CaptureError(f"Event raw at 10 kHz index {chunk_first} is outside event range")
                chunk = next(chunks, None)
            previous_end = end
            start = None
        if start is not None:
            raise CaptureError(f"Missing monitoring EVENT end for ID {start['id']}")
        # A provisional frame without a start is allowed only for the chunk the session end cut off.
        if provisional is not None and provisional["index"] < output_samples // FAST_CHUNK * FAST_CHUNK:
            raise CaptureError(f"Provisional EVENT {provisional['id']} has no start frame")
        if chunk is not None:
            raise CaptureError(f"Event raw at 10 kHz index {chunk[0]} is outside event ranges")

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
        first, last, fifo, spi, tag, dropped, high_water, wakeups = self.trailer
        for count, label in ((fifo, "FIFO overrun"), (spi, "SPI errors"),
                             (tag, "FIFO tag errors"), (dropped, "dropped blocks")):
            if count:
                suffix = f" ({self.diagnostic})" if self.diagnostic else ""
                raise CaptureError(f"{label}: {count}{suffix}")
        if not wakeups:
            raise CaptureError("No FIFO reads: the device reported no FIFO wake-ups")
        if self.acquired_samples < 2 * SAMPLES_PER_BLOCK or last <= first:
            raise CaptureError("Capture too short to measure the sample rate")
        info = self.infos[0]
        if info["full_scale_g"] != 2 or info["sensor_rate_hz"] != 26667:
            raise CaptureError("Unexpected sensor range or nominal sample rate")
        if self.profile == FULL_PROFILE and (first, last) != (self.first_block_us, self.last_block_us):
            raise CaptureError("STATUS block times differ from the RAW frame times")
        if self.profile == MONITORING_PROFILE:
            if self.acquired_samples % SAMPLES_PER_BLOCK:
                raise CaptureError(f"Invalid monitoring STATUS sample count {self.acquired_samples}")
            self._check_monitoring_events()
        duration = (last - first) / 1e6
        if duration < min_seconds:
            raise CaptureError(f"Capture duration {duration:.3f}s is under {min_seconds:g}s")
        estimated = info["sensor_rate_hz"] * (1 + 0.0015 * info["frequency_trim"])
        measured = (self.acquired_samples - SAMPLES_PER_BLOCK) / duration
        if abs(measured / estimated - 1) > 0.01:
            raise CaptureError(f"Sample rate {measured:.2f} Hz differs from {estimated:.2f} Hz by over 1%")
        return {
            "profile": self.profile,
            "samples": self.samples,
            "acquired_samples": self.acquired_samples,
            "transmitted_samples": self.samples + self.event_raw_samples,
            "duration_s": duration,
            "sensor_id": f"0x{info['sensor_id']:02X}",
            "full_scale_g": info["full_scale_g"],
            "nominal_hz": info["sensor_rate_hz"],
            "internal_freq_fine": info["frequency_trim"],
            "estimated_sensor_hz": estimated,
            "measured_hz": measured,
            "ring_high_water_blocks": high_water,
            "fifo_wakeups": wakeups,
            "frames": self.sequence + 1,
            "configurations": [{"config": i["config"], "from_sample": i["from_sample"],
                                "spectrum_interval_s": i["spectrum_interval_s"]}
                               for i in self.infos],
            "stats_windows": len(self.stats),
            "spectra": self.complete_spectra(),
            "events": sum(e["kind"] == EVENT_START for e in self.events),
            "provisional_events": sum(e["kind"] == EVENT_PROVISIONAL for e in self.events),
            "baseline_frames": len(self.baselines),
            "band_groups": len(self.bands),
            "incomplete_band_groups": self.incomplete_bands + (self.band_group is not None),
            "event_raw_samples": self.event_raw_samples,
        }


def verify(stream, min_seconds=0):
    session = Session()
    while chunk := stream.read(65536):
        session.feed(chunk)
    return session.report(min_seconds)


def record(port, output, seconds, profile=FULL_PROFILE):
    import serial

    if profile not in PROFILE_COMMANDS:
        raise CaptureError(f"Unknown capture profile: {profile}")
    if output.exists():
        raise CaptureError(f"Output already exists: {output}")
    partial = output.with_name(output.name + ".partial")
    session = Session(expected_profile=profile)
    with partial.open("xb") as recording, serial.Serial(
        port, baudrate=115200, timeout=0.02, write_timeout=1, xonxoff=False, rtscts=False
    ) as connection:
        # Older firmware ignores FULL and starts when it receives START or the port opens.
        connection.write(PROFILE_COMMANDS[profile])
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
                    if stop_at is None and (session.samples or session.stats):
                        # Give the device a full interval between acquired block timestamps.
                        stop_at = now + seconds + 0.1
                elif now >= deadline:
                    raise CaptureError("Capture incomplete: timed out waiting for the ESP32")
                if now >= next_report:
                    if profile == MONITORING_PROFILE:
                        progress = (f"{len(session.stats):,} statistics windows, "
                                    f"{session.event_raw_samples:,} event XYZ samples received")
                    else:
                        progress = f"{session.samples:,} XYZ samples received"
                    print(progress, file=sys.stderr, flush=True)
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
    capture.add_argument("--profile", choices=PROFILE_COMMANDS, default=FULL_PROFILE)
    check = commands.add_parser("verify")
    check.add_argument("input", type=Path)
    check.add_argument("--min-seconds", type=float, default=0)
    args = parser.parse_args()
    try:
        if args.command == "record":
            if not 0 < args.seconds < float("inf"):
                parser.error("--seconds must be finite and positive")
            result = record(args.port, args.output, args.seconds, args.profile)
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
