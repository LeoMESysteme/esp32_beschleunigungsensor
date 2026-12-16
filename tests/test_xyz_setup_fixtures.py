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
    from scripts import events
except ImportError:  # NumPy is optional for the capture tools
    events = None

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
