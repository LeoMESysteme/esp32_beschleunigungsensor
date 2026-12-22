"""Topic C: one axis against several channels.

    python -I window_axes.py --data <docs/lokal/datasets>

No public set here has two or three vibration axes at the same bearing:
Paderborn has one vibration channel, Ottawa one accelerometer and the
encoder, UORED one accelerometer (column 1 is a second low-level signal,
taken to be the microphone; the rest are not vibration), CWRU has accelerometers at the drive
end (DE), the fan end (FE) and on the base plate (BA), i.e. at three
different places, not three axes of one sensor.

The CWRU channels are still run through the unchanged chain, to show what a
second measuring point adds: the fault is always in the drive end bearing.
"any channel" calls a part suspect when one channel does (OR fusion).
Also prints the node cost of three axes from the energy model.

Writes results/window_axes_cwru.csv and window_axes_energy.csv.
"""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I leaves the script folder off sys.path
from window_util import common, energy_table, np, run, write_csv, KEYS  # noqa: E402

rd = common.rd


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--data", required=True)
    a = p.parse_args()
    rows = []
    for name in sorted(rd.CWRU, key=int):
        path = Path(a.data)/"cwru"/f"{name}.mat"
        rec = rd.load_cwru(path)
        m = rd._checked(path)
        union = set()
        for tag in ("DE", "FE", "BA"):
            keys = [k for k in m if k.endswith(f"_{tag}_time")]
            if not keys:
                rows.append(dict(file=name, fault=rec["fault"], channel=tag, outcome="no channel"))
                continue
            x = rd.to_node_rate(np.ravel(m[keys[0]]).astype(float), rec["fs"])
            state, suspects, r = run(x, rd.uniform(len(x), rec["rpm"]), rec["geometry"])
            union |= set(suspects)
            rows.append(dict(file=name, fault=rec["fault"], channel=tag,
                             outcome=common.outcome(suspects, rec["expected"] or "", state),
                             suspects=" ".join(suspects),
                             **{k: r["components"][k]["score_db"] for k in KEYS}))
        rows.append(dict(file=name, fault=rec["fault"], channel="any channel",
                         outcome=common.outcome(sorted(union), rec["expected"] or ""),
                         suspects=" ".join(k for k in KEYS if k in union)))
    write_csv("window_axes_cwru.csv", rows,
              head=["file", "fault", "channel", "outcome", "suspects", *KEYS])
    for r in rows:
        print(r)
    table = energy_table({"1 axis, 10.65 s": dict(measure_s=10.6496, axes=1),
                          "3 axes, 10.65 s": dict(measure_s=10.6496, axes=3),
                          "1 axis, 10.65 s, +0.91 s per extra axis (budget.py)":
                          dict(measure_s=10.6496, axes=1, extra_cpu_s=2*.913)})
    write_csv("window_axes_energy.csv", table)
    for r in table:
        print(r)


if __name__ == "__main__":
    main()
