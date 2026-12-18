# Interval energy and compute budget

[Explained with figures](interval-energy-explained.md) · [Interval mode and operating modes](intervallbetrieb-und-betriebsarten.md) · [Power consumption and sleep](energiesparmodus-und-sleep.md) · [Resources and optimisation](ressourcen-und-optimierung.md) · [Source values](interval-energy-sources.md) · [Model](../../tools/research/interval_energy/budget.py) · [PC benchmark](../../tools/research/interval_energy/bench.md)

> **Status, 2026-12-18: estimate.** No board was measured for this page. Currents come from manufacturer documents ([source values](interval-energy-sources.md), each marked verified or assumption) and the firmware's measured CPU times. Every number below comes from `budget.py` and changes when its constants change. The [measurement protocol](#6-measurement-protocol) replaces the assumptions with a current trace.

**In short:**

- **The plan's order of magnitude holds.** A direct port of today's firmware costs about **0.31 mAh per cycle** with Wi-Fi; the plan estimated 0.32 mAh. With 7 Ah that is **about 4 months at 10 min and 15–19 months at 1 h**, not the 5 months and "over 2 years" of the plan, whose figures exclude self-discharge and the usable share of the cell, as it notes. The range comes from the self-discharge *assumption*: 2 % per month of the remaining charge gives the upper end, 2 % of the nominal capacity for the whole life the lower, conservative end.
- **Measuring is not cheap yet.** Recording 10 s with the CPU awake at 240 MHz is the largest item of a cycle (47 %), larger than the 3 s Wi-Fi connection (27 %, 29 % with sending). Recording at 80 MHz with light sleep between FIFO reads cuts the recording current to a fifth.
- **The biggest risks are waiting, not computing:** a 32 s wait for CAN Edge with the radio fully on quadruples the cycle charge, light sleep instead of deep sleep between cycles costs 0.4–2 mA all the time, and a user LED left on costs 0.9 mA.
- **With tuned firmware and LoRa SF7, 7 Ah lasts about 11–13 months at 10 min and 2.2–3.6 years at 1 h**, with the same self-discharge range (2 % per month of nominal or of remaining charge, *assumption*). At 1 h, self-discharge then draws 60 % as much charge as the node itself, so a larger cell helps less than its capacity suggests. Calendar ageing of the cell is not modelled, so the multi-year figures are optimistic.
- **Computing fast and then sleeping is right.** At 240 MHz a cycle's computation takes 61 µAh, at 80 MHz 99 µAh. Compute optimisations (real FFT, radix-4, internal RAM) change the runtime by a few percent only, until recording and radio are tuned; then computing is the largest item and they become worth 14–36 %.

## 1. Reproduce

Run from the repository root with the project's virtual environment. `--out` writes the file with LF line ends; a PowerShell redirect would re-encode it. The model needs only the Python standard library; the benchmark needs NumPy and SciPy.

```powershell
python -B tools/research/interval_energy/budget.py tables   # sections 3 and 4
python -B tools/research/interval_energy/budget.py phases   # section 2
python -B tools/research/interval_energy/budget.py csv --out tools/research/interval_energy/scenarios.csv
cd tools/research/interval_energy; python -B -m unittest test_budget; cd ../../..
python -B tools/research/interval_energy/bench.py --test
python -B tools/research/interval_energy/bench.py
```

[`scenarios.csv`](../../tools/research/interval_energy/scenarios.csv) holds all combinations of radio, interval, measurement duration (2, 5, 10, 30 s) and firmware state for 2.6, 3.5 and 7 Ah. To try another case, change a field of `Scenario` in [`budget.py`](../../tools/research/interval_energy/budget.py), for example `Scenario(interval_s=1800, measure_s=5, radio="lora")`.

## 2. The cycle

