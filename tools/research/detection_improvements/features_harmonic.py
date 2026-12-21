"""Features study, parts 4 and 5: harmonic-sum scores and what could make
rolling element and cage faults visible. Works on envelope order spectra.

    python -I features_harmonic.py --cache <record cache> --bands <band cache> --phase tune
    python -I features_harmonic.py --cache <record cache> --bands <band cache> --phase test

Phase tune: threshold scan of the harmonic-sum detector (modes "or", "and")
on the tune part, and the separation of ball and cage records from healthy
records by candidate line families (area under the ROC curve, tune part).
Phase test: the variants in FROZEN on the test part, with the
leave-one-data-set-out choice of the threshold, and the simulated regression
set when --simcache is given.
"""
import argparse
from collections import defaultdict
import csv
import itertools
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common                                               # noqa: E402
from common import analysis, np                             # noqa: E402
import features_chain as fc                                 # noqa: E402
import features_build as fb                                 # noqa: E402
from features_eval import objective, part, short, label, RESULTS   # noqa: E402

PLAIN = dict(BPFO=(3, ()), BPFI=(2, ()), BSF=(4, ()), FTF=(3, ()))
SETS = dict(sidebands=fc.FAMILIES, plain=PLAIN)
THRESHOLDS = dict(mean=range(6, 19), power=range(12, 31, 2), count=range(2, 6))


def spectra(cache, bands, wanted=((2000, 4000),), pre="none"):
    """Per record: meta, rev, nominal and {(band, sync): envelope cut to 12 orders}."""
    out = []
    for meta, arrays in common.load_cached(cache):
        nominal = analysis.orders(meta["geometry"])
        entry = dict(meta=meta, nominal=nominal, env={}, raw=arrays.get("raw_g"))
        with np.load(Path(bands)/f"{meta['id']}__{pre}.npz") as z:
            if "invalid" not in z.files:
                rev = entry["rev"] = int(z["rev"])
                top = max(12, int(np.ceil(max(*nominal.values(), 2*nominal["BSF"])*1.1)))*rev+1
                for b in wanted:
                    entry["env"][(b, 0)] = z["env_"+fb.name(b)][:top].astype(float)
                    entry["env"][(b, 1)] = z["sync_"+fb.name(b)][:top].astype(float)
        out.append(entry)
    return out


def rows_of(records, key, scorer):
    rows = []
    for r in records:
        m = r["meta"]
        row = dict(id=m["id"], dataset=m["dataset"], fault_type=m["fault_type"], split=m["split"])
        if not r["env"]:
            rows.append(dict(row, outcome="invalid", suspects=""))
            continue
        s = common.suspects_of(scorer(r["env"][key], r["rev"], r["nominal"], m["geometry"]))
        rows.append(dict(row, outcome=common.outcome(s, m["expected"]), suspects=" ".join(s)))
    return rows


def scorer_of(option):
    if option is None:
        return lambda e, rev, nominal, g: analysis.indicators(e, rev, nominal)
    families = SETS[option["set"]]
    harmonic = {k: v for k, v in option.items() if k != "set"}
    return lambda e, rev, nominal, g: fc.indicators_variant(e, rev, nominal, g, harmonic=harmonic,
                                                             families=families)


def options():
    for mode, keys in (("or", common.KEYS), ("or", ("BSF", "FTF")), ("and", common.KEYS),
                       ("and", ("BSF", "FTF"))):
        for name in SETS:
            for kind, thresholds in THRESHOLDS.items():
                for t in thresholds:
                    yield dict(mode=mode, keys=keys, set=name, kind=kind, threshold=t)


def tag(o):
    return f"{o['mode']} {'all' if len(o['keys']) == 4 else 'ball+cage'} {o['set']} {o['kind']}>={o['threshold']}"


