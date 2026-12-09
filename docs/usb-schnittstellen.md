# USB interfaces: ports, shell, logs and data formats

[Project overview](../README.md) · [Quickstart](quickstart.md) · [Setup](setup.md) · [GSVmulti](firmware/gsvmulti.md) · [Live view](live-view.md) · [Troubleshooting](glossar-fehlersuche.md)

This is the reference for everything that talks to the XIAO from the PC. Read section 1 for the big picture and use the rest as a lookup.

## 1. The big picture

The XIAO has **one** USB-C connector, but the firmware turns it into **two virtual COM ports**. Firmware log messages use a third, separate path.

```mermaid
flowchart LR
    subgraph XIAO["XIAO ESP32S3"]
        S["IIS3DWB sensor<br/>via SPI"] --> C["Capture task"]
        C --> D["USB CDC 0<br/>data"]
        C --> L["USB CDC 1<br/>shell"]
        C -.-> U["UART0 pads<br/>D6 / D7"]
    end
    D == "binary frames<br/>or GSVmulti text" ==> P1["Recorder, live view,<br/>GSVmulti"]
    L == "typed commands<br/>and replies" ==> P2["Terminal<br/>(miniterm, PuTTY)"]
    U -. "log messages<br/>115200 baud" .-> P3["USB-UART adapter<br/>(optional)"]
```

| Port | Carries | Used by | Needs |
| --- | --- | --- | --- |
| **Data port** (CDC 0) | Measurements | `capture_xyz.py`, live view, GSVmulti | Nothing else |
| **Shell port** (CDC 1) | Text commands and answers | You, in a terminal | A terminal program |
| **UART0 pads** | Firmware log messages | You, for debugging | USB-UART adapter |
| **Flash port** (ROM) | Firmware upload | `idf.py flash` | Only visible before the firmware runs, after the shell command `download`, or after BOOT + RESET |

## 2. Recognise the ports

Windows gives the ports arbitrary numbers such as `COM10` and `COM12`. The numbers can change when you use another USB socket. Identify the role by the USB interface number:

1. Open **Device Manager** and expand **Ports (COM & LPT)**.
2. Double-click one port, open the **Details** tab and select the property **Hardware Ids**.
3. Look for the text after `MI_`:

| Hardware ID contains | Role |
| --- | --- |
| `MI_00` | **Data port** |
| `MI_02` | **Shell port** |
| `VID_303A` without `MI_` (flash mode) | ROM flash port |

> [!TIP]
> Write both numbers on a sticky note. Every example in this documentation uses **`COM12` for data** and **`COM10` for the shell**. Replace them with yours.

## 3. Open the shell

The shell is a small command prompt on the XIAO. It never changes your recording, so you can use it while data flows.

```powershell
python -m serial.tools.miniterm COM10 115200 --eol CRLF --echo --filter direct
```

The shell sends plain text, so every terminal shows it cleanly. `color on` turns on ANSI colours for the current connection. Your terminal must then process ANSI codes: in miniterm add `--filter direct`, otherwise it shows codes such as `␛[1m` as text. Backspace works for corrections. The shell ignores arrow keys.

Settings for any other terminal program (PuTTY, Tera Term): **115200 baud, 8 data bits, no parity, 1 stop bit, no flow control**, local echo **on**, line ending **CR+LF**. In PuTTY choose *Connection type: Serial*.

You see a greeting and the prompt:

```text
IIS3DWB vibration logger - XIAO ESP32S3, data on the other USB port
Type help for commands.
iis3dwb>
```

Press **Ctrl+]** to leave miniterm. A line can hold at most 48 characters.

### Shell commands

