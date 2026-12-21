"""Speed handling for the order analysis: estimates a node could run.

Pure functions on the 10 kHz signal of one axis. Nothing here changes
analysis.analyse(); every function returns pulses (one per revolution, in
seconds) or a rate for it, plus a validity verdict. The rule throughout:
better invalid than wrong.

comb_speed      constant speed from a harmonic comb of shaft orders in the raw
                and the envelope spectrum, inside nominal +- span
track_speed     varying speed: short-time comb, a smooth path through it and
                the phase of the shaft harmonics along that path
stable_window   the steadiest stretch of a pulse train (for windows whose
                speed range is too wide for the angular filter)
scaled, drifted speed errors for the tolerance study

See results/speed_findings.md for what was measured with them.
"""
import math

import numpy as np
from scipy import ndimage, signal

FS = 10_000
STEP = 20           # estimates work at 500 Hz
BAND = (2000, 4000)  # envelope band of the chain


# ---------------------------------------------------------------- helpers
def slow(x, step=STEP):
    """Decimate to FS/step and remove the mean."""
    y = signal.resample_poly(np.asarray(x, float), 1, step)
    return y - y.mean()


def envelope(x, band=BAND):
    """Envelope of the chain's band at 10 kHz (the node has it already)."""
    sos = signal.butter(4, list(band), btype="bandpass", fs=FS, output="sos")
    return abs(signal.hilbert(signal.sosfiltfilt(sos, np.asarray(x, float))))


def contrast_spectrum(y, rate, pad=8, floor_hz=4.0, mask_hz=(), mask_half=.5):
    """(hz, contrast in dB) of a slow signal: Hann spectrum over a running
    median floor floor_hz wide. Lines at mask_hz (mains and its multiples)
    are set to 0 dB within +- mask_half Hz."""
    w = np.hanning(len(y))
    a = abs(np.fft.rfft((y - y.mean())*w, pad*len(y)))
    hz = np.fft.rfftfreq(pad*len(y), 1/rate)
    size = max(3, int(round(floor_hz/(hz[1]-hz[0]))) | 1)
    floor = ndimage.median_filter(a, size, mode="nearest")
    db = 20*np.log10(np.maximum(a, 1e-30)/np.maximum(floor, 1e-30))
    for f in mask_hz:
        db[abs(hz-f) <= mask_half] = 0.
    return hz, db


def _comb(hz, db, f, harmonics, cap, line_db, weights=None):
    """Capped sum of the contrasts at 1..harmonics times every f, and the
    count of lines over line_db. Vectorised over f."""
    f = np.atleast_1d(np.asarray(f, float))
    total = np.zeros(len(f))
    count = np.zeros(len(f), int)
    for h in range(1, harmonics+1):
        c = np.interp(h*f, hz, db, right=0.)
        total += (weights[h-1] if weights is not None else 1.)*np.clip(c, 0, cap)
        count += c >= line_db
    return total, count


# ---------------------------------------------------------------- constant
def free_orders(bearing_orders, highest=8, tolerance=.025, multiples=2, sidebands=4, near=.08):
    """Whole shaft orders 1..highest that a bearing fault cannot put a line on.

    Taken are the tolerance windows of every race and rolling element order
    and of their first `multiples` multiples (4 for the rolling element, as
    the rules score its double), and whole orders within `near` of a shaft
    sideband of a race line (race order +- 1..sidebands; an inner race fault
    always has them). Order 1 is always kept: the unbalance line is the one
    shaft line every machine has. bearing_orders is the dict of
    analysis.orders() or None (then every order is free). On a geometry with
    races near whole orders (6203: 3.05 and 4.95) only order 1 stays."""
    if not bearing_orders:
        return list(range(1, highest+1))
    taken = []
    for key, order in bearing_orders.items():
        if key == "FTF":
            continue
        for m in range(1, (2*multiples if key == "BSF" else multiples)+1):
            taken.append((m*order, tolerance*m*order))
            if key != "BSF":
                taken += [(m*order+k, near) for k in range(-sidebands, sidebands+1) if k]
    return [h for h in range(1, highest+1) if h == 1 or all(abs(h-o) > t for o, t in taken)]


