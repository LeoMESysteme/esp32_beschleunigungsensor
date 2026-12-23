"""Battery-side energy model of one interval-mode cycle.

All currents are battery-side mA at V_BAT unless a name says otherwise. Every constant
names its source; "assumption" marks values without a manufacturer or bench figure.
Sources and assumptions are explained in docs/firmware/interval-energy-budget.md and
docs/firmware/interval-energy-sources.md.

    python -B tools/research/interval_energy/budget.py tables   # Markdown tables for the doc
    python -B tools/research/interval_energy/budget.py phases   # baseline cycle by phase
    python -B tools/research/interval_energy/budget.py csv --out tools/research/interval_energy/scenarios.csv

--out writes UTF-8 with LF line ends on every platform; without it the output goes to stdout.
"""
import argparse
import csv
import math
import sys
from dataclasses import dataclass, replace

# --- Supply -------------------------------------------------------------------------
V_BAT = 3.7         # assumption: mean Li-ion voltage over the discharge at low current
ETA_ACTIVE = 0.90   # SGM6029 at 3.3 V out, PSM curve 92-94 % from 1 mA (p. 8), rounded down
ETA_SLEEP = 0.75    # assumption: no SGM6029 efficiency figure below 1 mA

# --- ESP32-S3 chip at 3.3 V, datasheet v2.2, table 5-9 (modem-sleep mode, radio clock
# gated, all peripheral clocks enabled), one core runs 32-bit accesses, the other idles.
CPU_MA = {80: 42.6, 160: 54.6, 240: 65.9}
WAITI_MA = {80: 36.1, 160: 42.3, 240: 47.6}   # same table, both cores idle (WAITI)
CPU_DUAL_MA = {80: 47.3, 160: 64.1, 240: 81.3}  # same table, both cores run 32-bit accesses
MEM_MA = 5.0        # assumption: octal PSRAM traffic and board parts while awake

# --- XIAO ESP32S3 board at the battery pad, 3.8 V (Seeed wiki specification table)
XIAO_DEEP_SLEEP_MA = 0.014
XIAO_LIGHT_SLEEP_MA = 2.0
XIAO_WIFI_MA = 100.0    # "Wi-Fi active mode", workload unspecified: used for connect, send
                        # and uploads
XIAO_V = 3.8
# User LED D3: 1.5 kOhm from 3V3 to GPIO21, lit when GPIO21 is low (XIAO schematic sheet 4).
# Forward voltage 2.0 V is an assumption.
USER_LED_MA = (3.3 - 2.0) / 1.5
# ESP-IDF v6.0 low-power mode, Wi-Fi scenarios: S3 at 160 MHz, DTIM 1, auto light sleep
# (supply voltage not stated, taken as the 3.3 V rail)
WIFI_AUTO_LIGHT_SLEEP_MA = 2.45

# Sustained TCP upload over Wi-Fi. Assumption: the bench sent 193 KiB/s at full rate over TCP
# (docs/wifi-tcp.md, 2026-12-11), taken lower for a site network with retries.
WIFI_BYTES_PER_S = 150e3

# --- IIS3DWB, DS12569 rev 8, table 4, p. 6 (3.0 V, 25 C, typical)
IIS_ON_MA = 1.1
IIS_PD_MA = 0.005
IIS_START_S = 0.02  # Ton 10 ms typ. plus configuration and margin (assumption)

# --- Wio-SX1262 module datasheet V1.1, section 3.3, p. 6 (3.3 V)
LORA_TX_MA = {22: 125.0, 14: 45.0 + 2.0}   # +14 dBm: SX1262 table 3-6 optimal PA plus
                                          # 2 mA for TCXO and switch (assumption)
LORA_RX_MA = 7.6
LORA_SLEEP_MA = 0.00162

# --- Carrier and battery hardware (none selected yet: assumptions)
CARRIER_SLEEP_MA = 0.005    # TCA9536, TCA9517, 74LVC1G17, pull-ups on 3V3
BATTERY_HW_MA = 0.005       # fuel gauge and switched boost in shutdown. The cell's protection
                            # circuit is part of the self-discharge assumption

