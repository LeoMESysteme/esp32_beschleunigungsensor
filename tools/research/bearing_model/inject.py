"""Part A: artificial damage in real healthy recordings. See PROTOCOL.md.

Run: python -I inject.py DATASETS OUT.csv [--shape simple|model --exe model.exe] [--jobs 4]
"""
import argparse
import concurrent.futures as cf
import csv
import os
from pathlib import Path
import subprocess
import sys
import tempfile

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"order_analysis"))

import numpy as np                          # noqa: E402
from scipy import signal                    # noqa: E402
import real_data as rd                      # noqa: E402
from analysis import FS, analyse, orders    # noqa: E402

KEYS = ("BPFO", "BPFI", "BSF", "FTF")
FAULTS = {"outer": "BPFO", "inner": "BPFI", "ball": "BSF"}
LEVELS = (-24, -20, -16, -12, -8, -4, 0, 4)
BAND = signal.butter(4, (2000, 4000), "bandpass", fs=FS, output="sos")


def in_band(x):
    return signal.sosfiltfilt(BAND, x)


def ringing(onsets, strength, n, f=3000., tau=.0007):
    """Impacts at the given times, sampled at eight times the rate as signals.impacts does."""
    over, fs = 8, FS*8
    y = np.zeros(n*over)
    at = onsets[:, None]*fs
    i = np.ceil(at - 1e-9).astype(int) + np.arange(70*over)
    delay = (i - at)/fs
    r = strength[:, None]*np.exp(-delay/tau)*np.cos(2*np.pi*f*delay)
    ok = (i >= 0) & (i < len(y))
    np.add.at(y, i[ok], r[ok])
    return signal.resample_poly(y, 1, over)


def damage(fault, pulses, geometry, n, seed):
    """The simple impact train at the shaft angle given by one pulse per revolution."""
    o = orders(geometry)
    rate = {"outer": o["BPFO"], "inner": o["BPFI"], "ball": 2*o["BSF"]}[fault]
    rev = np.arange(len(pulses))
    # Extend the angle to the edges of the record at the first and last speed.
    first, last = pulses[1]-pulses[0], pulses[-1]-pulses[-2]
    lead, tail = int(pulses[0]/first)+2, int((n/FS-pulses[-1])/last)+2
    t = np.r_[pulses[0]-first*np.arange(lead, 0, -1), pulses, pulses[-1]+last*np.arange(1, tail+1)]
    turns = np.r_[-np.arange(lead, 0, -1), rev, rev[-1]+np.arange(1, tail+1)].astype(float)
    count = int((turns[-1]-turns[0])*rate)
    rng = np.random.default_rng([seed, 1])
    at = turns[0] + np.r_[0, np.cumsum((1+rng.normal(0, .005, count-1))/rate)]
    at = at[at <= turns[-1]]
    s = np.ones(len(at))
    if fault == "ball":
        s = np.resize((1., .5), len(at))
    zone = {"outer": None, "inner": 1., "ball": o["FTF"]}[fault]
    if zone:
        edge = np.cos(np.radians(60))
        s = s*np.clip((np.cos(2*np.pi*zone*at)-edge)/(1-edge), 0, None)
    return ringing(np.interp(at, turns, t), s, n)


def model(exe, fault, rpm, geometry, seconds, seed, width=.533, depth=.28, pos=0, load=200, clearance=10, slip=.005):
    """Vertical housing acceleration of the physical model in g at 50 kHz."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)/"a.f64"
        subprocess.run([exe, str(out), *map(str, (rpm, seconds, geometry["balls"], geometry["ball_mm"], geometry["pitch_mm"],
                        fault, width, depth, pos, load, clearance, slip, seed))], check=True)
        return np.fromfile(out)/9.80665


def resonator(x, fs, f, zeta):
    """Displacement-free structural mode: unit gain far below f, amplified at f."""
    w = 2*np.pi*f
    b, a = signal.bilinear([w*w], [1, 2*zeta*w, w*w], fs)
    return signal.lfilter(b, a, x)


def scores(x, pulses, geometry, whole="keep"):
    r = analyse(x, pulses, 1, geometry=geometry, whole_orders=whole)
    if r["quality"]["state"] == "invalid":
        return None
    return {k: (r["components"][k]["score_db"], bool(r["components"][k]["suspect"])) for k in KEYS}


def hosts(folder):
    folder = Path(folder)
    yield folder/"cwru"/"98.mat"
    yield from sorted((folder/"ottawa-v2").glob("H-*.mat"))
    yield from sorted((folder/"uored-v5").glob("H_*.mat"))
    yield from sorted((folder/"paderborn"/"extracted"/"K001").glob("N*.mat"))


def load(path):
    kind = path.parent.name
    rec = {"cwru": rd.load_cwru, "ottawa-v2": rd.load_ottawa, "uored-v5": rd.load_uored}.get(kind, rd.load_paderborn)(path)
    x = rd.to_node_rate(rec["x"], rec["fs"])
    method = "measured" if rec["dataset"] == "Paderborn" else "encoder" if "edges" in rec else "nominal"
    return rec, x, rd.pulses_for(method, rec, x)


def one(args):
    path, shape, exe, seed = args
    rec, x, pulses = load(path)
    base = dict(dataset=rec["dataset"], host=path.stem, condition=rec["condition"], measurement=rec["measurement"], shape=shape)
    rows, g = [], rec["geometry"]

    def add(y, fault, level):
        for rule in ("keep", "remove"):
            s = scores(y, pulses, g, rule)
            row = dict(base, fault=fault, level_db=level, rule=rule, state="ok" if s else "invalid")
            if s:
                row.update({f"{k}_db": round(s[k][0], 3) for k in KEYS}, suspects="+".join(k for k in KEYS if s[k][1]))
            rows.append(row)

    add(x, "", "")
    if rec["dataset"] == "Paderborn" and rec["measurement"] <= 10:
        return rows
    if shape == "model" and "edges" in rec:
        return rows
    level = in_band(x).std()
    for i, fault in enumerate(FAULTS):
        if shape == "simple":
            d = damage(fault, pulses, g, len(x), seed*10+i)
        else:
            d = model(exe, fault, rec["rpm"], g, len(x)/FS+.1, seed*10+i)
            d = signal.resample_poly(resonator(d-d.mean(), 50000, 3000, .076), 1, 5)[:len(x)]
        d = d*level/in_band(d).std()
        for db in LEVELS:
            add(x + d*10**(db/20), fault, db)
    return rows


def main():
    a = argparse.ArgumentParser()
    a.add_argument("datasets")
    a.add_argument("out")
    a.add_argument("--shape", choices=("simple", "model"), default="simple")
    a.add_argument("--exe")
    a.add_argument("--jobs", type=int, default=4)
    a = a.parse_args()
    jobs = [(p, a.shape, a.exe, i) for i, p in enumerate(hosts(a.datasets))]
    with cf.ProcessPoolExecutor(a.jobs) as pool:
        rows = [r for part in pool.map(one, jobs) for r in part]
    fields = ["dataset", "host", "condition", "measurement", "shape", "fault", "level_db", "rule", "state", *(f"{k}_db" for k in KEYS), "suspects"]
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "rows from", len(jobs), "records")


if __name__ == "__main__":
    main()
