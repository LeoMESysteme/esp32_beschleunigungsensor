"""Run offline vibration experiments and emit a machine-readable report.

Run as python -m scripts.research.replay --help from the repository root.
"""

import argparse
import json
from math import gcd
from pathlib import Path

import numpy as np
from scipy import io, signal

from scripts import capture_xyz, events, window_stats
from scripts.research import detection as d

RATE = d.RATE
FLOORS = np.tile(events.Settings().floor, 3)
LOCAL_FILES = (
    "stage3-quiet60-20261204.xyz", "stage3-tap-20261204.xyz",
    "v2a-quiet-70min.xyz", "prov-quiet-default-120min.xyz", "prov-noise-150s.xyz",
)
ORDINARY_BANDS = ((10, 100), (100, 500), (500, 1800), (1800, 4000))


class ResearchSession(capture_xyz.Session):
    """The provisional recordings use a later EVENT kind than the Stage A parser."""

    def __init__(self):
        super().__init__(keep_samples=True)
        self.provisionals = []

    def _event(self, frame):
        if frame.body[0] != 3:
            super()._event(frame)
            return
        kind, flags, axis, feature, event_id, *_, first, end = capture_xyz.EVENT_BODY.unpack(frame.body)
        if kind != 3 or not flags & 1 or axis > 2 or feature != 1 or first or end:
            raise capture_xyz.CaptureError("Invalid provisional event")
        self.provisionals.append((event_id, frame.index))

    def verify_provisionals(self):
        starts = {event["id"]: event for event in self.events
                  if event["kind"] == capture_xyz.EVENT_START}
        seen = set()
        for event_id, index in self.provisionals:
            start = starts.get(event_id)
            if (event_id in seen or start is None or not start["flags"] & 1
                    or not start["index"] <= index < start["index"] + events.CHUNK):
                raise capture_xyz.CaptureError(f"Provisional event {event_id} has no matching start")
            seen.add(event_id)


def recording(path):
    session = ResearchSession()
    with path.open("rb") as stream:
        while chunk := stream.read(1 << 20):
            session.feed(chunk)
    metadata = session.report()
    session.verify_provisionals()
    stats = np.asarray([events.window_values(window_stats.decode_stats(body))
                        for _, body in session.stats])
    if any(index != number * RATE for number, (index, _) in enumerate(session.stats)):
        raise ValueError(f"{path.name} has a discontinuity in its window clock")
    counts = np.frombuffer(session.raw, dtype=">i2").reshape(-1, 3)
    starts = [event["index"] / RATE for event in session.events
              if event["kind"] == capture_xyz.EVENT_START]
    return counts, stats, starts, metadata, len(session.provisionals)


def node_signal(counts, taps):
    return np.column_stack([window_stats.resample(axis, taps) for axis in counts.T])


def broad_features(values):
    return np.column_stack([d.band_rms(axis, ORDINARY_BANDS) for axis in values.T])


def scores_on_raw(values, statistics, train):
    band = broad_features(values)
    novel = np.column_stack((statistics, band))
    distance = d.mahalanobis(novel[1:train], novel)[:, None]
    score = {"stage_a_window": (statistics, FLOORS, True),
             "welch_bands": (band, np.zeros(band.shape[1]), False),
             "mahalanobis": (distance, np.zeros(1), False)}
    return {name: d.decision_times(rows, rows[1:train], floors,
                                  np.arange(len(rows)) >= train, drop)
            for name, (rows, floors, drop) in score.items()}


