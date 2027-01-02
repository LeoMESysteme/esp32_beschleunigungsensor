"""Frequency-band levels as shadow channels beside the stage A band.

Four bands per axis, taken from the power sums that main/spectrum.cpp already collects for the
Welch spectrum. Shadow means: the values are learned, judged and reported like the nine time
channels, but they never start an event, hold one open or change what the time channels learn.

    segment    4096 samples at 10 kHz x periodic Hann, float32 radix-2 FFT, every 2048 samples
    power      power[axis][bin] += re * re + im * im, for the 4 or 5 segments ending in a window
    band       sum = power[first] + power[first + 1] + ... (float32, ascending bins)
    value      sqrt(sum * (1 / segments) * 16 / (3 N^2)), the RMS of the band in m/s^2

The factor 2 / (N x sum(hann^2)) = 16 / (3 N^2) turns the one-sided power sum into a mean square,
so the squares of adjacent bands add up and a sine of amplitude a inside a band gives a / sqrt(2).

The FFT follows dsps_fft2r_fc32_aes3_.S step by step, including its fused multiply-adds, in the
full size that the firmware used until 2027-01-02. Today's half-size FFT rounds differently. The
resampler input is the float64 reference of window_stats.py rounded to float32, so the values
agree with the device to float32 noise, not bit for bit. `device_comparison` measures this on
recordings that contain the device's own spectra.

Run as python -m scripts.research.band_energy --help from the repository root. Needs numpy only.
"""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import struct
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts import capture_xyz, events, window_stats  # noqa: E402
from scripts.learned_set import HybridLearnedSet, RING_WINDOWS  # noqa: E402

F32 = np.float32
N = window_stats.FFT_SIZE
HOP = window_stats.FFT_HOP
RATE = window_stats.OUTPUT_RATE_HZ
WINDOW = window_stats.WINDOW_SAMPLES
BINS = N // 2 + 1
AXES = events.AXES
BANDS = 4
CHANNELS = len(AXES) * BANDS

# Band edges in Hz per mount preset of main/presets.cpp. Adjacent bands share an edge, so no
# frequency between the outer edges is left out. 10 Hz keeps clear of gravity in bins 0 and 1.
# 4500 Hz is the pass edge of the resampler. These are starting points, not field results.
MOUNTS = {
    "machine": (10, 200, 1000, 2400, 4500),
    "rail-carbody": (10, 40, 150, 600, 2000),
    "rail-bogie": (10, 80, 400, 1500, 4500),
    "rail-axlebox": (10, 200, 1000, 2400, 4500),
}


# ---- Band values as the firmware would compute them --------------------------------------------

def band_bins(edges_hz):
    """Half-open bin ranges [first, end) of adjacent bands: low <= f < high."""
    edges = [int(np.ceil(edge * N / RATE)) for edge in edges_hz]
    if len(edges) != BANDS + 1 or edges[0] < 2 or edges[-1] > BINS - 1 or np.any(np.diff(edges) < 1):
        raise ValueError(f"Invalid band edges {edges_hz}")
    return list(zip(edges[:-1], edges[1:]))


def bit_reverse(count):
    """Bit-reversed index order for a power of two."""
    order = np.zeros(1, np.int64)
    while len(order) < count:
        order = np.concatenate((2 * order, 2 * order + 1))
    return order


