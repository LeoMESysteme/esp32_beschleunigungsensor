# Interval mode and operating modes

[Project overview](../../README.md) · [Power consumption and sleep](energiesparmodus-und-sleep.md) · [Modularity](modularitaet.md) · [Detection architecture](detection-architecture.md) · [Improving fault detection](fehlererkennung-verbessern.md) · [Carrier Rev A](../../hardware/v1/README.md)

> **Status, 2026-12-25: a plan; parts of it are in the firmware.** The firmware measures continuously, also without a client (`acquisition start`), and never sleeps. The draft of the [cycle result](zyklusergebnis.md), the processing core with its PC replay and shadow cycles exist; the shadow cycles run only while the [bearing diagnosis on trial](bearing-core.md#on-the-node-the-diagnosis-in-the-background) is on. The [order of the steps](interval-sequence.md) in interval mode is compiled but not connected. The application was agreed with Herr Kabelitz on 2026-12-18. Battery figures are calculated, not measured.

The planned application measures for about ten seconds every 10 min to 1 h and sleeps in between. The node gets a speed input and diagnoses bearing faults itself. Continuous measurement stays for bench setups and training runs. This page describes the modes, one measuring cycle, what is sent, and the order of the work.

> [!NOTE]
> **In short**
>
> - **One firmware, several operating modes.** Only the sequence differs: when to measure, send and sleep. All modes compute with the same code.
> - **The cycle result is the common contract.** Every mode produces it with the same function. Learning and trends use only cycle results.
> - **Every second awake costs.** In the energy model, recording with the processor awake is the largest item, ahead of the Wi-Fi connection. Sleeping while recording and sending less often than measuring are the two big savings ([section 7](#7-energy-low-battery-and-remaining-time)).
> - **No real-time limit.** The node records into PSRAM first and computes afterwards, so heavier methods such as envelope analysis and order tracking fit on the node.
> - **The ESP computes, CAN Edge keeps the rest:** storage, dashboards, alarms, long-term trends and comparisons between nodes.

| Section | Content |
| --- | --- |
| [1](#1-requirements)–[3](#3-the-measurement-cycle) | Requirements, operating modes and the measurement cycle |
| [4](#4-avoiding-drift-between-the-modes)–[5](#5-learning) | One code path for all modes, and learning |
| [6](#6-data-tiers-and-transmission)–[7](#7-energy-low-battery-and-remaining-time) | Data tiers, radio and battery life |
| [8](#8-configuration)–[9](#9-web-interface-from-the-node-consideration) | Configuration and a web interface from the node |
| [10](#10-order)–[11](#11-open-points) | Implementation order and open points |

## 1. Requirements

| Requirement | Consequence |
| --- | --- |
| Measure every 10 min, 30 min, 1 h or longer, sleep in between | Deep sleep with timer wake, interval as a setting |
| Battery operation with about 7 Ah | [Carrier Rev A](../../hardware/v1/README.md#power-and-control) (draft) has an input for an external battery and a converter. The node does not charge the battery. The battery link R1 stays open until the supply has been tested |
| Sensor on the stationary bearing housing of a machine shaft, speed sensor elsewhere on a cable | Vibration and speed at the same time. Rev A has an external sensor head on an M8 cable and a two-channel speed input P1; the encoder is not selected |
| Speed, load and torque input | Bearing diagnosis on the node: fault frequencies from speed, baseline per operating state. **Rev A takes a strain-gauge bridge only instead of the vibration sensor**, so load and vibration on the same node are open |
| Send over USB, Wi-Fi or LoRa | Data in tiers, see [section 6](#6-data-tiers-and-transmission). LoRa has a very low priority since 2026-12-21, and Rev A has no LoRa module |
| Continuous measurement stays | For bench setups without waiting hours, and for training runs such as rides on a train to collect data |
| Modular and extensible | Different setups and sensors through configuration, see [section 8](#8-configuration) and [modularity](modularitaet.md) |

## 2. Operating modes

| | Continuous (today) | Interval | Training |
| --- | --- | --- | --- |
| Measurement | always | N s every X min | always |
| Raw data | stream on request | clips on suspicion and as control clips | complete, to a laptop over USB |
| Cycle result | in the background every X min | main product | in the background, with all context channels |
| Sleep | never | deep, light or none | never |
| Use | bench setups, live view | field | data collection, tuning |

**Fast tests.** Interval mode with `sleep none` stays awake and keeps USB. With a short interval (30 s) or a command such as `cycle now`, a cycle runs at once. The state machine is the same; only the sleep call is replaced. Deep sleep comes last.

**Recovery.** After a power-on or reset the node stays awake for some minutes, so it can always be configured over USB ([power page, section 5](energiesparmodus-und-sleep.md#5-how-deep-sleep-could-work)).

## 3. The measurement cycle

```mermaid
flowchart LR
    W[Wake] --> C{Operating state OK?}
    C -- yes --> M[Measure into PSRAM]
    C -- no --> R[Retry later or mark the cycle]
    M --> P[Compute] --> T[Send the cycle result] --> S[Sleep]
    R --> S
    S -. timer .-> W
```

1. **Wake** by timer. Deep sleep ends with a firmware restart.
2. **Check the operating state:** machine running, speed steady, load in range. Otherwise retry later or mark the cycle.
3. **Measure:** XYZ at 26.667 kHz into PSRAM, speed edges and load at the same time, with a common time base.
4. **Compute** from PSRAM without real-time pressure (2.8 s with order analysis on one axis, 3.6 s with three, [measured](bearing-core.md#measured-on-the-board)): RMS, peak, crest, kurtosis, band energies, envelope spectrum, bearing fault frequencies from geometry and speed, order spectrum. Compare with the baseline of the same operating state.
5. **Send** the cycle result, or collect several and send them together. An alarm goes out at once. Raw data only as described in [section 6](#6-data-tiers-and-transmission).
6. **Sleep:** save the state in RTC memory or NVS, power down the sensor and the encoder supply, optionally shorten the interval when indicators rise.

| Limit | Value | Consequence |
| --- | --- | --- |
| PSRAM | 160 KB/s for XYZ, 4,176 KiB free since 2026-12-24 → about 26 s | The planned window of 10.65 s needs 1.7 MB. One window with the computation for three axes takes [3,957 KB](bearing-core.md#measured-on-the-board), so a second one does not fit beside it. One axis: about 80 s |
| Window | 10.65 s, 5 s as the lower limit ([order analysis study](order-analysis-design.md#4-required-measurement-time-per-cycle)) | Frequency resolution 1/T, about 0.1 Hz |
| Steady speed | 1 % speed change smears a 90 Hz line by about 1 Hz | Varying speed needs order analysis |
| Sensor | ±16 g, useful up to about 6 kHz | Early faults ringing at 10–30 kHz are out of reach of a MEMS sensor |

## 4. Avoiding drift between the modes

- **One code path.** Interval mode records N seconds and then feeds the same blocks through `processing::feed()`. There is no separate interval algorithm.
- **Shadow cycles.** In continuous mode the node cuts a window from the raw ring every X minutes and computes the cycle result on core 0 at low priority. A training run then delivers both the raw data and exactly the results a battery node would have sent.
- **The cycle result** holds time, operating state, features, bands, bearing indicators, verdict and the configuration ID.
- **Processing core on the PC.** The same C++ source is also built for the PC as a development tool. A replay tool feeds recordings through it, so parameters can be tuned on training data without a board, and Python research calls it instead of re-implementing algorithms. On the node nothing changes: the ESP computes everything. [Modularity, target structure](modularitaet.md#2-target-structure)
- **Golden tests.** Selected recordings with their expected results run in `scripts/check.ps1` and CI. Since 2026-12-18 `check.ps1` runs the C++ host tests and the [golden replays](zyklusergebnis.md#7-processing-core-and-replay-on-the-pc); CI and the Python tests do not yet.
- **No long-lived branch.** Interval mode is added in small steps, off by default.

## 5. Learning

1. **Learning phase in continuous mode**, hours to days. Learning runs per operating state (speed and load ranges). The node also checks the data quality (mounting, clipping, plausible speed signal) and chooses the envelope band. The phase ends on coverage, not only on time: every relevant operating range needs enough measurements. The node reports the coverage to CAN Edge.
2. **Interval mode with re-learning**, selectable:

| | Fixed | Adaptive |
| --- | --- | --- |
| Behaviour | Frozen after a set time or coverage | Keeps learning |
| Benefit | Detects slow wear reliably | Follows changed operating conditions |
| Risk | False alarms when the machine changes normally | Learns a growing bearing fault as normal |

**Two references.** A fixed health reference from the learning phase is never adapted automatically; wear is measured against it ([detection architecture, section 3.4](detection-architecture.md#34-fixed-health-reference-and-adaptive-trigger-baseline)). An adaptive baseline follows operating conditions: missing operating ranges may always be learned later, learned ranges change only slowly and not while health indicators rise.

**After maintenance** such as a bearing change, learning restarts on a command.

## 6. Data tiers and transmission

| Tier | Content | Size | When |
| --- | --- | ---: | --- |
| Status | Verdict, RMS, speed, load, battery | 20–50 B | every cycle |
| Diagnostic product | Envelope spectrum around the bearing frequencies, band energies, orders | 0.3–1 KB | on suspicion |
| Reduced clip | One axis, demodulated envelope at about 2 kHz, 8–12 bit, 2–4 s | 4–12 KB | on suspicion, control clips |
| Full raw clip | XYZ at 26.667 kHz, 10 s | 1.6 MB | kept in flash, fetched over Wi-Fi or USB |

- **Raw data on suspicion.** The node repeats the measurement at a shorter interval first, then keeps the clip in flash, because PSRAM is lost in deep sleep. The `storage` partition ([partitions.csv](../../partitions.csv)) holds one clip: 1.97 MB for a window of 1.7 MB. On carrier Rev A the SD NAND is meant to hold many, the oldest deleted first; the [ring store](recording-store.md) for it is written and tested on the PC, the driver is missing. Regular control clips provide healthy references.
- **The envelope is the lever.** The bearing information lies in the fault frequencies, a few to some hundred Hz. After demodulation the 1–5 kHz carrier is not needed: about 2 KB/s instead of 160 KB/s. The demodulation band cannot be changed afterwards.
- **Wi-Fi** carries a full raw clip in about 14 s including the connection, about 0.4 mAh (*model*). A reduced clip costs about 0.09 mAh, most of it for the connection.
- **LoRa**, if it returns: SF7 at 125 kHz sends 222 bytes in about 0.35 s. In the model a status message costs 0.005 mAh (0.03 mAh if the ESP stays awake), an 8 KB clip about 0.5 mAh and a full raw clip about 7,500 packets, 43 min of airtime and 91–123 mAh. SF12 needs 23 times the airtime. Fragments need a clip ID, a fragment number and a CRC, and missing ones must be requested again. The project assumes operation without a duty-cycle limit; the basis is still to be documented.
- Wi-Fi and LoRa never transmit at the same time.
- **Piggyback.** Each cycle sends some fragments of a waiting clip with its status. The node announces a clip; the receiving side decides whether to fetch it over LoRa, drop it or ask for Wi-Fi at the next cycle.

## 7. Energy, low battery and remaining time

The [energy model](interval-energy-budget.md) replaces the first estimate of this plan. For 7 Ah, without a single measured current:

| Firmware and radio | 10 min | 30 min | 1 h |
| --- | ---: | ---: | ---: |
| Today's firmware, ported unchanged, Wi-Fi | 125 days | 337 | 588 |
| The same, waiting 32 s for CAN Edge to connect | 33 days | 97 | 185 |
| Tuned firmware, Wi-Fi in every cycle | 210 days | 532 | 869 |
| Tuned firmware, Wi-Fi in every 6th cycle | 342 days | 794 | 1,200 |

The target is **more than 365 days at 10 min**. The tuned firmware misses it over Wi-Fi: 342 days with order analysis on one axis, 300 with three. Carrier Rev A's supply takes another 6–8 % at 10 min and 10–16 % at 1 h. The 342 days assume one alarm in ten days, because every alarm opens its own connection. One alarm an hour leaves 309 days, one in every cycle 210. [What a year needs](interval-energy-explained.md#4-what-a-year-of-battery-life-needs) shows the steps, [what is left to save](interval-energy-explained.md#what-is-left-to-save), and lets you try them on the website. A speed sensor is not included: many industrial sensors need 10–30 V and some mA, so its supply must be off between measurements.

![Runtime on 7 Ah from 5 to 120 min. At 10, 30 and 60 min: tuned LoRa SF7 374, 853 and 1270 days; tuned Wi-Fi 210, 532 and 869; baseline LoRa SF7 154, 407 and 693; baseline Wi-Fi 125, 337 and 588; baseline Wi-Fi with a 32 s wait 33, 97 and 185 days.](figures/interval-energy/runtime-vs-interval.svg)

*Battery life against the interval, model estimate. "Baseline" is today's firmware ported unchanged, "tuned" includes the planned savings. [Explained](interval-energy-explained.md#3-battery-life-against-the-measurement-interval)*

- **Low battery behaviour is configurable:** thresholds, a longer interval, no raw data, and a last message before pausing until the battery is charged. Example defaults: below 30 % longer interval and no clips, below 15 % last message and pause.
- **Remaining time.** The node reports the state of charge and the energy per cycle with every status. CAN Edge forecasts from the trend and the solar yield of the last days when the node will stop. Whether the node also sends its own estimate is open.
- **Silent failure.** CAN Edge flags a low battery and a missing expected report.
- **State of charge on Rev A:** a divider on GPIO3 measures the battery voltage; there is no fuel gauge. A solar variant would need an external charger with a temperature sensor: the XIAO's own has none, charges at only 110 mA and stays unused on Rev A.

## 8. Configuration

| Level | Content | Where |
| --- | --- | --- |
| Setup | Board, pins, connected sensors and inputs | Board definition and Kconfig; the sensor is recognised at boot |
| Application | Operating mode, interval, window length, features, outputs, running condition, low battery behaviour | NVS, presets |
| Measuring point | Bearing geometry, pulses per revolution, limits, baseline per operating state | NVS |

- **Today** the settings are one packed binary record in NVS with a layout tag ([node_store.cpp](../../main/node_store.cpp), [saved settings](einsatzprofile.md#3-saved-settings-and-band)). There is no export or import of a file.
- **Readable format.** The firmware has a JSON [setup protocol](../xyz-setup-protocol.md): `describe`, `read`, `validate` and `apply` with revisions, parsed on the node and specified by test fixtures. A profile file would be JSON in the form of `apply`.
- **Few versioned profiles** (decided on 2026-12-21). A node runs one of a few released profiles, not any combination of settings, so that quality assurance stays possible and every node sends the same data format. Whether one or three axes of order analysis become part of the profile is open.
- **One settings table in the code** as the only source: key, type, unit, range, default, when it takes effect, whether it is saved, and its level. Shell checks, storage, export and a generated documentation table all come from it.
- **Configuration ID.** A hash over all settings goes into INFO and every cycle result, so each recording can be traced to its configuration.

## 9. Web interface from the node (consideration)

The live view and the setup page could be served by the node over Wi-Fi. The browser computes and draws; the node delivers files and data.

- **Small:** gzip-compressed, `xyz-live.html` is about 94 KB and `xyz-setup.html` about 49 KB. Both load nothing from the internet.
- **No version drift:** page and firmware come from the same build.
- **Transport:** the setup page already separates its transport ([`xyz-setup-transport.js`](../../tools/xyz-setup-transport.js)). A WebSocket adapter fits next to Web Serial. ESP-IDF 6.0 supports WebSocket in its HTTP server (`CONFIG_HTTPD_WS_SUPPORT`).
- **No secure context over plain HTTP.** A page from `http://<node address>` can use neither Web Serial nor a service worker, so it cannot work offline like an app. HTTPS needs a self-signed certificate with browser warnings.
- **Data rate:** monitoring (about 1 KB/s) is easy; full rate (160 KB/s) is tight.
- **Access:** a page that changes settings needs at least a password or token, read-only by default or enabled only in setup mode.
- **Only with Wi-Fi on:** continuous, setup and training modes, not interval mode with sleep.

## 10. Order

1. Define the cycle result (fields, format) and agree it with the gateway.
2. Build the processing core for the PC, a replay tool and golden tests in `check.ps1`.
3. Autonomous measurement ([plan, package D](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#d-autonomous-acquisition-wi-fi-and-replay)) and an operating mode layer. Continuous mode stays the default.
4. Shadow cycles in continuous mode.
5. Interval mode with `sleep none` and `cycle now`, then light and deep sleep. The [order of the steps](interval-sequence.md) is written and tested on the PC, not connected yet.
6. Setup protocol, settings table, configuration ID.
7. Speed input (MCPWM capture), further sensors, LoRa only if it is needed. Pin facts from the [V1 carrier draft](../../hardware/v1/README.md#mcu-pin-map) (KiCad, 2026-12-18, not built):
   - **Speed:** track A on D0/GPIO1 through an inverting transistor stage (sensor high → GPIO low). Track B on D1/GPIO2 through solder bridge R33, closed by default. The [V1.1 rework](../todo/modular-sensor-pcb-v1.1.md) may use a non-inverting Schmitt-trigger buffer instead, so the input polarity is a setting.
   - **D1 alternatives:** IIS3DWB INT1 (R14) or front-end DRDY (R15) instead of track B. The firmware must keep working without INT1, as it already does with timed FIFO reads.
   - **D2/GPIO3** is a strapping pin, optional CS2 for the J2 front end, left open.
   - **I²C on D4/D5:** load front end on J2 (polled, no DRDY needed) and a TCA9536 I/O expander. P0 switches the front-end supply `VMEAS`, P1 the speed sensor supply. Both switches are off at reset: clear the output latches before setting the pins to output.
   - **SPI on D8/D9/D10** is shared by the IIS3DWB (CS on D3) and the Wio-SX1262. In interval mode measuring and sending follow each other. In continuous mode the radio needs a bus lock and short transfers, so the sensor FIFO does not overflow.
   - **Temperature:** the XIAO's ESP32-S3R8 is rated to 65 °C ambient, to 85 °C only with PSRAM ECC, which leaves less usable PSRAM. Keep PSRAM buffer sizes, and so the longest measurement window, configurable.

Steps 1 to 4 pay off even without a battery: they make training data usable and algorithm changes testable. **State on 2026-12-25:** steps 1 and 2 are drafted and in use, the agreement of the gateway owner is open. Of step 3 the autonomous measurement is built, the operating mode layer is not. Shadow cycles (step 4) run only with the bearing diagnosis on trial. Of step 5 only the order of the steps exists, not connected and without sleep. Of step 6 the setup protocol and the settings revision `configRev`, which is the configuration ID in the cycle result, are built. Of step 7 the firmware reads speed pulses on GPIO1 for the trial. The energy work packages for step 5 are in the [budget, section 7](interval-energy-budget.md#7-firmware-work-packages).

**Plan check, 2026-12-18 (history, not the present state),** before steps 1 and 2, against this page, [TODO.md](../../TODO.md), the [integration plan of 2026-12-04](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md), the [setup plan of 2026-12-16](../superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md) and the open detection and research branches:

- **Still holds:** the order, the cycle result as the common contract, one code path for all modes, and the processing core on the PC.
- **Steps 1 and 2 are drafted:** the [cycle result](zyklusergebnis.md) with its frame layout, the portable processing core in `main/`, the replay tool and golden tests in `check.ps1`. The gateway owner has not agreed the format yet.
- **Step 6 is largely done on `feature/xyz-setup`** (F1–F3 of the setup plan: one validation path, settings revisions `configRev` in two NVS slots). The cycle result's configuration ID should be that revision. Bring `feature/xyz-setup` to `main` before step 3, not after.
- **Step 3 overlaps** package D of the integration plan and F4 of the setup plan (preview and autonomous acquisition separated, an acquisition epoch per measurement start). Build it once, on top of F4. The epoch then joins the cycle result as an optional section.
- **Detection exists only on branches,** all merged into `feature/xyz-setup`: D2 health trend, D3 band values, D4 envelope, the stage A threshold replay and the stage C prototype. The cycle result reserves their fields and uses the D3 bands ([relation](zyklusergebnis.md#5-relation-to-the-open-detection-branches)).
- **New since the page was written:** the V1 carrier facts in step 7 and the PSRAM temperature limit.

## 11. Open points

- Answers from Herr Kabelitz: speed sensor datasheet, torque and load signals, runtime, fixing to the bearing housing, radio infrastructure, expected results. The project owner keeps the question list.
- **How to reach the battery target** without LoRa: send every 6th or 12th cycle, or measure less often. How late may a normal result arrive?
- Load and vibration on the same node: Rev A supports only one of them.
- Whether LoRa returns as an option, and the basis for operating it without a duty-cycle limit.
- Who computes the remaining-time forecast: CAN Edge alone or also the node.
- If LoRa returns: its receiving side (gateway, network server, reassembly of fragments) and the link to CAN Edge.
- V1 carrier ([draft](../../hardware/v1/README.md)): the J3 contact assignment, the speed sensor supply voltage and the sensor type (push-pull or open collector) wait for the speed sensor datasheet. Which load front end sits on J2 and its I²C address are open.
- Speed input polarity: inverting stage in V1, possibly a Schmitt-trigger buffer in V1.1. Decide before the capture code fixes a default.
- Ambient temperature at the bearing housing: above 65 °C the node needs PSRAM ECC and smaller buffers, which limits the window length.

## Related pages

- [Interval energy budget](interval-energy-budget.md) ([explained](interval-energy-explained.md)): the calculation behind battery life, from measured CPU times and datasheet currents
- [Order analysis and bearing diagnosis](order-analysis-design.md) ([explained](order-analysis-explained.md)): the method the cycle uses to name a damaged bearing part
- [Diagnosis demo](../diagnosis-demo.md): a 3D bearing that shows cycle results
- [Power consumption and sleep](energiesparmodus-und-sleep.md): sleep modes and how deep sleep could work
- [Detection architecture](detection-architecture.md): which tier keeps baselines, history and raw data
- [Carrier Rev A](../../hardware/v1/README.md): the board draft with speed input, external sensor head and battery input
