"""Extension: unusable-cycle rejection (ext_checks.usable_cycle).

    python -I ext_reject.py features --cache <cache>   # clean feature spread, tune part first
    python -I ext_reject.py corrupt --cache <cache> [--split test] [--workers 2]
    python -I ext_reject.py sim --background <stage3-quiet60-20261204.xyz>

features: the rule's quantities on all 368 clean records and the false
rejections with the frozen LIMITS (tune and test separately).
corrupt: every record of the split is corrupted synthetically (clipping,
detached sensor, one knock, dropout, lost pulses), goes through the
unchanged chain and through the rule. Counts how often the corrupted cycle
changes the verdict and how often the rule rejects it.

sim: false rejections on simulated cycles of the order analysis study
(default bearing, 10.65 s, 1050-1950 rpm ramp, bench background, the four
faults and a healthy signal at 0.08 g and 1 g impacts, seeds from 8000).

The corruption is applied to the cached 10 kHz signal. On the node the
clipping and dropout checks belong on the raw counts before the resampler,
where a rail and a repeated sample are exact.

Writes results/ext_reject_features.csv, ext_reject_summary.csv,
ext_reject_records.csv.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I leaves the script folder off sys.path
from window_util import common, np, run, write_csv, FS, label  # noqa: E402
import ext_checks                                           # noqa: E402

FOUND = ("found_alone", "found_extra")


def rms(x):
    return float(np.sqrt(np.mean((x - x.mean())**2)))


def references(cache):
    """Learned healthy RMS per record id: the median RMS of the healthy
    records a node on that machine would have learned from. Paderborn: K001
    of the same condition, measurements 1-10. Ottawa: healthy, same profile,
    trials 1-2. UORED: the bearing's own healthy record. CWRU: file 98."""
    level, metas = defaultdict(list), []
    for meta, a in common.load_cached(cache):
        r = rms(a["x"].astype(float))
        metas.append((meta, r))
        if meta["fault_type"] != "healthy":
            continue
        d = meta["dataset"]
        if d in ("Paderborn", "Ottawa") and meta["split"] == "tune":
            level[(d, meta["condition"])].append(r)
        elif d == "UORED":
            level[(d, meta["bearing"].split("_")[1])].append(r)
        elif d == "CWRU":
            level[(d,)].append(r)
    ref = {}
    for meta, r in metas:
        d = meta["dataset"]
        key = ((d, meta["condition"]) if d in ("Paderborn", "Ottawa")
               else (d, meta["bearing"].split("_")[1]) if d == "UORED" else (d,))
        ref[meta["id"]] = float(np.median(level[key]))
    return ref


def features(cache):
    ref = references(cache)
    rows = []
    for meta, a in common.load_cached(cache):
        x = a["x"].astype(float)
        ratio, blocks = ext_checks.knock(x - x.mean(), FS)
        reasons = ext_checks.usable_cycle(x, FS, a["pulses"], reference_rms=ref[meta["id"]])
        rows.append(dict(id=meta["id"], dataset=meta["dataset"], split=meta["split"],
                         fault_type=meta["fault_type"], rms=rms(x),
                         rms_over_reference=rms(x)/ref[meta["id"]],
                         clip_share=ext_checks.clip_share(x),
                         longest_flat=ext_checks.longest_flat(x, ext_checks.LIMITS["flat_tol"]*rms(x)),
                         knock_ratio=ratio, knock_blocks=blocks,
                         chain_state=meta["state"], rejected=bool(reasons),
                         reasons="; ".join(reasons)))
    return rows


# ---------------------------------------------------------------- corruption
def knock_wave(n, at, amplitude, tau=.002, hz=3000):
    y = np.zeros(n)
    t = np.arange(min(n-at, int(10*tau*FS)))/FS
    y[at:at+len(t)] = amplitude*np.exp(-t/tau)*np.cos(2*np.pi*hz*t)
    return y


