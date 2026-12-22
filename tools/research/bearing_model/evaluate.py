"""Part A tables from the injected rows. Run: python evaluate.py RESULTS_FOLDER"""
from collections import defaultdict
import csv
import math
from pathlib import Path
import sys

import numpy as np

KEYS = ("BPFO", "BPFI", "BSF", "FTF")
PART = {"outer": "BPFO", "inner": "BPFI", "ball": "BSF"}


def wilson(k, n, z=1.96):
    p = k/n
    c, h = (p+z*z/(2*n))/(1+z*z/n), z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
    return round(100*max(0, c-h), 1), round(100*min(1, c+h), 1)


def main(folder):
    folder = Path(folder)
    out, healthy_out = [], []
    for shape in ("simple", "model"):
        rows = list(csv.DictReader(open(folder/f"injected-{shape}.csv", encoding="utf-8")))
        for r in rows:
            r["parts"] = set(filter(None, r["suspects"].split("+")))
        clean = {(r["host"], r["rule"]): r for r in rows if not r["fault"]}
        # Two-step rule: median and spread of ten healthy measurements of the same condition.
        ref = defaultdict(list)
        for (host, rule), r in clean.items():
            if r["dataset"] == "Paderborn" and int(r["measurement"]) <= 10 and r["state"] == "ok":
                ref[r["condition"], rule].append([float(r[f"{k}_db"]) for k in KEYS])
        level = {c: (np.median(v, 0), np.maximum(2, 1.4826*np.median(abs(np.array(v)-np.median(v, 0)), 0))) for c, v in ref.items()}

        def two_step(r):
            m, s = level[r["condition"], r["rule"]]
            rose = {k for i, k in enumerate(KEYS) if (float(r[f"{k}_db"])-m[i])/s[i] >= 2.5}
            return r["parts"] & rose

        test = [r for r in rows if not (r["dataset"] == "Paderborn" and int(r["measurement"]) <= 10)]
        for rule in ("keep", "remove", "two-step"):
            base = "remove" if rule == "two-step" else rule
            named = two_step if rule == "two-step" else (lambda r: r["parts"])
            mine = [r for r in test if r["rule"] == base and r["state"] == "ok" and (rule != "two-step" or r["dataset"] == "Paderborn")]
            if shape == "simple":
                for d in ("CWRU", "Ottawa", "UORED", "Paderborn"):
                    h = [r for r in mine if r["dataset"] == d and not r["fault"]]
                    if h:
                        healthy_out.append(dict(dataset=d, rule=rule, healthy=len(h), any_suspect=sum(bool(named(r)) for r in h),
                                                **{f"{k}_named": sum(k in named(r) for r in h) for k in KEYS}))
            groups = defaultdict(list)
            for r in mine:
                if r["fault"]:
                    groups[r["dataset"], r["fault"], int(r["level_db"])].append(r)
            for (d, fault, db), g in sorted(groups.items()):
                part = PART[fault]
                usable = [r for r in g if part not in named(clean[r["host"], base])]
                found = sum(part in named(r) for r in usable)
                other = sum(bool(named(r)-{part}-named(clean[r["host"], base])) for r in usable)
                lo, hi = wilson(found, len(usable)) if usable else ("", "")
                out.append(dict(shape=shape, dataset=d, rule=rule, fault=fault, level_db=db, hosts=len(g), already_named=len(g)-len(usable),
                                usable=len(usable), found=found, found_low_pct=lo, found_high_pct=hi, new_other_part=other,
                                median_score_db=round(float(np.median([float(r[f"{part}_db"]) for r in g])), 2)))
    # Weakest damage found in at least 90 % of the usable hosts, at this and every higher level.
    limits = []
    groups = defaultdict(list)
    for r in out:
        groups[r["shape"], r["dataset"], r["rule"], r["fault"]].append(r)
    for key, g in groups.items():
        limit = ""
        for r in sorted(g, key=lambda r: -r["level_db"]):
            if not r["usable"] or r["found"] < .9*r["usable"]:
                break
            limit = r["level_db"]
        limits.append(dict(zip(("shape", "dataset", "rule", "fault"), key), usable=g[0]["usable"], limit_90_db=limit))
    for name, rows in (("injected-summary", out), ("injected-healthy", healthy_out), ("injected-limits", limits)):
        with open(folder/f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, rows[0], lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    for r in healthy_out:
        print(r)
    table = defaultdict(dict)
    for r in limits:
        table[r["shape"], r["dataset"], r["rule"]][r["fault"]] = (r["limit_90_db"], r["usable"])
    for k, v in table.items():
        print(*k, v)
    for r in out:
        if r["rule"] == "remove" and r["shape"] == "simple":
            print(r["dataset"], r["fault"], r["level_db"], f'{r["found"]}/{r["usable"]}', "other", r["new_other_part"], r["median_score_db"], end=" | ")


if __name__ == "__main__":
    main(sys.argv[1])
