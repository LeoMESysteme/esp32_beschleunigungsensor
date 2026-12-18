"""One-second Stage A windows. See datasets.md for assumptions and units."""

import math
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts import capture_xyz, events, window_stats  # noqa: E402


def _add_impacts(rows, amplitudes):
    """Superimpose independent, symmetric pulses using their second and fourth moments."""
    duty = 0.002  # 20 out of 10,000 samples
    rms, peak, kurtosis = rows.T
    background = rms ** 2
    impact = duty * amplitudes ** 2
    variance = background + impact
    fourth = kurtosis * background ** 2 + 6 * background * impact + duty * amplitudes ** 4
    return np.stack((np.sqrt(variance), np.maximum(peak, amplitudes),
                     np.divide(fourth, variance ** 2, out=np.zeros_like(fourth),
                               where=variance > 0)), axis=-1)


LAWS = ("lognormal", "gamma", "mix", "mix3", "uniform")


def _amplitudes(rng, count, spread, law):
    """Impact peaks with mean 1 m/s² and coefficient of variation `spread`.

    Two laws are tuples and leave that mean: ("hard", share, ratio) multiplies a share of
    log-normal impacts by `ratio`, and ("logt", dof) takes the log strength from a Student t
    distribution with the same variance as the log-normal one."""
    if isinstance(law, tuple) and law[0] == "hard":
        soft = _amplitudes(rng, count, spread, "lognormal")
        return soft * np.where(rng.random(count) < law[1], law[2], 1.0)
    if isinstance(law, tuple) and law[0] == "logt" and law[1] > 2:
        log_variance = math.log1p(spread ** 2)
        scale = math.sqrt(log_variance * (law[1] - 2) / law[1])
        return np.exp(-log_variance / 2 + scale * rng.standard_t(law[1], count))
    if law == "lognormal":
        log_variance = math.log1p(spread ** 2)
        return np.exp(rng.normal(-log_variance / 2, math.sqrt(log_variance), count))
    if law == "gamma":
        if spread == 0:
            return np.ones(count)
        return rng.gamma(1 / spread ** 2, spread ** 2, count)
    if law == "mix":  # 70 % soft and 30 % hard impacts, for example two hands or two tools
        hard = rng.random(count) < 0.3
        return np.where(hard, 1 + spread * math.sqrt(7 / 3), 1 - spread * math.sqrt(3 / 7))
    if law == "mix3":  # soft, medium and a few hard impacts: 50 %, 38 % and 12 %
        step = spread / math.sqrt(1.3449)
        sizes = 1 + 0.01 * step + step * np.array([-1, 0.5, 2.5])
        return rng.choice(sizes, count, p=[0.5, 0.38, 0.12])
    if law == "uniform" and spread <= 1 / math.sqrt(3):
        return 1 + spread * math.sqrt(3) * (2 * rng.random(count) - 1)
    raise ValueError(f"law must be one of {LAWS}, uniform with a spread up to 0.577")


