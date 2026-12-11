"""Offline detectors for the Stage A comparison. Run from the repository root."""

import numpy as np
from scipy import signal

from scripts import events, window_stats

RATE = window_stats.OUTPUT_RATE_HZ
FREQUENCIES = np.fft.rfftfreq(window_stats.FFT_SIZE, 1 / RATE)
HEALTH_MIN_WINDOWS = 30


def upper_limits(rows, floors, lower=False):
    """Stage A's q=.99, k=3 limits, without adaptation or event hold."""
    center, spread, lo, hi = np.array([events.band_stats(col, .99) for col in rows.T]).T
    if lower:
        return np.where((floors > 0) & (center >= floors), lo - 3 * spread, -np.inf)
    return np.maximum(hi + 3 * spread, floors)


def context_limits(rows, states, training, floors):
    limits = {}
    for state in np.unique(states[training]):
        selected = rows[training & (states == state)]
        if len(selected) >= HEALTH_MIN_WINDOWS:
            limits[int(state)] = upper_limits(selected, floors)
    return limits


def band_rms(values, bands):
    """Integrate one-sided Welch power with the periodic Hann ENBW correction."""
    masks = [(FREQUENCIES >= low) & (FREQUENCIES < high) for low, high in bands]
    correction = np.full(len(FREQUENCIES), 1 / 3)
    correction[[0, -1]] = 2 / 3
    result = []
    for first in range(0, len(values) - RATE + 1, RATE):
        amplitude, _ = window_stats.welch_amplitude(values, first, RATE)
        power = correction * amplitude**2
        result.append([np.sqrt(power[mask].sum()) for mask in masks])
    return np.asarray(result)


def envelope_scores(values, carrier, bands, method="rectified"):
    """Causal bandpass and envelope anti-alias filter; Hilbert is per-window offline."""
    bandpass = signal.butter(2, carrier, btype="bandpass", fs=RATE, output="sos")
    lowpass = signal.butter(4, 400, fs=RATE, output="sos")
    centred = values - values[0]
    carrier_values = signal.sosfilt(bandpass, centred)
    if method == "rectified":
        envelope = signal.sosfilt(lowpass, np.abs(carrier_values))[::10]
        rows = envelope[:len(envelope) // 1000 * 1000].reshape(-1, 1000)
        envelope_rate = 1000
    elif method == "hilbert":
        rows = carrier_values[:len(carrier_values) // RATE * RATE].reshape(-1, RATE)
        rows = np.abs(signal.hilbert(rows, axis=1))
        envelope_rate = RATE
    else:
        raise ValueError(f"Unknown envelope method {method}")
    width = rows.shape[1]
    hann = window_stats.hann(width)
    frequencies = np.fft.rfftfreq(width, 1 / envelope_rate)
    power = np.abs(np.fft.rfft((rows - rows.mean(axis=1, keepdims=True)) * hann, axis=1))**2
    power *= 4 / (3 * hann.sum()**2)
    return np.column_stack([
        np.sqrt(power[:, (frequencies >= low) & (frequencies < high)].sum(axis=1))
        for low, high in bands
    ])


def order_score(values, turns, order):
    """Angularly weighted synchronous demodulation with externally supplied rotation phase."""
    samples = len(values) // RATE * RATE
    rows = values[:samples].reshape(-1, RATE)
    angle = turns[:samples].reshape(-1, RATE)
    # Weight by angular increment to avoid overrepresenting the slower part of a turn.
    weights = np.gradient(angle, axis=1)
    if (weights <= 0).any():
        raise ValueError("Order score requires monotonically increasing phase")
    centred = rows - np.average(rows, axis=1, weights=weights)[:, None]
    projection = np.average(centred * np.exp(-2j * np.pi * order * angle), axis=1, weights=weights)
    return 2 * np.abs(projection)


def window_features(values):
    rows = []
    for first in range(0, len(values) - RATE + 1, RATE):
        stats = [window_stats.window_statistics(axis) for axis in values[first:first + RATE].T]
        rows.append([axis[key] for axis in stats for key in events.FEATURES])
    return np.asarray(rows)


def mahalanobis(healthy, values):
    """Scale channels and shrink correlation toward identity before inversion."""
    center = healthy.mean(axis=0)
    scale = healthy.std(axis=0)
    scale = np.where(scale > 0, scale, 1)
    standardized = (healthy - center) / scale
    p = healthy.shape[1]
    correlation = np.atleast_2d(np.cov(standardized, rowvar=False))
    precision = np.linalg.inv(0.9 * correlation + 0.1 * np.eye(p))
    z = (values - center) / scale
    return np.einsum("ni,ij,nj->n", z, precision, z)


def summarize(alarm_times, intervals, negative_seconds, max_gap=2):
    """Count one hit per labeled interval and coalesce nearby negative alarms."""
    alarms = np.unique(alarm_times)
    first_hits = []
    negative = np.ones(alarms.shape, dtype=bool)
    for start, stop in intervals:
        inside = (alarms >= start) & (alarms <= stop)
        if inside.any():
            first_hits.append(round(float(alarms[inside][0] - start), 4))
        negative &= ~inside
    # Positive labels break negative episodes even when their decision times are close.
    outside = alarms[negative]
    breaks = np.diff(outside) > max_gap
    for start, stop in intervals:
        breaks |= (outside[:-1] < start) & (outside[1:] > stop)
    episodes = (1 + int(breaks.sum())) if len(outside) else 0
    return {
        "hits": len(first_hits),
        "targets": len(intervals),
        "latency_s": first_hits,
        "false_episodes": episodes,
        "negative_s": negative_seconds,
        "false_per_hour": round(3600 * episodes / negative_seconds, 4) if negative_seconds else None,
    }


def decision_times(scores, training, floors, selection=None, drop=False):
    """Fixed-band decisions reported at window completion."""
    upper = upper_limits(training, floors)
    mask = scores > upper
    if drop:
        mask |= scores < upper_limits(training, floors, lower=True)
    windows = np.flatnonzero(mask.any(axis=1))
    if selection is not None:
        windows = windows[selection[windows]]
    return windows + 1


def peak_times(values, floors, train):
    """Offline 100 ms peak threshold decisions, relative to the preceding window's mean."""
    features = window_features(values)
    upper = upper_limits(features[:train], floors)[1::3]
    samples = len(values) // RATE * RATE
    windows = values[:samples].reshape(-1, RATE, values.shape[1])
    counts = windows[:, :, :].reshape(-1, 10, RATE // 10, values.shape[1])
    means = windows.mean(axis=1)
    peaks = np.max(np.abs(counts[train:] - means[train-1:-1, None, None, :]), axis=2)
    return (np.flatnonzero((peaks > upper).any(axis=2)) + 1) / 10 + train