The model splits each interval into phases with a duration and a battery-side current at 3.7 V. Chip currents on the 3.3 V rail are converted with 90 % converter efficiency while awake and 75 % in sleep (*assumptions*, [why](interval-energy-sources.md#where-the-current-is-measured)). Board figures from Seeed are used where they exist, chip figures plus an assumed 5 mA for memory and board parts otherwise.

**Baseline: a direct port of today's firmware**, Wi-Fi, 10 min interval, 10 s measurement:

| Phase | Time (s) | Battery current (mA) | Charge (mAh) | Share |
| --- | ---: | ---: | ---: | ---: |
| boot | 0.350 | 70.261 | 0.0068 | 2.2 % |
| sensor start | 0.020 | 53.760 | 0.0003 | 0.1 % |
| record | 10.000 | 53.760 | 0.1493 | 47.4 % |
| compute | 3.134 | 70.261 | 0.0612 | 19.4 % |
| save | 0.050 | 70.261 | 0.0010 | 0.3 % |
| wifi connect | 3.000 | 102.703 | 0.0856 | 27.1 % |
| wifi send | 0.200 | 102.703 | 0.0057 | 1.8 % |
| sleep | 583.246 | 0.033 | 0.0054 | 1.7 % |

Self-discharge at 7 Ah adds 0.080 mA on average over the runtime to the load of 1.892 mA.

| Phase | Model | Basis |
| --- | --- | --- |
| Boot | 0.35 s at 240 MHz, one core busy | *assumption*: ROM, bootloader with image check, test of the 8 MB PSRAM (`CONFIG_SPIRAM_MEMTEST`, on by IDF default), app init. No Espressif wake latency found |
| Sensor start | 20 ms | IIS3DWB turn-on 10 ms typ. ([DS12569 p. 6](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=6)) plus configuration (*assumption*). The sensor stays supplied in power-down, so the 10 ms boot ([AN5444 p. 20](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=20)) does not recur |
| Record | `measure_s` with the CPU mostly idle, plus IIS3DWB 1.1 mA | idle and busy currents from the ESP32-S3 datasheet table 5-9; busy share 3 % at 240 MHz from the measured SPI share of core 1 |
| Compute | `measure_s × 0.157 s × 2.0`, at 240 MHz one core busy | 156.7 ms per signal second measured ([resources, section 2](ressourcen-und-optimierung.md#2-cpu-time-on-core-1)). The factor 2.0 for envelope and order analysis is an *assumption* until package 1 gives an ESP estimate |
| Save | 50 ms | *assumption*: RTC/NVS state, sleep entry |
| Wi-Fi | 3 s connect, 0.2 s send at the board's 100 mA | Seeed "Wi-Fi active"; 3 s is the plan's *estimate* |
| LoRa | time on air by the Semtech formula, 125 mA at +22 dBm, two RX windows of 50 ms, 2 s wait for RX2 | Wio-SX1262 module datasheet; RX timing is an *assumption* |
| Sleep | rest of the interval: XIAO 14 µA, IIS3DWB 5 µA, Wio-SX1262 1.6 µA, carrier 5 µA, battery hardware 5 µA | Seeed, ST and Seeed module figures; carrier and battery hardware are *assumptions* |

**Measurement duration** is a parameter (`measure_s`) because the sister packages have not settled it. On 2026-12-18 the order analysis trials of package 1 (`tools/research/order_analysis/trials.csv` on branch `research/order-analysis`, work in progress) found weak (0.02 g) outer-ring faults in at most 5 of 20 trials with 1–2 s windows, and outer- and inner-ring faults in 20 of 20 with 5 s. Package 2 (`research/impact-threshold`) works on 1 s window statistics and sets no duration. The model uses the plan's **10 s**. Runtime with 7 Ah and Wi-Fi at 10 min falls from 258 days at 2 s to 185 at 5 s, 126 at 10 s and 55 at 30 s; the full grid is in `scenarios.csv`.

## 3. Runtime per battery, interval and radio

Runtime in days for 2.6, 3.5 and 7 Ah Li-ion, with 85 % usable capacity and a self-discharge of 2 % of the remaining charge per month (both *assumptions*, [battery](interval-energy-sources.md#battery)). The last table shows how much the self-discharge assumption moves the result; "linear" takes 2 % of the nominal capacity for the whole life, the conservative bound. "Cycle charge" excludes sleep. The tuned firmware applies the work packages WP2 and WP4–WP7 of [section 7](#7-firmware-work-packages).

### Baseline: direct port of today's firmware

| Radio | Interval | Cycle charge (mAh) | Mean (mA) | 2.6 Ah (days) | 3.5 Ah (days) | 7 Ah (days) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Wi-Fi, 3 s connect | 10 min | 0.310 | 1.892 | 48 | 64 | 126 |
| Wi-Fi, 3 s connect | 30 min | 0.310 | 0.653 | 135 | 179 | 339 |
| Wi-Fi, 3 s connect | 60 min | 0.310 | 0.343 | 247 | 324 | 592 |
| Wi-Fi, 32 s CAN Edge wait | 10 min | 1.223 | 7.367 | 12 | 17 | 33 |
| Wi-Fi, 32 s CAN Edge wait | 30 min | 1.223 | 2.478 | 37 | 49 | 97 |
| Wi-Fi, 32 s CAN Edge wait | 60 min | 1.223 | 1.256 | 72 | 96 | 186 |
| LoRa SF7, +22 dBm | 10 min | 0.247 | 1.515 | 60 | 80 | 155 |
| LoRa SF7, +22 dBm | 30 min | 0.247 | 0.527 | 165 | 219 | 410 |
| LoRa SF7, +22 dBm | 60 min | 0.247 | 0.280 | 298 | 388 | 698 |
| LoRa SF12, +22 dBm | 10 min | 0.348 | 2.119 | 43 | 57 | 113 |
| LoRa SF12, +22 dBm | 30 min | 0.348 | 0.729 | 121 | 161 | 307 |
| LoRa SF12, +22 dBm | 60 min | 0.348 | 0.381 | 224 | 295 | 542 |

### Tuned firmware: record at 80 MHz with light sleep, fast boot, ESP asleep on air, compute 30 % faster, CAN Edge wait in power save

| Radio | Interval | Cycle charge (mAh) | Mean (mA) | 2.6 Ah (days) | 3.5 Ah (days) | 7 Ah (days) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Wi-Fi, 3 s connect | 10 min | 0.170 | 1.051 | 85 | 114 | 219 |
| Wi-Fi, 3 s connect | 30 min | 0.170 | 0.373 | 229 | 301 | 552 |
| Wi-Fi, 3 s connect | 60 min | 0.170 | 0.203 | 397 | 514 | 897 |
| Wi-Fi, 32 s CAN Edge wait | 10 min | 0.191 | 1.179 | 76 | 102 | 197 |
| Wi-Fi, 32 s CAN Edge wait | 30 min | 0.191 | 0.415 | 207 | 273 | 504 |
| Wi-Fi, 32 s CAN Edge wait | 60 min | 0.191 | 0.224 | 364 | 472 | 831 |
| LoRa SF7, +22 dBm | 10 min | 0.083 | 0.533 | 164 | 217 | 406 |
| LoRa SF7, +22 dBm | 30 min | 0.083 | 0.200 | 403 | 521 | 908 |
| LoRa SF7, +22 dBm | 60 min | 0.083 | 0.116 | 637 | 807 | 1332 |
| LoRa SF12, +22 dBm | 10 min | 0.160 | 0.995 | 90 | 120 | 231 |
| LoRa SF12, +22 dBm | 30 min | 0.160 | 0.354 | 240 | 315 | 576 |
| LoRa SF12, +22 dBm | 60 min | 0.160 | 0.194 | 414 | 535 | 929 |

### Self-discharge assumption, 7 Ah, runtime in days

| Case | Interval | None | 1 %/month | 2 %/month | 3 %/month | 2 %/month linear |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Baseline, Wi-Fi 3 s | 10 min | 131 | 128 | 126 | 123 | 119 |
| Baseline, Wi-Fi 3 s | 60 min | 723 | 649 | 592 | 546 | 464 |
| Tuned, LoRa SF7 | 10 min | 466 | 433 | 406 | 383 | 342 |
| Tuned, LoRa SF7 | 60 min | 2129 | 1614 | 1332 | 1148 | 805 |

How to read the tables:

- **LoRa SF7 is ahead of Wi-Fi in both states, by much more after tuning.** In the baseline it needs 20 % less charge per cycle (0.247 against 0.310 mAh), because the ESP stays awake through recording and computing, which dwarfs the radio. Once the ESP sleeps while recording and while the radio is on air, LoRa SF7 needs half the charge of Wi-Fi with a 3 s connection (0.083 against 0.170 mAh).
- **SF12 costs twice the cycle charge of SF7** with the tuned firmware: 2.3 s instead of 0.1 s on air at 125 mA. In the baseline SF12 is worse than Wi-Fi (0.348 against 0.310 mAh).
- **Transmit power.** The LoRa cases use the module's +22 dBm. In the EU868 band most sub-bands allow only +14 dBm ERP (25 mW) with a duty-cycle limit of 1 % or less (*to be confirmed* against ETSI EN 300 220 and the LoRaWAN regional parameters). The plan's "LoRa without a duty-cycle limit" still needs its basis ([plan, section 11](intervallbetrieb-und-betriebsarten.md#11-open-points)). At +14 dBm with the optimal PA setting the cycle charge drops slightly (lever table); a duty-cycle limit would restrict clips more than status messages.
- **Cold.** With 60 % usable capacity (a rough −10 °C case) the 7 Ah runtimes drop by about 29 %: 90 instead of 126 days for the baseline at 10 min, 1,045 instead of 1,332 days for tuned LoRa at 1 h. The 35E cell keeps only 40 % at −10 °C and 1 C; the node draws far less on average but up to 340 mA in Wi-Fi peaks, so test the chosen cell cold.
- **Self-discharge sets a ceiling.** Without it, tuned LoRa at 1 h would last 2,129 days on 7 Ah instead of 1,332 (805 with the linear bound). Doubling the cell from 3.5 to 7 Ah adds only 65 % runtime at 1 h. A primary lithium cell would avoid this but cannot be solar-charged.
- **Clips.** One reduced 8 KB clip costs 0.087 mAh over Wi-Fi and 0.46–0.63 mAh over LoRa SF7 (ESP asleep or awake on air); one clip a day costs about 3 % of the tuned LoRa runtime at 10 min. A full 1.6 MB raw clip costs 0.39 mAh over Wi-Fi and 91–123 mAh over LoRa SF7, as much as half a year of daily reduced clips: fetch raw clips over Wi-Fi or USB only, as the plan says.
- **Speed sensor.** A 10–30 V speed sensor drawing 0.25 W while measuring (`encoder_w=0.25`, *assumption*) would cut tuned LoRa at 10 min from 406 to 128 days. Its supply must be off between measurements, and its choice matters as much as the firmware.

## 4. Levers ranked by effect

Each lever compares two variants of the baseline firmware at 7 Ah, everything else unchanged. The rows are sorted by "Saves", the difference in charge drawn from the battery per year, including self-discharge averaged over the runtime. "Kind" tells what the lever is compared with: **loss avoided** means the baseline already has the better choice and the row shows what the worse one would cost (the 32 s wait, a 30 s measurement, light sleep between cycles, the LED, slower compute clocks); **gain vs baseline** is an improvement over the baseline; **gain vs variant** compares two variants that differ from the baseline in the same way, such as two LoRa settings or a 32 s wait with and without power save.

### Levers at 10 min, baseline firmware, 7 Ah

| Lever | Kind | Saves (mAh/year) | Runtime change |
| --- | --- | ---: | ---: |
| No 32 s wait for CAN Edge to connect | loss avoided | 48,007 | +278 % |
| 32 s CAN Edge wait in Wi-Fi auto light sleep | gain vs variant | 46,887 | +255 % |
| Measurement 10 s instead of 30 s | loss avoided | 22,136 | +128 % |
| Deep instead of light sleep between cycles | loss avoided | 17,385 | +101 % |
| User LED off in sleep (GPIO21 not driven low) | loss avoided | 7,321 | +42 % |
| Light sleep between FIFO reads while recording | gain vs baseline | 5,917 | +52 % |
| Measurement 5 s instead of 10 s | gain vs baseline | 5,537 | +47 % |
| LoRa SF7 instead of SF12 | gain vs variant | 5,304 | +38 % |
| Wi-Fi batched: send every 6th cycle | gain vs baseline | 4,003 | +30 % |
| LoRa SF7 instead of Wi-Fi | gain vs baseline | 3,308 | +24 % |
| Wi-Fi fast connect 1 s (static IP, stored channel) | gain vs baseline | 3,002 | +21 % |
| Compute at 240 MHz instead of 80 MHz | loss avoided | 1,965 | +11 % |
| Record at 80 MHz instead of 240 MHz | gain vs baseline | 1,664 | +11 % |
| ESP light sleep during LoRa airtime and RX wait | gain vs variant | 1,243 | +10 % |
| Compute 30 % faster (real FFT, radix-4, IRAM) | gain vs baseline | 742 | +4 % |
| Compute at 240 MHz instead of 160 MHz | loss avoided | 433 | +3 % |
| Self-discharge 1 %/month instead of 2 %/month | gain vs baseline | 350 | +2 % |
| No daily 8 KB clip over LoRa SF7 | gain vs variant | 229 | +2 % |
| Boot 0.15 s instead of 0.35 s (no PSRAM test) | gain vs baseline | 205 | +1 % |
| LoRa +14 dBm instead of +22 dBm (SF7) | gain vs variant | 110 | +1 % |
| IIS3DWB supply switched off in sleep | gain vs baseline | 51 | +0 % |

### Levers at 60 min, baseline firmware, 7 Ah

| Lever | Kind | Saves (mAh/year) | Runtime change |
| --- | --- | ---: | ---: |
| Deep instead of light sleep between cycles | loss avoided | 17,835 | +485 % |
| No 32 s wait for CAN Edge to connect | loss avoided | 8,032 | +219 % |
| 32 s CAN Edge wait in Wi-Fi auto light sleep | gain vs variant | 7,843 | +203 % |
| User LED off in sleep (GPIO21 not driven low) | loss avoided | 7,525 | +205 % |
| Measurement 10 s instead of 30 s | loss avoided | 3,712 | +101 % |
| Light sleep between FIFO reads while recording | gain vs baseline | 1,003 | +38 % |
| Measurement 5 s instead of 10 s | gain vs baseline | 938 | +34 % |
| LoRa SF7 instead of SF12 | gain vs variant | 895 | +29 % |
| Wi-Fi batched: send every 6th cycle | gain vs baseline | 677 | +23 % |
| LoRa SF7 instead of Wi-Fi | gain vs baseline | 559 | +18 % |
| Wi-Fi fast connect 1 s (static IP, stored channel) | gain vs baseline | 507 | +16 % |
| Compute at 240 MHz instead of 80 MHz | loss avoided | 331 | +9 % |
| Self-discharge 1 %/month instead of 2 %/month | gain vs baseline | 324 | +10 % |
| Record at 80 MHz instead of 240 MHz | gain vs baseline | 281 | +8 % |
| No daily 8 KB clip over LoRa SF7 | gain vs variant | 233 | +7 % |
| ESP light sleep during LoRa airtime and RX wait | gain vs variant | 211 | +7 % |
| Compute 30 % faster (real FFT, radix-4, IRAM) | gain vs baseline | 125 | +4 % |
| Compute at 240 MHz instead of 160 MHz | loss avoided | 73 | +2 % |
| IIS3DWB supply switched off in sleep | gain vs baseline | 53 | +1 % |
| Boot 0.15 s instead of 0.35 s (no PSRAM test) | gain vs baseline | 35 | +1 % |
| LoRa +14 dBm instead of +22 dBm (SF7) | gain vs variant | 19 | +1 % |

**Ranking for decisions,** in the order of the charge saved per year at 10 min (at 1 h, deep sleep and the LED move ahead of the measurement duration):

1. **Never wait for CAN Edge with the radio fully on** (loss avoided). Either the node connects out by itself in about 3 s, or it waits in Wi-Fi power save with automatic light sleep (2.45 mA at DTIM 1 instead of 100 mA, [ESP-IDF measurements](interval-energy-sources.md#esp-idf-measurements)). The firmware sets `WIFI_PS_NONE` today because of stalls ([power page](energiesparmodus-und-sleep.md#1-where-the-current-goes)); a short wait in power save needs its own test.
2. **Keep the measurement short** (loss avoided against 30 s, gain for 5 s). Every second of recording and computing costs about 21 µAh in the baseline. Choose the duration from packages 1 and 2, not longer.
3. **Deep sleep between cycles**, as planned (loss avoided). The model uses Seeed's 2 mA light-sleep figure for the whole board, whose cause is not stated. At chip level light sleep needs 240 µA plus 140 µA for the octal PSRAM ([source values](interval-energy-sources.md#esp32-s3-chip)), about 0.47 mA at the battery. Light sleep between cycles would therefore cost 0.4–2 mA, or 18–50 % of the baseline runtime at 10 min and 51–83 % at 1 h. Measure the floor before deciding; keep raw clips in flash, not PSRAM, either way.
4. **Check the sleep floor for stray loads** (loss avoided): user LED (0.9 mA if GPIO21 is driven low), speed sensor supply, load front end, pull-ups against unpowered parts.
5. **Sleep while recording** (gain). Light sleep between FIFO reads (assumed 15 % awake) brings recording from 54 to 13 mA at 240 MHz, or 10 mA together with 80 MHz. Recording at 80 MHz without sleep gets only to 42 mA.
6. **Radio settings** (gain): LoRa SF7 instead of SF12, batched Wi-Fi contacts if the latency is acceptable, LoRa instead of Wi-Fi, fast Wi-Fi reconnect with a stored channel and a static IP.
7. **Compute at 240 MHz, then sleep** (loss avoided). 80 MHz costs 60 % more charge per computation because the time grows 2.4-fold while the current falls by only a third. The scaling assumes 70 % of compute time scales with the clock (*assumption*: PSRAM runs at its own 80 MHz).
8. **Compute optimisations** (below), battery self-discharge and boot trimming: a few percent each with the baseline. Compute optimisations gain more once the rest is tuned, self-discharge matters more at 1 h.

### Compute levers

Starting point: 156.7 ms per signal second at 240 MHz, split into resampler 39.1, statistics 10.5, spectrum 58.3, monitor 25.2 and per-block overhead 23.6 ms ([resources, section 2](ressourcen-und-optimierung.md#2-cpu-time-on-core-1)). The firmware computes each Welch segment with a 4096-point complex `dsps_fft2r_fc32` on real data ([spectrum.cpp](../../main/spectrum.cpp)).

| Lever | Estimated effect on compute time | Basis | Recommendation |
| --- | --- | --- | --- |
| Real FFT: 4096 real points through a 2048-point complex FFT | FFT part from about 28.7 to 13–15 ms per signal second, **about 9 %** of compute. Also frees 24 KiB internal RAM | ESP-DSP cycles scaled by N log N (`budget.fft_ms`); 14.6 segments per signal second. PC: real-FFT Welch 51–59 % faster ([bench](../../tools/research/interval_energy/bench.md)) | first |
| Radix-4 FFT (`dsps_fft4r_fc32`) | about 4 ms more per signal second (0.66× the radix-2 cycles at 1024 points) | ESP-DSP benchmark. Support for 2048 points and a real-input helper is **not verified** | with the real FFT, if supported |
| Hot loops and their buffers in internal RAM | 5–10 % of compute (*assumption*) | moving code from flash to PSRAM cut core 1 by 16 %; internal RAM avoids cache misses entirely. 166 KiB internal RAM free | after measuring with `stats` |
| Q15 resampler (`dsps_dotprod_s16`) | up to 11 ms per signal second (**about 7 %**) | 307 instead of 432 cycles per 256-tap dot product. PC: 0.44 counts RMS error, accumulator bound 2.25 × 10⁹ exceeds 32 bits | no: small gain, overflow and accuracy risk |
| Q15 FFT (`dsps_fft2r_sc16`) | up to 24 ms per signal second (**about 15 %**) | 6.3× fewer cycles at 1024 points | no for Welch amplitudes: each stage scales by ½ and buries weak tones. Possibly for the envelope after a study |
| Run at 240 MHz | 61 instead of 99 µAh per cycle against 80 MHz | datasheet table 5-9 currents | yes |

The model combines the first three into a 1.3× speedup (*assumption*). Effect with the baseline: 742 mAh per year at 10 min (+4 % runtime). With tuned LoRa at 10 min, computing is 56 % of the cycle charge (sleep excluded); 1.3× then gives +14 % and 2× +36 % runtime against no optimisation (356 days). The compute factor for the new methods matters more: 1.0 instead of 2.0 gives 530 instead of 406 days, 3.0 gives 330 days.

The [PC benchmark](../../tools/research/interval_energy/bench.md) was repeated on 2026-12-18 with the same host and libraries: float FIR 1.23 ms, Q15 FIR 4.18 ms, complex-FFT Welch 1.25 ms and real-FFT Welch 0.51 ms median per signal second. It checks correctness and relative costs on the PC only; the S3 numbers above come from ESP-DSP cycle counts.

## 5. Assumptions that move the result most

| Assumption | Value | Effect if wrong | Settled by |
| --- | --- | --- | --- |
| Wi-Fi connect time | 3 s | 1 s adds 21 %, a 32 s wait at full power costs 74 % of the runtime at 10 min | protocol step 6 |
| Awake share while recording with light sleep | 15 % | 30 % costs 16 % runtime (tuned LoRa, 10 min) | protocol step 4 |
| Compute factor for envelope and order analysis | 2.0 | 1.0 → +31 %, 3.0 → −19 % runtime (tuned LoRa, 10 min) | package 1 ESP estimate, `stats` on the board |
| Self-discharge | 2 %/month of the remaining charge | 1 %/month → +21 %, 2 % of nominal (linear) → −40 % runtime at 1 h (tuned LoRa) | cell datasheet or storage test |
| Usable capacity | 85 % | 60 % (cold) → −29 % runtime | cold test with the chosen cell |
| Light-sleep floor | 2 mA (Seeed board) | 0.47 mA (chip and PSRAM figures) halves the penalty of light sleep between cycles | protocol step 1, light-sleep variant |
| Memory and board current while awake | 5 mA | ±5 mA → ±7–10 % of the awake phases | protocol steps 2–5 |
| Boot time | 0.35 s | ±0.2 s → ±1 % runtime | protocol step 2 |
| Sleep floor beyond the XIAO | 19 µA | the user LED left on (0.86 mA) cuts the baseline Wi-Fi runtime at 1 h from 592 to 194 days | protocol step 1 |

## 6. Measurement protocol

**Goal:** replace the assumptions of section 5 with measured phase durations and charges, then update the constants in `budget.py` with their source.

**Equipment:** a current analyser that sources the battery voltage (3.0–4.2 V) and measures from below 1 µA to at least 500 mA without auto-range dropouts, at **100 kS/s or more**, with a digital input for phase markers. Wi-Fi TX bursts are shorter than a millisecond, the FIFO reads come every few milliseconds, and the sleep floor needs averaging over minutes.

**Setup:**

- Feed the XIAO at its battery pads. **Disconnect USB**: VBUS powers the board through its own path and hides the battery current. Without USB the shell is gone, so the measurement build runs its cycles autonomously from settings saved beforehand over USB (or compiled in), and reports over UART0 only if needed; disconnect the UART adapter during floor measurements.
- Fit the Wio-SX1262 with its antenna or a 50 Ω load (never transmit without one), and the sensor board as in the target build. Note the XIAO board revision from the silkscreen.
- Phase markers: the measurement build toggles **D0 (GPIO1)** at each phase boundary. D0 is free on the bench until the speed input uses it. Do not use D6/GPIO43: the ROM prints on UART0 TX at every wake (`CONFIG_BOOT_ROM_LOG_ALWAYS_ON`) and the carrier routes D6/D7 to the UART0 debug header; not GPIO3 (strapping pin) and not GPIO21 (user LED, about 0.9 mA). The marker is driven from early app init, so the ROM and bootloader phase before it is identified from the current trace itself (from the rise out of deep sleep to the first marker edge). Record the marker's logic level (3.3 V push-pull) and the analyser input's load, and keep the pin low in deep sleep.
- Wi-Fi: fixed access point, fixed distance, record RSSI and channel. LoRa: record SF, bandwidth, output power and PA setting.
- Main runs at 3.7 V and 25 °C; spot checks at 4.2 V and 3.4 V (converter at 100 % duty).
- For each run record the commit, `sdkconfig` differences, supply voltage, temperature, number of cycles, and per phase the duration, mean current, charge in µAh and peak current. Keep the analyser's CSV export.

**Steps:**

| Step | What | Variants | Pass |
| --- | --- | --- | --- |
| 1 | Deep-sleep floor, average over ≥ 60 s at ≥ 1 kS/s | with and without Wio-SX1262 and sensor board; GPIO21 state | ≤ 40 µA for the whole node |
| 2 | Wake to first SPI access | `CONFIG_SPIRAM_MEMTEST` on/off, `CONFIG_BOOTLOADER_SKIP_VALIDATE_IN_DEEP_SLEEP`, log levels | duration and charge per variant |
| 3 | Sensor start to first valid sample | sensor kept in power-down / supply switched | first valid sample against a continuously powered reference |
| 4 | Recording 10 s | 240 MHz without PM; 80 MHz with DFS; light sleep between FIFO reads | no FIFO overrun, SPI or tag error (`capture_xyz.py verify` on a recorded clip); mean current |
| 5 | Computing one cycle | 80, 160, 240 MHz; before and after the compute levers | duration from the markers matches `stats` |
| 6 | Wi-Fi contact, 20 cycles | stored channel and BSSID, static IP; waiting for CAN Edge with `WIFI_PS_NONE` and with power save | connect time distribution, charge per contact, no stalls |
| 7 | LoRa status message | SF7 and SF12; +14 dBm optimal PA and +22 dBm; ESP awake and in light sleep on air | charge per message, airtime against the formula |
| 8 | Whole cycles, 1 h | tuned firmware, 10 min interval | measured mean within ±20 % of `budget.py` |
| 9 | Cold run | chosen cell, not the analyser, at the lowest site temperature | no brownout at Wi-Fi peaks; capacity to cut-off |

Run steps 1–2 as soon as WP2 exists; they need no radio code.

## 7. Firmware work packages

The order follows the [plan, section 10](intervallbetrieb-und-betriebsarten.md#10-order): cycle result, processing core, autonomous measurement and interval mode with `sleep none` come first and are not repeated here. Estimates are working days including tests, without the board time of the protocol.

| WP | Content | Effect | Estimate | Depends on |
| --- | --- | --- | --- | --- |
| WP1 | **Energy instrumentation.** Phase markers on D0 (GPIO1) in a measurement build, set from early app init; phase times and battery voltage in the cycle result; "energy per cycle" field for the remaining-time forecast ([plan, section 7](intervallbetrieb-und-betriebsarten.md#7-energy-low-battery-and-remaining-time)) | makes every later step measurable | 1–2 | cycle result |
| WP2 | **Deep-sleep cycle.** Timer wake, state in RTC memory, sensor in power-down, GPIO isolation with GPIO21 and the speed-sensor enable defined, boot trimming (PSRAM test off, skip validation on deep-sleep wake, quiet bootloader), discard the first 10 ms of samples | sleep floor and boot; protects against the 2 mA and 0.9 mA traps | 3–4 | interval mode with `sleep none` |
| WP3 | **Measurement on step 1–2 of the protocol** and update of `budget.py` | replaces the largest assumptions | 1 + bench time | WP1, WP2 |
| WP4 | **Low-power recording.** `CONFIG_PM_ENABLE` with 80 MHz, FIFO watermark wake and light sleep between reads. The PSRAM keeps its supply in light sleep; `CONFIG_ESP_SLEEP_PSRAM_LEAKAGE_WORKAROUND` (IDF default on) only pulls its CS pin up to avoid leakage and corruption. Check that the recording in PSRAM survives the sleeps. Timed wake first; INT1 only after the [SPI fault history](energiesparmodus-und-sleep.md#5-how-deep-sleep-could-work) is retested | 80 MHz with light sleep: recording 54 → about 10 mA, +59 % runtime at 10 min (light sleep alone at 240 MHz: 13 mA, +52 %) | 4–6, risky | WP3 |
| WP5 | **Wi-Fi contact.** Fast reconnect (stored channel and BSSID, static IP), hard timeout, power save while waiting for CAN Edge, optional batching of results | removes the largest risk; up to +21 % with a 1 s connect | 3–5 | WP3, CAN Edge behaviour |
| WP6 | **Compute.** Run at 240 MHz and sleep afterwards; real FFT for Welch; radix-4 if supported; hot loops in internal RAM. Check with `window_stats.py check` and `stats` | +4 % now, +14–36 % once WP4 and LoRa are in | 3–5 | processing core on the PC |
| WP7 | **LoRa path.** SX1262 on the shared SPI bus, PA configuration (+14 dBm optimal or +22 dBm by link budget), SF choice, ESP light sleep until DIO1, fragments for reduced clips | LoRa SF7 instead of Wi-Fi: +24 % now, the best tuned case | 5–8 | receiving side decided ([plan, section 11](intervallbetrieb-und-betriebsarten.md#11-open-points)) |
| WP8 | **Battery hardware and low-battery behaviour.** Fuel gauge, thresholds, self-discharge in the forecast | correct remaining time | with the battery carrier | battery variant |
| WP9 | **Full measurement** (protocol steps 4–9) and final budget | acceptance | 2 + bench time | WP4–WP7 |

## 8. Open points

- The ESP estimate of package 1 for envelope and order analysis replaces the compute factor 2.0, and its required duration replaces the 10 s default.
- The behaviour of CAN Edge decides between connecting out and waiting in power save ([power page, section 6](energiesparmodus-und-sleep.md#6-effect-on-can-edge)).
- Battery chemistry, cell and self-discharge; converter, fuel gauge and speed-sensor supply of the battery carrier are not selected.
- Verify the XIAO board revision, the Wio-SX1262 supply path in the kit, and the SX1262 values against datasheet rev. 2.1.
- The older [power page](energiesparmodus-und-sleep.md#1-where-the-current-goes) cites unverified board figures (61.5 and 92.8 mA). Align it with this page once the protocol has run.
