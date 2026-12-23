"""Golden fixture for the healthy reference in C++ (main/bearing_reference.cpp).

    python bearing_reference_cases.py            writes tests/fixtures/bearing_reference.txt
    python bearing_reference_cases.py --check    compares only

The expected values come from the frozen Python rule: speed bands from Learner
in ../factory_data/evaluate_sca.py, spread and rise from relative_alarm.py.
They are computed here without rounding and must agree with
evaluate_sca.run_sequence(), the function behind the published tables, run
without the rejected records: there such a record can open a speed band, in
C++ only a usable one can.

Cases: three sequences of pulp mill scores (Lundstroem and O'Nils, CC BY 4.0,
derived values already in ../factory_data/results) and one synthetic sequence
for the limits. Format, one item per line:
    lines <count>
    <BPFO BPFI BSF FTF in dB over 1 micro-g>      for the spectra of fixtures/bearing/spectra.bin
    case <name> <cycles>
    <usable> <rpm> <rms> <4 line dB> <status> <band> <changed> <level high> <level low> <ratio> <4 rises>
status as in bearing_reference::Status. A missing value is "nan".
"""
import argparse
import math
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/"factory_data"), str(HERE.parent/"order_analysis")]
import numpy as np                      # noqa: E402
import bearing_core_cases               # noqa: E402
import evaluate_sca as sca              # noqa: E402
import relative_alarm as ra             # noqa: E402

KEYS = sca.KEYS
FIXTURE = HERE.parents[2]/"tests"/"fixtures"/"bearing_reference.txt"
RESULTS = HERE.parent/"factory_data"/"results"
LOW = sca.ext_checks.LIMITS["low_ratio"]
NOT_USABLE, NO_BAND, LEARNING, UNCONFIRMED = range(4)
SEQUENCES = (("node", "4", "test", "FS"), ("node", "5", "test", "DS"), ("lower", "1", "train", "DS"))


def synthetic():
    """Steady and scattered lines, both sides of a band edge, level low and doubled."""
    rng = random.Random(7)
    rows = []

    def add(rpm, rms, lines, usable=""):
        rows.append(dict(state="ok", reason="", usable=usable, rpm=f"{rpm:.6g}", rms=f"{rms:.6g}", fs="10000",
                         **{f"remove_line_{k}": f"{v:.3f}" for k, v in zip(KEYS, lines)}))

    def around(spread, up=(0, 0, 0, 0)):
        return [level + rng.gauss(0, s) + u for level, s, u in zip((60, 72.5, 48, 35), spread, up)]
    for i in range(12):
        add(1500, .5 + .01*(i % 3), around((.2, 6, 3, 0)))
    for up in (0, 3, 5, 5.5, 8, 20):
        add(1500, .5, [60+up, 72.5+up, 48-up, 35])
    for rpm in (1426, 1574, 1424, 1576):            # inside, inside, two new bands
        add(rpm, .5, around((.2, 6, 3, 0)))
    add(1500, .3, around((.2, 6, 3, 0)), usable="signal: single knock")
    for rms in (.149, .155, .99, 1.05, 3):          # low below 0.153, high from 1.02
        add(1500, rms, around((.2, 6, 3, 0)))
    for _ in range(10):
        add(1424, .8, around((1, 1, 1, 1)))
    add(1424, .8, around((1, 1, 1, 1), up=(0, 12, 0, 0)))
    add(1474, .8, around((1, 1, 1, 1)))             # fits both bands, the first one counts
    return rows


def sequence(name, case, file, side):
    return [r for r in sca.read(RESULTS/f"records_sca_{name}.csv") if (r["case"], r["file"], r["side"]) == (case, file, side)]


def published(rows):
    """run_sequence() over the usable rows. Its columns that play no role here are filled in."""
    blank = dict(case="", machine="", file="", side="", bearing="", damaged="", time="", label="0")
    for k in KEYS:
        for mode in ("keep", "remove"):
            blank.update({f"{mode}_suspect_{k}": "0", f"{mode}_db_{k}": "0", f"{mode}_owner_{k}": ""})
    return iter(sca.run_sequence([{**blank, **r} for r in rows if r["state"] == "ok" and not r["usable"]]))


