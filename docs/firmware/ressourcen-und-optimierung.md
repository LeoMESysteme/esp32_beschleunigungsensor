# Resources, latency and optimisation

[Project overview](../../README.md) · [Optimisation catalogue](optimierungen.md) · [Data path and processing](datenpfad-und-verarbeitung.md) · [Wi-Fi and TCP](../wifi-tcp.md)

This page answers how much of the ESP32-S3 the firmware uses, how much room is left for new functions, and how the numbers were obtained.

**Status 2026-12-25:** with Wi-Fi streaming at full rate, core 1 is about 23 % busy and 166 KiB of internal heap are free (build of 2026-12-16). PSRAM has 4,176 KiB free since the larger capture ring of 2026-12-24. The firmware has grown since 2026-12-16, and the rows with that date have not been measured again. A one-hour full-rate run over TCP passed on 2026-12-24 on a good link, and the supply current has not been measured. All numbers are for continuous measuring. The planned [interval mode](intervallbetrieb-und-betriebsarten.md) has its own [energy budget](interval-energy-budget.md).

<a id="firmware-size"></a>
<a id="full-rate-tcp-resources"></a>

| Resource | Used | Free | How it is known |
| --- | --- | --- | --- |
| Core 1, capture task at full rate | 19 to 23 % | 77 % on average, but no delay above [6 ms](#3-latency) | measured 2026-12-11 and 2026-12-16 |
| Internal RAM, static | 167 KiB | 167 of 334 KiB | build of 2026-12-16 |
| Internal heap, Wi-Fi on, full rate over TCP | – | 166 KiB, largest block 124 KiB | measured 2026-12-16 |
| PSRAM, 8 MB | about 3.9 MB | 4,176 KiB, 210 KiB with the three-axis bearing diagnosis on | measured 2026-12-24 ([capture ring](optimierungen.md#larger-capture-ring)) |
| App slot, 3 MiB | 907.7 KiB (29.5 %) | 2.11 MiB | build of 2026-12-16, 929,504 bytes |
| Data port at full rate | 196.6 KiB/s | USB full speed carries at most about 1,190 KiB/s | measured 2026-12-16, limit computed |

## Bench results

| Profile | Output | Date | Duration | Result |
| --- | --- | --- | ---: | --- |
| Full rate | USB | 2026-12-16 | 120 s | Passed, ring peak 17 of 128 blocks |
| Full rate | USB | 2026-12-09 | 1 h | Passed, 96.3 million samples without an error |
| Full rate | TCP | 2026-12-16 | 1 h | **Failed:** 87 aborted captures, 156.5 KiB/s on average |
| Full rate | TCP | 2026-12-24 | 1 h | Passed on a good link, 96.6 million samples without a loss, ring peak 36 of 2048 blocks |
| Monitoring | USB and TCP | 2026-12-13 | 60 s each | Passed, about 1.0 KiB/s each |
| Monitoring | TCP | 2026-12-12 | 1 h | Passed, 1,017 bytes/s, no events |

The aborts over TCP on 2026-12-16 came from pauses on the network that were longer than the capture ring of that time (0.3 s) could bridge. The ring now bridges 4.9 s. The cause of the pauses is still open. Heap and largest block stayed stable through all 87 reconnects. [Test log](../wifi-tcp.md#stability-at-full-rate)

## Power measurement (open)

Nobody has measured the supply current yet. Measure voltage and current at the supply input of the XIAO and sensor together:

- **Wi-Fi off:** compare idle and full-rate USB.
- **Wi-Fi on:** compare an idle connection, TCP monitoring, full-rate TCP and reconnects.
- **For each run:** record the commit, supply voltage, duration, average current and peak current.

[Power estimates](energiesparmodus-und-sleep.md) · [XYZ acceptance plan, section A2](../superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md)

<a id="1-where-the-data-flows"></a>
## 1. The two places that matter

The [data path overview](datenpfad-und-verarbeitung.md#1-overview) shows all tasks and buffers. Two of them decide whether the node keeps up:

- **The capture task on core 1.** It reads the sensor and runs all processing. If it is late, the sensor FIFO overflows ([section 3](#3-latency)).
- **The capture ring.** It holds raw blocks until USB or TCP takes them. If the receiver pauses for longer than 4.9 s, the ring is full.

## 2. CPU time on core 1

![Core 1 time budget: stage 1 about 44 percent and stage 2 about 49 percent, estimated. Stage 3 measured 57 percent with the polling burst, 30 percent with the DMA burst, 28 percent with -O2 and 23 percent with the ESP-DSP resampler. Baseline v2 stage A measured 22 percent with the code in flash and 19 percent with the code in PSRAM. Full rate over TCP measured 23 percent on 2026-12-16.](../assets/perf-core1-budget.svg)

Stages 1 to 3 are the [build steps of the concept](sensorknoten-konzept.md#11-stages). "Baseline v2 stage A" is the present [event detection](ereigniserkennung.md).

| Step | Core 1 busy | SPI | Processing (`stats`) | Source |
| --- | --- | --- | --- | --- |
| Stage 1 | about 44 % | about 31 % | 114.4 ms | estimate, DSP measured |
| Stage 2 | about 49 % | about 31 % | 164 ms | estimate, DSP measured |
| Stage 3, polling burst, `-Og` | 57.4 % | 34.3 % | – | measured (`status`) |
| + DMA burst | 29.5 % (1 h: 29.1 to 29.4 %) | 5.4 % | 206.7 ms¹ | measured |
| + `-O2` | 27.8 % | 4.3 % | 205.0 ms | measured |
| + ESP-DSP resampler | 23.0 % | 4.5 % | 156.7 ms | measured 2026-12-04 |
| Baseline v2 stage A, code in flash | 22.4 % | 3.2 % | – (monitor 29.0 ms) | measured 2026-12-11 |
| + code executing from PSRAM | 18.9 % | 2.6 % | – | measured 2026-12-11, during a flash erase test |
| + capture ring in PSRAM, over USB | 19.6 % | – | – | measured 2026-12-11 |
| Wi-Fi on, full rate over TCP | 22.8 % | – | – | measured 2026-12-16 |
| Before the half-size FFT, full rate over USB | 20.7 % | 2.8 % | 155.7 ms | measured 2027-01-02 |
| **Now**, half-size FFT, full rate over USB | **19.3 %** | 3.0 % | 139.0 ms | measured 2027-01-02 |

"Busy" is the time in which the capture task does not wait. The TinyUSB task also runs on core 1, at a lower priority and only in those waits, so its work is not included.

¹ From a second run on the same `-Og` DMA firmware, at 29.1 % busy and 5.2 % SPI. It is the baseline for the `-O2` comparison.

Stage 3 added the baseline, the trigger and the event raw ring (the *monitor*), so processing grew from 164 to about 207 ms per window before the optimisations.

**Where the time goes.** The `stats` command splits the processing time with the CPU cycle counter into four parts ([details](sensorknoten-konzept.md#94-compiler-optimisation-and-esp-dsp-2026-12-04)):

| Part | Plain loop, 2026-12-04 | ESP-DSP, 2026-12-04 | Now, 2027-01-02 |
| --- | --- | --- | --- |
| Resampler | 96.1 ms | **39.1 ms** | 44.3 ms |
| Statistics | 10.4 ms | 10.5 ms | 9.1 ms |
| Spectrum | 57.9 ms | 58.3 ms | **43.0 ms** |
| Monitor | 25.7 ms | 25.2 ms | 29.3 ms |
| `DSP` total, including per-block overhead | 213.5 ms | 156.7 ms | 139.0 ms |
| Core 1 busy | 28.7 % | 23.0 % | 19.3 % |

The last column has baseline v2, code in PSRAM and the [half-size FFT](datenpfad-und-verarbeitung.md#half-size-fft). The first two columns ran on the same `-O2` firmware, switched with `resampler plain|dsp`. The split counters themselves cost about 8 ms per window (213.5 ms plain with counters against 205.0 ms without). The resampler and the spectrum are now about equally large.

**What helped, step by step.**

1. **DMA burst.** `spi_device_polling_transmit` keeps the CPU spinning until the transfer ends ([ESP-IDF SPI master](https://docs.espressif.com/projects/esp-idf/en/release-v6.0/esp32s3/api-reference/peripherals/spi_master.html), section "Polling Transactions"). A queued interrupt transaction with two burst buffers lets the CPU process block n while block n+1 arrives. Core 1 dropped by 28 points. A faster SPI clock of 10 MHz halves the wait with polling (15 points) but adds less than one point with DMA, and it has no timing margin on the MISO line, so the default stays at 5 MHz ([measurements](sensorknoten-konzept.md#93-spi-clock-and-dma-burst-2026-12-04)).
2. **`-O2` instead of `-Og`.** Only 1.3 points, most of it in the SPI driver code (5.2 → 4.3 %). The hot loops are bound by memory, not by instructions: the resampler read its taps from flash, the spectrum and monitor work on buffers in PSRAM.
3. **ESP-DSP dot product.** Its SIMD path needs aligned filter taps in internal RAM, which cost 6.6 KiB ([how](datenpfad-und-verarbeitung.md#54-how-the-code-does-it)). The resampler dropped from 96 to 39 ms per window, 5.7 points of core 1.
4. **Code executing from PSRAM** (2026-12-11). Needed so that NVS writes do not stall the capture ([why](optimierungen.md#done)). It also took 3.5 points off core 1: on this board the octal PSRAM serves cache misses faster than the quad flash.

Core 0 builds and sends the frames, answers the shell, writes the settings and recomputes the band. Wi-Fi and lwIP run there too. Its load has not been measured.

## 3. Latency

**How old is a sample when it leaves the node?** Half of all samples reach the capture ring within 4.8 ms, 95 % within 9.8 ms, the oldest after 18 ms. Sending adds 1 to 2 ms over USB when the ring is empty.

![Distribution of the age of a sample when its block is published: median 4.8 ms, 95 percent within 9.8 ms, oldest 18 ms. Below: an average wake finds 165 of 512 FIFO entries and leaves 13 ms, the highest level of 350 entries leaves 6 ms.](../assets/perf-latency.svg)

The figure comes from a model of the capture loop, [`scripts/capture_cycle.py`](../../scripts/capture_cycle.py), that uses the measured step times. It reproduces the wake rate of the one-hour run, but nobody has measured the latency itself. [The loop over time, to try out](datenpfad-und-verarbeitung.md#22-one-block-step-by-step)

| Step | Time | How it is known |
| --- | --- | --- |
| Samples wait in the FIFO until the next wake | about 6 ms for the oldest one on average | model. One cycle takes 7.4 ms, measured over 1 h |
| SPI burst by DMA | 0.72 ms per block | computed. The CPU processes the previous block meanwhile |
| Processing | 0.38 ms per block on average | measured 2026-12-04 (156.7 ms / 417 blocks) |
| `data_stream` notices the block | up to 1 ms | `vTaskDelay(1)` at 1000 Hz tick rate |
| RAW frame on the USB bus | at least 0.34 ms | computed: 419 bytes, at most 1,216 bytes per 1 ms frame |

Statistics come once per second and carry the filter delay of 2.5 ms on top.

**How long may the capture task be held up?** The sensor FIFO holds 512 samples, about 19 ms. An average wake finds 165 entries, so about 13 ms are left. When a spectrum is due, three FFTs follow each other and the level can rise to about 350 entries: 6 ms are left. In the monitoring profile, without a spectrum, at least 12 ms are left (model). The model still uses the longer FFT of 2026-12-04; with the half-size FFT the highest level in 9.5 min was 247. Plan any new work on core 1 against those **6 ms**, not against the average load. A longer delay stops the recording with `fifo_overruns`.

**Throughput.** At full rate the node sends 196.6 KiB/s, computed from the frame sizes and measured over TCP ([per frame type](datenpfad-und-verarbeitung.md#91-which-frame-goes-next)). Short pauses of the receiver land in the capture ring:

| Run | Ring peak | Buffered time | Result |
| --- | --- | --- | --- |
| Stage 1, short runs | 1 of 128 blocks | 2.4 ms | no errors |
| Stage 2, 15 to 30 s | 19 of 128 blocks | about 46 ms | no errors |
| Stage 2, 1 h on 2026-12-02 | **44 of 128 blocks** | **about 106 ms** | 96.0 million samples, 3601 windows and 3601 spectra, no CRC error, gap or device error |
| Stage 3 with DMA, 1 h on 2026-12-04 | 16 of 128 blocks | about 38 ms | 96.0 million samples, 3600 windows and spectra, no error |
| `-O2` and ESP-DSP, 60 s each | 14 of 128 blocks | about 34 ms | no error, `window_stats.py check` passed |
| Capture ring in PSRAM, 60 s over USB, 2026-12-11 | 16 of 128 blocks | about 38 ms | as before the move, no FIFO, SPI or tag error |
| Timed FIFO reads, 1 h over USB, 2026-12-09 | 17 of 128 blocks | about 41 ms | 96.3 million samples, no error |
| Capture ring in PSRAM, full rate over TCP, 2026-12-11 | 48 to 51 of 128 blocks | about 120 ms | 193.4 KiB/s at RSSI −65 dBm, no dropped block, CRC and sequence correct |
| Full rate over TCP, 1 h, 2026-12-16 | full, 87 times | over 307 ms | recording stopped each time |

Over USB, 128 blocks were plenty. Over Wi-Fi they were not, so the ring has held [2048 blocks](optimierungen.md#larger-capture-ring) since 2026-12-24.

## 4. Memory

### 4.1 Static internal RAM

![Static internal RAM: 300 KiB after stage 2, 204 KiB after stage 3, 200 KiB on 2026-12-11 and 167 KiB since 2026-12-16.](../assets/perf-static-ram.svg)

| Buffer | Stage 2 | Stage 3 | 2026-12-11 | 2026-12-16 |
| --- | ---: | ---: | ---: | ---: |
| Spectrum ring | 51.0 KiB | PSRAM | PSRAM | PSRAM |
| Capture ring | 48.0 KiB | 48.0 KiB | PSRAM | PSRAM |
| TinyUSB CDC buffers, both ports | 32.5 KiB | 32.5 KiB | 32.5 KiB | 16.5 KiB |
| FFT work buffer, internal for speed | 32.0 KiB | 32.0 KiB | 32.0 KiB | 32.0 KiB |
| Spectrum slot | 24.0 KiB | PSRAM | PSRAM | PSRAM |
| Power sums | 24.0 KiB | PSRAM | PSRAM | PSRAM |
| Hann window | 16.0 KiB | PSRAM | PSRAM | PSRAM |
| Resampler taps, aligned for ESP-DSP | – | 6.6 KiB | 6.6 KiB | 6.6 KiB |
| Everything else: IRAM code, drivers, small buffers | 72 KiB | 85 KiB | 129 KiB | 112 KiB |
| **Used of 334 KiB** | **300 KiB** | **204 KiB** | **200 KiB** | **167 KiB** |
| **Free** | **34 KiB** | **130 KiB** | **133 KiB** | **167 KiB** |

The values come from the link maps of the commits `d9787b9` (stage 2), `11e416f` (stage 3), `4fda08e` (2026-12-11) and `c264d27` (2026-12-16). What is free here becomes heap at run time. Since 2027-01-01 the band task sorts in 14 KiB of internal RAM ([why](datenpfad-und-verarbeitung.md#band-task-and-fifo)): idle after a restart, `status` shows 170 KB free. The half-size FFT of 2027-01-02 halved the FFT work buffer to 16 KiB and saves another 12 KiB of tables on the heap: 185 KB free, also idle after a restart but without the tables.

**PSRAM.** The 8 MB were used like this at full rate over TCP on 2026-12-16. Since 2026-12-24 the capture ring takes 736 KiB more (768 instead of 48 KiB, and 16 KiB for its time stamps), and 4,176 KiB are free:

| Use | Size | How it is known |
| --- | ---: | --- |
| Static buffers | 2,197 KiB | link map, 2026-12-16. The [event raw ring](datenpfad-und-verarbeitung.md#32-all-buffers-at-a-glance) alone takes 1,536 KiB |
| Copy of the firmware code and constants | about 796 KiB | link map, 2026-12-16 |
| Wi-Fi, lwIP and the rest | about 125 KiB | what remains |
| Free | 5,074 KiB | measured 2026-12-16 |

### 4.2 Free heap and Wi-Fi

![Free internal heap over time: 98 KiB in stage 2, 199 KiB after buffers moved to PSRAM, 135 KiB with the Wi-Fi code, 183 KiB with the capture ring in PSRAM. With Wi-Fi connected and TCP streaming 103 KiB, and 166 KiB since the buffers shrank on 2026-12-16. Over USB 141 KiB before and 169 KiB after the half-size FFT of 2027-01-02.](../assets/perf-heap-vs-wifi.svg)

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
| **Now:** smaller Wi-Fi and TinyUSB buffers, no Wi-Fi code in IRAM, streaming over TCP | **166 KiB** | 124 KiB | measured 2026-12-16 during full-rate captures ([details](../wifi-tcp.md#memory)) |
| With the planned RAM steps, Wi-Fi connected | about 190 KiB | – | projected ([section 6](#6-open-optimisations)) |

**Why the Wi-Fi buffers were reduced.** `CONFIG_SPIRAM_TRY_ALLOCATE_WIFI_LWIP` moves the dynamic buffers to PSRAM, but it also raises the static receive buffers from 10 to 16 and adds 16 static transmit buffers, all in internal RAM. On 2026-12-11 the connected station took about 80 KiB. Since 2026-12-16 the node uses 6 receive and 8 transmit buffers and keeps the Wi-Fi driver code out of IRAM ([measurements](../wifi-tcp.md#memory)). The 116 KiB in the figure are the early estimate from the ESP-IDF defaults: 10 static receive buffers plus up to 32 dynamic ones each way, 1.6 KB each ([ESP-IDF Wi-Fi buffer usage](https://docs.espressif.com/projects/esp-idf/en/release-v6.0/esp32s3/api-guides/wifi-driver/wifi-performance-and-power-save.html)).

An HTTP server or a second connection needs a new measurement.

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

This section shows what the open steps would bring. The [optimisation catalogue](optimierungen.md) explains every step, with effort, benefit and what is already done.

![Spectrum time 59.1 ms with the full-size and 43.0 ms with the half-size FFT. Core 1 split measured on 2027-01-02: SPI 3.0, spectrum 4.3, monitor 2.9, resampler 4.4, statistics 0.9 percent and a per-block rest.](../assets/perf-gains.svg)

| Optimisation | Projected effect | Change | How to check |
| --- | --- | --- | --- |
| Half-size real FFT, built on 2027-01-02 | measured: 28 KiB more free internal RAM, 1.4 points of core 1 | medium | [table](datenpfad-und-verarbeitung.md#half-size-fft) |
| USB data task woken by notification | up to 1 ms less latency, fewer idle wakeups on core 0 | small | – |
| SPECTRUM as fp16 or dB in `uint16` | half the spectrum size on the wire and in PSRAM | medium, frame format | agree with the gateway first |
| Larger capture ring in PSRAM, built on 2026-12-24 | bridges Wi-Fi pauses of up to about 4 s with 768 KiB of PSRAM | small | a run on a link that loses packets |

### Idea: web dashboard on the ESP

A variant of the [live view](../live-view.md) could run directly on the ESP in stage 6.

- `tools/xyz-live.html` is 317 KB and 94 KB gzip-compressed (2026-12-22), and it loads no external scripts. Embedded compressed in the firmware and served with `Content-Encoding: gzip`, it costs that much flash and almost no RAM.
- A WebSocket replaces Web Serial. It carries STATS (115 bytes per second), the spectra and an optional 10 Hz snapshot for the tilt view, but no raw stream.
- One or two browser connections at most, because every connection needs its own TCP windows. The gateway connection has priority.

## 7. Measure again

1. Open the data port, for example with `python scripts/capture_xyz.py record COM12 check.xyz --seconds 30` or the [live view](../live-view.md). Opening it starts a recording. As in the [quickstart](../quickstart.md), `COM12` is the data port and `COM10` the shell port. Replace them with yours.
2. In the shell, run `stats` for the processing time per window and its split, and `status` for the load of core 1, the ring peak, errors and free memory. For the ring peak, record for 1 h, because short runs miss the worst case.
3. For an A/B comparison on one firmware, switch with `spi clock <MHz>`, `spi poll|dma` or `resampler plain|dsp` between two recordings.
4. For build size, record the byte count of `build/esp32s3_iis3dwb.bin` and the app slot size from `partitions.csv`. The [build workflow](../../.forgejo/workflows/build.yml) also reports size information for the linked app.
5. Record the commit, test date, profile, transport and duration with the results. For chart updates, record the source beside each value in `scripts/generate_performance_charts.py`.

## Regenerate the charts

The seven charts, including the matrix of the [optimisation catalogue](optimierungen.md), are generated from the constants at the top of the script. Each constant names its source. The latency figure uses the model in `scripts/capture_cycle.py`. The scripts need no third-party packages.

```powershell
python scripts/generate_performance_charts.py
```
