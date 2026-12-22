# USB interfaces: ports, shell, logs and data formats

[Project overview](../README.md) · [Quickstart](quickstart.md) · [Setup](setup.md) · [GSVmulti](firmware/gsvmulti.md) · [Live view](live-view.md) · [Troubleshooting](glossar-fehlersuche.md)

This is the reference for everything that talks to the XIAO from the PC. Read section 1 for the big picture and use the rest as a lookup.

**In short:**

- One USB-C cable gives two COM ports: the **data port** (`MI_00`) for measurements and the **shell port** (`MI_02`) for typed commands.
- Opening the data port in `raw` mode starts a recording. Never open it in a plain terminal.
- Settings changed on the shell are saved in flash and survive a restart. `store` shows them, `store forget` returns to the defaults.
- Firmware logs go to the UART0 pads, not to USB.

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
python -m serial.tools.miniterm COM10 115200 --eol CRLF --filter direct
```

The shell sends plain text, so every terminal shows it cleanly. `color on` turns on ANSI colours for the current connection. Your terminal must then process ANSI codes: in miniterm add `--filter direct`, otherwise it shows codes such as `␛[1m` as text. The shell ignores arrow keys.

**Echo.** The shell sends every typed character back, so the terminal needs no local echo; with local echo on you see each character twice. Editing works as in a Unix terminal:

- **Backspace** or **Delete** erases the last character with `\b \b`.
- **Ctrl+U** erases the whole line.
- **Enter** (CR, LF or CR+LF) echoes one line end before the reply.
- A tab is echoed as one space, so backspace stays in step.
- In `wifi set <ssid> <password>` the password is echoed as `*`, once the SSID argument is complete. A quoted SSID is complete at its closing quote, a plain one at the first space. See [Join a network](wifi-tcp.md#join-a-network).
- Escape sequences such as arrow keys are dropped without echo. Characters beyond the line limit are not echoed, and the line is rejected with `error command too long`.

Scripts that read replies see the echoed command line first. [check_usb_shell.py](../scripts/check_usb_shell.py) drops that line when it equals the command.

Settings for any other terminal program (PuTTY, Tera Term): **115200 baud, 8 data bits, no parity, 1 stop bit, no flow control**, local echo **off**, line ending **CR+LF**. In PuTTY choose *Connection type: Serial*.

You see a greeting and the prompt:

```text
IIS3DWB vibration logger - XIAO ESP32S3, data on the other USB port
Type help for commands.
iis3dwb>
```

Press **Ctrl+]** to leave miniterm. A line can hold at most 224 characters. Programs send longer setup requests in a [frame](xyz-setup-protocol.md#long-requests-in-a-frame): the line `setup frame <length> <crc32>`, then the request without echo.

### Shell commands

Every setting below except `color` and `stream` is **saved in flash** about 2 s after it changes and applies again after a restart ([saved settings](firmware/einsatzprofile.md#3-saved-settings-and-band)). A board that was used before may therefore not run the defaults. `store` lists what is saved. How the band, triggers and events work is explained in [event detection](firmware/ereigniserkennung.md).

| Command | What it does | Notes |
| --- | --- | --- |
| `help` | Lists all commands | |
| `acquisition autostart on` / `acquisition autostart off` | Saves whether autonomous monitoring starts after restoration at boot. Default off | Use `acquisition start` and `acquisition stop` for the running capture |
| `download` | Restarts into the ROM download mode. The USB device detaches, the CDC ports disappear and the ROM flash port appears within a few seconds. Flash with `--after watchdog-reset`, because the ROM port cannot start the application with a plain hard reset | Flashing then needs no BOOT or RESET button |
| `status` | Sensor ID, capture state, rate, sample count, buffer fill, error counters, output mode, free memory (`Memory N KB free, largest block M KB, PSRAM P KB free`, internal RAM first) and core 1 load during a capture (`Core 1 B % busy, SPI S % (U us per block)`) | `Sensor id 0x7B` is healthy |
| `sample` | Shows the latest X, Y and Z in mg | Reports `error no sample yet` before the first block |
| `range` / `range 2\|4\|8\|16` | Shows or sets the sensor full scale in g. Default ±2 g | Takes effect at the next capture. INFO carries the range and the gain, so the tools follow it. `status` shows the range of the last capture. `rail-*` presets set ±8 or ±16 g |
| `preset` / `preset <name>` | Lists the presets or applies one: `machine`, `rail-carbody`, `rail-bogie`, `rail-axlebox` | Sets range, trigger, learning and spectrum. See [deployment profiles](firmware/einsatzprofile.md) |
| `acquisition` / `acquisition start\|stop` | Shows the owner and epoch of the capture and the preview, or starts and stops the autonomous detection | `start` measures in the monitoring profile without a program on the data port. Not saved: after a restart the detection is off. A program or [preview](xyz-setup-protocol.md#previewstart-and-previewstop) may join it; `stop` then hands the capture to it |
| `setup describe\|read\|status` | Abilities and limits, settings, or state of the node. Programs send `setup {...}` and get the same values as one line of JSON | `describe`, `read`, `status` and `validate` change nothing. `apply` changes settings and saves them as one revision. See the [setup protocol](xyz-setup-protocol.md) |
| `store` | Shows what is saved in flash: settings, band, write and error counts, NVS use, and whether the band in use was restored | Settings are saved 2 s after a change, the band when the monitor arms and then at most every 10 min |
| `store forget` | Erases the saved settings and band | The defaults apply after the next restart |
| `store stress <n>` | Diagnostic: erases and writes `n` flash sectors (1 to 64) of the storage partition and reports the longest erase | Run it during a capture, then check `status` for FIFO errors |
| `stats` | Last complete 1 s window at 10 kHz: mean, RMS, peak and kurtosis per axis in m/s², plus the processing time per window and its split into resampler, statistics, spectrum and monitor | Needs a running capture. See [statistics and spectra](#44-statistics-and-spectra-at-10-khz) |
| `mode` | Shows the data port protocol: `raw`, `monitor` or `gsvmulti` | Default `raw` |
| `spectrum` | Spectrum interval, configuration number and the strongest frequency per axis of the last spectrum | Ignores the two lowest bins |
| `spectrum <s>` | Averages spectra over `s` seconds, 0 to 3600. `0` turns spectra off. Default 1 | Takes effect at the next 1 s window |
| `spi` | SPI clock and burst mode for the next capture, and for the last capture the actual clock, mode and register check result | `register check 0 mismatches` is healthy |
| `spi clock <MHz>` | SPI clock for the next capture, 1 to 10 MHz. Default 5 | Only while no capture runs. 10 MHz has no timing margin, see the [concept](firmware/sensorknoten-konzept.md#93-spi-clock-and-dma-burst-2026-12-04) |
| `resampler plain\|dsp` | Computes the resampler dot product with ESP-DSP (`dsps_dotprod_f32`, default) or the plain loop | Takes effect at the next capture. For A/B measurements, see the [concept](firmware/sensorknoten-konzept.md#94-compiler-optimisation-and-esp-dsp-2026-12-04) |
| `spi poll\|dma` | Reads the FIFO by polling or by DMA with interrupt. Default `dma` | Only while no capture runs |
| `events` (or `trigger`) | Monitoring phase (`off`, `learning`, `armed`, `event`), learning mode, learned windows, size of the learned set and horizon, `q`, `holding` during an event, late band recomputations, events since boot, the active event and the trigger settings | See [event detection](firmware/ereigniserkennung.md#2-phases). `late` should stay 0 |
| `baseline` | Center, spread, `lo`, `hi`, trigger and end threshold, drop trigger and drop end and the last value for each of the nine channels (X, Y, Z × RMS, peak, kurtosis) | `nan` and `inf` until the first band is computed. `-inf` where a channel cannot drop |
| `baseline reset` | Forgets the learned band and starts learning again | Takes effect at the next 1 s window |
| `trigger on` / `trigger off` | Enables or disables triggers. Learning continues while off | |
| `trigger drop on` / `trigger drop off` | Enables or disables drop triggers: a window value far below the band also starts an event. Default on | See [the thresholds](firmware/ereigniserkennung.md#3-the-band-and-its-thresholds) |
| `trigger mode fixed\|continuous` | `fixed`: learn for the learning time, then freeze the band. `continuous` (default): keep learning the windows inside the end lines over the horizon | Changing the mode starts learning anew |
| `trigger k <x>` | Margin beyond the normal range in spreads, 0.5 to 20. Default 3 | Since baseline v2 `k` is a margin beyond `hi`, not a distance from the median. The end threshold uses half the margin |
| `trigger quantile <p>` | Upper quantile of the normal range in percent, 90 to 99.9. Default 99 | The lower one is `100 − p` |
| `trigger floor rms\|peak\|kurt <x>` | Lowest trigger level per feature. Defaults 0.1 m/s², 0.5 m/s² and 6 | Stops triggers on very quiet machines |
| `trigger learn <time>` | Learning time before the first trigger, 30 s to 7 days, with `s`, `m`, `h` or `d` (`30s`, `10m`, `1h`). A plain number is seconds. Default `1h` | Starts learning anew. At least 30 learned windows are always needed |
| `trigger horizon <time>` | Memory of the continuous band, 1 min to 24 h. Default `1h` | Older learned windows drop out at the next recomputation |
| `trigger pre\|post\|max <s>` | Raw data before the trigger (0 to 10 s, default 2), quiet windows that end an event (1 to 60, default 2) and the longest event (1 to 600 s, default 30) | |
| `trigger rhythm <value>` | Enables the experimental impact rhythm mode with a second-difference threshold in m/s². `0` turns it off | Applies at the next 1 s window. See [impact rhythm mode](firmware/ereigniserkennung.md#8-optional-impact-rhythm-mode) |
| `trigger accept` | Confirms a stable impact rhythm measured during known-good operation | Run during a capture, then check with `events` that the rhythm is armed |
| `mode raw` | Binary frames, full rate by default (frame format v1) | Close the data port first |
| `mode monitor` | Binary frames, monitoring profile by default (INFO v2) | Close the data port first |
| `mode gsvmulti` | 10 Hz text for GSVmulti | Close the data port first |
| `color on` / `color off` | ANSI colours for this connection | Not saved. Off after every reconnect |
| `stream on` / `stream off` | Starts or stops the GSVmulti text output | Only in `gsvmulti` mode, data port open. Not saved |

Replies start with `ok`, `busy` or `error`. Typical messages:

| Reply | Meaning | What to do |
| --- | --- | --- |
| `busy close data port before switching` | A program has the data port open | Close it, then repeat the command |
| `busy capture active` | A recording or stream is running | Stop it first (`stream off`, or close the recorder) |
| `busy capture of classic, wait` | `acquisition start` while another owner holds the capture: `classic`, `preview` or `gsvmulti` | Wait, or end that program first |
| `busy too many requests, try again` | Four requests from the shell, the setup and the restore already wait for the data task | Repeat the command |
| `busy sensor.spi_burst, stop the capture first` | `spi ...` while a capture runs | Close the data port, then repeat |
| `error select gsvmulti first` | `stream on` outside GSVmulti mode | Run `mode gsvmulti` |
| `error data port closed` | `stream on` without an open data port | Open the data port in GSVmulti first |
| `error use trigger on\|off, drop on\|off, k 0.5..20, ...` | The shell cannot read the `trigger` argument | Check the commands in the table above |
| `error outOfRange monitor.pre_s, use a whole number 0 to 10 s` | The value is not allowed, nothing was changed. `notAllowed` and `wrongType` look the same | Use a value inside the limits. All [error names](xyz-setup-protocol.md#errors-of-one-setting) |
| `error blocked range_g, sensorUnknown` | `range`, `spi` or `preset` needs a working sensor | Check [wiring](hardware/verdrahtung.md) |
| `error unknown preset, type preset for the list` | Misspelt preset name | Run `preset` for the list |
| `error sensor unavailable or not ready` | The sensor did not answer at start-up | Check [wiring](hardware/verdrahtung.md) |

## 4. The data port

The data port has three modes. Switch with the shell (section 3). `raw` and `monitor` send the same binary frames and differ only in the profile a session starts with when the port opens or on `START`. The PC can choose the profile for every session with `FULL` or `MONITOR` (section 4.2).

| Mode | Output | Rate | Use for |
| --- | --- | --- | --- |
| `raw` (default) | Binary frames, **full-rate profile** | Every sample, 26,667 Hz, plus statistics, spectra and events | Recordings, live view |
| `monitor` | Binary frames, **monitoring profile** | 1 s statistics and events, raw data at 10 kHz only around an event | What the CAN Edge gateway receives, long unattended runs |
| `gsvmulti` | Text lines | 10 per second | Monitoring in GSVmulti |

**Monitoring profile.** The sensor runs at full rate and the device computes statistics and the event trigger as usual. It sends no sensor RAW frames (stream 0) or spectra. The [optional band telemetry](#shadow-frequency-band-values) enables the Welch transform in this profile. When an event triggers, the pre-trigger and event raw data at 10 kHz follow as RAW stream 1. INFO announces the profile: protocol version 2, spectrum interval 0, and one extra byte `1` at the end (29 bytes). The final STATUS still counts every sensor sample the session acquired, so a recording can be checked without the raw stream.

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
    ESP->>PC: STATS and band group every 1 s, EVENT when triggered
    ESP->>PC: SPECTRUM per interval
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

Type `0xE7` is the draft of the [cycle result](firmware/can-edge-protocol.md) for CAN Edge. The firmware does not send it yet.

Bodies after the common header:

| Type | Body length | Content in wire order | Sample index |
| --- | --- | --- | --- |
| **INFO** `0xE0` | 28 (full rate) or 29 (monitoring) | Protocol version (`u8`, 1 = full rate, 2 = monitoring), sensor ID (`u8`, `0x7B`), range in g (`u8`, 2, 4, 8 or 16), `INTERNAL_FREQ_FINE` trim (`i8`), sensor rate Hz (`u32`, 26667), output rate Hz (`u32`, 10000), window samples (`u32`, 10000), FFT size and hop (`u16` each, 4096 and 2048), spectrum interval s (`u32`, 0 = off, always 0 in monitoring), m/s² per raw count (`f32`), then in version 2 only the profile (`u8`, 1 = monitoring) | 0 |
| **RAW** `0xE1` | 4 + 6 × samples | Stream (`u8`), axes (`u8`, 3), samples (`u16`), then `X`, `Y`, `Z` per sample as `i16` raw counts. Stream 0: 64 samples at the sensor rate (388 bytes). Stream 1: 10 kHz event data, up to 500 samples per frame from the firmware (parsers accept up to 682) | Stream 0: first sensor sample of the block. Stream 1: first 10 kHz sample |
| **STATS** `0xE2` | 84 | Window samples (`u32`), DSP time for the window in µs (`u32`), dropped windows so far (`u32`), then per axis X, Y, Z six `f32` in m/s²: mean, min, max, RMS, peak, kurtosis | First 10 kHz sample of the window |
| **SPECTRUM** `0xE3` | 22 + 4 × bins | Axis (`u8`, 0 to 2), kind (`u8`, 0 = peak amplitude in m/s²), first bin (`u16`), bins in this frame (`u16`), total bins (`u16`, 2049), averaged segments (`u16`), period samples (`u32`), bin width Hz (`f32`, 2.44), dropped spectra so far (`u32`), then the amplitudes (`f32`) | First 10 kHz sample of the averaging period |
| **STATUS** `0xE4` | 41 + text, 48, 60 or 80 | Flags (`u8`) select the layout. **Final** (flags 1, once at the end, 41 bytes + text): first and last block read time in µs (`u64` each), then six `u32` counters: FIFO overruns, SPI errors, tag errors, dropped blocks, RAM ring high-water mark, FIFO wake-ups (timed wakes that read at least one block; INT1 interrupts in firmware before the INT1 fix). Up to 63 ASCII characters of diagnostic text may follow. **Band header** (flags 4, 48 bytes) and **band channel** (flags 8, 60 bytes), once per 1 s window: see [baseline STATUS](#baseline-status). Firmware before baseline v2 sent flags 2 with 101 bytes instead. **Shadow frequency-band values** (flags 16, 80 bytes) are optional. **Stream start** (flags 32, 48 bytes) follows INFO in the stream of a preview or of a program that joined a running capture, see [stream start](#stream-start) | Final: total sensor samples of the session. Band and shadow values: first 10 kHz sample of the window |
| **ERROR** `0xE5` | text, at most 64 | ASCII message such as `sensor unavailable` | 0 |
| **EVENT** `0xE6` | 40 | Kind (`u8`, 1 = start, 2 = end), flags (`u8`, bit 0 = 100 ms fast path, bit 1 = ended at the maximum length, bit 2 = ended with the session, bit 6 = drop below the baseline, bit 7 = sustained rise of [rule B](firmware/impact-rule-firmware.md)), axis (`u8`, 0 to 2), feature (`u8`, 0 = RMS, 1 = peak, 2 = kurtosis), event ID (`u32`), value (`f32`: start = triggering value, end = largest value of that channel, smallest for a drop), baseline median and MAD (`f32` each), threshold (`f32`: start = trigger, end = end threshold, the drop trigger and drop end for a drop, the body trigger and body end for a sustained rise), first event raw sample (`u64`), end of the event raw samples (`u64`, 0 in the start frame) | Start: first 10 kHz sample of the triggering window or 100 ms chunk. End: first 10 kHz sample after the event |

#### Baseline STATUS

After every 1 s window, in both profiles, the firmware sends one **band group** of ten non-final STATUS frames: a header (flags `4`, 48 bytes) and one frame per channel (flags `8`, 60 bytes) for X RMS, X peak, X kurtosis, Y RMS, …, Z kurtosis. All frames of a group carry the window's first 10 kHz sample as their index and the time the window was complete as their timestamp. They follow the STATS frame of their window and the EVENT frames it caused, and they carry the thresholds that judged **that** window, so a viewer draws them over the window without shifting and never recomputes a threshold. The [baseline v2 design, section 8](firmware/baseline-v2-design.md#8-data-for-the-live-view) defines every field; the firmware fills them as follows:

- Header: phase, state bits (0 holding, 1 fixed mode, 3 drops on, 4 rhythm mode, 5 band restored after a restart, 6 hybrid learned set, 7 [impact rule B](firmware/impact-rule-firmware.md) on), layout version `1`, learned windows, learning time, horizon (in fixed mode the learning time, at most 24 h), size of the smallest learned set, `k`, `q` and the three floors. Adoptions and the reference age are 0 until stages B and C.
- Channel: verdict bits of the window (0 above the trigger, 1 below the drop trigger, 2 outside the end lines, 3 learned, 5 not finite), health `255` (no reference yet), trigger, end, drop end, drop trigger, center, spread, `lo`, `hi`, then reference center and health ratio as NaN and the pending windows as 0. With rule B on, bytes 48 to 59 carry the body trigger and body end (`f32` each), the impact cluster size (`u16`, 0 without a cluster), the current run above the body trigger and the longest learned run (`u8` each, saturating at 255); with rule B off they stay 0. A sustained-rise event ends at the body end line of its channel; the end line at offset 8 stays the ordinary one.
- Minus infinity means the channel cannot drop. Before the first band, center, spread, `lo` and `hi` are NaN and the triggers infinite.

A started group is finished before the next STATS frame. If the PC falls behind, whole groups are skipped, never single frames. Parsers that predate the group ignore it: every frame is a STATUS without the final flag and with a body of 41 to 104 bytes, which older versions of `capture_xyz.py` and the live view skip. Decoders must pick the body layout by the flags byte, not by the frame type alone, and skip a non-final STATUS whose flags they do not know. Firmware before baseline v2 sent one STATUS with flags 2 instead; `capture_xyz.py` and the live view still decode it.

One spectrum takes nine SPECTRUM frames: three per axis with up to 1000 bins each, so every payload stays below 4096 bytes. Join the chunks by sample index and axis.

Event data has its own sample index: RAW stream 1 counts 10 kHz samples like STATS and EVENT, not sensor samples. The raw frames of an event may arrive before its end frame. They cover `first event raw sample` up to `end of the event raw samples` without overlaps. A gap in the index means samples were overwritten in the 26 s PSRAM ring before the PC collected them.

**Convert raw counts to acceleration.** The gain depends on the range in the INFO frame. At ±2 g every count is **0.061 mg**, and it doubles with every range step:

```text
acceleration in mg = raw count × 0.061 × (range in g / 2)
```

| Range | mg per count | Largest value, about |
| --- | --- | --- |
| ±2 g (default) | 0.061 | ±1999 mg |
| ±4 g | 0.122 | ±3998 mg |
| ±8 g | 0.244 | ±7995 mg |
| ±16 g | 0.488 | ±15991 mg |

INFO also carries the gain in m/s² per count, so a parser needs no table. At ±2 g a sensor lying flat reads about +1000 mg (raw count about 16384) on the vertical axis and near 0 on the others.

**Sample spacing.** RAW frames carry the read time of their block, not of each sample. Use the sample index and the measured rate (about 26,667 Hz) to compute the time of a sample. The `capture_xyz.py verify` report prints the measured rate.

**Reading the format in code.** [`scripts/capture_xyz.py`](../scripts/capture_xyz.py) is a complete reference parser in Python, [`main/frames.hpp`](../main/frames.hpp) the envelope, [`main/frame_builder.cpp`](../main/frame_builder.cpp) the payload of every frame type and [`main/data_stream.cpp`](../main/data_stream.cpp) the source of truth for the frame order.

#### Shadow frequency-band values

Build with `CONFIG_XYZ_SHADOW_BANDS=y` to send one additional non-final STATUS frame per complete 1 s window in both XYZ profiles. The FFT runs with `spectrum 0` and during a multi-second spectrum interval. The option defaults off. INFO, STATS, SPECTRUM, EVENT and the baseline STATUS group keep their existing layouts.

The values use the `machine` frequency edges 10, 200, 1,000, 2,400 and 4,500 Hz. Each bin belongs to the range whose lower edge is inclusive and upper edge is exclusive. The common header contains the first 10 kHz sample of the window and the uptime when the window was complete. The last FFT segment can finish several blocks later. The stream can skip a whole values frame if the host falls behind. Use the sample index to detect gaps.

| Body offset | Type | Field |
| --- | --- | --- |
| 0 | 4 × u8 | Flags `16`, layout `1`, band set `1` (machine), state `0` |
| 4 | u16 | Welch segments ending in the window |
| 6 | 4 × u16 | Above, outside, learned and drift masks. All four are reserved as zero in the telemetry build |
| 14 | 12 × f32 | RMS in m/s², four bands each for X, Y and Z in that order |
| 62 | 3 × (u16, f32) | Strongest bin and its peak amplitude in m/s², one pair per axis, searching bins 2 through Nyquist |

The body is 80 bytes, or 111 bytes including the header and envelope. Older capture tools and XYZ Live skip the non-final STATUS frame. `capture_xyz.py verify` reports `shadow_band_windows`. Its `Session.shadow_bands` contains the decoded values in index order.

#### Stream start

Two kinds of stream begin with INFO and then one non-final STATUS with flags `32`: the stream of a [preview](xyz-setup-protocol.md#previewstart-and-previewstop) of the setup page, which a connection claims with the line `PREVIEW <token>`, and the stream of a program that opened the data port while the autonomous detection runs (shell `acquisition start`) and so joined its capture. A program that starts its own capture gets no stream start, so its byte stream is the one of older firmware. Older capture tools and XYZ Live skip the frame.

| Body offset | Type | Field |
| --- | --- | --- |
| 0 | 4 × u8 | Flags `32`, layout `1`, owner of the capture (`1` classic program, `2` autonomous detection, `3` preview), `1` when the stream joined a running capture, `0` when it started it |
| 4 | 6 × u8 | Device: the base MAC address, as in the `deviceId` of the setup protocol |
| 10 | u32 | Boot ID, as `bootId` |
| 14 | u32 | Capture epoch: capture starts since boot. A new capture, also after STOP and START on the same boot, has a new epoch; a preview that comes or goes does not change it |
| 18 | u64 | First 10 kHz sample of the next window the stream can carry, also the index of the common header. `0` for a new capture |
| 26 | u64 | Sensor samples the capture acquired before the stream began |
| 34 | 14 bytes | Reserved, zero |

The body is 48 bytes. A joined stream counts its windows from the running capture: the first STATS index is not 0, and its event raw data begins with events that start after it joined. An event that was open when the stream joined may still send its EVENT end, without raw data.

`STOP` from a program that joined ends only its stream; the capture runs on. The stream ends with a STATUS that has the final flag and the **totals of the capture since its start**, taken at one moment: the index is the sample count (the offset-26 value plus what followed), the first and last block times are those of the capture, and the counters and FIFO wake-ups count from its start. So `capture_xyz.py verify` checks the sample rate over the whole capture and reports `joined` true, `acquired_before_samples` and `events_open_at_join`. Its `duration_s` is the span of the capture, not of the recording. Firmware `00e62e7` sent 0 as the first block time and the wake-ups here, which `verify` refused with "No FIFO reads" (board defect D1).

### 4.2 Control commands on the data port

In `raw` mode the PC can also send ASCII lines ending with LF to the data port:

| Text | Effect |
| --- | --- |
| `STOP` | Ends the running session after the last complete block, then the final STATUS frame follows |
| `START` | Begins a new session on the same connection in the profile of the shell mode (`raw` = full rate, `monitor` = monitoring) |
| `FULL` | Begins a new session in the full-rate profile |
| `MONITOR` | Begins a new session in the monitoring profile |
| `PREVIEW <token>` | Makes this connection the [preview](xyz-setup-protocol.md#previewstart-and-previewstop) that `preview.start` reserved, with the token of its reply. Send it at once after opening the port. Ignored without such a reservation, with another token and during a classic session |

A command that would begin a session is ignored while one runs. While the autonomous detection runs, `START`, `MONITOR` and `FULL` join its monitoring capture instead of starting one, with a [stream start](#stream-start) after INFO. After the port opens, the firmware waits 350 ms for one of these lines before it starts the shell mode's profile by itself. Programs that must also work with older firmware send `MONITOR` or `FULL` followed by `START`: newer firmware starts the named profile and ignores the `START`, older firmware ignores the unknown line and starts full rate, which the INFO version reveals.

The baseline settings can also be changed from the data port, at any time, with the same ranges and effects as on the shell ([design, section 8.4](firmware/baseline-v2-design.md#84-settings-from-the-viewer)). An invalid value changes nothing and answers with an ERROR frame, for example `error setting out of range: outOfRange monitor.learn_s`. A line can hold 32 characters:

| Text | Same as on the shell |
| --- | --- |
| `LEARN <seconds>` | `trigger learn`, starts learning anew |
| `MODE FIXED` / `MODE CONTINUOUS` | `trigger mode` |
| `HORIZON <seconds>` | `trigger horizon` |
| `K <x>` | `trigger k`, takes effect at the next window |
| `RESET` | `baseline reset` |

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

The values follow the sensor range: −1998.848 to +1998.787 mg at ±2 g, up to ±15990.784 mg at ±16 g. The line is sent 10 times per second and shows a **snapshot** of the latest sample, not the full waveform. Setup of the GSVmulti program is in [GSVmulti](firmware/gsvmulti.md).

### 4.4 Statistics and spectra at 10 kHz

While a capture runs, the firmware resamples the stream to exactly 10 kHz, computes statistics per 1 s window and averages amplitude spectra. These are stages 1 and 2 of the [smart sensor node concept](firmware/sensorknoten-konzept.md).

- **Resampler:** polyphase FIR, interpolation 3 and decimation 8, so 26,666.67 Hz × 3 / 8 = 10,000 Hz relative to the sensor clock. It has 405 taps, 0.002 dB passband ripple up to 4.5 kHz and 80 dB attenuation from 5.5 kHz. 0 to 4.5 kHz stays alias-free. Before the first sample, the filter repeats that sample, so it starts without a step.
- **Statistics:** use the same definitions as CAN Edge. RMS is the RMS of the AC part, kurtosis is the Pearson kurtosis `m4 / m2²` (3 for a normal distribution), and peak is `max(|x − mean|)`.
- **Spectrum:** Welch method with esp-dsp. Segments of 4096 samples (0.41 s) with a periodic Hann window advance by 2048 samples. Power is averaged over all segments that end inside the averaging period, then converted to peak amplitude: `sqrt(mean |X|²) / sum(hann)`, doubled except at DC and 5 kHz. A sine of amplitude a shows as a. The bin width is 10000 / 4096 = 2.44 Hz. Periods start at window boundaries, so a 1 s period averages 4 to 5 segments (3 in the first second). The DC bin holds gravity and leaks into bin 1.
- **Output:** in raw mode as STATS and SPECTRUM frames in the recording. In any mode via the shell commands `stats` and `spectrum`. If the PC does not collect a spectrum before the next one is ready, the newer one is dropped and counted.
- **Load and memory:** the spectrum costs about 58 ms per window, 6 % of core 1 (measured 2026-12-04). One axis is transformed per sensor block, so no single block waits longer than about 3 ms. The spectrum buffers live in PSRAM. Current figures are on [Resources and optimisation](firmware/ressourcen-und-optimierung.md).

**Check a recording against the reference model.** [`scripts/window_stats.py`](../scripts/window_stats.py) recomputes every window from the raw samples in an `.xyz` file and compares it with the STATS frames. It also recomputes every spectrum with numpy and compares it with the SPECTRUM frames. It needs numpy. Use the project `.venv`:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install numpy pyserial
.venv\Scripts\python scripts\capture_xyz.py record COM12 test.xyz --seconds 60
.venv\Scripts\python scripts\window_stats.py check test.xyz
```

If the filter design changes, run `window_stats.py taps`. It regenerates [`main/resampler_taps.hpp`](../main/resampler_taps.hpp) and formats it with clang-format.

### 4.5 Baseline, triggers and events

Stage 3 of the [concept](firmware/sensorknoten-konzept.md) watches nine channels: RMS, peak and kurtosis of each axis per 1 s window. [Event detection](firmware/ereigniserkennung.md) explains the band, the thresholds, the phases and the optional impact rhythm mode. For the data port this means:

- **EVENT frames** mark the start and end of an event. They come right after the STATS frame of the window that caused them.
- **Band groups** follow after every window, in both profiles, with the thresholds that judged that window ([layout](#baseline-status)).
- **RAW stream 1** carries the event raw data at 10 kHz, from `pre` seconds before the trigger to the end of the event. It fills the bandwidth that is left.
- **Order on the wire:** INFO, STATS and EVENT frames first, then the band group of the last window, optional shadow frequency-band values, then spectra, then the sensor RAW frames, then event raw data.
- **Check a recording** with `events.py check`. It replays the STATS frames through the reference model and compares every event and band ([how](firmware/ereigniserkennung.md#7-check-a-recording-against-the-reference-model)).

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
