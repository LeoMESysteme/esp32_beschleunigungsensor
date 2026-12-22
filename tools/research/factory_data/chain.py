"""Loaders and the per-record measurement of the factory bearing study.

The diagnosis is the unchanged analysis.analyse(). Only its bearing orders
come from a table instead of a geometry, because the data sets give orders.
See PROTOCOL.md for every choice. The data stay outside Git; run with -I.
"""
from contextlib import contextmanager
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/"order_analysis"),
                str(HERE.parent/"detection_improvements")]      # -I leaves them off

import numpy as np                      # noqa: E402
from scipy import io, signal            # noqa: E402
import analysis                         # noqa: E402
import ext_checks                       # noqa: E402
import real_data as rd                  # noqa: E402
import relative_alarm as ra             # noqa: E402

KEYS = ("BPFO", "BPFI", "BSF", "FTF")
RACES = ("BPFO", "BPFI")
WINDOW = 10.65          # s, the node's cycle
LABEL_PART = {1: "BPFI", 2: "BSF", 3: "BPFO"}
MACHINE = {1: "1", 2: "2/9", 3: "3", 4: "4", 5: "5", 6: "6", 7: "7", 8: "8/11", 9: "2/9",
           10: "10", 11: "8/11"}

HUST = {"4": ("6204", 8, 3.093, 4.907, 4.181), "5": ("6205", 9, 3.588, 5.412, 4.733),
        "6": ("6206", 9, 3.620, 5.380, 4.915), "7": ("6207", 9, 3.575, 5.425, 4.658),
        "8": ("6208", 9, 3.600, 5.400, 4.800)}
HUST_PARTS = {"N": (), "I": ("BPFI",), "O": ("BPFO",), "B": ("BSF",), "IO": ("BPFI", "BPFO"),
              "IB": ("BPFI", "BSF"), "OB": ("BPFO", "BSF")}
UPM_STANDIN = dict(BPFO=5.645, BPFI=8.355, BSF=2.425, FTF=.403)     # SNR 22205EA
# Set from the two F4 race records (check_upm.py, protocol log): 15 rollers. Cage and
# spin order follow from them with the contact angle of the SNR data sheet, 12.67 deg.
_A = 1 - 2*6.143/(6.143+8.843)
UPM = dict(BPFO=6.143, BPFI=8.843, FTF=6.143/15,
           BSF=(1-_A*_A)*math.cos(math.radians(12.67))/(2*_A))
UPM_PARTS = {"EE": (), "OR": ("BPFO",), "IR": ("BPFI",), "RE": ("BSF",)}


@contextmanager
def fixed_orders(nominal):
    """analysis.analyse() with given orders. Nothing else of it changes."""
    keep = analysis.orders
    analysis.orders = lambda geometry: {k: round(float(nominal[k]), 6) for k in KEYS}
    try:
        yield
    finally:
        analysis.orders = keep


def analyse(x10, rpm, nominal, band=(2000, 4000), whole_orders="remove", pulses=None, ppr=1):
    p = rd.uniform(len(x10), rpm) if pulses is None else pulses
    with fixed_orders(nominal):
        return analysis.analyse(x10, p, ppr, geometry=dict(orders="table"), band=band,
                                whole_orders=whole_orders)


def spectrum(result):
    """(envelope, revolutions) of a valid result."""
    s = result["spectrum"]
    return np.asarray(s["envelope_g"]), math.floor(1/s["step"] + .5)


# ---------------------------------------------------------------- loaders
def shaft_ratio(multiples):
    """The bearing's shaft against the shaft of the speed signal. Inner and
    outer race orders of a bearing add up to its number of rolling elements."""
    n = round(multiples["BPFO"]/multiples["FTF"])
    r = (multiples["BPFO"] + multiples["BPFI"])/n
    return (r, n) if abs(r-1) > .03 else (1., n)


