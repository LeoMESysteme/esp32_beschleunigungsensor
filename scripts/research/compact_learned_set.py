"""Compact learned set for baseline v2: candidate structures and their evaluation.

Research only. Stage A keeps up to 86,400 float32 window values per channel in PSRAM
(`learned_ring` in main/monitor.cpp, 3.1 MB for 9 channels) and selects center (median),
spread (1.4826 x MAD), lo and hi (quantiles 1 - q and q) from the last `horizon` values. This
module models smaller structures that answer the same four numbers, and measures how far their
band and their trigger decisions move against the exact computation.

Every candidate defines its learned set as a list of float32 values that both the firmware and
`events.py` can rebuild bit for bit from integer state (counts, ranks) and float32 arithmetic.
The band is then `events.band_stats` of that list, so the firmware selection algorithm stays
the same; the firmware may select from the compact state directly instead of materialising it.

Run from the repository root (needs NumPy only):

    python -m scripts.research.compact_learned_set --recordings PATH [--json OUT] [--every 900]

PATH is the folder with the local recordings (docs/lokal/aufnahmen). Synthetic 24 h series are
built from the quiet recordings in it, because no 24 h recording exists yet.
"""

import argparse
from collections import deque
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts import capture_xyz, events, window_stats  # noqa: E402

F32 = np.float32
RING = events.RING_WINDOWS  # 24 h of 1 s windows
CHANNELS = events.CHANNELS
FLOORS = np.tile(np.asarray(events.Settings().floor, F32), 3)
KIB = 1024
PSRAM_CYCLES_PER_OP = 20  # rough cost of one element step on PSRAM data, see cpu_estimate()
CPU_HZ = 240e6


# ---- Log-spaced bins from the float32 bit pattern -------------------------------------------
# A positive float32 is 1.m x 2^e. Its bits shifted right by (23 - sub_bits) keep the exponent
# and the top `sub_bits` mantissa bits: 2^sub_bits bins per octave, each at most 2^-sub_bits
# of its lower edge wide. The index needs no log(), is the same in C and NumPy and covers the
# whole float range. With sub_bits <= 8 it fits in uint16.

def bin_index(values, sub_bits):
    """Bin of each value. Values <= 0 (and -0) go to bin 0; channel values are never negative."""
    v = np.asarray(values, F32)
    v = np.where(v > 0, v, F32(0)).astype(F32)
    return (v.view(np.uint32) >> np.uint32(23 - sub_bits)).astype(np.uint32)


def bin_bounds(index, sub_bits):
    shift = np.uint32(23 - sub_bits)
    index = np.asarray(index, np.uint32)
    lower = (index << shift).view(F32)
    upper = ((index + np.uint32(1)) << shift).view(F32)
    return lower, upper


def expand_bins(index, counts, sub_bits, spread=True):
    """The float32 values a histogram stands for, sorted.

    spread: the n values of a bin sit at lower + width x (2j + 1) / 2n, j = 0..n-1, as if they
    were spread evenly over the bin. Otherwise all sit at the bin middle."""
    index = np.asarray(index, np.uint32)
    counts = np.asarray(counts, np.int64)
    keep = counts > 0
    index, counts = index[keep], counts[keep]
    order = np.argsort(index)
    index, counts = index[order], counts[order]
    lower, upper = bin_bounds(index, sub_bits)
    width = (upper - lower).astype(F32)
    total = int(counts.sum())
    if not spread:
        return np.repeat((lower + width * F32(0.5)).astype(F32), counts)
    starts = np.repeat(np.cumsum(counts) - counts, counts)
    j = np.arange(total) - starts
    n = np.repeat(counts, counts)
    frac = (F32(2) * j.astype(F32) + F32(1)) / (F32(2) * n.astype(F32))
    return (np.repeat(lower, counts) + np.repeat(width, counts) * frac.astype(F32)).astype(F32)


