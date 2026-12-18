"""Candidate rise thresholds for baseline v2 stage A and a window replay of the monitor.

Only the rise side is modelled: 1 s window values, no drop triggers and no 100 ms fast path.
The fast path compares chunk peaks with the peak trigger, so the peak channels stand in for it.
See docs/firmware/impact-threshold-study.md for the rules and their assumptions.
"""
from dataclasses import dataclass
import math

import numpy as np

FLOORS = (0.1, 0.5, 6.0)  # RMS, peak, kurtosis, as in the firmware defaults
FEATURES = len(FLOORS)
HORIZON = 3600
MIN_LEARNED = 30
RECOMPUTE_EVERY = 10
APPLY_DELAY = 2
POST_S = 2
MAX_S = 30
GAPS = 63  # longest gap between impact windows that the gap gate can learn, in windows
GAP_MIN_COUNT = 8
GAP_SHARE = 0.05


@dataclass(frozen=True)
class Rule:
    q: float = 0.99  # upper quantile
    k: float = 3.0  # margin in spreads
    tail_gain: float = 0.0  # gain on Q95 - Q80, gated as in the stage-a-threshold replay
    gpd: bool = False  # generalised Pareto fit to the excesses over Q90
    z: float = 0.0  # impact cluster: margin in standard deviations of log values, 0 = off
    gap: bool = False  # judge impact windows at unexpected times against the quiet body
    tol: int = 0  # extra windows of tolerance around the learned gaps
    gate: float = 6.0  # cluster = values more than this many spreads above the center
    min_count: int = 8  # cluster members needed before the cluster threshold applies
    end: float = 0.75  # end line as a share of the cluster margin
    domain: str = "auto"  # what is taken as log-normal: "raw" value, "excess" over the
    # center, or "auto": the excess energy for RMS and the raw value for peak and kurtosis
    misses: int = 0  # missed impacts in a row that the gap gate bridges
    run: bool = False  # sustained-rise test against the quiet body
    two_point: bool = True  # spread from the +1 and +2 sigma quantiles, the larger one
    recur: int = 0  # impact windows above the impact end line that are learned once this
    # many lie within the horizon; also the rank from the top of the anchor value. 0 = off
    anchor: float = 0.0  # margin of the lines beyond that anchor, as a share of its log
    # distance from the cluster median


RULES = {
    "stage_a": Rule(),
    "q999_k10": Rule(q=0.999, k=10),
    "tail2": Rule(tail_gain=2),
    "gpd": Rule(gpd=True),
    "cluster_raw_z4": Rule(z=4, domain="raw"),
    "cluster_excess_z4": Rule(z=4, domain="excess"),
    "cluster_z3": Rule(z=3),
    "cluster_z35": Rule(z=3.5),
    "cluster_z4": Rule(z=4),
    "cluster_z5": Rule(z=5),
    "cluster_z4_run_v1": Rule(z=4, run=True, two_point=False),  # first frozen rule
    "cluster_z4_run_v2": Rule(z=4, run=True),  # rule of the second confirmation round
    "cluster_z4_run": Rule(z=4, run=True, recur=3, anchor=0.25),
    "cluster_z3_run": Rule(z=3, run=True, recur=3, anchor=0.25),
    "gap_z4_run": Rule(z=4, run=True, gap=True, misses=2),
    "gap_z4_tol1_run": Rule(z=4, run=True, gap=True, misses=2, tol=1),
}
RUN_MARGIN = 2  # windows beyond the longest learned run above the body trigger


def quantile(ordered, q):
    """numpy `linear` quantile of sorted values."""
    position = (len(ordered) - 1) * q
    lower = int(position)
    if lower + 1 >= len(ordered):
        return float(ordered[-1])
    return float(ordered[lower] + (position - lower) * (ordered[lower + 1] - ordered[lower]))


def cluster_margin(z, count):
    """Margin in standard deviations for a cluster of `count` values.

    The cluster median and its upper quantiles are uncertain for a small cluster, so the
    margin grows. The form is the first-order step from a normal to a t quantile; the factor
    was set by simulation on the one-point spread estimate, whose mean exceedance it keeps
    within about three times the nominal one from 24 impacts on. With the final estimate, the
    larger of two, the mean exceedance is 0.3 to 0.7 times the nominal one (test_rules.py
    checks both)."""
    return z * (1 + (z * z + 1) / count)


def pareto_level(ordered, crossings=1e-4):
    """Level that a generalised Pareto fit to the excesses over Q90 expects to be exceeded in
    `crossings` of the windows. Method of moments, shape limited to +-0.4."""
    u = quantile(ordered, 0.9)
    excess = ordered[ordered > u] - u
    if len(excess) < 10 or excess.var() == 0:
        return -math.inf
    shape = float(np.clip(0.5 * (1 - excess.mean() ** 2 / excess.var()), -0.4, 0.4))
    scale = excess.mean() * (1 - shape)
    log_ratio = math.log(len(excess) / len(ordered) / crossings)
    return u + scale * (math.expm1(shape * log_ratio) / shape if abs(shape) > 1e-6 else log_ratio)


