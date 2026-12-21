"""Extension: wheel flat / once-per-revolution impact detector
(ext_checks.once_per_rev). No rail data exists here, so this is a design
test in simulation and on healthy real records with injected impacts.

    python -I ext_wheel.py features --cache <cache>     # clean records: the tune part sets the limits
    python -I ext_wheel.py inject --cache <cache>       # impacts injected into healthy real records
    python -I ext_wheel.py bench --background <stage3-quiet60-20261204.xyz>

features  ratio and z of the detector on all 368 clean records; false calls
          on healthy records and how often it fires on damaged bearings.
inject    one impact per revolution (signals.impacts(1.0, ...), 3 kHz
          ringdown) with a peak of k times the record's RMS in 2-4 kHz, added
          to every healthy record; Ottawa (varying speed) gets the same
          ringdown locked to its encoder pulses.
bench     signals.simulate(1.0, ...) on the bench background at 300, 600 and
          1500 rpm, 10.65 s, 1 pulse per revolution, against the impact size
          in g; order None gives the false calls.
The comparison is the line at shaft order 1 of the envelope order spectrum
at the package R threshold (contrast >= 16 dB).

Writes results/ext_wheel_features.csv, ext_wheel_inject.csv,
ext_wheel_bench.csv.
"""
import argparse
from collections import defaultdict
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I leaves the script folder off sys.path
from window_util import analysis, common, np, write_csv, FS, label  # noqa: E402
import ext_checks                                           # noqa: E402
import signals                                              # noqa: E402

LEVELS = (.5, 1, 2, 4, 8, 16)


def detect(x, pulses):
    """(once_per_rev result, contrast of envelope order 1 in dB or None)."""
    x = np.asarray(x, float)
    r = ext_checks.once_per_rev(ext_checks.band_envelope(x, FS), FS, pulses)
    a = analysis.analyse(x, pulses, 1)
    order1 = None
    if a["spectrum"]:
        env = np.asarray(a["spectrum"]["envelope_g"])
        rev = round(1/a["spectrum"]["step"])
        order1 = analysis.contrast(env, np.arange(len(env))/rev, rev, 1.)["score_db"]
    return r, order1


def band_rms(x):
    from scipy import signal
    sos = signal.butter(4, [2000, 4000], btype="bandpass", fs=FS, output="sos")
    return float(np.std(signal.sosfiltfilt(sos, x)[500:-500]))


def locked(n, pulses, amplitude, offset=.37):
    """One 3 kHz ringdown per revolution at a fixed shaft angle, from the
    pulse times: the impact train of signals.impacts() for a varying speed."""
    y = np.zeros(n)
    turns = np.arange(len(pulses))
    onset = np.interp(np.arange(turns[0]+offset, turns[-1], 1.), turns, pulses)*FS
    for o in onset:
        i = int(np.ceil(o))
        k = np.arange(i, min(n, i+70))
        d = (k-o)/FS
        y[k] += amplitude*np.exp(-d/.0007)*np.cos(2*np.pi*3000*d)
    return y


def features(cache):
    rows = []
    for meta, a in common.load_cached(cache):
        r, order1 = detect(a["x"], a["pulses"])
        rows.append(dict(id=meta["id"], dataset=meta["dataset"], split=meta["split"],
                         fault_type=meta["fault_type"], ratio=round(r["ratio"], 3),
                         z=round(r["z"], 2), width_bins=r["width_bins"],
                         revolutions=r["revolutions"], suspect=r["suspect"],
                         order1_db="" if order1 is None else round(order1, 2),
                         order1_suspect=bool(order1 is not None and order1 >= analysis.SUSPECT_DB)))
    return rows


def rate(k, n):
    lo, hi = common.wilson(k, n)
    return f"{k} of {n} [{lo:.0f}, {hi:.0f} %]"


