"""Signal features before the rules: a copy of the order analysis chain with
options (detection improvement study, prefix features_).

analyse_v2() is analysis.analyse() with these additions, all off by default
so that the defaults reproduce analysis.analyse() bit for bit:

    whiten      cepstrum pre-whitening before the band-pass: True for the whole
                window, or a block length such as 4096 for the block-wise form
    tsa         removal of shaft-synchronous content:
                "raw"       per-revolution average of the raw signal, taken
                            in the angle domain, subtracted before the band-pass
                "envelope"  per-revolution average of the angle-resampled
                            envelope, subtracted before the window and the FFT
                "both"      both
    band        envelope band in Hz, as in analysis.analyse()
    orders_max  width of the returned order spectrum (default: as analyse)
    scorer      scorer(envelope, rev, nominal, geometry) in place of
                analysis.indicators()

indicators_variant() is analysis.indicators() with an optional harmonic-sum
detector and an optional low-confidence policy for rolling element and cage.

band_statistics() and choose_band() are the label-free band criteria of the
study (kurtosis, negentropy, quietest learned band).

Research code: NumPy and SciPy only. Run every script with python -I.
"""
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"order_analysis"))
sys.path.insert(0, str(HERE))

import numpy as np                                      # noqa: E402
from scipy import signal                                # noqa: E402
import analysis                                         # noqa: E402
from analysis import (FS, GEOMETRY, SUSPECT_DB, EVIDENCE_DB, HARMONICS, SHAFT,  # noqa: E402
                      contrast, explain, orders, phase, spectrum)

KEYS = ("BPFO", "BPFI", "BSF", "FTF")
FULL_BAND = (500, 4900)
TSA_MODES = (None, "raw", "envelope", "both")


# ---------------------------------------------------------------- signal steps
def prewhiten(x, block=None):
    """Cepstrum pre-whitening: keep the phase of the spectrum and set every
    magnitude to one (the real cepstrum with all quefrencies but zero removed;
    Sawalhi and Randall 2011, Borghesani et al. 2013). Discrete lines and
    resonances are flattened alike; impacts keep their timing. The result has
    no physical unit: only contrasts of its envelope spectrum mean anything.

    block=None whitens the whole window with one FFT. A block length (a power
    of two, e.g. 4096, the FFT the firmware has today) whitens Hann-windowed
    blocks with half overlap and adds them up again: the form that fits the
    node's internal RAM."""
    x = np.asarray(x, float)
    x = x - x.mean()

    def flat(segment):
        spec = np.fft.rfft(segment)
        mag = np.abs(spec)
        spec = np.where(mag > 1e-12*max(1e-300, float(mag.max())), spec/np.maximum(mag, 1e-300), 0)
        return np.fft.irfft(spec, len(segment))

    if block is None:
        return flat(x)
    if block < 16 or block & (block-1):
        raise ValueError("Block length must be a power of two")
    hop = block//2
    window = np.sin(np.pi*(np.arange(block)+.5)/block)   # squared and overlapped by half: sums to one
    padded = np.r_[np.zeros(hop), x, np.zeros(block)]
    out = np.zeros(len(padded))
    for first in range(0, len(padded)-block+1, hop):
        out[first:first+block] += window*flat(window*padded[first:first+block])
    return out[hop:hop+len(x)]


def shaft_angle(n, pulses, turns):
    """Shaft turns at every sample time, linearly continued outside the pulses."""
    t = np.arange(n)/FS
    a = np.interp(t, pulses, turns)
    before, after = t < pulses[0], t > pulses[-1]
    if before.any():
        a[before] = turns[0] + (t[before]-pulses[0])*(turns[1]-turns[0])/(pulses[1]-pulses[0])
    if after.any():
        a[after] = turns[-1] + (t[after]-pulses[-1])*(turns[-1]-turns[-2])/(pulses[-1]-pulses[-2])
    return a


def tsa_bins(band_high, speed_min):
    """Angle bins per revolution for the raw average: a power of two with at
    least four bins per cycle of the upper band edge at the lowest speed."""
    return int(2**math.ceil(math.log2(max(64., 4*band_high/speed_min))))


