"""Replay Rail-VIVID track-event candidates on an independent rail pass.

Run from the repository root with Python, NumPy and SciPy:
    python -m scripts.research.rail_vivid AtoB_20_2.csv AtoB_20_3.csv

The publisher's CSV already low-passes the six vertical acceleration channels
at 500 Hz. The interpolation to 10 kHz is for reusing the window reference.
It preserves the source bandwidth. This is a fixed, upper-band score replay
with one channel and no hysteresis. Its alarms are candidate track events.
"""

import argparse
import csv
from datetime import datetime
import json
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.signal import resample_poly

from scripts import events, window_stats

NATIVE_RATE_HZ = 2000
STANDARD_GRAVITY = 9.80665
BANDS_HZ = ((5, 25), (25, 100), (100, 250), (250, 500))
# Ma et al., Scientific Data (2026), Table 2, using its one-based site IDs.
# https://doi.org/10.1038/s41597-026-07555-y
SURVEYED_SITES = np.array([
    (40.23553, -77.88898),  # Joint
    (40.23512, -77.88770),  # Joint
    (40.23493, -77.88711),  # Joint
    (40.23461, -77.88612),  # Divergence
    (40.23425, -77.88485),  # Convergence
    (40.23388, -77.88320),  # Joint
    (40.23242, -77.87795),  # Joint
    (40.23205, -77.87651),  # Joint
    (40.23194, -77.87508),  # Joint
])


def read_run(path, channel):
    """Return vertical acceleration in m/s² and paired latitude/longitude."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        header = next(csv.reader(stream), [])
        names = ("Timestamp", f"Channel{channel}", "Latitude", "Longitude")
        try:
            columns = tuple(header.index(name) for name in names)
        except ValueError as error:
            raise ValueError(f"{path.name} needs columns {', '.join(names)}") from error
        epoch = datetime(1970, 1, 1)

        def seconds(value):
            return (datetime.fromisoformat(value) - epoch).total_seconds()

        data = np.loadtxt(stream, delimiter=",", usecols=columns, ndmin=2,
                          converters={columns[0]: seconds}, encoding="utf-8")
    if len(data) < 2 or not np.isfinite(data).all():
        raise ValueError(f"{path.name} needs at least two finite data rows")
    if not np.allclose(np.diff(data[:, 0]), 1 / NATIVE_RATE_HZ, rtol=0, atol=1e-6):
        raise ValueError(f"{path.name} does not have a continuous 2 kHz timestamp grid")
    return data[:, 1] * STANDARD_GRAVITY, data[:, 2:]


def distance_to_sites(positions, sites):
    """Local equirectangular distances in metres for the short test segment."""
    delta_lat = np.radians(positions[:, None, 0] - sites[None, :, 0])
    delta_lon = np.radians(positions[:, None, 1] - sites[None, :, 1])
    latitude = np.radians((positions[:, None, 0] + sites[None, :, 0]) / 2)
    return 6371000 * np.hypot(delta_lat, delta_lon * np.cos(latitude))


def feature_blocks(accel):
    """Compute one set of time statistics and Welch band energies per second."""
    values = resample_poly(accel, window_stats.OUTPUT_RATE_HZ // NATIVE_RATE_HZ, 1,
                           padtype="line")
    size = window_stats.WINDOW_SAMPLES
    blocks = len(values) // size
    time_features = np.empty((blocks, len(events.FEATURES)))
    band_features = np.empty((blocks, len(BANDS_HZ)))
    frequency = np.fft.rfftfreq(window_stats.FFT_SIZE, 1 / window_stats.OUTPUT_RATE_HZ)
    bands = [(lo <= frequency) & (frequency < hi) for lo, hi in BANDS_HZ]
    for block in range(blocks):
        first = block * size
        metrics = window_stats.window_statistics(values[first:first + size])
        time_features[block] = [metrics[feature] for feature in events.FEATURES]
        amplitude, _ = window_stats.welch_amplitude(values, first, size)
        # A periodic Hann has a 1.5-bin noise bandwidth. One-sided tone
        # amplitudes divide by another factor of two for mean-square energy.
        band_features[block] = [(amplitude[band] ** 2).sum() / 3 for band in bands]
    return {"time_band_1s": time_features, "band_energy_1s": band_features}


def alarm_starts(flagged, samples_per_block):
    """Consecutive flagged blocks produce one alarm at the first block's end."""
    alarms = []
    previously_flagged = False
    for block, flagged_now in enumerate(flagged):
        if flagged_now and not previously_flagged:
            sample = block * samples_per_block + samples_per_block // 2
            decision_s = (block + 1) * samples_per_block / NATIVE_RATE_HZ
            alarms.append({"sample": sample, "decision_s": decision_s})
        previously_flagged = flagged_now
    return alarms


