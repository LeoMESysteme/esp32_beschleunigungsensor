"""Features study: does the removal of the envelope's per-revolution average
depend on the speed path? Paderborn with the measured speed channel and
Ottawa with 16 encoder pulses per revolution, next to the main speed path.

    python -I features_speed.py --cache <record cache>
"""
import argparse
import csv
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common                                               # noqa: E402
import features_chain as fc                                 # noqa: E402
from features_eval import RESULTS, label                    # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--cache", required=True)
    a = p.parse_args()
    rows = []
    for dataset, key, ppr in (("Paderborn", "pulses_measured", 1), ("Ottawa", "pulses16", 16)):
        runs = {(path, tsa): [] for path in ("main", key) for tsa in (None, "envelope")}
        for meta, arrays in common.load_cached(a.cache, dataset=dataset):
            for (path, tsa), out in runs.items():
                pulses, n = (arrays["pulses"], 1) if path == "main" else (arrays[key], ppr)
                r = fc.analyse_v2(arrays["x"].astype(float), pulses, n, geometry=meta["geometry"], tsa=tsa)
                s = [k for k in common.KEYS if r["components"][k]["suspect"]]
                out.append(dict(id=meta["id"], dataset=dataset, fault_type=meta["fault_type"],
                                split=meta["split"],
                                outcome=common.outcome(s, meta["expected"], r["quality"]["state"])))
        for (path, tsa), out in runs.items():
            for split in ("tune", "test"):
                part = [r for r in out if r["split"] == split]
                title = f"{dataset}, speed path {path}, envelope average {'removed' if tsa else 'kept'}, {split}"
                print(common.fmt_summary(common.summarise(part), title))
                for s in common.summarise(part):
                    rows.append(dict(dataset=label(dataset), speed_path=path,
                                     envelope_average="removed" if tsa else "kept", split=split,
                                     **{k: s[k] for k in ("fault_type", "n", "valid", "found", "alone",
                                                          "wrong", "missed", "false", "invalid",
                                                          "rate_pct", "ci_low", "ci_high")}))
    RESULTS.mkdir(exist_ok=True)
    with open(RESULTS/"features_speed.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
