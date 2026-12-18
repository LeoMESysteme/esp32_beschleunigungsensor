"""Tests of the threshold candidates and the window replay. Synthetic windows only."""
import math
import unittest

import numpy as np

from datasets import strike, synthetic
from rules import (FLOORS, GAPS, RULES, RUN_MARGIN, Band, Gaps, cluster_margin, fit_channel,
                   quantile, replay)
from scripts import events
import study

FROZEN = RULES[study.FROZEN]


def knocks(seed, seconds, **options):
    return synthetic(seed, seconds, 3, 0.5, noise="gaussian", **options)


class Lines(unittest.TestCase):
    def test_quantile_is_numpy_linear(self):
        values = np.sort(np.random.default_rng(1).random(137))
        for q in (0, 0.5, 0.8413, 0.99, 0.999, 1):
            self.assertAlmostEqual(quantile(values, q), np.quantile(values, q), places=12)

    def test_stage_a_lines_match_the_reference_model(self):
        values = knocks(2, 600)
        for c, floor in enumerate(FLOORS):
            center, spread, _, hi = (float(x) for x in events.band_stats(values[:, c], 0.99))
            on, off, body_on, body_off, split, members = fit_channel(values[:, c], floor,
                                                                     RULES["stage_a"], c)
            self.assertAlmostEqual(on, max(hi + 3 * spread, floor), delta=1e-5 * on)
            self.assertAlmostEqual(off, max(hi + 1.5 * spread, 0.8 * floor), delta=1e-5 * off)
            self.assertEqual((body_on, body_off, split, members), (on, off, math.inf, 0))

    def test_quiet_noise_and_a_few_outliers_keep_the_stage_a_lines(self):
        values = synthetic(1, 900, None, noise="gaussian", vibration=10, swing=0.08)
        values[::150] = [strike(row, 30) for row in values[::150]]  # 6 impacts, below min_count
        for c, floor in enumerate(FLOORS):
            self.assertEqual(fit_channel(values[:, c], floor, FROZEN, c)[:5],
                             fit_channel(values[:, c], floor, RULES["stage_a"], c)[:5])

    def test_cluster_line_lies_above_the_learned_impacts_and_keeps_the_body_line(self):
        values, hits = knocks(2, 600, hits=True)
        for c, floor in enumerate(FLOORS):
            on, off, body_on, body_off, split, members = fit_channel(values[:, c], floor,
                                                                     FROZEN, c)
            stage_a = fit_channel(values[:, c], floor, RULES["stage_a"], c)[0]
            self.assertLess(stage_a, values[:, c].max())
            self.assertGreater(on, values[:, c].max())
            self.assertGreater(on, off)
            self.assertGreater(off, body_on)
            self.assertLess(values[~hits, c].max(), body_on)
            self.assertLess(abs(members - hits.sum()), 0.2 * hits.sum())

    def test_impacts_of_equal_strength_need_no_extra_margin(self):
        values = 0.2 * (1 + 0.01 * np.random.default_rng(3).normal(size=300))
        values[::3] = 1.0
        on, _, body_on, _, split, members = fit_channel(values, 0.5, FROZEN, 1)
        self.assertEqual(members, 100)
        self.assertGreaterEqual(on, 1.0)
        self.assertLess(on, 1.02)
        self.assertEqual(body_on, 0.5)  # the floor
        self.assertLess(split, 0.25)

    def test_rms_margin_uses_the_excess_energy(self):
        rng = np.random.default_rng(5)
        center = 0.1
        values = center * (1 + 0.001 * rng.normal(size=900))
        energy = 0.002 * np.exp(rng.normal(0, 0.9, 300))
        values[::3] = np.sqrt(center ** 2 + energy)
        on, _, _, _, _, members = fit_channel(values, 0.1, FROZEN, 0)
        cluster = np.sort(values)[-members:]
        middle, upper = np.quantile(cluster, [0.5, 0.8413])  # close to the rule's quantiles
        reach = cluster_margin(FROZEN.z, members) * math.log(
            (upper ** 2 - center ** 2) / (middle ** 2 - center ** 2))
        expected = math.sqrt(center ** 2 + (middle ** 2 - center ** 2) * math.exp(reach))
        self.assertAlmostEqual(on, expected, delta=0.03 * expected)
        self.assertGreater(on, fit_channel(values, 0.1, RULES["cluster_raw_z4"], 0)[0])

    def test_small_clusters_get_a_wider_margin(self):
        self.assertGreater(cluster_margin(4, 8), cluster_margin(4, 40))
        self.assertGreater(cluster_margin(4, 40), cluster_margin(4, 4000))
        self.assertAlmostEqual(cluster_margin(4, 10 ** 9), 4, places=6)

    def test_margin_holds_the_nominal_rate_for_small_clusters(self):
        rng = np.random.default_rng(0)
        nominal = 0.5 * math.erfc(4 / math.sqrt(2))
        for count in (24, 40, 150, 1200):
            logs = np.sort(rng.normal(size=(4000, count)), axis=1)
            middle = np.quantile(logs, 0.5, axis=1)
            one = np.quantile(logs, 1 - 0.1587, axis=1) - middle
            two = np.maximum(one, (np.quantile(logs, 1 - 0.02275, axis=1) - middle) / 2)
            for sigma, most in ((one, 4), (two, 1.2)):  # first and final spread estimate
                line = middle + cluster_margin(4, count) * sigma
                exceed = np.mean([0.5 * math.erfc(x / math.sqrt(2)) for x in line])
                self.assertLess(exceed, most * nominal, count)
                self.assertGreater(exceed, 0.1 * nominal, count)

    def test_lines_enclose_a_rare_group_that_recurred(self):
        values = 0.2 * (1 + 0.01 * np.random.default_rng(3).normal(size=3000))
        values[::3] = 1.0
        values[[30, 900, 2400]] = 3.0  # 3 of 1,000 impacts: too rare for the quantiles
        before = fit_channel(values, 0.5, RULES["cluster_z4_run_v2"], 1)
        on, off = fit_channel(values, 0.5, FROZEN, 1)[:2]
        self.assertLess(before[0], 3.0)
        self.assertAlmostEqual(on, 3.0 ** 1.25, places=6)
        self.assertAlmostEqual(off, 3.0 ** 1.125, places=6)
        values[2400] = 1.0  # two values are outliers, not a group
        self.assertEqual(fit_channel(values, 0.5, FROZEN, 1)[:2], before[:2])

    def test_rejects_invalid_windows(self):
        for bad in (np.full((50, 3), np.nan), -np.ones((50, 3)), np.ones(50)):
            with self.assertRaises(ValueError):
                replay(bad, FROZEN, 30)


