"""Cache every public record at 10 kHz with speed pulses and the package R
baseline. Run once; the scripts of the study read the cache.

    python -I build_cache.py --data <docs/lokal/datasets> --cache <folder outside Git>

Per record: <id>.json (meta, split, baseline outcome) and <id>.npz with
x (float32, 10 kHz, 50 ms trimmed at both ends), pulses (main speed path:
file or condition speed for CWRU, UORED, Paderborn; encoder at 1 pulse per
revolution for Ottawa), pulses_measured (Paderborn speed channel),
pulses16 (Ottawa encoder at 16 per revolution), envelope_g and raw_g of the
baseline.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I leaves the script folder off sys.path
from common import (analysis, fault_type, np, rd, record_id, split_of, outcome, KEYS,
                    summarise, fmt_summary)  # noqa: E402


def jobs(data):
    data = Path(data)
    out = [("CWRU", data/"cwru"/f"{n}.mat") for n in sorted(rd.CWRU, key=int)]
    out += [("Ottawa", p) for p in sorted((data/"ottawa-v2").glob("*.mat"))]
    out += [("UORED", p) for p in sorted((data/"uored-v5").glob("*.mat"))]
    for b in rd.KAT:
        out += [("Paderborn", p) for p in sorted((data/"paderborn"/"extracted"/b).glob("*.mat"))]
    return [(d, str(p)) for d, p in out if Path(p).exists()]


LOAD = dict(CWRU=rd.load_cwru, Ottawa=rd.load_ottawa, UORED=rd.load_uored,
            Paderborn=rd.load_paderborn)


def one(job, cache):
    dataset, path = job
    rec = LOAD[dataset](Path(path))
    x = rd.to_node_rate(rec["x"], rec["fs"])
    arrays = dict(x=x.astype(np.float32))
    if dataset == "Ottawa":
        arrays["pulses"] = rd.encoder(rec, len(x), 1)
        arrays["pulses16"] = rd.encoder(rec, len(x), 16)
        low, high = rd.encoder_range(rec)
    else:
        arrays["pulses"] = rd.uniform(len(x), rec["rpm"])
        low = high = rec["rpm"]
    if rec.get("speed") is not None:
        arrays["pulses_measured"] = rd.measured(rec, len(x))
    meta = dict(dataset=dataset, bearing=rec["bearing"], condition=rec["condition"],
                measurement=rec["measurement"], fault=rec["fault"], expected=rec["expected"] or "",
                geometry=rec["geometry"], rpm=rec["rpm"], rpm_source=rec["rpm_source"],
                rpm_low=low, rpm_high=high, fs_original=rec["fs"], window_s=len(x)/analysis.FS,
                source=Path(path).name)
    meta["split"] = split_of(meta)
    meta["fault_type"] = fault_type(meta)
    meta["id"] = record_id(meta)
    r = analysis.analyse(x, arrays["pulses"], 1, geometry=rec["geometry"])
    meta["state"] = r["quality"]["state"]
    meta["reason"] = r["quality"]["reason"]
    if r["spectrum"]:
        arrays["envelope_g"] = np.asarray(r["spectrum"]["envelope_g"])
        arrays["raw_g"] = np.asarray(r["spectrum"]["raw_g"])
        meta["revolutions"] = int(round(1/r["spectrum"]["step"]))
        meta["speed_rpm"] = r["speed_rpm"]
        meta["scores"] = {k: r["components"][k]["score_db"] for k in KEYS}
        meta["suspects"] = [k for k in KEYS if r["components"][k]["suspect"]]
    else:
        meta["suspects"] = []
    meta["outcome"] = outcome(meta["suspects"], meta["expected"],
                              "invalid" if meta["state"] == "invalid" else "ok")
    np.savez(Path(cache)/f"{meta['id']}.npz", **arrays)
    (Path(cache)/f"{meta['id']}.json").write_text(json.dumps(meta, indent=1))
    return meta


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--data", required=True)
    p.add_argument("--cache", required=True)
    p.add_argument("--workers", type=int, default=12)
    a = p.parse_args()
    Path(a.cache).mkdir(parents=True, exist_ok=True)
    js = jobs(a.data)
    with ProcessPoolExecutor(a.workers) as pool:
        metas = list(pool.map(one, js, [a.cache]*len(js)))
    for split in ("tune", "test"):
        print(fmt_summary(summarise([m for m in metas if m["split"] == split]),
                          f"baseline package R, {split} part"))


if __name__ == "__main__":
    main()