# ---------------------------------------------------------------- ball and cage
def features(r, key):
    """Candidate numbers for rolling element and cage on one spectrum."""
    e, rev, o = r["env"][key], r["rev"], r["nominal"]
    axis = np.arange(len(e))/rev

    def c(order):
        return analysis.contrast(e, axis, rev, order)["score_db"]

    def mean(orders):
        return float(np.mean([c(x) for x in orders if .1 < x < axis[-1]]))
    b, f = o["BSF"], o["FTF"]
    return {
        "BSF line": c(b), "2xBSF line": c(2*b), "larger of both (package R)": max(c(b), c(2*b)),
        "BSF harmonics 1-4, mean": mean([h*b for h in (1, 2, 3, 4)]),
        "2xBSF and 4xBSF with cage sidebands, mean": mean([h*b+s*f for h in (2, 4) for s in (-1, 0, 1)]),
        "cage sidebands of 2xBSF and 4xBSF only, mean": mean([h*b+s*f for h in (2, 4) for s in (-1, 1)]),
        "BSF +- FTF, mean": mean([b-f, b+f]),
        "FTF line": c(f), "FTF harmonics 1-3, mean": mean([f, 2*f, 3*f]),
        "FTF harmonics 1-3, smallest": min(c(f), c(2*f), c(3*f)),
        "shaft +- FTF (k = 1..5), mean": mean([k+s*f for k in range(1, 6) for s in (-1, 1)]),
        "BPFO +- FTF, mean": mean([o["BPFO"]-f, o["BPFO"]+f]),
    }


def raw_features(r):
    e, rev, o = np.asarray(r["raw"], float), r["rev"], r["nominal"]
    axis = np.arange(len(e))/rev
    f = o["FTF"]
    return {"raw spectrum: FTF line": analysis.contrast(e, axis, rev, f)["score_db"],
            "raw spectrum: 1 +- FTF, mean": float(np.mean(
                [analysis.contrast(e, axis, rev, 1+s*f)["score_db"] for s in (-1, 1)]))}


def auc(positive, negative):
    """Probability that a positive record has the larger value (ties half)."""
    if not len(positive) or not len(negative):
        return float("nan")
    p, n = np.asarray(positive)[:, None], np.asarray(negative)[None, :]
    return float(((p > n) + .5*(p == n)).mean())


def ball_cage(records, split, out):
    keys = {"2-4 kHz": ((2000, 4000), 0), "2-4 kHz, envelope average removed": ((2000, 4000), 1),
            "0.5-4.9 kHz, envelope average removed": ((500, 4900), 1),
            "0.5-1.5 kHz, envelope average removed": ((500, 1500), 1)}
    groups = (("UORED", "ball"), ("Ottawa", "ball"), ("CWRU", "ball"), ("UORED", "cage"))
    table = defaultdict(dict)
    for r in records:
        m = r["meta"]
        if m["split"] != split or not r["env"]:
            continue
        values = {}
        for name, key in keys.items():
            for feature, v in features(r, key).items():
                values[(name, feature)] = v
        for feature, v in raw_features(r).items():
            values[("raw order spectrum", feature)] = v
        table[(m["dataset"], m["fault_type"])][m["id"]] = values
    rows = []
    names = list(next(iter(next(iter(table.values())).values())))
    if split == "test":
        names = [n for n in names if n in NAMED]
    for dataset, kind in groups:
        pos = table.get((dataset, kind), {})
        neg = table.get((dataset, "healthy"), {})
        races = {**table.get((dataset, "inner"), {}), **table.get((dataset, "outer"), {})}
        if not pos or not neg:
            continue
        for name in names:
            p = [v[name] for v in pos.values()]
            n = [v[name] for v in neg.values()]
            q = [v[name] for v in races.values()]
            rows.append(dict(split=split, dataset=dataset, fault=kind, spectrum=name[0],
                             feature=name[1], n_fault=len(p), n_healthy=len(n), n_races=len(q),
                             auc_vs_healthy=round(auc(p, n), 3), auc_vs_races=round(auc(p, q), 3),
                             median_fault_db=round(float(np.median(p)), 1),
                             median_healthy_db=round(float(np.median(n)), 1),
                             median_races_db=round(float(np.median(q)), 1) if q else ""))
    out.extend(rows)
    print(f"\n{split.upper()} part: separation of ball and cage records (AUC 0.5 = none, 1 = perfect)")
    for dataset, kind in groups:
        mine = [r for r in rows if (r["dataset"], r["fault"]) == (dataset, kind)]
        if not mine:
            continue
        print(f"-- {dataset} {kind}: {mine[0]['n_fault']} faulty, {mine[0]['n_healthy']} healthy, "
              f"{mine[0]['n_races']} race faults")
        for r in sorted(mine, key=lambda r: -r["auc_vs_healthy"])[:8]:
            print(f"   {r['auc_vs_healthy']:.2f} vs healthy, {r['auc_vs_races']:.2f} vs races  "
                  f"median {r['median_fault_db']} / {r['median_healthy_db']} dB  "
                  f"{r['spectrum']}: {r['feature']}")
        base = [r for r in mine if r["spectrum"] == "2-4 kHz" and r["feature"].startswith("larger")][0]
        print(f"   package R score for comparison: {base['auc_vs_healthy']:.2f} vs healthy, "
              f"{base['auc_vs_races']:.2f} vs races, median {base['median_fault_db']} / "
              f"{base['median_healthy_db']} dB")


