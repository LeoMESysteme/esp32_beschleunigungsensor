"""Extensions: severity / trend quantities and the healthy spread of the
shaft lines (unbalance, misalignment), from the cached records.

    python -I ext_trend.py --cache <cache>

Severity: UORED has 20 bearings, each recorded healthy (_0), developing (_1)
and faulty (_2). Does a quantity grow with the stage? Spearman correlation
per bearing and pooled, intervals by bootstrap over bearings. Paderborn
(CC BY-NC) has three different bearings with damage extent 0, 1, 2: weak,
because the extent is confounded with the bearing and the fault type.
Nothing is fitted, so tune and test parts are both used and also shown
apart.

Shaft lines: 1x, 2x, 3x of the cached raw order spectrum (raw_g). No record
has a labelled unbalance or misalignment; only the healthy spread is shown.

Writes results/ext_trend_records.csv, ext_trend_stats.csv,
ext_trend_paderborn.csv, ext_shaft_records.csv, ext_shaft_spread.csv.
"""
import argparse
from collections import defaultdict
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I leaves the script folder off sys.path
from window_util import analysis, common, np, write_csv, FS, KEYS, label  # noqa: E402
import ext_checks                                           # noqa: E402
from scipy import signal, stats                             # noqa: E402

QUANTITIES = ("line", "score_db", "top_score_db", "band_rms", "rms", "band_kurtosis")
NAMES = dict(line="line amplitude of the damaged part", score_db="score of the damaged part (dB)",
             top_score_db="highest score of the four parts (dB)",
             band_rms="RMS in 2-4 kHz (= envelope RMS / 1.13 for noise)", rms="RMS, whole band",
             band_kurtosis="kurtosis in 2-4 kHz")


def quantities(meta, a, component=None):
    x = a["x"].astype(float)
    sos = signal.butter(4, [2000, 4000], btype="bandpass", fs=FS, output="sos")
    b = signal.sosfiltfilt(sos, x)[500:-500]
    q = dict(rms=float(np.std(x)), band_rms=float(np.std(b)),
             band_kurtosis=float(stats.kurtosis(b)))
    if "envelope_g" in a:
        rev = int(meta["revolutions"])
        t = ext_checks.trend_quantities(a["envelope_g"], rev, analysis.orders(meta["geometry"]))
        q["top_score_db"] = max(t[k]["score_db"] for k in KEYS)
        if component:
            parts = component.split()
            q["line"] = max(t[k]["line"] for k in parts)
            q["score_db"] = max(t[k]["score_db"] for k in parts)
        q["shaft"] = ext_checks.shaft_lines(a["raw_g"], rev)
    return q


def spearman(x, y):
    if len(set(x)) < 2 or len(set(y)) < 2:
        return float("nan")
    return float(stats.spearmanr(x, y)[0])


def bootstrap(groups, statistic, n=2000, seed=1):
    """95 % interval of statistic(list of groups), resampling the groups."""
    rng = np.random.default_rng(seed)
    keys = list(groups)
    values = []
    for _ in range(n):
        pick = [groups[keys[i]] for i in rng.integers(len(keys), size=len(keys))]
        v = statistic(pick)
        if not math.isnan(v):
            values.append(v)
    return (float(np.percentile(values, 2.5)), float(np.percentile(values, 97.5))) if values \
        else (float("nan"), float("nan"))


