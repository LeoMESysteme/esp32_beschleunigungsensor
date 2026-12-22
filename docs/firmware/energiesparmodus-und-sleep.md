# Power consumption, power saving and sleep

[Project overview](../../README.md) · [Interval mode and operating modes](intervallbetrieb-und-betriebsarten.md) · [Interval energy, explained](interval-energy-explained.md) · [Resources and optimisation](ressourcen-und-optimierung.md) · [Wi-Fi and TCP](../wifi-tcp.md) · [Carrier Rev A](../../hardware/v1/README.md)

> **Status, 2026-12-22: considerations, nothing implemented.** The firmware in `main` has no sleep mode and keeps Wi-Fi fully on. **The node's current has not been measured.** Values marked *estimate* are calculated from datasheets and assumptions. The planned application is [interval mode](intervallbetrieb-und-betriebsarten.md); its battery life has [its own page](interval-energy-explained.md).

This page answers two questions: what the node draws when it measures **continuously**, as today, and how **sleep** would work on this hardware, with its wake sources, its traps and its effect on CAN Edge.

**In short:**

- **Today's firmware needs about 100–130 mA at 3.7 V** (*estimate*), roughly 10 Wh per day. A 7 Ah battery would last two days. Wi-Fi and the measurement run all the time.
- **In continuous mode Wi-Fi is the first place to save.** Switching it on only to send would roughly halve the consumption and keep the measurement gap-free.
- **Deep sleep brings the average to 0.5–2 mA at a 10 min interval, but the node measures nothing while it sleeps.** It suits slow trends and standstill. It does not suit gap-free event detection.
- **Wake on vibration does not work on carrier Rev A as drawn**, because its sensor cable has no interrupt wire. The timer remains.
- **With mains or vehicle power, a sleep mode is not worth the effort.**

## 1. Where the current goes

