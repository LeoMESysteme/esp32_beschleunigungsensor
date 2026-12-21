# Data path and processing

[Project overview](../../README.md) · [Firmware tour](../firmware-tour.md) · [Event detection](ereigniserkennung.md) · [Resources and optimisation](ressourcen-und-optimierung.md) · [Concept](sensorknoten-konzept.md)

This page follows a sample from the IIS3DWB through the firmware to the PC. The [firmware tour](../firmware-tour.md) shows the path step by step on the bench. For measured CPU load, memory and throughput, see [Resources and optimisation](ressourcen-und-optimierung.md).

**In short:**

- The sensor samples at **26.667 kHz** into its own FIFO. The capture task on **core 1** checks the FIFO **every 4 ms** and reads each complete block of 64 in one SPI burst **by DMA**, while it processes the previous block.
- The raw blocks go into a **ring of 128 blocks** in PSRAM (48 KiB, about 307 ms of samples). The data task on **core 0** sends them over USB or TCP.
- The capture task also **resamples** every block to exactly **10 kHz**, computes **statistics per 1 s window** and a **Welch spectrum** with a 4096-point FFT.
- The **monitor** learns a band of RMS, peak and kurtosis, triggers **events** on outliers and keeps 26 s of 10 kHz raw data, so an event can carry the time before its trigger ([event detection](ereigniserkennung.md)).
- **PSRAM** holds the large buffers that only the CPU touches: the capture ring, spectrum buffers, the learned set of the band and the event raw ring. Since 2026-12-11 the firmware code also executes from PSRAM, and Wi-Fi and lwIP take dynamic buffers from PSRAM where they can. DMA buffers and the FFT work buffer stay in internal RAM.
- Measurements are never stored on the ESP. A recording only exists once a PC program writes it to disk. Only the settings and the learned band are saved in flash ([saved settings](einsatzprofile.md#3-saved-settings-and-band)).

## 1. Overview

```mermaid
flowchart LR
    subgraph SENSOR["IIS3DWB"]
        A["ADC<br/>26.667 kHz"] --> FIFO["FIFO<br/>512 entries"]
    end
    TIMER["4 ms wait timeout"] -->|"wake"| CAP
    FIFO -->|"SPI burst by DMA, 448 bytes<br/>5 MHz, two buffers"| CAP
    subgraph CORE1["Core 1"]
        CAP["capture task<br/>priority 8"] --> PROC["processing::feed()<br/>resampler, statistics, Welch"]
        PROC --> MON["monitor<br/>baseline, triggers"]
    end
    CAP --> RING[("capture ring<br/>128 × 384 bytes, PSRAM")]
    PROC --> QS[("statistics queue<br/>8 windows")]
    PROC --> SLOT[("spectrum slot<br/>1 spectrum, PSRAM")]
    MON --> EQ[("event queue<br/>16 frames")]
    MON --> RAW[("event raw ring<br/>26 s at 10 kHz, PSRAM")]
    subgraph CORE0["Core 0"]
        OUT["data_stream task<br/>priority 4"]
        SH["shell task<br/>priority 3"]
        ST["store task<br/>priority 2, NVS"]
        BT["band task<br/>priority 1"]
    end
    MON -.->|"band request"| BT
    RING --> OUT
    QS --> OUT
    SLOT --> OUT
    EQ --> OUT
    RAW --> OUT
    OUT -->|"USB CDC MI_00 or TCP port 5001"| PC["PC"]
    SH -->|"status, stats, events<br/>USB CDC MI_02"| PC
```

Five tasks share the work ([main.cpp](../../main/main.cpp), [monitor.cpp](../../main/monitor.cpp)):

| Task | Core | Priority | Job |
| --- | --- | --- | --- |
| `capture` | 1 | 8 | Reads the sensor, fills the ring, runs all signal processing and the monitor |
| `data_stream` | 0 | 4 | Builds frames and sends them on the data port |
| `shell` | 0 | 3 | Answers shell commands such as `status`, `stats`, `spectrum` and `events` |
| `store` | 0 | 2 | Saves changed settings and the learned band in NVS ([node_store.cpp](../../main/node_store.cpp)) |
| `band` | 0 | 1 | Recomputes the band from the learned set every 10 learned windows |

The capture task runs on core 1. USB and Wi-Fi run on core 0.

**Modules on core 0.** The data stream uses the port selected by `output usb` or `output tcp`. The shell stays on USB. Both use the same port interface. [Wi-Fi and TCP setup](../wifi-tcp.md#select-tcp)

| Module | Job |
| --- | --- |
| [transport.hpp](../../main/transport.hpp) | The `Port` interface: connected, write, read, clear |
| [usb_cdc.cpp](../../main/usb_cdc.cpp) | TinyUSB setup and the two CDC ports. The only module that uses TinyUSB. |
| [tcp_port.cpp](../../main/tcp_port.cpp) | TCP connection for the binary data stream |
| [frames.hpp](../../main/frames.hpp) | Frame envelope and CRC of format v1 |
| [frame_builder.cpp](../../main/frame_builder.cpp) | Payload of every frame type, no I/O |
| [data_stream.cpp](../../main/data_stream.cpp) | Session, frame order, raw and GSVmulti mode on one port |
| [gsvmulti_stream.cpp](../../main/gsvmulti_stream.cpp) | 10 Hz text lines for GSVmulti |
| [shell_commands.cpp](../../main/shell_commands.cpp) | Commands and replies of one shell connection, no I/O |
| [shell.cpp](../../main/shell.cpp) | Line input, greeting and reply output on one port |

The statistics queue, the spectrum slot, the event queue, the event raw ring and the capture ring each have exactly one reader. Two ports with the same data at the same time, for example USB and TCP, therefore need a fan-out or the send buffer planned in the [sensor node concept](sensorknoten-konzept.md#3-data-flow).

## 2. From the sensor to the ESP

### 2.1 The sensor keeps sampling on its own

The IIS3DWB runs its ADC at a fixed **26.667 kHz** for all three axes. It does not wait for the ESP. Each sample goes into the sensor's own **FIFO**, which holds up to 512 entries. One entry is 7 bytes: a tag byte, then X, Y and Z as 16-bit little-endian values. [IIS3DWB register map](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=31)

`iis3dwb::init()` in [iis3dwb.cpp](../../main/iis3dwb.cpp) sets the sensor up once at boot:

| Register | Value | Meaning |
| --- | --- | --- |
| `WHO_AM_I` (`0x0F`) | read `0x7B` | Checked at 1 MHz and again at the capture clock before anything else |
| `CTRL4_C` (`0x13`) | `0x04` | I²C interface off, read back. Otherwise the deselected sensor watches SCK and MOSI as an I²C bus and could answer traffic for another device on the shared SPI bus. This also turns off the sensor's internal CS pull-up, so CS needs an external pull-up while the ESP is in reset ([wiring review, S1](../../hardware/v1/verification/wiring.md#should-fix); [datasheet, page 34](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=34)) |
| `CTRL3_C` (`0x12`) | `0x44` | Block data update and address auto-increment |
| `FIFO_CTRL1/2` (`0x07`, `0x08`) | 64 | FIFO watermark at 64 entries |
| `FIFO_CTRL3` (`0x09`) | `0x0A` | Store accelerometer data in the FIFO at the full rate |
| `INT1_CTRL` (`0x0D`) | `0x00` | INT1 output off. A switching INT1 output corrupted FIFO bursts ([why](#why-int1-is-off)) |
| `CTRL1_XL` (`0x10`) | `0xA0`, `0xA8`, `0xAC` or `0xA4` | Accelerometer on, 26.667 kHz, ±2, 4, 8 or 16 g (`range`, set at every capture start) |
| `FIFO_CTRL4` (`0x0A`) | `0x06` / `0x00` | Continuous FIFO mode while recording, bypass otherwise |

Before it starts the SPI bus, `init()` drives GPIO41 high. GPIO41 is the chip select (NSS) of the SX1262 on the planned Wio-SX1262 radio, which plugs into the XIAO's B2B connector and shares SCK, MOSI and MISO with the sensor. The pin has no pull at reset, so a floating NSS could select the radio while the sensor drives MISO. On the XIAO, GPIO41 goes only to the B2B connector ([XIAO schematic, page 4](../referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf#page=4)), and the V1 carrier does not route it, so the bench is unaffected. A future radio driver takes the pin over as its chip select. Between reset and this line only a pull-up on the radio board keeps NSS high ([wiring review, S2](../../hardware/v1/verification/wiring.md#should-fix)).

### 2.2 One block, step by step

The ESP does not poll the sensor 26 667 times per second. It waits until 64 samples have collected and then fetches all of them at once. That is one **block**, every 2.4 ms, about 417 times per second.

```mermaid
sequenceDiagram
    participant S as IIS3DWB FIFO
    participant C as capture task (core 1)
    participant R as capture ring
    participant U as data_stream task (core 0)
    S->>S: about 197 samples collected (7.4 ms on average)
    C->>C: wait timeout ends (FIFO_POLL_TICKS)
    C->>S: read FIFO_STATUS1/2 (fill level, overrun)
    C->>S: start_burst(slot): DMA from 0x78, 64 × 7 bytes
    Note over C: meanwhile the previous block (pending)
    C->>C: check tags, drop tag bytes
    C->>R: write block at write_block % 128
    C->>C: processing::feed(block)
    C->>R: write_block + 1 (release)
    S-->>C: finish_burst(): DMA done, block becomes pending
    U->>R: front(): next block available?
    U->>U: build RAW frame, send over USB
    U->>R: pop(): read_block + 1
```

What each step does, in [xyz_capture.cpp](../../main/xyz_capture.cpp):

1. **Timed wake.** The capture task waits 4 ms on its task notification. The sensor's INT1 output stays off, because an INT1 edge during a burst corrupted the FIFO data ([why](#why-int1-is-off)). The task reads and processes every complete block before it waits again, so one cycle takes 4 ms plus that work. In the 1-hour acceptance run a wake came every 7.4 ms on average and read 3.1 blocks.
2. **FIFO status.** The task reads the fill level and the overrun flags. It reads blocks while at least 64 entries are waiting. With fewer, it first processes the pending block, if there is one, and then waits for the next timed wake.
3. **SPI burst by DMA.** `start_burst()` queues one SPI transaction of 448 bytes at 5 MHz into one of two DMA buffers and returns at once. The register address `0x78` goes in the command phase, so the DMA buffer stays word-aligned. The sensor wraps its read address from the last data register back to the tag register, so one long read returns 64 complete entries. The transfer takes about 0.72 ms. [AN5444, FIFO burst reads](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=35)
4. **Work on the previous block meanwhile.** While the DMA runs, the task handles the *pending* block from the last burst, steps 5 to 7. `finish_burst()` then waits only for the rest of the transfer, and the new burst becomes the pending block. The two buffers alternate. Status reads use polling transactions, so they only start after the queued burst has been collected; the ESP-IDF SPI driver does not allow both kinds to overlap on one device.
5. **Check and unpack.** `validate_and_unpack_fifo_block()` checks every tag byte: the sensor ID must be the accelerometer (`0x02`), the parity bit must be correct, and the 2-bit slot counter must count 0, 1, 2, 3, 0 and so on without a gap. It then copies only the 6 data bytes into the ring. A block of 64 samples is 384 bytes.
6. **Processing.** `processing::feed()` runs the resampler, the statistics, a part of the FFT and the monitor on the block (sections 4 to 8).
7. **Publish.** Only now does the task advance `write_block`. From this moment the USB task may read the block.

Before the DMA burst the CPU waited for every transfer with `spi_device_polling_transmit`, about 34 % of core 1. Now it waits about 5 %. The shell commands `spi poll|dma` and `spi clock <MHz>` switch the variant for the next capture; the default is DMA at 5 MHz ([concept, section 9.3](sensorknoten-konzept.md#93-spi-clock-and-dma-burst-2026-12-04)). Every capture start reads four registers with known values 256 times at the chosen clock and stops with an SPI error on any mismatch.

![A FIFO entry of 7 bytes, the tag is checked and dropped, 6 bytes go into the ring block. Below, the 128-block ring with the queued blocks between read_block and write_block.](../assets/chain-capture-ring.svg)

### 2.3 When a recording stops by itself

The capture loop never skips data silently. It ends the recording and reports the reason in the final STATUS frame and in `status`:

| Counter | Cause |
| --- | --- |
| `fifo_overruns` | The sensor FIFO overflowed, because the ESP read too late. The FIFO holds 512 entries, about 19 ms. A wake finds about 197 entries on average, so about 12 ms of slack are left. |
| `dropped_blocks` | The ring was full, because USB did not take blocks out fast enough |
| `tag_errors` | A tag byte was wrong: wrong sensor, parity or slot sequence |
| `spi_errors` | An SPI transaction failed or timed out, the register check at capture start found a mismatch, or the FIFO did not reach 64 entries for 100 ms |

<a id="why-int1-is-off"></a>
### 2.4 Why INT1 is off

Until 2026-12-09 the sensor raised INT1 at the 64-entry watermark and the interrupt woke the capture task. From 2026-12-04 on, the bench returned corrupt FIFO tags within seconds to minutes. The fault always sat a few entries into a burst, at the point where the FIFO level fell below the watermark while the burst read it, which is when the INT1 output switches back. With the SPI clock changed, the fault moved with that point: entries 7-9 at 2.5 MHz, 4-5 at 5 MHz, 4 at 10 MHz.

With `INT1_CTRL` = `0x00` and the FIFO read on a 4 ms timer, every test run was clean, while every alternating run with INT1 on failed. The sensor's internal watermark flag kept switching in both cases, so the INT1 output, not the watermark logic, is the trigger. The fault also happened with nothing connected to INT1 at the XIAO. Why the output disturbs the SPI read inside the sensor is not known.

| Item | INT1 interrupt (before) | Timed reads (now) |
| --- | --- | --- |
| Wake-ups | about 417 per second | 136 per second, 3.1 blocks each (measured, 1 h) |
| Oldest sample in the FIFO at a wake | about 2.4 ms | about 7.4 ms on average |
| Slack before a FIFO overrun | about 17 ms | about 12 ms on average |
| RAM | | unchanged |

Acceptance on 2026-12-09: a 1-hour full-rate capture with `status` polled on the shell port every 10 s recorded 96,335,808 samples without a FIFO, SPI, tag or dropped-block error. The ring peaked at 17 of 128 blocks. The full test log is in the [SPI and FIFO diagnosis](../diagnostics/spi-fifo-debugging.md), section 16, runs 139-173. The STATUS frame's last counter now counts FIFO wake-ups instead of INT1 interrupts, so its format is unchanged.

## 3. Where the data is kept

### 3.1 The capture ring

The capture ring is the buffer between the capture task and the USB task. It decouples two speeds: the sensor delivers at a fixed rate, while USB sends in bursts and sometimes pauses, for example while a SPECTRUM frame of several kilobytes goes out.

It is a **single-producer, single-consumer ring** without a lock:

- `ring` is an array of 128 blocks. `ring_us` keeps the uptime at which each block was read.
- `write_block` counts the blocks written so far. Only the capture task changes it.
- `read_block` counts the blocks taken out. Only the USB task changes it.
- The slot of a block is `counter % 128`. Both counters only grow. Because 128 divides 2³², the slots stay correct when the counters wrap after about 119 days.
- `write_block − read_block` is the number of queued blocks. 0 means empty, 128 means full.

Why no mutex is needed: each counter has exactly one writer. The capture task first writes the block data and then stores `write_block` with *release* order. The USB task loads `write_block` with *acquire* order before it reads the block. That pairing guarantees that the USB task never sees the new counter before the block data. In the other direction, `pop()` releases the slot only after the frame has been built.

128 blocks hold about 307 ms of data. In the 1 h run of stage 2 the ring needed at most 44 blocks, in the 1 h run of stage 3 with the DMA burst 16 blocks, so there is enough headroom ([Resources, section 3](ressourcen-und-optimierung.md#3-latency)). Over TCP at full rate the peak reached 48 to 51 blocks (2026-12-11). If the ring does fill up, the recording stops with `dropped_blocks` instead of overwriting old data.

The block data live in PSRAM since 2026-12-11: each slot is written once and read once, in order, which suits the PSRAM cache. The counters and `ring_us` stay in internal RAM (see the atomics note in [section 10.1](#101-two-kinds-of-ram)).

### 3.2 All buffers at a glance

Every buffer is a static array. Nothing is allocated at run time. Buffers that only the CPU touches and that are accessed mostly in order live in PSRAM ([section 10](#10-understanding-psram)).

| Buffer | Size | Where | Holds | Writer → reader |
| --- | --- | --- | --- | --- |
| SPI burst buffers | 2 × 448 bytes | internal | Two FIFO bursts, DMA targets | SPI DMA → capture task |
| Capture ring | 48 KiB | PSRAM | 128 raw blocks at 26.667 kHz | capture task → data_stream |
| Resampler history | 3 × 412 floats, 4.8 KiB | internal | The last 135 input samples per axis, doubled and padded | capture task |
| Resampler taps, aligned | 6.6 KiB | internal | Every phase four times, shifted for ESP-DSP | constant after start |
| Statistics queue | 8 windows | internal | `WindowStats` per 1 s | capture task → data_stream |
| Spectrum ring | 51 KiB | PSRAM | 4352 output samples per axis at 10 kHz | capture task |
| FFT work buffer | 32 KiB | internal | One complex 4096-point FFT | capture task |
| Power sums | 24 KiB | PSRAM | Sum of \|X\|² per bin and axis | capture task |
| Spectrum slot | 24 KiB | PSRAM | One finished spectrum, 3 × 2049 bins | capture task → data_stream |
| Hann window | 16 KiB | PSRAM | 4096 window weights | constant after start |
| Learned set | 441 KiB | PSRAM | Exact float32 ring (3,600 + 600 slots) and sparse hour summaries, up to 86,400 accepted values per channel | capture task → band task |
| Band scratch | 44 KiB | PSRAM | One channel's raw values and histograms for quantile selection | band task |
| Event raw ring | 1.5 MB | PSRAM | 2^18 samples per axis at 10 kHz in counts, 26 s | capture task → data_stream |
| Event queue | 16 events | internal | EVENT frames, start and end | capture task → data_stream |
| Frame buffer | about 4 KiB | internal | The frame being sent | data_stream |

The statistics queue and the spectrum slot are lock-free in the same way as the capture ring. The spectrum slot holds a single spectrum. If the USB task has not sent the previous one when the next is ready, the new one is counted in `dropped` and only its summary is kept for the shell.

**Measurements are stored on the PC.** `scripts/capture_xyz.py record` or the [live view](../live-view.md) writes the frames to a file. The ESP forgets the measurements when a recording ends or the board restarts. It keeps only its settings and the learned band in NVS ([saved settings](einsatzprofile.md#3-saved-settings-and-band)).

## 4. Processing overview

The processing runs inside `processing::feed()` in the capture task, once per block, while the next burst arrives by DMA ([processing.cpp](../../main/processing.cpp)). There is no separate DSP task. That keeps the order of the samples trivially correct and needs no extra queue.

```mermaid
flowchart LR
    B["raw block<br/>64 × XYZ int16"] --> F["int16 → float<br/>counts"]
    F --> RS["polyphase resampler<br/>3/8, 405 taps"]
    RS -->|"24 outputs per block<br/>× gain → m/s²"| Y["10 kHz XYZ<br/>in m/s²"]
    Y --> ST["moment sums<br/>per axis"]
    Y --> WR["spectrum ring<br/>4352 samples"]
    ST -->|"every 10 000 samples"| WS["WindowStats<br/>mean, min, max, RMS,<br/>peak, kurtosis"]
    WR -->|"every 2048 samples"| FFT["Hann + FFT 4096<br/>one axis per block"]
    FFT --> PW["power sums"]
    PW -->|"every N windows"| SP["Spectrum<br/>2049 bins per axis"]
    WS --> MO["monitor<br/>band, triggers"]
    Y --> RR["event raw ring<br/>10 kHz counts"]
    MO --> EV["EVENT frames<br/>and event raw data"]
```

The shell command `stats` shows the time per 1 s window and splits it with the CPU cycle counter. Measured on 2026-12-04 with `-O2` and ESP-DSP, before baseline v2 (stage A measured 29.0 ms for the monitor on 2026-12-11):

| Part | Time per window | Share of core 1 |
| --- | --- | --- |
| Resampler | 39.1 ms | 3.9 % |
| Statistics | 10.5 ms | 1.1 % |
| Welch spectrum | 58.3 ms | 5.8 % |
| Monitor | 25.2 ms | 2.5 % |
| `DSP` total, including per-block overhead | 156.7 ms | 15.7 % |

`scripts/window_stats.py` is the reference model in Python. `window_stats.py check` recomputes statistics and spectra from a recording with numpy and compares them with the values from the ESP.

## 5. Resampling from 26.667 kHz to 10 kHz

### 5.1 Why resample at all

The sensor rate is fixed at 26.667 kHz and cannot be set to 10 kHz. The rest of the system, for example the MCC 172 data on the gateway, works with 10 kHz. The ESP therefore computes a 10 kHz signal from the 26.667 kHz signal. The ratio is exact: 26 666.67 Hz × 3 / 8 = 10 000 Hz.

### 5.2 The idea in three steps

Conceptually, the resampler does three things:

1. **Upsample by 3.** Insert two zeros after every input sample. The signal now has 80 kHz.
2. **Low-pass filter at 80 kHz.** A FIR filter removes everything above 5 kHz. 5 kHz is the Nyquist frequency of the target rate. The sensor still passes signal up to about 6.3 kHz, and without the filter it would fold back into the 0 to 5 kHz range as aliasing.
3. **Downsample by 8.** Keep every 8th sample. 80 kHz / 8 = 10 kHz.

The filter is a Kaiser-windowed sinc with **405 taps** at 80 kHz: passband up to 4.5 kHz, stopband from 5.5 kHz, about **80 dB** attenuation. `window_stats.py taps` designs it and generates [resampler_taps.hpp](../../main/resampler_taps.hpp). The taps sum to 3, which compensates for the zeros inserted in step 1. The filter delays the signal by (405 − 1) / 2 samples at 80 kHz, which is **2.53 ms**.

### 5.3 The polyphase trick

Done literally, the three steps would waste most of the work. Two thirds of the 80 kHz samples are zeros, and seven of eight filter outputs are thrown away. The **polyphase** form computes only the outputs that are kept, and only with the taps that meet a real input sample.

Put both rates on a common 80 kHz grid. An input sample arrives every 3 ticks, an output is due every 8 ticks. For output `n`:

- the newest input at or before it is `k = floor(8n / 3)`,
- its distance from that input, in grid ticks, is `p = 8n mod 3`, which is 0, 2 or 1,
- tap `i` of the filter reaches back `i` grid ticks. Only taps whose distance lands on an input sample count. These are the taps `p, p + 3, p + 6, …`.

So the output is

```text
y[n] = Σ taps[p + 3j] · x[k − j],   j = 0 … 134
```

The filter splits into **three phases** of 135 taps each. Each output uses one phase. The pattern repeats every 8 inputs and 3 outputs.

![On an 80 kHz grid, inputs every 3 ticks and outputs every 8 ticks. y0 uses phase 0, y1 phase 2, y2 phase 1, and the pattern repeats.](../assets/chain-resampler.svg)

### 5.4 How the code does it

`push_input()` handles one input sample of three axes:

- **Doubled history ring.** Each axis keeps the last 135 samples in an array of 412 floats, 16-byte aligned. Every new sample is written twice, at `pos` and at `pos + 135`. The 135 newest samples are then always contiguous from `history[pos]` on, so the dot product runs over a plain array without a modulo per tap.
- **Reversed phases.** `make_phases()` sorts the taps of each phase from oldest to newest sample at compile time, matching the order of the history.
- **When to produce an output.** An output is due when the input counter reaches `floor(8n / 3)`. On average, 64 inputs give 24 outputs. The phase for the output is `8n mod 3`.
- **Clean start.** At the first sample of a recording, the whole history is filled with that sample. The filter then starts without the step that empty history would cause.
- **ESP-DSP dot product.** `dsps_dotprod_f32` uses the SIMD instructions of the ESP32-S3 only for 16-byte aligned inputs and a length divisible by 4. `make_aligned()` therefore stores every phase four times, shifted by 0 to 3 samples and padded with zeros to 140 taps (6.6 KiB in internal RAM). The dot product starts at the aligned index `pos - pos % 4` and uses the copy shifted by `pos % 4`. The shell command `resampler plain` switches back to the plain loop for the next recording.
- **Units.** The result is multiplied by the gain of the session's range (0.061 mg per count × 9.80665 at ±2 g, doubled with every range step), so every output is in m/s².

Per second, that is 10 000 outputs × 3 axes × 135 multiply-adds, about 4 million. With ESP-DSP and `-O2` the resampler took 39 ms per second, 3.9 % of core 1; the plain loop took 96 ms (both 2026-12-04) ([Resources, section 2](ressourcen-und-optimierung.md#2-cpu-time-on-core-1)).

## 6. Window statistics

Every 10 000 outputs, which is 1 s at 10 kHz, the firmware closes a window and computes per axis:

| Value | Formula |
| --- | --- |
| mean | μ = Σy / N |
| min, max | smallest and largest value |
| RMS | √(m₂), with m₂ = Σ(y − μ)² / N. This is the RMS of the vibration, without the static 1 g. |
| peak | max(max − μ, μ − min) |
| kurtosis | m₄ / m₂². 3 for Gaussian noise, 1.5 for a pure sine, much higher with sharp impacts |

The values are computed in a single pass, without storing the window:

- The `Accumulator` sums d, d², d³ and d⁴ with d = y − reference. The reference is the first sample of the window. Without it, the 1 g offset would make the sums so large that the small vibration terms get lost in float rounding.
- Short sums per block are float, which is fast on the ESP32-S3. After each block they are added to double sums, because double arithmetic is emulated in software and would be slow per sample.
- At the end of the window, `finish()` turns the raw moments into central moments and computes the values above.

Each finished window goes into the statistics queue for STATS frames, into a copy for the shell command `stats` and to the monitor. What RMS, peak and kurtosis tell about a machine is explained in [event detection](ereigniserkennung.md#1-the-nine-channels).

## 7. Welch spectrum and FFT

### 7.1 What the FFT computes

The **FFT** (fast Fourier transform) takes N time samples and returns how strongly each frequency is present. Here:

- N = **4096** samples at 10 kHz, which is 409.6 ms of signal.
- The result has N / 2 + 1 = **2049 bins** from 0 Hz to 5 kHz.
- The bins are 10 000 / 4096 = **2.44 Hz** apart. Bin `b` is at `b × 2.44 Hz`.

The firmware uses the radix-2 complex FFT of esp-dsp (`dsps_fft2r_fc32`, then `dsps_bit_rev_fc32`). The real signal goes into the real parts, the imaginary parts are zero. The upper half of the result mirrors the lower half and is ignored.

### 7.2 Why a window

The FFT assumes that the 4096 samples repeat endlessly. A real signal does not fit an integer number of periods into the segment, so the ends do not match. That jump spreads the energy of a single frequency over many bins, which is called **leakage**. The **Hann window** fades every segment in and out with a raised cosine, so the ends meet at zero. A sine then shows as a narrow peak of a few bins.

### 7.3 Why Welch

A single FFT of a noisy signal gives a noisy spectrum. Welch's method splits a longer stretch into **overlapping segments**, computes the power |X|² of each, and **averages the power**. The noise in the spectrum then shrinks with the number of segments, while real peaks stay.

- Segments advance by **2048 samples**, half a segment. 50 % overlap makes up for the fading of the Hann window at the segment ends, so no part of the signal is lost.
- One averaging period is `spectrum <s>` seconds, default 1 s. A segment belongs to the period that contains its **last** sample.
- A 1 s period contains 10 000 / 2048 ≈ 4.9 segment ends, so 4 or 5 segments. The first period of a recording gets fewer, because the first segment needs 4096 samples.

![Segments of 4096 samples with a Hann shape, starting every 2048 samples. Period 1 gets 3 segments, periods 2 and 3 get 5 each.](../assets/chain-welch.svg)

### 7.4 From power sums to amplitude

At the end of a period, [spectrum.cpp](../../main/spectrum.cpp) turns the summed power into an amplitude per bin:

```text
amplitude[b] = √( Σ|X[b]|² / segments ) / Σ hann · (2 except at 0 Hz and 5 kHz)
```

- Dividing by Σ hann removes the gain of the FFT and the window.
- The factor 2 adds the mirrored negative frequencies back.
- The result is a **peak amplitude in m/s²**: a sine of amplitude a shows as a peak of height a.

The shell command `spectrum` shows the strongest bin of each axis. It skips bins 0 and 1, so the static 1 g and very slow drift do not count as a peak.

### 7.5 Spreading the work

Window, FFT and power sums of one axis take about 2.5 ms. Three axes at once would block the capture task for too long and risk a FIFO overrun. The work is therefore spread:

1. `welch::push()` writes every 10 kHz output into the spectrum ring. It has 256 spare samples beyond the 4096 of a segment.
2. When a segment is complete, `push()` only notes where it starts.
3. `welch::step()` runs once per block and transforms **one axis**: window, FFT, add |X|² to the power sums. After three blocks, about 7 ms, the segment is done.
4. Meanwhile new samples keep arriving. The 256 spare samples ensure they do not overwrite the segment before its last axis is transformed.
5. If a period ends while a segment is still being transformed, `finish_pending` delays the final step until the segment is complete.

The finished spectrum goes into the spectrum slot. The USB task sends it as SPECTRUM frames of up to 1000 bins, three frames per axis.

## 8. Baseline, triggers and events

The monitor in [monitor.cpp](../../main/monitor.cpp) runs in the capture task after every 1 s window and every 100 ms chunk. It is explained on its own page: [Event detection](ereigniserkennung.md). In terms of the data path:

- **Input:** the nine window values (RMS, peak and kurtosis per axis) and the peak of every 100 ms chunk.
- **Learned set.** Each learned value goes into an exact one-hour ring and the current hourly histogram in PSRAM. The `band` task on core 0 recomputes the band from that history every 10 learned windows. A horizon can use up to 24 h of accepted values per channel.
- **Output:** EVENT frames into the event queue, one band group per window, and the event raw data from the 26 s event raw ring as RAW stream 1.
- **Cost:** 29.0 ms per window with baseline v2 stage A (measured 2026-12-11).

## 9. From the ESP to the PC

The USB data task loops on core 0. Each pass sends the next piece of the current frame as far as the USB buffer has room. When a frame is complete, it chooses the next one in this order:

1. **INFO** at the start and after every configuration change
2. **STATS**, when a window is in the statistics queue
3. **EVENT**, when the event queue holds a start or end
4. **Band group**, ten STATUS frames with the band that judged the last window ([layout](../usb-schnittstellen.md#baseline-status)). A started group is finished before the next STATS frame
5. **SPECTRUM**, in pieces of up to 1000 bins, when the spectrum slot is full
6. **RAW**, the next block from the capture ring
7. **RAW stream 1**, event raw data from the event raw ring, when nothing else is waiting
8. **STATUS** with the final flag, once the recording has ended and all blocks have been sent

Statistics, events, bands and spectra go first because they are rare, while raw blocks can wait in the capture ring. Event raw data goes last: the 26 s ring gives it time, and samples overwritten before they were sent show as a gap in the sample index. A spectrum of nine frames, about 36 KB, delays the raw data by about 40 ms. That is why the ring needs headroom. The frame layout is described in [USB interfaces, frame format v1](../usb-schnittstellen.md#41-raw-mode-frame-format-v1).

## 10. Understanding PSRAM

### 10.1 Two kinds of RAM

The ESP32-S3 has about **512 KiB of internal SRAM** on the chip. Code that must run fast, the stacks, the heap and all static buffers live there. The XIAO ESP32S3 also has **8 MB of PSRAM** (pseudo-static RAM). That is a separate memory chip, connected through the same fast SPI interface as the flash.

```mermaid
flowchart LR
    CPU["CPU cores 0 and 1"] -->|"direct"| SRAM["internal SRAM<br/>about 512 KiB"]
    CPU -->|"load / store"| CACHE["data cache"]
    CACHE -->|"miss: fetch a cache line"| MMU["MMU<br/>address mapping"]
    MMU --> OSPI["SPI interface<br/>to flash and PSRAM"]
    OSPI --> PSRAM["PSRAM<br/>8 MB"]
    OSPI --> FLASH["flash<br/>8 MB"]
    DMA["SPI DMA<br/>sensor burst"] -->|"DMA-capable memory"| SRAM
```

For the program, PSRAM looks like normal memory. The MMU maps it into the address space, and a pointer into PSRAM works like any other pointer. The difference is the path behind it:

- **Speed.** Every access goes through the **data cache**. When the data is in the cache, the access is about as fast as internal RAM. On a cache miss, a whole cache line is fetched over the SPI bus, which is much slower. Sequential access, such as copying a block or walking through a ring, uses the cache well. Random access over a large area does not.
- **DMA.** `MALLOC_CAP_DMA` never returns PSRAM ([ESP-IDF heap allocation](https://docs.espressif.com/projects/esp-idf/en/release-v6.0/esp32s3/api-reference/system/mem_alloc.html)). The SPI burst buffers and the TinyUSB buffers therefore stay internal.
- **Flash writes.** Normally the caches for flash and PSRAM are switched off while the firmware writes to flash, and every task that runs code from flash stops ([ESP-IDF fatal errors, cache error](https://docs.espressif.com/projects/esp-idf/en/release-v6.0/esp32s3/api-guides/fatal-errors.html)). Since 2026-12-11 the firmware saves settings and the band in NVS during a capture. It therefore executes its code from PSRAM (`CONFIG_SPIRAM_XIP_FROM_PSRAM`), which keeps the cache on during flash writes ([why](optimierungen.md#done)).
- **Atomics.** With PSRAM enabled, ESP-IDF 6.0.2 builds for the ESP32-S3 with `-mdisable-hardware-atomics`. `std::atomic<uint32_t>` is then no longer lock-free at compile time. The atomics of the lock-free queues in `xyz_capture.cpp` and `monitor.cpp` live in internal RAM, where the runtime helpers still use the `S32C1I` instruction and are safe in interrupts. The `static_assert` therefore checks only the size ([concept, section 9.2](sensorknoten-konzept.md#92-measured-in-stage-2-2026-12-02)).

### 10.2 Why the project needs it

After stage 2 internal RAM was almost full: only 98 KiB of heap remained, and the Wi-Fi driver alone may need more at peak. Buffers that are only touched by the CPU and accessed mostly in order are good candidates for PSRAM. The table shows the stage 2 plan; stage 3 moved all candidates except the capture ring, which followed on 2026-12-11:

| Buffer | Size | PSRAM? | Why |
| --- | --- | --- | --- |
| Capture ring | 48 KiB | yes, since 2026-12-11 | Written and read in order, once per block |
| Spectrum ring | 51 KiB | yes | Written in order, read once per segment |
| Power sums | 24 KiB | yes | Touched once per segment and axis |
| Spectrum slot | 24 KiB | yes | Written once per period, then sent |
| FFT work buffer | 32 KiB | no | The FFT jumps through it many times. It needs fast internal RAM. |
| SPI burst buffers | 2 × 448 bytes | no | DMA targets |
| TinyUSB buffers | 16.5 KiB (32.5 KiB before 2026-12-16) | no | DMA target |

Together that would free about 147 KiB of internal RAM. Stage 3 moved the spectrum ring, power sums, spectrum slot and the Hann window, and free heap rose from 98 to 199 KiB. The capture ring followed on 2026-12-11: free heap after a full-rate capture rose from 135 to 183 KiB with the Wi-Fi code included, and with Wi-Fi connected and streaming over TCP 103 KiB stayed free. Smaller Wi-Fi and TinyUSB buffers raised that to 166 KiB on 2026-12-16 ([Resources, section 4](ressourcen-und-optimierung.md#4-memory)). The 8 MB also give room for the stage 3 and 4 buffers that would never fit internally: a pre-trigger ring of 10 s at 10 kHz, about 600 KB, and a send buffer for network outages of up to 3.6 MB.

### 10.3 How a buffer gets into PSRAM

Stage 3 did this in three steps (2026-12-03):

1. **Enable PSRAM** in `sdkconfig.defaults`: `CONFIG_SPIRAM=y`, octal mode for the 8 MB version (`CONFIG_SPIRAM_MODE_OCT=y`) at 80 MHz, and `CONFIG_SPIRAM_USE_CAPS_ALLOC=y`. PSRAM is not added to the normal heap, so `malloc` never returns it by surprise. Only buffers that are placed there on purpose live in PSRAM.
2. **Place the buffers.** With `CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY=y`, a static array goes into PSRAM with `EXT_RAM_BSS_ATTR`. `spectrum.cpp` places the spectrum ring, Hann window, power sums and spectrum slot there, `monitor.cpp` the learned set (stage 3: the baseline rings) and the 1.5 MB event raw ring. The FFT work buffer and the DMA buffers stay internal. On 2026-12-11 `xyz_capture.cpp` moved the capture ring there as well, and `CONFIG_SPIRAM_TRY_ALLOCATE_WIFI_LWIP=y` lets Wi-Fi and lwIP allocate their dynamic buffers from PSRAM. A buffer can also be allocated at start with `heap_caps_malloc(size, MALLOC_CAP_SPIRAM)`.
3. **Measure again.** Static internal RAM dropped from 300 to about 200 KiB and free heap rose from 98 to 199 KiB. The tap test and later the 1 h run with the DMA burst showed no errors and a ring peak of at most 24 of 128 blocks. The current figures, the forecast against the measurement and the next candidates are on the [resources page](ressourcen-und-optimierung.md#4-memory).

## Related pages

- [Sensor node concept](sensorknoten-konzept.md): decisions, frame protocol and stages
- [Resources and optimisation](ressourcen-und-optimierung.md): measured load, latency and memory
- [USB interfaces](../usb-schnittstellen.md): ports, shell commands and frame format
- [First bring-up](erste-inbetriebnahme.md): FIFO configuration and sensor accuracy
- [Event detection](ereigniserkennung.md): band, thresholds, events and the reference model