# --- Firmware timing, ressourcen-und-optimierung.md section 2 (measured 2026-12-04, 240 MHz)
RECORD_BUSY_240 = 0.03      # SPI share of core 1, measured 2.6-4.5 %

# --- Cycle computation, bearing-core.md "Measured on the board" (measured 2026-12-23, firmware
# 796a004, 240 MHz, one core, no capture beside it). Contains the real-input FFT, the SIMD filter
# and the buffers in internal RAM. Until then the model used 0.1567 s/s (the live DSP) and an
# estimate of 0.91 s per axis.
CYCLE_WINDOW_S = 10.65      # 106,496 samples at 10 kHz, the recommended measurement
FEATURES_S = 2.324          # features and spectra of all three axes, resampling included
DSP_S_PER_S = FEATURES_S / CYCLE_WINDOW_S
ORDER_AXIS_S = 0.435        # bearing diagnosis (order analysis) of one axis at 1500 rpm

# Both cores computing. Assumption, not measured: 1.5 times faster than one core. Three axes on
# two cores split 2:1, and both cores share the PSRAM.
DUAL_CORE_SPEEDUP = 1.5


def order_compute_factor(axes, feature_axes=3):
    """Compute work relative to the features and spectra of all three axes, with order analysis
    on the given number of axes. Both parts scale with the window length, so the factor does
    not depend on it (assumption: the FFT's N log N growth is ignored). feature_axes below 3
    computes the features of fewer axes (assumption: the same time for each axis)."""
    return feature_axes / 3 + axes * ORDER_AXIS_S / FEATURES_S


@dataclass(frozen=True)
class Scenario:
    """Defaults describe a direct port of today's firmware to interval mode."""
    interval_s: float = 600
    measure_s: float = CYCLE_WINDOW_S   # order analysis study: 10.65 s, 5 s lower limit
    radio: str = "wifi"           # wifi, lora, lora_wifi (LoRa + Wi-Fi on demand) or none
    wifi_connect_s: float = 3.0   # plan sections 6 and 7 (estimate)
    wifi_wait_s: float = 0.0      # associated, waiting for CAN Edge to open the connection
    wifi_wait_ps: bool = False    # wait in Wi-Fi power save with auto light sleep
    wifi_send_s: float = 0.2      # assumption: status and result over an open socket
    send_every: int = 1           # transmit every n-th cycle, results batched
    alarms_per_day: float = 0.0   # with batching: alarms sent at once, outside the batch
    lora_sf: int = 7
    lora_payload: int = 50        # plan section 6: status 20-50 B
    lora_dbm: int = 22
    lora_rx_s: float = 0.1        # assumption: two receive windows without downlink
    lora_wait_s: float = 2.0      # assumption: LoRaWAN-like RX2 delay
    # LoRa + Wi-Fi on demand (radio split, user 2026-12-21): LoRa every cycle, Wi-Fi sessions
    # (connect, wait, send, upload) only for the cases below, averaged over the cycles.
    wifi_raw_per_day: float = 1.0           # assumption: one reference raw block a day
    wifi_suspicion_per_day: float = 0.1     # assumption: one suspicion upload in ten days
    wifi_config_per_day: float = 0.0        # assumption: config and update checks ride on the
                                            # raw upload session; 1/7 = a weekly own session
    wifi_raw_bytes: int = 1_600_000         # full 10 s native XYZ clip (plan section 6)
    esp_sleeps_on_air: bool = False
    boot_s: float = 0.35          # assumption: ROM, bootloader, 8 MB PSRAM test, app init
    record_mhz: int = 240
    record_light_sleep: bool = False
    record_awake: float = 0.15    # assumption: awake share with light sleep between FIFO reads
    compute_mhz: int = 240
    compute_factor: float = order_compute_factor(1)   # 1.19: order analysis on one axis
    compute_speedup: float = 1.0  # against the measured times; for what-if cases
    compute_cores: int = 1        # 2: DUAL_CORE_SPEEDUP at the current of both cores
    compute_bound: float = 0.7    # assumption: share of compute time that scales with clock
    save_s: float = 0.05          # assumption: RTC/NVS state and sleep entry
    sleep: str = "deep"           # deep or light
    sensor_gated: bool = False
    led_in_sleep: bool = False    # GPIO21 driven or held low during sleep
    encoder_w: float = 0.0        # speed sensor and front-end power while measuring
    encoder_eff: float = 0.85     # assumption: switched boost converter
    clips_per_day: float = 0.0
    clip_bytes: int = 8000        # plan section 6: reduced clip 4-12 KB
    self_discharge_pct_month: float = 2.0   # assumption: no manufacturer figure found
    self_discharge: str = "proportional"    # of the remaining charge; "linear": of nominal
    usable: float = 0.85          # assumption: cut-off near 3.3 V rail dropout, ageing, 20 C


