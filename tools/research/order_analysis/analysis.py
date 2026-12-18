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


def explain(envelope, axis, rev, found):
    """Name components whose line belongs to the pattern of another one.

    Returns {component: owner}. Three patterns, tried in this order:

    comb       An impact train at order f has lines at every multiple of f.
               A component at a whole multiple k >= 2 of the measured spacing
               belongs to that comb when the comb has its own first three
               lines and lines one spacing below and above the component, all
               at least COMB_RATIO of the component's line. BPFO is always
               balls * FTF.
    sideband   A load zone modulates an inner race fault at the shaft order
               and a rolling element fault at the cage order. A component on
               such a sideband belongs to the carrier when the carrier and
               the mirrored sideband are at least COMB_RATIO of its line. The carrier's
               component then takes the score, also when its own line is
               below the suspect threshold.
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

    cage, cage_lines = combs["FTF"]
    heads = [("BPFI", 1., [(found["BPFI"]["at"], found["BPFI"]["peak"])]),
             ("BSF", cage, found["BSF"]["carriers"])]
    for key, c in suspects.items():
        for head, step, carriers in heads:
            if (key in owners or key == head or head in owners
                    or found[head]["score_db"] < EVIDENCE_DB):
                continue
            for at, peak in carriers:
                for n in (-4, -3, -2, -1, 1, 2, 3, 4):
                    if (peak >= COMB_RATIO*c["peak"] and abs(c["at"]-(at+n*step)) <= 2/rev
                            and line(envelope, axis, at-n*step, 2/rev)[0] >= COMB_RATIO*c["peak"]):
                        owners[key] = head

    ball = found["BSF"]
    if ("FTF" in suspects and ball["score_db"] >= EVIDENCE_DB and "BSF" not in owners
            and "FTF" not in owners):
        sidebands = any(min(line(envelope, axis, at-cage, 2/rev)[0],
                            line(envelope, axis, at+cage, 2/rev)[0]) >= COMB_RATIO/2*peak
                        for at, peak in ball["carriers"] if peak >= COMB_RATIO*ball["peak"])
        if sidebands and min(cage_lines[1:]) < COMPLETE_RATIO*cage_lines[0]:
            owners["FTF"] = "BSF"
    return owners


def analyse(samples, pulses, ppr, geometry=GEOMETRY, cycle_number=1, config_id=1,
            points_per_rev=128, load_zone_deg=None):
    """Return one bearing/1 result. points_per_rev of 64 or more keeps aliases
    of the 32-order low-pass out of the 12 scored orders. load_zone_deg is
    [start, end] in housing degrees from the installation and is passed on
    for display. start > end wraps through 0."""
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
    band = signal.butter(4, [2000, 4000], btype="bandpass", fs=FS, output="sos")
    env = abs(signal.hilbert(signal.sosfiltfilt(band, x)))
    indices = FS*np.interp(start + np.arange(rev*points_per_rev)/points_per_rev, turns, p)
    window = np.hanning(len(indices))

    def fft(data):
        return spectrum(signal.sosfiltfilt(low, data), indices, upper*rev+1, window)

    raw, envelope = fft(x), fft(env)
    rate = float(turns[-1]/(p[-1]-p[0]))
    result.update(speed_rpm=60*rate, spectrum=dict(step=1/rev, raw_g=raw.tolist(),
                                                   envelope_g=envelope.tolist()))
    q.update(state="degraded" if repaired else "ok", repaired=repaired)
    scored = indicators(envelope, rev, {key: c["order"] for key, c in components.items()},
                        repaired)
    for key, c in components.items():
        c.update(hz=c["order"]*rate, **scored[key])
    return result


def indicators(envelope, rev, nominal, repaired=0):
    """Score, confidence and suspect per component from the envelope order
    spectrum alone, as contract.md describes it.

    envelope[i] is the line at order i/rev. nominal is {component: order} in
    the key order of orders(). repaired > 0 marks a degraded cycle.
    """
    envelope = np.asarray(envelope, float)
    axis = np.arange(len(envelope))/rev
    found = {key: dict(order=order, **contrast(envelope, axis, rev, order))
             for key, order in nominal.items()}
    # A rolling element defect hits both races in one spin: score the larger
    # of the lines at one and two times the spin order.
    ball = found["BSF"]
    twice = contrast(envelope, axis, rev, 2*ball["order"])
    ball["carriers"] = [(ball["at"], ball["peak"]), (twice["at"], twice["peak"])]
    if twice["score_db"] > ball["score_db"]:
        ball.update(twice)
    owners = explain(envelope, axis, rev, found)
    # The pattern is evidence for the component at the top of the chain of
    # owners, not for its members. Members keep their own score.
    final = {key: c["score_db"] for key, c in found.items()}
    for member in owners:
        top = member
        while top in owners:
            top = owners[top]
        final[top] = max(final[top], found[member]["score_db"])
    scored = {}
    for key, score in final.items():
        mine = key not in owners
        strength = min(1., max(0., (score-EVIDENCE_DB)/16)) * (.75 if repaired else 1) * mine
        scored[key] = dict(score_db=round(score, 3), confidence=round(strength, 3),
                           suspect=bool(mine and score >= SUSPECT_DB))
    return scored
