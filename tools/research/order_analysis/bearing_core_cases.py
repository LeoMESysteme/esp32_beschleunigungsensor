"""Golden fixtures for the C++ bearing core (main/bearing.cpp).

    python bearing_core_cases.py            writes tests/fixtures/bearing/
    python bearing_core_cases.py --check    compares them with a fresh run

signals.bin holds simulated acceleration and pulse times, spectra.bin the
envelope spectra of rule_cases.json and examples/. The CSV files hold what
analysis.py says about them, with whole_orders="remove" for the signals.
The file layout is described in tools/bearing_cases.hpp.
"""
import argparse
import json
import math
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python -I leaves the script folder off sys.path

import numpy as np                                                  # noqa: E402
from analysis import (EVIDENCE_DB, FS, GEOMETRY, SHAFT, SUSPECT_DB, analyse,  # noqa: E402
                      indicators, orders)
from signals import impacts, simulate                               # noqa: E402

FIXTURES = HERE.parents[2] / "tests" / "fixtures" / "bearing"
KEYS = ("BPFO", "BPFI", "BSF", "FTF")
STATES = ("ok", "degraded", "invalid")
LSB = .122e-3       # g per count at +-4 g, as IIS3DWB
MARGIN_DB = .1      # score tolerance of tests/bearing_test.cpp
WINDOW = 106496     # samples of one cycle

G6203 = dict(balls=8, ball_mm=6.75, pitch_mm=28.55, angle_deg=0)
G6205 = dict(balls=9, ball_mm=7.94, pitch_mm=39.04, angle_deg=0)
ER16K = dict(balls=9, ball_mm=7.94, pitch_mm=38.52, angle_deg=0)
ANGULAR = dict(balls=13, ball_mm=9, pitch_mm=52, angle_deg=25)


def fault(geometry, key, zone=None):
    """Arguments of signals.simulate() for one damaged component."""
    o = orders(geometry)
    if key == "BSF":        # hits both races in one spin
        return dict(order=2*o["BSF"], hits=(1, .5), zone=(o["FTF"], zone) if zone else None)
    return dict(order=o[key], zone=(1, zone) if zone else None)


def case(name, x, pulses, ppr, geometry=GEOMETRY, band=(2000, 4000), kind=0):
    if kind == 0:
        counts = np.clip(np.round(np.asarray(x)/LSB), -32768, 32767).astype("<i2")
        x = counts.astype(np.float32)*np.float32(LSB)
    else:
        counts = np.asarray(x, "<f4")
        x = counts
    return dict(name=name, kind=kind, counts=counts, x=x.astype(float),
                pulses=np.asarray(pulses, "<f8"), ppr=ppr, geometry=geometry, band=band)


def silent(name, n, pulses, ppr=12, geometry=GEOMETRY):
    return case(name, np.zeros(n), pulses, ppr, geometry, kind=2)