class GapGate(unittest.TestCase):
    def gate(self, flags, **options):
        gaps = Gaps(options.get("tol", 0), options.get("misses", 0))
        for flag in flags:
            gaps.add(flag)
        gaps.update()
        return gaps

    def test_expects_the_learned_gap_only(self):
        beat = [i % 5 == 0 for i in range(101)]  # the last impact is the newest window
        gaps = self.gate(beat)
        self.assertEqual(gaps.counts[5], 20)
        self.assertFalse(gaps.expected())
        for _ in range(4):
            gaps.add(False)
        self.assertTrue(gaps.expected())

    def test_is_off_until_enough_gaps_are_known(self):
        self.assertTrue(self.gate([True, False, False] * 5).expected())

    def test_bridges_missed_impacts_and_tolerates_a_shift(self):
        beat = [i % 5 == 0 for i in range(101)]
        missed = beat + [False] * 9  # one impact missing, the next one is due
        self.assertFalse(self.gate(missed).expected())
        self.assertTrue(self.gate(missed, misses=1).expected())
        late = beat + [False] * 5  # the due impact did not come, a late one would be next
        self.assertFalse(self.gate(late).expected())
        self.assertTrue(self.gate(late, tol=1).expected())

    def test_ignores_gaps_beyond_its_memory(self):
        gaps = self.gate([i % (GAPS + 5) == 0 for i in range(20 * (GAPS + 5))])
        self.assertEqual(gaps.counts.sum(), 0)
        self.assertTrue(gaps.expected())


