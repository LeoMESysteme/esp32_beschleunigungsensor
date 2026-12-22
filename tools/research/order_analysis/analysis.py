"""One-axis reference implementation for a fixed outer race and forward rotation.

Scores and confidence are heuristic contrasts in the envelope order spectrum.
They are not probabilities. See docs/firmware/order-analysis-design.md.
"""
import math
import numpy as np
from scipy import ndimage, signal

FS = 10000
SUSPECT_DB = 16     # peak over local median floor that raises a suspect
EVIDENCE_DB = 10    # confidence starts here; weaker lines take part in no rule
COMB_RATIO = .5     # lines this strong against a component's line belong to its pattern
COMPLETE_RATIO = .7  # second and third cage line against the first in a cage comb
GEOMETRY = dict(balls=9, ball_mm=8, pitch_mm=40, angle_deg=0)


def orders(geometry):
    n, d, pitch, angle = (geometry[k] for k in GEOMETRY)
    if not (isinstance(n, int) and 2 <= n <= 64 and 0 < d < pitch < math.inf
            and 0 <= angle < 90 and d <= pitch * math.sin(math.pi / n)):
        raise ValueError("Check geometry and units")
    a = d / pitch * math.cos(math.radians(angle))
    found = dict(BPFO=n*(1-a)/2, BPFI=n*(1+a)/2, BSF=pitch*(1-a*a)/(2*d), FTF=(1-a)/2)
    # Six decimals hide binary noise such as 5.3999999999999995 in the JSON.
    return {key: round(value, 6) for key, value in found.items()}


def geometry_warnings(geometry, tolerance=.025):
    """Configuration check: lines the pattern rules must tell apart.

    Returns a list of {component, order, near, kind}, empty for a geometry
    without such coincidences:

    whole   a scored order, or twice the rolling element order, lies within
            the tolerance of a whole shaft order. Impacts once or twice per
            revolution, as from looseness, put a line there. The shaft comb
            rule removes it when the comb is complete. A fault on such an
            order in a load zone can then be missed.
    races   the inner and outer race orders differ by about a whole number,
            so each lies on a shaft sideband of the other. A race fault in a
            narrow load zone can then be reported as the other race.
    """
    o = orders(geometry)
    found = []
    for key, order in (*o.items(), ("2xBSF", 2*o["BSF"])):
        k = math.floor(order + .5)
        if key != "FTF" and k >= 1 and abs(order - k) <= tolerance*order:
            found.append(dict(component=key, order=order, near=float(k), kind="whole"))
    gap = o["BPFI"] - o["BPFO"]
    k = math.floor(gap + .5)
    if k >= 1 and abs(gap - k) <= tolerance*o["BPFO"]:
        found.append(dict(component="BPFI", order=o["BPFI"], near=round(o["BPFO"]+k, 6),
                          kind="races"))
    return found


def phase(p, ppr, duration):
    """Infer a single missing edge only when neighboring intervals agree."""
    if not (isinstance(ppr, int) and 1 <= ppr <= 256 and p.ndim == 1 and len(p) >= 10
            and np.isfinite(p).all() and (np.diff(p) > 0).all()):
        raise ValueError("Invalid pulse train or PPR")
    dt = np.diff(p)
    if p[0] < -dt[0] or p[-1] > duration+dt[-1] or p[0] > 2*dt[0] or duration-p[-1] > 2*dt[-1]:
        raise ValueError("Pulse coverage")
    # Repeat the end intervals: zero padding would bias the median at the edges.
    ref = ndimage.median_filter(dt, 5, mode="nearest")
    ratio = dt/ref
    gaps = (ratio > 1.75) & (ratio < 2.25)
    k = np.flatnonzero(gaps)
    if (len(k) > .03*len(dt) or np.any(np.diff(k) < 3)
            or np.any((k < 2) | (k >= len(dt)-2))
            or np.any(~gaps & (abs(ratio-1) > .2))):
        raise ValueError("Ambiguous pulse spacing")
    increments = 1 + gaps.astype(int)
    speed = increments/(dt*ppr)
    if np.any(abs(np.diff(speed)/speed[:-1]) > .25):
        raise ValueError("Abrupt speed change")
    turns = np.r_[0, np.cumsum(increments)] / ppr
    return turns, speed, len(k)


