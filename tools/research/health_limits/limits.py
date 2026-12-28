"""The planned health limits for RMS, peak and kurtosis on recorded bearings, see PROTOCOL.md.

    python -I limits.py "<docs/lokal/datasets>"      writes results/

PC study. Nothing here runs in the firmware.
"""
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "level_reference"))
import reference as rf                  # noqa: E402
from reference import np                # noqa: E402

CHANNELS = ("rms", "peak", "kurtosis")
LIMITS = (1.3, 1.5, 2.0, 2.5, 4.0)
WARN = dict(rms=2.0, peak=2.0, kurtosis=1.5)
ALARM = dict(rms=4.0, peak=4.0, kurtosis=2.5)
FIRST = 10


def features(windows):
    """RMS, peak and kurtosis of each row, as the firmware computes them."""
    x = np.asarray(windows, float)
    x = x - x.mean(axis=-1, keepdims=True)
    power = np.mean(x ** 2, axis=-1)
    return np.stack([np.sqrt(power), np.abs(x).max(axis=-1), np.mean(x ** 4, axis=-1) / power ** 2], axis=-1)


def record(x, rate):
    """Median over the full seconds of one record."""
    size = int(round(rate))
    return np.median(features(np.asarray(x)[:len(x) // size * size].reshape(-1, size)), axis=0)


def ratios(values):
    """Running median of the last 10 records against the first 10, along the first axis."""
    centers = np.stack([np.median(values[i - FIRST:i], axis=0) for i in range(FIRST + 1, len(values) + 1)])
    return centers / np.median(values[:FIRST], axis=0)


def lasting(course):
    """Highest ratio that one axis kept for 3 checks in a row: a lower limit would have given a notice."""
    return float(np.lib.stride_tricks.sliding_window_view(course, rf.IN_A_ROW, axis=0).min(axis=-1).max())


def describe(values):
    """`values`: records x axes x channels. Notices are numbers of records, "" for none."""
    course, row = ratios(values), {}
    for c, name in enumerate(CHANNELS):
        row[f"{name}_reference"] = round(float(np.median(values[:FIRST, :, c], axis=0).max()), 4)
        row[f"{name}_highest"] = round(float(course[:, :, c].max()), 3)
        row[f"{name}_lasting"] = round(lasting(course[:, :, c]), 3)
        row[f"{name}_final"] = round(float(course[-1, :, c].max()), 3)
        for limit in LIMITS:
            at = rf.notice(course[:, :, c], limit, rises_only=True)
            row[f"{name}_{limit}"] = "" if at is None else at + FIRST + 1
    return row


def mill(job):
    """One row per bearing position and its single records."""
    data, case, part = job
    rows, singles = [], []
    for s in rf.chain.load_sca(data, case, part):
        good = (s["label"] >= 0) & (s["rpm"] > 0)
        if good.sum() < 20:
            continue
        rate = max(set(s["fs"][good]), key=list(s["fs"][good]).count)
        good &= s["fs"] == rate
        good &= np.abs(s["rpm"] / np.median(s["rpm"][good]) - 1) <= 0.05
        places = np.flatnonzero(good)
        values = np.array([record(s["x"][i], rate) for i in places])
        label, unit = s["label"][places], f"{case} {part} {s['side']}"
        singles += [dict(unit=unit, time=s["time"][i], label=int(s["label"][i]), rms=f"{v[0]:.5g}", peak=f"{v[1]:.5g}", kurtosis=f"{v[2]:.5g}")
                    for i, v in zip(places, values)]
        for group in ("healthy", "damaged"):
            use = label == 0 if group == "healthy" else np.ones(len(label), bool)
            if use.sum() < 20 or (group == "damaged" and not (label > 0).any()):
                continue
            kind = group if group == "damaged" else "new" if part == "train" else "other healthy"
            rows.append(dict(kind=kind, machine=s["machine"], unit=unit, rate=int(rate), records=int(use.sum()),
                             healthy_at_start=int((label[:FIRST] == 0).all()), **describe(values[use][:, None, :])))
    return rows, singles


def rig(path):
    raw = np.load(path, mmap_mode="r")
    meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    values = np.stack([features(raw[:, axis]) for axis in range(raw.shape[1])], axis=1)
    return dict(kind="rig", rig=meta["dataset"], unit=path.stem, records=len(raw), fault=int(bool(meta["expected"])), **describe(values))


# ---------------------------------------------------------------- summary
def hits(rows, name, limit):
    return {r["unit"] for r in rows if r[f"{name}_{limit}"] != ""}


def early(row, name, limit):
    at = row[f"{name}_{limit}"]
    return at != "" and at <= row["records"] / 3


def judge(sites, rigs, name):
    """The four criteria for the warning limit of one channel."""
    limit = WARN[name]
    healthy = [r for r in sites if r["kind"] != "damaged"]
    damaged = [r for r in sites if r["kind"] == "damaged"]
    more = hits(damaged, name, limit) - hits(damaged, "rms", WARN["rms"])
    price = hits(healthy, name, limit) - hits(healthy, "rms", WARN["rms"])
    fault = [r for r in rigs if r["fault"]]
    new = [r for r in sites if r["kind"] == "new"]
    machines = {r["machine"] for r in healthy if r[f"{name}_{limit}"] != ""}
    return {"1 quiet, mill": len(hits(new, name, limit)) <= 1 and len(machines) <= 2,
            "2 adds, mill": len(more) >= 1 and len(price) <= len(more),
            "3 quiet, rigs": sum(early(r, name, limit) for r in rigs) <= 2,
            "4 finds, rigs": len(hits(fault, name, limit)) >= 0.9 * len(fault)}


def summarise(sites, rigs):
    result = {"mill": {}, "rigs": {}, "beside_rms": {}, "passed": {}}
    fault = [r for r in rigs if r["fault"]]
    for name in CHANNELS:
        result["mill"][name] = {str(x): {
            **{kind: len(hits([r for r in sites if r["kind"] == kind], name, x)) for kind in ("new", "other healthy", "damaged")},
            "healthy machines": len({r["machine"] for r in sites if r["kind"] != "damaged" and r[f"{name}_{x}"] != ""})} for x in LIMITS}
        result["rigs"][name] = {str(x): dict(early=sum(early(r, name, x) for r in rigs), found=len(hits(fault, name, x)),
                                             without_fault=len(hits([r for r in rigs if not r["fault"]], name, x))) for x in LIMITS}
    for name in ("peak", "kurtosis"):
        part = {}
        for kind in ("new", "other healthy", "damaged"):
            rows = [r for r in sites if r["kind"] == kind]
            part[kind] = sorted(hits(rows, name, WARN[name]) - hits(rows, "rms", WARN["rms"]))
        result["beside_rms"][name] = part
        result["passed"][name] = judge(sites, rigs, name)
    result["bearings"] = {k: sum(r["kind"] == k for r in sites) for k in ("new", "other healthy", "damaged")} | {
        "machines": len({r["machine"] for r in sites if r["kind"] != "damaged"}), "rigs": len(rigs), "rig faults": len(fault)}
    return result


def main():
    rf.HERE = HERE                      # rf.write puts the tables into the results of this study
    data = Path(sys.argv[1])
    files = [(data, case, part) for case in range(1, 12) for part in ("train", "test") if (case, part) != (11, "train")]
    with ProcessPoolExecutor(8) as pool:
        parts = list(pool.map(mill, files))
        rigs = list(pool.map(rig, sorted((data / "run-to-failure-cache").glob("[st]*/*.npy"))))
    sites = [r for rows, _ in parts for r in rows]
    rf.write("mill.csv", sites)
    rf.write("mill_records.csv", [r for _, singles in parts for r in singles])
    rf.write("rigs.csv", rigs)
    text = json.dumps(summarise(sites, rigs), indent=2)
    (HERE / "results/summary.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
