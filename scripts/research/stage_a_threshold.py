"""Compare Stage A upper thresholds offline. Run with -m scripts.research.stage_a_threshold."""

import argparse
from dataclasses import dataclass, replace
import json
from pathlib import Path

import numpy as np

from scripts import capture_xyz, events, window_stats


RATE, WINDOW, CHUNK = events.RATE, events.WINDOW, events.CHUNK
PEAK = np.array([1, 4, 7])
TAIL_START, TAIL_END, TAIL_GATE = 0.80, 0.95, 6


@dataclass(frozen=True)
class Rule:
    name: str
    quantile: float | None = None
    gain: float = 0


RULES = (
    Rule("stage-a"),
    Rule("q99.9", quantile=0.999),
    Rule("tail-1", gain=1),
    Rule("tail-2", gain=2),
    Rule("tail-4", gain=4),
    Rule("q99.9-tail-2", quantile=0.999, gain=2),
)


@dataclass(frozen=True)
class Start:
    sample: int    # index carried by the EVENT frame
    decision: int  # first time the acquisition can know this chunk/window crossed
    path: str
    channel: int


@dataclass
class Replay:
    armed_from: int | None
    starts: list[Start]


def tail_width(ordered, center, spread):
    """Estimate burst dispersion only when Q80 is separated from the background."""
    lower = events.quantile32(ordered, TAIL_START)
    if lower - center <= events.F32(TAIL_GATE) * spread:
        return events.F32(0)
    return events.F32(events.quantile32(ordered, TAIL_END) - lower)


class TailBand(events.Band):
    """Use Stage A scheduling, learning and hold with a second, upper-only margin."""

    def __init__(self, settings, gain, hybrid=True):
        super().__init__(settings, hybrid)
        self.gain = events.F32(gain)
        self.widths = np.zeros(events.CHANNELS, events.F32)

    def request(self, number):
        if self.job is not None:
            return

        super().request(number)
        widths = []
        for ring, (center, spread, _, _) in zip(self.rings, self.job["stats"]):
            count = min(len(ring), self.horizon())
            values = ring.values(count) if self.hybrid else list(ring)[len(ring) - count:]
            ordered = np.sort(np.asarray(values, events.F32))
            widths.append(tail_width(ordered, center, spread) if count else 0)
        self.job["widths"] = np.asarray(widths, events.F32)

    def begin_window(self, number, in_event):
        job = self.job
        if (not in_event and job is not None and number >= job["apply_at"]
                and (not self.restored or job["basis"] >= self.target())):
            self.widths = job["widths"]
        super().begin_window(number, in_event)

    def update_thresholds(self):
        super().update_thresholds()
        if self.valid:
            floors = np.tile(np.asarray(self.settings.floor, events.F32), len(events.AXES))
            margin = events.F32(self.settings.k) * self.spread + self.gain * self.widths
            self.on = np.maximum(self.hi + margin, floors)
            self.off = np.maximum(self.hi + events.F32(0.5) * margin, events.OFF_FLOOR_RATIO * floors)


def replay(values, peaks, settings, rule, hybrid=True, restored=None):
    """Counterfactual starts from features and chunk peaks, without using recorded EVENTs.

    A monitoring-only input may pass one whole-window peak per axis. This answers
    whether a fast crossing is possible in that second, with only one-second
    resolution for the crossing/decision and thus also for a max-length end.
    """
    if rule.quantile is not None:
        settings = replace(settings, quantile=rule.quantile)
    model = (TailBand(settings, rule.gain, hybrid) if rule.gain else events.Band(settings, hybrid))
    if restored is not None:
        model.restore(restored)
    active, armed_from, quiet = None, None, 0
    starts = []
    step = WINDOW // peaks.shape[1]

    for number, (row, chunks) in enumerate(zip(values, peaks, strict=True)):
        index = number * WINDOW
        end = index + WINDOW
        if model.ready() or active is not None:
            crossing = np.flatnonzero((chunks > model.on[PEAK]).any(axis=1))
            loud = (chunks > model.off[PEAK]).any()
            if active is None and len(crossing):
                sample = index + int(crossing[0]) * step
                at_start = chunks[crossing[0]]
                axis = np.argmax(np.where(at_start > model.on[PEAK], at_start, -np.inf))
                active = Start(sample, sample + step, "fast", int(PEAK[axis]))
                starts.append(active)
                quiet = 0
        else:
            loud = False

        model.begin_window(number, active is not None)
        if armed_from is None and model.ready():
            armed_from = number + 1
        model.judge(row, None)
        if active is not None:
            quiet = quiet + 1 if not loud and model.quiet(row) else 0
            if quiet >= settings.post_s or end - active.sample >= settings.max_s * RATE:
                active = None
            continue

        channel, _ = model.strongest(row) if model.ready() else (None, False)
        if channel is not None:
            active = Start(index, end, "window", channel)
            starts.append(active)
            quiet = 0
        else:
            model.learn_window(row, number)
    return Replay(armed_from=armed_from, starts=starts)