def fit_channel(values, floor, rule, feature=1):
    """Thresholds of one channel from its learned set.

    Returns (trigger, end, body trigger, body end, split, cluster size). Without an impact
    cluster the body lines equal the ordinary ones and the split is infinite."""
    ordered = np.sort(np.asarray(values, dtype=float))
    count = len(ordered)
    center = quantile(ordered, 0.5)
    spread = 1.4826 * float(np.median(np.abs(ordered - center)))
    hi = quantile(ordered, rule.q)
    margin = rule.k * spread
    if rule.tail_gain:
        q80 = quantile(ordered, 0.8)
        if q80 - center > 6 * spread:
            margin += rule.tail_gain * (quantile(ordered, 0.95) - q80)
    on = max(hi + margin, floor)
    off = max(hi + margin / 2, 0.8 * floor)
    if rule.gpd:
        level = pareto_level(ordered)
        if level > on:
            on, off = level, max(off, (hi + level) / 2)
    body_on, body_off, split, members = on, off, math.inf, 0
    if rule.z:
        cut = center + rule.gate * spread
        members = count - int(np.searchsorted(ordered, cut, side="right"))
        if members >= max(rule.min_count, (1 - rule.q) * count) and cut > 0:
            share = members / count
            middle = quantile(ordered, 1 - share / 2)  # median of the cluster
            upper = quantile(ordered, 1 - 0.1587 * share)  # its +1 sigma quantile
            # The impact strength is taken as log-normal. An impact adds its energy to
            # the background, so for RMS the excess energy follows the strength. The peak of
            # a window with an impact is the impact itself, and kurtosis saturates, which
            # makes the raw fit cautious.
            domain = rule.domain if rule.domain != "auto" else ("energy" if feature == 0
                                                                else "raw")
            base = {"raw": 0.0, "excess": center, "energy": center * center}[domain]
            power = 2 if domain == "energy" else 1
            part = middle ** power - base
            sigma = math.log((upper ** power - base) / part)
            if rule.two_point:  # a minority of much harder impacts hides from +1 sigma
                top = quantile(ordered, 1 - 0.02275 * share)  # +2 sigma quantile
                sigma = max(sigma, math.log((top ** power - base) / part) / 2)
            reach = cluster_margin(rule.z, members) * sigma
            stop = rule.end * reach
            if rule.anchor:
                # The lines enclose what recurred: the value that `recur` learned windows
                # reached. A strength group that is too rare for the quantiles above, or that
                # was learned after it recurred, then stays inside the end line.
                grow = math.log(max((ordered[-rule.recur] ** power - base) / part, 1.0))
                reach = max(reach, (1 + rule.anchor) * grow)
                stop = max(stop, (1 + rule.anchor / 2) * grow)
            body_hi = quantile(ordered, rule.q * (1 - share))
            body_on = max(body_hi + rule.k * spread, floor)
            body_off = max(body_hi + rule.k * spread / 2, 0.8 * floor)
            on = max(on, (base + part * math.exp(reach)) ** (1 / power))
            off = max(off, (base + part * math.exp(stop)) ** (1 / power))
            split = cut
    return on, off, body_on, body_off, split, members


class Band:
    """Thresholds of all channels. Channel c has the floor of feature c % 3."""

    def __init__(self, sets, rule, floors=FLOORS):
        lines = np.array([fit_channel(values, floors[c % FEATURES], rule, c % FEATURES)
                          for c, values in enumerate(sets)])
        self.on, self.off, self.body_on, self.body_off, self.split, self.members = lines.T

    def longest_runs(self, rows):
        """Longest run of windows above the body trigger, per channel."""
        best = run = np.zeros(rows.shape[1], int)
        for above in rows > self.body_on:
            run = np.where(above, run + 1, 0)
            best = np.maximum(best, run)
        return best

    def high(self, rows):
        """Windows that belong to the impact cluster of at least one channel."""
        return (rows > self.split).any(axis=-1)


class Gaps:
    """Gaps between impact windows, in windows. An impact window is expected when an earlier
    impact window lies one of the usual gaps back, so one stray window cannot shift a phase."""

    def __init__(self, tol, misses):
        self.tol, self.misses = tol, misses
        self.reset()

    def reset(self):
        self.counts = np.zeros(GAPS + 1, int)
        self.bits = 0  # bit g - 1 is set when the window g back was an impact window
        self.mask = 0

    def add(self, high):
        if high and self.bits:
            self.counts[(self.bits & -self.bits).bit_length()] += 1
            if self.counts.sum() >= 2048:  # forget slowly: halve the counts
                self.counts //= 2
        self.bits = ((self.bits << 1) | int(high)) & ((1 << GAPS) - 1)

    def update(self):
        total = int(self.counts.sum())
        self.mask = 0
        if total < GAP_MIN_COUNT:
            return
        for gap in np.flatnonzero(self.counts >= max(3, GAP_SHARE * total)):
            for multiple in range(1, self.misses + 2):  # bridge impacts too weak to see
                for g in range(max(1, multiple * gap - self.tol),
                               min(GAPS, multiple * gap + self.tol) + 1):
                    self.mask |= 1 << (g - 1)

    def expected(self):
        """True when the gate is off or an impact in the next window fits a learned gap."""
        return not self.mask or bool(self.bits & self.mask)


