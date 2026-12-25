# Smart sensor node concept

[Project overview](../../README.md) · [USB interfaces](../usb-schnittstellen.md) · [Data path and processing](datenpfad-und-verarbeitung.md) · [Event detection](ereigniserkennung.md) · [Resources](ressourcen-und-optimierung.md) · [Optimisation catalogue](optimierungen.md)

> **Status, 2026-12-22.** Design note, started on 2026-12-02 and checked against `main` on 2026-12-22. Stages 1 to 3 and the Wi-Fi part of stage 4 are built. The target application has changed since: the node is to [measure in intervals](intervallbetrieb-und-betriebsarten.md) and diagnose bearings itself.

This page holds the reasons behind the node: why 10 kHz, why these statistics, why these frames, and what each stage measured. The first table separates what exists from what is only planned. For how the firmware works today, the [data path](datenpfad-und-verarbeitung.md) and [event detection](ereigniserkennung.md) are the better start.

**The idea in three sentences.** The node processes the vibration itself and sends compact results to the CAN Edge gateway, the way CAN Edge processes MCC 172 data on the Raspberry Pi. A filter turns the fixed 26.667 kHz of the sensor into exactly 10 kHz (ratio 3/8), with 0 to 4.5 kHz free of aliases. Window statistics, spectra, a learned band and events with raw data then travel in frames modelled on the GSV-32, over USB or TCP.

## State at a glance