def remove_synchronous(x, angle, bins):
    """Subtract the per-revolution average from a signal sampled in time.

    Every sample goes into the angle bin of its shaft position; the mean of
    each bin over all revolutions is the synchronous average, and it is
    subtracted from the samples of that bin. No interpolation, one pass to
    sum and one to subtract. Returns (residual, average over one revolution).
    """
    x = np.asarray(x, float)
    index = np.floor((angle - np.floor(angle))*bins).astype(int) % bins
    total = np.bincount(index, weights=x, minlength=bins)
    count = np.bincount(index, minlength=bins)
    mean = total/np.maximum(count, 1)
    return x - mean[index], mean


def remove_revolution_mean(y, points_per_rev):
    """Subtract the per-revolution average from an angle-resampled signal of
    whole revolutions. This removes every whole-order line exactly, with its
    window leakage, and nothing farther than about one spectrum step."""
    grid = np.asarray(y, float).reshape(-1, points_per_rev)
    return (grid - grid.mean(axis=0)).ravel()


def spectrum_without_whole_orders(y, rev, bins):
    """Node recipe for remove_revolution_mean() that needs no whole number of
    points per revolution: FFT of the unwindowed signal over `rev` whole
    revolutions, zero the bins at whole orders (k * rev), then apply the Hann
    window as the three-point filter -1/4, 1/2, -1/4 on the complex spectrum.
    Returns amplitudes like analysis.spectrum(). The window here is the
    periodic Hann window, so the result differs from the time-domain route
    with np.hanning by the order of 1/len(y)."""
    y = np.asarray(y, float)
    spec = np.fft.rfft(y - y.mean())
    spec[::rev] = 0
    padded = np.r_[np.conj(spec[1]), spec, 0]
    windowed = .5*padded[1:-1] - .25*padded[:-2] - .25*padded[2:]
    a = np.abs(windowed[:bins])*(2/(.5*len(y)))
    a[0] = 0
    return a


# ---------------------------------------------------------------- chain
def prepare(samples, pulses, ppr, components, orders_max=None):
    """Checks of analysis.analyse() up to the filters. Raises ValueError with
    the reason of an invalid window."""
    x, p = np.asarray(samples, float), np.asarray(pulses, float)
    if x.ndim != 1 or len(x) < 1000 or not np.isfinite(x).all():
        raise ValueError("Invalid acceleration")
    turns, speed, repaired = phase(p, ppr, len(x)/FS)
    start = np.interp(max(0, p[0]), p, turns)
    rev = math.floor(np.interp((len(x)-1)/FS, p, turns) - start)
    if rev < 16:
        raise ValueError("Need 16 complete revolutions")
    cutoff = min(2000, 32*float(speed.min()))
    upper = max(12, math.ceil(max(*(c["order"] for c in components.values()),
                                  2*components["BSF"]["order"])*1.1))
    if upper * speed.max() > cutoff * .9:
        raise ValueError("Speed range too wide for angular filter")
    if orders_max is not None:
        # Wider spectrum for harmonic sums, as far as the angular filter allows.
        upper = max(upper, min(int(orders_max), math.floor(cutoff*.9/float(speed.max()))))
    return dict(x=x, p=p, turns=turns, speed=speed, repaired=repaired, start=start, rev=rev,
                cutoff=cutoff, upper=upper)


