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
    D == "binary XYZ1<br/>or GSVmulti text" ==> P1["Recorder, live view,<br/>GSVmulti"]
    L == "typed commands<br/>and replies" ==> P2["Terminal<br/>(miniterm, PuTTY)"]
    U -. "log messages<br/>115200 baud" .-> P3["USB-UART adapter<br/>(optional)"]
```

| Port | Carries | Used by | Needs |
| --- | --- | --- | --- |
| **Data port** (CDC 0) | Measurements | `capture_xyz.py`, live view, GSVmulti | Nothing else |
| **Shell port** (CDC 1) | Text commands and answers | You, in a terminal | A terminal program |
| **UART0 pads** | Firmware log messages | You, for debugging | USB-UART adapter |
| **Flash port** (ROM) | Firmware upload | `idf.py flash` | Only visible before the firmware runs or after BOOT + RESET |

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
| `status` | Sensor ID, capture state, rate, sample count, buffer fill, error counters, output mode and free memory (`Memory N KB free, largest block M KB`) | `Sensor id 0x7B` is healthy |
| `sample` | Shows the latest X, Y and Z in mg | Reports `error no sample yet` before the first block |
| `stats` | Last complete 1 s window at 10 kHz: mean, RMS, peak and kurtosis per axis in m/s², plus the DSP time per window | Needs a running capture. See [window statistics](#44-window-statistics-at-10-khz) |
| `mode` | Shows the data port protocol: `raw` or `gsvmulti` | Default after every reset is `raw` |
| `mode raw` | Full-rate binary capture (XYZ1) | Close the data port first |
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
| `error sensor unavailable or not ready` | The sensor did not answer at start-up | Check [wiring](hardware/verdrahtung.md) |

## 4. The data port

The data port has two modes. Switch with the shell (section 3).

| Mode | Output | Rate | Use for |
| --- | --- | --- | --- |
| `raw` (default) | Binary frames, format **XYZ1** | Every sample, 26,667 Hz | Recordings, live view |
| `gsvmulti` | Text lines | 10 per second | Monitoring in GSVmulti |

> [!WARNING]
> In `raw` mode **opening the data port starts a recording by itself**. Never open it in a plain terminal. You get a stream of unreadable characters and the capture runs until you close the port. Closing the port stops the recording.

### 4.1 Raw mode: the XYZ1 format

A session is a sequence of frames. All numbers are **little endian** (lowest byte first).

```mermaid
sequenceDiagram
    participant PC as PC program
    participant ESP as XIAO
    PC->>ESP: open data port
    ESP->>PC: START frame (range, rate, trim)
    loop about 417 times per second
        ESP->>PC: DATA frame (64 samples)
    end
    PC->>ESP: STOP + LF (or close the port)
    ESP->>PC: END frame (counters, final sample count)
```

Every frame has the same envelope:

| Offset | Size | Field | Meaning |
| --- | --- | --- | --- |
| 0 | 4 | Magic | The ASCII text `XYZ1` marks the frame start |
| 4 | 1 | Type | 1 START, 2 DATA, 3 END, 4 ERROR, 5 STATS |
| 5 | 2 | Payload length | Bytes of the payload (`u16`) |
| 7 | 8 | Sample index | Index of the first sample in this frame (`u64`) |
| 15 | n | Payload | Depends on the type, see below |
| 15 + n | 4 | CRC | CRC-32/ISO-HDLC over everything before it (`u32`) |

Payloads:

| Type | Payload length | Content in wire order |
| --- | --- | --- |
| **1 START** | 6 | Range in g (`u8`, here 2), nominal rate in Hz (`u32`, 26667), `INTERNAL_FREQ_FINE` trim (`i8`) |
| **2 DATA** | 384 | 64 samples of 3 axes. Each sample is `X`, `Y`, `Z` as `i16` raw counts, so 6 bytes per sample |
| **3 END** | 40 + text | First and last block read time (µs, `u64` each), then six `u32` counters: FIFO overruns, SPI errors, tag errors, dropped blocks, RAM ring high-water mark, INT1 interrupts. Up to 63 ASCII characters of diagnostic text may follow. The header sample index is the final sample count. |
| **4 ERROR** | text | ASCII message such as `sensor unavailable` |
| **5 STATS** | 88 | One finished 1 s window at 10 kHz, about once per second between DATA frames. Output rate in Hz and samples per window (`u32`, 10000 each), DSP time for the window in µs and dropped windows so far (`u32` each), then per axis X, Y, Z six `f32` in m/s²: mean, min, max, RMS, peak, kurtosis. The header sample index is the first 10 kHz sample of the window. |

**Convert raw counts to acceleration.** At ±2 g every count is **0.061 mg**:

```text
acceleration in mg = raw count × 0.061
```

A sensor lying flat should read about +1000 mg on the vertical axis and near 0 on the others. A raw count of 16384 equals 999.424 mg.

**Sample spacing.** The frames carry no per-sample timestamp. Use the sample index and the measured rate (about 26,667 Hz) to compute the time of a sample. The `capture_xyz.py verify` report prints the measured rate.

**Reading the format in code.** [`scripts/capture_xyz.py`](../scripts/capture_xyz.py) is a complete reference parser in Python and the [firmware encoder](../main/usb_data.cpp) is the source of truth.

### 4.2 Control commands on the data port

In `raw` mode the PC can also send ASCII lines ending with LF to the data port:

| Text | Effect |
| --- | --- |
| `STOP` | Ends the running session after the last complete block, then the END frame follows |
| `START` | Begins a new session on the same connection |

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

### 4.4 Window statistics at 10 kHz

While a capture runs, the firmware resamples the stream to exactly 10 kHz and computes statistics per 1 s window. This is stage 1 of the [smart sensor node concept](firmware/sensorknoten-konzept.md).

- **Resampler:** polyphase FIR, interpolation 3 and decimation 8, so 26,666.67 Hz × 3 / 8 = 10,000 Hz relative to the sensor clock. It has 405 taps, 0.002 dB passband ripple up to 4.5 kHz and 80 dB attenuation from 5.5 kHz. 0 to 4.5 kHz stays alias-free. Before the first sample, the filter repeats that sample, so it starts without a step.
- **Statistics:** use the same definitions as CAN Edge. RMS is the RMS of the AC part, kurtosis is the Pearson kurtosis `m4 / m2²` (3 for a normal distribution), and peak is `max(|x − mean|)`.
- **Output:** in raw mode as STATS frames in the recording. In any mode via the shell command `stats`.
- **Load:** on core 1 at 240 MHz, about 113 ms per window, which is 11 % of the core.

**Check a recording against the reference model.** [`scripts/window_stats.py`](../scripts/window_stats.py) recomputes every window from the raw samples in an `.xyz` file and compares it with the STATS frames. It needs numpy. Use the project `.venv`:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install numpy pyserial
.venv\Scripts\python scripts\capture_xyz.py record COM11 test.xyz --seconds 60
.venv\Scripts\python scripts\window_stats.py check test.xyz
```

If the filter design changes, run `window_stats.py taps`. It regenerates [`main/resampler_taps.hpp`](../main/resampler_taps.hpp) and formats it with clang-format.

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
