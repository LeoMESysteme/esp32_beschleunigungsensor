"""Bearing diagnosis on public recordings of real damaged bearings.

Feeds records of the CWRU Bearing Data Center and of the Paderborn KAt data
set through analysis.analyse(), the chain of the synthetic study: 10 kHz,
envelope band, angle resampling, envelope order spectrum, package R rules.
docs/research/real-bearing-data.md explains the method and the results.

The data stay outside Git. Pass the folders as arguments and run with -I,
because the files are untrusted:

    python -I real_data.py --cwru <folder with 98.mat ...>
                           --paderborn <folder with K001/ KA04/ KI18/>

Paderborn results are under CC BY-NC 4.0 (non-commercial): they are written
to separate files whose names start with paderborn_.
"""
from collections import Counter, defaultdict
from fractions import Fraction
import argparse
import csv
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # -I leaves the script folder off sys.path

import numpy as np                                    # noqa: E402
from scipy import io, signal                          # noqa: E402
from analysis import (FS, SHAFT, analyse, contrast, geometry_warnings,  # noqa: E402
                      indicators, line, orders)
import tacholess                                      # noqa: E402

KEYS = ("BPFO", "BPFI", "BSF", "FTF")
FIXED = (2000, 4000)
TRIM = .05      # seconds cut at both ends after resampling (filter transients)

# SKF 6205-2RS JEM, drive end: 9 balls, 0.3126 in (7.94 mm), pitch 1.537 in
# (39.04 mm). Gives the orders of the CWRU page: 3.585, 5.415, 2.357, 0.398.
CWRU_6205 = dict(balls=9, ball_mm=7.94, pitch_mm=39.04, angle_deg=0)
# FAG 6203 from the KAt bearing profiles (KA04.pdf, KI18.pdf, K001.pdf):
# 8 balls of 6.75 mm on a pitch circle of 28.55 mm, nominal pressure angle 0.
KAT_6203 = dict(balls=8, ball_mm=6.75, pitch_mm=28.55, angle_deg=0)

# File number: sample rate, nominal rpm of the CWRU index (used when the file
# has no RPM variable), fault, expected component.
CWRU = {
    "98":   (48000, 1772, "normal", None),
    "106":  (12000, 1772, "inner race 0.007 in", "BPFI"),
    "210":  (12000, 1772, "inner race 0.021 in", "BPFI"),
    "131":  (12000, 1772, "outer race 0.007 in at 6 o'clock", "BPFO"),
    "235":  (12000, 1772, "outer race 0.021 in at 6 o'clock", "BPFO"),
    "145":  (12000, 1772, "outer race 0.007 in at 3 o'clock", "BPFO"),
    "223":  (12000, 1772, "ball 0.021 in", "BSF"),
    "3007": (12000, 1750, "ball 0.028 in", "BSF"),
}
KAT = {"K001": ("healthy", None), "KA04": ("outer ring, pitting", "BPFO"),
       "KI18": ("inner ring, pitting", "BPFI")}
# Ottawa v2 (Huang and Baddour 2018): ER16K, 9 balls of 5/16 in (7.94 mm) on a
# pitch circle of 1.516 in (38.52 mm). Gives the data paper's BPFO 3.57 and
# BPFI 5.43 times the shaft frequency.
ER16K = dict(balls=9, ball_mm=7.94, pitch_mm=38.52, angle_deg=0)
OTTAWA = {"H": ("healthy", None), "I": ("inner race", "BPFI"), "O": ("outer race", "BPFO"),
          "B": ("ball", "BSF"), "C": ("inner, outer and ball", "BPFO BPFI BSF")}
PROFILES = {"A": "rising", "B": "falling", "C": "rising, then falling", "D": "falling, then rising"}
ENCODER = 1024      # cycles per revolution
# UORED-VAFCLS v5 (Sehri and Dumond 2023). The bearing type is not in the
# files; the KAt 6203 dimensions are assumed, see real-bearing-data.md.
UORED = {"H": ("healthy", None), "I": ("inner race", "BPFI"), "O": ("outer race", "BPFO"),
         "B": ("ball", "BSF"), "C": ("cage", "FTF")}