| Part | State | Where |
| --- | --- | --- |
| Resampling to 10 kHz, 1 s statistics, Welch spectrum | ✓ **built** (spectra only in the full profile) | [4](#4-signal-chain-26667-khz-to-10-khz), [5.1](#51-window-statistics), [5.2](#52-spectrum) |
| Learned band, events, raw data before and after an event | ✓ **built** as [baseline v2 stage A](baseline-v2-design.md), which replaced the median and MAD of this note. Known limit: recurring impacts | [5.3](#53-baseline-and-trigger), [5.4](#54-event-recording-and-smart-compression) |
| Frames over USB, or over TCP to one client | ✓ **built**; full rate over TCP passed one hour on a good link | [6](#6-frame-format), [7](#7-transport-and-loss-protection) |
| Settings and band saved in flash, presets | ✓ **built** | [8](#8-configuration) |
| Impact rule B for recurring impacts | ✓ **built**, on in the preset `machine`; not yet checked with real impacts on the board | [firmware](impact-rule-firmware.md), [study](impact-threshold-study.md) |
| Setup page with its protocol, measuring without a client | ✓ **built** | [setup page](../xyz-setup.md), [autonomous start](einsatzprofile.md#3-saved-settings-and-band) |
| Envelope analysis, health trend | **compiled, not connected** | [envelope](envelope.md), [health trend](health-trend.md) |
| Cycle result, one record per measuring cycle | **draft**, sent only while the bearing diagnosis is on | [cycle result](zyklusergebnis.md) |
| Bearing diagnosis in the firmware | **on trial**: in the background after `bearing on`, changes no trigger, tested only with test pulses and without a damaged bearing | [bearing core](bearing-core.md), [bearing diagnosis](../bearing-diagnosis.md) |
| CAN Edge input for this node | **open pull request** in the CAN Edge repository | [10](#10-gateway-side-can-edge) |
| Node evaluates locally, CAN Edge stores and monitors | **decided** 2026-12-21, return channel not built | [detection architecture](../research/detection-architecture-review.md#6-recommended-decision) |
| Interval mode with sleep, speed sensor | **planned**. The order of the steps is compiled but not connected, and there is no deep sleep. The firmware reads speed pulses on GPIO1 for the diagnosis on trial; the input stage is on the [Rev A](../../hardware/v1/README.md) draft | [interval mode](intervallbetrieb-und-betriebsarten.md) |
| Send buffer, replay after a disconnect | **proposed**, not built | [7](#7-transport-and-loss-protection) |
| Lossless compression, web page on the node, 13.3 kHz output rate | **ideas**, not built | [12](#12-open-points) |
| LoRa | very low priority since 2026-12-21, no module on Rev A | [backlog](../../TODO.md) |

![Block diagram from the IIS3DWB over capture, processing and monitor on the XIAO to USB and Wi-Fi, and on to PC tools and the CAN Edge gateway. Interval mode and LoRa are planned.](../assets/system-overview.svg)

| Sections | Content |
| --- | --- |
| [1](#1-decisions-so-far)–[3](#3-data-flow) | Decisions, reference systems (MCC 172, CAN Edge, GSV-32) and the data flow |
| [4](#4-signal-chain-26667-khz-to-10-khz)–[5](#5-on-device-processing) | Resampling, statistics, spectra, baseline, triggers and event recording |
| [6](#6-frame-format)–[8](#8-configuration) | Frame format, transport and loss protection, configuration |
| [9](#9-resource-estimate) | Estimated and measured CPU load, memory and latency |
| [10](#10-gateway-side-can-edge)–[12](#12-open-points) | Gateway side, stages and open points |

## 1. Decisions so far

The decisions of 2026-12-02 that shaped the firmware:

| Topic | Decision |
| --- | --- |
| Output sample rate | **10 kHz** per axis. Higher rates are welcome if the load allows. |
| Data path | ESP → **CAN Edge gateway** (Raspberry Pi) → InfluxDB |
| Processing | On the ESP: statistics, spectra and event detection |
| Trigger criterion | Breakouts from the normal level, derived from a **long-term median**. Replaced on 2026-12-11 by a band learned from single windows ([5.3](#53-baseline-and-trigger)) |
| Protocol | Based on the **GSV-32 binary frame format**. Details follow what is most practical: performance, clean design, company standards. |

## 2. Reference systems

**MCC 172 with daqhats.** The [daqhats library](https://github.com/mccdaq/daqhats) runs on the Raspberry Pi and reads the MCC 172 IEPE board.

- The board fills a circular buffer. The host must read it in time, otherwise the scan reports `buffer_overrun`. A `hardware_overrun` means samples were lost during acquisition.
- The board delivers raw samples only. All processing runs on the Pi.

**CAN Edge.** [CAN Edge](https://ds1515.me-systeme.de/m.ziebura/can_edge) is the gateway application. For the MCC 172 (`config.local.yaml.daq_influx.example`):

- It measures at 12.8 kHz.
- Per 1 s window it writes `value_mean`, `value_min`, `value_max`, `value_samples`, `value_rms` and `value_kurtosis` to Influx.
- Every `interval_s` it adds a Hann-windowed amplitude spectrum and an envelope spectrum (Butterworth band-pass 1 to 5 kHz, Hilbert transform).
- Threshold-triggered raw capture exists for GSV and CAN inputs. Validation still rejects it for DAQ inputs.

**GSV-32 / GSV-pico.** This is the closest model for the ESP: a measuring device on Wi-Fi that does its own acquisition.

- The device is a **TCP server on port 5001**. CAN Edge connects as a client and **sends nothing** (CAN Edge decision 2026-10-29).
- The device is configured through its own web interface.
- Every measurement frame carries a configuration number, a cycle counter and the device uptime in µs.
- CAN Edge maps the uptime to UTC itself and corrects for the device's clock drift. The device needs no SNTP.

The ESP takes over the processing that CAN Edge does on the Pi for the MCC 172. It uses the transport model of the GSV-32.

The [2026-12-16 upstream review](../superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#upstream-review-2026-12-16) records the GSV-pico 0.10.0 change to S24 scaling, its effect on CAN Edge's `raw` field, and the status of the IIS3DWB gateway input.

**Transport in the firmware.** The data stream and the shell run on the `transport::Port` interface ([transport.hpp](../../main/transport.hpp)), implemented for USB in [usb_cdc.cpp](../../main/usb_cdc.cpp) and for TCP in [tcp_port.cpp](../../main/tcp_port.cpp). The data go to USB **or** TCP. The processing queues have one reader each, so both at the same time would need a fan-out or the send buffer of [section 7](#7-transport-and-loss-protection). [Modules on core 0](datenpfad-und-verarbeitung.md#1-overview)

## 3. Data flow

The plan of this note. Built today are all boxes except the send buffer: frames go straight to TCP **or** USB, and the continuous raw stream carries the full 26.667 kHz instead of 10 kHz. The CAN Edge input is an open pull request.

```text
IIS3DWB 26.667 kHz ─► FIFO / SPI DMA ─► resampler 3/8 ─► 10 kHz XYZ
                                                    │
        ┌──────────────────────────┬────────────────┼──────────────────┐
        ▼                          ▼                ▼                  ▼
  window statistics        Welch spectrum    pre-trigger ring   optional raw stream
  (1 s, per axis)          (4096-point FFT)  (PSRAM)
        │                          │                │                  │
        └──► baseline + trigger ───┴──► event ──────┘                  │
                                                                       │
        frames (GSV-32 envelope) ─► send buffer (PSRAM) ─► TCP :5001 / USB CDC
                                                                       │
                                     CAN Edge input ─► point spool ─► InfluxDB
```

**Core assignment:**
- Core 1: acquisition, resampling, statistics, FFT and triggering in the capture task (priority 8), and below it the TinyUSB task (priority 5).
- Core 0: Wi-Fi, TCP, the data stream task that builds and sends the frames, the shell, and saving to flash.

## 4. Signal chain: 26.667 kHz to 10 kHz

The IIS3DWB has a **fixed** output data rate of 26.667 kHz, nominal, with ±1 % typical tolerance. Its bandwidth is about 6.3 kHz ([sensor accuracy](erste-inbetriebnahme.md#5-sensor-accuracy), [IIS3DWB datasheet, output data rate](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=25)). 10 kHz is therefore not a sensor setting and must be computed on the ESP.

- **Exact ratio:** 26 666.67 Hz × 3/8 = 10 000 Hz. A polyphase FIR with interpolation 3 and decimation 8 hits 10 kHz exactly relative to the sensor clock. The firmware uses its own polyphase loop in [processing.cpp](../../main/processing.cpp) with the dot product of ESP-DSP ([9.4](#94-compiler-optimisation-and-esp-dsp-2026-12-04)), not the multi-rate FIR `dsps_firmr_init_f32` that this note first proposed.
- **Anti-aliasing:**
  - The output Nyquist frequency is 5 kHz, but the sensor passes up to about 6.3 kHz. The filter must suppress that range.
  - Built as designed: passband up to 4.5 kHz, stopband from 5.5 kHz, about 80 dB attenuation.
  - The filter has 405 taps at the 80 kHz intermediate rate, 135 per output phase.
  - Signal from 5.0 to 5.5 kHz folds only into the 4.5 to 5.0 kHz range. **0 to 4.5 kHz stays alias-free.**
- **Load:** about 10 000 outputs × 3 axes × 135 taps ≈ 4 million multiply-accumulates per second. Measured: 39.1 ms per 1 s window with ESP-DSP ([9.4](#94-compiler-optimisation-and-esp-dsp-2026-12-04)).
- **Rate tolerance:** the output follows the sensor clock, so it is 10 kHz ±1 % in absolute time. The frames carry sample indices and device uptime, and the gateway corrects the timing as it does for the GSV-32. For an exact frequency axis, `INFO` reports the frequency trim of the sensor (`INTERNAL_FREQ_FINE`). The firmware does not apply it.
- **Further rates:** the output rate is a constant in the firmware (10 kHz). The full 26.667 kHz are available as raw stream. 13.333 kHz (decimation by 2, nearly the full sensor bandwidth) was an idea and is not built.

## 5. On-device processing

### 5.1 Window statistics

The window is 1 s, which is 10 000 samples at 10 kHz. The statistics per axis use the **same definitions as CAN Edge** (`daq_processing.py`), so ESP and MCC 172 data stay comparable in Influx.

| Field | Definition |
| --- | --- |
| `value_mean` | Mean |
| `value_min`, `value_max` | Smallest and largest sample |
| `value_rms` | RMS of the AC part, `sqrt(mean((x - mean)^2))` |
| `value_kurtosis` | Pearson kurtosis `m4 / m2^2` (normal distribution = 3) |
| `value_samples` | Number of samples |
| `value_peak` | `max(abs(x - mean))`. This field is new and is needed for shock detection. |

The statistics are accumulated sample by sample, so the window needs no buffer. Float32 alone would lose precision over 10 000 samples, so the firmware sums short blocks in float32 and adds them up in double precision.

### 5.2 Spectrum

- ESP-DSP FFTs are radix-2 or radix-4, so their size is a power of two. A 10 000-point FFT like `numpy.rfft` in CAN Edge is therefore not possible.
- **Welch method.** 4096-point Hann segments with 50 % overlap, computed continuously at about 4.9 segments per second per axis. A spectrum averages all segments that ended within its averaging period.
  - Resolution: 2.44 Hz with 2049 bins from 0 to 5 kHz
  - Normalisation: same as `daq_amplitude_spectrum`, giving peak amplitude in m/s². A sine with amplitude *a* shows as *a*.
  - The averaging lowers the noise compared with the single 1 s FFT in CAN Edge. It also allows long averages, such as one smoothed spectrum per minute.
- **Envelope spectrum (stage 6, not connected; the module [`envelope`](envelope.md) is compiled and works differently from this plan):**
  - Band-pass with ESP-DSP biquads, for example 1 to 4 kHz. 5 kHz is above the alias-free range.
  - Then magnitude via Hilbert transform, mean removal, and Welch as above.
- **Size:** 2049 bins × 4 bytes = 8.2 KB per axis and spectrum type.
- **Built in stage 2** as proposed. Spectra run only in the full profile, not in monitoring. Segments are counted from the session start. A segment belongs to the period that contains its last sample, and periods are whole 1 s windows, so a 1 s period averages 4 or 5 segments. The FFT for one axis runs per sensor block, which keeps every block under the FIFO headroom of [9.1](#91-load-and-latency-budget-stage-1-firmware-2026-12-02).

### 5.3 Baseline and trigger

Three features are tracked per axis: `value_rms`, `value_peak` and `value_kurtosis`.

> [!NOTE] What the firmware does today: baseline v2 stage A
> - **Learned set.** Up to 3,600 single windows exactly, older ones up to 24 h as hourly histograms. Default horizon and learning time: 3,600 s.
> - **Band.** `lo` and `hi` are quantiles of the learned values (`q` = 0.99).
> - **Trigger.** `value > max(hi + k · spread, floor)` with `k` = 3. The event ends below `max(hi + k/2 · spread, 0.8 · floor)`. A drop below the band can trigger too.
> - **Saving.** The band is written to flash when it is first armed and then at most every 10 min.
>
> [Event detection](ereigniserkennung.md) explains it, the [design note](baseline-v2-design.md) gives the reasons.

**The first version (stage 3, 2026-12-02 to 2026-12-11), replaced.** It is kept here because recordings and the reasons for v2 refer to it.

- **Long-term median in two stages.** A 24 h median over 1 s values would need 86 400 values per feature, so the median is built in two stages:
  1. Minute median from 60 window values
  2. Ring of 1440 minute medians (24 h), with the median taken over the ring

  The scatter is estimated in the same two stages as **MAD** (median absolute deviation). Memory: 1440 × 2 values × 9 features × 4 bytes ≈ 100 KB.
- **Trigger condition:** `feature > median + k · 1.4826 · MAD` **and** `feature > absolute_floor`. The floor stops the sensor noise from triggering on a very quiet machine.
- **Fast path:** `value_peak` is also checked per 100 ms block. A short shock disappears in the 1 s RMS.
- **Hysteresis:** the event ends only when the feature has been below a lower threshold for a minimum time. Several triggers in a row extend one event, just as CAN Edge extends raw capture windows.
- **Learning:**
  - After the first start, the node only learns for a configurable time, for example 1 h, and triggers nothing.
  - During an event the baseline is frozen, so anomalies are not learned.
  - The baseline is written to NVS every few minutes and survives a restart.
- **Defaults:** set *k*, the floor and the times from real recordings. `capture_xyz.py` and the live view already provide that data.
- **How stage 3 was built** ([details](../usb-schnittstellen.md#45-baseline-triggers-and-events)) with these choices:
  - The MAD is taken over the ring of minute medians, not in a second two-stage chain. Median and MAD use the numpy definition (mean of the two middle values).
  - End threshold `max(median + k/2 · sigma, 0.8 · floor)`. The event ends after `post_s` quiet windows in a row, at `max_s`, or with the session. A trigger inside an event extends it.
  - The window trigger picks the channel with the largest distance in sigma. The fast path compares the peak of every 100 ms chunk, relative to the mean of the previous window, with the peak trigger.
  - Defaults: k = 6, floors 0.1 m/s² (RMS), 0.5 m/s² (peak), 6 (kurtosis), learn 3600 windows, pre 2 s, post 2 s, max 30 s. All settable with the shell command `trigger`.
  - [`scripts/events.py`](../../scripts/events.py) is the reference model. It replays the STATS frames of a recording and checks every EVENT frame and the event raw data.
- **Replaced by baseline v2 stage A** on 2026-12-11. Each window also sends a band group on the data port. Adoption of lasting changes and a fixed health reference are stages B and C. See [event detection](ereigniserkennung.md) and the [baseline v2 design note](baseline-v2-design.md).

### 5.4 Event recording and "smart compression"

The compression follows the data tiers. It is not lossy coding of the raw data.

| State | What is sent | Volume at 10 kHz |
| --- | --- | --- |
| Normal | Statistics every 1 s, spectrum every `spectrum_interval_s` | ~0.1 KB/s plus 25 KB per spectrum (3 axes) |
| Event | Additionally raw data at full resolution with pre-trigger and post-trigger, plus an event spectrum | 60 KB/s during the event |
| Optional | Continuous raw stream, for example for laboratory use | 60 KB/s |

The firmware measures about 1.0 KiB/s in monitoring, more than the table's estimate because of the band groups ([Wi-Fi page](../wifi-tcp.md#monitoring-rate-over-usb-and-tcp)). An event spectrum is not built.

- **Pre-trigger ring:** 10 s × 10 kHz × 6 bytes = 600 KB in PSRAM. An event sends, for example, 2 s before the trigger, the event duration and 2 s after the end, limited to a maximum length.
  - Stage 3 uses a ring of 2^18 samples (26 s, 1.5 MB in PSRAM) in raw counts. The data port sends the event range as RAW stream 1 with up to 500 samples per frame, after all other frames. Samples overwritten before they were sent show as a gap in the sample index.
- **Lossless raw compression** (idea, not built): delta coding plus Rice/Golomb per block. The gain depends on the noise floor and must be measured with real data. It is only worthwhile if Wi-Fi or the upload to Influx becomes the bottleneck.

## 6. Frame format

### 6.1 Envelope (as GSV-32)

All integers are **big-endian**, as in GSV-32.

| Field | Size | Content |
| --- | --- | --- |
| Prefix | 1 | `0xAA` |
| Frame type | 1 | See 6.3 |
| Length | 2 | Payload length in bytes, up to 65 535 |
| Payload | n | See below |
| CRC-16 | 2 | CRC-16/MODBUS over the frame type, length and payload |
| Suffix | 1 | `0x85` |

The CAN Edge parser (`Gsv32FrameParser`) resynchronises on `0xAA`, checks the CRC and the suffix, and skips unknown frame types by their length. The ESP input can reuse it with its own length limits. The GSV-32 parser accepts only 4096 bytes for frame types other than measurement frames.

### 6.2 Common payload header

Every ESP frame starts with:

| Field | Type | Purpose |
| --- | --- | --- |
| `config_number` | u32 | Starts at 1 in every session and rises when the spectrum interval or the profile changes during it |
| `sequence` | u32 | Frame counter across all types, restarts with every session. Used for gap detection. |
| `sample_index` | u64 | Raw data: first sample at the sensor rate. Statistics and spectrum: first 10 kHz sample of the window or period. Final status: total sensor samples. |
| `timestamp_us` | u64 | ESP uptime in µs: the block read time for raw data, the window end for statistics and spectra |

### 6.3 Frame types

The firmware uses `0xE0` INFO, `0xE1` RAW, `0xE2` STATS, `0xE3` SPECTRUM, `0xE4` STATUS, `0xE5` ERROR and `0xE6` EVENT. The numbers still have to be checked against the GSV-32 type table (`docs/GSV-32_Binaerprotokoll.md` in the GSV-pico repository). **The byte layout that counts is in [USB interfaces, frame format v1](../usb-schnittstellen.md#41-raw-mode-frame-format-v1).** The table below is the first plan:

| Type | Content after the header | Size |
| --- | --- | --- |
| `INFO` | Firmware version, sensor ID, output rate, scaling (61 µg/count at ±2 g), window length, Welch parameters. Sent once on connect and after every configuration change. | < 256 B |
| `STATS` | Per axis: mean, min, max, RMS, peak, kurtosis as float32 in m/s², plus the sample count | ~100 B per second |
| `SPECTRUM` | Axis, spectrum type (FFT or envelope), bin width, number of averaged segments, amplitudes as float32 | 8.2 KB per axis |
| `RAW_BLOCK` | 100 ms = 1000 samples × XYZ as i16 counts, plus a flag for event or continuous stream | ~6 KB |
| `EVENT` | Start or end, axis, triggering feature, value, median, MAD and threshold | < 64 B |
| `STATUS` | FIFO, SPI and tag errors, dropped blocks, send-buffer fill level, Wi-Fi RSSI and reconnects. Sent every 10 s. | < 128 B |

Raw blocks stay in sensor counts. This halves the size compared with float32, and the scaling comes from `INFO`. Statistics and spectra use m/s², as in the CAN Edge DAQ path.

What was built differently:

- `INFO` carries neither a firmware version nor a device identity. Over Wi-Fi, only the mDNS name contains the MAC address.
- `RAW_BLOCK` is the RAW frame with 64 samples at the sensor rate (stream 0), one per FIFO block. Since stage 3, stream 1 carries the 10 kHz raw data of events, up to 500 samples per frame. The stream number replaces the event flag.
- `EVENT` has a fixed body of 40 bytes: start or end, flags, axis, feature, event ID, value, median, MAD, threshold and the raw range. [Layout](../usb-schnittstellen.md#41-raw-mode-frame-format-v1)
- `SPECTRUM` is split into chunks of up to 1000 bins, three per axis. Every payload stays below the 4096-byte limit of the GSV-32 parser.
- `STATUS` is sent once per session with the final flag, and since baseline v2 as a group of ten band frames per window. The periodic status with RSSI and reconnects is not built.
- `ERROR` carries a short ASCII text, for example `sensor unavailable`.

## 7. Transport and loss protection

> [!NOTE] Built and not built
> **Built:** the TCP server, the same frames over USB, and the gap detection by `sequence` and `sample_index`. A capture starts 350 ms after the connection. If a frame cannot be sent within 4 s, the node closes the connection; if the RAM ring fills up, the capture ends.
> **Not built:** the send buffer in PSRAM and options A and B. The node does not send later what it measured while no client was connected.

- **Wi-Fi:**
  - The ESP is a TCP server on port 5001, the GSV-32 convention. It accepts one client and starts sending by itself.
  - CAN Edge connects, reconnects with backoff and detects a silent connection with its stale timeout. The GSV-32 reader already does all of this.
- **USB:** the same frames go over the CDC data port, so the same parser works on both paths. The shell port stays for configuration. Since stage 2 the data port uses this format. `capture_xyz.py` and `tools/xyz-live.html` read it, and `XYZ1` is gone.
- **Send buffer (proposed):**
  - All outgoing frames first go into a send buffer in PSRAM, for example 60 s of continuous raw data, about 3.6 MB.
  - If it overflows, raw blocks are discarded first. Statistics, events and status frames are kept.
  - The next `STATUS` frame reports what was discarded.
- **Gaps and duplicates:** `sequence` and `sample_index` show the gateway every gap. TCP alone only protects the open connection. After a disconnect, the ESP does not know which bytes arrived. Two options, neither of them built or decided:
  - **A (proposed):** after reconnecting, the ESP replays the frames from the last *N* seconds before the disconnect was detected, plus everything produced since. The gateway discards duplicates by `sequence`. The gateway still sends nothing, so the GSV-32 decision holds.
  - **B:** after connecting, the gateway sends a resume frame with the last received `sequence`, and the ESP continues from exactly there. This is exact and needs no duplicates. However, it deviates from "CAN Edge sends nothing" and needs a decision by the CAN Edge maintainer.
- **Time:** the ESP needs no SNTP. The gateway maps `timestamp_us` and `sample_index` to UTC (`DaqUtcTimeMap`, as for GSV-32). The ESP uses `config_number` and an uptime that jumps backwards to detect restarts.

## 8. Configuration

- Through the USB shell, by hand or with the [setup page](../xyz-setup.md). A return channel for configuration over Wi-Fi was decided on 2026-12-21 and is not built.
- Settings are stored in NVS (implemented 2026-12-11, [saved settings](einsatzprofile.md#3-saved-settings-and-band)). A new spectrum interval or profile increments `config_number` during a session and sends a new `INFO` frame. Range and SPI settings apply at the next session, which starts with its own `INFO`.

| Parameter | Proposed on 2026-12-02 | In the firmware |
| --- | --- | --- |
| `output_rate_hz` | 10000. Allowed: 10000, 13333, 26667 | 10000, fixed |
| `window_s` | 1 | 1, fixed |
| `spectrum_interval_s`, `spectrum_average_s` | 3600, 1 | one averaging interval: shell `spectrum <s>`, default 1 s, saved |
| `envelope_band_hz` | 1000 to 4000 | – |
| `raw_stream` | off | on in the full profile, off in monitoring |
| `trigger_k`, `trigger_floor_m_s2`, `trigger_hold_s` | set from recordings | `trigger`: k = 3, floors 0.1 m/s² (RMS), 0.5 m/s² (peak), 6 (kurtosis); [presets](einsatzprofile.md) change them |
| `learning_s` | 3600 | `trigger learn`, 30 s to 7 days, default 3600 s |
| `pre_trigger_s`, `post_trigger_s`, `event_max_s` | 2, 2, 30 | same defaults |
| Wi-Fi SSID and password | set via the shell, never in Git | shell |

## 9. Resource estimate

**Latest measurements:** core 1 is 18.9 % busy (2026-12-11) and 22.8 % while streaming the full rate over TCP (2026-12-16). In the TCP captures 166 KiB of internal heap stay free (largest block 124 KiB) and about 5 MB of PSRAM. The subsections keep the measurements of each stage with their date, so they show **how** the numbers came down, not the present state.

Charts and explanations of the measured values: [Resources and optimisation](ressourcen-und-optimierung.md).

The first estimates of 2026-12-02:

| Item | Estimate |
| --- | --- |
| Resampler | ~4 million MAC/s |
| Welch FFT | ~15 FFTs of 4096 points per second (3 axes) |
| Statistics and trigger | Negligible |
| Internal RAM | FFT buffers, filter delay lines, statistics |
| PSRAM | Pre-trigger ring 0.6 MB, send buffer up to 3.6 MB, baseline 0.1 MB |

Measured in stage 1: the resampler and statistics take 113 ms per 1 s window, which is 11 % of core 1 at 240 MHz. The estimate predicted fewer cycles. The plain C++ dot product leaves room for optimisation, for example with ESP-DSP's `dsps_dotprod_f32`.

### 9.1 Load and latency budget (stage 1 firmware, 2026-12-02)

Live check: a 5.5 s raw recording on the data port while the shell ran `stats` and `status`.

| Item | Value | Source |
| --- | --- | --- |
| Resampler and statistics | 114.4 ms per 1 s window, 11.4 % of core 1 | measured (`stats`) |
| Resampler cost per MAC | ~6.7 cycles (4 million MAC/s, scalar float loop) | derived from the measurement |
| SPI FIFO burst, busy-wait | ~31 % of core 1: 449 bytes at 5 MHz ≈ 0.72 ms per block, 417 blocks/s | calculated. Measured 34 % with status reads in [9.3](#93-spi-clock-and-dma-burst-2026-12-04), now replaced by DMA |
| FIFO status reads | ~1–2 % of core 1: one or two short polling transactions per block | calculated |
| Total on core 1 | ~45 % | estimate |
| USB data rate | 164.1 KiB/s at the host, equal to 403 bytes × 416.7 frames/s | measured |
| RAM ring | peak 1 of 128 blocks; no FIFO, SPI, tag or ring errors | measured (`status`) |
| Free heap | 274 KB, largest block 224 KB | measured (`status`) |

Latency on the device:

- **Raw data:** about 3 to 10 ms. The oldest sample in the sensor FIFO is about 6 ms old on average when the capture task wakes (*model*; the wakes are 7.4 ms apart on average since the INT1 fix). Then come 0.74 ms SPI, about 0.3 ms DSP per block, up to 1 ms tick of the USB task and up to 1 ms USB frame. Host drivers add more.
- **STATS:** the 1 s window plus 2.5 ms group delay of the resampler (405 taps at 80 kHz).
- **Headroom:** the sensor FIFO holds 512 entries, about 19 ms. With timed reads about 13 ms are left on average (*model*). The capture task must never block longer than that, including FFT work in stage 2. The RAM ring buffers about 307 ms towards USB.

`spi_device_polling_transmit` busy-spins until the transaction ends ([ESP-IDF SPI master, polling transactions](https://docs.espressif.com/projects/esp-idf/en/release-v6.0/esp32s3/api-reference/peripherals/spi_master.html), section "Polling Transactions"). The DMA therefore saved no CPU time in this version, and the 31 % is a calculation. [Section 9.3](#93-spi-clock-and-dma-burst-2026-12-04) measures and removes this wait.

### 9.2 Measured in stage 2 (2026-12-02)

Recordings of 30 s, 15 s with the shell test and 20 s with an interval switch, all without FIFO, SPI, tag or dropped-block errors.

| Item | Value |
| --- | --- |
| Resampler, statistics and Welch spectrum | 164 ms per 1 s window, 16 % of core 1. The spectrum adds about 50 ms |
| Spectrum accuracy | Largest deviation from numpy at 0.24 % of the tolerance (`2e-5` × largest bin + `1e-3` relative) |
| RAM ring peak | 19 of 128 blocks. The nine SPECTRUM frames of about 36 KB delay raw blocks towards USB by about 40 ms |
| Static RAM | 307 KB of 342 KB DIRAM. Largest buffers: spectrum ring 52 KB, capture ring 48 KB, FFT work 32 KB, spectrum slot and power sums 24.6 KB each, Hann window 16 KB |
| Free heap | 98 KB, largest block 52 KB (stage 1: 274 KB and 224 KB) |

Wi-Fi in stage 4 needs more internal RAM. Moving the spectrum ring and the pre-trigger ring to PSRAM in stage 3 frees most of it. A real FFT of half size with a quarter-wave cosine table would save another 40 KB by the estimate of that time; the [catalogue](optimierungen.md) now expects about 24 KB.

The XIAO ESP32S3 has 8 MB PSRAM. Stage 3 enables it in `sdkconfig.defaults` (octal, 80 MHz, `CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY`).
- With PSRAM, ESP-IDF 6.0.2 compiles for the ESP32-S3 with `-mdisable-hardware-atomics` (`STDATOMIC_S32C1I_SPIRAM_WORKAROUND`). `std::atomic<uint32_t>` is then no longer lock-free at compile time. The atomics in the SPSC queues of `xyz_capture.cpp` and `monitor.cpp` live in internal RAM, where the runtime helpers still use the `S32C1I` instruction and are safe in interrupts. The `static_assert` now checks only the size.
- `EXT_RAM_BSS_ATTR` moves the spectrum ring, Hann window, power sums and spectrum slot (about 117 KB), the baseline (about 60 KB) and the event raw ring (1.5 MB) to PSRAM. The build uses 204 KB of 342 KB DIRAM instead of 307 KB. `status` on the hardware shows 199 KB free heap (largest block 152 KB, stage 2: 98 KB) and 6479 KB free PSRAM.

### 9.3 SPI clock and DMA burst (2026-12-04)

The shell command `status` now measures core 1: `busy` is the time the capture task does not wait, and `SPI` is the CPU time in SPI driver calls, including the FIFO status reads. The shell commands `spi clock <MHz>` and `spi poll|dma` switch the burst for the next capture, so all four variants ran on one firmware. Stage 3 firmware, 30 s each, at rest:

| Variant | Core 1 busy | SPI | SPI per block | Ring peak | Errors |
| --- | --- | --- | --- | --- | --- |
| 5 MHz, polling (before) | 57.4 % | 34.3 % | 823 µs | 21 | none |
| 10 MHz, polling | 42.1 % | 18.7 % | 449 µs | 18 | none |
| 5 MHz, DMA (**default**) | 29.5 % | 5.4 % | 129 µs | 14 | none |
| 10 MHz, DMA | 28.7 % | 4.7 % | 113 µs | 15 | none |

- **DMA removes the wait.** The burst of block n+1 runs while the CPU unpacks and processes block n (`resampler`, statistics, spectrum, monitor, about 21 % of core 1). What remains is the FIFO status read, queueing and the interrupt.
- **10 MHz adds little with DMA** and has no timing margin: the datasheet gives SDO valid after at most 50 ns (`tv(SO)`), which is the full half period at 10 MHz ([datasheet, page 8](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=8)). The ESP32-S3 cannot delay the MISO sample point (`spi_ll_set_miso_delay` is empty on this target). The default therefore stays at 5 MHz. `spi clock 10` remains available. Every capture start reads registers with known values 256 times (four at the time, five today) and stops with an SPI error on any mismatch; all variants showed 0 mismatches.
- **Data unchanged:** `window_stats.py check` passed for the 5 MHz and 10 MHz DMA recordings (30 windows and 30 spectra each, worst spectrum error 0.25 % of the tolerance).
- The calculated 31 % for the burst in [9.1](#91-load-and-latency-budget-stage-1-firmware-2026-12-02) was close: measured is 34 % including the status reads.
- Latency: a block is processed one loop later than before, at most one block period (2.4 ms).
- **1 h run with the default (5 MHz, DMA)**, 2026-12-04: 96,015,232 samples in 3600 s, 3600 windows and 3600 spectra, no FIFO, SPI, tag or dropped-block errors, ring peak 16 of 128 blocks. Core 1 stayed at 29.1 to 29.4 % busy, SPI at 5.3 to 5.5 %. The recording contains handling of the board (a shock to ±2 g at 1552 s, while the baseline was still learning) and one fast-path event at 3596 s with a z peak of 0.514 m/s² against the 0.5 m/s² floor. No isolated single-sample jumps in quiet sections: the largest is 1830 counts at a noise of about 200 counts, while a flipped upper bit would jump by at least 2048.

### 9.4 Compiler optimisation and ESP-DSP (2026-12-04)

`sdkconfig.defaults` now sets `CONFIG_COMPILER_OPTIMIZATION_PERF` (`-O2`) instead of the debug default `-Og`. Assertions stay enabled. The resampler computes its dot product with `dsps_dotprod_f32` from ESP-DSP. On the ESP32-S3 its SIMD path needs 16-byte aligned inputs and a length divisible by 4, otherwise it falls back to the scalar version. The firmware therefore keeps each polyphase branch four times, shifted by 0 to 3 samples and padded to 140 taps, in internal RAM (6.6 KiB), and starts the dot product at the aligned history index.

`stats` now splits the processing time with the CPU cycle counter into resampler, statistics, spectrum and monitor. `resampler plain|dsp` switches the dot product for the next capture. 60 s captures at rest, 5 MHz with DMA:

| Build | Core 1 busy | SPI | `DSP` per window | Resampler | Statistics | Spectrum | Monitor |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `-Og`, plain loop (before) | 29.1 % | 5.2 % | 206.7 ms | – | – | – | – |
| `-O2`, plain loop | 27.8 % | 4.3 % | 205.0 ms | – | – | – | – |
| `-O2`, plain loop, with split counters | 28.7 % | 4.4 % | 213.5 ms | 96.1 ms | 10.4 ms | 57.9 ms | 25.7 ms |
| `-O2`, ESP-DSP (**default**) | **23.0 %** | 4.5 % | **156.7 ms** | **39.1 ms** | 10.5 ms | 58.3 ms | 25.2 ms |

- **`-O2` brings little:** 1.3 points, most of it in the SPI driver. The hot loops wait on memory: the taps came from flash, spectrum and monitor work on PSRAM.
- **ESP-DSP cuts the resampler by 59 %,** 5.7 points of core 1. The split counters cost about 8 ms per window. About 24 ms per window are per-block overhead outside the four parts.
- **Data unchanged:** `window_stats.py check` passed for both resampler variants (60 windows and 60 spectra each, worst spectrum error 0.29 % of the tolerance). No FIFO, SPI, tag or dropped-block errors, ring peak 14 of 128 blocks.
- **Memory:** static DIRAM 208,763 of 341,760 bytes. `status` shows 194 KB free heap, largest block 144 KB, 6479 KB free PSRAM.

## 10. Gateway side (CAN Edge)

This part belongs in the CAN Edge repository and needs to be agreed with its maintainer. A read-only input for this node is an [open pull request](https://ds1515.me-systeme.de/m.ziebura/can_edge/pulls/3); the list below is the plan of this note.

- **New input protocol.** It is like `gsv32`: one TCP thread per device, the frame parser from `gsv32_protocol.py` with ESP limits, and the time mapping as for GSV-32.
- **Writing to Influx:**
  - `STATS` → fields as for DAQ (`value_mean`, `value_rms`, `value_kurtosis`, …) with tag `axis` = x, y or z
  - `SPECTRUM` → points with the tags `frequency_hz` and `analysis` as for DAQ
  - `RAW_BLOCK` from events → raw points
  - `EVENT` and `STATUS` → their own fields or `runtime.json`
- **Discarding duplicates** by `sequence` (option A) or sending the resume frame (option B).

## 11. Stages

| Stage | Content | Done when |
| --- | --- | --- |
| 1 ✅ | Resampler and window statistics. Results as STATS frames in the XYZ1 stream and via the shell command `stats`. [Details](../usb-schnittstellen.md#44-statistics-and-spectra-at-10-khz) | Done 2026-12-02: 60 of 60 windows match `window_stats.py check`, with the largest error at 5 % of the tolerance. A unit test checks a 1 kHz sine for unity gain. Load is 113 ms per window, 11 % of core 1 at 240 MHz. |
| 2 ✅ | Welch spectrum and the new frame format over USB. Python parser and verifier. Live view migrated. | Done 2026-12-02: 54 of 54 spectra in three recordings match `window_stats.py check`, with the largest error at 0.24 % of the tolerance. Statistics stay within 2.6 % of their tolerance. A switch from 1 s to 3 s during a recording produces a new INFO frame and correct periods. Load is 164 ms per window, 16 % of core 1. Free heap 98 KB, largest block 52 KB. 1 h run on 2026-12-02: 96.0 million samples, 3601 windows and 3601 spectra, no CRC error, gap or device error, RAM ring peak 44 of 128 blocks. |
| 3 ✅ | Enable PSRAM. Baseline, trigger and pre-trigger ring. Event frames. | In the firmware; its baseline has been replaced, see the next row. A 300 s recording with `trigger learn 120` and taps on the sensor gave 10 events, all from the 100 ms fast path, each with start and end frame. `events.py check` passed: no missed or extra triggers, no ambiguous decisions, 524,000 event raw samples without gaps, at most 1 count from the reference. Ring peak 24 of 128 blocks. The criterion "no event over 24 h at rest" was not shown for this version; the 24 h quiet test now belongs to the [field basics](einsatzprofile.md#5-open-points). |
| 3 → v2 🔧 | [Baseline v2 stage A](baseline-v2-design.md#9-stages-and-acceptance): band from window values, learning modes, band groups. Field basics: 8 MB flash with OTA slots, settings and band in NVS, presets, selectable range | Implemented 2026-12-11 and accepted on the bench with a still sensor. The knock check failed on 2026-12-16 ([known limit](baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength)). Open: the stop check with a person at the sensor, see the [project TODO](../../TODO.md). |
| 4 🔧 | Wi-Fi, TCP server, send buffer, replay (A or B) | **Partly built:** Wi-Fi and the TCP server are in the firmware. Send buffer and replay are not. The one-hour full-rate run failed on 2026-12-16 and passed on a good link on 2026-12-24 ([runs](../wifi-tcp.md#stability-at-full-rate)). Done when pulling the Wi-Fi for 30 s causes no gap at the gateway. |
| 5 🔧 | CAN Edge input (in the CAN Edge repository) | Open pull request. Done with data in Influx in the same shape as MCC 172 data |
| 6 | Envelope spectrum, optional raw compression and web configuration | As needed. The [setup page](../xyz-setup.md) is built. The [envelope analysis](envelope.md) is compiled but not connected |

The stages of this note end here. The next steps follow the [order of the interval mode plan](intervallbetrieb-und-betriebsarten.md#10-order): cycle result, replay on the PC, operating modes, sleep, speed input.

## 12. Open points

See the [project TODO](../../TODO.md) for the implementation order, active worktree handoffs and acceptance tests for latency and CAN Edge integration.

The projected gains and a suggested order of the optimisations are shown in [Resources and optimisation](ressourcen-und-optimierung.md#6-open-optimisations). [Section 5 there](ressourcen-und-optimierung.md#5-forecast-against-measurement) compares the forecasts with the measured gains.

**Open:**

- **To do: further optimisations.** Internal RAM is still tighter than CPU. The [optimisation catalogue](optimierungen.md) lists every open step with effort and benefit: recovery from a FIFO overrun, half-size real FFT, a task notification for the USB data task and spectra as fp16. Measure the heap again with a real gateway connection over one hour and before adding an HTTP server.
- **Idea for stage 6: web dashboard on the ESP.** A variant of `tools/xyz-live.html` served by the ESP itself. Details in [Resources, section 6](ressourcen-und-optimierung.md#idea-web-dashboard-on-the-esp).
- Frame type numbers and the GSV-32 type table
- Loss protection option A or B, to be decided with the CAN Edge maintainer
- Influx measurement name and tags for the ESP data
- Trigger defaults, to be set from recordings on the real machine
- Detection improvements from the [research](fehlererkennung-verbessern.md#what-this-changes-in-the-plan): a fixed health reference with an EWMA notice (stage C), frequency-band channels in shadow mode once the learned set is smaller, and envelope, order and track analysis on the gateway first
- Details of the [detection architecture](detection-architecture.md) after the decision of 2026-12-21 that the node evaluates locally: trigger budgets, control clips, data volume per year and the return channel
- Interval operation with sleep, a speed input and on-node bearing diagnosis, agreed as the target application on 2026-12-18. A load input beside the vibration sensor is not possible on Rev A. Continuous measurement stays for bench setups and training runs. [Interval mode and operating modes](intervallbetrieb-und-betriebsarten.md) · [Power consumption and sleep](energiesparmodus-und-sleep.md) (concept, nothing implemented)
- Several ESP nodes on one gateway: device identity in `INFO`, such as MAC or serial number, as with `instance.id`
- Wi-Fi provisioning and security of port 5001 on the network

**Done, with the measured effect:**

- **SPI by DMA.** The capture task reads burst n+1 while it processes burst n. Core 1 dropped from 57.4 % to 29.5 %. [Measurements](#93-spi-clock-and-dma-burst-2026-12-04)
- **Compiler optimisation and ESP-DSP resampler.** `-O2` and `dsps_dotprod_f32` took core 1 from 29.1 % to 23.0 %. [Measurements](#94-compiler-optimisation-and-esp-dsp-2026-12-04)
- **PSRAM** (stage 3) for the spectrum ring, spectrum slot, power sums and Hann window. Free heap rose from 98 to 199 KB. [Measurements](#92-measured-in-stage-2-2026-12-02)
- **2026-12-11: 8 MB flash with two OTA slots, code executing from PSRAM, settings and band in NVS.** The slots exist; the firmware has no update function yet. See the [optimisation catalogue](optimierungen.md#done) and [deployment profiles](einsatzprofile.md).
- **2026-12-11: capture ring and Wi-Fi buffers in PSRAM.** Free heap after a full-rate capture rose from 135 to 183 KB with the Wi-Fi code included. With Wi-Fi connected and the full stream over TCP, 103 KB stayed free with a largest block of 62 KB, and the station took about 80 KB. Since 2026-12-16 smaller Wi-Fi and TinyUSB buffers leave 166 KB free with a largest block of 124 KB. See the [Wi-Fi page](../wifi-tcp.md#memory).

## Related pages

- [Data path and processing](datenpfad-und-verarbeitung.md): how the implemented firmware moves and processes a block
- [Event detection](ereigniserkennung.md) and [baseline v2 design](baseline-v2-design.md): the detection that replaced the stage 3 baseline
- [USB interfaces](../usb-schnittstellen.md) and [Wi-Fi and TCP](../wifi-tcp.md): the implemented frame format, ports and commands
- [Resources and optimisation](ressourcen-und-optimierung.md) and [optimisation catalogue](optimierungen.md): measured load and memory, open optimisations
- [Interval mode and operating modes](intervallbetrieb-und-betriebsarten.md): the target application agreed on 2026-12-18
- [Detection architecture](detection-architecture.md): how node, gateway and server share the detection
