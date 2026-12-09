"""Reference model for the on-device baseline, trigger and event recording (main/monitor.cpp).

check  replays the STATS frames of a recording through the baseline model and compares every
       EVENT frame and the 10 kHz event raw data (RAW stream 1) with it.
lead   replays a full-rate recording like check and reports, for every fast-path trigger, how
       many samples the first threshold crossing in the 100 ms chunk lies before the end of the
       chunk, where the current fast path decides (sensor node plan, package C).

The check assumes that the baseline was reset right before the recording (shell:
`baseline reset`, then open the data port) and that the trigger settings match the options
below. The defaults are the firmware defaults. Needs numpy. Use the project's .venv.
"""

import argparse
from collections import deque
from dataclasses import dataclass, field
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import capture_xyz, window_stats  # noqa: E402

F32 = np.float32
AXES = ("x", "y", "z")
FEATURES = ("rms", "peak", "kurtosis")
CHANNELS = len(AXES) * len(FEATURES)
MINUTE_WINDOWS = 60
RING_MINUTES = 1440
MIN_MINUTES = 2
CHUNK = 1000  # 100 ms fast path
SIGMA_PER_MAD = F32(1.4826)
OFF_FLOOR_RATIO = F32(0.8)
WINDOW = window_stats.WINDOW_SAMPLES
RATE = window_stats.OUTPUT_RATE_HZ
FLAG_FAST, FLAG_MAX, FLAG_SESSION = 1, 2, 4
RHYTHM_FLAGS = 8 | 16 | 32
# Thresholds may differ in the last bits: the ESP32-S3 can fuse multiply and add.
THRESHOLD_RTOL = 1e-6
# Chunk peaks from the float64 reference resampler differ slightly from the float32 device.
PEAK_ATOL = 5e-4


@dataclass
class Settings:
    enabled: bool = True
    k: float = 6.0
    floor: tuple = (0.1, 0.5, 6.0)
    learn_s: int = 3600
    pre_s: int = 2
    post_s: int = 2
    max_s: int = 30


def median32(values):
    """Median as the firmware computes it in float32: mean of the two middle values."""
    ordered = np.sort(np.asarray(values, dtype=F32))
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return F32((ordered[middle - 1] + ordered[middle]) / F32(2))


@dataclass
class Baseline:
    settings: Settings
    minute: list = field(default_factory=list)
    ring: deque = field(default_factory=lambda: deque(maxlen=RING_MINUTES))
    learned: int = 0
    median: np.ndarray = field(default_factory=lambda: np.zeros(CHANNELS, F32))
    mad: np.ndarray = field(default_factory=lambda: np.zeros(CHANNELS, F32))
    on: np.ndarray = field(default_factory=lambda: np.zeros(CHANNELS, F32))
    off: np.ndarray = field(default_factory=lambda: np.zeros(CHANNELS, F32))

    def __post_init__(self):
        self.update_thresholds()

    @property
    def valid(self):
        return len(self.ring) >= MIN_MINUTES

    def ready(self):
        return self.settings.enabled and self.valid and self.learned >= self.settings.learn_s

    def update_thresholds(self):
        k = F32(self.settings.k)
        for channel in range(CHANNELS):
            floor = F32(self.settings.floor[channel % len(FEATURES)])
            sigma = F32(SIGMA_PER_MAD * self.mad[channel])
            self.on[channel] = max(F32(self.median[channel] + F32(k * sigma)), floor)
            self.off[channel] = max(F32(self.median[channel] + F32(F32(0.5) * k * sigma)),
                                    F32(OFF_FLOOR_RATIO * floor))

    def learn(self, values):
        self.minute.append(np.asarray(values, F32))
        self.learned += 1
        if len(self.minute) < MINUTE_WINDOWS:
            return
        block = np.array(self.minute)
        self.minute = []
        self.ring.append(np.array([median32(block[:, c]) for c in range(CHANNELS)], F32))
        ring = np.array(self.ring)
        for channel in range(CHANNELS):
            median = median32(ring[:, channel])
            self.median[channel] = median
            self.mad[channel] = median32(np.abs(ring[:, channel] - median).astype(F32))
        self.update_thresholds()

    def strongest(self, values):
        """Channel with the largest distance above its trigger threshold, or None."""
        best, best_score = None, None
        for channel in range(CHANNELS):
            if not values[channel] > self.on[channel]:
                continue
            sigma = max(F32(SIGMA_PER_MAD * self.mad[channel]), F32(1e-9))
            score = F32((values[channel] - self.median[channel]) / sigma)
            if best is None or score > best_score:
                best, best_score = channel, score
        return best