def comb_speed(x, nominal_hz, span=.03, harmonics=5, sources=("raw", "envelope"),
               bearing_orders=None, mains_hz=None, cap_db=25., line_db=12., min_lines=2,
               max_rival=.8, env=None, band=BAND, highest=8):
    """Constant shaft rate from a comb of shaft orders, inside nominal +- span.

    The score of a candidate rate f is the sum over the sources and over up
    to `harmonics` free shaft orders h (see free_orders) of the spectrum
    contrast at h*f in dB, each line clipped to 0..cap_db so that one strong
    foreign line cannot carry the comb. sources: "raw" (the signal itself)
    and/or "envelope" (the envelope of the chain's band, which the node has
    anyway). mains_hz masks 1, 2, 3 and 4 times the mains frequency.

    Returns dict(rate_hz, valid, reason, score_db, lines, rival, refined_from,
    orders). Invalid (better invalid than wrong) when:
      weak       the lowest free order has no line of line_db in any source,
                 or fewer than min_lines orders have one
      ambiguous  another candidate outside the main lobe of the best one
                 (2.5 / record length away) has more than max_rival times
                 its unclipped score
      edge       the best candidate is at the edge of the range
    The rate is refined on the highest free order whose line reaches line_db.
    """
    x = np.asarray(x, float)
    low, high = nominal_hz*(1-span), nominal_hz*(1+span)
    orders = [h for h in free_orders(bearing_orders, highest) if h*high < FS/STEP/2*.9][:harmonics]
    if not orders:
        raise ValueError("No free shaft order below the slow rate")
    seconds = len(x)/FS
    mask = () if not mains_hz else tuple(k*mains_hz for k in (1, 2, 3, 4))
    spectra = []
    for name in sources:
        if name == "raw":
            y = slow(x)
        elif name == "envelope":
            y = slow(envelope(x, band) if env is None else env)
        else:
            raise ValueError(name)
        spectra.append(contrast_spectrum(y, FS/STEP, mask_hz=mask))
    step = 1/(seconds*8*orders[-1])
    f = np.arange(low, high+step/2, step)
    total = np.zeros(len(f))
    plain = np.zeros(len(f))
    lines = np.zeros(len(f), int)
    first = np.zeros(len(f))
    for hz, db in spectra:
        per = np.array([np.interp(h*f, hz, db, right=0.) for h in orders])
        total += np.clip(per, 0, cap_db).sum(axis=0)
        plain += np.clip(per, 0, None).sum(axis=0)
        lines = np.maximum(lines, (per >= line_db).sum(axis=0))
        first = np.maximum(first, per[0])
    # a candidate without its lowest line is a multiple or a fraction of
    # something else: it may not win
    # (the unclipped score breaks the ties that the clip creates on the skirt
    # of a strong line)
    ranked = np.where(first >= line_db, total + 1e-3*plain, 0.)
    best = int(np.argmax(ranked)) if ranked.max() > 0 else int(np.argmax(total + 1e-3*plain))
    rate = float(f[best])
    out = dict(rate_hz=rate, valid=False, reason="", score_db=float(total[best]),
               lines=int(lines[best]), rival=0., refined_from=0, orders=orders)
    # Rival: the best candidate outside the main lobe of the order 1 line,
    # on the unclipped score. The clipped score would call every strong
    # line ambiguous, because its skirt reaches the clip level too.
    far = abs(f-rate) > 2.5/seconds
    if far.any() and plain[best] > 0:
        out["rival"] = float(plain[far].max()/plain[best])
    if first[best] < line_db or lines[best] < min(min_lines, len(orders)):
        out["reason"] = "weak"
    elif out["rival"] > max_rival:
        out["reason"] = "ambiguous"
    elif best in (0, len(f)-1):
        out["reason"] = "edge"
    else:
        out["valid"] = True
    # refine on the highest clear free order: finest relative resolution
    for h in reversed(orders):
        hit = None
        for hz, db in spectra:
            near = np.flatnonzero(abs(hz-h*rate) <= .6/seconds)
            if len(near) and db[near].max() >= line_db and (hit is None or db[near].max() > hit[0]):
                k = near[np.argmax(db[near])]
                hit = (db[k], hz[k])
        if hit:
            out.update(rate_hz=float(hit[1]/h), refined_from=h)
            break
    return out


