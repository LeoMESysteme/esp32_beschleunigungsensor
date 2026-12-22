"""Shaker replay of public recordings of real damaged bearings.

    python -I replay_real.py write OUT --cwru DIR --ottawa DIR --uored DIR
    python -I replay_real.py write OUT --paderborn DIR          # CC BY-NC, always on its own
    python -I replay_real.py evaluate REC.xyz --manifest OUT/replay.json --name cwru

One WAV per data set holds all its records in a row, so one recording is enough. The
question is not whether the diagnosis is right, but whether it says the same after
shaker, mounting, sensor and resampler as on the original file. replay.json therefore
stores the diagnosis of every record as it was written.

Every record is scaled to the same peak (--peak-g): the originals reach from 0.04 to
hundreds of units, and the units of Ottawa and UORED are not confirmed. The factor is
in replay.json. Scores are relative to the noise floor, so scaling does not change the
reference, but the original vibration LEVEL is not reproduced.

The choice of records is fixed below, before any measurement. The WAVs stay outside
Git. Limits, wiring and order of work: docs/diagnostics/shaker-replay.md.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np                                      # noqa: E402
from scipy import ndimage, signal                       # noqa: E402
from scipy.io import wavfile                            # noqa: E402

import make_signals as ms                               # noqa: E402  (also puts order_analysis on the path)
import real_data as rd                                  # noqa: E402

FS = ms.FS
PEAK_G = 1.5            # leaves room for the response correction below the 2 g limit
FADE_S, SYNC_G = 0.25, 1.0
MEDIAN_DB = 1.5         # a sound setup changes the scores by 0.2 to 0.5 dB in the model, a soft one by 2.5 or more
BORDER_DB = 3.0         # scores this close to the suspect threshold may tip either way
SUSPECT_DB = 16.0

RECORDS = {
    "cwru": [f"{k}.mat" for k in sorted(rd.CWRU, key=int)],
    # first trial of every condition, rising and falling speed
    "ottawa": [f"{c}-{p}-1.mat" for c in "HIOBC" for p in "AB"],
    # first two bearings per fault, each healthy and with its developed fault
    "uored": [f"{stem}.mat" for c, first in (("I", 1), ("O", 6), ("B", 11)) for n in (first, first + 1)
              for stem in (f"H_{n}_0", f"{c}_{n}_2")],
    "paderborn": [f"{b}/{c}_M07_F10_{b}_1.mat" for b in rd.KAT for c in ("N15", "N09")],
}
LOADERS = dict(cwru=rd.load_cwru, ottawa=rd.load_ottawa, uored=rd.load_uored, paderborn=rd.load_paderborn)
SPEED = dict(cwru="nominal", ottawa="encoder", uored="nominal", paderborn="measured")
SOURCE = {
    "cwru": ("no licence stated, internal use",
             "Case Western Reserve University Bearing Data Center"),
    "ottawa": ("CC BY 4.0", "Huang, Baddour, Data in Brief 21 (2018) 1745, doi:10.17632/v43hmbwxpm.2; scaled, filtered, resampled"),
    "uored": ("CC BY 4.0", "Sehri, Dumond, Data in Brief (2023), doi:10.17632/y2px5tg92h.5; scaled, filtered, resampled"),
    "paderborn": ("CC BY-NC 4.0, NON-COMMERCIAL",
                  "Lessmeier et al., PHME 2016, KAt-DataCenter, Paderborn University; scaled, filtered, resampled"),
}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def brief(result):
    """The part of a diagnosis that is compared."""
    return dict(state=result["quality"]["state"], suspects=ms.suspects(result),
                score_db={k: c["score_db"] for k, c in result["components"].items()})


def source(rec, method, peak_g):
    """(acceleration in g, pulse times, factor) of one record at 10 kHz and the chosen peak."""
    x = rd.to_node_rate(rec["x"], rec["fs"])
    pulses = rd.pulses_for(method, rec, x)
    sos = signal.butter(4, ms.HIGHPASS_HZ, btype="highpass", fs=FS, output="sos")
    # The peak counts after the fades and at the output rate: between two 10 kHz samples it can
    # be a third higher.
    faded = x*signal.windows.tukey(len(x), 2*FADE_S*FS/len(x))
    gain = peak_g/abs(signal.resample_poly(signal.sosfiltfilt(sos, faded), 24, 5)).max()
    return gain*x, pulses, float(gain)


def convert(rec, name, method, peak_g, level, response=None, moving_kg=ms.MOVING_KG):
    """Return (drive, pulse track, entry with the diagnosis of the uncorrected signal)."""
    x, pulses, gain = source(rec, method, peak_g)
    case = dict(name=name, kind="real", fade_s=FADE_S, sync_g=SYNC_G, geometry=rec["geometry"])
    plain, right, entry = ms.build(case, level, None, moving_kg, (x, pulses))
    drive = plain if response is None else ms.build(case, level, response, moving_kg, (x, pulses))[0]
    result = ms.evaluate(signal.resample_poly(plain, 5, 24), entry, window=None)[0]
    del entry["truth"]
    entry.update(fault=rec["fault"], expect=(rec["expected"] or "").split(), gain=gain, speed=method,
                 corrected=response is not None, reference=brief(result))
    return drive, right, entry


def write(out, folders, *, peak_g=PEAK_G, response=None, moving_kg=ms.MOVING_KG, range_g=ms.SENSOR_RANGE_G):
    out = Path(out).resolve()
    if "paderborn" in folders and len(folders) > 1:
        raise ValueError("Paderborn is CC BY-NC: write it on its own, into its own folder")
    if out.exists() and any(out.iterdir()):
        raise ValueError("The output folder is not empty")
    level = ms.full_scale(moving_kg, range_g)
    if not 0 < peak_g <= level:
        raise ValueError(f"The peak must lie between 0 and {level} g")
    out.mkdir(parents=True, exist_ok=True)
    playlists = []
    for key, folder in folders.items():
        parts, entries, at = [], [], 0
        for name in RECORDS[key]:
            path = Path(folder)/name
            drive, right, entry = convert(LOADERS[key](path), path.stem, SPEED[key], peak_g, level,
                                          response, moving_kg)
            entries.append(dict(entry, at_s=at/ms.RATE, source_sha256=digest(path)))
            parts.append(np.round(np.column_stack((drive/level, right))*32767).astype(np.int16))
            at += len(drive)
        wav = out/f"{key}.wav"
        wavfile.write(wav, ms.RATE, np.concatenate(parts))
        licence, credit = SOURCE[key]
        playlists.append(dict(name=key, seconds=at/ms.RATE, sha256=digest(wav), licence=licence,
                              credit=credit, records=entries))
    head = dict(schema="shaker-replay-real/1", rate_hz=ms.RATE, highpass_hz=ms.HIGHPASS_HZ, moving_kg=moving_kg,
                sensor_range_g=range_g, full_scale_g=level, peak_g=peak_g)
    (out/"replay.json").write_text(json.dumps(dict(head, playlists=playlists), indent=1), encoding="utf-8")
    return playlists


# ------------------------------------------------------------------ reading back
def align(x, records):
    """Coarse (scale, shift) of a whole playlist, from the pattern of all its chirps."""
    sos = signal.butter(4, 400, btype="highpass", fs=FS, output="sos")
    c = signal.correlate(signal.sosfiltfilt(sos, x), ms.sync(), mode="same", method="fft")
    step = 100                                          # 10 ms
    c = abs(c[:len(c)//step*step]).reshape(-1, step).max(axis=1)
    c = ndimage.maximum_filter1d(c, 9)                  # +-40 ms
    times = np.array([r["at_s"] + s + ms.SYNC_S/2 for r in records for s in r["sync_s"]])*FS/step
    # Between a chirp and its neighbours lies silence, so a true match beats the damage impacts.
    c = np.minimum(c, np.quantile(c, 0.999))
    pad = int(times[-1]*1.03) + 1
    c = np.r_[c, np.zeros(pad)]
    best = (-1.0, 1.0, 0)
    for scale in np.linspace(0.97, 1.03, 241):
        at = np.round(scale*times).astype(int)
        total = np.zeros(len(c) - pad)
        for k in at:
            total += c[k:k + len(total)]
        k = int(np.argmax(total))
        if total[k] > best[0]:
            best = (float(total[k]), float(scale), k)
    return best[1], best[2]*step/FS


def compare(x, playlist):
    """Diagnosis of every record in one recording, next to its reference."""
    x = np.asarray(x, float)
    scale, shift = align(x, playlist["records"])
    rows = []
    for r in playlist["records"]:
        row = dict(name=r["name"], fault=r["fault"], expect=r["expect"], reference=r["reference"], got=None)
        rows.append(row)
        begin = max(0, shift + scale*(r["at_s"] + r["sync_s"][0]) - 0.2)
        end = shift + scale*(r["at_s"] + r["sync_s"][1] + ms.SYNC_S) + 0.2
        try:
            result = ms.evaluate(x[int(begin*FS):int(end*FS)], r, window=None)
        except ValueError as problem:
            row["problem"] = str(problem)
            continue
        got, ref = brief(result[0]), r["reference"]
        delta = {k: got["score_db"][k] - v for k, v in ref["score_db"].items()
                 if v is not None and got["score_db"][k] is not None}
        changed = set(got["suspects"]) ^ set(ref["suspects"])
        row.update(got=got, delta_db=delta, same=got["state"] == ref["state"] and not changed,
                   border=bool(changed) and all(abs(ref["score_db"][k] - SUSPECT_DB) <= BORDER_DB for k in changed))
    return rows


def report(rows):
    same = border = 0
    changes = []
    for r in rows:
        names = lambda v: ",".join(v["suspects"]) or "-"            # noqa: E731
        head = f"{r['name']:22s} {r['fault'][:32]:32s} original {names(r['reference']):16s}"
        if r["got"] is None:
            print(f"{head} NOT EVALUATED: {r['problem']}")
            continue
        same, border = same + r["same"], border + r["border"]
        worst = max(r["delta_db"].items(), key=lambda v: abs(v[1]), default=("", float("nan")))
        changes.append(abs(worst[1]))
        verdict = "same" if r["same"] else "borderline" if r["border"] else "CHANGED"
        print(f"{head} shaker {names(r['got']):16s} largest change {worst[1]:+5.1f} dB {worst[0]:4s} {verdict}")
    print(f"{same} of {len(rows)} the same, {border} borderline (original within {BORDER_DB:g} dB of the threshold), "
          f"{len(rows) - same - border} changed or missing")
    if changes:
        median = float(np.median(changes))
        print(f"Median of the largest changes {median:.1f} dB: "
              + ("fine" if median <= MEDIAN_DB else f"above {MEDIAN_DB:g} dB, check mounting, level and noise"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    w = commands.add_parser("write")
    w.add_argument("out", type=Path)
    for key in RECORDS:
        w.add_argument(f"--{key}", type=Path, metavar="DIR", help=SOURCE[key][0])
    w.add_argument("--peak-g", type=float, default=PEAK_G)
    w.add_argument("--response", type=Path, help="CSV from make_signals.py response")
    w.add_argument("--moving-kg", type=float, default=ms.MOVING_KG)
    w.add_argument("--range-g", type=int, choices=(4, 8, 16), default=ms.SENSOR_RANGE_G)
    e = commands.add_parser("evaluate")
    e.add_argument("recording", type=Path)
    e.add_argument("--manifest", type=Path, required=True)
    e.add_argument("--name", choices=tuple(RECORDS), required=True)
    e.add_argument("--axis", type=int, default=2, help="0 X, 1 Y, 2 Z (default, vertical)")
    a = parser.parse_args()
    if a.command == "write":
        folders = {k: getattr(a, k) for k in RECORDS if getattr(a, k)}
        if not folders:
            parser.error("Name at least one data set")
        made = write(a.out, folders, peak_g=a.peak_g, moving_kg=a.moving_kg, range_g=a.range_g,
                     response=ms.read_response(a.response) if a.response else None)
        for p in made:
            print(f"{p['name']}.wav: {len(p['records'])} records, {p['seconds']:.0f} s, {p['licence']}")
        return
    from inputs import load
    playlist = next((p for p in json.loads(a.manifest.read_text(encoding="utf-8"))["playlists"]
                     if p["name"] == a.name), None)
    if playlist is None:
        parser.error(f"{a.name} is not in the manifest")
    report(compare(load(a.recording, axis=a.axis), playlist))


if __name__ == "__main__":
    main()
