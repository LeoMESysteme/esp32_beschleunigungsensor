"""Part B: the physical model against CWRU, calibrated on file 131 only. See PROTOCOL.md.

Run: python -I compare_cwru.py CWRU_FOLDER model.exe OUT_FOLDER
"""
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import numpy as np                          # noqa: E402
from scipy import optimize, signal          # noqa: E402
import inject as I                          # noqa: E402

# File: fault, pit width in mm, pit depth in mm, place in degrees from the load zone centre.
# Widths are the CWRU diameters. Depths: 0.011 in, and 0.050 in for the 0.028 in ball
# (the CWRU fault table, from memory; the ball never touches the bottom of any of them).
FILES = {"131": ("outer", .178, .279, 0), "235": ("outer", .533, .279, 0), "145": ("outer", .178, .279, 90),
         "106": ("inner", .178, .279, 0), "210": ("inner", .533, .279, 0),
         "223": ("ball", .533, .279, 0), "3007": ("ball", .711, 1.27, 0)}
G = I.rd.CWRU_6205
SEEDS = (1, 2, 3)


def features(x, rpm):
    pulses = I.rd.uniform(len(x), rpm)
    r = I.analyse(x, pulses, 1, geometry=G)
    b = I.in_band(x)
    env = np.asarray(r["spectrum"]["envelope_g"])
    rev = r["spectrum"].get("revolutions") or round((len(x)-1)/I.FS*rpm/60)
    return dict(rms=float(b.std()), kurtosis=float(np.mean(b**4)/np.mean(b*b)**2), env=env, axis=np.arange(len(env))/rev,
                score={k: c["score_db"] for k, c in r["components"].items()},
                suspects=[k for k in I.KEYS if r["components"][k]["suspect"]])


def pattern(f):
    """Envelope lines on a common order grid: largest value per 0.1 orders, 0.2 to 12."""
    edges = np.arange(.2, 12.01, .1)
    i = np.digitize(f["axis"], edges)
    return np.array([f["env"][i == k].max(initial=0) for k in range(1, len(edges))])


def spectrum(x):
    f, p = signal.welch(x, I.FS, nperseg=1024)
    return f, 10*np.log10(p+1e-20)


def simple(fault, rpm, n, seed, at=0):
    d = I.damage(fault, I.rd.uniform(n, rpm), G, n, seed)
    return d


