"""What do rolling element faults show? Question 4 of PROTOCOL.md.

    python -I ball_patterns.py <docs/lokal/datasets> tune      description, tuning records only
    python -I ball_patterns.py <docs/lokal/datasets> test      the untouched records (once, after the freeze)

Per record and band: contrast in dB at 1x, 2x and 4x the spin order (tabulated
and with the order free within +-6 %), at the cage sidebands of 2x and at the
cage order. Bands above 4.9 kHz are moved down in frequency, which keeps the
envelope; the node cannot measure all of them. The shaft-locked part is
removed as in the planned rules. Writes results/ball_patterns_<part>.csv.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np                      # noqa: E402
import chain                            # noqa: E402
from chain import analysis, rd          # noqa: E402
from common import UORED_TEST           # noqa: E402
from run_records import windows, write  # noqa: E402

BANDS = ((2000, 4000), (500, 2000), (4000, 6000), (6000, 8000), (8000, 10000), (10000, 12000), (14000, 16000))
HUST_TUNE = ("6204", "6205", "6207")


def records(data, part, kinds=("ball", "healthy")):
    """dict(set, bearing, id, kind, x, fs, orders, rpm or edges)."""
    data = Path(data)
    letter = dict(ball="B", healthy="H", outer="O", inner="I")
    for kind in kinds:
        for p in sorted((data/"ottawa-v2").glob(f"{letter[kind]}-*.mat")):
            if (p.stem[-1] == "3") == (part == "test"):
                r = rd.load_ottawa(p)
                yield dict(set="Ottawa", bearing=p.stem[0], id=p.stem, kind=kind, x=r["x"], fs=r["fs"], rec=r,
                           orders=analysis.orders(r["geometry"]), rpm=r["rpm"])
        for p in sorted((data/"uored-v5").rglob("*.mat")):
            bits = p.stem.split("_")
            if len(bits) != 3 or (int(bits[1]) in UORED_TEST) != (part == "test"):
                continue
            is_healthy = bits[2] == "0"
            if (kind == "healthy") != is_healthy or (kind != "healthy" and bits[0] != letter[kind]):
                continue
            r = rd.load_uored(p)
            yield dict(set="UORED", bearing=r["bearing"], id=p.stem, kind=kind, x=r["x"], fs=r["fs"], rec=None,
                       orders=analysis.orders(r["geometry"]), rpm=r["rpm"])
        for r in chain.load_hust(data):
            if (r["bearing"] in HUST_TUNE) == (part == "tune") and r["kind"] == dict(letter, healthy="N")[kind]:
                yield dict(set="HUST", bearing=r["bearing"] + r["kind"], id=r["id"], kind=kind, x=r["x"],
                           fs=r["fs"], rec=None, orders=r["orders"], rpm=r["rpm"])
        if part == "test":
            names = {"ball": ("223", "3007"), "healthy": ("98",), "outer": ("131", "235", "145"), "inner": ("106", "210")}
            for n in names[kind]:
                r = rd.load_cwru(data/"cwru"/f"{n}.mat")
                yield dict(set="CWRU", bearing=n, id=n, kind=kind, x=r["x"], fs=r["fs"], rec=None,
                           orders=analysis.orders(r["geometry"]), rpm=r["rpm"])
            for r in chain.load_upm(data):
                if r["kind"] == dict(ball="RE", healthy="EE", outer="OR", inner="IR")[kind]:
                    yield dict(set="Madrid", bearing=r["kind"] + r["level"], id=r["id"], kind=kind, x=r["x"],
                               fs=r["fs"], rec=None, orders=r["orders"], rpm=r["rpm"])


def envelope(r, band=(2000, 4000), whole="remove"):
    x = windows(r["x"], r["fs"])[0]
    if band[1] <= 4900:
        y, limits = rd.to_node_rate(x, r["fs"]), band
    else:
        y, limits = rd.shifted(x - x.mean(), r["fs"], band)
    pulses = rd.encoder(r["rec"], len(y), 1) if r["rec"] is not None else None
    res = chain.analyse(y, r["rpm"], r["orders"], limits, whole, pulses)
    return chain.spectrum(res) if res["spectrum"] else None


def level(env, axis, rev, order, reach=0.):
    """Contrast at an order; with reach the largest one over shifted orders."""
    if reach == 0:
        c = analysis.contrast(env, axis, rev, order)
        return c["score_db"], c["at"]
    best = (0., order)
    for o in np.arange(order*(1-reach), order*(1+reach), 1/rev):
        c = analysis.contrast(env, axis, rev, o)
        best = max(best, (c["score_db"], c["at"]))
    return best


def main(data, part):
    rows = []
    for r in records(data, part):
        for band in BANDS:
            if band[1] > .45*r["fs"]:
                continue
            e = envelope(r, band)
            if e is None:
                continue
            env, rev = e
            axis = np.arange(len(env))/rev
            b, f = r["orders"]["BSF"], r["orders"]["FTF"]
            row = dict(set=r["set"], bearing=r["bearing"], id=r["id"], kind=r["kind"], band=f"{band[0]}-{band[1]}", revolutions=rev)
            for k in (1, 2, 4):
                row[f"spin{k}"] = round(level(env, axis, rev, k*b)[0], 1)
                v, at = level(env, axis, rev, k*b, .06)
                row[f"spin{k}_free"], row[f"spin{k}_off_pct"] = round(v, 1), round(100*(at/(k*b)-1), 1)
            for name, o in (("side_low", 2*b-f), ("side_high", 2*b+f), ("side1_low", b-f), ("side1_high", b+f), ("cage", f)):
                row[name] = round(level(env, axis, rev, o)[0], 1)
            rows.append(row)
        print(r["id"], flush=True, file=sys.stderr)
    write(chain.HERE/"results"/f"ball_patterns_{part}.csv", rows)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
