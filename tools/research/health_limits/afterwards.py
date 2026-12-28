"""Questions that came up after the run of limits.py. Nothing here belongs to the criteria.

    python -I afterwards.py      reads results/*.csv, writes results/afterwards.json
"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
WARN = dict(rms=2.0, peak=2.0, kurtosis=1.5)


def table(name):
    with open(HERE / "results" / name, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def shown(rows, limits):
    """Units whose lasting ratio passes the limit of at least one channel."""
    return sorted(r["unit"] for r in rows if any(float(r[f"{c}_lasting"]) > x for c, x in limits.items()))


def first(row, names):
    """Record of the first notice of these channels at their warning limits, or None."""
    at = [int(row[f"{n}_{WARN[n]}"]) for n in names if row[f"{n}_{WARN[n]}"]]
    return min(at) if at else None


def order(rigs, name, against=("rms",)):
    """Does this channel warn before, with or after the others? Damaged rig bearings that both show."""
    result = dict(before=[], same=[], after=[])
    for r in rigs:
        a, b = first(r, (name,)), first(r, against)
        if r["fault"] == "1" and a and b:
            lead = b - a
            result["before" if lead > 0 else "after" if lead < 0 else "same"].append([r["unit"], round(lead / int(r["records"]), 3)])
    return result


def main():
    sites, rigs = table("mill.csv"), table("rigs.csv")
    kinds = {k: [r for r in sites if r["kind"] == k] for k in ("new", "other healthy", "damaged")}
    choices = dict(rms_2=dict(rms=2.0), rms_2_or_peak_2=dict(rms=2.0, peak=2.0), all_three=WARN, rms_1_9=dict(rms=1.9), rms_1_8=dict(rms=1.8))
    singles = {}
    for r in table("mill_records.csv"):
        singles.setdefault(r["unit"], []).append(float(r["kurtosis"]))
    middle = sorted(((round(sorted(v)[len(v) // 2], 2), unit) for unit, v in singles.items()), reverse=True)
    sick = kinds["damaged"] + [r for r in rigs if r["fault"] == "1"]
    back = {}
    for name, limit in WARN.items():
        found = [r for r in sick if r[f"{name}_{limit}"]]
        back[name] = dict(shown=len(found), back=sorted(r["unit"] for r in found if float(r[f"{name}_final"]) <= limit))
    result = dict(
        combinations={name: {k: shown(rows, limits) for k, rows in kinds.items()} for name, limits in choices.items()},
        lead_over_rms_in_share_of_life={name: order(rigs, name) for name in ("peak", "kurtosis")},
        kurtosis_lead_over_rms_and_peak=order(rigs, "kurtosis", ("rms", "peak")),
        damaged_back_below_warning_at_the_end=back,
        kurtosis_notices_in_the_mill={r["unit"]: [r["kind"], float(r["kurtosis_reference"])] for r in sites if r["kurtosis_1.5"]},
        kurtosis_never_warned=sorted(r["unit"] for r in rigs if r["fault"] == "1" and not r["kurtosis_1.5"]),
        kurtosis_median_highest=middle[:4],
        ratio_peak_to_rms={k: [round(f(float(r["peak_lasting"]) / float(r["rms_lasting"]) for r in rows), 2) for f in (min, max)]
                           for k, rows in (*kinds.items(), ("rig", rigs))})
    text = json.dumps(result, indent=1)
    (HERE / "results/afterwards.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