def physical_recordings(root, taps):
    summary = {}
    quiet_counts = quiet_stats = None
    for name in LOCAL_FILES:
        counts, stats, starts, meta, provisionals = recording(root / name)
        meta = {key: meta[key] for key in ("profile", "duration_s", "stats_windows",
                                           "measured_hz", "events", "event_raw_samples")}
        meta["provisional_frames"] = provisionals
        meta["recorded_start_s"] = starts
        train = 60 if "tap" in name else 31
        mask = np.arange(len(stats)) >= train
        rows = {"stage_a_window": d.decision_times(stats, stats[1:train], FLOORS, mask, drop=True)}
        if "tap" in name:
            labels = [(start - .1, start + 1.5) for start in starts]
        else:
            labels = []
        # The long provisional recording's confirmed starts describe two known external
        # shocks. The deliberately noisy run has no independent ground truth.
        if "120min" in name:
            labels = [(start - .1, start + 1.5) for start in starts]
        noisy = "noise" in name
        negative = len(stats) - train - sum(stop - start for start, stop in labels)
        if len(counts):
            values = node_signal(counts, taps)[:len(stats) * RATE]
            rows = scores_on_raw(values, stats, train)
            rows["stage_a_100ms_peak"] = d.peak_times(values, FLOORS, train)
        if noisy:
            meta["unlabeled_replay_positive_windows_or_chunks"] = {
                method: len(times) for method, times in rows.items()
            }
        else:
            meta["replay"] = {method: d.summarize(times, labels, round(negative, 4))
                              for method, times in rows.items()}
        summary[name] = meta
        if name == LOCAL_FILES[0]:
            quiet_counts = counts
        if name == "v2a-quiet-70min.xyz":
            quiet_stats = stats
    return summary, quiet_counts, quiet_stats


def narrowband_trials(counts, taps):
    """Seed each trial before resampling on the same recorded quiet X axis."""
    native_hz = window_stats.INPUT_RATE_HZ
    time = np.arange(len(counts)) / native_hz
    start, full_level, stop = 32, 59, 60
    level = np.clip((time - start) / (full_level - start), 0, 1)
    tone = np.sin(2 * np.pi * 2700 * time) * (1 + .6 * np.sin(2 * np.pi * 105 * time))
    all_rows = {}
    for amplitude in (0, .002, .005, .012, .03, .18):
        native = counts[:, 0] + amplitude * level * tone / window_stats.M_S2_PER_COUNT
        values = window_stats.resample(native, taps)
        stats = d.window_features(values[:, None])
        row_sets = {
            "stage_a_window": (stats, FLOORS[:3]),
            "carrier_band": (d.band_rms(values, ((2400, 3200),)), np.zeros(1)),
            "carrier_line": (d.band_rms(values, ((2680, 2720),)), np.zeros(1)),
            "rectified_105hz": (d.envelope_scores(values, (2400, 3200), ((102, 108),)), np.zeros(1)),
            "hilbert_105hz": (d.envelope_scores(values, (2400, 3200), ((102, 108),), "hilbert"), np.zeros(1)),
        }
        labels = [(start, stop)] if amplitude else []
        all_rows[str(amplitude)] = {
            name: d.summarize(d.decision_times(rows, rows[1:31], floor,
                                              np.arange(len(rows)) >= 31, name == "stage_a_window"),
                              labels, len(rows) - 31 - (stop - start if amplitude else 0))
            for name, (rows, floor) in row_sets.items()
        }
        all_rows[str(amplitude)]["stage_a_100ms_peak"] = d.summarize(
            d.peak_times(values[:, None], FLOORS[:3], 31), labels,
            len(stats) - 31 - (stop - start if amplitude else 0))
    return all_rows


