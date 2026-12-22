"""Extensions around the bearing diagnosis: pure functions, NumPy and SciPy only.

usable_cycle()      reject a cycle that should not be diagnosed (clipping,
                    dropout, flat or very low signal, one knock that
                    dominates the window, speed out of range or unusable
                    pulses). Returns the reasons; an empty list means usable.
trend_quantities()  numbers that could follow damage over time (line
                    amplitude in g, score, rise over a learned healthy value).
shaft_lines()       1x, 2x, 3x amplitudes of the raw order spectrum and a
                    relative unbalance / misalignment indicator.
once_per_rev()      wheel flat detector: the envelope averaged over the
                    revolutions in angle bins, peak against median.

Nothing here changes analysis.py or the package R rules. The thresholds in
LIMITS were chosen on the tune part of the public records (ext_reject.py,
ext_wheel.py); results/ext_findings.md gives the numbers.
"""
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"order_analysis"))

import numpy as np                      # noqa: E402
from scipy import signal                # noqa: E402
import analysis                         # noqa: E402

# ---------------------------------------------------------------- unusable cycles
LIMITS = dict(
    clip_level=.98,      # a sample counts as clipped from this share of the full scale
    clip_share=5e-4,     # reject when more than this share of the samples is clipped
    flat_tol=1e-6,       # steps below this share of the RMS count as "no change"
    dropout_s=.003,      # reject a run without change of at least this length
    low_ratio=.3,        # reject an RMS below this share of the learned RMS (-10 dB)
    block_s=.05,         # block length of the knock rule
    knock_ratio=6.,      # reject when the largest block peak exceeds this many median block peaks
    knock_blocks=3,      # ... and at most this many blocks reach half of the largest
    min_revolutions=16,  # as analysis.analyse
)


def clip_share(x, full_scale=None, level=LIMITS["clip_level"]):
    """Share of samples at the rails. With the sensor's full scale (the node
    knows it: +-2/4/8/16 g on raw counts) the rail is that value; without it
    the largest absolute sample stands in for the rail (flat top test)."""
    a = np.abs(np.asarray(x, float))
    rail = full_scale if full_scale else float(a.max())
    return float(np.mean(a >= level*rail)) if rail > 0 else 1.


def longest_flat(x, tol):
    """Longest run of successive samples that change by at most tol, in samples."""
    still = np.abs(np.diff(np.asarray(x, float))) <= tol
    if not still.any():
        return 0
    edges = np.flatnonzero(np.diff(np.r_[0, still.astype(np.int8), 0]))
    return int((edges[1::2] - edges[::2]).max()) + 1


