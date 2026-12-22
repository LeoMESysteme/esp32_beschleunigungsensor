"""Ottawa outer race records: where are the lines, in which band?

    python -I speed_ottawa_outer.py --ottawa <ottawa-v2 folder> [--records O-A-1 ...]

Reads records at the original 200 kHz (read-only, loader of real_data.py),
builds the envelope order spectrum with the encoder for several envelope
bands, and reports the contrast at the outer race order (3.572), the inner
race order (5.428), their harmonics and shaft sidebands, the shaft orders
and the strongest lines. Writes results/speed_ottawa_outer.csv.
"""
import argparse
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common                                           # noqa: E402
from common import analysis, np, rd                     # noqa: E402
from scipy import signal                                # noqa: E402

BANDS = ((100, 1000), (1000, 2000), (2000, 4000), (4000, 8000), (8000, 16000),
         (16000, 32000), (32000, 64000), (500, 90000))
POINTS = 64     # per revolution


def order_spectrum(x, fs, edges, band):
    """(axis in orders, amplitude) of the envelope in `band`, resampled to
    shaft angle with all 1024 encoder edges per revolution."""
    sos = signal.butter(4, list(band), btype="bandpass", fs=fs, output="sos")
    env = abs(signal.hilbert(signal.sosfiltfilt(sos, x)))
    step = int(fs//5000)
    env = signal.resample_poly(env, 1, step)
    t = np.arange(len(env))*step/fs
    turns = np.arange(len(edges))/rd.ENCODER
    rev = int(turns[-1]) - 1
    angle = np.arange(rev*POINTS)/POINTS + .5
    # smooth the encoder: one speed value per 1/16 revolution
    te = np.interp(angle, turns[::64], edges[::64])
    # low-pass before angular sampling: 24 orders at the lowest speed
    lowest = 1/np.max(np.diff(edges[::1024]))
    lp = signal.butter(6, min(2000, 24*lowest), fs=5000, output="sos")
    y = np.interp(te, t, signal.sosfiltfilt(lp, env))
    a = abs(np.fft.rfft((y-y.mean())*np.hanning(len(y))))
    return np.arange(len(a))/rev, a, rev


def contrast(axis, a, rev, order, rel=.012):
    return analysis.contrast(a, axis, rev, order) if rel is None else _contrast(axis, a, rev, order, rel)


def _contrast(axis, a, rev, order, rel):
    half = max(rel*order, 1.5/rev)
    near = abs(axis-order) <= half
    side = (abs(axis-order) > half+2/rev) & (abs(axis-order) < half+1.) & (axis > .1)
    k = np.flatnonzero(near)[np.argmax(a[near])]
    return 20*np.log10(a[k]/np.median(a[side])), float(axis[k])


def top_lines(axis, a, rev, n=6, low=.3, high=12.):
    floor = signal.medfilt(a, 2*int(rev*.5)+1)
    db = 20*np.log10(np.maximum(a, 1e-30)/np.maximum(floor, 1e-30))
    db[(axis < low) | (axis > high)] = 0
    i, _ = signal.find_peaks(db, distance=max(2, rev//25))
    i = i[np.argsort(db[i])[::-1][:n]]
    return [(float(axis[k]), float(db[k])) for k in i]


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--ottawa", required=True)
    p.add_argument("--records", nargs="*", default=None)
    a = p.parse_args()
    names = a.records or [f"{b}-{c}-{n}" for b in "OICH" for c in "ACD" for n in (1, 2)]
    o = analysis.orders(rd.ER16K)
    rows = []
    for name in names:
        rec = rd.load_ottawa(Path(a.ottawa)/f"{name}.mat")
        for band in BANDS:
            axis, amp, rev = order_spectrum(rec["x"], rec["fs"], rec["edges"], band)
            row = dict(record=name, band_low=band[0], band_high=band[1], revolutions=rev)
            for label, order in (("bpfo", o["BPFO"]), ("bpfo2", 2*o["BPFO"]), ("bpfi", o["BPFI"]),
                                 ("bpfi2", 2*o["BPFI"]), ("bpfi_m1", o["BPFI"]-1),
                                 ("bpfi_p1", o["BPFI"]+1), ("bpfi_m2", o["BPFI"]-2),
                                 ("bpfi_p2", o["BPFI"]+2), ("bpfo_m1", o["BPFO"]-1),
                                 ("bpfo_p1", o["BPFO"]+1), ("s1", 1), ("s2", 2), ("s3", 3)):
                db, at = _contrast(axis, amp, rev, order, .012)
                row[f"{label}_db"] = round(db, 1)
                if label in ("bpfo", "bpfi"):
                    row[f"{label}_at"] = round(at, 3)
            row["top"] = " ".join(f"{x:.2f}({d:.0f})" for x, d in top_lines(axis, amp, rev))
            rows.append(row)
        print(name, flush=True)
    with open(HERE/"results"/"speed_ottawa_outer.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