def impact_trials(counts, taps):
    native_hz = window_stats.INPUT_RATE_HZ
    time = np.arange(len(counts)) / native_hz
    turns_native = 8 * time + .1 * time**2
    since_impact = np.mod(turns_native, 1) / (8 + .2 * time)
    pulse = np.exp(-since_impact / .0018) * np.sin(2 * np.pi * 1150 * since_impact)
    time_out = np.arange(int(len(counts) * 3 / 8) + 1) / RATE
    turns = 8 * time_out + .1 * time_out**2
    labels = [(33, 40), (44, 51), (55, 60)]
    active = np.logical_or.reduce([(time >= start) & (time < stop) for start, stop in labels])
    all_rows = {}
    for amplitude in (0, .09, .18, .35):
        values = window_stats.resample(
            counts[:, 0] + amplitude * active * pulse / window_stats.M_S2_PER_COUNT, taps)
        stats = d.window_features(values[:, None])
        # Rectified carrier at shared sample rate, before order projection.
        sos = signal.butter(2, (900, 1400), btype="bandpass", fs=RATE, output="sos")
        carrier = np.abs(signal.sosfilt(sos, values - values[0]))
        order = d.order_score(carrier, turns[:len(values)], 1)[:, None]
        rows = {
            "stage_a_window": (stats, FLOORS[:3], True),
            "carrier_band": (d.band_rms(values, ((900, 1400),)), np.zeros(1), False),
            "one_order": (order, np.zeros(1), False),
        }
        trial_labels = labels if amplitude else []
        negative = len(stats) - 31 - sum(stop - start for start, stop in trial_labels)
        all_rows[str(amplitude)] = {
            name: d.summarize(d.decision_times(metric, metric[1:31], floor,
                                              np.arange(len(metric)) >= 31, drop),
                              trial_labels, negative)
            for name, (metric, floor, drop) in rows.items()
        }
        all_rows[str(amplitude)]["stage_a_100ms_peak"] = d.summarize(
            d.peak_times(values[:, None], FLOORS[:3], 31), trial_labels, negative)
    return all_rows


def speed_states(quiet_stats):
    """Feature-domain repeat of two normal operating points on the long quiet background."""
    states = np.arange(len(quiet_stats)) // 90 % 2
    values = quiet_stats.copy()
    for channel in (0, 1, 3, 4, 6, 7):
        values[:, channel] *= 1 + 3 * states
    labels = [(start, start + 30) for start in (300, 840, 1380, 1920)]
    clean = _state_scores(values, states, [])
    for start, stop in labels:
        values[start:stop, 0] *= 1.08
    return {"healthy_changes": clean, "with_high_state_fault": _state_scores(values, states, labels)}


def _state_scores(values, states, labels):
    training = np.arange(len(values)) < 180
    evaluation = ~training
    limits = d.context_limits(values, states, training, FLOORS)
    masks = {
        "single_idle_reference": d.decision_times(values, values[training & (states == 0)],
                                                  FLOORS, evaluation, True),
        "pooled_reference": d.decision_times(values, values[training], FLOORS, evaluation, True),
    }
    by_state = []
    for state, limit in limits.items():
        low = d.upper_limits(values[training & (states == state)], FLOORS, lower=True)
        alarms = ((values > limit) | (values < low)).any(axis=1)
        by_state.extend((np.flatnonzero(evaluation & (states == state) & alarms) + 1).tolist())
    masks["known_state_reference"] = by_state
    negative = len(values) - 180 - sum(stop - start for start, stop in labels)
    return {name: d.summarize(times, labels, negative) for name, times in masks.items()}


