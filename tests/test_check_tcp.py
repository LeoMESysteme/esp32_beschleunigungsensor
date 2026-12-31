"""The verdict of check_tcp.py: a run counts as complete only when data arrived."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

try:
    import check_tcp
except ModuleNotFoundError:  # no pyserial
    check_tcp = None


@unittest.skipIf(check_tcp is None, "pyserial is not installed")
class CheckTcpTest(unittest.TestCase):
    def found(self, **changes):
        capture = {"ended_by": "client", "received_s": 60.0, "signal_s": 59.9, "samples": 1597000,
                   "ring": {"dropped_blocks": 0, "fifo_spi_tag": [0, 0, 0]}, **changes}
        link = {"send_timeouts": 0}
        return check_tcp.problems([capture], link, link, [])

    def test_a_complete_run_passes(self):
        self.assertEqual(self.found(), [])

    def test_a_short_run_without_data_fails(self):
        self.assertEqual(self.found(received_s=1.4, signal_s=0.0, samples=0),
                         ["no samples arrived"])


if __name__ == "__main__":
    unittest.main()
