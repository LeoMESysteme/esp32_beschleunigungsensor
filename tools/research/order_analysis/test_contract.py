"""Golden test for a second implementation of the scoring rules.

reference() is written from contract.md alone, in plain Python without
NumPy, the way a JavaScript mirror would do it. It must give the values in
every example file and agree with analysis.py on harder signatures.

Run with python -m unittest discover -s tools/research/order_analysis.
"""
import json
import math
from pathlib import Path
import unittest

if __package__:
    from . import analysis, signals
else:
    import analysis
    import signals

KEYS = ("BPFO", "BPFI", "BSF", "FTF")


def reference(envelope, step, nominal, repaired):
    """Return {component: (score_db, confidence, suspect)} per contract.md."""
    rev = math.floor(1/step + .5)
    count = len(envelope)
    axis = [i/rev for i in range(count)]
    ratio = .5

    def line(centre, half):
        best = None
        if centre > .1:
            for i in range(count):
                if abs(axis[i]-centre) <= half and (best is None or envelope[i] > envelope[best]):
                    best = i
        return (0., centre) if best is None else (envelope[best], axis[best])

    def contrast(order):
        half = max(.025*order, .65/rev)
        peak, at = line(order, half)
        side = sorted(envelope[i] for i in range(count)
                      if half+2/rev < abs(axis[i]-order) < half+1.5 and axis[i] > .1)
        floor = 1e-8
        if side:
            middle = len(side)//2
            median = side[middle] if len(side) % 2 else (side[middle-1]+side[middle])/2
            floor = max(1e-8, median)
        return dict(at=at, peak=peak, score=20*math.log10(max(peak, floor)/floor))

    found = {key: dict(order=nominal[key], **contrast(nominal[key])) for key in KEYS}
    harmonics = dict(BPFO=2, BPFI=2, BSF=4, FTF=1)
    for key in KEYS:
        c = found[key]
        c["carriers"] = [(c["at"], c["peak"])]
        for m in range(2, harmonics[key]+1):
            h = contrast(m*c["order"])
            c["carriers"].append((h["at"], h["peak"]))
    ball = found["BSF"]
    carriers = ball["carriers"][:2]
    twice = contrast(2*ball["order"])
    if twice["score"] > ball["score"]:
        ball.update(twice)

    def spacing(order):
        first, s = line(order, .1*order)
        for multiple in (2, 4, 8):
            peak, at = line(multiple*s, 2/rev)
            if peak < ratio*first:
                break
            s = at/multiple
        return s, [first, line(2*s, 2/rev)[0], line(3*s, 2/rev)[0]]

    combs = {key: spacing(found[key]["order"]) for key in KEYS}
    owners = {}
    # 1. Comb
    for key in KEYS:
        c = found[key]
        if c["score"] < 10:
            continue
        for other in sorted(KEYS, key=lambda name: found[name]["order"]):
            s, lines = combs[other]
            k = math.floor(c["at"]/s + .5)
            if (found[other]["order"] >= c["order"] or k < 2 or abs(c["at"]-k*s) > 2/rev
                    or min(lines) < ratio*c["peak"]):
                continue
            if min(line(c["at"]-s, 2/rev)[0], line(c["at"]+s, 2/rev)[0]) >= ratio*c["peak"]:
                owners[key] = other
                break
    # 2. Shaft comb
    for s in (1., 2.):
        lines = [line(m*s, 2/rev)[0] for m in (1, 2, 3)]
        for key in KEYS:
            c = found[key]
            k = math.floor(c["at"]/s + .5)
            if (key in owners or c["score"] < 10 or k < 1 or abs(c["at"]-k*s) > 2/rev
                    or min(lines) < ratio*c["peak"]):
                continue
            below = line((k-1)*s, 2/rev)[0] if k >= 2 else math.inf
            if min(below, line((k+1)*s, 2/rev)[0]) >= ratio*c["peak"]:
                owners[key] = "shaft"
    # 3. Sideband
    cage, cage_lines = combs["FTF"]
    candidates = []
    for rank, (head, step_) in enumerate((("BPFO", 1.), ("BPFI", 1.), ("BSF", cage))):
        if head in owners or found[head]["score"] < 10:
            continue
        for key in KEYS:
            c = found[key]
            if c["score"] < 16 or key in owners or key == head:
                continue
            best = 0.
            for at, peak in found[head]["carriers"]:
                for n in (-4, -3, -2, -1, 1, 2, 3, 4):
                    if (peak >= ratio*c["peak"] and abs(c["at"]-(at+n*step_)) <= 2/rev
                            and line(at-n*step_, 2/rev)[0] >= ratio*c["peak"]):
                        best = max(best, peak)
            if best > 0:
                candidates.append((-best, rank, KEYS.index(key), key, head))
    for _, _, _, key, head in sorted(candidates):
        if key not in owners and head not in owners:
            owners[key] = head
    # 4. Modulation
    if (found["FTF"]["score"] >= 16 and ball["score"] >= 10 and "BSF" not in owners
            and "FTF" not in owners):
        sidebands = any(min(line(at-cage, 2/rev)[0], line(at+cage, 2/rev)[0]) >= ratio/2*peak
                        for at, peak in carriers if peak >= ratio*ball["peak"])
        if sidebands and min(cage_lines[1], cage_lines[2]) < .7*cage_lines[0]:
            owners["FTF"] = "BSF"
    # Result
    final = {key: found[key]["score"] for key in KEYS}
    for member in owners:
        top = member
        while top in owners:
            top = owners[top]
        if top != "shaft":
            final[top] = max(final[top], found[member]["score"])
    result = {}
    for key in KEYS:
        mine = key not in owners
        confidence = min(1., max(0., (final[key]-10)/16)) * (.75 if repaired else 1) * mine
        result[key] = (round(final[key], 3), round(confidence, 3), mine and final[key] >= 16)
    return result, owners


