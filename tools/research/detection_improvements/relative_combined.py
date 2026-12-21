"""Combined stack: the frozen relative verdict on top of the other analysts'
chains (whole-order notch, envelope mean removed, unusable-cycle rejection).

    python -I relative_combined.py build --cache <record cache> --out <file outside Git>
    python -I relative_combined.py report --cycles <that file>

Same protocol as relative_protocol.py (same learning and scored cycles, same
sub-windows for UORED and CWRU). Nothing is tuned here: the verdict is the
"final" entry of results/relative_frozen.json, the notch is
rules_variant.RECOMMENDED, the envelope chain is
features_chain.analyse_v2(tsa="envelope"), the rejection is
ext_checks.usable_cycle with its LIMITS.

Chains (pattern suspects and line features per cycle):
    r    package R on the unchanged envelope order spectrum
    n    notch + sideband fold (indicators_r2, RECOMMENDED) on that spectrum
    t    package R on the spectrum of the envelope without its per-revolution mean
    nt   notch + fold on that spectrum
The reference of a cycle is always learned from the same chain's features of
its learning cycles ("mixed" in the report shows what happens otherwise).

Paderborn numbers are CC BY-NC 4.0 (non-commercial): clarify with KAt before
product use.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import math
from pathlib import Path
import pickle
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import analysis, fmt_summary, np, outcome, paired, rd, summarise    # noqa: E402
import ext_checks                                                              # noqa: E402
import features_chain                                                          # noqa: E402
import relative_alarm as ra                                                    # noqa: E402
import relative_protocol as rp                                                 # noqa: E402
import rules_variant                                                           # noqa: E402
from relative_features import SUB, band_db                                     # noqa: E402

RESULTS = HERE/"results"
CHAINS = ("r", "n", "t", "nt")
LABEL = {"Paderborn": "Paderborn (CC BY-NC)"}
KEEP = ("id", "dataset", "bearing", "condition", "measurement", "split", "expected",
        "fault_type", "rpm")


def notch_components(envelope, rev, nominal, geometry):
    """components() of relative_alarm for the notch rules: scores, suspects
    and owners from indicators_r2, the line amplitude from its masked search."""
    detail = {}
    scored = rules_variant.indicators_r2(envelope, rev, nominal, geometry, detail=detail,
                                         **rules_variant.RECOMMENDED)
    out = {}
    for key in nominal:
        f = detail["found"][key]
        peak = max(f["peak"], 1e-12)
        out[key] = dict(scored[key], own_db=round(f["score_db"], 3),
                        line_db=round(20*math.log10(peak/ra.LINE_REF_G), 3),
                        at=f["at"], owner=detail["owners"].get(key))
    return out


def one_cycle(meta, sub, x, pulses):
    geometry = meta["geometry"]
    nominal = analysis.orders(geometry)
    x = np.asarray(x, float)
    out = dict({k: meta[k] for k in KEEP}, sub=sub, band_db=band_db(x),
               rms=float(np.sqrt(np.mean((x - x.mean())**2))),
               reasons=ext_checks.usable_cycle(x, analysis.FS, pulses), comp=None,
               chains={c: None for c in CHAINS})
    plain = analysis.analyse(x, pulses, 1, geometry=geometry)["spectrum"]
    tsa = features_chain.analyse_v2(x, pulses, 1, geometry=geometry, tsa="envelope")["spectrum"]
    for name, s in (("r", plain), ("t", tsa)):
        if not s:
            continue
        env, rev = np.asarray(s["envelope_g"]), round(1/s["step"])
        out["chains"][name] = ra.components(env, rev, nominal)
        out["chains"]["n" if name == "r" else "nt"] = notch_components(env, rev, nominal, geometry)
    out["comp"] = out["chains"]["r"]
    return out


def one_record(path):
    meta = json.loads(Path(path).read_text())
    with np.load(Path(path).with_suffix(".npz")) as z:
        x, pulses = z["x"].astype(float), z["pulses"].astype(float)
    out = [one_cycle(meta, None, x, pulses)]
    if meta["dataset"] in ("UORED", "CWRU"):
        n = len(x)//SUB
        out += [one_cycle(meta, i, x[i*n:(i+1)*n], rd.uniform(n, meta["rpm"])) for i in range(SUB)]
    return out


def build(cache, out):
    paths = [str(p) for p in sorted(Path(cache).glob("*.json"))]
    with ProcessPoolExecutor(3) as pool:
        cycles = [c for part in pool.map(one_record, paths, chunksize=4) for c in part]
    with open(out, "wb") as f:
        pickle.dump(cycles, f)
    print(len(cycles), "cycles;", sum(c["chains"]["r"] is None for c in cycles), "invalid;",
          sum(bool(c["reasons"]) for c in cycles), "with a rejection reason before the level rule")


# ---------------------------------------------------------------- report
def variants(frozen):
    part = frozen["final"]["part"]
    return [("A package R absolute", "r", "r", None, False),
            ("B notch absolute", "n", "n", None, False),
            ("C envelope mean removed absolute", "t", "t", None, False),
            ("D notch + rise and pattern", "n", "n", part, False),
            ("E envelope mean removed + rise and pattern", "t", "t", part, False),
            ("F notch + envelope mean removed + rise and pattern", "nt", "nt", part, False),
            ("G rejection + F", "nt", "nt", part, True),
            ("(package R + rise and pattern, for comparison)", "r", "r", part, False),
            ("(mixed: notch cycles against a package R reference)", "n", "r", part, False),
            ("(mixed: envelope-mean-removed cycles against a package R reference)", "t", "r", part, False)]


def rejected(c, refc):
    """usable_cycle reasons of a scored cycle, with the level rule against
    the median RMS of its (usable) learning cycles."""
    reasons = list(c["reasons"])
    levels = [r["rms"] for r in refc if not r["reasons"]]
    if levels and c["rms"] < ext_checks.LIMITS["low_ratio"]*float(np.median(levels)):
        reasons.append("signal: far below the learned level")
    return reasons


def evaluate(items, chain, ref_chain, spec, reject, label):
    rows = []
    for c, refc in items:
        row = dict(id=f"{c['id']}#{c['sub']}", dataset=label, fault_type=c["fault_type"])
        comp = c["chains"][chain]
        if comp is None or (reject and rejected(c, refc)):
            rows.append(dict(row, outcome="invalid"))
            continue
        if spec is None:
            suspects = [k for k in ra.KEYS if comp[k]["suspect"]]
        else:
            learn = [r["chains"][ref_chain] for r in refc
                     if r["chains"][ref_chain] is not None and not (reject and r["reasons"])]
            ref = ra.learn_reference(learn) if learn else None
            suspects = ra.verdict(comp, ref, **spec)["suspects"]
        rows.append(dict(row, outcome=outcome(suspects, c["expected"])))
    return rows


def report(cycles_path):
    cycles = rp.load(cycles_path)
    frozen = json.loads((RESULTS/"relative_frozen.json").read_text())
    out, lines = [], []
    for part in ("tune", "test"):
        base = {}
        for name, chain, ref_chain, spec, reject in variants(frozen):
            total = dict(hn=0, false=0, n=0, found=0, alone=0, wrong=0, missed=0, invalid=0,
                         better=0, worse=0)
            cells = []
            for proto in rp.MAIN:
                items = rp.items(cycles, proto, part)
                if not items:
                    continue
                rows = evaluate(items, chain, ref_chain, spec, reject, LABEL.get(proto, proto))
                if name.startswith("A "):
                    base[proto] = rows
                change = paired(base[proto], rows)
                h = d = None
                for s in summarise(rows):
                    out.append(dict(variant=name, part=part, **s, better=change.get("better", 0),
                                    worse=change.get("worse", 0), same=change.get("same", 0)))
                    total["invalid"] += s["invalid"]
                    if s["fault_type"] == "healthy":
                        total["hn"] += s["valid"]
                        total["false"] += s["false"]
                    else:
                        for k in ("found", "alone", "wrong", "missed"):
                            total[k] += s[k]
                        total["n"] += s["valid"]
                total["better"] += change.get("better", 0)
                total["worse"] += change.get("worse", 0)
                hs = [s for s in summarise(rows) if s["fault_type"] == "healthy"]
                ds = [s for s in summarise(rows) if s["fault_type"] != "healthy"]
                cells.append(f"{proto[:5]} {sum(s['false'] for s in hs)}/{sum(s['valid'] for s in hs)} "
                             f"{sum(s['found'] for s in ds)}/{sum(s['valid'] for s in ds)}"
                             f"(a{sum(s['alone'] for s in ds)} w{sum(s['wrong'] for s in ds)})")
            lines.append(f"{part} {name[:52]:52} false {total['false']:2}/{total['hn']:2} found "
                         f"{total['found']:3}/{total['n']:3} alone {total['alone']:3} wrong {total['wrong']:2} "
                         f"missed {total['missed']:2} invalid {total['invalid']:2} better {total['better']:3} "
                         f"worse {total['worse']:3} | " + " | ".join(cells))
    import csv
    with open(RESULTS/"relative_combined.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(out[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    print("\n".join(lines))
    # which cycles the rejection removes
    for part in ("tune", "test"):
        for proto in rp.MAIN:
            for c, refc in rp.items(cycles, proto, part):
                r = rejected(c, refc) if c["chains"]["r"] is not None else ["chain: invalid"]
                if r:
                    print("rejected:", part, proto, c["id"], c["sub"], c["fault_type"], r)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("command", choices=("build", "report"))
    p.add_argument("--cache")
    p.add_argument("--out")
    p.add_argument("--cycles")
    a = p.parse_args()
    if a.command == "build":
        build(a.cache, a.out)
    else:
        report(a.cycles)


if __name__ == "__main__":
    main()
