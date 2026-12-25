#!/usr/bin/env python3
"""Read the cycle results (frame type 0xE7) of the vibration sensor node.

Reference reader for the gateway. Standard library only, Python 3.9 or newer, one file, so it can
be copied. Format and rules: docs/firmware/can-edge-protocol.md.

    python cycle_reader.py cycles.bin             print every frame and the stream counters as JSON
    python cycle_reader.py cycles.bin --points    print the storage points instead
    some-program | python cycle_reader.py -

As a module:

    reader = CycleReader(payloads=True)           # splits the byte stream itself
    pairs = reader.feed(data) + reader.finish()   # (record, payload) of one delivery
    refused = reader.take_refused()               # archive and acknowledge as refused
    record = decode_payload(payload)              # after another parser of the same envelope
    tracker = CycleTracker()                      # repeated and missing cycles
    times = delivery_times([record for record, _ in pairs], received_at)
    for (record, payload), (ts, source) in zip(pairs, times):
        store(points(record, tags, ts, source, payload, tracker.add(record)))
"""

import argparse
import base64
from datetime import datetime, timedelta, timezone
import json
import math
import struct
import sys

PREFIX, SUFFIX = 0xAA, 0x85
CYCLE = 0xE7
MAX_PAYLOAD = 4096
OUTPUT_HZ = 10000  # nominal rate of the analysed samples

AXES = ("x", "y", "z")
KINDS = ("interval", "shadow", "command", "replay")
FLAGS = ("utc_valid", "rate_measured", "speed_valid", "load_valid", "state_steady",
         "health_reference", "learning", "envelope_valid", "window_short", "speed_test")
QUALITY = ("gap", "saturation", "capture_error")
LOAD_UNITS = ("none", "N", "kN", "N*m", "mV/V", "%")
CHANNELS = tuple(f"{axis}_{feature}" for axis in AXES for feature in ("rms", "peak", "kurtosis"))
HEALTH = ("none", "learning", "normal", "notice")
EVIDENCE = ("none", "single_line", "harmonics", "ambiguous")
VERDICTS = ("unknown", "learning", "normal", "notice", "warning", "alarm")
STATES = ("ok", "degraded", "invalid")
REASONS = ("none", "geometry", "band", "acceleration", "pulse_train", "pulse_coverage",
           "pulse_spacing", "speed_step", "revolutions", "speed_range", "configured_speed",
           "signal", "work_buffer")
SIGNAL_PROBLEMS = ("too_short", "flat", "clipped", "dropout", "low_level", "knock")
METHODS = ("shaft_locked_removed",)
COMPONENTS = ("bpfo", "bpfi", "bsf", "ftf")
LINE_STATUS = ("not_scored", "clear", "hint", "suspect")
OWNER_SHAFT, NONE_U8, NEVER = 254, 255, 0xFFFFFFFF

HEADER = struct.Struct(">IIQQ")
FIXED = struct.Struct(">BBHHH8If2H2B3H"      # A: up to offset 56
                      "3f2BHfH2B"            # B: up to offset 80
                      "18f" "HfHfHf" "H"     # C and D: up to offset 172
                      "2BH2I9f"              # E: up to offset 220
                      "2H2f2BH")             # F: up to offset 236
SECTION = struct.Struct(">BBH")
BEARING_ID, BEARING_VERSION = 1, 1
BEARING_HEAD = struct.Struct(">6B7H3f")
BEARING_AXIS = struct.Struct(">4B2H")
BEARING_LINE = struct.Struct(">4B2f")
assert (FIXED.size, BEARING_HEAD.size, BEARING_AXIS.size, BEARING_LINE.size) == (236, 32, 8, 12)


IDENTITY_END = HEADER.size + 24  # payload bytes up to the end of the cycle number


class FrameError(ValueError):
    """A frame with a correct CRC and a content that this reader cannot use."""


def _crc_table():
    table = []
    for byte in range(256):
        for _ in range(8):
            byte = (byte >> 1) ^ 0xA001 if byte & 1 else byte >> 1
        table.append(byte)
    return table


_CRC_TABLE = _crc_table()


def crc16(data):
    """CRC-16/MODBUS: start 0xFFFF, reflected polynomial 0xA001."""
    crc = 0xFFFF
    for byte in data:
        crc = (crc >> 8) ^ _CRC_TABLE[(crc ^ byte) & 0xFF]
    return crc


