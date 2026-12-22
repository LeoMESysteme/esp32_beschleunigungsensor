"""Outcomes of the laboratory sets HUST and Madrid from the measured records.

    python -I evaluate_lab.py       reads results/records_hust.csv, records_upm.csv

HUST has three records per bearing, one per load. bearings_hit counts a bearing
when at least 2 of its 3 records say so, for faults found, wrong parts and
false alarms alike. bearings_any and bearings_every count at least one record
and every record. A rejected record says nothing and counts as no.
"""
from collections import defaultdict
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/"order_analysis"), str(HERE.parent/"detection_improvements")]
from common import outcome, wilson      # noqa: E402
from evaluate_sca import KEYS, RACES, read, write     # noqa: E402


def verdicts(r):
    """{rule: suspects}; None where the record is not usable for the rule."""
    if r["state"] != "ok":
        return {}
    keep = [k for k in KEYS if r[f"keep_suspect_{k}"] == "1"]
    new = [k for k in KEYS if r[f"remove_suspect_{k}"] == "1"]
    usable = not r["usable"]
    return dict(package_r=keep, planned=[k for k in new if k in RACES] if usable else None,
                hint=[k for k in new if k not in RACES] if usable else None,
                planned_with_hints=new if usable else None)


def per_record(rows, keep):
    out = []
    for r in rows:
        v = verdicts(r)
        for rule in ("package_r", "planned", "planned_with_hints"):
            s = v.get(rule)
            # Alarm rule: only races can be expected. Ball faults are judged by the hint.
            parts = r["parts"].split()
            want = [k for k in parts if k in RACES] if rule == "planned" else parts
            row = {k: r[k] for k in keep}
            row.update(rule=rule, suspects="" if s is None else " ".join(s),
                       outcome=outcome(s or [], " ".join(want), "ok" if s is not None else "invalid"),
                       usable=r["usable"], revolutions=r.get("revolutions", ""))
            for k in KEYS:
                row[f"found_{k}"] = "" if k not in parts else int(bool(s and k in s))
                row[f"db_{k}"] = r.get(("keep" if rule == "package_r" else "remove") + f"_db_{k}", "")
            row["wrong_parts"] = " ".join(k for k in (s or []) if k not in parts)
            out.append(row)
    return out


def main():
    hust = per_record(read(HERE/"results"/"records_hust.csv"),
                      ("id", "bearing", "kind", "load", "rpm", "seconds", "parts"))
    write(HERE/"results"/"hust_records.csv", hust)
    summary = []
    for rule in ("package_r", "planned", "planned_with_hints"):
        rows = [r for r in hust if r["rule"] == rule]
        for part in ("BPFO", "BPFI", "BSF"):
            for scope, kinds in (("single", ("I", "O", "B")), ("double", ("IO", "IB", "OB"))):
                sel = [r for r in rows if part in r["parts"].split() and r["kind"] in kinds]
                per = defaultdict(list)
                for r in sel:
                    per[r["bearing"], r["kind"]].append(int(r[f"found_{part}"]))
                k, n = sum(sum(v) for v in per.values()), len(sel)
                b = sum(sum(v) >= 2 for v in per.values())
                summary.append(dict(rule=rule, what=f"{part} in {scope} faults", bearings=len(per), bearings_hit=b,
                                    bearings_any=sum(any(v) for v in per.values()), bearings_every=sum(all(v) for v in per.values()),
                                    ci_low=round(wilson(b, len(per))[0], 1), ci_high=round(wilson(b, len(per))[1], 1),
                                    records=n, records_hit=k,
                                    alone=sum(r["outcome"] == "found_alone" for r in sel) if scope == "single" else "",
                                    detail=" ".join(f"{a}{t}:{sum(v)}/{len(v)}" for (a, t), v in sorted(per.items()))))
        for what, pick in (("healthy: any suspect", lambda r: r["kind"] == "N" and r["suspects"]),
                           ("damaged: a wrong part", lambda r: r["kind"] != "N" and r["wrong_parts"])):
            sel = [r for r in rows if (r["kind"] == "N") == what.startswith("healthy")]
            per = defaultdict(list)
            for r in sel:
                per[r["bearing"], r["kind"]].append(bool(pick(r)))
            b = sum(sum(v) >= 2 for v in per.values())
            summary.append(dict(rule=rule, what=what, bearings=len(per), bearings_hit=b,
                                bearings_any=sum(any(v) for v in per.values()), bearings_every=sum(all(v) for v in per.values()),
                                ci_low=round(wilson(b, len(per))[0], 1), ci_high=round(wilson(b, len(per))[1], 1),
                                records=len(sel), records_hit=sum(sum(v) for v in per.values()), alone="",
                                detail=" ".join(f"{a}{t}:{sum(v)}/{len(v)}" for (a, t), v in sorted(per.items()) if sum(v))))
    write(HERE/"results"/"hust_summary.csv", summary)
    upm = per_record(read(HERE/"results"/"records_upm.csv"),
                     ("id", "kind", "level", "repeat", "window", "rpm", "parts"))
    write(HERE/"results"/"upm_records.csv", upm)
    return hust, summary, upm


if __name__ == "__main__":
    hust, summary, upm = main()
    for s in summary:
        print({k: v for k, v in s.items()})
    for r in upm:
        if r["rule"] == "planned_with_hints":
            print(r["id"], r["window"], r["suspects"] or "-", r["outcome"], *(r[f"db_{k}"] for k in KEYS), r["usable"])