def replay(rows, rule, learn, fixed=False, floors=FLOORS, probes=None, probe=None):
    """Replays window rows of shape (windows, channels) through the stage A monitor.

    Every finite window is learned until `learn` windows are in. After arming, in continuous
    mode, a channel learns the values inside its end line, the band is recomputed every 10
    learned windows and applies two windows later, and it is held during an event. An event
    starts when a channel exceeds its trigger and ends after two windows in a row inside all
    end lines or after 30 windows. `probes` is a set of window numbers; `probe(row)` returns
    variants of a row with an added impact, and each variant is judged against the lines in
    force without changing the replay.

    With `rule.run`, a channel with an impact cluster also triggers when it stays above its
    body trigger for RUN_MARGIN windows longer than the longest such run it has learned.

    With `rule.recur`, in continuous mode, a value of a channel with an impact cluster that
    lies above its end line outside a running event is kept as pending. Once `recur` pending
    values are younger than the horizon they are learned and the band is recomputed.

    Returns a dict with the first armed window, the event starts as (window, channel, True for
    a sustained-rise start), and per probed window (window, expected flag, hit per variant)."""
    rows = np.asarray(rows, dtype=float)
    if rows.ndim != 2 or not np.isfinite(rows).all() or (rows < 0).any():
        raise ValueError("expected finite, nonnegative window rows")
    channels = rows.shape[1]
    target = max(learn, MIN_LEARNED)
    sets = [[] for _ in range(channels)]
    gaps = Gaps(rule.tol, rule.misses) if rule.gap else None
    band = job = None
    armed_at = None
    learned = since_request = basis = 0
    in_event = False
    quiet = length = 0
    starts, probed = [], []
    runs = longest = np.zeros(channels, int)
    held = None  # channel of a sustained-rise event
    pending = [[] for _ in range(channels)]  # (window, value) above the impact end line
    adopt = False
    for i, row in enumerate(rows):
        if job and i >= job[0] and not in_event:
            band, basis, job = job[1], job[2], None
            if gaps and armed_at is None:  # while learning every window is in the set
                gaps.reset()
                for flag in band.high(rows[:i]):
                    gaps.add(flag)
            if gaps:
                gaps.update()
            if armed_at is None:
                longest = band.longest_runs(rows[:i])
            if armed_at is None and basis >= target:
                armed_at = i
        armed = armed_at is not None
        if armed and rule.recur and not fixed and not in_event:
            for c in np.flatnonzero((row > band.off) & np.isfinite(band.split)):
                pending[c] = [p for p in pending[c] if p[0] > i - HORIZON] + [(i, row[c])]
                if len(pending[c]) >= rule.recur:
                    sets[c].extend(value for _, value in pending[c])
                    pending[c] = []
                    adopt = True
        if band is not None:
            body = gaps is not None and not gaps.expected()
            on, off = (band.body_on, band.body_off) if body else (band.on, band.off)
            ended = np.where(row > band.body_on, 0, runs)  # runs that end with this window
            runs = np.where(row > band.body_on, runs + 1, 0)
            sustained = rule.run and bool(((runs >= longest + RUN_MARGIN)
                                           & np.isfinite(band.split)).any())
        if armed and in_event:
            if held is not None:  # a sustained rise ends at the body end line of its channel
                off = off.copy()
                off[held] = band.body_off[held]
            quiet = quiet + 1 if (row <= off).all() else 0
            length += 1
            in_event = quiet < POST_S and length < MAX_S
        elif armed and ((row > on).any() or sustained):
            rise = bool((row > on).any())
            starts.append((i, int(np.argmax(row / on if rise else runs - longest)), not rise))
            in_event, quiet, length = True, 0, 1
            held = None if rise else starts[-1][1]
        else:
            if band is not None and not (armed and fixed):
                longest = np.maximum(longest, ended)
            if armed and probes is not None and i in probes:
                probed.append((i, not body, (probe(row) > on).any(axis=1)))
            if not (armed and fixed):
                keep = row <= off if armed else np.ones(channels, bool)
                for c in np.flatnonzero(keep):
                    sets[c].append(row[c])
                if keep.any():
                    learned += 1
                    since_request += 1
                if job is None and (since_request >= RECOMPUTE_EVERY or adopt
                                    or (not armed and learned >= target > basis)):
                    adopt = False
                    job = (i + APPLY_DELAY, Band([s[-HORIZON:] for s in sets], rule, floors),
                           learned)
                    since_request = 0
        if gaps and band is not None:
            gaps.add(band.high(row))
    return {"armed_at": armed_at, "starts": starts, "probed": probed, "windows": len(rows)}