def load_sca(data, case, part):
    """Yield one dict per bearing position: rows of raw signals and tables."""
    m = io.loadmat(Path(data)/"sca"/str(case)/f"{part}.mat")
    fault = int(np.ravel(m["faultType"])[0])
    origin = str(np.ravel(m["faultOrigin"])[0]).lower()
    for side in ("DS", "FS", "Upper", "Lower", "upper", "lower"):
        if side not in m or m[side].dtype.names is None:
            continue
        s = m[side][0, 0]
        f = s["faultFrequencies"][0, 0]
        raw = {k: float(np.ravel(f[v])[0]) for k, v in
               dict(BPFO="BPFOMultiple", BPFI="BPFIMultiple", BSF="BPFMultiple",
                    FTF="FTFMultiple").items()}
        ratio, n = shaft_ratio(raw)
        rows = s["rawData"]
        rows = list(rows) if rows.dtype != object else [np.ravel(r).astype(float) for r in rows.ravel()]
        yield dict(case=case, part=part, side=side, machine=MACHINE[case],
                   bearing=str(np.ravel(s["assetName"])[0]), damaged=side.lower() == origin and part == "test"
                   and fault > 0, orders={k: v/ratio for k, v in raw.items()}, ratio=ratio, balls=n,
                   x=rows, fs=np.ravel(s["samplingRate"]).astype(float),
                   rpm=np.ravel(s["RPM"]).astype(float)*ratio, label=np.ravel(s["label"]).astype(int),
                   time=[str(t).strip() for t in np.ravel(s["time"])])


def load_hust(data):
    for path in sorted((Path(data)/"hust"/"HUST bearing dataset").glob("*.mat")):
        m = io.loadmat(path)
        name = path.stem
        kind, code, load = name[:-3], name[-3], {"0": 0, "2": 200, "4": 400}[name[-1]]
        bearing, n, bpfo, bpfi, twice = HUST[code]
        yield dict(id=name, bearing=bearing, kind=kind, load=load, parts=HUST_PARTS[kind],
                   orders=dict(BPFO=bpfo, BPFI=bpfi, BSF=twice/2, FTF=bpfo/n),
                   x=np.ravel(m["data"]).astype(float), fs=51200, rpm=60*float(np.ravel(m["fs"])[0]))


def load_upm(data):
    for path in sorted((Path(data)/"upm").glob("*.mat")):
        m = io.loadmat(path)
        _, rpm, _, kind, level, repeat = path.stem.split("_")
        yield dict(id=path.stem, kind=kind, level=level, repeat=repeat, parts=UPM_PARTS[kind],
                   orders=dict(UPM), x=np.ravel(m["Rod_1"]).astype(float), fs=int(np.ravel(m["Fs"])[0]),
                   rpm=float(rpm))


# ---------------------------------------------------------------- one record
def measure(x, fs, rpm, nominal, band=(2000, 4000)):
    """Everything the rules need from one record, as a flat dict."""
    fs = int(round(fs))
    pulses = np.arange(0, len(x)/fs, 60/rpm)
    row = dict(rpm=round(rpm, 2), seconds=round(len(x)/fs, 3), usable="; ".join(
        ext_checks.usable_cycle(x, fs, pulses)))
    y = rd.to_node_rate(np.asarray(x, float), fs)
    sos = signal.butter(4, list(band), btype="bandpass", fs=analysis.FS, output="sos")
    row.update(rms=float(y.std()), rms_band=float(signal.sosfiltfilt(sos, y).std()))
    for mode in ("keep", "remove"):
        r = analyse(y, rpm, nominal, band, mode)
        if not r["spectrum"]:
            row.update(state="invalid", reason=r["quality"]["reason"])
            return row
        env, rev = spectrum(r)
        c = ra.components(env, rev, nominal)
        row.update(state="ok", reason="", revolutions=rev)
        for k in KEYS:
            row[f"{mode}_db_{k}"] = c[k]["score_db"]
            row[f"{mode}_suspect_{k}"] = int(c[k]["suspect"])
            row[f"{mode}_line_{k}"] = c[k]["line_db"]
            row[f"{mode}_at_{k}"] = round(c[k]["at"], 4)
            row[f"{mode}_owner_{k}"] = c[k]["owner"] or ""
    return row
