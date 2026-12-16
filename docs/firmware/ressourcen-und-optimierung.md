# Resources, latency and optimisation

[Project overview](../../README.md) · [Optimisation catalogue](optimierungen.md) · [Data path and processing](datenpfad-und-verarbeitung.md) · [Concept, section 9](sensorknoten-konzept.md#9-resource-estimate)

This page shows where the firmware spends CPU time and memory, how long a sample takes to reach USB, what each optimisation brought compared with its forecast, and what the open optimisations should bring. The detailed numbers and to-dos are in the [concept, section 9](sensorknoten-konzept.md#9-resource-estimate) and [section 12](sensorknoten-konzept.md#12-open-points).

**In short:**

- **Core 1 is now 19 % busy instead of 57 %** (2026-12-11). The DMA burst (57 → 30 %), `-O2` and the ESP-DSP resampler (→ 23 %, 2026-12-04) and code executing from PSRAM (→ 19 % with baseline v2 stage A) did most of it.
- **Internal RAM doubled, and Wi-Fi fits.** PSRAM in stage 3 moved four large buffers out of internal RAM. Free heap rose from 98 to 199 KiB. The Wi-Fi code lowered it to 135 KiB after a capture, and moving the capture ring to PSRAM raised it to 183 KiB (2026-12-11). With Wi-Fi connected and the full stream over TCP, 103 KiB stayed free with a largest block of 62 KiB. Smaller Wi-Fi and TinyUSB buffers raised that to 166 KiB and 124 KiB (2026-12-16).
- **Latency is fine.** A block of raw data leaves the ESP 3 to 5.5 ms after the sensor sampled it.
- **Forecasts were close for SPI, too high for PSRAM and missing for the compiler and ESP-DSP.** [Section 5](#5-forecast-against-measurement) compares them.

The open optimisations, with effort, benefit and details, are collected in the [optimisation catalogue](optimierungen.md). Values marked *measured* come from the shell commands `stats` and `status` or from the build map file. Values marked *calculated*, *forecast* or *projected* follow from those measurements and the ESP-IDF documentation and still need a measurement on the board.

## 1. Where the data flows

```mermaid
flowchart LR
    S["IIS3DWB<br/>26.667 kHz"] -->|"read every 4 ms<br/>blocks of 64 samples"| F["Sensor FIFO<br/>512 entries"]
    F -->|"SPI burst by DMA, 449 bytes<br/>0.72 ms, CPU free"| C["Capture task<br/>core 1"]
    C --> R["RAM ring<br/>128 blocks, 48 KiB, PSRAM"]
    C --> D["Resampler (ESP-DSP), statistics<br/>Welch spectrum, monitor"]
    D --> P["Spectrum buffers, learned set<br/>event raw ring (PSRAM)"]
    R --> U["USB data task<br/>core 0"]
    D --> U
    U -->|"164 KiB/s"| H["PC"]
    U -.->|"stage 4"| G["Gateway over Wi-Fi"]
    classDef hot stroke:#f47230,stroke-width:3px
    class C,R hot
```

The orange frames mark the two places this page is mostly about: the capture task on core 1 costs CPU time, and the capture ring buffers the raw data until the USB or TCP side sends it. The ring lives in PSRAM since 2026-12-11.

## 2. CPU time on core 1

![Core 1 time budget: stage 1 about 44 percent and stage 2 about 49 percent, estimated. Stage 3 measured 57 percent with the polling burst, 30 percent with the DMA burst, 28 percent with -O2 and 23 percent with the ESP-DSP resampler. Baseline v2 stage A measured 22 percent with the code in flash and 19 percent with the code in PSRAM.](../assets/perf-core1-budget.svg)

| Step | Core 1 busy | SPI | Processing (`stats`) | Source |
| --- | --- | --- | --- | --- |
| Stage 1 | about 44 % | about 31 % | 114.4 ms | estimate, DSP measured |
| Stage 2 | about 49 % | about 31 % | 164 ms | estimate, DSP measured |
| Stage 3, polling burst, `-Og` | 57.4 % | 34.3 % | – | measured (`status`) |
| + DMA burst | 29.5 % (1 h: 29.1 to 29.4 %) | 5.4 % | 206.7 ms¹ | measured |
| + `-O2` | 27.8 % | 4.3 % | 205.0 ms | measured |
| + ESP-DSP resampler | 23.0 % | 4.5 % | 156.7 ms | measured 2026-12-04 |
| Baseline v2 stage A, code in flash | 22.4 % | 3.2 % | – (monitor 29.0 ms) | measured 2026-12-11 |
| + code executing from PSRAM (**today**) | **18.9 %** | 2.6 % | – | measured 2026-12-11, during a flash erase test |

¹ From a second run on the same `-Og` DMA firmware, at 29.1 % busy and 5.2 % SPI. It is the baseline for the `-O2` comparison.

Stage 3 added the baseline, the trigger and the event raw ring (the *monitor*), so processing grew from 164 to about 207 ms per window before the optimisations.

**Where the time goes.** Measured on 2026-12-04, before baseline v2. The `stats` command splits the processing time with the CPU cycle counter into four parts ([details](sensorknoten-konzept.md#94-compiler-optimisation-and-esp-dsp-2026-12-04)):

| Part | Plain loop | ESP-DSP |
| --- | --- | --- |
| Resampler | 96.1 ms | **39.1 ms** |
| Statistics | 10.4 ms | 10.5 ms |
| Spectrum | 57.9 ms | 58.3 ms |
| Monitor | 25.7 ms | 25.2 ms |
| `DSP` total, including per-block overhead | 213.5 ms | 156.7 ms |
| Core 1 busy | 28.7 % | 23.0 % |

Both columns ran on the same `-O2` firmware, switched with `resampler plain|dsp`. The split counters themselves cost about 8 ms per window (213.5 ms plain with counters against 205.0 ms without). The spectrum is now the largest part.

**What helped, step by step.**

1. **DMA burst.** `spi_device_polling_transmit` keeps the CPU spinning until the transfer ends ([ESP-IDF SPI master](https://docs.espressif.com/projects/esp-idf/en/release-v6.0/esp32s3/api-reference/peripherals/spi_master.html), section "Polling Transactions"). A queued interrupt transaction with two burst buffers lets the CPU process block n while block n+1 arrives. Core 1 dropped by 28 points. A faster SPI clock of 10 MHz halves the wait with polling (15 points) but adds less than one point with DMA, and it has no timing margin on the MISO line, so the default stays at 5 MHz.
2. **`-O2` instead of `-Og`.** Only 1.3 points, most of it in the SPI driver code (5.2 → 4.3 %). The hot loops are bound by memory, not by instructions: the resampler read its taps from flash, the spectrum and monitor work on buffers in PSRAM.
3. **ESP-DSP dot product.** `dsps_dotprod_f32` uses the SIMD instructions of the ESP32-S3, but only with 16-byte aligned inputs and a length divisible by 4. The firmware keeps every polyphase branch four times, shifted by 0 to 3 samples and padded to 140 taps, in internal RAM (6.6 KiB). The resampler dropped from 96 to 39 ms per window, 5.7 points of core 1.

4. **Code executing from PSRAM** (2026-12-11). Needed so that NVS writes do not stall the capture ([why](optimierungen.md#done)). It also took 3.5 points off core 1: on this board the octal PSRAM serves cache misses faster than the quad flash.

Core 0 runs the USB data task, the shell, the NVS store task and the band recomputation and is mostly idle. Wi-Fi and lwIP would run there later.

## 3. Latency

![Latency of one block: 2.4 ms FIFO fill, 0.72 ms SPI by DMA, 0.38 ms processing, up to 1 ms until the USB task runs and up to 1 ms on the bus. Below: the worst block uses about 3.6 ms of its 16.8 ms blocking budget.](../assets/perf-latency.svg)

| Step | Time | Source |
| --- | --- | --- |
| Samples wait in the FIFO until the next timed wake | about 7.4 ms for the oldest sample, on average | measured in the 1-hour run: 136 wakes per second, 3.1 blocks each. Before the INT1 fix: 2.4 ms ([why](datenpfad-und-verarbeitung.md#why-int1-is-off)) |
| SPI burst by DMA | 0.72 ms | calculated. The CPU processes the previous block meanwhile |
| Processing per block, on average | 0.38 ms | measured (156.7 ms / 417 blocks) |
| USB data task wakes up | up to 1 ms | `vTaskDelay(1)` at 1000 Hz tick rate |
| USB full-speed frame | up to 1 ms | USB bus timing |

The figure above and these totals were measured with the INT1 watermark interrupt. With the timed reads, add about 5 ms on average: a wake comes every 7.4 ms instead of every 2.4 ms, so the oldest sample of a wake leaves the ESP after about 10 ms. With the DMA burst a block is processed as soon as its transfer is done and the FIFO holds no further full block, so the latency did not grow. Window statistics come once per second by design, plus 2.5 ms group delay of the resampler (405 taps at 80 kHz).

**Blocking budget.** The sensor FIFO holds 512 samples, about 19 ms. A timed wake finds about 197 samples waiting on average, so about 12 ms are left. If the capture task stalls longer, the FIFO overruns and the recording stops with an error. The worst block uses about 3.6 ms: SPI, processing and one FFT axis of the Welch spectrum. The firmware spreads the FFT work over several blocks to stay inside this budget. Every new feature on core 1 has to respect it as well.

**Throughput.** In a 5.5 s check the PC received 164.1 KiB/s. That is exactly 403 bytes per block at 416.7 blocks per second, so the USB path keeps up on average. Short delays land in the RAM ring between the capture task and the USB data task.

| Run | Ring peak | Buffered time | Result |
| --- | --- | --- | --- |
| Stage 1, short runs | 1 of 128 blocks | 2.4 ms | no errors |
| Stage 2, 15 to 30 s | 19 of 128 blocks | about 46 ms | no errors |
| Stage 2, 1 h on 2026-12-02 | **44 of 128 blocks** | **about 106 ms** | 96.0 million samples, 3601 windows and 3601 spectra, no CRC error, gap or device error |
| Stage 3 with DMA, 1 h on 2026-12-04 | 16 of 128 blocks | about 38 ms | 96.0 million samples, 3600 windows and spectra, no error |
| `-O2` and ESP-DSP, 60 s each | 14 of 128 blocks | about 34 ms | no error, `window_stats.py check` passed |
| Capture ring in PSRAM, 60 s over USB, 2026-12-11 | 16 of 128 blocks | about 38 ms | as before the move, no FIFO, SPI or tag error |
| Capture ring in PSRAM, full rate over TCP, 2026-12-11 | 48 to 51 of 128 blocks | about 120 ms | 193.4 KiB/s at RSSI −65 dBm, no dropped block, CRC and sequence correct |

**Keep the ring at 128 blocks.** Short runs do not show the worst case, so every change to the USB path needs a 1 h run. The 1 h run of stage 2 once needed 44 blocks, and a 32-block ring would have dropped raw blocks at that moment. The ring moved to PSRAM at full size on 2026-12-11 instead of shrinking. Over TCP the peak reaches 51 blocks, so a 1 h run over Wi-Fi is still due.

## 4. Memory

### 4.1 Static internal RAM

![Static internal RAM: 300 KiB used after stage 2, 204 KiB after stage 3 and 200 KiB now. Spectrum ring, spectrum slot, power sums and Hann window moved to PSRAM in stage 3, the capture ring on 2026-12-11. FFT work buffer and TinyUSB buffers stay internal, the aligned resampler taps are new. Code added since stage 3, mostly Wi-Fi, used most of what the ring freed.](../assets/perf-static-ram.svg)

| Buffer | Stage 2 | Stage 3 | Now | Note |
| --- | --- | --- | --- | --- |
| Spectrum ring | 51.0 KiB | PSRAM | PSRAM | stage 3 |
| Capture ring | 48.0 KiB | 48.0 KiB | PSRAM | moved 2026-12-11 |
| TinyUSB CDC buffers (both ports) | 32.5 KiB | 32.5 KiB | 32.5 KiB | can shrink when Wi-Fi needs the room |
| FFT work buffer | 32.0 KiB | 32.0 KiB | 32.0 KiB | stays internal for speed |
| Spectrum slot | 24.0 KiB | PSRAM | PSRAM | stage 3 |
| Power sums | 24.0 KiB | PSRAM | PSRAM | stage 3 |
| Hann window | 16.0 KiB | PSRAM | PSRAM | stage 3. The forecast was a constant table in flash |
| Resampler taps, aligned | – | 6.6 KiB | 6.6 KiB | new for ESP-DSP |
| **Used / free** | **300 / 34 KiB** | **204 / 130 KiB** | **200 / 134 KiB** | of 334 KiB DIRAM |

Sizes come from `build/esp32s3_iis3dwb.map`, read with `esp_idf_size` and `nm`: stage 2 at commit `d9787b9`, stage 3 at commit `11e416f` on `main` (2026-12-04, before baseline v2), *now* at commit `4fda08e` (2026-12-11, Wi-Fi code included). Code added since stage 3, mostly Wi-Fi and lwIP, used most of the 48 KiB the ring freed in static RAM. 1 KiB is 1024 bytes. The concept rounds some of these values to decimal KB.

**PSRAM.** It holds the spectrum buffers, the capture ring, the 1.5 MB event raw ring and, the learned set of the band. Stage A stored it as 3.1 MB of float32 values; the hybrid learned set replaces that. Code executing from PSRAM takes about 270 KB more. With `CONFIG_SPIRAM_TRY_ALLOCATE_WIFI_LWIP`, Wi-Fi and lwIP take dynamic buffers from PSRAM where they can. With the Wi-Fi code, 2315 KiB of the 8 MB stay free with Wi-Fi off and 2250 KiB with Wi-Fi connected and streaming (2026-12-11; 6479 KiB before stage A). The hybrid build reserves about 485 KiB for it: about 441 KiB for the histories and 44 KiB scratch. The free heap after this change still needs a board measurement.

### 4.2 Free heap and Wi-Fi

![Free internal heap: 274 KiB in stage 1, 98 KiB in stage 2, forecast 261 KiB with PSRAM, measured 199 KiB in stage 3, 194 KiB after DMA, -O2 and ESP-DSP, 184 KiB with stage A and 172 KiB with code in PSRAM and the NVS store. The Wi-Fi code lowered it to 135 KiB, the capture ring in PSRAM raised it to 183 KiB. With Wi-Fi connected and TCP streaming, 103 KiB stayed free with a largest block of 62 KiB, and 166 KiB with a largest block of 124 KiB after the Wi-Fi and TinyUSB buffers shrank on 2026-12-16. The planned half-size FFT would give about 190 KiB. The Wi-Fi driver peak with default buffers was estimated at about 116 KiB, the station measured about 80 KiB.](../assets/perf-heap-vs-wifi.svg)

| State | Free heap | Largest block | Source |
| --- | --- | --- | --- |
| Stage 1 | 274 KiB | 224 KiB | measured (`status`) |
| Stage 2 | 98 KiB | 52 KiB | measured |
| Stage 2 with buffers in PSRAM | about 261 KiB | – | forecast (147 KiB buffers + 16 KiB Hann window) |
| Stage 3 with PSRAM | 199 KiB | 152 KiB | measured |
| DMA, `-O2`, ESP-DSP | 194 KiB | 144 KiB | measured 2026-12-04. The aligned taps cost 6.6 KiB |
| Baseline v2 stage A | 184 KiB | 136 KiB | measured 2026-12-11, while recording |
| + code in PSRAM, NVS store | 172 KiB | 128 KiB | measured 2026-12-11, while recording. The store task, its stack and NVS cost about 12 KiB |
| + Wi-Fi code, Wi-Fi off | 135 KiB | 92 KiB | measured 2026-12-11, after 30 s of full-rate USB capture (162 KiB idle) |
| + capture ring in PSRAM, Wi-Fi off | **183 KiB** | 136 KiB | measured 2026-12-11, after 60 s of full-rate USB capture (210 KiB idle) |
| Same, Wi-Fi connected, streaming over TCP | 103 KiB | 62 KiB | measured 2026-12-11 during a capture, monitoring and full-rate profile alike |
| **Now:** + smaller Wi-Fi and TinyUSB buffers, no Wi-Fi code in IRAM, streaming over TCP | **166 KiB** | 124 KiB | measured 2026-12-16 during full-rate captures ([details](../wifi-tcp.md#memory)) |
| With the planned RAM steps, Wi-Fi connected | about 190 KiB | – | projected ([section 6](#6-open-optimisations)) |

**Wi-Fi.** With default settings the Wi-Fi driver keeps 10 static receive buffers of 1.6 KB. In addition, up to 32 dynamic receive and 32 dynamic transmit buffers can be allocated at peak ([ESP-IDF Wi-Fi buffer usage](https://docs.espressif.com/projects/esp-idf/en/release-v6.0/esp32s3/api-guides/wifi-driver/wifi-performance-and-power-save.html)). That estimate was about 116 KiB before lwIP and the TCP windows. Measured on 2026-12-11, the connected station streaming over TCP takes about 80 KiB of internal RAM, because `CONFIG_SPIRAM_TRY_ALLOCATE_WIFI_LWIP` moves dynamic buffers to PSRAM. The same option raises the static receive buffers from 10 to 16 and adds 16 static transmit buffers, all internal. Since 2026-12-16 the node uses 6 receive and 8 transmit buffers and keeps the Wi-Fi driver code out of IRAM: 166 KiB stay free with a largest block of 124 KiB ([measurements](../wifi-tcp.md#memory)). An HTTP server or a second connection still needs a new measurement. The half-size FFT in section 6 would add about 24 KiB.

## 5. Forecast against measurement

![Forecast against measurement. Core 1 points freed: DMA SPI forecast 30, measured 27.9. 10 MHz forecast 15, measured 15.3. -O2 measured 1.3 and ESP-DSP 5.7, both without a forecast figure. Free heap with PSRAM: forecast about 163 KiB more, measured 101 KiB more. The aligned ESP-DSP taps cost 6.6 KiB. Capture ring to PSRAM: forecast 48 KiB, measured 48 KiB more.](../assets/perf-forecast-vs-actual.svg)

| Optimisation | Forecast | Measured | Why the difference |
| --- | --- | --- | --- |
| Interrupt/DMA SPI | about 30 points, core 1 to about 19 % (stage 2 load) | 27.9 points, 57.4 → 29.5 % | close. The 19 % target assumed the stage 2 load; stage 3 started from 57 % instead of 49 % |
| SPI at 10 MHz | about 15 points with polling | 15.3 points with polling, under 1 point with DMA | as forecast. Not the default: no timing margin on MISO |
| PSRAM for the large buffers | about 147 KiB for four buffers, plus 8 to 16 KiB for the Hann window | free heap +101 KiB (98 → 199 KiB), static DIRAM 300 → 204 KiB | the capture ring (48 KiB) stayed internal, and stage 3 added its own internal data |
| Capture ring to PSRAM | 48 KiB | free heap +48 KiB after a capture (135 → 183 KiB) and idle (162 → 210 KiB). Core 1 19.2 → 19.6 %, ring peak 16 blocks as before | as forecast |
| Hann window out of internal RAM | 8 to 16 KiB, as a constant table in flash | 16 KiB, moved to PSRAM instead | as forecast |
| `-O2` instead of `-Og` | "cheapest lever", no figure | 1.3 points; processing 206.7 → 205.0 ms | the hot loops wait on memory, not on instructions |
| ESP-DSP dot product | "part of the 11 %", no figure | 5.7 points; resampler 96.1 → 39.1 ms (−59 %) | SIMD needs aligned taps: costs 6.6 KiB internal RAM |

The lesson for the next forecasts: CPU forecasts based on transfer time were accurate, compiler gains were overrated, and every memory forecast needs a check of which buffers really move.

## 6. Open optimisations

![What is left to optimise. Projected internal RAM gains: half-size real FFT about 24 KiB. The capture ring moved to PSRAM on 2026-12-11, the TinyUSB buffers shrank on 2026-12-16. Core 1 split measured on 2026-12-04: SPI 4.5, spectrum 5.8, monitor 2.5, resampler 3.9, statistics 1.1 percent and a per-block rest of 5.2 percent.](../assets/perf-gains.svg)

| Optimisation | Projected effect | Change | How to check |
| --- | --- | --- | --- |
| **Half-size real FFT** (4096 real points through a 2048-point complex FFT) | about 24 KiB: 16 KiB work buffer and 8 KiB twiddle table. About 1 point of core 1, because the FFT share of the 58 ms spectrum roughly halves | medium | `window_stats.py check`, `stats` split |
| USB data task woken by notification | up to 1 ms less latency, fewer idle wakeups on core 0 | small | – |
| SPECTRUM as fp16 or dB in `uint16` | half the spectrum size on the wire and in PSRAM | medium, frame format | agree with the gateway first |

Done since stage 2: ✅ interrupt/DMA SPI, ✅ PSRAM, ✅ Hann window out of internal RAM, ✅ `-O2`, ✅ ESP-DSP in the resampler, ✅ 8 MB flash with two OTA slots, ✅ code executing from PSRAM (2026-12-11), ✅ capture ring and Wi-Fi buffers in PSRAM (2026-12-11), ✅ smaller Wi-Fi and TinyUSB buffers (2026-12-16). The [optimisation catalogue](optimierungen.md) has the complete list with effort and benefit, including the hybrid learned set and the planned recovery from a FIFO overrun.

### Suggested order

```mermaid
flowchart TD
    A["8 MB flash, OTA partitions<br/>capture ring to PSRAM<br/>done 2026-12-11"] --> C["Stage 4: Wi-Fi<br/>TCP to the gateway"]
    C --> B["Half-size real FFT"]
    C --> E["Stage 6: web dashboard"]
    F["USB task notification"] -.-> C
```

Core 1 has enough headroom for stage 4: at 19 % busy, the remaining CPU items are optional. Memory is what Wi-Fi needs.

### Idea: web dashboard on the ESP

A variant of the [live view](../live-view.md) could run directly on the ESP in stage 6.

- `tools/xyz-live.html` is 103.6 KB and 31 KB gzip-compressed, and it loads no external scripts. Embedded compressed in the firmware and served with `Content-Encoding: gzip`, it costs about 31 KB of flash and almost no RAM.
- A WebSocket replaces Web Serial. It carries STATS (about 90 bytes per second), the spectra and an optional 10 Hz snapshot for the tilt view, but no raw stream.
- One or two browser connections at most, because every connection needs its own TCP windows. The gateway connection has priority.

## 7. Measure again

1. Open the data port, for example with `python scripts/capture_xyz.py record COM12 check.xyz --seconds 30` or the [live view](../live-view.md). Opening it starts a recording. As in the [quickstart](../quickstart.md), `COM12` is the data port and `COM10` the shell port. Replace them with yours.
2. In the shell, run `stats` for the processing time per window and its split, and `status` for the load of core 1, the ring peak, errors and free memory. For the ring peak, record for 1 h, because short runs miss the worst case.
3. For an A/B comparison on one firmware, switch with `spi clock <MHz>`, `spi poll|dma` or `resampler plain|dsp` between two recordings.
4. For the static RAM, build and run `python -m esp_idf_size build/esp32s3_iis3dwb.map` in an ESP-IDF shell.
5. Enter the new values at the top of `scripts/generate_performance_charts.py` and in the [concept](sensorknoten-konzept.md#9-resource-estimate).

## Regenerate the charts

The seven charts, including the [optimisation catalogue](optimierungen.md) matrix, are generated from the constants at the top of the script. Each constant names its source. The script needs no third-party packages. The charts follow the light or dark colour scheme of the viewer.

```powershell
python scripts/generate_performance_charts.py
```