def rail(ma_3v3, eta=ETA_ACTIVE):
    """Battery current for a load on the XIAO 3.3 V rail."""
    return ma_3v3 * 3.3 / (V_BAT * eta)


def board(ma_3v8):
    """Battery current for a XIAO board figure given at 3.8 V, at constant power."""
    return ma_3v8 * XIAO_V / V_BAT


def lora_airtime_s(payload, sf=7, bw_hz=125e3, cr=1, preamble=8, header=True, crc=True):
    """SX1261/2 datasheet section 6.1.4: time on air, LDRO for symbols >= 16.38 ms."""
    symbol = 2 ** sf / bw_hz
    ldro = symbol >= 16.38e-3
    bits = 8 * payload + (16 if crc else 0) - 4 * sf + 8 + (20 if header else 0)
    blocks = math.ceil(max(bits, 0) / (4 * (sf - 2 if ldro else sf)))
    return (preamble + 4.25 + 8 + blocks * (cr + 4)) * symbol


def fft_ms(n, mhz=240, kind="fft2r"):
    """ESP-DSP complex float FFT on the S3, scaled N log N from the 1024-point benchmark."""
    cycles_1024 = {"fft2r": 97847, "fft4r": 64482}[kind]
    return cycles_1024 * n / 1024 * math.log2(n) / 10 / (mhz * 1e3)


def compute_s(s):
    scale = s.compute_bound * 240 / s.compute_mhz + 1 - s.compute_bound
    cores = DUAL_CORE_SPEEDUP if s.compute_cores == 2 else 1
    return s.measure_s * DSP_S_PER_S * s.compute_factor / s.compute_speedup / cores * scale


def esp_waiting(s):
    return board(XIAO_LIGHT_SLEEP_MA) if s.esp_sleeps_on_air else rail(WAITI_MA[80] + MEM_MA)


def clip_mah(s):
    """Charge to send one reduced clip with the scenario's radio."""
    if s.radio in ("wifi", "lora_wifi"):    # with the radio split clips go over Wi-Fi
        return board(XIAO_WIFI_MA) * (s.wifi_connect_s + s.clip_bytes / WIFI_BYTES_PER_S) / 3600
    if s.radio == "lora":
        packets = math.ceil(s.clip_bytes / 214)   # 222 B frames with an 8 B fragment header
        on_air = packets * lora_airtime_s(222, s.lora_sf)
        busy = rail(LORA_TX_MA[s.lora_dbm]) + esp_waiting(s)
        return (on_air * busy + packets * 0.05 * esp_waiting(s)) / 3600
    return 0.0


