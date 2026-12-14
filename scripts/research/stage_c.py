"""Baseline v2 stage C prototype: a fixed health reference and a slow trend detector.

Runs beside the stage A band on the per-window channel values (X/Y/Z x RMS, peak, kurtosis,
one window per second) of a recording or a synthetic series. It never triggers raw data. Its
only output is drift notices: time, channel, direction, which statistic fired and the size of
the change against the reference.

Reference. At the end of the first learning (window `learn_s`), the reference takes
`events.band_stats` of the learned set, so center, spread, lo and hi are exactly the numbers of
stage A's first band. From them it derives, once, per channel:

    scale = max(spread, scale_rel * center)        float32
    inv   = 1 / scale                              float32
    z_q   = clamp(rint((x - center) * inv * 256), -clip_q, clip_q)   int32, Q8 fixed point
    bias  = trunc(sum(z_q over the learned set) / n)                  int32

`scale_rel` turns the deviation into steps of a few percent of the reference level where the
spread is tiny (RMS: about 0.7 %). Without it the slow drift of the noise floor seen in the 24 h
quiet test (+12 % in Y RMS) is 17 spreads and would raise notices. `bias` removes the mean of
the clipped deviation of skewed features (peak) so that a healthy series has zero mean.

Trend detectors, per channel and per window, all in int32:

    u     = z_q - bias
    E    += u - (E >> shift)          EWMA with weight 2^-shift; e = E >> shift
    S_hi  = clamp(S_hi + u - k_q, 0, 2 h_q)     one-sided CUSUM up
    S_lo  = clamp(S_lo - u - k_q, 0, 2 h_q)     one-sided CUSUM down

A rise notice starts when e >= limit_q or S_hi >= h_q; it ends when S_hi is back at 0 and
e < limit_q / 2. Falls mirror this. The allowance k equals the EWMA limit by default, so the
CUSUM only collects the part of the deviation beyond the actionable size: it reacts to a step
within h / (step - k) windows and ignores small slow changes such as the noise floor drift.
Clipping at 2 x limit bounds what one window can add, so a knock every few seconds (stage A's
job) cannot build up a drift notice on its own.

Why the firmware can reproduce this bit-exactly. The reference uses `band_stats`, which already
matches the firmware band task (float32 values, double interpolation weights). The per-window
float work is one IEEE float32 subtraction followed by one multiplication by a stored float32,
then a multiplication by 256 (exact) and round-to-nearest-even (`lrintf` in the default
rounding mode). No multiply-add can fuse there, because the subtraction comes first; the
firmware must not be built with -ffast-math. Everything after that is int32 addition,
comparison and arithmetic right shift (defined in C++20 and later), which every compiler
evaluates identically. The magnitude in a notice is a float32 product computed only for the
report and does not feed back into the state.

Run as python -m scripts.research.stage_c --help from the repository root.
"""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts import events  # noqa: E402

F32 = np.float32
I32 = np.int32
CHANNELS = events.CHANNELS
FEATURES = events.FEATURES
Q = 256  # Q8 fixed point for normalised deviations
CHANNEL_NAMES = tuple(f"{axis}_{feature}" for axis in events.AXES for feature in FEATURES)
CPU_HZ = 240e6
CYCLES_PER_CHANNEL = 40  # estimate for the per-window update, see cost()


@dataclass(frozen=True)
class Params:
    learn_s: int = 3600  # reference frozen after this many windows (stage A learning time)
    quantile: float = 0.99  # for lo and hi of the reference, as stage A
    scale_rel: tuple = (0.05, 0.05, 0.05)  # per feature: rms, peak, kurtosis
    limit: float = 4.0  # EWMA limit in scale units (4 x 5 % = 20 % for RMS)
    clip: float = 8.0  # per-window deviation clip in scale units
    shift: int = 8  # EWMA weight 2^-shift: half-life ln 2 x 2^shift windows (177 s)
    allowance: float | None = None  # CUSUM k in scale units; None: equal to limit
    h: float = 120.0  # CUSUM decision interval in scale units x windows
    falls: bool = True  # also report falling levels

    def quantised(self):
        k = self.limit if self.allowance is None else self.allowance
        return {"limit_q": int(round(self.limit * Q)), "clip_q": int(round(self.clip * Q)),
                "k_q": int(round(k * Q)), "h_q": int(round(self.h * Q))}


