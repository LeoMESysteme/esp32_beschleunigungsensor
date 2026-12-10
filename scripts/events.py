"""Reference model for the on-device baseline, trigger and event recording (main/monitor.cpp).

check  replays the STATS frames of a recording through the baseline model and compares every
       EVENT frame and the 10 kHz event raw data (RAW stream 1) with it.
lead   replays a full-rate recording like check and reports, for every fast-path trigger, how
       many samples the first threshold crossing in the 100 ms chunk lies before the end of the
       chunk, where the current fast path decides (sensor node plan, package C).

The model follows the recording: a recording with baseline v2 band groups (STATUS flags 4 and 8,
docs/firmware/baseline-v2-design.md) is replayed through the v2 band model, which also compares
every window's band, thresholds and verdict bits with the group the device sent. It takes k, q,
floors, mode, learning time and horizon from the band header. Older recordings use the v1
minute-median model and the options below.

The check assumes that the baseline was reset right before the recording (shell:
`baseline reset`, then open the data port) and that the remaining trigger settings match the
options below, including drop triggers (`trigger drop`, on by default). The defaults are the
firmware defaults. Monitoring recordings carry no raw stream, so their 100 ms fast path and
event raw data cannot be checked and are reported as unchecked. Needs numpy. Use the project's
.venv.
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
DROP_ON_RATIO, DROP_OFF_RATIO = F32(0.5), F32(0.75)
WINDOW = window_stats.WINDOW_SAMPLES
RATE = window_stats.OUTPUT_RATE_HZ
FLAG_FAST, FLAG_MAX, FLAG_SESSION = 1, 2, 4
FLAG_DROP = 64
RHYTHM_FLAGS = 8 | 16 | 32
# Thresholds may differ in the last bits: the ESP32-S3 can fuse multiply and add.
THRESHOLD_RTOL = 1e-6
# Chunk peaks from the float64 reference resampler differ slightly from the float32 device.
PEAK_ATOL = 5e-4


@dataclass
class Settings:
    enabled: bool = True
    k: float = 6.0  # v1 default; the v2 band takes k from the band header (default 3)
    floor: tuple = (0.1, 0.5, 6.0)
    learn_s: int = 3600
    pre_s: int = 2
    post_s: int = 2
    max_s: int = 30
    drop: bool = True
    fixed: bool = False
    horizon_s: int = 3600
    quantile: float = 0.99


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
    drop_on: np.ndarray = field(default_factory=lambda: np.zeros(CHANNELS, F32))
    drop_off: np.ndarray = field(default_factory=lambda: np.zeros(CHANNELS, F32))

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
            median = self.median[channel]
            if self.settings.drop and median >= floor and median > 0:
                self.drop_on[channel] = min(F32(median - F32(k * sigma)),
                                            F32(DROP_ON_RATIO * median))
                self.drop_off[channel] = min(F32(median - F32(F32(0.5) * k * sigma)),
                                             F32(DROP_OFF_RATIO * median))
            else:
                self.drop_on[channel] = self.drop_off[channel] = -np.inf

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
        """(channel, drop) with the largest distance outside its thresholds, or (None, False)."""
        best, best_score, best_drop = None, None, False
        for channel in range(CHANNELS):
            rise = values[channel] > self.on[channel]
            fall = values[channel] < self.drop_on[channel]
            if not (rise or fall):
                continue
            sigma = max(F32(SIGMA_PER_MAD * self.mad[channel]), F32(1e-9))
            score = F32(abs(F32(values[channel] - self.median[channel])) / sigma)
            if best is None or score > best_score:
                best, best_score, best_drop = channel, score, bool(fall)
        return best, best_drop

    def quiet(self, values):
        """Every value is back between the drop end and the end threshold."""
        return bool(((values <= self.off) & (values >= self.drop_off)).all())

    # The v1 model has no per-window band to compare.
    def begin_window(self, number, in_event):
        pass

    def judge(self, values, device_verdicts):
        return None

    def learn_window(self, values, number):
        if np.isfinite(values).all():
            self.learn(values)

    def check_band(self, group, values):
        pass


# ---- Baseline v2, stage A -----------------------------------------------------------------
RING_WINDOWS = 86400
MIN_LEARNED = 30
RECOMPUTE_EVERY = 10
APPLY_DELAY = 2
VERDICT_ABOVE, VERDICT_BELOW, VERDICT_OUTSIDE, VERDICT_LEARNED, VERDICT_IGNORED = 1, 2, 4, 8, 32
# Band numbers must match exactly up to the last bits a fused multiply-add can change.
BAND_RTOL = 1e-6


def quantile32(ordered, q):
    """numpy `linear` quantile as main/monitor.cpp computes it: float32 values, double weights."""
    position = (len(ordered) - 1) * float(F32(q))
    lower = int(position)
    below = float(ordered[lower])
    fraction = position - lower
    if fraction <= 0.0 or lower + 1 >= len(ordered):
        return F32(below)
    return F32(below + fraction * (float(ordered[lower + 1]) - below))


def band_stats(values, q):
    """center, spread, lo, hi of one learned set, as the firmware band task computes them."""
    if not len(values):
        return (F32(np.nan),) * 4
    ordered = np.sort(np.asarray(values, F32))
    center = quantile32(ordered, 0.5)
    lo = quantile32(ordered, F32(1) - F32(q))
    hi = quantile32(ordered, q)
    deviations = np.sort(np.abs(ordered - center).astype(F32))
    mad = quantile32(deviations, 0.5)
    return center, F32(SIGMA_PER_MAD * mad), lo, hi


class Band:
    """Baseline v2 stage A: learned window values, band task timing, thresholds and verdicts."""

    def __init__(self, settings):
        self.settings = settings
        self.rings = [deque(maxlen=RING_WINDOWS) for _ in range(CHANNELS)]
        self.learned = 0
        self.since_request = 0
        self.valid = False
        self.basis = 0
        self.size = 0
        self.job = None
        self.dirty = False
        self.center, self.spread, self.lo, self.hi = (np.full(CHANNELS, np.nan, F32)
                                                      for _ in range(4))
        self.on, self.off = np.full(CHANNELS, np.inf, F32), np.full(CHANNELS, np.inf, F32)
        self.drop_on = np.full(CHANNELS, -np.inf, F32)
        self.drop_off = np.full(CHANNELS, -np.inf, F32)
        self.verdicts = np.zeros(CHANNELS, np.uint8)

    # The EVENT frame fields of the v1 model.
    @property
    def median(self):
        return self.center

    @property
    def mad(self):
        return (self.spread / SIGMA_PER_MAD).astype(F32)

    def horizon(self):
        s = self.settings
        return min(max(s.learn_s if s.fixed else s.horizon_s, 1), RING_WINDOWS)

    def ready(self):
        target = max(self.settings.learn_s, MIN_LEARNED)
        return (self.settings.enabled and self.valid and self.basis >= target
                and self.size >= MIN_LEARNED)

    def update_thresholds(self):
        s = self.settings
        k = F32(s.k)
        for c in range(CHANNELS):
            floor = F32(s.floor[c % len(FEATURES)])
            if not self.valid or not np.isfinite(self.center[c]):
                self.on[c] = self.off[c] = np.inf
                self.drop_on[c] = self.drop_off[c] = -np.inf
                continue
            margin = F32(k * self.spread[c])
            self.on[c] = max(F32(self.hi[c] + margin), floor)
            self.off[c] = max(F32(self.hi[c] + F32(F32(0.5) * margin)), F32(OFF_FLOOR_RATIO * floor))
            if s.drop and floor > 0 and self.center[c] >= floor:
                self.drop_on[c] = F32(self.lo[c] - margin)
                self.drop_off[c] = F32(self.lo[c] - F32(F32(0.5) * margin))
            else:
                self.drop_on[c] = self.drop_off[c] = -np.inf
        self.dirty = False

    def request(self, number):
        if self.job is not None:
            return
        limit = self.horizon()
        stats = []
        size = RING_WINDOWS
        for ring in self.rings:
            count = min(len(ring), limit)
            values = list(ring)[len(ring) - count:]
            stats.append(band_stats(values, self.settings.quantile))
            size = min(size, count)
        self.job = {"apply_at": number + APPLY_DELAY, "basis": self.learned, "stats": stats,
                    "size": size}
        self.since_request = 0

    def begin_window(self, number, in_event):
        """Takes a due band unless an event holds the thresholds, as `window()` does."""
        if not in_event and self.job is not None and number >= self.job["apply_at"]:
            for c, (center, spread, lo, hi) in enumerate(self.job["stats"]):
                self.center[c], self.spread[c], self.lo[c], self.hi[c] = center, spread, lo, hi
            self.valid = True
            self.basis = self.job["basis"]
            self.size = self.job["size"]
            self.job = None
            self.dirty = True
        if self.dirty and not in_event:
            self.update_thresholds()

    def judge(self, values, device_verdicts):
        """Verdict bits of a window. A value within BAND_RTOL of a threshold takes the device's
        bit, so a last-bit difference does not desynchronise the learned sets."""
        ambiguous = 0
        armed = self.ready()
        for c, value in enumerate(values):
            if not np.isfinite(value):
                self.verdicts[c] = VERDICT_IGNORED
                continue
            if not armed:
                self.verdicts[c] = 0
                continue
            near = any(np.isfinite(t) and close(value, t, BAND_RTOL)
                       for t in (self.on[c], self.off[c], self.drop_on[c], self.drop_off[c]))
            if near and device_verdicts is not None:
                self.verdicts[c] = device_verdicts[c] & (VERDICT_ABOVE | VERDICT_BELOW | VERDICT_OUTSIDE)
                ambiguous += 1
                continue
            self.verdicts[c] = ((VERDICT_ABOVE if value > self.on[c] else 0)
                                | (VERDICT_BELOW if value < self.drop_on[c] else 0)
                                | (VERDICT_OUTSIDE if value > self.off[c] or value < self.drop_off[c]
                                   else 0))
        return ambiguous

    def learn_window(self, values, number):
        """Learning rules 1 and 2: all finite values while learning, values inside the end lines
        after arming in continuous mode. Called for windows without an event."""
        armed = self.ready()
        if armed and self.settings.fixed:
            return
        learned_any = False
        for c, value in enumerate(values):
            if not self.verdicts[c] & (VERDICT_IGNORED | VERDICT_OUTSIDE):
                self.rings[c].append(F32(value))
                self.verdicts[c] |= VERDICT_LEARNED
                learned_any = True
        if learned_any:
            self.learned += 1
            self.since_request += 1
        target = max(self.settings.learn_s, MIN_LEARNED)
        if (learned_any and self.since_request >= RECOMPUTE_EVERY) or (
                not armed and self.learned >= target and self.basis < target):
            self.request(number)

    def strongest(self, values):
        """(channel, drop) furthest beyond its trigger in spreads, or (None, False)."""
        best, best_score, best_drop = None, None, False
        for c in range(CHANNELS):
            rise = values[c] > self.on[c]
            fall = values[c] < self.drop_on[c]
            if not (rise or fall):
                continue
            spread = max(self.spread[c], F32(1e-9))
            score = F32(F32(self.drop_on[c] - values[c] if fall else values[c] - self.on[c]) / spread)
            if best is None or score > best_score:
                best, best_score, best_drop = c, score, bool(fall)
        return best, best_drop

    def quiet(self, values):
        return bool(((values <= self.off) & (values >= self.drop_off)).all())

    def check_band(self, group, values):
        """Compares the device's band group of this window with the model."""
        if group is None:
            raise CheckError("Window without a band group")
        names = ("center", "spread", "lo", "hi", "on", "off", "drop_on", "drop_off")
        for c, device in enumerate(group["channels"]):
            for name in names:
                model, value = float(getattr(self, name)[c]), float(device[name])
                same = (np.isnan(model) and np.isnan(value)) or model == value or (
                    np.isfinite(model) and close(value, model, BAND_RTOL))
                if not same:
                    raise CheckError(f"Window {group['index']} channel {c} {name}: device {value!r}, "
                                     f"reference {model!r}")
            if device["verdict"] != int(self.verdicts[c]):
                raise CheckError(f"Window {group['index']} channel {c} verdict: device "
                                 f"{device['verdict']}, reference {int(self.verdicts[c])}")
        if group["learned_windows"] != self.learned or group["set_size"] != self.size:
            raise CheckError(f"Window {group['index']}: learned {group['learned_windows']} set "
                             f"{group['set_size']}, reference {self.learned} set {self.size}")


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