class Golden(unittest.TestCase):
    def test_every_example_follows_from_its_envelope_spectrum(self):
        files = sorted((Path(__file__).parent/"examples").glob("*.json"))
        self.assertEqual(len(files), 8)
        scored = 0
        for file in files:
            r = json.loads(file.read_text(encoding="utf-8"))
            if not r["spectrum"]:
                continue
            scored += 1
            got, _ = reference(r["spectrum"]["envelope_g"], r["spectrum"]["step"],
                               {key: c["order"] for key, c in r["components"].items()},
                               r["quality"]["repaired"])
            for key, c in r["components"].items():
                with self.subTest(file=file.name, component=key):
                    self.assertEqual(got[key], (c["score_db"], c["confidence"], c["suspect"]))
        self.assertEqual(scored, 7)

    def test_geometry_warnings(self):
        self.assertEqual(analysis.geometry_warnings(analysis.GEOMETRY), [])
        got = analysis.geometry_warnings(dict(balls=10, ball_mm=8, pitch_mm=40, angle_deg=0))
        self.assertEqual([(w["component"], w["near"], w["kind"]) for w in got],
                         [("BPFO", 4., "whole"), ("BPFI", 6., "whole"), ("BPFI", 6., "races")])

    def test_geometry_warning_cases_are_current(self):
        import geometry_warning_cases as cases
        self.assertEqual(cases.TARGET.read_text(encoding="utf-8"), cases.text())

    def test_reference_agrees_with_analysis_where_the_rules_decide(self):
        o = analysis.orders(analysis.GEOMETRY)
        thirteen = dict(balls=13, ball_mm=7.5, pitch_mm=38.5, angle_deg=25)
        plus1 = dict(balls=8, ball_mm=5, pitch_mm=40, angle_deg=0)
        plus2 = dict(balls=10, ball_mm=8, pitch_mm=40, angle_deg=0)
        cases = {   # name: (geometry, [impacts keywords], owners that must occur)
            "cage comb": (analysis.GEOMETRY, [dict(order=o["FTF"], amplitude=.6)], {"BPFO": "FTF"}),
            "inner race in a load zone": (
                analysis.GEOMETRY, [dict(order=o["BPFI"], amplitude=.3, zone=(1, 120))],
                {"BSF": "BPFI"}),
            "ball in a load zone": (
                analysis.GEOMETRY,
                [dict(order=2*o["BSF"], amplitude=.3, hits=(1, .5), zone=(o["FTF"], 120))],
                {"FTF": "BSF"}),
            "two faults": (analysis.GEOMETRY, [dict(order=o["BPFO"], amplitude=.2),
                                               dict(order=2*o["BSF"], amplitude=.2)], {}),
            "other geometry": (thirteen, [dict(order=2*analysis.orders(thirteen)["BSF"],
                                               amplitude=.3, hits=(1, .5),
                                               zone=(analysis.orders(thirteen)["FTF"], 360))], None),
            # Package R: one case per new rule, on geometries where it decides.
            "outer race at the shaft order": (
                plus1, [dict(order=analysis.orders(plus1)["BPFO"], amplitude=.3,
                             modulation=(1, 1.))], {"BPFI": "BPFO"}),
            "inner race harmonic with sidebands": (
                plus1, [dict(order=analysis.orders(plus1)["BPFI"], amplitude=.3,
                             zone=(1, 180))], None),
            "impacts once per revolution": (plus2, [dict(order=1., amplitude=.3)],
                                            {"BPFO": "shaft", "BPFI": "shaft"}),
            "impacts twice per revolution": (plus2, [dict(order=2., amplitude=.3)],
                                             {"BPFO": "shaft", "BPFI": "shaft"}),
        }
        seen = {}
        for name, (geometry, faults, expected) in cases.items():
            for seed in (3, 4):
                x, p = signals.simulate(None, 6, 1100, 1900, 12, seed)
                for fault in faults:
                    shaft_locked = fault["order"] in (1., 2.)
                    x = x + signals.impacts(seconds=6, rpm0=1100, rpm1=1900,
                                            slip=0 if shaft_locked else .012*(-1)**seed, **fault)
                r = analysis.analyse(x, p, 12, geometry=geometry)
                got, owners = reference(r["spectrum"]["envelope_g"], r["spectrum"]["step"],
                                        {key: c["order"] for key, c in r["components"].items()},
                                        r["quality"]["repaired"])
                seen[name] = owners
                for key, c in r["components"].items():
                    with self.subTest(case=name, seed=seed, component=key):
                        self.assertEqual(got[key], (c["score_db"], c["confidence"], c["suspect"]))
                if expected is not None:
                    with self.subTest(case=name, seed=seed):
                        self.assertLessEqual(expected.items(), owners.items())
        # The cases must exercise the rules, or the test proves little.
        self.assertIn("FTF", set(seen["cage comb"].values()))
        self.assertIn("BPFI", set(seen["inner race in a load zone"].values()))
        self.assertEqual(seen["ball in a load zone"].get("FTF"), "BSF")
        self.assertEqual(seen["outer race at the shaft order"].get("BPFI"), "BPFO")
        self.assertEqual(seen["impacts once per revolution"].get("BPFI"), "shaft")
        # Twice the inner race order minus one is 8.0: the rolling element line
        # belongs to the inner race sidebands, or to the comb at whole orders
        # that the load zone also makes.
        self.assertIn("BSF", seen["inner race harmonic with sidebands"])

    def test_modulation_rule_uses_only_the_first_two_ball_carriers(self):
        # Cage sidebands only around three times the spin order: the harmonic
        # carriers of the sideband rule must not let the ball own the cage.
        rev, nominal = 20, analysis.orders(analysis.GEOMETRY)
        envelope = [1e-3]*(12*rev+1)
        for order, amplitude in ((.4, .05), (2.4, .01), (7.2, .01), (6.8, .004), (7.6, .004)):
            envelope[round(order*rev)] = amplitude
        owners = {}
        got = analysis.indicators(envelope, rev, nominal, 0, owners)
        ref, ref_owners = reference(envelope, 1/rev, nominal, 0)
        self.assertNotIn("FTF", owners)
        self.assertTrue(got["FTF"]["suspect"])
        self.assertEqual(ref_owners, owners)
        for key, c in got.items():
            self.assertEqual(ref[key], (c["score_db"], c["confidence"], c["suspect"]))

    def test_scores_follow_a_chain_of_owners_to_its_top(self):
        scores = dict(BPFO=30., BPFI=12., BSF=20., FTF=18.)
        found = {key: dict(order=order, at=order, peak=1., score_db=scores[key])
                 for key, order in analysis.orders(analysis.GEOMETRY).items()}
        original = analysis.contrast, analysis.explain
        # Harmonic carriers at three and four times an order find no line here.
        analysis.contrast = lambda envelope, axis, rev, order: next(
            (dict(at=c["at"], peak=c["peak"], score_db=c["score_db"])
             for c in found.values() if c["order"] in (order, order/2)),
            dict(at=order, peak=0., score_db=0.))
        analysis.explain = lambda *_: dict(BPFO="FTF", FTF="BSF")
        try:
            got = analysis.indicators([0.]*300, 20, {key: c["order"] for key, c in found.items()})
        finally:
            analysis.contrast, analysis.explain = original
        self.assertEqual(got["BSF"], dict(score_db=30., confidence=1., suspect=True))
        self.assertEqual(got["FTF"], dict(score_db=18., confidence=0., suspect=False))
        self.assertEqual(got["BPFO"], dict(score_db=30., confidence=0., suspect=False))
        self.assertEqual(got["BPFI"], dict(score_db=12., confidence=.125, suspect=False))


if __name__ == "__main__":
    unittest.main()
