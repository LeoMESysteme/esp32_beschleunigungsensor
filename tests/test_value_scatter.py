"""Study of the scatter of real 1 s values: definitions on computed series with a known scatter."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

try:
    import numpy as np
    import scipy  # noqa: F401
except ImportError:
    np = None

FOLDER = Path(__file__).resolve().parents[1] / "tools/research/value_scatter"
if np is not None:
    before = list(sys.path)
    sys.path.insert(0, str(FOLDER))
    import scatter
    sys.path[:] = before


@unittest.skipIf(np is None, "numpy or scipy not installed")
class ValueScatterTest(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(3)

    def test_spread_and_short_give_the_known_scatter(self):
        logs = self.rng.normal(0, 0.03, 20000)
        self.assertAlmostEqual(scatter.spread(logs), 3, delta=0.1)
        self.assertAlmostEqual(scatter.short([logs]), 3, delta=0.1)

    def test_short_leaves_out_wander_and_gaps_between_records(self):
        logs = self.rng.normal(0, 0.01, 20000) + 0.2 * np.sin(np.arange(20000) / 2000)
        self.assertGreater(scatter.spread(logs), 10)
        self.assertAlmostEqual(scatter.short([logs]), 1, delta=0.1)
        records = [np.full(3, float(i)) for i in range(50)]
        self.assertEqual(scatter.short(records), 0)

    def test_windows_are_full_seconds_without_the_mean(self):
        x = np.concatenate([np.tile([5.0, 7.0], 500), np.tile([1.0, 5.0], 500), np.ones(300)])
        np.testing.assert_allclose(scatter.windows(x, 1000), [1, 2])

    def test_blocks_learn_before_they_judge(self):
        self.assertEqual(scatter.blocks(149), [])
        self.assertEqual(scatter.blocks(200), [(0, 100, 150), (50, 150, 200)])

    def test_finding_needs_a_lasting_rise_beyond_the_scatter(self):
        steady = np.exp(self.rng.normal(0, 0.01, 1000))
        restless = np.exp(self.rng.normal(0, 0.10, 1000))
        self.assertEqual(scatter.finding(steady)[1.0], 0)
        self.assertEqual(scatter.finding(steady)[1.2], 1)
        self.assertLess(scatter.finding(restless)[1.2], 0.1)
        self.assertIsNone(scatter.finding(steady[:149]))
        judged = np.ones(50)
        judged[10:13] = 3
        self.assertFalse(scatter.noticed(steady[:100], judged))
        judged[13] = 3
        self.assertTrue(scatter.noticed(steady[:100], judged))

    def test_axes_of_a_unit_count_once(self):
        rows = [dict(rig="A", unit="1", v=1), dict(rig="A", unit="1", v=3), dict(rig="A", unit="2", v=9)]
        self.assertEqual([r["v"] for r in scatter.per_unit(rows, ["v"])], [2, 9])

    def test_a_single_window_inside_does_not_end_a_run_and_small_rises_need_the_margin(self):
        learned = np.exp(self.rng.normal(0, 0.001, 100))
        judged = np.ones(50)
        judged[[10, 11, 13, 14]] = 3
        self.assertTrue(scatter.noticed(learned, judged))
        self.assertFalse(scatter.noticed(learned, np.full(50, 1.04)))

    def test_only_the_first_third_of_a_life_counts(self):
        raw = self.rng.normal(0, 1, (900, 1, 2000))
        raw[300:] *= np.exp(self.rng.normal(0, 0.5, (600, 1, 1)))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "run-to-failure-cache/tune"
            path.mkdir(parents=True)
            np.save(path / "xjtu_9_9.npy", raw.astype(np.float32))
            (path / "xjtu_9_9.json").write_text(json.dumps(dict(time_h=[i / 60 for i in range(900)])), encoding="utf-8")
            rows, shares = scatter.life(Path(folder))
        self.assertEqual((rows[0]["values"], rows[0]["rig"], rows[0]["step_min"], shares[0]["blocks"]), (300, "XJTU", 1.0, 4))
        self.assertLess(rows[0]["whole"], 3)
        self.assertEqual(shares[0]["x1.2"], 1)

    def test_factory_records_are_healthy_at_one_speed_and_rate(self):
        count, fs = 60, 100
        site = dict(machine="1", side="DS", label=np.zeros(count, int), rpm=np.full(count, 1000.0), fs=np.full(count, float(fs)),
                    time=["2022-01-01T00:00:00"] * count, x=[np.tile([1.0, -1.0], 150) for _ in range(count)])
        for places, name, value in ((slice(0, 5), "label", 1), (slice(5, 10), "rpm", 1100.0), (slice(10, 15), "rpm", 0.0), (slice(15, 20), "fs", 200.0)):
            site[name][places] = value
        for i in range(20):
            site["x"][i] = 50 * site["x"][i]
        with mock.patch.object(scatter.chain, "load_sca", return_value=[site]):
            near, far = scatter.sca_job((None, 1, "train"))
        self.assertEqual((near[0]["records"], near[0]["values"], far[0]["records"]), (40, 120, 40))
        self.assertEqual((near[0]["within"], far[0]["scatter"]), (0, 0))

    def test_criteria(self):
        def result(block=2.0, seconds=2.0, found=0.9, false=0.05):
            near = [dict(view="seconds, factory", rig="1", unit="a", short=seconds, within=1)]
            lives = [dict(rig=r, unit="a", short=1, block=block, worst_block=1, whole=1) for r in ("XJTU", "IMS")]
            shares = [dict(rig=r, unit="a", **{f"x{f}": 1 for f in scatter.FACTORS} | {"x1.0": false, "x1.2": found}) for r in ("XJTU", "IMS")]
            return list(scatter.summarise(near, [dict(machine="1", short=1, scatter=1)], lives, shares)["met"].values())
        self.assertEqual(result(), [True, True])
        self.assertEqual(result(block=2.1), [False, True])
        self.assertEqual(result(seconds=2.1), [False, True])
        self.assertEqual(result(found=0.89), [True, False])
        self.assertEqual(result(false=0.06), [True, False])


if __name__ == "__main__":
    unittest.main()
