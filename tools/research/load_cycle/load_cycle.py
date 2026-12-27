"""Load-cycle models on 1 s RMS values: flat band, frozen sine and a course with tracked phase.

PC study, see PROTOCOL.md. Nothing here runs in the firmware or in the simulator.
"""
import dataclasses

import numpy as np

SIGMA_PER_MAD = 1.4826
MEMORY = 4096           # values kept for learning, whatever the learning time
MIN_PERIOD_S = 16
UPDATES = 4             # comparisons with the course per cycle


@dataclasses.dataclass(frozen=True)
class Settings:
    phase_gain: float = 0.3
    period_gain: float = 0.02
    correlation_peak: float = 0.35   # autocorrelation one period later, else no cycle
    learned_match: float = 0.8       # median match of the learned cycles with the course
    timing_floor: float = 0.12       # cycles
    timing_sigmas: float = 5.0
    timing_limit: float = 0.17       # a larger limit cannot see a quarter cycle: notice off
    timing_refuse: float = 0.06      # learned scatter above this: no cycle to rely on
    level_floor: float = 0.10        # share of the course, at least of its mean
    level_sigmas: float = 4.0
    level_bins: float = 0.25         # share of the bins outside the course
    lost_match: float = 0.5


def robust_sigma(values):
    values = np.asarray(values)
    return SIGMA_PER_MAD * np.median(np.abs(values - np.median(values)))


# ---------------------------------------------------------------- tracked model

