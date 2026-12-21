"""Node cost of the window_ and ext_ proposals: CPU time per axis and cycle,
memory and battery days.

    python -I ext_cost.py

Per-operation times are those of order_analysis/budget.py (measured
resampler: TAP_NS per multiply-add; assumed: POINT_NS per interpolation in
PSRAM, ENVELOPE_MS per signal second at 10 kHz). Battery days come from
interval_energy/budget.py: tuned firmware with LoRa SF7 and the direct port
with Wi-Fi, 7 Ah, 10 min and 1 h. Everything here is an estimate; nothing
was measured on the board. Writes results/ext_cost.csv.
"""
import importlib.util
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I leaves the script folder off sys.path
from window_util import energy_table, write_csv, HERE       # noqa: E402

_spec = importlib.util.spec_from_file_location("order_budget",
                                               HERE.parent/"order_analysis"/"budget.py")
ob = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ob)

SECONDS = 10.6496
RAW = 26_667*SECONDS            # raw samples of one axis
BASE_MS = ob.estimate(1500, SECONDS, 12)[13]     # order analysis, one axis


def chain_ms(rate_hz):
    """Order analysis at another chain rate: resampler outputs and the
    envelope scale with the rate (assumed); at the sensor rate there is no
    resampler. Decimation to 2.5 kHz, angle resampling and FFT stay."""
    r = ob.estimate(1500, SECONDS, 12)
    resample, envelope, rest = r[8], r[9], r[10] + r[11] + r[12]
    scale = rate_hz/10_000
    return (0 if rate_hz > 26_000 else resample*scale) + envelope*scale + rest


CASES = {   # name: (extra CPU ms per axis and cycle, extra RAM in bytes, how it was derived)
    "usable_cycle on the raw samples": (
        8*RAW*ob.TAP_NS/1e6, 4*round(SECONDS/.05) + 64,
        "8 simple operations per raw sample at TAP_NS (assumed count); block maxima"),
    "once_per_rev from the stored 2.5 kHz envelope": (
        ob.SLOW_HZ*SECONDS*ob.POINT_NS/1e6, 2*4*64,
        "one phase interpolation and one add per stored envelope sample; 64 sums and counts"),
    "trend quantities (line amplitude, band RMS)": (
        10_000*SECONDS*ob.TAP_NS/1e6, 4*5,
        "one multiply-add per 10 kHz sample for the band RMS; lines are already computed"),
    "shaft lines 1x, 2x, 3x": (0., 4*3, "three look-ups in the raw order spectrum"),
    "accumulate two cycles (power average)": (
        2*ob.estimate(1500, SECONDS, 12)[5]/2*ob.TAP_NS/1e6, 4*12*266,
        "one multiply-add per kept spectrum line; the last spectrum up to order 12 in RTC/NVS"),
    "chain at 13.333 kHz instead of 10 kHz": (
        chain_ms(13_333) - BASE_MS, 0, "resampler and envelope scale with the rate (assumed)"),
    "chain at 26.667 kHz instead of 10 kHz": (
        chain_ms(26_667) - BASE_MS, 0, "no resampler, envelope scales with the rate (assumed)"),
    "three axes instead of one": (2*BASE_MS, 2*ob.estimate(1500, SECONDS, 12)[15]*1024,
                                  "two more order analyses"),
}


def main():
    rows = []
    cases = {"baseline, one axis, 10.65 s": dict(measure_s=SECONDS)}
    for name, (ms, _, _) in CASES.items():
        cases[name] = dict(measure_s=SECONDS, extra_cpu_s=round(ms/1000, 4))
    cases["all four ext_ checks together"] = dict(
        measure_s=SECONDS, extra_cpu_s=round(sum(CASES[k][0] for k in list(CASES)[:4])/1000, 4))
    table = {r["case"]: r for r in energy_table(cases)}
    for name, r in table.items():
        ms, ram, how = CASES.get(name, (1000*r.get("extra_cpu_s", 0), "", ""))
        rows.append(dict(case=name, extra_cpu_ms=round(ms, 1), extra_ram_bytes=ram, basis=how,
                         **{k: v for k, v in r.items() if k not in ("case", "measure_s",
                                                                    "extra_cpu_s")}))
        print(rows[-1])
    print(f"order analysis, one axis, 1500 rpm, {SECONDS} s: {BASE_MS} ms (budget.py)")
    write_csv("ext_cost.csv", rows)


if __name__ == "__main__":
    main()
