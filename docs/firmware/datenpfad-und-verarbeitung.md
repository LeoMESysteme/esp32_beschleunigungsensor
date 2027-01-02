# Data path and processing

[Project overview](../../README.md) · [Firmware tour](../firmware-tour.md) · [Event detection](ereigniserkennung.md) · [Resources and latency](ressourcen-und-optimierung.md) · [Module structure](modularitaet.md) · [Glossary](../glossar-fehlersuche.md#glossary)

This page follows one sample from the vibration sensor to the PC. You learn which task on which core touches it, where it waits, how much time each step may take, how the chain can fail, and which function to open for each step.

**Status 2026-12-25:** describes the present firmware. Buffer sizes and times with an older date were not measured again. It measures without a break. The product is planned to measure in intervals and sleep between them ([interval mode](intervallbetrieb-und-betriebsarten.md)); that is not built yet.

**In short:**

- The IIS3DWB samples three axes at **26.667 kHz** into its own FIFO of 512 entries. The `capture` task on core 1 waits 4 ms, reads every complete block of 64 samples by DMA and processes one block while the next one arrives.
- Each block takes two ways. The **raw samples** go into a ring of 2048 blocks in PSRAM (4.9 s). The **processing** turns them into 10 kHz data, statistics per second, a spectrum and events.
- The `data_stream` task on core 0 packs both into frames and sends them over USB or TCP. A slow receiver fills the ring; it never delays a sensor read.
- The firmware **never skips a sample silently**. When it cannot keep up, the recording stops and the last frame names the reason.
- The node stores no measurements. A recording exists only once a PC program writes it to disk.

| Question | Section |
| --- | --- |
| Which task does what, and when? | [1. Overview](#1-overview) |
| How does a block get from the sensor into RAM? | [2. From the sensor to the ESP](#2-from-the-sensor-to-the-esp) |
| What stops a recording, and what gets lost? | [2.3](#23-when-a-recording-stops-by-itself), [9.2](#92-what-is-dropped-when-the-receiver-is-slow) |
| Where does data wait, and how much fits? | [3. Where the data is kept](#3-where-the-data-is-kept) |
| What do the resampler, the statistics and the spectrum compute? | [4](#4-processing-overview) to [8](#8-baseline-triggers-and-events) |
| What goes over the cable? | [9. From the ESP to the PC](#9-from-the-esp-to-the-pc) |
| Why is a buffer in PSRAM or in internal RAM? | [10. Understanding PSRAM](#10-understanding-psram) |

## 1. Overview

```mermaid
flowchart LR
    subgraph SENSOR["IIS3DWB"]
        A["ADC<br/>26.667 kHz"] --> FIFO["FIFO<br/>512 entries"]
    end
    FIFO -->|"SPI burst by DMA<br/>64 entries, 5 MHz"| CAP
    subgraph CORE1["Core 1"]
        CAP["capture task<br/>waits 4 ms, then reads"] --> PROC["processing::feed()<br/>resampler, statistics, Welch"]
        PROC --> MON["monitor<br/>band, triggers"]
        USB["TinyUSB task<br/>USB device stack"]
    end
    CAP --> RING[("capture ring<br/>2048 blocks")]
    PROC --> QS[("statistics queue<br/>8 windows")]
    PROC --> SLOT[("spectrum slot<br/>1 spectrum")]
    MON --> EQ[("event queue<br/>16 events")]
    MON --> RAW[("event raw ring<br/>26 s at 10 kHz")]
    subgraph CORE0["Core 0"]
        OUT["data_stream task<br/>builds frames"]
        SH["shell task"]
        NET["Wi-Fi and lwIP"]
    end
    RING --> OUT
    QS --> OUT
    SLOT --> OUT
    EQ --> OUT
    RAW --> OUT
    OUT --> USB
    OUT --> NET
    SH --> USB
    USB -->|"data MI_00, shell MI_02"| PC["PC"]
    NET -->|"TCP port 5001"| PC
```

### 1.1 The tasks

A higher number means a higher priority. The task with the highest priority that is ready runs on its core.

| Task | Core | Priority | Stack | Wakes | Job |
| --- | ---: | ---: | ---: | --- | --- |
| `capture` | 1 | 8 | 4096 bytes | after 4 ms, or when a burst ends | Reads the sensor, fills the ring, runs all signal processing and the monitor |
| TinyUSB | 1 | 5 | 4096 bytes | on USB events | Moves the bytes of both USB ports |
| `data_stream` | 0 | 4 | 4096 bytes | every 1 ms while idle | Builds frames and sends them on the data port, reads `START`, `STOP` and settings |
| `shell` | 0 | 3 | 4096 bytes | every 5 ms while idle | Answers commands such as `status`, `stats` and `events` |
| `store` | 0 | 2 | 4096 bytes | in the background | Saves changed settings and the learned band in flash ([node_store.cpp](../../main/node_store.cpp)) |
| `band` | 0 | 1 | 4096 bytes | every 10 learned windows | Recomputes the band from the learned set ([monitor.cpp](../../main/monitor.cpp)) |
| `bearing` | 1 | 1 | 7168 bytes | only while `bearing on` | Collects a window and runs the [bearing diagnosis on trial](bearing-core.md#on-the-node-the-diagnosis-in-the-background) ([shadow_cycle.cpp](../../main/shadow_cycle.cpp)) |

[main.cpp](../../main/main.cpp) starts `capture`, `data_stream`, `shell` and `store`. The monitor starts `band` at its first window. The TinyUSB task comes from the driver's default configuration, which places it on core 1 (`TINYUSB_DEFAULT_CONFIG()` in esp_tinyusb 3.0.1). It has a lower priority than `capture`, so it runs in the gaps while `capture` waits.

Wi-Fi adds system tasks. `sdkconfig.defaults` pins the Wi-Fi driver and lwIP to core 0, away from the capture.

> [!NOTE] What the load figure covers
> The line `Core 1` in `status` counts the time in which the capture task does not wait. Work of the TinyUSB task in those waits does not show there.

### 1.2 One block, function by function

Open the function in the last column to read the code of a step.

| # | Step | Task | Function |
| ---: | --- | --- | --- |
| 1 | Set up the sensor once at boot | `capture` | `iis3dwb::init()` in [iis3dwb.cpp](../../main/iis3dwb.cpp) |
| 2 | Start a session: range, clock check, FIFO on. If the check fails, look at 1 MHz whether the sensor has lost its registers, and write them again | `capture` | `capture::run()` in [xyz_capture.cpp](../../main/xyz_capture.cpp) |
| 3 | Wait, read the FIFO level, start and collect bursts | `capture` | `acquire()` in [xyz_capture.cpp](../../main/xyz_capture.cpp), `start_burst()`, `finish_burst()` in [iis3dwb.cpp](../../main/iis3dwb.cpp) |
| 4 | Check the tags, copy the samples into the ring | `capture` | `validate_and_unpack_fifo_block()`, `store()` in [xyz_capture.cpp](../../main/xyz_capture.cpp) |
| 5 | Resample to 10 kHz, add up the statistics | `capture` | `feed()`, `push_input()`, `finish_window()` in [processing.cpp](../../main/processing.cpp) |
| 6 | Collect segments, run one FFT or close one axis per block | `capture` | `welch::push()`, `welch::step()`, `close_axis()` in [spectrum.cpp](../../main/spectrum.cpp) |
| 7 | Learn, judge, record event data | `capture` | `monitor::push()`, `monitor::window()` in [monitor.cpp](../../main/monitor.cpp) |
| 8 | Publish the block | `capture` | end of `store()`: `write_block` + 1 |
| 9 | Choose the next frame | `data_stream` | `RawStream::next_frame()` in [raw_stream.cpp](../../main/raw_stream.cpp) |
| 10 | Build the frame with sequence number and CRC | `data_stream` | `frames::Builder` in [frame_builder.cpp](../../main/frame_builder.cpp), `Writer::finish()` in [frames.hpp](../../main/frames.hpp) |
| 11 | Hand the bytes to USB or TCP | `data_stream` | `CdcPort::write()` in [usb_cdc.cpp](../../main/usb_cdc.cpp), `TcpPort::write()` in [tcp_port.cpp](../../main/tcp_port.cpp) |

Frames and transport are separate: both ports implement the interface `transport::Port`, so the data stream does not know which one it uses. `output usb` or `output tcp` selects it. The shell always stays on USB. [Which module uses which](modularitaet.md#1-todays-structure)

## 2. From the sensor to the ESP

### 2.1 The sensor keeps sampling on its own

The IIS3DWB samples all three axes at a fixed **26.667 kHz** and does not wait for the ESP. The bench sensor really runs at 26,759 Hz (one-hour run of 2026-12-09). Each sample goes into the sensor's **FIFO**. One entry has 7 bytes: a tag byte, then X, Y and Z as 16-bit little-endian values. The FIFO holds 512 entries, about 19 ms. [AN5444, page 22](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=22)

`iis3dwb::init()` sets the sensor up once at boot:

| Register | Value | Meaning |
| --- | --- | --- |
| `WHO_AM_I` (`0x0F`) | read `0x7B` | Checked at 1 MHz and again at the capture clock before anything else |
| `CTRL4_C` (`0x13`) | `0x04` | I²C interface off, read back. Otherwise the deselected sensor watches SCK and MOSI as an I²C bus and could answer traffic for another device on the shared SPI bus. This also turns off the sensor's internal CS pull-up, so CS needs an external pull-up while the ESP is in reset ([findings, no. 5](../../hardware/v1/verification/README.md#findings-to-fix); [datasheet, page 34](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=34)) |
| `CTRL3_C` (`0x12`) | `0x44` | Block data update and address auto-increment |
| `CTRL6_C` (`0x15`) | `0x00` | All three axes on |
| `FIFO_CTRL1/2` (`0x07`, `0x08`) | 64 | FIFO watermark at 64 entries. Only a flag inside the sensor uses it |
| `FIFO_CTRL3` (`0x09`) | `0x0A` | Store accelerometer data in the FIFO at the full rate |
| `INT1_CTRL` (`0x0D`) | `0x00` | INT1 output off. A switching INT1 output corrupted FIFO bursts ([why](#why-int1-is-off)) |
| `CTRL1_XL` (`0x10`) | `0xA0`, `0xA8`, `0xAC` or `0xA4` | Accelerometer on, 26.667 kHz, ±2, 4, 8 or 16 g (`range`, set at every capture start) |
| `FIFO_CTRL4` (`0x0A`) | `0x06` / `0x00` | Continuous FIFO mode while recording, bypass otherwise |

Registers and values: [IIS3DWB register map](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=26).

Before it starts the SPI bus, `init()` switches on the internal pull-up of GPIO41. This pin selects a second device on the shared bus: the SD NAND on [carrier Rev A](../../hardware/v1/README.md), or the radio of a Wio-SX1262. It has no pull at reset, so a floating level could select that device while the sensor drives MISO. The firmware does not drive the pin high: on Rev A the SD NAND is without power at boot (`EN_SD` is pulled down), and a driven pin would feed it backwards through R26 and its input. The bench setup does not use the pin.

### 2.2 One block, step by step

The ESP does not ask the sensor 26,667 times per second. It lets samples collect and fetches **blocks** of 64. The sensor fills one block every 2.4 ms, about 417 per second.

![Computed time line over 40 ms. The FIFO level rises while the capture task waits and falls while it reads blocks. The three FFTs of a spectrum segment let it rise further, here to 350 of 512 entries. Published blocks are picked up by data_stream at its next 1 ms tick.](../assets/chain-cycle.svg)

The time line comes from a model of the loop, not from a recording. With the measured step times it gives 134 wakes per second with 3.1 blocks each. The board measured 136 and 3.1 in one hour. The picture shows the spectrum segment with the highest FIFO level in a minute.

One pass of the loop in `acquire()`:

1. **Timed wake.** The task waits 4 ticks of 1 ms on its notification (`FIFO_POLL_TICKS`). `STOP` ends the wait early.
2. **FIFO status.** It reads the fill level and the overrun flags. While at least 64 entries are waiting, it reads blocks. With fewer, it processes the block that is still pending and waits again.
3. **SPI burst by DMA.** `start_burst()` queues one transaction of 448 data bytes at 5 MHz into one of two DMA buffers and returns at once. The register address `0x78` goes first, as one byte in the command phase. So 449 bytes cross the bus, and the buffer stays word-aligned. The sensor wraps its read address from the last data register back to the tag, so one long read returns 64 complete entries. It takes 0.72 ms. [AN5444, FIFO burst reads](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=35)
4. **Work on the previous block meanwhile.** While the DMA runs, the task handles the *pending* block of the last burst (steps 5 to 7). Then `finish_burst()` waits for the rest of the transfer, and the new burst becomes the pending block. The two buffers alternate. A status read uses a polling transaction, and the SPI driver does not allow one while a queued burst is open on the same device.
5. **Check and unpack.** `validate_and_unpack_fifo_block()` checks every tag byte: the sensor ID must be the accelerometer (`0x02`), the parity must be right, and the 2-bit slot counter must count 0, 1, 2, 3, 0 without a gap. Then it copies the 6 data bytes. A block of 64 samples is 384 bytes.
6. **Processing.** `processing::feed()` runs the resampler, the statistics, a part of the FFT and the monitor (sections 4 to 8).
7. **Publish.** Only now does the task advance `write_block`. From this moment `data_stream` may read the block.

Before a session starts, `set_clock()` reads six registers with known values 256 times at the chosen clock. Any mismatch ends the session with an SPI error.

**The time budget of the loop:**

| Step | Time | How it is known |
| --- | --- | --- |
| Block arrives in the FIFO | 2.4 ms | 64 samples at 26.667 kHz |
| SPI burst, CPU free | 0.72 ms | computed: 449 bytes at 5 MHz |
| CPU time in SPI driver calls | 0.07 ms per block | measured 2026-12-09, status reads included |
| Tag check, copy and bookkeeping | about 0.09 ms per block | computed: what remains of the measured busy time |
| Resampler, statistics and monitor | about 0.24 ms per block | measured 2026-12-04, average |
| One FFT axis | at most 4.0 ms, in 3 of about 85 blocks | upper limit from the spectrum time of 2026-12-04 (58.3 ms per second for 14.6 transforms). Since 2027-01-02 at most 2.9 ms ([half-size FFT](#half-size-fft)) |
| Whole cycle from wake to wake | 7.4 ms, 3.1 blocks | measured 2026-12-09 over 1 h |
| Entries waiting at a wake | about 165 of 512 on average. A whole cycle reads 197, because more arrive during the reading | model; 197 from the measured cycle |
| Highest FIFO level in normal operation | about 350 of 512, 6 ms left | model, with the upper limit for the FFT of 2026-12-04, so on the safe side. Measured with the [half-size FFT](#half-size-fft): 247 in 9.5 min |

A polling burst would keep the CPU busy during the transfer. `spi poll|dma` and `spi clock <MHz>` switch the variant for the next capture. DMA at 5 MHz is the default ([measurements](sensorknoten-konzept.md#93-spi-clock-and-dma-burst-2026-12-04)).

> [!NOTE] One open detail
> Four ticks should end the wait after 3 to 4 ms. The model needs 4 to 5 ms to reproduce the measured 136 wakes per second; with 3 to 4 ms it gives 178. The reason for the extra tick is not known. `python scripts/capture_cycle.py` prints both.

### 2.3 When a recording stops by itself

The capture loop never skips data silently. It ends the recording and reports the reason in the final STATUS frame and in `status`:

| Counter | Cause | What to check |
| --- | --- | --- |
| `fifo_overruns` | The sensor FIFO overflowed because the ESP read too late. From an average wake, about 13 ms of delay are enough, during a spectrum about 6 ms (model) | New work on core 1, an SPI clock below about 1.6 MHz (model) |
| `dropped_blocks` | The ring was full because the receiver did not read for about 4.9 s | PC program, Wi-Fi link ([TCP stability](../wifi-tcp.md#stability-at-full-rate)) |
| `tag_errors` | A tag byte was wrong: sensor ID, parity or slot sequence | [SPI and FIFO diagnosis](../diagnostics/spi-fifo-debugging.md) |
| `spi_errors` | A transaction failed or timed out (10 ms), the register check found a mismatch, or the FIFO did not reach 64 entries for 100 ms | Wiring, supply, SPI clock |

**An overrun that needed an hour to appear.** On 2026-12-23 full-rate captures with a learning time of 1 h ended with one FIFO overrun. Impact rule B searched the learned values for the longest run whenever a new band applied, every tenth window, in the capture task. With each learned window the search read more values from PSRAM, up to 32,400. The recordings show it: in those windows alone the median FIFO level rose with the learning time, in all others it stayed near 170 entries.

| Full rate over USB, still sensor, learning time 1 h | Length | Median FIFO level when a new band applies | Result |
| --- | --- | --- | --- |
| Before the sensor's I2C interface was switched off (`92604a8`) | 56 min | rose from 216 to 372 of 512 | FIFO overrun |
| With it switched off (`cb7fdf9`) | 35 min | rose from 192 to 296 | FIFO overrun |
| Search passes over quiet parts (`18d9a11`) | 2 h | 163 to 196 | no error, 193,157,888 samples |
| Runs counted in the band task (`aa2116f`), least favourable settings | 70 min | 164 to 180, as in all other windows | no error, 112,676,160 samples |

- Switching off the I2C interface was not the cause: the firmware before it failed as well.
- Passing over quiet parts does not help on a machine with regular impacts, because no part is quiet then. So the band task on core 0 now counts the runs in advance, and the capture task only adds the newest values, at most 120 per channel. The last run used `k` 0.5, quantile 90 % and floors of 0, so that many learned values lie above the line.
- `events.py check` agreed with the node in all 7,243 windows of the 2 h run with 30 events, and in all 4,225 windows of the last run with 79 events and learned runs of up to 37 windows. In the last run 4 decisions lay so close to a line that the check follows the node there.
- Single peaks remained, up to 454 of 512 entries in the 2 h run, about 2 ms before an overrun. Nearly all levels above 340 lay in the first 9 ms after the end of a 1 s window, at fixed distances such as 16.9 s and 127.2 s.

**The single peaks came from closing a spectrum.** When a segment ended together with a window, one block carried an FFT, the window work and the 6,147 square roots of the finished spectrum. Since 2026-12-24 a block does only one of them: it transforms one axis, or closes one axis, or completes a window. Segments and windows meet in every constellation within 128 s, so a recording of 140 s covers all of them:

| Full rate over USB, still sensor, 140 s, learning | Highest FIFO level | Longest block |
| --- | ---: | ---: |
| Before (`60b893c`) | 356 of 512 | 7.05 ms |
| One axis per block (`4346dfa`) | 285 of 512 | 3.98 ms |

Both recordings hold 140 windows and 140 spectra, and `window_stats.py check` accepts them. The spectrum is ready up to about 10 ms later than before (computed, four blocks). The optional build with shadow bands still computes its bands in one block. `status` shows both figures for the present or last capture.

**Long runs with one hour of learned values** (2026-12-24, `97cbdb4`, no error in either):

| Full rate, still sensor | Highest FIFO level | Longest block |
| --- | ---: | ---: |
| 1 h over Wi-Fi, the learned set fills up | 364 of 512 | 4.60 ms |
| 10 min over USB, learned set full from the start | 357 of 512 | 4.49 ms |

So the peak is lower than the 454 of the 2 h run before the change, but it does not stay at the 285 of the short run. USB with a full set comes as close to the limit as Wi-Fi, so Wi-Fi alone does not explain the higher level. What adds the last 70 entries is not known; the size of the learned set is the obvious difference. About 150 entries stay free, 5.6 ms.

**A changed setting with one hour of learned values** (2026-12-26). When `k` or a floor moves the lines, or monitoring is switched, impact rule B searches the whole hour again. Settings of the test: `k` 0.5 and 0.6 in turn, quantile 90 %, floors 0, so that many learned values lie above the line. Ten changes in each recording of 21 s at full rate over USB, no error in any:

| Highest FIFO level / longest block | No search (`trigger drop`) | `trigger k` | `trigger on`, `off` |
| --- | ---: | ---: | ---: |
| All nine channels in the block of the window (`66c8442`) | 289 / 3.92 ms | 307 / 5.79 ms | 285 / 5.65 ms |
| One channel per block (`6a5a63d`) | 283 / 4.43 ms | 286 / 4.26 ms | 286 / 4.11 ms |

The estimated overrun did not show: the search took about 2 ms more in one block, and the level stayed far from 512. With one channel per block the longest block is no longer than in a capture without a search.

<a id="band-task-and-fifo"></a>
**The band task adds to the peaks** (2027-01-01). After every 10 learned windows the `band` task on core 0 copies the learned hour of each channel and sorts it. Both cores share the cache and the path to PSRAM. A local timing build computed a band after every window and drew at random where it sorts. The capture task noted its FIFO level and its blocks in the 45 ms after each start. Full rate over USB, 565 s, 3,600 values per channel (filled in at the start):

| In the 45 ms after the start | Sorted in PSRAM | Sorted in internal RAM | No band computed |
| --- | ---: | ---: | ---: |
| Band computations | 178 | 195 | 192 |
| Length of one, all nine channels | 41.8 ms | 38.2 ms | – |
| FIFO level above 300 of 512 | 7.3 % | 1.0 % | 0 % |
| Highest FIFO level | 352 | 339 | 286 |
| Mean of the highest levels | 215 | 208 | 197 |
| Mean time per block | 0.65 ms | 0.62 ms | 0.54 ms |

- Computing a band raises the mean level whichever memory it uses (p below 0.001, permutation test).
- High levels were rarer with the sort in internal RAM. How clear that is depends on the limit: 18 against 8 computations above 280 (p = 0.03), 13 against 2 above 300 (p = 0.003), 7 against 2 above 320 (p = 0.09). The script had the limit of 300 before the data were seen. The mean level (p = 0.04) and the time per block (p = 0.27) do not differ for certain.
- So the firmware now sorts in 14.4 KB of internal RAM. The gain is probably real but small: the highest levels seen were 352 and 339. The rest of the rise probably comes from reading the learned hour, which stays in PSRAM. No variant tested that.
- A horizon of more than one hour was measured a day later, [see below](#band-from-24-h).
- Two shorter runs with together 46 computations per variant and a fixed order had suggested a larger effect, from single peaks. They were too few to tell.

With one hour of really learned values, 570 s at full rate over USB, no error in either run:

| Firmware | Highest FIFO level | Longest block |
| --- | ---: | ---: |
| Before (`c0e1e6f`) | 324 of 512 | 4.50 ms |
| Sort in internal RAM (`d2dd68a`) | 319 of 512 | 4.18 ms |

One run each cannot show a difference this small. Both are below the 357 of 2026-12-24, and about 190 entries stay free, 7 ms. After the second run 142 KB of internal heap were free with Wi-Fi connected.

<a id="band-from-24-h"></a>
**A band from 24 hours** (2027-01-02). The rail presets learn from up to 24 h. Then the band task sorts the values of the running hour and also searches up to 24 hourly histograms, which stay in PSRAM. A second timing build filled in a whole day of computed values at the start and drew at random, for each band, whether it uses 24 h, one hour or nothing. The case is an expensive one: the values spread over most of the histogram bins, and one window in twenty is an impact, so that impact rule B (`z` 4, quantile 99 %, as in the `machine` preset) computes its extra quantiles. The rail presets leave rule B off, so their bands should take less time; that was not measured. Full rate over USB, 565 s, no error:

| In the 900 ms after the start | 24 h | 1 h | No band computed |
| --- | ---: | ---: | ---: |
| Band computations | 191 | 175 | 201 |
| Length of one, median / longest | 573 / 626 ms | 38.5 / 40.3 ms | – |
| Highest FIFO level | 355 | 336 | 310 |
| Computations with a peak above 300 of 512 | 54 % | 2.3 % | 0.5 % |
| Mean of the peaks | 301 | 269 | 269 |
| Longest block | 4.62 ms | 4.18 ms | 4.18 ms |

- A band from 24 h takes 15 times as long as one from an hour. It has two seconds until the monitoring wants it, and it comes every 10 learned windows, so it keeps core 0 busy for about 6 % of the time.
- The peak of the FIFO level in the 900 ms is about 30 entries higher on average (p below 0.001, permutation test). The highest one seen was 355, so 157 entries stayed free, 5.9 ms.
- Over USB nothing had to be changed: the limits set before the run were 400 entries and 1 s per band. 191 computations are as many as a node with this horizon does in 32 minutes, so rarer peaks are possible.
- The levels do not compare with the table above, which looks at 45 ms after each start instead of 900 ms.
- The shell command `baseline` shows how long the last and the longest computation took, and how many came late.

<a id="band-from-24-h-wifi"></a>
**The same over Wi-Fi was too slow, so the search was changed** (2027-01-02). At full rate over TCP the Wi-Fi tasks run on the same core with a higher priority. A band from 24 h then took 3.2 s, more than the two seconds it has. It would have applied too late every time, which `late` counts, but no data were lost.

The search for a quantile asks about 25 times how many of the learned values lie below some level. Each time it searched all hourly histograms anew. Now each answer limits where the next one can be, so most histograms are soon not read any more. The results are the same to the last bit: 210 learned sets in `tests/impact_rule_test.cpp` against the sorted values, and 140,000 random ones against the old code. This costs 0.9 KB of internal RAM.

| Full rate, band computed | 24 h before | 24 h now | 1 h |
| --- | ---: | ---: | ---: |
| Over USB, median / longest | 573 / 626 ms | 189 / 194 ms | 38.5 / 40.3 ms |
| Over Wi-Fi, median / longest | 3.24 / 3.58 s | 1.15 / 1.21 s | 0.25 / 0.28 s |
| Computations with 24 h, USB / Wi-Fi | 191 / 98 | 11 / 146 | |
| Highest FIFO level of the run over Wi-Fi | 373 | 367 | |

- Both Wi-Fi runs took 565 s on a good link (RSSI -62 dBm) and lost nothing. The USB run after the change is a short one of 45 s, enough for the time but not for rare peaks.
- Over Wi-Fi a band adds little to the FIFO level: the mean of the peaks was 6 entries higher with 24 h than with no band (p = 0.02 in both runs), and with no band computed the highest peaks were 354 and 352. So most of the rise over Wi-Fi comes from the Wi-Fi itself.
- The monitoring profile sends far less than the full rate, so its bands should take about as long as over USB. That was not measured.

Scripts, patches and job logs of both builds: `tools/research/fifo_peaks/`.

- The median FIFO levels in the table of the runs of 2026-12-23 are computed from the time stamps and sample counts of the RAW frames, not read from the sensor.

The STATUS frame also carries a text of up to 63 characters, for example `tag=0x00 slot=0 expected=1 entry=5`. If the FIFO cannot be switched off at the end, the sensor counts as unavailable until the next restart.

<a id="why-int1-is-off"></a>
### 2.4 Why INT1 is off

Until 2026-12-09 the sensor raised its INT1 output at the 64-entry watermark, and the interrupt woke the capture task. From 2026-12-04 on, the bench returned corrupt FIFO tags within seconds. The fault sat a few entries into a burst, where the level falls below the watermark and the INT1 output switches back.

With `INT1_CTRL` = `0x00` and the FIFO read on a timer, every test run was clean. The sensor's internal watermark flag kept switching in both cases, so the output is the trigger, not the watermark logic. The fault also happened with nothing connected to INT1. Why the output disturbs the SPI read is not known. The [diagnosis](../diagnostics/spi-fifo-debugging.md) has the proof, all 173 runs and what remains open.

| Item | INT1 interrupt (before) | Timed reads (now) |
| --- | --- | --- |
| Wakes | about 417 per second | 136 per second, 3.1 blocks each (measured, 1 h) |
| Oldest sample in the FIFO at a wake | about 2.4 ms | about 6 ms on average (model) |
| Room before a FIFO overrun at a wake | about 17 ms | about 13 ms on average (model) |

Acceptance on 2026-12-09: a 1-hour full-rate capture recorded 96,335,808 samples without a FIFO, SPI, tag or dropped-block error, with `status` polled every 10 s. The ring peaked at 17 of 128 blocks. The last counter of the STATUS frame has counted FIFO wakes instead of INT1 interrupts since then; the format is unchanged.

## 3. Where the data is kept

### 3.1 The capture ring

The capture ring sits between the capture task and `data_stream`. The sensor delivers at a fixed rate, while a receiver reads in bursts and sometimes pauses.

![A FIFO entry of 7 bytes, the tag is checked and dropped, 6 bytes go into the ring block. Below, a part of the 2048-block ring with the queued blocks between read_block and write_block.](../assets/chain-capture-ring.svg)

It is a **single-producer, single-consumer ring** without a lock:

- `ring` holds 2048 blocks. `ring_us` holds the time at which each block was read.
- `write_block` counts the blocks written. Only `capture` changes it. `read_block` counts the blocks taken out. Only `data_stream` changes it.
- The slot of a block is `counter % 2048`. The counters only grow. Because 2048 divides 2³², the slots stay correct when a counter wraps after about 119 days.
- `write_block − read_block` is the number of queued blocks. 0 means empty, 2048 means full.

No lock is needed, because each counter has one writer. The capture task writes the block first and then stores `write_block` with *release* order. `data_stream` loads it with *acquire* order before it reads the block. This pairing guarantees that core 0 never sees the new counter before the data. In the other direction, `pop()` frees the slot only after the frame holds its own copy.

2048 blocks last about 4.9 s. Until 2026-12-24 the ring held 128 blocks, 307 ms. The highest levels measured so far:

| Run | Highest level | Time bridged |
| --- | ---: | ---: |
| USB, full rate, 1 h, 2026-12-09 | 17 of 128 | 41 ms |
| USB, full rate, 1 h, 2026-12-02, before the DMA burst | 44 of 128 | 106 ms |
| TCP, full rate, 2026-12-11 | 51 of 128 | 122 ms |
| TCP, full rate, 1 h, 2026-12-16 | full, 87 aborted captures | over 307 ms |
| TCP, full rate, receiver paused for 3.7 s, 2026-12-24 | 1,389 of 2048 | 3.3 s |

The reasons for the size are in the [catalogue](optimierungen.md#larger-capture-ring).

### 3.2 All buffers at a glance

Large buffers are static arrays, so their place and size are fixed at build time. Two tables of the FFT library, 8 KiB of twiddle factors and 4 KiB for the bit reversal, come from the internal heap at the first full-rate session. Buffers that only the CPU touches, mostly in order, live in PSRAM ([section 10](#10-understanding-psram)).

| Buffer | Size | Where | Holds | Writer → reader |
| --- | ---: | --- | --- | --- |
| Sensor FIFO | 512 entries, 19 ms | sensor | Samples with tags | sensor → SPI DMA |
| SPI burst buffers `bursts` | 2 × 448 bytes | internal | Two FIFO bursts | SPI DMA → `capture` |
| Capture ring `ring` | 768 KiB, 4.9 s | PSRAM | 2048 raw blocks at 26.667 kHz | `capture` → `data_stream` |
| Resampler history | 4.8 KiB | internal | The last 135 input samples per axis, stored twice | `capture` |
| Resampler taps, aligned | 6.6 KiB | internal | Every filter phase four times, shifted | constant |
| Statistics queue | 8 windows, 8 s | internal | `WindowStats` per second | `capture` → `data_stream` |
| Spectrum ring | 51 KiB, 435 ms | PSRAM | 4352 samples per axis at 10 kHz | `capture` |
| FFT work buffer | 16 KiB | internal | 4096 real samples as one complex 2048-point FFT | `capture` |
| Power sums | 24 KiB | PSRAM | Sum of \|X\|² per bin and axis | `capture` |
| Spectrum slot | 24 KiB, 1 spectrum | PSRAM | 3 × 2049 amplitudes | `capture` → `data_stream` |
| Hann window | 16 KiB | PSRAM | 4096 weights | constant after start |
| Learned set | 444 KiB, up to 24 h | PSRAM | Per channel one exact hour and hourly histograms | `capture` → `band` |
| Band scratch | 14 KiB | internal | One channel's learned hour, sorted for the quantiles | `band` |
| Band scratch, older hours | 30 KiB | PSRAM | One channel's hourly histograms | `band` |
| Event raw ring | 1.5 MiB, 26 s | PSRAM | 2^18 samples per axis at 10 kHz, in counts | `capture` → `data_stream` |
| Event queue | 16 events | internal | Starts and ends of events | `capture` → `data_stream` |
| Frame buffer | 4,053 bytes | internal | The frame being sent | `data_stream` |
| TinyUSB buffers, both ports | 16.5 KiB | internal | 2 KiB per direction and port, plus endpoint buffers | `data_stream`, `shell` ↔ TinyUSB |

The sizes are those of the linked firmware (`nm` on the build of `c264d27`, 2026-12-16; the band scratch is that of `d2dd68a`, 2027-01-01).

Every queue between the cores has exactly one reader. Sending the same data over USB and TCP at once would need a second set of read positions or a send buffer ([concept](sensorknoten-konzept.md#3-data-flow)).

**Measurements are stored on the PC.** `scripts/capture_xyz.py record` or the [live view](../live-view.md) writes the frames to a file. The node keeps only its settings and the learned band in flash ([saved settings](einsatzprofile.md#3-saved-settings-and-band)).

## 4. Processing overview

The processing runs inside `processing::feed()` in the capture task, once per block, while the next burst arrives by DMA ([processing.cpp](../../main/processing.cpp)). There is no separate DSP task. That keeps the order of the samples trivially correct and needs no extra queue.

The resampler ([resampler.hpp](../../main/resampler.hpp)) and the window statistics ([moments.hpp](../../main/moments.hpp)) are portable C++ without ESP-IDF headers. The PC replay and the [cycle result](zyklusergebnis.md#7-processing-core-and-replay-on-the-pc) use the same code, and the replay checks the device's STATS and SPECTRUM frames against it.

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

The shell command `stats` shows the time per 1 s window and splits it with the CPU cycle counter. Measured on 2027-01-02 at full rate over USB, with the half-size FFT:

| Part | Time per 1 s window | Share of core 1 |
| --- | --- | --- |
| Resampler | 44.3 ms | 4.4 % |
| Statistics | 9.1 ms | 0.9 % |
| Welch spectrum | 43.0 ms | 4.3 % |
| Monitor | 29.3 ms | 2.9 % |
| `DSP` total, including per-block overhead | 139.0 ms | 13.9 % |

[All load figures, also the earlier ones](ressourcen-und-optimierung.md#2-cpu-time-on-core-1)

`scripts/window_stats.py` is the reference model in Python. `window_stats.py check` recomputes statistics and spectra from a recording with numpy and compares them with the values from the ESP.

## 5. Resampling from 26.667 kHz to 10 kHz

### 5.1 Why resample at all

The sensor rate is fixed at 26.667 kHz and cannot be set to 10 kHz. The rest of the system, for example the MCC 172 data on the gateway, works with 10 kHz. The ESP therefore computes a 10 kHz signal from the 26.667 kHz signal. The ratio is exact: 26 666.67 Hz × 3 / 8 = 10 000 Hz.

### 5.2 The idea in three steps

Conceptually, the resampler does three things:

1. **Upsample by 3.** Insert two zeros after every input sample. The signal now has 80 kHz.
2. **Low-pass filter at 80 kHz.** A FIR filter removes what lies above 5 kHz, half the target rate. The sensor itself still passes vibration up to about 6.3 kHz (−3 dB, typical; [datasheet, page 5](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=5)). Without the filter, that part would fold back and appear as a false line below 5 kHz. This is called **aliasing**.
3. **Downsample by 8.** Keep every 8th sample. 80 kHz / 8 = 10 kHz.

The filter is a Kaiser-windowed sinc with **405 taps** at 80 kHz: passband up to 4.5 kHz, stopband from 5.5 kHz, about **80 dB** attenuation. `window_stats.py taps` designs it and generates [resampler_taps.hpp](../../main/resampler_taps.hpp). The taps sum to 3, which compensates for the zeros inserted in step 1. The filter delays the signal by (405 − 1) / 2 samples at 80 kHz, which is **2.53 ms**.

![Gain of the resampler over the vibration frequency. Up to 4.5 kHz a vibration passes unchanged, at 5 kHz half of the amplitude remains, from 5.5 kHz on it is removed by at least 80 dB. Below, the frequency at which a vibration would appear in the 10 kHz data.](../assets/chain-response.svg)

| Vibration at the sensor | In the 10 kHz data |
| --- | --- |
| up to 4.5 kHz | unchanged, true frequency |
| 4.5 to 5 kHz | true frequency, amplitude falls to one half |
| 5 to 5.5 kHz | folds back to 5 to 4.5 kHz, amplitude from one half down to 0.0001 |
| above 5.5 kHz | removed, at most 0.0001 of the amplitude |

So treat lines between 4.5 and 5 kHz with care: they can be too small, or come from just above 5 kHz. The raw data at 26.667 kHz are not filtered by the ESP.

> [!NOTE] The frequency axis follows the sensor clock
> All frequencies assume exactly 26,667 samples per second. The sensor clock may be off by ±1 % (typical) and ±2 % (maximum) at 25 °C ([datasheet, page 5](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=5)). The bench sensor runs 0.35 % fast, so a line shown at 1,000 Hz is really at 1,003.5 Hz, and a window of "1 s" lasts 0.997 s. This matters when you compare a line with a shaft speed from another clock.
>
> To correct a line, multiply it by the measured rate divided by 26,667 Hz. `capture_xyz.py verify` prints the measured rate as `measured_hz`. Do not use the estimate in `status`: it comes from the factory trim value and reads 26,627 Hz on the bench sensor, where 26,761 Hz were measured.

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

The spectrum exists only in the full-rate profile. The monitoring profile switches it off.

### 7.1 What the FFT computes

The **FFT** (fast Fourier transform) takes N time samples and returns how strongly each frequency is present. Here:

- N = **4096** samples at 10 kHz, which is 409.6 ms of signal.
- The result has N / 2 + 1 = **2049 bins** from 0 Hz to 5 kHz.
- The bins are 10 000 / 4096 = **2.44 Hz** apart. Bin `b` is at `b × 2.44 Hz`.

The firmware uses the radix-2 complex FFT of esp-dsp (`dsps_fft2r_fc32`, then `dsps_bit_rev_fc32`). The signal has no imaginary part, so half of a complex 4096-point FFT would be wasted. Instead the even samples go into the real parts and the odd samples into the imaginary parts of a **2048-point** FFT. A last step separates the two and joins them to the 2049 bins ([real_fft.hpp](../../main/real_fft.hpp)). The factors it needs are read from the Hann window, which contains the same cosine.

<a id="half-size-fft"></a>Until 2027-01-02 the imaginary parts were zero and the FFT had 4096 points. One full-rate recording of 9.5 min over USB with each firmware, still sensor, no error in either:

| | Full size (`1eabf75`) | Half size (`ee7b7d5`) |
| --- | ---: | ---: |
| Spectrum per 1 s window | 59.1 ms | 43.0 ms |
| Core 1 busy | 20.7 % | 19.3 % |
| Longest block | 4.21 ms | 3.15 ms |
| Highest FIFO level | 302 of 512 | 247 of 512 |
| Free internal heap while recording, largest block | 141 KiB, 96 KiB | 169 KiB, 124 KiB |
| Largest deviation of a spectrum from numpy, share of the tolerance | 0.3 % | 0.9 % |

The longest block and the highest FIFO level are single extremes of one run each. The level computed for every block ([fifo_levels.py](../../tools/research/fifo_peaks/fifo_levels.py)) fell as a whole: 99 % of the blocks start below about 270 entries before and 210 after the change. The time per window and the free memory were the same in every reading of a run. `real_fft_test.cpp` compares the split with a transform in double precision: both sizes stay within 3·10⁻⁷ of the largest bin. Next to a strong constant share such as gravity, the largest error of the smallest lines is about twice as large as before, still below 1.5 % of the tolerance (computed).

### 7.2 Why a window

The FFT assumes that the 4096 samples repeat endlessly. A real signal does not fit an integer number of periods into the segment, so the ends do not match. That jump spreads the energy of a single frequency over many bins, which is called **leakage**. The **Hann window** fades every segment in and out with a raised cosine, so the ends meet at zero. A sine then shows as a narrow peak of a few bins.

### 7.3 Why Welch

A single FFT of a noisy signal gives a noisy spectrum. Welch's method splits a longer stretch into **overlapping segments**, computes the power |X|² of each, and **averages the power**. The noise in the spectrum then shrinks with the number of segments, while real peaks stay.

- Segments advance by **2048 samples**, half a segment. 50 % overlap makes up for the fading of the Hann window at the segment ends, so no part of the signal is lost.
- One averaging period is `spectrum <s>` seconds, default 1 s. A segment belongs to the period that contains its **last** sample.
- A 1 s period contains 10 000 / 2048 ≈ 4.9 segment ends, so 4 or 5 segments. The first period of a recording gets fewer, because the first segment needs 4096 samples.

![Segments of 4096 samples with a Hann shape, starting every 2048 samples. Period 1 gets 3 segments, periods 2 and 3 get 5 each.](../assets/chain-welch.svg)

Window and averaging together decide what you can see. The example has a strong line and one that is 100 times weaker:

![Three spectra of the same synthetic signal. Without a window the strong line leaks over its neighbours and hides the weak one. With the Hann window the peak is narrow, but the noise floor is rough. After averaging 48 segments the weak line stands out.](../assets/chain-leakage.svg)

A line that lies between two bins reads up to 15 % too low with the Hann window, because its energy is shared by both bins.

### 7.4 From power sums to amplitude

At the end of a period, [spectrum.cpp](../../main/spectrum.cpp) turns the summed power into an amplitude per bin:

```text
amplitude[b] = √( Σ|X[b]|² / segments ) / Σ hann · (2 except at 0 Hz and 5 kHz)
```

- Dividing by Σ hann removes the gain of the FFT and the window.
- The factor 2 adds the mirrored negative frequencies back.
- The result is a **peak amplitude in m/s²**: a sine of amplitude a on a bin shows as a peak of height a.

The shell command `spectrum` shows the strongest bin of each axis. It skips bins 0 and 1, so the static 1 g and very slow drift do not count as a peak.

### 7.5 Spreading the work

Window, FFT and power sums of one axis take up to 2.9 ms (upper limit from the measured spectrum time). Three axes at once would hold the capture task up for about 9 ms, most of the room in the sensor FIFO. The work is therefore spread:

1. `welch::push()` writes every 10 kHz output into the spectrum ring. It has 256 spare samples beyond the 4096 of a segment.
2. When a segment is complete, `push()` only notes where it starts.
3. `welch::step()` runs once per block and transforms **one axis**: window, FFT, add |X|² to the power sums. After three blocks the segment is done.
4. Meanwhile new samples keep arriving. The 256 spare samples ensure they do not overwrite the segment before its last axis is transformed.
5. If a period ends while a segment is still being transformed, `finish_pending` delays the final step until the segment is complete.

The finished spectrum goes into the spectrum slot. `data_stream` sends it as SPECTRUM frames of up to 1000 bins, three frames per axis. If the slot is still full when the next spectrum is ready, the new one is counted in `dropped` and only its summary is kept for the shell.

## 8. Baseline, triggers and events

The monitor in [monitor.cpp](../../main/monitor.cpp) runs in the capture task after every 1 s window and every 100 ms chunk. It is explained on its own page: [Event detection](ereigniserkennung.md). In terms of the data path:

- **Input:** the nine window values (RMS, peak and kurtosis per axis) and the peak of every 100 ms chunk.
- **Learned set.** Each learned value goes into an exact one-hour ring and the current hourly histogram in PSRAM. The `band` task on core 0 recomputes the band from that history every 10 learned windows. A horizon can use up to 24 h of accepted values per channel.
- **Output:** EVENT frames into the event queue, one band group per window, and the event raw data from the 26 s event raw ring as RAW stream 1.
- **Cost:** 29.0 ms per window with baseline v2 stage A (measured 2026-12-11).

## 9. From the ESP to the PC

### 9.1 Which frame goes next

`data_stream` loops on core 0. Each pass sends the next piece of the current frame as far as the port has room. When a pass sends nothing, the task sleeps for 1 ms. When a frame is complete, `next_frame()` chooses the next one in this order:

1. **INFO** at the start and after every configuration change
2. The rest of a **band group** that has started
3. **STATS**, when a window is in the statistics queue
4. **EVENT**, when the event queue holds a start or end
5. A new **band group**, ten STATUS frames with the band that judged the last window ([layout](../usb-schnittstellen.md#baseline-status))
6. **SPECTRUM**, in pieces of up to 1000 bins, full-rate profile only
7. **RAW**, the next block from the capture ring, full-rate profile only
8. **RAW stream 1**, raw data of an event from the event raw ring, when nothing else is waiting
9. **STATUS** with the final flag, once the recording has ended and everything is sent

Rare frames go first, because raw blocks can wait in the capture ring. The frame layout is in [USB interfaces, frame format v1](../usb-schnittstellen.md#41-raw-mode-frame-format-v1).

What this adds up to per second, computed from the frame sizes in [frame_builder.cpp](../../main/frame_builder.cpp):

| Frame | Size | Per second | Full rate | Monitoring |
| --- | ---: | ---: | ---: | ---: |
| RAW, 64 samples | 419 bytes | 418 | 175.2 kB/s | – |
| SPECTRUM, 9 frames | 25,065 bytes | 1 | 25.1 kB/s | – |
| STATS | 115 bytes | 1 | 0.1 kB/s | 0.1 kB/s |
| Band group, 10 frames | 898 bytes | 1 | 0.9 kB/s | 0.9 kB/s |
| **Sum** | | | **201.3 kB/s = 196.6 KiB/s** | **1,013 bytes/s** |
| **Measured over TCP** | | | **196.6 KiB/s** (2026-12-16) | **1,017 bytes/s** (2026-12-12) |

One spectrum needs at least 21 ms on a USB full-speed bus. During that time no raw block leaves the ring. The highest ring levels over USB, 14 to 19 blocks or 34 to 46 ms, fit this.

### 9.2 What is dropped when the receiver is slow

Only a full capture ring ends the recording. Everything else is counted, and the gap is visible to the receiver:

| Buffer full or late | Effect | Where it shows |
| --- | --- | --- |
| Capture ring, 4.9 s | The recording stops | `dropped_blocks` in the final STATUS |
| Statistics queue, 8 windows | The new window is not sent, nor its band group | `dropped` in the next STATS frame |
| Spectrum slot, 1 spectrum | The new spectrum is not sent | `dropped` in the next SPECTRUM frame |
| Event queue, 16 events | The EVENT frame is lost | `frames dropped` in the shell command `events` |
| Event raw ring, 26 s | Overwritten samples are skipped | gap in the sample index |
| Band group not sent within 1 s | The whole group is skipped, never single frames of it | next group has a later sample index |
| TCP frame not sent within 4 s | The node closes the connection and the session ends | UART0 log: `frame send deadline exceeded` |

## 10. Understanding PSRAM

### 10.1 Two kinds of RAM

The ESP32-S3 has about **512 KiB of internal SRAM** on the chip. The stacks, the heap, DMA buffers and time-critical data live there. The XIAO ESP32S3 also has **8 MB of PSRAM** (pseudo-static RAM). That is a separate memory chip, connected through the same fast SPI interface as the flash.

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

After stage 2 internal RAM was almost full: only 98 KiB of heap remained, and the Wi-Fi driver alone may need more at peak. Buffers that are only touched by the CPU and accessed mostly in order are good candidates for PSRAM. The result:

| Buffer | Size | PSRAM? | Why |
| --- | --- | --- | --- |
| Capture ring | 768 KiB | yes | Written and read in order, once per block |
| Spectrum ring | 51 KiB | yes | Written in order, read once per segment |
| Power sums | 24 KiB | yes | Touched once per segment and axis |
| Spectrum slot | 24 KiB | yes | Written once per period, then sent |
| FFT work buffer | 16 KiB | no | The FFT jumps through it many times. It needs fast internal RAM. |
| SPI burst buffers | 2 × 448 bytes | no | DMA targets |
| TinyUSB buffers | 16.5 KiB (32.5 KiB before 2026-12-16) | no | DMA target |

Stage 3 (2026-12-03) moved the spectrum ring, power sums, spectrum slot and Hann window. The capture ring followed on 2026-12-11. With Wi-Fi connected and the full stream over TCP, 166 KiB of internal heap stay free ([history of every step](ressourcen-und-optimierung.md#42-free-heap-and-wi-fi)). PSRAM also made room for buffers that never fit internally: the 1.5 MiB event raw ring and the learned set. 5,074 KiB of PSRAM were still free on 2026-12-16. A send buffer for network outages is planned. The free PSRAM would hold about 25 s of the full stream ([concept](sensorknoten-konzept.md#11-stages)).

### 10.3 How a buffer gets into PSRAM

Three steps, as done in stage 3 (2026-12-03):

1. **Enable PSRAM** in `sdkconfig.defaults`: `CONFIG_SPIRAM=y`, octal mode for the 8 MB version (`CONFIG_SPIRAM_MODE_OCT=y`) at 80 MHz, and `CONFIG_SPIRAM_USE_CAPS_ALLOC=y`. PSRAM is not added to the normal heap, so `malloc` never returns it by surprise. Only buffers that are placed there on purpose live in PSRAM.
2. **Place the buffer.** With `CONFIG_SPIRAM_ALLOW_BSS_SEG_EXTERNAL_MEMORY=y`, a static array goes into PSRAM with `EXT_RAM_BSS_ATTR`. A buffer can also be allocated at start with `heap_caps_malloc(size, MALLOC_CAP_SPIRAM)`. Keep DMA targets, atomics and the FFT work buffer internal.
3. **Measure again.** Compare free heap, core 1 load and the ring peak in `status` before and after ([how to measure](ressourcen-und-optimierung.md#7-measure-again)). In stage 3 static internal RAM fell from 300 to 204 KiB and free heap rose from 98 to 199 KiB.

`CONFIG_SPIRAM_TRY_ALLOCATE_WIFI_LWIP=y` additionally lets Wi-Fi and lwIP take their dynamic buffers from PSRAM.

## Related pages

- [Sensor node concept](sensorknoten-konzept.md): decisions, frame protocol and stages
- [Resources and optimisation](ressourcen-und-optimierung.md): measured load, latency and memory
- [USB interfaces](../usb-schnittstellen.md): ports, shell commands and frame format
- [First bring-up](erste-inbetriebnahme.md): FIFO configuration and sensor accuracy
- [Event detection](ereigniserkennung.md): band, thresholds, events and the reference model
