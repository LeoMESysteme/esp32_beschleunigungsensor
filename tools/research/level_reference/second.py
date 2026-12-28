"""Second round of PROTOCOL.md: levels kept apart, and a limit of 1.3 on the run-to-failure rigs.

    python -I second.py "<docs/lokal/datasets>"      writes results/second_*.csv and results/second.json
"""
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reference as rf                  # noqa: E402
from reference import np                # noqa: E402

RIG_LIMITS = (1.15, 1.3, 1.5, 2.0)


def rig(path):
    """One bearing: ratio of the running median of 10 values, highest axis first to give a notice counts."""
    raw = np.load(path, mmap_mode="r")
    meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    count, third = len(raw), len(raw) // 3
    ratios = []
    for axis in range(raw.shape[1]):
        rms = np.asarray(raw[:, axis], float).std(axis=1)
        ratios.append(np.array([np.median(rms[i - 10:i]) for i in range(11, count + 1)]) / np.median(rms[:10]))
    ratios = np.stack(ratios, axis=1)
    row = dict(rig=meta["dataset"], unit=path.stem, records=count, fault=int(bool(meta["expected"])), hours=round(meta["time_h"][-1], 1),
               highest_third=round(float(ratios[:max(1, third - 10)].max()), 3), highest=round(float(ratios.max()), 3))
    for limit in RIG_LIMITS:
        at = rf.notice(ratios, limit, rises_only=True)
        row[f"at_share_{limit}"] = "" if at is None else round((at + 11) / count, 3)
    return row


def summarise(runs, drift, rigs):
    result = {"computed": {}, "compressor": {}, "rigs": {}}
    for sigma in sorted({r["scatter"] for r in runs}):
        part = [r for r in runs if r["scatter"] == sigma]
        result["computed"][str(sigma)] = {
            str(x): dict(found=rf.share([r for r in part if r["level"] != "none"], f"per_level_{x}"),
                         healthy=rf.share([r for r in part if r["level"] == "none"], f"per_level_{x}")) for x in rf.LIMITS}
    for name in ("idle", "loaded"):
        ratios = np.array([r["ratio"] for r in drift if r["level"] == name])
        result["compressor"][name] = dict(outside=round(float(np.mean(np.abs(np.log(ratios)) > np.log(rf.LIMIT))), 4),
                                          lowest=float(ratios.min()), highest=float(ratios.max()))
    for x in RIG_LIMITS:
        at = lambda r: r[f"at_share_{x}"]                                       # noqa: E731
        fault = [r for r in rigs if r["fault"]]
        result["rigs"][str(x)] = dict(bearings=len(rigs), early=sum(at(r) != "" and at(r) <= 1 / 3 for r in rigs),
                                      faults=len(fault), found=sum(at(r) != "" for r in fault))
    cells = [c[str(rf.LIMIT)] for c in result["computed"].values()]
    chosen = result["rigs"]["1.3"]
    result["passed"] = {
        "4 apart": all(c["found"] >= 0.9 and c["healthy"] <= 0.05 for c in cells) and all(c["outside"] <= 0.05 for c in result["compressor"].values()),
        "5 rigs": chosen["early"] <= 0.1 * chosen["bearings"] and chosen["found"] >= 0.9 * chosen["faults"]}
    return result


def main():
    data = Path(sys.argv[1])
    times, values = rf.joined(data / rf.CSV)
    with ProcessPoolExecutor(12) as pool:
        running = pool.map(partial(rf.computed, apart=True), rf.jobs(range(20, 30)), chunksize=4)
        rigs = list(pool.map(rig, sorted((data / "run-to-failure-cache").glob("[st]*/*.npy"))))
        drift = [r for part in pool.map(partial(rf.compressor, apart=True), [(times, values, b) for b in rf.starts(times, values)]) for r in part]
        runs = list(running)
    rf.write("second_computed.csv", runs)
    rf.write("second_rigs.csv", rigs)
    text = json.dumps(summarise(runs, drift, rigs), indent=2)
    (rf.HERE / "results/second.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
