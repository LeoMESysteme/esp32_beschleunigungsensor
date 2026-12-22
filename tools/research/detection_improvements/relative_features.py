"""Feature table for the relative alarming study: one entry per cycle.

    python -I relative_features.py --cache <record cache> --out <file outside Git>

A cycle is a whole cached record (all data sets) or one of SUB equal
sub-windows of a record (UORED and CWRU, where one healthy record per
bearing must give both the learning cycles and a held-out healthy cycle).
Per cycle: the components() table of relative_alarm (package R scores,
suspects, owners, line amplitude), the 2-4 kHz band level in dB and the
envelope order spectrum.
"""
import argparse
from pathlib import Path
import pickle
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import analysis, load_cached, np, rd      # noqa: E402
import relative_alarm as ra                          # noqa: E402
from scipy import signal                             # noqa: E402

SUB = 4
BAND = signal.butter(4, [2000, 4000], btype="bandpass", fs=analysis.FS, output="sos")


def band_db(x):
    y = signal.sosfiltfilt(BAND, np.asarray(x, float))
    return float(20*np.log10(max(1e-9, np.sqrt(np.mean(y*y)))/ra.LINE_REF_G))


def entry(meta, sub, env, rev, x):
    nominal = analysis.orders(meta["geometry"])
    keep = ("id", "dataset", "bearing", "condition", "measurement", "split", "expected",
            "fault_type", "rpm")
    if env is None:     # the chain rejected the window: an invalid cycle
        return dict({k: meta[k] for k in keep}, sub=sub, rev=0, comp=None, band_db=band_db(x),
                    envelope=None)
    return dict({k: meta[k] for k in keep}, sub=sub, rev=int(rev),
                comp=ra.components(env, rev, nominal), band_db=band_db(x),
                envelope=np.asarray(env, np.float32))


def build(cache):
    out = []
    for meta, a in load_cached(cache):
        out.append(entry(meta, None, a.get("envelope_g"), meta.get("revolutions"), a["x"]))
        if meta["dataset"] in ("UORED", "CWRU"):
            x = np.asarray(a["x"], float)
            n = len(x)//SUB
            for i in range(SUB):
                part = x[i*n:(i+1)*n]
                r = analysis.analyse(part, rd.uniform(n, meta["rpm"]), 1, geometry=meta["geometry"])
                sp = r["spectrum"]
                out.append(entry(meta, i, sp and sp["envelope_g"], sp and round(1/sp["step"]),
                                 part))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    cycles = build(a.cache)
    with open(a.out, "wb") as f:
        pickle.dump(cycles, f)
    print(len(cycles), "cycles")
    # The whole-record table must reproduce the cached package R baseline.
    import json
    bad = 0
    for c in cycles:
        if c["sub"] is None:
            m = json.loads((Path(a.cache)/f"{c['id']}.json").read_text())
            mine = [k for k in ra.KEYS if c["comp"][k]["suspect"]] if c["comp"] else []
            bad += mine != m["suspects"]
    print("invalid cycles:", sum(c["comp"] is None for c in cycles))
    print("records that differ from the cached baseline:", bad)


if __name__ == "__main__":
    main()
