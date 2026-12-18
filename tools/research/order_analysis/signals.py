"""Synthetic accelerometer and encoder with a common, linearly ramping shaft."""

import numpy as np
from scipy import signal


FS = 10_000


def _shaft(seconds, rpm0, rpm1):
    start = rpm0 / 60
    ramp = (rpm1 - rpm0) / (60 * seconds)
    revolutions = (rpm0 + rpm1) * seconds / 120

    def time_of(turns):
        # Invert turns(t) = start*t + ramp*t²/2 without subtracting close roots.
        return 2 * turns / (start + np.sqrt(start**2 + 2 * ramp * turns))

    return start, ramp, revolutions, time_of


def impacts(order, seconds, rpm0, rpm1, *, slip=0.0, amplitude=1.0, hits=(1.0,),
            zone=None, modulation=None, slip_sigma=0.0, slip_walk=True, band_limited=False,
            seed=0):
    """Return only the impact train of one fault, in g at 10 kHz.

    order       impacts per shaft turn before slip
    hits        relative strength of successive impacts, repeated. (1, 0.5)
                at twice the ball spin order models a ball defect that hits
                the outer and the inner race in turn.
    zone        (order, width_deg): load zone. The strength follows a raised
                cosine clipped to this width, once per turn of the given
                order: 1 for an inner race fault, the cage order for a ball.
                A width of 360 gives the smooth modulation (1 + cos) / 2.
    modulation  (order, depth): the strength follows 1 - depth/2 +
                depth/2 * cos, once per turn of the given order. Depth 1
                equals a zone of 360 degrees.
    slip_sigma  random part of each impact interval as a fraction of it,
                accumulated (slip_walk) or independent per impact.
    band_limited  sample the ringdowns at eight times the rate and decimate
                with a low-pass, as a sensor with an anti-aliasing filter
                does. The default samples the abrupt onset directly, which
                adds beat lines at a constant impact rate.
    """
    values = [seconds, rpm0, rpm1, order, slip, amplitude, slip_sigma, *hits]
    if not np.isfinite(values).all() or min(rpm0, rpm1) <= 0 or seconds < 1 / FS:
        raise ValueError("Simulation parameters must be finite, with positive rpm and duration")
    if slip <= -1 or amplitude < 0 or slip_sigma < 0 or not len(hits) or min(hits) < 0:
        raise ValueError("Invalid slip, hit pattern or impact amplitude")
    if zone is not None and not (zone[0] > 0 and 0 < zone[1] <= 360):
        raise ValueError("Load zone needs a positive order and a width up to 360 degrees")
    if modulation is not None and not (modulation[0] > 0 and 0 <= modulation[1] <= 1):
        raise ValueError("Modulation needs a positive order and a depth up to 1")
    _, _, revolutions, time_of = _shaft(seconds, rpm0, rpm1)
    rate = order * (1 + slip)
    if not np.isfinite(rate) or not 0 < rate * max(rpm0, rpm1) / 60 < FS / 2:
        raise ValueError("Impact frequency must be positive and below Nyquist")

    count = int(np.floor(revolutions * rate + 1e-10)) + 1
    turns = np.arange(count) / rate
    if slip_sigma:
        rng = np.random.default_rng([seed, 1])
        noise = rng.normal(0, slip_sigma, count)
        if slip_walk:
            turns = np.r_[0, np.cumsum((1 + noise[1:]) / rate)]
        else:
            turns = np.sort(np.clip(turns + noise / rate, 0, None))
        turns = turns[turns <= revolutions]
    strength = amplitude * np.resize(np.asarray(hits, float), len(turns))
    if zone is not None:
        edge = np.cos(np.radians(zone[1] / 2))
        strength = strength * np.clip((np.cos(2 * np.pi * zone[0] * turns) - edge) / (1 - edge), 0, None)

    if modulation is not None:
        order_m, depth = modulation
        strength = strength * (1 - depth/2 + depth/2*np.cos(2*np.pi*order_m*turns))

    # Sample each continuous ringdown at its true fractional onset phase.
    # Truncate after ten time constants. Overlapping responses add.
    over = 8 if band_limited else 1
    fs = FS * over
    y = np.zeros(round(seconds * FS) * over)
    onset = time_of(turns)[:, None] * fs
    indices = np.ceil(onset - 1e-9).astype(int) + np.arange(70 * over)
    delay = (indices - onset) / fs
    response = strength[:, None] * np.exp(-delay / 0.0007) * np.cos(2 * np.pi * 3000 * delay)
    valid = indices < len(y)
    np.add.at(y, indices[valid], response[valid])
    return signal.resample_poly(y, 1, over) if band_limited else y


def simulate(order, seconds, rpm0, rpm1, ppr, seed, *, slip=0.0, jitter_us=0.0,
             missing=0.0, background=None, amplitude=1.0, shaft_g=0.02, pulse_offset=0.0,
             **fault):
    """Return one 10 kHz axis in g and encoder edge times in seconds.

    pulse_offset in [0, 1) moves the first edge away from t = 0 by that part
    of a pulse spacing. Further keywords go to impacts().
    """
    if not np.isfinite([seconds, rpm0, rpm1, ppr, slip, jitter_us, missing, amplitude]).all():
        raise ValueError("Simulation parameters must be finite")
    if min(rpm0, rpm1, ppr) <= 0 or int(ppr) != ppr or seconds < 1 / FS:
        raise ValueError("Use positive rpm, integer pulses/turn and at least one sample")
    if not 0 <= missing <= 1 or slip <= -1 or jitter_us < 0 or amplitude < 0 \
            or not 0 <= shaft_g < np.inf or not 0 <= pulse_offset < 1:
        raise ValueError("Invalid loss probability, slip, jitter, offset or impact amplitude")

    start, ramp, revolutions, time_of = _shaft(seconds, rpm0, rpm1)
    rng = np.random.default_rng(seed)
    t = np.arange(round(seconds * FS)) / FS
    y = shaft_g * np.sin(2 * np.pi * (start * t + ramp * t**2 / 2))
    y += rng.normal(0, 0.01, len(t))
    if background is not None:
        source = np.asarray(background, dtype=float)
        if source.ndim != 1 or len(source) < len(t):
            raise ValueError("Need one contiguous 10 kHz axis at least as long as the simulation")
        first = rng.integers(len(source) - len(t) + 1)
        segment = source[first:first + len(t)]
        if not np.isfinite(segment).all():
            raise ValueError("Background contains nonfinite samples")
        y += segment - segment.mean()

    if order is not None:
        y += impacts(order, seconds, rpm0, rpm1, slip=slip, amplitude=amplitude, seed=seed, **fault)

    count = int(np.floor(revolutions * ppr - pulse_offset + 1e-10)) + 1
    edges = time_of((np.arange(count) + pulse_offset) / ppr)
    if jitter_us:
        edges += rng.normal(0, jitter_us * 1e-6, len(edges))
    edges = np.clip(edges, 0, seconds)
    if np.any(np.diff(edges) <= 0):
        raise ValueError("Jitter causes encoder edges to cross")
    if missing:
        edges = edges[rng.random(len(edges)) >= missing]
    return y, edges
