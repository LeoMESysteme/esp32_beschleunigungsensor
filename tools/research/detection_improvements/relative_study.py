"""Relative alarming study: thresholds on the tune part, frozen, then scored.

    python -I relative_study.py --cycles <relative_features output> [--stage fit|all]

--stage fit   only the tune part: writes results/relative_grid_tune.csv and
              results/relative_frozen.json (the frozen variants).
--stage all   reads the frozen variants and writes every result table.

Paderborn numbers are CC BY-NC 4.0 (non-commercial): clarify with KAt before
product use.
"""
import argparse
import csv
import itertools
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import fmt_summary, np, outcome, paired, summarise, wilson     # noqa: E402
import relative_alarm as ra                                              # noqa: E402
import relative_protocol as rp                                           # noqa: E402

RESULTS = HERE/"results"
STUDY_FEATURES = ("score_db", "own_db", "line_db")
FIT = ("Paderborn", "Ottawa", "UORED own")     # data sets with a tune part
ABSOLUTE = dict(rule="absolute")


def write(name, rows):
    RESULTS.mkdir(exist_ok=True)
    head = list(dict.fromkeys(k for r in rows for k in r))
    with open(RESULTS/name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, head, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


_refs = {}


def reference(cycles):
    cycles = [r for r in cycles if r["comp"] is not None]
    if not cycles:
        return None
    key = tuple((r["id"], r["sub"]) for r in cycles)
    if key not in _refs:
        _refs[key] = ra.learn_reference([r["comp"] for r in cycles], STUDY_FEATURES,
                                        [r["band_db"] for r in cycles])
    return _refs[key]


def evaluate(items, spec, label=None):
    """One row per cycle: outcome of the verdict under spec."""
    rows = []
    for c, refc in items:
        row = dict(id=f"{c['id']}#{c['sub']}", dataset=label or c["dataset"],
                   fault_type=c["fault_type"], condition=c["condition"])
        if c["comp"] is None:
            rows.append(dict(row, outcome="invalid", suspects="", changed=""))
            continue
        v = ra.verdict(c["comp"], reference(refc), level_db=c["band_db"], **spec)
        rows.append(dict(row, outcome=outcome(v["suspects"], c["expected"]),
                         suspects=" ".join(v["suspects"]), changed=v["changed"],
                         learned=v["learned"]))
    return rows


def rates(rows):
    """found rate of the damaged cycles, false rate of the healthy ones."""
    bad = [r for r in rows if r["fault_type"] != "healthy" and r["outcome"] != "invalid"]
    good = [r for r in rows if r["fault_type"] == "healthy" and r["outcome"] != "invalid"]
    found = sum(r["outcome"].startswith("found") for r in bad)
    alarm = sum(r["outcome"] in ("found_alone", "found_extra", "wrong") for r in bad)
    false = sum(r["outcome"] == "false" for r in good)
    return dict(damaged=len(bad), found=found, alarm=alarm, healthy=len(good), false=false,
                found_rate=found/max(1, len(bad)), false_rate=false/max(1, len(good)))


def grid():
    """Every variant tried on the tune part, by family."""
    db = [float(t) for t in range(2, 21)]
    z = [t/2 for t in range(2, 21)]
    out = []
    for rule in ("rise", "rise_and_pattern", "rise_no_owner"):
        for feature in ("score_db", "line_db"):
            out += [(f"{rule}/{feature}/db", dict(rule=rule, feature=feature, mode="db", threshold=t))
                    for t in db]
            out += [(f"{rule}/{feature}/z", dict(rule=rule, feature=feature, mode="z", threshold=t,
                                                  spread_floor=s))
                    for s in (1., 1.5, 2., 3.) for t in z]
    out += [("rise_or_absolute/score_db/db", dict(rule="rise_or_absolute", feature="score_db",
                                                   mode="db", threshold=t, high_absolute_db=a))
            for a in (20., 24., 28., 32.) for t in db]
    levels = (1., 1.5, 2., 2.5, 3., 4., 5., 6.)
    out += [("level_and_pattern", dict(rule="level_and_pattern", level_threshold=b)) for b in levels]
    out += [("any_rise_and_pattern/score_db/db",
             dict(rule="any_rise_and_pattern", feature="score_db", mode="db", threshold=t,
                  level_threshold=b)) for b in levels for t in db]
    return out


def objective(cycles, spec, datasets, part="tune"):
    """Mean over the data sets of found rate minus false rate (Youden's J)."""
    per = {}
    for d in datasets:
        per[d] = rates(evaluate(rp.items(cycles, d, part), spec))
    j = float(np.mean([r["found_rate"] - r["false_rate"] for r in per.values()]))
    return j, per


def choose(cycles, datasets):
    """Best variant per family on the tune part of the given data sets. Ties
    go to the variant in the middle of the tied ones, in grid order: the
    middle of a plateau, not its edge."""
    table, best = [], {}
    scored = {}
    for family, spec in grid():
        j, per = objective(cycles, spec, datasets)
        scored.setdefault(family, []).append((j, spec))
        table.append(dict(family=family, **spec, j=round(j, 4),
                          **{f"{d} {k}": round(v[k], 4) for d, v in per.items()
                             for k in ("found_rate", "false_rate")}))
    for family, entries in scored.items():
        top = max(j for j, _ in entries)
        tied = [spec for j, spec in entries if j >= top - 1e-9]
        best[family] = dict(spec=tied[len(tied)//2], j=round(top, 4), tied=len(tied))
    return table, best


def fit(cycles):
    table, best = choose(cycles, FIT)
    write("relative_grid_tune.csv", table)
    frozen = dict(note="chosen on the tune parts of Paderborn (CC BY-NC), Ottawa and UORED only",
                  main=best, lodo={})
    # The final candidate: one threshold for both steps, the best of the
    # family "rise only" on the line amplitude (it lies on the plateau of
    # "rise and pattern"). Fixed here, before any test score.
    changed = best["rise/line_db/z"]["spec"]
    frozen["final"] = dict(changed=changed, part=dict(changed, rule="rise_and_pattern"))
    for held in (*FIT, "CWRU"):
        rest = [d for d in FIT if d != held]
        frozen["lodo"][held] = dict(fitted_on=rest, best=choose(cycles, rest)[1])
    (RESULTS/"relative_frozen.json").write_text(json.dumps(frozen, indent=1), encoding="utf-8",
                                                newline="\n")
    base, _ = objective(cycles, ABSOLUTE, FIT)
    print(f"absolute 16 dB: J = {base:.3f}")
    for family, b in best.items():
        print(f"{family:34} J = {b['j']:.3f} tied {b['tied']:3}  {b['spec']}")


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cycles", required=True)
    p.add_argument("--stage", choices=("fit", "all"), default="fit")
    a = p.parse_args()
    cycles = rp.load(a.cycles)
    if a.stage == "fit":
        fit(cycles)
    else:
        import relative_report
        relative_report.run(cycles, json.loads((RESULTS/"relative_frozen.json").read_text()))


if __name__ == "__main__":
    main()