def spectrum(x, indices, bins, window):
    y = np.interp(indices, np.arange(len(x)), x)
    a = np.abs(np.fft.rfft((y - y.mean())*window))[:bins] * (2/window.sum())
    a[0] = 0
    return a


def line(envelope, axis, centre, half):
    """Largest envelope line within centre +- half: (amplitude, order)."""
    near = np.flatnonzero(abs(axis-centre) <= half)
    if centre <= .1 or not len(near):
        return 0., float(centre)
    top = near[np.argmax(envelope[near])]
    return float(envelope[top]), float(axis[top])


def contrast(envelope, axis, rev, order):
    """Line within the tolerance of an order against the local median floor."""
    half = max(.025*order, .65/rev)
    peak, at = line(envelope, axis, order, half)
    distance = abs(axis-order)
    side = (distance > half+2/rev) & (distance < half+1.5) & (axis > .1)
    floor = max(1e-8, float(np.median(envelope[side]))) if side.any() else 1e-8
    return dict(at=at, peak=peak, score_db=20*math.log10(max(peak, floor)/floor))


def spacing(envelope, axis, rev, order):
    """Measured spacing of a comb near a nominal order and its first three
    lines. The search covers +-10 %, wider than the slip tolerance. Lines at
    2, 4 and 8 times the spacing refine it when they are present."""
    first, s = line(envelope, axis, order, .1*order)
    for multiple in (2, 4, 8):
        peak, at = line(envelope, axis, multiple*s, 2/rev)
        if peak < COMB_RATIO*first:
            break
        s = at/multiple
    return s, [first] + [line(envelope, axis, m*s, 2/rev)[0] for m in (2, 3)]


HARMONICS = dict(BPFO=2, BPFI=2, BSF=4)   # carriers of a sideband head: 1x to this multiple
SHAFT = "shaft"     # owner of a comb at whole shaft orders, never reported
SHAFT_SPACINGS = (1., 2.)   # impacts once or twice per revolution


