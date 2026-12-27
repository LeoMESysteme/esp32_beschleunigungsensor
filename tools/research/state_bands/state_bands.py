"""One band per operating state on 1 s RMS values, beside the single band of the firmware.

PC study, see PROTOCOL.md. Nothing here runs in the firmware.
"""
import dataclasses
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "load_cycle"))
import load_cycle as lc                                                     # noqa: E402

HORIZON = 3600          # windows kept per level
BLOCK = 600             # windows between two computations of the bands
EPISODE_GAP = 3600      # seconds


@dataclasses.dataclass(frozen=True)
class Settings:
    k: float = 3.0
    offset: float = 0.03        # share of the 99 % quantile added before the logarithm
    bin_width: float = 0.01     # of the logarithm
    smooth: float = 0.025       # smallest width of the histogram filter
    steady_span: int = 3        # windows before and after that are compared
    steady_sigmas: float = 5.0  # a larger difference marks a transition
    steady_floor: float = 0.05
    valley: float = 0.3         # share of the smaller peak
    least_share: float = 0.02
    most_levels: int = 4
    run_factor: float = 1.5
    least_run: int = 3
    margin_floor: float = 0.06  # of the logarithm, about 6 %


@dataclasses.dataclass
class Learned:
    offset: float
    levels: list            # logarithmic values of each level, newest last
    allowed_run: int        # windows outside every band


def steady(logs, settings):
    """Windows whose neighbours before and after lie on the same level."""
    span = settings.steady_span
    padded = np.pad(logs, span, mode="edge")
    total = np.concatenate([[0.0], np.cumsum(padded)])
    means = (total[span:] - total[:-span]) / span
    change = np.abs(means[span + 1:] - means[:-span - 1])
    noise = lc.robust_sigma(np.diff(logs)) / np.sqrt(2)
    return change <= max(settings.steady_sigmas * noise * np.sqrt(2 / span), settings.steady_floor)


def find_levels(logs, settings):
    """Limits (low, high) of each level on the logarithmic scale; rare levels are left out."""
    noise = lc.robust_sigma(np.diff(logs)) / np.sqrt(2)
    width = max(settings.smooth, noise) / settings.bin_width
    first = logs.min() - 5 * width * settings.bin_width
    count = int((logs.max() - first) / settings.bin_width + 5 * width) + 2
    histogram = np.bincount(((logs - first) / settings.bin_width).astype(int), minlength=count).astype(float)
    reach = np.arange(-int(4 * width), int(4 * width) + 1)
    kernel = np.exp(-0.5 * (reach / width) ** 2)
    density = np.convolve(histogram, kernel / kernel.sum(), mode="same")
    inner = np.arange(1, len(density) - 1)
    peaks = list(inner[(density[inner] > density[inner - 1]) & (density[inner] >= density[inner + 1])])
    while len(peaks) > 1:
        valleys = [a + int(np.argmin(density[a:b])) for a, b in zip(peaks, peaks[1:])]
        cuts = [0, *valleys, len(density)]
        depth = [density[v] / min(density[a], density[b]) for v, a, b in zip(valleys, peaks, peaks[1:])]
        worst = int(np.argmax(depth))
        if depth[worst] <= settings.valley:
            return [(first + settings.bin_width * a, first + settings.bin_width * b) for a, b in zip(cuts, cuts[1:])
                    if histogram[a:b].sum() >= settings.least_share * len(logs)]
        del peaks[worst if density[peaks[worst]] < density[peaks[worst + 1]] else worst + 1]
    return [(-np.inf, np.inf)]


def bands(levels, settings):
    """Per level: low and high quantile and the margin outside them."""
    limits = [lc.band(level, settings.k) for level in levels]
    return [(low, high, max(margin, settings.margin_floor)) for low, high, margin in limits]


def outside(logs, limits, share=1.0):
    result = np.ones(len(logs), bool)
    for low, high, margin in limits:
        result &= (logs > high + share * margin) | (logs < low - share * margin)
    return result


def runs(bad):
    """First and last window of each run outside; a single window inside does not end a run."""
    places = np.flatnonzero(bad)
    if not len(places):
        return []
    parts = np.split(places, np.flatnonzero(np.diff(places) > 2) + 1)
    return [(int(p[0]), int(p[-1])) for p in parts]