# Frozen after phase tune, before any test number was computed.
FROZEN = {
    "harmonic sum as a second way in": dict(mode="or", keys=common.KEYS, set="sidebands",
                                            kind="mean", threshold=13),
    "harmonic sum required for rolling element and cage": dict(
        mode="and", keys=("BSF", "FTF"), set="sidebands", kind="power", threshold=14),
    "harmonic sum required for every component": dict(
        mode="and", keys=common.KEYS, set="sidebands", kind="power", threshold=14),
}
# Ball and cage numbers named on the tune part; only these are read on the test part.
NAMED = {("2-4 kHz", "larger of both (package R)"),
         ("2-4 kHz, envelope average removed", "BSF +- FTF, mean"),
         ("0.5-4.9 kHz, envelope average removed", "BSF +- FTF, mean"),
         ("2-4 kHz, envelope average removed", "BSF harmonics 1-4, mean"),
         ("2-4 kHz, envelope average removed", "2xBSF and 4xBSF with cage sidebands, mean"),
         ("2-4 kHz, envelope average removed", "FTF line"),
         ("2-4 kHz, envelope average removed", "FTF harmonics 1-3, mean"),
         ("raw order spectrum", "raw spectrum: FTF line")}
SPECTRUM = ((2000, 4000), 1)    # the harmonic study runs on the spectrum without the envelope average


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    p.add_argument("--bands", required=True)
    p.add_argument("--simcache")
    p.add_argument("--phase", choices=("tune", "test"), required=True)
    a = p.parse_args()
    RESULTS.mkdir(exist_ok=True)
    records = spectra(a.cache, a.bands, ((2000, 4000), (500, 4900), (500, 1500)))
    out = []
    if a.phase == "tune":
        scan = []
        for sync in (0, 1):
            key = ((2000, 4000), sync)
            base = rows_of(records, key, scorer_of(None))
            score, per = objective(part(base, "tune"))
            print(f"\nTUNE, envelope average removed = {sync}: package R {score:.3f}  {short(per)}")
            results = []
            for o in options():
                rs = rows_of([r for r in records if r["meta"]["split"] == "tune"], key, scorer_of(o))
                s, per = objective(rs)
                results.append((s, tag(o), per, o))
                for d, c in sorted(per.items()):
                    scan.append(dict(sync=sync, variant=tag(o), objective=round(s, 4), dataset=d,
                                     faulty=c["faulty"], found=c["found"], alone=c["alone"],
                                     healthy=c["healthy"], false=c["healthy"]-c["quiet"]))
            for mode in ("or all", "or ball+cage", "and all", "and ball+cage"):
                best = sorted((r for r in results if r[1].startswith(mode)), key=lambda r: -r[0])[:4]
                for s, name, per, _ in best:
                    print(f"  {s:.3f}  {name:36} {short(per)}")
        with open(RESULTS/"features_harmonic_tune.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, list(scan[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(scan)
        ball_cage(records, "tune", out)
        with open(RESULTS/"features_ballcage_tune.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, list(out[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(out)
        return

    base = rows_of(records, ((2000, 4000), 0), scorer_of(None))
    ref = rows_of(records, SPECTRUM, scorer_of(None))
    table = []
    for name, o in FROZEN.items():
        rs = rows_of(records, SPECTRUM, scorer_of(o))
        print(f"\n=== {name} [{tag(o)}] on the spectrum without the envelope average")
        for split in ("tune", "test"):
            print(common.fmt_summary(common.summarise(part(rs, split)), f"-- {split}"))
            print("   paired against package R on the same spectrum:",
                  common.paired(part(ref, split), part(rs, split)),
                  " against the baseline:", common.paired(part(base, split), part(rs, split)))
            for s in common.summarise(part(rs, split)):
                b = [x for x in common.summarise(part(ref, split))
                     if (x["dataset"], x["fault_type"]) == (s["dataset"], s["fault_type"])][0]
                table.append(dict(variant=name, split=split, dataset=label(s["dataset"]),
                                  fault_type=s["fault_type"],
                                  **{k: s[k] for k in ("n", "valid", "found", "alone", "wrong",
                                                       "missed", "false", "rate_pct", "ci_low",
                                                       "ci_high")},
                                  ref_found=b["found"], ref_alone=b["alone"], ref_false=b["false"]))
    # leave one data set out: mode fixed, (set, kind, threshold) fitted
    print("\n=== leave one data set out (threshold and kind fitted on the other tune parts)")
    tune = [r for r in records if r["meta"]["split"] == "tune"]
    for mode, keys in (("or", common.KEYS), ("and", common.KEYS)):
        family = [o for o in options() if o["mode"] == mode and o["keys"] == keys]
        scored = [(o, rows_of(tune, SPECTRUM, scorer_of(o))) for o in family]
        for left in common.DATASETS:
            best = max(scored, key=lambda t: objective([r for r in t[1] if r["dataset"] != left])[0])[0]
            rs = part(rows_of([r for r in records if r["meta"]["dataset"] == left], SPECTRUM,
                              scorer_of(best)), "test")
            print(f"{mode:4} left out {left:9} chosen {tag(best):34} test: "
                  f"{short(objective(rs)[1])} | package R, same spectrum: "
                  f"{short(objective(part(ref, 'test', only=left))[1])}")
            for s in common.summarise(rs):
                table.append(dict(variant=f"leave-one-out {mode}: {tag(best)}", split="test",
                                  dataset=label(left), fault_type=s["fault_type"],
                                  **{k: s[k] for k in ("n", "valid", "found", "alone", "wrong",
                                                       "missed", "false", "rate_pct", "ci_low",
                                                       "ci_high")},
                                  ref_found="", ref_alone="", ref_false=""))
    with open(RESULTS/"features_harmonic_test.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(table[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(table)
    ball_cage(records, "test", out)
    with open(RESULTS/"features_ballcage_test.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(out[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    if a.simcache:
        import sim_cache
        ref_rows = sim_cache.rescore(a.simcache)
        for name, o in FROZEN.items():
            print(f"\nsimulated regression (package R -> {name}; cached spectra of the unchanged chain)")
            print(sim_cache.compare(ref_rows, sim_cache.rescore(a.simcache, scorer_of(o))))


if __name__ == "__main__":
    main()
