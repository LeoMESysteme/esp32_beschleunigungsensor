"""Features study: the block-wise form of cepstrum pre-whitening (4096-point
blocks, half overlap), the form that fits the node, with the envelope average
removed, on every cached record. Frozen before its first run: the block
length is the firmware's FFT size, nothing is tuned.

    python -I features_block.py --cache <record cache>
"""
import argparse
import csv
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common                                               # noqa: E402
import features_chain as fc                                 # noqa: E402
from features_eval import RESULTS, label, part              # noqa: E402

NAME = "block CPW (4096), 2-4 kHz, envelope average removed"


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    a = p.parse_args()
    base, new = [], []
    for meta, arrays in common.load_cached(a.cache):
        row = dict(id=meta["id"], dataset=meta["dataset"], fault_type=meta["fault_type"],
                   split=meta["split"])
        base.append(dict(row, outcome=meta["outcome"]))
        r = fc.analyse_v2(arrays["x"].astype(float), arrays["pulses"], 1, geometry=meta["geometry"],
                          whiten=4096, tsa="envelope")
        s = [k for k in common.KEYS if r["components"][k]["suspect"]]
        new.append(dict(row, outcome=common.outcome(s, meta["expected"], r["quality"]["state"]),
                        suspects=" ".join(s)))
    out = []
    for split in ("tune", "test"):
        print(common.fmt_summary(common.summarise(part(new, split)), f"{NAME}, {split}"))
        print("   paired against the baseline:", common.paired(part(base, split), part(new, split)))
        for s in common.summarise(part(new, split)):
            b = [x for x in common.summarise(part(base, split))
                 if (x["dataset"], x["fault_type"]) == (s["dataset"], s["fault_type"])][0]
            out.append(dict(variant=NAME, split=split, dataset=label(s["dataset"]),
                            **{k: s[k] for k in ("fault_type", "n", "valid", "found", "alone", "wrong",
                                                 "missed", "false", "invalid", "rate_pct", "ci_low",
                                                 "ci_high")},
                            base_found=b["found"], base_alone=b["alone"], base_false=b["false"]))
    RESULTS.mkdir(exist_ok=True)
    with open(RESULTS/"features_block.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(out[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(out)


if __name__ == "__main__":
    main()