def kth_from_bins(index, counts, sub_bits, k):
    """The k-th smallest (0-based) value of expand_bins(spread=True) without expanding: the
    firmware path. O(bins)."""
    order = np.argsort(index)
    index, counts = np.asarray(index)[order], np.asarray(counts, np.int64)[order]
    before = 0
    for bin_, n in zip(index, counts):
        if n and k < before + n:
            lower, upper = bin_bounds(np.array([bin_]), sub_bits)
            j = k - before
            frac = (F32(2) * F32(j) + F32(1)) / (F32(2) * F32(n))
            return F32(lower[0] + F32(upper[0] - lower[0]) * F32(frac))
        before += n
    raise IndexError(k)


def even_pick(count, needed):
    """Ranks of `needed` values spread evenly over `count` sorted values (integer arithmetic)."""
    i = np.arange(needed, dtype=np.int64)
    return (2 * i + 1) * count // (2 * needed)


# ---- Reference statistics ---------------------------------------------------------------------

def exact64(values, q):
    """center, spread, lo, hi in float64: the yardstick of this study."""
    v = np.asarray(values, np.float64)
    q = float(F32(q))
    center = float(np.median(v))
    lo, hi = np.quantile(v, [1.0 - q, q])
    return center, 1.4826 * float(np.median(np.abs(v - center))), float(lo), float(hi)


def firmware32(values, q):
    """The firmware band task on these values (float32 selection, events.band_stats)."""
    return tuple(float(x) for x in events.band_stats(values, q))


# ---- Candidates ---------------------------------------------------------------------------------
# All candidates take values in arrival order with extend() and return the learned set of the
# newest `horizon` values with values(horizon). memory() is the allocation per channel for a
# 24 h capacity; cpu() gives element operations (update, recompute) per channel.

class Float32Ring:
    """Stage A as built: the exact values."""

    name = "float32 ring (stage A)"
    dtype = F32
    value_bytes = 4

    def __init__(self, capacity=RING):
        self.capacity = capacity
        self.ring = np.zeros(capacity, self.dtype)
        self.n = 0

    def extend(self, values):
        values = np.asarray(values, F32)
        positions = (self.n + np.arange(len(values))) % self.capacity
        self.ring[positions] = values.astype(self.dtype)
        self.n += len(values)

    def values(self, horizon):
        count = min(horizon, self.n, self.capacity)
        positions = (self.n - count + np.arange(count)) % self.capacity
        return self.ring[positions].astype(F32)

    def memory(self):
        # the ring plus the shared scratch buffer, counted per channel
        return self.capacity * self.value_bytes + self.capacity * 4 / CHANNELS

    def cpu(self, horizon):
        return 1, 10 * horizon  # copy + 3 nth_element + min_element + |x - c| + nth_element


class Fp16Ring(Float32Ring):
    """IEEE half precision values (numpy float16 rounds to nearest even like the ESP32 cast)."""

    name = "fp16 ring"
    dtype = np.float16
    value_bytes = 2

    def memory(self):
        # positive fp16 bit patterns sort like the values: select on a uint16 scratch
        return self.capacity * 2 + self.capacity * 2 / CHANNELS

    def cpu(self, horizon):
        return 2, 11 * horizon


