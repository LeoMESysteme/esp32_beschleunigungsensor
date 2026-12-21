"""Unit tests of rules_variant.py on synthetic envelope order spectra.

    python -I test_rules.py

No data set is needed. The identity over every cached record and simulated
window is checked by rules_score.py.
"""
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
ORDER = HERE.parent/"order_analysis"
sys.path.insert(0, str(ORDER))
sys.path.insert(0, str(HERE))

import numpy as np                      # noqa: E402
import analysis                         # noqa: E402
import rules_variant as rv              # noqa: E402

G6203 = dict(balls=8, ball_mm=6.75, pitch_mm=28.55, angle_deg=0)    # whole warnings on all
G6205 = dict(balls=9, ball_mm=7.94, pitch_mm=39.04, angle_deg=0)    # no warning
REV = 200


def spectrum(lines, rev=REV, top=12, seed=1, floor=.001):
    """Noise floor with Hann-shaped lines: {order: amplitude}. An order on a
    bin gives the three bins of the window, any other the nearest bins."""
    rng = np.random.default_rng(seed)
    e = floor*(.5 + rng.random(top*rev+1))
    e[0] = 0
    for order, amplitude in lines.items():
        i = int(round(order*rev))
        e[i] += amplitude
        e[i-1] += amplitude/2
        e[i+1] += amplitude/2
    return e


def suspects(scored):
    return [k for k, c in scored.items() if c["suspect"]]


class Identity(unittest.TestCase):
    def same(self, envelope, rev, geometry):
        nominal = analysis.orders(geometry)
        self.assertEqual(rv.indicators_r2(envelope, rev, nominal, geometry),
                         analysis.indicators(envelope, rev, nominal))

    def test_examples_and_rule_cases(self):
        n = 0
        for path in sorted((ORDER/"examples").glob("*.json")):
            r = json.loads(path.read_text())
            if r["spectrum"]:
                self.same(np.array(r["spectrum"]["envelope_g"]),
                          int(1/r["spectrum"]["step"] + .5), r["geometry"])
                n += 1
        for case in json.loads((ORDER/"rule_cases.json").read_text()):
            self.same(np.array(case["envelope_g"]), int(1/case["step"] + .5), case["geometry"])
            n += 1
        self.assertGreaterEqual(n, 10)

    def test_random_spectra(self):
        rng = np.random.default_rng(7)
        for seed in range(60):
            geometry = (G6203, G6205, analysis.GEOMETRY)[seed % 3]
            o = analysis.orders(geometry)
            lines = {float(rng.choice([*o.values(), 1, 2, 3, 4, 2*o["BSF"], o["BPFI"]-1,
                                       o["BPFI"]+1, 2*o["FTF"], 3*o["FTF"]])): float(rng.random()*.05)
                     for _ in range(6)}
            rev = int(rng.integers(40, 300))
            self.same(spectrum(lines, rev=rev, seed=seed), rev, geometry)

    def test_repaired_and_owners(self):
        o = analysis.orders(analysis.GEOMETRY)
        e = spectrum({o["BPFO"]: .05, 1: .01})
        a, b = {}, {}
        self.assertEqual(rv.indicators_r2(e, REV, o, repaired=1, owners_out=a),
                         analysis.indicators(e, REV, o, repaired=1, owners_out=b))
        self.assertEqual(a, b)

    def test_bad_options(self):
        o = analysis.orders(G6203)
        e = spectrum({})
        with self.assertRaises(ValueError):
            rv.indicators_r2(e, REV, o, G6203, notch="wide")
        with self.assertRaises(ValueError):
            rv.indicators_r2(e, REV, o, notch="exact")      # no geometry
        with self.assertRaises(ValueError):
            rv.indicators_r2(e, REV, o, G6203, shaft_cage="yes")