def _real(value):
    """None for every value that is not finite, otherwise the shortest number with these 32 bits."""
    if not math.isfinite(value):
        return None
    packed = struct.pack(">f", value)
    for digits in range(1, 9):
        short = float(f"{value:.{digits}g}")
        try:
            if struct.pack(">f", short) == packed:
                return short
        except OverflowError:  # rounded up beyond the largest float32
            pass
    return float(f"{value:.9g}")


def _name(code, names):
    return names[code] if code < len(names) else f"code_{code}"


def _bits(mask, names):
    return [names[bit] if bit < len(names) else f"bit_{bit}" for bit in range(16) if mask >> bit & 1]


def _unless(value, missing):
    return None if value == missing else value


def _bearing(data):
    """Section 1, version 1. Entries may be longer than known, never shorter."""
    if len(data) < BEARING_HEAD.size:
        raise FrameError("bearing section is too short")
    (head, axis_bytes, line_bytes, axes, lines, number, method, rules, pulses, balls, low, high, _,
     ball, pitch, angle) = BEARING_HEAD.unpack_from(data)
    if (head < BEARING_HEAD.size or axis_bytes < BEARING_AXIS.size or line_bytes < BEARING_LINE.size
            or not 1 <= axes <= len(AXES)
            or len(data) != head + axes * (axis_bytes + lines * line_bytes)):
        raise FrameError("bearing section has inconsistent lengths")
    section = {
        "number": number, "method": _bits(method, METHODS), "rules_revision": rules,
        "pulses_per_rev": pulses, "rolling_elements": balls, "band_low_hz": low,
        "band_high_hz": high, "ball_mm": _real(ball), "pitch_mm": _real(pitch),
        "angle_deg": _real(angle), "axes": {},
    }
    at = head
    for _ in range(axes):
        axis, state, reason, problems, revolutions, repaired = BEARING_AXIS.unpack_from(data, at)
        if axis >= len(AXES) or AXES[axis] in section["axes"]:
            raise FrameError("bearing section has an invalid or repeated axis")
        at += axis_bytes
        entry = {
            "state": _name(state, STATES), "reason": _name(reason, REASONS),
            "signal_problems": _bits(problems, SIGNAL_PROBLEMS), "revolutions": revolutions,
            "repaired_pulses": repaired, "lines": {},
        }
        for _ in range(lines):
            component, status, owner, confidence, order, score = BEARING_LINE.unpack_from(data, at)
            at += line_bytes
            entry["lines"][_name(component, COMPONENTS)] = {
                "status": _name(status, LINE_STATUS),
                "owner": (None if owner == NONE_U8 else "shaft" if owner == OWNER_SHAFT
                          else _name(owner, COMPONENTS)),
                "confidence_pct": _unless(confidence, NONE_U8),
                "order": _real(order), "score_db": _real(score),
            }
        section["axes"][AXES[axis]] = entry
    return section


