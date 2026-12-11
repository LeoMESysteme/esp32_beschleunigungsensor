"""Float32 values represented by the firmware's hybrid learned set."""

from collections import deque

import numpy as np

F32 = np.float32
HOUR_WINDOWS = 3600
RING_WINDOWS = 24 * HOUR_WINDOWS
SUB_BITS = 8
BIN_CAP = 320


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
    return lower, np.minimum(upper, np.finfo(F32).max)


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
    # Bins below the smallest normal float stand for zero, as in monitor_learned_set.cpp.
    tiny = np.repeat(lower.view(np.uint32) < np.uint32(0x00800000), counts)
    if not spread:
        values = np.repeat((lower + width * F32(0.5)).astype(F32), counts)
    else:
        starts = np.repeat(np.cumsum(counts) - counts, counts)
        j = np.arange(total) - starts
        n = np.repeat(counts, counts)
        frac = (F32(2) * j.astype(F32) + F32(1)) / (F32(2) * n.astype(F32))
        values = (np.repeat(lower, counts) + np.repeat(width, counts) * frac.astype(F32)).astype(F32)
    return np.where(tiny, F32(0), values).astype(F32)


def even_pick(count, needed):
    """Ranks of `needed` values spread evenly over `count` sorted values (integer arithmetic)."""
    i = np.arange(needed, dtype=np.int64)
    return (2 * i + 1) * count // (2 * needed)


class HybridLearnedSet:
    """The newest hour as float32 and completed hours as sparse histograms."""

    def __init__(self):
        self.raw = np.empty(HOUR_WINDOWS, dtype=F32)
        # One complete hour can still be in the raw ring, in addition to the 24 summaries.
        self.blocks = deque(maxlen=RING_WINDOWS // HOUR_WINDOWS + 1)
        self.seen = 0

    def append(self, value):
        self.raw[self.seen % HOUR_WINDOWS] = value
        self.seen += 1
        if self.seen % HOUR_WINDOWS == 0:
            index = bin_index(self.raw, SUB_BITS)
            shift = 0
            bins, counts = np.unique(index, return_counts=True)
            while len(bins) > BIN_CAP:
                shift += 1
                bins, counts = np.unique(index >> shift, return_counts=True)
            self.blocks.append((shift, bins.astype(np.uint16), counts.astype(np.uint16)))

    def __len__(self):
        return min(self.seen, RING_WINDOWS)

    def values(self, horizon):
        count = min(horizon, len(self))
        if count <= HOUR_WINDOWS:
            return self.raw[np.arange(self.seen - count, self.seen) % HOUR_WINDOWS]

        # In a long set the exact part starts at the most recent block boundary. Take the
        # remaining values from complete summaries, selecting evenly spaced ranks in the oldest.
        recent = (self.seen - 1) % HOUR_WINDOWS + 1
        values = np.empty(count, dtype=F32)
        values[:recent] = self.raw[:recent]
        used = recent
        older = reversed(self.blocks)
        if recent == HOUR_WINDOWS:
            next(older)  # The most recent completed hour is still exact in the raw ring.
        for shift, bins, counts in older:
            block = expand_bins(bins, counts, SUB_BITS - shift)
            needed = min(count - used, HOUR_WINDOWS)
            values[used:used + needed] = (block if needed == HOUR_WINDOWS
                                          else block[even_pick(HOUR_WINDOWS, needed)])
            used += needed
            if used == count:
                break
        return values
