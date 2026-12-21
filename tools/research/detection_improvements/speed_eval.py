"""Score speed estimators: speed error against the reference and the
diagnosis outcome with the estimated speed, next to the baseline.

    python -I speed_eval.py --cache <cache> [--workers 3]

Variants (all label-free; parameters chosen on the tune part only):
  baseline            main speed path of the cache (file / condition speed,
                      Ottawa encoder)
  tacholess_constant  tacholess.constant, 0.68 to 1.35 times nominal (old)
  refined5            tacholess.constant within +-5 % of nominal (old)
  tacholess_tracked   tacholess.tracked, range as real_data.py (old)
  comb3               speed_estimate.comb_speed, nominal +-3 %, free shaft
                      orders, mains masked; invalid estimates stay invalid
  comb3_fallback      the same, nominal speed when the estimate is invalid
  track               speed_estimate.track_speed, range as real_data.py
  track_fixed         track_speed with 8 to 32 rev/s (Ottawa: no knowledge of
                      the profile)
  wide_raw            UORED only: raw comb of orders 1 to 5 in 15 to 40 Hz,
                      no nominal speed (data set correction, see findings)

Writes results/speed_eval.csv and results/speed_eval_summary.csv.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common                                           # noqa: E402
from common import analysis, np, rd, KEYS               # noqa: E402
import speed_estimate as se                             # noqa: E402
import tacholess                                        # noqa: E402

MAINS = dict(Paderborn=50., CWRU=60., Ottawa=60., UORED=60.)
VARIANTS = ("baseline", "tacholess_constant", "refined5", "tacholess_tracked", "comb3",
            "comb3_fallback", "track", "track_fixed", "wide_raw")


def reference(meta, arrays):
    p = arrays.get("pulses_measured") if meta["dataset"] == "Paderborn" else None
    return p if p is not None and len(p) >= 10 else arrays["pulses"]


def errors(pulses, ref, seconds):
    """Mean speed error and median error of the speed over 0.25 s steps, %."""
    mean = ((len(pulses)-1)/(pulses[-1]-pulses[0]))/((len(ref)-1)/(ref[-1]-ref[0])) - 1
    g = np.arange(max(pulses[0], ref[0]), min(pulses[-1], ref[-1]), .25)
    if len(g) < 3:
        return 100*mean, float("nan")
    a = np.diff(np.interp(g, pulses, np.arange(len(pulses))))
    b = np.diff(np.interp(g, ref, np.arange(len(ref))))
    return 100*mean, 100*float(np.median(abs(a/b-1)))


def estimate(variant, meta, arrays, x, env):
    """(pulses or None, reason, estimator said valid)."""
    seconds = len(x)/analysis.FS
    nominal = meta["rpm"]/60
    span = (.68*meta["rpm"], 1.35*meta["rpm"])
    if meta["dataset"] == "Ottawa":
        span = (.95*meta["rpm_low"], 1.05*meta["rpm_high"])
    orders = analysis.orders(meta["geometry"])
    mains = MAINS[meta["dataset"]]
    if variant == "baseline":
        return arrays["pulses"], "", True
    if variant in ("tacholess_constant", "refined5", "tacholess_tracked"):
        try:
            if variant == "refined5":
                return tacholess.constant(x, (.95*meta["rpm"], 1.05*meta["rpm"])), "", True
            f = tacholess.tracked if variant == "tacholess_tracked" else tacholess.constant
            return f(x, span), "", True
        except ValueError as exc:
            return None, str(exc), False
    if variant in ("comb3", "comb3_fallback"):
        r = se.comb_speed(x, nominal, span=.03, bearing_orders=orders, mains_hz=mains, env=env)
        if r["valid"]:
            return se.uniform(seconds, r["rate_hz"]), "", True
        if variant == "comb3":
            return None, r["reason"], False
        return se.uniform(seconds, nominal), r["reason"], False
    if variant in ("track", "track_fixed"):
        low, high = (8., 32.) if variant == "track_fixed" else (span[0]/60, span[1]/60)
        r = se.track_speed(x, low, high)
        return r["pulses"], r["reason"], r["valid"]
    if variant == "wide_raw":
        r = se.comb_speed(x, 27.5, span=.455, sources=("raw",), mains_hz=mains, env=env)
        return se.uniform(seconds, r["rate_hz"]), r["reason"], r["valid"]
    raise ValueError(variant)


def applies(variant, meta):
    d = meta["dataset"]
    if variant == "wide_raw":
        return d == "UORED"
    if variant == "track_fixed":
        return d == "Ottawa"
    return True


def run(meta, arrays):
    x = arrays["x"].astype(float)
    env = se.envelope(x)
    ref = reference(meta, arrays)
    rows = []
    for variant in VARIANTS:
        if not applies(variant, meta):
            continue
        pulses, reason, valid = estimate(variant, meta, arrays, x, env)
        row = dict(id=meta["id"], dataset=meta["dataset"], split=meta["split"],
                   fault_type=meta["fault_type"], condition=meta["condition"], variant=variant,
                   estimator_valid=int(bool(valid)), reason=reason, rate_hz="", mean_err_pct="",
                   track_err_pct="", suspects="", outcome="invalid", suspects_notch="",
                   outcome_notch="invalid")
        if pulses is not None and len(pulses) >= 10:
            mean, track = errors(np.asarray(pulses), ref, len(x)/analysis.FS)
            row.update(rate_hz=round((len(pulses)-1)/(pulses[-1]-pulses[0]), 4),
                       mean_err_pct=round(mean, 4), track_err_pct=round(track, 4))
            r = analysis.analyse(x, pulses, 1, geometry=meta["geometry"])
            if r["quality"]["state"] != "invalid":
                s = [k for k in KEYS if r["components"][k]["suspect"]]
                n = rd.indicators_notched(np.asarray(r["spectrum"]["envelope_g"]),
                                          int(round(1/r["spectrum"]["step"])),
                                          analysis.orders(meta["geometry"]),
                                          rd.notch_keys(meta["geometry"]))
                sn = [k for k in KEYS if n[k]["suspect"]]
                row.update(suspects=" ".join(s), outcome=common.outcome(s, meta["expected"]),
                           suspects_notch=" ".join(sn),
                           outcome_notch=common.outcome(sn, meta["expected"]))
            else:
                row["reason"] = row["reason"] or r["quality"]["reason"]
        rows.append(row)
    return rows


def part(args):
    cache, ids = args
    out = []
    for meta, arrays in common.load_cached(cache):
        if meta["id"] in ids:
            out += run(meta, arrays)
    return out


def summary(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[(r["split"], r["variant"])].append(r)
    out = []
    for (split, variant), rs in sorted(groups.items()):
        notch = {(n["dataset"], n["fault_type"]): n for n in common.summarise(
            [dict(r, outcome=r["outcome_notch"]) for r in rs])}
        for s in common.summarise(rs):
            mine = [r for r in rs if r["dataset"] == s["dataset"] and r["fault_type"] == s["fault_type"]]
            err = [abs(float(r["mean_err_pct"])) for r in mine
                   if r["mean_err_pct"] != "" and r["estimator_valid"]]
            trk = [float(r["track_err_pct"]) for r in mine
                   if r["track_err_pct"] not in ("", "nan") and r["estimator_valid"]]
            n = notch[(s["dataset"], s["fault_type"])]
            out.append(dict(split=split, variant=variant, **s,
                            estimator_valid=sum(r["estimator_valid"] for r in mine),
                            median_abs_mean_err_pct=round(float(np.median(err)), 3) if err else "",
                            max_abs_mean_err_pct=round(float(np.max(err)), 3) if err else "",
                            median_track_err_pct=round(float(np.nanmedian(trk)), 3) if trk else "",
                            notch_found=n["found"], notch_alone=n["alone"], notch_false=n["false"]))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    p.add_argument("--workers", type=int, default=3)
    a = p.parse_args()
    ids = [m["id"] for m in common.metas(a.cache)]
    chunks = [set(ids[i::a.workers]) for i in range(a.workers)]
    with ProcessPoolExecutor(a.workers) as pool:
        rows = [r for chunk in pool.map(part, [(a.cache, c) for c in chunks]) for r in chunk]
    rows.sort(key=lambda r: (r["id"], VARIANTS.index(r["variant"])))
    out = HERE/"results"
    for name, data in (("speed_eval.csv", rows), ("speed_eval_summary.csv", summary(rows))):
        with open(out/name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, list(data[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(data)
    print(len(rows), "rows")


if __name__ == "__main__":
    main()
