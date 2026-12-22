"""Score the rule variants of rules_variant.indicators_r2() against package R.

    python -I rules_score.py --cache <record cache> --simcache <sim cache> [--alt] [--no-sim]

Writes under results/:
    rules_records.csv     per variant, split, data set and fault type: counts,
                          Wilson interval, paired change against package R
    rules_per_record.csv  per variant and record: suspects, scores, outcome
    rules_sim.csv         per variant, set and geometry: wrong, missed,
                          healthy false of the simulated regression set
    rules_alt.csv         (--alt) Paderborn with the measured speed pulses and
                          with a 0.5-1.5 kHz envelope band, notch variants
and prints the proof that all options off reproduce analysis.indicators().

Paderborn is CC BY-NC 4.0: clarify with KAt before product use.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"order_analysis"))
sys.path.insert(0, str(HERE))

import numpy as np                      # noqa: E402
import analysis                         # noqa: E402
import common                           # noqa: E402
import sim_cache                        # noqa: E402
import rules_lib as L                   # noqa: E402
import rules_variant as rv              # noqa: E402

MAINS = dict(Paderborn=50, UORED=60, Ottawa=60, CWRU=60)    # Hz, from the country of the rig
NOTCH = dict(notch="exact", notch_snap=.5, notch_keep_comb=True)
COMBO = dict(**NOTCH, shaft_cage="mirror", sideband_range=6)
RECOMMENDED = dict(rv.RECOMMENDED)      # notch and sideband fold; mains harmonics come on top

# name -> (options, mains, learned, status). Frozen on the tune part and the
# simulated set before the test part was scored.
VARIANTS = {
    "package R": ({}, False, False, "baseline"),
    "notch prototype (window)": (dict(notch="window"), False, False, "comparison"),
    "notch exact": (dict(notch="exact"), False, False, "comparison"),
    "notch exact, keep comb": (NOTCH, False, False, "candidate"),
    "notch exact snap 1, keep comb": (dict(NOTCH, notch_snap=1), False, False, "comparison"),
    "shaft-cage mirror": (dict(shaft_cage="mirror"), False, False, "candidate"),
    "shaft-cage three": (dict(shaft_cage="three"), False, False, "comparison"),
    "shaft-cage neighbours": (dict(shaft_cage="neighbours"), False, False, "comparison"),
    "mains harmonics": (dict(notch_keep_comb=True), True, False, "candidate"),
    "learned lines": (dict(notch_keep_comb=True), False, True, "candidate"),
    "sideband 6": (dict(sideband_range=6), False, False, "candidate"),
    "second harmonic 10 dB": (dict(second_db=10), False, False, "dropped on tune"),
    "ball both lines 10 dB": (dict(ball_both_db=10), False, False, "dropped on tune"),
    "one-sided sideband": (dict(one_sided=True), False, False, "dropped on tune"),
    "suspect 18 dB": (dict(suspect_db=18), False, False, "dropped on tune"),
    "suspect 20 dB": (dict(suspect_db=20), False, False, "dropped on tune"),
    "combination": (COMBO, True, False, "candidate"),
    "combination + learned lines": (COMBO, True, True, "candidate"),
    "combination without mains": (COMBO, False, False, "comparison"),
    # Designed after the test part of CWRU had been looked at: CWRU is not a
    # blind test for these three.
    "sideband fold": (dict(fold=True), False, False, "post hoc"),
    "sideband fold + one-sided": (dict(fold=True, one_sided=True), False, False, "post hoc"),
    "minor line 0.1": (dict(minor_ratio=.1), False, False, "post hoc"),
    "recommended": (RECOMMENDED, True, False, "post hoc"),
}
# Simulated set: no mains and no learned lines exist there. "mains worst case"
# puts a mask on every even order (50 Hz harmonics at a mean of 1500 rpm).
SIM = {name: options for name, (options, mains, learned, _) in VARIANTS.items()
       if not mains and not learned}
SIM["combination"] = COMBO
SIM["recommended"] = RECOMMENDED
SIM["mains worst case (mask on even orders)"] = dict(fixed_orders=tuple(range(2, 13, 2)),
                                                     notch_keep_comb=True)


def learn(records):
    """Learned line lists in Hz from the tune part.

    Paderborn: the healthy bearing K001, measurements 1-10 (commissioning
    cycles of the same rig). UORED: the healthy records of the 12 tune
    bearings (same rig, other bearings; share .25 chosen on the tune part).
    CWRU and Ottawa have no commissioning cycles in the tune part."""
    def cycles(dataset):
        return [(e, rev, m["speed_rpm"]/60) for m, e, rev in records
                if m["dataset"] == dataset and m["split"] == "tune"
                and m["fault_type"] == "healthy" and e is not None]
    return dict(Paderborn=rv.learn_lines(cycles("Paderborn")),
                UORED=rv.learn_lines(cycles("UORED"), share=.25), CWRU=[], Ottawa=[])


def scorer(options, mains, learned):
    def score(env, rev, nominal, geometry, meta):
        o = dict(options)
        hz = list(learned[meta["dataset"]]) if learned else []
        rate = meta["speed_rpm"]/60
        # A line fixed in Hz is a line in the order spectrum only at constant speed.
        steady = meta["rpm_high"] <= meta["rpm_low"]*(1 + 1/rev)
        if steady and (mains or hz):
            o["fixed_orders"] = [f/rate for f in hz] + (
                rv.mains_orders(MAINS[meta["dataset"]], rate, len(env)/rev) if mains else [])
        return rv.indicators_r2(env, rev, nominal, geometry, **o)
    return score


def identity(records, simcache):
    """All options off must equal analysis.indicators() exactly."""
    n = bad = 0
    for meta, env, rev in records:
        if env is None:
            continue
        nominal = analysis.orders(meta["geometry"])
        n += 1
        bad += analysis.indicators(env, rev, nominal) != rv.indicators_r2(
            env, rev, nominal, meta["geometry"])
    print(f"identity on records: {n} spectra, {bad} differ")
    if simcache:
        n = bad = 0
        for plan in L.sim_plans(simcache):
            geometry = (sim_cache.ALL[plan["geometry"]] if plan["name"] != "signatures"
                        else analysis.GEOMETRY)
            nominal = analysis.orders(geometry)
            for call in plan["calls"]:
                if call is None:
                    continue
                env = np.asarray(call[0], float)
                n += 1
                bad += analysis.indicators(env, call[1], nominal) != rv.indicators_r2(
                    env, call[1], nominal, geometry)
        print(f"identity on the simulated set: {n} spectra, {bad} differ")


def _sim_job(item):
    simcache, name, options = item
    rows = L.sim_rescore(simcache, L.sim_scorer(**options),
                         sets=("confirm", "fresh", "signatures"))
    return name, sim_cache.totals(rows)


def alt_spectra(cache):
    """Paderborn again from the cached samples: measured speed pulses with
    2-4 kHz, and condition speed with a 0.5-1.5 kHz envelope band."""
    out = {"measured speed": [], "0.5-1.5 kHz band": []}
    for path in sorted(Path(cache).glob("Paderborn__*.json")):
        meta = json.loads(path.read_text())
        with np.load(path.with_suffix(".npz")) as z:
            x = np.asarray(z["x"], float)
            pulses = {"measured speed": z["pulses_measured"] if "pulses_measured" in z.files
                      else None, "0.5-1.5 kHz band": z["pulses"]}
        for name, band in (("measured speed", (2000, 4000)), ("0.5-1.5 kHz band", (500, 1500))):
            if pulses[name] is None:
                continue
            r = analysis.analyse(x, pulses[name], 1, geometry=meta["geometry"], band=band)
            m = dict(meta, state=r["quality"]["state"])
            if r["spectrum"]:
                rev = int(round(1/r["spectrum"]["step"]))
                m.update(revolutions=rev, speed_rpm=r["speed_rpm"])
                out[name].append((m, np.asarray(r["spectrum"]["envelope_g"]), rev))
            else:
                out[name].append((m, None, None))
    return out


def write(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def summary_rows(name, status, base, new, extra=None):
    out = []
    for split in ("tune", "test"):
        a = [r for r in base if r["split"] == split]
        b = [r for r in new if r["split"] == split]
        for dataset in common.DATASETS:
            p = common.paired([r for r in a if r["dataset"] == dataset],
                              [r for r in b if r["dataset"] == dataset])
            for s in common.summarise([r for r in b if r["dataset"] == dataset]):
                out.append(dict(extra or {}, variant=name, status=status, split=split, **s,
                                paired_better=p.get("better", 0), paired_worse=p.get("worse", 0),
                                paired_same=p.get("same", 0),
                                licence="CC BY-NC; clarify with KAt before product use"
                                if dataset in common.NONCOMMERCIAL else ""))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    p.add_argument("--simcache")
    p.add_argument("--alt", action="store_true")
    p.add_argument("--no-sim", action="store_true")
    p.add_argument("--out", default=str(HERE/"results"))
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    records = L.load_records(a.cache)
    identity(records, None if a.no_sim else a.simcache)
    learned = learn(records)
    for d, hz in learned.items():
        print(f"learned lines {d}: " + " ".join(f"{f:.1f}" for f in hz if f < 200)
              + f" Hz ({len(hz)} in all)")

    base = L.score_records(records, L.baseline)
    table, per = [], []
    for name, (options, mains, use, status) in VARIANTS.items():
        new = L.score_records(records, scorer(options, mains, learned if use else None))
        table += summary_rows(name, status, base, new)
        per += [dict(variant=name, id=r["id"], split=r["split"], dataset=r["dataset"],
                     fault_type=r["fault_type"], expected=r["expected"],
                     suspects=" ".join(r["suspects"]), outcome=r["outcome"],
                     **{f"db_{k}": r["scores"].get(k, "") for k in common.KEYS}) for r in new]
        for split in ("tune", "test"):
            print(f"\n===== {name} [{status}], {split} part")
            print(L.side_by_side(base, new, split))
    write(out/"rules_records.csv", table)
    write(out/"rules_per_record.csv", per)

    if a.alt:
        rows = []
        notch = {k: VARIANTS[k] for k in ("package R", "notch prototype (window)", "notch exact",
                                         "notch exact, keep comb", "mains harmonics",
                                         "combination", "recommended")}
        for spectra, recs in alt_spectra(a.cache).items():
            b = L.score_records(recs, L.baseline)
            for name, (options, mains, use, status) in notch.items():
                new = L.score_records(recs, scorer(options, mains, None))
                rows += summary_rows(name, status, b, new, dict(spectra=spectra))
                print(f"\n===== Paderborn, {spectra}: {name}, test part")
                print(L.side_by_side(b, new, "test"))
        write(out/"rules_alt.csv", rows)

    if a.simcache and not a.no_sim:
        items = [(a.simcache, name, options) for name, options in SIM.items()]
        rows = []
        with ProcessPoolExecutor(3) as pool:
            totals = dict(pool.map(_sim_job, items))
        ref = totals["package R"]
        for name, t in totals.items():
            for (s, g), c in sorted(t.items()):
                rows.append(dict(variant=name, set=s, geometry=g, valid=c["valid"],
                                 wrong=c["wrong"], missed=c["missed"],
                                 healthy_valid=c["healthy_valid"],
                                 healthy_false=c["healthy_false"],
                                 wrong_package_r=ref[(s, g)]["wrong"],
                                 missed_package_r=ref[(s, g)]["missed"],
                                 healthy_false_package_r=ref[(s, g)]["healthy_false"]))
            line = []
            for s in ("confirm", "fresh", "signatures"):
                w = sum(c["wrong"] for (x, _), c in t.items() if x == s)
                m = sum(c["missed"] for (x, _), c in t.items() if x == s)
                h = sum(c["healthy_false"] for (x, _), c in t.items() if x == s)
                line.append(f"{s}: wrong {w}, missed {m}, healthy false {h}")
            print(f"sim {name:40} " + " | ".join(line))
        write(out/"rules_sim.csv", rows)


if __name__ == "__main__":
    main()