def block_peaks(x, fs, block_s=LIMITS["block_s"]):
    """Largest absolute sample of each whole block."""
    n = max(1, int(round(block_s*fs)))
    a = np.abs(np.asarray(x, float))
    return a[:len(a)//n*n].reshape(-1, n).max(axis=1)


def knock(x, fs, **limits):
    """(ratio, blocks): the largest block peak over the median block peak,
    and the number of blocks that reach half of the largest. A bearing fault
    or a wheel flat repeats, so many blocks are high and the median follows;
    one external knock stands alone."""
    lim = {**LIMITS, **limits}
    peaks = block_peaks(x, fs, lim["block_s"])
    if len(peaks) < 8:
        return 0., len(peaks)
    med = float(np.median(peaks))
    top = float(peaks.max())
    return (top/med if med > 0 else math.inf), int(np.sum(peaks >= top/2))


def speed_reasons(pulses, duration, ppr=1, rpm_range=None, **limits):
    """Reasons why the pulse train cannot carry a diagnosis. Uses
    analysis.phase(), so the texts match the chain's own invalid reasons."""
    lim = {**LIMITS, **limits}
    p = np.asarray(pulses, float)
    try:
        turns, speed, _ = analysis.phase(p, ppr, duration)
    except ValueError as exc:
        return [f"speed: {exc}"]
    reasons = []
    start = np.interp(max(0, p[0]), p, turns)
    if math.floor(np.interp(duration, p, turns) - start) < lim["min_revolutions"]:
        reasons.append("speed: fewer than 16 revolutions")
    if rpm_range is not None:
        low, high = rpm_range
        if 60*float(speed.min()) < low or 60*float(speed.max()) > high:
            reasons.append("speed: outside the configured range")
    return reasons


def usable_cycle(x, fs, pulses=None, ppr=1, full_scale=None, reference_rms=None,
                 rpm_range=None, **limits):
    """Reasons to reject a cycle before the diagnosis; [] means usable.

    x              one axis, ideally the raw samples before resampling
                   (clipping and dropouts are exact there)
    full_scale     the rail in the unit of x, if known
    reference_rms  the learned healthy RMS of this axis, if known
    rpm_range      (low, high) of the configured speed range, if any
    limits         overrides for LIMITS

    Cost on the node: one pass over the samples (maximum, sum of squares,
    run length, block maxima), about 8 simple operations per sample.
    """
    lim = {**LIMITS, **limits}
    x = np.asarray(x, float)
    if x.ndim != 1 or len(x) < 100 or not np.isfinite(x).all():
        return ["signal: invalid samples"]
    reasons = []
    rms = float(np.sqrt(np.mean((x - x.mean())**2)))
    if rms == 0:
        return ["signal: flat"]
    if clip_share(x, full_scale, lim["clip_level"]) > lim["clip_share"]:
        reasons.append("signal: clipped")
    if longest_flat(x, lim["flat_tol"]*rms) >= max(3, round(lim["dropout_s"]*fs)):
        reasons.append("signal: dropout")
    if reference_rms and rms < lim["low_ratio"]*reference_rms:
        reasons.append("signal: far below the learned level")
    ratio, blocks = knock(x - x.mean(), fs, **lim)
    if ratio > lim["knock_ratio"] and blocks <= lim["knock_blocks"]:
        reasons.append("signal: single knock")
    if pulses is not None:
        reasons += speed_reasons(pulses, len(x)/fs, ppr, rpm_range, **lim)
    return reasons


# ---------------------------------------------------------------- severity / trend
def trend_quantities(envelope, rev, nominal, healthy=None):
    """Per component: the line amplitude in the unit of the signal (g on the
    node), the package R contrast in dB, and with `healthy` (the same dict
    from the learned healthy state of this bearing) the rise of both.
    The amplitude is what a trend should follow: the contrast saturates when
    the floor rises with the damage."""
    envelope = np.asarray(envelope, float)
    axis = np.arange(len(envelope))/rev
    out = {}
    for key, order in nominal.items():
        c = analysis.contrast(envelope, axis, rev, order)
        if key == "BSF":
            twice = analysis.contrast(envelope, axis, rev, 2*order)
            if twice["score_db"] > c["score_db"]:
                c = twice
        out[key] = dict(line=c["peak"], score_db=c["score_db"])
        if healthy:
            h = healthy[key]
            out[key]["rise_db"] = 20*math.log10(max(c["peak"], 1e-12)/max(h["line"], 1e-12))
            out[key]["score_rise_db"] = c["score_db"] - h["score_db"]
    return out


# ---------------------------------------------------------------- shaft lines
def shaft_lines(raw, rev, orders=(1, 2, 3)):
    """Amplitudes of the raw order spectrum at whole shaft orders (largest
    line within 2 spectrum steps), in the unit of the signal."""
    raw = np.asarray(raw, float)
    axis = np.arange(len(raw))/rev
    return {k: analysis.line(raw, axis, float(k), 2/rev)[0] for k in orders}


def shaft_indicator(lines, learned):
    """Relative indicators against the learned healthy lines of the same
    machine at the same speed: unbalance_db is the rise of 1x, and
    misalignment_db the rise of the ratio 2x / 1x. Both are 0 dB when
    nothing changed. Not validated: no public record has such a fault."""
    def db(a, b):
        return 20*math.log10(max(a, 1e-12)/max(b, 1e-12))
    return dict(unbalance_db=db(lines[1], learned[1]),
                misalignment_db=db(lines[2], learned[2]) - db(lines[1], learned[1]))


# ---------------------------------------------------------------- wheel flat
WHEEL = dict(bins=64, band=(2000, 4000), z_limit=8., ratio_limit=1.5)


def band_envelope(x, fs, band=WHEEL["band"]):
    """|analytic signal| of the band, as the order analysis computes it."""
    sos = signal.butter(4, list(band), btype="bandpass", fs=fs, output="sos")
    return np.abs(signal.hilbert(signal.sosfiltfilt(sos, np.asarray(x, float))))


def once_per_rev(envelope, fs, pulses, ppr=1, bins=WHEEL["bins"]):
    """Impacts locked to the shaft (wheel flat, one hit per revolution).

    The envelope is averaged over all whole revolutions in `bins` angle bins
    (a synchronous average of the envelope; phase from the speed pulses).
    Noise and bearing impacts, which are not locked to the shaft, average
    out; an impact at a fixed wheel angle stays.

    Returns dict(ratio, z, width_bins, angle_deg, revolutions, profile):
    ratio  peak of the profile over its median
    z      (peak - median) / (1.4826 * MAD of the profile): how far the peak
           stands out of the profile's own scatter
    width_bins  bins above the half height between median and peak
    suspect  ratio and z above WHEEL limits
    """
    e = np.asarray(envelope, float)
    p = np.asarray(pulses, float)
    turns = np.arange(len(p))/ppr
    t = np.arange(len(e))/fs
    inside = (t >= p[0]) & (t < p[-1])
    phase = np.interp(t[inside], p, turns)
    whole = math.floor(phase[-1]) if len(phase) else 0
    if whole < 8:
        raise ValueError("Need 8 complete revolutions")
    keep = phase < whole
    index = np.minimum((np.mod(phase[keep], 1.)*bins).astype(int), bins-1)
    count = np.bincount(index, minlength=bins)
    if count.min() == 0:
        raise ValueError("Too few samples per angle bin")
    profile = np.bincount(index, weights=e[inside][keep], minlength=bins)/count
    med = float(np.median(profile))
    mad = 1.4826*float(np.median(np.abs(profile-med)))
    top = int(np.argmax(profile))
    peak = float(profile[top])
    ratio = peak/med if med > 0 else math.inf
    z = (peak-med)/mad if mad > 0 else math.inf
    return dict(ratio=ratio, z=z, width_bins=int(np.sum(profile >= med + (peak-med)/2)),
                angle_deg=360*(top+.5)/bins, revolutions=whole, profile=profile,
                suspect=bool(ratio >= WHEEL["ratio_limit"] and z >= WHEEL["z_limit"]))