def decode_payload(payload):
    """One 0xE7 payload (common header and body) as a dictionary of plain JSON values."""
    if len(payload) < HEADER.size + 4:
        raise FrameError("payload is too short")
    config_number, sequence, first_index, done_us = HEADER.unpack_from(payload)
    body = payload[HEADER.size:]
    layout, _, fixed_bytes = struct.unpack_from(">BBH", body)
    if layout != 1:
        raise FrameError(f"unknown layout {layout}")
    if fixed_bytes < FIXED.size:
        raise FrameError("fixed part is shorter than layout 1")
    if len(body) < fixed_bytes + 2:
        raise FrameError("payload ends in the fixed part")
    v = iter(FIXED.unpack_from(body))
    take = lambda count: [next(v) for _ in range(count)]

    (_, kind, _, flags, algorithm, node, firmware, boot, cycle, config_id, clock, sync_age,
     samples) = take(13)
    rate, fft, velocity_fft, range_g, quality, clipped, lost, bus = take(8)
    speed, variation, load, unit, state, map_version, temperature, battery, charge, _ = take(10)
    features = [take(6) for _ in AXES]
    strongest = [take(2) for _ in AXES]
    segments, = take(1)
    health, _, notices, reference, baseline = take(5)
    deviation = take(9)
    low, high, envelope_rms, repetition, evidence, verdict, _ = take(7)

    record = {
        "header": {"config_number": config_number, "sequence": sequence,
                   "first_index": first_index, "done_us": done_us},
        "layout": layout, "kind": _name(kind, KINDS), "flags": _bits(flags, FLAGS),
        "algorithm": algorithm, "node": f"{node:08x}",
        "firmware": f"{firmware >> 16}.{firmware >> 8 & 0xFF}.{firmware & 0xFF}",
        "boot": f"{boot:08x}", "cycle": cycle, "config_id": config_id,
        "time": {"utc_s": clock if flags & 1 else None,
                 "clock_s": None if flags & 1 else _unless(clock, 0),
                 "sync_age_s": _unless(sync_age, NEVER)},
        "window": {"samples": samples, "sensor_rate_hz": _real(rate), "fft_size": fft,
                   "velocity_fft_size": velocity_fft, "segments": segments, "range_g": range_g,
                   "quality": _bits(quality, QUALITY), "clipped_samples": clipped,
                   "lost_blocks": lost, "bus_errors": bus},
        "state": {"speed_rpm": _real(speed), "speed_variation_pct": _real(variation),
                  "load": _real(load), "load_unit": _name(unit, LOAD_UNITS),
                  "class": _unless(state, NONE_U8), "map_version": map_version,
                  "temperature_c": _real(temperature), "battery_mv": _unless(battery, 0),
                  "charge_pct": _unless(charge, NONE_U8)},
        "axes": {
            axis: {**dict(zip(("mean", "rms", "peak", "crest", "kurtosis", "velocity_rms_mm_s"),
                              map(_real, values))),
                   "strongest_bin": line[0], "strongest_amplitude": _real(line[1])}
            for axis, values, line in zip(AXES, features, strongest)},
        "health": {"status": _name(health, HEALTH), "notices": _bits(notices, CHANNELS),
                   "reference_revision": reference, "baseline_revision": baseline,
                   "deviation": dict(zip(CHANNELS, map(_real, deviation)))},
        "envelope": {"low_hz": low, "high_hz": high, "rms": _real(envelope_rms),
                     "repetition_hz": _real(repetition), "evidence": _name(evidence, EVIDENCE)},
        "verdict": _name(verdict, VERDICTS),
    }

    # The bands start at the length the frame names, not at 236.
    at = fixed_bytes
    band_set, count = body[at], body[at + 1]
    at += 2
    end = at + 2 * (count + 1) + 4 * len(AXES) * count
    if count > 8 or len(body) < end:
        raise FrameError("payload ends in the bands")
    edges = struct.unpack_from(f">{count + 1}H", body, at)
    values = struct.unpack_from(f">{len(AXES) * count}f", body, at + 2 * (count + 1))
    record["bands"] = {
        "set": band_set, "edges_hz": list(edges),
        "rms": {axis: [_real(x) for x in values[i * count:(i + 1) * count]]
                for i, axis in enumerate(AXES)}}

    record["bearings"], record["unknown_sections"] = [], []
    at = end
    while at < len(body):
        if len(body) - at < SECTION.size:
            raise FrameError("payload ends in a section header")
        section, version, length = SECTION.unpack_from(body, at)
        at += SECTION.size
        if length > len(body) - at:
            raise FrameError("section is longer than the payload")
        if (section, version) == (BEARING_ID, BEARING_VERSION):
            bearing = _bearing(body[at:at + length])
            if any(bearing["number"] == other["number"] for other in record["bearings"]):
                raise FrameError("repeated bearing number")
            record["bearings"].append(bearing)
        else:
            record["unknown_sections"].append({"id": section, "version": version, "length": length})
        at += length
    return record


def refusal(payload, error):
    """What a gateway needs to acknowledge a 0xE7 payload as refused and to archive it. The node,
    boot and cycle number stand at the same place in every layout; a payload that ends before
    them has none (None)."""
    node = boot = cycle = None
    if len(payload) >= IDENTITY_END:
        node, = struct.unpack_from(">I", payload, HEADER.size + 8)
        boot, cycle = struct.unpack_from(">II", payload, HEADER.size + 16)
        node, boot = f"{node:08x}", f"{boot:08x}"
    return {"error": str(error), "node": node, "boot": boot, "cycle": cycle, "payload": payload}


