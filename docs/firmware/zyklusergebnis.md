# Cycle result

[Project overview](../../README.md) · [Interval mode and operating modes](intervallbetrieb-und-betriebsarten.md) · [USB data port format](../usb-schnittstellen.md#41-raw-mode-frame-format-v1) · [Detection architecture](detection-architecture.md)

> **Status, 2026-12-25: draft.** Step 1 of the [order](intervallbetrieb-und-betriebsarten.md#10-order). The fields, units and the frame layout still need the agreement of the gateway owner. The [protocol page](can-edge-protocol.md) is the entry for the gateway: connection, bearing section, loss and duplicates, storage, reader and questions. The frame type `0xE7` is provisional like `0xE0`–`0xE6`. The processing core computes the window, quality of the samples, features, spectrum summary and bands today and runs on the PC ([section 7](#7-processing-core-and-replay-on-the-pc)). The firmware sends the frame only while the [bearing diagnosis on trial](bearing-core.md#on-the-node-the-diagnosis-in-the-background) is on, as a shadow cycle. Interval mode does not run yet.

One measurement cycle ends with one cycle result. Every operating mode produces it with the same code: interval mode after each measurement, continuous mode as a shadow cycle, training runs in the background, and the PC replay from a recording. Learning, trends and the gateway use only cycle results.

**In short:**

- **One record per cycle,** 327 bytes with the default bands, 419 with the bearing diagnosis of one axis, in the GSV-32 style envelope of the data port: frame type `0xE7`, big-endian, CRC-16/MODBUS.
- **The record is self-contained:** node, boot, cycle number, window, quality, operating state, features, bands and the configuration, so it can be stored for years and compared without the frames around it.
- **Values the node cannot compute yet are NaN or marked as missing,** not left out: load, health reference and envelope, and the speed without speed pulses.
- **Extensible:** decoders read the length of the fixed part from the record and accept longer bodies. New sections follow the bands with their own header.
- **A compact status of 45 bytes** is the LoRa projection of the same record.

## 1. What a cycle is

1. The cycle restarts the resampler at the first sensor sample it is fed, a 64-sample block boundary. Samples before it repeat it, as at a session start.
2. A **pre-roll** of 64 outputs (about 6 ms, longer than the 135-input filter) is discarded. After it a restarted resampler gives the same samples as the running stream, so interval mode, shadow cycles and the replay agree. The cycle uses the plain dot product: the SIMD dot product of the 1 s windows sums in a different order, which would break the bit-for-bit equality.
3. The window takes `window samples` at 10 kHz after the [resampler](datenpfad-und-verarbeitung.md): **106,496 samples (10.65 s) by default**, which is 4096 + 50 · 2048 and 16384 + 11 · 8192. Both Welch sums then cover the window completely, with 51 and 12 segments. The window is half-open: `[first, first + window samples)`.
4. All values come from this window only. Nothing is carried over from earlier cycles except the references (health, baseline) and the counters.

## 2. Definitions of the values

| Value | Definition | Unit |
| --- | --- | --- |
| Mean, RMS, peak, kurtosis | As in STATS, over the whole window: RMS around the mean, peak = max(max − mean, mean − min), kurtosis = m4 / m2², not excess (Gaussian = 3), NaN without variance. Same moment sums as the firmware, flushed after every 64-sample block | m/s² |
| Crest factor | Peak / RMS, NaN when RMS is 0 | – |
| Welch spectrum | Periodic Hann, N = 4096, hop 2048, segments counted from the window's first sample. P̄k = mean of \|Xk\|² over the segments | – |
| Band RMS | Band set `machine`: edges 10, 200, 1000, 2400, 4500 Hz, half-open. Bin of an edge = ceil(Hz · N / 10000), so bins 5, 82, 410, 984, 1844. RMS = sqrt(16 / (3N²) · Σ P̄k). Same edges and formula as the [shadow band values](../research/band-energy-shadow.md#firmware-implementation) of the opt-in build `CONFIG_XYZ_SHADOW_BANDS`. A line within one bin of an edge splits between two bands | m/s² |
| Velocity RMS | 10–1000 Hz (ISO 20816 range), integrated in a second Welch sum with N = 16384 and hop 8192 (0.61 Hz bins): v² = 16 / (3N²) · Σ P̄k / (2π fk)² over bins 17 to 1638, × 1000 for mm/s. The finer bins keep the 1/f² weight accurate at shaft frequencies; with 2.44 Hz bins a line near 12 Hz would be off by about 20 % | mm/s |
| Strongest line | Largest P̄k from bin 2 upwards (bins 0 and 1 ignored), as the firmware's spectrum summary. Amplitude as in SPECTRUM: sqrt(P̄k) / Σ hann, doubled except for DC and Nyquist. The bin can flip between two lines of nearly equal height | bin, m/s² |
| Clipped samples | Sensor samples with at least one axis at −32768 or +32767, from the window's first output on | count |

16 / (3N²) is 2 / (N · Σ hann²) for the periodic Hann window: the one-sided Parseval sum. For a sine of amplitude a the band RMS is a / √2 and the velocity RMS a / (2πf √2).

**Limits.** Peak, crest and kurtosis over 10 s depend on single samples and are not comparable between window lengths; flag bit 8 marks a shortened window. The node computes the band edges and the velocity RMS with the nominal sensor rate, also when flag bit 1 says that the rate was measured. The sensor clock is at most about 1 % off: the real band edges are shifted by that share, and the velocity RMS of a line is wrong by the same share. The strongest line is a bin number. With flag bit 1 its frequency is bin · sensor rate · 3/8 / FFT size, otherwise bin · 10,000 / FFT size.

## 3. Frame layout

Envelope and common header as in [frame format v1](../usb-schnittstellen.md#41-raw-mode-frame-format-v1): `0xAA`, type `0xE7`, length, payload, CRC, `0x85`. Common header: configuration number, sequence, **sample index = first 10 kHz sample of the window** in its acquisition session, **timestamp = uptime in µs when the window was complete**. Uptime restarts after deep sleep, so order the cycles of one boot by cycle number, or by UTC.

The body has a fixed part of 236 bytes, then the bands, then optional sections. Offsets count from the start of the body. NaN means "not available". Floats are not aligned to 4 bytes: decode field by field, not with a struct overlay.

**A. Identity, window and quality**

| Offset | Type | Field | Meaning |
| --- | --- | --- | --- |
| 0 | u8 | Layout | 1 |
| 1 | u8 | Kind | 0 interval, 1 shadow cycle in continuous mode, 2 on command (`cycle now`), 3 replay on the PC |
| 2 | u16 | Fixed length | Bytes before the bands, 236 in layout 1. New fields go to the end of the fixed part and keep layout 1; decoders skip what they do not know. The layout number changes only for incompatible changes |
| 4 | u16 | Flags | Bit 0 UTC valid, 1 sensor rate measured, 2 speed valid, 3 load valid, 4 operating state steady, 5 health reference present, 6 learning, 7 envelope valid, 8 window shorter than configured, 9 speed from the test pulse generator of the node: no machine speed, bit 2 stays 0 and the verdict unknown |
| 6 | u16 | Algorithm revision | Version of the computation in section 2, 1 today |
| 8 | u32 | Node ID | Low 32 bits of the factory MAC, 0 unknown |
| 12 | u32 | Firmware version | major · 65536 + minor · 256 + patch, 0 for a build without a version number |
| 16 | u32 | Boot ID | Random after every start except waking from deep sleep |
| 20 | u32 | Cycle number | +1 per cycle, kept across deep sleep. A new boot starts at 1. Node ID, boot ID and cycle number together are unique |
| 24 | u32 | Configuration ID | Identifies the settings ([section 8](intervallbetrieb-und-betriebsarten.md#8-configuration)): the settings revision [`configRev`](../xyz-setup-protocol.md#read) that was completely in use at the start of the window. While a newer revision, or a part of it, waits for the next window or capture, the older one stands here. The startup and connection settings change no measurement and do not count for this ([use at the gateway](can-edge-protocol.md#113-profiles-trial-and-rollback)). The PC replay sends 0 |
| 28 | u32 | UTC or clock | Window start in seconds. With flag bit 0 since 1970 (UTC), without it since power-on on the node's own clock, which runs on in deep sleep. 0 without either |
| 32 | u32 | UTC age | Seconds since the last time synchronisation, `0xFFFFFFFF` never |
| 36 | u32 | Window samples | 10 kHz samples in the window. 0: no measurement in this cycle, all measured values are NaN ([cases](can-edge-protocol.md#5-rejected-and-missing-measurements)) |
| 40 | f32 | Sensor rate | Hz, nominal 26,666.67 or measured (flag bit 1) |
| 44 | u16 | FFT size | Of the band spectrum, 4096; hop is half of it |
| 46 | u16 | Velocity FFT size | 16384; hop is half of it |
| 48 | u8 | Range | Full scale in g |
| 49 | u8 | Quality | Bits: 0 gap, 1 saturation, 2 capture error; 0 = good. Same causes as the D2 health trend, but combinable |
| 50 | u16 | Clipped samples | Saturates at 65,535 |
| 52 | u16 | Lost blocks | FIFO overruns plus dropped blocks, saturating |
| 54 | u16 | Bus errors | SPI and tag errors, saturating |

The PC replay closes a window with lost blocks as short and sets the gap bit. Its values are kept, so the gateway decides. The interval mode is to do the same. The shadow cycle on the node sends nothing in this case: lost data ends the capture, the window is dropped and counted as broken off.

**B. Operating state**

| Offset | Type | Field | Meaning |
| --- | --- | --- | --- |
| 56 | f32 | Speed | rpm, mean over the window, NaN without speed input |
| 60 | f32 | Speed variation | (max − min) / mean over the window in % |
| 64 | f32 | Load | In the configured unit |
| 68 | u8 | Load unit | 0 none, 1 N, 2 kN, 3 N·m, 4 mV/V, 5 % |
| 69 | u8 | Operating state | Class number, 255 unknown |
| 70 | u16 | State map version | Version of the speed/load classes |
| 72 | f32 | Temperature | Node temperature in °C |
| 76 | u16 | Battery | mV, 0 without battery |
| 78 | u8 | State of charge | %, 255 unknown |
| 79 | u8 | Reserved | 0 |

**C. Features per axis.** From offset 80, for X, Y and Z one after the other, six f32 each: mean, RMS, peak, crest factor, kurtosis, velocity RMS (72 bytes, up to offset 151).

**D. Spectrum summary.** Offset 152: per axis the strongest bin (u16) and its amplitude (f32), 18 bytes. Offset 170: averaged segments of the band spectrum (u16).

**E. Health reference.** Offset 172: status (u8: 0 none, 1 learning, 2 normal, 3 notice), reserved (u8), notice channel mask (u16, bit = axis · 3 + feature), fixed reference revision (u32), adaptive baseline revision (u32), then nine f32 deviations for X/Y/Z × RMS, peak, kurtosis in the order of the D2 health trend, as a signed fraction of the reference (0.2 = 20 % above). The status stays 0 and the deviations NaN until the [health trend](health-trend.md) is connected; the firmware only compiles it. 48 bytes, up to offset 219.

**F. Envelope, bearing and verdict.** The verdict of the bearing diagnosis stays *unknown* until the [vote](bearing-core.md#on-the-node-the-diagnosis-in-the-background) has enough usable measurements. Offset 220: carrier low and high edge (u16 Hz each), envelope RMS (f32, m/s²), repetition frequency (f32, Hz), evidence (u8: 0 none, 1 single line, 2 harmonic series, 3 ambiguous, as in D4), verdict (u8: 0 unknown, 1 learning, 2 normal, 3 notice, 4 warning, 5 alarm), reserved (u16), up to offset 235. The bearing diagnosis is an optional section.

**G. Bands.** At the fixed length (offset 236): band set (u8, 1 = `machine`), band count n (u8, at most 8), the n + 1 edges (u16 Hz), then n × 3 f32 band RMS, axis by axis (X band 0 … n − 1, then Y, then Z). For `machine`: 2 + 10 + 48 = 60 bytes.

**Optional sections** follow the bands: section ID (u8), version (u8), length of the data (u16), data. A decoder skips unknown IDs and versions.

| ID | Section | Bytes | Layout |
| ---: | --- | ---: | --- |
| 1 | Bearing: geometry, state, reason, signal problems and per component order, score, confidence, status and owner | 92 with one axis, 148 with two, 204 with three | [Protocol page, section 4](can-edge-protocol.md#4-section-bearing) |

With `machine` and without a section the body has 296 bytes, the payload 320 and the frame 327 bytes.

## 4. Compact status for LoRa

The status tier of [section 6](intervallbetrieb-und-betriebsarten.md#6-data-tiers-and-transmission) is a projection of the cycle result into 45 bytes. Big-endian, scaled, saturating. Not available: u8 `0xFF`, u16 `0xFFFF`, i16 `0x7FFF`.

| Offset | Type | Field | Scale |
| --- | --- | --- | --- |
| 0 | u8 | Layout | 1 |
| 1 | u8 | Verdict | As in section F |
| 2 | u16 | Flags | As in section A |
| 4 | u16 | Cycle number | Low 16 bits |
| 6 | u8 | Operating state | As in section B |
| 7 | u8 | Quality | As in section A |
| 8 | u16 | Speed | 0.2 rpm, up to 13,106 rpm |
| 10 | i16 | Load | 0.01 of the configured unit |
| 12 | u8 | State of charge | % |
| 13 | 3 × u16 | Velocity RMS | 0.01 mm/s |
| 19 | 3 × u16 | RMS | 0.01 m/s² |
| 25 | 3 × u16 | Peak | 0.01 m/s² |
| 31 | 3 × u16 | Kurtosis | 0.01 |
| 37 | u16 | Envelope RMS | 0.001 m/s² |
| 39 | i16 | Largest health deviation | 0.1 %, signed |
| 41 | u32 | Configuration ID | |

The node ID comes from the LoRaWAN device address. 51 bytes is the LoRaWAN EU868 limit at the slowest data rates, and MAC commands sent along can take some of it (not checked against the regional parameters). Fragmenting raw clips over LoRa is a separate format.

## 5. Relation to the open detection branches

This section compares the cycle result with the detection work that was open on 2026-12-18. Since then the modules have become part of the firmware source: the band values send data only in the opt-in build `CONFIG_XYZ_SHADOW_BANDS`; the health trend and the envelope are compiled but not connected.

| Work | What the cycle result takes over |
| --- | --- |
| D3 band values, commit `9368625` | Band edges, bin rule and band RMS formula (section G). D3 sends 1 s values as STATUS flags 16, the cycle result the same quantity over the whole window |
| D2 health reference, commit `3ebf584`, and the [stage C prototype](../research/stage-c-prototype.md) | Channel order X/Y/Z × RMS, peak, kurtosis, the quality causes and the reference revision (section E) |
| D4 envelope, commit `51c4616` | Carrier band, evidence classes and repetition frequency (section F). D4 has its own FFT in `envelope.cpp`; unify it with `welch.cpp` before it is connected |
| Stage A threshold, commit `0e28c78` | Nothing: the trigger threshold belongs to the 1 s events, not to the cycle |
| Detection architecture, commit `82de94a` | Boot ID, half-open sample ranges, versioned operating states |

STATUS flags 16 is taken twice (planned notice STATUS in the baseline v2 design, D3 band values), so the cycle result uses its own frame type.

## 6. Questions for the gateway owner

They are on the protocol page, each with a recommended answer: [questions](can-edge-protocol.md#12-questions-for-the-gateway-owner).

## 7. Processing core and replay on the PC

The cycle computation is portable C++ in `main/` and builds for the PC unchanged. The firmware compiles all of it; `processing.cpp` uses the resampler and the window statistics for its 1 s windows.

| File | Content |
| --- | --- |
| [resampler.hpp](../../main/resampler.hpp) | Polyphase resampler 26.667 → 10 kHz, with the ESP-DSP or the plain dot product |
| [moments.hpp](../../main/moments.hpp) | Moment sums and window statistics |
| [welch.hpp](../../main/welch.hpp) | Portable FFT and Welch accumulator |
| [cycle.hpp](../../main/cycle.hpp) | Cycle processor: raw blocks in, cycle result out |
| [cycle_record.hpp](../../main/cycle_record.hpp) | Frame encoder and decoder of section 3 with the bearing section, compact status of section 4 |
| [cycle_bearing.hpp](../../main/cycle_bearing.hpp) | From the bearing core to the bearing section, with the hint rule for rolling element and cage |

The firmware's 1 s spectrum (`spectrum.cpp`) keeps ESP-DSP and spreads its FFTs over several blocks. Instead of shared source, the replay checks it against the portable Welch on every recording; spectra with a lost chunk are skipped and counted.

**Resources on the node.** One cycle processor allocates about 600 KB in PSRAM and 30 KB of internal RAM (`large_vector.hpp`), most of it for the 16384-point velocity sum, and runs its FFTs inside `feed()`. The [bearing diagnosis in the background](bearing-core.md#on-the-node-the-diagnosis-in-the-background) therefore stores the raw window first and computes in a task of the lowest priority. Measured there: **2.3 s for one window**, 2.9 s beside a full-rate capture ([steps](bearing-core.md#measured-on-the-board)).

[`tools/xyz_replay.cpp`](../../tools/xyz_replay.cpp) reads an `.xyz` recording of the full-rate profile (monitoring recordings have no raw stream) and

- recomputes every 1 s window and every spectrum and compares them with the recorded STATS and SPECTRUM frames;
- cuts cycles of a chosen window every chosen interval, as the interval mode would, and writes them as CSV and as `0xE7` frames.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\check_setup.ps1 -Keep
build-host\xyz_replay.exe docs\lokal\aufnahmen\stage3-tap-20261204.xyz --interval 60 --csv cycles.csv --frames cycles.cyc
```

On 2026-12-18 four full-rate recordings (60 to 300 s) matched the device: no value outside the tolerance, the largest deviation 7 % of it for the statistics and 0.6 % for the spectra.

| Compared with the device | Tolerance |
| --- | --- |
| Mean, minimum, maximum | 1e-4 m/s² + 1e-5 relative |
| RMS, peak | 1e-4 m/s² + 1e-4 relative |
| Kurtosis | 1e-3 relative |
| Spectrum bins | 1e-3 relative + 1e-5 of the largest bin of the axis |

The device uses the SIMD dot product and the ESP-DSP FFT, so the results agree closely but not bit for bit.

**Golden tests.** `scripts/check_setup.ps1` builds the host tests (`tests/*_test.cpp`) and the replay with the clang++ of Visual Studio, and replays the clips in `tests/fixtures/cycle/`: each clip must match its recorded frames, and its cycle results must match the expected CSV (1e-5 relative plus 1e-6 absolute, 1e-4 relative for kurtosis and crest, counts and bins exact). A clip that yields no compared window or no spectrum fails. `scripts/check.ps1` runs it after the firmware build. `knock-6s.xyz` is cut from the knock check of 2026-12-16 with [`scripts/cut_xyz.py`](../../scripts/cut_xyz.py) and replayed with a 2.46 s window (24,576 samples), so two cycles fit. After a wanted change of the computation, write the CSVs again with `check_setup.ps1 -UpdateFixtures` and review the diff.