def signal_cases():
    def sim(name, geometry, key, seconds, rpm0, rpm1, ppr, seed, *, zone=None, **more):
        what = fault(geometry, key, zone) if key else dict(order=None)
        x, p = simulate(what.pop("order"), seconds, rpm0, rpm1, ppr, seed, **what, **more)
        return case(name, x, p, ppr, geometry)

    yield sim("healthy", GEOMETRY, None, 4, 1500, 1500, 12, 1)
    yield sim("healthy 6203 ramp", G6203, None, 4, 1200, 1800, 4, 2)
    yield sim("BPFO", GEOMETRY, "BPFO", 4, 1500, 1500, 12, 3, slip=.01, amplitude=.1)
    yield sim("BPFI load zone", GEOMETRY, "BPFI", 4, 1500, 1500, 12, 4, zone=180, slip=-.01,
              amplitude=.1)
    yield sim("BSF", GEOMETRY, "BSF", 4, 1500, 1500, 12, 5, slip=.016, amplitude=.1)
    yield sim("FTF", GEOMETRY, "FTF", 4, 1500, 1500, 12, 6, amplitude=.3)
    yield sim("BPFO 6205", G6205, "BPFO", 4, 1772, 1772, 1, 7, slip=-.012, amplitude=.06,
              pulse_offset=.3)
    yield sim("BPFI 6205 load zone", G6205, "BPFI", 4, 1772, 1772, 1, 8, zone=120, slip=.008,
              amplitude=.12)
    yield sim("BPFO ER16K rising", ER16K, "BPFO", 4, 1050, 1950, 8, 9, slip=.01, amplitude=.1)
    yield sim("BPFI angular falling", ANGULAR, "BPFI", 4, 1950, 1200, 12, 10, zone=180,
              amplitude=.12)
    yield sim("BSF 6203 load zone", G6203, "BSF", 4, 1500, 1700, 12, 11, zone=180, amplitude=.2)
    yield sim("FTF angular", ANGULAR, "FTF", 4, 1500, 1500, 12, 12, amplitude=.3)
    yield sim("weak BPFO", GEOMETRY, "BPFO", 4, 1500, 1500, 12, 23, slip=.004, amplitude=.012)
    yield sim("BPFO at 120 rpm", GEOMETRY, "BPFO", WINDOW/FS, 120, 120, 12, 14, slip=.005,
              amplitude=.15)
    yield sim("BPFO at 4000 rpm", GEOMETRY, "BPFO", 2, 4000, 4000, 2, 15, slip=.01, amplitude=.1)
    yield sim("steep ramp, one pulse per turn", GEOMETRY, "BPFO", 4, 840, 360, 1, 16, slip=.016,
              amplitude=.1, pulse_offset=.4)
    x, p = simulate(3.6, 4, 1500, 1500, 12, 17, slip=.01, amplitude=.1)
    yield case("BPFO, one pulse missing", x, np.delete(p, 500), 12)
    x, p = simulate(5.4, 4, 1300, 1700, 12, 18, slip=.01, amplitude=.1)
    yield case("BPFI, five pulses missing", x, np.delete(p, [77, 200, 431, 700, 1010]), 12)
    x, p = simulate(3.6, 4, 1050, 1950, 12, 19, slip=.016, amplitude=.1)
    x += impacts(5.4, 4, 1050, 1950, slip=-.01, amplitude=.1, zone=(1, 180), seed=19)
    yield case("BPFO and BPFI", x, p, 12)
    # A 100 Hz mains line is order 4 at 1500 rpm, beside twice the spin order.
    t = np.arange(4*FS)/FS
    x = (.1 + .05*np.cos(2*np.pi*100*t))*np.sin(2*np.pi*3000*t) \
        + np.random.default_rng(20).normal(0, .03, len(t))
    yield case("mains line on order 4", x, np.arange(0, 4, 1/25), 1, G6203)
    # Gravity on the axis, and pulses that start before and end after the window.
    x, p = simulate(3.6, 4.2, 1500, 1500, 12, 21, amplitude=.1)
    p = p - .1
    yield case("1 g offset, pulses beyond the window", 1 + x[1000:41000],
               p[(p > -1/300) & (p < 4 + 1/300)], 12)

    even = np.arange(600)/300       # 1500 rpm, 12 pulses per turn, 2 s
    yield silent("silence", 20000, even)
    yield silent("invalid: nine pulses", 20000, even[:9])
    yield silent("invalid: pulses backwards", 20000, even[::-1])
    yield silent("invalid: pulses end early", 20000, even[:80])
    yield silent("invalid: two neighbours missing", 20000, np.delete(even, [20, 21]))
    yield silent("invalid: missing pulse at the edge", 20000, np.delete(even, 1))
    yield silent("invalid: one early pulse", 20000, np.r_[even[:300], even[300] - .001, even[301:]])
    yield silent("invalid: too many missing", 20000, np.delete(even, np.arange(10, 590, 25)))
    step = np.r_[0, np.cumsum(np.r_[np.full(300, 1/300), np.full(300, 1/400)])]
    yield silent("invalid: speed step", 17500, step[step <= 1.75])
    yield silent("invalid: 15 revolutions", 6200, np.arange(0, .62, 1/300))
    yield silent("invalid: 999 samples", 999, even[:30])
    _, p = simulate(None, 6, 300, 900, 12, 22)
    yield silent("invalid: speed range", 60000, p)


def spectrum_cases():
    """Spectra whose expected indicators come from the contract examples."""
    for r in json.loads((HERE/"rule_cases.json").read_text(encoding="utf-8")):
        yield dict(name="rule " + r["name"], step=r["step"], envelope=r["envelope_g"], repaired=0,
                   nominal=orders(r["geometry"]))
    for path in sorted((HERE/"examples").glob("*.json")):
        r = json.loads(path.read_text(encoding="utf-8"))
        if r["spectrum"]:
            yield dict(name="example " + path.stem, step=r["spectrum"]["step"],
                       envelope=r["spectrum"]["envelope_g"], repaired=r["quality"]["repaired"],
                       nominal={k: c["order"] for k, c in r["components"].items()})


