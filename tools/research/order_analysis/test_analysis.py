import json
import math
from pathlib import Path
import unittest

import numpy as np
from analysis import analyse, orders, GEOMETRY


class Tracking(unittest.TestCase):
    def setUp(self):
        self.p = np.arange(600) / 300
        t = np.arange(20000) / 10000
        self.x = .05 * np.sin(2*np.pi*25*t) + (1 + .6*np.cos(2*np.pi*90*t))*np.sin(2*np.pi*3000*t)

    def test_orders(self):
        np.testing.assert_allclose(list(orders(GEOMETRY).values()), [3.6, 5.4, 2.4, .4])
        for bad in (dict(balls=0), dict(ball_mm=40), dict(angle_deg=90)):
            with self.assertRaises(ValueError):
                orders({**GEOMETRY, **bad})

    def test_tracking(self):
        r = analyse(self.x, self.p, 12)
        self.assertAlmostEqual(r["speed_rpm"], 1500)
        s = r["spectrum"]
        self.assertAlmostEqual(np.argmax(s["raw_g"])*s["step"], 1)
        self.assertAlmostEqual(np.argmax(s["envelope_g"])*s["step"], 3.6, delta=.02)
        self.assertTrue(r["components"]["BPFO"]["suspect"])
        json.dumps(r, allow_nan=False)

    def test_bad_windows(self):
        for p in ([], self.p[::-1], self.p[:80], np.delete(self.p, [20,21]), [np.nan]*500):
            r = analyse(self.x, p, 12)
            self.assertIsNone(r["components"]["BPFO"]["suspect"])
            self.assertEqual(r["quality"]["state"], "invalid")
            json.dumps(r, allow_nan=False)

    def test_missing_edge(self):
        r = analyse(self.x, np.delete(self.p, 300), 12)
        self.assertEqual(r["quality"]["repaired"], 1)
        self.assertEqual(r["quality"]["state"], "degraded")
        self.assertAlmostEqual(r["speed_rpm"], 1500)

    def test_cage_harmonics(self):
        from signals import simulate
        x, p = simulate(.4, 2, 1200, 1800, 12, 42, amplitude=.12)
        r = analyse(x, p, 12)
        self.assertEqual([k for k,c in r["components"].items() if c["suspect"]], ["FTF"])

    def test_no_signal(self):
        r = analyse(self.x*0, self.p, 12)
        self.assertFalse(any(c["suspect"] for c in r["components"].values()))

    def test_cage_comb_with_slip_and_missing_fundamental(self):
        # 5 % cage slip moves the fundamental out of its window. The comb
        # still must not be reported as another component.
        from signals import simulate
        x, p = simulate(.4, 5, 1500, 1500, 12, 3, slip=.05, amplitude=.12)
        r = analyse(x, p, 12)
        self.assertEqual([k for k, c in r["components"].items() if c["suspect"]], ["FTF"])
        self.assertEqual(r["components"]["BPFO"]["confidence"], 0)

    def test_outer_race_above_a_cage_comb_stays_suspect(self):
        from signals import simulate
        cage, p = simulate(.4, 5, 1500, 1500, 12, 3, amplitude=.12)
        outer, _ = simulate(3.6, 5, 1500, 1500, 12, 4, amplitude=.12)
        r = analyse(cage+outer, p, 12)
        suspects = [k for k, c in r["components"].items() if c["suspect"]]
        self.assertIn("BPFO", suspects)
        self.assertNotIn("BPFI", suspects)
        self.assertNotIn("BSF", suspects)

    def suspects(self, x, p, ppr=12):
        return [k for k, c in analyse(x, p, ppr)["components"].items() if c["suspect"]]

    def test_inner_race_in_a_load_zone_is_not_the_outer_race(self):
        # Shaft sidebands around the inner race order are not a comb of the
        # outer race order: 5.4 / 3.6 is not a whole number.
        from signals import simulate
        for width in (120, 180, 360):
            for slip in (-.016, 0, .016):
                x, p = simulate(5.4, 8, 1050, 1950, 12, 6, slip=slip, amplitude=.1,
                                zone=(1, width))
                with self.subTest(width=width, slip=slip):
                    self.assertEqual(self.suspects(x, p), ["BPFI"])

    def test_rolling_element_at_twice_the_spin_order(self):
        from signals import simulate
        cases = [dict(), dict(hits=(1, .5)), dict(hits=(1, .5), zone=(.4, 360)),
                 dict(hits=(1, .5), zone=(.4, 180))]
        for fault in cases:
            x, p = simulate(4.8, 8, 1050, 1950, 12, 6, slip=.016, amplitude=.1, **fault)
            with self.subTest(fault=fault):
                self.assertEqual(self.suspects(x, p), ["BSF"])

    def test_two_faults(self):
        from signals import impacts, simulate
        x, p = simulate(None, 8, 1050, 1950, 12, 6)
        add = {"BPFO": dict(order=3.6), "BPFI": dict(order=5.4, zone=(1, 180)),
               "BSF": dict(order=4.8, hits=(1, .5)), "FTF": dict(order=.4)}
        for pair in (("BPFO", "BPFI"), ("BPFO", "BSF"), ("BPFI", "BSF"), ("BPFO", "FTF"),
                     ("BPFI", "FTF"), ("BSF", "FTF")):
            y = x.copy()
            for i, key in enumerate(pair):
                y += impacts(
                    add[key]["order"], 8, 1050, 1950, slip=(.016, -.01)[i],
                    amplitude=.3 if key == "FTF" else .1,
                    **{k: v for k, v in add[key].items() if k != "order"})
            with self.subTest(pair=pair):
                self.assertEqual(sorted(self.suspects(y, p)), sorted(pair))

    def test_steep_ramp_at_the_window_edge_is_not_a_gap(self):
        # With one pulse per revolution the first interval of a rising ramp is
        # 1.3 times the third. A median padded with zeros took the smallest
        # of the three as reference and rejected the window.
        from analysis import phase
        from signals import simulate
        for first, last in ((300, 840), (840, 300)):
            _, p = simulate(None, 2, first, last, 1, 6, pulse_offset=.4)
            with self.subTest(first=first):
                self.assertGreater(max(p[1]-p[0], p[-1]-p[-2])/min(p[3]-p[2], p[-3]-p[-4]), 1.25)
                turns, speed, repaired = phase(p, 1, 2)
                self.assertEqual(repaired, 0)
                np.testing.assert_allclose(np.diff(turns), 1)
        # A missing pulse next to the edge stays ambiguous and is rejected.
        _, p = simulate(None, 2, 600, 600, 12, 6)
        with self.assertRaises(ValueError):
            phase(np.delete(p, 1), 12, 2)

    def test_rising_and_falling_ramp_with_one_pulse_per_revolution(self):
        from signals import simulate
        for first, last in ((840, 360), (360, 840)):
            x, p = simulate(3.6, 4, first, last, 1, 6, slip=.016, amplitude=.1, pulse_offset=.4)
            with self.subTest(first=first):
                self.assertEqual(self.suspects(x, p, 1), ["BPFO"])

    def test_load_zone_is_passed_on(self):
        self.assertNotIn("load_zone_deg", analyse(self.x, self.p, 12))
        r = analyse(self.x, self.p, 12, load_zone_deg=[300, 60])
        self.assertEqual(r["load_zone_deg"], [300, 60])
        self.assertNotIn("load_zone_deg", r["geometry"])
        for bad in ([10, 10], [0, 360], [-1, 5], [1, 2, 3]):
            with self.assertRaises(ValueError):
                analyse(self.x, self.p, 12, load_zone_deg=bad)

    def test_orders_are_rounded_in_json(self):
        text = json.dumps(analyse(self.x, self.p, 12))
        self.assertIn('"order": 5.4,', text)
        self.assertNotIn("5.39999", text)

    def test_fewer_points_per_revolution(self):
        fine = analyse(self.x, self.p, 12)
        coarse = analyse(self.x, self.p, 12, points_per_rev=64)
        for key in ("raw_g", "envelope_g"):
            np.testing.assert_allclose(coarse["spectrum"][key], fine["spectrum"][key],
                                       atol=2e-4*max(fine["spectrum"][key]))
        self.assertEqual(coarse["spectrum"]["step"], fine["spectrum"]["step"])

    def test_whole_orders_removed(self):
        """A line at exactly order 4 (100 Hz at 1500 rpm, as twice the mains)
        lies in the window of twice the rolling element order of a 6203 and
        raises it. whole_orders="remove" takes it out and keeps an outer race
        line at 3.054."""
        kat_6203 = dict(balls=8, ball_mm=6.75, pitch_mm=28.55, angle_deg=0)
        t = np.arange(100000) / 10000
        noise = np.random.default_rng(1).normal(0, .3, len(t))
        carrier = np.sin(2*np.pi*3000*t)
        shaft = (1 + .5*np.cos(2*np.pi*100*t))*carrier + noise
        p = np.arange(0, 10, 1/25)
        keep = analyse(shaft, p, 1, geometry=kat_6203)
        gone = analyse(shaft, p, 1, geometry=kat_6203, whole_orders="remove")
        self.assertTrue(keep["components"]["BSF"]["suspect"])
        self.assertFalse(any(c["suspect"] for c in gone["components"].values()))
        np.testing.assert_array_equal(gone["spectrum"]["raw_g"], keep["spectrum"]["raw_g"])
        fault = (1 + .5*np.cos(2*np.pi*3.054*25*t))*carrier + noise
        self.assertTrue(analyse(fault, p, 1, geometry=kat_6203,
                                whole_orders="remove")["components"]["BPFO"]["suspect"])
        with self.assertRaises(ValueError):
            analyse(shaft, p, 1, whole_orders="notch")