UORED_6203 = KAT_6203

# Envelope bands for the scan: 1, 2 and 3 kHz wide, inside the 5 kHz of the
# node's 10 kHz chain.
GRID = sorted({(lo, min(lo+w, 4900)) for w in (1000, 2000, 3000)
               for lo in range(500, 5000-w+1, 500)} | {(3900, 4900), (2900, 4900), (1900, 4900)})


# ---------------------------------------------------------------- loading
def mat_version(path):
    """'5' for a MATLAB 5 file that scipy reads, '7.3' for HDF5, else ''."""
    head = Path(path).read_bytes()[:128]
    if head.startswith(b"MATLAB 7.3"):
        return "7.3"
    if head.startswith(b"MATLAB 5.0") and head[126:128] in (b"IM", b"MI"):
        return "5"
    return ""


def _checked(path):
    version = mat_version(path)
    if version != "5":
        raise ValueError(f"{Path(path).name}: MAT version {version or 'unknown'}, skipped")
    return io.loadmat(path)


def load_cwru(path):
    """Drive end axis of one CWRU file: dict(x, fs, rpm, ...)."""
    name = Path(path).stem
    if name not in CWRU:
        raise ValueError(f"{name}: not in the CWRU table")
    fs, nominal, fault, expected = CWRU[name]
    m = _checked(path)
    de = [k for k in m if k.endswith("_DE_time")]
    rpm_keys = [k for k in m if k.endswith("RPM")]
    if len(de) != 1:
        raise ValueError(f"{name}: expected one drive end channel, found {de}")
    rpm = float(np.ravel(m[rpm_keys[0]])[0]) if rpm_keys else float(nominal)
    return dict(dataset="CWRU", bearing=name, condition=f"{rpm:.0f} rpm", measurement=1,
                fault=fault, expected=expected, x=np.ravel(m[de[0]]).astype(float), fs=fs,
                rpm=rpm, rpm_source="file" if rpm_keys else "index", channel=de[0],
                speed=None, geometry=CWRU_6205)


NAME = re.compile(r"^(N\d\d)_(M\d\d)_(F\d\d)_(K[AI]?\d\d\d?)_(\d+)$")


def load_paderborn(path):
    """vibration_1 and the measured speed of one KAt file."""
    stem = Path(path).stem
    match = NAME.match(stem)
    if not match or match[4] not in KAT:
        raise ValueError(f"{stem}: unexpected file name")
    m = _checked(path)
    record = m[stem][0, 0]
    channels = {str(np.ravel(e["Name"])[0]): np.ravel(e["Data"]).astype(float)
                for e in record["Y"][0]}
    x, speed = channels["vibration_1"], channels["speed"]
    if not (240_000 <= len(x) <= 280_000 and 15_000 <= len(speed) <= 17_000):
        raise ValueError(f"{stem}: unexpected channel length {len(x)}, {len(speed)}")
    fault, expected = KAT[match[4]]
    return dict(dataset="Paderborn", bearing=match[4], condition="_".join(match.group(1, 2, 3)),
                measurement=int(match[5]), fault=fault, expected=expected, x=x, fs=64000,
                rpm=float(match[1][1:])*100, rpm_source="name", channel="vibration_1",
                speed=speed, geometry=KAT_6203)