class Notch(unittest.TestCase):
    def setUp(self):
        self.o = analysis.orders(G6203)

    def run_all(self, e, **options):
        return rv.indicators_r2(e, REV, self.o, G6203, **options)

    def test_lone_whole_order_line_is_no_suspect(self):
        e = spectrum({4: .02})      # inside the window of twice the spin order (3.993)
        self.assertEqual(suspects(self.run_all(e)), ["BSF"])
        for mode in ("window", "exact"):
            self.assertEqual(suspects(self.run_all(e, notch=mode)), [])
        self.assertEqual(suspects(self.run_all(e, **rv.RECOMMENDED)), [])

    def test_fault_beside_the_shaft_line_is_kept(self):
        e = spectrum({3: .05, self.o["BPFO"]: .02})
        self.assertEqual(self.run_all(e)["BPFO"]["suspect"], True)
        detail = {}
        scored = self.run_all(e, notch="exact", detail=detail)
        self.assertEqual(suspects(scored), ["BPFO"])
        self.assertAlmostEqual(detail["found"]["BPFO"]["at"], round(self.o["BPFO"]*REV)/REV)

    def test_exact_needs_the_line_on_the_whole_order(self):
        # Two bins beside order 4: a bearing line, not a shaft line.
        e = spectrum({4 - 2/REV: .02})
        self.assertEqual(suspects(self.run_all(e, notch="exact")), ["BSF"])
        self.assertEqual(suspects(self.run_all(e, notch="exact", notch_snap=2)), [])

    def test_measured_width_takes_the_skirt(self):
        e = spectrum({})
        i = 4*REV
        e[i-5:i+6] += .1*np.array([.05, .1, .2, .4, .8, 1, .8, .4, .2, .1, .05])   # wide line
        self.assertEqual(suspects(self.run_all(e, notch="window")), ["BSF"])   # skirt scores
        self.assertEqual(suspects(self.run_all(e, notch="exact")), [])
        bins = set(rv.measured_line(e, REV, 4, .5).tolist())
        self.assertTrue(set(range(i-5, i+6)) <= bins <= set(range(i-8, i+9)))

    def test_no_effect_without_warning(self):
        o = analysis.orders(G6205)
        e = spectrum({4: .02, o["BPFO"]: .03})
        self.assertEqual(rv.indicators_r2(e, REV, o, G6205, notch="exact", notch_keep_comb=True),
                         analysis.indicators(e, REV, o))

    def test_keep_comb(self):
        # Complete shaft comb; a second line stands inside the window of twice
        # the spin order. Package R: the comb owns the rolling element.
        e = spectrum({1: .05, 2: .05, 3: .05, 4: .05, 5: .05, 6: .05, 3.94: .03})
        owners = {}
        self.assertEqual(suspects(self.run_all(e, owners_out=owners)), [])
        self.assertEqual(owners.get("BSF"), "shaft")
        self.assertIn("BSF", suspects(self.run_all(e, notch="exact")))
        self.assertEqual(suspects(self.run_all(e, notch="exact", notch_keep_comb=True)), [])
        # The same with a line fixed in Hz on order 2 (a mains harmonic).
        self.assertIn("BSF", suspects(self.run_all(e, fixed_orders=[2, 4])))
        self.assertEqual(suspects(self.run_all(e, fixed_orders=[2, 4], notch_keep_comb=True)), [])


class FixedLines(unittest.TestCase):
    def test_mains_line_in_a_window(self):
        o = analysis.orders(G6205)
        rate = 29.5                                 # Hz
        mains = rv.mains_orders(60, rate, 12)
        self.assertAlmostEqual(mains[1], 120/rate)
        hz_line = round(o["BPFI"]*REV)/REV          # a line fixed in Hz that sits on BPFI
        e = spectrum({hz_line: .02}, seed=3)
        self.assertEqual(suspects(rv.indicators_r2(e, REV, o, G6205)), ["BPFI"])
        self.assertEqual(suspects(rv.indicators_r2(e, REV, o, G6205, fixed_orders=[hz_line])), [])
        # More than fixed_snap bins away: not that line.
        self.assertEqual(suspects(rv.indicators_r2(e, REV, o, G6205,
                                                   fixed_orders=[hz_line + 2/REV])), ["BPFI"])

    def test_learn_lines(self):
        rate = 25.
        cycles = [(spectrum({4: .02, 2.104: .02}, seed=s), REV, rate) for s in range(4)]
        cycles.append((spectrum({7.3: .02}, seed=9), REV, rate))    # a line in one cycle only
        learned = rv.learn_lines(cycles)
        self.assertEqual(len(learned), 2)
        self.assertAlmostEqual(learned[0], round(2.104*REV)/REV*rate, places=6)
        self.assertAlmostEqual(learned[1], 100., places=6)
        self.assertEqual(rv.learn_lines([]), [])
        # The same lines at another speed: found again by their frequency.
        other = spectrum({100/15: .02}, seed=5)
        self.assertEqual(len(rv.learn_lines([(other, REV, 15.)])), 1)
        self.assertAlmostEqual(rv.learn_lines([(other, REV, 15.)])[0], 100., delta=15/REV)


