# Interval energy, explained

[Energy and compute budget](interval-energy-budget.md) · [Source values](interval-energy-sources.md) · [Interval mode and operating modes](intervallbetrieb-und-betriebsarten.md) · [Model](../../tools/research/interval_energy/budget.py) · [Figure generator](../../tools/research/interval_energy/figures.py) · [Battery runtime calculator](../../tools/energy-calculator.html)

> **Status, 2026-12-22: a plan and a calculation.** The firmware in `main` measures continuously and never sleeps; interval mode, deep sleep and the tuning steps named here are not implemented. **No current of the node has been measured.** Every number comes from the model `budget.py`, fed with datasheet currents, CPU times measured on the board and assumptions ([which is which](#measured-verified-or-assumed)). The [measurement protocol](interval-energy-budget.md#6-measurement-protocol) will replace the assumptions.

This page answers four questions: where the battery charge goes, how long the node would run with which settings, which steps bring it to a year, and how far the numbers can be trusted.

| Question | Answer of the model, 7 Ah cell |
| --- | --- |
| What does one cycle of today's firmware cost? | **0.31 mAh** with Wi-Fi. Half of it is *recording*, because the processor stays fully awake for the 10.65 s it waits for sensor data |
| How long does the node run that way? | About **4 months** at a 10 min interval, 15–19 months at 1 h |
| What does the target of more than 365 days at 10 min need? | At most **0.100 mAh per interval**, a third of today. Sleeping while recording and sending over Wi-Fi only every 6th cycle gets there on paper: 391 days with one axis of order analysis ([section 4](#4-what-a-year-of-battery-life-needs)) |
| Is there a reserve? | **Hardly.** The supply of carrier Rev A takes about a month (359 days), order analysis on three axes 81 days, and a cold cell a quarter of the runtime |
| What is the largest risk? | **Waiting with the radio on** (a 32 s wait makes the cycle four times as expensive) and **stray currents in sleep** (a user LED left on costs 30–82 % of the runtime) |

## 1. What a cycle is

In interval mode the node sleeps most of the time. Every 10 min to 1 h it wakes up, measures for a few seconds, computes the result, sends it and goes back to deep sleep ([plan, section 3](intervallbetrieb-und-betriebsarten.md#3-the-measurement-cycle)). Charge is current × time, so in a picture of the current over time **the area is the charge**:

![Three strips of battery current over time. Today's firmware with Wi-Fi: 10.7 s recording at 54 mA, 2.6 s computing at 70 mA, 3 s connecting at 103 mA, 0.309 mAh per cycle. Tuned firmware with Wi-Fi: recording at 10 mA, 0.163 mAh. Tuned firmware with LoRa SF7: a short transmission instead of the connection, 0.077 mAh.](figures/interval-energy/cycle-strip.svg)

*Figure 1. The awake part of one cycle. The remaining 583 s of a 10 min interval are sleep at 0.033 mA. Model estimate.*

The model gives each phase a duration and a current drawn from the battery:

| Phase | What happens | Duration in the model | Battery current |
| --- | --- | ---: | ---: |
| Boot | the chip wakes from deep sleep, checks the firmware and tests the 8 MB PSRAM | 0.35 s | 70 mA |
| Sensor start and record | the IIS3DWB is switched on and its data are read for 10.65 s | 10.67 s | 54 mA |
| Compute | filters, spectrum, monitor and the bearing diagnosis on one axis | 2.6 s | 70 mA |
| Save | state for the next cycle, entry into deep sleep | 0.05 s | 70 mA |
| Radio | Wi-Fi: 3 s connect and 0.2 s send at 103 mA. LoRa SF7: 0.1 s on air at 165 mA (the ESP32-S3 waits awake) plus 2.1 s of receive windows and waiting at 41–48 mA | 2.2–3.2 s | 41–165 mA |
| Sleep | the rest of the interval | 583 s at 10 min | 0.033 mA |

- **Battery current** is the current at the cell (3.7 V). A load on the 3.3 V rail costs almost the same current at the cell: the converter steps the voltage down, which saves about 11 %, and loses about 10 % ([why](interval-energy-sources.md#where-the-current-is-measured)).
- **Capacity.** One milliampere-hour (mAh) is 1 mA for one hour. A 7 Ah battery holds 7,000 mAh, of which the model counts 85 % as usable.
- **Baseline** is today's firmware moved into interval mode without further changes, with order analysis on one axis added.
- **Tuned** is the same node after the planned work: it records at 80 MHz with light sleep between FIFO reads, boots in 0.15 s, lets the ESP32-S3 sleep while the LoRa radio is on air, computes 30 % faster and waits for CAN Edge in Wi-Fi power save ([work packages](interval-energy-budget.md#7-firmware-work-packages)).

## 2. Where the charge of one cycle goes

![Stacked bars of the charge per cycle. Baseline firmware: Wi-Fi 0.309 mAh, Wi-Fi with a 32 s CAN Edge wait 1.222 mAh, LoRa SF7 0.246 mAh, LoRa SF12 0.347 mAh. Tuned firmware: Wi-Fi 0.163, Wi-Fi with the wait in power save 0.185, LoRa SF7 0.077, LoRa SF12 0.154 mAh.](figures/interval-energy/charge-per-cycle.svg)

*Figure 2. Charge per cycle by phase group, 10.65 s measurement, order analysis on one axis, sleep excluded. Model estimate.*

How to read it:

- **Baseline, Wi-Fi (0.309 mAh):** recording 0.159 mAh (52 %), radio 0.091 mAh (30 %), computing 0.050 mAh (16 %), boot and save 0.008 mAh (3 %). The processor does almost nothing while recording, but it stays awake at full clock and that costs the most.
- **The 32 s wait** for CAN Edge to open the connection, with the radio fully on, adds 0.91 mAh. That is three times everything else together. Waiting in Wi-Fi power save brings it down to 0.02 mAh (tuned bar).
- **Tuned firmware** cuts recording from 0.159 to 0.029 mAh. Computing then becomes the largest item: 50 % of the tuned LoRa SF7 cycle (0.039 of 0.077 mAh).
- **LoRa SF7 against SF12:** SF12 sends the same 50 bytes in 2.3 s instead of 0.1 s, so its radio share is 20 times larger. It only pays off when SF7 cannot reach the gateway.
- **Sleep** is not in the bars. At 10 min it adds 0.005 mAh per cycle, less than 2 %. At 1 h it is six times that, still small against the battery's own self-discharge (section 3).

## 3. Battery life against the measurement interval

![Runtime on 7 Ah from 5 to 120 min. At 10, 30 and 60 min: tuned LoRa SF7 434, 955 and 1384 days; tuned Wi-Fi 227, 569 and 919; baseline LoRa SF7 156, 411 and 700; baseline Wi-Fi 126, 340 and 593; baseline Wi-Fi with a 32 s wait 33, 97 and 186 days.](figures/interval-energy/runtime-vs-interval.svg)

*Figure 3. Runtime on 7 Ah against the interval. Lines use a self-discharge of 2 % per month of the remaining charge. The shaded band shows how far tuned LoRa SF7 drops with the conservative bound, 2 % of the nominal capacity per month for the whole life.*

| Case, 7 Ah, 10.65 s measurement | 10 min | 30 min | 1 h |
| --- | ---: | ---: | ---: |
| Baseline, Wi-Fi 3 s connect | 126 d | 340 d | 593 d |
| Baseline, Wi-Fi with a 32 s wait at full power | 33 d | 97 d | 186 d |
| Baseline, LoRa SF7 | 156 d | 411 d | 700 d |
| Tuned, Wi-Fi 3 s connect | 227 d | 569 d | 919 d |
| Tuned, LoRa SF7 | 434 d | 955 d | 1,384 d |
| Tuned, LoRa SF7, conservative self-discharge | 362 d | – | 822 d |

LoRa is in the model because it is the cheapest radio, but carrier Rev A has no LoRa module ([hardware](../../hardware/v1/README.md#mcu-pin-map)). For the present board read the Wi-Fi rows, and [section 4](#4-what-a-year-of-battery-life-needs) for Wi-Fi that sends less often than it measures.

The values for 2.6 Ah and 3.5 Ah and for SF12 are in the [budget tables](interval-energy-budget.md#3-runtime-per-battery-interval-and-radio) and in [`scenarios.csv`](../../tools/research/interval_energy/scenarios.csv). To try other inputs, open the [battery runtime calculator](../../tools/energy-calculator.html): it computes the same model in the browser, shows where the charge of a cycle goes and draws this curve for any setting, next to the cold case.

What the curves show:

- **Longer intervals help less and less.** From 10 to 30 min the tuned LoRa node gains 120 %, from 30 to 60 min only 45 %. At long intervals the node's own draw becomes small against the self-discharge of the cell, which runs regardless of the interval.
- **The band widens with the interval.** At 1 h the self-discharge assumption alone moves tuned LoRa between 822 and 1,384 days. Doubling the cell from 3.5 to 7 Ah adds only 64 % runtime at 1 h ([budget, section 3](interval-energy-budget.md#3-runtime-per-battery-interval-and-radio)).
- **The wait for CAN Edge dominates** every other choice in the baseline: at 1 h the node with the wait lasts about as long as the node without it at 15 min (186 against 184 days).
- **Cold.** With 60 % usable capacity (a rough −10 °C case) the runtimes fall by 21–29 % (figure 6). Without self-discharge every case would lose 29.4 % (60/85). Self-discharge in proportion to the remaining charge takes less from a smaller charge, so the long runtimes, where it dominates, lose least.

### Measurement duration

The model uses 10.65 s (106,496 samples), which the [order analysis study](order-analysis-design.md#4-required-measurement-time-per-cycle) recommends. It found 5 s to be the lower limit.

![Runtime on 7 Ah against the measurement duration. Tuned LoRa SF7 at 1 h: 1773 days at 5 s and 1384 at 10.65 s; at 10 min: 704 and 434 days. Baseline Wi-Fi at 1 h: 813 and 593 days; at 10 min: 191 and 126 days.](figures/interval-energy/runtime-vs-duration.svg)

*Figure 4. Runtime on 7 Ah against the measurement duration. Recording and computing both grow with the duration, so it matters about as much as the interval.*

Going down to 5 s would add about 28–62 %, at the price of missing weak rolling element faults ([section 7](#7-where-the-durations-come-from)).

## 4. What a year of battery life needs

The target is more than 365 days at a 10 min interval, if possible with order analysis on three axes (set on 2026-12-21, [backlog](../../TODO.md)). On 7 Ah, with 85 % usable and 2 % self-discharge per month, that allows a mean current of 0.601 mA. **One interval may cost 0.100 mAh, sleep included.** Today's firmware would need 0.314 mAh.

![Waterfall of the charge per 10 min interval. Today's firmware 0.314 mAh, 126 days; light sleep between FIFO reads 0.194, 199 days; recording at 80 MHz 0.184, 209 days; sending every 6th cycle 0.108, 341 days; computing 30 percent faster 0.097, 377 days; boot in 0.15 s 0.093, 391 days; order analysis on three axes 0.120, 310 days. 365 days allow 0.100 mAh.](figures/interval-energy/path-to-target.svg)

*Figure 5. From today's firmware to the target, one step after the other, on Wi-Fi. Model estimate; none of the steps is implemented.*

Two steps do most of the work:

1. **Sleep while recording** saves 0.120 mAh. Reading the sensor's FIFO needs about 3 % of the time, the rest is waiting. The model keeps the chip awake for 15 % (*assumption*). This is also the riskiest step: the sensor buffers only about 19 ms, and an overrun spoils the measurement ([work package WP4](interval-energy-budget.md#7-firmware-work-packages)).
2. **Send every 6th cycle** saves 0.076 mAh. The node still measures and evaluates every 10 min and reports an alarm at once, but normal results arrive up to 1 h late.

The table shows which combinations reach the target. **Bold** is more than 365 days.

| Radio, tuned firmware, 10 min | No order analysis | One axis | Three axes | Three axes, computing 2× faster | One axis, supply of Rev A |
| --- | ---: | ---: | ---: | ---: | ---: |
| Wi-Fi every cycle | 246 | 227 | 197 | 222 | 212 |
| Wi-Fi, every 4th cycle | **415** | 365 | 294 | 352 | 336 |
| Wi-Fi, every 6th cycle | **449** | **391** | 310 | **376** | 359 |
| Wi-Fi, every 12th cycle | **490** | **422** | 329 | **404** | **386** |
| LoRa SF7 every cycle | **508** | **434** | 337 | **416** | **397** |
| LoRa SF7, Wi-Fi on demand | **489** | **421** | 329 | **403** | **386** |

*Runtime in days on 7 Ah from [target.py](../../tools/research/interval_energy/target.py), 2 % self-discharge per month of the remaining charge. The two LoRa rows need another carrier: Rev A has no LoRa module.*

What follows from it:

- **Wi-Fi in every cycle misses the target**, even with all other steps. Either the node sends less often than it measures, or it needs another radio.
- **Three axes need a second compute step.** Twice the computing speed instead of 1.3 times would do. No measurement or estimate shows yet that a factor of 2 is reachable.
- **The supply of carrier Rev A costs 6–9 % of the runtime at 10 min** and 10–16 % at 1 h over Wi-Fi, because its extra current flows all the time. The model describes a XIAO fed at its battery pad. On Rev A the battery feeds a buck-boost converter (TPS63031) through a diode. That adds about 30 µA all the time and loses about 5 % of the charge while awake ([source values](interval-energy-sources.md#carrier-and-battery-hardware)). The last column estimates this; the calculator does not contain it. How much the XIAO draws in sleep when it is fed at its 3.3 V pin is not known yet. The bench test decides.
- **Alarms must stay rare.** An alarm opens its own Wi-Fi connection. The rows with every 4th, 6th and 12th cycle assume one alarm in ten days. One alarm an hour brings the 391 days down to 349, an alarm in every cycle to 227. The diagnosis still accuses healthy bearings ([61 of 113 public recordings](../bearing-diagnosis.md#34-real-damaged-bearings-four-public-data-sets)), so repeated alarms for the same finding have to be held back.
- **There is no reserve for the rest.** The conservative self-discharge brings Wi-Fi every 6th cycle from 391 to 332 days, a cold cell (60 % usable) to 286.
- **A longer interval is the cheapest step.** At 20 min, tuned Wi-Fi in every cycle lasts 413 days, at 30 min 569.
- **A larger primary cell changes the picture.** A lithium thionyl chloride D cell is under discussion for a product. With 19 Ah and 1 % self-discharge per year, Wi-Fi every 6th cycle would last about 3.3 years. Both values are *assumptions*: no cell has been selected and no cell datasheet checked. Such a cell cannot be recharged and needs a buffer for the Wi-Fi current peaks.

<a id="4-which-assumptions-dominate"></a>

## 5. Which assumptions dominate

![Tornado charts for three cases. The largest effects: user LED left on −30, −58 and −82 %; self-discharge +2/−5, +7/−17 and +22/−41 %; order analysis on none or three axes instead of one +6/−10, +17/−22 and +9/−14 %; usable capacity +11/−29, +10/−27 and +8/−21 %; Wi-Fi connect time +21/−15 % for the Wi-Fi case.](figures/interval-energy/sensitivity.svg)

*Figure 6. Change in runtime on 7 Ah when one assumption takes the favourable or the unfavourable end of its range. The model's value is in brackets. Ranges come from the [budget, section 5](interval-energy-budget.md#5-assumptions-that-move-the-result-most) where it gives one; the other ends were chosen for this figure and are listed in `SENSITIVITY` in [`figures.py`](../../tools/research/interval_energy/figures.py).*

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
| Awake share while recording with light sleep | 15 % | *assumption* | [budget, section 5](interval-energy-budget.md#5-assumptions-that-move-the-result-most) |
| Memory and board current while awake | 5 mA | *assumption* | [budget, section 5](interval-energy-budget.md#5-assumptions-that-move-the-result-most) |
| Boot time | 0.35 s (0.15 s tuned) | *assumption* | [budget, section 2](interval-energy-budget.md#2-the-cycle) |
| Converter efficiency | 90 % awake, 75 % asleep | *assumption*, rounded from the SGM6029 curve | [sources](interval-energy-sources.md#where-the-current-is-measured) |
| Self-discharge, usable capacity | 2 %/month, 85 % | *assumption*: no cell selected, no datasheet rate | [sources](interval-energy-sources.md#battery) |
| Carrier and battery hardware in sleep | 5 µA each | *assumption*: parts not selected | [sources](interval-energy-sources.md#carrier-and-battery-hardware) |

Nothing on the current side is measured. The only board measurements behind the model are CPU times. The datasheet values are typical values under the manufacturer's conditions, not the conditions on the node.

<a id="5-what-a-bench-measurement-would-confirm"></a>

## 6. What a bench measurement would confirm

A current analyser that feeds the battery pads and logs from below 1 µA to 500 mA at 100 kS/s, with a marker pin (D0) toggled at each phase boundary, would settle the inputs above in this order ([full protocol](interval-energy-budget.md#6-measurement-protocol)):

| Priority | Measure | Settles | Possible as soon as |
| --- | --- | --- | --- |
| 1 | Deep-sleep floor over ≥ 60 s, with and without radio and sensor board, GPIO21 state (protocol step 1) | sleep floor, LED trap, the 14 µA board figure; target ≤ 40 µA for a XIAO at its battery pads, ≤ 75 µA for Rev A at P2 | deep-sleep firmware (WP2) |
| 2 | Wake to first SPI access with and without the PSRAM test (step 2) | boot time and charge | WP2 |
| 3 | Recording 10.65 s at 240 MHz, at 80 MHz, and with light sleep between FIFO reads (step 4) | recording current and awake share, the largest item of the baseline | WP4 |
| 4 | One cycle of computing at 80, 160 and 240 MHz, compared with the `stats` command (step 5) | the compute factor once the bearing diagnosis runs on the ESP | order analysis firmware package |
| 5 | 20 Wi-Fi contacts, with and without stored channel and static IP; waiting for CAN Edge with and without power save (step 6) | connect time, the 32 s risk | WP5 and the CAN Edge behaviour |
| 6 | LoRa status message at SF7 and SF12, +14 and +22 dBm (step 7) | charge per message, airtime | WP7 |
| 7 | Whole cycles for 1 h; then a cold run with the chosen cell (steps 8 and 9) | the model's total within ±20 %; usable capacity in the cold | WP4–WP7, cell chosen |

Steps 1 and 2 need no radio code and settle the largest single risk (stray currents in sleep). Self-discharge needs either a cell datasheet with a rate or a storage test of the chosen cell over several months.

<a id="6-how-this-fits-the-other-work-of-2026-12-18"></a>

## 7. Where the durations come from

- **Measurement duration, 10.65 s.** The [order analysis study](order-analysis-design.md#4-required-measurement-time-per-cycle) recommends it and finds 5 s to be the lower limit: at 5 s it found weak rolling element faults in only 15 and 11 of 20 trials. Figure 4 shows what each choice costs.
- **Computing, 2.6 s.** Today's processing needs 156.7 ms per second of signal, 1.67 s for the window (measured). The study estimates 0.91 s more per axis and cycle at 1500 rpm. That is a factor of 1.55 for the one axis the study recommends and 2.64 for three axes. The 0.91 s contain 0.14 s of resampling that today's work already does; the model counts it twice to stay on the safe side (factor 1.46 and 2.39 without).
- **Connecting, 3 s, and waiting, 32 s.** Both are estimates of the [interval mode plan](intervallbetrieb-und-betriebsarten.md#7-energy-low-battery-and-remaining-time) and depend on the access point and on CAN Edge.

<a id="7-reproduce-the-figures"></a>

## 8. Reproduce the figures

Run from the repository root. The figures need only the Python standard library. The model's tests are described in the [budget, section 1](interval-energy-budget.md#1-reproduce).

```powershell
python -B tools/research/interval_energy/figures.py            # writes docs/firmware/figures/interval-energy/*.svg
python -B tools/research/interval_energy/figures.py --print    # also prints the plotted numbers
python -B tools/research/interval_energy/target.py             # the tables of section 4
```

The figures change when the constants of `budget.py` change. Regenerate them after each update from the measurement protocol.