def window_values(stats):
    return np.array([stats["axes"][axis][feature] for axis in AXES for feature in FEATURES], F32)


def chunk_peaks(resampled, means, first):
    """Peak per axis of the 100 ms chunk starting at `first`, relative to the given means."""
    peaks = []
    for axis in range(len(AXES)):
        values = resampled[axis][first:first + CHUNK]
        peaks.append(max(values.max() - means[axis], means[axis] - values.min()))
    return np.array(peaks)


def first_crossing(resampled, means, on, first, count=CHUNK):
    """First sample of the chunk [first, first + count) whose deviation from the window mean
    exceeds the peak trigger of its axis, as (sample, axis), or None.

    This is the reference for latching a fast-path alarm at the crossing instead of at the end
    of the chunk. A chunk has a crossing exactly when chunk_peaks() exceeds the trigger, so both
    detectors confirm the same events; only the decision time differs. The earliest sample wins,
    the lowest axis on a tie, and later crossings in the same chunk do not move it.
    """
    best = None
    for axis in range(len(AXES)):
        values = np.asarray(resampled[axis][first:first + count])
        deviation = np.maximum(values - means[axis], means[axis] - values)
        above = np.flatnonzero(deviation > on[axis])
        if above.size and (best is None or first + int(above[0]) < best[0]):
            best = (first + int(above[0]), axis)
    return best


def close(device, reference, rtol=0.0):
    return abs(float(device) - float(reference)) <= rtol * abs(float(reference))


class CheckError(ValueError):
    pass


def check_frame(event, model, channel, threshold_name):
    """Compares the baseline numbers of an EVENT frame with the replay."""
    expected = {"median": model.median[channel], "mad": model.mad[channel],
                "threshold": getattr(model, threshold_name)[channel]}
    for name, value in expected.items():
        rtol = THRESHOLD_RTOL if name == "threshold" else 0.0
        if not close(event[name], value, rtol):
            raise CheckError(f"Event {event['id']} {name}: device {event[name]!r}, "
                             f"reference {float(value)!r}")


def expected_raw_first(trigger, settings, last_raw_end):
    pre = settings.pre_s * RATE
    return max(trigger - pre if trigger > pre else 0, last_raw_end)


