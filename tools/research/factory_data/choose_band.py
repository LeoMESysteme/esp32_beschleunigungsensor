"""Part B: the band choice of PROTOCOL.md on the tuning machines 2/9 and 7.

    python -I choose_band.py        reads results/records_sca_tune_{A,B,C}.csv
"""
from collections import defaultdict
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np                      # noqa: E402
from evaluate_sca import HERE, LABEL_PART, RACES, read, write      # noqa: E402

rows = []
for band in "ABC":
    fault, quiet = defaultdict(list), defaultdict(list)
    for r in read(HERE/"results"/f"records_sca_tune_{band}.csv"):
        if r["state"] != "ok" or r["usable"]:
            continue
        named = [k for k in RACES if r[f"remove_suspect_{k}"] == "1"]
        if int(r["label"]) > 0:
            fault[r["machine"]].append(LABEL_PART[int(r["label"])] in named)
        elif r["file"] == "train":
            quiet[r["machine"]].append(bool(named))
    score = {m: np.mean(fault[m]) - np.mean(quiet[m]) for m in fault}
    for m in fault:
        rows.append(dict(band=band, machine=m, fault_records=len(fault[m]), named=sum(fault[m]),
                         healthy_records=len(quiet[m]), race_alarm=sum(quiet[m]), score=round(score[m], 3),
                         mean_score=round(float(np.mean(list(score.values()))), 3)))
write(HERE/"results"/"band_choice.csv", rows)
for r in rows:
    print(*r.items())