class CycleReader:
    """Finds cycle frames in a byte stream that arrives in pieces of any size.

    feed() and finish() return records, with payloads=True pairs (record, payload).
    """

    def __init__(self, payloads=False):
        self._buffer = bytearray()
        self._payloads = payloads
        self._refused = []
        self.stream = {"bytes": 0, "cycle_frames": 0, "other_frames": 0, "rejected_frames": 0,
                       "bad_frames": 0, "discarded_bytes": 0}

    def feed(self, data):
        """Adds bytes. Returns the records of all cycle frames that are complete now."""
        self.stream["bytes"] += len(data)
        self._buffer += data
        return self._scan(final=False)

    def finish(self):
        """At the end of a file or connection, or after 10 s without a byte. An unfinished frame
        can hide complete ones, when a damaged length field or a stray 0xAA announced more bytes
        than came."""
        return self._scan(final=True)

    def take_refused(self):
        """The frames with a correct CRC that decode_payload() could not use since the last call,
        see refusal(). None is ever dropped: call it after every feed() and finish(), then the
        list is never larger than the bytes just read."""
        refused, self._refused = self._refused, []
        return refused

    def _drop_prefix(self):
        self.stream["bad_frames"] += 1
        self.stream["discarded_bytes"] += 1
        del self._buffer[:1]

    def _scan(self, final):
        buffer, records = self._buffer, []
        while buffer:
            start = buffer.find(PREFIX)
            if start:
                skipped = len(buffer) if start < 0 else start
                self.stream["discarded_bytes"] += skipped
                del buffer[:skipped]
                continue
            size = 7 + int.from_bytes(buffer[2:4], "big")
            if len(buffer) >= 4 and size > MAX_PAYLOAD + 7:
                self._drop_prefix()
            elif len(buffer) < 4 or len(buffer) < size:
                if not final:
                    break
                self._drop_prefix()
            elif (buffer[size - 1] != SUFFIX
                  or crc16(buffer[1:size - 3]) != int.from_bytes(buffer[size - 3:size - 1], "big")):
                self._drop_prefix()
            else:
                kind, payload = buffer[1], bytes(buffer[4:size - 3])
                del buffer[:size]
                if kind != CYCLE:
                    self.stream["other_frames"] += 1
                    continue
                try:
                    record = decode_payload(payload)
                    records.append((record, payload) if self._payloads else record)
                    self.stream["cycle_frames"] += 1
                except FrameError as error:
                    self.stream["rejected_frames"] += 1
                    self._refused.append(refusal(payload, error))
        return records


class CycleTracker:
    """Recognises repeated and missing cycles by node, boot and cycle number.

    Per boot it keeps the ranges [first, last] of the numbers seen, so a jump costs no memory.
    Beyond KEEP ranges it forgets the oldest one: about numbers up to "forgotten_to" it knows
    nothing any more and says so.
    `state` holds plain JSON values: save it, so that a restart of the gateway forgets nothing.
    """

    KEEP = 1000  # ranges per boot

    def __init__(self, state=None):
        self.state = state if state is not None else {}

    def add(self, record):
        """"new", "repeat", or "unknown" when the cycle is older than the memory. Only a "repeat"
        may be dropped. points() takes the answer."""
        cycle = record["cycle"]
        boot = self.state.setdefault(f"{record['node']}-{record['boot']}",
                                     {"forgotten_to": -1, "seen": []})
        seen = boot["seen"]
        if cycle <= boot["forgotten_to"]:
            return "unknown"
        after = 0  # index of the first range that starts behind this cycle
        while after < len(seen) and seen[after][0] <= cycle:
            after += 1
        if after and cycle <= seen[after - 1][1]:
            return "repeat"
        seen.insert(after, [cycle, cycle])
        for left in (after, after - 1):  # join with the neighbours
            if 0 <= left < len(seen) - 1 and seen[left][1] + 1 == seen[left + 1][0]:
                seen[left:left + 2] = [[seen[left][0], seen[left + 1][1]]]
        if len(seen) > self.KEEP:
            boot["forgotten_to"] = seen.pop(0)[1]
        return "new"

    def missing(self, node, boot):
        """Ranges [first, last] of cycle numbers that never came, up to the last one seen. A boot
        starts at 1; for the first boot seen of a node, counting starts at its first number, and
        after forgetting behind the forgotten ones."""
        key = f"{node}-{boot}"
        if key not in self.state:
            return []
        seen, forgotten_to = self.state[key]["seen"], self.state[key]["forgotten_to"]
        boots = [name for name in self.state if name.startswith(f"{node}-")]
        gaps = [[left[1] + 1, right[0] - 1] for left, right in zip(seen, seen[1:])]
        start = (forgotten_to + 1 if forgotten_to >= 0 else 1 if boots[0] != key
                 else seen[0][0])
        if start < seen[0][0]:
            gaps.insert(0, [start, seen[0][0] - 1])
        return gaps


