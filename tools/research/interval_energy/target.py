"""What the target of more than 365 days at a 10 min interval needs, computed with budget.py.

    python -B tools/research/interval_energy/target.py    # Markdown tables for the docs

The model itself stays in budget.py. This file only combines its scenarios: the charge that
one interval may cost, the path from today's firmware towards the target, combinations of radio
and axes, the savings that are left, and an estimate of what the supply of carrier Rev A adds.
Explained in
docs/firmware/interval-energy-explained.md, section 4.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from budget import (CPU_MA, HOURS_PER_MONTH, IIS_ON_MA, MEM_MA, TUNED, V_BAT,  # noqa: E402
                    Scenario, cycle, mean_ma, order_compute_factor, rail, runtime_days)

TARGET_DAYS = 365
INTERVAL_S = 600
MAH = 7000

# Supply of carrier Rev A, which budget.py does not contain: it models the XIAO at its battery pad.
# TPS63031 quiescent current, SLVS696D p. 5, typical at 3.6 V: 25 uA at the input and 4 uA at the
# 3.3 V output. Battery divider R3 + R4 = 2 MOhm. PMEG1020EH forward voltage 0.17 V typical at 0.1 A.
REV_A_SLEEP_MA = 0.025 + 0.004 * 3.3 / V_BAT + V_BAT / 2000
REV_A_DIODE_V = 0.17

# From today's firmware, ported unchanged, towards the target on a node without LoRa.
STEPS = (  # (label, changes against the row before)
    ("Today's firmware, ported unchanged", {}),
    ("Light sleep between FIFO reads", dict(record_light_sleep=True)),
    ("Record at 80 MHz", dict(record_mhz=80)),
    ("Send every 6th cycle", dict(send_every=6, alarms_per_day=0.1)),
    ("Boot in 0.15 s", dict(boot_s=0.15)),      # up to here: the tuned firmware
    ("Order analysis on three axes", dict(compute_factor=order_compute_factor(3))),
    ("Compute on both cores", dict(compute_cores=2)),
)

# What is left to save, each alone on the tuned firmware with order analysis on three axes.
SAVINGS = (  # (label, changes)
    ("Measure 5 s instead of 10.65 s", dict(measure_s=5)),
    ("One axis per cycle in turn, features and diagnosis", dict(compute_factor=order_compute_factor(1, 1))),
    ("Interval 15 min", dict(interval_s=900)),
    ("Diagnosis of each axis every 6th cycle, features always", dict(compute_factor=order_compute_factor(3 / 6))),
    ("Interval 12 min", dict(interval_s=720)),
    ("Diagnosis of one axis per cycle in turn, features always", dict(compute_factor=order_compute_factor(1))),
    ("Compute on both cores, 1.5× faster", dict(compute_cores=2)),
    ("Wi-Fi connect in 1 s instead of 3 s", dict(wifi_connect_s=1)),
    ("Awake 10 % instead of 15 % while recording", dict(record_awake=0.10)),
    ("Boot in 0.10 s instead of 0.15 s", dict(boot_s=0.10)),
)
BOTH, FAST, TURN = dict(compute_cores=2), dict(wifi_connect_s=1), dict(compute_factor=order_compute_factor(1))
ALONE = dict(compute_factor=order_compute_factor(1, 1))
PLANS = (  # (label, changes), on the same firmware
    ("Both cores", BOTH),
    ("Both cores, connect in 1 s", {**BOTH, **FAST}),
    ("Both cores, connect in 1 s, awake 10 % while recording", {**BOTH, **FAST, "record_awake": 0.10}),
    ("Both cores, connect in 1 s, diagnosis of one axis in turn", {**BOTH, **FAST, **TURN}),
    ("One axis per cycle in turn, features and diagnosis", ALONE),
    ("The same with both cores and connect in 1 s", {**ALONE, **BOTH, **FAST}),
)

# The same computation beside a running capture, measured 2026-12-23 (bearing-core.md): features
# 2.9 s, diagnosis 0.59 s per axis.
BESIDE_FEATURES_S, BESIDE_AXIS_S = 2.9, 0.59

COMBINATIONS = (  # (radio, keywords)
    ("Wi-Fi every cycle", dict(radio="wifi")),
    ("Wi-Fi, every 4th cycle", dict(radio="wifi", send_every=4, alarms_per_day=0.1)),
    ("Wi-Fi, every 6th cycle", dict(radio="wifi", send_every=6, alarms_per_day=0.1)),
    ("Wi-Fi, every 12th cycle", dict(radio="wifi", send_every=12, alarms_per_day=0.1)),
    ("LoRa SF7 every cycle", dict(radio="lora")),
    ("LoRa SF7, Wi-Fi on demand", dict(radio="lora_wifi")),
)


def allowed_ma(days=TARGET_DAYS, mah=MAH, s=Scenario()):
    """Mean load that empties the usable charge in exactly this time (proportional self-discharge)."""
    k, h = s.self_discharge_pct_month / 100 / HOURS_PER_MONTH, days * 24
    return s.usable * mah * k / math.expm1(k * h)


def interval_mah(s):
    """Charge of one whole interval, sleep included."""
    return mean_ma(cycle(s)) * s.interval_s / 3600


def three_axes(radio, **change):
    """Tuned firmware with order analysis on three axes, a radio and further changes."""
    return Scenario(**{**TUNED, "compute_factor": order_compute_factor(3), **radio, **change})


def steps(interval_s=INTERVAL_S):
    """[(label, scenario)] of the path, each row with all changes up to it."""
    out, kw = [], {}
    for label, change in STEPS:
        kw = {**kw, **change}
        out.append((label, Scenario(interval_s=interval_s, **kw)))
    return out


def rev_a_days(s, mah=MAH):
    """Estimate with the supply of Rev A: its own current always, the diode drop while awake."""
    phases = cycle(s)
    lost = 1 / (1 - REV_A_DIODE_V / V_BAT)
    load = sum(t * (i * (1 if name == "sleep" else lost) + REV_A_SLEEP_MA)
               for name, (t, i) in phases.items()) / s.interval_s
    k = s.self_discharge_pct_month / 100 / HOURS_PER_MONTH
    return math.log1p(k * s.usable * mah / load) / k / 24


def compute_while_recording_mah(s, slower=True):
    """Charge an interval saves (+) or costs (-) when the cycle is computed during the recording.

    The computing time then replaces recording current, but the measured times beside a capture
    are longer. slower=False takes the times without a capture. Optimistic: a part of the
    computation needs the whole window and cannot start early."""
    p, axes = cycle(s), 3
    alone, busy = p["compute"][0], rail(CPU_MA[240] + MEM_MA)
    beside = BESIDE_FEATURES_S + axes * BESIDE_AXIS_S if slower else alone
    return (alone * busy + beside * (p["record"][1] - rail(IIS_ON_MA)) - beside * busy) / 3600


def tables(out):
    w = out.write
    w(f"One 10 min interval may cost {allowed_ma() / 6:.3f} mAh, a mean load of {allowed_ma():.3f} mA, "
      f"for {TARGET_DAYS} days on {MAH / 1000:g} Ah.\n\n")
    w("| Step | Charge per interval (mAh) | Runtime (days) |\n| --- | ---: | ---: |\n")
    for label, s in steps():
        w(f"| {label} | {interval_mah(s):.3f} | {runtime_days(s, MAH):.0f} |\n")
    w("\n| Radio, tuned firmware, 10 min | No order analysis | One axis | Three axes | "
      "Three axes, both cores | One axis, supply of Rev A | Three axes, supply of Rev A |\n"
      "| --- | ---: | ---: | ---: | ---: | ---: | ---: |\n")
    for label, kw in COMBINATIONS:
        def days(axes, **more):
            return runtime_days(Scenario(**{**TUNED, **kw, **more}, compute_factor=order_compute_factor(axes)), MAH)
        w(f"| {label} | {days(0):.0f} | {days(1):.0f} | {days(3):.0f} | {days(3, compute_cores=2):.0f} | "
          f"{rev_a_days(Scenario(**TUNED, **kw)):.0f} | "
          f"{rev_a_days(three_axes(kw)):.0f} |\n")
    radios = [dict(COMBINATIONS)[name] for name in ("Wi-Fi, every 6th cycle", "Wi-Fi, every 12th cycle",
                                                    "LoRa SF7 every cycle")]
    w("\n| Saving, three axes | Saved per 10 min (mAh) | Wi-Fi, every 6th cycle | Wi-Fi, every 12th cycle | "
      "LoRa SF7 every cycle |\n| --- | ---: | ---: | ---: | ---: |\n")
    base = three_axes(radios[0])
    for label, change in (("None", {}), *SAVINGS):
        s = three_axes(radios[0], **change)
        saved = (mean_ma(cycle(base)) - mean_ma(cycle(s))) / 6
        w(f"| {label} | {saved:.3f} | " + " | ".join(
            f"{runtime_days(three_axes(r, **change), MAH):.0f}" for r in radios) + " |\n")
    w("\n| Plan, three axes | Wi-Fi, every 6th cycle | Wi-Fi, every 12th cycle | "
      "Every 6th, supply of Rev A | Every 12th, supply of Rev A |\n| --- | ---: | ---: | ---: | ---: |\n")
    for label, change in PLANS:
        ss = [three_axes(r, **change) for r in radios[:2]]
        w(f"| {label} | " + " | ".join([f"{runtime_days(s, MAH):.0f}" for s in ss]
                                       + [f"{rev_a_days(s):.0f}" for s in ss]) + " |\n")
    w(f"\nComputing while recording, three axes: {compute_while_recording_mah(base):+.4f} mAh with the times "
      f"measured beside a capture, {compute_while_recording_mah(base, slower=False):+.4f} mAh without slowdown.\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    tables(sys.stdout)