def learn(values, settings=Settings()):
    """Levels, bands and the longest transition, or None for a machine with a single level."""
    offset = settings.offset * np.quantile(values, 0.99)
    logs = np.log(values + offset)
    calm = steady(logs, settings)
    if calm.sum() < 0.2 * len(logs):
        return None
    found = find_levels(logs[calm], settings)
    if not 2 <= len(found) <= settings.most_levels:
        return None
    levels = [logs[calm][(logs[calm] >= low) & (logs[calm] < high)][-HORIZON:] for low, high in found]
    longest = max((last - first + 1 for first, last in runs(outside(logs, bands(levels, settings)))), default=0)
    return Learned(offset, levels, max(settings.least_run, int(np.ceil(settings.run_factor * longest))))


def watch(values, start, learned, settings=Settings()):
    """Windows from `start` on at which a run outside every band has become too long."""
    logs = np.log(np.maximum(values[start:], 0) + learned.offset)
    levels = [level.copy() for level in learned.levels]
    bad = np.zeros(len(logs), bool)
    for first in range(0, len(logs), BLOCK):
        part = logs[first:first + BLOCK]
        limits = bands(levels, settings)
        bad[first:first + BLOCK] = outside(part, limits)
        for i, limit in enumerate(limits):
            levels[i] = np.concatenate([levels[i], part[~outside(part, [limit], 0.5)]])[-HORIZON:]
    # The first window outside from the limit on: only then is it known that the run goes on.
    return [start + first + learned.allowed_run + int(np.argmax(bad[first + learned.allowed_run:last + 1]))
            for first, last in runs(bad) if last - first + 1 > learned.allowed_run]


def episodes(hits, gap=EPISODE_GAP):
    """First window of each group of hits that lie less than `gap` windows apart."""
    hits = np.asarray(hits, int)
    return hits[np.insert(np.diff(hits) >= gap, 0, True)].tolist() if len(hits) else []


# -------------------------------------------------------------- computed series

LEVELS = {"onoff": (0.3, 1.0), "steps": (0.6, 1.0, 1.3), "pauses": (0.3, 1.0), "compressor": (0.1, 0.6, 1.0),
          "rare": (0.3, 1.0, 2.0)}
SINGLE = ("sine", "scatter", "wander")


def demand(kind, count, rng):
    """Courses of machines that switch on demand, with ramps of 3 s."""
    course, place = np.empty(count), 0
    next_rare = rng.exponential(21600)
    while place < count:
        if kind == "pauses":
            parts = [(1.0, 60), (0.3, 5 + int(rng.exponential(120)))]
        elif kind == "compressor":
            parts = [(1.0, int(rng.uniform(80, 120))), (0.6, int(rng.uniform(300, 500))), (0.1, 5 + int(rng.exponential(1200)))]
        else:
            parts = [(1.0, 60), (0.3, 5 + int(rng.exponential(120)))]
            if place > next_rare:
                parts.append((2.0, 300))
                next_rare = place + rng.exponential(21600)
        for value, length in parts:
            course[place:place + length] = value
            place += length
    return np.convolve(np.pad(course, 1, mode="edge"), np.ones(3) / 3, mode="valid")


def series(kind, period, jitter, start, watch_s, rng, level=None, size=1.2):
    """Values and the window of the change (None: healthy). `level` is the number of the level that rises."""
    count = start + watch_s
    if kind == "sine":
        return lc.series("sine", period, jitter, start, watch_s, rng)[0], None
    if kind == "scatter":
        return 1 + lc.scatter(count, rng, 0.05, 0.9), None
    if kind == "wander":
        return 1 + lc.scatter(count, rng, 0.1, 0.995) + lc.scatter(count, rng), None
    if kind in ("onoff", "steps"):
        # The generator of the load-cycle study without its scatter: the course is needed to know the level.
        noise = lc.scatter
        lc.scatter = lambda number, _: np.zeros(number)
        try:
            course, _ = lc.series(kind, period, jitter, start, watch_s, rng, slow_level=0.0)
        finally:
            lc.scatter = noise
    else:
        course = demand(kind, count, rng)
    at = None
    if level is not None:
        at = start + int(rng.uniform(5, 6) * period)
        nearest = np.argmin(np.abs(course[:, None] - np.array(LEVELS[kind])), axis=1)
        course = np.where((nearest == level) & (np.arange(count) >= at), size * course, course)
    slow = 1 + 0.03 * np.sin(2 * np.pi * np.arange(count) / 32400 + rng.uniform(0, 2 * np.pi))
    values = course * slow * (1 + lc.scatter(count, rng))
    return (values, at) if level is None else (values, at, nearest == level)


def visits_end(member, at, visits=6):
    """Last window of the sixth visit of a level from `at` on, or of the last one; None without a visit."""
    inside = np.flatnonzero(member[at:])
    if not len(inside):
        return None
    ends = np.append(inside[np.flatnonzero(np.diff(inside) > 1)], inside[-1])
    return at + int(ends[min(visits, len(ends)) - 1])
