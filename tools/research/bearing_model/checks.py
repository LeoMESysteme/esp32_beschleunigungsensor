"""Checks made after the first result (exploratory, see the log in PROTOCOL.md).

Run: python -I checks.py DATASETS model.exe model-half-step.exe OUT_FOLDER
1. Does the model depend on its time step? 2. Does it hit at the right rate? 3. Would another
resonance rescue it? 4. How strong are the real faults on the scale of part A?
"""
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import numpy as np                          # noqa: E402
from scipy import signal                    # noqa: E402
import compare_cwru as C                    # noqa: E402
import inject as I                          # noqa: E402


def write(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def strength(path):
    rec, x, pulses = I.load(path)
    s = I.scores(x, pulses, rec["geometry"], "remove")
    return dict(dataset=rec["dataset"], record=path.stem, condition=rec["condition"], measurement=rec["measurement"], fault=rec["fault"],
                expected=rec["expected"] or "", bearing=rec["bearing"], rms=float(I.in_band(x).std()),
                suspects="+".join(k for k in I.KEYS if s and s[k][1]))


def main(data, exe, fine, out):
    data, out = Path(data), Path(out)
    G, result = C.G, {}
    with ThreadPoolExecutor(6) as pool:
        # 1 and 2: no slip, so both step sizes follow the same path.
        step = {e: {f: pool.submit(I.model, p, f, 1772, G, 2, 1, slip=0) for f in ("outer", "inner", "ball")} for e, p in (("full", exe), ("half", fine))}
        none = pool.submit(I.model, exe, "none", 1772, G, 2, 1)
        runs = {n: pool.submit(I.model, exe, C.FILES[n][0], 1772, G, 10, 1, width=C.FILES[n][1], depth=C.FILES[n][2], pos=C.FILES[n][3]) for n in C.FILES}
        hp = signal.butter(4, 500, "highpass", fs=50000, output="sos")
        for f in step["full"]:
            a, b = (signal.sosfiltfilt(hp, step[e][f].result()) for e in ("full", "half"))
            env = np.abs(signal.hilbert(a))
            spec = np.abs(np.fft.rfft((env-env.mean())*np.hanning(len(env))))
            order = np.fft.rfftfreq(len(env), 1/50000)/(1772/60)
            use = (order > 2) & (order < 6.5)
            result[f"step_{f}"] = dict(rms_change_db=round(20*float(np.log10(b.std()/a.std())), 3), strongest_order_2_to_6=round(float(order[use][np.argmax(spec[use])]), 3))
        result["orders"] = {k: round(v, 3) for k, v in I.orders(G).items()}
        result["no_fault_rms_g_above_500hz"] = float(signal.sosfiltfilt(hp, none.result()).std())
        real = {}
        for n in ("98", *C.FILES):
            rec = I.rd.load_cwru(data/"cwru"/f"{n}.mat")
            real[n] = I.in_band(I.rd.to_node_rate(rec["x"], rec["fs"]))
        rows = []
        for f0 in (2500, 3000, 3500):
            for zeta in (.005, .02, .05, .1, .2):
                y = {n: I.in_band(signal.resample_poly(I.resonator(r.result()-r.result().mean(), 50000, f0, zeta), 1, 5)) for n, r in runs.items()}
                gain = real["131"].std()/y["131"].std()
                row = dict(resonance_hz=f0, damping=zeta)
                for n in C.FILES:
                    z = y[n][:len(real["98"])]*gain + real["98"][:len(y[n])]
                    row[f"{n}_level_error_db"] = round(20*float(np.log10(z.std()/real[n].std())), 1)
                    row[f"{n}_kurtosis"] = round(float(np.mean(z**4)/np.mean(z*z)**2), 1)
                rows.append(row)
        write(out/"resonance-check.csv", rows)
    paths = sorted((data/"cwru").glob("*.mat")) + sorted((data/"ottawa-v2").glob("*.mat")) + sorted((data/"uored-v5").glob("*.mat"))
    paths += sorted((data/"paderborn"/"extracted").rglob("N*_K*.mat"))
    with ProcessPoolExecutor(6) as pool:
        recs = list(pool.map(strength, paths, chunksize=4))

    # Healthy level: same machine and condition. UORED has the same bearing before its fault.
    def key(r):
        return ("UORED", r["bearing"].split("_")[1]) if r["dataset"] == "UORED" else (r["dataset"], "" if r["dataset"] == "CWRU" else r["condition"])
    base = {}
    for r in recs:
        if not r["expected"]:
            base.setdefault(key(r), []).append(r["rms"])
    rows = []
    for r in recs:
        if r["expected"]:
            h = float(np.median(base[key(r)]))
            extra = r["rms"]**2-h*h
            rows.append({k: r[k] for k in ("dataset", "record", "condition", "fault", "expected", "suspects")} | dict(
                healthy_rms=round(h, 5), rms=round(r["rms"], 5), strength_db=round(10*float(np.log10(extra/h**2)), 2) if extra > 0 else "",
                found=int(bool(set(r["expected"].split()) & set(r["suspects"].split("+"))))))
    write(out/"real-strength.csv", rows)
    (out/"checks.json").write_text(json.dumps(result, indent=1)+"\n", encoding="utf-8", newline="\n")
    print(json.dumps(result))
    for r in csv.DictReader(open(out/"resonance-check.csv")):
        print(r["resonance_hz"], r["damping"], [(n, r[f"{n}_level_error_db"], r[f"{n}_kurtosis"]) for n in C.FILES])
    for d in ("CWRU", "Ottawa", "UORED", "Paderborn"):
        for e in sorted({r["expected"] for r in rows if r["dataset"] == d}):
            g = [r for r in rows if r["dataset"] == d and r["expected"] == e]
            v = [r["strength_db"] for r in g if r["strength_db"] != ""]
            low = [r for r in g if r["strength_db"] == "" or r["strength_db"] < -8]
            print(d, e, "n", len(g), "found", sum(r["found"] for r in g), "strength median", np.median(v) if v else None, "min", min(v, default=None),
                  "max", max(v, default=None), "| below -8 dB or quieter than healthy:", len(low), "of them found", sum(r["found"] for r in low))


if __name__ == "__main__":
    main(*sys.argv[1:5])