def _steps(load_step, seconds):
    """Level steps as (first row, factor relative to the level before). True is one step of
    two in the middle; otherwise a sequence of (share of the run, factor relative to the
    start), in order."""
    if not load_step:
        return []
    if load_step is True:
        return [(seconds // 2, 2.0)]
    out, before = [], 1.0
    for share, factor in load_step:
        out.append((int(seconds * share), factor / before))
        before = factor
    return out


def _gaussian_rows(rng, seconds, vibration, load_step, swing):
    """Window statistics of stationary Gaussian noise, scaled to the quiet bench (see datasets.md)."""
    shape = (seconds, 3)
    level = 0.05 * vibration * np.ones(seconds)
    if swing:
        level *= 1 + swing * np.sin(2 * math.pi * (np.arange(seconds) / 47 + rng.random()))
    for start, factor in _steps(load_step, seconds):
        level[start:] *= factor
    level = level[:, None]
    crest = 3.89 + rng.gumbel(size=shape) / 3.89  # largest of 10,000 absolute Gaussian samples
    rms = level * (1 + rng.normal(size=shape) / math.sqrt(2 * 10000))
    kurtosis = 3 + rng.normal(size=shape) * math.sqrt(24 / 10000) + (crest ** 4 - 252) / 10000
    return np.stack((rms, level * crest, kurtosis * (level > 0)), axis=-1).max(axis=1)


def synthetic(seed, seconds, period=3, spread=0.5, vibration=1.0, load_step=False, *,
              noise="uniform", jitter=0.0, law="lognormal", swing=0.0, hits=False,
              drift=None):
    """Generate [RMS, peak, kurtosis] rows. Spread is the impact coefficient of variation.

    The defaults give the first, idealised generator: bounded uniform background and impacts
    exactly every `period` rows. `noise="gaussian"` gives a background with the tails of Gaussian
    noise, `swing` a slow sinusoidal change of its level, `jitter` (standard deviation in s) and a
    non-integer period give impacts that drift through the windows, and `law` selects the
    distribution of the impact peaks. With `hits=True` the impact mask is returned as well.
    `drift=(amplitude, period in s)` scales the impact peaks with a slow sine, and `load_step`
    may be a sequence of level steps (see `_steps`), both for the Gaussian background."""
    timed = jitter > 0 or (period is not None and not isinstance(period, int))
    if period is not None and (isinstance(period, bool) or not period >= 1
                               or not (timed or isinstance(period, int))):
        raise ValueError("period must be at least one second or None")
    if not all(math.isfinite(x) and x >= 0 for x in (spread, vibration, jitter, swing)):
        raise ValueError("spread, vibration, jitter and swing must be finite and nonnegative")
    if noise not in ("uniform", "gaussian") or not (law in LAWS or isinstance(law, tuple)):
        raise ValueError("unknown noise or law")
    rng = np.random.default_rng(seed)
    if noise == "gaussian":
        rows = _gaussian_rows(rng, seconds, vibration, load_step, swing)
    else:
        shape = (seconds, 3)
        rms = vibration * (0.028 + 0.004 * rng.random(shape))
        if load_step:  # only the single step in the middle
            rms[seconds // 2:] *= 2
        peak = rms * (3.5 + rng.random(shape))
        kurtosis = (2.9 + 0.2 * rng.random(shape)) * (rms > 0)
        rows = np.stack((rms, peak, kurtosis), axis=-1).max(axis=1)
    mask = np.zeros(seconds, bool)
    if period is not None and not timed:
        mask[::period] = True
        amplitudes = _amplitudes(rng, int(mask.sum()), spread, law)
        if drift:
            amplitudes = amplitudes * (1 + drift[0] * np.sin(
                2 * math.pi * np.flatnonzero(mask) / drift[1]))
        rows[mask] = _add_impacts(rows[mask], amplitudes)
    elif period is not None:
        times = rng.random() * period + period * np.arange(int(seconds / period) + 1)
        times = np.floor(times + rng.normal(0, jitter, len(times))).astype(int)
        amplitudes = _amplitudes(rng, len(times), spread, law)
        if drift:
            amplitudes = amplitudes * (1 + drift[0] * np.sin(2 * math.pi * times / drift[1]))
        for row, amplitude in zip(times, amplitudes):  # two impacts may share a window
            if 0 <= row < seconds:
                rows[row] = _add_impacts(rows[row], amplitude)
                mask[row] = True
    return (rows, mask) if hits else rows


def strike(row, amplitude):
    """Return a new feature triple with a pulse of the given peak in m/s²."""
    values = np.asarray(row, dtype=float)
    if values.shape != (3,) or not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("expected three finite, nonnegative features")
    if not math.isfinite(amplitude) or amplitude < 0:
        raise ValueError("amplitude must be finite and nonnegative")
    if amplitude == 0:
        return values.copy()
    return _add_impacts(values, float(amplitude))


def recorded(path, per_axis=False):
    """Read one continuous baseline v2 capture, retaining XYZ if requested."""
    session = capture_xyz.Session()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(65536):
            session.feed(chunk)
    report = session.report()
    if (len(session.infos) != 1 or session.info["window_samples"] != events.WINDOW
            or session.info["output_rate_hz"] != events.RATE):
        raise ValueError("expected one 10 kHz configuration with 1 s windows")
    if (not session.stats or len(session.bands) != len(session.stats)
            or report["incomplete_band_groups"] or session.baselines):
        raise ValueError("expected a complete v2 band group for every STATS window")

    rows = np.empty((len(session.stats), 3, 3))
    for i, ((index, body), band) in enumerate(zip(session.stats, session.bands)):
        stats = window_stats.decode_stats(body)
        if (index != i * events.WINDOW or band["index"] != index
                or stats["samples"] != events.WINDOW or stats["dropped"]):
            raise ValueError(f"incomplete or discontinuous STATS at window {i}")
        rows[i] = events.window_values(stats).reshape(3, 3)
    if not np.isfinite(rows).all() or (rows < 0).any():
        raise ValueError("invalid RMS, peak or kurtosis")
    return rows if per_axis else rows.max(axis=1)