def chunk_peaks(signal, means):
    """A full signal uses the same previous-window centering as the firmware."""
    chunks = signal.reshape(len(means), WINDOW // CHUNK, CHUNK, len(events.AXES))
    previous = np.concatenate((np.full((1, len(events.AXES)), np.nan), means[:-1]))[:, None, :]
    return np.maximum(chunks.max(axis=2) - previous, previous - chunks.min(axis=2))


def window_peaks(windows):
    """Recover the maximum fast-path peak in each STATS window from the extrema."""
    extrema = np.asarray([[[stat["axes"][axis][key] for axis in events.AXES]
                           for key in ("min", "max", "mean")] for stat in windows])
    low, high, means = extrema.transpose(1, 0, 2)
    result = np.full((len(windows), 1, len(events.AXES)), np.nan)
    result[1:, 0] = np.maximum(high[1:] - means[:-1], means[:-1] - low[1:])
    return result


class RecordingSession(capture_xyz.Session):
    """Also read recordings that carry provisional EVENTs before confirmed starts."""

    def __init__(self):
        super().__init__(keep_samples=True)
        self.provisional = []

    def _event(self, frame):
        if frame.body[0] != 3:
            super()._event(frame)
            return
        _, flags, axis, feature, event_id, *_, first, end = capture_xyz.EVENT_BODY.unpack(frame.body)
        if not flags & events.FLAG_FAST or axis > 2 or feature != 1 or first or end:
            raise capture_xyz.CaptureError("Invalid provisional event")
        self.provisional.append((event_id, frame.index))

    def marks(self):
        starts = {e["id"]: e for e in self.events if e["kind"] == capture_xyz.EVENT_START}
        seen = set()
        for event_id, index in self.provisional:
            start = starts.get(event_id)
            if (event_id in seen or start is None or not start["flags"] & events.FLAG_FAST
                    or not start["index"] <= index < start["index"] + CHUNK):
                raise capture_xyz.CaptureError("Provisional event without a matching start")
            seen.add(event_id)
        return list(starts.values())


@dataclass
class Recording:
    settings: events.Settings
    hybrid: bool
    header: dict
    values: np.ndarray
    peaks: np.ndarray
    marks: list[dict]
    signal: np.ndarray | None


DEFAULTS = events.Settings(k=3, learn_s=30)


def recording(path, legacy_learn=30):
    session = RecordingSession()
    with path.open("rb") as stream:
        while chunk := stream.read(1 << 20):
            session.feed(chunk)
    session.report()
    windows = []
    for expected, (index, body) in enumerate(session.stats):
        if index != expected * WINDOW:
            raise ValueError(f"{path.name}: discontinuous STATS")
        windows.append(window_stats.decode_stats(body))
    if not windows:
        raise ValueError(f"{path.name}: no complete STATS windows")

    header = session.bands[0] if session.bands else {}
    settings = (events.band_settings(header, DEFAULTS) if header else
                replace(DEFAULTS, learn_s=legacy_learn))
    values = np.asarray([events.window_values(row) for row in windows])
    signal = None
    if session.profile == capture_xyz.FULL_PROFILE:
        counts = np.frombuffer(session.raw, dtype=">i2").reshape(-1, 3)
        taps, scale = window_stats.header_taps(), window_stats.session_scale(session)
        signal = np.column_stack([window_stats.resample(axis, taps, scale)[:len(windows) * WINDOW]
                                  for axis in counts.T])
        means = np.asarray([[row["axes"][axis]["mean"] for axis in events.AXES]
                            for row in windows])
        peaks = chunk_peaks(signal, means)
    else:
        peaks = window_peaks(windows)
    return Recording(settings, header.get("hybrid", True), header, values, peaks,
                     session.marks(), signal)


def matched(starts, targets, before, after):
    """One start per target, ordered by decision time. Return delays and unmatched starts."""
    delays = []
    cursor = 0
    for target in targets:
        while cursor < len(starts) and starts[cursor].decision < target - before:
            cursor += 1
        if cursor < len(starts) and starts[cursor].decision <= target + after:
            delays.append((starts[cursor].decision - target) / RATE)
            cursor += 1
        else:
            delays.append(None)
    return delays, len(starts) - sum(delay is not None for delay in delays)


CALIBRATION_QUIET = ("stage3-quiet60-20261204.xyz", "v2a-quiet-70min.xyz")
CONFIRMATION_QUIET = ("abnahme-a-fensterprobe-20261216-134700.xyz",
                      "prov-quiet-default-120min.xyz")
KNOCK = "abnahme-a-klopfen-20261216-135050.xyz"
TAPS = "stage3-tap-20261204.xyz"
LEARN = 120
QUIET_SIZES = (0.10, 0.20, 0.40, 0.80, 1.60)
LEARNED_SIZES = (0.8, 1.6, 3.2, 6.4, 12.8)


def synthetic(background, seconds, injections):
    """Add damped bursts at 10 kHz to tiled measured quiet data and re-extract features."""
    repeats = (seconds * RATE + len(background) - 1) // len(background)
    signal = np.tile(background, (repeats, 1))[:seconds * RATE]
    t = np.arange(int(0.06 * RATE)) / RATE
    burst = np.sin(2 * np.pi * 1150 * t) * np.exp(-t / 0.012)
    burst /= np.max(np.abs(burst))
    for sample, amplitude in injections:
        signal[sample:sample + len(burst)] += burst[:, None] * amplitude

    stats = [[window_stats.window_statistics(axis) for axis in row.T]
             for row in signal.reshape(seconds, RATE, len(events.AXES))]
    values = np.asarray([[axis[feature] for axis in row for feature in events.FEATURES]
                         for row in stats], events.F32)
    means = np.asarray([[axis["mean"] for axis in row] for row in stats], events.F32)
    return values, chunk_peaks(signal, means)


def recurring(seed):
    rng = np.random.default_rng(seed)
    times = np.arange(1, 240, 3) * RATE + rng.integers(0, RATE)
    force = 2.2 * rng.lognormal(0, 0.45, size=(len(times), 1))
    coupling = np.array([1.0, 0.7, 0.85]) * rng.lognormal(0, 0.16, size=(len(times), 3))
    return list(zip(times, force * coupling))


def delay_summary(delays):
    hits = [value for value in delays if value is not None]
    return {"hits": len(hits), "total": len(delays),
            "delay_s": [round(min(hits), 4), round(float(np.median(hits)), 4),
                        round(max(hits), 4)] if hits else None}


def synth_trials(background, seeds):
    settings = replace(DEFAULTS, learn_s=LEARN)
    results = {rule.name: {"recurring": {}, "singles": {"quiet": {}, "learned": {}}}
               for rule in RULES}
    # Exclude first-window settling. Repeat the measured noise at integer window boundaries.
    background = background[RATE:]
    for seed in seeds:
        injections = recurring(seed)
        values, peaks = synthetic(background, 240, injections)
        for rule in RULES:
            result = replay(values, peaks, settings, rule)
            targets = [sample for sample, _ in injections if sample >= result.armed_from * RATE]
            delays, extra = matched(result.starts, targets, 0, int(1.09 * RATE))
            results[rule.name]["recurring"][str(seed)] = {
                "starts": len(result.starts), "extra": extra, **delay_summary(delays)}

    train_knocks = [(sample, amp) for sample, amp in recurring(seeds[0]) if sample < LEARN * RATE]
    targets = [126 * RATE + 210, 135 * RATE + 2870, 144 * RATE + 9540]
    for normal, sizes, training in (("quiet", QUIET_SIZES, []),
                                    ("learned", LEARNED_SIZES, train_knocks)):
        for size in sizes:
            injections = training + [(sample, size * np.array([1.0, 0.7, 0.85]))
                                     for sample in targets]
            values, peaks = synthetic(background, 148, injections)
            for rule in RULES:
                result = replay(values, peaks, settings, rule)
                delays, extra = matched(result.starts, targets, 0, int(1.09 * RATE))
                results[rule.name]["singles"][normal][str(size)] = {
                    "extra": extra, **delay_summary(delays)}
    return results


def choose(synthetic_results, quiet_unmatched):
    """Prefer quiet sensitivity and quiet exposure, then suppress recurrence with least masking."""
    def hits(result, normal):
        return sum(entry["hits"] for entry in result["singles"][normal].values())

    reference = synthetic_results[RULES[0].name]
    eligible = [rule for rule in RULES[1:] if rule.name in synthetic_results
                and hits(synthetic_results[rule.name], "quiet") >= hits(reference, "quiet")
                and quiet_unmatched[rule.name] <= quiet_unmatched.get(RULES[0].name, 0)]
    if not eligible:
        return RULES[0].name

    def score(rule):
        result = synthetic_results[rule.name]
        return (sum(entry["starts"] for entry in result["recurring"].values()),
                -hits(result, "learned"), rule.gain, rule.quantile is not None)

    return min(eligible, key=score).name


def run_recording(data, rule):
    return replay(data.values, data.peaks, data.settings, rule, hybrid=data.hybrid,
                  restored=data.header if data.header.get("restored") else None)


def quiet_trials(recordings):
    summary = {}
    for name, data in recordings.items():
        summary[name] = {}
        # The two confirmed shocks in the 120 min run are physical disturbances.
        # Exclude their labelled intervals from both time at risk and unmatched starts.
        shocks = [e["index"] for e in data.marks] if name.startswith("prov-quiet") else []
        for rule in RULES:
            result = run_recording(data, rule)
            shock_span = int(1.5 * RATE)
            delays, _ = matched(result.starts, shocks, 0, shock_span)
            false = sum(not any(mark <= start.decision <= mark + shock_span for mark in shocks)
                        for start in result.starts)
            exposure = len(data.values) - result.armed_from - 1.5 * len(shocks)
            summary[name][rule.name] = {
                "false": false, "exposure_s": exposure, "per_h": round(3600 * false / exposure, 3),
                "labelled_shocks_hit": sum(delay is not None for delay in delays)}
    return summary


def stage(name, data, seeds):
    quiet = quiet_trials(data)
    synthetic_results = synth_trials(data[name].signal, seeds)
    return {"quiet": quiet, "synthetic": synthetic_results}


def measured_trials(root, quiet_data):
    knock = recording(root / KNOCK)
    taps = recording(root / TAPS, legacy_learn=60)
    # EVENT stores a chunk's first index. Compare decision times at chunk completion.
    tap_marks = [mark["index"] + CHUNK for mark in taps.marks]
    weak = sorted(sorted(range(len(taps.marks)), key=lambda i: taps.marks[i]["value"])[:3])
    knock_starts, tap_results, diagnostic = {}, {}, {}
    for rule in RULES:
        result = run_recording(knock, rule)
        if rule == RULES[0] and [e.sample for e in result.starts] != [m["index"] for m in knock.marks]:
            raise ValueError("Current-rule counterfactual does not match the knock EVENT indices")
        knock_starts[rule.name] = {
            "armed_from_s": result.armed_from,
            "starts_s": [e.sample / RATE for e in result.starts],
            "channels": [f"{events.AXES[e.channel // 3]}_{events.FEATURES[e.channel % 3]}"
                         for e in result.starts],
            "fast": sum(e.path == "fast" for e in result.starts)}
        tap_result = run_recording(taps, rule)
        delays, extra = matched(tap_result.starts, tap_marks, CHUNK, RATE)
        tap_results[rule.name] = {
            **delay_summary(delays), "unmatched": extra,
            "weak": delay_summary([delays[i] for i in weak]),
            "weak_delays_s": [delays[i] for i in weak],
        }

    names = {path.name for pattern in ("abnahme-a-*probe*.xyz", "field-*.xyz", "v2a-*.xyz")
             for path in root.glob(pattern)} - set(quiet_data) - set(CALIBRATION_QUIET)
    for name in sorted(names):
        data = recording(root / name)
        header = data.header
        if header.get("learned_windows", 0) > 1:
            diagnostic[name] = {"skipped": "carried-over learned set cannot be recovered from STATUS"}
            continue
        diagnostic[name] = {
            "resolution_s": WINDOW / RATE if data.signal is None else CHUNK / RATE,
            "restored": header.get("restored", False), "device_starts": len(data.marks),
            "starts": {rule.name: len(run_recording(data, rule).starts) for rule in RULES},
        }
    return {"knock": knock_starts, "taps": tap_results, "diagnostic": diagnostic,
            "weak_taps": [{"chunk_start_s": taps.marks[i]["index"] / RATE,
                           "peak_m_s2": taps.marks[i]["value"]} for i in weak]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recordings", type=Path)
    parser.add_argument("--calibration-only", action="store_true")
    args = parser.parse_args()

    calibration_data = {name: recording(args.recordings / name) for name in CALIBRATION_QUIET}
    calibration = stage(CALIBRATION_QUIET[0], calibration_data, (21, 22, 23))
    unmatched = {rule.name: sum(rows[rule.name]["false"] for rows in calibration["quiet"].values())
                 for rule in RULES}
    output = {"calibration": calibration, "selected": choose(calibration["synthetic"], unmatched)}
    if not args.calibration_only:
        confirmation_data = {name: recording(args.recordings / name) for name in CONFIRMATION_QUIET}
        output["confirmation"] = stage(CONFIRMATION_QUIET[0], confirmation_data, (51, 52, 53))
        output.update(measured_trials(args.recordings, confirmation_data))
    print(json.dumps(output, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