class LogBinRing:
    """Ring of uint16 bin indices (exact expiry) plus counts per bin for the active horizon."""

    def __init__(self, sub_bits=8, spread=True, horizon=RING, capacity=RING):
        if sub_bits > 8:
            raise ValueError("uint16 indices need sub_bits <= 8")
        self.sub_bits, self.spread = sub_bits, spread
        self.capacity = capacity
        self.ring = np.zeros(capacity, np.uint16)
        self.counts = np.zeros(1 << (8 + sub_bits), np.int64)
        self.horizon = min(horizon, capacity)
        self.n = 0
        self.name = f"log bins 2^{sub_bits}/oct, index ring, {'spread' if spread else 'middle'}"

    def extend(self, values):
        values = np.asarray(values, F32)
        for first in range(0, len(values), self.horizon):
            self._extend(values[first:first + self.horizon])

    def _extend(self, values):
        new = bin_index(values, self.sub_bits)
        positions = (self.n + np.arange(len(new))) % self.capacity
        # the values that leave the horizon: ages n - horizon .. n + len - 1 - horizon
        leaving = np.arange(self.n - self.horizon, self.n + len(new) - self.horizon)
        leaving = leaving[leaving >= 0]
        # oldest leaving values are still in the ring: read them before they are overwritten
        old = self.ring[leaving % self.capacity].astype(np.int64)
        np.subtract.at(self.counts, old, 1)
        self.ring[positions] = new.astype(np.uint16)
        np.add.at(self.counts, new.astype(np.int64), 1)
        self.n += len(new)

    def set_horizon(self, horizon):
        """A horizon change rebuilds the counts from the index ring, O(horizon)."""
        self.horizon = min(horizon, self.capacity)
        count = min(self.horizon, self.n)
        positions = (self.n - count + np.arange(count)) % self.capacity
        self.counts = np.bincount(self.ring[positions].astype(np.int64),
                                  minlength=len(self.counts)).astype(np.int64)

    def histogram(self):
        index = np.flatnonzero(self.counts)
        return index.astype(np.uint32), self.counts[index]

    def values(self, horizon):
        if horizon != self.horizon:
            self.set_horizon(horizon)
        index, counts = self.histogram()
        return expand_bins(index, counts, self.sub_bits, self.spread)

    def memory(self):
        # index ring + dense uint32 counts over 16 octaves (a per-channel range)
        return self.capacity * 2 + 16 * (1 << self.sub_bits) * 4

    def cpu(self, horizon):
        return 4, 6 * 16 * (1 << self.sub_bits) + horizon / 2  # bin scans, MAD walk


class LogBinBlocks:
    """Sparse log-bin histogram per block of `block` learned values; whole blocks expire, the
    oldest block is thinned evenly so the set holds exactly `horizon` values."""

    def __init__(self, sub_bits=8, block=600, capacity=RING):
        self.sub_bits, self.block, self.capacity = sub_bits, block, capacity
        self.blocks = deque(maxlen=math.ceil(capacity / block) + 1)
        self.open = []
        self.n = 0
        self.peak_entries = 0
        self.name = f"log-bin blocks 2^{sub_bits}/oct, {block} values"

    def extend(self, values):
        for value in bin_index(values, self.sub_bits):
            self.open.append(int(value))
            self.n += 1
            if len(self.open) == self.block:
                index, counts = np.unique(np.array(self.open, np.uint32), return_counts=True)
                self.blocks.append((index, counts))
                self.open = []
                entries = sum(len(i) for i, _ in self.blocks)
                self.peak_entries = max(self.peak_entries, entries)

    def values(self, horizon):
        horizon = min(horizon, self.n, self.capacity)
        index, counts = np.unique(np.array(self.open[-horizon:], np.uint32), return_counts=True)
        parts = [expand_bins(index, counts, self.sub_bits)]
        have = min(len(self.open), horizon)
        for index, counts in reversed(self.blocks):
            if have >= horizon:
                break
            block = expand_bins(index, counts, self.sub_bits)
            needed = min(horizon - have, len(block))
            parts.append(block[even_pick(len(block), needed)])
            have += needed
        return np.concatenate(parts).astype(F32)

    def memory_used(self):
        # uint16 index + uint16 count per entry, the open block as raw indices, a dense total
        # (16 octaves, uint32) for O(bins) selection
        return self.peak_entries * 4 + self.block * 2 + 16 * (1 << self.sub_bits) * 4

    def memory(self):
        """Without a cap a block can hold `block` distinct bins."""
        blocks = math.ceil(self.capacity / self.block)
        return blocks * self.block * 4 + self.block * 2 + 16 * (1 << self.sub_bits) * 4

    def cpu(self, horizon):
        return 2, 6 * 16 * (1 << self.sub_bits) + horizon / 2


def knot_ranks(knots, block):
    """Ranks kept per block: Chebyshev spacing, dense in both tails where lo and hi live."""
    j = np.arange(knots)
    ranks = np.rint((block - 1) * (1 - np.cos(np.pi * j / (knots - 1))) / 2).astype(np.int64)
    for i in range(1, knots):
        ranks[i] = max(ranks[i], ranks[i - 1] + 1)
    if ranks[-1] != block - 1:
        raise ValueError("too many knots for the block")
    return ranks


