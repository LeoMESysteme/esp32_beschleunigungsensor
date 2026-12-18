"""Shaft angle without an encoder, from the once-per-turn line in the signal.

Both functions return pseudo pulses (one per turn, in seconds) for
analysis.analyse(samples, pulses, 1). They need a speed range from the
configuration with max below twice min, so the second shaft harmonic stays
outside, and a shaft line that dominates this range. A wrong line gives a
wrong speed without any warning.
"""
import numpy as np
from scipy import signal

FS = 10_000
STEP = 20   # work at 500 Hz


def _slow(samples, rpm_range):
    low, high = (float(v)/60 for v in rpm_range)
    if not 0 < low < high < 2*low or high >= FS/STEP/4:
        raise ValueError("Need 0 < min < max < 2 * min and max below 7500 rpm")
    x = signal.resample_poly(np.asarray(samples, float), 1, STEP)
    return x - x.mean(), low, high


def constant(samples, rpm_range):
    """Uniform pulses at the strongest line: a plain spectrum in Hz."""
    x, low, high = _slow(samples, rpm_range)
    amplitude = abs(np.fft.rfft(x*np.hanning(len(x)), 8*len(x)))
    hz = np.fft.rfftfreq(8*len(x), STEP/FS)
    band = np.flatnonzero((hz >= low) & (hz <= high))
    rate = hz[band[np.argmax(amplitude[band])]]
    return np.arange(0, len(samples)/FS, 1/rate)


def tracked(samples, rpm_range):
    """Pulses from the unwrapped phase of the band-passed shaft line."""
    x, low, high = _slow(samples, rpm_range)
    sos = signal.butter(4, [low, high], btype="bandpass", fs=FS/STEP, output="sos")
    turns = np.unwrap(np.angle(signal.hilbert(signal.sosfiltfilt(sos, x))))/(2*np.pi)
    turns = np.maximum.accumulate(turns)
    keep = np.r_[True, np.diff(turns) > 0]
    t, turns = np.arange(len(x))[keep]*STEP/FS, turns[keep]
    whole = np.arange(np.ceil(turns[0]), np.floor(turns[-1])+1)
    return np.interp(whole, turns, t)
