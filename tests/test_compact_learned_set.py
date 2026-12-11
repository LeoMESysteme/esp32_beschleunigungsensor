"""Compact learned set research: bins, expiry, error bounds and determinism."""

import unittest

try:
    import numpy as np
    from scripts import events
    from scripts.research import compact_learned_set as cls
except ModuleNotFoundError as error:
    if error.name != "numpy":
        raise
    np = None

Q = 0.99


def exact_values(values):
    return np.sort(np.asarray(values, np.float32))


@unittest.skipIf(np is None, "Install NumPy for the compact learned set tests")
class BinTest(unittest.TestCase):
    def test_bins_contain_their_values_and_keep_the_order(self):
        rng = np.random.default_rng(1)
        values = np.sort(np.exp(rng.uniform(-18, 14, 20000)).astype(np.float32))
        for sub_bits in (7, 8):
            index = cls.bin_index(values, sub_bits)
            lower, upper = cls.bin_bounds(index, sub_bits)
            self.assertTrue((lower <= values).all() and (values < upper).all())
            self.assertTrue(((upper - lower) / lower <= 2.0 ** -sub_bits).all())
            self.assertTrue((np.diff(index.astype(np.int64)) >= 0).all())
            self.assertLess(int(index.max()), 1 << 16)

    def test_zero_and_negative_values_go_to_bin_zero(self):
        index = cls.bin_index([0.0, -0.0, -1.5], 8)
        self.assertEqual(index.tolist(), [0, 0, 0])

    def test_spread_values_stay_in_their_bins_in_order(self):
        rng = np.random.default_rng(2)
        values = rng.lognormal(0, 1, 5000).astype(np.float32)
        index, counts = np.unique(cls.bin_index(values, 8), return_counts=True)
        rebuilt = cls.expand_bins(index, counts, 8)
        self.assertEqual(len(rebuilt), len(values))
        self.assertTrue((np.diff(rebuilt) >= 0).all())
        np.testing.assert_array_equal(cls.bin_index(rebuilt, 8), cls.bin_index(np.sort(values), 8))

    def test_firmware_selection_matches_the_expanded_set(self):
        rng = np.random.default_rng(3)
        values = rng.gamma(4, 0.01, 3001).astype(np.float32)
        index, counts = np.unique(cls.bin_index(values, 8), return_counts=True)
        rebuilt = cls.expand_bins(index, counts, 8)
        for k in (0, 30, 1500, 2970, 3000):
            self.assertEqual(cls.kth_from_bins(index, counts, 8, k), rebuilt[k])


@unittest.skipIf(np is None, "Install NumPy for the compact learned set tests")
class ExpiryTest(unittest.TestCase):
    def test_index_ring_counts_are_exactly_the_last_horizon(self):
        rng = np.random.default_rng(4)
        ring = cls.LogBinRing(8, horizon=50, capacity=200)
        fed = []
        for size in (7, 1, 49, 50, 51, 120, 3, 200):
            chunk = rng.lognormal(0, 1, size).astype(np.float32)
            ring.extend(chunk)
            fed.extend(chunk)
            want = np.bincount(cls.bin_index(fed[-50:], 8).astype(np.int64),
                               minlength=len(ring.counts))
            np.testing.assert_array_equal(ring.counts, want)

    def test_horizon_change_rebuilds_the_counts(self):
        values = np.arange(1, 301, dtype=np.float32)
        ring = cls.LogBinRing(8, horizon=100, capacity=300)
        ring.extend(values)
        self.assertEqual(int(ring.counts.sum()), 100)
        rebuilt = ring.values(250)
        self.assertEqual(len(rebuilt), 250)
        self.assertGreaterEqual(rebuilt.min(), 50)

    def test_rings_return_the_newest_values(self):
        values = np.arange(1, 1001, dtype=np.float32)
        for ring in (cls.Float32Ring(300), cls.Fp16Ring(300)):
            ring.extend(values)
            np.testing.assert_array_equal(np.sort(ring.values(120)), values[-120:])

    def test_rank_blocks_are_exact_within_the_raw_ring(self):
        rng = np.random.default_rng(5)
        values = rng.normal(1, 0.1, 5000).astype(np.float32)
        blocks = cls.RankBlocks(knots=8, block=100, raw=400, capacity=4000)
        blocks.extend(values)
        np.testing.assert_array_equal(np.sort(blocks.values(400)), exact_values(values[-400:]))
        np.testing.assert_array_equal(np.sort(blocks.values(37)), exact_values(values[-37:]))

    def test_whole_blocks_expire_and_the_set_holds_exactly_the_horizon(self):
        # block b holds the level b, so the levels in the set show which blocks it covers
        values = np.repeat(np.arange(1, 31, dtype=np.float32), 10)
        for model in (cls.RankBlocks(knots=4, block=10, raw=20, capacity=100),
                      cls.LogBinBlocks(8, block=10, capacity=100),
                      cls.BinBlocks(8, block=10, raw=20, cap=8, capacity=100)):
            model.extend(values[:-3])  # the last block is still open
            got = model.values(55)
            self.assertEqual(len(got), 55)
            levels = set(np.rint(got).astype(int).tolist())
            self.assertEqual(levels, set(range(25, 31)), type(model).__name__)

    def test_hybrid_is_exact_within_the_raw_ring(self):
        rng = np.random.default_rng(12)
        values = rng.lognormal(0, 0.2, 9000).astype(np.float32)
        hybrid = cls.BinBlocks(8, block=1000, raw=2000, capacity=8000)
        hybrid.extend(values)
        np.testing.assert_array_equal(np.sort(hybrid.values(2000)), exact_values(values[-2000:]))
        self.assertEqual(len(hybrid.values(7777)), 7777)

    def test_a_block_over_the_cap_is_coarsened(self):
        rng = np.random.default_rng(13)
        values = np.exp(rng.uniform(-5, 5, 400)).astype(np.float32)  # far more than 32 bins
        hybrid = cls.BinBlocks(8, block=200, raw=200, cap=32, capacity=400)
        hybrid.extend(values)
        shift, bins, counts = hybrid.summaries[0][1]
        self.assertGreater(shift, 0)
        self.assertLessEqual(len(bins), 32)
        self.assertEqual(int(counts.sum()), 200)
        rebuilt = hybrid.rebuild(hybrid.summaries[0][1])
        coarse = cls.bin_index(np.sort(values[:200]), 8 - shift)
        np.testing.assert_array_equal(cls.bin_index(rebuilt, 8 - shift), coarse)

    def test_rank_blocks_store_a_bounded_number_of_summaries(self):
        blocks = cls.RankBlocks(knots=32, block=600, raw=3600)
        self.assertEqual(blocks.max_blocks(), 139)
        self.assertLess(blocks.memory(), 32 * 1024)


