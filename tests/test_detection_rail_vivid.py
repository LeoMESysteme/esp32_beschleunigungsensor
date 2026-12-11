from datetime import datetime, timedelta
from pathlib import Path
import tempfile
import unittest

try:
    import numpy as np
    import scipy
except ImportError:  # Optional for the offline research replays.
    np = None

if np is not None:
    from scripts.research import rail_vivid


@unittest.skipIf(np is None, "optional NumPy and SciPy research dependencies are missing")
class RailVividReplayTests(unittest.TestCase):
    def test_only_one_alarm_per_surveyed_site_counts_as_a_hit(self):
        track = np.array([[0, -0.001], [0, 0], [0, 0.00005], [0, 0.001]])
        sites = np.array([[0, 0], [0, 0.0005], [0, 1]])
        alarms = [{"sample": index, "decision_s": index + 0.5} for index in (1, 2, 3)]

        scores = rail_vivid.score_alarms(alarms, track, sites, 10.0, sample_rate=1)

        self.assertEqual(scores["eligible_site_ids"], [1])
        self.assertEqual(scores["hit_site_ids"], [1])
        self.assertEqual(scores["duplicate_alarms"], 1)
        self.assertEqual(scores["off_site_alarms"], 1)
        self.assertEqual(scores["signed_decision_offset_s"], [0.5])

    def test_adjacent_flagged_windows_merge_into_first_emission(self):
        alarms = rail_vivid.alarm_starts([False, True, True, False, True], samples_per_block=2000)

        self.assertEqual(alarms, [{"sample": 3000, "decision_s": 2.0},
                                  {"sample": 9000, "decision_s": 5.0}])

    def test_overlapping_tolerances_allow_two_independent_matches(self):
        track = np.array([[0, -0.00008], [0, 0.00004], [0, 0.000108]])
        sites = np.array([[0, 0], [0, 0.000108]])
        alarms = [{"sample": index, "decision_s": index + 0.5} for index in (0, 1)]

        scores = rail_vivid.score_alarms(alarms, track, sites, 10.0, sample_rate=1)

        self.assertEqual(scores["hit_site_ids"], [1, 2])
        self.assertEqual(scores["duplicate_alarms"], 0)

    def test_rail_csv_rejects_timestamp_gap_before_windows_are_scored(self):
        start = datetime(2026, 1, 1, 1, 0, 0)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "rail.csv"
            rows = ["Timestamp,Channel2,Latitude,Longitude"]
            rows.extend(f"{start + timedelta(microseconds=offset)},0.1,40.5,-77"
                        for offset in (0, 500, 1500))
            path.write_text("\n".join(rows), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "2 kHz"):
                rail_vivid.read_run(path, 2)

    def test_spectral_band_identifies_a_40_hz_tone(self):
        raw_rate = 2000
        seconds = np.arange(2 * raw_rate) / raw_rate
        signal = np.sin(2 * np.pi * 40 * seconds)

        scores = rail_vivid.feature_blocks(signal)

        self.assertEqual(scores["band_energy_1s"].shape, (2, 4))
        self.assertEqual(scores["band_energy_1s"].argmax(axis=1).tolist(), [1, 1])
        self.assertAlmostEqual(scores["time_band_1s"][1, 0], 0.7071, places=3)