def external_signal(path, rate, key, scale, taps):
    raw = io.loadmat(path, variable_names=[key], squeeze_me=True)[key] * scale
    if raw.ndim != 1:
        raise ValueError(f"Expected one channel in {path.name}")
    # Reconstruct a bandwidth-limited nominal IIS3DWB input before the project's
    # causal 3/8 resampling. No sensor clipping or transfer-function emulation.
    numerator, denominator = 80_000, 3 * rate
    common = gcd(numerator, denominator)
    nominal = signal.resample_poly(raw, numerator // common, denominator // common, padtype="line")
    return window_stats.resample(nominal / window_stats.M_S2_PER_COUNT, taps)


def bearing_replay(root, files, rate, carrier, fault_bands, scale, taps):
    """Fit on a healthy run and evaluate separate pre-labeled operating records."""
    feature_sets = {}
    for name, key, label in files:
        values = external_signal(root / name, rate, key, scale, taps)
        # Exclude first window from filter startup and last from external resampling edges.
        rows = {
            "stage_a_window_relative": d.window_features(values[:, None]),
            "welch_carrier": d.band_rms(values, (carrier,)),
            "rectified_broad": d.envelope_scores(values, carrier, ((15, 350),)),
            "hilbert_broad": d.envelope_scores(values, carrier, ((15, 350),), "hilbert"),
        }
        if fault_bands:
            rows["rectified_component"] = d.envelope_scores(values, carrier, fault_bands).max(axis=1)[:, None]
        feature_sets[name] = (label, {method: row[1:-1] for method, row in rows.items()})
    training = feature_sets[files[0][0]][1]
    recordings = {}
    combined = {feature: {"fault_runs": 0, "caught_runs": 0, "fault_windows": 0,
                          "positive_fault_windows": 0, "first_window_end_s": [],
                          "healthy_s": 0, "healthy_flag_episodes": 0}
                for feature in training}
    for name, (label, features) in feature_sets.items():
        windows = len(next(iter(features.values())))
        results = {}
        for method, row in features.items():
            alarms = d.decision_times(row, training[method], np.zeros(row.shape[1])) + 1
            first = int(alarms[0]) if len(alarms) else None
            results[method] = {"positive_windows": len(alarms), "first_window_end_s": first}
            total = combined[method]
            if name == files[0][0]:
                continue
            if label.startswith("healthy"):
                total["healthy_s"] += windows
                total["healthy_flag_episodes"] += d.summarize(alarms, [], windows)["false_episodes"]
            else:
                total["fault_runs"] += 1
                total["caught_runs"] += int(first is not None)
                total["fault_windows"] += windows
                total["positive_fault_windows"] += len(alarms)
                total["first_window_end_s"].append(first)
        recordings[name] = {"label": label, "windows": windows, "scores": results}
    for total in combined.values():
        total["false_per_hour"] = 3600 * total["healthy_flag_episodes"] / total["healthy_s"]
    return {"recordings": recordings, "held_out": combined}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path, help="Directory holding the five local XYZ recordings")
    parser.add_argument("--citef", type=Path, help="Directory holding the CITEF MATLAB subset")
    parser.add_argument("--cwru", type=Path, help="Directory holding the CWRU 48 kHz MATLAB subset")
    parser.add_argument("--skip-drift", action="store_true", help="Skip the slower drift sweep")
    parser.add_argument("--out", type=Path, help="Write JSON to this path instead of stdout")
    args = parser.parse_args()
    if not (args.captures or args.citef or args.cwru):
        parser.error("Provide at least one recording directory")
    taps = window_stats.header_taps()
    summary = {}
    if args.captures:
        summary["xyz"], counts, stats = physical_recordings(args.captures, taps)
        summary["narrowband"] = narrowband_trials(counts, taps)
        summary["variable_rate_impacts"] = impact_trials(counts, taps)
        summary["normal_speed_states"] = speed_states(stats)
        if not args.skip_drift:
            from scripts.research.trends import drift_experiment

            summary["drift"] = drift_experiment(stats[:, 0])
    if args.citef:
        summary["citef"] = bearing_replay(
            args.citef, [(f"{name}.mat", "Rod_1", label) for name, label in (
                ("03_500_S1_RE_F0_R1", "healthy calibration"),
                ("06_500_S1_RE_F0_R2", "healthy repeat"),
                ("12_500_S1_RE_F1_R1", "rolling-element F1"),
                ("42_500_S1_RE_F4_R2", "rolling-element F4"),
            )], 40_000, (1800, 4000), ((40, 50), (86, 96)), 1.0, taps)
    if args.cwru:
        summary["cwru"] = bearing_replay(
            args.cwru, [(f"{number}.mat", f"X{number:03d}_DE_time", label)
                        for number, label in ((97, "healthy calibration"), (98, "healthy 1 HP"),
                                               (109, "inner"), (122, "ball"), (135, "outer"))],
            48_000, (1800, 4000), ((102, 113), (135, 146), (157, 167)), 1.0, taps)
    rendered = json.dumps(summary, indent=2, default=int, allow_nan=False)
    if args.out:
        args.out.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)


if __name__ == "__main__":
    main()