def cycle(s=Scenario()):
    """Return {phase: (seconds, battery mA)}. The phases fill exactly one interval."""
    if (s.radio not in ("wifi", "lora", "lora_wifi", "none") or s.sleep not in ("deep", "light")
            or s.lora_dbm not in LORA_TX_MA or min(s.measure_s, s.boot_s, s.encoder_w) < 0
            or min(s.alarms_per_day, s.wifi_raw_per_day, s.wifi_suspicion_per_day,
                   s.wifi_config_per_day, s.wifi_raw_bytes) < 0
            or s.send_every < 1 or not 0 < s.record_awake <= 1 or s.compute_cores not in (1, 2)):
        raise ValueError("Check scenario")
    encoder = s.encoder_w * 1e3 / (V_BAT * s.encoder_eff)
    f = s.record_mhz
    if s.record_light_sleep:
        record = (rail(s.record_awake * (CPU_MA[f] + MEM_MA) + IIS_ON_MA)
                  + (1 - s.record_awake) * board(XIAO_LIGHT_SLEEP_MA))
    else:
        busy = min(1.0, RECORD_BUSY_240 * 240 / f)
        record = rail(WAITI_MA[f] + busy * (CPU_MA[f] - WAITI_MA[f]) + MEM_MA + IIS_ON_MA)
    awake = rail(CPU_MA[240] + MEM_MA)
    p = {
        "boot": (s.boot_s, awake),
        "sensor start": (IIS_START_S, record + encoder),
        "record": (s.measure_s, record + encoder),
        "compute": (compute_s(s), rail((CPU_DUAL_MA if s.compute_cores == 2 else CPU_MA)[s.compute_mhz]
                                       + MEM_MA)),
        "save": (s.save_s, awake),
    }
    # Contacts per cycle of the per-cycle path: every n-th cycle, plus alarms in the cycles
    # that would not send anyway (probability 1 - 1/n). Without alarms c is 1, so the times
    # are exactly the earlier t / n.
    n, day = s.send_every, s.interval_s / 86400
    c = 1 + s.alarms_per_day * day * (n - 1)
    wifi_ma = board(XIAO_WIFI_MA)
    wifi_wait_ma = rail(WIFI_AUTO_LIGHT_SLEEP_MA) if s.wifi_wait_ps else wifi_ma
    if s.radio == "wifi":
        p["wifi connect"] = (s.wifi_connect_s * c / n, wifi_ma)
        p["wifi wait"] = (s.wifi_wait_s * c / n, wifi_wait_ma)
        p["wifi send"] = (s.wifi_send_s * c / n, wifi_ma)
    elif s.radio in ("lora", "lora_wifi"):
        wait = esp_waiting(s)
        p["lora tx"] = (lora_airtime_s(s.lora_payload, s.lora_sf) * c / n,
                        rail(LORA_TX_MA[s.lora_dbm]) + wait)
        p["lora rx"] = (s.lora_rx_s * c / n, rail(LORA_RX_MA) + wait)
        p["lora wait"] = (s.lora_wait_s * c / n, wait)
    if s.radio == "lora_wifi":
        # Wi-Fi sessions and raw uploads per cycle, as average times at their real currents.
        uploads = (s.wifi_raw_per_day + s.wifi_suspicion_per_day) * day
        sessions = uploads + s.wifi_config_per_day * day
        p["wifi connect"] = (s.wifi_connect_s * sessions, wifi_ma)
        p["wifi wait"] = (s.wifi_wait_s * sessions, wifi_wait_ma)
        p["wifi send"] = (s.wifi_send_s * sessions, wifi_ma)
        p["wifi upload"] = (s.wifi_raw_bytes / WIFI_BYTES_PER_S * uploads, wifi_ma)
    if s.clips_per_day:
        # Spread the clip charge over the cycles as an equivalent 1 s phase.
        p["clips"] = (1.0, clip_mah(s) * 3600 * s.clips_per_day * s.interval_s / 86400)
    extras = (0 if s.sensor_gated else rail(IIS_PD_MA, ETA_SLEEP)) \
        + (rail(USER_LED_MA) if s.led_in_sleep else 0) \
        + rail(LORA_SLEEP_MA + CARRIER_SLEEP_MA, ETA_SLEEP) + BATTERY_HW_MA
    floor = board(XIAO_DEEP_SLEEP_MA if s.sleep == "deep" else XIAO_LIGHT_SLEEP_MA)
    p = {k: v for k, v in p.items() if v[0] > 0}
    rest = s.interval_s - sum(t for t, _ in p.values())
    if rest < 0:
        raise ValueError("Cycle exceeds interval")
    p["sleep"] = (rest, floor + extras)
    return p


