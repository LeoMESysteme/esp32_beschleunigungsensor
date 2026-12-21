"""Helpers shared by the window_* and ext_* scripts of the detection study.

Nothing here changes the chain: sub-windows are cut from the cached 10 kHz
records and go through analysis.analyse() unchanged.
"""
from collections import defaultdict
import csv
import importlib.util
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))                           # -I leaves the script folder off sys.path
sys.path.insert(0, str(HERE.parent/"order_analysis"))

import numpy as np                                      # noqa: E402
import analysis                                         # noqa: E402
import common                                           # noqa: E402

# interval_energy/budget.py under its own name: order_analysis has a budget.py too.
_spec = importlib.util.spec_from_file_location("interval_energy_budget",
                                               HERE.parent/"interval_energy"/"budget.py")
energy = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = energy
_spec.loader.exec_module(energy)

FS = analysis.FS
RESULTS = HERE/"results"
KEYS = common.KEYS
NC = "Paderborn (CC BY-NC; clarify with KAt before product use)"


def label(dataset):
    return NC if dataset in common.NONCOMMERCIAL else dataset


def cut_time(x, pulses, start_s, seconds, fs=FS):
    """Samples and pulses of [start_s, start_s + seconds), pulses re-based."""
    a, b = int(round(start_s*fs)), int(round((start_s+seconds)*fs))
    b = min(b, len(x))
    p = pulses[(pulses >= a/fs) & (pulses <= (b-1)/fs)] - a/fs
    return x[a:b], p


def sub_windows(total_s, seconds):
    """Non-overlapping windows of `seconds` in a record of total_s: list of
    (start, length). A record that is up to 5 % short of a whole number of
    windows is cut into that many slightly shorter windows (Paderborn: two
    windows of 1.95 s for "2 s"). seconds None means the whole record."""
    if seconds is None or seconds >= total_s:
        return [(0., total_s)]
    n = max(1, math.floor(total_s/seconds + .05))
    length = min(seconds, total_s/n)
    return [(i*length, length) for i in range(n)]


def cut_revs(x, pulses, first, revs, fs=FS):
    """Window of exactly `revs` revolutions starting at pulse `first` (one
    pulse per revolution): analyse() then reports rev == revs, so spectra of
    several such windows share one order axis and can be accumulated."""
    a = int(math.floor(pulses[first]*fs))
    b = int(math.floor(pulses[first+revs]*fs)) + 3
    if b > len(x):
        raise ValueError("Record too short")
    return x[a:b], pulses[first:first+revs+1] - a/fs


def run(x, pulses, geometry, **kw):
    """analysis.analyse on one window: (outcome state, suspects, result)."""
    r = analysis.analyse(np.asarray(x, float), pulses, 1, geometry=geometry, **kw)
    if r["quality"]["state"] == "invalid":
        return "invalid", [], r
    return "ok", [k for k in KEYS if r["components"][k]["suspect"]], r


def accumulate(spectra):
    """Power average of envelope order spectra that share one order axis
    (same revolutions per window): sqrt(mean(a_k^2)). Lines that repeat in
    every window keep their amplitude, the floor keeps its median but loses
    scatter, so chance peaks shrink. Pure; the result goes to
    analysis.indicators() like a single spectrum."""
    s = np.asarray(spectra, float)
    if s.ndim != 2 or not len(s):
        raise ValueError("Need spectra of equal length")
    return np.sqrt(np.mean(s*s, axis=0))


def row(meta, outcome, suspects=(), **extra):
    return dict(id=meta["id"], dataset=meta["dataset"], split=meta["split"],
                fault_type=meta["fault_type"], bearing=meta["bearing"],
                condition=meta["condition"], measurement=meta["measurement"],
                outcome=outcome, suspects=" ".join(suspects), **extra)


def write_csv(name, rows, head=None):
    rows = list(rows)
    RESULTS.mkdir(exist_ok=True)
    head = head or list(rows[0])
    with open(RESULTS/name, "w", newline="", encoding="utf-8") as out:
        w = csv.DictWriter(out, head, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def summary_rows(rows, variant_key, splits=("tune", "test")):
    """common.summarise per split and variant, flattened for a CSV."""
    out = []
    groups = defaultdict(list)
    for r in rows:
        groups[(r["split"], r[variant_key])].append(r)
    for (split, variant), rs in sorted(groups.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
        if split not in splits:
            continue
        for s in common.summarise(rs):
            out.append(dict(split=split, variant=variant, **{**s, "dataset": label(s["dataset"])}))
    return out


# ---------------------------------------------------------------- node cost
def days(measure_s=10.6496, extra_cpu_s=0., axes=1, interval_s=600, tuned=True, radio="lora",
         mah=7000):
    """Battery days from interval_energy/budget.py. The model's compute time
    is measure_s * 0.1567 s * compute_factor (2.0 assumed for envelope and
    order analysis, all axes of today's firmware); extra_cpu_s is added on
    top and `axes` scales the assumed order-analysis half of the factor."""
    base = measure_s*energy.DSP_S_PER_S
    factor = 1.0 + 1.0*axes + (extra_cpu_s/base if base else 0)
    kw = dict(energy.TUNED) if tuned else {}
    s = energy.Scenario(interval_s=interval_s, measure_s=measure_s, radio=radio,
                        compute_factor=factor, **kw)
    return energy.runtime_days(s, mah)


def cycle_mah(measure_s=10.6496, extra_cpu_s=0., axes=1, interval_s=600, tuned=True, radio="lora"):
    base = measure_s*energy.DSP_S_PER_S
    factor = 1.0 + 1.0*axes + (extra_cpu_s/base if base else 0)
    kw = dict(energy.TUNED) if tuned else {}
    s = energy.Scenario(interval_s=interval_s, measure_s=measure_s, radio=radio,
                        compute_factor=factor, **kw)
    return energy.cycle_mah(energy.cycle(s))


def energy_table(cases):
    """cases: {label: dict(measure_s=, extra_cpu_s=, axes=)}. Rows with the
    cycle charge and days at 7 Ah for the tuned LoRa SF7 node and the
    baseline Wi-Fi port, at 10 min and 1 h."""
    out = []
    for name, kw in cases.items():
        r = dict(case=name, **kw)
        for tag, opt in (("tuned_lora", dict(tuned=True, radio="lora")),
                         ("baseline_wifi", dict(tuned=False, radio="wifi"))):
            r[f"{tag}_cycle_mah"] = round(cycle_mah(**kw, **opt), 4)
            for interval in (600, 3600):
                r[f"{tag}_days_{interval//60}min"] = round(days(interval_s=interval, **kw, **opt))
        out.append(r)
    return out