class Contract(unittest.TestCase):
    """The rules of contract.md, applied to the committed examples."""
    folder = Path(__file__).parent / "examples"

    def check(self, r):
        self.assertEqual(set(r) - {"load_zone_deg"},
                         {"schema", "cycle_number", "config_id", "speed_rpm", "geometry",
                          "quality", "components", "spectrum"})
        if "load_zone_deg" in r:
            start, end = r["load_zone_deg"]
            self.assertTrue(0 <= start < 360 and 0 <= end < 360 and start != end)
        self.assertEqual(r["schema"], "bearing/1")
        for key in ("cycle_number", "config_id"):
            self.assertTrue(isinstance(r[key], int) and 0 <= r[key] < 2**32)
        self.assertEqual(set(r["geometry"]), {"balls", "ball_mm", "pitch_mm", "angle_deg"})
        self.assertEqual(set(r["quality"]), {"state", "reason", "repaired"})
        state = r["quality"]["state"]
        self.assertIn(state, ("ok", "degraded", "invalid"))
        self.assertEqual(list(r["components"]), ["BPFO", "BPFI", "BSF", "FTF"])
        for c in r["components"].values():
            self.assertEqual(set(c), {"order", "hz", "score_db", "confidence", "suspect"})
            self.assertTrue(c["order"] > 0 and c["order"] == round(c["order"], 6))
            if state == "invalid":
                self.assertEqual([c[k] for k in ("hz", "score_db", "confidence", "suspect")], [None]*4)
            else:
                self.assertTrue(c["hz"] > 0 and math.isfinite(c["score_db"]))
                self.assertTrue(0 <= c["confidence"] <= 1)
                self.assertIsInstance(c["suspect"], bool)
                self.assertAlmostEqual(c["hz"], c["order"]*r["speed_rpm"]/60, places=6)
        if state == "invalid":
            self.assertTrue(r["quality"]["reason"])
            self.assertIsNone(r["speed_rpm"])
            self.assertIsNone(r["spectrum"])
        else:
            self.assertGreater(r["speed_rpm"], 0)
            self.assertEqual((state == "degraded"), r["quality"]["repaired"] > 0)
            s = r["spectrum"]
            self.assertEqual(set(s), {"step", "raw_g", "envelope_g"})
            self.assertGreater(s["step"], 0)
            self.assertEqual(len(s["raw_g"]), len(s["envelope_g"]))
            self.assertTrue(all(math.isfinite(a) and a >= 0 for a in s["raw_g"]+s["envelope_g"]))

    def test_examples_follow_the_contract_and_are_current(self):
        from study import example_files
        expected = {"healthy": [], "BPFO": ["BPFO"], "BPFI": ["BPFI"], "BSF": ["BSF"],
                    "FTF": ["FTF"], "invalid": [], "degraded": ["BPFO"], "load_zone": ["BPFO"]}
        names = []
        for name, text in example_files():
            names.append(name)
            with self.subTest(name=name):
                self.assertEqual((self.folder/(name+".json")).read_bytes().decode("utf-8"), text)
                r = json.loads(text)
                self.check(r)
                self.assertEqual("load_zone_deg" in r, name == "load_zone")
                self.assertEqual([k for k, c in r["components"].items() if c["suspect"]],
                                 expected[name])
        self.assertEqual(sorted(names), sorted(f.stem for f in self.folder.glob("*.json")))
        self.assertEqual(sorted(names), sorted(expected))


if __name__ == "__main__":
    unittest.main()