AHEAD_S = 60  # a node clock further ahead of the gateway than this is wrong


def _window_length(record):
    """From the window start in the record to its last sample. 0 without a measurement."""
    samples = max(record["window"]["samples"] - 1, 0)
    return timedelta(microseconds=samples * 1_000_000 // OUTPUT_HZ)


def _output_hz(record):
    """Real rate of the analysed samples: 3/8 of the sensor rate when the node measured it."""
    rate = record["window"]["sensor_rate_hz"]
    measured = "rate_measured" in record["flags"] and rate is not None and rate > 0
    return rate * 3 / 8 if measured else OUTPUT_HZ


def delivery_times(records, received_at, clock=None):
    """[(UTC time of the last sample of the window, source)] for the records of one delivery, in
    the order they came: everything a node sends at one contact, or one live frame.

    node      the node knew UTC: the same result however often and late the frame arrives
    clock     the node only had its own clock: distance to `clock`, the (node, boot, seconds,
              UTC time of receipt) from the greeting of the node. Without it the last sample of
              the last record counts as measured at `received_at`
    receipt   neither: receive time, 1 ms apart so that no point overwrites another
    """
    result = []
    if clock is None and records:
        last = records[-1]
        own = last["time"]["clock_s"]
        clock = last["node"], last["boot"], own, received_at - _window_length(last)
    for behind, record in zip(range(len(records) - 1, -1, -1), records):
        time = record["time"]
        if time["utc_s"] is not None:
            ts = datetime.fromtimestamp(time["utc_s"], timezone.utc) + _window_length(record)
            if ts <= received_at + timedelta(seconds=AHEAD_S):
                result.append((ts, "node"))
                continue
        elif (time["clock_s"] is not None and clock[2] is not None
              and clock[:2] == (record["node"], record["boot"]) and clock[2] >= time["clock_s"]):
            age = timedelta(seconds=clock[2] - time["clock_s"])
            result.append((clock[3] - age + _window_length(record), "clock"))
            continue
        result.append((received_at - timedelta(milliseconds=behind), "receipt"))
    return result


def points(record, tags, ts, source, payload=None, seen="new"):
    """The record as storage points {measurement, tags, ts, fields}, the form of the gateway's
    point spool. Values that are not available are left out, so a field keeps one type.

    seen is the answer of CycleTracker.add(). A "repeat" gives no points. An "unknown" cycle is
    never lost and never counted twice: with a time from the node the points overwrite an earlier
    copy, without it only the raw payload is stored, because the time would differ."""
    if seen == "repeat":
        return []
    raw_only = seen == "unknown" and source != "node"
    if raw_only and payload is None:
        raise ValueError("an unknown cycle without a time from the node needs its payload")
    tags = {**tags, "node": record["node"]}
    result = []

    def add(measurement, fields, **extra):
        fields = {key: value for key, value in fields.items() if value is not None}
        if fields:
            result.append({"measurement": measurement, "tags": {**tags, **extra}, "ts": ts,
                           "fields": fields})

    if payload is not None:
        add("esp_cycle_frame", {"payload": base64.b64encode(payload).decode("ascii")})
    if raw_only:
        return result
    window, state, health = record["window"], record["state"], record["health"]
    add("esp_cycle", {
        "boot": record["boot"], "cycle": record["cycle"], "kind": record["kind"],
        "firmware": record["firmware"], "config_id": record["config_id"],
        "algorithm": record["algorithm"], "time_source": source,
        "sync_age_s": record["time"]["sync_age_s"], "flags": ",".join(record["flags"]),
        "verdict": record["verdict"], "verdict_code": _code(record["verdict"], VERDICTS),
        "measured": window["samples"] > 0, "window_samples": window["samples"],
        "quality": ",".join(window["quality"]), "range_g": window["range_g"],
        "sensor_rate_hz": window["sensor_rate_hz"], "clipped_samples": window["clipped_samples"],
        "lost_blocks": window["lost_blocks"], "bus_errors": window["bus_errors"],
        "speed_rpm": state["speed_rpm"], "speed_variation_pct": state["speed_variation_pct"],
        "load": state["load"], "load_unit": state["load_unit"], "state_class": state["class"],
        "state_map_version": state["map_version"], "temperature_c": state["temperature_c"],
        "battery_mv": state["battery_mv"], "charge_pct": state["charge_pct"],
        "health_status": health["status"], "reference_revision": health["reference_revision"],
        "baseline_revision": health["baseline_revision"],
        "envelope_rms": record["envelope"]["rms"],
        "envelope_repetition_hz": record["envelope"]["repetition_hz"],
    })
    if window["samples"] == 0:
        return result
    for axis in AXES:
        values = record["axes"][axis]
        diagnosed = [bearing["axes"][axis] for bearing in record["bearings"]
                     if axis in bearing["axes"]]
        problems = [name for entry in diagnosed for name in entry["signal_problems"]]
        add("esp_cycle_axis", {
            **{key: values[key] for key in ("mean", "rms", "peak", "crest", "kurtosis",
                                            "velocity_rms_mm_s", "strongest_amplitude")},
            "quality": ",".join(window["quality"]),
            "signal_problems": ",".join(dict.fromkeys(problems)) if diagnosed else None,
            "strongest_hz": (values["strongest_bin"] * _output_hz(record) / window["fft_size"]
                             if window["fft_size"] and values["strongest_amplitude"] is not None
                             else None),
            **{f"deviation_{feature}": health["deviation"][f"{axis}_{feature}"]
               for feature in ("rms", "peak", "kurtosis")},
        }, channel=axis)
        edges = record["bands"]["edges_hz"]
        for band, value in enumerate(record["bands"]["rms"][axis]):
            add("esp_cycle_band", {"rms": value}, channel=axis,
                band=f"{edges[band]}-{edges[band + 1]}")
    for bearing in record["bearings"]:
        number = str(bearing["number"])
        for axis, entry in bearing["axes"].items():
            add("esp_bearing", {
                "state": entry["state"], "reason": entry["reason"],
                "signal_problems": ",".join(entry["signal_problems"]),
                "revolutions": entry["revolutions"], "repaired_pulses": entry["repaired_pulses"],
                **{key: bearing[key] for key in (
                    "rules_revision", "pulses_per_rev", "rolling_elements", "ball_mm", "pitch_mm",
                    "angle_deg", "band_low_hz", "band_high_hz")},
            }, channel=axis, bearing=number)
            for component, line in entry["lines"].items():
                hz = (line["order"] * state["speed_rpm"] / 60
                      if line["order"] is not None and state["speed_rpm"] is not None else None)
                add("esp_bearing_line", {
                    **line, "status_code": _code(line["status"], LINE_STATUS), "hz": hz,
                }, channel=axis, bearing=number, component=component)
    return result


def _code(name, names):
    return names.index(name) if name in names else int(name.rpartition("_")[2])


def read_all(data, reads=()):
    """Everything in `data`, delivered in pieces of the sizes `reads` and then the rest."""
    reader, records, refused, at = CycleReader(), [], [], 0
    for size in (*reads, len(data)):
        records += reader.feed(data[at:at + size])
        refused += reader.take_refused()
        at += size
    records += reader.finish()
    refused += reader.take_refused()
    refused = [{**entry, "payload": base64.b64encode(entry["payload"]).decode("ascii")}
               for entry in refused]
    return {"frames": records, "refused": refused, "stream": reader.stream}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Print cycle results of the vibration node as JSON.")
    parser.add_argument("file", help="file with frames, - for standard input")
    parser.add_argument("--points", action="store_true", help="print the storage points")
    args = parser.parse_args(argv)
    try:
        if args.file == "-":
            data = sys.stdin.buffer.read()
        else:
            with open(args.file, "rb") as file:
                data = file.read()
    except OSError as error:
        parser.exit(1, f"{error}\n")
    result = read_all(data)
    if result["refused"]:
        print(f"refused frames: {result['stream']['rejected_frames']}, last: "
              f"{result['refused'][-1]['error']}", file=sys.stderr)
    if args.points:
        tracker, frames = CycleTracker(), result["frames"]
        times = delivery_times(frames, datetime.now(timezone.utc))
        result = [{**point, "ts": point["ts"].isoformat()}
                  for record, (ts, source) in zip(frames, times) if tracker.add(record) != "repeat"
                  for point in points(record, {}, ts, source)]
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
