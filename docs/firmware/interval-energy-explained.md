# Interval energy, explained

[Energy and compute budget](interval-energy-budget.md) · [Source values](interval-energy-sources.md) · [Interval mode and operating modes](intervallbetrieb-und-betriebsarten.md) · [Model](../../tools/research/interval_energy/budget.py) · [Figure generator](../../tools/research/interval_energy/figures.py) · [Battery runtime calculator](../../tools/energy-calculator.html)

> **Status, 2026-12-23: a plan and a calculation.** The firmware measures continuously and never sleeps; interval mode, deep sleep and the tuning steps named here are not implemented. **No current of the node has been measured.** Every number comes from the model `budget.py`, fed with datasheet currents, computing times measured on the board and assumptions ([which is which](#measured-verified-or-assumed)). The [measurement protocol](interval-energy-budget.md#6-measurement-protocol) will replace the assumptions.

This page answers four questions: where the battery charge goes, how long the node would run with which settings, what a year would need, and how far the numbers can be trusted.

| Question | Answer of the model, 7 Ah cell |
| --- | --- |
| What does one cycle of today's firmware cost? | **0.31 mAh** with Wi-Fi. Half of it is *recording*, because the processor stays fully awake for the 10.65 s it waits for sensor data |
| How long does the node run that way? | About **4 months** at a 10 min interval, 15–19 months at 1 h |
| What does the target of more than 365 days at 10 min need? | At most **0.100 mAh per interval**, a third of today. The planned firmware does not get there: 342 days with one axis of order analysis and **300 with three**, sending over Wi-Fi every 6th cycle ([section 4](#4-what-a-year-of-battery-life-needs)) |
| What would close the gap? | Computing on both cores, a faster Wi-Fi connection and the diagnosis of one axis per cycle in turn: 409 days on paper. Or computing only one axis per cycle in turn: 457 days ([what is left to save](#what-is-left-to-save)) |
| Is there a reserve? | **No.** The supply of carrier Rev A takes another three to four weeks, and a cold cell a quarter of the runtime |
| What is the largest risk? | **Waiting with the radio on** (a 32 s wait makes the cycle four times as expensive) and **stray currents in sleep** (a user LED left on costs 30–82 % of the runtime) |

## 1. What a cycle is

In interval mode the node sleeps most of the time. Every 10 min to 1 h it wakes up, measures for a few seconds, computes the result, sends it and goes back to deep sleep ([plan, section 3](intervallbetrieb-und-betriebsarten.md#3-the-measurement-cycle)). Charge is current × time, so in a picture of the current over time **the area is the charge**:

![Three strips of battery current over time. Today's firmware with Wi-Fi: 10.7 s recording at 54 mA, 2.8 s computing at 70 mA, 3 s connecting at 103 mA, 0.312 mAh per cycle. Tuned firmware with Wi-Fi: recording at 10 mA, 0.178 mAh. Tuned firmware with LoRa SF7: a short transmission instead of the connection, 0.092 mAh.](figures/interval-energy/cycle-strip.svg)

*Figure 1. The awake part of one cycle. The remaining 583 s of a 10 min interval are sleep at 0.033 mA. Model estimate.*

The model gives each phase a duration and a current drawn from the battery:

| Phase | What happens | Duration in the model | Battery current |
| --- | --- | ---: | ---: |
| Boot | the chip wakes from deep sleep, checks the firmware and tests the 8 MB PSRAM | 0.35 s | 70 mA |
| Sensor start and record | the IIS3DWB is switched on and its data are read for 10.65 s | 10.67 s | 54 mA |
| Compute | features and spectra of all three axes, and the bearing diagnosis on one axis | 2.8 s (measured) | 70 mA |
| Save | state for the next cycle, entry into deep sleep | 0.05 s | 70 mA |
| Radio | Wi-Fi: 3 s connect and 0.2 s send at 103 mA. LoRa SF7: 0.1 s on air at 165 mA (the ESP32-S3 waits awake) plus 2.1 s of receive windows and waiting at 41–48 mA | 2.2–3.2 s | 41–165 mA |
| Sleep | the rest of the interval | 583 s at 10 min | 0.033 mA |

- **Battery current** is the current at the cell (3.7 V). A load on the 3.3 V rail costs almost the same current at the cell: the converter steps the voltage down, which saves about 11 %, and loses about 10 % ([why](interval-energy-sources.md#where-the-current-is-measured)).
- **Capacity.** One milliampere-hour (mAh) is 1 mA for one hour. A 7 Ah battery holds 7,000 mAh, of which the model counts 85 % as usable.
- **Baseline** is today's firmware moved into interval mode without further changes, with order analysis on one axis added.
- **Tuned** is the same node after the planned work: it records at 80 MHz with light sleep between FIFO reads, boots in 0.15 s, lets the ESP32-S3 sleep while the LoRa radio is on air and waits for CAN Edge in Wi-Fi power save ([work packages](interval-energy-budget.md#7-firmware-work-packages)).

## 2. Where the charge of one cycle goes

![Stacked bars of the charge per cycle. Baseline firmware: Wi-Fi 0.312 mAh, Wi-Fi with a 32 s CAN Edge wait 1.225 mAh, LoRa SF7 0.249 mAh, LoRa SF12 0.350 mAh. Tuned firmware: Wi-Fi 0.178, Wi-Fi with the wait in power save 0.200, LoRa SF7 0.092, LoRa SF12 0.169 mAh.](figures/interval-energy/charge-per-cycle.svg)

*Figure 2. Charge per cycle by phase group, 10.65 s measurement, order analysis on one axis, sleep excluded. Model estimate.*

How to read it:

- **Baseline, Wi-Fi (0.312 mAh):** recording 0.159 mAh (51 %), radio 0.091 mAh (29 %), computing 0.054 mAh (17 %), boot and save 0.008 mAh (2 %). The processor does almost nothing while recording, but it stays awake at full clock and that costs the most.
- **The 32 s wait** for CAN Edge to open the connection, with the radio fully on, adds 0.91 mAh. That is three times everything else together. Waiting in Wi-Fi power save brings it down to 0.02 mAh (tuned bar).
- **Tuned firmware** cuts recording from 0.159 to 0.029 mAh. Computing then becomes the largest item: 59 % of the tuned LoRa SF7 cycle (0.054 of 0.092 mAh).
- **LoRa SF7 against SF12:** SF12 sends the same 50 bytes in 2.3 s instead of 0.1 s, so its radio share is 20 times larger. It only pays off when SF7 cannot reach the gateway.
- **Sleep** is not in the bars. At 10 min it adds 0.005 mAh per cycle: less than 2 % with today's firmware, about 3 % (Wi-Fi) to 6 % (LoRa SF7) with the tuned firmware, whose cycles cost less. At 1 h it is six times that, still small against the battery's own self-discharge (section 3).

## 3. Battery life against the measurement interval

![Runtime on 7 Ah from 5 to 120 min. At 10, 30 and 60 min: tuned LoRa SF7 374, 853 and 1270 days; tuned Wi-Fi 210, 532 and 869; baseline LoRa SF7 154, 407 and 693; baseline Wi-Fi 125, 337 and 588; baseline Wi-Fi with a 32 s wait 33, 97 and 185 days.](figures/interval-energy/runtime-vs-interval.svg)

*Figure 3. Runtime on 7 Ah against the interval. Lines use a self-discharge of 2 % per month of the remaining charge. The shaded band shows how far tuned LoRa SF7 drops with the conservative bound, 2 % of the nominal capacity per month for the whole life.*

| Case, 7 Ah, 10.65 s measurement | 10 min | 30 min | 1 h |
| --- | ---: | ---: | ---: |
| Baseline, Wi-Fi 3 s connect | 125 d | 337 d | 588 d |
| Baseline, Wi-Fi with a 32 s wait at full power | 33 d | 97 d | 185 d |
| Baseline, LoRa SF7 | 154 d | 407 d | 693 d |
| Tuned, Wi-Fi 3 s connect | 210 d | 532 d | 869 d |
| Tuned, LoRa SF7 | 374 d | 853 d | 1,270 d |
| Tuned, LoRa SF7, conservative self-discharge | 320 d | – | 783 d |

LoRa is in the model because it is the cheapest radio, but carrier Rev A has no LoRa module ([hardware](../../hardware/v1/README.md#mcu-pin-map)). For the present board read the Wi-Fi rows, and [section 4](#4-what-a-year-of-battery-life-needs) for Wi-Fi that sends less often than it measures.

The values for 2.6 Ah and 3.5 Ah and for SF12 are in the [budget tables](interval-energy-budget.md#3-runtime-per-battery-interval-and-radio) and in [`scenarios.csv`](../../tools/research/interval_energy/scenarios.csv). To try other inputs, open the [battery runtime calculator](../../tools/energy-calculator.html): it computes the same model in the browser, shows where the charge of a cycle goes and draws this curve for any setting, next to the cold case.

What the curves show:

- **Longer intervals help less and less.** From 10 to 30 min the tuned LoRa node gains 128 %, from 30 to 60 min only 49 %. At long intervals the node's own draw becomes small against the self-discharge of the cell, which runs regardless of the interval.
- **The band widens with the interval.** At 1 h the self-discharge assumption alone moves tuned LoRa between 783 and 1,270 days. Doubling the cell from 3.5 to 7 Ah adds only 66 % runtime at 1 h ([budget, section 3](interval-energy-budget.md#3-runtime-per-battery-interval-and-radio)).
- **The wait for CAN Edge dominates** every other choice in the baseline: at 1 h the node with the wait lasts about as long as the node without it at 15 min (185 against 182 days).
- **Cold.** With 60 % usable capacity (a rough −10 °C case) the runtimes fall by 22–29 % (figure 6). Without self-discharge every case would lose 29.4 % (60/85). Self-discharge in proportion to the remaining charge takes less from a smaller charge, so the long runtimes, where it dominates, lose least.

### Measurement duration

The model uses 10.65 s (106,496 samples), which the [order analysis study](order-analysis-design.md#4-required-measurement-time-per-cycle) recommends. It found 5 s to be the lower limit.

![Runtime on 7 Ah against the measurement duration. Tuned LoRa SF7 at 1 h: 1678 days at 5 s and 1270 at 10.65 s; at 10 min: 627 and 374 days. Baseline Wi-Fi at 1 h: 808 and 588 days; at 10 min: 189 and 125 days.](figures/interval-energy/runtime-vs-duration.svg)

*Figure 4. Runtime on 7 Ah against the measurement duration. Recording and computing both grow with the duration, so it matters about as much as the interval.*

Going down to 5 s would add about 32–67 %, at the price of missing weak rolling element faults ([section 7](#7-where-the-durations-come-from)).

## 4. What a year of battery life needs

The target is more than 365 days at a 10 min interval, if possible with order analysis on three axes (set on 2026-12-21, [backlog](../../TODO.md)). On 7 Ah, with 85 % usable and 2 % self-discharge per month, that allows a mean current of 0.601 mA. **One interval may cost 0.100 mAh, sleep included.** Today's firmware would need 0.318 mAh.

![Waterfall of the charge per 10 min interval. Today's firmware 0.318 mAh, 125 days; light sleep between FIFO reads 0.198, 196 days; recording at 80 MHz 0.188, 206 days; sending every 6th cycle 0.112, 331 days; boot in 0.15 s 0.108, 342 days; order analysis on three axes 0.125, 300 days; computing on both cores 0.111, 332 days. 365 days allow 0.100 mAh.](figures/interval-energy/path-to-target.svg)

*Figure 5. From today's firmware towards the target, one step after the other, on Wi-Fi. The path ends short of it. Model estimate; none of the steps is implemented. Both cores being 1.5 times as fast as one is an assumption.*

Two steps do most of the work:

1. **Sleep while recording** saves 0.120 mAh. Reading the sensor's FIFO needs about 3 % of the time, the rest is waiting. The model keeps the chip awake for 15 % (*assumption*). This is also the riskiest step: the sensor buffers only about 19 ms, and an overrun spoils the measurement ([work package WP4](interval-energy-budget.md#7-firmware-work-packages)).
2. **Send every 6th cycle** saves 0.076 mAh. The node still measures and evaluates every 10 min and reports an alarm at once, but normal results arrive up to 1 h late.

The fast computation is no longer a step: it is done and part of the first bar. Measured on 2026-12-23, a window takes 2.76 s with one axis of order analysis and 3.63 s with three ([before and after](interval-energy-budget.md#2-the-cycle)). The model had assumed 1.98 s and 3.38 s for the tuned firmware, so its runtimes were too long.

The table shows which combinations reach the target. **Bold** is more than 365 days.

| Radio, tuned firmware, 10 min | No order analysis | One axis | Three axes | Three axes, both cores | One axis, supply of Rev A | Three axes, supply of Rev A |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Wi-Fi every cycle | 219 | 210 | 193 | 206 | 196 | 181 |
| Wi-Fi, every 4th cycle | 344 | 322 | 284 | 313 | 297 | 264 |
| Wi-Fi, every 6th cycle | **368** | 342 | 300 | 332 | 316 | 278 |
| Wi-Fi, every 12th cycle | **395** | 365 | 317 | 354 | 336 | 294 |
| LoRa SF7 every cycle | **406** | **374** | 324 | 362 | 345 | 300 |
| LoRa SF7, Wi-Fi on demand | **394** | 364 | 317 | 353 | 336 | 293 |

*Runtime in days on 7 Ah from [target.py](../../tools/research/interval_energy/target.py), 2 % self-discharge per month of the remaining charge. Wi-Fi every 12th cycle with one axis just misses the target (364.9 days). The two LoRa rows need another carrier: Rev A has no LoRa module.*

What follows from it:

- **Wi-Fi in every cycle misses the target**, even with all other steps. Either the node sends less often than it measures, or it needs another radio.
- **Three axes miss the target with every radio**, also with both cores. Sending less often hardly helps any more: 300 days with every 6th cycle, 317 with every 12th, 327 with every 24th.
- **The supply of carrier Rev A costs 6–8 % of the runtime at 10 min** and 10–16 % at 1 h over Wi-Fi, because its extra current flows all the time. The model describes a XIAO fed at its battery pad. On Rev A the battery feeds a buck-boost converter (TPS63031) through a diode. That adds about 30 µA all the time and loses about 5 % of the charge while awake ([source values](interval-energy-sources.md#carrier-and-battery-hardware)). The last two columns estimate this; the calculator does not contain it. How much the XIAO draws in sleep when it is fed at its 3.3 V pin is not known yet. The bench test decides.
- **Alarms must stay rare.** An alarm opens its own Wi-Fi connection. The rows with every 4th, 6th and 12th cycle assume one alarm in ten days. One alarm an hour brings the 342 days down to 309, an alarm in every cycle to 210. The diagnosis still accuses healthy bearings ([61 of 113 public recordings](../bearing-diagnosis.md#34-real-damaged-bearings-four-public-data-sets)), so repeated alarms for the same finding have to be held back.
- **There is no reserve for the rest.** The conservative self-discharge brings Wi-Fi every 6th cycle with one axis from 342 to 296 days, a cold cell (60 % usable) to 249.
- **A longer interval is the cheapest step.** At 20 min, tuned Wi-Fi in every cycle lasts 384 days with one axis, at 30 min 532.
- **A larger primary cell changes the picture.** A lithium thionyl chloride D cell is under discussion for a product. With 19 Ah and 1 % self-discharge per year, Wi-Fi every 6th cycle would last about 2.8 years with one axis and 2.4 with three. Both values are *assumptions*: no cell has been selected and no cell datasheet checked. Such a cell cannot be recharged and needs a buffer for the Wi-Fi current peaks.

### What is left to save

Starting point: tuned firmware, order analysis on three axes, 10 min, 7 Ah. Each row changes one thing. These are proposals, nothing is decided.

| Saving, most effective first | Saved per 10 min | Wi-Fi, every 6th cycle | Every 12th | LoRa SF7 | Assumption | What it costs |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| None | – | 300 | 317 | 324 | | |
| Measure 5 s instead of 10.65 s | 0.053 mAh | **489** | **537** | **558** | computing time in proportion to the window | misses weak rolling element faults ([section 7](#7-where-the-durations-come-from)) and slow shafts |
| One axis per cycle in turn, features and diagnosis | 0.047 mAh | **457** | **499** | **517** | the features take the same time for each axis (0.77 s) | each axis is looked at every 30 min instead of every 10 |
| Interval of 15 min | 0.040 mAh | **422** | **445** | **454** | – | a third fewer measurements. 12 min give 350, **370** and **378** days |
| Diagnosis of each axis every 6th cycle, features always | 0.021 mAh | 354 | **379** | **389** | – | bearing diagnosis once an hour |
| Diagnosis of one axis per cycle in turn, features always | 0.017 mAh | 342 | 365 | **374** | – | bearing diagnosis of each axis every 30 min. Features stay at 10 min. On recorded damage the alarm came 2 to 14 cycles later, or 0 to 7 when a finding is measured again at once ([test](../research/factory-bearing-data.md#tested-later-one-axis-per-cycle)) |
| Compute on both cores | 0.013 mAh | 332 | 354 | 362 | 1.5× faster, at the datasheet current of two busy cores | firmware work. The gain is not proven, both cores share the PSRAM: 1.3× gives 310 days, 1.8× 360, 1.22× nothing (every 6th cycle) |
| Wi-Fi connect in 1 s instead of 3 s | 0.010 mAh | 322 | 329 | 324 | 1 s with stored channel and static IP | fixed network settings in the node |
| Awake 10 % instead of 15 % while recording | 0.007 mAh | 315 | 334 | 342 | 10 % is reachable | depends on the FIFO reads, not tested |
| Boot in 0.10 s instead of 0.15 s | 0.001 mAh | 302 | 320 | 327 | 0.10 s is reachable | the step from 0.35 to 0.15 s is already in the tuned firmware (291 → 300 days) |

**Computing while recording saves nothing** with today's numbers. The chip would share the time it is awake, but beside a capture the same work takes 4.67 instead of 3.63 s for three axes ([measured](bearing-core.md#measured-on-the-board), with streaming over USB). That costs 0.009 mAh more per cycle than it saves. Without the slowdown it would save 0.009 mAh, and part of the work needs the whole window anyway.

Combined, still with all three axes:

| Plan | Wi-Fi, every 6th cycle | Every 12th | Every 6th, supply of Rev A | Every 12th, supply of Rev A |
| --- | ---: | ---: | ---: | ---: |
| Both cores | 332 | 354 | 307 | 326 |
| Both cores, connect in 1 s | 360 | **369** | 331 | 340 |
| Both cores, connect in 1 s, awake 10 % while recording | **382** | **392** | 351 | 360 |
| Both cores, connect in 1 s, diagnosis of one axis in turn | **409** | **421** | **375** | **386** |
| One axis per cycle in turn, features and diagnosis | **457** | **499** | **417** | **454** |
| The same with both cores and connect in 1 s | **541** | **562** | **490** | **508** |

**Firmware alone does not reach the target safely if all three axes are diagnosed in every cycle.** On paper it needs both cores and a 1 s connection, sent every 12th cycle (369 days), or a shorter awake time as well (382 to 392 days). All three are unproven, and the supply of Rev A takes the gain back (340 to 360 days). Looking at the axes in turn reaches it with the least risk, because it needs no new speed. The other ways are a longer interval, a shorter measurement or a larger cell. In the cold (60 % usable) only the last of these plans still lasts a year (401 days with every 6th cycle, without the supply of Rev A).

<a id="4-which-assumptions-dominate"></a>

## 5. Which assumptions dominate

![Tornado charts for three cases. The largest effects: user LED left on −30, −56 and −82 %; self-discharge +2/−5, +6/−15 and +20/−38 %; order analysis on none or three axes instead of one +3/−5, +8/−13 and +5/−8 %; usable capacity +11/−29, +10/−27 and +8/−22 %; a higher current while computing −6, −14 and −9 %; Wi-Fi connect time +21/−15 % for the Wi-Fi case.](figures/interval-energy/sensitivity.svg)

*Figure 6. Change in runtime on 7 Ah when one assumption takes the favourable or the unfavourable end of its range. The model's value is in brackets. Ranges come from the [budget, section 5](interval-energy-budget.md#5-assumptions-that-move-the-result-most) where it gives one; the other ends were chosen for this figure and are listed in `SENSITIVITY` in [`figures.py`](../../tools/research/interval_energy/figures.py).*

What decides the result depends on the case:

- **Baseline, Wi-Fi, 10 min:** the Wi-Fi connect time (1 s: +21 %, 5 s: −15 %) and the usable capacity (60 %: −29 %). Computing matters less because recording and radio are so large: order analysis on three axes costs 5 %.
- **Tuned, LoRa SF7, 10 min:** the usable capacity, how long the chip stays awake while recording with light sleep (30 % instead of 15 %: −15 %), the **current while computing** (87.9 instead of 65.9 mA: −14 %) and the number of order analysis axes (none: +8 %, three: −13 %).
- **Tuned, LoRa SF7, 1 h:** the **self-discharge** (1 %/month: +20 %, 2 % of nominal: −38 %) and the board's **deep-sleep current** (33.5 instead of 14 µA: −10 %). At 1 h the node is asleep 99.6 % of the time.
- **In every case, a stray load in sleep is the largest single risk.** The XIAO user LED lights when GPIO21 is driven low and then draws about 0.9 mA, more than the whole tuned node at 10 min (0.58 mA). Light sleep instead of deep sleep between cycles is a similar trap (2 mA on the Seeed board, [budget, section 4](interval-energy-budget.md#4-levers-ranked-by-effect)).
- Boot time, the LoRa receive windows and the board's light-sleep current change the runtime by a few percent only.

### Measured, verified or assumed

| Input | Value | Status | Source |
| --- | --- | --- | --- |
| Features and spectra of all axes per 10.65 s window | 2.324 s at 240 MHz, one core | **measured** on the board on 2026-12-23 | [bearing core](bearing-core.md#measured-on-the-board) |
| Order analysis per axis and window | 0.435 s at 1500 rpm | **measured** on the board on 2026-12-23 | same |
| SPI share of core 1 while recording | 2.6–4.5 % (model 3 %) | **measured** on the board on 2026-12-04 | [resources, section 2](ressourcen-und-optimierung.md#2-cpu-time-on-core-1) |
| ESP32-S3 currents per clock | 36–66 mA at 3.3 V | verified, datasheet table 5-9 | [sources](interval-energy-sources.md#esp32-s3-chip) |
| XIAO board: deep sleep, light sleep, Wi-Fi | 14 µA, 2 mA, 100 mA | verified, Seeed wiki; conditions partly unstated | [sources](interval-energy-sources.md#xiao-esp32s3-board) |
| Wi-Fi power save while connected | 2.45 mA at DTIM 1 | verified, ESP-IDF measurement | [sources](interval-energy-sources.md#esp-idf-measurements) |
| IIS3DWB on, power-down, turn-on | 1.1 mA, 5 µA, 10 ms | verified, ST datasheet | [sources](interval-energy-sources.md#iis3dwb) |
| LoRa TX and RX current, time on air | 125 mA, 7.6 mA, Semtech formula | verified, module and chip datasheets | [sources](interval-energy-sources.md#lora-wio-sx1262-and-sx1262) |
| Wi-Fi connect time, CAN Edge wait | 3 s, 32 s | *estimate* from the plan | [budget, section 2](interval-energy-budget.md#2-the-cycle) |
| Current while computing | 65.9 mA at 3.3 V, one core with 32-bit access | datasheet value. The SIMD loops may draw up to 87.9 mA | [sources](interval-energy-sources.md#esp32-s3-chip) |
| Gain from computing on both cores | 1.5× (not in the tuned firmware) | *assumption* | [what is left to save](#what-is-left-to-save) |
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
| 4 | One cycle of computing at 80, 160 and 240 MHz, compared with the `stats` command (step 5) | the current while computing. The time is already measured at 240 MHz | the bearing core runs on the board; only the analyser is missing |
| 5 | 20 Wi-Fi contacts, with and without stored channel and static IP; waiting for CAN Edge with and without power save (step 6) | connect time, the 32 s risk | WP5 and the CAN Edge behaviour |
| 6 | LoRa status message at SF7 and SF12, +14 and +22 dBm (step 7) | charge per message, airtime | WP7 |
| 7 | Whole cycles for 1 h; then a cold run with the chosen cell (steps 8 and 9) | the model's total within ±20 %; usable capacity in the cold | WP4–WP7, cell chosen |

Steps 1 and 2 need no radio code and settle the largest single risk (stray currents in sleep). Self-discharge needs either a cell datasheet with a rate or a storage test of the chosen cell over several months.

<a id="6-how-this-fits-the-other-work-of-2026-12-18"></a>

## 7. Where the durations come from

- **Measurement duration, 10.65 s.** The [order analysis study](order-analysis-design.md#4-required-measurement-time-per-cycle) recommends it and finds 5 s to be the lower limit: at 5 s it found weak rolling element faults in only 15 and 11 of 20 trials. Figure 4 shows what each choice costs.
- **Computing, 2.8 s.** Measured on the board on 2026-12-23 at 240 MHz on one core: 2.324 s for the features and spectra of all three axes and 0.435 s for the order analysis of one axis at 1500 rpm ([bearing core](bearing-core.md#measured-on-the-board)). Three axes take 3.63 s. **A speed sensor with many pulses costs more:** with 60 pulses per revolution the board needs 1.3 instead of 0.6 s per axis, both beside a capture. In the same proportion, Wi-Fi every 6th cycle would last 246 instead of 300 days with three axes and 316 instead of 342 with one (*estimate*). One pulse per revolution is enough. The estimates used until then are in the [budget, section 2](interval-energy-budget.md#2-the-cycle).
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