def uniform(seconds, rate_hz):
    """Pseudo pulses, one per revolution, at a constant rate."""
    return np.arange(0, seconds, 1/rate_hz)


# ---------------------------------------------------------------- varying
def track_speed(x, low_hz, high_hz, harmonics=4, sources=("raw",), frame_s=1.0, hop_s=.1,
                cap_db=25., line_db=10., max_slope=.35, min_mean_db=25., min_frames=.9,
                demodulate=(1, 2), passes=1, smooth_s=.3, width=.12, sharp=1., env=None, band=BAND):
    """Pulses of a varying speed between low_hz and high_hz (any ratio).

    1. Short-time contrast spectra (frame_s Hann frames every hop_s) of the
       slow signal; per frame the comb score of every candidate rate.
    2. The smoothest strong path through the frames (dynamic programming;
       a step of more than max_slope * rate per second is not allowed).
       A comb, unlike one band-passed line, tells f from 2f and so needs no
       range below a factor of two.
    3. Along that path the shaft harmonics in `demodulate` are shifted to
       0 Hz, low-passed and their phase unwrapped; the strongest gives the
       shaft angle. Pulses are its whole turns.

    Returns dict(pulses, valid, reason, t, rate_hz (path), mean_db, coverage).
    Invalid when the path is weak (mean comb score below min_mean_db or fewer
    than min_frames of the frames with two lines) or the demodulated phase
    runs backwards or jumps. analysis.phase() checks the pulses again.
    """
    x = np.asarray(x, float)
    rate = FS/STEP
    if not 0 < low_hz < high_hz or harmonics*high_hz >= rate/2*.95:
        raise ValueError("Check the speed range")
    ys = []
    for name in sources:
        ys.append(slow(x) if name == "raw" else slow(envelope(x, band) if env is None else env))
    n, hop = int(round(frame_s*rate)), int(round(hop_s*rate))
    starts = np.arange(0, len(ys[0])-n+1, hop)
    step = .25/frame_s/harmonics
    f = np.arange(low_hz, high_hz+step/2, step)
    score = np.zeros((len(starts), len(f)))
    count = np.zeros((len(starts), len(f)), int)
    for y in ys:
        for i, s in enumerate(starts):
            hz, db = contrast_spectrum(y[s:s+n], rate, pad=4, floor_hz=max(8., 6/frame_s))
            t, c = _comb(hz, db, f, harmonics, cap_db, line_db)
            score[i] += t
            count[i] = np.maximum(count[i], c)
    # dynamic programming: allowed step per hop in grid points
    reach = np.maximum(1, np.ceil(max_slope*f*hop_s/step)).astype(int)
    widest = int(reach.max())
    cost = score[0].copy()
    back = np.zeros(score.shape, int)
    idx = np.arange(len(f))
    for i in range(1, len(starts)):
        padded = np.pad(cost, widest, constant_values=-np.inf)
        windows = np.lib.stride_tricks.sliding_window_view(padded, 2*widest+1)
        offsets = np.arange(-widest, widest+1)
        allowed = abs(offsets)[None, :] <= reach[:, None]
        # a small price per step keeps the path smooth
        w = np.where(allowed, windows - .5*abs(offsets)[None, :], -np.inf)
        k = np.argmax(w, axis=1)
        back[i] = idx + offsets[k]
        cost = w[idx, k] + score[i]
    path = np.zeros(len(starts), int)
    path[-1] = int(np.argmax(cost))
    for i in range(len(starts)-1, 0, -1):
        path[i-1] = back[i, path[i]]
    tf = (starts + n/2)/rate
    track = f[path]
    mean_db = float(np.mean(score[np.arange(len(starts)), path]))
    coverage = float(np.mean(count[np.arange(len(starts)), path] >= 2))
    out = dict(pulses=None, valid=False, reason="", t=tf, rate_hz=track, mean_db=mean_db,
               coverage=coverage, harmonic=0)
    if mean_db < min_mean_db*len(ys) or coverage < min_frames:
        out["reason"] = "weak"
        return out
    # phase along the path
    t = np.arange(len(ys[0]))/rate
    coarse = np.interp(t, tf, ndimage.uniform_filter1d(track, 5, mode="nearest"))
    theta = 2*np.pi*np.cumsum(coarse)/rate
    y = ys[0]
    cutoff = max(.5, width*low_hz)
    h, turns = 0, None
    for _ in range(passes):
        taps = signal.firwin(int(sharp*rate/cutoff) | 1, cutoff, fs=rate)
        best = None
        for k in (demodulate if not h else (h,)):
            if k*high_hz >= rate/2*.95:
                continue
            z = signal.filtfilt(taps, [1.], y*np.exp(-1j*k*theta),
                                padlen=min(len(y)-1, 3*len(taps)))
            power = float(np.mean(abs(z)**2))
            if best is None or power > best[0]:
                best = (power, k, z)
        _, h, z = best
        turns = (h*theta + np.unwrap(np.angle(z)))/(2*np.pi*h)
        # next pass: follow the smoothed angle found so far with a narrower filter
        theta = 2*np.pi*ndimage.uniform_filter1d(turns, int(rate*smooth_s) | 1, mode="nearest")
        cutoff /= 2
    out["harmonic"] = h
    speed = np.gradient(turns, 1/rate)
    smooth = ndimage.uniform_filter1d(speed, int(rate/4), mode="nearest")
    edge = int(rate/4)
    inner = smooth[edge:-edge]
    if inner.min() <= .5*low_hz or inner.max() >= 1.5*high_hz or np.any(np.diff(turns) <= 0):
        out["reason"] = "phase"
        return out
    whole = np.arange(math.ceil(turns[0]), math.floor(turns[-1])+1)
    out["pulses"] = np.interp(whole, turns, t)
    out["valid"] = True
    return out