def load_ottawa(path):
    """Channel_1 vibration and the encoder pulse train (Channel_2) at 200 kHz."""
    stem = Path(path).stem
    match = re.match(r"^([HIOBC])-([ABCD])-([123])$", stem)
    if not match:
        raise ValueError(f"{stem}: unexpected file name")
    m = _checked(path)
    x, e = np.ravel(m["Channel_1"]).astype(float), np.ravel(m["Channel_2"]).astype(float)
    fs = 200_000
    # Rising edges through the middle of the TTL levels, interpolated in time.
    level = (np.percentile(e, 5) + np.percentile(e, 95))/2
    hi = e > level
    i = np.flatnonzero(hi[1:] & ~hi[:-1])
    edges = (i + (level - e[i])/(e[i+1] - e[i]))/fs
    fault, expected = OTTAWA[match[1]]
    turns = (len(edges)-1)/ENCODER
    rpm = 60*turns/(edges[-1]-edges[0])
    return dict(dataset="Ottawa", bearing=match[1], condition=f"profile {match[2]}",
                measurement=int(match[3]), fault=fault, expected=expected, x=x, fs=fs,
                rpm=rpm, rpm_source="encoder mean", channel="Channel_1", speed=None,
                edges=edges, geometry=ER16K)


def load_uored(path):
    """Accelerometer (column 0) at 42 kHz and the RPM value of column 2."""
    stem = Path(path).stem
    match = re.match(r"^([HIOBC])_(\d+)_([012])$", stem)
    if not match:
        raise ValueError(f"{stem}: unexpected file name")
    m = _checked(path)
    a = np.asarray(m[stem], float)
    if a.ndim != 2 or a.shape[1] != 5 or not 400_000 <= len(a) <= 440_000:
        raise ValueError(f"{stem}: unexpected shape {a.shape}")
    rpm = a[:, 2].max()
    if not 1000 < rpm < 2500 or np.count_nonzero(a[:, 2]) != 1:
        raise ValueError(f"{stem}: no single RPM value in column 2")
    fault, expected = UORED[match[1]]
    if match[3] == "0":
        fault, expected = f"healthy (bearing {match[2]} before its fault)", None
    stage = {"0": "healthy", "1": "developing", "2": "faulty"}[match[3]]
    return dict(dataset="UORED", bearing=f"{match[1]}_{match[2]}", condition=stage,
                measurement=int(match[3]), fault=fault, expected=expected, x=a[:, 0],
                fs=42_000, rpm=float(rpm), rpm_source="column 2", channel="column 0",
                speed=None, geometry=UORED_6203)


def to_node_rate(x, fs):
    """Resample to 10 kHz as inputs.load() does, and cut the edges."""
    ratio = Fraction(FS, fs)
    y = signal.resample_poly(x - np.mean(x), ratio.numerator, ratio.denominator,
                             window=("kaiser", 8.0), padtype="edge")
    cut = round(TRIM*FS)
    return y[cut:-cut]


# ---------------------------------------------------------------- speed
def uniform(n, rpm):
    """One pseudo pulse per revolution at a constant speed."""
    return np.arange(0, n/FS, 60/rpm)


def measured(rec, n):
    """Pulses from the measured speed (4 kHz) of a KAt record."""
    speed = rec["speed"]
    t = np.arange(len(speed))/4000 - TRIM
    turns = np.r_[0, np.cumsum(speed[:-1]/60/4000)]
    whole = np.arange(math.ceil(np.interp(0, t, turns)), math.floor(np.interp(n/FS, t, turns))+1)
    return np.interp(whole, turns, t)


