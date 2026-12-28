"""Study of a fixed reference per operating state: the rule on short computed series."""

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

FOLDER = Path(__file__).resolve().parents[1] / "tools/research/level_reference"
if np is not None:
    before = list(sys.path)
    sys.path.insert(0, str(FOLDER))
    import reference as rf
    import second
    sys.path[:] = before


def rows(kind="healthy", machines="123", **notice):
    return [dict(kind=kind, machine=m, **{f"notice_{x}": notice.get(m, 0) for x in rf.LIMITS}) for m in machines]


@unittest.skipIf(np is None, "numpy or scipy not installed")
class LevelReferenceTest(unittest.TestCase):
    def ratios(self, kind="pauses", sigma=0.02, level=None, apart=False, seed=0):
        values, start = rf.machine(kind, sigma, 86400, 2 * 86400, seed, level)
        return rf.follow(values, start, rf.sb.learn(values[:start]), apart=apart)

    def test_a_slow_rise_moves_only_its_own_level_away_from_the_reference(self):
        ratios = self.ratios(level=1)
        self.assertAlmostEqual(ratios[-1][1], 1.2, delta=0.04)
        self.assertAlmostEqual(ratios[-1][0], 1.0, delta=0.04)
        self.assertIsNotNone(rf.notice(ratios, 1.15))
        self.assertIsNone(rf.notice(ratios, 1.3))

    def test_a_healthy_machine_stays_at_its_reference(self):
        self.assertIsNone(rf.notice(self.ratios(), 1.1))

    def test_neighbouring_levels_wander_unless_they_are_kept_apart(self):
        self.assertIsNotNone(rf.notice(self.ratios("steps", 0.04), 1.15))
        self.assertIsNone(rf.notice(self.ratios("steps", 0.04, apart=True), 1.15))

    def test_a_level_near_zero_has_no_ratio(self):
        rng = np.random.default_rng(4)
        values = np.tile(np.repeat([1.0, 0.01], 60), 200) * np.exp(rng.normal(0, 0.02, 24000))
        ratios = rf.follow(values, 12000, rf.sb.learn(values[:12000]))
        self.assertTrue(np.isnan(ratios[:, 0]).all())
        self.assertFalse(np.isnan(ratios[:, 1]).any())

    def test_notice_needs_three_checks_of_the_same_level(self):
        self.assertIsNone(rf.notice(np.array([[1.4, 1], [1.4, 1], [1, 1.4], [1.4, 1]]), 1.3))
        self.assertEqual(rf.notice(np.array([[1, 1.4], [1, 1.4], [1, 1.4]]), 1.3), 2)
        drop = np.array([[0.5], [0.5], [0.5]])
        self.assertEqual(rf.notice(drop, 1.3), 2)
        self.assertIsNone(rf.notice(drop, 1.3, rises_only=True))

    def test_a_single_reference_follows_the_load_mix(self):
        values = np.concatenate([np.tile(np.repeat([1.0, 0.3], [70, 50]), 60), np.tile(np.repeat([1.0, 0.3], [50, 70]), 60)])
        self.assertLess(rf.single(values, 3600)[-1][0], 0.5)

    def test_criteria_of_the_first_round(self):
        run = dict(scatter=0.02, kind="pauses", **{f"{r}_{x}": 1 for r in ("per_level", "single") for x in rf.LIMITS})
        quiet = dict(run, level="none", **{f"per_level_{x}": 0 for x in rf.LIMITS})
        drift = [dict(level=n, ratio=1.2 if i == 0 else 1.0, age_days=(1, 7, 30, 90)[i % 4]) for n in ("idle", "loaded") for i in range(20)]
        result = lambda drift, sites, quiet=quiet: list(rf.summarise([dict(run, level=1.0), quiet], drift, sites + rows("damaged"))["passed"].values())  # noqa: E731
        two = {"1": 1, "2": 1}
        self.assertEqual(result(drift, rows(**two)), [True, True, True])
        self.assertEqual(result(drift + drift[:1], rows(**two, **{"3": 1}), dict(quiet, **{"per_level_1.15": 1})), [False, False, False])

    def test_criterion_of_the_rigs(self):
        def bearing(at, fault=1):
            return dict(fault=fault, **{f"at_share_{x}": at for x in second.RIG_LIMITS})
        run = dict(scatter=0.02, **{f"per_level_{x}": 1 for x in rf.LIMITS})
        drift = [dict(level=n, ratio=1.0) for n in ("idle", "loaded")]
        passed = lambda rigs: second.summarise([dict(run, level=1.0), dict(run, level="none")], drift, rigs)["passed"]["5 rigs"]  # noqa: E731
        self.assertTrue(passed([bearing(0.3)] + [bearing(0.9)] * 8 + [bearing("")]))
        self.assertFalse(passed([bearing(0.3)] * 2 + [bearing(0.9)] * 8))
        self.assertFalse(passed([bearing(0.9)] * 8 + [bearing("")] * 2))

    def test_a_single_reference_uses_no_later_value(self):
        values = np.concatenate([np.ones(4000), np.full(8000, 2.0)])
        self.assertEqual(rf.single(values, 4000)[-1][0], 2)

    def test_a_sudden_rise_is_left_to_the_band(self):
        values, start = rf.machine("pauses", 0.02, 1, 2 * 86400, 0, 1, 1.5)
        learned = rf.sb.learn(values[:start])
        self.assertIsNone(rf.notice(rf.follow(values, start, learned), 1.15))
        self.assertTrue(rf.sb.watch(values, start, learned))

    def test_mill_reference_is_the_first_ten_and_damaged_records_are_not_healthy(self):
        rms = np.concatenate([np.ones(10), np.full(20, 1.1), np.full(20, 3.0)])
        site = dict(machine="1", side="DS", label=np.repeat([0, 1], [30, 20]), rpm=np.full(50, 1000.0), fs=np.full(50, 100.0),
                    time=["2022-01-01T00:00:00"] * 50, x=[v * np.tile([1.0, -1.0], 100) for v in rms])
        with mock.patch.object(rf.chain, "load_sca", return_value=[site]):
            healthy, damaged = rf.mill((None, 1, "test"))
        self.assertEqual((healthy["records"], healthy["highest"], healthy["notice_1.15"]), (30, 1.1, 0))
        self.assertEqual((damaged["records"], damaged["highest"], damaged["rise_2.0"], damaged["healthy_at_start"]), (50, 3, 1, 1))

    def test_rig_reference_is_the_first_ten_and_early_means_the_first_third(self):
        def row(rise):
            rms = np.where(np.arange(300) < rise, 1.0, 1.4)
            raw = (rms[:, None, None] * np.tile([1.0, -1.0], 50)).astype(np.float32)
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "a.npy"
                np.save(path, raw)
                path.with_suffix(".json").write_text(json.dumps(dict(dataset="IMS", expected=["BPFO"], time_h=[0, 1])), encoding="utf-8")
                return second.rig(path)
        self.assertAlmostEqual(row(200)["at_share_1.3"], 208 / 300, delta=0.004)
        self.assertEqual((row(200)["highest_third"], row(200)["at_share_1.5"]), (1, ""))
        run = dict(scatter=0.02, **{f"per_level_{x}": 1 for x in rf.LIMITS})
        drift = [dict(level=n, ratio=1.0) for n in ("idle", "loaded")]
        early = lambda rise: second.summarise([dict(run, level=1.0), dict(run, level="none")], drift, [row(rise)])["rigs"]["1.3"]["early"]  # noqa: E731
        self.assertEqual((early(80), early(120)), (1, 0))


if __name__ == "__main__":
    unittest.main()
