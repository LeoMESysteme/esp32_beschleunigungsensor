"""Impact rule B in capture_xyz.py and events.py.

tests/fixtures/impact_rule.txt holds learned sets with their lines and window replays with their
event starts, written by tests/impact_rule_fixture.py from the reference rules.py. The firmware
code is tested against the same file in tests/impact_rule_test.cpp.
"""

import math
from pathlib import Path
import unittest

from scripts import capture_xyz as cx
from tests.test_capture_xyz import Stream

try:
    import numpy as np
    from scripts import events
except ImportError:  # numpy lives in the project .venv
    np = None

FIXTURE = Path(__file__).parent / "fixtures" / "impact_rule.txt"
WINDOW = 10000


def read_fixture():
    """Returns ([(feature, floor, q, k, z, values, lines)], [case dict])."""
    lines = iter(FIXTURE.read_text(encoding="utf-8").splitlines())
    fits, cases = [], []
    for line in lines:
        word, *rest = line.split()
        if word == "fit":
            values = np.array(next(lines).split(), np.float32)
            fits.append((int(rest[0]), *map(float, rest[1:5]), values,
                         [float(v) for v in next(lines).split()]))
        elif word == "case":
            name, channels, learn, fixed, count = rest[0], *map(int, rest[1:])
            rows = np.array([next(lines).split() for _ in range(count)], np.float32)
            assert rows.shape == (count, channels)
            cases.append({"name": name, "learn": learn, "fixed": bool(fixed), "rows": rows,
                          "rules": []})
        elif word == "rule":
            starts = [tuple(map(int, next(lines).split())) for _ in range(int(rest[5]))]
            cases[-1]["rules"].append((rest[0], *map(float, rest[1:4]), rest[4] == "1", starts))
    return fits, cases


class Device:
    """Runs the model over window rows as the monitor does and writes down the frames."""

    def __init__(self, settings, rows):
        self.model = model = events.Band(settings, hybrid=True)
        self.starts, self.groups, self.frames, self.windows = [], [], [], []
        active, quiet, length = None, 0, 0
        for number, row in enumerate(rows):
            index = number * WINDOW
            self.windows.append((index, stats(row)))
            model.begin_window(number, active is not None)
            model.judge(row, None)
            if active:
                held = active["channel"] if active["flags"] else None
                quiet = quiet + 1 if model.quiet(row, held) else 0
                length += 1
                if quiet >= settings.post_s or length >= settings.max_s:
                    self.event(2, active, index + WINDOW, 0 if quiet >= settings.post_s else 2,
                               "body_off" if active["flags"] else "off", row)
                    active = None
            else:
                channel, _ = model.strongest(row) if model.ready() else (None, False)
                flags = 0
                if channel is None and model.ready():
                    channel, flags = model.sustained(), events.FLAG_SUSTAINED
                if channel is None:
                    model.learn_window(row, number)
                else:
                    active, quiet, length = {"channel": channel, "flags": flags}, 0, 1
                    self.starts.append((number, channel, int(bool(flags))))
                    self.event(1, active, index, 0, "body_on" if flags else "on", row)
            self.groups.append(self.group(index))

    def event(self, kind, active, index, ending, line, row):
        c, first = active["channel"], active.get("raw_first")
        if first is None:
            last = self.frames[-1]["raw_end"] if self.frames else 0
            first = active["raw_first"] = max(index - self.model.settings.pre_s * WINDOW, last)
        self.frames.append({
            "kind": kind, "flags": active["flags"] | ending, "axis": c // 3, "feature": c % 3,
            "id": len(self.starts), "value": float(row[c]),
            "median": float(self.model.median[c]), "mad": float(self.model.mad[c]),
            "threshold": float(getattr(self.model, line)[c]), "raw_first": first,
            "raw_end": index if kind == 2 else 0, "index": index, "timestamp_us": 0})

    def group(self, index):
        model, s = self.model, self.model.settings
        names = ("center", "spread", "lo", "hi", "on", "off", "drop_on", "drop_off", "body_on",
                 "body_off")
        return {"index": index, "hybrid": True, "impact": s.impact_z > 0, "restored": False,
                "learned_windows": model.learned, "set_size": model.size, "channels": [
                    {**{name: float(getattr(model, name)[c]) for name in names},
                     "verdict": int(model.verdicts[c]), "run": int(model.runs[c]),
                     "longest": int(model.longest[c]),
                     "members": model.clusters[c][0] if model.clusters[c] else 0}
                    for c in range(events.CHANNELS)]}


