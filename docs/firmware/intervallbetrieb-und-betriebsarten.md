# Interval mode and operating modes

[Project overview](../../README.md) · [Power consumption and sleep](energiesparmodus-und-sleep.md) · [Modularity](modularitaet.md) · [Detection architecture](detection-architecture.md) · [Improving fault detection](fehlererkennung-verbessern.md) · [Board review](../todo/modular-sensor-pcb-review.md)

> **Status, 2026-12-18: concept.** The application was agreed with Herr Kabelitz on 2026-12-18. Only the [cycle result](zyklusergebnis.md) draft and the processing core on the PC (steps 1 and 2) exist; the rest is not implemented. Values marked *estimate* are calculated, not measured.

The planned application measures in intervals and sleeps in between. The node gets a speed, load and torque input and diagnoses bearing faults itself. Continuous measurement stays for bench setups and training runs.

> [!NOTE]
> **In short**
>
> - **One firmware, several operating modes.** Only the sequence differs: when to measure, send and sleep. All modes compute with the same code.
> - **The cycle result is the common contract.** Every mode produces it with the same function. Learning and trends use only cycle results.
> - **Measuring is cheap, connecting is expensive.** A longer measurement window costs little energy; waiting for a Wi-Fi connection costs most.
> - **No real-time limit in interval mode.** The node records into PSRAM first and computes afterwards, so heavier methods such as envelope analysis and order tracking fit on the node.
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
| Battery operation with about 7 Ah, possibly charged by solar | Separate enclosure variant. The first carrier board is USB powered and has no battery ([board review](../todo/modular-sensor-pcb-review.md), [V1 CAD draft](../../hardware/v1/README.md)) |
| Node on the stationary bearing housing of a machine shaft, speed sensor elsewhere on a cable with a 5-pin connector | Vibration, speed and load on the same node at the same time. The speed sensor is not available yet; the carrier's J3 keeps every contact configurable |
| Speed, load and torque input | Bearing diagnosis on the node: fault frequencies from speed, baseline per operating state |
| Send over USB, Wi-Fi or LoRa | Data in tiers, see [section 6](#6-data-tiers-and-transmission) |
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
4. **Compute** from PSRAM without time pressure: RMS, peak, crest, kurtosis, band energies, envelope spectrum, bearing fault frequencies from geometry and speed, order spectrum. Compare with the baseline of the same operating state.
5. **Send** the cycle result. Raw data only as described in [section 6](#6-data-tiers-and-transmission).
6. **Sleep:** save the state in RTC memory or NVS, power down the sensor and the encoder supply, optionally shorten the interval when indicators rise.

| Limit | Value | Consequence |
| --- | --- | --- |
| PSRAM | 160 KB/s for XYZ, about 5 MB free → about 30 s | One axis: about 90 s |
| Frequency resolution | Δf = 1/T, 10 s → 0.1 Hz | The rest of the window goes into averaging |
| Steady speed | 1 % speed change smears a 90 Hz line by about 1 Hz | Varying speed needs order analysis |
| Sensor | ±16 g, useful up to about 6 kHz | Early faults ringing at 10–30 kHz are out of reach of a MEMS sensor |

## 4. Avoiding drift between the modes

- **One code path.** Interval mode records N seconds and then feeds the same blocks through `processing::feed()`. There is no separate interval algorithm.
- **Shadow cycles.** In continuous mode the node cuts a window from the raw ring every X minutes and computes the cycle result on core 0 at low priority. A training run then delivers both the raw data and exactly the results a battery node would have sent.
- **The cycle result** holds time, operating state, features, bands, bearing indicators, verdict and the configuration ID.
- **Processing core on the PC.** The same C++ source is also built for the PC as a development tool. A replay tool feeds recordings through it, so parameters can be tuned on training data without a board, and Python research calls it instead of re-implementing algorithms. On the node nothing changes: the ESP computes everything. [Modularity, target structure](modularitaet.md#2-target-structure)
- **Golden tests.** Selected recordings with their expected results run in `scripts/check.ps1` and CI. Since 2026-12-18 `check.ps1` runs the C++ host tests and the [golden replays](zyklusergebnis.md#7-processing-core-and-replay-on-the-pc); CI and the Python tests do not yet.
- **No long-lived branch.** Interval mode lands in `main` in small steps, off by default.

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

- **Raw data on suspicion.** The node repeats the measurement at a shorter interval first, then keeps the clip in the `storage` partition (1.9 MB, [partitions.csv](../../partitions.csv)), because PSRAM is lost in deep sleep. Regular control clips provide healthy references.
- **The envelope is the lever.** The bearing information lies in the fault frequencies, a few to some hundred Hz. After demodulation the 1–5 kHz carrier is not needed: about 2 KB/s instead of 160 KB/s. The demodulation band cannot be changed afterwards.
- **LoRa without a duty-cycle limit** (project statement, basis to be documented). SF7 at 125 kHz sends 222 bytes in about 0.37 s. *Estimate:* a status costs about 0.01 mAh, an 8 KB clip about 0.4 mAh, a full raw clip about 7,200 packets, 45 min of airtime and 75 mAh. SF12 costs about 8 times more. Fragments need a clip ID, a fragment number and a CRC, and missing ones must be requested again.
- **Wi-Fi** carries a full raw clip in about 12 s including the connection, about 0.4 mAh (*estimate*). Wi-Fi and LoRa never transmit at the same time.
- **Piggyback.** Each cycle sends some fragments of a waiting clip with its status. The node announces a clip; the receiving side decides whether to fetch it over LoRa, drop it or ask for Wi-Fi at the next cycle.

## 7. Energy, low battery and remaining time

*Estimates* at 3.7 V: measuring 10 s at about 65 mA, computing 2 s, Wi-Fi 3 s at about 120 mA, sleeping at 20–50 µA. One cycle costs about 0.32 mAh.

| Interval | Average |
| --- | ---: |
| 10 min | about 2 mA |
| 1 h | about 0.35 mA |
| 1 h, 35 s waiting for CAN Edge to connect | about 1.3 mA |

With the planned 7 Ah battery this gives roughly 5 months at 10 min and over 2 years at 1 h, before self-discharge, cold and raw clips (*estimate*). The speed sensor's supply is not included: many industrial sensors need 10–30 V and some mA, so it must be off between measurements.

![Runtime on 7 Ah from 5 to 120 min. At 10, 30 and 60 min: tuned LoRa SF7 406, 908 and 1332 days; tuned Wi-Fi 219, 552 and 897; baseline LoRa SF7 155, 410 and 698; baseline Wi-Fi 126, 339 and 592; baseline Wi-Fi with a 32 s wait 33, 97 and 186 days.](figures/interval-energy/runtime-vs-interval.svg)

*Battery life against the interval from the later [interval energy budget](interval-energy-budget.md) of 2026-12-18, which refines the estimate above with self-discharge and the usable share of the cell: a direct port of today's firmware with Wi-Fi lasts about 4 months at 10 min and 15–19 months at 1 h. [Explained with figures](interval-energy-explained.md)*

- **Low battery behaviour is configurable:** thresholds, a longer interval, no raw data, and a last message before pausing until the battery is charged. Example defaults: below 30 % longer interval and no clips, below 15 % last message and pause.
- **Remaining time.** The node reports the state of charge and the energy per cycle with every status. CAN Edge forecasts from the trend and the solar yield of the last days when the node will stop. Whether the node also sends its own estimate is open.
- **Silent failure.** CAN Edge flags a low battery and a missing expected report.
- **Hardware for the battery variant:** a solar charger with a temperature sensor (the XIAO's charger has none and charges at only 110 mA) and a fuel gauge on I²C.

## 8. Configuration

| Level | Content | Where |
| --- | --- | --- |
| Setup | Board, pins, connected sensors and inputs | Board definition and Kconfig; the sensor is recognised at boot |
| Application | Operating mode, interval, window length, features, outputs, running condition, low battery behaviour | NVS, presets |
| Measuring point | Bearing geometry, pulses per revolution, limits, baseline per operating state | NVS |

- **Today** the settings are one packed binary record in NVS with a layout tag ([node_store.cpp](../../main/node_store.cpp), [saved settings](einsatzprofile.md#3-saved-settings-and-band)). There is no export or import.
- **Readable format.** The branch `feature/xyz-setup` has a JSON setup protocol: `describe`, `read`, `validate` and `apply` with revisions, parsed on the node and specified by test fixtures. A profile file would be JSON in the form of `apply`. Bring it to `main` before other configuration paths appear.
- **One settings table in the code** as the only source: key, type, unit, range, default, when it takes effect, whether it is saved, and its level. Shell checks, storage, export and a generated documentation table all come from it.
- **Configuration ID.** A hash over all settings goes into INFO and every cycle result, so each recording can be traced to its configuration.

## 9. Web interface from the node (consideration)

The live view and the setup page could be served by the node over Wi-Fi. The browser computes and draws; the node delivers files and data.

- **Small:** gzip-compressed, `xyz-live.html` is about 94 KB and `xyz-setup.html` about 43 KB. Both load nothing from the internet.
- **No version drift:** page and firmware come from the same build.
- **Transport:** the setup page already separates its transport (`xyz-setup-transport.js` on `feature/xyz-setup`). A WebSocket adapter fits next to Web Serial. ESP-IDF 6.0 supports WebSocket in its HTTP server (`CONFIG_HTTPD_WS_SUPPORT`).
- **No secure context over plain HTTP.** A page from `http://<node address>` can use neither Web Serial nor a service worker, so it cannot work offline like an app. HTTPS needs a self-signed certificate with browser warnings.
- **Data rate:** monitoring (about 1 KB/s) is easy; full rate (160 KB/s) is tight.
- **Access:** a page that changes settings needs at least a password or token, read-only by default or enabled only in setup mode.
- **Only with Wi-Fi on:** continuous, setup and training modes, not interval mode with sleep.

## 10. Order

1. Define the cycle result (fields, format) and agree it with the gateway.
2. Build the processing core for the PC, a replay tool and golden tests in `check.ps1`.
3. Autonomous measurement ([plan, package D](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#d-autonomous-acquisition-wi-fi-and-replay)) and an operating mode layer. Continuous mode stays the default.
4. Shadow cycles in continuous mode.
5. Interval mode with `sleep none` and `cycle now`, then light and deep sleep.
6. Setup protocol in `main`, settings table, configuration ID.
7. Speed input (MCPWM capture), LoRa output, further sensors. Pin facts from the [V1 carrier draft](../../hardware/v1/README.md#mcu-pin-map) (KiCad, 2026-12-18, not built):
   - **Speed:** track A on D0/GPIO1 through an inverting transistor stage (sensor high → GPIO low). Track B on D1/GPIO2 through solder bridge R33, closed by default. The [V1.1 rework](../todo/modular-sensor-pcb-v1.1.md) may use a non-inverting Schmitt-trigger buffer instead, so the input polarity is a setting.
   - **D1 alternatives:** IIS3DWB INT1 (R14) or front-end DRDY (R15) instead of track B. The firmware must keep working without INT1, as `main` already does with timed FIFO reads.
   - **D2/GPIO3** is a strapping pin, optional CS2 for the J2 front end, left open.
   - **I²C on D4/D5:** load front end on J2 (polled, no DRDY needed) and a TCA9536 I/O expander. P0 switches the front-end supply `VMEAS`, P1 the speed sensor supply. Both switches are off at reset: clear the output latches before setting the pins to output.
   - **SPI on D8/D9/D10** is shared by the IIS3DWB (CS on D3) and the Wio-SX1262. In interval mode measuring and sending follow each other. In continuous mode the radio needs a bus lock and short transfers, so the sensor FIFO does not overflow.
   - **Temperature:** the XIAO's ESP32-S3R8 is rated to 65 °C ambient, to 85 °C only with PSRAM ECC, which leaves less usable PSRAM. Keep PSRAM buffer sizes, and so the longest measurement window, configurable.

Steps 1 to 4 pay off even without a battery: they make training data usable and algorithm changes testable.

**Plan check, 2026-12-18,** before steps 1 and 2, against this page, [TODO.md](../../TODO.md), the [integration plan of 2026-12-04](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md), the [setup plan of 2026-12-16](../superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md) and the open detection and research branches:

- **Still holds:** the order, the cycle result as the common contract, one code path for all modes, and the processing core on the PC.
- **Steps 1 and 2 are drafted:** the [cycle result](zyklusergebnis.md) with its frame layout, the portable processing core in `main/`, the replay tool and golden tests in `check.ps1`. The gateway owner has not agreed the format yet.
- **Step 6 is largely done on `feature/xyz-setup`** (F1–F3 of the setup plan: one validation path, settings revisions `configRev` in two NVS slots). The cycle result's configuration ID should be that revision. Bring `feature/xyz-setup` to `main` before step 3, not after.
- **Step 3 overlaps** package D of the integration plan and F4 of the setup plan (preview and autonomous acquisition separated, an acquisition epoch per measurement start). Build it once, on top of F4. The epoch then joins the cycle result as an optional section.
- **Detection exists only on branches,** all merged into `feature/xyz-setup`: D2 health trend, D3 band values, D4 envelope, the stage A threshold replay and the stage C prototype. The cycle result reserves their fields and uses the D3 bands ([relation](zyklusergebnis.md#5-relation-to-the-open-detection-branches)).
- **New since the page was written:** the V1 carrier facts in step 7 and the PSRAM temperature limit.

## 11. Open points

- Answers from Herr Kabelitz: speed sensor datasheet, torque and load signals, runtime, fixing to the bearing housing, radio infrastructure, expected results. The project owner keeps the question list.
- The basis for operating LoRa without a duty-cycle limit.
- Who computes the remaining-time forecast: CAN Edge alone or also the node.
- Receiving side for LoRa (gateway, network server, reassembly of fragments) and its link to CAN Edge.
- V1 carrier ([draft](../../hardware/v1/README.md)): the J3 contact assignment, the speed sensor supply voltage and the sensor type (push-pull or open collector) wait for the speed sensor datasheet. Which load front end sits on J2 and its I²C address are open.
- Speed input polarity: inverting stage in V1, possibly a Schmitt-trigger buffer in V1.1. Decide before the capture code fixes a default.
- Ambient temperature at the bearing housing: above 65 °C the node needs PSRAM ECC and smaller buffers, which limits the window length.

## Related pages

- [Interval energy budget](interval-energy-budget.md) ([explained](interval-energy-explained.md)): the measured CPU times and datasheet currents behind battery life
- [Order analysis and bearing diagnosis](order-analysis-design.md) ([explained](order-analysis-explained.md)): the method the cycle uses to name a damaged bearing part
- [Diagnosis demo](../diagnosis-demo.md): a 3D bearing that shows cycle results
- [Power consumption and sleep](energiesparmodus-und-sleep.md): sleep modes and how deep sleep could work
- [Detection architecture](detection-architecture.md): which tier keeps baselines, history and raw data
- [V1 sensor node PCB](../../hardware/v1/README.md): the carrier with speed input, load port and LoRa radio