def replay(windows, resampled, events, settings, on_fast_trigger=None):
    """Replays the windows through the model and checks the device EVENT frames against it.

    windows: sorted (first index, decoded STATS) pairs, resampled: reference 10 kHz values per
    axis in m/s^2, events: decoded EVENT frames. The fast path uses the resampled values, so
    decisions within PEAK_ATOL of a threshold are counted as ambiguous instead of failing.
    """
    starts = {e["id"]: e for e in events if e["kind"] == capture_xyz.EVENT_START}
    ends = {e["id"]: e for e in events if e["kind"] == capture_xyz.EVENT_END}
    by_start = {e["index"]: e for e in starts.values()}
    by_end = {e["index"]: e for e in ends.values()}
    if len(by_start) != len(starts) or len(by_end) != len(ends):
        raise CheckError("Two events share a sample index")

    model = Baseline(settings)
    active = None  # start frame of the active event
    quiet_min = quiet_max = 0  # quiet windows in a row, with chunk peaks rounded up or down
    means = None
    last_raw_end = 0
    checked = {"window_triggers": 0, "fast_triggers": 0, "ends": 0}
    ambiguous = 0
    peak_channels = [axis * len(FEATURES) + 1 for axis in range(len(AXES))]

    def finish(device, end, length):
        nonlocal active, last_raw_end
        if device["flags"] & FLAG_MAX and length < settings.max_s * RATE:
            raise CheckError(f"Event {device['id']} ended early by max length")
        channel = active["axis"] * len(FEATURES) + active["feature"]
        if (device["axis"], device["feature"]) != (active["axis"], active["feature"]):
            raise CheckError(f"Event {device['id']}: end channel differs from the start")
        check_frame(device, model, channel, "off")
        if device["raw_end"] != end or device["raw_first"] != active["raw_first"]:
            raise CheckError(f"Event {device['id']}: raw range does not match")
        last_raw_end = end
        checked["ends"] += 1
        active = None

    for index, stats in windows:
        if index % WINDOW:
            raise CheckError(f"Window index {index} is not on a window boundary")
        end = index + WINDOW
        values = window_values(stats)
        loud_min = loud_max = False  # some chunk surely / possibly above an end threshold
        # Fast path: the 100 ms chunks of this window against the mean of the previous window.
        for first in range(index, end, CHUNK):
            if means is None or not (active or model.ready()):
                continue
            peaks = chunk_peaks(resampled, means, first)
            on, off = model.on[peak_channels], model.off[peak_channels]
            loud_min = loud_min or bool((peaks > off + PEAK_ATOL).any())
            loud_max = loud_max or bool((peaks > off - PEAK_ATOL).any())
            if active:
                continue
            device = by_start.get(first)
            if device and device["flags"] & FLAG_FAST:
                axis = device["axis"]
                channel = axis * len(FEATURES) + 1
                if device["feature"] != 1 or not peaks[axis] > on[axis] - PEAK_ATOL or \
                        abs(device["value"] - peaks[axis]) > PEAK_ATOL:
                    raise CheckError(f"Fast-path event {device['id']}: peak does not match")
                check_frame(device, model, channel, "on")
                if device["raw_first"] != expected_raw_first(first, settings, last_raw_end):
                    raise CheckError(f"Event {device['id']}: raw start does not match")
                if on_fast_trigger:
                    on_fast_trigger(device, first, means, on)
                checked["fast_triggers"] += 1
                active, quiet_min, quiet_max = device, 0, 0
            elif (peaks > on + PEAK_ATOL).any():
                raise CheckError(f"Missed fast-path trigger in chunk {first}")
            elif (peaks > on - PEAK_ATOL).any():
                ambiguous += 1
        means = [stats["axes"][axis]["mean"] for axis in AXES]

        if active:
            stats_quiet = bool((values <= model.off).all())
            quiet_min = quiet_min + 1 if stats_quiet and not loud_max else 0
            quiet_max = quiet_max + 1 if stats_quiet and not loud_min else 0
            length = end - active["index"]
            device = by_end.get(end)
            if device and device["id"] == active["id"]:
                if not device["flags"] & FLAG_MAX and quiet_max < settings.post_s:
                    raise CheckError(f"Event {device['id']} ended at {end} while not quiet")
                if quiet_min < settings.post_s and not device["flags"] & FLAG_MAX:
                    ambiguous += 1
                finish(device, end, length)
            elif quiet_min >= settings.post_s:
                raise CheckError(f"Event {active['id']} did not end at {end}")
            elif length >= settings.max_s * RATE:
                raise CheckError(f"Event {active['id']} exceeded the maximum length")
            elif quiet_max >= settings.post_s:
                ambiguous += 1
                quiet_max = settings.post_s - 1  # the device evidently saw a loud chunk
            continue

        channel = model.strongest(values) if model.ready() else None
        device = by_start.get(index)
        if channel is not None:
            if not device or device["flags"] & FLAG_FAST:
                raise CheckError(f"Missed window trigger at {index}, channel {channel}")
            if device["axis"] * len(FEATURES) + device["feature"] != channel or \
                    not close(device["value"], values[channel]):
                raise CheckError(f"Event {device['id']}: wrong channel or value")
            check_frame(device, model, channel, "on")
            if device["raw_first"] != expected_raw_first(index, settings, last_raw_end):
                raise CheckError(f"Event {device['id']}: raw starts at {device['raw_first']}, "
                                 f"expected {expected_raw_first(index, settings, last_raw_end)}")
            checked["window_triggers"] += 1
            active, quiet_min, quiet_max = device, 0, 0
        else:
            if device and not device["flags"] & FLAG_FAST:
                raise CheckError(f"Unexpected window trigger at {index}")
            if np.isfinite(values).all():
                model.learn(values)

    if active:
        device = ends.get(active["id"])
        if device:  # the session end frame may arrive after the final STATUS and get lost
            if not device["flags"] & FLAG_SESSION:
                raise CheckError(f"Event {device['id']}: unexpected end at {device['index']}")
            finish(device, device["index"], device["index"] - active["index"])
    if len(starts) != checked["window_triggers"] + checked["fast_triggers"]:
        raise CheckError("Some EVENT start frames do not match any trigger of the model")
    if len(ends) != checked["ends"]:
        raise CheckError("Some EVENT end frames do not match any event of the model")
    return model, {"events": len(starts), **checked, "ambiguous_decisions": ambiguous}