| Command | What it does | Notes |
| --- | --- | --- |
| `help` | Lists all commands | |
| `download` | Restarts into the ROM download mode. The USB device detaches, the CDC ports disappear and the ROM flash port appears within a few seconds. Flash with `--after watchdog-reset`, because the ROM port cannot start the application with a plain hard reset | Flashing then needs no BOOT or RESET button |
| `status` | Sensor ID, capture state, rate, sample count, buffer fill, error counters, output mode, free memory (`Memory N KB free, largest block M KB, PSRAM P KB free`, internal RAM first) and core 1 load during a capture (`Core 1 B % busy, SPI S % (U us per block)`) | `Sensor id 0x7B` is healthy |
| `sample` | Shows the latest X, Y and Z in mg | Reports `error no sample yet` before the first block |
| `stats` | Last complete 1 s window at 10 kHz: mean, RMS, peak and kurtosis per axis in m/s², plus the processing time per window and its split into resampler, statistics, spectrum and monitor | Needs a running capture. See [statistics and spectra](#44-statistics-and-spectra-at-10-khz) |
| `mode` | Shows the data port protocol: `raw` or `gsvmulti` | Default after every reset is `raw` |
| `spectrum` | Spectrum interval, configuration number and the strongest frequency per axis of the last spectrum | Ignores the two lowest bins |
| `spectrum <s>` | Averages spectra over `s` seconds, 0 to 3600. `0` turns spectra off | Takes effect at the next 1 s window. Back to 1 s after every reset |
| `spi` | SPI clock and burst mode for the next capture, and for the last capture the actual clock, mode and register check result | `register check 0 mismatches` is healthy |
| `spi clock <MHz>` | SPI clock for the next capture, 1 to 10 MHz. Default 5 | Only while no capture runs. 10 MHz has no timing margin, see the [concept](firmware/sensorknoten-konzept.md#93-spi-clock-and-dma-burst-2026-12-04) |
| `resampler plain\|dsp` | Computes the resampler dot product with ESP-DSP (`dsps_dotprod_f32`, default) or the plain loop | Takes effect at the next capture. For A/B measurements, see the [concept](firmware/sensorknoten-konzept.md#94-compiler-optimisation-and-esp-dsp-2026-12-04) |
| `spi poll\|dma` | Reads the FIFO by polling or by DMA with interrupt. Default `dma` | Only while no capture runs. Settings are lost at reset |
| `events` (or `trigger`) | Monitoring phase (`off`, `learning`, `armed`, `event`), learned windows and minutes, events since boot, the active event and the trigger settings | See [baseline and events](#45-baseline-triggers-and-events) |
| `baseline` | Median, MAD, trigger and end threshold, drop trigger and drop end and the last value for each of the nine channels (X, Y, Z × RMS, peak, kurtosis) | Zero until the first minute is learned. `-inf` where a channel cannot drop |
| `baseline reset` | Forgets the baseline and starts learning again | Takes effect at the next 1 s window |
| `trigger on` / `trigger off` | Enables or disables triggers. Learning continues while off | |
| `trigger drop on` / `trigger drop off` | Enables or disables drop triggers: a window value far below the baseline also starts an event. Default on | See [drop triggers](#45-baseline-triggers-and-events) |
| `trigger k <x>` | Trigger distance in sigma, 1 to 100. Default 6 | The end threshold is half the distance |
| `trigger floor rms\|peak\|kurt <x>` | Lowest trigger level per feature. Defaults 0.1 m/s², 0.5 m/s² and 6 | Stops triggers on very quiet machines |
| `trigger learn <s>` | Windows to learn before the first trigger, up to 7 days. Default 3600 | At least two minutes are always needed |
| `trigger pre\|post\|max <s>` | Raw data before the trigger (0 to 10 s, default 2), quiet windows that end an event (1 to 60, default 2) and the longest event (1 to 600 s, default 30) | Settings are lost at reset |
| `trigger rhythm <value>` | Enable the experimental impact rhythm mode with a second-difference threshold in m/s². Use `0` to disable it | The threshold applies at the next 1 s window |
| `trigger accept` | Confirm a stable impact rhythm measured during known-good operation | Run during an active capture, then use `events` to confirm that the rhythm is armed |
| `mode raw` | Binary frames, full rate by default (frame format v1) | Close the data port first |
| `mode monitor` | Binary frames, monitoring profile by default (INFO v2) | Close the data port first |
| `mode gsvmulti` | 10 Hz text for GSVmulti | Close the data port first |
| `color on` / `color off` | ANSI colours for this connection | Off after every reconnect |
| `stream on` / `stream off` | Starts or stops the GSVmulti text output | Only in `gsvmulti` mode, data port open |

Replies start with `ok`, `busy` or `error`. Typical messages:

| Reply | Meaning | What to do |
| --- | --- | --- |
| `busy close data port before switching` | A program has the data port open | Close it, then repeat the command |
| `busy capture active` | A recording or stream is running | Stop it first (`stream off`, or close the recorder) |
| `error select gsvmulti first` | `stream on` outside GSVmulti mode | Run `mode gsvmulti` |
| `error data port closed` | `stream on` without an open data port | Open the data port in GSVmulti first |
| `error use trigger on\|off, drop on\|off, k 1..100, ...` | A `trigger` argument is missing or out of range | Check the ranges in the table above |
| `error sensor unavailable or not ready` | The sensor did not answer at start-up | Check [wiring](hardware/verdrahtung.md) |

## 4. The data port

The data port has three modes. Switch with the shell (section 3). `raw` and `monitor` send the same binary frames and differ only in the profile a session starts with when the port opens or on `START`. The PC can choose the profile for every session with `FULL` or `MONITOR` (section 4.2).

| Mode | Output | Rate | Use for |
| --- | --- | --- | --- |
| `raw` (default) | Binary frames, **full-rate profile** | Every sample, 26,667 Hz, plus statistics, spectra and events | Recordings, live view |
| `monitor` | Binary frames, **monitoring profile** | 1 s statistics and events, raw data at 10 kHz only around an event | What the CAN Edge gateway receives, long unattended runs |
| `gsvmulti` | Text lines | 10 per second | Monitoring in GSVmulti |

**Monitoring profile.** The sensor runs at full rate and the device computes statistics and the event trigger as usual. It sends no sensor RAW frames (stream 0) and no spectra, and it does not compute the spectra. When an event triggers, the pre-trigger and event raw data at 10 kHz follow as RAW stream 1. INFO announces the profile: protocol version 2, spectrum interval 0, and one extra byte `1` at the end (29 bytes). The final STATUS still counts every sensor sample the session acquired, so a recording can be checked without the raw stream.

> [!WARNING]
> In `raw` mode **opening the data port starts a recording by itself**. Never open it in a plain terminal. You get a stream of unreadable characters and the capture runs until you close the port. Closing the port stops the recording.

### 4.1 Raw mode: frame format v1

The data port sends binary frames modelled on the GSV-32 protocol of ME-Meßsysteme. All numbers are **big-endian** (highest byte first). Floats are IEEE 754 `f32`.

```mermaid
sequenceDiagram
    participant PC as PC program
    participant ESP as XIAO
    PC->>ESP: open data port
    ESP->>PC: INFO (sensor, rates, spectrum interval)
    loop about 417 times per second
        ESP->>PC: RAW (64 samples at 26.7 kHz)
    end
    ESP->>PC: STATS every 1 s, SPECTRUM per interval
    PC->>ESP: STOP + LF (or close the port)
    ESP->>PC: STATUS (final flag, counters)
```

Every frame has the same envelope:

| Offset | Size | Field | Meaning |
| --- | --- | --- | --- |
| 0 | 1 | Prefix | `0xAA` |
| 1 | 1 | Type | `0xE0` INFO, `0xE1` RAW, `0xE2` STATS, `0xE3` SPECTRUM, `0xE4` STATUS, `0xE5` ERROR, `0xE6` EVENT |
| 2 | 2 | Payload length | Bytes of the payload (`u16`). At most 4096 |
| 4 | n | Payload | Common header, then the body of the type |
| 4 + n | 2 | CRC | CRC-16/MODBUS over type, length and payload (`u16`) |
| 6 + n | 1 | Suffix | `0x85` |

Every payload starts with a 24-byte common header:

| Offset | Size | Field | Meaning |
| --- | --- | --- | --- |
| 0 | 4 | Configuration number | Changes whenever a setting takes effect. A new INFO frame announces it |
| 4 | 4 | Sequence | 0 for the first frame of a session, then +1 per frame. A gap means a lost frame |
| 8 | 8 | Sample index | See the table below |
| 16 | 8 | Timestamp | Uptime of the XIAO in µs. For RAW the time the block was read from the sensor |

Bodies after the common header:

| Type | Body length | Content in wire order | Sample index |
| --- | --- | --- | --- |
| **INFO** `0xE0` | 28 (full rate) or 29 (monitoring) | Protocol version (`u8`, 1 = full rate, 2 = monitoring), sensor ID (`u8`, `0x7B`), range in g (`u8`, 2), `INTERNAL_FREQ_FINE` trim (`i8`), sensor rate Hz (`u32`, 26667), output rate Hz (`u32`, 10000), window samples (`u32`, 10000), FFT size and hop (`u16` each, 4096 and 2048), spectrum interval s (`u32`, 0 = off, always 0 in monitoring), m/s² per raw count (`f32`), then in version 2 only the profile (`u8`, 1 = monitoring) | 0 |
| **RAW** `0xE1` | 4 + 6 × samples | Stream (`u8`), axes (`u8`, 3), samples (`u16`), then `X`, `Y`, `Z` per sample as `i16` raw counts. Stream 0: 64 samples at the sensor rate (388 bytes). Stream 1: 10 kHz event data, up to 500 samples per frame from the firmware (parsers accept up to 682) | Stream 0: first sensor sample of the block. Stream 1: first 10 kHz sample |
| **STATS** `0xE2` | 84 | Window samples (`u32`), DSP time for the window in µs (`u32`), dropped windows so far (`u32`), then per axis X, Y, Z six `f32` in m/s²: mean, min, max, RMS, peak, kurtosis | First 10 kHz sample of the window |
| **SPECTRUM** `0xE3` | 22 + 4 × bins | Axis (`u8`, 0 to 2), kind (`u8`, 0 = peak amplitude in m/s²), first bin (`u16`), bins in this frame (`u16`), total bins (`u16`, 2049), averaged segments (`u16`), period samples (`u32`), bin width Hz (`f32`, 2.44), dropped spectra so far (`u32`), then the amplitudes (`f32`) | First 10 kHz sample of the averaging period |
| **STATUS** `0xE4` | 41 + text, or 101 | Flags (`u8`, bit 0 = final, bit 1 = baseline). **Final** (flags 1, once at the end): first and last block read time in µs (`u64` each), then six `u32` counters: FIFO overruns, SPI errors, tag errors, dropped blocks, RAM ring high-water mark, FIFO wake-ups (timed wakes that read at least one block; INT1 interrupts in firmware before the INT1 fix). Up to 63 ASCII characters of diagnostic text may follow. **Baseline** (flags 2, once per 1 s window): see [baseline STATUS](#baseline-status) | Final: total sensor samples of the session. Baseline: first 10 kHz sample of the window |
| **ERROR** `0xE5` | text | ASCII message such as `sensor unavailable` | 0 |
| **EVENT** `0xE6` | 40 | Kind (`u8`, 1 = start, 2 = end), flags (`u8`, bit 0 = 100 ms fast path, bit 1 = ended at the maximum length, bit 2 = ended with the session, bit 6 = drop below the baseline), axis (`u8`, 0 to 2), feature (`u8`, 0 = RMS, 1 = peak, 2 = kurtosis), event ID (`u32`), value (`f32`: start = triggering value, end = largest value of that channel, smallest for a drop), baseline median and MAD (`f32` each), threshold (`f32`: start = trigger, end = end threshold, the drop trigger and drop end for a drop), first event raw sample (`u64`), end of the event raw samples (`u64`, 0 in the start frame) | Start: first 10 kHz sample of the triggering window or 100 ms chunk. End: first 10 kHz sample after the event |

#### Baseline STATUS

After every 1 s window, in both profiles, the firmware sends one STATUS frame with flags 2. It carries the baseline behind the trigger band, so a viewer can draw how close each channel is to triggering. The timestamp is the time the window was complete. Parsers that predate it ignore it: it is a STATUS frame without the final flag, and its 101-byte body lies within the 41 to 104 bytes that older versions of `capture_xyz.py` and the live view accept. Decoders must pick the body layout by the flags byte, not by the frame type alone: bit 0 marks the final layout, bit 1 the baseline layout, and later non-final STATUS frames may use other layouts. Skip a non-final STATUS whose flags you do not know.

| Offset | Size | Field | Meaning |
| --- | --- | --- | --- |
| 0 | 1 | Flags | `2` (baseline), never combined with the final flag |
| 1 | 1 | Phase | 0 = off (`trigger off`), 1 = learning, 2 = armed, 3 = event active |
| 2 | 2 | Minutes | Minute values in the baseline ring (`u16`, 0 to 1440). 0 means no baseline yet. Triggers need at least 2 |
| 4 | 4 | Learned windows | Windows learned since the last reset (`u32`) |
| 8 | 4 | Learn windows | Windows to learn before the first trigger (`u32`, `trigger learn`) |
| 12 | 4 | k | Trigger distance in sigma (`f32`) |
| 16 | 12 | Floors | Lowest trigger level for RMS, peak and kurtosis (`f32` each, m/s², m/s², unitless) |
| 28 | 72 | Channels | Median and MAD (`f32` each) for X RMS, X peak, X kurtosis, Y RMS, …, Z kurtosis |
| 100 | 1 | Options | Bit 0 = impact rhythm mode: only the RMS channels trigger per window, and the 100 ms peak path is off. Bit 1 = drop triggers on (`trigger drop`) |

The thresholds are not sent, because they follow from these fields exactly as the firmware computes them:

```text
sigma      = 1.4826 × MAD
trigger    = max(median + k × sigma, floor)
end        = max(median + k/2 × sigma, 0.8 × floor)
drop       = min(median − k × sigma, 0.5 × median)     only with options bit 1
drop end   = min(median − k/2 × sigma, 0.75 × median)  and median ≥ floor > 0
```

Without drop triggers, or with a median below the floor, a channel cannot drop: treat its drop thresholds as minus infinity.

During learning the thresholds already exist once the first minute value is in, but they cannot start an event yet. The frame goes out after the STATS frame of its window and any EVENT frames it started. It is skipped when the PC falls behind by more than one window; the next one carries the newest baseline.

One spectrum takes nine SPECTRUM frames: three per axis with up to 1000 bins each, so every payload stays below 4096 bytes. Join the chunks by sample index and axis.

Event data has its own sample index: RAW stream 1 counts 10 kHz samples like STATS and EVENT, not sensor samples. The raw frames of an event may arrive before its end frame. They cover `first event raw sample` up to `end of the event raw samples` without overlaps. A gap in the index means samples were overwritten in the 26 s PSRAM ring before the PC collected them.

**Convert raw counts to acceleration.** At ±2 g every count is **0.061 mg**:

```text
acceleration in mg = raw count × 0.061
```

A sensor lying flat should read about +1000 mg on the vertical axis and near 0 on the others. A raw count of 16384 equals 999.424 mg.

**Sample spacing.** RAW frames carry the read time of their block, not of each sample. Use the sample index and the measured rate (about 26,667 Hz) to compute the time of a sample. The `capture_xyz.py verify` report prints the measured rate.

**Reading the format in code.** [`scripts/capture_xyz.py`](../scripts/capture_xyz.py) is a complete reference parser in Python, [`main/frames.hpp`](../main/frames.hpp) the envelope, [`main/frame_builder.cpp`](../main/frame_builder.cpp) the payload of every frame type and [`main/data_stream.cpp`](../main/data_stream.cpp) the source of truth for the frame order.

### 4.2 Control commands on the data port

In `raw` mode the PC can also send ASCII lines ending with LF to the data port:

| Text | Effect |
| --- | --- |
| `STOP` | Ends the running session after the last complete block, then the final STATUS frame follows |
| `START` | Begins a new session on the same connection in the profile of the shell mode (`raw` = full rate, `monitor` = monitoring) |
| `FULL` | Begins a new session in the full-rate profile |
| `MONITOR` | Begins a new session in the monitoring profile |

A command that would begin a session is ignored while one runs. After the port opens, the firmware waits 350 ms for one of these lines before it starts the shell mode's profile by itself. Programs that must also work with older firmware send `MONITOR` or `FULL` followed by `START`: newer firmware starts the named profile and ignores the `START`, older firmware ignores the unknown line and starts full rate, which the INFO version reveals.

Normally you never type these. `capture_xyz.py` and the live view send them for you.

### 4.3 GSVmulti mode: the text format

In `gsvmulti` mode each line has a fixed length of 35 characters:

```text
%+00000.061;-00000.122;+00999.424
```

| Part | Meaning |
| --- | --- |
| `%` | Start marker |
| three values separated by `;` | X, Y and Z in **mg** with three decimals, always with sign |
| line end | Carriage return and line feed (CRLF) |

The range is −1998.848 to +1998.787 mg. The line is sent 10 times per second and shows a **snapshot** of the latest sample, not the full waveform. Setup of the GSVmulti program is in [GSVmulti](firmware/gsvmulti.md).

### 4.4 Statistics and spectra at 10 kHz

While a capture runs, the firmware resamples the stream to exactly 10 kHz, computes statistics per 1 s window and averages amplitude spectra. These are stages 1 and 2 of the [smart sensor node concept](firmware/sensorknoten-konzept.md).

- **Resampler:** polyphase FIR, interpolation 3 and decimation 8, so 26,666.67 Hz × 3 / 8 = 10,000 Hz relative to the sensor clock. It has 405 taps, 0.002 dB passband ripple up to 4.5 kHz and 80 dB attenuation from 5.5 kHz. 0 to 4.5 kHz stays alias-free. Before the first sample, the filter repeats that sample, so it starts without a step.
- **Statistics:** use the same definitions as CAN Edge. RMS is the RMS of the AC part, kurtosis is the Pearson kurtosis `m4 / m2²` (3 for a normal distribution), and peak is `max(|x − mean|)`.
- **Spectrum:** Welch method with esp-dsp. Segments of 4096 samples (0.41 s) with a periodic Hann window advance by 2048 samples. Power is averaged over all segments that end inside the averaging period, then converted to peak amplitude: `sqrt(mean |X|²) / sum(hann)`, doubled except at DC and 5 kHz. A sine of amplitude a shows as a. The bin width is 10000 / 4096 = 2.44 Hz. Periods start at window boundaries, so a 1 s period averages 4 to 5 segments (3 in the first second). The DC bin holds gravity and leaks into bin 1.
- **Output:** in raw mode as STATS and SPECTRUM frames in the recording. In any mode via the shell commands `stats` and `spectrum`. If the PC does not collect a spectrum before the next one is ready, the newer one is dropped and counted.
- **Load:** on core 1 at 240 MHz, about 164 ms per window, which is 16 % of the core. The spectrum adds about 50 ms. One axis is transformed per sensor block, so no single block waits longer than about 3 ms.
- **Memory:** stage 2 used about 160 KB of static buffers in internal RAM and left about 98 KB free heap. Stage 3 moves the spectrum buffers to PSRAM: the build uses 204 KB of the 342 KB internal DIRAM and 1.75 MB PSRAM. `status` shows 199 KB free heap and 6479 KB free PSRAM.

**Check a recording against the reference model.** [`scripts/window_stats.py`](../scripts/window_stats.py) recomputes every window from the raw samples in an `.xyz` file and compares it with the STATS frames. It also recomputes every spectrum with numpy and compares it with the SPECTRUM frames. It needs numpy. Use the project `.venv`:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install numpy pyserial
.venv\Scripts\python scripts\capture_xyz.py record COM11 test.xyz --seconds 60
.venv\Scripts\python scripts\window_stats.py check test.xyz
```

If the filter design changes, run `window_stats.py taps`. It regenerates [`main/resampler_taps.hpp`](../main/resampler_taps.hpp) and formats it with clang-format.

### 4.5 Baseline, triggers and events

Stage 3 of the [concept](firmware/sensorknoten-konzept.md) watches nine channels: RMS, peak and kurtosis of each axis per 1 s window.

- **Baseline:** the median of 60 windows forms a minute value. A ring in PSRAM keeps 1440 minute values (24 h). Median and MAD over the ring give the baseline, `sigma = 1.4826 × MAD`. Windows of an event and windows with invalid values are not learned. The baseline survives a new session, but not a reset.

**Optional impact rhythm mode.** Start the USB capture with only the expected impacts present.
Enable the mode on the shell with `trigger rhythm <value>`. Choose a second-difference threshold
that detects the expected impacts above background noise. Confirm the good run with
`trigger accept` once `events` shows at least ten training impacts. The mode learns one stable
interval from 100 ms to 300 s, with a strength range. The next impact is assigned by time first.
A small isolated strength deviation is counted as a note. Two consecutive small deviations or one
large deviation raise a strength alarm. Only accepted normal impacts update the adaptive estimate
within the confirmed reference.

A persistent extra impact increments the `extra` counter without becoming part of the good
reference. `events` shows whether its incident is open, including after the limited raw clip ends.
The incident closes after the greater of 10 s and three learned periods without an extra impact.
Rhythm mode handles impacts in place of the ordinary peak and kurtosis triggers. RMS monitoring
continues. The confirmed rhythm is held for the current capture. After starting a new capture,
resetting the baseline, or changing the rhythm threshold, confirm a new good run.

The impact strength is the RMS of the second difference over the first 2 ms after the detector
crosses its threshold. The peak sample still determines impact timing. If the calibration rhythm
has become stale or its intervals are unstable, `events` shows `training rejected`.

Rhythm EVENT flags are 8 for an extra impact, 16 for a missing impact and 32 for a strength alarm.
The start index is the detected peak sample or the predicted missing sample when a rhythm reason
starts a raw clip. The corresponding legacy baseline, MAD and threshold fields are zero.
An additional reason that occurs in an open clip is included in its end flags. Use
`capture_xyz.py verify` for frame and sample integrity. The legacy `events.py check` model supports
the ordinary trigger.
- **Learning:** triggers start after `learn` windows (default 3600, one hour) and at least two minutes. `events` shows the progress.
- **Trigger:** a window value above `max(median + k × sigma, floor)` starts an event on the channel with the largest distance in sigma.
- **Drop trigger:** a window value below `min(median − k × sigma, 0.5 × median)` also starts an event, with EVENT flag 64. It catches a machine that stops or runs empty: its RMS falls instead of rising. The level is at most half the median, so a narrow band on a steady machine does not fire on small dips. Channels whose median is below their floor cannot drop, because their level is noise anyway. Disable it with `trigger drop off`; the 100 ms fast path only looks for rises. The **fast path** also checks every 100 ms chunk: its peak against the mean of the previous window, compared with the peak trigger. It catches short impacts that a 1 s window smooths out.
- **End:** after `post` windows in a row where every value is at most `max(median + k/2 × sigma, 0.8 × floor)`, at least the drop end `min(median − k/2 × sigma, 0.75 × median)` where drops apply, and no 100 ms chunk exceeded the peak end threshold. Or at `max` seconds, or when the session stops.
- **Raw data:** the firmware keeps the last 26 s of the 10 kHz signal in PSRAM as raw counts. An event sends `pre` seconds before the trigger up to its end as RAW stream 1. Consecutive events never send the same sample twice.
- **Order on the wire:** INFO, STATS and EVENT frames come first, then the [baseline STATUS](#baseline-status) of the last window, then spectra, then the sensor RAW frames. Event raw data fills the remaining bandwidth.

**Check events against the reference model.** [`scripts/events.py`](../scripts/events.py) replays the STATS frames of a recording through the same baseline and checks every EVENT frame: thresholds, triggering channel, missed triggers, end and raw range. It compares the event raw data with the resampled reference within one count. It assumes the baseline was reset before the recording and default settings, or the same settings as options (`--no-drop` after `trigger drop off`):

```powershell
# shell: baseline reset, then trigger learn 120
.venv\Scripts\python scripts\capture_xyz.py record COM11 events.xyz --seconds 300
.venv\Scripts\python scripts\events.py check events.xyz --learn 120
```

Decisions within 0.5 mm/s² of a threshold are counted as ambiguous instead of failing, because the reference resampler runs in float64 and the ESP32 in float32.

## 5. Reading the firmware logs

The firmware also prints diagnostic messages, for example `WHO_AM_I = 0x7B` at start-up or `Sensor setup failed`. They do **not** appear on a USB port. They go out on the chip's **UART0**, which is reachable on two XIAO pads:

| XIAO pad | GPIO | Role |
| --- | --- | --- |
| `D6` | GPIO43 | UART0 **TX**, firmware → PC |
| `D7` | GPIO44 | UART0 RX, PC → firmware (unused) |

1. Get a **3.3 V** USB-UART adapter (CP2102, CH340, FT232 …). A 5 V level can damage the XIAO.
2. Connect adapter **RX** to XIAO **D6**, adapter **GND** to XIAO **GND**. Leave the other wires open.
3. Plug in the adapter and find its COM port in Device Manager.
4. Open it at **115200 baud**:

   ```powershell
   python -m serial.tools.miniterm COMx 115200
   ```

5. Press the **RESET** button on the XIAO. The start-up messages appear.

> [!NOTE]
> This path is derived from the project configuration (`CONFIG_ESP_CONSOLE_UART_DEFAULT` in [`sdkconfig.defaults`](../sdkconfig.defaults)) and the [XIAO pinout](hardware/xiao-esp32s3-pinout.md). It has not been tried on hardware. An older local `sdkconfig` can still point the console to USB-Serial/JTAG. See [Configuration](config.md#the-local-sdkconfig-trap).

For normal work you need no log cable. The shell command `status` shows the sensor ID and all error counters.

## 6. Which program may use which port?

| Program | Data port | Shell port |
| --- | --- | --- |
| `capture_xyz.py record` | Yes | Optional, at the same time |
| [Live view](live-view.md) | Yes | Optional |
| GSVmulti | Yes (`gsvmulti` mode) | Used to switch mode |
| Terminal (miniterm, PuTTY) | **No** (starts a recording, shows garbage) | Yes |
| `idf.py flash` | No | No (use the flash port) |

**Only one program can hold a COM port at a time.** If a tool reports "access denied" or "port busy", another program (or an old terminal window) still has it open.