def uored(cache):
    stages = defaultdict(dict)
    for meta, a in common.load_cached(cache, dataset="UORED"):
        stages[meta["bearing"].split("_")[1]][int(meta["measurement"])] = (meta, a)
    records, per = [], {}
    for number, s in sorted(stages.items(), key=lambda kv: int(kv[0])):
        if set(s) != {0, 1, 2}:
            continue
        expected = s[2][0]["expected"]
        rows = [quantities(s[k][0], s[k][1], expected) for k in (0, 1, 2)]
        per[number] = dict(fault=s[2][0]["fault_type"], split=s[2][0]["split"], rows=rows)
        for k, q in enumerate(rows):
            records.append(dict(bearing=number, fault=s[2][0]["fault_type"], split=s[2][0]["split"],
                                stage=k, **{n: q.get(n, "") for n in QUANTITIES},
                                line_rise_db=(20*math.log10(q["line"]/rows[0]["line"])
                                              if "line" in q else ""),
                                score_rise_db=q["score_db"]-rows[0]["score_db"]))
    out = []
    for select, title in ((lambda b: True, "all 20 bearings"),
                          (lambda b: b["split"] == "test", "test part, 8 bearings"),
                          (lambda b: b["split"] == "tune", "tune part, 12 bearings"),
                          *((lambda b, f=f: b["fault"] == f, f"{f}, 5 bearings")
                            for f in ("inner", "outer", "ball", "cage"))):
        chosen = {k: b for k, b in per.items() if select(b)}
        for name in QUANTITIES:
            def pooled(bs):
                return spearman([k for b in bs for k in (0, 1, 2)],
                                [b["rows"][k][name] for b in bs for k in (0, 1, 2)])

            def within(bs):     # stage against the change from the bearing's healthy record
                ratio = name in ("line", "band_rms", "rms")     # amplitudes: in dB
                return spearman([k for b in bs for k in (0, 1, 2)],
                                [db(b["rows"][k][name], b["rows"][0][name]) if ratio
                                 else b["rows"][k][name] - b["rows"][0][name]
                                 for b in bs for k in (0, 1, 2)])
            bs = list(chosen.values())
            v = [[b["rows"][k][name] for k in (0, 1, 2)] for b in bs]
            lo, hi = bootstrap(chosen, pooled)
            wlo, whi = bootstrap(chosen, within)
            up2 = sum(r[2] > r[0] for r in v)
            c = common.wilson(up2, len(v))
            out.append(dict(group=title, quantity=NAMES[name], bearings=len(bs),
                            spearman_pooled=round(pooled(bs), 2), ci_low=round(lo, 2),
                            ci_high=round(hi, 2),
                            spearman_relative=round(within(bs), 2), rel_ci_low=round(wlo, 2),
                            rel_ci_high=round(whi, 2),
                            developing_above_healthy=sum(r[1] > r[0] for r in v),
                            faulty_above_healthy=up2,
                            faulty_above_healthy_ci=f"{c[0]:.0f}-{c[1]:.0f} %",
                            faulty_above_developing=sum(r[2] > r[1] for r in v),
                            monotonic=sum(r[0] < r[1] < r[2] for r in v)))
    return records, out


def paderborn(cache):
    extent = dict(K001=0, KA04=1, KI18=2)
    rows = []
    for meta, a in common.load_cached(cache, dataset="Paderborn"):
        q = quantities(meta, a, meta["expected"] or "BPFO BPFI")
        rows.append(dict(bearing=meta["bearing"], extent=extent[meta["bearing"]],
                         condition=meta["condition"], split=meta["split"],
                         **{n: q[n] for n in QUANTITIES}))
    out = []
    for condition in sorted({r["condition"] for r in rows}):
        for split in ("tune", "test"):
            sel = [r for r in rows if r["condition"] == condition and r["split"] == split]
            for name in QUANTITIES:
                med = {b: float(np.median([r[name] for r in sel if r["bearing"] == b]))
                       for b in extent}
                groups = dict(enumerate(sel))
                rho = spearman([r["extent"] for r in sel], [r[name] for r in sel])
                lo, hi = bootstrap(groups, lambda rs: spearman([r["extent"] for r in rs],
                                                               [r[name] for r in rs]), n=500)
                out.append(dict(condition=condition, split=split, quantity=NAMES[name],
                                **{f"median_{b}": round(v, 4) for b, v in med.items()},
                                spearman=round(rho, 2), ci_low_records=round(lo, 2),
                                ci_high_records=round(hi, 2),
                                ordered=med["K001"] < med["KA04"] < med["KI18"]))
    return out