def rebuild_block(knot_values, ranks, block):
    """The `block` sorted float32 values a block summary stands for: the kept order statistics
    themselves, linear in rank between them (float32 arithmetic, as the firmware would)."""
    out = np.empty(block, F32)
    for j in range(len(ranks) - 1):
        r0, r1 = ranks[j], ranks[j + 1]
        x0, x1 = F32(knot_values[j]), F32(knot_values[j + 1])
        steps = np.arange(r1 - r0, dtype=F32)
        frac = (steps / F32(r1 - r0)).astype(F32)
        out[r0:r1] = x0 + F32(x1 - x0) * frac
    out[-1] = knot_values[-1]
    return out


class RankBlocks:
    """Exact float32 values for the newest `raw` windows, older ones as block summaries.

    Every `block` learned values the block is sorted and `knots` of its order statistics are
    kept (exact float32 values, fixed ranks). A horizon up to `raw` is answered exactly. Longer
    horizons take the raw values back to the last block boundary in the raw ring and whole
    blocks before it; the oldest block is thinned evenly to give exactly `horizon` values."""

    def __init__(self, knots=32, block=600, raw=3600, capacity=RING):
        if raw < block:
            raise ValueError("the raw ring must hold a whole block")
        self.knots, self.block, self.raw, self.capacity = knots, block, raw, capacity
        self.ranks = knot_ranks(knots, block) if knots < block else np.arange(block)
        self.ring = np.zeros(raw, F32)
        # The firmware summarises a block when it leaves the raw ring, so it stores only
        # max_blocks(); this model summarises at once and keeps the newer ones too.
        self.summaries = deque(maxlen=self.max_blocks() + math.ceil(raw / block))
        self.n = 0
        self.name = f"rank blocks {knots} of {block}, raw {raw}"

    def max_blocks(self):
        shortest_raw = self.raw - self.block + 1
        return max(1, math.ceil((self.capacity - shortest_raw) / self.block))

    def extend(self, values):
        values = np.asarray(values, F32)
        done = 0
        while done < len(values):
            take = min(len(values) - done, self.block - self.n % self.block)
            chunk = values[done:done + take]
            self.ring[(self.n + np.arange(take)) % self.raw] = chunk
            self.n += take
            done += take
            if self.n % self.block == 0:
                last = self.ring[(self.n - self.block + np.arange(self.block)) % self.raw]
                number = self.n // self.block - 1
                self.summaries.append((number, self.summarise(last)))

    def summarise(self, block_values):
        return np.sort(block_values)[self.ranks].astype(F32)

    def rebuild(self, summary):
        return rebuild_block(summary, self.ranks, self.block)

    def _raw(self, count):
        positions = (self.n - count + np.arange(count)) % self.raw
        return self.ring[positions]

    def values(self, horizon):
        horizon = min(horizon, self.n, self.capacity)
        if horizon <= self.raw:
            return self._raw(horizon)
        first = max(0, -(-(self.n - self.raw) // self.block)) * self.block
        parts = [self._raw(self.n - first)]
        have = self.n - first
        for number, summary in reversed(self.summaries):
            if number >= first // self.block:
                continue  # still in the raw ring
            if have >= horizon:
                break
            block = self.rebuild(summary)
            needed = min(horizon - have, self.block)
            parts.append(block[even_pick(self.block, needed)])
            have += needed
        return np.concatenate(parts).astype(F32)

    def memory(self):
        return self.raw * 4 + self.max_blocks() * self.knots * 4

    def cpu(self, horizon):
        # update: a store, and one sort of `block` values per block (amortised);
        # recompute: sort the raw part, then 8 selections by bisection over value, each about
        # 32 steps of (blocks x log2 knots + log2 raw) comparisons
        if horizon <= self.raw:
            return 1, 10 * horizon
        blocks = math.ceil((horizon - self.raw + self.block) / self.block)
        per_count = blocks * math.log2(self.knots) + math.log2(self.raw)
        update = 1 + math.log2(self.block)
        return update, self.raw * math.log2(self.raw) + 8 * 32 * per_count


class BinBlocks(RankBlocks):
    """Exact float32 values for the newest `raw` windows, older ones as sparse log-bin
    histograms per block of `block` values (uint16 bin, uint16 count per entry).

    A block with more than `cap` distinct bins is coarsened (neighbouring bins merged, one
    sub-bin bit less) until it fits, so the allocation is bounded. Bins are rebuilt with the
    values spread evenly over each bin; the oldest block is thinned evenly."""

    def __init__(self, sub_bits=8, block=3600, raw=3600, cap=320, capacity=RING):
        if block > 65535:
            raise ValueError("uint16 counts")
        self.sub_bits, self.cap = sub_bits, cap
        self.peak_entries = 0
        self.coarsened = 0
        super().__init__(knots=block, block=block, raw=raw, capacity=capacity)
        self.name = f"hybrid: raw {raw} + log-bin blocks of {block}, 2^{sub_bits}/oct, cap {cap}"

    def summarise(self, block_values):
        index = bin_index(block_values, self.sub_bits)
        shift = 0
        bins, counts = np.unique(index, return_counts=True)
        while len(bins) > self.cap:
            shift += 1
            bins, counts = np.unique(index >> np.uint32(shift), return_counts=True)
        self.coarsened += shift > 0
        stored = [len(summary[1]) for _, summary in list(self.summaries)[-self.max_blocks() + 1:]]
        self.peak_entries = max(self.peak_entries, sum(stored) + len(bins))
        return shift, bins.astype(np.uint32), counts

    def rebuild(self, summary):
        shift, bins, counts = summary
        return expand_bins(bins, counts, self.sub_bits - shift)

    def memory(self):
        """The bounded allocation: raw ring and `cap` entries for every stored block."""
        return self.raw * 4 + self.max_blocks() * self.cap * 4

    def memory_used(self):
        return self.raw * 4 + self.peak_entries * 4

    def cpu(self, horizon):
        # update: a store, a bin index and one sort of `block` values per block (amortised);
        # recompute: sort the raw part, merge the block lists into one histogram, then
        # prefix scans for center, lo and hi; the MAD walks outward from the center over
        # half of the values (two pointers, no buffer)
        if horizon <= self.raw:
            return 1, 10 * horizon
        entries = self.max_blocks() * self.cap
        return (2 + math.log2(self.block),
                self.raw * math.log2(self.raw) + 3 * entries * 2 + horizon / 2)


def candidates():
    """The candidate set of the study: (factory, short key)."""
    return [
        (lambda: Float32Ring(), "f32"),
        (lambda: Fp16Ring(), "f16"),
        (lambda: LogBinRing(8, spread=False), "bin8m"),
        (lambda: LogBinRing(8, spread=True), "bin8"),
        (lambda: LogBinRing(7, spread=True), "bin7"),
        (lambda: LogBinBlocks(8, 600), "binblk8"),
        (lambda: RankBlocks(32, 600, 3600), "rank32"),
        (lambda: RankBlocks(32, 600, 600), "rank32r"),
        (lambda: RankBlocks(16, 600, 600), "rank16r"),
        (lambda: RankBlocks(64, 1200, 1200), "rank64r"),
        (lambda: BinBlocks(8, 3600, 3600, 320), "hybrid8"),
        (lambda: BinBlocks(7, 3600, 3600, 192), "hybrid7"),
    ]


# ---- Thresholds and decisions -------------------------------------------------------------------

def thresholds(stats, k, floor, drop=True):
    """on, off, drop_on, drop_off as update_thresholds() computes them (float32)."""
    center, spread, lo, hi = (F32(x) for x in stats)
    k, floor = F32(k), F32(floor)
    margin = F32(k * spread)
    on = max(F32(hi + margin), floor)
    off = max(F32(hi + F32(F32(0.5) * margin)), F32(events.OFF_FLOOR_RATIO * floor))
    if drop and floor > 0 and center >= floor:
        return on, off, F32(lo - margin), F32(lo - F32(F32(0.5) * margin))
    return on, off, F32(-np.inf), F32(-np.inf)


def drop_lines(stats, k):
    """Drop lines without the floor condition, for the band-only comparison."""
    center, spread, lo, hi = (F32(x) for x in stats)
    margin = F32(F32(k) * spread)
    return F32(lo - margin)


# ---- Data ---------------------------------------------------------------------------------------

class LenientSession(capture_xyz.Session):
    """STATS only. The provisional recordings carry an EVENT kind the stage A parser rejects."""

    def _event(self, frame):
        if frame.body[0] != 3:
            super()._event(frame)


def recording_values(path):
    session = LenientSession()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1 << 20):
            session.feed(chunk)
    windows = sorted(session.stats)
    return np.array([events.window_values(window_stats.decode_stats(body))
                     for _, body in windows], F32)


@dataclass
class Case:
    name: str
    values: np.ndarray  # windows x channels, float32
    horizon: int
    learn: int
    admission: str  # "rules": stage A rules with the exact band; "all": every finite value
    synthetic: bool


def tile(base, length, rng, chunk=600):
    """Block bootstrap: random 10 min chunks of the quiet base, so the series does not repeat."""
    out = []
    while sum(len(part) for part in out) < length:
        start = rng.integers(0, len(base) - chunk)
        out.append(base[start:start + chunk])
    return np.concatenate(out)[:length].astype(F32)


def synthetic_cases(base, impacts, rng, length=RING):
    """24 h series built from real quiet windows. Channels: X/Y/Z x RMS, peak, kurtosis."""
    t = np.arange(length) / length
    level = np.array([1, 1, 0] * 3, F32)  # RMS and peak scale with the machine, kurtosis not
    cases = []
    tiled = tile(base, length, rng)
    cases.append(("tiled quiet", tiled))
    drift = tiled * (1 + 0.3 * t[:, None] * level)  # +30 % over the day
    cases.append(("slow drift +30 %/24 h", drift))
    step = tiled * np.where(t[:, None] >= 0.5, 1 + 0.5 * level, 1)  # +50 % at 12 h
    cases.append(("step +50 % at 12 h", step))
    state = np.zeros(length, bool)
    edge, running = 0, False
    while edge < length:  # idle and running stretches of 20 to 60 min
        span = int(rng.integers(1200, 3600))
        state[edge:edge + span] = running
        running = not running
        edge += span
    bimodal = tiled * np.where(state[:, None], 1 + 2 * level, 1)
    bimodal[:, 2::3] += np.where(state, F32(0.3), F32(0))[:, None]
    cases.append(("bimodal idle/running x3", bimodal))
    heavy = tiled.copy()
    hits = rng.random(length) < 0.02  # 2 % impact windows, drawn from the tap recording
    heavy[hits] = impacts[rng.integers(0, len(impacts), hits.sum())]
    cases.append(("heavy tails, 2 % real impacts", heavy))
    energy = (tiled.astype(np.float64) ** 2 * 1e-3).astype(F32)  # band-energy-like, ~1e-6
    cases.append(("tiny energies (x^2 / 1000)", energy))
    return [Case(name, values.astype(F32), RING, 3600, "all", True) for name, values in cases]


def load_cases(folder, rng, synthetic=True):
    folder = Path(folder)
    quiet70 = recording_values(folder / "v2a-quiet-70min.xyz")
    quiet120 = recording_values(folder / "prov-quiet-default-120min.xyz")
    tap = recording_values(folder / "stage3-tap-20261204.xyz")
    median = np.median(tap, axis=0)
    impacts = tap[(tap[:, 1::3] > 3 * median[1::3]).any(axis=1)]
    cases = [
        Case("v2a-quiet-70min, horizon 1 h", quiet70, 3600, 600, "rules", False),
        Case("v2a-quiet-70min, horizon all", quiet70, RING, 600, "rules", False),
        Case("prov-quiet-120min, horizon 1 h", quiet120, 3600, 600, "rules", False),
        Case("prov-quiet-120min, horizon all", quiet120, RING, 600, "rules", False),
    ]
    if synthetic:
        base = np.concatenate([quiet70, quiet120])
        cases += synthetic_cases(base, impacts, rng)
    return cases, len(impacts)


# ---- Evaluation ---------------------------------------------------------------------------------

STATS = ("center", "spread", "lo", "hi")


def evaluate(case, factories, q=0.99, k=3.0, every=900, channels=range(CHANNELS)):
    """Replays one case channel by channel. Every `every` windows the band of each candidate is
    computed from the same learned set (admitted with the stage A band) and the next `every`
    windows are judged with it. Returns per candidate the errors against float64 and the
    decisions that differ from stage A (float32 exact selection)."""
    results = {key: {"err": {s: [] for s in STATS}, "on_shift": [], "drop_shift": [],
                     "spreads": {s: [] for s in STATS}, "flips_floor": 0,
                     "flips_band": 0, "decisions": 0, "memory": 0, "seconds": 0.0}
               for _, key in factories}
    for channel in channels:
        series = case.values[:, channel]
        floor = FLOORS[channel]
        built = [(key, factory()) for factory, key in factories]
        history = []
        size = 0
        learned = 0
        for start in range(0, len(series), every):
            chunk = series[start:start + every]
            armed = learned >= max(case.learn, events.MIN_LEARNED) and size >= events.MIN_LEARNED
            reference = None
            if armed:
                learned_set = np.concatenate(history)[-case.horizon:]
                exact = exact64(learned_set, q)
                reference = firmware32(learned_set, q)
                ref_floor = thresholds(reference, k, floor)
                ref_band = thresholds(reference, k, 0.0)
                ref_drop = drop_lines(reference, k)
                for key, candidate in built:
                    began = time.perf_counter()
                    values = candidate.values(case.horizon)
                    if len(values) != len(learned_set):
                        raise AssertionError(f"{key}: set size {len(values)} != {len(learned_set)}")
                    stats = firmware32(values, q)
                    entry = results[key]
                    entry["seconds"] += time.perf_counter() - began
                    for name, got, want in zip(STATS, stats, exact):
                        entry["err"][name].append(abs(got - want) / max(abs(want), 1e-30))
                        entry["spreads"][name].append(abs(got - want) / max(exact[1], 1e-30))
                    band = thresholds(stats, k, 0.0)
                    entry["on_shift"].append(abs(band[0] - ref_band[0]) / max(exact[1], 1e-30))
                    with_floor = thresholds(stats, k, floor)
                    entry["flips_floor"] += int(np.count_nonzero(
                        ((chunk > with_floor[0]) != (chunk > ref_floor[0]))
                        | ((chunk < with_floor[2]) != (chunk < ref_floor[2]))))
                    drop = drop_lines(stats, k)
                    entry["drop_shift"].append(abs(drop - ref_drop) / max(exact[1], 1e-30))
                    entry["flips_band"] += int(np.count_nonzero(
                        ((chunk > band[0]) != (chunk > ref_band[0]))
                        | ((chunk < drop) != (chunk < ref_drop))))
                    entry["decisions"] += len(chunk)
            finite = chunk[np.isfinite(chunk)]
            if armed and case.admission == "rules":
                _, off, _, drop_off = ref_floor
                finite = finite[(finite <= off) & (finite >= drop_off)]
            if len(finite):
                history.append(finite)
                size = min(size + len(finite), case.horizon)
                for _, candidate in built:
                    candidate.extend(finite)
            learned += len(chunk) if not armed else len(finite)
        for key, candidate in built:
            memory = candidate.memory()
            results[key]["memory"] = max(results[key]["memory"], memory)
            used = getattr(candidate, "memory_used", candidate.memory)()
            results[key]["used"] = max(results[key].get("used", 0), used)
            results[key]["coarsened"] = (results[key].get("coarsened", 0)
                                         + getattr(candidate, "coarsened", 0))
    return results


def summarise(results):
    out = {}
    for key, entry in results.items():
        row = {"memory_kib": entry["memory"] / KIB, "used_kib": entry.get("used", 0) / KIB,
               "coarsened_blocks": entry.get("coarsened", 0), "decisions": entry["decisions"],
               "flips_floor": entry["flips_floor"], "flips_band": entry["flips_band"],
               "seconds": entry["seconds"]}
        for name in STATS:
            errors = np.asarray(entry["err"][name]) if entry["err"][name] else np.zeros(1)
            row[f"{name}_max"] = float(errors.max())
            row[f"{name}_typ"] = float(np.median(errors))
        for name in ("on_shift", "drop_shift"):
            row[name + "_max"] = float(max(entry[name], default=0.0))
        for name in STATS:
            row[name + "_spreads_max"] = float(max(entry["spreads"][name], default=0.0))
        out[key] = row
    return out


def merge(rows):
    """Worst case over cases; typical = largest per-case median; counts are summed."""
    merged = {}
    for summary in rows:
        for key, row in summary.items():
            if key not in merged:
                merged[key] = dict(row)
                continue
            into = merged[key]
            for name, value in row.items():
                if name in ("decisions", "flips_floor", "flips_band", "seconds",
                            "coarsened_blocks"):
                    into[name] += value
                else:
                    into[name] = max(into[name], value)
    return merged


def cpu_estimate(candidate, horizon=RING):
    """(update ops, recompute ops, recompute ms for 9 channels) at PSRAM_CYCLES_PER_OP."""
    update, recompute = candidate.cpu(horizon)
    return update, recompute, recompute * CHANNELS * PSRAM_CYCLES_PER_OP / CPU_HZ * 1e3


def pct(x):
    return f"{100 * x:.3g} %"


def table(merged, factories):
    names = {key: factory().name for factory, key in factories}
    head = ("| Candidate | KiB/ch (24 h) | Recompute, 9 ch | center max/typ | spread max/typ "
            "| lo max/typ | hi max/typ | max shift on / drop | flips (floors) | flips (band only) |")
    lines = [head, "|" + " --- |" * 10]
    for factory, key in factories:
        row = merged[key]
        _, _, ms = cpu_estimate(factory())
        memory = f"{row['memory_kib']:.1f}"
        if abs(row["used_kib"] - row["memory_kib"]) > 0.05:
            memory += f" (used {row['used_kib']:.1f})"
        cells = [names[key], memory, f"~{ms:.0f} ms"]
        for name in STATS:
            cells.append(f"{pct(row[name + '_max'])} / {pct(row[name + '_typ'])}")
        cells += [f"{row['on_shift_max']:.2f} / {row['drop_shift_max']:.2f} spreads",
                  f"{row['flips_floor']} of {row['decisions']}",
                  f"{row['flips_band']} of {row['decisions']}"]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def spread_table(merged, factories):
    """Largest error of center, lo and hi in spreads of the exact band."""
    lines = ["| Candidate | center | lo | hi | spread (relative) |", "|" + " --- |" * 5]
    for factory, key in factories:
        row = merged[key]
        cells = [factory().name] + [f"{row[n + '_spreads_max']:.3f}" for n in ("center", "lo", "hi")]
        cells.append(pct(row["spread_max"]))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--recordings", type=Path, default=ROOT / "docs" / "lokal" / "aufnahmen")
    parser.add_argument("--json", type=Path, help="write all numbers here (keep it outside the repo)")
    parser.add_argument("--every", type=int, default=900, help="windows between band checks")
    parser.add_argument("--quantile", type=float, default=0.99)
    parser.add_argument("--k", type=float, default=3.0)
    parser.add_argument("--no-synthetic", action="store_true")
    parser.add_argument("--only", help="comma-separated candidate keys")
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args(argv)

    factories = candidates()
    if args.only:
        keep = set(args.only.split(","))
        factories = [(f, key) for f, key in factories if key in keep]
    rng = np.random.default_rng(args.seed)
    cases, impacts = load_cases(args.recordings, rng, synthetic=not args.no_synthetic)
    report = {"quantile": args.quantile, "k": args.k, "every": args.every,
              "impact_windows": impacts, "cases": {}}
    summaries = []
    for case in cases:
        began = time.perf_counter()
        every = args.every if case.synthetic else min(args.every, 60)
        summary = summarise(evaluate(case, factories, args.quantile, args.k, every))
        summaries.append(summary)
        report["cases"][case.name] = summary
        print(f"\n## {case.name} ({len(case.values)} windows, horizon {case.horizon}, "
              f"{case.admission}, {time.perf_counter() - began:.0f} s)\n", flush=True)
        print(table(summary, factories), flush=True)
    merged = merge(summaries)
    report["all"] = merged
    print("\n## All cases (worst case; typical = largest per-case median)\n")
    print(table(merged, factories))
    print("\n## Largest error in spreads of the exact band\n")
    print(spread_table(merged, factories))
    if args.json:
        args.json.write_text(json.dumps(report, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
