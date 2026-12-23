"""Run the scripts printed in docs/usb-schnittstellen.md, section 4.7, on a small recording."""

import contextlib
import csv
import importlib.util
import io
import re
import struct
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

from tests.test_capture_xyz import Stream, cx

PAGE = Path(__file__).resolve().parents[1] / "docs" / "usb-schnittstellen.md"
GAIN = 0.061e-3 * 9.80665


def snippets():
    section = PAGE.read_text("utf-8").split("### 4.7 ")[1].split("\n## ")[0]
    blocks = re.findall(r"^( *)```python\n(.*?)^ *```", section, re.M | re.S)
    return [textwrap.dedent(code) for _, code in blocks]


def recording():
    """Two blocks. The sample number is on X, its negative on Y, the limit of the sensor on Z."""
    stream = Stream()
    data = stream.info()
    for block in range(2):
        xyz = b"".join(struct.pack(">3h", n, -n, 32764) for n in range(64 * block, 64 * block + 64))
        data += stream.frame(cx.RAW, 64 * block, cx.RAW_HEAD.pack(0, 3, 64) + xyz,
                             100 + 2400 * block)
    return data + stream.status()


class SnippetTest(unittest.TestCase):
    def run_script(self, code, folder):
        source, target = Path(folder, "smoke.xyz"), Path(folder, "smoke.csv")
        source.write_bytes(recording())
        names = {}
        printed = io.StringIO()
        with mock.patch.object(sys, "argv", ["to_table.py", str(source), str(target)]):
            with contextlib.redirect_stdout(printed):
                exec(compile(code, "to_table.py", "exec"), names)
        return names, target, printed.getvalue()

    def test_table(self):
        with tempfile.TemporaryDirectory() as folder:
            names, target, _ = self.run_script(snippets()[0], folder)
            with target.open(newline="") as table:
                rows = list(csv.reader(table))
        self.assertEqual(rows[0], ["time_s", "x_m_s2", "y_m_s2", "z_m_s2"])
        self.assertEqual(len(rows), 1 + 128)
        self.assertAlmostEqual(float(rows[101][0]), 100 / names["rate"], places=6)
        for value, count in zip(rows[101][1:], (100, -100, 32764)):
            self.assertAlmostEqual(float(value), count * GAIN, places=4)

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "needs numpy")
    def test_numpy(self):
        script, ending = snippets()
        head, found, _ = script.partition("with open(sys.argv[2]")
        self.assertTrue(found)
        with tempfile.TemporaryDirectory() as folder:
            names, _, printed = self.run_script(head + ending, folder)
        self.assertEqual(names["xyz"].shape, (128, 3))
        self.assertAlmostEqual(names["xyz"][100][1], -100 * GAIN, places=5)
        self.assertIn("samples at the limit: [  0   0 128]", printed)


if __name__ == "__main__":
    unittest.main()
