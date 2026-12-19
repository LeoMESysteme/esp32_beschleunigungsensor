# Deployment profiles: presets, saved settings and rail vehicles

[Project overview](../../README.md) · [Configuration](../config.md#runtime-settings) · [Shell commands](../usb-schnittstellen.md#shell-commands) · [Event detection](ereigniserkennung.md) · [Modularity](modularitaet.md) · [Baseline v2 design](baseline-v2-design.md)

The node is meant for rail vehicles first, and for stationary machines such as pumps, fans or conveyors as well. A deployment differs in sensor range, in how much the vibration varies in normal operation and in what counts as an event. Presets set all of this in one step, and the node keeps its settings and its learned band across restarts.

**In short:**

- `preset` lists the presets, `preset rail-bogie` applies one. The range and the spectrum interval take effect at the next capture, the trigger settings at the next window.
- Every change of a setting is saved in NVS at once, as a new revision. A power cut while saving leaves the complete old or the complete new settings. The learned band is saved when the monitor arms and then at most every 10 minutes. After a restart with unchanged settings the node is armed again from the first window.
- **The rail presets are starting points.** Their ranges follow the EN 61373 mounting categories; their thresholds are not yet based on recordings from a vehicle. Tune them from the first recordings at the real position.
- **The IIS3DWB covers car body and bogie, not the axle box.** Axle box shocks reach far beyond its ±16 g.

## 1. Presets

| Preset | Range | k | Quantile | Rule B `z` | Learn | Horizon | Drops | Floors rms / peak / kurtosis | Pre / post / max | Spectrum |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `machine` (default) | ±2 g | 3 | 0.99 | 4 | 1 h | 1 h | on | 0.1 / 0.5 m/s² / 6 | 2 / 2 / 30 s | 1 s |
| `rail-carbody` | ±8 g | 4 | 0.995 | off | 2 h | 24 h | off | 0.3 / 2.0 m/s² / 8 | 5 / 5 / 60 s | 10 s |
| `rail-bogie` | ±16 g | 4 | 0.995 | off | 2 h | 24 h | off | 1.0 / 10 m/s² / 10 | 3 / 3 / 60 s | 5 s |
| `rail-axlebox` | ±16 g | 5 | 0.999 | off | 2 h | 24 h | off | 3.0 / 50 m/s² / 12 | 2 / 2 / 30 s | 1 s |

All presets use the continuous learning mode and turn the impact rhythm mode off. [Impact rule B](impact-rule-firmware.md) is on with `z` = 4 for `machine`, by the owner's decision of 2026-12-18; the rail presets keep stage A until a vehicle recording shows how the rule behaves there. The values live as one table in [`main/presets.cpp`](../../main/presets.cpp). A new deployment adds a row there. What `k`, the quantile, the floors and the horizon do is explained in [event detection](ereigniserkennung.md#3-the-band-and-its-thresholds).

<details>
<summary>Why the rail presets differ from the machine preset</summary>

- **Range.** EN 61373 sorts railway equipment by mounting position: category 1 on the car body, category 2 on the bogie, category 3 on the axle. The shock test levels commonly cited for these categories are about 5 g, 30 g and 100 g. The presets take the smallest IIS3DWB range above the expected operating vibration, with headroom for shocks: ±8 g on the car body, ±16 g on the bogie. **Check these levels against the standard** before a deployment; this page has no copy of it.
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

`capture_xyz.py verify` reports the range of every recording. A recording where many samples sit at ±32767 counts has clipped.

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
- **Autonomous start:** `acquisition autostart on` opts in to a monitoring capture after restoration at the next boot. It uses a compatible saved band or starts learning. `acquisition autostart off` disables the next boot's start. While the sensor is still initialising, the start waits. If the sensor fails, is missing or the data mode is GSVmulti, the node skips the start for this boot and logs the reason on UART0 (`saved autonomous start skipped for this boot: <reason>`). A format 3 slot defaults to off and the next settings save writes format 4.
- **Rule B, format 5:** settings format 5 adds `monitor.impact_z` ([impact rule B](impact-rule-firmware.md)). A format 1 to 4 record restores it as 0, so an updated node keeps stage A until `preset machine` or `trigger impact 4` turns the rule on. Band layout 2 also saves the rule B setting, the impact cluster statistics and the longest learned runs, and applies only with the same rule B setting. A layout 1 band of older firmware applies only with rule B off. Firmware with settings format 4 reads a format 5 slot as newer, as below.
- **Way back after format 4:** firmware with settings format 3 (`feature/xyz-setup` before the saved autonomous start) reads a format 4 slot as newer. It runs on its defaults, reports `stored.problem` and refuses to save until `store forget`. Firmware up to `0203e07` is not affected, because it reads only `node/settings`.
- **When a saved band is used:** only if those settings are the same at boot. Otherwise the node learns anew and erases the saved band. `setup read` names the reason in `stored.bandProblem` (`otherRange`, `otherSettings`, `unreadable`). The band is saved with the range it was learned with. If the range changes while the band goes on, the band is not saved any more (`rangeChanged`), so a restart never loads it as a band of either range.
- **Restored band:** it arms at once. Learning continues in the background; requests for a new band wait until a full new learning time is collected, so a band from a few minutes of data cannot replace a band from hours. The band header sets state bit 32 while a restored band is in use, and `events.py check` replays the same rule.
- **Flash and the capture:** the firmware executes from PSRAM, so saving does not stall the sensor FIFO. Tested with 64 sector erases during a full-rate capture, see the [optimisation catalogue](optimierungen.md#done).
- **Wear:** a settings record is about 80 bytes, a band record about 170 bytes. At one band save every 10 minutes the 64 KB NVS partition lasts far longer than the flash's 100,000 erase cycles per sector would suggest, because NVS spreads entries over its pages.
- **Commands:** `store` shows the revision, what is saved and the last problem, `store forget` erases the namespace `node`, `node/settings` included (defaults after the next restart).

## 4. Planned: operating states and context

A rail vehicle changes its vibration with speed. One band for all speeds is either wide and insensitive or triggers at every change. The planned extension, in order:

1. **Context input.** The gateway sends the speed (from the vehicle CAN bus through CAN Edge or from GPS) over the data port, for example as `CONTEXT SPEED <km/h>`. The node records it with every window.
2. **One band per state.** States such as standstill, slow, medium and fast, with the class limits in the preset. Each state learns its own band; a state that has not learned long enough does not trigger.
3. **Speed-related features.** Wheel flats and bearing defects repeat once per wheel revolution or at a bearing frequency, both proportional to speed. Order-related features need the speed as well.
4. **Position.** With a time and position anchor, events can be matched to a place on the line: a switch that triggers on every pass is a track feature, not a vehicle fault.

The [baseline v2 design](baseline-v2-design.md#11-open-points) lists a cycle-start signal from the gateway as an open point for machines with load cycles; operating states solve the same problem for vehicles.

## 5. Open points

- Verify the EN 61373 categories and levels and record the source. EN IEC 61373 now has a 2026 edition ([research report, standards](../research/detection-improvements.md#standards-and-thresholds)); check the levels against it.
- Revisit the preset ranges after the first vehicle recordings. The research cites HS2 measuring ranges of about ±1 g on the car body and ±5.1 g on the bogie. The presets use ±8 g and ±16 g; a smaller range resolves finer steps (0.061 mg per count at ±2 g, 0.488 mg at ±16 g, [datasheet, page 5](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=5)). Choose the smallest range that does not clip the recorded peaks, and keep `presets.cpp` unchanged until then. [Research summary](fehlererkennung-verbessern.md#4-what-is-special-about-rail-vehicles)
- Recordings from a car body and a bogie, then set k, quantile and floors from them.
- Decide on a high-g sensor for the axle box, then a driver for it (see [modularity](modularitaet.md#2-target-structure)).
- Context input and per-state bands as above.