def find_period(values, settings=Settings()):
    """Period in samples from the autocorrelation, or None. Two FFTs, bounded by MEMORY."""
    count = len(values)
    centered = values - values.mean()
    size = 1 << int(np.ceil(np.log2(2 * count)))
    correlation = np.fft.irfft(np.abs(np.fft.rfft(centered, size)) ** 2, size)[:count // 4 + 2]
    if correlation[0] <= 0:
        return None
    # Unbiased: a lag of a quarter of the memory still has three quarters of the products.
    correlation = correlation / correlation[0] * count / (count - np.arange(len(correlation)))
    below = np.flatnonzero(correlation < 0)
    if not len(below):
        return None     # never crosses zero: a trend, not a cycle
    first = max(below[0], 2)
    lags = np.arange(first, len(correlation) - 1)
    peaks = lags[(correlation[lags] >= correlation[lags - 1]) & (correlation[lags] > correlation[lags + 1])]
    if not len(peaks):
        return None
    best = correlation[peaks].max()
    if best < settings.correlation_peak:
        return None
    # The shortest lag that is nearly as good, so that two cycles are not taken for one.
    lag = peaks[correlation[peaks] >= 0.8 * best][0]
    left, middle, right = correlation[lag - 1:lag + 2]
    return lag + 0.5 * (left - right) / (left - 2 * middle + right)


def fold(values, phase, period, bins):
    """Mean of the last cycle per phase bin. `phase` belongs to the last value."""
    count = max(int(round(period)), 2)
    recent = values[-count:]
    phases = (phase - np.arange(len(recent) - 1, -1, -1) / period) % 1.0
    index = np.minimum((phases * bins).astype(int), bins - 1)
    total = np.bincount(index, weights=recent, minlength=bins)
    number = np.bincount(index, minlength=bins)
    if (number > 0).all():
        return total / number
    centers = (np.arange(bins) + 0.5) / bins
    order = np.argsort(phases)
    return np.interp(centers, phases[order], recent[order], period=1.0)


def match(folded, course):
    """Shift of `folded` against `course` in cycles (positive: machine is ahead) and correlation."""
    a, b = folded - folded.mean(), course - course.mean()
    scale = np.sqrt((a @ a) * (b @ b))
    if scale <= 0:
        return 0.0, 0.0
    bins = len(course)
    correlation = np.fft.irfft(np.conj(np.fft.rfft(a)) * np.fft.rfft(b), bins) / scale
    peak = int(np.argmax(correlation))
    left, middle, right = correlation[peak - 1], correlation[peak], correlation[(peak + 1) % bins]
    bend = left - 2 * middle + right
    shift = (peak + (0.5 * (left - right) / bend if bend < 0 else 0.0)) / bins
    return (shift + 0.5) % 1.0 - 0.5, float(middle)


def rotate(folded, shift):
    """Move a fold back by `shift` cycles so that it lies on the course."""
    bins = len(folded)
    positions = (np.arange(bins) - shift * bins) % bins
    return np.interp(positions, np.arange(bins + 1), np.append(folded, folded[0]))


@dataclasses.dataclass
class Update:
    at: int             # index of the last sample used
    shift: float
    correlation: float
    timing: float       # shift summed over two cycles
    folded: np.ndarray  # aligned with the course


class Tracker:
    """Phase and period of the machine, corrected four times per cycle."""

    def __init__(self, course, period, phase, settings):
        self.course, self.period, self.phase, self.settings = course, period, phase, settings
        self.learned_period = period
        self.corrections = [0.0] * (2 * UPDATES)

    def step(self):
        return max(1, int(round(self.period / UPDATES)))

    def update(self, values, at, elapsed):
        self.phase = (self.phase + elapsed / self.period) % 1.0
        raw = fold(values, self.phase, self.period, len(self.course))
        shift, correlation = match(raw, self.course)
        timing = shift + sum(self.corrections)
        correction = 0.0
        if correlation >= self.settings.lost_match:
            correction = self.settings.phase_gain * shift
            self.phase = (self.phase + correction) % 1.0
            period = self.period * (1 - self.settings.period_gain * shift)
            self.period = float(np.clip(period, 0.8 * self.learned_period, 1.25 * self.learned_period))
        self.corrections = self.corrections[1:] + [correction]
        return Update(at, shift, correlation, timing, rotate(raw, shift))


@dataclasses.dataclass
class Learned:
    course: np.ndarray
    period: float           # in samples of 1 s
    phase: float            # at the last learned sample
    level_limit: np.ndarray # per bin
    timing_limit: float     # infinity: timing too irregular, no timing notice


def follow(tracker, values, start):
    updates, at = [], start
    while True:
        step = tracker.step()
        if at + step > len(values):
            return updates, at
        at += step
        first = max(0, at - int(2 * tracker.period) - 2)
        updates.append(tracker.update(values[first:at], at - 1, step))


def learn(values, settings=Settings()):
    """Course, widths and phase from the learning time, or None when there is no clear cycle."""
    average = int(np.ceil(len(values) / MEMORY))
    usable = len(values) // average * average
    stored = values[len(values) - usable:].reshape(-1, average).mean(axis=1)
    period = find_period(stored, settings)
    if period is None or period * average < MIN_PERIOD_S or period < 8:
        return None
    bins = 32 if period >= 64 else 16
    cycle = int(np.ceil(period))
    # First course: one cycle. Each pass aligns every cycle with it and averages them.
    course = fold(stored[:cycle], 0.0, period, bins)
    for _ in range(3):
        tracker = Tracker(course, period, 0.0, settings)
        updates, end = follow(tracker, stored, cycle)
        good = [u.folded for u in updates if u.correlation >= settings.lost_match]
        if len(good) < 4 * UPDATES:
            return None
        course = np.mean(good, axis=0)
    tracker = Tracker(course, period, 0.0, settings)
    updates, end = follow(tracker, stored, cycle)
    settled = updates[2 * UPDATES:]
    if len(settled) < 5 * UPDATES or np.median([u.correlation for u in settled]) < settings.learned_match:
        return None
    scatter_of_timing = robust_sigma([u.timing for u in settled])
    if scatter_of_timing > settings.timing_refuse:
        return None
    # Per bin, because the steep parts of the course scatter more than the flat ones.
    residuals = np.array([u.folded - course for u in settled if u.correlation >= settings.lost_match])
    level = np.maximum(settings.level_sigmas * np.sqrt(np.mean(residuals ** 2, axis=0)),
                       settings.level_floor * np.maximum(np.abs(course), abs(course.mean())))
    # The timing looks at two cycles, so few cycles give few independent values: widen for that.
    independent = len(settled) / (2 * UPDATES)
    timing = max(settings.timing_sigmas * scatter_of_timing * (1 + 1 / np.sqrt(2 * independent)),
                 settings.timing_floor)
    phase = (tracker.phase + (len(stored) - end) / tracker.period) % 1.0
    return Learned(course, tracker.period * average, phase, level,
                   timing if timing <= settings.timing_limit else np.inf)


def outside(folded, learned):
    """Share of the bins that leave the course. Steep bins say more about timing: not counted."""
    course = learned.course
    near = np.stack([np.roll(course, -1), course, np.roll(course, 1)])
    flat = near.max(axis=0) - near.min(axis=0) <= learned.level_limit
    if flat.sum() < len(course) / 4:
        flat[:] = True
    return np.mean(np.abs(folded - course)[flat] > learned.level_limit[flat])


def watch(values, start, learned, settings=Settings()):
    """Notices (sample index, kind) for the values from `start` on."""
    tracker = Tracker(learned.course, learned.period, learned.phase, settings)
    updates, _ = follow(tracker, values, start)
    need = {"timing": 2, "level": UPDATES, "lost": 2 * UPDATES}
    run = dict.fromkeys(need, 0)
    calm = dict.fromkeys(need, 0)
    active = dict.fromkeys(need, False)
    notices, last_timing = [], -10 ** 9
    for number, u in enumerate(updates):
        lost = u.correlation < settings.lost_match
        timing = not lost and abs(u.timing) > learned.timing_limit
        if timing:
            last_timing = number
        # Right after a jump the fold mixes both timings, so its level says nothing yet.
        level = number - last_timing > UPDATES and outside(u.folded, learned) >= settings.level_bins
        for kind, now in (("timing", timing), ("level", level), ("lost", lost)):
            run[kind] = run[kind] + 1 if now else 0
            calm[kind] = 0 if now else calm[kind] + 1
            if active[kind] and calm[kind] >= 2 * UPDATES:
                active[kind] = False
            if not active[kind] and run[kind] >= need[kind]:
                active[kind] = True
                notices.append((u.at, kind))
    return notices


# ------------------------------------------------------- models for comparison

def count_events(bad, near):
    """Starts of events: a window outside the trigger, ended by two quiet windows or after 30 s."""
    starts, index = [], 0
    hits = np.flatnonzero(bad)
    while True:
        place = np.searchsorted(hits, index)
        if place == len(hits):
            return starts
        begin = int(hits[place])
        starts.append(begin)
        quiet, index = 0, begin + 1
        while index < len(bad) and quiet < 2 and index - begin < 30:
            quiet = 0 if near[index] else quiet + 1
            index += 1


def band(values, k=3.0):
    spread = robust_sigma(values)
    low, high = np.quantile(values, [0.01, 0.99])
    return low, high, k * spread


def flat_events(values, start, k=3.0, horizon=3600, block=600):
    learned = values[max(0, start - horizon):start]
    bad, near = np.zeros(len(values), bool), np.zeros(len(values), bool)
    for first in range(start, len(values), block):
        part = values[first:first + block]
        low, high, margin = band(learned, k)
        bad[first:first + block] = (part > high + margin) | (part < low - margin)
        outer = (part > high + margin / 2) | (part < low - margin / 2)
        near[first:first + block] = outer
        learned = np.concatenate([learned, part[~outer]])[-horizon:]
    return count_events(bad, near)


def fit_sine(times, values, frequency):
    design = np.column_stack([np.ones_like(times), np.cos(2 * np.pi * frequency * times),
                              np.sin(2 * np.pi * frequency * times)])
    solution, *_ = np.linalg.lstsq(design, values, rcond=None)
    residual = values - design @ solution
    total = np.sum((values - values.mean()) ** 2)
    return solution, 1 - residual @ residual / total if total > 0 else 0.0


def frozen_events(values, start, k=3.0):
    """Port of learnCycle() in tools/xyz-live.html for one channel. None: no cycle, fixed band."""
    times, learned = np.arange(start, dtype=float), values[:start]
    keep = np.abs(learned - np.median(learned)) <= 4 * robust_sigma(learned)
    times, learned = times[keep], learned[keep]
    low, step = 2 / start, 1 / (10 * start)
    centered = learned - learned.mean()

    def quality(frequencies):
        result = []
        for part in np.array_split(frequencies, max(1, len(frequencies) // 64)):
            wave = np.exp(-2j * np.pi * part[:, None] * times)
            result.append(np.abs(wave @ centered))
        return np.concatenate(result)

    grid = np.arange(low, 1 / 12, step)
    best = grid[np.argmax(quality(grid))]
    fine = np.arange(max(low, best - step), min(1 / 12, best + step), step / 10)
    best = fine[np.argmax(quality(fine))]
    solution, share = fit_sine(times, learned, best)
    if share < 0.6:
        return None

    def predict(at, s):
        return s[0] + s[1] * np.cos(2 * np.pi * best * at) + s[2] * np.sin(2 * np.pi * best * at)

    residual = learned - predict(times, solution)
    tolerance = 4 * max(robust_sigma(residual), abs(solution[0]) * 0.003)
    keep = np.abs(residual - np.median(residual)) <= tolerance
    solution, share = fit_sine(times[keep], learned[keep], best)
    if share < 0.6:
        return None
    residual = learned[keep] - predict(times[keep], solution)
    middle = np.median(residual)
    spread = max(robust_sigma(residual), abs(solution[0]) * 0.003)
    width = np.quantile(np.abs(residual - middle), 0.98)
    distance = np.abs(values - predict(np.arange(len(values), dtype=float), solution) - middle)
    bad, near = distance > width + k * spread, distance > width + k * spread / 2
    bad[:start] = near[:start] = False
    return count_events(bad, near)


# -------------------------------------------------------------- computed series

def course_value(kind, phase):
    phase = phase % 1.0
    if kind == "sine":
        return 1 + 0.08 * np.sin(2 * np.pi * phase)
    if kind == "onoff":
        return np.interp(phase, [0, 0.04, 0.40, 0.44, 1], [0.3, 1.0, 1.0, 0.3, 0.3])
    if kind == "steps":
        return np.interp(phase, [0, 0.03, 0.3, 0.33, 0.7, 0.73, 1], [0.6, 1.0, 1.0, 1.3, 1.3, 0.6, 0.6])
    raise ValueError(kind)


def scatter(count, rng, sigma=0.02, neighbour=0.5):
    noise = rng.normal(size=count + 50)
    out = np.empty_like(noise)
    last = 0.0
    for i, value in enumerate(noise):
        last = out[i] = neighbour * last + value
    return sigma * np.sqrt(1 - neighbour ** 2) * out[50:]


def series(kind, period, jitter, learn_s, watch_s, rng, change=None, size=None,
           wander=0.01, slow_level=0.03):
    """RMS values and the index of the change (None: healthy). The change starts on a random phase;
    `size` is the jump in cycles (0.25) or the level factor (1.2)."""
    count = learn_s + watch_s
    times = np.arange(count, dtype=float)
    speed = 1 + wander * np.sin(2 * np.pi * times / 21600 + rng.uniform(0, 2 * np.pi))
    phase = np.cumsum(1 / (period * speed)) + rng.uniform()
    # Every cycle runs at its own speed.
    cycles = int(phase[-1] * 1.5) + 100
    lengths = np.maximum(0.2, 1 + jitter * rng.normal(size=cycles))
    borders = np.concatenate([[0], np.cumsum(lengths)])
    phase = np.interp(phase, borders, np.arange(cycles + 1.0))
    at = None
    level = np.ones(count)
    if change:
        at = learn_s + int((5 + rng.uniform()) * period)
        if change == "timing":
            phase = phase + (0.25 if size is None else size) * (times >= at)
        elif change == "level":
            level = np.where(times >= at, 1.2 if size is None else size, 1.0)
    slow = 1 + slow_level * np.sin(2 * np.pi * times / 32400 + rng.uniform(0, 2 * np.pi))
    return course_value(kind, phase) * level * slow * (1 + scatter(count, rng)), at


def irregular(kind, learn_s, watch_s, rng):
    count = learn_s + watch_s
    if kind == "scatter 25 %":
        return series("onoff", 180, 0.25, learn_s, watch_s, rng)[0]
    if kind == "random pauses":
        value, place = np.full(count, 0.3), 0
        while place < count:
            value[place:place + 60] = 1.0
            place += 60 + int(rng.exponential(120))
        return value * (1 + scatter(count, rng))
    if kind == "no cycle":
        return 1 + scatter(count, rng, 0.05, 0.9)
    if kind == "slow wander":
        return 1 + scatter(count, rng, 0.1, 0.995) + scatter(count, rng)
    raise ValueError(kind)


IRREGULAR = ("scatter 25 %", "random pauses", "no cycle", "slow wander")