# ---------------------------------------------------------------- windows
def rates(pulses, ppr=1):
    """Speed in rev/s over each pulse interval."""
    return 1/(np.diff(np.asarray(pulses, float))*ppr)


def stable_window(pulses, seconds, total, ppr=1, step=.25):
    """Start (in seconds) of the `seconds` long stretch of a `total` seconds
    record with the smallest ratio of highest to lowest pulse speed, and that
    ratio. Returns (start, ratio)."""
    p = np.asarray(pulses, float)
    mid, r = (p[1:]+p[:-1])/2, rates(p, ppr)
    best = (0., math.inf)
    for start in np.arange(0, max(step, total-seconds+step/2), step):
        k = (mid >= start) & (mid <= start+seconds)
        if k.sum() < 10:
            continue
        ratio = float(r[k].max()/r[k].min())
        if ratio < best[1]:
            best = (float(start), ratio)
    return best


def cut(x, pulses, start, seconds):
    """Samples and pulses of a stretch, pulses on the new time base."""
    a, b = int(round(start*FS)), int(round((start+seconds)*FS))
    p = np.asarray(pulses, float) - a/FS
    return np.asarray(x)[a:b], p[(p >= 0) & (p <= (b-a)/FS)]


# ---------------------------------------------------------------- errors
def _turns(pulses, seconds, ppr=1, grid=1e-3):
    t = np.arange(0, seconds+grid/2, grid)
    p = np.asarray(pulses, float)
    k = np.arange(len(p))/ppr
    # extend linearly beyond the first and last pulse
    turns = np.interp(t, p, k)
    left, right = t < p[0], t > p[-1]
    turns[left] = k[0] + (t[left]-p[0])*(k[1]-k[0])/(p[1]-p[0])
    turns[right] = k[-1] + (t[right]-p[-1])*(k[-1]-k[-2])/(p[-1]-p[-2])
    return t, turns


