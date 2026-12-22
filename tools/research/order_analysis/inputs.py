"""Read calibrated, uniformly sampled acceleration into a nominal 10 kHz axis."""

from fractions import Fraction
from pathlib import Path
import sys

import numpy as np


FS = 10_000
GRAVITY = 9.80665
TO_G = {"g": 1.0, "mg": 0.001, "m/s^2": 1 / GRAVITY, "m/s²": 1 / GRAVITY}


def metadata(path):
    """Read leading CSV '# key=value' lines as strings, including dataset labels."""
    fields = {}
    with Path(path).open(encoding="utf-8-sig") as source:
        for line in source:
            line = line.strip()
            if not line:
                continue
            if not line.startswith("#"):
                break
            key, _, value = line[1:].partition("=")
            key = key.strip()
            if not key or not value.strip() or key in fields:
                raise ValueError(f"Malformed or duplicate metadata: {line}")
            fields[key] = value.strip()
    return fields


def _xyz(path, axis):
    # Allow execution from this directory. The project reader also prepends ROOT.
    previous = sys.path.copy()
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
        from scripts import window_stats
        counts, session = window_stats.read_recording(path)
    finally:
        sys.path[:] = previous
    if not len(counts):
        raise ValueError("A full-rate XYZ recording with continuous RAW data is required")
    gain = window_stats.session_scale(session) / GRAVITY
    return window_stats.resample(counts[:, axis], window_stats.header_taps(), gain)


def load(path, rate=None, axis=0):
    """Read a full XYZ recording or a numeric CSV. See inputs.md for the format."""
    path = Path(path)
    if not isinstance(axis, (int, np.integer)) or axis < 0:
        raise ValueError("Axis must be a non-negative integer")
    if path.suffix.lower() == ".xyz":
        if rate is not None or axis > 2:
            raise ValueError("XYZ defines its own sample rate and axes 0, 1, 2")
        return _xyz(path, axis)
    if path.suffix.lower() != ".csv":
        raise ValueError("Expected .csv or .xyz")

    fields = metadata(path)
    if fields.get("unit") not in TO_G:
        raise ValueError("CSV requires unit=g, mg or m/s^2")
    if "rate_hz" in fields:
        declared = float(fields["rate_hz"])
        if rate is not None and declared != rate:
            raise ValueError("CSV and requested sample rates differ")
        rate = declared
    if rate is None or not np.isfinite(rate) or rate <= 0:
        raise ValueError("Supply a finite, positive input rate in Hz")
    data = np.loadtxt(path, encoding="utf-8-sig", delimiter=",", ndmin=2)
    if not data.size or axis >= data.shape[1] or not np.isfinite(data[:, axis]).all():
        raise ValueError("Requested axis is missing, empty or nonfinite")
    samples = data[:, axis] * TO_G[fields["unit"]]
    if rate == FS:
        return samples

    from scipy.signal import resample_poly

    # Limit FIR and output allocations for malformed rates. Reject excessive drift.
    ratio = (FS / Fraction(str(rate))).limit_denominator(10000)
    if max(ratio.numerator, ratio.denominator) > 10000 or abs(float(ratio)*rate - FS) > 0.01:
        raise ValueError("Unsupported sample ratio or rate approximation exceeds 1 ppm")
    return resample_poly(samples, ratio.numerator, ratio.denominator,
                         window=("kaiser", 8.0), padtype="edge")