def db(a, b):
    return 20*math.log10(max(a, 1e-12)/max(b, 1e-12))


def shaft(cache):
    records, groups = [], defaultdict(list)
    for meta, a in common.load_cached(cache):
        if "raw_g" not in a:
            continue
        s = ext_checks.shaft_lines(a["raw_g"], int(meta["revolutions"]))
        r = dict(id=meta["id"], dataset=meta["dataset"], bearing=meta["bearing"],
                 condition=meta["condition"], fault_type=meta["fault_type"], split=meta["split"],
                 rpm=round(meta["rpm"]), x1=s[1], x2=s[2], x3=s[3], x2_over_x1_db=db(s[2], s[1]))
        records.append(r)
        d = meta["dataset"]
        if d == "Paderborn":
            groups[(d, f"{meta['bearing']} {meta['condition']}, 20 repeats")].append(r)
        elif d == "Ottawa":
            groups[(d, f"{meta['bearing']} all profiles (varying speed)")].append(r)
        elif d == "UORED":
            if meta["fault_type"] == "healthy":
                groups[(d, "20 healthy bearings (different speeds)")].append(r)
            groups[(d, f"bearing {meta['bearing'].split('_')[1]}, stages 0-2")].append(r)
        else:
            groups[(d, "8 files")].append(r)
    spread, uored_steps = [], []
    for (d, name), rs in sorted(groups.items()):
        if d == "UORED" and name.startswith("bearing"):
            rs = sorted(rs, key=lambda r: r["condition"] != "healthy")
            base = next(r for r in rs if r["condition"] == "healthy")
            uored_steps += [(db(r["x1"], base["x1"]), r["x2_over_x1_db"]-base["x2_over_x1_db"])
                            for r in rs if r is not base]
            continue
        row = dict(dataset=label(d), group=name, n=len(rs))
        for key in ("x1", "x2", "x3"):
            v = np.array([r[key] for r in rs])
            med = float(np.median(v))
            loo = [abs(db(v[i], np.median(np.delete(v, i)))) for i in range(len(v))]
            row.update({f"{key}_median": float(f"{med:.4g}"),
                        f"{key}_p5_p95_db": round(db(np.percentile(v, 95), np.percentile(v, 5)), 1),
                        f"{key}_beyond_6db": sum(x > 6 for x in loo)})
        v = np.array([r["x2_over_x1_db"] for r in rs])
        row.update(ratio_median_db=round(float(np.median(v)), 1),
                   ratio_p5_p95_db=round(float(np.percentile(v, 95)-np.percentile(v, 5)), 1),
                   ratio_beyond_6db=sum(abs(v[i]-np.median(np.delete(v, i))) > 6
                                        for i in range(len(v))))
        spread.append(row)
    u = np.array(uored_steps)
    spread.append(dict(dataset="UORED", n=len(u),
                       group="same bearing, developing or faulty against its healthy record",
                       x1_p5_p95_db=round(float(np.percentile(u[:, 0], 95)-np.percentile(u[:, 0], 5)), 1),
                       x1_beyond_6db=int(np.sum(abs(u[:, 0]) > 6)),
                       ratio_p5_p95_db=round(float(np.percentile(u[:, 1], 95)-np.percentile(u[:, 1], 5)), 1),
                       ratio_beyond_6db=int(np.sum(abs(u[:, 1]) > 6))))
    return records, spread


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    a = p.parse_args()
    records, st = uored(a.cache)
    write_csv("ext_trend_records.csv", records)
    write_csv("ext_trend_stats.csv", st)
    for r in st:
        print(r)
    pad = paderborn(a.cache)
    write_csv("ext_trend_paderborn.csv", pad)
    for r in pad:
        print(r)
    records, spread = shaft(a.cache)
    write_csv("ext_shaft_records.csv", records)
    head = list(dict.fromkeys(k for r in spread for k in r))
    write_csv("ext_shaft_spread.csv", spread, head)
    for r in spread:
        print(r)


if __name__ == "__main__":
    main()
