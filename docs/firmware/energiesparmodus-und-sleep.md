# Power consumption, power saving and sleep

[Project overview](../../README.md) · [Concept](sensorknoten-konzept.md#12-open-points) · [Resources and optimisation](ressourcen-und-optimierung.md) · [Wi-Fi and TCP](../wifi-tcp.md) · [Detection architecture](detection-architecture.md)

> **Status, 2026-12-18:** the planned application now measures in intervals and sleeps in between, with a battery possibly charged by solar in a separate enclosure variant. The modes, the measurement cycle, low battery behaviour and remaining-time forecast are in [interval mode and operating modes](intervallbetrieb-und-betriebsarten.md). Nothing is implemented. The node's current has not been measured. Values marked *estimate* are calculated from datasheets and assumptions.

The question: could the node run for a long time on a battery and a solar panel, and would a power saving or sleep mode help?

**In short:**

- **Today's firmware needs about 100–130 mA at 3.7 V** (estimate), roughly 10 Wh per day. Wi-Fi and the measurement run all the time.
- **Wi-Fi is the first place to save.** Switching it on only to send would roughly halve the consumption and keep the measurement gap-free.
- **Deep sleep reaches a few mA on average, but the node measures nothing while it sleeps.** It suits slow trends and standstill. It does not suit gap-free event detection.
- **CAN Edge should change as little as possible**, because it is a central company system. Sleep logic therefore belongs in the node.
- **With mains or vehicle power, a sleep mode is not worth the effort.** Without it, a larger battery and panel may be simpler than new software.

## 1. Where the current goes

| Part | Current | Source |
| --- | ---: | --- |
| XIAO board, CPU active at 240 MHz, radio off | 61.5 mA at 3.7 V | [Seeed board datasheet, table 4-6](https://files.seeedstudio.com/wiki/XIAO/Seeed_Studio_XIAO_ESP32-S3_Series_Datasheet-26.11.3.pdf#page=48) |
| XIAO board, Wi-Fi receiving | 92.8 mA at 3.7 V | as above |
| ESP32-S3 chip, Wi-Fi transmitting | 283–340 mA peak at 3.3 V | [ESP32-S3 datasheet v2.2, table 5-7](https://www.espressif.com/sites/default/files/documentation/esp32-s3_datasheet_en.pdf#page=66) |
| XIAO board, deep sleep | about 14 µA at 3.8 V | [Qoitech measurement](https://www.qoitech.com/?p=19961) |
| IIS3DWB, measuring / power-down | 1.1 mA / 5 µA typical | [IIS3DWB datasheet, page 6](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=6) |

- **The Wi-Fi receiver never sleeps.** The firmware sets `WIFI_PS_NONE` in [`wifi_station.cpp`](../../components/wifi/wifi_station.cpp), because GSV-pico showed stalls of 3–7 s with modem sleep. Monitoring data is only about [1 KB/s](../wifi-tcp.md#monitoring-rate-over-usb-and-tcp), so the radio mostly waits.
- **The CPU is mostly idle.** Core 1 is about [19 % busy](ressourcen-und-optimierung.md#2-cpu-time-on-core-1) during a capture, core 0 even less.

## 2. Is there time to save power while measuring?

FFT, band calculation and sending are the working phases. Saving happens in the gaps between them. A capture wake comes every 7.4 ms on average. Of that, the SPI transfers take about 2.2 ms and the processing about 1.2 ms, partly in parallel. Around 4 ms or more remain, and the sensor FIFO could bridge up to 19 ms.

| Measure | Switching time (estimate) | Assessment |
| --- | --- | --- |
| Lower CPU clock in the gaps | microseconds | small gain, low risk |
| Light sleep between two FIFO reads | under 1 ms to a few ms | gain unclear, risk of FIFO overruns. Measure before considering it |
| Wi-Fi off, send in batches | seconds to reconnect | **largest gain**, for pauses of about a minute or more |
| Deep sleep | restart, plus seconds with Wi-Fi | for pauses of minutes or more |

## 3. Operating modes compared

All currents are estimates. Battery: 5 days without sun, no reserve. Panel: a dull winter day with 0.7 full-load hours and 70 % efficiency.

| Mode | Average | Battery | Panel | What is lost |
| --- | ---: | ---: | ---: | --- |
| **Today** | 100–130 mA | about 13 Ah | about 20 W | nothing |
| **Measure continuously, Wi-Fi only to send** | 45–65 mA | 5–8 Ah | 8–12 W | live view, immediate notices, constant reachability |
| **Interval:** measure 10 s every 10 min, then send | 2–3 mA | about 0.4 Ah | under 1 W | everything between the measurements, about 98 % of the time |
| **Wake on vibration** | about 1.5 mA at standstill, otherwise as continuous | depends on running time | depends on running time | start of the event, weak signals below the wake threshold |

The interval figure assumes about 8 s of Wi-Fi per contact. Waiting for an unchanged CAN Edge to reconnect adds to it ([section 6](#6-effect-on-can-edge)).

**Supply hardware.** The charger on the XIAO is set to 110 mA ([schematic](../referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf)). That cannot sustain today's consumption, so continuous operation needs an external solar charger. Most Li-ion cells must not be charged below 0 °C.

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

1. **Decide.** The node goes to sleep by itself, for example after 10 min without vibration. A machine stop is reported before sleeping, otherwise a failure looks like a normal standstill.
2. **Prepare.** Save the state, switch the sensor to wake-up detection and set the timer.
3. **Wake and check the cause.** Deep sleep ends with a restart of the firmware.
   - *Vibration:* start measuring at once, Wi-Fi only when needed.
   - *Timer:* connect, send values and battery state, sleep again.
   - *Power-on or reset:* stay awake for some minutes, so the node can always be configured or recovered.

| Wake source | Light sleep | Deep sleep |
| --- | --- | --- |
| Timer | yes | yes |
| Vibration through sensor INT1 | yes | yes |
| Wi-Fi message | yes, while the connection is kept | **no, the radio is off** |
| Plugging in USB | only with extra circuitry | only with extra circuitry, such as VBUS through a divider to a GPIO |

**Points to solve on the node:**

- **INT1.** It is wired to GPIO2, and the ESP32-S3 can wake on [GPIO 0–21](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/system/sleep_modes.html). The sensor signal must be latched until the node has read it ([AN5444, page 16](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=16)). INT1 caused the earlier [SPI faults](../diagnostics/spi-fifo-debugging.md#16-quiet-bursts-spi-clock-and-int1-runs-139-172-2026-12-09-evening), so it must be off again before the capture starts. This needs a test.
- **Memory.** RAM and PSRAM are lost, including the 26 s raw ring. Settings and the learned band are already in NVS. Small values such as a CUSUM state fit in the 8 KB of RTC memory, which survives deep sleep but not an empty battery.
- **Learning and trends.** They must treat a pause as a gap, and compare only measurements from the same operating state.
- **Clock.** The time drifts during sleep and must be set again on contact.
- **Autonomous measurement.** Today a TCP connection starts the capture. The node must measure without a client before any of this works. That is useful without a battery too ([plan, package D](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#d-autonomous-acquisition-wi-fi-and-replay)).

## 6. Effect on CAN Edge

Reviewed at [PR #3](https://ds1515.me-systeme.de/m.ziebura/can_edge/pulls/3), commit `f2f06ba`, which is not merged yet. CAN Edge cannot wake a node from deep sleep, so contact always starts with the node waking up.

**Preferred: no change beyond PR #3.** The node wakes, switches Wi-Fi on and waits. CAN Edge retries the connection with a backoff of at most 30 s. The node then sends current values and sleeps again. Settings are changed directly on the node, by USB or a later setup panel. This has limits:

- CAN Edge shows a sleeping node as degraded. A real failure is only visible as data missing for longer than expected, for example with a rule in Grafana.
- Buffered data would get a wrong time, because CAN Edge estimates it from the reception.
- The node waits up to about 35 s for the connection. With hourly contact this adds about 0.5–1 mA on average (estimate).

**Possible later additions**, with line counts including tests, estimated against PR #3 (about 1,500 lines):

| Step | Content | Size |
| --- | --- | --- |
| 1. Understand sleep | state "asleep until …", overdue notice, faster retries around the expected wake-up | 150–300 lines |
| 2. Accept buffered data | real sample times, gaps, no duplicates. Needs device and session IDs from the node | 300–600 lines |
| 3. Command mailbox | store commands, deliver on contact, acknowledgement, expiry, authentication | 500–1,000 lines |

- Step 3 is currently **not intended**. CAN Edge reads devices and sends them no application commands; changing that is a decision for its maintainer.
- Continuous measurement with batched sending needs step 2, even without deep sleep.
- CAN Edge has a sleep mode of its own, in which the Raspberry Pi runs only in time windows. If both slept, their windows would have to match.

## 7. Recommendation by site

| Situation | Suggestion |
| --- | --- |
| Power available (machine, vehicle supply) | no sleep mode |
| No power, room for a panel | start without sleep: about 20 W panel and 13 Ah battery plus reserve |
| No power, little room, slow trends are enough | deep sleep in intervals, CAN Edge unchanged |
| No power, little room, every event counts | measure continuously and send in batches. Most effort, needs CAN Edge step 2 |

## 8. Before a decision

1. **Clarify the supply** at the planned mounting positions. This decides whether the topic matters at all.
2. **Measure the current** at the battery input without USB: Wi-Fi connected, Wi-Fi off, and deep sleep.
3. **Make the node measure without a client.** It is needed independently of the battery question.
4. Only then, if still wanted, build a small prototype that sleeps, wakes by timer or vibration and reports the cause. It would show the current, the wake-up time and the INT1 behaviour.
