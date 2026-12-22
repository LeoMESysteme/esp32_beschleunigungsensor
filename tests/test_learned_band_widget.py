"""The learned band of the website (site/theme/widgets/learned-band.js) against scripts/events.py."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

try:
    import numpy as np
    from scripts import events
except ImportError:  # numpy lives in the project .venv
    np = None

ROOT = Path(__file__).resolve().parent.parent
CASES = [(what, size, learn, k, fixed) for what in ("knock", "step", "growth", "stop")
         for size in (0.0, 0.4, 1.0) for learn, k in ((30, 0.5), (120, 3), (300, 10))
         for fixed in (False, True)]
SCRIPT = """
import { model } from "./site/widget-tests/load.mjs";
const m = model("learned-band");
console.log(JSON.stringify(%s.map(([what, size, learn, k, fixed]) => {
  const values = m.level(what, size), { rows, events } = m.run(values, { learn, k, fixed });
  return { values, events, on: rows.map((r) => r.armed ? r.on : null),
           dropOff: rows.map((r) => r.armed ? r.dropOff : null), learned: rows.map((r) => r.learned) };
})));
"""


@unittest.skipUnless(np is not None and shutil.which("node"), "needs numpy and node")
class LearnedBandWidgetTest(unittest.TestCase):
    def reference(self, values, learn, k, fixed):
        """One X RMS channel through the band model, with the event rules of monitor::window()."""
        settings = events.Settings(k=k, learn_s=learn, fixed=fixed)
        band, found, event, quiet = events.Band(settings, hybrid=True), [], None, 0
        on, drop_off, learned = [], [], []
        for number, value in enumerate(values):
            window = np.array([value, 1, 3] + [0.2, 1, 3] * 2, np.float32)
            band.begin_window(number, event is not None)
            band.judge(window, None)
            armed = band.ready()
            on.append(float(band.on[0]) if armed else None)
            drop_off.append(float(band.drop_off[0]) if armed else None)
            before = len(band.rings[0])
            if event is not None:
                quiet = quiet + 1 if band.quiet(window) else 0
                if quiet >= settings.post_s or number + 1 - event[0] >= settings.max_s:
                    found.append((*event, number + 1))
                    event = None
            else:
                channel, drop = band.strongest(window) if armed else (None, False)
                if channel is None:
                    band.learn_window(window, number)
                else:
                    event, quiet = (number, drop), 0
            learned.append(len(band.rings[0]) > before)
        if event is not None:
            found.append((*event, None))
        return found, on, drop_off, learned

    def test_same_events_lines_and_learned_windows(self):
        done = subprocess.run(["node", "--input-type=module", "-"], cwd=ROOT, text=True,
                              input=SCRIPT % json.dumps(CASES), capture_output=True, check=True)
        for case, widget in zip(CASES, json.loads(done.stdout), strict=True):
            with self.subTest(case):
                found, on, drop_off, learned = self.reference(widget["values"], *case[2:])
                self.assertEqual([(e["start"], e["drop"], e["end"]) for e in widget["events"]], found)
                self.assertEqual(widget["learned"], learned)
                for ours, theirs in ((widget["on"], on), (widget["dropOff"], drop_off)):
                    self.assertEqual([v is None for v in ours], [v is None for v in theirs])
                    self.assertTrue(np.allclose([v for v in ours if v is not None],
                                                [v for v in theirs if v is not None], rtol=1e-5))


if __name__ == "__main__":
    unittest.main()