@dataclass
class Reference:
    center: np.ndarray  # float32 per channel
    spread: np.ndarray
    lo: np.ndarray
    hi: np.ndarray
    scale: np.ndarray
    inv: np.ndarray
    bias: np.ndarray  # int32, Q8
    taken_at: int  # window number
    count: int  # learned windows


@dataclass
class Notice:
    window: int  # window number at which the notice starts
    channel: int
    direction: int  # +1 rise, -1 fall
    detector: str  # "ewma", "cusum" or "ewma+cusum"
    ewma: float  # EWMA in scale units at the notice
    change: float  # estimated relative change of the reference center (saturates at clip)
    end: int | None = None

    def as_dict(self):
        return {"window": self.window, "channel": CHANNEL_NAMES[self.channel],
                "direction": "rise" if self.direction > 0 else "fall", "detector": self.detector,
                "ewma": round(self.ewma, 3), "change_pct": round(100 * self.change, 1),
                "end": self.end}


def cdiv(total, count):
    """Integer division truncating toward zero, as C does."""
    quotient = abs(int(total)) // int(count)
    return quotient if total >= 0 else -quotient


def freeze(learned, params, taken_at=None):
    """Reference from the learned set: windows x channels float32, every row finite."""
    learned = np.asarray(learned, F32)
    stats = [events.band_stats(learned[:, c], params.quantile) for c in range(CHANNELS)]
    center, spread, lo, hi = (np.array([s[i] for s in stats], F32) for i in range(4))
    rel = np.tile(np.asarray(params.scale_rel, F32), len(events.AXES))
    scale = np.maximum(spread, (rel * center).astype(F32)).astype(F32)
    scale = np.where(scale > 0, scale, F32(1e-9)).astype(F32)
    inv = (F32(1) / scale).astype(F32)
    clip_q = params.quantised()["clip_q"]
    z = quantise(learned, center, inv, clip_q)
    bias = np.array([cdiv(int(z[:, c].astype(np.int64).sum()), len(z)) for c in range(CHANNELS)],
                    I32)
    return Reference(center, spread, lo, hi, scale, inv, bias,
                     len(learned) if taken_at is None else taken_at, len(learned))


def quantise(values, center, inv, clip_q):
    """Q8 normalised deviation: float32 subtract, float32 multiply, exact x256, rint, clamp."""
    values = np.asarray(values, F32)
    finite = np.isfinite(values)
    deviation = (np.where(finite, values, center) - center).astype(F32)
    z = (deviation * inv).astype(F32) * F32(Q)
    z = np.clip(z, -clip_q, clip_q)  # clamp before the conversion: no int overflow
    return np.rint(z).astype(I32)


