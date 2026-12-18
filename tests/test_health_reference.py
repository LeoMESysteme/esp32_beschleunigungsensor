"""Pin the Stage C sequences used by the firmware host test."""

from pathlib import Path
import unittest

try:
    import numpy as np
except ImportError:
    np = None

if np is not None:
    from scripts.research import generate_health_trend_fixture as fixture
    from scripts.research import stage_c as sc


@unittest.skipIf(np is None, "numpy not installed")
class HealthReferenceTest(unittest.TestCase):
    def setUp(self):
        self.cases = fixture.sequences()
        self.learned = fixture.learned_windows()

    def test_quiet_step_ramp_and_return_match_the_prototype(self):
        expected = {
            "quiet": [],
            "step_return": [(4, -1, 114, 243), (0, 1, 119, 239), (8, 1, 119, 239)],
            "slow_ramp": [(0, 1, 3561, None)],
        }
        for name, result in expected.items():
            with self.subTest(case=name):
                windows, ok = fixture.expand(self.cases[name])
                self.assertTrue(all(ok))
                _, notices, _ = sc.run_stage_c(
                    np.concatenate((self.learned, windows)), fixture.PARAMS
                )
                offset = len(self.learned)
                self.assertEqual(
                    [(n.channel, n.direction, n.window - offset,
                      None if n.end is None else n.end - offset) for n in notices],
                    result,
                )
                replay = fixture.approved_replay()
                for number, row in enumerate(windows):
                    replay.step(row, number)
                self.assertEqual(len(replay.detector.notices), len(notices))
                for actual, expected_notice in zip(replay.detector.notices, notices, strict=True):
                    self.assertEqual(actual.detector, expected_notice.detector)
                    self.assertEqual(actual.ewma, expected_notice.ewma)
                    self.assertEqual(actual.change, expected_notice.change)

    def test_stage_a_can_move_while_the_approved_reference_stays_fixed(self):
        windows, _ = fixture.expand(self.cases["slow_ramp"])
        series = np.concatenate((self.learned, windows))
        stage_a = sc.run_stage_a(
            series, sc.stage_a_settings(learn_s=len(self.learned), horizon_s=60)
        )
        self.assertGreater(float(stage_a.center[-1, 0]), float(stage_a.center[120, 0]) * 1.20)
        replay = fixture.approved_replay()
        reference = replay.detector.reference
        before = fixture.reference_bits(reference)
        for number, row in enumerate(windows):
            replay.step(row, number)
        self.assertEqual(fixture.reference_bits(reference), before)
        self.assertEqual(fixture.reference_bits(replay.detector.reference), before)
        self.assertEqual(len(replay.detector.notices), 1)

    def test_no_drift_judgement_without_explicit_approval(self):
        replay = fixture.Replay()
        windows, _ = fixture.expand(self.cases["step_return"])
        for number, row in enumerate(windows):
            self.assertEqual(replay.step(row, number), [])
        self.assertIsNone(replay.detector)
        replay.approve(sc.freeze(self.learned, fixture.PARAMS))
        self.assertEqual(replay.step(windows[0], len(windows)), [])
        self.assertEqual(replay.detector.accumulator, [-b for b in replay.detector.bias])
        replay.discard()
        self.assertIsNone(replay.detector)

    def test_nan_kurtosis_pauses_only_that_channel(self):
        replay = fixture.approved_replay()
        reference = replay.detector.reference
        rise = fixture.BASE.copy()
        rise[[0, 8]] *= np.float32(1.3)
        for number in range(59):
            self.assertEqual(replay.step(rise, number), [])

        before = fixture.state_words(replay.detector)
        missing = rise.copy()
        missing[8] = np.nan
        started = replay.step(missing, 59)
        self.assertEqual([(n.channel, n.window) for n in started], [(0, 59)])
        after = fixture.state_words(replay.detector)
        self.assertEqual(before[-5:], after[-5:])
        self.assertNotEqual(before[:5], after[:5])
        self.assertIs(replay.detector.reference, reference)

        started = replay.step(rise, 60)
        self.assertEqual([(n.channel, n.window) for n in started], [(8, 60)])

    def test_quality_pauses_the_trend_and_restart_continues_an_active_notice(self):
        windows, ok = fixture.expand(self.cases["restart"])
        reference = sc.freeze(self.learned, fixture.PARAMS)
        replay = fixture.approved_replay()
        restart_at = fixture.RESTART_AFTER
        for number, row in enumerate(windows[:restart_at]):
            replay.step(row, number, ok[number])
        before = fixture.state_words(replay.detector)
        self.assertTrue(any(replay.detector.active))

        resumed = replay.checkpoint()
        cold = fixture.Replay()
        cold.approve(reference)
        self.assertEqual(fixture.state_words(resumed.detector), before)
        self.assertEqual(fixture.state_words(cold.detector), [0] * (5 * sc.CHANNELS))

        for number in range(restart_at, len(windows)):
            before = fixture.state_words(resumed.detector)
            replay.step(windows[number], number, ok[number])
            resumed.step(windows[number], number, ok[number])
            cold.step(windows[number], number, ok[number])
            if not ok[number]:
                self.assertEqual(fixture.state_words(resumed.detector), before)
            self.assertEqual(fixture.state_words(resumed.detector),
                             fixture.state_words(replay.detector))
        self.assertEqual(
            [(n.channel, n.direction, n.window, n.end) for n in resumed.detector.notices],
            [(0, 1, 59, 225), (8, -1, 75, 219)],
        )
        self.assertEqual(resumed.detector.notices, replay.detector.notices)
        self.assertEqual(cold.detector.notices, [])

    def test_fixture_is_current(self):
        path = Path(__file__).parent / "fixtures" / "health_trend.txt"
        self.assertEqual(path.read_text(encoding="ascii"), fixture.render())


if __name__ == "__main__":
    unittest.main()