def replay(windows, resampled, events, settings, bands=None, on_fast_trigger=None):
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

    groups = {group["index"]: group for group in bands or []}
    model = Band(settings) if bands else Baseline(settings)
    active = None  # start frame of the active event
    quiet_min = quiet_max = 0  # quiet windows in a row, with chunk peaks rounded up or down
    means = None
    last_raw_end = 0
    checked = {"window_triggers": 0, "fast_triggers": 0, "ends": 0, "band_groups": 0,
               "provisional": 0}
    ambiguous = 0
    peak_channels = [axis * len(FEATURES) + 1 for axis in range(len(AXES))]
    # Provisional frames (kind 3) of `trigger provisional on`: one per fast-path start.
    notes = {e["id"]: e for e in events if e["kind"] == capture_xyz.EVENT_PROVISIONAL}
    expect_notes = bool(notes)

    def provisional(device, first, on=None):
        """Checks the provisional frame of a fast-path start; returns 1 if ambiguous."""
        if not expect_notes:
            return 0
        note = notes.pop(device["id"], None)
        if note is None:
            raise CheckError(f"Fast-path event {device['id']}: no provisional frame")
        if events.index(note) > events.index(device) or not first <= note["index"] < first + CHUNK:
            raise CheckError(f"Provisional frame {note['id']} does not precede its chunk's start")
        checked["provisional"] += 1
        if resampled is None:
            return 0
        check_frame(note, model, note["axis"] * len(FEATURES) + 1, "on")
        # Crossings within PEAK_ATOL of the trigger may fall either way on the device.
        early = first_crossing(resampled, means, on - PEAK_ATOL, first)
        late = first_crossing(resampled, means, on + PEAK_ATOL, first)
        if early is None or not early[0] <= note["index"] <= (late or (first + CHUNK - 1,))[0]:
            raise CheckError(f"Provisional frame {note['id']}: crossing {note['index']} axis "
                             f"{note['axis']}, reference {late or early}")
        if early == late:
            if note["axis"] != late[1]:
                raise CheckError(f"Provisional frame {note['id']}: axis {note['axis']}, "
                                 f"reference {late[1]}")
            deviation = abs(resampled[note["axis"]][note["index"]] - means[note["axis"]])
            if abs(note["value"] - deviation) > PEAK_ATOL:
                raise CheckError(f"Provisional frame {note['id']}: value does not match")
            return 0
        return 1

    def finish(device, end, length):
        nonlocal active, last_raw_end
        if device["flags"] & FLAG_MAX and length < settings.max_s * RATE:
            raise CheckError(f"Event {device['id']} ended early by max length")
        channel = active["axis"] * len(FEATURES) + active["feature"]
        if (device["axis"], device["feature"]) != (active["axis"], active["feature"]):
            raise CheckError(f"Event {device['id']}: end channel differs from the start")
        check_frame(device, model, channel, "drop_off" if active["flags"] & FLAG_DROP else "off")
        if device["raw_end"] != end or device["raw_first"] != active["raw_first"]:
            raise CheckError(f"Event {device['id']}: raw range does not match")
        last_raw_end = end
        checked["ends"] += 1
        active = None

    for index, stats in windows:
        number = index // WINDOW  # the device counts windows; recordings may skip STATS frames
        if index % WINDOW:
            raise CheckError(f"Window index {index} is not on a window boundary")
        end = index + WINDOW
        values = window_values(stats)
        loud_min = loud_max = False  # some chunk surely / possibly above an end threshold
        # Fast path: the 100 ms chunks of this window against the mean of the previous window.
        for first in range(index, end, CHUNK):
            if resampled is None:
                device = by_start.get(first)
                if device and device["flags"] & FLAG_FAST and not active:
                    checked["fast_triggers"] += 1  # not checkable without raw data
                    provisional(device, first)
                    active, quiet_min, quiet_max = device, 0, 0
                continue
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
                ambiguous += provisional(device, first, on)
                if on_fast_trigger:
                    on_fast_trigger(device, first, means, on)
                checked["fast_triggers"] += 1
                active, quiet_min, quiet_max = device, 0, 0
            elif (peaks > on + PEAK_ATOL).any():
                raise CheckError(f"Missed fast-path trigger in chunk {first}")
            elif (peaks > on - PEAK_ATOL).any():
                ambiguous += 1
        means = [stats["axes"][axis]["mean"] for axis in AXES]
        if resampled is None:
            loud_max = True  # unknown chunk peaks: a quiet window may still have been loud

        group = groups.get(index)
        model.begin_window(number, active is not None)
        device_verdicts = [c["verdict"] for c in group["channels"]] if group else None
        ambiguous += model.judge(values, device_verdicts) or 0

        def compare():
            if bands:
                model.check_band(group, values)
                checked["band_groups"] += 1

        if active:
            stats_quiet = model.quiet(values)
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
            compare()
            continue

        channel, drop = model.strongest(values) if model.ready() else (None, False)
        device = by_start.get(index)
        if channel is not None:
            if not device or device["flags"] & FLAG_FAST:
                raise CheckError(f"Missed window trigger at {index}, channel {channel}")
            if device["axis"] * len(FEATURES) + device["feature"] != channel or \
                    not close(device["value"], values[channel]) or \
                    bool(device["flags"] & FLAG_DROP) != drop:
                raise CheckError(f"Event {device['id']}: wrong channel, direction or value")
            check_frame(device, model, channel, "drop_on" if drop else "on")
            if device["raw_first"] != expected_raw_first(index, settings, last_raw_end):
                raise CheckError(f"Event {device['id']}: raw starts at {device['raw_first']}, "
                                 f"expected {expected_raw_first(index, settings, last_raw_end)}")
            checked["window_triggers"] += 1
            active, quiet_min, quiet_max = device, 0, 0
        else:
            if device and not device["flags"] & FLAG_FAST:
                raise CheckError(f"Unexpected window trigger at {index}")
            model.learn_window(values, number)
        compare()

    if active:
        device = ends.get(active["id"])
        if device:  # the session end frame may arrive after the final STATUS and get lost
            if not device["flags"] & FLAG_SESSION:
                raise CheckError(f"Event {device['id']}: unexpected end at {device['index']}")
            finish(device, device["index"], device["index"] - active["index"])
    last_end = windows[-1][0] + WINDOW if windows else 0
    for note in notes.values():  # only the chunk cut off by the session end may lack a start
        if note["index"] < last_end:
            raise CheckError(f"Provisional frame {note['id']} has no fast-path start")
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
    monitoring = session.profile == capture_xyz.MONITORING_PROFILE
    resampled = None
    if not monitoring:
        taps = window_stats.header_taps()
        resampled = [window_stats.resample(counts[:, axis], taps) for axis in range(3)]
    windows = sorted((index, window_stats.decode_stats(body)) for index, body in session.stats)
    bands = session.bands or None
    if bands:
        settings = band_settings(bands[0], settings)
        if bands[0]["learned_windows"] > 1:
            raise CheckError("The baseline was not reset at the start of the recording")
    model, result = replay(windows, resampled, session.events, settings, bands)
    starts = {e["id"]: e for e in session.events if e["kind"] == capture_xyz.EVENT_START}
    ends = {e["id"]: e for e in session.events if e["kind"] == capture_xyz.EVENT_END}
    raw = ({"event_raw_unchecked": True} if monitoring
           else check_event_raw(session, resampled, starts, ends))
    return {
        "windows": len(windows),
        "model": "v2" if bands else "v1",
        "learned_windows": model.learned,
        **({"set_size": model.size} if bands else {"baseline_minutes": len(model.ring)}),
        "ready_at_end": model.ready(),
        **result,
        **raw,
        "baseline": {f"{AXES[c // 3]}_{FEATURES[c % 3]}": {
            "median": float(model.median[c]), "mad": float(model.mad[c]),
            "trigger": float(model.on[c]),
            "drop_trigger": float(model.drop_on[c]) if np.isfinite(model.drop_on[c]) else None}
            for c in range(CHANNELS)},
    }


def band_settings(header, settings):
    """Settings of a v2 recording: the band header carries all band settings."""
    return Settings(True, header["k"], tuple(header["floor"]), header["learn_windows"],
                    settings.pre_s, settings.post_s, settings.max_s, header["drop"],
                    header["fixed"], header["horizon_windows"], header["quantile"])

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

    bands = session.bands or None
    if bands:
        settings = band_settings(bands[0], settings)
    _, result = replay(windows, resampled, session.events, settings, bands, on_fast_trigger=record)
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
        verify.add_argument("--no-drop", action="store_true",
                            help="the device ran with trigger drop off")
    args = parser.parse_args()
    settings = Settings(True, args.k, tuple(args.floor), args.learn, args.pre, args.post, args.max,
                        not args.no_drop)
    try:
        result = (check if args.command == "check" else lead)(args.input, settings)
    except (ValueError, OSError, capture_xyz.CaptureError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