def drifted(pulses, seconds, error=0., drift=0., ppr=1):
    """Pulses (1 per revolution) of the same shaft read with a speed error.

    The speed is multiplied by 1 + error + drift*(t/seconds - 0.5): error is a
    constant relative error, drift a linear one across the window (0.01 = the
    error runs from -0.5 % to +0.5 %). The first pulse keeps its place.
    """
    t, turns = _turns(pulses, seconds, ppr)
    speed = np.gradient(turns, t)
    factor = 1 + error + drift*(t/seconds - .5)
    new = np.r_[0, np.cumsum((speed*factor)[:-1]*np.diff(t))]
    first = np.interp(max(0., float(np.asarray(pulses)[0])), t, new)
    whole = np.arange(0, math.floor(new[-1]-first)+1) + first
    return np.interp(whole, new, t)


def scaled(pulses, seconds, error, ppr=1):
    """Constant relative speed error: see drifted()."""
    return drifted(pulses, seconds, error=error, ppr=ppr)


# ---------------------------------------------------------------- chain variant
def analyse_wide(samples, pulses, ppr, geometry, cutoff_orders=32., points_per_rev=128,
                 band=BAND):
    """analysis.analyse() with the angular low-pass at cutoff_orders times the
    lowest speed instead of 32. The default reproduces analyse() exactly.

    analyse() rejects a window when 12 orders at the highest speed exceed 90 %
    of that cutoff, which is a speed ratio of 0.9*32/12 = 2.4. With 128
    points per revolution the first alias into the 12 scored orders comes
    from order 116 at the lowest speed, so the cutoff can be raised: 48
    allows a ratio of 3.6 and still has the 8th order filter (applied forward
    and backward) more than 100 dB down there. With 64 points per revolution
    the alias comes from order 52 and a cutoff above 32 is refused. Returns
    (state, reason, scored, rev, envelope spectrum).
    """
    import analysis
    x, p = np.asarray(samples, float), np.asarray(pulses, float)
    nominal = analysis.orders(geometry)
    try:
        if x.ndim != 1 or len(x) < 1000 or not np.isfinite(x).all():
            raise ValueError("Invalid acceleration")
        turns, speed, repaired = analysis.phase(p, ppr, len(x)/FS)
        start = np.interp(max(0, p[0]), p, turns)
        rev = math.floor(np.interp((len(x)-1)/FS, p, turns) - start)
        if rev < 16:
            raise ValueError("Need 16 complete revolutions")
        cutoff = min(2000, cutoff_orders*float(speed.min()))
        upper = max(12, math.ceil(max(*nominal.values(), 2*nominal["BSF"])*1.1))
        if upper*speed.max() > cutoff*.9:
            raise ValueError("Speed range too wide for angular filter")
        # a raised cutoff must leave an octave to the first alias
        if cutoff_orders > 32 and 2*cutoff_orders > points_per_rev - upper:
            raise ValueError("Cutoff aliases into the scored orders")
    except ValueError as exc:
        return "invalid", str(exc), None, 0, None
    low = signal.butter(8, cutoff, fs=FS, output="sos")
    sos = signal.butter(4, list(band), btype="bandpass", fs=FS, output="sos")
    env = abs(signal.hilbert(signal.sosfiltfilt(sos, x)))
    indices = FS*np.interp(start + np.arange(rev*points_per_rev)/points_per_rev, turns, p)
    window = np.hanning(len(indices))
    spectrum = analysis.spectrum(signal.sosfiltfilt(low, env), indices, upper*rev+1, window)
    scored = analysis.indicators(spectrum, rev, nominal, repaired)
    return ("degraded" if repaired else "ok"), "", scored, rev, spectrum


