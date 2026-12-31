"""The firmware tour shows source lines: it must be built from the present firmware."""

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class FirmwareTourTest(unittest.TestCase):
    def test_the_page_matches_the_firmware(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "generate_firmware_tour.py"), "--check"],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
