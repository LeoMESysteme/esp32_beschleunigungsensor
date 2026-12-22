#!/usr/bin/env python3
"""Evaluate a folder written by run_series.py against the manifests and the model.

    python evaluate_series.py <series> --files <folder with simulated/ cwru/ ottawa/ uored/ paderborn-non-commercial/>

Writes into <series>: windows.csv (every cycle window of the simulated files, measured and in the model),
records.csv (every replayed real record), events.csv (events of the node), runs.csv (one line per recording),
response*.csv (as in make_signals.py, and with the clock drift removed) and summary.json with the pass criteria of the guide, section 7.
The model is the node of test_make_signals.py with 125 ug/sqrt(Hz) of noise and a flat shaker.
"""

import argparse
import csv
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_signals as ms                                   # noqa: E402
import replay_real as rr                                    # noqa: E402
from test_make_signals import node                          # noqa: E402
from inputs import load                                     # noqa: E402
from scripts import window_stats                            # noqa: E402

REAL = {"cwru": "cwru", "ottawa": "ottawa", "uored": "uored", "paderborn": "paderborn-non-commercial"}
PARTS = ("BPFO", "BPFI", "BSF", "FTF")


def original(path):
    from scipy.io import wavfile
    return wavfile.read(path)[1][:, 0]/32767


def tracked_response(x, drive, entry, step=0.25, length=1.0):
    """estimate_response with the drift between sensor clock and sound card taken out.

    Two chirps give one scale for 30 s, but the oscillator of the sensor wanders by some 10 us in between,
    a sizeable part of a period at 3 kHz. The delay is followed with 1 s correlations every 0.25 s.
    """
    from scipy import signal
    fs = ms.FS
    scale, shift = ms.locate(x, entry)
    fine = signal.resample_poly(x - np.mean(x), 8, 1)
    u = signal.resample_poly(drive, 5, 24)
    grid = np.arange(len(fine))/(8*fs)
    at = np.arange(entry["body_s"][0], entry["body_s"][1] - length, step)
    n = np.arange(round(length*fs))
    delays = []
    for t in at:
        k = round(t*fs)
        y = np.interp(scale*(k + n)/fs + shift, grid, fine)
        c = signal.fftconvolve(y, u[k:k + len(n)][::-1])[len(n) - 1 - 20:len(n) + 20]
        c = abs(signal.hilbert(signal.resample_poly(c, 16, 1)))
        delays.append((np.argmax(c)/16 - 20)/fs)
    delays = signal.savgol_filter(delays, 9, 2)
    t = np.arange(round(entry["body_s"][0]*fs), round(entry["body_s"][1]*fs))/fs
    y = np.interp(scale*t + shift + np.interp(t, at + length/2, delays), grid, fine)
    v = u[round(t[0]*fs):][:len(y)]
    f, pxx = signal.welch(v, fs, nperseg=2048)
    pyy = signal.welch(y, fs, nperseg=2048)[1]
    pxy = signal.csd(v, y, fs, nperseg=2048)[1]
    keep = (f >= ms.CORRECT_HZ[0]) & (f <= ms.CORRECT_HZ[1])
    h = (pxy/pxx)[keep]
    return (f[keep], abs(h), np.angle(h), abs(pxy[keep])**2/(pxx*pyy)[keep]), float(np.ptp(delays)*1e6)


