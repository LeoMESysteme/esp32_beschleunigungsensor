"""What the target of more than 365 days at a 10 min interval needs, computed with budget.py.

    python -B tools/research/interval_energy/target.py    # Markdown tables for the docs

The model itself stays in budget.py. This file only combines its scenarios: the charge that
one interval may cost, the path from today's firmware to the target, combinations of radio
and axes, and an estimate of what the supply of carrier Rev A adds. Explained in
docs/firmware/interval-energy-explained.md, section 4.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from budget import (HOURS_PER_MONTH, TUNED, V_BAT, Scenario, cycle, mean_ma,  # noqa: E402
                    order_compute_factor, runtime_days)

TARGET_DAYS = 365
INTERVAL_S = 600
MAH = 7000

# Supply of carrier Rev A, which budget.py does not contain: it models the XIAO at its battery pad.
# TPS63031 quiescent current, SLVS696D p. 5, typical at 3.6 V: 25 uA at the input and 4 uA at the
# 3.3 V output. Battery divider R3 + R4 = 2 MOhm. PMEG1020EH forward voltage 0.17 V typical at 0.1 A.
REV_A_SLEEP_MA = 0.025 + 0.004 * 3.3 / V_BAT + V_BAT / 2000
REV_A_DIODE_V = 0.17

# From today's firmware, ported unchanged, to a node without LoRa that meets the target.
STEPS = (  # (label, changes against the row before)
    ("Today's firmware, ported unchanged", {}),
    ("Light sleep between FIFO reads", dict(record_light_sleep=True)),
    ("Record at 80 MHz", dict(record_mhz=80)),
    ("Send every 6th cycle", dict(send_every=6, alarms_per_day=0.1)),
    ("Compute 30 % faster", dict(compute_speedup=1.3)),
    ("Boot in 0.15 s", dict(boot_s=0.15)),
)
THREE_AXES = ("Order analysis on three axes", dict(compute_factor=order_compute_factor(3)))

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


def steps(interval_s=INTERVAL_S):
    """[(label, scenario)] of the path, each row with all changes up to it, three axes last."""
    out, kw = [], {}
    for label, change in (*STEPS, THREE_AXES):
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


def tables(out):
    w = out.write
    w(f"One 10 min interval may cost {allowed_ma() / 6:.3f} mAh, a mean load of {allowed_ma():.3f} mA, "
      f"for {TARGET_DAYS} days on {MAH / 1000:g} Ah.\n\n")
    w("| Step | Charge per interval (mAh) | Runtime (days) |\n| --- | ---: | ---: |\n")
    for label, s in steps():
        w(f"| {label} | {interval_mah(s):.3f} | {runtime_days(s, MAH):.0f} |\n")
    w("\n| Radio, tuned firmware, 10 min | No order analysis | One axis | Three axes | "
      "Three axes, compute 2× faster | One axis, Rev A supply |\n"
      "| --- | ---: | ---: | ---: | ---: | ---: |\n")
    for label, kw in COMBINATIONS:
        def days(axes, **more):
            return runtime_days(Scenario(**{**TUNED, **kw, **more}, compute_factor=order_compute_factor(axes)), MAH)
        w(f"| {label} | {days(0):.0f} | {days(1):.0f} | {days(3):.0f} | {days(3, compute_speedup=2):.0f} | "
          f"{rev_a_days(Scenario(**TUNED, **kw)):.0f} |\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    tables(sys.stdout)