def corruptions(x, p, rng):
    """name -> (x, pulses). x is float, mean removed by the cache."""
    top = float(np.abs(x).max())
    r = rms(x)
    n = len(x)
    out = {}
    for share in (.8, .5, .25, .1):
        out[f"clip at {share:g} of the peak"] = (np.clip(x, -share*top, share*top), p)
    out["scaled down 100x"] = (x/100, p)
    out["detached: 100x down plus noise 3x that level"] = (
        x/100 + rng.normal(0, .03*r, n), p)
    at = int(rng.integers(n//10, 9*n//10))
    for k in (1, 3, 5, 10, 30):
        out[f"one knock, {k}x the peak"] = (x + knock_wave(n, at, k*top), p)
    for ms in (5, 20, 100, 500):
        y = x.copy()
        m = int(ms*FS/1000)
        a = int(rng.integers(n//10, 9*n//10 - m))
        y[a:a+m] = y[a-1]
        out[f"dropout {ms} ms (held sample)"] = (y, p)
    keep = rng.random(len(p)) >= .02
    keep[:3] = keep[-3:] = True
    out["2 % of the pulses lost"] = (x, p[keep])
    keep = rng.random(len(p)) >= .1
    out["10 % of the pulses lost"] = (x, p[keep])
    a = int(rng.integers(5, len(p)-10))
    out["5 pulses in a row lost"] = (x, np.r_[p[:a], p[a+5:]])
    return out


def effect(clean, new):
    if new == "invalid":
        return "chain invalid"
    if clean in FOUND and new not in FOUND:
        return "detection lost"
    if clean == "quiet" and new == "false":
        return "new false call"
    if clean in ("missed", "wrong") and new in FOUND:
        return "detection gained"
    if clean == "false" and new == "quiet":
        return "false call gone"
    return "same class"


def one(args):
    meta, x, p, ref = args
    x = x.astype(float)
    rng = np.random.default_rng(zlib.crc32(meta["id"].encode()))
    rows = []
    for name, (y, q) in corruptions(x, p, rng).items():
        try:
            state, suspects, _ = run(y, q, meta["geometry"])
        except ValueError:
            state, suspects = "invalid", []
        new = common.outcome(suspects, meta["expected"], state)
        reasons = ext_checks.usable_cycle(y, FS, q, reference_rms=ref)
        rows.append(dict(id=meta["id"], dataset=meta["dataset"], split=meta["split"],
                         fault_type=meta["fault_type"], corruption=name,
                         clean=meta["outcome"], outcome=new,
                         suspects_changed=sorted(suspects) != sorted(meta["suspects"]),
                         effect=effect(meta["outcome"], new), rejected=bool(reasons),
                         reasons="; ".join(reasons)))
    return rows


def summary(rows):
    out = []
    groups = defaultdict(list)
    for r in rows:
        groups[(r["split"], r["corruption"])].append(r)
    order = list(dict.fromkeys(r["corruption"] for r in rows))
    for (split, name), rs in sorted(groups.items(), key=lambda kv: (kv[0][0], order.index(kv[0][1]))):
        rs = [r for r in rs if r["clean"] != "invalid"]
        n = len(rs)
        c = Counter(r["effect"] for r in rs)
        changed = [r for r in rs if r["suspects_changed"] and r["outcome"] != "invalid"]
        harm = [r for r in rs if r["effect"] in ("detection lost", "new false call")]
        rej = sum(r["rejected"] for r in rs)
        lo, hi = common.wilson(rej, n)
        out.append(dict(split=split, corruption=name, n=n,
                        verdict_changed=len(changed), detection_lost=c["detection lost"],
                        new_false_call=c["new false call"], chain_invalid=c["chain invalid"],
                        rejected=rej, rejected_pct=round(100*rej/n, 1),
                        rejected_ci_low=round(lo, 1), rejected_ci_high=round(hi, 1),
                        harmful=len(harm),
                        harmful_not_rejected=sum(not r["rejected"] for r in harm),
                        changed_not_rejected=sum(not r["rejected"] for r in changed)))
    return out


def sim(background, repeats=20):
    import analysis
    import signals
    rows = []
    for amplitude in (.08, 1.):
        for name, order in (*analysis.orders(analysis.GEOMETRY).items(), ("healthy", None)):
            c = Counter()
            for seed in range(8000, 8000+repeats):
                x, q = signals.simulate(order, 10.6496, 1050, 1950, 1, seed, slip=.016*(-1)**seed,
                                        jitter_us=20, background=background, amplitude=amplitude,
                                        shaft_g=.02)
                state, _, _ = run(x, q, analysis.GEOMETRY)
                signal_only = ext_checks.usable_cycle(x, FS)
                rail = ext_checks.usable_cycle(x, FS, full_scale=16.)
                c["valid"] += state == "ok"
                c["rejected_flat_top"] += bool(signal_only)
                c["rejected_full_scale_16g"] += bool(rail)
                c["speed_rejected_but_chain_ok"] += bool(
                    state == "ok" and ext_checks.speed_reasons(q, len(x)/FS))
            rows.append(dict(impact_g=amplitude, case=name, windows=repeats, **c))
            print(rows[-1], flush=True)
    write_csv("ext_reject_sim.csv", rows)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=("features", "corrupt", "sim"))
    p.add_argument("--cache")
    p.add_argument("--background")
    p.add_argument("--split", default="test")
    p.add_argument("--workers", type=int, default=2)
    a = p.parse_args()
    if a.command == "sim":
        from inputs import load
        sim(load(a.background))
        return
    if a.command == "features":
        rows = features(a.cache)
        write_csv("ext_reject_features.csv", rows)
        for split in ("tune", "test"):
            sel = [r for r in rows if r["split"] == split]
            print(f"\n{split}: {len(sel)} clean records")
            for d in common.DATASETS:
                s = [r for r in sel if r["dataset"] == d]
                if not s:
                    continue

                def span(k):
                    v = [r[k] for r in s]
                    return f"{min(v):.3g} .. {np.median(v):.3g} .. {max(v):.3g}"
                print(f"  {label(d)}: n={len(s)} rms/ref {span('rms_over_reference')}; "
                      f"clip share {span('clip_share')}; flat run {span('longest_flat')}; "
                      f"knock ratio {span('knock_ratio')}; blocks at max ratio "
                      f"{max(s, key=lambda r: r['knock_ratio'])['knock_blocks']}")
            rej = [r for r in sel if r["rejected"] and r["chain_state"] != "invalid"]
            own = [r for r in sel if r["chain_state"] == "invalid"]
            lo, hi = common.wilson(len(rej), len(sel) - len(own))
            print(f"  false rejections: {len(rej)} of {len(sel) - len(own)} "
                  f"[{lo:.1f}, {hi:.1f} %] (plus {len(own)} the chain itself calls invalid)")
            for r in rej:
                print("   ", r["id"], r["reasons"], f"knock {r['knock_ratio']:.1f}/{r['knock_blocks']}")
        return
    ref = references(a.cache)
    jobs = [(m, arr["x"], arr["pulses"], ref[m["id"]])
            for m, arr in common.load_cached(a.cache, split=None if a.split == "all" else a.split)]
    with ProcessPoolExecutor(min(a.workers, 3)) as pool:
        rows = [r for part in pool.map(one, jobs, chunksize=4) for r in part]
    write_csv(f"ext_reject_records_{a.split}.csv", rows)
    s = summary(rows)
    write_csv(f"ext_reject_summary_{a.split}.csv", s)
    for r in s:
        print(r)
    by = Counter((r["corruption"], r["reasons"]) for r in rows if r["rejected"])
    for k, v in sorted(by.items()):
        print(v, k)


if __name__ == "__main__":
    main()