def score_alarms(alarms, positions, sites, tolerance_m, sample_rate=NATIVE_RATE_HZ):
    distances = distance_to_sites(positions, sites)
    nearest = np.argmin(distances, axis=0)
    eligible = np.flatnonzero(distances[nearest, np.arange(len(sites))] <= tolerance_m)
    alarm_samples = np.asarray([alarm["sample"] for alarm in alarms], dtype=int)
    candidate_distances = distances[np.ix_(alarm_samples, eligible)]
    nearby = candidate_distances <= tolerance_m
    # One extra hit always beats a shorter total distance among fewer hits.
    weights = np.where(nearby, 1 + (1 - candidate_distances / tolerance_m) / (len(eligible) + 1), 0)
    assigned_alarms, assigned_sites = linear_sum_assignment(weights, maximize=True)
    hit = nearby[assigned_alarms, assigned_sites]
    matches = sorted(zip(eligible[assigned_sites[hit]], assigned_alarms[hit]))
    signed_offsets = [float(alarms[alarm]["decision_s"] - nearest[site] / sample_rate)
                      for site, alarm in matches]
    match_distances = [float(distances[alarm_samples[alarm], site]) for site, alarm in matches]
    nearby_alarms = int(nearby.any(axis=1).sum())
    unmatched = len(alarms) - len(matches)
    return {
        "eligible_site_ids": (eligible + 1).tolist(),
        "hit_site_ids": [int(site) + 1 for site, _ in matches],
        "site_recall": len(matches) / len(eligible) if len(eligible) else None,
        "alarms": len(alarms),
        "duplicate_alarms": nearby_alarms - len(matches),
        "off_site_alarms": len(alarms) - nearby_alarms,
        "unmatched_alarms_per_hour": unmatched * (sample_rate * 3600 / len(positions)),
        "signed_decision_offset_s": signed_offsets,
        "match_distances_m": match_distances,
    }


def replay(calibration, evaluation, channel, tolerance_m, quantile, k):
    train_accel, train_positions = read_run(calibration, channel)
    test_accel, test_positions = read_run(evaluation, channel)
    train_features = feature_blocks(train_accel)
    test_features = feature_blocks(test_accel)
    train_blocks = len(train_accel) // NATIVE_RATE_HZ
    test_blocks = len(test_accel) // NATIVE_RATE_HZ
    train_positions = train_positions[:train_blocks * NATIVE_RATE_HZ]
    test_positions = test_positions[:test_blocks * NATIVE_RATE_HZ]
    # Guard the previous block as some Welch segments overlap the boundary.
    near_site = (distance_to_sites(train_positions, SURVEYED_SITES) <= tolerance_m).any(axis=1)
    near_block = near_site.reshape(train_blocks, NATIVE_RATE_HZ).any(axis=1)
    clean_blocks = ~(near_block | np.r_[False, near_block[:-1]])
    if clean_blocks.sum() < 3 or not test_blocks:
        raise ValueError("need three off-site calibration blocks and one evaluation block")

    results = {}
    for method, matrix in train_features.items():
        fitted = []
        for column in matrix[clean_blocks].T:
            _, spread, _, high = events.band_stats(column[np.isfinite(column)], quantile)
            if not np.isfinite(high):
                raise ValueError(f"no finite off-site calibration for a {method} feature")
            fitted.append(float(high + np.float32(k) * spread))
        alarms = alarm_starts((test_features[method] > fitted).any(axis=1), NATIVE_RATE_HZ)
        scores = score_alarms(alarms, test_positions, SURVEYED_SITES, tolerance_m)
        results[method] = {"thresholds": fitted, **scores}
    return {
        "calibration": calibration.name,
        "evaluation": evaluation.name,
        "channel": channel,
        "native_rate_hz": NATIVE_RATE_HZ,
        "band_edges_hz": BANDS_HZ,
        "calibration_duration_s": train_blocks,
        "calibration_blocks_selected": int(clean_blocks.sum()),
        "evaluation_duration_s": test_blocks,
        "match_tolerance_m": tolerance_m,
        "quantile": quantile,
        "k": k,
        "methods": results,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("calibration", type=Path)
    parser.add_argument("evaluation", type=Path)
    parser.add_argument("--channel", choices=range(1, 7), type=int, default=2)
    parser.add_argument("--tolerance-m", type=float, default=12.5)
    parser.add_argument("--quantile", type=float, default=0.99)
    parser.add_argument("--k", type=float, default=3)
    args = parser.parse_args(argv)
    if args.calibration.resolve() == args.evaluation.resolve():
        parser.error("use separate calibration and evaluation recordings")
    if not (0 < args.tolerance_m < np.inf and 0.5 < args.quantile <= 1
            and 0 <= args.k < np.inf):
        parser.error("require positive tolerance, 0.5 < quantile <= 1 and nonnegative k")
    try:
        result = replay(args.calibration, args.evaluation, args.channel, args.tolerance_m,
                        args.quantile, args.k)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
