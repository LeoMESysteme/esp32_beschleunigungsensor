# USB interfaces: ports, shell, logs and data formats

[Project overview](../README.md) · [Quickstart](quickstart.md) · [Setup](setup.md) · [Wi-Fi and TCP](wifi-tcp.md) · [Configuration](config.md) · [GSVmulti](firmware/gsvmulti.md) · [Live view](live-view.md) · [Troubleshooting](glossar-fehlersuche.md)

This is the reference for everything that talks to the node from a PC: the ports, every shell command and every byte on the data port. Section 4 is complete enough to write a decoder in any language, and it comes with example frames to test it.

**Status 2026-12-22:** describes the firmware (baseline v2, stage A with rule B). The frame layouts were checked against `main/frame_builder.cpp` and against recordings from the board.

**In short:**

- One USB-C cable gives two COM ports: the **data port** (`MI_00`) for measurements and the **shell port** (`MI_02`) for typed commands.
- Opening the data port in `raw` or `monitor` mode starts a recording. Never open it in a plain terminal.
- Settings changed on the shell are saved in flash and survive a restart. `store` shows them, `store forget` returns to the defaults at the next restart.
- Firmware logs go to the UART0 pads, not to USB.

| I want to … | Go to |
| --- | --- |
| Find out which COM port is which | [2. Recognise the ports](#2-recognise-the-ports) |
| Look up a command | [Shell commands](#shell-commands) |
| Understand a reply such as `busy …` | [Replies](#replies) |
| Decode a recording or the live stream | [4.1 Frame format](#41-raw-mode-frame-format-v1) and [4.6 Write a decoder](#46-write-a-decoder) |
| Control a recording from a program | [4.2 Control commands](#42-control-commands-on-the-data-port) |
| Read the firmware logs | [5. Firmware logs](#5-reading-the-firmware-logs) |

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

The same binary frames can go over [Wi-Fi and TCP](wifi-tcp.md) instead of the data port. The shell always stays on USB.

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

**Without Device Manager.** This command lists the ports and opens none of them:

```powershell
python -m serial.tools.list_ports -v
```

A node shows `VID:PID=303A:4002` with `LOCATION=…x.0` for the data port and `…x.2` for the shell.

**Several nodes on one PC.** Each node has its own pair of ports. `SER=` in the same list is the MAC address of the board. Its last six digits are those of the network name `iis3dwb-xxxxxx.local`, so you can tell the nodes apart. Start one recorder per node. A recording does **not** contain which node made it: put the six digits into the file name. *Read from a list with one node, not tried with two at once.*

**In a program.** The baud rate has no effect on USB, but the DTR line does: the firmware treats a port as open while DTR is set. `pyserial` sets DTR by itself. Some libraries do not, for example .NET, where `SerialPort.DtrEnable` is `false` by default. Without DTR the data port sends nothing and the shell does not answer.

## 3. Open the shell

The shell is a small command prompt on the XIAO. Reading commands such as `status` never disturb a recording, so you can use the shell while data flows.

```powershell
python -m serial.tools.miniterm COM10 115200 --eol CRLF --filter direct
```

**Expected result:** a greeting and the prompt.

```text
IIS3DWB vibration logger - XIAO ESP32S3, data on the other USB port
Type help for commands.
iis3dwb>
```

Press **Ctrl+]** to leave miniterm. For any other terminal program (PuTTY, Tera Term) use **115200 baud, 8 data bits, no parity, 1 stop bit, no flow control**, local echo **off**, line ending **CR+LF**. In PuTTY choose *Connection type: Serial*.

**Colours.** The shell sends plain text, so every terminal shows it cleanly. `color on` turns on ANSI colours for the current connection. Your terminal must then process ANSI codes: in miniterm add `--filter direct`, otherwise it shows codes such as `␛[1m` as text.

**Echo and editing.** The shell sends every typed character back. With local echo on you see each character twice.

- **Backspace** or **Delete** erases the last character, **Ctrl+U** the whole line.
- **Enter** (CR, LF or CR+LF) echoes one line end before the reply.
- A tab is echoed as one space, so backspace stays in step.
- Escape sequences such as arrow keys are dropped without echo.
- A line holds at most 224 characters. A longer one is rejected with `error command too long`. Programs send longer setup requests in a [frame](xyz-setup-protocol.md#long-requests-in-a-frame): the line `setup frame <length> <crc32>`, then the request without echo.
- In `wifi set <ssid> <password>` the password is echoed as `*`, once the SSID is complete. A quoted SSID is complete at its closing quote, a plain one at the first space.

**Scripts** read up to the prompt `iis3dwb> `, which ends every reply. The echoed command line comes first. `shell_exchange()` in [capture_xyz.py](../scripts/capture_xyz.py) shows how to drop it.

### Shell commands

Commands are lower case. The column **Saved** says whether the setting is saved in flash with the change and applies again after a restart ([saved settings](firmware/einsatzprofile.md#3-saved-settings-and-band)). A board that was used before may therefore not run the defaults: check with `store`.

#### Look at the node

| Command | Shows |
| --- | --- |
| `help` | All commands, except the diagnostic command `store stress` |
| `status` | Sensor ID and range, capture state, sample rate, samples of the session, ring buffer, error counters, output mode, free memory and core 1 load |
| `sample` | The latest X, Y and Z in mg |
| `stats` | The last complete 1 s window at 10 kHz: mean, RMS, peak and kurtosis per axis, and the processing time by part |
| `spectrum` | Spectrum interval, configuration number and the strongest frequency per axis. Ignores the two lowest bins, which hold gravity. In monitoring the interval in use is 0 and the set one follows: `0 s (1 s set, used at full rate)` |
| `events` or `trigger` | Phase, learning progress, event count and all trigger settings |
| `baseline` | Center, spread, normal range and thresholds of all nine channels, with the last value, and how long the last and the longest band computation took |
| `range`, `spi`, `mode`, `output`, `preset`, `store`, `wifi status` | The current value of the settings below |

`stats`, `spectrum` and `baseline` need a running or finished capture.

```text
iis3dwb> status
  Version  8f2d1a5, ESP-IDF v6.0.2
  Sensor   id 0x7B, +/-2 g
  State    recording
  Rate     26667 Hz nominal, 26787.00 Hz estimated
  Samples  1609216
  Buffer   1/2048 blocks, peak 4
  FIFO     peak 285/512 entries, longest block 3.98 ms
  Errors   fifo 0, spi 0, tag 0, dropped 0
  Output   mode raw, stream off, missed ticks 0
  Memory   166 KB free, largest block 124 KB, PSRAM 5074 KB free
  Core 1   22.8 % busy, SPI 3.0 % (72 us per block)
```

| Line of `status` | Healthy | Otherwise |
| --- | --- | --- |
| `Version` | The commit you flashed | `-dirty` at the end: built from changed files that are in no commit. Without this line the firmware is older than 2026-12-24 |
| `Sensor` | `id 0x7B` | Check the [wiring](hardware/verdrahtung.md) |
| `State` | `idle` without a capture, `recording` during one. `initialising`, `starting` and `finished` pass within moments | `finished` stays: a program holds the port but no longer reads. `unavailable` with an ID other than `0x7B`: check the [wiring](hardware/verdrahtung.md). `unavailable` with `0x7B`: a later setup step failed, or the FIFO could not be stopped after a recording. Restart the node, and shorten the wires if it returns |
| `Buffer` | A peak far below 2048 | At 2048 the capture ends: the receiver is too slow |
| `FIFO` | A peak below about 400 of 512. 319 was measured with a full learned set (2027-01-01), 357 and 364 with older firmware | Highest level of the sensor FIFO in this capture. At 512 the capture ends with a FIFO overrun. `longest block` is the longest time that core 1 needed for 64 samples |
| `Errors` | All 0 | The capture ended with this error, see [SPI and FIFO debugging](diagnostics/spi-fifo-debugging.md) |
| `Core 1` | Well below 100 % | `no figures, start a capture` before the first capture |

```text
iis3dwb> stats
  Window   from 40 s at 10000 Hz, 10000 samples, 0 dropped
  DSP      143.5 ms per window, 14.4 % of core 1
  Split    resampler 39.1 (dsp), statistics 10.5, spectrum 58.3, monitor 25.2 ms
  Axis        mean m/s2    rms m/s2   peak m/s2   kurtosis
  x         -0.00003     0.42261     1.40788      1.574
  y         -0.00032     0.24878     1.15028      1.697
  z         +9.80778     0.27787     4.63950     46.320
iis3dwb> spectrum
  Interval 1 s, config 1
  Period   from 40 s, 1 s, 5 segments, 0 dropped
  Axis   strongest Hz   amplitude m/s2
  x            119.6          0.58705
  y            239.3          0.32757
  z            119.6          0.29520
iis3dwb> baseline
  Channel       center     spread         lo         hi    trigger        end  drop trig   drop end       last
  x rms       0.42678    0.01707    0.40903    0.44221    0.49342    0.46782    0.35782    0.38342    0.42261
  x peak      0.70788    0.02249    0.68190    0.76685    0.83433    0.80059    0.61442    0.64816    1.40788
  x kurt      1.51901    0.00125    1.51376    1.52298    6.00000    4.80000       -inf       -inf    1.57380
  ...
  z peak      0.40962    0.01071    0.38874    0.43750    0.50000    0.45356       -inf       -inf    4.63950
iis3dwb> events
  Phase    event
  Baseline continuous, 40 windows learned of 30 s, set 30 of 3600 windows, q 0.990, holding, late 0
  Events   1 since boot, active 1, 0 frames dropped
  Trigger  k 3.0, floor rms 0.100 peak 0.500 kurtosis 6.0, drops on
  Raw      pre 2 s, post 2 s, max 30 s
  Rhythm   off, threshold 0.000, learned 0, period 0.00 ms +/- 0.00 ms
  Impacts  normal 0, extra 0, missing 0, strength notes 0, strength alarms 0
  Extra    closed, incidents 0, last sample 0
```

The layouts are those of the firmware. The numbers of `stats`, `spectrum`, `baseline` and `events` belong to the simulated session of the [example frames](#46-write-a-decoder), those of `status` and the time split are typical values. In `baseline`, `nan` and `inf` stand there until the first band is computed, and `-inf` marks a channel that cannot drop. `late` in `events` should stay 0.

#### Sensor, spectrum and SPI

| Command | Default | Effect | Applies from | Saved |
| --- | --- | --- | --- | --- |
| `range 2\|4\|8\|16` | 2 | Full scale of the sensor in g. INFO carries the range and the gain, so the tools follow it | Next capture | Yes |
| `spectrum <s>` | 1 | Averages spectra over 0 to 3600 s. `0` turns them off | Next 1 s window | Yes |
| `spi clock <MHz>` | 5 | SPI clock, 1 to 10 MHz. **Use at least 2 MHz**: at 1 MHz every recording ends with `fifo 1` ([calculation](config.md#lowest-spi-clock)). 10 MHz has no timing margin, see the [concept](firmware/sensorknoten-konzept.md#93-spi-clock-and-dma-burst-2026-12-04). Only while no capture runs | Next capture | Yes |
| `spi poll\|dma` | `dma` | Reads the FIFO by polling or by DMA with interrupt. Only while no capture runs | Next capture | Yes |
| `resampler plain\|dsp` | `dsp` | Resampler as plain loop or with ESP-DSP, for A/B measurements, see the [concept](firmware/sensorknoten-konzept.md#94-compiler-optimisation-and-esp-dsp-2026-12-04) | Next capture | Yes |

`spi` without an argument shows the next setting and, for the last capture, the actual clock, the burst mode and `register check 0 mismatches` when the clock change was clean.

#### Learning, triggers and events

[Event detection](firmware/ereigniserkennung.md) explains what these settings do. All `trigger` settings apply from the next 1 s window and are saved.

| Command | Default | Range | Effect |
| --- | --- | --- | --- |
| `trigger on\|off` | on | | Enables triggers. Learning continues while off |
| `trigger mode fixed\|continuous` | continuous | | `fixed` freezes the band after the learning time. **Starts learning anew** |
| `trigger learn <time>` | 1h | 30 s to 7 d | Learning time before the first trigger. **Starts learning anew**. At least 30 learned windows are always needed |
| `trigger horizon <time>` | 1h | 1 min to 24 h | Memory of the continuous band |
| `trigger k <x>` | 3 | 0.5 to 20 | Margin beyond the normal range, in spreads. The end threshold uses half of it |
| `trigger quantile <p>` | 99 | 90 to 99.9 | Upper quantile of the normal range in percent. The lower one is `100 − p` |
| `trigger floor rms <x>` | 0.1 | 0 or more | Lowest trigger level of the RMS channels, m/s² |
| `trigger floor peak <x>` | 0.5 | 0 or more | Lowest trigger level of the peak channels, m/s² |
| `trigger floor kurt <x>` | 6 | 0 or more | Lowest trigger level of the kurtosis channels |
| `trigger drop on\|off` | on | | A value far below the band also starts an event |
| `trigger pre <s>` | 2 | 0 to 10 | Raw data kept before the trigger |
| `trigger post <s>` | 2 | 1 to 60 | Quiet windows in a row that end an event |
| `trigger max <s>` | 30 | 1 to 600 | Longest event |
| `trigger impact <z>\|off` | 4 | 2 to 8 or off | Margin of [impact rule B](firmware/impact-rule-firmware.md). `off` leaves stage A alone. **Starts learning anew** |
| `trigger rhythm <x>` | 0 (off) | 0 to 100 | Second-difference threshold in m/s² of the experimental [impact rhythm mode](firmware/ereigniserkennung.md#8-optional-impact-rhythm-mode) |

A time takes the suffix `s`, `m`, `h` or `d`: `30s`, `10m`, `1h`. A plain number is seconds.

Two commands act once and save nothing:

| Command | Effect |
| --- | --- |
| `baseline reset` | Forgets the band at the next window and starts learning again. Erases the saved band in flash within about a second, also while no capture runs |
| `trigger accept` | Confirms the impact rhythm that was measured during known-good operation. Needs `trigger rhythm` and at least 10 training impacts. Check with `events` that the rhythm is armed |

#### Presets and stored settings

| Command | Effect |
| --- | --- |
| `preset` | Lists the presets, marks the one that matches the current settings and names the last one applied |
| `preset <name>` | Applies `machine`, `rail-carbody`, `rail-bogie` or `rail-axlebox`: range, trigger, learning and spectrum in one step. See [deployment profiles](firmware/einsatzprofile.md) |
| `store` | Shows whether settings and band are saved, the write and error counts, the use of NVS and whether the band in use was restored |
| `store forget` | Erases the saved settings and the saved band. The running settings stay until the restart. **Restart the node right after it**: any change before that saves all settings again, and an armed node saves its band again within 10 minutes |
| `store stress <n>` | Diagnostic: erases and writes 1 to 64 flash sectors of the storage partition and reports the longest erase. Run it during a capture, then check `status` for FIFO errors |

```text
iis3dwb> store
  Settings saved, 1 writes, loaded at boot
  Band     saved, 2 writes, last at 4212 s uptime
  In use   band restored after the restart
  NVS      37 of 2016 entries used, 0 errors
```

#### Autonomous detection and setup

| Command | Effect | Saved |
| --- | --- | --- |
| `acquisition` | Shows the owner and epoch of the capture, how many captures of the detection ended by an error with the last reason, and the preview | |
| `acquisition start\|stop` | Starts or stops the detection in the monitoring profile without a program on the data port. A program or [preview](xyz-setup-protocol.md#previewstart-and-previewstop) may join it. `start` also takes over a monitoring capture that a program is running; STOP of that program then ends only its stream, and an event open at that moment is cut off in its recording; `stop` then hands the capture to it, otherwise it answers once the capture has ended. After a capture error the detection [starts again by itself](firmware/einsatzprofile.md#3-saved-settings-and-band) | No |
| `acquisition autostart on\|off` | Whether the detection starts by itself at the next boot. Default off | Yes |
| `setup describe\|read\|status` | Abilities and limits, settings, or state of the node. Programs send `setup {...}` and get one line of JSON ([setup protocol](xyz-setup-protocol.md)) | Reading changes nothing. `setup` with `apply` saves all changes as one revision |

#### Bearing diagnosis on trial

The [diagnosis in the background](firmware/bearing-core.md#on-the-node-the-diagnosis-in-the-background) needs a running capture and speed pulses at pad D0. It changes no trigger. **Nothing here is saved:** after a restart it is off.

| Command | Default | Range | Effect |
| --- | --- | --- | --- |
| `bearing` | | | Settings, last speed and scores, vote, rejected cycles, cost. `Caution` names an order of this bearing that the rules can [hardly tell apart](firmware/bearing-core.md#caution-lines-of-a-bearing) |
| `bearing on\|off` | off | | Needs a geometry first. Takes 3 to 4 MB of PSRAM while on |
| `bearing geometry <balls> <ball mm> <pitch mm> <angle>` | none | 3 to 64 balls | The bearing. Starts the vote again |
| `bearing pulses <n> [rising\|falling]` | 1, rising | 1 to 256 | Pulses per revolution and the counted edge. Starts the vote again |
| `bearing axes <axes>` | `z` | `x`, `y`, `z` or several, as `xyz` | Axes to diagnose. Starts the vote again |
| `bearing interval <s>` | 60 | 0 to 86400 | From one window to the next. 0 measures back to back |
| `bearing speed <min> <max>` | 0 0 | rpm, 0 for no limit | Rejects cycles outside the range |
| `bearing band <low> <high>` | 2000 4000 | 500 to 4500 Hz, 100 apart | Envelope band. Starts the vote again |
| `bearing test <rpm>\|off` | off | 5 to 1500 whole pulses per second | Test pulses on pad D0. Only with nothing connected there. Starts the vote again |

#### Data port, transport and Wi-Fi

| Command | Default | Effect | Saved |
| --- | --- | --- | --- |
| `mode raw` | yes | Binary frames, a session starts in the full-rate profile | Yes |
| `mode monitor` | | Binary frames, a session starts in the monitoring profile | Yes |
| `mode gsvmulti` | | 10 Hz text for [GSVmulti](firmware/gsvmulti.md), USB only | Yes |
| `stream on\|off` | off | Starts or stops the GSVmulti text while the data port is open | No |
| `output usb\|tcp` | usb | Sends the frames to the USB data port or to [TCP port 5001](wifi-tcp.md) | Yes |
| `wifi set <ssid> <password>` | none | Saves the credentials and connects. [Quoting rules](wifi-tcp.md#join-a-network) | Yes, separately |
| `wifi forget` | | Erases the credentials and stops Wi-Fi | |
| `wifi` or `wifi status` | | Connection state, name, address, signal strength and TCP port | |

`mode` and `output` need a closed data connection: close the recorder or disconnect the TCP client first.

```text
iis3dwb> wifi status
wifi connected iis3dwb-1a2b3c.local (192.0.2.17), RSSI -65 dBm, TCP port 5001
  Since boot: 1 links lost (reason 200), 2 failed tries (reason 201), 1 beacon timeouts
  TCP: 3 clients, 0 send timeouts, longest wait 412 ms
```

The counters tell where a stream broke off ([how to read them](wifi-tcp.md#find-the-cause-of-an-interruption)). They start at 0 after a restart.

#### Terminal and flashing

| Command | Effect | Saved |
| --- | --- | --- |
| `color on\|off` | ANSI colours for this connection | No, off after every reconnect |
| `download` | Restarts into the ROM download mode after 0.3 s. Both COM ports disappear and the ROM flash port appears within a few seconds, without BOOT or RESET. Flash with `--after watchdog-reset`, because the ROM port cannot start the application with a plain hard reset | |

### Replies

Replies to commands that change something start with `ok`, `busy` or `error`.

| Reply | Meaning | What to do |
| --- | --- | --- |
| `busy close data port before switching` | `mode …` while a program has the data port open | Close it, then repeat |
| `busy close data connection and wait for capture to stop` | `output …` while a client is connected or a capture runs | Close the port or socket, then repeat |
| `busy capture active` | `mode …` while a recording or stream runs | `stream off`, or close the recorder |
| `busy stream active` | `stream on` twice | Nothing |
| `busy capture of classic, wait` | `acquisition start` while another owner holds the capture: `classic`, `preview` or `gsvmulti` | Wait, or end that program first |
| `busy too many requests, try again` | Four requests from the shell, the setup and the restore already wait for the data task | Repeat the command |
| `busy sensor.spi_burst, stop the capture first` | `spi ...` while a capture runs | Close the data port, then repeat |
| `error select gsvmulti first` | `stream …` outside GSVmulti mode | Run `mode gsvmulti` |
| `error data port closed` | `stream on` without an open data port | Open the data port in GSVmulti first |
| `error select USB for GSVmulti` | `mode gsvmulti` or `stream …` while the output is TCP | Run `output usb` |
| `error select raw or monitor for TCP` | `output tcp` in GSVmulti mode | Run `mode raw` or `mode monitor` |
| `error sensor unavailable or not ready` | `stream on`, but the sensor did not answer or its setup failed | Read the lines `Sensor` and `State` of [`status`](#look-at-the-node) |
| `error no sample yet`, `error no complete window yet, start a capture` | No capture since the start | Open the data port with a recorder |
| `error outOfRange …`, `error notAllowed …`, `error wrongType …` | The value is not allowed, nothing was changed. The text names the setting and its limits | Use a value inside the limits. All [error names](xyz-setup-protocol.md#errors-of-one-setting) |
| `error blocked range_g, sensorUnknown` | `range`, `spi` or `preset` needs a working sensor | Check the [wiring](hardware/verdrahtung.md) |
| `error use …` | An argument is missing or out of range. The text names the valid ones | Check the tables above |
| `error unknown preset, type preset for the list` | Misspelt preset name | Run `preset` |
| `error wifi set: ESP_ERR_INVALID_ARG` | Network name or password has an invalid length or character | See [Join a network](wifi-tcp.md#join-a-network) |
| `error unknown command, type help` | Misspelt or upper-case command | Run `help` |

These are the common ones. [Troubleshooting](glossar-fehlersuche.md#replies-of-the-shell) lists every reply with cause and fix.

## 4. The data port

The data port has three modes. Switch with the shell (section 3). `raw` and `monitor` send the same kinds of binary frames and differ only in the **profile** a session starts with. The PC can choose the profile for every session ([section 4.2](#42-control-commands-on-the-data-port)).

| Mode | Output | Rate | Use for |
| --- | --- | --- | --- |
| `raw` (default) | Binary frames, **full-rate profile** | Every sample, 26,667 Hz, plus statistics, spectra and events: 201 kB/s | Recordings, live view |
| `monitor` | Binary frames, **monitoring profile** | 1 s statistics, band and events: 1.0 kB/s. Raw data at 10 kHz only around an event | What the CAN Edge gateway receives, long unattended runs |
| `gsvmulti` | Text lines | 10 per second: 0.35 kB/s | Monitoring in GSVmulti |

Both profiles run the sensor at full rate and compute the same statistics, bands and triggers. The monitoring profile leaves out the sensor samples (RAW stream 0) and the spectra, which it computes only for the [optional band telemetry](#shadow-frequency-band-values). The final STATUS still counts every sensor sample of the session.

![Average data rate of the output modes against the number of events per hour](assets/interfaces/data-rate.svg)

*How events change the data rate. Lines computed from the frame sizes, points measured.*

> [!WARNING] Opening the port starts a recording
> In `raw` and `monitor` mode **opening the data port starts a recording by itself**. Never open it in a plain terminal: you get unreadable characters, and the capture runs until you close the port. Closing the port stops the recording.

### 4.1 Raw mode: frame format v1

The data port sends binary frames modelled on the GSV-32 protocol of ME-Meßsysteme. The format is the same in both profiles, over USB and over TCP. All numbers are **big-endian** (highest byte first). `f32` is an IEEE 754 float.

```mermaid
sequenceDiagram
    participant PC as PC program
    participant ESP as XIAO
    PC->>ESP: open data port (DTR on)
    Note over ESP: waits 350 ms for a command
    ESP->>PC: INFO (sensor, rates, gain)
    loop about 417 times per second, full rate only
        ESP->>PC: RAW stream 0 (64 samples at 26.7 kHz)
    end
    ESP->>PC: every 1 s: STATS, then the band group
    ESP->>PC: SPECTRUM per interval, full rate only
    ESP->>PC: when triggered: EVENT and RAW stream 1
    PC->>ESP: STOP + LF
    ESP->>PC: final STATUS (counters)
```

**Envelope.** Every frame starts and ends the same way:

| Offset | Size | Field | Meaning |
| ---: | ---: | --- | --- |
| 0 | 1 | Prefix | `0xAA` |
| 1 | 1 | Type | See the table of types below |
| 2 | 2 | Payload length | Bytes of the payload P (`u16`): common header plus body. At most 4096 |
| 4 | P | Payload | Common header, then the body of the type |
| 4 + P | 2 | CRC | [CRC-16/MODBUS](#crc-check) over type, length and payload (`u16`) |
| 6 + P | 1 | Suffix | `0x85` |

**Common header.** Every payload starts with these 24 bytes:

| Offset | Size | Field | Type | Meaning |
| ---: | ---: | --- | --- | --- |
| 4 | 4 | Configuration number | `u32` | Announced by the last INFO frame. It goes up by one when the active spectrum interval changes, which includes a change between the two profiles. All frames up to the next INFO carry the same number |
| 8 | 4 | Sequence | `u32` | 0 for the first frame of a session, then +1 per frame of any type. A gap means a lost frame |
| 12 | 8 | Sample index | `u64` | Position in the signal. **Two clocks:** RAW stream 0 and the final STATUS count sensor samples at 26.7 kHz, everything else counts 10 kHz samples |
| 20 | 8 | Timestamp | `u64` | Uptime of the node in µs, not clock time. What it marks depends on the [type](#frame-timestamps) |

**Types.** The body starts at offset 28. The size is that of the whole frame:

| Type | Name | Frame size | Sent | Sample index |
| --- | --- | --- | --- | --- |
| `0xE0` | [INFO](#info-frame) | 59 or 60 | First in every session, and after a configuration change | 0 |
| `0xE1` | [RAW](#raw-frame) | 35 + 6 per sample | Stream 0: 417 per second at full rate. Stream 1: around an event | First sample of the frame |
| `0xE2` | [STATS](#stats-frame) | 115 | Every 1 s | First 10 kHz sample of the window |
| `0xE3` | [SPECTRUM](#spectrum-frame) | 53 + 4 per bin | Nine frames per spectrum interval, full rate only | First 10 kHz sample of the averaging period |
| `0xE4` | [STATUS](#status-frame) | 72 + text, 79 or 91 | Band group of ten frames every 1 s, final STATUS at the end | Band: first 10 kHz sample of the window. Final: sensor samples of the session |
| `0xE5` | [ERROR](#error-frame) | 31 + text | When a session cannot start or a setting is refused | 0 |
| `0xE6` | [EVENT](#event-frame) | 71 | Start and end of an event | See the frame |

<a id="frame-timestamps"></a>

**What the timestamp marks:**

| Frame | Time |
| --- | --- |
| RAW stream 0 | The block was read from the sensor |
| STATS, band group | The window was complete |
| SPECTRUM | The last window of the averaging period was complete |
| EVENT | The node decided. For the start this is up to about 0.1 s (100 ms path) or 1 s after the sample index of the frame |
| INFO, RAW stream 1, final STATUS, ERROR | The frame was built |

The node has no clock. A receiver that needs the time of day maps the uptime to its own clock when a frame arrives. The uptime starts at 0 after every restart.

The type numbers are provisional: they have not been agreed with the owners of the GSV-32 protocol yet ([plan](superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#b-first-gateway-slice-from-a-recording)).

![One INFO frame with the offset, bytes, type and value of every field](assets/interfaces/frame-info.svg)

*An INFO frame of the simulated example session. The figure on the website starts with a STATS frame; choose any frame type there and point at its bytes.*

The offsets in the following tables count from the prefix `0xAA`. The examples are the [example frames](#46-write-a-decoder) of a simulated session, in which a machine vibrates at 120 Hz and something knocks on it after 40 s.

<a id="info-frame"></a>

#### INFO `0xE0`

| Offset | Size | Field | Type | Unit | Meaning | Example |
| ---: | ---: | --- | --- | --- | --- | --- |
| 28 | 1 | Protocol version | `u8` |  | 1 = full rate, 2 = monitoring | 1 |
| 29 | 1 | Sensor ID | `u8` |  | WHO_AM_I, 0x7B for the IIS3DWB | 0x7B |
| 30 | 1 | Range | `u8` | g | full scale, 2, 4, 8 or 16 | 2 |
| 31 | 1 | Frequency trim | `i8` |  | INTERNAL_FREQ_FINE, 0.15 % of the rate per step | 3 |
| 32 | 4 | Sensor rate | `u32` | Hz | nominal rate of RAW stream 0 | 26667 |
| 36 | 4 | Output rate | `u32` | Hz | rate of the resampled signal | 10000 |
| 40 | 4 | Window samples | `u32` | samples | length of a STATS window at the output rate | 10000 |
| 44 | 2 | FFT size | `u16` | samples | length of a spectrum segment | 4096 |
| 46 | 2 | FFT hop | `u16` | samples | advance between two segments | 2048 |
| 48 | 4 | Spectrum interval | `u32` | s | 0 = no spectra, always 0 in monitoring | 1 |
| 52 | 4 | Gain | `f32` | m/s² per count | factor from raw counts to acceleration | 0.0005982057 |

In the monitoring profile the protocol version is 2, the spectrum interval 0, and one byte follows at offset 56: the profile (`u8`, 1 = monitoring). Estimated sensor rate = 26,667 Hz × (1 + 0.0015 × trim).

The range is fixed for a session. A changed `range` therefore shows in the first INFO of the next session, with an unchanged configuration number.

<a id="raw-frame"></a>

#### RAW `0xE1`

| Offset | Size | Field | Type | Unit | Meaning | Example |
| ---: | ---: | --- | --- | --- | --- | --- |
| 28 | 1 | Stream | `u8` |  | 0 = sensor samples, 1 = 10 kHz samples of an event | 0 |
| 29 | 1 | Axes | `u8` |  | always 3 | 3 |
| 30 | 2 | Samples | `u16` |  | XYZ samples in this frame | 64 |
| 32 | 6 × n | X, Y, Z per sample | `i16` | counts | x, y, z of the first sample, then of the next | -650, -617, 16771, … |

- **Stream 0** carries every sensor sample at about 26,667 Hz, 64 per frame. The sample index of a frame is that of the previous one plus 64.
- **Stream 1** carries the 10 kHz signal around an event, 1 to 500 samples per frame. Stored samples from before the trigger come in frames of 500, live samples mostly in frames of 24. The timestamp is the time the frame was built, so compute the time of a sample from its index.
- The samples of an event cover `first raw sample` to `end of raw samples` of its [EVENT frame](#event-frame) without overlap. They may arrive before or after the end frame. A gap in the index means that samples were overwritten in the 26 s ring before the PC collected them.

**Convert raw counts to acceleration** with the gain in INFO. The table shows the same factor in mg:

```text
acceleration in m/s² = count × gain
acceleration in mg   = count × 0.061 × (range in g / 2)
```

| Range | mg per count | m/s² per count | Largest value, about |
| --- | --- | --- | --- |
| ±2 g (default) | 0.061 | 0.000598 | ±1999 mg |
| ±4 g | 0.122 | 0.001196 | ±3998 mg |
| ±8 g | 0.244 | 0.002393 | ±7995 mg |
| ±16 g | 0.488 | 0.004786 | ±15991 mg |

At ±2 g a sensor lying flat reads about +1000 mg (count about 16,400) on the vertical axis and near 0 on the others.

Type `0xE7` is the draft of the [cycle result](firmware/can-edge-protocol.md) for CAN Edge. The firmware sends it only while the [bearing diagnosis on trial](#bearing-diagnosis-on-trial) is on. `capture_xyz.py` records it and `scripts/cycle_reader.py` decodes it. **Older recorders stop at this type.**

**Sample spacing.** A RAW frame carries the read time of its block, not of each sample. Use the sample index and the measured rate to compute the time of a sample. `capture_xyz.py verify` prints the measured rate.

<a id="stats-frame"></a>

#### STATS `0xE2`

| Offset | Size | Field | Type | Unit | Meaning | Example |
| ---: | ---: | --- | --- | --- | --- | --- |
| 28 | 4 | Window samples | `u32` | samples | length of the window | 10000 |
| 32 | 4 | Processing time | `u32` | µs | CPU time spent on this window | 143548 |
| 36 | 4 | Dropped windows | `u32` |  | windows lost since the session began | 0 |

Then 18 `f32` values follow, six per axis:

| Offset X | Offset Y | Offset Z | Field | Unit | Meaning | Example, Z axis |
| ---: | ---: | ---: | --- | --- | --- | --- |
| 40 | 64 | 88 | mean | m/s² | average, contains gravity | 9.807784 |
| 44 | 68 | 92 | min | m/s² | smallest value | 6.141615 |
| 48 | 72 | 96 | max | m/s² | largest value | 14.44728 |
| 52 | 76 | 100 | RMS | m/s² | root mean square after removing the mean | 0.2778742 |
| 56 | 80 | 104 | peak | m/s² | largest distance from the mean | 4.639496 |
| 60 | 84 | 108 | kurtosis |  | 3 for a normal distribution, NaN without variance | 46.31986 |

[Section 4.4](#44-statistics-and-spectra-at-10-khz) defines the values.

<a id="spectrum-frame"></a>

#### SPECTRUM `0xE3`

| Offset | Size | Field | Type | Unit | Meaning | Example |
| ---: | ---: | --- | --- | --- | --- | --- |
| 28 | 1 | Axis | `u8` |  | 0 = X, 1 = Y, 2 = Z | 2 |
| 29 | 1 | Kind | `u8` |  | 0 = peak amplitude | 0 |
| 30 | 2 | First bin | `u16` |  | bin of the first value in this frame | 2000 |
| 32 | 2 | Bins | `u16` |  | values in this frame, at most 1000 | 49 |
| 34 | 2 | Total bins | `u16` |  | values of the whole spectrum | 2049 |
| 36 | 2 | Segments | `u16` |  | averaged FFT segments | 5 |
| 38 | 4 | Period samples | `u32` | samples | length of the averaging period | 10000 |
| 42 | 4 | Bin width | `f32` | Hz | frequency of bin n = n × bin width | 2.441406 |
| 46 | 4 | Dropped spectra | `u32` |  | spectra lost since the session began | 0 |
| 50 | 4 × n | Amplitudes | `f32` | m/s² | peak amplitude per bin | 0.00074009, 0.0010178, 0.0011887, … |

One spectrum takes nine frames: bins 0 to 999, 1000 to 1999 and 2000 to 2048 for each axis. Join the frames by sample index and axis. The averaging period in seconds is `period samples / 10000`.

<a id="status-frame"></a>

#### STATUS `0xE4`

STATUS has five layouts. **The flags byte at offset 28 selects the layout**, not the type or the length. Skip a STATUS whose flags you do not know.

| Flags | Layout | Sent |
| ---: | --- | --- |
| 1 | [Final STATUS](#final-status) | Once, as the last frame of a session |
| 4 | [Band header](#baseline-status) | Every 1 s |
| 8 | [Band channel](#baseline-status) | Nine times after each band header |
| 16 | [Shadow frequency-band values](#shadow-frequency-band-values), 80 bytes | Only while the optional band telemetry is on |
| 32 | [Stream start](#stream-start), 48 bytes | After INFO, in the stream of a preview or of a program that joined a running capture |
| 2 | Old baseline layout, body of 101 bytes | Only by firmware before baseline v2. `capture_xyz.py` and the live view still decode it |

<a id="final-status"></a>

**Final STATUS, flags 1:**

| Offset | Size | Field | Type | Unit | Meaning | Example |
| ---: | ---: | --- | --- | --- | --- | --- |
| 28 | 1 | Flags | `u8` |  | 1 = final STATUS | 1 |
| 29 | 8 | First block time | `u64` | µs | uptime when the first block was read | 12002389 |
| 37 | 8 | Last block time | `u64` | µs | uptime when the last block was read | 55854106 |
| 45 | 4 | FIFO overruns | `u32` |  | 0 in a sound recording | 0 |
| 49 | 4 | SPI errors | `u32` |  | 0 in a sound recording | 0 |
| 53 | 4 | Tag errors | `u32` |  | 0 in a sound recording | 0 |
| 57 | 4 | Dropped blocks | `u32` |  | 0 in a sound recording | 0 |
| 61 | 4 | Ring high-water mark | `u32` | blocks | of 2048, 0 in monitoring | 3 |
| 65 | 4 | FIFO wake-ups | `u32` |  | timed wake-ups that read at least one block | 18355 |
| 69 | 0 to 63 | Diagnostic | `text` |  | up to 63 ASCII characters, usually empty | empty |

The session is complete when this frame has arrived and the four error counters are 0. A FIFO, SPI, tag or ring error ends the capture; the diagnostic text then says more, for example `FIFO burst error=0x107`. Over TCP this frame is missing when the client closes the socket.

#### Baseline STATUS

After every 1 s window, in both profiles, the node sends one **band group** of ten frames: a header and one frame per channel in the order X RMS, X peak, X kurtosis, Y RMS, …, Z kurtosis. The group tells what the node has learned and how it judged this window.

- All ten frames carry the first 10 kHz sample of the window as their index. Match the group to its STATS frame by this index.
- The thresholds are those that judged **that** window. A viewer draws them over the window and never recomputes them.
- A started group is finished before the next STATS frame. If the PC falls behind, whole groups are skipped, never single frames. A window whose STATS frame was lost sends no group either.

**Band header, flags 4:**

| Offset | Size | Field | Type | Unit | Meaning | Example |
| ---: | ---: | --- | --- | --- | --- | --- |
| 28 | 1 | Flags | `u8` |  | 4 = band header | 4 |
| 29 | 1 | Phase | `u8` |  | 0 off, 1 learning, 2 armed, 3 event | 3 |
| 30 | 1 | State | `u8` |  | bit field, see the table of state bits | 73 |
| 31 | 1 | Layout | `u8` |  | 1 | 1 |
| 32 | 4 | Learned windows | `u32` | windows | since the last reset | 40 |
| 36 | 4 | Learning time | `u32` | windows | needed before the first trigger | 30 |
| 40 | 4 | Horizon | `u32` | windows | memory of the band | 3600 |
| 44 | 4 | Set size | `u32` | windows | smallest learned set of the band in use | 30 |
| 48 | 4 | k | `f32` |  | margin beyond the normal range, in spreads | 3 |
| 52 | 4 | Quantile | `f32` |  | upper quantile q of the normal range | 0.99 |
| 56 | 4 | RMS floor | `f32` | m/s² | lowest trigger level | 0.1 |
| 60 | 4 | Peak floor | `f32` | m/s² | lowest trigger level | 0.5 |
| 64 | 4 | Kurtosis floor | `f32` |  | lowest trigger level | 6 |
| 68 | 4 | Adoptions | `u32` |  | always 0, reserved for stage B | 0 |
| 72 | 4 | Reference age | `u32` | s | always 0, reserved for stage C | 0 |

In fixed mode the horizon field holds the learning time, at most 24 h.

| State bit | Value | Meaning |
| ---: | ---: | --- |
| 0 | 1 | Thresholds held, because an event is active |
| 1 | 2 | Fixed mode |
| 2 | 4 | Reserved for the health reference (stage C), always 0 |
| 3 | 8 | Drops on |
| 4 | 16 | Impact rhythm mode on |
| 5 | 32 | The band was restored after a restart |
| 6 | 64 | Hybrid learned set, always 1 in the present firmware ([explained](research/hybrid-lernset.md)) |
| 7 | 128 | [Impact rule B](firmware/impact-rule-firmware.md) on |

**Band channel, flags 8:**

| Offset | Size | Field | Type | Unit | Meaning | Example |
| ---: | ---: | --- | --- | --- | --- | --- |
| 28 | 1 | Flags | `u8` |  | 8 = band channel | 8 |
| 29 | 1 | Channel | `u8` |  | axis × 3 + feature, 0 = X RMS to 8 = Z kurtosis | 7 |
| 30 | 1 | Verdict | `u8` |  | bit field, see the table of verdict bits | 5 |
| 31 | 1 | Health | `u8` |  | 255 = no reference | 255 |
| 32 | 4 | Trigger | `f32` | unit of the channel | a value above it starts an event | 0.5 |
| 36 | 4 | End | `f32` | unit of the channel | an event ends at or below it | 0.4535609 |
| 40 | 4 | Drop end | `f32` | unit of the channel | a drop event ends at or above it | -inf |
| 44 | 4 | Drop trigger | `f32` | unit of the channel | a value below it starts a drop event | -inf |
| 48 | 4 | Center | `f32` | unit of the channel | median of the learned values | 0.4096247 |
| 52 | 4 | Spread | `f32` | unit of the channel | 1.4826 × MAD of the learned values | 0.01070782 |
| 56 | 4 | lo | `f32` | unit of the channel | quantile 1 − q | 0.3887394 |
| 60 | 4 | hi | `f32` | unit of the channel | quantile q | 0.4374992 |
| 64 | 4 | Reference center | `f32` | unit of the channel | always NaN, reserved for stage C | NaN |
| 68 | 4 | Health ratio | `f32` |  | always NaN, reserved for stage C | NaN |
| 72 | 4 | Pending windows | `u32` |  | always 0, reserved for stage B | 0 |
| 76 | 4 | Body trigger | `f32` | unit of the channel | rule B: a window above it counts as a run | 0 |
| 80 | 4 | Body end | `f32` | unit of the channel | rule B: a sustained rise ends at or below it | 0 |
| 84 | 2 | Cluster size | `u16` | windows | rule B: impact windows in the learned set, 0 = no cluster | 0 |
| 86 | 1 | Run | `u8` | windows | rule B: in a row above the body trigger, at most 255 | 0 |
| 87 | 1 | Longest run | `u8` | windows | rule B: longest learned run, at most 255 | 0 |

The unit of the channel is m/s² for RMS and peak; kurtosis has none.

The last five fields belong to [impact rule B](firmware/impact-rule-firmware.md) (state bit 7). With the rule off, as in the example, they are 0. The end line at offset 36 stays the ordinary one.

| Verdict bit | Value | Meaning for this window |
| ---: | ---: | --- |
| 0 | 1 | Above the trigger |
| 1 | 2 | Below the drop trigger |
| 2 | 4 | Outside the end lines |
| 3 | 8 | Learned into the set |
| 4 | 16 | Reserved (stage B), always 0 |
| 5 | 32 | Value not finite, ignored |

**Special values.** Before the first band, center, spread, `lo` and `hi` are NaN, trigger and end are +∞, and both drop lines are −∞. Later, −∞ in the drop lines means that the channel cannot drop. Where values are finite, this order holds: drop trigger ≤ drop end ≤ `lo` ≤ center ≤ `hi` ≤ end ≤ trigger. The [baseline v2 design, section 8](firmware/baseline-v2-design.md#8-data-for-the-live-view) gives the reasoning.

<a id="error-frame"></a>

#### ERROR `0xE5`

| Offset | Size | Field | Type | Unit | Meaning | Example |
| ---: | ---: | --- | --- | --- | --- | --- |
| 28 | n | Message | `text` |  | ASCII, at most 64 bytes | sensor unavailable |

| Message | Cause |
| --- | --- |
| `sensor unavailable` | The sensor did not answer or its setup failed. There is no session |
| `node starting` | A start command came before the saved settings were restored after a restart |
| `sensor not ready` | A start command came while the sensor was still being set up or the last capture was still ending |
| `error setting out of range: …`, for example `outOfRange monitor.learn_s` | A [setting command](#42-control-commands-on-the-data-port) with an invalid value. The session goes on. The frame is left out while another one is still being sent |

An ERROR can be the first frame on a connection, without an INFO before it.

<a id="event-frame"></a>

#### EVENT `0xE6`

| Offset | Size | Field | Type | Unit | Meaning | Example |
| ---: | ---: | --- | --- | --- | --- | --- |
| 28 | 1 | Kind | `u8` |  | 1 = start, 2 = end | 1 |
| 29 | 1 | Flags | `u8` |  | bit field, see the table of event flags | 1 |
| 30 | 1 | Axis | `u8` |  | 0 = X, 1 = Y, 2 = Z | 2 |
| 31 | 1 | Feature | `u8` |  | 0 = RMS, 1 = peak, 2 = kurtosis | 1 |
| 32 | 4 | Event ID | `u32` |  | counts from 1 since boot | 1 |
| 36 | 4 | Value | `f32` | unit of the channel | start: triggering value, end: extreme value | 4.639778 |
| 40 | 4 | Median | `f32` | unit of the channel | center of the band | 0.4096247 |
| 44 | 4 | MAD | `f32` | unit of the channel | spread of the band / 1.4826 | 0.007222325 |
| 48 | 4 | Threshold | `f32` | unit of the channel | start: trigger, end: end line | 0.5 |
| 52 | 8 | First raw sample | `u64` | samples | 10 kHz index where the event raw data starts | 383000 |
| 60 | 8 | End of raw samples | `u64` | samples | one past the last one, 0 in the start frame | 0 |

| Field | In the start frame | In the end frame |
| --- | --- | --- |
| Sample index (header) | First 10 kHz sample of the triggering window or 100 ms chunk | First 10 kHz sample after the event |
| Value | The value that triggered | The largest value of that channel, the smallest for a drop |
| Threshold | Trigger, or drop trigger for a drop | End line, or drop end for a drop |
| End of raw samples | 0 | One past the last raw sample |

| Flag bit | Value | Meaning |
| ---: | ---: | --- |
| 0 | 1 | Found by the 100 ms path, not by the 1 s window |
| 1 | 2 | Ended because it reached the maximum length |
| 2 | 4 | Ended because the session stopped |
| 3 | 8 | Impact rhythm: extra impact |
| 4 | 16 | Impact rhythm: missing impact |
| 5 | 32 | Impact rhythm: impact of unusual strength |
| 6 | 64 | Drop: the value fell below the band |
| 7 | 128 | Sustained rise of [impact rule B](firmware/impact-rule-firmware.md). Threshold is the body trigger in the start frame and the body end in the end frame |

Bits 1 and 2 appear in the end frame only. Events of the impact rhythm mode (bits 3 to 5) carry the impact strength as value, feature 1 and zeros for median, MAD and threshold. Median and MAD belong to the band: center and spread / 1.4826.

<a id="crc-check"></a>

#### CRC

CRC-16/MODBUS: start value `0xFFFF`, reflected polynomial `0xA001`, no final inversion. The text `123456789` gives `0x4B37`. The CRC covers everything from the type byte (offset 1) to the last byte of the payload, without the prefix.

```text
crc = 0xFFFF
for each byte b from offset 1 to 3 + P:
    crc = crc xor b
    repeat 8 times:
        if crc is odd: crc = (crc >> 1) xor 0xA001
        else:          crc = crc >> 1
```

> [!WARNING] Byte order of the CRC
> The frame sends the **high byte first**, like all its numbers. Modbus RTU sends the low byte first, so a ready-made Modbus function may give you the two bytes swapped.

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

In `raw` and `monitor` mode the PC can send ASCII lines to the USB data port. A line ends with LF; a CR before it is ignored. Over TCP the node discards everything it receives.

| Command | Effect | Answer |
| --- | --- | --- |
| `STOP` | Ends the running session after the last complete block | Frames still queued, then the final STATUS |
| `FULL` | Begins a session in the full-rate profile | INFO version 1 |
| `MONITOR` | Begins a session in the monitoring profile | INFO version 2 |
| `START` | Begins a session in the profile of the shell mode (`raw` = full rate, `monitor` = monitoring) | INFO |
| `PREVIEW <token>` | Makes this connection the [preview](xyz-setup-protocol.md#previewstart-and-previewstop) that `preview.start` reserved, with the token of its reply. Send it at once after opening the port. Ignored without such a reservation, with another token and during a classic session |

- After the port opens, the node waits **350 ms** for one of these lines. Then it starts the profile of the shell mode by itself.
- A line that would begin a session is ignored while one runs. After a final STATUS you can begin the next session on the same connection. Its sequence starts at 0 again.
- A session that cannot begin gives an [ERROR frame](#error-frame).
- Unknown lines are ignored without an answer.
- Programs that must also work with older firmware send `FULL` followed by `START`. Newer firmware starts full rate and ignores the `START`; older firmware ignores the unknown first line. The version in INFO reveals which profile runs.
- While the autonomous detection runs, `START`, `MONITOR` and `FULL` join its monitoring capture instead of starting one, with a [stream start](#stream-start) after INFO.

The band settings can be changed at any time, with the same ranges as on the shell ([design, section 8.4](firmware/baseline-v2-design.md#84-settings-from-the-viewer)). There is no confirmation. An invalid value changes nothing and answers with an ERROR frame, for example `error setting out of range: outOfRange monitor.learn_s`. The next band header shows the values in use. A line can hold 32 characters.

| Command | Same as on the shell | Works in the present firmware |
| --- | --- | --- |
| `K <x>` | `trigger k` | Yes |
| `RESET` | `baseline reset` | Yes |
| `LEARN <seconds>` | `trigger learn`, starts learning anew | Yes |
| `MODE FIXED`, `MODE CONTINUOUS` | `trigger mode` | Yes |
| `HORIZON <seconds>` | `trigger horizon` | Yes |

> [!NOTE] Older firmware loses long lines
> Firmware before `0203e07` keeps only 8 characters of a line, a CR included, and drops a longer one without an answer. There `LEARN 3600`, `MODE FIXED`, `MODE CONTINUOUS` and every valid `HORIZON` have no effect. Use the shell port with such firmware, for example `trigger learn 1h`.

### 4.3 GSVmulti mode: the text format

In `gsvmulti` mode each line has a fixed length of 35 characters, including the line end:

```text
%+00000.061;-00000.122;+00999.424
```

| Position | Part | Meaning |
| ---: | --- | --- |
| 0 | `%` | Start marker |
| 1 to 10 | `+00000.061` | X in **mg**: sign, five digits, point, three digits |
| 11 | `;` | Separator |
| 12 to 21 | `-00000.122` | Y in mg |
| 22 | `;` | Separator |
| 23 to 32 | `+00999.424` | Z in mg |
| 33, 34 | CR, LF | Line end |

The values follow the sensor range: −1998.848 to +1998.787 mg at ±2 g, −15990.784 to +15990.296 mg at ±16 g. The node sends the line 10 times per second. It is a **snapshot** of the latest sample, not the full waveform. A tick without a fresh sample sends no line and counts as `missed ticks` in `status`. The setup of the program is in [GSVmulti](firmware/gsvmulti.md).

### 4.4 Statistics and spectra at 10 kHz

While a capture runs, the firmware resamples the stream to 10 kHz, computes statistics per 1 s window and averages amplitude spectra. [Data path and processing](firmware/datenpfad-und-verarbeitung.md) explains the steps with figures. For a reader of the frames these definitions matter:

- **Resampler:** interpolation 3 and decimation 8, so 26,666.67 Hz × 3 / 8 = 10,000 Hz relative to the sensor clock. If the sensor runs 0.5 % fast, so does the 10 kHz signal. 0 to 4.5 kHz is free of aliases: 0.002 dB passband ripple, 80 dB attenuation from 5.5 kHz, with 405 taps. Before the first sample the filter repeats that sample, so it starts without a step.
- **Statistics:** RMS is the RMS of the AC part, peak is `max(|x − mean|)`, kurtosis is the Pearson kurtosis `m4 / m2²` (3 for a normal distribution). CAN Edge uses the same definitions.
- **Spectrum:** Welch method. Segments of 4096 samples (0.41 s) with a periodic Hann window advance by 2048 samples. The power is averaged over all segments that end inside the averaging period, then converted to peak amplitude: `sqrt(mean |X|²) / sum(hann)`, doubled except at DC and 5 kHz. A sine of amplitude a shows as a. The bin width is 10,000 / 4096 = 2.44 Hz. A 1 s period averages 4 to 5 segments, 3 in the first second. The DC bin holds gravity and leaks into bin 1.
- **Slow receivers:** if the PC does not collect a spectrum before the next one is ready, the newer one is dropped and counted in the next SPECTRUM frame.

**Check a recording against the reference model.** [`scripts/window_stats.py`](../scripts/window_stats.py) recomputes every window and every spectrum from the raw samples and compares them with the frames. It needs numpy. Create the project environment `.venv` once as described under [Setup](setup.md#check-that-it-works), then:

```powershell
.venv\Scripts\python scripts\capture_xyz.py record COM12 test.xyz --seconds 60
.venv\Scripts\python scripts\window_stats.py check test.xyz
```

If the filter design changes, run `window_stats.py taps`. It regenerates [`main/resampler_taps.hpp`](../main/resampler_taps.hpp) and formats it with clang-format.

### 4.5 Baseline, triggers and events

[Event detection](firmware/ereigniserkennung.md) explains the band, the thresholds, the phases and the optional impact rhythm mode. On the data port this means:

- **Order on the wire.** When several frames wait, the node sends in this order: INFO, the stream start, the rest of a started band group, STATS, EVENT, the next band group, the optional shadow frequency-band values, the cycle result, SPECTRUM, RAW stream 0, RAW stream 1. The final STATUS comes last.
- **EVENT frames** follow the STATS frame of the window that caused them. An event found by the 100 ms path arrives before that STATS frame.
- **RAW stream 1** uses the bandwidth that is left. It reaches from `pre` seconds before the trigger to the end of the event, or less when the previous event or the start of the session is closer.
- **Check a recording** with `events.py check`. It replays the STATS frames through the reference model and compares every event and band ([how](firmware/ereigniserkennung.md#7-check-a-recording-against-the-reference-model)).

### 4.6 Write a decoder

1. **Open the port** with DTR set, or connect to [TCP port 5001](wifi-tcp.md#select-tcp). Send `FULL` or `MONITOR` within 350 ms if you want to choose the profile (USB only).
2. **Find a frame.** Read until `0xAA`, then type and length. Reject a length below 24 or above 4096. Read the rest and check suffix and CRC. If one is wrong, go on searching one byte after this prefix. The value `0xAA` also occurs inside frames, so the CRC decides.
3. **Expect INFO first.** Take range, gain and rates from it. Only an ERROR may come earlier. Reset your state at every INFO with sequence 0: it begins a new session.
4. **Check the sequence.** It goes up by one per frame. After a gap, frames are missing; the sample index tells how much of the signal is lost.
5. **Dispatch by type**, and for STATUS by the flags byte. Skip types and flags you do not know, using the length. This keeps a decoder working when frames are added.
6. **Keep the two sample clocks apart** (table of the common header). Expect NaN and infinity in band frames and NaN in the kurtosis. JSON has no notation for them.
7. **End** at the final STATUS. Over TCP the stream simply stops, possibly inside a frame.
8. **Never stop reading the USB port.** Read it in a thread of its own that does nothing else, and pass the bytes on through a queue. The next paragraph shows why.

<a id="pauses-of-the-reader"></a>

**When the program pauses, the PC can lose bytes.** Windows queues about 12 to 16 KB for the port, less than 0.1 s at full rate. Once the queue is full, the node waits and loses nothing. Yet 64 or 128 bytes, one or two USB packets, often went missing on the PC at that point, and Windows reported no overrun. A test build that counted bytes on the node showed this on 2026-12-31:

| Pauses of the program | Runs | Bytes lost by the node | Runs with bytes lost on the PC |
| --- | ---: | ---: | ---: |
| Full rate, 4 pauses of 3 s each | 13 | 0 | 8, with 64 or 128 bytes |
| Full rate, 40 pauses of 50 ms | 1 | 0 | 1, with 384 bytes in 3 places |
| Monitoring, 1 pause of 55 s | 2 | 0 | 2, with 64 and 128 bytes |
| Full rate, no pause, 46 s | 1 | 0 | 0 |

The node counted the bytes that its USB controller reported as sent, which it does only after the PC has acknowledged the packets. The loss therefore lies between the USB controller of the PC and the program ([script, test build and data](../tools/research/usb_pauses/pause.py)). Which part of Windows causes it was not examined, and only one PC was tested. A larger read buffer (`SetupComm` with 4 KB, 32 KB or 1 MB) changed nothing.

**`capture_xyz.py record` reads often enough.** It reads, stores and checks in one thread. At full rate on the same PC it left the port unread for at most 8 ms in 5 min, and for at most 15 ms in 5 min with 32 busy processes on 16 processor threads. Both recordings were complete ([script](../tools/research/usb_pauses/read_gaps.py), [data](../tools/research/usb_pauses/read_gaps.jsonl), 2027-01-01). So it has no reader thread. A slow disk was not tested. Nor was a stopped console window: selecting text in some Windows consoles holds the program at its next progress line, once a minute, and the port would then stay unread. Do not click into the window during a long recording.

**Test it with known frames.** [example-frames.json](assets/interfaces/example-frames.json) holds one frame of every kind: 12 frames with their bytes in hexadecimal and, for each field, offset, size, type, unit and value. The bytes come from a simulated session of 44 s that `capture_xyz.py verify`, `window_stats.py check` and `events.py check` accept. They are not a measurement.

The first frame, INFO, 59 bytes:

```text
  0  AA E0 00 34 00 00 00 01 00 00 00 00 00 00 00 00
 16  00 00 00 00 00 00 00 00 00 B7 1B 00 01 7B 02 03
 32  00 00 68 2B 00 00 27 10 00 00 27 10 10 00 08 00
 48  00 00 00 01 3A 1C D0 E7 07 C3 85
```

The start of the event, 71 bytes. Offset 28 begins the body: kind 1 (start), flags 1 (100 ms path), axis 2 (Z), feature 1 (peak):

```text
  0  AA E6 00 40 00 00 00 01 00 00 44 E2 00 00 00 00
 16  00 06 26 38 00 00 00 00 03 1C D0 C9 01 01 02 01
 32  00 00 00 01 40 94 79 0F 3E D1 BA 54 3B EC A9 40
 48  3F 00 00 00 00 00 00 00 00 05 D8 18 00 00 00 00
 64  00 00 00 00 AF 29 85
```

Decode a frame with the reference parser, from the root of the repository:

```powershell
.venv\Scripts\python -c "from scripts import capture_xyz as c; s = c.Session(); s.feed(bytes.fromhex('aae00034000000010000000000000000000000000000000000b71b00017b02030000682b000027100000271010000800000000013a1cd0e707c385')); print(s.info)"
```

**Expected result:**

```text
{'version': 1, 'sensor_id': 123, 'full_scale_g': 2, 'frequency_trim': 3, 'sensor_rate_hz': 26667, 'output_rate_hz': 10000, 'window_samples': 10000, 'fft_size': 4096, 'fft_hop': 2048, 'spectrum_interval_s': 1, 'm_s2_per_count': 0.0005982056609354913, 'config': 1, 'from_sample': 0}
```

**Reference code.** [`scripts/capture_xyz.py`](../scripts/capture_xyz.py) is a complete parser in Python. In the firmware, [`main/frames.hpp`](../main/frames.hpp) defines the envelope and the CRC, [`main/frame_builder.cpp`](../main/frame_builder.cpp) the payload of every type and [`main/raw_stream.cpp`](../main/raw_stream.cpp) the order. An `.xyz` file is the byte stream as it arrived, without any extra header.

**Versioning.** The protocol version is in INFO: 1 for full rate, 2 for monitoring. New content came as new STATUS flags and new types so far, without a new version. The band header carries its own layout number, 1.

After a change of a frame, run `scripts/generate_interface_diagrams.py`. It rebuilds the example frames and the figures of this page and stops if one of the three tools rejects the session.

### 4.7 Turn a recording into a table

You have an `.xyz` file and want the values in Excel, MATLAB or Python. The parser of the repository keeps the samples, so a short script is enough. It needs a **full-rate** recording: a monitoring recording has no sensor samples, only event clips.

1. Save this as `to_table.py` in the root of the repository. It needs no extra package:

   ```python
   import csv
   import struct
   import sys

   from scripts import capture_xyz

   session = capture_xyz.Session(keep_samples=True)
   with open(sys.argv[1], "rb") as recording:
       while chunk := recording.read(1 << 20):
           session.feed(chunk)
   rate = session.report()["measured_hz"]  # checks the file, too
   gain = session.info["m_s2_per_count"]

   with open(sys.argv[2], "w", newline="") as table:
       out = csv.writer(table)
       out.writerow(["time_s", "x_m_s2", "y_m_s2", "z_m_s2"])
       for i, xyz in enumerate(struct.iter_unpack(">3h", session.raw)):
           values = [f"{count * gain:.5f}" for count in xyz]
           out.writerow([f"{i / rate:.6f}", *values])
   ```

2. Run it with the recording and the name of the new table:

   ```powershell
   python to_table.py smoke.xyz smoke.csv
   ```

   **Expected result:** no message, and a file with one row per sample. With the board lying flat it begins like this:

   ```text
   time_s,x_m_s2,y_m_s2,z_m_s2
   0.000000,0.69392,-0.59701,10.11985
   0.000037,0.88953,-0.46181,10.00918
   ```

- **Excel** holds 1,048,576 rows, which is about 39 s. An Excel with a decimal comma needs the import *Data → From Text/CSV* with an English locale.
- **Size and time:** a recording of one minute gave 1.6 million rows and 58 MB, in 18 s.
- **TCP recording:** write `session.report(tcp=True)`, because the final STATUS is missing.
- **Event clips** at 10 kHz are in `session.event_raw`, as pairs of the first 10 kHz sample and the raw bytes.

**With numpy** you need no table. Run the script with the [project environment](setup.md#check-that-it-works) and replace the part from `with open(sys.argv[2]` on by:

```python
import numpy as np

counts = np.frombuffer(session.raw, dtype=">i2").reshape(-1, 3)
xyz = counts * gain  # m/s², columns X, Y, Z
time = np.arange(len(xyz)) / rate  # s
print("largest value, m/s2:", np.abs(xyz).max(axis=0))
clipped = np.abs(counts.astype("i4")) >= 32760
print("samples at the limit:", clipped.sum(axis=0))
```

The last line counts clipped samples. In our recording of hard taps at ±2 g the sensor stopped at ±32,764 counts, not at 32,767.

**Memory for one hour:** about 0.8 GB for the recording and 2.3 GB more for `xyz`. Reading it takes about 4.5 minutes (all scaled from a recording of 5 minutes). `counts.astype("f4") * gain` halves the 2.3 GB.

*Tested on 2026-12-22 with recordings of 1 and 5 minutes. The means agree with the STATS frames of the device. [`test_doc_snippets.py`](../tests/test_doc_snippets.py) runs both scripts from this page.*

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

## Related pages

- [Wi-Fi and TCP](wifi-tcp.md): the same frames over the network
- [Deployment profiles](firmware/einsatzprofile.md): presets and what is saved in flash
- [Event detection](firmware/ereigniserkennung.md): how the node decides
- [Data path and processing](firmware/datenpfad-und-verarbeitung.md): from the sensor to the frames