def analyse_v2(samples, pulses, ppr, geometry=GEOMETRY, cycle_number=1, config_id=1,
               points_per_rev=128, load_zone_deg=None, band=(2000, 4000), whiten=False,
               tsa=None, orders_max=None, scorer=None, tsa_bins_per_rev=None):
    """analysis.analyse() with options; see the module text. The defaults
    return the same bearing/1 result as analysis.analyse()."""
    if tsa not in TSA_MODES:
        raise ValueError("tsa is None, 'raw', 'envelope' or 'both'")
    components = {key: dict(order=o, hz=None, score_db=None, confidence=None, suspect=None)
                  for key, o in orders(geometry).items()}
    q = dict(state="invalid", reason="", repaired=0)
    result = dict(schema="bearing/1", cycle_number=cycle_number, config_id=config_id,
                  geometry=geometry, quality=q, components=components, speed_rpm=None, spectrum=None)
    if load_zone_deg is not None:
        zone = [float(v) for v in load_zone_deg]
        if len(zone) != 2 or not all(0 <= v < 360 for v in zone) or zone[0] == zone[1]:
            raise ValueError("Load zone needs two different angles in [0, 360)")
        result["load_zone_deg"] = zone
    if not 0 < band[0] < band[1] < FS/2:
        raise ValueError("Envelope band must lie between 0 and FS/2")
    try:
        s = prepare(samples, pulses, ppr, components, orders_max)
    except ValueError as exc:
        q["reason"] = str(exc)
        return result
    x, p, turns, start, rev = s["x"], s["p"], s["turns"], s["start"], s["rev"]

    carrier = x
    if tsa in ("raw", "both"):
        bins = tsa_bins_per_rev or tsa_bins(band[1], float(s["speed"].min()))
        carrier, _ = remove_synchronous(carrier, shaft_angle(len(x), p, turns), bins)
    if whiten:
        carrier = prewhiten(carrier, None if whiten is True else int(whiten))
    low = signal.butter(8, s["cutoff"], fs=FS, output="sos")
    sos = signal.butter(4, list(band), btype="bandpass", fs=FS, output="sos")
    env = abs(signal.hilbert(signal.sosfiltfilt(sos, carrier)))
    indices = FS*np.interp(start + np.arange(rev*points_per_rev)/points_per_rev, turns, p)
    window = np.hanning(len(indices))
    bins_out = s["upper"]*rev+1

    def fft(data, synchronous=False):
        smooth = signal.sosfiltfilt(low, data)
        if not synchronous:
            return spectrum(smooth, indices, bins_out, window)
        y = np.interp(indices, np.arange(len(smooth)), smooth)
        y = remove_revolution_mean(y, points_per_rev)
        a = np.abs(np.fft.rfft((y - y.mean())*window))[:bins_out] * (2/window.sum())
        a[0] = 0
        return a

    raw, envelope = fft(x), fft(env, tsa in ("envelope", "both"))
    rate = float(turns[-1]/(p[-1]-p[0]))
    result.update(speed_rpm=60*rate, spectrum=dict(step=1/rev, raw_g=raw.tolist(),
                                                   envelope_g=envelope.tolist()))
    q.update(state="degraded" if s["repaired"] else "ok", repaired=s["repaired"])
    nominal = {key: c["order"] for key, c in components.items()}
    if scorer is None:
        scored = analysis.indicators(envelope, rev, nominal, s["repaired"])
    else:
        scored = scorer(envelope, rev, nominal, geometry)
    for key, c in components.items():
        c.update(hz=c["order"]*rate, **scored[key])
    return result


def envelope_spectra(samples, pulses, ppr, geometry, bands, whiten=False, raw_tsa=False,
                     points_per_rev=128, orders_max=24, statistics=True):
    """Envelope order spectra of one record in several bands, for the band
    study: {band: dict(env, env_sync, kurtosis, negentropy_time,
    negentropy_spectrum)} and the revolutions. env is the spectrum of the
    chain, env_sync the same with the per-revolution average of the envelope
    removed. Raises ValueError for an invalid window."""
    components = {key: dict(order=o) for key, o in orders(geometry).items()}
    s = prepare(samples, pulses, ppr, components, orders_max)
    x, p, turns, start, rev = s["x"], s["p"], s["turns"], s["start"], s["rev"]
    carrier = x
    if raw_tsa:
        bins = tsa_bins(max(b[1] for b in bands), float(s["speed"].min()))
        carrier, _ = remove_synchronous(carrier, shaft_angle(len(x), p, turns), bins)
    if whiten:
        carrier = prewhiten(carrier)
    low = signal.butter(8, s["cutoff"], fs=FS, output="sos")
    indices = FS*np.interp(start + np.arange(rev*points_per_rev)/points_per_rev, turns, p)
    window = np.hanning(len(indices))
    bins_out = s["upper"]*rev+1
    scale = 2/window.sum()
    out = {}
    for band in bands:
        sos = signal.butter(4, list(band), btype="bandpass", fs=FS, output="sos")
        env = abs(signal.hilbert(signal.sosfiltfilt(sos, carrier)))
        smooth = signal.sosfiltfilt(low, env)
        y = np.interp(indices, np.arange(len(smooth)), smooth)
        a = np.abs(np.fft.rfft((y - y.mean())*window))[:bins_out]*scale
        a[0] = 0
        z = remove_revolution_mean(y, points_per_rev)
        b = np.abs(np.fft.rfft((z - z.mean())*window))[:bins_out]*scale
        b[0] = 0
        entry = dict(env=a.astype(np.float32), env_sync=b.astype(np.float32))
        if statistics:
            entry.update(envelope_statistics(env))
        out[tuple(band)] = entry
    return out, rev, s["upper"]