class Replay(unittest.TestCase):
    def test_arms_two_windows_after_learning_and_counts_one_event_per_burst(self):
        rows = synthetic(4, 400, None, noise="gaussian")
        rows[200:203, 1] = 5.0
        rows[300, 1] = 5.0
        for fixed in (False, True):
            result = replay(rows, RULES["stage_a"], 120, fixed)
            self.assertEqual(result["armed_at"], 121)
            self.assertEqual(result["starts"], [(200, 1, False), (300, 1, False)])

    def test_event_ends_after_the_maximum_length(self):
        rows = synthetic(4, 400, None, noise="gaussian")
        rows[200:, 0] = 1.0
        starts = [i for i, _, _ in replay(rows, RULES["stage_a"], 120)["starts"]]
        self.assertEqual(starts, list(range(200, 400, 30)))

    def test_recurring_impacts_of_varying_strength(self):
        rows = knocks(11, 1321)
        self.assertGreater(len(replay(rows, RULES["stage_a"], 120)["starts"]), 20)
        self.assertEqual(replay(rows, FROZEN, 120)["starts"], [])

    def test_only_continuous_mode_follows_a_slow_drift(self):
        rows = synthetic(4, 1200, None, noise="gaussian", vibration=10)
        rows[:, :2] *= 1 + 0.0002 * np.arange(1200)[:, None]
        self.assertEqual(replay(rows, FROZEN, 120)["starts"], [])
        self.assertTrue(replay(rows, FROZEN, 120, fixed=True)["starts"])

    def test_sustained_rise_is_found_through_the_impact_lines(self):
        rows = knocks(0, 1321, vibration=2, load_step=True)
        step = 1321 // 2
        self.assertFalse([s for s in replay(rows, RULES["cluster_z4"], 120)["starts"] if s[2]])
        starts = replay(rows, FROZEN, 120)["starts"]
        self.assertFalse([s for s in starts if s[0] < step])
        self.assertLessEqual(starts[0][0], step + RUN_MARGIN + 1)
        self.assertIn((0, True), [s[1:] for s in starts])

    def hard_group(self):
        rows = knocks(11, 4000, law=("hard", 0.0, 1.0))
        rows[:, 1:] = np.where(rows[:, 1:2] >= 0.5, rows[:, 1:] * [[0, 1]] + [[1, 0]], rows[:, 1:])
        hard = np.flatnonzero(rows[:, 1] >= 0.5)[::25]
        hard = hard[hard > 700]
        rows[hard] = strike(np.array([0.05, 0.2, 3.0]), 3.0)
        return rows, hard

    def test_a_new_strength_group_is_learned_after_it_recurred(self):
        rows, hard = self.hard_group()
        self.assertGreater(len(hard), 30)
        before = replay(rows, RULES["cluster_z4_run_v2"], 600)["starts"]
        after = replay(rows, FROZEN, 600)["starts"]
        self.assertEqual([s[0] for s in before], list(hard))  # every hard impact, without end
        self.assertEqual([s[0] for s in after], list(hard[:3]))

    def test_fixed_mode_never_learns_a_new_group(self):
        rows, hard = self.hard_group()
        self.assertEqual([s[0] for s in replay(rows, FROZEN, 600, fixed=True)["starts"]],
                         list(hard))

    def test_gap_gate_keeps_weak_impacts_between_the_beats_detectable(self):
        rows, hits = knocks(11, 1321, hits=True)
        probe = lambda row: np.array([strike(row, 0.6)])
        between = set(np.flatnonzero(~hits)[-40:].tolist())
        for name, found in (("cluster_z4_run", False), ("gap_z4_run", True)):
            result = replay(rows, RULES[name], 120, probes=between, probe=probe)
            self.assertEqual(result["starts"], [])
            self.assertEqual([bool(p[2][0]) for p in result["probed"]], [found] * 40)

    def test_slip_of_the_rhythm_costs_at_most_one_event(self):
        rows = knocks(11, 1321)
        rows[700:] = np.roll(rows[700:], 1, axis=0)
        self.assertLessEqual(len(replay(rows, RULES["gap_z4_run"], 120)["starts"]), 1)
        self.assertEqual(replay(rows, RULES["gap_z4_tol1_run"], 120)["starts"], [])