def mean_ma(phases):
    return sum(t * i for t, i in phases.values()) / sum(t for t, _ in phases.values())


def cycle_mah(phases, skip=("sleep",)):
    return sum(t * i for k, (t, i) in phases.items() if k not in skip) / 3600


HOURS_PER_MONTH = 365.25 * 24 / 12


def runtime_hours(s, mah):
    """Hours until the usable charge is gone.

    proportional: dQ/dt = -I - k*Q, the cell loses k per month of its remaining charge.
    linear: a constant k of the nominal capacity per month, the conservative bound.
    """
    if s.self_discharge not in ("proportional", "linear"):
        raise ValueError("Check self_discharge")
    load, charge = mean_ma(cycle(s)), s.usable * mah
    k = s.self_discharge_pct_month / 100 / HOURS_PER_MONTH
    if k == 0:
        return charge / load
    if s.self_discharge == "linear":
        return charge / (load + k * mah)
    return math.log1p(k * charge / load) / k


def runtime_days(s, mah):
    return runtime_hours(s, mah) / 24


def self_discharge_ma(s, mah):
    """Self-discharge averaged over the runtime."""
    if s.self_discharge_pct_month == 0:
        return 0.0                  # exactly, without the rounding of the difference below
    return s.usable * mah / runtime_hours(s, mah) - mean_ma(cycle(s))


def mah_per_year(s, mah=7000):
    """Load plus self-discharge averaged over the runtime, in mAh per year."""
    return s.usable * mah / runtime_hours(s, mah) * 365.25 * 24


BATTERIES = (2600, 3500, 7000)
INTERVALS = (600, 1800, 3600)
RADIOS = {
    "Wi-Fi, 3 s connect": dict(radio="wifi"),
    "Wi-Fi, 32 s CAN Edge wait": dict(radio="wifi", wifi_wait_s=32),
    "LoRa SF7, +22 dBm": dict(radio="lora"),
    "LoRa SF12, +22 dBm": dict(radio="lora", lora_sf=12),
}
# Radio split and batched sending (decided on 2026-12-21), kept apart from RADIOS so the earlier
# tables and the first rows of scenarios.csv stay as they were.
RADIO_SPLIT = {
    "LoRa SF7 + Wi-Fi on demand": dict(radio="lora_wifi"),
    "Wi-Fi, batched every 6th": dict(radio="wifi", send_every=6, alarms_per_day=0.1),
    "Wi-Fi, batched every 12th": dict(radio="wifi", send_every=12, alarms_per_day=0.1),
}
# The former compute speed-up of 1.3 (real FFT, radix-4, IRAM) is done and part of the measured times.
TUNED = dict(record_mhz=80, record_light_sleep=True, boot_s=0.15, esp_sleeps_on_air=True,
             compute_speedup=1.0, wifi_wait_ps=True)