# ---------------------------------------------------------------- band criteria
def envelope_statistics(env, fs=FS, cut_s=.05, spectrum_hz=500):
    """Label-free impulsiveness of an envelope:

    kurtosis             of the complex envelope (0 for Gaussian noise), the
                         quantity of the kurtogram (Antoni 2007)
    negentropy_time      mean of e2/<e2> * ln(e2/<e2>) with e2 the squared
                         envelope: the time half of the infogram (Antoni 2016)
    negentropy_spectrum  the same of the squared magnitude of the spectrum of
                         the squared envelope up to spectrum_hz: large when the
                         envelope repeats (few strong lines), whatever causes it
    """
    cut = round(cut_s*fs)
    e2 = np.asarray(env[cut:-cut], float)**2
    mean = max(1e-300, float(e2.mean()))
    r = e2/mean
    kurt = float(np.mean(r*r) - 2)
    nt = float(np.mean(r*np.log(np.maximum(r, 1e-300))))
    spec = np.abs(np.fft.rfft((e2-mean)*np.hanning(len(e2))))**2
    n = max(8, int(spectrum_hz*len(e2)/fs))
    q = spec[1:n]
    q = q/max(1e-300, float(q.mean()))
    ns = float(np.mean(q*np.log(np.maximum(q, 1e-300))))
    return dict(kurtosis=kurt, negentropy_time=nt, negentropy_spectrum=ns)


def band_statistics(x, bands, whiten=False):
    """envelope_statistics() per band for a signal at 10 kHz."""
    carrier = prewhiten(x) if whiten else np.asarray(x, float)
    out = {}
    for band in bands:
        sos = signal.butter(4, list(band), btype="bandpass", fs=FS, output="sos")
        out[tuple(band)] = envelope_statistics(abs(signal.hilbert(signal.sosfiltfilt(sos, carrier))))
    return out


def bearing_peak_db(envelope, rev, nominal):
    """Largest single-line contrast at the bearing orders (BSF: one and two
    times), without rules: how much a band shows at the configured orders."""
    envelope = np.asarray(envelope, float)
    axis = np.arange(len(envelope))/rev
    values = [contrast(envelope, axis, rev, o)["score_db"] for o in nominal.values()]
    values.append(contrast(envelope, axis, rev, 2*nominal["BSF"])["score_db"])
    return float(max(values))


def choose_band(statistics, criterion, default=(2000, 4000)):
    """Pick a band from {band: value-dict}. criterion is (key, 'max'|'min').
    Ties and an empty table give the default."""
    key, direction = criterion
    if not statistics:
        return tuple(default)
    sign = 1 if direction == "max" else -1
    best = max(statistics, key=lambda b: (sign*statistics[b][key], b == tuple(default)))
    return tuple(best)


# ---------------------------------------------------------------- scoring variants
def harmonic_lines(envelope, axis, rev, order, harmonics, sidebands=(), limit=None):
    """Contrasts in dB at the first harmonics of an order and, per harmonic,
    at the sidebands h*order +- s for s in sidebands. Lines beyond the
    spectrum (less the 1.5 orders of the floor window) are left out."""
    top = (axis[-1] if limit is None else limit)
    out = []
    for h in range(1, harmonics+1):
        for offset in (0., *[sign*s for s in sidebands for sign in (-1, 1)]):
            centre = h*order + offset
            if centre <= .1 or centre > top:
                continue
            out.append(contrast(envelope, axis, rev, centre)["score_db"])
    return out