class Detector:
    """Trend state of all channels. step() takes one window; NaN values leave the state alone.

    The state is kept in Python ints. Every value stays far inside int32 (|E| <= clip_q <<
    shift, CUSUMs <= 2 h_q), and Python's >> on negative ints is the arithmetic shift, so the
    numbers equal the int32 firmware state."""

    def __init__(self, params, reference):
        self.params = params
        self.reference = reference
        self.q = params.quantised()
        self.accumulator = [0] * CHANNELS  # E = e << shift
        self.up = [0] * CHANNELS
        self.down = [0] * CHANNELS
        self.up_n = [0] * CHANNELS  # windows since the CUSUM left zero
        self.down_n = [0] * CHANNELS
        self.active = [None] * CHANNELS  # current Notice per channel or None
        self.notices = []
        self.bias = [int(b) for b in reference.bias]

    def ewma_q(self):
        return [a >> self.params.shift for a in self.accumulator]

    def step(self, values, number):
        ref = self.reference
        values = np.asarray(values, F32)
        z = quantise(values[None, :], ref.center, ref.inv, self.q["clip_q"])[0]
        return self.update([int(x) for x in z], np.isfinite(values).tolist(), number)

    def update(self, z, finite, number):
        """One window of Q8 deviations (ints) and their finiteness."""
        p, q = self.params, self.q
        shift, k, cap, limit, h = p.shift, q["k_q"], 2 * q["h_q"], q["limit_q"], q["h_q"]
        started = []
        for c in range(CHANNELS):
            if finite[c]:
                u = z[c] - self.bias[c]
                self.accumulator[c] += u - (self.accumulator[c] >> shift)
                self.up[c] = min(max(self.up[c] + u - k, 0), cap)
                self.down[c] = min(max(self.down[c] - u - k, 0), cap)
                self.up_n[c] = self.up_n[c] + 1 if self.up[c] else 0
                self.down_n[c] = self.down_n[c] + 1 if self.down[c] else 0
            e = self.accumulator[c] >> shift
            notice = self.active[c]
            if notice is not None:
                cusum = self.up[c] if notice.direction > 0 else self.down[c]
                if cusum == 0 and e * notice.direction < limit // 2:
                    notice.end = number
                    self.active[c] = None
                continue
            for direction, cusum in ((1, self.up[c]), (-1, self.down[c])):
                if direction < 0 and not p.falls:
                    continue
                by_ewma = e * direction >= limit
                by_cusum = cusum >= h
                if by_ewma or by_cusum:
                    notice = self._notice(number, c, direction, e, by_ewma, by_cusum)
                    started.append(notice)
                    break
        return started

    def _notice(self, number, c, direction, e, by_ewma, by_cusum):
        """The size is the EWMA, or for a CUSUM notice the CUSUM estimate of the shift,
        k + S / n (n windows since S left zero), whichever is larger. Both saturate at clip."""
        ref = self.reference
        ewma = e / Q
        size = abs(e)
        if by_cusum:
            s, n = (self.up[c], self.up_n[c]) if direction > 0 else (self.down[c], self.down_n[c])
            size = max(size, self.q["k_q"] + s // max(n, 1))
        level = direction * size / Q
        change = (float(F32(F32(level) * ref.scale[c]) / ref.center[c]) if ref.center[c]
                  else float("nan"))
        detector = "+".join(n for n, hit in (("ewma", by_ewma), ("cusum", by_cusum)) if hit)
        notice = Notice(number, c, direction, detector, ewma, change)
        self.active[c] = notice
        self.notices.append(notice)
        return notice


def run_stage_c(values, params=Params(), trace=False):
    """Reference from the first learn_s finite windows, then the detector on the rest.

    Returns (reference, notices, traces). traces holds the EWMA and both CUSUMs in scale units
    per window when trace is set."""
    values = np.asarray(values, F32)
    finite = np.isfinite(values)
    finite_rows = np.flatnonzero(finite.all(axis=1))
    learn = max(params.learn_s, events.MIN_LEARNED)
    if len(finite_rows) < learn:
        raise ValueError(f"Need {learn} finite windows to freeze the reference")
    end = int(finite_rows[learn - 1]) + 1
    reference = freeze(values[finite_rows[:learn]], params, taken_at=end)
    detector = Detector(params, reference)
    z = quantise(values[end:], reference.center, reference.inv,
                 detector.q["clip_q"]).tolist()
    ok = finite[end:].tolist()
    shape = (len(values), CHANNELS)
    traces = {name: np.full(shape, np.nan) for name in ("ewma", "up", "down")} if trace else None
    for j, i in enumerate(range(end, len(values))):
        detector.update(z[j], ok[j], i)
        if trace:
            traces["ewma"][i] = detector.ewma_q()
            traces["up"][i] = detector.up
            traces["down"][i] = detector.down
    if trace:
        for name in traces:
            traces[name] /= Q
    return reference, detector.notices, traces


# ---- Stage A beside it ----------------------------------------------------------------------

def stage_a_settings(learn_s=3600, horizon_s=3600, floors=True):
    """Stage A defaults of the v2 band: k 3, q 0.99, continuous, drop triggers on. Without
    floors, the band alone decides (the default RMS floor of 0.1 m/s^2 is twice the quiet RMS
    of the bench recordings, so it hides any quiet-trace change below +100 %)."""
    floor = events.Settings().floor if floors else (0.0, 0.0, 0.0)
    return events.Settings(k=3.0, learn_s=learn_s, horizon_s=horizon_s, fixed=False,
                           floor=floor)


@dataclass
class StageAResult:
    starts: list  # (window, channel, drop)
    center: np.ndarray  # stage A center per window and channel (NaN before the first band)
    ready_at: int | None


def run_stage_a(values, settings=None):
    """Window-level replay of the stage A band and event hold, as events.replay runs it without
    the 100 ms fast path (monitoring recordings carry no raw data either)."""
    settings = settings or stage_a_settings()
    values = np.asarray(values, F32)
    band = events.Band(settings)
    starts, ready_at = [], None
    center = np.full(values.shape, np.nan, F32)
    active = None
    quiet = 0
    for number, row in enumerate(values):
        band.begin_window(number, active is not None)
        band.judge(row, None)
        center[number] = band.center
        if ready_at is None and band.ready():
            ready_at = number
        if active is not None:
            quiet = quiet + 1 if band.quiet(row) else 0
            if quiet >= settings.post_s or number + 1 - active >= settings.max_s:
                active = None
            continue
        channel, drop = band.strongest(row) if band.ready() else (None, False)
        if channel is not None:
            starts.append((number, channel, drop))
            active, quiet = number, 0
        else:
            band.learn_window(row, number)
    return StageAResult(starts, center, ready_at)


# ---- Synthetic series -------------------------------------------------------------------------

LEVEL = np.array([1, 1, 0] * 3, F32)  # RMS and peak scale with the machine, kurtosis does not


def tile(base, length, rng, chunk=600):
    """Block bootstrap of a quiet base (as compact_learned_set.tile): random 10 min chunks."""
    base = np.asarray(base, F32)
    parts, total = [], 0
    while total < length:
        start = int(rng.integers(0, len(base) - chunk))
        parts.append(base[start:start + chunk])
        total += chunk
    return np.concatenate(parts)[:length].astype(F32)


def inject_linear(values, onset, per_day=1.0):
    """RMS and peak of all axes grow linearly: x (1 + per_day x t / 24 h) after the onset."""
    t = np.maximum(np.arange(len(values)) - onset, 0)
    factor = 1 + per_day * t / 86400
    return (values * (1 + (factor[:, None] - 1) * LEVEL)).astype(F32), factor - 1


def inject_step(values, onset, size=0.3):
    factor = np.where(np.arange(len(values)) >= onset, 1 + size, 1.0)
    return (values * (1 + (factor[:, None] - 1) * LEVEL)).astype(F32), factor - 1


def inject_resonance(values, onset, axis=1, rms_gain=2.0, after_s=12 * 3600, doubling_s=7200):
    """A sine (resonance) grows exponentially in one axis until its RMS is rms_gain x the
    quiet RMS after `after_s`. Gaussian noise of variance s2 plus a sine of variance v gives
    RMS sqrt(s2 + v), kurtosis (3 s2^2 + 6 s2 v + 1.5 v^2) / (s2 + v)^2 and, approximately,
    peak sqrt(peak^2 + 2 v)."""
    out = np.array(values, F32, copy=True)
    t = np.maximum(np.arange(len(values)) - onset, 0)
    growth = (2.0 ** (t / doubling_s) - 1) / (2.0 ** (after_s / doubling_s) - 1)
    growth[np.arange(len(values)) < onset] = 0
    c = axis * len(FEATURES)
    s2 = values[:, c].astype(np.float64) ** 2
    v = (rms_gain ** 2 - 1) * np.median(s2[:onset]) * growth
    kurt = values[:, c + 2].astype(np.float64)
    out[:, c] = np.sqrt(s2 + v)
    out[:, c + 1] = np.sqrt(values[:, c + 1].astype(np.float64) ** 2 + 2 * v)
    out[:, c + 2] = (kurt * s2 ** 2 + 6 * s2 * v + 1.5 * v ** 2) / (s2 + v) ** 2
    return out.astype(F32), np.sqrt(1 + v / np.median(s2[:onset])) - 1


def inject_knocks(values, onset, impacts, every=3, duration_s=1800, rng=None):
    """Replace every `every`-th window for `duration_s` with a real tap window."""
    rng = rng or np.random.default_rng(0)
    out = np.array(values, F32, copy=True)
    windows = np.arange(onset, min(onset + duration_s, len(values)), every)
    out[windows] = impacts[rng.integers(0, len(impacts), len(windows))]
    return out


# ---- Costs ---------------------------------------------------------------------------------

def cost(channels=CHANNELS):
    """Memory and CPU estimate for the ESP32-S3 (calculated, not measured).

    Per channel RAM: reference center, spread, lo, hi, scale, inv (6 x float32), bias (int32),
    EWMA accumulator, two CUSUMs and their run lengths (5 x int32), notice state (start window
    uint32, flags uint8, padded): 52 bytes. NVS: the reference fields without inv (it is recomputed): 24 bytes
    per channel plus a header (version, taken-at time, learned count, parameters, CRC).
    CPU per window and channel: one float subtract, one multiply, scale, lrintf, clamp, about
    ten integer operations and two comparisons, about 40 cycles with the FPU (estimate)."""
    ram = 52 * channels
    nvs = 24 * channels + 32
    cycles = CYCLES_PER_CHANNEL * channels
    return {"ram_bytes": ram, "ram_bytes_per_channel": 52, "nvs_bytes": nvs,
            "cycles_per_window": cycles, "us_per_window_at_240MHz": cycles / CPU_HZ * 1e6,
            "cpu_share_at_1Hz": cycles / CPU_HZ,
            "freeze_ops": "one pass over the learned set for the bias, plus the band_stats "
                          "stage A already computes at the end of learning"}


# ---- Experiments ---------------------------------------------------------------------------

def quiet_replay(values, params, settings=None, name="", stage_a=True):
    """False drift notices on a healthy recording, and the margins to the limits."""
    reference, notices, traces = run_stage_c(values, params, trace=True)
    start = reference.taken_at
    hours = (len(values) - start) / 3600
    a_starts = []
    if stage_a:
        a = run_stage_a(values, settings or stage_a_settings(params.learn_s))
        a_starts = [s for s in a.starts if s[0] >= start]
    q = params.quantised()
    tail = slice(start, None)
    ewma_max = np.nanmax(np.abs(traces["ewma"][tail]), axis=0)
    cusum_max = np.nanmax(np.maximum(traces["up"][tail], traces["down"][tail]), axis=0)
    return {
        "name": name, "windows": len(values), "learn_s": params.learn_s,
        "exposure_h": round(hours, 2),
        "stage_c_notices": len(notices), "stage_c_per_hour": round(len(notices) / hours, 3),
        "stage_a_events": len(a_starts), "stage_a_per_hour": round(len(a_starts) / hours, 3),
        "max_ewma_of_limit": round(float(ewma_max.max()) / params.limit, 3),
        "max_ewma_channel": CHANNEL_NAMES[int(ewma_max.argmax())],
        "max_cusum_of_h": round(float(cusum_max.max()) / (q["h_q"] / Q), 3),
        "max_cusum_channel": CHANNEL_NAMES[int(cusum_max.argmax())],
        "notices": [n.as_dict() for n in notices[:10]],
    }


def drift_replay(values, injected, change, onset, params, name="", channels=None):
    """Delay of stage A alone (with and without its floors) and of stage C for one drift."""
    reference, notices, _ = run_stage_c(injected, params)
    if onset < reference.taken_at:
        raise ValueError("The drift must start after the reference is frozen")
    channels = range(CHANNELS) if channels is None else channels
    watched = list(channels)
    hours = (len(injected) - onset) / 3600
    ref_center = reference.center[watched]

    def at(delay):
        return None if delay is None else round(100 * float(change[onset + delay - 1]), 1)

    row = {"name": name, "after_onset_h": round(hours, 2)}
    c_after = [n for n in notices if n.window >= onset and n.channel in channels]
    first_c = c_after[0].window - onset + 1 if c_after else None
    row.update({
        "stage_c_first_notice_s": first_c, "stage_c_change_at_notice_pct": at(first_c),
        "stage_c_detector": c_after[0].detector if c_after else None,
        "stage_c_channel": CHANNEL_NAMES[c_after[0].channel] if c_after else None,
        "stage_c_reported_change_pct": round(100 * c_after[0].change, 1) if c_after else None,
        "stage_c_notices": len(c_after),
        "stage_c_other_channels": len([n for n in notices if n.window >= onset
                                       and n.channel not in channels]),
    })
    for label, floors in (("stage_a", True), ("stage_a_nofloor", False)):
        a = run_stage_a(injected, stage_a_settings(params.learn_s, floors=floors))
        a_after = [s for s in a.starts if s[0] >= onset and s[1] in channels]
        first_a = a_after[0][0] - onset + 1 if a_after else None
        gain = (a.center[-1, watched] - a.center[onset - 1, watched]) / ref_center
        absorbed = float(np.nanmax(gain) / max(change[-1], 1e-9))
        row.update({
            f"{label}_first_event_s": first_a, f"{label}_change_at_event_pct": at(first_a),
            f"{label}_events_per_hour": round(len(a_after) / hours, 2),
            f"{label}_center_absorbed": round(absorbed, 3),
            f"{label}_plus_c_first_s": min([d for d in (first_a, first_c) if d is not None],
                                           default=None),
        })
        if floors:
            # Health ratio of the design (section 6): stage A center / reference center >= 2.0.
            warn = np.flatnonzero((a.center[onset:, watched] / ref_center >= 2.0).any(axis=1))
            row["health_ratio_warn_s"] = int(warn[0]) + 1 if len(warn) else None
    return row


def load_values(path):
    if str(path).endswith(".npy"):
        return np.load(path).astype(F32)
    from scripts.research.compact_learned_set import recording_values
    return recording_values(path)


def experiments(folder, quiet24=None, seed=1, params=Params(), short_learn=600):
    folder = Path(folder)
    quiet70 = load_values(folder / "v2a-quiet-70min.xyz")
    quiet120 = load_values(folder / "prov-quiet-default-120min.xyz")
    tap = load_values(folder / "stage3-tap-20261204.xyz")
    median = np.median(tap, axis=0)
    impacts = tap[(tap[:, 1::3] > 3 * median[1::3]).any(axis=1)]
    rng = np.random.default_rng(seed)
    report = {"params": {**params.__dict__, **params.quantised()}, "cost": cost(), "quiet": [],
              "drift": []}

    short = Params(**{**params.__dict__, "learn_s": short_learn})
    report["quiet"].append(quiet_replay(quiet70, short, name="v2a-quiet-70min"))
    report["quiet"].append(quiet_replay(quiet120, short, name="prov-quiet-default-120min"))
    report["quiet"].append(quiet_replay(quiet120, params, name="prov-quiet-default-120min"))
    carriers = [("tiled quiet 70+120 min, 25 h", tile(np.concatenate([quiet70, quiet120]),
                                                      25 * 3600, rng))]
    if quiet24 is not None:
        real = load_values(quiet24)
        report["quiet"].append(quiet_replay(real, params, name=Path(quiet24).stem))
        carriers.insert(0, (Path(quiet24).stem, real))
    report["quiet"].append(quiet_replay(carriers[-1][1], params, name=carriers[-1][0]))

    onset = params.learn_s + 600
    for carrier_name, carrier in carriers:
        knocks = inject_knocks(carrier, onset, impacts, rng=rng)
        report["quiet"].append(quiet_replay(knocks, params,
                                            name=f"{carrier_name} + knock every 3 s for 30 min"))
        cases = [("linear 2x / 24 h", *inject_linear(carrier, onset), None),
                 ("step +30 %", *inject_step(carrier, onset), None),
                 ("resonance in Y, RMS 2x after 12 h", *inject_resonance(carrier, onset), (3, 4, 5))]
        for case, injected, change, channels in cases:
            report["drift"].append(drift_replay(carrier, injected, change, onset, params,
                                                name=f"{case} on {carrier_name}",
                                                channels=channels))
    report["impact_windows"] = len(impacts)
    return report


def sweep(values, onset_values, learn_s=3600):
    """Quiet margins and step/linear delays over a small grid of limits and EWMA shifts."""
    rows = []
    carrier, cases = onset_values
    for limit in (3.0, 4.0, 6.0):
        for shift in (6, 8, 10):
            for h in (60.0, 120.0, 240.0):
                params = Params(learn_s=learn_s, limit=limit, clip=2 * limit, shift=shift, h=h)
                quiet = quiet_replay(values, params, stage_a=False)
                row = {"limit": limit, "shift": shift, "h": h,
                       "quiet_per_hour": quiet["stage_c_per_hour"],
                       "max_ewma_of_limit": quiet["max_ewma_of_limit"],
                       "max_cusum_of_h": quiet["max_cusum_of_h"]}
                for name, (injected, change, onset, channels) in cases.items():
                    reference, notices, _ = run_stage_c(injected, params)
                    hits = [n for n in notices if n.window >= onset
                            and (channels is None or n.channel in channels)]
                    row[name] = hits[0].window - onset + 1 if hits else None
                rows.append(row)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", help="folder with the local recordings (docs/lokal/aufnahmen)")
    parser.add_argument("--quiet24", help="24 h quiet recording (.xyz or cached .npy)")
    parser.add_argument("--sweep", action="store_true", help="also run the parameter grid")
    parser.add_argument("--out", help="write the JSON report to this file")
    args = parser.parse_args(argv)
    report = experiments(args.folder, args.quiet24)
    if args.sweep and args.quiet24:
        real = load_values(args.quiet24)
        onset = 3600 + 600
        cases = {
            "linear_s": (*inject_linear(real, onset), onset, None),
            "step_s": (*inject_step(real, onset), onset, None),
            "resonance_s": (*inject_resonance(real, onset), onset, (3, 4, 5)),
        }
        report["sweep"] = sweep(real, (real, cases))
    text = json.dumps(report, indent=1)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
