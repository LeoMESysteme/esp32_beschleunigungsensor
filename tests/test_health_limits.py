"""Study of the planned health limits: values of a window, the rule and the criteria."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

try:
    import numpy as np
    import scipy  # noqa: F401
except ImportError:
    np = None

FOLDER = Path(__file__).resolve().parents[1] / "tools/research/health_limits"
if np is not None:
    before = list(sys.path)
    sys.path.insert(0, str(FOLDER))
    import limits as hl
    import afterwards
    sys.path[:] = before


def bearing(kind="new", unit="a", machine="1", records=100, fault=1, **at):
    """`at`: record of the notice, for example peak_2=80."""
    row = dict(kind=kind, unit=unit, machine=machine, records=records, fault=fault)
    row.update({f"{c}_{x}": "" for c in hl.CHANNELS for x in hl.LIMITS})
    row.update({f"{name.split('_')[0]}_{hl.WARN[name.split('_')[0]]}": value for name, value in at.items()})
    return row


@unittest.skipIf(np is None, "numpy or scipy not installed")
class HealthLimitsTest(unittest.TestCase):
    def test_values_of_known_signals(self):
        t = np.arange(10000) / 10000
        rms, peak, kurtosis = hl.features(3 + np.sin(2 * np.pi * 50 * t))
        self.assertAlmostEqual(rms, np.sqrt(0.5), places=6)
        self.assertAlmostEqual(peak, 1, places=4)
        self.assertAlmostEqual(kurtosis, 1.5, places=6)
        self.assertAlmostEqual(hl.features(np.random.default_rng(1).normal(size=200000))[2], 3, delta=0.05)
        self.assertEqual(hl.features(np.array([0.0, 0, 0, -4]))[1], 3)

    def test_a_record_counts_as_the_median_of_its_full_seconds(self):
        tone = np.tile([1.0, -1.0], 50)
        x = np.concatenate([tone, 2 * tone, 9 * tone, 50 * tone[:60]])
        self.assertEqual(hl.record(x, 100)[0], 2)

    def test_each_channel_is_compared_with_its_own_first_ten(self):
        values = np.ones((40, 2, 3)) * [2.0, 8.0, 3.0]
        values[20:, 1, 2] = 4.8                      # kurtosis of the second axis x 1.6
        row = hl.describe(values)
        self.assertEqual((row["rms_1.3"], row["peak_1.3"], row["kurtosis_2.0"]), ("", "", ""))
        self.assertEqual((row["kurtosis_highest"], row["kurtosis_lasting"], row["rms_lasting"]), (1.6, 1.6, 1))
        # the median of 10 passes 1.5 with the sixth raised record, the notice comes two checks later
        self.assertEqual(row["kurtosis_1.5"], 28)

    def test_a_short_rise_is_no_lasting_one(self):
        course = np.array([[1.0], [3], [3], [1], [2], [2], [2]])
        self.assertEqual(hl.lasting(course), 2)
        self.assertIsNone(hl.rf.notice(course, 2.5, rises_only=True))
        self.assertEqual(hl.lasting(np.array([[3.0, 1], [3, 1], [1, 3], [1, 3]])), 1)

    def test_groups_of_the_mill(self):
        tone = np.tile([1.0, -1.0], 100)
        site = dict(machine="1", side="DS", label=np.repeat([0, 1], [30, 20]), rpm=np.full(50, 1000.0), fs=np.full(50, 100.0),
                    time=["2022-01-01T00:00:00"] * 50, x=[v * tone for v in np.repeat([1.0, 3.0], [30, 20])])
        with mock.patch.object(hl.rf.chain, "load_sca", return_value=[site]):
            (healthy, damaged), singles = hl.mill((None, 1, "test"))
            new = hl.mill((None, 1, "train"))[0][0]
        self.assertEqual((healthy["kind"], damaged["kind"], new["kind"]), ("other healthy", "damaged", "new"))
        self.assertEqual((healthy["records"], healthy["rms_1.3"], damaged["records"], damaged["rms_highest"]), (30, "", 50, 3))
        self.assertEqual(len(singles), 50)

    def test_mill_leaves_out_other_speeds_rates_and_unlabelled_records(self):
        tone = np.tile([1.0, -1.0], 100)
        odd = {3: ("rpm", 1100.0), 5: ("fs", 50.0), 7: ("label", -1), 9: ("rpm", 0.0)}
        site = dict(machine="1", side="DS", label=np.zeros(40, int), rpm=np.full(40, 1000.0), fs=np.full(40, 100.0),
                    time=[f"t{i}" for i in range(40)], x=[tone] * 40)
        for place, (name, value) in odd.items():
            site[name][place] = value
        with mock.patch.object(hl.rf.chain, "load_sca", return_value=[site]):
            rows, singles = hl.mill((None, 1, "train"))
        self.assertEqual(rows[0]["records"], 36)
        self.assertFalse({s["time"] for s in singles} & {f"t{i}" for i in odd})

    def test_a_fall_gives_no_notice_and_the_reference_is_a_median(self):
        values = np.ones((40, 1, 3))
        values[20:] = 0.3
        self.assertEqual({v for k, v in hl.describe(values).items() if k.split("_")[1][0].isdigit()}, {""})
        values = np.ones((40, 1, 3))
        values[:3] = 50
        row = hl.describe(values)
        self.assertEqual((row["rms_reference"], row["rms_final"]), (1, 1))

    def test_rig_bearing(self):
        raw = (np.where(np.arange(90) < 50, 1.0, 2.5)[:, None, None] * np.tile([1.0, -1.0], 50)).astype(np.float32)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.npy"
            np.save(path, raw)
            path.with_suffix(".json").write_text(json.dumps(dict(dataset="IMS", expected=[])), encoding="utf-8")
            row = hl.rig(path)
        self.assertEqual((row["fault"], row["rms_2.0"], row["kurtosis_highest"]), (0, 58, 1))

    def test_criteria_of_the_mill(self):
        rig = [bearing("rig", str(i), peak_2=90) for i in range(19)]
        judge = lambda *sites: list(hl.judge(sites, rig, "peak").values())[:2]  # noqa: E731
        sick, one = bearing("damaged", "d", peak_2=50), bearing(unit="n1", peak_2=50)
        self.assertEqual(judge(sick, one), [True, True])
        self.assertEqual(judge(sick, one, bearing(unit="n2", peak_2=50)), [False, False])
        self.assertEqual(judge(bearing("damaged", "d", peak_2=50, rms_2=60), bearing()), [True, False])
        old = [bearing("other healthy", str(m), str(m), peak_2=50, rms_2=50) for m in range(3)]
        self.assertEqual(judge(sick, *old), [False, True])

    def test_criteria_of_the_rigs(self):
        judge = lambda *ats: list(hl.judge([], [bearing("rig", str(i), kurtosis_1=at) for i, at in enumerate(ats)], "kurtosis").values())[2:]  # noqa: E731
        self.assertEqual(judge(33, 33, *[80] * 16, ""), [True, True])
        self.assertEqual(judge(33, 33, 33, *[80] * 16), [False, True])
        healthy = [bearing("rig", str(i), fault=0, kurtosis_1=20) for i in range(3)]
        self.assertFalse(hl.judge([], healthy + [bearing("rig", "x", kurtosis_1=80)], "kurtosis")["3 quiet, rigs"])
        self.assertEqual(judge(*[80] * 17, "", ""), [True, False])

    def test_reported_results_match_the_tables(self):
        """The page quotes these figures."""
        text = lambda name: json.loads((FOLDER / "results" / name).read_text(encoding="utf-8"))  # noqa: E731
        summary, after = text("summary.json"), text("afterwards.json")
        self.assertEqual(summary["passed"], dict(
            peak={"1 quiet, mill": False, "2 adds, mill": True, "3 quiet, rigs": True, "4 finds, rigs": True},
            kurtosis={"1 quiet, mill": True, "2 adds, mill": True, "3 quiet, rigs": True, "4 finds, rigs": False}))
        convert = lambda r: {k: int(v) if v and k.split("_")[-1][:1].isdigit() else v for k, v in r.items()}  # noqa: E731
        sites = [convert(r) for r in afterwards.table("mill.csv")]
        rigs = [dict(convert(r), records=int(r["records"]), fault=int(r["fault"])) for r in afterwards.table("rigs.csv")]
        self.assertEqual(json.loads(json.dumps(hl.summarise(sites, rigs))), summary)
        count = {name: [len(part[k]) for k in ("new", "other healthy", "damaged")] for name, part in after["combinations"].items()}
        self.assertEqual(count, dict(rms_2=[1, 4, 4], rms_2_or_peak_2=[2, 4, 6], all_three=[2, 4, 6], rms_1_9=[2, 4, 7], rms_1_8=[2, 4, 7]))
        back = after["damaged_back_below_warning_at_the_end"]
        self.assertEqual({n: (b["shown"], len(b["back"])) for n, b in back.items()}, dict(rms=(22, 0), peak=(23, 2), kurtosis=(11, 5)))
        self.assertEqual(dict(after["lead_over_rms_in_share_of_life"]["peak"]["before"])["ims_1_3"], 0.534)
        self.assertEqual(after["kurtosis_lead_over_rms_and_peak"]["before"], [["xjtu_3_4", 0.001]])
        self.assertEqual(len(after["kurtosis_never_warned"]), 9)

    def test_lead_over_the_other_channels(self):
        row = {"unit": "a", "fault": "1", "records": "100", "rms_2.0": "80", "peak_2.0": "50", "kurtosis_1.5": "60"}
        self.assertEqual(afterwards.order([row], "kurtosis")["before"], [["a", 0.2]])
        self.assertEqual(afterwards.order([row], "kurtosis", ("rms", "peak"))["after"], [["a", -0.1]])


if __name__ == "__main__":
    unittest.main()
