"""Shaker replay: write drive signals with known bearing damage, and read them back.

    python -I make_signals.py write OUT                      # test list, key in OUT/signals.json
    python -I make_signals.py write OUT --blind 12 --key K   # blind files, key only in K
    python -I make_signals.py write OUT --response R.csv     # with the bounded inverse filter
    python -I make_signals.py response REC.xyz --manifest OUT/signals.json --out R.csv
    python -I make_signals.py evaluate REC.xyz --manifest OUT/signals.json --name outer-0.10g

Each WAV is 48 kHz, 16 bit, stereo: left the table acceleration, right one speed
pulse per revolution. Digital full scale stands for `full_scale_g` at the table once
the calibration tone reads its nominal level. The script plays nothing and opens no
port. Limits, wiring and order of work: docs/diagnostics/shaker-replay.md.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import secrets
import sys

ORDER = Path(__file__).resolve().parent.parent / "order_analysis"
sys.path.insert(0, str(ORDER))

import numpy as np                                      # noqa: E402
from scipy import ndimage, signal                       # noqa: E402
from scipy.io import wavfile                            # noqa: E402

from analysis import GEOMETRY, analyse, orders          # noqa: E402
from signals import FS, impacts, simulate               # noqa: E402

G = 9.80665
RATE = 48_000
WINDOW = 106_496 / FS       # cycle window of the node, 10.65 s

# DYN-PM-100 datasheet of the current model. The unit SN A-10017 is older: check its label.
FORCE_N, STROKE_PP_M, VELOCITY_MS = 100.0, 5e-3, 1.0
# Share of each datasheet limit that a signal may use.
FORCE_SHARE, STROKE_SHARE, VELOCITY_SHARE = 0.3, 0.5, 0.5
MOVING_KG = 0.28            # assumed: armature 0.170, plate 0.076, screws and board
SENSOR_RANGE_G = 4          # shell command `range 4`; the vertical axis also carries 1 g

HIGHPASS_HZ = 15.0          # mandatory, applied forward and backward
FADE_S, GAP_S, LEAD_S, SYNC_S = 1.0, 0.5, 0.5, 0.05
SYNC_G = 0.3
CAL_HZ, CAL_G = 160.0, 0.5
MAX_BOOST_DB, NO_BOOST_BELOW_HZ = 12.0, 30.0
CORRECT_HZ = (20.0, 4500.0)     # the response is used inside this band only
PULSE_S, EDGE_S = 3e-3, 0.25e-3


# ------------------------------------------------------------------ limits
def full_scale(moving_kg=MOVING_KG, range_g=SENSOR_RANGE_G):
    """Table acceleration in g for digital full scale, in steps of 0.5 g."""
    limit = min(FORCE_SHARE*FORCE_N/(moving_kg*G), 0.8*range_g - 1)
    limit = math.floor(2*limit)/2
    if limit < 0.5:
        raise ValueError("Mass or sensor range leaves less than 0.5 g")
    return limit


def motion(table_g, rate=RATE):
    """Peak displacement (m), velocity (m/s) and acceleration (g) of a signal at rest at both ends."""
    a = np.fft.rfft(np.asarray(table_g, float)*G)
    w = 2*np.pi*np.fft.rfftfreq(len(table_g), 1/rate)
    a[0], w[0] = 0, 1
    n = len(table_g)
    return dict(displacement_m=float(abs(np.fft.irfft(-a/w**2, n)).max()),
                velocity_ms=float(abs(np.fft.irfft(a/(1j*w), n)).max()),
                acceleration_g=float(abs(np.asarray(table_g)).max()))


def check_limits(table_g, drive_g, full_scale_g, moving_kg=MOVING_KG):
    """Refuse a signal beyond the limits. Never rescale: the level is part of the key."""
    m = motion(table_g)
    m["force_n"] = m["acceleration_g"]*G*moving_kg
    for value, limit, name in (
            (m["displacement_m"], STROKE_SHARE*STROKE_PP_M/2, "displacement"),
            (m["velocity_ms"], VELOCITY_SHARE*VELOCITY_MS, "velocity"),
            (m["force_n"], FORCE_SHARE*FORCE_N, "force"),
            (m["acceleration_g"], full_scale_g, "table acceleration"),
            (float(abs(drive_g).max()), full_scale_g, "drive level")):
        if not value <= limit:
            raise ValueError(f"{name} {value:.3g} is above the limit {limit:.3g}")
    return m


# ------------------------------------------------------------------ signals
def sync():
    """Chirp 500 to 4000 Hz, 50 ms, at both ends of a file. Ties file time to sample time."""
    t = np.arange(round(SYNC_S*FS))/FS
    return SYNC_G*np.hanning(len(t))*signal.chirp(t, 500, SYNC_S, 4000)


def body(case):
    """One case at 10 kHz: acceleration in g and pulse times, both from the existing simulator."""
    n = round(case["seconds"]*FS)
    t = np.arange(n)/FS
    if case["kind"] == "tone":
        return CAL_G*np.sin(2*np.pi*CAL_HZ*t), np.array([])
    if case["kind"] == "noise":         # response measurement, about 0.15 g RMS
        x = np.random.default_rng(case["seed"]).normal(0, 0.15, n)
        return np.clip(x, -0.45, 0.45), np.array([])
    rpm = case["rpm"]
    x, edges = simulate(None, case["seconds"], *rpm, 1, case["seed"],
                        shaft_g=case.get("shaft_g", 0.02), pulse_offset=case["pulse_offset"])
    if case.get("order"):
        level = np.full(n, float(case["level_g"]))
        if "level_from_g" in case:      # constant, then exponential growth
            grow = np.clip((t - case["grow_from_s"])/(case["seconds"] - case["grow_from_s"]), 0, 1)
            level = case["level_from_g"]*(case["level_g"]/case["level_from_g"])**grow
        x += level*impacts(case["order"], case["seconds"], *rpm, slip=case.get("slip", 0.0),
                           slip_sigma=case.get("slip_sigma", 0.0), zone=case.get("zone"),
                           band_limited=True, seed=case["seed"])
    return x, edges


def inverse(x, response):
    """Divide by the measured response. Gain at most +12 dB, and no boost at low frequency."""
    f, magnitude, phase = (np.asarray(v, float) for v in response)
    keep = (f >= CORRECT_HZ[0]) & (f <= CORRECT_HZ[1])
    if keep.sum() < 10 or not np.isfinite(magnitude[keep]).all() or (magnitude[keep] <= 0).any():
        raise ValueError("Response needs finite, positive values from 20 to 4500 Hz")
    axis = np.fft.rfftfreq(len(x), 1/FS)
    gain = np.minimum(1/np.interp(axis, f[keep], magnitude[keep]), 10**(MAX_BOOST_DB/20))
    gain[axis < NO_BOOST_BELOW_HZ] = np.minimum(gain[axis < NO_BOOST_BELOW_HZ], 1)
    angle = np.interp(axis, f[keep], np.unwrap(phase[keep]))
    return np.fft.irfft(np.fft.rfft(x)*gain*np.exp(-1j*angle), len(x))


def pulse_track(edges, n):
    """Speed channel, 0 to 0.9. The 50 % crossing sits at the exact edge time, between samples."""
    y = np.zeros(n)
    for edge in edges:
        k = np.arange(max(0, int((edge - EDGE_S)*RATE)), min(n, int((edge + PULSE_S + EDGE_S)*RATE) + 2))
        t = k/RATE - edge
        y[k] = np.maximum(y[k], np.clip(np.minimum(t, PULSE_S - t)/EDGE_S + 0.5, 0, 1))
    return 0.9*y


def build(case, full_scale_g, response=None, moving_kg=MOVING_KG, source=None):
    """Return (left, right, entry). left is the drive in g at 48 kHz, right the pulse track.

    source is an optional (acceleration in g at 10 kHz, pulse times), as in replay_real.py.
    """
    x, edges = source or body(case)
    x = np.array(x, float)
    fade_s, chirp = case.get("fade_s", FADE_S), case.get("sync_g", SYNC_G)/SYNC_G*sync()
    fade = round(fade_s*FS)
    ramp = np.sin(np.linspace(0, np.pi/2, fade))**2
    x[:fade] *= ramp
    x[-fade:] *= ramp[::-1]
    lead, gap = np.zeros(round(LEAD_S*FS)), np.zeros(round(GAP_S*FS))
    table = np.concatenate((lead, chirp, gap, x, gap, chirp, lead))
    start = len(lead) + len(chirp) + len(gap)
    # The high-pass comes last, so the fades cannot bring low frequencies back.
    sos = signal.butter(4, HIGHPASS_HZ, btype="highpass", fs=FS, output="sos")
    table = signal.sosfiltfilt(sos, table)
    ends = np.minimum(1, np.arange(len(table))/100)
    table *= ends*ends[::-1]
    drive = table if response is None else inverse(table, response)
    table, drive = (signal.resample_poly(v, 24, 5) for v in (table, drive))
    peaks = check_limits(table, drive, full_scale_g, moving_kg)
    offset = start/FS
    edges = edges + offset
    entry = dict(name=case["name"], seconds=len(drive)/RATE, full_scale_g=full_scale_g,
                 sync_s=[len(lead)/FS, (start + len(x) + len(gap))/FS],
                 body_s=[offset + fade_s, offset + len(x)/FS - fade_s],
                 pulses_s=[round(float(v), 7) for v in edges], ppr=1,
                 geometry=case.get("geometry", GEOMETRY))
    return drive, pulse_track(edges, len(drive)), dict(entry, truth=case, peaks=peaks,
                                                       corrected=response is not None)


# ------------------------------------------------------------------ test list
def bearing(name, seed, part=None, level=0.0, rpm=(1380, 1620), seconds=24.0, **more):
    """A shaft with an optional fault. The speed ramps, so mains harmonics do not follow the orders."""
    rng = np.random.default_rng([seed, 7])
    case = dict(name=name, kind="bearing", seed=seed, rpm=list(rpm), seconds=seconds,
                pulse_offset=float(rng.uniform(0.05, 0.95)), expect=[], **more)
    if part == "flat":          # one impact per revolution, locked to the shaft
        case.update(order=1.0, level_g=level)
    elif part:
        case.update(order=orders(GEOMETRY)[part], level_g=level, slip_sigma=0.005,
                    slip=float(rng.uniform(-0.01, 0.01)), expect=[part])
        if part == "BPFI":
            case["zone"] = [1.0, 180.0]
    # The study's own limit is 0.02 g without a load zone and without the shaker's noise.
    case["judged"] = level == 0 or level >= 0.05
    return case


def test_list(seed=1):
    cases = [dict(name="calibration-160hz", kind="tone", seconds=30.0),
             dict(name="response-noise", kind="noise", seconds=30.0, seed=seed)]
    cases += [bearing(f"healthy-{k + 1}", seed + 10 + k) for k in range(3)]
    for part, label, first in (("BPFO", "outer", 20), ("BPFI", "inner", 30)):
        cases += [bearing(f"{label}-{level:.2f}g", seed + first + k, part, level)
                  for k, level in enumerate((0.02, 0.05, 0.10, 0.25))]
    cases += [bearing("unbalance-0.30g", seed + 40, shaft_g=0.3),
              bearing("wheel-flat-0.25g", seed + 41, "flat", 0.25),
              bearing("growth-outer", seed + 42, "BPFO", 0.30, seconds=120.0,
                      level_from_g=0.003, grow_from_s=40.0)]
    return cases


def blind_list(count, seed):
    """Random cases in random order. Every property comes from the secret seed."""
    rng = np.random.default_rng(seed)
    cases = []
    for k in range(count):
        kind = rng.choice(["healthy", "BPFO", "BPFI", "flat", "unbalance"], p=[.25, .25, .25, .125, .125])
        centre, change = rng.uniform(1250, 1750), rng.uniform(-0.1, 0.1)
        rpm = (float(centre*(1 - change)), float(centre*(1 + change)))
        level = float(np.exp(rng.uniform(np.log(0.05), np.log(0.25))))
        own = int(rng.integers(2**31))
        name = f"blind-{k + 1:02d}"
        if kind in ("healthy", "unbalance"):
            cases.append(bearing(name, own, rpm=rpm, shaft_g=0.02 if kind == "healthy" else level))
        else:
            cases.append(bearing(name, own, str(kind), level, rpm=rpm))
    return cases


PUBLIC = ("name", "seconds", "full_scale_g", "sync_s", "body_s", "pulses_s", "ppr", "geometry",
          "corrected", "sha256")


def write(out, cases, *, key=None, response=None, moving_kg=MOVING_KG, range_g=SENSOR_RANGE_G,
          secret_seed=None):
    """Write the WAV files. With key, OUT gets only what an evaluation may know."""
    out = Path(out).resolve()
    if key is not None:
        key = Path(key).resolve()
        if key.is_relative_to(out):
            raise ValueError("Keep the key outside the folder with the blind files")
        if key.exists():
            raise ValueError("The key file exists already")
    if out.exists() and any(out.iterdir()):
        raise ValueError("The output folder is not empty")
    out.mkdir(parents=True, exist_ok=True)
    level = full_scale(moving_kg, range_g)
    entries = []
    for case in cases:
        # The noise that measures the response must itself stay uncorrected.
        use = None if case["kind"] in ("tone", "noise") else response
        left, right, entry = build(case, level, use, moving_kg)
        path = out / f"{case['name']}.wav"
        pcm = np.round(np.column_stack((left/level, right))*32767).astype(np.int16)
        wavfile.write(path, RATE, pcm)
        entry["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        entries.append(entry)
    head = dict(schema="shaker-replay/1", rate_hz=RATE, highpass_hz=HIGHPASS_HZ, moving_kg=moving_kg,
                sensor_range_g=range_g, calibration=dict(hz=CAL_HZ, peak_g=CAL_G))
    full = json.dumps(dict(head, secret_seed=secret_seed, files=entries), indent=1)
    if key is None:
        (out / "signals.json").write_text(full, encoding="utf-8")
        return None
    key.parent.mkdir(parents=True, exist_ok=True)
    key.write_bytes(full.encode())
    digest = hashlib.sha256(full.encode()).hexdigest()
    public = [{k: e[k] for k in PUBLIC} for e in entries]
    (out / "manifest.json").write_text(json.dumps(dict(head, key_sha256=digest, files=public), indent=1),
                                       encoding="utf-8")
    return digest


# ------------------------------------------------------------------ reading back
def locate(x, entry):
    """Return (scale, shift): recording time = scale * file time + shift, from the two chirps.

    It takes out the sensor clock (up to 2 % off), the sound card clock and all delays.
    """
    sos = signal.butter(4, 400, btype="highpass", fs=FS, output="sos")
    c = signal.correlate(signal.sosfiltfilt(sos, x), sync(), mode="valid", method="fft")
    c = abs(signal.hilbert(c))
    distance = (entry["sync_s"][1] - entry["sync_s"][0])*FS
    near, far = int(distance*0.97), int(distance*1.03) + 1
    if len(c) <= near:
        raise ValueError("Recording is shorter than the file")
    padded = np.r_[c, np.zeros(far)]
    width = far - near + 1
    later = ndimage.maximum_filter1d(padded, width, mode="constant")[near + width//2:][:len(c)]
    first = int(np.argmax(np.minimum(c, later)))
    second = first + near + int(np.argmax(padded[first + near:first + far + 1]))
    if min(c[first], padded[second]) < 8*np.median(c):
        raise ValueError("Sync chirps not found")

    def fine(k):
        if not 0 < k < len(c) - 1:
            return float(k)
        a, b, d = c[k-1:k+2]
        return k + (0.5*(a - d)/(a - 2*b + d) if a - 2*b + d else 0.0)

    a, b = fine(first)/FS, fine(second)/FS
    scale = (b - a)/(entry["sync_s"][1] - entry["sync_s"][0])
    return scale, a - scale*entry["sync_s"][0]


def evaluate(x, entry, whole_orders="remove", window=WINDOW):
    """Run the diagnosis on every full cycle window of one recording (10 kHz, one axis, g).

    window None takes the whole body as one window, for records shorter than a cycle.
    """
    x = np.asarray(x, float)
    scale, shift = locate(x, entry)
    pulses = scale*np.asarray(entry["pulses_s"]) + shift
    begin, end = (scale*v + shift for v in entry["body_s"])
    window = window or end - begin
    results = []
    for k in range(int((end - begin)/window + 1e-6)):
        first = math.ceil((begin + k*window)*FS)
        cut = x[first:first + round(window*FS)]
        p = pulses - first/FS
        results.append(analyse(cut, p[(p >= 0) & (p <= len(cut)/FS)], entry["ppr"], entry["geometry"],
                               cycle_number=k + 1, whole_orders=whole_orders))
    return results


def suspects(result):
    return [k for k, c in result["components"].items() if c["suspect"]]


def estimate_response(x, drive, entry):
    """Response (f, magnitude, phase, coherence) from drive in g (48 kHz) to recording in g."""
    scale, shift = locate(x, entry)
    t = np.arange(round(entry["body_s"][0]*FS), round(entry["body_s"][1]*FS))/FS
    # Eight times oversampled, so that linear interpolation stays flat up to 4.5 kHz.
    fine = signal.resample_poly(x - np.mean(x), 8, 1)
    y = np.interp((scale*t + shift)*8*FS, np.arange(len(fine)), fine)
    u = signal.resample_poly(drive, 5, 24)[round(t[0]*FS):][:len(y)]
    f, pxx = signal.welch(u, FS, nperseg=2048)
    _, pyy = signal.welch(y, FS, nperseg=2048)
    _, pxy = signal.csd(u, y, FS, nperseg=2048)
    h = pxy/pxx
    keep = (f >= CORRECT_HZ[0]) & (f <= CORRECT_HZ[1])
    return f[keep], abs(h[keep]), np.angle(h[keep]), abs(pxy[keep])**2/(pxx*pyy)[keep]


def read_response(path):
    with open(path, newline="", encoding="utf-8") as source:
        rows = [[float(r[k]) for k in ("hz", "magnitude", "phase_rad")] for r in csv.DictReader(source)]
    return tuple(np.array(rows).T)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    w = commands.add_parser("write")
    w.add_argument("out", type=Path)
    w.add_argument("--seed", type=int, default=1)
    w.add_argument("--blind", type=int, metavar="COUNT")
    w.add_argument("--key", type=Path, help="key file of the blind test, outside OUT")
    w.add_argument("--response", type=Path, help="CSV from the response command")
    w.add_argument("--moving-kg", type=float, default=MOVING_KG)
    w.add_argument("--range-g", type=int, choices=(4, 8, 16), default=SENSOR_RANGE_G)
    for name in ("response", "evaluate"):
        c = commands.add_parser(name)
        c.add_argument("recording", type=Path)
        c.add_argument("--manifest", type=Path, required=True)
        c.add_argument("--name", required=name == "evaluate", default="response-noise")
        c.add_argument("--axis", type=int, default=2, help="0 X, 1 Y, 2 Z (default, vertical)")
        if name == "response":
            c.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()

    if a.command == "write":
        if (a.blind is None) != (a.key is None):
            parser.error("--blind and --key belong together")
        response = read_response(a.response) if a.response else None
        options = dict(response=response, moving_kg=a.moving_kg, range_g=a.range_g)
        if a.blind:
            secret = secrets.randbits(64)
            digest = write(a.out, blind_list(a.blind, secret), key=a.key, secret_seed=secret, **options)
            print(f"{a.blind} blind files. SHA-256 of the key, note it before the test:\n{digest}")
        else:
            write(a.out, test_list(a.seed), **options)
            print(f"Files and signals.json in {a.out}. Full scale = {full_scale(a.moving_kg, a.range_g)} g")
        return
    from inputs import load
    entry = next((e for e in json.loads(a.manifest.read_text(encoding="utf-8"))["files"]
                  if e["name"] == a.name), None)
    if entry is None:
        parser.error(f"{a.name} is not in the manifest")
    x = load(a.recording, axis=a.axis)
    if a.command == "response":
        rate, pcm = wavfile.read(a.manifest.parent / f"{a.name}.wav")
        if rate != RATE:
            parser.error("Unexpected WAV rate")
        result = estimate_response(x, pcm[:, 0]/32767*entry["full_scale_g"], entry)
        with open(a.out, "w", newline="", encoding="utf-8") as target:
            table = csv.writer(target)
            table.writerow(("hz", "magnitude", "phase_rad", "coherence"))
            table.writerows([f"{v:.6g}" for v in row] for row in zip(*result))
        f, h, _, coherence = result
        band = (f >= 2000) & (f <= 4000)
        db = 20*np.log10(h[band])
        print(f"2 to 4 kHz: {db.min():.1f} to {db.max():.1f} dB, lowest coherence {coherence[band].min():.2f}")
        return
    if not entry["pulses_s"]:
        parser.error("This file has no speed pulses to evaluate")
    for r in evaluate(x, entry):
        scores = "  ".join(f"{k} {c['score_db'] if c['score_db'] is not None else float('nan'):5.1f} dB"
                           for k, c in r["components"].items())
        print(f"window {r['cycle_number']}: {r['quality']['state']}  {scores}  "
              f"suspect: {', '.join(suspects(r)) or 'none'}")


if __name__ == "__main__":
    main()