def one(job):
    path, files = Path(job[0]), Path(job[1])
    entry = json.loads(path.with_suffix(".json").read_text("utf-8"))
    name = path.stem[3:].removesuffix("-leise")
    out = dict(recording=path.name, name=name, entry=entry, windows=[], records=[], events=[], response=None,
               problem=None)
    try:
        counts, session = window_stats.read_recording(path)
        z_g = counts[:, 2]*window_stats.session_scale(session)/9.80665
        out["z_max_g"] = float(abs(z_g).max())
        rate = window_stats.OUTPUT_RATE_HZ if hasattr(window_stats, "OUTPUT_RATE_HZ") else ms.FS
        x = load(path, axis=2)
        manifest = {e["name"]: e for e in json.loads((files/"simulated"/"signals.json").read_text("utf-8"))["files"]}
        shift, scale = 0.0, 1.0
        if name in manifest and name != "calibration-160hz":
            e = manifest[name]
            scale, shift = ms.locate(x, e)
            drive = original(files/"simulated"/f"{name}.wav")*e["full_scale_g"]
            if name == "response-noise":
                tracked, out["drift_us"] = tracked_response(x, drive, e)
                out["tracked"] = [v.tolist() for v in tracked]
                out["response"] = [v.tolist() for v in ms.estimate_response(x, drive, e)]
            elif e["pulses_s"]:
                model = ms.evaluate(node(drive, noise=125e-6), e)
                for got, want in zip(ms.evaluate(x, e), model):
                    k = got["cycle_number"]
                    row = dict(recording=path.name, name=name, window=k, state=got["quality"]["state"],
                               from_s=round(e["body_s"][0] + (k - 1)*ms.WINDOW, 2),
                               suspects="+".join(ms.suspects(got)), model_suspects="+".join(ms.suspects(want)),
                               expect="+".join(e.get("truth", {}).get("expect", [])))
                    for p in PARTS:
                        for tag, r in (("", got), ("model_", want)):
                            v = r["components"][p]["score_db"]
                            row[f"{tag}{p}_db"] = None if v is None else round(v, 2)
                    out["windows"].append(row)
        elif name in REAL:
            lists = json.loads((files/REAL[name]/"replay.json").read_text("utf-8"))["playlists"]
            playlist = next(p for p in lists if p["name"] == name)
            for r in rr.compare(x, playlist):
                row = dict(recording=path.name, set=name, name=r["name"], fault=r["fault"],
                           original="+".join(r["reference"]["suspects"]), got=None)
                if r["got"]:
                    worst = max(r["delta_db"].items(), key=lambda v: abs(v[1]))
                    row.update(got="+".join(r["got"]["suspects"]), state=r["got"]["state"], same=r["same"],
                               borderline=r["border"], largest_change_db=round(worst[1], 2), part=worst[0])
                    for p in PARTS:
                        row[f"original_{p}_db"] = r["reference"]["score_db"].get(p)
                        row[f"{p}_db"] = r["got"]["score_db"].get(p)
                else:
                    row["problem"] = r["problem"]
                out["records"].append(row)
        out.update(clock_scale=scale, shift_s=shift)
        for start in (e for e in session.events if e["kind"] == 1):
            end = next((e for e in session.events if e["kind"] == 2 and e["id"] == start["id"]), None)
            out["events"].append(dict(
                recording=path.name, name=name, id=start["id"], axis="XYZ"[start["axis"]],
                feature=("rms", "peak", "kurtosis")[start["feature"]], drop=bool(start["flags"] & 64),
                recording_s=round(start["index"]/rate, 2), file_s=round((start["index"]/rate - shift)/scale, 2),
                end_recording_s=round(end["index"]/rate, 2) if end else None,
                value=round(start["value"], 4), threshold=round(start["threshold"], 4)))
    except Exception as problem:                            # noqa: BLE001, reported per file
        out["problem"] = f"{type(problem).__name__}: {problem}"
    return out