# ---------------------------------------------------------------- mains lines
def mains_orders(rate_hz, mains_hz, highest, divisor=1):
    """Orders of the mains-locked lines k * mains_hz / divisor up to `highest`.
    divisor 1: mains and its harmonics (hum, rectifier ripple at 2x).
    divisor p: also the synchronous speed of a motor with p pole pairs and
    its harmonics, which an induction motor shows next to (not on) the whole
    shaft orders: at orders k / (1 - slip)."""
    step = mains_hz/divisor/rate_hz
    return step*np.arange(1, int(highest/step)+1)


def indicators_mains(envelope, rev, nominal, rate_hz=None, mains_hz=None, divisor=1,
                     half_hz=.35, repaired=0, owners_out=None):
    """analysis.indicators() that does not score mains-locked lines.

    PROTOTYPE, not part of contract.md. A line at a fixed frequency in Hz is
    no bearing line, whatever order it happens to have at today's speed. The
    components search their line, their carriers and (rolling element) the
    2x line in a spectrum without the bins within half_hz (at least 1.5
    spectrum steps) of every mains-locked line; the floor and the pattern
    rules (explain) see the unmasked spectrum, as in the whole-order notch
    prototype of real_data.py. Needs a steady speed (the caller checks: with
    a varying speed such a line is smeared and harmless) and the mean rate
    in Hz. A bearing line within half_hz of a mains line is lost; a
    configuration check can warn about that for the nominal speed.
    With rate_hz or mains_hz None this is analysis.indicators().
    """
    import analysis
    if not (rate_hz and mains_hz):
        return analysis.indicators(envelope, rev, nominal, repaired, owners_out)
    envelope = np.asarray(envelope, float)
    axis = np.arange(len(envelope))/rev
    masked = envelope.copy()
    half = max(half_hz/rate_hz, 1.5/rev)
    for order in mains_orders(rate_hz, mains_hz, axis[-1], divisor):
        masked[abs(axis-order) <= half] = 0.

    def score(order):
        c = analysis.contrast(masked, axis, rev, order)
        # floor from the unmasked spectrum: zeros would lower the median
        c["score_db"] = analysis.contrast(envelope, axis, rev, order)["score_db"] - 20*math.log10(
            max(analysis.line(envelope, axis, order, max(.025*order, .65/rev))[0], 1e-30)
            / max(c["peak"], 1e-30)) if c["peak"] > 0 else 0.
        return c

    found = {key: dict(order=order, **score(order)) for key, order in nominal.items()}
    for key, c in found.items():
        c["carriers"] = [(c["at"], c["peak"])] + [
            (h["at"], h["peak"]) for h in (score(m*c["order"])
                                           for m in range(2, analysis.HARMONICS.get(key, 0)+1))]
    ball = found["BSF"]
    twice = score(2*ball["order"])
    if twice["score_db"] > ball["score_db"]:
        ball.update(twice)
    owners = analysis.explain(envelope, axis, rev, found)
    if owners_out is not None:
        owners_out.update(owners)
    final = {key: c["score_db"] for key, c in found.items()}
    for member in owners:
        top = member
        while top in owners:
            top = owners[top]
        if top != analysis.SHAFT:
            final[top] = max(final[top], found[member]["score_db"])
    scored = {}
    for key, value in final.items():
        mine = key not in owners
        strength = (min(1., max(0., (value-analysis.EVIDENCE_DB)/16))
                    * (.75 if repaired else 1) * mine)
        scored[key] = dict(score_db=round(value, 3), confidence=round(strength, 3),
                           suspect=bool(mine and value >= analysis.SUSPECT_DB))
    return scored