def twiddles():
    """dsps_gen_w_r2_fc32 followed by the bit reversal of dsps_fft2r_init_fc32."""
    step = F32(2 * np.pi / N)
    angle = np.arange(N // 2).astype(F32) * step
    return (np.cos(angle).astype(F32)[bit_reverse(N // 2)],
            np.sin(angle).astype(F32)[bit_reverse(N // 2)])


COS, SIN = twiddles()
HANN = window_stats.hann().astype(F32)
REVERSE = bit_reverse(N)
NORM = F32(16 / (3 * N * N))


def fused(accumulator, a, b):
    """madd.s: a x b + accumulator with one rounding to float32."""
    return (a.astype(np.float64) * b + accumulator).astype(F32)


def fft32(segments):
    """Float32 radix-2 FFT of real segments (rows). Returns re and im of bins 0 to N / 2."""
    re = np.asarray(segments, F32).copy()
    im = np.zeros_like(re)
    half, groups = N // 2, 1
    while half:
        shape = (len(re), groups, 2, half)
        r, i = re.reshape(shape), im.reshape(shape)
        c, s = COS[:groups, None], SIN[:groups, None]
        upper_r, upper_i = r[:, :, 1], i[:, :, 1]
        turn_r = fused(c * upper_r, s, upper_i)
        turn_i = fused(c * upper_i, -s, upper_r)
        lower_r, lower_i = r[:, :, 0].copy(), i[:, :, 0].copy()
        r[:, :, 1], i[:, :, 1] = lower_r - turn_r, lower_i - turn_i
        r[:, :, 0], i[:, :, 0] = lower_r + turn_r, lower_i + turn_i
        half, groups = half // 2, groups * 2
    order = REVERSE[:BINS]
    return re[:, order], im[:, order]


def segment_power(values):
    """re^2 + im^2 in float32 of every Welch segment of one axis: segments x bins."""
    values = np.asarray(values, F32)
    if len(values) < N:
        return np.empty((0, BINS), F32)
    starts = np.arange(0, len(values) - N + 1, HOP)
    power = np.empty((len(starts), BINS), F32)
    for at in range(0, len(starts), 256):
        rows = values[starts[at:at + 256, None] + np.arange(N)]
        re, im = fft32((rows * HANN).astype(F32))
        power[at:at + 256] = re * re + im * im
    return power


def window_segments(windows):
    """Segments whose last sample lies in each 1 s window: 3 in window 0, then 4 or 5."""
    ends = np.arange(N, windows * WINDOW + 1, HOP)
    return [np.flatnonzero((ends > w * WINDOW) & (ends <= (w + 1) * WINDOW))
            for w in range(windows)]


def band_value(total, segments):
    return np.sqrt(F32(F32(total * F32(F32(1) / F32(segments))) * NORM))


def bands_from_power(power, segments, bins):
    """Firmware option A: one pass over the finished power sums of a window."""
    # accumulate adds strictly one after the other, as the C loop does. sum() would pair values.
    return np.array([band_value(np.add.accumulate(power[first:end], dtype=F32)[-1], segments)
                     for first, end in bins], F32)


def bands_from_segments(powers, bins):
    """Firmware option B: one accumulator per band, filled while each segment is transformed."""
    out = []
    for first, end in bins:
        total = F32(0)
        for row in powers:
            total = F32(total + np.add.accumulate(row[first:end], dtype=F32)[-1])
        out.append(band_value(total, len(powers)))
    return np.array(out, F32)


@dataclass
class Spectral:
    values: np.ndarray  # windows x 12, band RMS in m/s^2, X bands first
    peak_bin: np.ndarray  # windows x 3, strongest bin from bin 2 on, as SpectrumSummary
    peak_amplitude: np.ndarray  # windows x 3 in m/s^2
    segments: np.ndarray


def spectral(axes, edges_hz, option="power"):
    """Band values of every complete 1 s window. axes: three 10 kHz signals in m/s^2."""
    bins = band_bins(edges_hz)
    windows = len(axes[0]) // WINDOW
    members = window_segments(windows)
    result = Spectral(np.empty((windows, CHANNELS), F32), np.empty((windows, 3), np.uint16),
                      np.empty((windows, 3), F32), np.array([len(m) for m in members]))
    for axis, signal in enumerate(axes):
        powers = segment_power(signal[:windows * WINDOW])
        for w, member in enumerate(members):
            rows = powers[member]
            total = np.add.accumulate(rows, axis=0, dtype=F32)[-1]
            at = slice(axis * BANDS, (axis + 1) * BANDS)
            result.values[w, at] = (bands_from_power(total, len(rows), bins) if option == "power"
                                    else bands_from_segments(rows, bins))
            best = 2 + int(np.argmax(total[2:]))
            result.peak_bin[w, axis] = best
            edge = 1 if best == BINS - 1 else 2
            result.peak_amplitude[w, axis] = np.sqrt(total[best] / len(rows)) / HANN.sum() * edge
    return result


def channel_names():
    return [f"{axis}_b{band + 1}" for axis in AXES for band in range(BANDS)]


# ---- Shadow channels: learned set and stage A judgement -------------------------------------------

class ShadowBand:
    """Stage A's learning, recompute timing and thresholds for any number of rise-only channels.

    With rel_floor 0 the thresholds equal events.Band with floors 0 and drops off (unit test).
    A fixed floor in m/s^2 does not fit bands whose levels differ by orders of magnitude, so the
    shadow floor is relative: on = max(hi + k x spread, (1 + rel_floor) x center). `off` uses half
    of both margins. `in_event` is the state of the real stage A detector. During an event nothing
    is learned and no new band is taken, as for the time channels. Nothing flows back."""

    def __init__(self, channels=CHANNELS, learn_s=3600, horizon_s=3600, k=3.0, quantile=0.99,
                 rel_floor=0.0):
        self.target = max(learn_s, events.MIN_LEARNED)
        self.horizon = min(horizon_s, RING_WINDOWS)
        self.k, self.quantile, self.rel_floor = F32(k), quantile, F32(rel_floor)
        self.sets = [HybridLearnedSet() for _ in range(channels)]
        self.learned = self.since_request = self.basis = 0
        self.job = None
        self.stats = None  # channels x (center, spread, lo, hi)
        self.on = np.full(channels, np.inf, F32)
        self.off = np.full(channels, np.inf, F32)

    @property
    def armed(self):
        return self.stats is not None and self.basis >= self.target

    def _apply(self, number):
        if self.job is None or number < self.job[0]:
            return
        _, self.basis, self.stats = self.job
        self.job = None
        center, spread, _, hi = self.stats.T
        margin = (self.k * spread).astype(F32)
        half = F32(0.5)
        self.on = np.maximum(hi + margin, center + self.rel_floor * center).astype(F32)
        self.off = np.maximum(hi + (half * margin).astype(F32),
                              center + (half * self.rel_floor * center).astype(F32)).astype(F32)

    def step(self, values, number, in_event=False):
        """One window. Returns (above, outside, learned) as bool arrays."""
        values = np.asarray(values, F32)
        finite = np.isfinite(values)
        if not in_event:
            self._apply(number)
        armed = self.armed
        above = finite & (values > self.on) & armed
        outside = finite & (values > self.off) & armed
        learn = finite & ~outside & (not in_event)
        for channel in np.flatnonzero(learn):
            self.sets[channel].append(values[channel])
        if learn.any():
            self.learned += 1
            self.since_request += 1
            due = self.since_request >= events.RECOMPUTE_EVERY
            finished = not armed and self.learned >= self.target > self.basis
            if (due or finished) and self.job is None:
                stats = [events.band_stats(s.values(min(len(s), self.horizon)), self.quantile)
                         for s in self.sets]
                self.job = (number + events.APPLY_DELAY, self.learned, np.array(stats, F32))
                self.since_request = 0
        return above, outside, learn


# ---- Shadow channels: stage C ---------------------------------------------------------------------

@dataclass(frozen=True)
class TrendParams:
    """The values recommended in docs/research/stage-c-prototype.md."""
    scale_rel: float = 0.05
    limit: int = 4
    clip: int = 8
    shift: int = 8
    h: int = 120


class ShadowTrend:
    """Stage C (branch research/stage-c-prototype) for any number of channels: a frozen
    reference, an int32 EWMA and two one-sided CUSUMs on the Q8 deviation. Same arithmetic as
    scripts/research/stage_c.py; a unit test compares both when that file is present."""

    Q = 256

    def __init__(self, learned, params=TrendParams()):
        learned = np.asarray(learned, F32)
        self.p = params
        stats = np.array([events.band_stats(column, 0.99) for column in learned.T], F32)
        self.center, spread = stats[:, 0], stats[:, 1]
        scale = np.maximum(spread, (F32(params.scale_rel) * self.center).astype(F32))
        self.inv = (F32(1) / np.where(scale > 0, scale, F32(1e-9)).astype(F32)).astype(F32)
        total = self.quantise(learned).astype(np.int64).sum(axis=0)
        self.bias = (np.sign(total) * (np.abs(total) // len(learned))).astype(np.int64)
        zeros = np.zeros(learned.shape[1], np.int64)
        self.accumulator, self.up, self.down = zeros.copy(), zeros.copy(), zeros.copy()
        self.active = zeros.copy()  # +1 rise, -1 fall, 0 none

    def quantise(self, values):
        z = ((np.asarray(values, F32) - self.center).astype(F32) * self.inv).astype(F32)
        limit = self.p.clip * self.Q
        return np.rint(np.clip(z * F32(self.Q), -limit, limit)).astype(np.int64)

    def step(self, values):
        """One window of finite values. Returns the direction of notices that start now."""
        p = self.p
        k, h, limit = p.limit * self.Q, p.h * self.Q, p.limit * self.Q
        u = self.quantise(values) - self.bias
        self.accumulator += u - (self.accumulator >> p.shift)
        self.up = np.clip(self.up + u - k, 0, 2 * h)
        self.down = np.clip(self.down - u - k, 0, 2 * h)
        e = self.accumulator >> p.shift
        cusum = np.where(self.active > 0, self.up, self.down)
        ended = (self.active != 0) & (cusum == 0) & (e * self.active < limit // 2)
        idle = self.active == 0
        rise = idle & ((e >= limit) | (self.up >= h))
        fall = idle & ~rise & ((-e >= limit) | (self.down >= h))
        self.active[ended] = 0
        started = rise.astype(np.int64) - fall.astype(np.int64)
        self.active += started
        return started

    @property
    def load(self):
        """EWMA as a share of the limit."""
        return (self.accumulator >> self.p.shift) / (self.p.limit * self.Q)


# ---- Frame format proposal ------------------------------------------------------------------------
# Two more kinds of non-final STATUS frame. Existing parsers skip a STATUS frame without the
# final flag if its body has 41 to 104 bytes. A new frame type would make them stop.

STATUS_SHADOW_VALUES, STATUS_SHADOW_CHANNEL = 16, 32
SHADOW_LAYOUT = 1
# flags, layout, band set, state (1 armed, 2 stage A event open), segments, masks of 12 channels
# (above, outside, learned, drift notice), 12 band RMS, then 3 x (peak bin, peak amplitude)
VALUES_BODY = struct.Struct(">4B5H12f" + "Hf" * 3)
# flags, layout, band set, channel, first bin, end bin, learned windows, set size,
# center, spread, lo, hi, on, off, reference center, EWMA / limit
CHANNEL_BODY = struct.Struct(">4B2H2I8f")
FRAME_OVERHEAD = capture_xyz.ENVELOPE.size + capture_xyz.COMMON.size + 3


def mask(flags):
    return sum(1 << c for c, flag in enumerate(flags) if flag)


def pack_values(band_set, state, segments, masks, values, peak_bins, peak_amplitudes):
    peaks = [item for pair in zip(peak_bins, peak_amplitudes) for item in pair]
    return VALUES_BODY.pack(STATUS_SHADOW_VALUES, SHADOW_LAYOUT, band_set, state, segments,
                            *(mask(m) for m in masks), *values, *peaks)


def unpack_values(body):
    fields = VALUES_BODY.unpack(body)
    if fields[:2] != (STATUS_SHADOW_VALUES, SHADOW_LAYOUT):
        raise ValueError("Not a shadow value frame")
    return {"band_set": fields[2], "state": fields[3], "segments": fields[4],
            "above": fields[5], "outside": fields[6], "learned": fields[7], "drift": fields[8],
            "values": np.array(fields[9:21], F32), "peak_bin": fields[21::2],
            "peak_amplitude": fields[22::2]}


def stream_cost():
    """Bytes per second on the wire, envelope and common header included."""
    chunks = -(-BINS // 1000)
    spectrum = 3 * (4 * BINS + chunks * (FRAME_OVERHEAD + 22))
    values = FRAME_OVERHEAD + VALUES_BODY.size
    channel = FRAME_OVERHEAD + CHANNEL_BODY.size
    return {"values_frame": values, "channel_frame": channel,
            "values_and_one_channel_per_s": values + channel, "full_spectrum": spectrum,
            "full_spectrum_over_shadow": spectrum / (values + channel)}


def resource_cost():
    """Calculated, not measured. Sizes follow the structs in main/monitor_learned_set.hpp."""
    raw = 4 * (3600 + 600)
    block = 4 * 320 + 4  # bins, then size and shift with padding
    history = 4 + raw + 26 * block
    spans = {name: band_bins(edges) for name, edges in MOUNTS.items()}
    visits = {name: 3 * (b[-1][1] - b[0][0]) for name, b in spans.items()}
    worst = max(visits.values())
    return {
        "history_bytes_per_channel": history,
        "history_kib_12_channels": 12 * history / 1024,
        "raw_hour_only_kib_per_channel": raw / 1024,
        "trend_ram_bytes_per_channel": 52,
        "bin_visits_per_window": visits,
        "option_a_ms_per_window_10_to_40_cycles": [worst * c / 240e3 for c in (10, 40)],
        "option_b_ms_per_window_4_to_10_cycles": [5 * worst * c / 240e3 for c in (4, 10)],
    }


# ---- Recordings --------------------------------------------------------------------------------

class Session(capture_xyz.Session):
    """Accepts the provisional EVENT kind of the December 10 recordings without using it."""

    def _event(self, frame):
        if frame.body[0] != 3:
            super()._event(frame)


def read(path):
    """(native counts, session) of a full-rate recording."""
    session = Session(keep_samples=True)
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1 << 20):
            session.feed(chunk)
    session.report()
    counts = np.frombuffer(bytes(session.raw), dtype=">i2").reshape(-1, 3)
    if not len(counts):
        raise ValueError(f"{Path(path).name} has no native samples, so no spectrum")
    return counts, session


def check_recorded_values(path):
    """Check all shadow RMS values and segment counts against a full-rate recording."""
    counts, session = read(path)
    axes = to_10khz(counts, window_stats.session_scale(session))
    model = spectral(axes, MOUNTS["machine"])
    frames = session.shadow_bands
    windows = np.array([frame["index"] // WINDOW for frame in frames], dtype=int)
    if any(frame["band_set"] != 1 for frame in frames) or np.any(windows >= len(model.values)):
        raise ValueError("Unexpected band set or window outside the native recording")
    actual = np.asarray([frame["values"] for frame in frames], F32).reshape(-1, CHANNELS)
    expected = model.values[windows]
    bad_values = ~np.isclose(actual, expected, rtol=3e-5, atol=1e-8)
    bad_segments = sum(frame["segments"] != int(model.segments[w]) for frame, w in zip(frames, windows))
    report = {"windows": len(model.values), "compared": len(frames),
              "missing": len(model.values) - len(frames), "bad_segments": bad_segments,
              "bad_values": int(np.count_nonzero(bad_values)),
              "max_abs_error_m_s2": float(np.max(np.abs(actual - expected), initial=0))}
    return report


def to_10khz(counts, scale, taps=None):
    taps = window_stats.header_taps() if taps is None else taps
    return [window_stats.resample(counts[:, axis], taps, scale) for axis in range(3)]


def time_features(axes):
    """The nine stage A channels per window from 10 kHz signals."""
    rows = []
    for w in range(len(axes[0]) // WINDOW):
        stats = [window_stats.window_statistics(a[w * WINDOW:(w + 1) * WINDOW]) for a in axes]
        rows.append([s[name] for s in stats for name in events.FEATURES])
    return np.array(rows, F32)


def device_comparison(session, axes, edges_hz):
    """Band values from the device's SPECTRUM frames against the float32 model and float64."""
    spectra = window_stats.assemble_spectra(session.spectra)
    bins = band_bins(edges_hz)
    model = spectral(axes, edges_hz)
    other = spectral(axes, edges_hz, "segments")
    worst = {"model_vs_device": 0.0, "float64_vs_device": 0.0, "float64_vs_model": 0.0,
             "option_b_vs_a": 0.0}
    compared = 0
    for first, entry in spectra.items():
        w = first // WINDOW
        if entry["period_samples"] != WINDOW or w >= len(model.values):
            continue
        for axis in range(3):
            exact, _ = window_stats.welch_amplitude(axes[axis], first, WINDOW)
            for b, (low, high) in enumerate(bins):
                device = np.sqrt((entry["axes"][axis][low:high] ** 2).sum() / 3)
                reference = np.sqrt((exact[low:high] ** 2).sum() / 3)
                a = float(model.values[w, axis * BANDS + b])
                o = float(other.values[w, axis * BANDS + b])
                for name, x, y in (("model_vs_device", a, device),
                                   ("float64_vs_device", reference, device),
                                   ("float64_vs_model", reference, a), ("option_b_vs_a", o, a)):
                    worst[name] = max(worst[name], abs(x / y - 1))
        compared += 1
    return {"spectra": compared, "largest_relative_difference": worst}


# ---- Replay ------------------------------------------------------------------------------------

def node_events(values, learn_s):
    """Window-level stage A replay with the default settings. Returns (in_event, starts).

    The 100 ms fast path is left out, so a short tap starts its event up to 1 s later."""
    settings = events.Settings(k=3.0, learn_s=learn_s, horizon_s=3600)
    band = events.Band(settings, hybrid=True)
    active, quiet, starts = None, 0, []
    in_event = np.zeros(len(values), bool)
    for number, row in enumerate(np.asarray(values, F32)):
        in_event[number] = active is not None
        band.begin_window(number, active is not None)
        band.judge(row, None)
        if active is not None:
            quiet = quiet + 1 if band.quiet(row) else 0
            if quiet >= settings.post_s or number + 1 - active >= settings.max_s:
                active = None
            continue
        channel, _ = band.strongest(row) if band.ready() else (None, False)
        if channel is None:
            band.learn_window(row, number)
        else:
            starts.append(number)
            in_event[number] = True
            active, quiet = number, 0
    return in_event, starts


def run_shadow(values, in_event, learn_s, **settings):
    """Verdicts of all windows: (above, outside) as windows x channels, and the final band."""
    band = ShadowBand(values.shape[1], learn_s=learn_s, **settings)
    above, outside = np.zeros(values.shape, bool), np.zeros(values.shape, bool)
    for number, row in enumerate(values):
        above[number], outside[number], _ = band.step(row, number, bool(in_event[number]))
    return above, outside, band


def run_trend(values, learn_s, params=TrendParams()):
    """(notices, largest |EWMA| / limit per channel). notices: (window, channel, direction)."""
    trend = ShadowTrend(values[:learn_s], params)
    notices, largest = [], np.zeros(values.shape[1])
    for number in range(learn_s, len(values)):
        started = trend.step(values[number])
        notices += [(number, int(c), int(started[c])) for c in np.flatnonzero(started)]
        largest = np.maximum(largest, np.abs(trend.load))
    return notices, largest


def episodes(windows, gap=2):
    """Number of groups of windows that are at most `gap` apart."""
    windows = np.asarray(windows)
    return int(len(windows) > 0) + int((np.diff(windows) > gap).sum())


def replay_recording(path, learn_s, mount="machine"):
    counts, session = read(path)
    axes = to_10khz(counts, window_stats.session_scale(session))
    edges = MOUNTS[mount]
    bands = spectral(axes, edges)
    features = time_features(axes)
    in_event, starts = node_events(features, learn_s)
    device_events = sum(e["kind"] == capture_xyz.EVENT_START for e in session.events)
    result = {"windows": len(features), "learn_s": learn_s, "device_events": device_events,
              "stage_a_window_events": len(starts),
              "levels": {name: {"median": float(np.median(column)),
                                "spread_pct": float(100 * events.band_stats(column, .99)[1]
                                                    / np.median(column))}
                         for name, column in zip(channel_names(), bands.values[:learn_s].T)}}
    if session.spectra:
        result["device"] = device_comparison(session, axes, edges)
    for rel in (0.0, 0.25, 0.5):
        above, _, band = run_shadow(bands.values, in_event, learn_s, rel_floor=rel)
        hit = np.flatnonzero(above.any(axis=1))
        result[f"shadow_rel_{rel}"] = {
            "windows_above": len(hit),
            "stage_a_events_hit": int(sum(above[start:start + 3].any() for start in starts)),
            "episodes_outside_stage_a_events": episodes(hit[~in_event[hit]]),
            "armed_windows": int(len(features) - learn_s - 2),
            "by_channel": {n: int(c) for n, c in zip(channel_names(), above.sum(axis=0)) if c},
        }
    notices, largest = run_trend(bands.values, learn_s)
    result["trend"] = {"notices": [(w, channel_names()[c], d) for w, c, d in notices],
                       "largest_ewma_over_limit": float(largest.max())}
    return result, bands, features


def tone_trials(path, quiet_s, learn_s=30, onset=32, frequencies=(150, 600, 2700, 3800),
                amplitudes=(0, .005, .012, .03, .06, .12)):
    """A modulated tone that grows linearly from the onset on the recorded X axis.

    Same shape as narrowband_trials in replay.py: 60 % amplitude modulation at 105 Hz (here
    limited to a fifth of low carriers), added to the native counts before the resampler."""
    counts, session = read(path)
    scale = window_stats.session_scale(session)
    counts = counts[:int(quiet_s * window_stats.INPUT_RATE_HZ)].astype(np.float64)
    time = np.arange(len(counts)) / window_stats.INPUT_RATE_HZ
    level = np.clip((time - onset) / (quiet_s - 1 - onset), 0, 1)
    carrier = (2400, 3200)  # the single carrier band of the detection research
    edges = MOUNTS["machine"]
    rows = []
    for frequency in frequencies:
        for amplitude in amplitudes:
            if not amplitude and frequency != frequencies[0]:
                continue  # the control is the same for every frequency
            modulation = min(105, frequency / 5)
            tone = (np.sin(2 * np.pi * frequency * time)
                    * (1 + .6 * np.sin(2 * np.pi * modulation * time)))
            native = counts.copy()
            native[:, 0] += amplitude * level * tone / scale
            axes = to_10khz(native, scale)
            features = time_features(axes)
            in_event, starts = node_events(features, learn_s)
            row = {"hz": frequency, "amplitude": amplitude,
                   "stage_a_s": starts[0] + 1 - onset if starts else None}
            time_zero, _, _ = run_shadow(features[:, [0, 1, 2]], np.zeros(len(features), bool),
                                         learn_s)
            row["time_features_no_floor_s"] = first_after(time_zero, onset)
            x_bands = spectral(axes, edges).values[:, :BANDS]
            for rel in (0.0, 0.25):
                above, _, _ = run_shadow(x_bands, in_event, learn_s, rel_floor=rel)
                row[f"bands_rel_{rel}_s"] = first_after(above, onset)
            wide = np.array([[f] for f in carrier_band(axes[0], carrier)], F32)
            above, _, _ = run_shadow(wide, in_event, learn_s, rel_floor=0.25)
            row["carrier_2400_3200_rel_0.25_s"] = first_after(above, onset)
            rows.append(row)
    return rows


def carrier_band(values, edges):
    low, high = (int(np.ceil(e * N / RATE)) for e in edges)
    powers = segment_power(values)
    return [bands_from_power(np.add.accumulate(powers[m], axis=0, dtype=F32)[-1], len(m),
                             [(low, high)])[0]
            for m in window_segments(len(values) // WINDOW)]


def first_after(above, onset):
    """Seconds from the onset to the end of the first window above a threshold."""
    hits = np.flatnonzero(above.any(axis=1))
    hits = hits[hits >= onset]
    return int(hits[0]) + 1 - onset if len(hits) else None


def growth_trial(rows, hours=6, learn_s=3600, per_hour=0.1, channel=3, seed=1,
                 params=TrendParams()):
    """SYNTHETIC: single quiet windows drawn at random, with one band growing linearly.

    The base is only minutes long and the draw removes every slow change, so this shows the
    reaction to a drift and says nothing about false notices over hours."""
    rng = np.random.default_rng(seed)
    rows = np.asarray(rows, F32)
    values = rows[rng.integers(0, len(rows), hours * 3600)].copy()
    quiet = values.copy()
    hour = np.maximum(np.arange(len(values)) - learn_s, 0) / 3600
    values[:, channel] *= (1 + per_hour * hour).astype(F32)
    idle = np.zeros(len(values), bool)
    notices, _ = run_trend(values, learn_s, params)
    clean, _ = run_trend(quiet, learn_s, params)
    above, _, band = run_shadow(values, idle, learn_s, rel_floor=0.25)
    final = float(values[-600:, channel].mean() / values[:learn_s, channel].mean() - 1)
    absorbed = float(band.stats[channel, 0] / np.median(values[:learn_s, channel]) - 1)
    return {"growth_per_hour": per_hour, "hours": hours, "channel": channel_names()[channel],
            "trend_notices": [(round((w - learn_s) / 3600, 2), channel_names()[c], d)
                              for w, c, d in notices],
            "trend_notices_without_growth": len(clean),
            "stage_a_windows_above": int(above[:, channel].sum()),
            "final_growth": final, "stage_a_center_absorbed": absorbed / final}


def event_background(path, mount="machine", seconds=1.6):
    """Band levels in the pre-trigger part of the 10 kHz event data of a monitoring recording.

    The only band information over hours: monitoring recordings have no continuous raw data.
    Uses the first `seconds` of each separate raw range. Ranges are not filtered, so check `peak`
    before reading a row as a quiet level."""
    session = Session(keep_samples=True)
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1 << 20):
            session.feed(chunk)
    scale = window_stats.session_scale(session)
    pieces = {}
    for first, data in sorted(session.event_raw):
        samples = np.frombuffer(data, dtype=">i2").reshape(-1, 3)
        key = next((k for k, v in pieces.items() if k + len(v) == first), None)
        if key is None:
            pieces[first] = samples
        else:
            pieces[key] = np.concatenate((pieces[key], samples))
    bins = band_bins(MOUNTS[mount])
    rows = []
    for first, samples in pieces.items():
        values = samples[:int(seconds * RATE)] * scale
        if len(values) < N:
            continue
        band = []
        for axis in range(3):
            power = segment_power(values[:, axis])
            total = np.add.accumulate(power, axis=0, dtype=F32)[-1]
            band += bands_from_power(total, len(power), bins).tolist()
        centred = values - values.mean(axis=0)
        rows.append({"hour": first / RATE / 3600, "peak": float(np.abs(centred).max()),
                     "rms": centred.std(axis=0).tolist(), "bands": band})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("recordings", type=Path, nargs="?", help="folder with the local recordings")
    mode.add_argument("--check-recording", type=Path,
                      help="compare the firmware shadow RMS and segment counts with native RAW")
    parser.add_argument("--event-raw", type=Path, nargs="*", default=[],
                        help="monitoring recordings whose event raw data shows levels over hours")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.check_recording:
        report = check_recorded_values(args.check_recording)
        print(json.dumps(report, indent=2))
        return int(not report["compared"] or any(report[k] for k in ("missing", "bad_segments", "bad_values")))
    report = {"bins": {name: band_bins(edges) for name, edges in MOUNTS.items()},
              "stream_bytes_per_s": stream_cost(), "resources": resource_cost(), "recordings": {}}
    rows = {}
    for name, learn_s in (("stage3-quiet60-20261204", 30), ("stage3-tap-20261204", 120),
                          ("prov-noise-150s", 60)):
        report["recordings"][name], bands, _ = replay_recording(
            args.recordings / f"{name}.xyz", learn_s)
        rows[name] = bands.values
    report["tone_on_quiet60"] = tone_trials(args.recordings / "stage3-quiet60-20261204.xyz", 60)
    # Window 0 holds the filter start and only three segments.
    base = rows["stage3-tap-20261204"][1:120]
    report["growth_synthetic"] = {
        "limit_20_pct": growth_trial(base),
        "limit_40_pct": growth_trial(base, params=TrendParams(limit=8, clip=16))}
    report["event_background"] = {p.name: event_background(p) for p in args.event_raw}
    text = json.dumps(report, indent=2)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
