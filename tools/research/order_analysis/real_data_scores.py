"""Four scores per public recording and evaluation, for the results explorer.

    python -I real_data_scores.py <docs/lokal/datasets> [--workers 4]

Writes real_data/explorer.csv, one row per recording and evaluation:

    study      package R, speed as in the study (file, condition name or, on
               Ottawa, the encoder at one pulse per revolution)
    removed    the same with the shaft-locked part of the envelope removed,
               as chosen for the firmware
    mean       Ottawa only: the mean speed of the record instead of the pulses
    corrected  UORED only: the shaft speed read from the signal ("wide_raw" of
               detection_improvements/results/speed_eval.csv), because many
               file speeds of this set are wrong. A repair of the data set, no
               function of the node

Before it writes, the script compares its verdicts with the tables of the
two studies: real_data/*_records.csv for "study" and "mean", and
detection_improvements/results/features_records.csv and speed_eval.csv for
the others. It stops at the first difference. The recordings are untrusted
data and stay outside Git; the CSV holds derived scores only.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent / "detection_improvements"
sys.path.insert(0, str(STUDY))              # -I leaves the script folder off sys.path
import build_cache                          # noqa: E402
from common import KEYS, analysis, fault_type, rd, record_id  # noqa: E402

FIELDS = ["dataset", "record", "id", "fault", "expected", "condition", "rpm", "evaluation", "state",
          *KEYS, "owned", "suspects"]


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def score(job):
    dataset, path, corrected = job
    rec = build_cache.LOAD[dataset](Path(path))
    x = rd.to_node_rate(rec["x"], rec["fs"])
    known = rd.encoder(rec, len(x), 1) if dataset == "Ottawa" else rd.uniform(len(x), rec["rpm"])
    meta = dict(dataset=dataset, bearing=rec["bearing"], condition=rec["condition"], measurement=rec["measurement"],
                expected=rec["expected"] or "")
    meta["id"] = record_id(meta)
    runs = [("study", known, "keep"), ("removed", known, "remove")]
    if dataset == "Ottawa":
        runs.append(("mean", rd.uniform(len(x), rec["rpm"]), "keep"))
    if corrected.get(meta["id"]):
        runs.append(("corrected", rd.uniform(len(x), 60 * corrected[meta["id"]]), "keep"))
    out = []
    for name, pulses, whole in runs:
        r = analysis.analyse(x, pulses, 1, geometry=rec["geometry"], whole_orders=whole)
        c, valid = r["components"], r["quality"]["state"] != "invalid"
        # An owned line keeps its score and has confidence 0. Above 10 dB only an owner takes the confidence away.
        out.append(dict(dataset=dataset, record=Path(path).stem, id=meta["id"], fault=fault_type(meta), expected=meta["expected"],
                        condition=rec["condition"], rpm=round(r["speed_rpm"] if valid else rec["rpm"]), evaluation=name,
                        state=r["quality"]["state"], **{k: c[k]["score_db"] if valid else "" for k in KEYS},
                        owned=" ".join(k for k in KEYS if valid and c[k]["score_db"] > 10.01 and c[k]["confidence"] == 0),
                        suspects=" ".join(k for k in KEYS if c[k]["suspect"])))
    return out


def compare(found):
    """Same suspects as the tables of the studies."""
    wanted = {}
    for name in ("cwru", "ottawa", "uored", "paderborn"):
        for r in rows(HERE / "real_data" / f"{name}_records.csv"):
            if r["band_method"] != "fixed" or r["rule"] != "R":
                continue
            speed = r["speed_method"]
            evaluation = "study" if speed == ("encoder" if name == "ottawa" else "nominal") else "mean" if (name, speed) == ("ottawa", "nominal") else None
            if evaluation:
                wanted[record_id(r), evaluation] = r["suspects"]
    for r in rows(STUDY / "results" / "features_records.csv"):
        if r["variant"] == "envelope average removed":
            wanted[r["id"], "removed"] = r["suspects"]
    for r in rows(STUDY / "results" / "speed_eval.csv"):
        if r["variant"] == "wide_raw" and r["dataset"] == "UORED":
            wanted[r["id"], "corrected"] = r["suspects"]
    have = {(r["id"], r["evaluation"]): r["suspects"] for r in found}
    wrong = [(k, have.get(k), wanted.get(k)) for k in sorted(have.keys() | wanted.keys()) if have.get(k) != wanted.get(k)]
    if wrong:
        raise SystemExit(f"{len(wrong)} verdicts differ from the studies, first: {wrong[:5]}")
    print(len(have), "verdicts equal to the tables of the studies")


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("data")
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()
    corrected = {r["id"]: float(r["rate_hz"]) for r in rows(STUDY / "results" / "speed_eval.csv")
                 if r["variant"] == "wide_raw" and r["dataset"] == "UORED" and r["rate_hz"]}
    with ProcessPoolExecutor(a.workers) as pool:
        found = [r for part in pool.map(score, [(d, p, corrected) for d, p in build_cache.jobs(a.data)], chunksize=4) for r in part]
    compare(found)
    with open(HERE / "real_data" / "explorer.csv", "w", newline="\n", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(found)
    print(len(found), "rows")


if __name__ == "__main__":
    main()