# Each lever compares two variants of the baseline: (label, without, with). The effect is
# the charge the "with" variant saves per year, including self-discharge at 7 Ah.
LEVERS = [
    ("Deep instead of light sleep between cycles", dict(sleep="light"), {}),
    ("No 32 s wait for CAN Edge to connect", dict(wifi_wait_s=32), {}),
    ("32 s CAN Edge wait in Wi-Fi auto light sleep", dict(wifi_wait_s=32),
     dict(wifi_wait_s=32, wifi_wait_ps=True)),
    ("Measurement 10.65 s instead of 30 s", dict(measure_s=30), {}),
    ("Measurement 5 s instead of 10.65 s", {}, dict(measure_s=5)),
    ("Order analysis on one axis instead of three",
     dict(compute_factor=order_compute_factor(3)), {}),
    ("LoRa SF7 instead of Wi-Fi", {}, dict(radio="lora")),
    ("LoRa SF7 instead of SF12", dict(radio="lora", lora_sf=12), dict(radio="lora")),
    ("LoRa +14 dBm instead of +22 dBm (SF7)", dict(radio="lora"), dict(radio="lora", lora_dbm=14)),
    ("ESP light sleep during LoRa airtime and RX wait", dict(radio="lora"),
     dict(radio="lora", esp_sleeps_on_air=True)),
    ("Wi-Fi fast connect 1 s (static IP, stored channel)", {}, dict(wifi_connect_s=1)),
    ("Wi-Fi batched: send every 6th cycle", {}, dict(send_every=6)),
    ("Light sleep between FIFO reads while recording", {}, dict(record_light_sleep=True)),
    ("Record at 80 MHz instead of 240 MHz", {}, dict(record_mhz=80)),
    ("Boot 0.15 s instead of 0.35 s (no PSRAM test)", {}, dict(boot_s=0.15)),
    ("Self-discharge 1 %/month instead of 2 %/month", {}, dict(self_discharge_pct_month=1)),
    # Features beside a capture: 10.9 s at first, 2.9 s now (bearing-core.md), same ratio assumed here.
    ("Fast cycle computation (done: real FFT, SIMD filter, internal RAM)",
     dict(compute_factor=10.9 / 2.9 + ORDER_AXIS_S / FEATURES_S), {}),
    ("Compute on both cores (assumption: 1.5 times faster)", {}, dict(compute_cores=2)),
    ("Compute at 240 MHz instead of 80 MHz", dict(compute_mhz=80), {}),
    ("Compute at 240 MHz instead of 160 MHz", dict(compute_mhz=160), {}),
    ("IIS3DWB supply switched off in sleep", {}, dict(sensor_gated=True)),
    ("User LED off in sleep (GPIO21 not driven low)", dict(led_in_sleep=True), {}),
    ("No daily 8 KB clip over LoRa SF7", dict(radio="lora", clips_per_day=1),
     dict(radio="lora")),
]


def lever_kind(without, with_):
    if not with_:
        return "loss avoided"       # the baseline already has it
    return "gain vs baseline" if not without else "gain vs variant"


def lever_rows(interval_s, mah=7000):
    """Return (label, kind, mAh/year saved, runtime change in %) for each lever."""
    rows = []
    for label, without, with_ in LEVERS:
        a = Scenario(interval_s=interval_s, **without)
        b = Scenario(interval_s=interval_s, **with_)
        rows.append((label, lever_kind(without, with_), mah_per_year(a, mah) - mah_per_year(b, mah),
                     100 * (runtime_days(b, mah) / runtime_days(a, mah) - 1)))
    return rows