class Study(unittest.TestCase):
    def test_minimum_needs_every_larger_amplitude_too(self):
        hits = np.zeros(len(study.AMPLITUDES), int)
        self.assertEqual(study.minimum(hits, 10), "NA")
        hits[-3:] = 10
        self.assertEqual(study.minimum(hits, 10), study.AMPLITUDES[-3])
        hits[2] = 10  # an isolated hit at a small amplitude does not count
        self.assertEqual(study.minimum(hits, 10), study.AMPLITUDES[-3])
        self.assertEqual(study.minimum(hits, 0), "NA")

    def test_strikes_change_one_axis_only(self):
        row = np.tile([0.05, 0.2, 3.0], 3)
        out = study.strikes(row, axis=1)
        self.assertEqual(out.shape, (len(study.AMPLITUDES), 9))
        np.testing.assert_array_equal(out[:, :3], np.tile(row[:3], (len(out), 1)))
        np.testing.assert_array_equal(out[-1, 3:6], strike(row[3:6], study.AMPLITUDES[-1]))

    def test_cases_for_confirmation_extend_the_selection(self):
        rounds = [study.cases(number) for number in range(4)]
        added = [{"mix", "dense", "sparse", "loud"}, {"mix3", "uniform"}]
        for number in (1, 2, 3):
            self.assertEqual(rounds[number][:len(rounds[number - 1])], rounds[number - 1])
        for number, names in enumerate(added, 1):
            self.assertEqual({c[0] for c in rounds[number][len(rounds[number - 1]):]}, names)
        third = rounds[3][len(rounds[2]):]
        self.assertLessEqual({"hard1", "hard2", "hard5", "logt3", "logt5", "drift", "step"},
                             {c[0] for c in third})
        self.assertIn("cont3600", {c[1] for c in third})
        self.assertNotIn("cont3600", {c[1] for c in rounds[2]})

    def test_summary_counts_rising_steps_and_late_probes(self):
        result = {"starts": [(10, 1, False), (52, 0, True), (90, 2, False)],
                  "probed": [(20, True, np.ones(len(study.AMPLITUDES), bool))]}
        counts = study.summary(result, 5, 50, steps=(50, 70), end=100)
        row = study.line(counts, 1)
        head = dict(zip(study.HEAD, row))
        self.assertEqual((head["events"], head["step_found"], head["events_after_step"]),
                         (1, "1/2", 2))
        self.assertEqual((head["min95"], head["min95_late"]), (study.AMPLITUDES[0],) * 2)

    def test_a_minority_of_hard_impacts_widens_the_margin(self):
        values = 0.2 * (1 + 0.01 * np.random.default_rng(3).normal(size=600))
        values[::3] = 0.6
        values[::30] = 2.0  # one impact in ten is hard: beyond the +1 sigma quantile
        first = fit_channel(values, 0.5, RULES["cluster_z4_run_v1"], 1)[0]
        final = fit_channel(values, 0.5, FROZEN, 1)[0]
        self.assertLess(first, 2.1)
        self.assertGreater(final, 4.0)


if __name__ == "__main__":
    unittest.main()