def harmonic_score(values, kind="mean"):
    """One number from the contrasts of a family of lines.

    mean   mean contrast in dB (a geometric mean of the amplitude ratios)
    power  10 log10 of the mean power ratio (dominated by the strongest line)
    count  number of lines with at least EVIDENCE_DB
    """
    if not values:
        return 0.
    v = np.asarray(values, float)
    if kind == "mean":
        return float(v.mean())
    if kind == "power":
        return float(10*np.log10(np.mean(10**(v/10))))
    if kind == "count":
        return float((v >= EVIDENCE_DB).sum())
    raise ValueError(kind)


FAMILIES = dict(   # component: (harmonics, sidebands as names resolved per geometry)
    BPFO=(3, ()), BPFI=(2, ("shaft",)), BSF=(4, ("FTF",)), FTF=(3, ()))


def family_scores(envelope, rev, nominal, families=FAMILIES, kind="mean"):
    """Harmonic score per component over its family of lines."""
    envelope = np.asarray(envelope, float)
    axis = np.arange(len(envelope))/rev
    out = {}
    for key, (harmonics, sidebands) in families.items():
        steps = [1. if s == "shaft" else nominal[s] for s in sidebands]
        out[key] = harmonic_score(
            harmonic_lines(envelope, axis, rev, nominal[key], harmonics, steps), kind)
    return out


def indicators_variant(envelope, rev, nominal, geometry=None, repaired=0, owners_out=None,
                       harmonic=None, low_confidence=(), families=FAMILIES):
    """analysis.indicators() with two options; the defaults reproduce it.

    harmonic        None, or dict(kind=, threshold=, mode=, keys=):
                    mode "or"   a component whose single line is below
                                SUSPECT_DB also enters the rules as a suspect
                                when its family score reaches the threshold
                                (its score is lifted to SUSPECT_DB; ownership
                                is still decided by the package R rules)
                    mode "and"  a suspect needs its single line and the
                                family score
                    keys limits the option to these components
    low_confidence  components that are scored and listed but never raise a
                    suspect on their own (the honest policy for rolling
                    element and cage): suspect is False, a new field
                    `noted` is True when the package R result was a suspect
    """
    envelope = np.asarray(envelope, float)
    if harmonic is None and not low_confidence:
        return analysis.indicators(envelope, rev, nominal, repaired, owners_out)
    axis = np.arange(len(envelope))/rev
    found = {key: dict(order=order, **contrast(envelope, axis, rev, order))
             for key, order in nominal.items()}
    for key, c in found.items():
        c["carriers"] = [(c["at"], c["peak"])] + [
            (h["at"], h["peak"]) for h in (contrast(envelope, axis, rev, m*c["order"])
                                           for m in range(2, HARMONICS.get(key, 0)+1))]
    ball = found["BSF"]
    twice = contrast(envelope, axis, rev, 2*ball["order"])
    if twice["score_db"] > ball["score_db"]:
        ball.update(twice)
    family = {}
    if harmonic is not None:
        family = family_scores(envelope, rev, nominal, families, harmonic.get("kind", "mean"))
        keys = harmonic.get("keys", KEYS)
        for key in keys:
            enough = family[key] >= harmonic["threshold"]
            if harmonic.get("mode", "or") == "or":
                if enough and found[key]["score_db"] < SUSPECT_DB:
                    found[key]["score_db"] = float(SUSPECT_DB)
            elif not enough and found[key]["score_db"] >= SUSPECT_DB:
                found[key]["score_db"] = min(found[key]["score_db"], SUSPECT_DB - .001)
    owners = explain(envelope, axis, rev, found)
    if owners_out is not None:
        owners_out.update(owners)
    final = {key: c["score_db"] for key, c in found.items()}
    for member in owners:
        top = member
        while top in owners:
            top = owners[top]
        if top != SHAFT:
            final[top] = max(final[top], found[member]["score_db"])
    scored = {}
    for key, score in final.items():
        mine = key not in owners
        strength = min(1., max(0., (score-EVIDENCE_DB)/16)) * (.75 if repaired else 1) * mine
        suspect = bool(mine and score >= SUSPECT_DB)
        scored[key] = dict(score_db=round(score, 3), confidence=round(strength, 3), suspect=suspect)
        if key in family:
            scored[key]["family_db"] = round(family[key], 3)
        if key in low_confidence:
            scored[key].update(suspect=False, noted=suspect,
                               confidence=round(min(strength, .25), 3))
    return scored
