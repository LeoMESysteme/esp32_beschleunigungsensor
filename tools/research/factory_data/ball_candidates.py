"""The three candidate rules of the protocol log, on the tuning records.

    python -I ball_candidates.py       reads results/ball_patterns_tune.csv
"""
from collections import defaultdict
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_sca import HERE, read, write      # noqa: E402

LOW = ("500-2000", "2000-4000", "4000-6000")


def verdicts(bands):
    n = {k: float(v) for k, v in bands["2000-4000"].items() if k[:4] in ("spin", "side", "cage")}
    return dict(hint=max(n["spin1"], n["spin2"]) >= 16,
                K1=n["spin2"] >= 16 and (min(n["side_low"], n["side_high"]) >= 10 or n["cage"] >= 16),
                K2=max(n["spin1_free"], n["spin2_free"]) >= 16,
                K3=all(float(bands[b]["spin2"]) >= 16 for b in LOW))


def main():
    records = defaultdict(dict)
    for r in read(HERE/"results"/"ball_patterns_tune.csv"):
        records[r["set"], r["kind"], r["bearing"], r["id"]][r["band"]] = r
    hits = defaultdict(lambda: defaultdict(list))
    for (name, kind, bearing, _), bands in records.items():
        for rule, v in verdicts(bands).items():
            hits[rule, name, kind][bearing].append(v)
    rows = []
    for (rule, name, kind), per in hits.items():
        n = sum(len(v) for v in per.values())
        rows.append(dict(rule=rule, set=name, kind=kind, bearings=len(per),
                         bearings_hit=sum(sum(v) >= len(v)/2 for v in per.values()), records=n,
                         records_hit=sum(sum(v) for v in per.values())))
    for rule in ("hint", "K1", "K2", "K3"):
        ball = [r for r in rows if r["rule"] == rule and r["kind"] == "ball"]
        quiet = [r for r in rows if r["rule"] == rule and r["kind"] == "healthy"]
        print(rule, "ball bearings", sum(r["bearings_hit"] for r in ball), "of", sum(r["bearings"] for r in ball),
              "| healthy records", sum(r["records_hit"] for r in quiet), "of", sum(r["records"] for r in quiet),
              {r["set"]: f"{r['records_hit']}/{r['records']}" for r in ball}, {r["set"]: f"{r['records_hit']}/{r['records']}" for r in quiet})
    write(HERE/"results"/"ball_candidates.csv", rows)


if __name__ == "__main__":
    main()
