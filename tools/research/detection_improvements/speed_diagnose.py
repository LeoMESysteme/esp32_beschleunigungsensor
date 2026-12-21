"""Why the tacholess speed estimate fails on real records: per-record evidence.

    python -I speed_diagnose.py --cache <cache> [--split tune]

Per record: the reference shaft rate, the raw and envelope spectrum lines at
1x to 4x of it against the floor of the tacholess search range, the strongest
line in that range (0.68 to 1.35 times nominal, as real_data.py uses), the
share of the band-passed power that the shaft line carries, and what
tacholess.tracked() / phase() and tacholess.constant() make of it.
Writes results/speed_diagnose.csv.
"""
import argparse
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common                                           # noqa: E402
from common import analysis, np                         # noqa: E402
import tacholess                                        # noqa: E402
from scipy import signal                                # noqa: E402

FS = 10_000
STEP = 20


def low_spectrum(x, pad=8):
    y = signal.resample_poly(np.asarray(x, float), 1, STEP)
    y = y - y.mean()
    w = np.hanning(len(y))
    a = abs(np.fft.rfft(y*w, pad*len(y)))*2/w.sum()
    return np.fft.rfftfreq(pad*len(y), STEP/FS), a, y


def envelope(x, band=(2000, 4000)):
    sos = signal.butter(4, list(band), btype="bandpass", fs=FS, output="sos")
    return abs(signal.hilbert(signal.sosfiltfilt(sos, np.asarray(x, float))))


def peak(hz, a, f, rel=.006):
    k = np.flatnonzero(abs(hz-f) <= rel*f)
    i = k[np.argmax(a[k])]
    return float(a[i]), float(hz[i])


def reference_hz(meta, arrays):
    """(mean rate, lowest, highest) of the best available reference."""
    p = arrays.get("pulses_measured") if meta["dataset"] == "Paderborn" else None
    if p is None or len(p) < 10:
        p = arrays["pulses"]
    s = 1/np.diff(p)
    return float((len(p)-1)/(p[-1]-p[0])), float(s.min()), float(s.max())


def row_of(meta, arrays):
    x = arrays["x"].astype(float)
    f0, lo, hi = reference_hz(meta, arrays)
    nominal = meta["rpm"]/60
    out = dict(id=meta["id"], dataset=meta["dataset"], bearing=meta["bearing"],
               condition=meta["condition"], split=meta["split"], fault_type=meta["fault_type"],
               nominal_hz=round(nominal, 3), ref_hz=round(f0, 3), ref_ratio=round(hi/lo, 3))
    span = (.68*nominal, 1.35*nominal)
    if meta["dataset"] == "Ottawa":
        span = (.95*meta["rpm_low"]/60, 1.05*meta["rpm_high"]/60)
    for name, sig in (("raw", x), ("env", envelope(x))):
        hz, a, y = low_spectrum(sig)
        band = (hz >= span[0]) & (hz <= span[1])
        floor = float(np.median(a[band]))
        top = np.flatnonzero(band)[np.argmax(a[band])]
        for h in (1, 2, 3, 4):
            out[f"{name}_h{h}_db"] = round(20*np.log10(peak(hz, a, h*f0)[0]/floor), 1)
        out[f"{name}_top_ratio"] = round(float(hz[top])/f0, 4)
        out[f"{name}_top_db"] = round(20*np.log10(a[top]/floor), 1)
        if name == "raw":
            # share of the band-passed power in the shaft line (+-0.4 Hz)
            p = a[band]**2
            near = abs(hz[band]-peak(hz, a, f0)[1]) <= .4
            out["raw_line_share"] = round(float(p[near].sum()/p.sum()), 3)
    for method in ("tracked", "constant"):
        try:
            if span[1] >= 2*span[0]:
                raise ValueError("range factor 2 or more")
            pulses = getattr(tacholess, method)(x, tuple(60*v for v in span))
            est = (len(pulses)-1)/(pulses[-1]-pulses[0])
            out[f"{method}_err_pct"] = round(100*(est/f0-1), 3)
            dt = np.diff(pulses)
            out[f"{method}_jitter_pct"] = round(100*float(np.std(dt)/np.mean(dt)), 2)
            analysis.phase(pulses, 1, len(x)/FS)
            out[f"{method}_state"] = "ok"
        except ValueError as exc:
            out[f"{method}_state"] = str(exc)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    p.add_argument("--split", default=None)
    p.add_argument("--out", default=str(HERE/"results"/"speed_diagnose.csv"))
    a = p.parse_args()
    rows = [row_of(m, z) for m, z in common.load_cached(a.cache, split=a.split)]
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, keys, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    # compact table per dataset / condition
    from collections import defaultdict
    g = defaultdict(list)
    for r in rows:
        key = (r["dataset"], r["condition"] if r["dataset"] != "UORED" else "all",
               "healthy" if r["fault_type"] == "healthy" else "faulty")
        if r["dataset"] == "CWRU":
            key = ("CWRU", "all", key[2])
        g[key].append(r)
    med = lambda rs, k: float(np.median([r[k] for r in rs if k in r])) if any(k in r for r in rs) else float("nan")
    print(f"{'group':40} n  raw 1x 2x 3x dB | env 1x 2x 3x dB | share | top=1x raw env | tracked ok | const |err|<0.5%")
    for key, rs in sorted(g.items()):
        top = lambda k: sum(abs(r[k]-1) < .006 for r in rs)
        ok = sum(r["tracked_state"] == "ok" for r in rs)
        c = sum(abs(r.get("constant_err_pct", 99)) < .5 for r in rs)
        print(f"{' '.join(key):40} {len(rs):3} {med(rs,'raw_h1_db'):5.1f} {med(rs,'raw_h2_db'):5.1f} {med(rs,'raw_h3_db'):5.1f} |"
              f" {med(rs,'env_h1_db'):5.1f} {med(rs,'env_h2_db'):5.1f} {med(rs,'env_h3_db'):5.1f} | {med(rs,'raw_line_share'):.2f} |"
              f" {top('raw_top_ratio'):3} {top('env_top_ratio'):3} | {ok:3} | {c:3}")
    from collections import Counter
    print(Counter((r["dataset"], r["tracked_state"]) for r in rows))


if __name__ == "__main__":
    main()
