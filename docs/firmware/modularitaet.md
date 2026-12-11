# Modularity: how the firmware is built and how it should grow

[Project overview](../../README.md) · [Optimisation catalogue](optimierungen.md) · [Deployment profiles](einsatzprofile.md) · [Data path and processing](datenpfad-und-verarbeitung.md) · [Concept](sensorknoten-konzept.md)

The node should stay easy to adapt: another vibration sensor, a slow sensor such as an air quality sensor, more data in the protocol, or a new mounting position. This page assesses how far the code supports that today, describes the target structure and names the costs of more modularity. Each step records when it was implemented.

**In short:**

- **The layers are clean.** Driver, capture, processing, monitor, frame builder and transport each have one job and a narrow interface. Every processing stage has a Python reference model that replays recordings and checks the device's results within documented tolerances.
- **The sensor is hard-wired.** Three axes, 6 bytes per sample, 26.667 kHz, the 3/8 resampler and the gain run through the whole chain. A second sensor type needs a sensor interface and a channel description.
- **Configuration is already open** (implemented 2026-12-11): presets, a selectable range and settings saved in NVS.
- **Modularity costs little if the hot loops stay typed.** An interface call per block (417 per second) is free. A virtual call per sample (80,000 per second) or dynamic containers in the resampler would cost measurable CPU.

## 1. Today's structure

```mermaid
flowchart LR
    subgraph core1["Core 1"]
        D["iis3dwb<br/>driver"] --> C["capture<br/>FIFO, ring"]
        C --> P["processing<br/>resampler, statistics,<br/>Welch spectrum"]
        P --> M["monitor<br/>band, events,<br/>raw ring"]
    end
    subgraph core0["Core 0"]
        F["frame_builder<br/>frame format v1"] --> S["data_stream"]
        S --> T["transport::Port<br/>USB CDC, later TCP"]
        SH["shell"] --> T2["transport::Port"]
        N["node_store<br/>NVS"]
        PR["presets"]
    end
    C --> S
    P --> F
    M --> F
    PR --> N
```

| Module | Job | Interface | Sensor-specific? |
| --- | --- | --- | --- |
| `iis3dwb` | SPI, registers, FIFO burst | `init`, `start_burst`, `set_range`, `set_clock` | yes, by design |
| `xyz_capture` | FIFO timing, raw ring, load figures | `start`, `front`/`pop`, `snapshot` | yes: 3 axes, 6 bytes, 64-sample blocks, nominal rate |
| `processing` | 10 kHz resampler, window statistics, spectrum | `reset`, `feed`, `front`/`pop` | partly: the 3/8 ratio and the taps assume 26.667 kHz, 3 axes |
| `monitor` | learned band, triggers, events, raw ring | `window`, `push`, `status`, `settings` | partly: 9 channels = 3 axes × 3 features, raw ring in counts |
| `frame_builder`, `frames` | frame format v1 with CRC | one method per frame type | partly: STATS and EVENT bodies have fixed X/Y/Z fields |
| `data_stream`, `shell` | protocol and commands | `transport::Port` | no |
| `transport::Port` | byte stream | `connected`, `write`, `read` | no |
| `node_store`, `presets` | saved settings, mounting presets | `apply_saved`, `apply` | no |

What makes it clean:

- **One task owns each piece of state.** The capture task writes the rings and the learned set, the band task only computes a new band from a snapshot, and other tasks read snapshots under a lock. No module reaches into another one's data.
- **No module depends on TinyUSB** except `usb_cdc`. The Wi-Fi branch adds a TCP port without touching the protocol.
- **Reference models.** `window_stats.py`, `events.py` and `capture_xyz.py` replay recordings and compare every window, spectrum, band and event with tight tolerances (for example one count for event raw data). A refactoring that changes the results shows up in the next recording check.

What is hard-wired, and where:

- `capture::samples_per_block`, `bytes_per_sample`, `nominal_rate_hz` and the `Block` type ([xyz_capture.hpp](../../main/xyz_capture.hpp)).
- `processing::interp`, `decim`, the resampler taps and `std::array<..., 3>` for the axes ([processing.hpp](../../main/processing.hpp)).
- `monitor::axes`, `features`, `channels` and the raw ring in int16 counts ([monitor.hpp](../../main/monitor.hpp)).
- The STATS body (3 axes × 6 values) and the EVENT axis field ([frame_builder.cpp](../../main/frame_builder.cpp)).
- Two large source files with several jobs: `monitor.cpp` (band, events, fast path, raw ring) and `shell_commands.cpp`.

## 2. Target structure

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
3. **Monitor over N channels.** The band logic of stage A is already independent of what a channel means. It needs a configurable channel count and a learned set sized to it. An air quality sensor gets bands for CO2 or PM like the vibration features.
4. **Driver components.** Move `iis3dwb` into `components/iis3dwb` with its own `CMakeLists.txt`, so another board or sensor can replace it without touching `main/`.
5. **Split the large files.** `monitor.cpp` into band, events, fast path and raw ring. `shell_commands.cpp` into one file per command group.
6. **Host tests.** With the state behind small classes instead of namespace globals, the C++ modules can run on the PC like `impact_rhythm` does today.

Suggested order: first the channel table in INFO, because the gateway and the protocol fix it for a long time; then the monitor over N channels; then the sensor interface when a second sensor is actually built.

## 3. Costs of more modularity

| Cost | Where it matters | How to keep it small |
| --- | --- | --- |
| **CPU per call.** A virtual call or `std::function` costs a few nanoseconds plus a lost inlining chance. | Harmless per block (417 per second, under 0.01 % of a core). Measurable per sample: 80,000 resampler outputs per second, where inlining and SIMD saved 57 ms per window. | Interfaces at block or window level only. Keep the resampler, statistics and FFT loops as typed, inlined code; select variants at compile time (templates) or at session start, not per sample. |
| **Memory for flexible sizes.** Fixed arrays become sized at runtime. | The learned set grows with the channel count: 86,400 windows × 4 bytes per channel and day. 20 channels in float32 would need 6.9 MB. | Size buffers once at session start, from PSRAM. Use fp16 or histograms for the learned set ([catalogue](optimierungen.md#learned-set-as-fp16)). |
| **Bandwidth for self-describing frames.** Channel IDs in every frame cost bytes. | A channel table in INFO costs nothing per frame. IDs in every STATS value would add about 10 % to STATS. | Describe channels once in INFO; keep fixed layouts per frame and session. |
| **Timing becomes harder to see.** More layers hide what runs in the 12 ms FIFO budget. | Capture task on core 1. | Keep the `stats` split counters per part and add one per sensor. |
| **More code and more tests.** Every abstraction needs a reference model and a test. | Python models, unit tests. | Generalise only when a second user exists (sensor, channel or protocol field). |

The main efficiency risk is a generic per-sample path. Everything else costs little or nothing.

## 4. Implemented

| Date | Step | Details |
| --- | --- | --- |
| 2026-12-11 | Selectable sensor range | `range 2\|4\|8\|16`. INFO carries range and gain for each session, so all tools follow it. |
| 2026-12-11 | Presets for mounting positions | `presets.cpp` holds named configurations as data. A new deployment adds a row, not code. See [deployment profiles](einsatzprofile.md). |
| 2026-12-11 | Settings and band in NVS | `node_store.cpp` saves whatever changed, from the shell, the data port or a preset. Records carry a layout tag, so a firmware with a new layout ignores old records instead of misreading them. |
