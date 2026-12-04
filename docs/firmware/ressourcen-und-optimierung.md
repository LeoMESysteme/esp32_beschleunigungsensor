# Resources, latency and optimisation

This page shows where the firmware spends CPU time and memory, how long a sample takes to reach USB, and what the open optimisations would bring. The detailed numbers and to-dos are in the [concept, section 9](sensorknoten-konzept.md#9-resource-estimate) and [section 12](sensorknoten-konzept.md#12-open-points).

**In short:**

- **Latency is fine.** A block of raw data leaves the ESP 3 to 5 ms after the sensor sampled it.
- **Core 1 is now 30 % busy.** Until 2026-12-04 the CPU busy-waited for every SPI burst from the sensor FIFO, and core 1 was 57 % busy in stage 3. The FIFO burst now runs by DMA while the CPU processes the previous block.
- **Internal RAM is the real bottleneck.** After stage 2 only 98 KiB of heap are free. The Wi-Fi driver alone may need more at peak. PSRAM in stage 3 must come before Wi-Fi in stage 4.

Values marked *measured* come from the shell commands `stats` and `status` or from the build map file. Values marked *calculated* or *projected* follow from those measurements and the ESP-IDF documentation and still need a measurement on the board.

## 1. Where the data flows

```mermaid
flowchart LR
    S["IIS3DWB<br/>26.667 kHz"] -->|"INT1 every 64 samples<br/>2.4 ms"| F["Sensor FIFO<br/>512 entries"]
    F -->|"SPI burst, 449 bytes<br/>0.72 ms busy-wait"| C["Capture task<br/>core 1"]
    C --> R["RAM ring<br/>128 blocks, 48 KiB"]
    C --> D["Resampler, statistics<br/>Welch spectrum"]
    R --> U["USB data task<br/>core 0"]
    D --> U
    U -->|"164 KiB/s"| H["PC"]
    U -.->|"stage 4"| G["Gateway over Wi-Fi"]
    classDef hot stroke:#f47230,stroke-width:3px
    class F,C hot
```

The orange frames mark the two places this page is mostly about: the SPI read from the FIFO costs CPU time, and the buffers around the capture task cost internal RAM.

## 2. CPU time on core 1

![Core 1 time budget: stage 1 about 44 percent and stage 2 about 49 percent, estimated. Stage 3 measured 57 percent with the polling burst and 30 percent with the DMA burst.](../assets/perf-core1-budget.svg)

| Item | Stage 1 | Stage 2 | Source |
| --- | --- | --- | --- |
| Resampler and statistics | 114.4 ms/s, 11.4 % | 11.4 % | measured (`stats`) |
| Welch spectrum | – | about 50 ms/s, 5 % | measured (`stats`: 164 ms per window) |
| SPI burst busy-wait | about 31 % | about 31 % | calculated |
| FIFO status reads | about 1.5 % | about 1.5 % | calculated |
| **Total** | **about 44 %** | **about 49 %** | |

Stage 3 measured with the `Core 1` line of the shell command `status` ([details](sensorknoten-konzept.md#93-spi-clock-and-dma-burst-2026-12-04)): 57.4 % busy with the polling burst at 5 MHz, of which 34.3 % is SPI including the status reads. With the DMA burst it is 29.5 %, of which 5.4 % is SPI. Processing grew to about 21 % of core 1 with the monitor and spectra of stage 3.

**Why the SPI share is so large.** Each block is a 449-byte SPI transfer at 5 MHz, which takes 0.72 ms. The firmware calls `spi_device_polling_transmit`, and that function keeps the CPU spinning until the transfer ends ([ESP-IDF SPI master](https://docs.espressif.com/projects/esp-idf/en/release-v6.0/esp32s3/api-reference/peripherals/spi_master.html), section "Polling Transactions"). The DMA moves the bytes, but the CPU waits anyway. At 417 blocks per second this adds up to about 31 % of core 1.

**What helped.** A queued interrupt transaction lets the CPU do other work during the transfer. The firmware now uses it with two burst buffers. The IDF documentation gives about 34 µs per interrupt transaction instead of about 17 µs for polling, so the extra overhead is only about 0.7 % of core 1. Measured, core 1 dropped by 28 points. A faster SPI clock of 10 MHz halves the wait with polling (15 points measured) but adds less than one point with DMA, and it has no timing margin on the MISO line, so the default stays at 5 MHz.

Core 0 runs the USB tasks and the shell and is mostly idle. Wi-Fi and lwIP would run there later.

## 3. Latency

![Latency of one block: 2.4 ms FIFO fill, 0.72 ms SPI, 0.27 ms DSP, up to 1 ms until the USB task runs and up to 1 ms on the bus. Below: the capture task uses about 3.5 ms of its 16.8 ms blocking budget.](../assets/perf-latency.svg)

| Step | Time | Source |
| --- | --- | --- |
| 64 samples fill the FIFO up to the watermark | 2.4 ms | calculated from the output rate |
| SPI burst | 0.72 ms | calculated |
| Resampler and statistics per block, on average | 0.27 ms | measured (114.4 ms / 417 blocks) |
| USB data task wakes up | up to 1 ms | `vTaskDelay(1)` at 1000 Hz tick rate |
| USB full-speed frame | up to 1 ms | USB bus timing |

The newest sample of a block leaves the ESP after about 3 ms, the oldest after about 5.4 ms. Window statistics come once per second by design, plus 2.5 ms group delay of the resampler (405 taps at 80 kHz).

**Blocking budget.** After the watermark the sensor FIFO still holds 448 samples, which is 16.8 ms. If the capture task stalls longer, the FIFO overruns and the recording stops with an error. The worst block in stage 2 uses about 3.5 ms: SPI, DSP and one FFT axis of the Welch spectrum. Stage 2 deliberately spreads the FFT work over several blocks to stay inside this budget. Every new feature on core 1 has to respect it as well.

**Throughput.** In a 5.5 s check the PC received 164.1 KiB/s. That is exactly 403 bytes per block at 416.7 blocks per second, so the USB path keeps up on average. Short delays land in the RAM ring between the capture task and the USB data task. In short stage 2 runs the ring peak rose from 1 to 19 of 128 blocks, because the larger SPECTRUM frames delay raw blocks by about 40 ms.

| Run | Ring peak | Buffered time | Result |
| --- | --- | --- | --- |
| Stage 1, short runs | 1 of 128 blocks | 2.4 ms | no errors |
| Stage 2, 15 to 30 s | 19 of 128 blocks | about 46 ms | no errors |
| Stage 2, 1 h on 2026-12-02 | **44 of 128 blocks** | **about 106 ms** | 96.0 million samples, 3601 windows and 3601 spectra, no CRC error, gap or device error |

**Keep the ring at 128 blocks.** The capture ring takes 48 KiB of internal RAM. Making it smaller would be the easiest way to free memory: 32 blocks instead of 128 would save 36 KiB. The 1 h run shows why this is risky. The ring once needed 44 blocks, and a 32-block ring would have dropped raw blocks at that moment. Short runs do not show the worst case, so every change to the USB path needs a 1 h run. The ring keeps its 128 blocks, about 307 ms, and moves to PSRAM in stage 3 instead ([section 4](#4-internal-ram)).

## 4. Internal RAM

### 4.1 Static buffers

![Static internal RAM after stage 2: 300 of 334 KiB used. Capture ring, spectrum ring, spectrum slot and power sums, together 147 KiB, can move to PSRAM.](../assets/perf-static-ram.svg)

| Buffer | Size | Can move to PSRAM |
| --- | --- | --- |
| Spectrum ring | 51.0 KiB | yes |
| Capture ring | 48.0 KiB | yes, at full size ([section 3](#3-latency)) |
| TinyUSB CDC buffers (both ports) | 32.5 KiB | no, but they can shrink |
| FFT work buffer | 32.0 KiB | no, the FFT needs fast internal RAM |
| Spectrum slot | 24.0 KiB | yes |
| Power sums | 24.0 KiB | yes |
| Hann window | 16.0 KiB | belongs in flash as a constant table |
| Other code and data | 72.3 KiB | – |
| **Free** | **33.9 KiB** | |

Sizes come from `build/esp32s3_iis3dwb.map` of stage 2 (commit `d9787b9`), read with `esp_idf_size` and `nm`. 1 KiB is 1024 bytes. The concept rounds some of these values to decimal KB.

### 4.2 Free heap and Wi-Fi

![Free internal heap: 274 KiB in stage 1, 98 KiB in stage 2, about 245 KiB with the buffers in PSRAM. The Wi-Fi driver peak with default buffers is about 116 KiB.](../assets/perf-heap-vs-wifi.svg)

| State | Free heap | Largest block | Source |
| --- | --- | --- | --- |
| Stage 1 | 274 KiB | 224 KiB | measured (`status`) |
| Stage 2 | 98 KiB | 52 KiB | measured (`status`) |
| Stage 2 with four buffers in PSRAM | about 245 KiB | – | projected |

**Why Wi-Fi does not fit yet.** With default settings the Wi-Fi driver keeps 10 static receive buffers of 1.6 KB. In addition, up to 32 dynamic receive and 32 dynamic transmit buffers can be allocated at peak ([ESP-IDF Wi-Fi buffer usage](https://docs.espressif.com/projects/esp-idf/en/release-v6.0/esp32s3/api-guides/wifi-driver/wifi-performance-and-power-save.html)). That is about 116 KiB before lwIP, the TCP windows of every connection and an HTTP server are counted. The largest free block of 52 KiB also limits any larger send buffer. The buffer counts can be reduced, but that costs throughput. Moving the four large buffers to PSRAM is the clean fix.

## 5. Open optimisations

![Gains: buffers to PSRAM about 147 KiB, half-size real FFT about 40 KiB, TinyUSB buffers and Hann window up to 16 KiB each. Interrupt SPI 28 points of core 1 and SPI at 10 MHz 15 points, both measured. -O2 and ESP-DSP are not measured yet.](../assets/perf-gains.svg)

| Optimisation | Gain (projected) | Change | How to check |
| --- | --- | --- | --- |
| **Compiler `-O2`** instead of `-Og` (`CONFIG_COMPILER_OPTIMIZATION_PERF`) | less DSP time, not measured | one line in `sdkconfig.defaults` | `stats` before and after |
| ✅ **Interrupt/DMA SPI** with a double-buffered burst | 28 points of core 1, measured | done 2026-12-04 | `Core 1` line in `status` |
| SPI at 10 MHz | 15 points with polling, under 1 point with DMA, measured | `spi clock 10` | not the default, no timing margin |
| **ESP-DSP** `dsps_dotprod_f32` in the resampler | part of the 11 %, not measured | small | `stats`, `window_stats.py check` |
| **Buffers to PSRAM** (stage 3) | about 147 KiB internal RAM | medium | `status` memory line |
| Half-size real FFT | about 40 KiB | medium | `window_stats.py check` |
| TinyUSB buffers 4096 → 2048 bytes | about 16 KiB | small | throughput 164 KiB/s, ring peak over 1 h (today 44 of 128) |
| Hann window as a constant table in flash | 8 to 16 KiB | small | `status` memory line |
| USB data task woken by notification | up to 1 ms less latency | small | – |
| SPECTRUM as fp16 or dB in `uint16` | half the spectrum size on the wire and in RAM | medium, frame format | agree with the gateway first |
| 8 MB flash and two OTA slots | room for Wi-Fi, HTTP and updates | small | build size |

### Suggested order

```mermaid
flowchart TD
    A["-O2 and measure again<br/>minutes"] --> B["Hann table in flash<br/>TinyUSB buffers 2048 bytes"]
    B --> C["8 MB flash<br/>OTA partitions"]
    C --> D["Stage 3: PSRAM<br/>large buffers out of internal RAM"]
    D --> E["Stage 4: Wi-Fi<br/>TCP to the gateway"]
    E --> F["Stage 6: web dashboard"]
    S["Interrupt/DMA SPI<br/>cycle counter in stats"] -.-> T["CPU headroom for<br/>trigger and envelope"]
    P["ESP-DSP dot product"] -.-> T
```

The left chain frees memory and is a precondition for Wi-Fi. The two CPU items on the right are independent and can follow at any time.

### Idea: web dashboard on the ESP

A variant of the [live view](../live-view.md) could run directly on the ESP in stage 6.

- `tools/xyz-live.html` is 103.6 KB and 31 KB gzip-compressed, and it loads no external scripts. Embedded compressed in the firmware and served with `Content-Encoding: gzip`, it costs about 31 KB of flash and almost no RAM.
- A WebSocket replaces Web Serial. It carries STATS (about 90 bytes per second), the spectra and an optional 10 Hz snapshot for the tilt view, but no raw stream.
- One or two browser connections at most, because every connection needs its own TCP windows. The gateway connection has priority.

## 6. Measure again

1. Open the data port, for example with `python scripts/capture_xyz.py record COM12 check.xyz --seconds 30` or the [live view](../live-view.md). Opening it starts a recording. As in the [quickstart](../quickstart.md), `COM12` is the data port and `COM10` the shell port. Replace them with yours.
2. In the shell, run `stats` for the DSP time per window and the load of core 1. Run `status` for the ring peak, errors and free memory. For the ring peak, record for 1 h, because short runs miss the worst case.
3. For the static RAM, build and run `python -m esp_idf_size build/esp32s3_iis3dwb.map` in an ESP-IDF shell.
4. Enter the new values at the top of `scripts/generate_performance_charts.py` and in the [concept](sensorknoten-konzept.md#9-resource-estimate).

## Regenerate the charts

The five charts are generated from the constants at the top of the script. Each constant names its source. The script needs no third-party packages. The charts follow the light or dark colour scheme of the viewer.

```powershell
python scripts/generate_performance_charts.py
```