def table(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, keys, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("series", type=Path)
    p.add_argument("--files", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=5)
    a = p.parse_args()
    paths = sorted(a.series.glob("*.xyz"))
    with ProcessPoolExecutor(a.jobs) as pool:
        done = list(pool.map(one, [(str(q), str(a.files)) for q in paths]))
    windows, records = [w for d in done for w in d["windows"]], [r for d in done for r in d["records"]]
    table(a.series/"windows.csv", windows)
    table(a.series/"records.csv", records)
    table(a.series/"events.csv", [e for d in done for e in d["events"]])
    runs = []
    for d in done:
        e, v = d["entry"], d["entry"].get("verify", {})
        runs.append(dict(recording=d["recording"], name=d["name"], started=e.get("recording_started"),
                         playback=e.get("playback_started"), abort=e["abort"], problem=d["problem"],
                         duration_s=v.get("duration_s"), z_max_g=round(d.get("z_max_g", 0), 3),
                         clock_scale=round(d.get("clock_scale", 1), 6), events=len(d["events"]),
                         **{f"{k}_{axis}": val for k, vals in e.get("levels", {}).items() if k.startswith("rms")
                            for axis, val in zip("xyz", vals)},
                         gain=e.get("gain"), output_db=e["audio"]["level_db"], wav_sha256=e.get("wav_sha256"),
                         recording_sha256=e["recording_sha256"]))
    table(a.series/"runs.csv", runs)
    answers = [d for d in done if d["response"]]
    band, followed = {}, {}
    for kind, target, stem in (("response", band, "response"), ("tracked", followed, "response-tracked")):
        for d in answers:
            table(a.series/f"{stem}-{d['recording'][:2]}.csv",
                  [dict(zip(("hz", "magnitude", "phase_rad", "coherence"), r)) for r in zip(*d[kind])])
        if answers:
            r = np.array([d[kind] for d in answers])
            f, h, c = r[0, 0], r[:, 1].mean(axis=0), r[:, 3].min(axis=0)
            table(a.series/f"{stem}-mean.csv", [dict(hz=x, magnitude=y, lowest_coherence=z) for x, y, z in zip(f, h, c)])
            k = (f >= 2000) & (f <= 4000)
            db = 20*np.log10(h[k])
            target.update(min_db=round(db.min(), 2), max_db=round(db.max(), 2), lowest_coherence=round(c[k].min(), 3))
    if answers:
        followed["drift_us"] = [round(d["drift_us"]) for d in answers]

    def of(*names):
        return [w for w in windows if w["name"] in names]

    healthy = of("healthy-1", "healthy-2", "healthy-3", "unbalance-0.30g", "wheel-flat-0.25g")
    faults = [w for w in windows if w["name"] in {f"{s}-{v}g" for s in ("outer", "inner") for v in ("0.05", "0.10", "0.25")}]
    grow = of("growth-outer")
    gap = [abs(w[f"{w['expect']}_db"] - w[f"model_{w['expect']}_db"]) for w in faults if w["expect"] in PARTS]
    changes = [abs(r["largest_change_db"]) for r in records if r["got"] is not None]
    quiet = [r["rms_mg_2000_4000_z"] for r in runs if r["name"] == "quiet"]
    checks = {
        "recordings": dict(passed=all(not r["abort"] and not r["problem"] and r["z_max_g"] <= 3.5 for r in runs),
                           value=f"{len(runs)} recordings, highest Z {max(r['z_max_g'] for r in runs)} g"),
        "response_2_4_khz": dict(passed=bool(band and band["min_db"] >= -3 and band["max_db"] <= 3
                                             and band["lowest_coherence"] >= 0.9), value=band),
        "silent_shaker": dict(passed=bool(quiet) and max(quiet) <= 10, value=quiet),
        "healthy_unbalance_flat": dict(passed=bool(healthy) and not any(w["suspects"] for w in healthy),
                                       value=f"{sum(bool(w['suspects']) for w in healthy)} of {len(healthy)} windows with a suspect"),
        "outer_inner_from_0.05g": dict(passed=bool(faults) and all(w["suspects"] == w["expect"] for w in faults),
                                       value=f"{sum(w['suspects'] == w['expect'] for w in faults)} of {len(faults)} windows right"),
        "score_against_model": dict(passed=bool(gap) and max(gap) <= 6,
                                    value=dict(largest_db=round(max(gap, default=0), 2), median_db=round(float(np.median(gap or [0])), 2))),
        "growth_outer": dict(passed=bool(grow) and not any(w["suspects"] for w in grow[:3])
                             and all(w["suspects"] == "BPFO" for w in grow[-4:]),
                             value=[w["suspects"] or "-" for w in grow]),
        "real_recordings": dict(passed=bool(records) and all(r["got"] is not None and (r["same"] or r["borderline"]) for r in records)
                                and float(np.median(changes)) <= rr.MEDIAN_DB,
                                value=dict(records=len(records), same=sum(bool(r.get("same")) for r in records),
                                           borderline=sum(bool(r.get("borderline")) for r in records),
                                           median_db=round(float(np.median(changes or [0])), 2))),
    }
    for key, present in dict(response_2_4_khz=band, silent_shaker=quiet, healthy_unbalance_flat=healthy,
                             outer_inner_from_0_05g=faults, score_against_model=gap, growth_outer=grow,
                             real_recordings=records).items():
        if not present:
            checks[key.replace("0_05g", "0.05g")] = dict(passed=None, value="not measured")
    summary = dict(checks=checks, response_with_clock_drift_removed=followed, script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                   problems={d["recording"]: d["problem"] for d in done if d["problem"]})
    (a.series/"summary.json").write_text(json.dumps(summary, indent=1, default=float), "utf-8", newline="\n")
    print(json.dumps(summary, indent=1, default=float))


if __name__ == "__main__":
    main()
