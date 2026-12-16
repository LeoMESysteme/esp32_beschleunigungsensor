"""Baseline recordings for the XYZ setup work: the tools must keep reading them the same way.

tests/fixtures/xyz_setup/manifest.json names the origin and the expected result of every recording.
"""
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import capture_xyz  # noqa: E402

try:
    from scripts import events, window_stats
except ImportError:  # NumPy is optional for the capture tools
    events = window_stats = None

FIXTURES = ROOT / "tests" / "fixtures" / "xyz_setup"
MANIFEST = json.loads((FIXTURES / "manifest.json").read_text(encoding="utf-8"))


def load(entry):
    return gzip.decompress((FIXTURES / entry["file"]).read_bytes())


class XyzSetupFixtures(unittest.TestCase):
    def test_every_recording_is_listed(self):
        self.assertEqual({entry["file"] for entry in MANIFEST["recordings"]},
                         {path.name for path in FIXTURES.glob("*.gz")})

    def test_recordings_match_their_expected_values(self):
        for entry in MANIFEST["recordings"]:
            with self.subTest(entry["file"]):
                data = load(entry)
                self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])
                if "capture_error" in entry:
                    with self.assertRaisesRegex(capture_xyz.CaptureError, entry["capture_error"]):
                        capture_xyz.verify(io.BytesIO(data))
                    continue
                report = capture_xyz.verify(io.BytesIO(data))
                self.assertEqual({key: report[key] for key in entry["verify"]}, entry["verify"])

    def test_first_band_group_shows_how_the_session_started(self):
        for entry in MANIFEST["recordings"]:
            if "first_band" not in entry:
                continue
            with self.subTest(entry["file"]):
                session = capture_xyz.Session()
                session.feed(load(entry))
                first = session.bands[0]
                self.assertEqual(first["index"], 0)
                self.assertEqual({key: first[key] for key in entry["first_band"]},
                                 entry["first_band"])
                if "complete_band_groups" in entry:
                    self.assertEqual(len(session.bands), entry["complete_band_groups"])

    @unittest.skipIf(window_stats is None, "window_stats.py needs NumPy")
    def test_full_rate_windows_match_the_raw_samples(self):
        for entry in MANIFEST["recordings"]:
            if "window_stats" not in entry:
                continue
            with self.subTest(entry["file"]), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "recording.xyz"
                path.write_bytes(load(entry))
                result = window_stats.check(path)
                self.assertEqual({key: result[key] for key in entry["window_stats"]},
                                 entry["window_stats"])

    @unittest.skipIf(events is None, "events.py needs NumPy")
    def test_events_match_the_reference_model(self):
        for entry in MANIFEST["recordings"]:
            if "events_check" not in entry:
                continue
            with self.subTest(entry["file"]), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "recording.xyz"
                path.write_bytes(load(entry))
                result = events.check(path, events.Settings())
                self.assertEqual({key: result[key] for key in entry["events_check"]},
                                 entry["events_check"])


if __name__ == "__main__":
    unittest.main()