def explain(envelope, axis, rev, found):
    """Name components whose line belongs to the pattern of another one.

    Returns {component: owner}. Four patterns, tried in this order:

    comb       An impact train at order f has lines at every multiple of f.
               A component at a whole multiple k >= 2 of the measured spacing
               belongs to that comb when the comb has its own first three
               lines and lines one spacing below and above the component, all
               at least COMB_RATIO of the component's line. BPFO is always
               balls * FTF.
    shaft      Impacts once or twice per revolution, as from looseness, make a
               comb at exactly 1 or 2 orders. A line at a whole multiple
               k >= 1 of this spacing belongs to it when the comb has its first
               three lines and the comb lines next to the component, all at
               least COMB_RATIO of the component's line. This owner is never
               reported.
    sideband   A load or an unbalance modulates an outer or inner race fault at
               the shaft order, and a load zone a rolling element fault at the
               cage order. The carriers are the head's line and its harmonics
               (HARMONICS). A suspect component on a sideband n = +-1 to +-4
               steps from a carrier belongs to the head when the carrier and
               the mirrored sideband are at least COMB_RATIO of its line. When
               several heads fit, the one with the strongest carrier wins.
               The head then takes the score, also when its own line is below
               the suspect threshold.
    modulation A suspect cage line belongs to a rolling element line with
               cage sidebands, unless the cage has a comb of its own: second
               and third line at least COMPLETE_RATIO of the first.
    """
    suspects = {key: c for key, c in found.items() if c["score_db"] >= SUSPECT_DB}
    owners = {}
    combs = {key: spacing(envelope, axis, rev, f["order"]) for key, f in found.items()}
    for key, c in found.items():
        if c["score_db"] < EVIDENCE_DB:
            continue
        for other, f in sorted(found.items(), key=lambda item: item[1]["order"]):
            s, lines = combs[other]
            k = math.floor(c["at"]/s + .5)
            if (f["order"] >= c["order"] or k < 2 or abs(c["at"]-k*s) > 2/rev
                    or min(lines) < COMB_RATIO*c["peak"]):
                continue
            if min(line(envelope, axis, c["at"]-s, 2/rev)[0],
                   line(envelope, axis, c["at"]+s, 2/rev)[0]) >= COMB_RATIO*c["peak"]:
                owners[key] = other
                break
    # Shaft comb: impacts once or twice per revolution. Locked to the shaft,
    # so its lines lie on whole orders and the spacing is not searched. Any
    # line of the comb, its first one included, when the comb is complete
    # around it.
    for s in SHAFT_SPACINGS:
        lines = [line(envelope, axis, m*s, 2/rev)[0] for m in (1, 2, 3)]
        for key, c in found.items():
            k = math.floor(c["at"]/s + .5)
            if (key in owners or c["score_db"] < EVIDENCE_DB or k < 1 or abs(c["at"]-k*s) > 2/rev
                    or min(lines) < COMB_RATIO*c["peak"]):
                continue
            if min(line(envelope, axis, (k-1)*s, 2/rev)[0] if k >= 2 else math.inf,
                   line(envelope, axis, (k+1)*s, 2/rev)[0]) >= COMB_RATIO*c["peak"]:
                owners[key] = SHAFT

    cage, cage_lines = combs["FTF"]
    heads = [("BPFO", 1.), ("BPFI", 1.), ("BSF", cage)]
    candidates = []     # (-carrier peak, head rank, member rank, member, head)
    for rank, (head, step) in enumerate(heads):
        if head in owners or found[head]["score_db"] < EVIDENCE_DB:
            continue
        for key, c in suspects.items():
            if key in owners or key == head:
                continue
            best = 0.
            for at, peak in found[head]["carriers"]:
                for n in (-4, -3, -2, -1, 1, 2, 3, 4):
                    if (peak >= COMB_RATIO*c["peak"] and abs(c["at"]-(at+n*step)) <= 2/rev
                            and line(envelope, axis, at-n*step, 2/rev)[0] >= COMB_RATIO*c["peak"]):
                        best = max(best, peak)
            if best:
                candidates.append((-best, rank, list(found).index(key), key, head))
    # Strongest carrier first; on a tie the head and then the member in table order.
    for *_, key, head in sorted(candidates):
        if key not in owners and head not in owners:
            owners[key] = head

    ball = found["BSF"]
    if ("FTF" in suspects and ball["score_db"] >= EVIDENCE_DB and "BSF" not in owners
            and "FTF" not in owners):
        sidebands = any(min(line(envelope, axis, at-cage, 2/rev)[0],
                            line(envelope, axis, at+cage, 2/rev)[0]) >= COMB_RATIO/2*peak
                        for at, peak in ball["carriers"][:2] if peak >= COMB_RATIO*ball["peak"])
        if sidebands and min(cage_lines[1:]) < COMPLETE_RATIO*cage_lines[0]:
            owners["FTF"] = "BSF"
    return owners