def inject(cache):
    rows = []
    for meta, a in common.load_cached(cache):
        if meta["fault_type"] != "healthy":
            continue
        x, p = a["x"].astype(float), a["pulses"]
        level = band_rms(x)
        for k in LEVELS:
            if meta["dataset"] == "Ottawa":
                y = x + locked(len(x), p, k*level)
            else:
                rpm = meta["rpm"]
                y = x + signals.impacts(1., len(x)/FS, rpm, rpm, amplitude=k*level)[:len(x)]
            r, order1 = detect(y, p)
            rows.append(dict(id=meta["id"], dataset=meta["dataset"], split=meta["split"],
                             peak_over_band_rms=k, ratio=round(r["ratio"], 3), z=round(r["z"], 2),
                             width_bins=r["width_bins"], suspect=r["suspect"],
                             order1_db="" if order1 is None else round(order1, 2),
                             order1_suspect=bool(order1 is not None
                                                 and order1 >= analysis.SUSPECT_DB)))
    return rows


def bench(background, repeats=20):
    rows = []
    for rpm in (300, 600, 1500):
        for amplitude in (None, .005, .01, .02, .04, .08):
            hits = base = valid = 0
            ratios, zs = [], []
            for seed in range(7000, 7000+repeats):
                x, p = signals.simulate(None if amplitude is None else 1., 10.6496, rpm, rpm, 1,
                                        seed, jitter_us=20, background=background,
                                        amplitude=amplitude or 0., shaft_g=.02,
                                        pulse_offset=float(np.random.default_rng([seed, 2]).random()))
                try:
                    r, order1 = detect(x, p)
                except ValueError:
                    continue
                valid += 1
                hits += r["suspect"]
                base += bool(order1 is not None and order1 >= analysis.SUSPECT_DB)
                ratios.append(r["ratio"])
                zs.append(r["z"])
            lo, hi = common.wilson(hits, valid)
            rows.append(dict(rpm=rpm, impact_g=amplitude or 0, windows=valid, suspect=hits,
                             suspect_pct=round(100*hits/valid, 1), ci_low=round(lo, 1),
                             ci_high=round(hi, 1), order1_suspect=base,
                             ratio_median=round(float(np.median(ratios)), 2),
                             ratio_max=round(max(ratios), 2),
                             z_median=round(float(np.median(zs)), 1), z_max=round(max(zs), 1)))
            print(rows[-1], flush=True)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=("features", "inject", "bench"))
    p.add_argument("--cache")
    p.add_argument("--background")
    a = p.parse_args()
    if a.command == "bench":
        from inputs import load
        write_csv("ext_wheel_bench.csv", bench(load(a.background)))
        return
    if a.command == "features":
        rows = features(a.cache)
        write_csv("ext_wheel_features.csv", rows)
        for split in ("tune", "test"):
            print(f"\n{split}")
            groups = defaultdict(list)
            for r in rows:
                if r["split"] == split:
                    groups[(r["dataset"], r["fault_type"])].append(r)
            for (d, f), rs in sorted(groups.items()):
                print(f"  {label(d)[:12]:12} {f:9} ratio max {max(r['ratio'] for r in rs):6.2f} "
                      f"median {np.median([r['ratio'] for r in rs]):5.2f}  z max "
                      f"{max(r['z'] for r in rs):6.1f} median {np.median([r['z'] for r in rs]):5.1f}"
                      f"  suspect {rate(sum(r['suspect'] for r in rs), len(rs))}"
                      f"  order-1 line {rate(sum(r['order1_suspect'] for r in rs), len(rs))}")
            h = [r for r in rows if r["split"] == split and r["fault_type"] == "healthy"]
            print(f"  healthy, all data sets: suspect {rate(sum(r['suspect'] for r in h), len(h))}, "
                  f"order-1 line {rate(sum(r['order1_suspect'] for r in h), len(h))}")
        return
    rows = inject(a.cache)
    write_csv("ext_wheel_inject.csv", rows)
    for split in ("tune", "test"):
        for d in (*common.DATASETS, None):
            for k in LEVELS:
                rs = [r for r in rows if r["split"] == split and r["peak_over_band_rms"] == k
                      and (d is None or r["dataset"] == d)]
                if rs:
                    print(f"{split} {label(d)[:12] if d else 'all':12} peak {k:4} x band RMS: "
                          f"suspect {rate(sum(r['suspect'] for r in rs), len(rs))}; order-1 line "
                          f"{rate(sum(r['order1_suspect'] for r in rs), len(rs))}; "
                          f"median ratio {np.median([r['ratio'] for r in rs]):.2f}, "
                          f"z {np.median([r['z'] for r in rs]):.1f}")


if __name__ == "__main__":
    main()
