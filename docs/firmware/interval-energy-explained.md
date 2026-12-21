# Interval energy, explained

[Energy and compute budget](interval-energy-budget.md) · [Source values](interval-energy-sources.md) · [Interval mode and operating modes](intervallbetrieb-und-betriebsarten.md) · [Model](../../tools/research/interval_energy/budget.py) · [Figure generator](../../tools/research/interval_energy/figures.py) · [Battery runtime calculator](../../tools/energy-calculator.html)

> **Status, 2026-12-18, updated 2026-12-20: estimate, nothing measured.** The update uses the order analysis study's 10.65 s measurement and 0.91 s of computing per axis. This page explains the [energy and compute budget](interval-energy-budget.md) with figures. Every number comes from the model `budget.py` and its datasheet inputs. No current of the node has been measured yet. The [measurement protocol](interval-energy-budget.md#6-measurement-protocol) will replace the assumptions.

**In short:**

- One measurement cycle of today's firmware, ported unchanged to interval mode with Wi-Fi, costs about **0.31 mAh**. Half of it goes into *recording*, because the processor stays fully awake for the 10.65 s it waits for sensor data.
- With 7 Ah that gives about **4 months at a 10 min interval and 15–19 months at 1 h**. Tuned firmware with LoRa SF7 reaches **12–14 months at 10 min and 2.3–3.8 years at 1 h**.
- The biggest risks are **waiting with the radio on** (a 32 s wait for CAN Edge makes the cycle four times as expensive) and **stray currents in sleep** (a user LED left on costs 30–82 % of the runtime).
- The most uncertain inputs are the **number of axes for bearing diagnosis** (one, the model's case, or three), the **battery's self-discharge** and **how much of the cell is usable**. One day with a current analyser settles most of them.

## 1. What a cycle is

In interval mode the node sleeps most of the time. Every 10 min to 1 h it wakes up, measures for a few seconds, computes the result, sends it and goes back to deep sleep ([plan, section 3](intervallbetrieb-und-betriebsarten.md#3-the-measurement-cycle)). The model splits this into phases. Each phase has a duration and a current drawn from the battery:

| Phase | What happens | Duration in the model | Battery current |
| --- | --- | ---: | ---: |
| Boot | the chip wakes from deep sleep, checks the firmware and tests the 8 MB PSRAM | 0.35 s | 70 mA |
| Sensor start and record | the IIS3DWB is switched on and its data are read for 10.65 s | 10.67 s | 54 mA |
| Compute | filters, spectrum, monitor and the bearing diagnosis on one axis | 2.6 s | 70 mA |
| Save | state for the next cycle, entry into deep sleep | 0.05 s | 70 mA |
| Radio | Wi-Fi: 3 s connect and 0.2 s send at 103 mA; LoRa SF7: 0.1 s on air at 165 mA (the ESP32-S3 waits awake) plus 2.1 s of receive windows and waiting at 41–48 mA | 2.2–3.2 s | 41–165 mA |
| Sleep | the rest of the interval | 583 s at 10 min | 0.033 mA |

"Battery current" is the current at the cell (3.7 V). A load on the 3.3 V rail costs a little more at the cell because the converter loses about 10 % ([why](interval-energy-sources.md#where-the-current-is-measured)).

Charge is current × time. One milliampere-hour (mAh) is 1 mA for one hour. A 7 Ah battery holds 7,000 mAh, of which the model counts 85 % as usable.

## 2. Where the charge of one cycle goes

![Stacked bars of the charge per cycle. Baseline firmware: Wi-Fi 0.309 mAh, Wi-Fi with a 32 s CAN Edge wait 1.222 mAh, LoRa SF7 0.246 mAh, LoRa SF12 0.347 mAh. Tuned firmware: Wi-Fi 0.163, Wi-Fi with the wait in power save 0.185, LoRa SF7 0.077, LoRa SF12 0.154 mAh.](figures/interval-energy/charge-per-cycle.svg)

*Figure 1. Charge per cycle by phase group, 10.65 s measurement, order analysis on one axis, sleep excluded. "Baseline" is today's firmware ported unchanged; "tuned" records at 80 MHz with light sleep between FIFO reads, boots in 0.15 s, lets the ESP32-S3 sleep while the LoRa radio is on air, computes 30 % faster and waits for CAN Edge in Wi-Fi power save ([budget, section 3](interval-energy-budget.md#3-runtime-per-battery-interval-and-radio)).*

How to read it:

- **Baseline, Wi-Fi (0.309 mAh):** recording 0.159 mAh (52 %), radio 0.091 mAh (30 %), computing 0.050 mAh (16 %), boot and save 0.008 mAh (3 %). The processor does almost nothing while recording, but it stays awake at full clock and that costs the most.
- **The 32 s wait** for CAN Edge to open the connection, with the radio fully on, adds 0.91 mAh. That is three times everything else together. Waiting in Wi-Fi power save brings it down to 0.02 mAh (tuned bar).
- **Tuned firmware** cuts recording from 0.159 to 0.029 mAh. Computing then becomes the largest item: 50 % of the tuned LoRa SF7 cycle (0.039 of 0.077 mAh).
- **LoRa SF7 against SF12:** SF12 sends the same 50 bytes in 2.3 s instead of 0.1 s, so its radio share is 20 times larger. It only pays off when SF7 cannot reach the gateway.
- **Sleep** is not in the bars. At 10 min it adds 0.005 mAh per cycle, less than 2 %. At 1 h it is six times that, still small against the battery's own self-discharge (section 4).

## 3. Battery life against the measurement interval

![Runtime on 7 Ah from 5 to 120 min. At 10, 30 and 60 min: tuned LoRa SF7 434, 955 and 1384 days; tuned Wi-Fi 227, 569 and 919; baseline LoRa SF7 156, 411 and 700; baseline Wi-Fi 126, 340 and 593; baseline Wi-Fi with a 32 s wait 33, 97 and 186 days.](figures/interval-energy/runtime-vs-interval.svg)

*Figure 2. Runtime on 7 Ah against the interval. Lines use a self-discharge of 2 % per month of the remaining charge. The shaded band shows how far tuned LoRa SF7 drops with the conservative bound, 2 % of the nominal capacity per month for the whole life.*

| Case, 7 Ah, 10.65 s measurement | 10 min | 30 min | 1 h |
| --- | ---: | ---: | ---: |
| Baseline, Wi-Fi 3 s connect | 126 d | 340 d | 593 d |
| Baseline, Wi-Fi with a 32 s wait at full power | 33 d | 97 d | 186 d |
| Baseline, LoRa SF7 | 156 d | 411 d | 700 d |
| Tuned, Wi-Fi 3 s connect | 227 d | 569 d | 919 d |
| Tuned, LoRa SF7 | 434 d | 955 d | 1,384 d |
| Tuned, LoRa SF7, conservative self-discharge | 362 d | – | 822 d |

The values for 2.6 Ah and 3.5 Ah and for SF12 are in the [budget tables](interval-energy-budget.md#3-runtime-per-battery-interval-and-radio) and in [`scenarios.csv`](../../tools/research/interval_energy/scenarios.csv). To try other inputs, open the [battery runtime calculator](../../tools/energy-calculator.html): it computes the same model in the browser, shows where the charge of a cycle goes and draws this curve for any setting, next to the cold case.

What the curves show:

- **Longer intervals help less and less.** From 10 to 30 min the tuned LoRa node gains 120 %, from 30 to 60 min only 45 %. At long intervals the node's own draw becomes small against the self-discharge of the cell, which runs regardless of the interval.
- **The band widens with the interval.** At 1 h the self-discharge assumption alone moves tuned LoRa between 822 and 1,384 days. Doubling the cell from 3.5 to 7 Ah adds only 64 % runtime at 1 h ([budget, section 3](interval-energy-budget.md#3-runtime-per-battery-interval-and-radio)).
- **The wait for CAN Edge dominates** every other choice in the baseline: at 1 h the node with the wait lasts about as long as the node without it at 15 min (186 against 184 days).
- **Cold.** With 60 % usable capacity (a rough −10 °C case) the runtimes fall by 21–29 % (figure 3). Without self-discharge every case would lose 29.4 % (60/85). Self-discharge in proportion to the remaining charge takes less from a smaller charge, so the long runtimes, where it dominates, lose least.

### Measurement duration

The model uses 10.65 s (106,496 samples), which the [order analysis study](order-analysis-design.md#4-required-measurement-time-per-cycle) recommends. It found 5 s to be the lower limit.

![Runtime on 7 Ah against the measurement duration. Tuned LoRa SF7 at 1 h: 1773 days at 5 s and 1384 at 10.65 s; at 10 min: 704 and 434 days. Baseline Wi-Fi at 1 h: 813 and 593 days; at 10 min: 191 and 126 days.](figures/interval-energy/runtime-vs-duration.svg)

*Figure 4. Runtime on 7 Ah against the measurement duration. Recording and computing both grow with the duration, so it matters about as much as the interval.*

Going down to 5 s would add about 28–62 %, at the price of missing weak rolling element faults ([section 6](#6-how-this-fits-the-other-work-of-2026-12-18)).

## 4. Which assumptions dominate

![Tornado charts for three cases. The largest effects: user LED left on −30, −58 and −82 %; self-discharge +2/−5, +7/−17 and +22/−41 %; order analysis on none or three axes instead of one +6/−10, +17/−22 and +9/−14 %; usable capacity +11/−29, +10/−27 and +8/−21 %; Wi-Fi connect time +21/−15 % for the Wi-Fi case.](figures/interval-energy/sensitivity.svg)

*Figure 3. Change in runtime on 7 Ah when one assumption takes the favourable or the unfavourable end of its range. The model's value is in brackets. Ranges come from the [budget, section 5](interval-energy-budget.md#5-assumptions-that-move-the-result-most) where it gives one; the other ends were chosen for this figure and are listed in `SENSITIVITY` in [`figures.py`](../../tools/research/interval_energy/figures.py).*

What decides the result depends on the case:

- **Baseline, Wi-Fi, 10 min:** the Wi-Fi connect time (1 s: +21 %, 5 s: −15 %) and the usable capacity (60 %: −29 %). Computing matters less because recording and radio are so large: order analysis on three axes costs 10 %.
- **Tuned, LoRa SF7, 10 min:** the **number of order analysis axes** (none: +17 %, three: −22 %), the usable capacity, and how long the chip stays awake while recording with light sleep (30 % instead of 15 %: −17 %).
- **Tuned, LoRa SF7, 1 h:** the **self-discharge** (1 %/month: +22 %, 2 % of nominal: −41 %) and the board's **deep-sleep current** (33.5 instead of 14 µA: −10 %). At 1 h the node is asleep 99.6 % of the time.
- **In every case, a stray load in sleep is the largest single risk.** The XIAO user LED lights when GPIO21 is driven low and then draws about 0.9 mA, more than the whole tuned node at 10 min (0.49 mA). Light sleep instead of deep sleep between cycles is a similar trap (2 mA on the Seeed board, [budget, section 4](interval-energy-budget.md#4-levers-ranked-by-effect)).
- Boot time, the LoRa receive windows and the board's light-sleep current change the runtime by a few percent only.

### Measured, verified or assumed

| Input | Value | Status | Source |
| --- | --- | --- | --- |
| CPU time per signal second | 156.7 ms at 240 MHz | **measured** on the board on 2026-12-04 | [resources, section 2](ressourcen-und-optimierung.md#2-cpu-time-on-core-1) |
| SPI share of core 1 while recording | 2.6–4.5 % (model 3 %) | **measured** on the board | same |
| ESP32-S3 currents per clock | 36–66 mA at 3.3 V | verified, datasheet table 5-9 | [sources](interval-energy-sources.md#esp32-s3-chip) |
| XIAO board: deep sleep, light sleep, Wi-Fi | 14 µA, 2 mA, 100 mA | verified, Seeed wiki; conditions partly unstated | [sources](interval-energy-sources.md#xiao-esp32s3-board) |
| Wi-Fi power save while connected | 2.45 mA at DTIM 1 | verified, ESP-IDF measurement | [sources](interval-energy-sources.md#esp-idf-measurements) |
| IIS3DWB on, power-down, turn-on | 1.1 mA, 5 µA, 10 ms | verified, ST datasheet | [sources](interval-energy-sources.md#iis3dwb) |
| LoRa TX and RX current, time on air | 125 mA, 7.6 mA, Semtech formula | verified, module and chip datasheets | [sources](interval-energy-sources.md#lora-wio-sx1262-and-sx1262) |
| Wi-Fi connect time, CAN Edge wait | 3 s, 32 s | *estimate* from the plan | [budget, section 2](interval-energy-budget.md#2-the-cycle) |
| Order analysis compute time | 0.91 s per axis and 10.65 s window, one axis (factor 1.55) | *estimate* of the order analysis study, scaled from measured firmware times | [order analysis, section 7](order-analysis-design.md#7-esp32-s3-estimate) |
| Awake share while recording with light sleep | 15 % | *assumption* | same |
| Memory and board current while awake | 5 mA | *assumption* | same |
| Boot time | 0.35 s (0.15 s tuned) | *assumption* | same |
| Converter efficiency | 90 % awake, 75 % asleep | *assumption*, rounded from the SGM6029 curve | [sources](interval-energy-sources.md#where-the-current-is-measured) |
| Self-discharge, usable capacity | 2 %/month, 85 % | *assumption*: no cell selected, no datasheet rate | [sources](interval-energy-sources.md#battery) |
| Carrier and battery hardware in sleep | 5 µA each | *assumption*: parts not selected | [sources](interval-energy-sources.md#carrier-and-battery-hardware) |

Nothing on the current side is measured. The only board measurements behind the model are CPU times. The datasheet values are typical values under the manufacturer's conditions, not the conditions on the node.

## 5. What a bench measurement would confirm

A current analyser that feeds the battery pads and logs from below 1 µA to 500 mA at 100 kS/s, with a marker pin (D0) toggled at each phase boundary, would settle the inputs above in this order ([full protocol](interval-energy-budget.md#6-measurement-protocol)):

| Priority | Measure | Settles | Possible as soon as |
| --- | --- | --- | --- |
| 1 | Deep-sleep floor over ≥ 60 s, with and without radio and sensor board, GPIO21 state (protocol step 1) | sleep floor, LED trap, the 14 µA board figure; target ≤ 40 µA for the node | deep-sleep firmware (WP2) |
| 2 | Wake to first SPI access with and without the PSRAM test (step 2) | boot time and charge | WP2 |
| 3 | Recording 10.65 s at 240 MHz, at 80 MHz, and with light sleep between FIFO reads (step 4) | recording current and awake share, the largest item of the baseline | WP4 |
| 4 | One cycle of computing at 80, 160 and 240 MHz, compared with the `stats` command (step 5) | the compute factor once the bearing diagnosis runs on the ESP | order analysis firmware package |
| 5 | 20 Wi-Fi contacts, with and without stored channel and static IP; waiting for CAN Edge with and without power save (step 6) | connect time, the 32 s risk | WP5 and the CAN Edge behaviour |
| 6 | LoRa status message at SF7 and SF12, +14 and +22 dBm (step 7) | charge per message, airtime | WP7 |
| 7 | Whole cycles for 1 h; then a cold run with the chosen cell (steps 8 and 9) | the model's total within ±20 %; usable capacity in the cold | WP4–WP7, cell chosen |

Steps 1 and 2 need no radio code and settle the largest single risk (stray currents in sleep). Self-discharge needs either a cell datasheet with a rate or a storage test of the chosen cell over several months.

## 6. How this fits the other work of 2026-12-18

- **Measurement duration.** The order analysis study recommends 10.65 s and finds 5 s to be the lower limit (weak rolling element faults found in only 15 and 11 of 20 trials at 5 s). The model uses 10.65 s since 2026-12-20; figure 4 shows what each choice costs.
- **Compute factor.** The order analysis study estimates about 0.91 s of ESP32-S3 time per axis and cycle at 1500 rpm and 10.65 s. Added to today's 156.7 ms per signal second over the same window (1.67 s), that is a factor of 1.55 for the one axis the study recommends and 2.64 for three axes, its option. The model uses 1.55 since 2026-12-20 (before: an assumed 2.0). At 10 min the tuned LoRa runtime is 434 days with one axis and 337 days with three. The 0.91 s contain 0.14 s of resampling that today's work already does; the model counts it twice to stay on the safe side (factor 1.46 and 2.39 without). The [interval mode plan](intervallbetrieb-und-betriebsarten.md#3-the-measurement-cycle) allows 2 s of computing per cycle; one axis needs 2.6 s in total, of which 1.7 s is today's work, and three axes need 4.4 s.
- **Radio choice.** The detection architecture review (`docs/research/detection-architecture-review.md`, committed on `main` after this branch was cut) moves the budget from gigabytes to mAh and airtime. This page supplies the mAh side.

## 7. Reproduce the figures

Run from the repository root. The figures need only the Python standard library; the model's tests are described in the [budget, section 1](interval-energy-budget.md#1-reproduce).

```powershell
python -B tools/research/interval_energy/figures.py            # writes docs/firmware/figures/interval-energy/*.svg
python -B tools/research/interval_energy/figures.py --print    # also prints the plotted numbers
```

The figures change when the constants of `budget.py` change. Regenerate them after each update from the measurement protocol.
