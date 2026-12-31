# Modularity: how the firmware is built and how it should grow

[Project overview](../../README.md) · [Optimisation catalogue](optimierungen.md) · [Deployment profiles](einsatzprofile.md) · [Data path and processing](datenpfad-und-verarbeitung.md) · [Concept](sensorknoten-konzept.md)

The node should stay easy to adapt: another vibration sensor, a slow sensor such as one for air quality, more data in the protocol, or a new mounting position. This page shows how the firmware is divided into modules, how far that supports such changes today, and what to build next.

**Status 2026-12-25:** section 1 describes the present code. Section 2 is a target, nothing of it is built. [Section 4](#4-implemented) lists the steps that are done.

**In short:**

- **Output, settings and commands are cleanly separated.** They read results through narrow interfaces, and nothing in the signal chain knows about USB, Wi-Fi or the shell.
- **The signal chain is one unit.** Driver, capture, processing and monitor include each other's headers. You cannot build or test one of them alone.
- **The sensor is hard-wired.** Three axes, 6 bytes per sample, 26.667 kHz and the 3/8 resampler run through the whole chain. A second sensor type needs a sensor interface and a channel description.
- **Configuration is open:** presets, a selectable range and settings saved in flash need no code change.
- **More modularity costs little if the hot loops stay typed.** An interface call per block (417 per second) is free. A virtual call per sample would cost measurable CPU time.

## 1. Today's structure

![Dependency matrix of the 57 firmware modules with 145 dependencies. 23 marks point back up: most of them around the settings, which the data port, the signal chain and the monitor use, the others inside the signal chain and the cycle result.](../assets/module-map.svg)

How to read it: pick a module on the left. Every mark in its row is a module it uses, named by the number of the column. A blue mark points to a layer below or to a neighbour. An orange mark points back up, so the two modules depend on each other. The figure is generated from the `#include` lines.

| Module | Job | Interface | Sensor-specific? |
| --- | --- | --- | --- |
| [`iis3dwb`](../../main/iis3dwb.cpp) | SPI, registers, FIFO burst | `init`, `start_burst`, `finish_burst`, `set_range`, `set_clock` | yes, by design |
| [`xyz_capture`](../../main/xyz_capture.cpp) | FIFO timing, raw ring, load figures | `start`, `stop`, `front`/`pop`, `snapshot` | yes: 3 axes, 6 bytes, 64-sample blocks, nominal rate |
| [`processing`](../../main/processing.cpp), [`spectrum`](../../main/spectrum.cpp) | 10 kHz resampler, window statistics, spectrum | `reset`, `feed`, `front`/`pop`, `spectrum_front` | partly: the 3/8 ratio and the taps assume 26.667 kHz, 3 axes |
| [`monitor`](../../main/monitor.cpp), [`monitor_learned_set`](../../main/monitor_learned_set.cpp), [`impact_rhythm`](../../main/impact_rhythm.cpp) | Learned band, triggers, events, event raw ring | `window`, `push`, `status`, `settings`, `event_front` | partly: 9 channels = 3 axes × 3 features, raw ring in counts |
| [`frame_builder`](../../main/frame_builder.cpp), [`frames`](../../main/frames.hpp) | Frame format v1 with CRC | one method per frame type | partly: STATS and EVENT have fixed X/Y/Z fields |
| [`data_stream`](../../main/data_stream.cpp), [`gsvmulti_stream`](../../main/gsvmulti_stream.cpp) | Session, frame order, output mode | `control`, `run` | GSVmulti formats three axes |
| [`shell`](../../main/shell.cpp), [`shell_commands`](../../main/shell_commands.cpp) | Line input, commands and replies | `Session::execute` | commands `spi` and `range` |
| [`transport`](../../main/transport.hpp), [`usb_cdc`](../../main/usb_cdc.cpp), [`tcp_port`](../../main/tcp_port.cpp) | Byte stream over USB or TCP | `connected`, `write`, `read` | no |
| [`wifi_station`](../../components/wifi/wifi_station.cpp) | Joins the saved network, reconnects | `init` with a link callback | no |
| [`setup_service`](../../main/setup_service.cpp), [`setup_changes`](../../main/setup_changes.cpp), [`setup_validation`](../../main/setup_validation.cpp) | Setup protocol, one check and one save for every change of a setting | `change`, `check` | limits of range and SPI clock |
| [`cycle`](../../main/cycle.cpp), [`bearing`](../../main/bearing.cpp), [`cycle_record`](../../main/cycle_record.cpp) | Result of one measuring cycle with bearing diagnosis. Portable, tested on the PC. The firmware calls it through `shadow_cycle` | plain classes without ESP-IDF | no |
| [`shadow_cycle`](../../main/shadow_cycle.cpp), [`shadow_settings`](../../main/shadow_settings.cpp) | [Bearing diagnosis in the background](bearing-core.md#on-the-node-the-diagnosis-in-the-background), off after every start: window copy, speed pulses, cycle result | `feed`, `command`, `status`, `take` | range, sensor rate |
| [`health_trend`](../../main/health_trend.cpp), [`envelope`](../../main/envelope.cpp), [`bearing_reference`](../../main/bearing_reference.cpp) | [Slow trend](health-trend.md), [envelope analysis](envelope.md) and the [healthy reference of a bearing](bearing-core.md#healthy-reference-extra-information-not-connected). Portable, tested on the PC, not connected | plain classes without ESP-IDF | no |
| [`interval_mode`](../../main/interval_mode.cpp) | [Order of the steps](interval-sequence.md) in interval mode. Portable, tested on the PC, not connected | `start`, `next`, `cycle_now` | no |
| [`recording_store`](../../main/recording_store.cpp) | [Ring of recordings](recording-store.md) for the SD NAND. Portable, tested on the PC, not connected | `begin`, `append`, `finish`, `newest`, `read` | no |
| [`node_store`](../../main/node_store.cpp), [`presets`](../../main/presets.cpp) | Saved settings, mounting presets | `apply_saved`, `apply` | no |

What makes it clean:

- **One task owns each piece of state.** The capture task writes the rings and the learned set. The `band` task only computes a new band from its own copy. Other tasks read snapshots under a lock.
- **One module talks to TinyUSB for data,** `usb_cdc`. `tcp_port` was added without touching the frame code. The one exception is the shell command `download`, which shuts USB down before the restart.
- **Reference models.** `window_stats.py`, `events.py` and `capture_xyz.py` replay recordings and compare every window, spectrum, band and event with tight tolerances. A refactoring that changes the results shows up in the next recording check.

What is hard-wired, and where:

- `capture::samples_per_block`, `bytes_per_sample`, `nominal_rate_hz` and the `Block` type ([xyz_capture.hpp](../../main/xyz_capture.hpp)).
- `processing::interp`, `decim`, the resampler taps and `std::array<..., 3>` for the axes ([processing.hpp](../../main/processing.hpp)).
- `monitor::axes`, `features`, `channels` and the raw ring in int16 counts ([monitor.hpp](../../main/monitor.hpp)).
- The STATS body (3 axes × 6 values) and the EVENT axis field ([frame_builder.cpp](../../main/frame_builder.cpp)).
- Two large source files with several jobs: `monitor.cpp` (about 1,100 lines: band, events, fast path, raw ring) and `shell_commands.cpp` (about 950 lines).

### If you add something

What has to change together. The tests of the website compare several of these places with the source and stop when one is missing.

| You add … | In the firmware | Also change |
| --- | --- | --- |
| **A shell command** | The branch in `Session::execute` and the line in `help`, both in [`shell_commands.cpp`](../../main/shell_commands.cpp). Replies start with `ok`, `busy` or `error` | The table in [USB interfaces](../usb-schnittstellen.md#shell-commands). Every new `busy` or `error` text in [Troubleshooting](../glossar-fehlersuche.md#replies-of-the-shell) (tested) |
| **A saved setting** | `encode` and `decode` in [`stored_settings.cpp`](../../main/stored_settings.cpp), with a **new format number**. Read the old formats too, as the code does for formats 1 to 4; otherwise every node falls back to its defaults after the update | [What is saved](einsatzprofile.md#3-saved-settings-and-band) |
| **A trigger setting** | `Settings` and its limits in [`monitor`](../../main/monitor.cpp), `trigger` in the shell, the saved record, the table in `presets.cpp` | The reference model [`events.py`](../../scripts/events.py), the tables in [Event detection](ereigniserkennung.md#3-the-band-and-its-thresholds) |
| **A preset** | One row in [`presets.cpp`](../../main/presets.cpp) | The table in [Deployment profiles](einsatzprofile.md#1-presets) (tested), then `generate_interface_diagrams.py` |
| **A value in a frame, or a frame type** | [`frame_builder.cpp`](../../main/frame_builder.cpp). Prefer a new type or STATUS flag, because decoders check the length of the known ones | [`capture_xyz.py`](../../scripts/capture_xyz.py), the live view `tools/xyz-live.html`, the field list in [`generate_interface_diagrams.py`](../../scripts/generate_interface_diagrams.py), the [frame format](../usb-schnittstellen.md#41-raw-mode-frame-format-v1), and the reader in CAN Edge |
| **A computed value** | [`processing`](../../main/processing.cpp) | The reference model [`window_stats.py`](../../scripts/window_stats.py) |
| **A source file** | `SRCS` in [`CMakeLists.txt`](../../main/CMakeLists.txt), new IDF components under `PRIV_REQUIRES` | `LAYERS` in [`generate_module_map.py`](../../scripts/generate_module_map.py) |
| **A pin** | [`iis3dwb.cpp`](../../main/iis3dwb.cpp) | [Wiring table](../hardware/verdrahtung.md), [XIAO pinout](../hardware/xiao-esp32s3-pinout.md), `CONNECTIONS` in `generate_wiring_diagrams.py` |

Finish with a line in the [changelog](../../CHANGELOG.md) and `scripts\check.ps1`.

## 2. Target structure

Planned, not built.

```mermaid
flowchart TB
    subgraph sensors["Sensor drivers"]
        V["vibration: IIS3DWB<br/>block source, 26.667 kHz"]
        A["air quality, for example<br/>CO2, PM, VOC, 1 per 5 s"]
    end
    V --> FAST["fast path<br/>resampler, window stats, spectrum"]
    A --> SLOW["slow path<br/>value per period"]
    FAST --> CH["channels<br/>name, unit, rate, feature"]
    SLOW --> CH
    CH --> MON["monitor over N channels<br/>band, triggers, events"]
    CH --> FR["frames<br/>INFO carries the channel table"]
    MON --> FR
    CFG["presets and node_store"] -.-> V
    CFG -.-> A
    CFG -.-> MON
```

1. **Sensor interface in two kinds.** A *block source* for fast sensors (interrupt or timer, DMA, a raw ring) and a *value source* for slow sensors (one reading per period, no ring). The capture loop and the slow-sensor task call the interface once per block or reading, never per sample.
2. **Channel table.** Every value the node reports is a channel with an ID, name, unit, rate, axis and feature. INFO sends the table once per session. STATS, EVENT and band frames then refer to channel IDs instead of fixed X/Y/Z positions.
3. **Monitor over N channels.** The band logic of stage A is already independent of what a channel means. It needs a configurable channel count and a learned set of matching size. An air quality sensor gets bands for CO2 or PM like the vibration features.
4. **Driver components.** Move `iis3dwb` into `components/iis3dwb` with its own `CMakeLists.txt`, so another board or sensor can replace it without touching `main/`.
5. **Split the large files.** `monitor.cpp` into band, events, fast path and raw ring. `shell_commands.cpp` into one file per command group.
6. **Host tests.** With the state behind small classes instead of namespace globals, the C++ modules can run on the PC. Today only the modules without globals and hardware do: `impact_rhythm`, `echo` and `wifi_arguments` have C++ tests under `tests/`.

Suggested order: first the channel table in INFO, because the gateway and the protocol fix it for a long time; then the monitor over N channels; then the sensor interface when a second sensor is actually built. The planned [interval mode](intervallbetrieb-und-betriebsarten.md) with order analysis on the node is a larger change of its own; its modules are not part of this list.

## 3. Costs of more modularity

| Cost | Where it matters | How to keep it small |
| --- | --- | --- |
| **CPU per call.** A virtual call or `std::function` costs a few nanoseconds plus a lost inlining chance. | Harmless per block (417 per second, under 0.01 % of a core). Measurable per sample: 80,000 sensor values and 30,000 filter outputs per second. SIMD in this loop saved 57 ms per window. | Interfaces at block or window level only. Keep the resampler, statistics and FFT loops as typed, inlined code; select variants at compile time (templates) or at session start, not per sample. |
| **Memory for flexible sizes.** Fixed arrays become sized at runtime. | The learned set grows with the channel count: 49 KiB per channel for up to 24 h since the hybrid set of 2026-12-11. 20 channels need about 1 MB. | Size buffers once at session start, from PSRAM. |
| **Bandwidth for self-describing frames.** Channel IDs in every frame cost bytes. | A channel table in INFO costs nothing per frame. One byte of ID for each of the 18 STATS values would add 16 % to the frame. | Describe channels once in INFO; keep fixed layouts per frame and session. |
| **Timing becomes harder to see.** More layers hide what runs in the FIFO budget, which can shrink to [6 ms](ressourcen-und-optimierung.md#3-latency). | Capture task on core 1. | Keep the `stats` split counters per part and add one per sensor. |
| **More code and more tests.** Every abstraction needs a reference model and a test. | Python models, unit tests. | Generalise only when a second user exists (sensor, channel or protocol field). |

The main efficiency risk is a generic per-sample path. Everything else costs little or nothing.

## 4. Implemented

| Date | Step | Details |
| --- | --- | --- |
| 2026-12-11 | Selectable sensor range | `range 2\|4\|8\|16`. INFO carries range and gain for each session, so all tools follow it. |
| 2026-12-11 | Presets for mounting positions | `presets.cpp` holds named configurations as data. A new deployment adds a row, not code. See [deployment profiles](einsatzprofile.md). |
| 2026-12-11 | Settings and band in NVS | `node_store.cpp` saves whatever changed, from the shell, the data port or a preset. Records carry a layout tag, so a firmware with a new layout ignores old records instead of misreading them. |

Later steps that kept to this structure: the TCP port and the Wi-Fi component (2026-12-09, [Wi-Fi and TCP](../wifi-tcp.md)) and the learned set as a module of its own, `monitor_learned_set` (2026-12-11).

## Redraw the figure

```powershell
python scripts/generate_module_map.py
```

A new module stops the script until it has a place in `LAYERS`.