@unittest.skipIf(np is None, "Install NumPy for the compact learned set tests")
class ErrorBoundTest(unittest.TestCase):
    def test_log_bin_quantiles_stay_within_one_bin(self):
        rng = np.random.default_rng(6)
        for sub_bits in (7, 8):
            values = rng.lognormal(-3, 0.7, 20000).astype(np.float32)
            index, counts = np.unique(cls.bin_index(values, sub_bits), return_counts=True)
            got = cls.firmware32(cls.expand_bins(index, counts, sub_bits), Q)
            want = cls.exact64(values, Q)
            for name in (0, 2, 3):  # center, lo, hi
                self.assertLessEqual(abs(got[name] - want[name]) / want[name],
                                     2.0 ** -sub_bits + 1e-6)

    def test_log_bin_spread_bound_on_a_bounded_distribution(self):
        # every value moves by at most 2^-m x 2, the center by at most 2^-m x 1.5
        rng = np.random.default_rng(7)
        values = rng.uniform(1, 2, 20000).astype(np.float32)
        index, counts = np.unique(cls.bin_index(values, 8), return_counts=True)
        got = cls.firmware32(cls.expand_bins(index, counts, 8), Q)
        want = cls.exact64(values, Q)
        self.assertLessEqual(abs(got[1] - want[1]), 1.4826 * 2.0 ** -8 * 3.5)

    def test_fp16_quantiles_stay_within_half_a_step(self):
        rng = np.random.default_rng(8)
        values = rng.lognormal(0, 0.5, 20000).astype(np.float32)
        ring = cls.Fp16Ring(20000)
        ring.extend(values)
        got = cls.firmware32(ring.values(20000), Q)
        want = cls.exact64(values, Q)
        for name in (0, 2, 3):
            self.assertLessEqual(abs(got[name] - want[name]) / want[name], 2.0 ** -11 + 1e-6)

    def test_rank_blocks_on_normal_data(self):
        rng = np.random.default_rng(9)
        values = rng.normal(10, 0.1, 30000).astype(np.float32)
        blocks = cls.RankBlocks(knots=32, block=600, raw=600, capacity=30000)
        blocks.extend(values)
        got = cls.firmware32(blocks.values(30000), Q)
        want = cls.exact64(values, Q)
        sigma = want[1]
        self.assertLess(abs(got[0] - want[0]), 0.02 * sigma)
        self.assertLess(abs(got[1] - want[1]), 0.02 * sigma)
        self.assertLess(abs(got[2] - want[2]), 0.1 * sigma)
        self.assertLess(abs(got[3] - want[3]), 0.1 * sigma)


@unittest.skipIf(np is None, "Install NumPy for the compact learned set tests")
class DeterminismTest(unittest.TestCase):
    def test_chunking_does_not_change_the_learned_set(self):
        rng = np.random.default_rng(10)
        values = rng.lognormal(0, 0.3, 7000).astype(np.float32)
        makers = (lambda: cls.Fp16Ring(5000), lambda: cls.LogBinRing(8, capacity=5000),
                  lambda: cls.LogBinBlocks(8, 300, 5000), lambda: cls.RankBlocks(16, 300, 600, 5000),
                  lambda: cls.BinBlocks(8, 300, 600, 64, 5000))
        for make in makers:
            whole, pieces = make(), make()
            whole.extend(values)
            first = 0
            while first < len(values):
                size = int(rng.integers(1, 900))
                pieces.extend(values[first:first + size])
                first += size
            a, b = whole.values(4000), pieces.values(4000)
            self.assertEqual(a.dtype, np.float32)
            np.testing.assert_array_equal(np.sort(a), np.sort(b))
            self.assertEqual(events.band_stats(a, Q), events.band_stats(b, Q))

    def test_knot_table_is_fixed(self):
        ranks = cls.knot_ranks(32, 600)
        self.assertEqual(ranks[:6].tolist(), [0, 2, 6, 14, 24, 38])
        self.assertEqual(ranks[-4:].tolist(), [585, 593, 597, 599])
        self.assertTrue((np.diff(ranks) > 0).all())

    def test_block_rebuild_keeps_the_kept_order_statistics(self):
        rng = np.random.default_rng(11)
        block = np.sort(rng.normal(0, 1, 600).astype(np.float32))
        ranks = cls.knot_ranks(32, 600)
        rebuilt = cls.rebuild_block(block[ranks], ranks, 600)
        np.testing.assert_array_equal(rebuilt[ranks], block[ranks])
        self.assertTrue((np.diff(rebuilt) >= 0).all())


if __name__ == "__main__":
    unittest.main()