def stats(row):
    return {"axes": {axis: {"mean": 0.0, "rms": row[3 * a], "peak": row[3 * a + 1],
                            "kurtosis": row[3 * a + 2]} for a, axis in enumerate("xyz")}}


@unittest.skipIf(np is None, "numpy not installed")
class ImpactModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fits, cls.cases = read_fixture()

    def settings(self, case, rule):
        _, q, k, z, _, _ = rule
        return events.Settings(k=k, quantile=q, learn_s=case["learn"], fixed=case["fixed"],
                               drop=False, impact_z=z)

    def rows(self, case):
        """Nine channels: a case with one axis repeats it, which keeps every decision."""
        return np.tile(case["rows"], (1, events.CHANNELS // case["rows"].shape[1]))

    def test_lines_match_the_reference(self):
        self.assertEqual(len(self.fits), 18)
        clusters = 0
        for feature, floor, q, k, z, values, expected in self.fits:
            center, spread, _, hi = events.band_stats(values, q)
            k, floor = np.float32(k), np.float32(floor)
            cluster = events.impact_cluster(values, center, spread, q)
            lines = events.impact_lines(center, spread, max(hi + k * spread, floor),
                                        max(hi + k * spread / 2, np.float32(0.8) * floor), k,
                                        floor, z, feature, cluster)
            np.testing.assert_allclose(lines, expected[:4], rtol=1e-5)
            self.assertEqual(cluster[0] if cluster else 0, expected[5])
            clusters += cluster is not None
        self.assertGreaterEqual(clusters, 6)
        self.assertLess(clusters, 18)

    def test_event_starts_match_the_reference(self):
        replays = sustained = 0
        for case in self.cases:
            rows = self.rows(case)
            for rule in case["rules"]:
                with self.subTest(case=case["name"], rule=rule[0]):
                    device = Device(self.settings(case, rule), rows)
                    # The channel can differ: the reference compares ratios, the firmware spreads.
                    self.assertEqual([(w, s) for w, _, s in device.starts],
                                     [(w, s) for w, _, s in rule[5]])
                    replays += 1
                    sustained += sum(s for *_, s in device.starts)
        self.assertEqual(replays, 20)
        self.assertGreater(sustained, 0)

    def step_recording(self):
        """A recording with impacts and a load step: its rule B replay has a sustained rise."""
        case = next(c for c in self.cases if c["name"] == "step3")
        rule = next(r for r in case["rules"] if r[0] == "z4_run")
        settings = self.settings(case, rule)
        settings.floor = tuple(float(np.float32(f)) for f in settings.floor)
        return settings, Device(settings, self.rows(case))

    def replay(self, settings, device):
        return events.replay(device.windows, None, device.frames, settings, device.groups)

    def test_a_recording_with_a_sustained_rise_matches(self):
        settings, device = self.step_recording()
        model, result = self.replay(settings, device)
        self.assertEqual(result["window_triggers"], len(device.starts))
        self.assertEqual(result["sustained_rises"], sum(s for *_, s in device.starts))
        self.assertGreater(result["sustained_rises"], 0)
        self.assertEqual(result["band_groups"], len(device.windows))
        self.assertTrue(any(model.clusters))

    def test_wrong_lines_runs_and_flags_fail(self):
        settings, device = self.step_recording()
        clustered = next(i for i, g in enumerate(device.groups) if g["channels"][1]["members"])
        for name, wrong in (("body_on", 1.001), ("body_off", 1.001), ("members", 2), ("run", 2),
                            ("longest", 2), ("on", 1.001)):
            channel = device.groups[clustered]["channels"][1]
            before = channel[name]
            channel[name] = before * wrong + (wrong == 2)
            with self.subTest(name), self.assertRaisesRegex(events.CheckError, f"channel 1 {name}"):
                self.replay(settings, device)
            channel[name] = before
        rise = next(f for f in device.frames if f["flags"] & events.FLAG_SUSTAINED)
        rise["flags"] &= ~events.FLAG_SUSTAINED
        with self.assertRaisesRegex(events.CheckError, "wrong channel, direction or value"):
            self.replay(settings, device)

    def test_another_z_is_named_as_the_likely_reason(self):
        settings, device = self.step_recording()
        settings.impact_z = 3.0
        with self.assertRaisesRegex(events.CheckError, "impact z 3, see --impact"):
            self.replay(settings, device)

    def test_a_restored_band_uses_the_lines_of_the_device(self):
        settings, device = self.step_recording()
        group = device.groups[-1]
        model = events.Band(settings, hybrid=True)
        model.restore(group)
        model.begin_window(0, False)
        self.assertTrue(model.ready())
        for c, sent in enumerate(group["channels"]):
            for name in ("on", "off", "body_on", "body_off"):
                self.assertEqual(float(getattr(model, name)[c]), sent[name])
            self.assertEqual(int(model.longest[c]), sent["longest"])

    def test_a_run_is_only_shortened_when_all_its_values_are_known(self):
        model = events.Band(events.Settings(impact_z=4.0), hybrid=True)
        for ring in model.rings:
            for _ in range(70):
                ring.append(np.float32(1))
        model.body_on[:] = 2  # no value is above it any more
        for basis, longest in ((70, 0), (71, 9)):  # 71: one window was not a finite value
            model.basis, model.longest[:] = basis, 9
            model.rescan_runs()
            self.assertEqual(model.longest.tolist(), [longest] * events.CHANNELS)

    def test_the_header_bit_selects_the_rule(self):
        header = {"k": 3.0, "floor": (0.1, 0.5, 6.0), "learn_windows": 60, "drop": True,
                  "fixed": False, "horizon_windows": 3600, "quantile": 0.99}
        chosen = events.Settings(impact_z=3.0)
        self.assertEqual(events.band_settings({**header, "impact": True}, chosen).impact_z, 3.0)
        self.assertEqual(events.band_settings({**header, "impact": True},
                                              events.Settings()).impact_z, 4.0)
        self.assertEqual(events.band_settings({**header, "impact": False}, chosen).impact_z, 0.0)


class ImpactFrameTest(unittest.TestCase):
    def recording(self, state=cx.BAND_IMPACT, body_on=0.3, body_off=0.25, info="monitor_info"):
        stream = Stream()
        header = cx.BAND_HEADER_BODY.pack(cx.STATUS_BAND_HEADER, 2, state, 1, 40, 30, 3600, 40,
                                          3.0, 0.99, 0.1, 0.5, 6.0, 0, 0)
        data = getattr(stream, info)() + stream.stats() + stream.frame(cx.STATUS, 0, header)
        for c in range(cx.BAND_CHANNELS):
            body = bytearray(cx.BAND_CHANNEL_BODY.pack(
                cx.STATUS_BAND_CHANNEL, c, 0, 255, 0.5, 0.45, -math.inf, -math.inf, 0.2, 0.01,
                0.1, 0.4, math.nan, math.nan, 0))
            if state & cx.BAND_IMPACT:
                body[48:] = cx.struct.pack(">2fHBB", body_on, body_off, 200 + c, 3, 255)
            data += stream.frame(cx.STATUS, 0, bytes(body))
        session = cx.Session()
        session.feed(data)
        return session.bands[0]

    def test_rule_b_fields_are_decoded(self):
        band = self.recording()
        self.assertTrue(band["impact"])
        channel = band["channels"][4]
        self.assertEqual((channel["members"], channel["run"], channel["longest"]), (204, 3, 255))
        # The body end may lie below the normal range, because the range includes the impacts.
        self.assertAlmostEqual(channel["body_on"], 0.3)
        self.assertAlmostEqual(channel["body_off"], 0.25)

    def test_without_the_rule_the_bytes_stay_reserved(self):
        band = self.recording(state=0)
        self.assertFalse(band["impact"])
        self.assertNotIn("body_on", band["channels"][0])

    def test_body_lines_above_the_ordinary_lines_fail(self):
        with self.assertRaisesRegex(cx.CaptureError, "body trigger"):
            self.recording(body_on=0.6)
        with self.assertRaisesRegex(cx.CaptureError, "body end"):
            self.recording(body_off=0.46)


if __name__ == "__main__":
    unittest.main()