class Sidebands(unittest.TestCase):
    def test_fold(self):
        # Outer race with shaft sidebands down to BPFO - 4, which folds at 0
        # onto 4 - BPFO, inside the cage window of this bearing.
        geometry = analysis.GEOMETRY                # BPFO 3.6, cage 0.4 = 4 - BPFO
        o = analysis.orders(geometry)
        bpfo = o["BPFO"]
        lines = {bpfo + n: .03 for n in (-3, -2, -1, 1, 2, 3, 4)}
        lines[bpfo] = .1
        lines[4 - bpfo] = .03
        e = spectrum(lines)
        self.assertEqual(suspects(rv.indicators_r2(e, REV, o, geometry)), ["BPFO", "FTF"])
        owners = {}
        self.assertEqual(suspects(rv.indicators_r2(e, REV, o, geometry, fold=True,
                                                   owners_out=owners)), ["BPFO"])
        self.assertEqual(owners["FTF"], "BPFO")

    def test_range(self):
        # The case of CWRU file 106: a line at 2 x BPFI - 6.
        o = analysis.orders(G6205)
        twice = round(2*o["BPFI"]*REV)/REV
        lines = {twice/2: .1, twice: .1, twice - 6: .03, twice + 6: .03}
        e = spectrum(lines, top=18)
        nominal = dict(o, BSF=(twice - 6)/2)       # a component on the sixth sideband
        four = rv.indicators_r2(e, REV, nominal)
        six = rv.indicators_r2(e, REV, nominal, sideband_range=6)
        self.assertTrue(four["BSF"]["suspect"])
        self.assertFalse(six["BSF"]["suspect"])


class Family(unittest.TestCase):
    def test_mirror_family_and_real_fault(self):
        o = analysis.orders(G6205)
        cage = round(o["FTF"]*REV)/REV
        family = {cage: .02}
        for k in range(1, 8):
            family[k - cage] = .02
            family[k + cage] = .02
        e = spectrum(family)
        self.assertIn("BPFI", suspects(rv.indicators_r2(e, REV, o, G6205)))
        owners = {}
        scored = rv.indicators_r2(e, REV, o, G6205, shaft_cage="mirror", owners_out=owners)
        self.assertEqual(owners.get("BPFI"), "shaft")
        self.assertEqual(owners.get("BPFO"), "shaft")
        self.assertFalse(scored["BPFI"]["suspect"] or scored["BPFO"]["suspect"])
        # An inner race fault with shaft sidebands has no mirrored lines.
        bpfi = round(o["BPFI"]*REV)/REV
        e = spectrum({bpfi: .1, bpfi-1: .06, bpfi+1: .06, bpfi-2: .04, bpfi+2: .04, cage: .01})
        for mode in ("mirror", "three"):
            self.assertIn("BPFI", suspects(rv.indicators_r2(e, REV, o, G6205, shaft_cage=mode)))


class Dropped(unittest.TestCase):
    """Options the study does not recommend still do what they say."""

    def test_thresholds(self):
        o = analysis.orders(G6205)
        e = spectrum({o["BPFO"]: .012})
        score = analysis.indicators(e, REV, o)["BPFO"]["score_db"]
        self.assertTrue(16 < score < 30)
        self.assertEqual(suspects(rv.indicators_r2(e, REV, o, suspect_db=score+1)), [])
        self.assertEqual(suspects(rv.indicators_r2(e, REV, o, second_db=10)), [])
        e = spectrum({o["BPFO"]: .012, 2*o["BPFO"]: .01})
        self.assertEqual(suspects(rv.indicators_r2(e, REV, o, second_db=10)), ["BPFO"])
        e = spectrum({2*o["BSF"]: .02})
        self.assertEqual(suspects(rv.indicators_r2(e, REV, o)), ["BSF"])
        self.assertEqual(suspects(rv.indicators_r2(e, REV, o, ball_both_db=10)), [])

    def test_minor_ratio(self):
        o = analysis.orders(G6205)
        e = spectrum({o["BPFO"]: .2, o["BPFI"]: .01})
        self.assertEqual(suspects(rv.indicators_r2(e, REV, o)), ["BPFO", "BPFI"])
        self.assertEqual(suspects(rv.indicators_r2(e, REV, o, minor_ratio=.1)), ["BPFO"])


if __name__ == "__main__":
    unittest.main()