def encoder(rec, n, ppr):
    """Every (1024/ppr)th encoder edge, on the time base after the trim."""
    t = rec["edges"][::ENCODER//ppr] - TRIM
    return t[(t >= 0) & (t <= n/FS)]


def encoder_range(rec):
    """Lowest and highest speed in rpm over 0.25 s steps of the encoder."""
    t = rec["edges"]
    turns = np.arange(len(t))/ENCODER
    grid = np.arange(t[0], t[-1], .25)
    speed = 60*np.diff(np.interp(grid, t, turns))/.25
    return float(speed.min()), float(speed.max())


def pulses_for(method, rec, x):
    rpm = rec["rpm"]
    if method == "nominal":
        return uniform(len(x), rpm)
    if method == "measured":
        return measured(rec, len(x))
    if method.startswith("encoder"):
        return encoder(rec, len(x), int(method[7:] or 1))
    if method == "refined":     # nominal speed corrected from the shaft line, +-5 %
        return tacholess.constant(x, (.95*rpm, 1.05*rpm))
    span = (.68*rpm, 1.35*rpm)
    if "edges" in rec:      # varying speed: the configured range is the encoder's
        low, high = encoder_range(rec)
        span = (.95*low, 1.05*high)
    if method == "tacholess":
        return tacholess.tracked(x, span)
    if method == "tacholess_constant":
        return tacholess.constant(x, span)
    raise ValueError(method)


# ---------------------------------------------------------------- bands
def envelope_kurtosis(x, band, fs=FS):
    """Kurtosis of the complex envelope in a band, as in a kurtogram: 0 for
    Gaussian noise, large for a train of impacts."""
    sos = signal.butter(4, list(band), btype="bandpass", fs=fs, output="sos")
    c = signal.hilbert(signal.sosfiltfilt(sos, x))
    cut = round(.05*fs)
    e = np.abs(c[cut:-cut])**2
    return float(np.mean(e**2)/np.mean(e)**2 - 2)


def kurtosis_band(x, bands=GRID, fs=FS):
    """Band with the most impulsive envelope. Needs no label."""
    k = [envelope_kurtosis(x, b, fs) for b in bands]
    return bands[int(np.argmax(k))], max(k)


def native_grid(fs):
    """Bands for a kurtogram at the original rate, up to 0.45 fs or 30 kHz."""
    top = min(.45*fs, 30000)
    out = []
    for w in (1000, 2000, 4000):
        lo = 500
        while lo + w <= top:
            out.append((lo, lo+w))
            lo += w//2
    return out


def shifted(x, fs, band, to=2000):
    """Move a band of the original signal to start at `to` Hz and return it
    at 10 kHz. A frequency shift keeps the envelope, so the unchanged chain
    sees the envelope of a band the node's sensor cannot measure."""
    width = band[1]-band[0]
    if to + width >= FS/2:
        raise ValueError("Band too wide for the 10 kHz chain")
    sos = signal.butter(4, list(band), btype="bandpass", fs=fs, output="sos")
    c = signal.hilbert(signal.sosfiltfilt(sos, x))
    t = np.arange(len(x))/fs
    y = np.real(c*np.exp(-2j*np.pi*(band[0]-to)*t))
    return to_node_rate(y, fs), (to, to+width)


# ---------------------------------------------------------------- notch rule
def notch_keys(geometry):
    """Components with a `whole` warning, and 2x for the rolling element."""
    return {w["component"] for w in geometry_warnings(geometry) if w["kind"] == "whole"}


def _masked(envelope, axis, rev, order):
    """The envelope without the bins within the rule window of a whole order
    inside the line search of `order`. The floor bins lie outside and keep
    their values."""
    half = max(.025*order, .65/rev)
    whole = np.round(axis)
    hit = (abs(axis-order) <= half) & (whole >= 1) & (abs(axis-whole) <= 2/rev)
    out = envelope.copy()
    out[hit] = 0
    return out


def indicators_notched(envelope, rev, nominal, notch, repaired=0, owners_out=None):
    """PROTOTYPE, not part of contract.md: analysis.indicators() where the
    components in `notch` search their lines, their carriers and (for BSF)
    the 2x line without the bins on whole shaft orders. A line exactly on a
    whole order is then left to the shaft, also when the shaft comb is
    incomplete. A real fault that lands there is missed."""
    from analysis import explain, HARMONICS, EVIDENCE_DB, SUSPECT_DB
    envelope = np.asarray(envelope, float)
    axis = np.arange(len(envelope))/rev

    def score(key, order):
        e = _masked(envelope, axis, rev, order) if key in notch else envelope
        return contrast(e, axis, rev, order)

    found = {key: dict(order=order, **score(key, order)) for key, order in nominal.items()}
    for key, c in found.items():
        c["carriers"] = [(c["at"], c["peak"])] + [
            (h["at"], h["peak"]) for h in (score(key, m*c["order"])
                                           for m in range(2, HARMONICS.get(key, 0)+1))]
    ball = found["BSF"]
    twice = score("2xBSF" if "2xBSF" in notch else "BSF*", 2*ball["order"])
    if twice["score_db"] > ball["score_db"]:
        ball.update(twice)
    owners = explain(envelope, axis, rev, found)
    if owners_out is not None:
        owners_out.update(owners)
    final = {key: c["score_db"] for key, c in found.items()}
    for member in owners:
        top = member
        while top in owners:
            top = owners[top]
        if top != SHAFT:
            final[top] = max(final[top], found[member]["score_db"])
    scored = {}
    for key, s in final.items():
        mine = key not in owners
        strength = min(1., max(0., (s-EVIDENCE_DB)/16)) * (.75 if repaired else 1) * mine
        scored[key] = dict(score_db=round(s, 3), confidence=round(strength, 3),
                           suspect=bool(mine and s >= SUSPECT_DB))
    return scored


# ---------------------------------------------------------------- analysis
def lines(result):
    """Owners, the line of each component and the low whole-order lines."""
    step = result["spectrum"]["step"]
    rev = math.floor(1/step + .5)
    env = np.asarray(result["spectrum"]["envelope_g"])
    axis = np.arange(len(env))/rev
    nominal = {k: c["order"] for k, c in result["components"].items()}
    owners = {}
    indicators(env, rev, nominal, owners_out=owners)
    at = {}
    for key, order in nominal.items():
        c = contrast(env, axis, rev, order)
        if key == "BSF":
            twice = contrast(env, axis, rev, 2*order)
            if twice["score_db"] > c["score_db"]:
                c = twice
        at[key] = c["at"]
    low = {k: contrast(env, axis, rev, float(k))["score_db"] for k in (1, 2, 3)}
    return rev, owners, at, low


def ppr_of(method):
    """Pulses per revolution of a speed method: encoder8 gives 8."""
    return int(method[7:] or 1) if method.startswith("encoder") else 1


def evaluate(rec, x, pulses, band, speed_method, band_method, rule="R"):
    geometry = rec["geometry"]
    row = dict(dataset=rec["dataset"], bearing=rec["bearing"], condition=rec["condition"],
               measurement=rec["measurement"], fault=rec["fault"], expected=rec["expected"] or "",
               speed_method=speed_method, band_method=band_method, rule=rule,
               band=f"{band[0]:.0f}-{band[1]:.0f}", window_s=round(len(x)/FS, 3))
    r = analyse(x, pulses, ppr_of(speed_method), geometry=geometry, band=band)
    if not r["spectrum"]:
        row.update(state="invalid", reason=r["quality"]["reason"], outcome="invalid")
        return row
    rev, owners, at, low = lines(r)
    comps = r["components"]
    if rule == "notch":
        owners = {}
        scored = indicators_notched(r["spectrum"]["envelope_g"], rev,
                                    {k: c["order"] for k, c in comps.items()},
                                    notch_keys(geometry), owners_out=owners)
        comps = {k: {**c, **scored[k]} for k, c in comps.items()}
    suspects = [k for k in KEYS if comps[k]["suspect"]]
    expected = set(rec["expected"].split()) if rec["expected"] else set()
    if not expected:
        outcome = "false" if suspects else "quiet"
    elif expected & set(suspects):
        outcome = "correct" if set(suspects) <= expected else "correct+extra"
    else:
        outcome = "wrong" if suspects else "missed"
    verdict = max(suspects, key=lambda k: comps[k]["score_db"]) if suspects else ""
    w = 2/rev
    row.update(state=r["quality"]["state"], reason="", rpm=round(r["speed_rpm"], 2),
               revolutions=rev, suspects=" ".join(suspects), verdict=verdict, outcome=outcome,
               owners=json.dumps(owners, sort_keys=True))
    for k in KEYS:
        row[f"db_{k}"] = comps[k]["score_db"]
        row[f"conf_{k}"] = comps[k]["confidence"]
        row[f"at_{k}"] = round(at[k], 4)
        # The component's line lies on a whole shaft order (within the rule window).
        row[f"whole_{k}"] = int(abs(at[k] - round(at[k])) <= w and round(at[k]) >= 1)
    for k, v in low.items():
        row[f"db_order{k}"] = round(v, 3)
    return row


SPEEDS = ("nominal", "tacholess")
OTTAWA_SPEEDS = ("encoder", "encoder2", "encoder4", "encoder8", "encoder16", "nominal",
                 "tacholess", "tacholess_constant")


def records(args):
    if args.cwru:
        for name in sorted(CWRU, key=int):
            path = Path(args.cwru)/f"{name}.mat"
            if path.exists():
                yield load_cwru(path)
    if args.ottawa:
        for path in sorted(Path(args.ottawa).glob(f"{args.condition}*.mat")):
            yield load_ottawa(path)
    if args.uored:
        for path in sorted(Path(args.uored).glob(f"{args.condition}*.mat")):
            yield load_uored(path)
    if args.paderborn:
        for bearing in KAT:
            for path in sorted((Path(args.paderborn)/bearing).glob(f"{args.condition}*.mat")):
                if bearing in args.bearings.split(","):
                    yield load_paderborn(path)


def run(args):
    out = defaultdict(list)
    native = defaultdict(list)
    for rec in records(args):
        x = to_node_rate(rec["x"], rec["fs"])
        speeds = SPEEDS + (("measured",) if rec["speed"] is not None else ()) \
            + (("tacholess_constant",) if args.all_speeds else ())
        if "edges" in rec:
            speeds = OTTAWA_SPEEDS
        if args.speeds:
            speeds = tuple(m for m in args.speeds.split(",")
                           if m != "measured" or rec["speed"] is not None)
        key = rec["dataset"].lower()
        pulses = {}
        for method in speeds:
            try:
                pulses[method] = pulses_for(method, rec, x)
            except ValueError as exc:   # no speed: invalid in every set-up that needs it
                for band_method in ("fixed", "kurtosis"):
                    for rule in ("R", "notch") if notch_keys(rec["geometry"]) else ("R",):
                        out[key].append(dict(
                            dataset=rec["dataset"], bearing=rec["bearing"],
                            condition=rec["condition"], measurement=rec["measurement"],
                            fault=rec["fault"], expected=rec["expected"] or "",
                            speed_method=method, band_method=band_method, rule=rule,
                            state="invalid", outcome="invalid", reason=str(exc)))
        auto, k_auto = kurtosis_band(x)
        for method, p in pulses.items():
            out[key].append(evaluate(rec, x, p, FIXED, method, "fixed"))
            if notch_keys(rec["geometry"]):
                out[key].append(evaluate(rec, x, p, FIXED, method, "fixed", "notch"))
                out[key].append(evaluate(rec, x, p, auto, method, "kurtosis", "notch"))
            out[key].append(evaluate(rec, x, p, auto, method, "kurtosis") | dict(kurtosis=round(k_auto, 3)))
        if not args.no_grid and pulses:
            base = "encoder" if "encoder" in pulses else "nominal"
            for band in GRID:
                out[key].append(evaluate(rec, x, pulses[base], band, base, "grid"))
        if args.no_native:
            print(rec["dataset"], rec["bearing"], rec["condition"], rec["measurement"],
                  file=sys.stderr, flush=True)
            continue
        # Kurtogram at the original rate: where is the most impulsive band?
        bands = native_grid(rec["fs"])
        best, k_best = kurtosis_band(rec["x"] - rec["x"].mean(), bands, rec["fs"])
        k_fixed = envelope_kurtosis(rec["x"] - rec["x"].mean(), FIXED, rec["fs"])
        native[key].append(dict(dataset=rec["dataset"], bearing=rec["bearing"],
                                condition=rec["condition"], measurement=rec["measurement"],
                                fs=rec["fs"], best_band=f"{best[0]}-{best[1]}",
                                kurtosis_best=round(k_best, 3), kurtosis_2_4k=round(k_fixed, 3)))
        if best[1] > 4900 and best[1]-best[0] <= 2000:
            y, moved = shifted(rec["x"] - rec["x"].mean(), rec["fs"], best)
            base = "encoder" if "encoder" in pulses else "nominal"
            out[key].append(evaluate(rec, y, pulses_for(base, rec, y), moved, base,
                                     f"native {best[0]}-{best[1]}"))
        print(rec["dataset"], rec["bearing"], rec["condition"], rec["measurement"],
              file=sys.stderr, flush=True)
    return out, native


def write(path, rows):
    fields = []
    for r in rows:
        fields += [k for k in r if k not in fields]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def summarise(rows, by=("dataset", "bearing", "speed_method", "band_method", "rule")):
    """Counts of outcomes per group."""
    groups = defaultdict(Counter)
    for r in rows:
        groups[tuple(r.get(k, "") for k in by)][r["outcome"]] += 1
    out = []
    for key, c in sorted(groups.items()):
        n = sum(c.values())
        out.append(dict(zip(by, key), n=n, valid=n-c["invalid"], correct=c["correct"],
                        correct_extra=c["correct+extra"], wrong=c["wrong"], missed=c["missed"],
                        false=c["false"], quiet=c["quiet"]))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cwru", help="folder with the CWRU .mat files")
    parser.add_argument("--paderborn", help="folder with the extracted K001, KA04, KI18 folders")
    parser.add_argument("--ottawa", help="folder with the Ottawa v2 .mat files")
    parser.add_argument("--uored", help="folder with the UORED-VAFCLS v5 .mat files")
    parser.add_argument("--out", default=str(HERE/"real_data"), help="folder for the CSV files")
    parser.add_argument("--no-grid", action="store_true", help="skip the band grid")
    parser.add_argument("--no-native", action="store_true",
                        help="skip the kurtogram at the original rate")
    parser.add_argument("--speeds", help="comma-separated speed methods instead of the default")
    parser.add_argument("--bearings", default="K001,KA04,KI18", help="Paderborn bearings to run")
    parser.add_argument("--condition", default="", help="only Paderborn files starting with this")
    parser.add_argument("--merge", nargs="+", help="merge the records CSV files of parallel runs "
                        "in these folders into --out and summarise them")
    parser.add_argument("--all-speeds", action="store_true",
                        help="also run tacholess.constant")
    args = parser.parse_args()
    if args.merge:
        return merge(args.merge, Path(args.out))
    for name, g in (("CWRU 6205", CWRU_6205), ("KAt 6203", KAT_6203), ("ER16K", ER16K)):
        print(name, orders(g), geometry_warnings(g), file=sys.stderr)
    out, native = run(args)
    save(out, native, Path(args.out))


def save(out, native, folder):
    for key, rows in out.items():
        write(folder/f"{key}_records.csv", rows)
        write(folder/f"{key}_summary.csv", summarise(
            [r for r in rows if r.get("band_method") != "grid"]))
        write(folder/f"{key}_grid.csv", summarise(
            [r for r in rows if r.get("band_method") == "grid"],
            ("dataset", "bearing", "band")))
        write(folder/f"{key}_native.csv", native[key])


def merge(folders, folder):
    out, native = defaultdict(list), defaultdict(list)
    for f in folders:
        for key in ("cwru", "paderborn", "ottawa", "uored"):
            for name, target in (("records", out), ("native", native)):
                path = Path(f)/f"{key}_{name}.csv"
                if path.exists():
                    with open(path, newline="", encoding="utf-8") as source:
                        target[key] += list(csv.DictReader(source))
    save(out, native, folder)


if __name__ == "__main__":
    main()
