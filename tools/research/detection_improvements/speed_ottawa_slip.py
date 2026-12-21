"""Ottawa outer race records: the carrier line in the cached 2-4 kHz
envelope order spectra and a re-score with the measured carrier.

    python -I speed_ottawa_slip.py --cache <cache>

Per record: the strongest line between orders 3.2 and 3.7, its contrast, its
second harmonic, its sidebands at +-1 and +-2 shaft orders, and the same
around the inner race order. Then the package R outcome when the outer race
order is set to the tune-part median of the outer race carrier (and the cage
order scaled with it). Writes results/speed_ottawa_slip.csv.
"""
import argparse
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common                                           # noqa: E402
from common import analysis, np, KEYS                   # noqa: E402


def db(env, axis, rev, order, half=None):
    half = half if half is not None else 2/rev
    near = abs(axis-order) <= half
    side = (abs(axis-order) > half+2/rev) & (abs(axis-order) < half+1.) & (axis > .1)
    k = np.flatnonzero(near)[np.argmax(env[near])]
    return 20*np.log10(env[k]/np.median(env[side])), float(axis[k])


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    a = p.parse_args()
    rows = []
    recs = [(m, z) for m, z in common.load_cached(a.cache, "Ottawa") if "envelope_g" in z]
    for m, z in recs:
        env, rev = z["envelope_g"], m["revolutions"]
        axis = np.arange(len(env))/rev
        c_db, c = db(env, axis, rev, 3.45, .25)
        i_db, i = db(env, axis, rev, 5.43, .12)
        row = dict(id=m["id"], bearing=m["bearing"], profile=m["condition"][-1], trial=m["measurement"],
                   split=m["split"], revolutions=rev, carrier=round(c, 3), carrier_db=round(c_db, 1),
                   carrier_vs_nominal_pct=round(100*(c/3.57243-1), 2))
        for label, order in (("carrier2", 2*c), ("carrier_m2", c-2), ("carrier_p2", c+2),
                             ("carrier_m1", c-1), ("carrier_p1", c+1)):
            row[f"{label}_db"] = round(db(env, axis, rev, order)[0], 1)
        row.update(inner=round(i, 3), inner_db=round(i_db, 1),
                   inner2_db=round(db(env, axis, rev, 2*i)[0], 1),
                   inner_m1_db=round(db(env, axis, rev, i-1)[0], 1),
                   inner_p1_db=round(db(env, axis, rev, i+1)[0], 1),
                   inner_minus_carrier=round(i-c, 3), baseline=m["outcome"],
                   baseline_suspects=" ".join(m["suspects"]))
        rows.append(row)
    tune = [r["carrier"] for r in rows if r["bearing"] == "O" and r["split"] == "tune"]
    slip = float(np.median(tune))
    print(f"outer race carrier, tune trials: {sorted(tune)} median {slip:.3f} "
          f"({100*(slip/3.57243-1):.1f} % against nominal)")
    for r, (m, z) in zip(rows, recs):
        nominal = dict(analysis.orders(m["geometry"]))
        nominal["BPFO"] = slip
        nominal["FTF"] = slip/m["geometry"]["balls"]
        s = analysis.indicators(z["envelope_g"], m["revolutions"], nominal)
        sus = [k for k in KEYS if s[k]["suspect"]]
        r["slip_suspects"] = " ".join(sus)
        r["slip_outcome"] = common.outcome(sus, m["expected"])
        r["slip_bpfo_db"] = s["BPFO"]["score_db"]
    with open(HERE/"results"/"speed_ottawa_slip.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        if r["bearing"] in "OI" or r["trial"] == 1:
            print(f"{r['bearing']}-{r['profile']}-{r['trial']} {r['split']:4} carrier {r['carrier']:.3f} ({r['carrier_vs_nominal_pct']:+5.1f}%) {r['carrier_db']:5.1f} dB "
                  f"2x {r['carrier2_db']:5.1f} -2 {r['carrier_m2_db']:5.1f} +2 {r['carrier_p2_db']:5.1f} -1 {r['carrier_m1_db']:5.1f} +1 {r['carrier_p1_db']:5.1f} | inner {r['inner']:.3f} {r['inner_db']:5.1f} "
                  f"2x {r['inner2_db']:5.1f} -1 {r['inner_m1_db']:5.1f} +1 {r['inner_p1_db']:5.1f} | {r['baseline']:11} -> {r['slip_outcome']:11} {r['slip_suspects']}")
    for split in ("tune", "test"):
        print(common.fmt_summary(common.summarise(
            [dict(dataset="Ottawa", fault_type=common.fault_type(m), outcome=r["slip_outcome"])
             for r, (m, z) in zip(rows, recs) if r["split"] == split]), f"outer race order = tune carrier, {split}"))


if __name__ == "__main__":
    main()