def owner_number(owners, key):
    if key not in owners:
        return -1
    return 4 if owners[key] == SHAFT else KEYS.index(owners[key])


def expect(c):
    """What the prototype says about a signal case."""
    r = analyse(c["x"], c["pulses"], c["ppr"], geometry=c["geometry"], band=c["band"],
                whole_orders="remove")
    row = dict(name=c["name"], state=STATES.index(r["quality"]["state"]),
               reason=r["quality"]["reason"], rpm=r["speed_rpm"] or 0,
               repaired=r["quality"]["repaired"], revolutions=0, components=r["components"],
               owners={})
    if r["spectrum"]:
        row["revolutions"] = math.floor(1/r["spectrum"]["step"] + .5)
        indicators(r["spectrum"]["envelope_g"], row["revolutions"],
                   {k: v["order"] for k, v in r["components"].items()}, row["repaired"],
                   owners_out=row["owners"])
    return row


def near_limit(row):
    return [k for k, c in row["components"].items() if c["score_db"] is not None
            and min(abs(c["score_db"]-SUSPECT_DB), abs(c["score_db"]-EVIDENCE_DB)) <= MARGIN_DB]


HEADER = ",".join(["name", "state", "reason", "rpm", "repaired", "revolutions"]
                  + [f"{k}_{f}" for k in KEYS
                     for f in ("order", "score_db", "confidence", "suspect", "owner")])


def csv_line(row):
    fields = [row["name"].replace(",", ";"), row["state"], row["reason"], repr(float(row["rpm"])),
              row["repaired"], row["revolutions"]]
    for key in KEYS:
        c = row["components"][key]
        fields += [c["order"], c["score_db"] or 0, c["confidence"] or 0, int(bool(c["suspect"])),
                   owner_number(row["owners"], key)]
    return ",".join(str(f) for f in fields)


def pack_signals(cases):
    out = [b"BRG1", struct.pack("<I", len(cases))]
    for c in cases:
        g = c["geometry"]
        out.append(struct.pack("<IIiii6d", len(c["x"]), len(c["pulses"]), c["kind"], c["ppr"],
                               g["balls"], LSB, g["ball_mm"], g["pitch_mm"], g["angle_deg"],
                               *c["band"]))
        if c["kind"] != 2:
            out.append(c["counts"].tobytes())
        out.append(c["pulses"].tobytes())
    return b"".join(out)


def build():
    """{file name: bytes} of the fixture folder."""
    cases = list(signal_cases())
    rows = [expect(c) for c in cases]
    for row in rows:
        if near_limit(row):
            raise SystemExit(f"{row['name']}: {near_limit(row)} too close to a limit, "
                             "choose another case")
    files = {"signals.bin": pack_signals(cases),
             "signals.csv": "\n".join([HEADER] + [csv_line(r) for r in rows] + [""]).encode()}
    spectra = list(spectrum_cases())
    blob, lines = [b"BRS1", struct.pack("<I", len(spectra))], [HEADER]
    for c in spectra:
        rev = math.floor(1/c["step"] + .5)
        owners = {}
        scored = indicators(c["envelope"], rev, c["nominal"], c["repaired"], owners_out=owners)
        blob.append(struct.pack("<III4d", len(c["envelope"]), rev, c["repaired"],
                                *(c["nominal"][k] for k in KEYS)))
        blob.append(np.asarray(c["envelope"], "<f4").tobytes())
        lines.append(csv_line(dict(
            name=c["name"], state=0, reason="", rpm=0, repaired=c["repaired"], revolutions=rev,
            owners=owners, components={k: dict(order=c["nominal"][k], **scored[k]) for k in KEYS})))
    files["spectra.bin"] = b"".join(blob)
    files["spectra.csv"] = "\n".join(lines + [""]).encode()
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    args = parser.parse_args()
    stale = []
    for name, data in build().items():
        path = FIXTURES/name
        if args.check:
            if not path.exists() or path.read_bytes() != data:
                stale.append(name)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        print(f"{name}: {len(data)/1024:.0f} KiB")
    if stale:
        raise SystemExit("not current: " + ", ".join(stale))


if __name__ == "__main__":
    main()