| Part | Current | Source | Status |
| --- | ---: | --- | --- |
| XIAO board, Wi-Fi active | 100 mA | [Seeed wiki](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/#specification) | verified, workload not stated |
| ESP32-S3 chip at 240 MHz, one core busy, radio off | 66 mA at 3.3 V | [datasheet table 5-9](interval-energy-sources.md#esp32-s3-chip) | verified |
| ESP32-S3 chip, Wi-Fi transmitting | 283–340 mA peak at 3.3 V | [datasheet table 5-7](interval-energy-sources.md#esp32-s3-chip) | verified |
| XIAO board, deep sleep / light sleep | 14 µA / 2 mA at 3.8 V | Seeed wiki | verified, conditions partly not stated |
| IIS3DWB, measuring / power-down | 1.1 mA / 5 µA typical | [IIS3DWB datasheet, page 6](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=6) | verified |
| Supply of carrier Rev A | about 30 µA all the time | [source values](interval-energy-sources.md#carrier-and-battery-hardware) | datasheet values, not measured |

An earlier version of this page quoted 61.5 mA (240 MHz, radio off) and 92.8 mA (Wi-Fi receiving) from the [Seeed board datasheet, table 4-6](https://files.seeedstudio.com/wiki/XIAO/Seeed_Studio_XIAO_ESP32-S3_Series_Datasheet-26.11.3.pdf#page=48). These two could not be checked and are not used in the energy model. The estimate of 100–130 mA rests on them; the verified board figure of 100 mA with Wi-Fi active is at its lower end.

- **The Wi-Fi receiver never sleeps.** The firmware sets `WIFI_PS_NONE` in [`wifi_station.cpp`](../../components/wifi/wifi_station.cpp), because GSV-pico showed stalls of 3–7 s with modem sleep. Monitoring data is only about [1 KB/s](../wifi-tcp.md#monitoring-rate-over-usb-and-tcp), so the radio mostly waits.
- **The CPU is mostly idle.** Core 1 is about [19 to 23 % busy](ressourcen-und-optimierung.md#2-cpu-time-on-core-1) during a capture, core 0 even less.

## 2. Is there time to save power while measuring?

FFT, band calculation and sending are the working phases. Saving happens in the gaps between them. In continuous mode a capture wake comes every 7.4 ms on average. Of that, the SPI transfers take about 2.2 ms and the processing about 1.2 ms, partly in parallel. Around 4 ms or more remain, and the sensor FIFO could bridge up to 19 ms.

| Measure | Switching time (estimate) | Assessment |
| --- | --- | --- |
| Lower CPU clock in the gaps | microseconds | small gain, low risk |
| Light sleep between two FIFO reads | under 1 ms to a few ms | with Wi-Fi on the gain is unclear. In interval mode, where the radio is off while recording, it is the **largest single saving** of the model ([work package WP4](interval-energy-budget.md#7-firmware-work-packages)). Risk of FIFO overruns, so measure first |
| Wi-Fi off, send in batches | seconds to reconnect | **largest gain in continuous mode**, for pauses of about a minute or more |
| Deep sleep | restart, plus seconds with Wi-Fi | for pauses of minutes or more |

## 3. Operating modes compared

All currents are estimates. Battery: 5 days without sun, no reserve. Panel: a dull winter day with 0.7 full-load hours and 70 % efficiency.

| Mode | Average | Battery | Panel | What is lost |
| --- | ---: | ---: | ---: | --- |
| **Today** | 100–130 mA | about 13 Ah | about 20 W | nothing |
| **Measure continuously, Wi-Fi only to send** | 45–65 mA | 5–8 Ah | 8–12 W | live view, immediate notices, constant reachability |
| **Interval:** measure 10.65 s every 10 min, then send | 1.9 mA, tuned 0.5–1.0 mA | about 0.2 Ah | under 1 W | everything between the measurements, about 98 % of the time |
| **Wake on vibration** (not on carrier Rev A) | about 1.5 mA at standstill, otherwise as continuous | depends on running time | depends on running time | start of the event, weak signals below the wake threshold |

The interval figures come from the [energy model](interval-energy-budget.md#3-runtime-per-battery-interval-and-radio) with 3 s of Wi-Fi per contact. Waiting for an unchanged CAN Edge to reconnect multiplies them ([section 6](#6-effect-on-can-edge)).

**Supply hardware.** The charger on the XIAO is set to 110 mA ([schematic](../referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf)). That cannot sustain today's consumption, so continuous operation on a battery needs an external solar charger. Carrier Rev A does not use the XIAO's charger: its battery is external and is not charged by the node. Most Li-ion cells must not be charged below 0 °C.

## 4. Which detection tolerates pauses

| Function | Wi-Fi only when needed | Deep sleep with gaps |
| --- | --- | --- |
| Setup, live view, learning run | no | no, the node must stay awake and reachable |
| Acute event, machine stop | yes, the notice arrives some seconds later | only at standstill. Events during a pause are lost |
| Impact rhythm | yes | no, a pause looks like missing impacts |
| Slow wear (planned EWMA and CUSUM) | yes | yes, the values change slowly |
| Early bearing damage (planned control clips) | yes | yes: wake, record a clip, evaluate, sleep |
| Operating state from vibration | yes | partly, transitions during a pause are missed |

Raw clips are expensive to send: 10 s of native XYZ data are about 1.6 MB, or about 8 s at the full TCP rate. A battery node should mostly send features and only a few clips.

## 5. How deep sleep could work

In [interval mode](intervallbetrieb-und-betriebsarten.md#3-the-measurement-cycle), the planned application, the node sleeps after every cycle. The steps below also cover an older idea, a node that measures continuously and sleeps when the machine stands still.

1. **Decide.** In interval mode the node sleeps when the cycle is done. With standstill detection it sleeps, for example, after 10 min without vibration. A machine stop is reported before sleeping, otherwise a failure looks like a normal standstill.
2. **Prepare.** Save the state, switch the sensor to power-down (or to wake-up detection if INT1 is wired) and set the timer. Switch off the user LED and every supply that is not needed.
3. **Wake and check the cause.** Deep sleep ends with a restart of the firmware.
   - *Vibration* (only with an INT1 wire): start measuring at once, Wi-Fi only when needed.
   - *Timer:* in interval mode measure, compute, connect if a transmission is due, send, sleep again. At a detected standstill only report the battery state.
   - *Power-on or reset:* stay awake for some minutes, so the node can always be configured or recovered.

| Wake source | Light sleep | Deep sleep |
| --- | --- | --- |
| Timer | yes | yes |
| Vibration through sensor INT1 | yes | yes, on the bench wiring. **Not on carrier Rev A:** its six-wire sensor cable has no interrupt line |
| Wi-Fi message | yes, while the connection is kept | **no, the radio is off** |
| Plugging in USB | only with extra circuitry | only with extra circuitry, such as VBUS through a divider to a GPIO |

**Points to solve on the node:**

- **INT1.** On the bench it is wired to GPIO2 (on Rev A this pin is speed channel B), and the ESP32-S3 can wake on [GPIO 0–21](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/system/sleep_modes.html). The sensor signal must be latched until the node has read it ([AN5444, page 16](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=16)). INT1 caused the earlier [SPI faults](../diagnostics/spi-fifo-debugging.md#16-quiet-bursts-spi-clock-and-int1-runs-139-172-2026-12-09-evening), so it must be off again before the capture starts. This needs a test.
- **Memory.** RAM and PSRAM are lost, including the 26 s raw ring. Carrier Rev A has an SD NAND that could keep recordings; the firmware does not support it yet. Settings and the learned band are already in NVS. Small values such as a CUSUM state fit in the 8 KB of RTC memory, which survives deep sleep but not an empty battery.
- **Learning and trends.** They must treat a pause as a gap, and compare only measurements from the same operating state.
- **Clock.** The time drifts during sleep and must be set again on contact.
- **Autonomous measurement.** Today a TCP connection starts the capture. The node must measure without a client before any of this works. That is useful without a battery too ([plan, package D](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#d-autonomous-acquisition-wi-fi-and-replay)).

## 6. Effect on CAN Edge

Reviewed at [PR #3](https://ds1515.me-systeme.de/m.ziebura/can_edge/pulls/3), commit `f2f06ba`, an open pull request at the time of the review (December 2026). CAN Edge cannot wake a node from deep sleep, so contact always starts with the node waking up.

**Preferred: no change beyond PR #3.** The node wakes, switches Wi-Fi on and waits. CAN Edge retries the connection with a backoff of at most 30 s. The node then sends current values and sleeps again. Settings are changed directly on the node, by USB or a later setup panel. This has limits:

- CAN Edge shows a sleeping node as degraded. A real failure is only visible as data missing for longer than expected, for example with a rule in Grafana.
- Buffered data would get a wrong time, because CAN Edge estimates it from the reception.
- The node waits up to about 35 s for the connection. A 32 s wait with the radio fully on costs 0.91 mAh. With hourly contact this adds about 0.9 mA on average, with contact every 10 min 5.5 mA (*model*). Waiting in Wi-Fi power save would cost about a fortieth, but needs its own test.

**Possible later additions**, with line counts including tests, estimated against PR #3 (about 1,500 lines):

| Step | Content | Size |
| --- | --- | --- |
| 1. Understand sleep | state "asleep until …", overdue notice, faster retries around the expected wake-up | 150–300 lines |
| 2. Accept buffered data | real sample times, gaps, no duplicates. Needs device and session IDs from the node | 300–600 lines |
| 3. Command mailbox | store commands, deliver on contact, acknowledgement, expiry, authentication | 500–1,000 lines |

- Step 3 was not intended when this was written, because CAN Edge sends devices no application commands. Since 2026-12-21 a return channel for configuration, approvals and updates over Wi-Fi is wanted; how much CAN Edge has to change is open ([detection architecture](../research/detection-architecture-review.md#6-recommended-decision)).
- Continuous measurement with batched sending needs step 2, even without deep sleep.
- CAN Edge has a sleep mode of its own, in which the Raspberry Pi runs only in time windows. If both slept, their windows would have to match.

## 7. Recommendation by site

| Situation | Suggestion |
| --- | --- |
| Power available (machine, vehicle supply) | no sleep mode |
| No power, room for a panel | start without sleep: about 20 W panel and 13 Ah battery plus reserve (*estimate*) |
| No power, little room, slow trends are enough | [interval mode](intervallbetrieb-und-betriebsarten.md) with deep sleep, the planned application |
| No power, little room, every event counts | measure continuously and send in batches. Most effort, needs CAN Edge step 2 |

<a id="8-before-a-decision"></a>

## 8. Next steps

1. **Measure the current** at the battery input without USB: Wi-Fi connected, Wi-Fi off, and deep sleep. The [measurement protocol](interval-energy-budget.md#6-measurement-protocol) lists the steps; [resources](ressourcen-und-optimierung.md#power-measurement-open) has the list for continuous mode.
2. **Make the node measure without a client.** Interval mode needs it, and it is useful without a battery too.
3. **Build a small prototype** that sleeps, wakes by timer and reports the cause. It shows the sleep current and the wake-up time, the two numbers every battery figure depends on.
4. **Clarify the supply** at each planned mounting position. It decides which row of section 7 applies.

## Related pages

- [Interval mode and operating modes](intervallbetrieb-und-betriebsarten.md): the planned application
- [Interval energy, explained](interval-energy-explained.md): battery life, savings and the target of one year
- [Source values](interval-energy-sources.md): every current with its document and page
- [Detection architecture](detection-architecture.md): which tier keeps which data
