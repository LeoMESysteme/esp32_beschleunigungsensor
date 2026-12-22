# Vibration fault detection on the ESP32-S3 and CAN Edge

[Project overview](../../README.md) · [How fault detection works](../fault-detection.md) · [Event detection](../firmware/ereigniserkennung.md) · [Detection architecture](../firmware/detection-architecture.md)

**Status: snapshot of 2026-12-16.** The [overview of fault detection](../fault-detection.md) is the current page. This brief stays because it holds the results of the two long bench runs ([section 3](#3-current-limits-and-bench-results)).

> [!NOTE] What changed since
> Since 2026-12-18 the target is [interval mode](../firmware/intervallbetrieb-und-betriebsarten.md): the node reads speed and load itself and diagnoses bearings itself. The paragraph "Architecture decision" below describes the state before that. The [split between node and gateway](../firmware/detection-architecture.md#the-decision-of-2026-12-21) was decided on 2026-12-21.

This brief describes the IIS3DWB sensor node, the proposed extension for gradual wear and early bearing damage, and the measurements and limits that should appear in a visualization. Labels for a German visualization are suggested at the end.

**Architecture decision.** The current ESP node uses only its local IIS3DWB. It performs local acquisition, feature extraction and first-level diagnosis from that signal. Speed, load and other measurements come from independent sources and are joined on CAN Edge. They may strengthen or disambiguate a diagnosis at the gateway. Local detection has no dependency on that external context. Future sensor types should use the same detection architecture through sensor-specific acquisition and configuration, including when a different sensor is used as the local source on a future node.

## 1. Repository snapshot and evidence

| Component | Revision | Status |
| --- | --- | --- |
| Sensor firmware | `main` at `71a6a4f` | Baseline v2 Stage A, the hybrid learned set, 100 ms peak path, event clips, USB/TCP output and XYZ Live are integrated. The revision is the inspected checkout. The exact image flashed on the board was outside this review. |
| Fixed health reference, Stage C | `research/stage-c-prototype` at `5d3e0c3` | Python prototype and offline replays. The ESP firmware implementation is proposed. |
| Frequency bands | `research/band-energy-shadow` at `984759e` | Python prototype for four bands on each axis. Firmware telemetry and scoring are proposed. |
| CAN Edge ESP input | ESP input branch at `f2f06ba`, CAN Edge PR #3 | Read-only USB/TCP input with offline replay. The inspected decoder handles baseline v1 and skips the current v2 band group. Live acceptance on the Pi is open in the repository documentation. |
| Smaller Wi-Fi configuration | `feature/wifi-memory` worktree, based on `cf7306e` | Local test builds and an intermediate hardware report. The four settings below are experimental. |

All repository references are paths from the repository root or relative links. The two prototype reports are on their respective branches. The 24 h and 20.13 h measurements below come from the local bench log `docs/lokal/autonom-status.md`, which is outside the online repository. Their relevant results are transcribed here so the visualization can stand on its own. Use the evidence labels **board measurement**, **offline replay**, **calculated estimate**, **manufacturer reference**, and **proposal**.

See the [detection architecture](../firmware/detection-architecture.md), [CAN Edge integration status](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#upstream-review-2026-12-16) and [CAN Edge PR #3](https://ds1515.me-systeme.de/m.ziebura/can_edge/pulls/3).

## 2. Current signal and event path

```mermaid
flowchart LR
    S[IIS3DWB · XYZ · 26.667 kHz nominal] --> A[Sensor FIFO and SPI DMA]
    A --> R[Resampler · 10 kHz XYZ]
    R --> T[1 s windows · RMS, peak, kurtosis]
    R --> F[100 ms peak check]
    R --> P[Event raw ring · about 26 s in PSRAM]
    T --> B[Stage A · learned limits and event decision]
    F --> B
    B --> E[Event metadata and clip request]
    P --> E
    T --> X[USB or TCP stream]
    B --> X
    E --> X
    X --> V[Recorder or CAN Edge ESP input]
    V --> L[Saved files for XYZ Live]
    X --> U[XYZ Live via USB]
```

- **Nine channels.** Each 1 s window supplies RMS, peak and kurtosis on X, Y and Z. RMS describes the overall vibration level after removing the window mean. Peak is the largest deviation from the mean. Kurtosis describes how strongly isolated spikes stand out.
- **Learned band.** For each channel, `center` is the median, `spread` is the median absolute deviation multiplied by 1.4826, and `lo` and `hi` are the 1st and 99th percentiles at the default setting. The usual trigger multiplier `k` is 3. The upper trigger is `max(hi + k × spread, floor)`. The lower trigger is `lo − k × spread` when drop detection is enabled and the center is at least the positive floor for the channel. The default floors are 0.1 m/s² RMS, 0.5 m/s² peak and 6 for kurtosis. Presets can override these values.
- **Learning and release.** After initial learning, `continuous` accepts values inside the release bounds and `fixed` freezes its band. The event holds the band. Release uses narrower bounds than the trigger and requires consecutive quiet windows. With the default settings, two quiet windows end the event. An applicable maximum length or a session end can also close it. A saved compatible band can arm from the first window after restart.
- **Fast path.** At the end of each 100 ms block, compare the largest positive or negative excursion from the previous window mean with the peak threshold. This path detects upward peak excursions. Its 100 ms cadence is a device decision cadence. End-to-end notification time includes processing, transport and gateway handling and has yet to be verified on a common timebase.
- **Evidence.** An event includes its axis, feature, measured value, band and threshold, as well as a raw sample range. The 10 kHz clip includes 2 s pre-trigger by default, configurable up to 10 s. XYZ Live can draw the limits actually used by the firmware from the current v2 band STATUS group.
- **Optional rhythm mode.** The opt-in mode can learn a regular impact process and flag extra, missing or abnormal-strength strikes. It is separate from the proposed diagnosis of rotating bearings.

The protocol and decision rules are documented in [event detection](../firmware/ereigniserkennung.md), the [firmware decision code](../../main/monitor.cpp), the [reference replay](../../scripts/events.py) and the [frame format](../usb-schnittstellen.md#baseline-status).

## 3. Current limits and bench results

| Parameter | Default | Supported limit or meaning |
| --- | --- | --- |
| `trigger learn` | 1 h | 30 s to 7 days. The target is counted in accepted nominal 1 s windows before a freshly learned band can arm. |
| `trigger horizon` | 1 h | 1 min to 24 h in continuous mode, up to 86,400 accepted windows per channel. If windows are excluded, they can span more calendar time. |
| Band in `fixed` mode | Based on `learn` | The effective history is capped at 86,400 windows even if `learn` is set to seven days. The longer setting delays arming while the history capacity stays the same. |
| Exact history | Latest 3,600 accepted values per channel | The latest hour at one accepted value/s is exact. Older data use sparse hourly log-bin summaries. Expiry within the oldest hour is approximate. |
| Baseline recomputation | Every 10 learned windows | Low-priority task on core 0. The expected result is applied two windows after the request, or later if the task misses that deadline. |
| Pre-trigger / quiet post-trigger | 2 s / 2 quiet windows | Pre-trigger 0–10 s. Quiet post-trigger 1–60 windows. |
| Max event length | 30 s | 1–600 s. Long clips stream while acquisition continues. The raw ring holds about 26.2 s, so it cannot retain the whole longer event at once. |
| Sample rates | 26.667 kHz native, 10 kHz processed | The 10 kHz path has a 4.5 kHz filter pass edge and a 5 kHz Nyquist frequency. Check the native signal if the usable resonance is above the pass edge. |

See the [limits in the firmware](../../main/monitor.cpp), [learned-set layout](../../main/monitor_learned_set.hpp), [hybrid learned-set research](compact-learned-set.md) and [resampling](../firmware/datenpfad-und-verarbeitung.md#5-resampling-from-26667-khz-to-10-khz).

| Evidence | Observed result | Interpretation for the visualization |
| --- | --- | --- |
| 24 h board run, `machine`, 1 h horizon | 86,741 band groups agreed with the replay. No capture gaps or restarts and no FIFO, SPI, tag or dropped-block errors in the recorded checks. Twelve peak events clustered outside nighttime. | Agreement checks the firmware logic against its model. Cause labels for those peak events were unavailable. The 1 h horizon exercised the exact part of the learned history. |
| 20.13 h board run, planned for 26 h with a 24 h horizon | 72,474 band groups agreed with the replay. Ten event starts and ends, eight from window checks and two from the fast path. No reported FIFO, SPI, tag or dropped-block errors in 119 shell snapshots. | The histogram path was exercised. The test stopped before the 24 h wrap, so the first expiry of an old hour remains unverified on hardware. Fast-path decisions are limited by the raw data available in a monitoring recording. |
| CITEF bearing rig, offline replay | Stage A time features flagged 4/28 weak-fault and 2/28 larger-fault windows. Carrier-band energy flagged 28/28 in each file. | These are flagged **windows** in two files with seeded defects already present. They establish sensitivity on this rig. Field recall and warning lead time require separately labelled runs. |
| Changing load, semi-synthetic replay | Idle-only reference gave 22 unmatched episodes in 4,036 s of healthy changes. Combining idle and high load in one reference gave zero unmatched episodes but missed all four small high-load faults. One reference per supplied state flagged all four and gave five unmatched episodes. | Operating context changes the trade-off. This replay used supplied state labels and an injected +8% RMS change. |

The board results come from the local bench log `docs/lokal/autonom-status.md`. See the online report for the [replay conventions, bearing tests and operating-state comparison](detection-improvements.md#baseline-and-evaluation).

## 4. Proposed implementation order

### A. ESP — detect gradual wear against an approved reference

1. Reuse the Stage C prototype and the existing nine 1 Hz features. Capture median, spread and percentiles at the end of a confirmed healthy run. Store the frozen reference and its version in NVS and keep the adaptive Stage A alarm band running in parallel. On a reboot, restore the compatible frozen reference and warm up the trend state.
2. Score each new window against the frozen reference. Use **EWMA**, an average that weights recent windows more heavily, for slow growth. **CUSUM** sums persistent small deviations and can flag a level shift. The prototype calculates both. For the pilot, publish the score, feature, axis, direction, time, reference version and notice start/end. Send clips through the existing trigger path or the proposed control-clip schedule.
3. Use a single repeatable operating state for the first ESP implementation. Keep reference approval explicit. Then evaluate whether the vibration signal alone separates recurring operating patterns, for example resting, steady running or transition. Candidate inputs are overall level, ratios between frequency bands and the stability of dominant peaks. These are vibration patterns. Independently measured speed and load remain CAN Edge inputs. Use separate healthy references only for stable patterns the vibration data can distinguish under held-out tests. During a transition or an unfamiliar pattern, retain rapid event detection and label the trend comparison uncertain. Keep unconfirmed data out of the frozen health reference.

Representative replay points for the visualization:

| Input on recorded or resampled quiet backgrounds | Stage C result | Evidence |
| --- | --- | --- |
| +30% step in RMS and peak | First notice in 56–60 s | Offline replay, CUSUM |
| Linear increase to 2× in 24 h | First notice in 2.9–4.8 h | Offline replay |
| Growing resonance on Y, RMS reaches 2× in 12 h | First notice in 5.5–6.8 h | Offline replay |
| Quiet data and block bootstrap | 0 notices in about 51 h of combined exposure | Includes resampled historical blocks and bench traces. A field false-alarm rate remains unmeasured. |

The 20% prototype threshold is a bench starting point for the time channels. Quiet RMS itself moved by about +9% on X and +12% on Y in one day. Gate comparison by operating state and test natural variation before exposing notices to operators. See branch `research/stage-c-prototype` at `5d3e0c3`, `docs/research/stage-c-prototype.md` and `scripts/research/stage_c.py`.

### B. ESP — collect evidence for early bearing damage

1. Reuse the Welch FFT to accumulate only the selected bands, independently of transmission of the full spectrum. `machine` starting bands are **10–200, 200–1,000, 1,000–2,400 and 2,400–4,500 Hz** on each of X, Y and Z. These twelve transmitted values express band RMS in m/s². Confirm the useful bands at the actual mounting point.
2. Publish the values at 1 Hz in shadow mode. CAN Edge stores the series and helps choose a useful axis and resonance band. Once chosen, the ESP can filter that band, form an envelope and track peaks, their spacing and persistence. A stable shaft-related peak and its harmonics can support an estimated repetition rate from vibration. Such an estimate can be ambiguous, for example when a harmonic or a different shaft dominates. Use an explicit reason and source flag for any estimated speed and fall back to a general vibration or bearing-pattern notice if it is ambiguous. With a configured bearing type and a credible shaft-speed estimate, the ESP can report a specific fault hypothesis with supporting peaks and clip. The gateway can corroborate it with measured speed. A quiet Y band in the 200–1,000 Hz range changed by 22% and 31% in two recordings, so a threshold chosen for broadband RMS cannot be carried over directly. The prototype's 40% band threshold is also a lab candidate.
3. Provide periodic control clips independent of all triggers and keep the existing event clips. A starting budget is 4 s per 10 min for a steady machine, then adapt length to the shaft speed so enough revolutions fit in the clip. At 10 kHz XYZ int16, a 4 s clip carries 240 kB of sample payload and averages **400 B/s of sample payload** over ten minutes. With existing RAW framing the average is about **405 B/s**. Try nominal 26.7 kHz raw clips as a short diagnostic mode when the useful resonance is above 4.5 kHz. A 2 s native XYZ int16 buffer requires about 320 kB of sample storage.

The prototype report and code are `docs/research/band-energy-shadow.md` and `scripts/research/band_energy.py` on `research/band-energy-shadow` at `984759e`. See also the [control-clip budget](../firmware/detection-architecture.md#37-periodic-control-clips) and [native sample experiment](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#f-extract-more-diagnostic-information-from-the-sensor).

### C. CAN Edge — put the evidence in operational context

1. Extend the ESP input to decode the current v2 band group and future versioned health and band values. Join by device, acquisition session, sample/window index and measurement time. Preserve reference version, units, validity and sample gaps. The same fixture should give the same analysis through replay, USB and TCP. Distinguish a same-boot STOP/START from a continuing acquisition because its indices can restart.
2. Join each measurement with independently measured shaft speed and load from CAN, PLC or other gateway inputs when available. Join by measurement time and asset, retain source and age, and flag missing or stale signals. Keep the seconds-level evidence and store longer trends and reference revisions on the gateway or its time-series backend.
3. Run **envelope analysis** on the control and event clips to validate the local diagnosis, search alternative bands and axes and examine repeated patterns. With the bearing geometry/type and measured shaft speed, test the expected outer-race, inner-race, rolling-element and cage frequencies and their harmonics. For variable speeds, order tracking compares repetition per revolution. Where the external context is missing or stale, keep the local decision with its original evidence and apply a lower confidence to a cause that depends on that context.
4. For continuous service, decouple capture from TCP and introduce a bounded queue and reconnect/replay if the pilot needs outage coverage. In the current firmware a TCP disconnect ends acquisition, and reconnect starts fresh indices. The existing pre-trigger ring cannot act as durable delivery storage. Define which metadata and clips to preserve, report gaps explicitly and test deduplication.

See the [gateway split and identity requirements](../firmware/detection-architecture.md), [current TCP session behaviour](../wifi-tcp.md#select-tcp) and [SKF on bearing frequencies and enveloped acceleration](https://evolution.skf.com/us/vibrations-help-find-faulty-components-3/).

### D. Reuse acquisition, features and detectors across sensor profiles

| Layer | Responsibility | Example |
| --- | --- | --- |
| Sensor adapter | Read native samples and provide timestamps or sample indices, channel mapping, units, sample rate, range and quality flags. Keep the sensor-specific driver and transport here. | IIS3DWB supplies three acceleration axes. A future adapter may supply a single vibration channel or slow temperature measurements. |
| Feature extraction | Transform supported channels into named, timestamped features. Configure feature-specific sample rate, window and frequency bands. | RMS/peak on acceleration, envelope peaks on a suitably sampled vibration channel, or mean and rate of change on temperature. |
| Detectors | Evaluate named features and carry detector state. Reuse comparable algorithms such as thresholds, EWMA, CUSUM and persistence across compatible modalities. Keep modality-specific analysis in its own feature or detector module. | `EWMA` can evaluate band RMS or temperature with different references and thresholds. Bearing frequencies require a suitable vibration feature. |
| Sensor and application profile | Declare source capabilities and select channels, features, detector parameters and clip policy. Validate unit, sample rate and passband on load. Keep the sensor, mount and feature configuration attached to each reference version. | `vibration-bearing` selects one envelope band and a reference. A temperature profile selects a slow trend and a high-temperature limit. |
| Result and transport | Emit a versioned result with asset, source, acquisition session, sample/window time, feature and unit, reference, reason, quality, diagnostic confidence and optional clip reference. | The gateway can associate an outside bearing hypothesis with a later, synchronized speed measurement without changing the original local result. |

Start with existing boundaries rather than a new generic runtime. `main/iis3dwb.cpp` and `main/xyz_capture.cpp` own hardware acquisition. `main/processing.cpp` and `main/spectrum.cpp` supply features. `main/monitor.cpp` contains the existing decision logic, and `main/presets.cpp` already holds profile settings. Introduce the modular boundary at the feature-to-detector handoff first. Keep scheduling bounded and verify one other source or replay fixture before expanding the abstraction. If units, sensor range, mounting or feature extraction change materially, invalidate or explicitly recalibrate the affected reference. An invalid sample, clipped signal or unfamiliar operating pattern must remain distinguishable from a healthy reading.

## 5. Resource budget for a visualization

| Item | Memory | CPU | Evidence |
| --- | --- | --- | --- |
| Stage A history, 9 channels | ~485 KiB PSRAM including shared scratch and snapshot margin | ~30 ms per recompute at 1 h, ~100 ms at 24 h, core 0 after every 10 learned windows | Memory from layout, CPU estimate |
| Current event raw ring | 1.50 MiB PSRAM, 262,144 × 3 × int16 | Separate monitor CPU value unavailable for this ring alone | Calculated from firmware declarations |
| History and event ring together | ~1.97 MiB PSRAM | — | Calculated subtotal, excludes other firmware buffers, tasks and stacks |
| Current monitor work on the acquisition core | — | 29 ms per 1 s window in a 11 December Stage A measurement with code in flash | Board measurement of one configuration |
| Whole monitoring pipeline over TCP | — | 13.5% of core 1 in the 11 December benchmark | Board measurement of the entire pipeline |
| Whole full-rate pipeline over TCP | — | 22.2% of core 1 in the same benchmark | Board measurement of the entire pipeline |
| Stage C on the 9 time channels | ~468 B state RAM, ~248 B reference data including header before NVS storage overhead | ~1.5 µs per 1 s window for all channels at 240 MHz | Prototype estimate |
| Sum 12 bands using the Welch bins | Small accumulators. The existing FFT workspace is already in the firmware layout. Measure heap after enabling the FFT in monitoring. | 0.5–1.2 ms per 1 s window for band sums. The Welch transform cost another 58 ms per window in the earlier full-spectrum measurement. | Sum estimated, FFT measured on 4 December |
| 12 extra adaptive histories on ESP, optional | ~588 KiB PSRAM for histories with shared scratch | ~40 ms at 1 h or ~133 ms at 24 h per recompute on core 0, on top of the time-channel job estimate | Prototype estimate. First pilot can keep this history on CAN Edge. |
| CAN Edge envelope, order tracking and storage | Scales with number of nodes, clip lengths and retention | Pi CPU cost and maximum number of nodes remain open | Benchmark with concurrent clips and reconnections before setting a fleet limit. |

Keep the core 0 and core 1 figures separate. Show full-pipeline percentages separately from the cost of individual components. The 11 December workload and the later hybrid bench tests have different firmware and settings. In the later 20.13 h bench run, the log recorded **127 KB** free internal RAM, an **88 KB** largest block and **5,139 KB** free PSRAM. That run does not establish available RAM under full-rate Wi-Fi. The real-time limit is also about **bursts**. The acquisition notes estimate about 12 ms of FIFO reserve after a typical timed wake, so spread heavier work across blocks and check FIFO, SPI, tag, late-band and dropped-block counters along with average CPU load. [Resource measurements](../firmware/ressourcen-und-optimierung.md) · [Wi-Fi measurements](../wifi-tcp.md#memory) · [hybrid layout](compact-learned-set.md#recommendation).

## 6. Transport and power context

### Data rates and WLAN settings

| Traffic | Rate | Status |
| --- | --- | --- |
| Monitoring over TCP, no events | ~1.0 KiB/s | Board measurement, 1,017 B/s for 1 h and 1,020 B/s for a 60 s run |
| 12 diagnostic band channels with the proposed telemetry layout | ~190 B/s additional | Calculated including proposed metadata frames |
| 10 kHz event RAW while transmitting | ~60.7 kB/s | Calculated including framing, 60 kB/s payload |
| Full-rate TCP | ~193–195 KiB/s while connected, ~1.6 Mbit/s | Documented board test and the later Wi-Fi memory comparison |

Further WLAN memory trials used `origin/main` as their reference. The interim report measured these values at full data rate. The table keeps the report's `KB` unit. Firmware sizes calculated in binary units elsewhere in this brief use `KiB` or `MiB`.

| Trial | Changes | Free internal heap | Largest free block | Capture ring peak out of 128 |
| --- | --- | ---: | ---: | --- |
| Reference | — | 103 KB | 60 KB | 32–39, one overflow |
| A | Static receive buffers 16 → 6, RX aggregation window 16 → 6 | 119 KB | 76 KB | 56 |
| B | Wi-Fi transmit/general and receive IRAM speed options disabled | 120 KB | 76 KB | 112 |
| C | TinyUSB receive and transmit buffers, each 4 → 2 KiB | 119 KB | 76 KB | 80 |
| D | Static transmit buffers 16 → 8 | 116 KB | 72 KB | 39 |
| A–D | All four changes | 166 KB | 124 KB | 28 before a later overflow |

The combined build gained **63 KB free heap** and **64 KB contiguous allocation capacity** in this comparison. Both the reference and the combined build saw an overflow. The full-rate data path still reached about 195 KiB/s while connected, and the combination passed a 120 s USB test. The result of a one-hour full-rate run with all four changes is still unverified in the sources used here. The earlier capture-ring and dynamic Wi-Fi/lwIP PSRAM moves were already part of the reference. [PSRAM baseline and measured rates](../wifi-tcp.md#memory) · [ESP32-S3 buffer options](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/kconfig-reference.html#wi-fi).

### Power references

No project current measurements were found for the XIAO with IIS3DWB and the tested firmware. Seeed measured the bare standard XIAO ESP32-S3 at 3.7 V battery input, without external loads, at 25 °C:

| Manufacturer test condition | Current | Power at 3.7 V |
| --- | ---: | ---: |
| CPU active at 240 MHz, RF off | 61.52 mA | 0.228 W |
| Wi-Fi receiving/listening | 92.83 mA | 0.343 W |
| Wi-Fi transmitting at maximum configured RF power in the 802.11b test | 167.72 mA | 0.621 W |

These are different test states. The full node's average current depends on the radio duty cycle, traffic, signal conditions, processing and sensor supply. The firmware explicitly disables Wi-Fi modem sleep, so the receiver stays active even during low-traffic monitoring. The freed RAM in the buffer trials provides no measured energy saving. Keep the manufacturer numbers in a separate panel from the project's CPU and throughput metrics. [Seeed board datasheet, table 4-6](https://files.seeedstudio.com/wiki/XIAO/Seeed_Studio_XIAO_ESP32-S3_Series_Datasheet-26.11.3.pdf#page=48) · [Wi-Fi power setting in the firmware](../../components/wifi/wifi_station.cpp).

## 7. Pilot and acceptance

| Step | Evidence to collect | Decision enabled |
| --- | --- | --- |
| One motor, one mounting position, repeatable speed/load | Approved healthy reference, periodic clips, time features and band RMS values. Take native-rate clips to check the chosen resonance. | Choose usable band edges and healthy operating states. |
| Sensor-only diagnostic acceptance | Evaluate the same independently labelled healthy and fault runs with external signals hidden from the ESP. Include load changes, transitions, clipping, and mounts or runs held out from tuning. Compare local decisions with the same records enriched on CAN Edge. | Quantify what the local algorithm can distinguish on its own and how much measured speed/load improves diagnosis. |
| Run Stage C and bands alongside Stage A | Replay the existing quiet, tap, drift and bearing fixtures, then collect healthy field runs and independently confirmed fault examples. Keep evaluation runs distinct from calibration. | Estimate false notices per operating hour, detection lead time and missed cases by state. |
| Add stream and CPU stress | Run monitoring with bands for at least 1 h with concurrent clip transfer, a slow receiver and a Wi-Fi interruption. Record worst observed processing time, band result delay, ring occupancy, minimum free internal heap and data gaps. | Verify that early-warning work fits the capture deadline and transport budget. |
| Verify the ESP input on the Pi | Compare USB, live TCP and replay records with the same configuration. Include a same-boot STOP/START and duplicate playback. Measure Pi CPU, clip backlog and disk use. | Demonstrate correct session handling and size the next pilot. |
| Enable operator notices | Use an agreed limit for false notices and useful lead time on the tested state and mounting position. | Promote the supported indicators from observation to maintenance notices. |

## 8. Suggested visual treatment

- **Overview flow** (`ESP heute`, `ESP geplant`, `CAN Edge geplant`). Show the signal path in section 2. Add the proposed health reference, vibration-only pattern and band extractor as local branches. Draw separate external speed and load arrows entering only CAN Edge. Show the difference between the local hypothesis and its subsequent assessment with measured context. Label current TCP session behavior where the connection is drawn.
- **Modularity diagram** (`Sensoradapter`, `Merkmale`, `Detektoren`, `Profil`, `Diagnosedaten`). Show vibration and slow temperature as example profiles. Connect only compatible features to their detectors. Reuse the trend detector in both paths and show bearing analysis only in the vibration path. Use a caption to mark the alternative sensor as a future source, separate from the current IIS3DWB node.
- **Drift illustration** (`Adaptives Alarmband` and `Feste Gesundreferenz`). Plot a synthetic rising signal over a moving band and against a fixed line. Label it *schematic*, since exact original time series are not embedded here. In an adjacent table or chart, use the Stage C replay ranges in section 4A verbatim. Keep seconds and hours as distinct axes or separate panels.
- **Early bearing evidence** (`Zeitmerkmale` and `Frequenzband`). Plot the four CITEF counts as fractions by fault file, with 28 evaluated windows per series. Use the axis label `Markierte Fehlerfenster von 28`. Add an envelope-spectrum sketch with shaft speed, a candidate defect frequency and harmonics, clearly marked as schematic.
- **Resource view** (`Interner RAM`, `PSRAM`, `Kern 0`, `Kern 1`). Keep allocated memory separate from measured free heap. Show the PSRAM subtotal, optional shadow histories, and the small Stage C allocation. Distinguish one-time `ms per recomputation`, `ms per 1 s window` and measured core utilization. Avoid stacking estimates and measurements from different builds as a measured total.
- **Limits timeline** (`Lernzeit`, `Lernhorizont`, `Rohdaten`). Use separate scales for storage duration and learning. Place 100 ms and 1 s on the processing scale, up to 10 s pre-trigger and 26.2 s ring retention on the raw scale, and 1 h exact history, 24 h maximum history and 7 days maximum configurable learning on the model scale. Indicate the 20.13 h endurance test and the untested 24 h wrap.
- **Optional transport and power panel.** Show `~1 KiB/s Monitoring`, `+190 B/s Bandwerte`, `~60.7 kB/s Ereignisclip` and `~195 KiB/s Full Rate` as distinct modes. Treat the radio current values as manufacturer's reference states, not measured current of the sensor node.

Use the numbers from the tables as data for the visuals. Where the online repository contains only a prototype branch or the source was a local bench log, retain that provenance in the caption or legend.