def replay(name, rows):
    if len({r["fs"] for r in rows}) != 1:
        raise SystemExit(f"{name}: one sampling rate per case")
    learner, table = sca.Learner(), published(rows)
    out = [f"case {name} {len(rows)}"]
    for i, r in enumerate(rows):
        usable = r["state"] == "ok" and not r["usable"]
        rpm, rms = (float(r[k] or 0) if usable else 0. for k in ("rpm", "rms"))
        lines = [float(r[f"remove_line_{k}"]) if usable else 0. for k in KEYS]
        status, band, changed, high, low, ratio, rises = NOT_USABLE, -1, False, False, False, math.nan, [math.nan]*4
        if usable:
            for b in learner.bands:
                if abs(abs(rpm/b["rpm"]-1) - sca.BAND) < 1e-5:
                    raise SystemExit(f"{name} {i}: speed on the edge of a band")
            b = learner.band(r)
            band = next(j for j, other in enumerate(learner.bands) if other is b)
            reference = None if len(b["rms"]) < sca.LEARN else dict(
                ra.learn_reference([{k: dict(line_db=v) for k, v in zip(KEYS, s)} for s in b["scores"]],
                                   features=("line_db",)), rms=float(np.mean(b["rms"])))
            row = next(table)
            if reference is None:
                status = LEARNING
                b["scores"].append(lines)
                b["rms"].append(rms)
            else:
                status = UNCONFIRMED
                ratio = rms/reference["rms"]
                low, high = ratio < LOW, ratio >= sca.LEVEL
                if not low:
                    d = ra.DEFAULTS
                    found = ra.rise({k: dict(line_db=v) for k, v in zip(KEYS, lines)}, reference, d["feature"],
                                    d["mode"], d["spread_floor"])
                    rises = [found[k] for k in KEYS]
                    changed = max(rises) >= d["threshold"]
                near = [abs(v-ra.DEFAULTS["threshold"]) for v in rises] + [abs(ratio-LOW), abs(ratio-sca.LEVEL)]
                if min(v for v in near if v == v) < 1e-4:
                    raise SystemExit(f"{name} {i}: too close to a limit")
            agrees = (bool(row["learning"]) == (status == LEARNING) and bool(row["valid"]) == (not low)
                      and (status == LEARNING or low or (bool(row["changed"]) == changed
                           and bool(row["level"]) == high and row["rms_ratio"] == round(ratio, 3)
                           and all(abs(row[f"z_{k}"]-v) < 6e-4 for k, v in zip(KEYS, rises)))))
            if not agrees:
                raise SystemExit(f"{name} {i}: differs from run_sequence()")
        out.append(" ".join([str(int(usable)), f"{rpm:.9g}", f"{rms:.9g}", *(f"{v:.9g}" for v in lines), str(status),
                             str(band), *(str(int(v)) for v in (changed, high, low)), f"{ratio:.7g}",
                             *(f"{v:.7g}" for v in rises)]))
    return out


def spectrum_lines():
    out = []
    for c in bearing_core_cases.spectrum_cases():
        env = np.asarray(c["envelope"], "<f4").astype(float)
        found = ra.components(env, math.floor(1/c["step"] + .5), c["nominal"], c["repaired"])
        out.append(" ".join(f"{found[k]['line_db']:.3f}" for k in KEYS))
    return [f"lines {len(out)}", *out]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    args = parser.parse_args()
    lines = spectrum_lines()
    for name, *key in SEQUENCES:
        lines += replay("-".join(key), sequence(name, *key))
    lines += replay("synthetic", synthetic())
    text = ("\n".join(lines) + "\n").encode()
    if not args.check:
        FIXTURE.write_bytes(text)
    elif FIXTURE.read_bytes().replace(b"\r\n", b"\n") != text:
        raise SystemExit("not current: " + FIXTURE.name)
    print(f"{FIXTURE.name}: {len(text)/1024:.0f} KiB")


if __name__ == "__main__":
    main()