def main(folder, exe, out):
    folder, out = Path(folder), Path(out)
    recs = {}
    for name in ("98", *FILES):
        rec = I.rd.load_cwru(folder/f"{name}.mat")
        recs[name] = (rec["rpm"], I.rd.to_node_rate(rec["x"], rec["fs"]))
    healthy = recs["98"][1]
    n = len(healthy)

    def housing(name, seed, **kw):
        fault, width, depth, pos = FILES[name]
        a = I.model(exe, fault, recs[name][0], G, n/I.FS+.1, seed, width=width, depth=depth, pos=pos, **kw)
        return a-a.mean()

    def sensor(a, p):
        return p[2]*signal.resample_poly(I.resonator(a, 50000, p[0], p[1]), 1, 5)[:n]

    # Calibration on 131 only: least squares of the spectrum in dB, 500 to 4500 Hz,
    # over frequency and damping, then the gain from the RMS in 2 to 4 kHz.
    f, target = spectrum(recs["131"][1])
    use = (f >= 500) & (f <= 4500)
    changes = [dict(load=100), dict(load=400), dict(clearance=5), dict(clearance=20)]
    cases = [("model", s, {}) for s in SEEDS] + [("simple", s, {}) for s in SEEDS] + [("model", 1, c) for c in changes]
    # The model runs are separate programs, so threads are enough to run them side by side.
    with ThreadPoolExecutor(8) as pool:
        runs = {(name, s, str(kw)): pool.submit(housing, name, s, **kw) for name in FILES for kind, s, kw in cases if kind == "model"}
    raw = runs["131", 1, "{}"].result()
    goal = I.in_band(recs["131"][1]).std()

    def loss(q):
        y = sensor(raw, (q[0], q[1], 1))
        y = y*goal/I.in_band(y).std() + healthy
        return float(np.mean((spectrum(y)[1]-target)[use]**2))

    grid = [(loss((a, b)), a, b) for a in np.arange(1000, 4600, 200) for b in (.02, .05, .1, .2)]
    best = min(grid)
    fit = optimize.minimize(loss, best[1:], method="Nelder-Mead", bounds=((500, 4900), (.005, .7)), options=dict(maxiter=40))
    p = [float(fit.x[0]), float(fit.x[1]), 1.]
    p[2] = float(goal/I.in_band(sensor(raw, p)).std())
    base = simple("outer", recs["131"][0], n, 1)
    amp = float(goal/I.in_band(base).std())

    rows = []
    for name, (fault, *_rest) in FILES.items():
        rpm, x = recs[name]
        real, part = features(x, rpm), I.FAULTS[fault]
        shape = pattern(real)
        for kind, seed, kw in cases:
            y = sensor(runs[name, seed, str(kw)].result(), p) if kind == "model" else amp*simple(fault, rpm, n, seed)
            got = features(y+healthy, rpm)
            level = 20*np.log10(got["rms"]/real["rms"])
            score = got["score"][part]-real["score"][part]
            kurt = got["kurtosis"]/real["kurtosis"]
            corr = float(np.corrcoef(pattern(got), shape)[0, 1])
            ok = [abs(level) <= 6, abs(score) <= 6, .5 <= kurt <= 2, corr >= .7]
            rows.append(dict(file=name, fault=fault, use="calibration" if name == "131" else "prediction", kind=kind, seed=seed,
                             change=" ".join(f"{k}={v}" for k, v in kw.items()), real_rms_g=round(real["rms"], 4), rms_g=round(got["rms"], 4),
                             level_error_db=round(level, 2), real_score_db=round(real["score"][part], 2), score_db=round(got["score"][part], 2),
                             score_error_db=round(score, 2), real_kurtosis=round(real["kurtosis"], 2), kurtosis=round(got["kurtosis"], 2),
                             pattern_correlation=round(corr, 3), criteria_met=sum(ok), real_suspects="+".join(real["suspects"]),
                             suspects="+".join(got["suspects"])))
    with open(out/"cwru-comparison.csv", "w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    result = dict(calibration=dict(frequency_hz=round(p[0], 1), damping=round(p[1], 4), gain=p[2], simple_amplitude_g=amp))
    for kind in ("model", "simple"):
        main_runs = [r for r in rows if r["kind"] == kind and not r["change"] and r["use"] == "prediction"]
        per = {}
        for r in main_runs:
            per.setdefault(r["file"], []).append(r)
        met = {k: float(np.median([r["criteria_met"] for r in v])) for k, v in per.items()}
        result[kind] = dict(criteria_met=met, files_with_3_of_4=sum(v >= 3 for v in met.values()),
                            mean_abs_level_error_db=round(float(np.mean([abs(r["level_error_db"]) for r in main_runs])), 2))
    result["model_kept"] = result["model"]["files_with_3_of_4"] >= 4 and result["model"]["mean_abs_level_error_db"] < result["simple"]["mean_abs_level_error_db"]
    (out/"cwru-comparison.json").write_text(json.dumps(result, indent=1)+"\n", encoding="utf-8", newline="\n")
    print(json.dumps(result, indent=1))
    for r in rows:
        if r["seed"] == 1 and not r["change"]:
            print({k: r[k] for k in ("file", "kind", "level_error_db", "real_score_db", "score_error_db", "real_kurtosis", "kurtosis", "pattern_correlation", "criteria_met", "real_suspects", "suspects")})


if __name__ == "__main__":
    main(*sys.argv[1:4])
