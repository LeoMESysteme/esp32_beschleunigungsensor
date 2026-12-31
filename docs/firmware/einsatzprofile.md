# Deployment profiles: presets, saved settings and rail vehicles

[Project overview](../../README.md) · [Configuration](../config.md#runtime-settings) · [Shell commands](../usb-schnittstellen.md#shell-commands) · [Event detection](ereigniserkennung.md) · [Modularity](modularitaet.md) · [Baseline v2 design](baseline-v2-design.md)

The node is meant for rail vehicles first, and for stationary machines such as pumps, fans or conveyors as well. A deployment differs in sensor range, in how much the vibration varies in normal operation and in what counts as an event. This page leads you through the [first day on a machine](#first-day-on-a-machine) and shows which preset sets what, how the presets react to the same vibration, and what the node keeps across a restart.

**Status 2026-12-25:** four presets in the firmware. No preset is tuned with recordings from a vehicle yet.

**In short:**

- `preset` lists the presets, `preset rail-bogie` applies one. The range takes effect at the next capture, the spectrum interval and the trigger settings at the next 1 s window. (The reply of the firmware names the next capture for the spectrum too.)
- Every change of a setting is saved in NVS at once, as a new revision. A power cut while saving leaves the complete old or the complete new settings. The learned band is saved when the monitor arms and then at most every 10 minutes. After a restart with unchanged settings the node is armed again from the first window.
- **The rail presets are starting points.** Their ranges follow the EN 61373 mounting categories; their thresholds are not yet based on recordings from a vehicle. Tune them from the first recordings at the real position.
- **The IIS3DWB covers car body and bogie, not the axle box.** Axle box shocks reach far beyond its ±16 g.

## First day on a machine

From the desk to an armed node. It takes about two hours, most of it learning time.

> [!NOTE] Not tried on a real machine yet
> The commands and replies come from the firmware and the bench. The node has learned and detected on the bench only. Write down what differs.

> [!WARNING] Before you start
> Mount and unmount only while the machine stands still and is secured against starting. Keep cables away from moving parts. The bench boards are bare: no protection against water, dust or metal chips, and the processor is rated to [65 °C ambient](../../hardware/v1/README.md#the-board-in-one-minute). Metal under the board must not touch its contacts.

1. **Mount the blue sensor board.** Choose a stiff, flat place on the housing, close to the bearing you want to watch. Bond the board over its whole area. Corner screws alone or soft tape can resonate inside the measuring band ([estimate](../diagnostics/shaker-replay.md#4-mounting)). Fix the ribbon cable so that it neither pulls nor rubs. Adapter and XIAO stay beside the machine.

   Note the place, [which axis points where](../hardware/verdrahtung.md#axis-directions), speed and load.
2. **Choose the preset** from the [table below](#1-presets) on the [shell](../usb-schnittstellen.md#3-open-the-shell):

   ```text
   preset machine
   ```

   **Expected reply:** `ok preset machine, range and spectrum at the next capture`. If the machine stops regularly, add `trigger drop off`, otherwise every stop is an event. **Expected reply:** `ok trigger, takes effect at the next window`.
3. **Record one minute at full rate** while the machine runs under its highest normal load:

   ```powershell
   python scripts/capture_xyz.py record COM12 machine-check.xyz --seconds 60
   ```

   **Expected result:** a report with `"profile": "full"` and no error line. Keep this file: it is your picture of the normal state.
4. **Check the range.** [The lines for numpy](../usb-schnittstellen.md#47-turn-a-recording-into-a-table) print the largest value per axis and the samples at the limit.

   | Range | Limit, gravity included |
   | --- | --- |
   | ±2 g | 19.6 m/s² |
   | ±4 g | 39.2 m/s² |
   | ±8 g | 78.5 m/s² |
   | ±16 g | 156.9 m/s² |

   **Expected result:** no sample at the limit, and the largest value below about two thirds of it (a rule of thumb). Otherwise type `range 4`, or the next step. **Expected reply:** `ok range, takes effect at the next capture`. Then repeat step 3 with a new file name.
5. **Start the recording that the node learns from.** The node learns only while a program reads its data:

   ```powershell
   python scripts/capture_xyz.py record COM12 machine-learning.xyz --seconds 7200 --profile monitoring
   ```

6. **Start learning anew**, on the shell and **while this recording runs**:

   ```text
   baseline reset
   ```

   **Expected reply:** `ok baseline reset at the next window`.

   A few seconds later `events` shows:

   ```text
   Phase    learning
   Baseline continuous, 12 windows learned of 3600 s, …
   ```

7. **Run the machine through all its normal states** during the learning time, 1 h with `machine` and 2 h with a rail preset (then record longer than 2 h). What the node does not see now can become an event later. A fault that is present now becomes normal. If the recording breaks off, start it again: the learned windows stay until the node restarts.
8. **Check that the node is armed.** `events` shows `Phase    armed`. `store` shows `Band     saved` with a time `last at … s uptime` after the end of learning, at the latest 10 minutes later. Do not restart the node before that.
9. **Knock once** on the housing near the sensor, away from moving parts. **Expected result:** the line `Events` in the reply of `events` counts one more. On a loud machine a light knock can stay below the trigger: compare `last` with `trigger` in the reply of `baseline`.
10. **Keep a program connected** from now on, over USB or [without a PC at the node](../wifi-tcp.md#run-without-a-pc-at-the-node). When an event comes, [read it](ereigniserkennung.md#read-an-event).

**What the node will not tell you:** which part is damaged, and a fault that grows slowly, because the band [follows it](ereigniserkennung.md#4-learning-modes). Record one minute at full rate every few weeks under the same load and compare it with the file of step 3.

## 1. Presets

| Your sensor sits on … | Start with |
| --- | --- |
| a pump, fan, motor or conveyor | `machine` |
| the car body or a cabinet of a rail vehicle | `rail-carbody` |
| the bogie frame | `rail-bogie` |
| the axle box | `rail-axlebox`, for trials only |

To apply one:

1. Type `preset rail-bogie` in the [shell](../usb-schnittstellen.md#3-open-the-shell). **Expected reply:** `ok preset rail-bogie …`, for the bogie and the axle box with a warning about clipping.
2. Start a new capture, because the sensor range changes only then.
3. Type `events`. **Expected result:** phase `learning`, 7200 s of learning. After that time the phase is `armed`.

| Preset | Range | k | Quantile | Rule B `z` | Learn | Horizon | Drops | Floors rms / peak / kurtosis | Pre / post / max | Spectrum |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `machine` (default) | ±2 g | 3 | 0.99 | 4 | 1 h | 1 h | on | 0.1 / 0.5 m/s² / 6 | 2 / 2 / 30 s | 1 s |
| `rail-carbody` | ±8 g | 4 | 0.995 | off | 2 h | 24 h | off | 0.3 / 2.0 m/s² / 8 | 5 / 5 / 60 s | 10 s |
| `rail-bogie` | ±16 g | 4 | 0.995 | off | 2 h | 24 h | off | 1.0 / 10 m/s² / 10 | 3 / 3 / 60 s | 5 s |
| `rail-axlebox` | ±16 g | 5 | 0.999 | off | 2 h | 24 h | off | 3.0 / 50 m/s² / 12 | 2 / 2 / 30 s | 1 s |

`k` is the margin beyond the normal range, the quantile sets that range, and a floor is the lowest possible trigger level. All presets use the continuous learning mode and turn the impact rhythm mode off. [Impact rule B](impact-rule-firmware.md) is on with `z` = 4 for `machine`, by the decision of 2026-12-18; the rail presets keep stage A until a vehicle recording shows how the rule behaves there. The values live as one table in [`main/presets.cpp`](../../main/presets.cpp). A new deployment adds a row there. What `k`, the quantile, the floors and the horizon do is explained in [event detection](ereigniserkennung.md#3-the-band-and-its-thresholds).

![Trigger level of the four presets for the same vibration, and the raw data that an event keeps](../assets/interfaces/preset-triggers.svg)

*Computed from the preset table. On a quiet machine the floor decides, on a loud one the learned level and `k`. A line ends where the sensor range clips.*

**Example.** The peak of a channel normally reaches 2 m/s² and its spread is 10 % of that. `machine` triggers at 2.6 m/s², `rail-carbody` at 2.8 m/s², `rail-bogie` at its floor of 10 m/s² and `rail-axlebox` at its floor of 50 m/s². The same knock is an event for one preset and nothing for the other.

**A sensor on a table is not free of events.** In the 24 h test of 2026-12-11 with `machine`, a still sensor gave 12 peak events of 0.54 to 2.02 m/s² against the floor of 0.5 m/s². Their raw data show real vibration: the waveforms swing for 2 to 124 ms, most of them on several axes, none fits a single wrong sample, and no sample is missing. They fell on Friday at 19:36 and on Saturday between about 09:29 and 09:58, none in the night between. Somebody moving in the building fits; what it was is not known. A higher `trigger floor peak` hides them, but on a machine it hides weak impacts of the same size as well.

<details>
<summary>Why the rail presets differ from the machine preset</summary>

- **Range.** EN 61373 sorts railway equipment by mounting position. The presets take ±8 g on the car body and ±16 g on the bogie. The [test levels of the standard](#test-levels-of-en-61373) fit into ±8 g for category 1; for categories 2 and 3 the shocks go beyond ±16 g.
- **Drops off.** A drop is a value below the band. On a train every stop at a station would be one.
- **24 h horizon, 2 h learning.** Speed, track and load change all the time. A band over a whole service day contains all normal states, and 2 h of learning covers more of them than 1 h before the first trigger. The price: the band is wide, so the sensitivity is lower than on a steady machine. Operating states (section 4) are the real fix.
- **Higher k and quantile.** Rail vibration has heavier tails than a steady machine: switches, rail joints and curves are normal. q = 0.995 and k = 4 put the trigger further out.
- **Higher floors.** On a vehicle the floors matter less, because normal vibration is far above the sensor noise. They are set so that a quiet standstill cannot produce triggers.
- **Longer pre and post times on the car body.** Car body events such as coupling shocks or a lateral oscillation build up over seconds.
- **Spectrum every 5 or 10 s.** The Welch average then covers more segments and is steadier, and the bandwidth over Wi-Fi drops. The processing load does not change.

</details>

## 2. Sensor limits per mounting position

| Position | Typical content | IIS3DWB (±16 g, about 6 kHz bandwidth) |
| --- | --- | --- |
| Car body, cabinet | ride comfort below 20 Hz, equipment vibration up to a few hundred Hz | suitable |
| Bogie frame | bogie modes, instability (lateral, a few Hz), wheel and track excitation | suitable for operation; strong shocks may clip at 16 g |
| Axle box | wheel flats, bearing defects, shocks of tens of g and above | **not suitable**: clips. Use a high-g MEMS or IEPE sensor. The preset exists for trials and warns when applied |

`capture_xyz.py verify` reports the range of every recording. A recording where samples sit at the limit has clipped. In our recording of hard taps at ±2 g the limit was ±32,764 counts, not 32,767 ([how to count them](../usb-schnittstellen.md#47-turn-a-recording-into-a-table)).

### Test levels of EN 61373

Looked up on 2026-12-26 in public sources, because this project has no copy of the standard. The levels belong to editions before 2026; some sources do not name theirs.

| Category | Position | Shock, half sine | Functional random vibration, vertical, r.m.s. | Fits the preset? |
| --- | --- | --- | --- | --- |
| 1, class A and B | on or under the car body, or inside a cabinet there | class B: 30 m/s² vertical and lateral, 50 m/s² along the vehicle, 30 ms ([test confirmation](https://cache.industry.siemens.com/dl/files/704/109813704/att_1115950/v1/7952_202209221252364592.pdf)) | 0.75 m/s² (A, [test report](https://hafner-pneumatik.com/media/3e/84/20/1729606661/Ber2024-0075-VU_Hafner_Kramer.pdf)), 1.01 m/s² (B, test confirmation) | yes, ±8 g is 78 m/s² |
| 2 | bogie | about 300 m/s², 18 ms ([patent](https://patents.google.com/patent/US6854908B2/en), which names neither category nor axes) | about 5.5 m/s² ([paper](https://www.mdpi.com/2075-1702/13/7/613), as the level of the standard for a bogie motor) | vibration yes, shock no: ±16 g is 157 m/s² |
| 3 | axle | 1000 m/s², 6 ms ([maker's document](http://www.dicel.fr/Doc/Railway%20minmax.pdf), weak source) | 38 m/s² ([review](https://www.emerald.com/insight/content/doi/10.1108/rs-12-2023-0048/full/html)) | no: shocks clip, and random peaks of four times the r.m.s. value (152 m/s²) already fill ±16 g |

- **These are test severities, not a forecast.** The standard says how hard equipment is shaken in the laboratory. What a sensor meets in service depends on vehicle, track and position, and measured axle box vibration with worn wheels [goes beyond category 3](https://www.emerald.com/insight/content/doi/10.1108/rs-12-2023-0048/full/html). Set range and thresholds from a recording at the real position.
- **The band of the test is narrow.** The random vibration ends at 150 Hz in category 1 (up to 500 kg, test confirmation) and at 500 Hz or less in category 3, depending on the mass (review). The IIS3DWB also sees the vibration above that, so its RMS is not comparable with these numbers.
- **The 2026 edition differs.** Its foreword names new functional spectra, a new method for the long-life test and a new annex for vehicles on tyres ([preview](https://assets.vde-verlag.de/iec-normen/preview-pdf/info_iec61373%7Bed3.0%7Den.pdf)). It names no change of the shock levels. The free preview does not show the new numbers.

## 3. Saved settings and band

```mermaid
sequenceDiagram
    participant U as Shell, data port or preset
    participant S as node_store
    participant N as NVS (flash)
    participant M as monitor
    U->>S: a setting changes: one revision
    S->>N: write the inactive slot, read it back
    S->>N: switch the selection record, read it back
    S-->>U: shell: ok only once saved
    M->>S: armed, band ready
    S->>N: save band (then at most every 10 min)
    Note over S,M: restart
    N->>S: settings and band at boot
    S->>M: apply settings, queue band if it fits
    Note over U,S: changes and captures wait until here
    M->>M: first window: band armed at once
    M->>M: after a full new learning time: new band replaces it
```

- **How settings are saved:** every change that alters a value is one revision (`configRev` in [`setup read`](../xyz-setup-protocol.md#read)) and one save. The same value again saves nothing. The `store` task writes the inactive one of two slots (`node/set.a`, `node/set.b`) with length, CRC-32, revision and the last request, reads it back and only then switches the selection record `node/set.sel`, which it reads back too. A power cut at any step leaves the complete old or the complete new settings. When a write reports an error, the task reads everything again and reports what a restart would find. The shell replies `ok` only once the change is saved, otherwise `error active until the next restart, not saved: <reason>`. The data port never waits for flash: it only wakes the `store` task.
- **Older firmware:** firmware up to `0203e07` kept one record in `node/settings` (format 1 without the output, which means USB, and format 2). At the first start of newer firmware it is copied once into the slots as revision 1. `node/settings` stays unchanged, so the older firmware still starts with its settings after a way back. Once the slots exist, they win: changes made with the older firmware in between are not taken over. The node says so: the migration and every later save keep a CRC-32 of `node/settings` in `node/set.leg`, and when the old record differs at boot, `setup read` reports `stored.legacyChanged` and `store` a hint until the next saved change. Slots of firmware before this mark compare the values instead.
- **Nothing is erased on its own.** Unreadable or newer records are reported in `setup read` (`stored.boot`, `stored.problem`) and kept, and saving is blocked so that it cannot hide them; `store forget` clears them. If NVS cannot be used at all (`nvsNoFreePages`, `nvsNewVersion`), the node runs on its defaults, saves nothing and keeps the partition, Wi-Fi credentials included. Erasing it is a deliberate step with a flash tool.
- **What is saved:** trigger and learning settings, spectrum interval, SPI clock and mode, resampler, range, data port mode, the data output (USB or TCP), the autonomous boot preference and the last preset. The Wi-Fi credentials are kept separately ([Wi-Fi and TCP](../wifi-tcp.md)). The band is saved with the settings that shape it (learning time, mode, horizon, quantile, rule B, range).
- **Autonomous start:** `acquisition autostart on` opts in to a monitoring capture after restoration at the next boot. It uses a compatible saved band or starts learning. `acquisition autostart off` disables the next boot's start. While the sensor is still initialising, the start waits. If the sensor fails, is missing or the data mode is GSVmulti, the node skips the start for this boot and logs the reason on UART0 (`saved autonomous start skipped for this boot: <reason>`). If the capture of the running detection ends by an error, for example a FIFO overrun, the node starts it again after 1 s. With every further error the wait doubles, up to 60 s, and it is 1 s again once a capture has run for a minute. While a program or a preview runs a capture of its own, the node waits for its end. A program that takes no data for 5 s after its capture has ended loses its stream, so that it cannot hold up the new start. A sensor that has lost only its registers, for example after a short loss of power, is configured again at the next try. One that does not answer is tried on without success until it is back. `acquisition stop` ends this. `acquisition` on the shell counts these errors since boot and names the last reason. Checked on the board on 2026-12-26 with real FIFO overruns, caused by an SPI clock of 1 MHz: the node started again after 1, 2, 4, 8 and 16 s, and ran on once the clock was back at 5 MHz. Checked on 2026-12-31 with a test build that set the sensor back to its reset values during a capture, three times: the monitoring came back by itself each time. Data between the error and the new start is missing. A format 3 slot defaults to off, and the next settings save writes format 5.
- **Rule B, format 5:** settings format 5 adds `monitor.impact_z` ([impact rule B](impact-rule-firmware.md)). A format 1 to 4 record restores it as 0, so an updated node keeps stage A until `preset machine` or `trigger impact 4` turns the rule on. Band layout 2 also saves the rule B setting, the impact cluster statistics and the longest learned runs, and applies only with the same rule B setting. A layout 1 band of older firmware applies only with rule B off. Firmware with settings format 4 reads a format 5 slot as newer, as below.
- **Way back after format 4:** firmware with settings format 3 (before the saved autonomous start) reads a format 4 slot as newer. It runs on its defaults, reports `stored.problem` and refuses to save until `store forget`. Firmware up to `0203e07` is not affected, because it reads only `node/settings`.
- **When a saved band is used:** only if those settings are the same at boot. Otherwise the node learns anew. The unused band stays in flash until a new one replaces it or the baseline is reset. `setup read` names the reason in `stored.bandProblem` (`otherRange`, `otherSettings`, `unreadable`). The band is saved with the range it was learned with. If the range changes while the band goes on, the band is not saved any more (`rangeChanged`), so a restart never loads it as a band of either range.
- **Restored band:** it arms at once. Learning continues in the background; requests for a new band wait until a full new learning time is collected, so a band from a few minutes of data cannot replace a band from hours. The band header sets state bit 32 while a restored band is in use, and `events.py check` replays the same rule.
- **Flash and the capture:** the firmware executes from PSRAM, so saving does not stall the sensor FIFO. Tested with 64 sector erases during a full-rate capture, see the [optimisation catalogue](optimierungen.md#done).
- **Wear:** a settings record has 85 bytes, 137 with the header and checksum of its slot. A band record has 345 bytes (layout 2, with rule B). At one band save every 10 minutes the 64 KB NVS partition lasts far longer than the flash's 100,000 erase cycles per sector would suggest, because NVS spreads entries over its pages.
- **Commands:** `store` shows the revision, what is saved and the last problem, `store forget` erases the namespace `node`, `node/settings` included (defaults after the next restart).


> [!NOTE] A reset also forgets the saved band
> `baseline reset` erases the saved band within about a second, also while no capture runs. So does a new learning time, a new mode or a change of rule B while a capture runs. A restart before the new band is learned starts learning again. Checked on the board on 2026-12-24. Firmware before that date brought the old band back, armed.

## 4. Planned: operating states and context

A rail vehicle changes its vibration with speed. One band for all speeds is either wide and insensitive or triggers at every change. The planned extension, in order:

1. **Context input.** The gateway sends the speed (from the vehicle CAN bus through CAN Edge or from GPS) over the data port, for example as `CONTEXT SPEED <km/h>`. The node records it with every window.
2. **One band per state.** States such as standstill, slow, medium and fast, with the class limits in the preset. Each state learns its own band; a state that has not learned long enough does not trigger.
3. **Speed-related features.** Wheel flats and bearing defects repeat once per wheel revolution or at a bearing frequency, both proportional to speed. Order-related features need the speed as well.
4. **Position.** With a time and position anchor, events can be matched to a place on the line: a switch that triggers on every pass is a track feature, not a vehicle fault.

The [baseline v2 design](baseline-v2-design.md#11-open-points) lists a cycle-start signal from the gateway as an open point for machines with load cycles; operating states solve the same problem for vehicles.

## 5. Open points

- Check the [test levels](#test-levels-of-en-61373) against the text of EN IEC 61373:2026 before a deployment. They come from public sources on the older editions, and the 2026 edition has new random vibration spectra.
- Revisit the preset ranges after the first vehicle recordings. The research cites HS2 measuring ranges of about ±1 g on the car body and ±5.1 g on the bogie. The presets use ±8 g and ±16 g; a smaller range resolves finer steps (0.061 mg per count at ±2 g, 0.488 mg at ±16 g, [datasheet, page 5](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=5)). Choose the smallest range that does not clip the recorded peaks, and keep `presets.cpp` unchanged until then. [Research summary](fehlererkennung-verbessern.md#4-what-is-special-about-rail-vehicles)
- Recordings from a car body and a bogie, then set k, quantile and floors from them.
- Decide on a high-g sensor for the axle box, then a driver for it (see [modularity](modularitaet.md#2-target-structure)).
- Context input and per-state bands as above.