def analyse(samples, pulses, ppr, geometry=GEOMETRY, cycle_number=1, config_id=1,
            points_per_rev=128, load_zone_deg=None, band=(2000, 4000), whole_orders="keep"):
    """Return one bearing/1 result. points_per_rev of 64 or more keeps aliases
    of the 32-order low-pass out of the 12 scored orders. load_zone_deg is
    [start, end] in housing degrees from the installation and is passed on
    for display. start > end wraps through 0. band is the envelope band in
    Hz; the node uses the default, real_data.py also tries others.

    whole_orders="remove" subtracts the per-revolution mean of the angle
    resampled envelope before its FFT. That takes every line at a whole
    shaft order out of the envelope order spectrum (shaft content, and a
    mains harmonic that happens to be one), with its window leakage, and
    nothing farther than about one spectrum step. It needs the exact speed
    of the pulses and loses a fault line that lies within about one step of
    a whole order. Default "keep" is package R. Evidence and limits:
    docs/research/bearing-detection-improvements.md."""
    if whole_orders not in ("keep", "remove"):
        raise ValueError('whole_orders is "keep" or "remove"')
    x, p = np.asarray(samples, float), np.asarray(pulses, float)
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
    except ValueError as exc:
        q["reason"] = str(exc)
        return result

    # Filter in time before sampling 128 points/rev. Remove the carrier first.
    low = signal.butter(8, cutoff, fs=FS, output="sos")
    band = signal.butter(4, list(band), btype="bandpass", fs=FS, output="sos")
    env = abs(signal.hilbert(signal.sosfiltfilt(band, x)))
    indices = FS*np.interp(start + np.arange(rev*points_per_rev)/points_per_rev, turns, p)
    window = np.hanning(len(indices))

    def fft(data, remove=False):
        if not remove:
            return spectrum(signal.sosfiltfilt(low, data), indices, upper*rev+1, window)
        y = np.interp(indices, np.arange(len(data)), signal.sosfiltfilt(low, data))
        y = (y.reshape(rev, points_per_rev) - y.reshape(rev, points_per_rev).mean(axis=0)).ravel()
        a = np.abs(np.fft.rfft((y - y.mean())*window))[:upper*rev+1] * (2/window.sum())
        a[0] = 0
        return a

    raw, envelope = fft(x), fft(env, whole_orders == "remove")
    rate = float(turns[-1]/(p[-1]-p[0]))
    result.update(speed_rpm=60*rate, spectrum=dict(step=1/rev, raw_g=raw.tolist(),
                                                   envelope_g=envelope.tolist()))
    q.update(state="degraded" if repaired else "ok", repaired=repaired)
    scored = indicators(envelope, rev, {key: c["order"] for key, c in components.items()},
                        repaired)
    for key, c in components.items():
        c.update(hz=c["order"]*rate, **scored[key])
    return result


def indicators(envelope, rev, nominal, repaired=0, owners_out=None):
    """Score, confidence and suspect per component from the envelope order
    spectrum alone, as contract.md describes it.

    envelope[i] is the line at order i/rev. nominal is {component: order} in
    the key order of orders(). repaired > 0 marks a degraded cycle. A dict
    passed as owners_out receives the owner table, for tests.
    """
    envelope = np.asarray(envelope, float)
    axis = np.arange(len(envelope))/rev
    found = {key: dict(order=order, **contrast(envelope, axis, rev, order))
             for key, order in nominal.items()}
    # Carriers of the sideband rule: the line at 1x and its harmonics.
    for key, c in found.items():
        c["carriers"] = [(c["at"], c["peak"])] + [
            (h["at"], h["peak"]) for h in (contrast(envelope, axis, rev, m*c["order"])
                                           for m in range(2, HARMONICS.get(key, 0)+1))]
    # A rolling element defect hits both races in one spin: score the larger
    # of the lines at one and two times the spin order.
    ball = found["BSF"]
    twice = contrast(envelope, axis, rev, 2*ball["order"])
    if twice["score_db"] > ball["score_db"]:
        ball.update(twice)
    owners = explain(envelope, axis, rev, found)
    if owners_out is not None:
        owners_out.update(owners)
    # The pattern is evidence for the component at the top of the chain of
    # owners, not for its members. Members keep their own score. A comb at
    # whole shaft orders is no component: its members only lose the suspect.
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
        scored[key] = dict(score_db=round(score, 3), confidence=round(strength, 3),
                           suspect=bool(mine and score >= SUSPECT_DB))
    return scored