def check(path, settings):
    counts, session = window_stats.read_recording(path)
    if any(event["flags"] & RHYTHM_FLAGS for event in session.events):
        raise CheckError("Rhythm events require the firmware rhythm replay; "
                         "capture_xyz.py verify can check this recording's frame and sample integrity")
    taps = window_stats.header_taps()
    resampled = [window_stats.resample(counts[:, axis], taps) for axis in range(3)]
    windows = sorted((index, window_stats.decode_stats(body)) for index, body in session.stats)
    model, result = replay(windows, resampled, session.events, settings)
    starts = {e["id"]: e for e in session.events if e["kind"] == capture_xyz.EVENT_START}
    ends = {e["id"]: e for e in session.events if e["kind"] == capture_xyz.EVENT_END}
    raw = check_event_raw(session, resampled, starts, ends)
    return {
        "windows": len(windows),
        "learned_windows": model.learned,
        "baseline_minutes": len(model.ring),
        "ready_at_end": model.ready(),
        **result,
        **raw,
        "baseline": {f"{AXES[c // 3]}_{FEATURES[c % 3]}": {
            "median": float(model.median[c]), "mad": float(model.mad[c]),
            "trigger": float(model.on[c])} for c in range(CHANNELS)},
    }


def lead(path, settings):
    """Lead of a first-crossing fast path over the current one, per fast-path trigger."""
    counts, session = window_stats.read_recording(path)
    taps = window_stats.header_taps()
    resampled = [window_stats.resample(counts[:, axis], taps) for axis in range(3)]
    windows = sorted((index, window_stats.decode_stats(body)) for index, body in session.stats)
    triggers = []

    def record(device, first, means, on):
        crossing = first_crossing(resampled, means, on, first)
        if crossing is None:  # within PEAK_ATOL of the trigger: the device saw a crossing
            triggers.append({"id": device["id"], "chunk": first, "crossing": None})
            return
        sample, axis = crossing
        triggers.append({"id": device["id"], "chunk": first, "crossing": sample, "axis": AXES[axis],
                         "lead_samples": first + CHUNK - sample})

    _, result = replay(windows, resampled, session.events, settings, on_fast_trigger=record)
    leads = np.array([t["lead_samples"] for t in triggers if t["crossing"] is not None])
    summary = {}
    if leads.size:
        to_ms = 1000.0 / RATE
        summary = {"lead_ms_min": float(leads.min() * to_ms),
                   "lead_ms_median": float(np.median(leads) * to_ms),
                   "lead_ms_max": float(leads.max() * to_ms)}
    return {"windows": len(windows), "events": result["events"],
            "fast_triggers": result["fast_triggers"], "window_triggers": result["window_triggers"],
            "ambiguous_decisions": result["ambiguous_decisions"], **summary,
            "triggers": triggers}


def check_event_raw(session, resampled, starts, ends):
    """RAW stream 1 must cover every event range and match the reference within one count."""
    scale = window_stats.M_S2_PER_COUNT
    covered = {}
    worst = 0.0
    for first, data in session.event_raw:
        samples = np.frombuffer(data, dtype=">i2").reshape(-1, 3).astype(np.float64)
        stop = first + len(samples)
        if stop > len(resampled[0]):
            raise CheckError(f"Event raw at {first} beyond the recording")
        reference = np.stack([r[first:stop] for r in resampled], axis=1) / scale
        error = np.abs(samples - np.clip(np.round(reference), -32768, 32767)).max()
        worst = max(worst, float(error))
        if error > 1:
            raise CheckError(f"Event raw at {first} differs by {error:.0f} counts")
        covered[first] = stop
    missing = 0
    for event_id, start in starts.items():
        end = ends.get(event_id, {}).get("raw_end")
        if end is None:
            continue
        position = start["raw_first"]
        for first in sorted(covered):
            if covered[first] <= position or first >= end:
                continue
            missing += max(0, first - position)
            position = max(position, covered[first])
        missing += max(0, end - position)
    return {"event_raw_samples": sum(covered[f] - f for f in covered),
            "event_raw_missing": missing, "event_raw_worst_counts": worst}


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    defaults = Settings()
    for name in ("check", "lead"):
        verify = commands.add_parser(name)
        verify.add_argument("input", type=Path)
        verify.add_argument("--k", type=float, default=defaults.k)
        verify.add_argument("--floor", type=float, nargs=3, default=defaults.floor,
                            metavar=("RMS", "PEAK", "KURT"))
        verify.add_argument("--learn", type=int, default=defaults.learn_s)
        verify.add_argument("--pre", type=int, default=defaults.pre_s)
        verify.add_argument("--post", type=int, default=defaults.post_s)
        verify.add_argument("--max", type=int, default=defaults.max_s)
    args = parser.parse_args()
    settings = Settings(True, args.k, tuple(args.floor), args.learn, args.pre, args.post, args.max)
    try:
        result = (check if args.command == "check" else lead)(args.input, settings)
    except (ValueError, OSError, capture_xyz.CaptureError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
