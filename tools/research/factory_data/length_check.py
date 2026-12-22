"""How much of the silence on the factory records comes from their length?

    python -I length_check.py <docs/lokal/datasets>

Laboratory records, full (at most 10.65 s) and cut into pieces of 53, 37 and
22 revolutions, the length of the records of cases 5, 4 and 11. Same rule
(`planned`). Up to four pieces per record. Writes results/length_check.csv
and length_summary.csv.
"""
from collections import defaultdict
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import chain                            # noqa: E402
from chain import analysis, rd          # noqa: E402
from run_records import windows, write  # noqa: E402
from common import wilson               # noqa: E402


def records(data):
    for r in chain.load_hust(data):
        if r["kind"] in ("N", "I", "O"):
            yield "HUST", r["bearing"] + r["kind"], r["id"], r["parts"], r["orders"], r["x"], r["fs"], r["rpm"]
    for p in sorted((Path(data)/"uored-v5").rglob("H_*_0.mat")) + sorted((Path(data)/"uored-v5").rglob("[IOBC]_*_0.mat")):
        r = rd.load_uored(p)
        yield "UORED", r["bearing"], p.stem, (), analysis.orders(r["geometry"]), r["x"], r["fs"], r["rpm"]
    r = rd.load_cwru(Path(data)/"cwru"/"98.mat")
    yield "CWRU", "98", "98", (), analysis.orders(r["geometry"]), r["x"], r["fs"], r["rpm"]
    for r in chain.load_upm(data):
        if r["kind"] in ("EE", "OR", "IR") and r["level"] != "F4":
            yield "Madrid", r["kind"] + r["level"], r["id"], r["parts"], r["orders"], r["x"], r["fs"], r["rpm"]


def main(data):
    rows = []
    for name, bearing, rid, parts, orders, x, fs, rpm in records(data):
        x = windows(x, fs)[0]
        for revs in (0, 53, 37, 22):
            n = round((revs*60/rpm + 2*rd.TRIM + .01)*fs) if revs else len(x)
            pieces = [x[i:i+n] for i in range(0, len(x)-n+1, n)][:4]
            for i, piece in enumerate(pieces):
                m = chain.measure(piece, fs, rpm, orders)
                if m["state"] != "ok" or m["usable"]:
                    continue
                named = [k for k in chain.RACES if m[f"remove_suspect_{k}"]]
                rows.append(dict(set=name, bearing=bearing, id=rid, revolutions=revs or "full", piece=i,
                                 healthy=int(not parts), parts=" ".join(parts), named=" ".join(named),
                                 max_race_db=max(m[f"remove_db_{k}"] for k in chain.RACES),
                                 hit=int(bool(named) if not parts else parts[0] in named)))
    write(chain.HERE/"results"/"length_check.csv", rows)
    groups = defaultdict(list)
    for r in rows:
        groups[r["set"], "race alarm on healthy" if r["healthy"] else "damaged race named", r["revolutions"]].append(r)
    out = []
    for (name, what, revs), rs in groups.items():
        k, n = sum(r["hit"] for r in rs), len(rs)
        out.append(dict(set=name, what=what, revolutions=revs, bearings=len({r["bearing"] for r in rs}), pieces=n, hit=k,
                        pct=round(100*k/n, 1), ci_low=round(wilson(k, n)[0], 1), ci_high=round(wilson(k, n)[1], 1)))
    write(chain.HERE/"results"/"length_summary.csv", out)
    for r in out:
        print(*r.values())


if __name__ == "__main__":
    main(sys.argv[1])