def tables(out):
    w = out.write
    for title, extra in (("Baseline: direct port of today's firmware", {}),
                         ("Tuned firmware: record at 80 MHz with light sleep, fast boot, "
                          "ESP asleep on air, CAN Edge wait in power save", TUNED)):
        w(f"\n### {title}\n\n| Radio | Interval | Cycle charge (mAh) | Mean (mA) | "
          + " | ".join(f"{c / 1000:g} Ah (days)" for c in BATTERIES) + " |\n")
        w("| --- | --- | ---: | ---: | " + " | ".join("---:" for _ in BATTERIES) + " |\n")
        for name, radio in RADIOS.items():
            for interval in INTERVALS:
                s = Scenario(interval_s=interval, **radio, **extra)
                p = cycle(s)
                days = " | ".join(f"{runtime_days(s, c):.0f}" for c in BATTERIES)
                w(f"| {name} | {interval // 60:g} min | {cycle_mah(p):.3f} | "
                  f"{mean_ma(p):.3f} | {days} |\n")
    for interval in (600, 3600):
        w(f"\n### Levers at {interval // 60:g} min, baseline firmware, 7 Ah\n\n"
          "| Lever | Kind | Saves (mAh/year) | Runtime change |\n| --- | --- | ---: | ---: |\n")
        for label, kind, saved, gain in sorted(lever_rows(interval), key=lambda r: -r[2]):
            w(f"| {label} | {kind} | {saved:,.0f} | {gain:+.0f} % |\n")
    w("\n### Radio split and batched sending, tuned firmware\n\n| Radio | Interval | "
      "Cycle charge (mAh) | Mean (mA) | "
      + " | ".join(f"{c / 1000:g} Ah (days)" for c in BATTERIES) + " |\n")
    w("| --- | --- | ---: | ---: | " + " | ".join("---:" for _ in BATTERIES) + " |\n")
    split = {"Wi-Fi only, 3 s connect": RADIOS["Wi-Fi, 3 s connect"],
             "LoRa SF7 only": RADIOS["LoRa SF7, +22 dBm"], **RADIO_SPLIT}
    for name, radio in split.items():
        for interval in INTERVALS:
            s = Scenario(interval_s=interval, **radio, **TUNED)
            p = cycle(s)
            days = " | ".join(f"{runtime_days(s, c):.0f}" for c in BATTERIES)
            w(f"| {name} | {interval // 60:g} min | {cycle_mah(p):.3f} | "
              f"{mean_ma(p):.3f} | {days} |\n")
    w("\n### Self-discharge assumption, 7 Ah, runtime in days\n\n"
      "| Case | Interval | None | 1 %/month | 2 %/month | 3 %/month | 2 %/month linear |\n"
      "| --- | --- | ---: | ---: | ---: | ---: | ---: |\n")
    for name, extra in (("Baseline, Wi-Fi 3 s", {}),
                        ("Tuned, LoRa SF7", dict(radio="lora", **TUNED))):
        for interval in (600, 3600):
            cases = [dict(self_discharge_pct_month=x) for x in (0, 1, 2, 3)]
            cases.append(dict(self_discharge="linear"))
            days = " | ".join(f"{runtime_days(Scenario(interval_s=interval, **extra, **c), 7000):.0f}"
                              for c in cases)
            w(f"| {name} | {interval // 60:g} min | {days} |\n")


def phase_table(out, s=Scenario()):
    p = cycle(s)
    total = sum(t * i for t, i in p.values())
    out.write("| Phase | Time (s) | Battery current (mA) | Charge (mAh) | Share |\n"
              "| --- | ---: | ---: | ---: | ---: |\n")
    for name, (t, i) in p.items():
        out.write(f"| {name} | {t:.3f} | {i:.3f} | {t * i / 3600:.4f} | "
                  f"{100 * t * i / total:.1f} % |\n")
    out.write(f"\nSelf-discharge at 7 Ah adds {self_discharge_ma(s, 7000):.3f} mA on average "
              f"over the runtime to the load of {mean_ma(p):.3f} mA.\n")


def scenarios_csv(out):
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["radio", "interval_s", "measure_s", "firmware", "cycle_mAh", "mean_mA",
                *(f"days_{c}" for c in BATTERIES)])
    for name, radio in {**RADIOS, **RADIO_SPLIT}.items():
        for firmware, extra in (("baseline", {}), ("tuned", TUNED)):
            for measure in (2, 5, CYCLE_WINDOW_S, 30):
                for interval in INTERVALS:
                    s = Scenario(interval_s=interval, measure_s=measure, **radio, **extra)
                    p = cycle(s)
                    w.writerow([name, interval, measure, firmware, round(cycle_mah(p), 4),
                                round(mean_ma(p), 4),
                                *(round(runtime_days(s, c), 1) for c in BATTERIES)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("what", choices=("tables", "phases", "csv"))
    parser.add_argument("--out", help="write to this file with LF line ends")
    args = parser.parse_args()
    write = {"tables": tables, "phases": phase_table, "csv": scenarios_csv}[args.what]
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as out:
            write(out)
    else:
        sys.stdout.reconfigure(newline="\n")
        write(sys.stdout)
