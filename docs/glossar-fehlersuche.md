# Troubleshooting and glossary

[Project overview](../README.md) · [Setup](setup.md) · [Quickstart](quickstart.md) · [USB interfaces](usb-schnittstellen.md) · [Configuration](config.md) · [Live view](live-view.md)

Find what you see on the screen, read the cause and try the fix. All messages that the firmware and the recorder `capture_xyz.py` can report are on this page in their exact wording, so a search for a few words of the message leads to its row. The [glossary](#glossary) explains the terms of the whole documentation.

**Status, 2026-12-22:** complete against the firmware of that day. A test of the website compares the messages with the source code.

| You have … | Go to |
| --- | --- |
| No idea where the fault sits | [Start with `status`](#start-with-status) |
| A problem with building or flashing | [Build and flash](#build-and-flash) |
| A missing port or strange characters | [Ports and terminals](#ports-and-terminals) |
| A wrong sensor ID or strange values | [Sensor and wiring](#sensor-and-wiring) |
| An error message of the recorder | [Recording and verification](#recording-and-verification) |
| No events, or too many | [Events and learning](#events-and-learning) |
| A Wi-Fi or TCP problem | [Wi-Fi and TCP](#wi-fi-and-tcp) |
| A reply that starts with `busy` or `error` | [Replies of the shell](#replies-of-the-shell) |
| A line of the firmware log | [Messages of the firmware log](#messages-of-the-firmware-log) |
| A problem in the browser view | [Live view](live-view.md#if-it-does-not-work) |

## Troubleshooting

### Start with `status`

Open the [shell](usb-schnittstellen.md#3-open-the-shell) and type `status`. Three lines tell most of the story: `Sensor`, `State` and `Errors`.

![Seven places where a recording can break, from left to right: wires and supply, sensor FIFO, SPI transfer, check on core 1, capture ring, USB or Wi-Fi, PC program. Below each place stand the sign you see, its meaning and the first thing to do.](assets/fault-places.svg)

*Buffer times computed from the firmware constants. The first five signs come from `status`, the last two from the program on the PC.*

| Counter | Healthy | What it counts |
| --- | --- | --- |
| `fifo` | 0 | The queue in the sensor ran full before the XIAO read it |
| `spi` | 0 | A transfer failed, or the sensor delivered nothing for 100 ms |
| `tag` | 0 | A sample arrived with a wrong tag, parity or position |
| `dropped` | 0 | The capture ring was full because the PC or the Wi-Fi took no data |

The firmware never skips samples silently. Any of the four counters **ends the recording**. They belong to the last recording and go back to 0 when the next one starts.

| Symptom | Likely cause | What to do |
| --- | --- | --- |
| <a id="sensor-ready"></a>`id 0x7B`, `State idle`, errors 0 | Everything is fine. The node measures only while a program has the data port open, or after `acquisition start` | Start the recorder or the live view, or type `acquisition start` |
| <a id="state-finished"></a>`State finished` does not go away | The recording has ended and its last frames wait for a program that no longer reads | Close the program on the data port. If that does not help, press **RESET** |
| `State recording`, but `Samples` stands still | The status is older than you think, or the sensor stopped less than 100 ms ago | Type `status` again. A stopped sensor ends the recording with `spi 1` |

### Build and flash

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `idf.py` is not recognized | ESP-IDF is not activated in this window | [Open an ESP-IDF shell](setup.md#open-an-esp-idf-shell) |
| `running scripts is disabled on this system` | PowerShell execution policy | Run `Set-ExecutionPolicy -Scope Process Bypass` in this window, or use the full command with `-ExecutionPolicy Bypass` |
| `check: ESP-IDF v6.0.2 not found` | Another version, or installed outside the known folders | Install **v6.0.2** with the Espressif Installation Manager |
| `check: Active ESP-IDF is … expected v6.0.2` | The window has another ESP-IDF version activated | Open a new window |
| `check: clang-format not found` | The tool `esp-clang` was not selected in the installer | Run the command that the message shows |
| `check: Formatting differs from .clang-format` | A C++ file is not formatted | `clang-format -i <file>` in an ESP-IDF shell |
| The first build cannot fetch components | The build downloads `esp_tinyusb`, `esp-dsp` and `mdns` once and needs the internet for it | Check network and proxy, then build again |
| Build stops at a compiler warning | Warnings are errors here (`-Werror`) | Fix the warning. Do not disable the flag |
| Linker reports missing memory (`.ext_ram.bss`) or PSRAM symbols | An old local `sdkconfig` has no PSRAM | [Delete `sdkconfig`](config.md#the-local-sdkconfig-trap) and build again |
| Flash port is missing | The running firmware occupies USB | Type `download` on the shell. Without a shell: hold **BOOT**, tap **RESET**, release **BOOT**. See [reflashing](quickstart.md#3b-reflashing-after-the-first-flash) |
| The board stays in the ROM after flashing, no COM ports of the firmware appear | The ROM port cannot start the application with a plain hard reset | Press **RESET**, or use the watchdog reset from [reflashing](quickstart.md#3b-reflashing-after-the-first-flash) |
| Old behaviour after an update | An old local `sdkconfig` overrides the new defaults | [Delete `sdkconfig`](config.md#the-local-sdkconfig-trap) and build again |
| You do not know which firmware runs on the board | The recording does not name it | `status` on the shell shows the commit in the line `Version`. Firmware before 2026-12-24 has no such line: flash the state you want to use |
| `git push` is rejected with `check: Build failed` | The pushed commit does not build | Read the log that the message names, or run `scripts\check.ps1` |
| `git push` is rejected with `check: Page, script or website tests failed` | A test of a page, a Python script or the website fails | Read the lines above `FAILED`. Repeat only this part with `scripts\check_tests.ps1` |
| The check ends with `some tests did NOT RUN` | Node.js, the browser or `.venv` is missing | The lines `NOT RUN` name the tool. See [tests before every push](setup.md#tests-before-every-push) |
| `Waiting for another check that uses …` | Another push of this clone is being checked | Wait. After 15 min the script gives up with a message |
| `ModuleNotFoundError: No module named 'tests.test_capture_xyz'` | The Python of ESP-IDF contains another package named `tests` | Use the project environment. See [checking the setup](setup.md#check-that-it-works) |

### Ports and terminals

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| No COM port at all | Charge-only USB cable or defective port | Try another cable and port |
| `could not open port`, `PermissionError` or access denied | Another program holds the port | Close terminals, serial monitors, the live view and PuTTY |
| Only one COM port appears | The board is in flash mode, or runs old firmware | Press **RESET**. If it stays, flash again and [reset the configuration](config.md#the-local-sdkconfig-trap) |
| COM numbers changed | Another USB socket or hub | Look them up again: [recognise the ports](usb-schnittstellen.md#2-recognise-the-ports) |
| Terminal shows unreadable characters | You opened the **data** port, which also started a recording | Close it and open the **shell** port (`MI_02`) |
| Shell shows codes such as `␛[1m` or `←[36m` | Colours are on and the terminal does not process them | `color off`, or start miniterm with `--filter direct` |
| Shell is silent | Wrong port, or the port was already open when the board started | Close and reopen the terminal. The greeting appears after every opening |
| Typed text is invisible | Firmware older than 2026-12-13, which had no echo | Flash the current firmware, or switch on local echo |
| Every typed character appears twice | The shell and the terminal both echo | Switch off local echo (`--echo` in miniterm) |
| Data port is open, but nothing arrives | The output is set to Wi-Fi | `output` shows it. Close the data port and type `output usb` |
| A setting that a program sends on the data port, such as `MODE FIXED` or `LEARN 3600`, has no effect and gives no answer | Firmware before `0203e07` drops lines of more than 8 characters ([details](usb-schnittstellen.md#42-control-commands-on-the-data-port)) | Set it on the shell: `trigger mode fixed`, `trigger learn 1h` |
| Range, mode or triggers differ from the defaults | Settings are saved in flash and survive a reflash | `store` shows them. `preset machine` sets range, triggers and spectrum back, `store forget` and a restart everything except Wi-Fi |

### Sensor and wiring

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| <a id="sensor-id-is-not-0x7b"></a>Sensor ID is not `0x7B` (often `0x00` or `0xFF`), `State unavailable` | Wire, supply, pin order or a turned ribbon cable | Unplug USB. Check all signals with the [pin table](hardware/verdrahtung.md#4-wire-spi-pin-assignments) and follow each wire in the [wiring figure](hardware/anschlussbilder.md). Then measure 3.3 V at VDD and VDDIO. The ID is read once at start, so press **RESET** after every change |
| <a id="sensor-unavailable"></a>`sensor unavailable`, `State unavailable` although the ID is `0x7B` | The ID was read at 1 MHz, but the setup at 5 MHz failed, or the FIFO could not be switched off after a recording | Press **RESET**. If it returns, shorten the jumpers and check the supply. INT1 must be low or open at power-up |
| `State initialising` or `starting` does not go away | Both normally pass within a moment: sensor setup after a restart, and the start of a recording | Press **RESET** and read the [firmware log](usb-schnittstellen.md#5-reading-the-firmware-logs) |
| The ID is right, but recordings end with `spi 1` or `tag 1` | Long or loose wires | Shorten them. To test, use a slower clock such as `spi clock 3`; `spi` shows the clock and the register check of the last recording. Do not go below 2 MHz: at 1 MHz a block takes 3.6 ms to read, but a new one arrives every 2.4 ms, so the recording ends with `fifo 1` (computed) |
| No axis shows about ±1000 mg on a still board | Wrong range in the evaluation, or the board is tilted | One axis must carry gravity. Compare `sample` on the shell with your program. Tools that ignore the gain in the INFO frame are wrong by 2, 4 or 8 above ±2 g |
| Values are off by a few tens of mg | Zero-g offset of the sensor, ±60 mg typical | Normal. See [sensor accuracy](firmware/erste-inbetriebnahme.md#5-sensor-accuracy) |
| Peaks are cut off flat | The signal exceeds the range | Choose a larger one, for example `range 8`, and record again |

### Recording and verification

The recorder prints one line and leaves the file as `<name>.partial`. A message that starts with `Device:` comes from the node itself.

**The node stopped the recording**

| Message | Likely cause | Fix |
| --- | --- | --- |
| <a id="fifo-overrun"></a>`FIFO overrun: 1` | The XIAO read the sensor more than about 19 ms too late | Record again. If it returns, report it with the reply of `status` and what ran at the time |
| <a id="spi-errors"></a>`SPI errors: 1 (…)` | Reading the sensor failed. The text in brackets names the case, see the next table | Check supply and wires, shorten the jumpers, test with `spi clock 3` |
| <a id="fifo-tag-errors"></a>`FIFO tag errors: 1 (tag=… slot=… expected=… entry=…)` | A sample arrived with a wrong tag | Flash the current firmware: before 2026-12-09 the INT1 output caused this ([why INT1 is off](firmware/datenpfad-und-verarbeitung.md#24-why-int1-is-off)). Then check the SPI wires |
| <a id="dropped-blocks"></a>`dropped blocks: 1` | The PC or the Wi-Fi took no data for more than about 4.9 s (0.3 s in firmware before 2026-12-24) | USB: no hub, close heavy programs. Wi-Fi: closer to the access point, or `mode monitor` |
| `No FIFO reads: the device reported no FIFO wake-ups` | The recording ended before the first block | Check `status`, record again |
| `Device: sensor unavailable` | The sensor did not answer at start | [Sensor ID](#sensor-and-wiring) |
| `Device: sensor not ready` | A recording was requested while the sensor was still being set up or the last recording was still ending | Wait a second and start again |
| `Device: node starting` | A recording was requested right after a restart, before the saved settings were restored | Wait a second and start again |
| `Device: error setting out of range: …` | A program sent a setting on the data port that is not allowed. The text names the setting, for example `outOfRange monitor.learn_s` | Set it on the shell, which shows the ranges |

The text behind `SPI errors`:

| Message | Meaning |
| --- | --- |
| `FIFO stalled at … : id=7B xl=A0 c4=04 bdr=0A fifo=06` | No new block for 100 ms. Five registers follow. With `id` not `7B` the connection is lost. With `xl=00` the sensor has lost its settings, usually by a gap in the supply. Healthy values: `xl` is `A0` at ±2 g, `A8` at ±4 g, `AC` at ±8 g, `A4` at ±16 g, `c4=04`, `bdr=0A`, `fifo=06` |
| `FIFO status error=0x… entries=…` | The fill level could not be read or was impossible (above 512) |
| `FIFO burst error=0x…` | The transfer of a block failed or did not end within about 10 ms |
| `SPI range/clock check error=0x… mismatches=…` | Before the start the firmware reads six known registers 256 times. Some reads were wrong: the clock is too fast for the wires. A sensor that had only lost its registers is configured again and does not show this |

**The connection or the program**

| Message | Likely cause | Fix |
| --- | --- | --- |
| `Output already exists: …` | The recorder never overwrites | Use a new file name |
| `could not open port 'COM12'` | Wrong number, or another program holds the port | [Recognise the ports](usb-schnittstellen.md#2-recognise-the-ports), close the other program |
| `No module named 'serial'` | `pyserial` is missing in this Python | `python -m pip install pyserial==3.5` |
| `Capture incomplete: timed out waiting for the ESP32` | No byte for 5 s: shell port instead of data port, `mode gsvmulti`, `output tcp`, or the board was unplugged | On the shell: `mode raw`, `output usb`, `status` |
| `Capture incomplete: missing or truncated final STATUS` | The recording was cut off, or the file comes from TCP | Record again. For a TCP file use `verify --tcp` |
| `Capture incomplete: no INFO frame` | The file is empty or not a recording | Record again |
| `Capture too short to measure the sample rate`, `Capture too short: needs two STATS windows to measure the rate` | Fewer than two blocks, or two windows in monitoring | Record at least 10 s |
| `Capture duration …s is under …s` | The recording is shorter than requested | Look for a reason in `status`, record again |
| `Joined recording holds …s, under …s` | The program joined a capture that was already running, and the file itself is shorter than requested | Record again with the full time |
| `Sample rate … Hz differs from … Hz by over 1%` | Time gaps in the recording, or a sensor outside its trim | Record 60 s and compare. If it stays, note both rates and report them |
| `Requested … profile but device started …` | Old firmware without this profile, or TCP with another `mode` | Flash, or set `mode raw` or `mode monitor` before |
| `Unknown capture profile: …` | Misspelt profile | `--profile full` or `--profile monitoring` |

**The data are damaged**

| Message | Likely cause | Fix |
| --- | --- | --- |
| `CRC error`, `Missing frame suffix 0x85`, `Lost frame sync: byte 0x…`, `Invalid frame header: type 0x…, length …` | Bytes were lost or changed on the way, or the port sends text (shell port, `mode gsvmulti`) | Check port and mode, then cable and hub. A program of your own must [never stop reading](usb-schnittstellen.md#pauses-of-the-reader) |
| `Sequence …, expected …`, `Sample index …, expected …` | A frame is missing. The PC lost data | Close other programs, use a port directly at the PC |
| `STATUS sample count …, file contains …`, `STATUS block times differ from the RAW frame times`, `Unexpected bytes after the final STATUS` | The end of the file does not fit its content | Record again. Do not join or cut files |
| `Missing INFO before the first data frame`, `Configuration … without INFO`, `Repeated INFO without a configuration change` | The start or a change of settings is missing | Record again |

**Recorder and firmware do not fit**

These messages mean that the file breaks a rule of the [frame format](usb-schnittstellen.md#41-raw-mode-frame-format-v1). Use the `capture_xyz.py` of the same revision as the firmware. If they fit, it is a firmware fault: keep the file and report it.

| Message | Concerns |
| --- | --- |
| `Unsupported INFO version or profile (v…, …)`, `Monitoring INFO must have a zero spectrum interval`, `Capture profile changed from … to …` | Start frame and profile |
| `Unexpected sensor range or nominal sample rate`, `INFO gain does not match the sensor range`, `The sensor range changed during the session` | Range and gain |
| `RAW length does not match its sample count`, `Unexpected RAW layout …`, `Unexpected RAW stream 0 in monitoring profile` | Raw data |
| `Invalid SPECTRUM chunk axis … bins …`, `SPECTRUM length does not match its bin count`, `Unexpected SPECTRUM in monitoring profile` | Spectra |
| `Baseline STATUS length …`, `Invalid baseline STATUS phase …`, `Baseline STATUS index …`, `Band header length …`, `Invalid band header layout …`, `Band header index … is not a new window start`, `Band header index … does not follow its STATS frame`, `Band channel length …`, `Band channel … at … without its header`, `Band channel … is not ordered: …` | Learned band |
| `Stream start length …, expected 48`, `Shadow band length …, expected …` | Optional STATUS frames: the start of a joined stream, or the frequency-band values |
| `Invalid EVENT frame …`, `Invalid monitoring EVENT start for ID …`, `Invalid monitoring EVENT end for ID …`, `Missing monitoring EVENT end for ID …`, `Event raw index … overlaps …`, `Event raw missing at 10 kHz index …`, `Event raw at 10 kHz index … is outside event range`, `Invalid monitoring STATUS sample count …` | Events and their raw data. A gap in the raw data can also mean that the PC read too slowly |

### Events and learning

Learning and detection run **only while a recording runs**. Type `events` on the shell to see the phase and the progress. The whole way from mounting to an armed node: [First day on a machine](firmware/einsatzprofile.md#first-day-on-a-machine).

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| An event was reported and you do not know what it means | The event names a channel, not a cause | [Read an event](firmware/ereigniserkennung.md#read-an-event) |
| Learned windows do not grow | No program has the data port open | Keep the recorder or the live view connected |
| Phase stays `learning` | The learning time is not over. Default 1 h, up to 7 days | `events` shows learned windows and learning time. For a bench test: `trigger learn 2m` |
| Phase is `off` | Triggers are switched off | `trigger on` |
| Learning starts again after a restart | Learning time, mode, horizon, quantile or range changed, so the saved band does not fit | Normal. Let it learn again |
| Armed, but a knock gives no event | The knock stays below the trigger or the floor | Compare `last` with `trigger` in the reply of `baseline`. A smaller `trigger k` makes it more sensitive |
| Events all the time | The band was learned in another state of the machine | `baseline reset` while the machine runs normally. Keep the node running until `events` shows `armed`, otherwise it [learns again from the start](firmware/einsatzprofile.md#3-saved-settings-and-band) after a restart |
| Events on a machine that knocks regularly | Rule B is off: a rail preset, or settings from older firmware. Stage A alone reports such knocks ([known limit](firmware/baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength)) | `trigger impact 4`. The node then learns again ([rule B](firmware/impact-rule-firmware.md)) |
| An event at every stop of the machine | Drop triggers are on | `trigger drop off` |
| `training rejected` in the line `Rhythm` | The impacts were not regular enough | [Impact rhythm mode](firmware/ereigniserkennung.md#8-optional-impact-rhythm-mode) |
| `late` or `frames dropped` in `events` is not 0 | A band was computed too late, or the PC did not collect the events | Note the value and what ran at the time, and report it |

### Wi-Fi and TCP

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `wifi disabled` | No credentials are saved | `wifi set <ssid> <password>` |
| `wifi connecting` does not end | Wrong password, 5 GHz network, WPA2 not offered, or too far away | The node needs 2.4 GHz with WPA2 or WPA3 Personal. The firmware log shows a reason: 201 no access point found, 202 or 15 usually a wrong password, 210 or 211 the access point does not offer WPA2 or WPA3 |
| `Cannot resolve …` | The PC does not resolve `.local` names | Use the IP address from `wifi status` |
| `Cannot connect to …. Check wifi status and output tcp in the shell` | The output is USB, or the PC is in another network | `output tcp`, then `wifi status` |
| `Expected tcp://host:port, got …` | Misspelt address | For example `tcp://192.0.2.10:5001` with the address of your node |
| `--shell applies only to tcp://host:port` | `--shell` with a COM port | Leave it out |
| `Shell refused output tcp: …` | A program has the USB data port open, or GSVmulti mode is on | Close it. `mode raw` |
| `Shell prompt timed out after …` | The port behind `--shell` is not the shell port | Use the port with `MI_02` |
| `Shell did not return to output usb: …` | The recording did not stop within 5 s | Type `output usb` yourself |
| The second client is disconnected at once | The node serves one client | Close the first one |
| The recording ends after a while, `"closed_by": "device"` | The Wi-Fi paused for more than 4 s, or the ring ran full | [Stability at full rate](wifi-tcp.md#stability-at-full-rate). Monitoring needs far less |

### Replies of the shell

A reply starts with `ok`, `busy` or `error`.

| Reply | Meaning | What to do |
| --- | --- | --- |
| `error unknown command, type help` | Misspelt command | `help` lists all commands |
| `error command too long` | More than 224 characters | Shorten it |
| `busy capture active` | A recording runs | Close the program on the data port, or `stream off` |
| `busy close data port before switching` | A program has the data port open | Close it and repeat `mode …` |
| `busy close data connection and wait for capture to stop` | As above, for `output …` | Close it, wait a second and repeat |
| `busy restoring the saved settings, try again` | The node still loads its settings after the start | Repeat after a second |
| `busy too many requests, try again` | Four requests from the shell, the setup page and the restore already wait | Repeat the command |
| `busy capture of classic, wait` | `acquisition start` while a `classic`, `preview` or `gsvmulti` capture runs | Wait, or end that program |
| `busy sensor.spi_burst, stop the capture first` | `spi …` works only in `State idle` | Close the data port. With `State unavailable` press **RESET** |
| `busy stream active` | GSVmulti output already runs | Nothing |
| `error select gsvmulti first` | `stream …` in another mode | `mode gsvmulti` |
| `error data port closed` | `stream on` without a program on the data port | Open the port in GSVmulti first |
| `error sensor unavailable or not ready` | `stream on` without a ready sensor | `status` |
| `error conflict data.output, select raw or monitor for TCP`, `error conflict data.mode, select USB for GSVmulti` | GSVmulti text runs over USB only | `output usb` for GSVmulti, `mode raw` or `mode monitor` for TCP |
| `error no sample yet` | Nothing was recorded since the start | Start a recording, then repeat `sample` |
| `error no complete window yet, start a capture` | `stats` before the first full second | Wait one second |
| `error use range 2\|4\|8\|16 (g)` | Other value | One of the four |
| `error use spectrum 0..3600` | Other value | Whole seconds, 0 switches spectra off |
| `error use resampler plain\|dsp` | Other value | One of the two |
| `error use setup describe, read or status` | Other word after `setup` | One of the three. Programs send `setup {…}` ([protocol](xyz-setup-protocol.md)) |
| `error name the bearing first: …`, `error use bearing …`, `error the test needs a whole number of 5 to 1500 pulses per second` | A `bearing` command without geometry, or a value outside its range. The reply shows the form | [Bearing commands](usb-schnittstellen.md#bearing-diagnosis-on-trial) |
| `error the diagnosis is still switching off, try again` | `bearing off` or a change waits for the running computation, up to 15 s | Repeat it |
| `error off: not enough free memory, choose fewer axes` | `bearing on` found too little free PSRAM for its buffers | `bearing axes x` with one or two axes, then `bearing on` |
| `error off: test refused, something drives the speed pin` | `bearing test` makes its own pulses, but a sensor is connected to the speed input | Disconnect it, or `bearing test off` |
| `error off: pulse capture failed` | The pulse counter could not start | Restart the node. The cause is in the log on UART0 |
| `error not enough internal memory for the task` | `bearing on` found too little free internal memory | `status` shows it. Restart the node |
| `error use spi clock 1..10 (MHz) or spi poll\|dma` | Other value | For example `spi clock 5` |
| `error unknown preset, type preset for the list` | Misspelt name | `preset` |
| `error outOfRange …`, `error notAllowed …`, `error wrongType …` | The value is not allowed, nothing was changed. The text names the setting and its limits | A value inside the limits |
| `error use trigger on\|off, drop on\|off, k 0.5..20, floor rms\|peak\|kurt <v>, …` | An argument is missing or out of range. The reply shows all ranges | [Shell commands](usb-schnittstellen.md#shell-commands) |
| `error enable trigger rhythm first`, `error rhythm already armed. Reset the baseline before relearning`, `error at least 10 training impacts are needed` | `trigger accept` too early or twice | [Impact rhythm mode](firmware/ereigniserkennung.md#8-optional-impact-rhythm-mode) |
| `error cannot erase the store`, `error stress test failed`, `error use store stress 1..64 (sectors)` | Flash or NVS problem, or a wrong value | `store` shows the number of errors. Restart and repeat |
| `error cannot schedule the restart` | `download` failed | BOOT and RESET by hand |
| `error Wi-Fi station setup failed` | Wi-Fi did not start, often damaged credentials | `wifi forget`, then `wifi set …` |
| `error use wifi set <ssid> <password>`, `error use wifi status, set or forget` | Wrong form. Names with spaces need quotes | [Join a network](wifi-tcp.md#join-a-network) |
| `error wifi set: …`, `error wifi forget: …` | The name of an ESP-IDF error follows. `ESP_ERR_INVALID_ARG`: the password must have 8 to 63 characters | Correct it and repeat |

### Messages of the firmware log

The log goes to the UART0 pads, not to USB. For normal work you do not need it. [Reading the logs](usb-schnittstellen.md#5-reading-the-firmware-logs)

| Message | Meaning |
| --- | --- |
| `App version: …`, `Compile time: …` | Printed by ESP-IDF at start-up. The version is the Git commit of the build, with `-dirty` if files were changed. (Read in the ESP-IDF source, not tried on the board) |
| `WHO_AM_I = 0x7B` | The sensor answered at start |
| `Sensor setup failed: …` | The line before it names the step, for example `unexpected sensor ID` or `sensor ID at capture clock` |
| `the sensor had lost its registers and was configured again` | At a capture start the registers of the sensor had their reset values, for example after a short loss of power. The capture goes on. If it happens again, check the 3.3 V supply and the plugs |
| `SPI clock … kHz`, `range +/-… g` | A new clock or range took effect |
| `settings store unavailable: …`, `open NVS: …` | NVS did not open. The node runs with its defaults and saves nothing |
| `NVS unusable (…), running on defaults without saving: …` | The NVS partition has no free page or a newer format. Nothing is erased and nothing saved. Erasing it is a deliberate step with a flash tool |
| `settings at boot: …, revision …` | Where the settings came from: the saved revision, older firmware or the defaults. An unreadable or newer record is kept, and `setup read` names it |
| `older firmware changed node/settings after the migration, not taken over` | Settings changed with older firmware in between are not used. The next saved change clears the hint |
| `settings revision … not saved: …` | The change is active until the next restart only. The text names the reason |
| `settings restored`, with `some values refused` where a value was out of range | Settings came from flash |
| `band queued for restore (basis … windows)`, `saved band not restored: …` | The saved band is used, or the text says why not, for example other settings |
| `range changed during learning, the band is not saved any more` | Learn anew after a change of the range, so that the band is saved again |
| `saving the band failed: …`, `writing … failed: …` | A write to flash failed. `store` counts it |
| `erasing the band failed: …` | After `baseline reset` the saved band could not be erased. The node tries again every second. A new band replaces the old one as well |
| `FFT setup failed: 0x…` | No spectra. Report it |
| `Wi-Fi setup failed: …`, `reconnect timer: …`, `connect: …` | Wi-Fi did not start or connect. The node tries again after 1 to 30 s |
| `disconnected, reason …` | The connection ended. The number is the reason of ESP-IDF, see [Wi-Fi and TCP](#wi-fi-and-tcp) |
| `beacon timeout` | The node no longer hears the access point. A disconnect with reason 200 often follows. Move it closer, or check whether the access point restarted |
| `….local at …, RSSI … dBm` | Connected, with name, address and signal strength |
| `listening on port 5001`, `client connected`, `client disconnected` | Normal course of a TCP recording |
| `frame send deadline exceeded` | A frame waited more than 4 s, so the node closed the connection. The Wi-Fi is too slow |
| `send failed, errno …`, `select failed, errno …`, `accept failed, errno …`, `configure client failed, errno …`, `open listener failed, errno …` | Network errors. The node closes the connection or tries again after 1 s |

## Glossary

Each entry says what the word means in this project. "More" leads to the page that explains it in full. Some words have [several meanings](#words-with-several-meanings).

[Boards and wiring](#boards-and-wiring) · [Sensor, SPI and FIFO](#sensor-spi-and-fifo) · [Firmware and memory](#firmware-and-memory) · [Ports, frames and recordings](#ports-frames-and-recordings) · [Signal processing](#signal-processing) · [Statistics](#statistics) · [Fault detection](#fault-detection) · [Bearing diagnosis](#bearing-diagnosis) · [Battery and energy](#battery-and-energy) · [Radio, network and gateway](#radio-network-and-gateway) · [Circuit board](#circuit-board) · [Studies and evidence](#studies-and-evidence)

### Boards and wiring

| Term | Meaning | More |
| --- | --- | --- |
| **IIS3DWB** | The vibration sensor from STMicroelectronics: three axes, 26.667 kHz, ±2 to ±16 g, bandwidth about 6 kHz | [Accuracy](firmware/erste-inbetriebnahme.md#5-sensor-accuracy) |
| **MEMS** | Sensor made as a tiny silicon structure. The IIS3DWB is one | [Measurement cycle](firmware/intervallbetrieb-und-betriebsarten.md#3-the-measurement-cycle) |
| **STEVAL-MKI208V1, MKIGIBV2** | ST's board with the sensor, and the adapter board with pin headers for our wires | [Wiring](hardware/anschlussbilder.md) |
| **DIL24, JP1, JP2** | The 24 contacts of the adapter: JP1 has 1 to 12, JP2 has 13 to 24 | [Adapter detail](hardware/anschlussbilder.md#dil24-adapter-detail) |
| **XIAO ESP32S3** | The small microcontroller board from Seeed Studio that reads the sensor | [Pinout](hardware/xiao-esp32s3-pinout.md) |
| **Pad, GPIO** | The pad is the label on the XIAO, the GPIO the pin number of the chip. Pad D8 is GPIO7 | [Pinout](hardware/xiao-esp32s3-pinout.md) |
| **VDD, VDDIO** | Supply of the sensor, and supply of its signal pins. Both get 3.3 V | [Pin table](hardware/verdrahtung.md#4-wire-spi-pin-assignments) |
| **VBUS** | The 5 V of the USB plug. Never connect it to the sensor | [Pinout](hardware/xiao-esp32s3-pinout.md) |
| **BOOT, RESET** | The two buttons of the XIAO. RESET restarts it. BOOT held during a reset starts the ROM for flashing | [Reflashing](quickstart.md#3b-reflashing-after-the-first-flash) |

### Sensor, SPI and FIFO

| Term | Meaning | More |
| --- | --- | --- |
| **SPI** | Serial bus with four wires between XIAO and sensor: CS, SCK, MOSI and MISO | [Pin table](hardware/verdrahtung.md#4-wire-spi-pin-assignments) |
| **CS** | Chip select. Low while the XIAO talks to the sensor | [Follow a wire](hardware/anschlussbilder.md) |
| **SCK, MOSI, MISO** | Clock, data to the sensor, data from the sensor | [Follow a wire](hardware/anschlussbilder.md) |
| **SPI mode 0** | The clock rests low and data are read at its rising edge | [Bring-up](firmware/erste-inbetriebnahme.md#2-verify-sensor-identity-and-acquisition) |
| **I²C, SDA, SCL** | Serial bus with two wires. The bench uses it only for tests, board Rev A for its port expander | [I²C test](hardware/verdrahtung.md#i2c-test) |
| **INT1, INT2** | Outputs of the sensor that can signal an event. The firmware keeps INT1 off and does not use INT2 | [Why INT1 is off](firmware/datenpfad-und-verarbeitung.md#24-why-int1-is-off) |
| **Register** | Numbered memory cell in the sensor that holds a setting or a value | [Sensor setup](firmware/datenpfad-und-verarbeitung.md#21-the-sensor-keeps-sampling-on-its-own) |
| **WHO_AM_I** | Register with a fixed ID. `0x7B` proves that the wiring works | [Bring-up](firmware/erste-inbetriebnahme.md#2-verify-sensor-identity-and-acquisition) |
| **BDU** | Block data update: a setting that keeps both bytes of a value from the same sample | [Sensor setup](firmware/datenpfad-und-verarbeitung.md#21-the-sensor-keeps-sampling-on-its-own) |
| **Sample rate** | Measurements per second. The sensor runs at 26,667 Hz nominal, statistics, spectra and events use 10,000 Hz | [Signal chain](firmware/sensorknoten-konzept.md#4-signal-chain-26667-khz-to-10-khz) |
| **ODR** | Output data rate, the word of the datasheet for the sample rate of the sensor | [Signal chain](firmware/sensorknoten-konzept.md#4-signal-chain-26667-khz-to-10-khz) |
| **INTERNAL_FREQ_FINE, trim** | Register with the deviation of the sensor clock. `status` computes the estimated rate from it | [Frame format](usb-schnittstellen.md#41-raw-mode-frame-format-v1) |
| **FIFO** | Queue in the sensor for 512 samples, about 19 ms. The XIAO empties it in blocks | [Sensor setup](firmware/datenpfad-und-verarbeitung.md#21-the-sensor-keeps-sampling-on-its-own) |
| **Watermark** | Fill level of the FIFO at which the sensor sets a flag, here 64 | [Why INT1 is off](firmware/datenpfad-und-verarbeitung.md#24-why-int1-is-off) |
| **Tag, parity** | First byte of every FIFO entry: kind of data, position and a check bit. A wrong tag ends the recording | [One block](firmware/datenpfad-und-verarbeitung.md#22-one-block-step-by-step) |
| **FIFO overrun** | The FIFO ran full before it was read. Ends the recording | [Why a recording stops](firmware/datenpfad-und-verarbeitung.md#23-when-a-recording-stops-by-itself) |
| **Block, burst** | 64 samples of all axes (2.4 ms), and the one long SPI transfer that fetches them | [One block](firmware/datenpfad-und-verarbeitung.md#22-one-block-step-by-step) |
| **Range, full scale** | Largest value the sensor can show: ±2, 4, 8 or 16 g | [Shell commands](usb-schnittstellen.md#shell-commands) |
| **Raw count, LSB, sensitivity** | The number the sensor delivers, and its value: 0.061 mg per count at ±2 g, doubling with every range step | [Conversion](usb-schnittstellen.md#41-raw-mode-frame-format-v1) |
| **g, mg** | Earth's gravity, 9.81 m/s², and a thousandth of it. One axis of a still board shows about 1000 mg | [Conversion](usb-schnittstellen.md#41-raw-mode-frame-format-v1) |
| **Zero-g offset** | Reading without any acceleration, ±60 mg typical | [Accuracy](firmware/erste-inbetriebnahme.md#5-sensor-accuracy) |
| **Noise density** | Noise of the sensor per bandwidth: 75 µg/√Hz on X and Y, 110 µg/√Hz on Z, typical | [Accuracy](firmware/erste-inbetriebnahme.md#5-sensor-accuracy) |
| **Bandwidth** | Highest usable frequency: 6.3 kHz for the sensor, 4.5 kHz after resampling | [Signal chain](firmware/sensorknoten-konzept.md#4-signal-chain-26667-khz-to-10-khz) |
| **Clipping** | The signal exceeds the range and is cut off | [Mounting positions](firmware/einsatzprofile.md#2-sensor-limits-per-mounting-position) |

### Firmware and memory

| Term | Meaning | More |
| --- | --- | --- |
| **ESP-IDF, EIM** | Espressif's development kit for ESP32 chips, version 6.0.2 here, and its installer | [Setup](setup.md) |
| **ROM, flash port** | Fixed start program of the chip, and the USB port it opens for flashing | [Port overview](usb-schnittstellen.md#1-the-big-picture) |
| **Watchdog reset** | Complete restart by the chip's timer. It leaves the ROM after flashing | [Reflashing](quickstart.md#3b-reflashing-after-the-first-flash) |
| **sdkconfig** | Generated file with all settings of the build. An old one silently overrides `sdkconfig.defaults` | [The trap](config.md#the-local-sdkconfig-trap) |
| **Partition** | Named area of the 8 MB flash | [Settings](config.md#the-settings-in-sdkconfigdefaults) |
| **NVS** | Non-volatile storage: the partition for settings, learned band and Wi-Fi credentials | [Saved settings](firmware/einsatzprofile.md#3-saved-settings-and-band) |
| **OTA** | Update over the air into a second firmware slot. The slots exist, the function is planned | [Firmware size](firmware/ressourcen-und-optimierung.md#firmware-size) |
| **FreeRTOS, task** | Operating system of the firmware, and one of its parallel jobs. There are five: capture, data_stream, shell, store and band. The bearing diagnosis on trial adds a sixth, bearing, while it is on | [Overview](firmware/datenpfad-und-verarbeitung.md#1-overview) |
| **Core 0, core 1** | The two processors of the chip. Core 1 measures and computes, core 0 sends and serves the shell | [CPU time](firmware/ressourcen-und-optimierung.md#2-cpu-time-on-core-1) |
| **DMA** | Direct memory access: hardware moves the SPI data while the processor computes | [CPU time](firmware/ressourcen-und-optimierung.md#2-cpu-time-on-core-1) |
| **Polling** | Asking again and again instead of waiting for a signal | [Why INT1 is off](firmware/datenpfad-und-verarbeitung.md#24-why-int1-is-off) |
| **Internal RAM, IRAM** | 512 KB of fast memory on the chip, and the part of it that holds program code | [Two kinds of RAM](firmware/datenpfad-und-verarbeitung.md#101-two-kinds-of-ram) |
| **PSRAM** | 8 MB of additional, slower RAM for large buffers and the firmware code | [Two kinds of RAM](firmware/datenpfad-und-verarbeitung.md#101-two-kinds-of-ram) |
| **XIP** | Execute in place: code runs directly from PSRAM, so writing to flash does not stop the capture | [Optimisations](firmware/optimierungen.md#done) |
| **Heap, largest block** | Memory that is given out while the program runs, and the largest piece still free in one part | [Free heap](firmware/ressourcen-und-optimierung.md#42-free-heap-and-wi-fi) |
| **Capture ring, dropped** | Buffer of 2048 blocks (4.9 s) between measuring and sending. When it is full, the recording ends with `dropped 1` | [Capture ring](firmware/datenpfad-und-verarbeitung.md#31-the-capture-ring) |
| **Peak (in `status`)** | Highest fill level of the capture ring in this recording | [Latency](firmware/ressourcen-und-optimierung.md#3-latency) |
| **Preset** | Named set of range, trigger and spectrum settings, for example `machine` | [Deployment profiles](firmware/einsatzprofile.md#1-presets) |
| **ESP-DSP** | Espressif's library for fast signal processing | [CPU time](firmware/ressourcen-und-optimierung.md#2-cpu-time-on-core-1) |
| **Forgejo, runner** | The project's Git server, and the computer that would run its automatic checks | [Push check](../README.md#development-on-several-machines) |

### Ports, frames and recordings

| Term | Meaning | More |
| --- | --- | --- |
| **CDC, COM port** | USB device that looks like a serial port to Windows | [Port overview](usb-schnittstellen.md#1-the-big-picture) |
| **Data port, shell port** | The two COM ports of the running node: `MI_00` for measurements, `MI_02` for commands | [Recognise the ports](usb-schnittstellen.md#2-recognise-the-ports) |
| **UART0** | Serial connection on two pads for the firmware log | [Reading the logs](usb-schnittstellen.md#5-reading-the-firmware-logs) |
| **Frame, frame format v1** | Packet of the data port. It starts with `0xAA`, ends with `0x85` and is modelled on the GSV-32 protocol | [Frame format](usb-schnittstellen.md#41-raw-mode-frame-format-v1) |
| **INFO, RAW, STATS, SPECTRUM, STATUS, EVENT, ERROR** | The seven kinds of frames | [Frame format](usb-schnittstellen.md#41-raw-mode-frame-format-v1) |
| **Final STATUS** | Last frame of a recording with its counters. A TCP recording that the PC ends has none | [Verify TCP files](wifi-tcp.md#verify-without-a-final-status) |
| **CRC** | Checksum (CRC-16/MODBUS). A wrong one means a damaged frame | [Frame format](usb-schnittstellen.md#41-raw-mode-frame-format-v1) |
| **Sequence** | Frame counter from 0. A gap means a lost frame | [Frame format](usb-schnittstellen.md#41-raw-mode-frame-format-v1) |
| **Sample index** | Counter from 0. Raw data of the sensor count at 26.667 kHz, statistics, spectra and events at 10 kHz | [Frame format](usb-schnittstellen.md#41-raw-mode-frame-format-v1) |
| **Session** | One recording from INFO to the final STATUS | [Control commands](usb-schnittstellen.md#42-control-commands-on-the-data-port) |
| **Full rate, monitoring** | The two profiles. Full rate sends every sample (201 kB/s), monitoring only values and events (1 kB/s) | [Data port](usb-schnittstellen.md#4-the-data-port) |
| **Band group** | Ten STATUS frames per second with the limits that judged this window | [Baseline STATUS](usb-schnittstellen.md#baseline-status) |
| **`.xyz`, `.partial`** | A checked recording, and the file of one that failed | [Record and verify](firmware/erste-inbetriebnahme.md#3-record-and-verify-on-windows) |
| **GSVmulti** | Measuring program that shows values from the 10 Hz text output | [GSVmulti](firmware/gsvmulti.md) |
| **Web Serial** | Function of a browser to use a COM port. The live view needs it | [Live view](live-view.md#start-it) |

### Signal processing

| Term | Meaning | More |
| --- | --- | --- |
| **Resampler** | Turns 26.667 kHz into exactly 10 kHz: up by 3, down by 8 | [Three steps](firmware/datenpfad-und-verarbeitung.md#52-the-idea-in-three-steps) |
| **FIR filter, taps** | Filter that forms a weighted sum of recent samples. The weights are the taps, 405 here | [Three steps](firmware/datenpfad-und-verarbeitung.md#52-the-idea-in-three-steps) |
| **Polyphase** | Way to compute only those filter results that are needed | [The trick](firmware/datenpfad-und-verarbeitung.md#53-the-polyphase-trick) |
| **Aliasing** | Frequencies above half the sample rate appear as false lower ones. 0 to 4.5 kHz is free of it | [Three steps](firmware/datenpfad-und-verarbeitung.md#52-the-idea-in-three-steps) |
| **Window** | One second of the 10 kHz signal, 10,000 samples. Statistics and detection work window by window | [Window statistics](firmware/datenpfad-und-verarbeitung.md#6-window-statistics) |
| **Spectrum, FFT, bin** | Amplitude per frequency, the method that computes it, and one step of it, 2.44 Hz wide | [FFT](firmware/datenpfad-und-verarbeitung.md#71-what-the-fft-computes) |
| **Hann window** | Fades a piece of signal in and out before the FFT, so one tone does not smear over many bins | [Why a window](firmware/datenpfad-und-verarbeitung.md#72-why-a-window) |
| **Welch method** | Averages the spectra of overlapping pieces for a steadier result | [Why Welch](firmware/datenpfad-und-verarbeitung.md#73-why-welch) |
| **Waterfall** | Spectra of the last 20 s stacked over time | [Live view](live-view.md#what-you-see) |
| **Band-pass** | Filter that keeps one frequency range, for example 2 to 4 kHz | [Envelope](bearing-diagnosis.md#c-envelope-and-order-spectrum-make-the-rate-visible) |
| **Resonance** | Frequency at which a structure rings when it is hit | [Envelope](bearing-diagnosis.md#c-envelope-and-order-spectrum-make-the-rate-visible) |
| **Envelope, demodulation** | Outline of the ringing after a band-pass, and the way to get it. It rises once per impact | [Methods](firmware/fehlererkennung-verbessern.md#methods-in-plain-words) |
| **Hilbert transform** | Mathematical way to the exact envelope | [Methods](firmware/fehlererkennung-verbessern.md#methods-in-plain-words) |
| **Spectral kurtosis, kurtogram** | Search for the frequency range with the strongest impacts | [Envelope band](research/real-bearing-data.md#23-envelope-band) |
| **Harmonic, sideband** | Lines at multiples of a frequency, and lines beside it that a changing strength causes | [Pattern of lines](bearing-diagnosis.md#d-matching-whose-pattern-of-lines-is-present) |
| **dB** | Decibel, a ratio on a logarithmic scale. 20 dB is ten times the amplitude | [Score](firmware/order-analysis-explained.md#22-the-score) |
| **Coherence** | From 0 to 1: how well a measured signal follows the signal that drives it | [Shaker response](diagnostics/shaker-replay.md#5-measure-the-response-first) |

### Statistics

| Term | Meaning | More |
| --- | --- | --- |
| **RMS** | Root mean square: the vibration strength of a window without gravity | [Window statistics](firmware/datenpfad-und-verarbeitung.md#6-window-statistics) |
| **Peak** | Largest deviation from the mean in a window. Not peak to peak | [Window statistics](firmware/datenpfad-und-verarbeitung.md#6-window-statistics) |
| **Kurtosis** | How spiky a signal is: 1.5 for a sine, 3 for noise, more with impacts | [Nine channels](firmware/ereigniserkennung.md#1-the-nine-channels) |
| **Crest factor** | Peak divided by RMS. Planned, not computed today | [Measurement cycle](firmware/intervallbetrieb-und-betriebsarten.md#3-the-measurement-cycle) |
| **Median, MAD** | Middle value, and the middle distance from it. Single outliers hardly move them | [Band](firmware/ereigniserkennung.md#3-the-band-and-its-thresholds) |
| **Quantile** | Value below which a given share lies. The band uses 1 % and 99 % | [Band](firmware/ereigniserkennung.md#3-the-band-and-its-thresholds) |
| **Standard deviation, sigma, z** | Usual measure of scatter, and the number of such steps a value is away | [Cluster line](firmware/impact-threshold-explained.md#the-impact-cluster-line-in-six-steps) |
| **Histogram** | Counts per range of values. Older learned hours are kept this way | [Logarithmic bins](research/hybrid-lernset.md#logarithmic-bins) |
| **EWMA, CUSUM** | Slowly forgetting average, and a sum of small deviations. Both find slow trends | [Methods](firmware/fehlererkennung-verbessern.md#methods-in-plain-words) |
| **Wilson interval, Poisson** | Range of uncertainty for a hit rate, and the usual model for rare random events | [Evidence](firmware/fehlererkennung-verbessern.md#how-strong-is-the-evidence) |

### Fault detection

| Term | Meaning | More |
| --- | --- | --- |
| **Feature, channel** | RMS, peak or kurtosis of a window, and one feature of one axis. There are nine channels | [Nine channels](firmware/ereigniserkennung.md#1-the-nine-channels) |
| **Baseline** | The learned picture of normal vibration | [Concept](firmware/baseline-v2-design.md#2-concept-two-baselines-with-different-jobs) |
| **Band** | Normal range of one channel, learned from its window values | [Band](firmware/ereigniserkennung.md#3-the-band-and-its-thresholds) |
| **Center, spread, lo, hi** | Median, scatter (1.4826 × MAD) and lower and upper edge of the band | [Band](firmware/ereigniserkennung.md#3-the-band-and-its-thresholds) |
| **k** | Distance of the trigger from the edge of the band, in spreads. Default 3 | [Band](firmware/ereigniserkennung.md#3-the-band-and-its-thresholds) |
| **Floor** | Lowest allowed trigger, so that a very quiet machine does not trigger on noise | [Band](firmware/ereigniserkennung.md#3-the-band-and-its-thresholds) |
| **Trigger, end line** | Limit that starts an event, and the lower limit that has to be met to end it | [Band](firmware/ereigniserkennung.md#3-the-band-and-its-thresholds) |
| **Event** | Stretch of unusual vibration with 10 kHz raw data from before its trigger | [Events](firmware/ereigniserkennung.md#5-events) |
| **Drop** | Event because a value fell far below the band, for example when a machine stops | [Band](firmware/ereigniserkennung.md#3-the-band-and-its-thresholds) |
| **Fast path** | Peak check every 100 ms, so an impact does not wait for the end of the second | [Events](firmware/ereigniserkennung.md#5-events) |
| **Pre, post, max** | Raw data before the trigger (2 s), quiet windows until the end (2), longest event (30 s) | [Events](firmware/ereigniserkennung.md#5-events) |
| **Learning, armed, event, off** | The four phases of the detector. It reports only when armed | [Phases](firmware/ereigniserkennung.md#2-phases) |
| **Holding** | The band stays frozen during an event | [Phases](firmware/ereigniserkennung.md#2-phases) |
| **Learning time, horizon** | Time until armed, and how far back the band remembers. Both 1 h by default | [Learning modes](firmware/ereigniserkennung.md#4-learning-modes) |
| **Continuous, fixed** | The band keeps learning, or freezes after the learning time | [Learning modes](firmware/ereigniserkennung.md#4-learning-modes) |
| **Learned set** | The stored window values behind the band: the newest 3,600 exact, older ones as hourly histograms | [Learned set](research/hybrid-lernset.md#exact-ring-and-hour-blocks) |
| **Baseline v2, stages A, B, C** | Learned band (in the firmware), taking over lasting changes (planned), fixed health reference (compiled, not connected) | [Stages](firmware/baseline-v2-design.md#9-stages-and-acceptance) |
| **Health reference** | Frozen picture of the healthy machine. It shows slow wear that a learning band would adopt | [Reference](firmware/baseline-v2-design.md#6-reference-and-health) |
| **Rule B, `cluster_z4_run_v2`** | Rule for machines that knock regularly. In the firmware, on in the preset `machine`, set with `trigger impact` | [How it works](firmware/impact-threshold-explained.md#3-how-the-new-rule-works) |
| **Knock check** | Bench test with a knock every 3 s. Stage A without rule B failed it with 14 events. Not repeated with rule B | [Known limit](firmware/baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength) |
| **Impact rhythm mode** | Experimental mode that expects a regular impact and reports extra or missing ones | [Rhythm mode](firmware/ereigniserkennung.md#8-optional-impact-rhythm-mode) |
| **Shadow mode** | A new method runs along and is logged, but raises no alarm | [Order of adoption](firmware/fehlererkennung-verbessern.md#adopt-in-this-order) |
| **Interval mode, cycle** | Planned operation: measure, compute, send and sleep every 10 min to 1 h | [Operating modes](firmware/intervallbetrieb-und-betriebsarten.md#2-operating-modes) |
| **Cycle result** | Planned data record of one such cycle, the same in all modes | [One code path](firmware/intervallbetrieb-und-betriebsarten.md#4-avoiding-drift-between-the-modes) |
| **Control clip** | Short raw recording at fixed intervals, without a trigger | [Control clips](firmware/detection-architecture.md#37-periodic-control-clips) |
| **Bogie, axle box** | Frame that carries the wheelsets of a rail vehicle, and the bearing housing on the axle | [Mounting positions](firmware/einsatzprofile.md#2-sensor-limits-per-mounting-position) |
| **EN 61373, ISO 20816** | Standards for shock and vibration on rail vehicles, and for the vibration severity of machines | [Presets](firmware/einsatzprofile.md#1-presets) |

### Bearing diagnosis

| Term | Meaning | More |
| --- | --- | --- |
| **Outer race, inner race, rolling element, cage** | The four parts of a bearing that the diagnosis can name | [Geometry](bearing-diagnosis.md#b-the-geometry-fixes-how-often-per-revolution-each-part-is-hit) |
| **BPFO, BPFI** | Impacts per revolution from a damaged outer or inner race | [Geometry](bearing-diagnosis.md#b-the-geometry-fixes-how-often-per-revolution-each-part-is-hit) |
| **BSF, FTF** | Turns of a rolling element, and of the cage, per shaft revolution | [Geometry](bearing-diagnosis.md#b-the-geometry-fixes-how-often-per-revolution-each-part-is-hit) |
| **Pitch diameter, contact angle** | Circle through the centres of the balls, and the angle at which they carry the load | [Geometry](bearing-diagnosis.md#b-the-geometry-fixes-how-often-per-revolution-each-part-is-hit) |
| **Order** | Something that happens this many times per shaft revolution | [The problem](firmware/order-analysis-explained.md#1-the-problem) |
| **Order analysis, angle resampling** | Sampling at equal shaft angles, so that a changing speed does not blur the lines | [Speed pulses](firmware/order-analysis-explained.md#3-why-the-speed-pulses-matter) |
| **Envelope order spectrum** | Strength of the impacts per order. The diagnosis reads this | [Example](firmware/order-analysis-explained.md#21-what-the-spectrum-looks-like) |
| **Tacho, ppr** | Speed sensor on the shaft, and its pulses per revolution. One is enough | [Speed range](firmware/order-analysis-explained.md#55-speed-range-and-pulses-per-revolution) |
| **Score, suspect** | Height of a part's lines above their surroundings in dB, and a part with at least 16 dB that no other part explains | [What detected means](firmware/order-analysis-explained.md#4-what-detected-means-in-bearing1) |
| **Load zone** | Part of the circumference in which the bearing carries the load | [Load zone](firmware/order-analysis-explained.md#24-load-zone) |
| **Slip** | Real orders differ a little from the computed ones, because balls do not only roll | [Slip](firmware/order-analysis-design.md#36-pulse-faults-slip-and-clock-error) |
| **Package R** | Revised rules of the diagnosis with fewer wrong parts in simulation | [Rules](firmware/order-analysis-design.md#39-other-geometries-and-the-package-r-rules) |
| **Unbalance, misalignment, looseness** | Faults of the shaft or mounting that can look like a bearing fault | [What can mimic a fault](bearing-diagnosis.md#2-what-can-mimic-a-bearing-fault) |
| **Pitting, spall** | Material that broke out of the running surface | [Data](research/real-bearing-data.md#1-data) |
| **CWRU, Ottawa, UORED, Paderborn** | Public recordings of damaged bearings that we test with | [Data](research/real-bearing-data.md#1-data) |
| **Shaker** | Vibration exciter that plays recorded or simulated faults into our sensor | [Shaker replay](diagnostics/shaker-replay.md) |

### Battery and energy

| Term | Meaning | More |
| --- | --- | --- |
| **Ah, mAh** | Ampere-hour, the charge of a battery. The plan uses 7 Ah | [What a cycle is](firmware/interval-energy-explained.md#1-what-a-cycle-is) |
| **Duty cycle** | Share of the time in which something is on. For LoRa also the legal limit of transmit time | [Runtime](firmware/interval-energy-budget.md#3-runtime-per-battery-interval-and-radio) |
| **Deep sleep, light sleep, modem sleep** | Almost everything off, processor paused, or only the radio paused | [Deep sleep](firmware/energiesparmodus-und-sleep.md#5-how-deep-sleep-could-work) |
| **Baseline, tuned (energy pages)** | Computed runtime with today's firmware, and with the planned savings | [Battery life](firmware/interval-energy-explained.md#3-battery-life-against-the-measurement-interval) |
| **Self-discharge** | Charge that a cell loses without use | [Battery values](firmware/interval-energy-sources.md#battery) |
| **Quiescent current** | Current that a voltage converter needs for itself | [Power path](firmware/interval-energy-sources.md#power-path-and-board-revision) |
| **18650, Li-SOCl₂** | Rechargeable round cell for prototypes, and a long-life cell that cannot be recharged | [Backlog](../TODO.md) |

### Radio, network and gateway

| Term | Meaning | More |
| --- | --- | --- |
| **TCP, port 5001** | Network connection for the data. The node is the server and serves one client, without encryption | [Select TCP](wifi-tcp.md#select-tcp) |
| **SSID, access point** | Name of a Wi-Fi network, and the device that provides it | [Join a network](wifi-tcp.md#join-a-network) |
| **mDNS, `.local`** | Finds the node by its name `iis3dwb-xxxxxx.local` | [Join a network](wifi-tcp.md#join-a-network) |
| **RSSI** | Received signal strength in dBm. Closer to 0 is stronger | [Join a network](wifi-tcp.md#join-a-network) |
| **LoRa, SF, airtime** | Slow radio with long range, its spreading factor (higher reaches farther) and the time one message takes. Low priority | [LoRa values](firmware/interval-energy-sources.md#lora-wio-sx1262-and-sx1262) |
| **CAN Edge** | Our gateway software on a Raspberry Pi. Its input for this node is an open pull request | [Plan](superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md) |
| **InfluxDB, Grafana** | Database for measured values over time, and dashboards on top of it | [Data flow](firmware/sensorknoten-konzept.md#3-data-flow) |
| **GSV, GSV-32, GSV-pico** | Our measuring amplifiers. The frame format follows GSV-32 | [GSV-pico as reference](superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#gsv-pico-as-the-reference-for-wi-fi-and-the-gateway-link) |
| **S24** | Signed 24-bit raw value of a GSV | [Upstream review](superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md#upstream-review-2026-12-16) |
| **IEPE, MCC 172, DAQ** | Common supply for vibration sensors, a measuring board for it, and data acquisition in general | [Before and now](fault-detection.md#before-and-now) |
| **PLC** | Programmable logic controller, the control of a machine | [Tiers](firmware/detection-architecture.md#31-the-tiers) |

### Circuit board

| Term | Meaning | More |
| --- | --- | --- |
| **Carrier Rev A** | Our four-layer board for XIAO, sensor, speed input and SD NAND. A draft, not manufactured | [Carrier](../hardware/v1/README.md) |
| **P1, P2, P4, P5** | Its connections for speed, battery, sensor and service UART. The battery must never go into P1 | [Connectors](../hardware/v1/README.md#connectors) |
| **M8, PicoBlade** | Round screw connector for the sensor cable, and the small plugs of P1 and P2 | [Connectors](../hardware/v1/README.md#connectors) |
| **DMS, strain gauge, bridge** | Resistor that changes with strain, and four of them in one circuit. Rev A can be built for it instead of the vibration sensor | [Sensor port](../hardware/v1/README.md#shared-sensor-port-p4) |
| **Bridge converter** | The ADS1234, a 24-bit converter for the strain-gauge build | [Power and control](../hardware/v1/README.md#power-and-control) |
| **Excitation, ratiometric** | Supply of the bridge, and measuring relative to it | [Bridge checks](../hardware/v1/verification/README.md#dms-configuration-and-bench-checks) |
| **SD NAND** | Soldered memory chip that behaves like an SD card. The firmware does not use it yet | [Power and control](../hardware/v1/README.md#power-and-control) |
| **DF40** | Board-to-board connector of the earlier design with two boards | [J1 contacts](../hardware/v1/README.md#j1-contacts) |
| **Strapping pin** | Pin that the chip reads at start to choose its boot mode, for example GPIO3 | [Pin map](../hardware/v1/README.md#mcu-pin-map) |
| **Schmitt trigger, open collector** | Input with two thresholds for clean edges, and an output that can only pull low | [Speed input](todo/modular-sensor-pcb-v1.1-parts.md#1-speed-input-per-channel-d4) |
| **ESD, TVS** | Electrostatic discharge, and the diode that absorbs such spikes | [Speed input](todo/modular-sensor-pcb-v1.1-parts.md#1-speed-input-per-channel-d4) |
| **Back-feed** | Current that enters a switched-off part through its signal lines | [Circuit review](../hardware/v1/verification/README.md#circuit-review-of-2026-12-22) |
| **ERC, DRC** | Automatic checks of the circuit and of the board layout | [Checks](../hardware/v1/verification/README.md#carrier-rev-a) |
| **F.Cu, In1, In2, B.Cu** | The four copper layers from top to bottom. In1 is the ground plane | [Return paths](../hardware/v1/verification/README.md#routing-and-return-paths) |
| **Return path, via** | Way of the current back under its signal, and a connection between layers | [Return paths](../hardware/v1/verification/README.md#routing-and-return-paths) |
| **Impedance, overshoot, timing margin** | Properties that decide whether a fast signal arrives cleanly and in time | [SPI estimates](../hardware/v1/verification/README.md#spi-and-power-estimates) |
| **SPICE** | Simulation of electronic circuits | [SPICE](../hardware/v1/verification/spice.md) |
| **BOM, Gerber** | Parts list, and the files for manufacturing a board | [Work packages](todo/modular-sensor-pcb-v1.1.md#3-work-packages) |
| **IP67, IP69K, Ex** | Classes of protection against dust and water, and approval for explosive areas. Our node has none yet | [Competitors](competitor-comparison.md#5-where-others-are-better) |

### Studies and evidence

| Term | Meaning | More |
| --- | --- | --- |
| **Bench, simulation, replay** | Measured on our desk, computed with artificial signals, or a recording fed through the PC model | [How good is it](fault-detection.md#how-good-is-it) |
| **Reference model** | Python scripts that recompute the results of the firmware and compare them | [Check a recording](firmware/ereigniserkennung.md#7-check-a-recording-against-the-reference-model) |
| **False alarm, missed, wrong part** | Report without a cause, fault without a report, and a report that names the wrong part | [Outcomes](research/bearing-detection-improvements.md#12-outcomes) |
| **Held-out data** | Recordings that stay unseen until the rules are fixed | [Split](research/bearing-detection-improvements.md#11-data-and-the-held-out-split) |
| **Seed** | Start number of a random generator. A new one gives new noise | [Fresh seeds](firmware/impact-threshold-explained.md#selection-first-then-confirmation-on-fresh-seeds) |
| **Blind test** | The person who evaluates does not know the answer | [Blind test](diagnostics/shaker-replay.md#blind-test) |

### Words with several meanings

| Word | Here it can mean |
| --- | --- |
| **Window** | One second of signal; the 10.65 s of a bearing diagnosis; the Hann window before an FFT |
| **Band** | The learned normal range; a range of frequencies |
| **Peak** | The largest deviation in a window; the highest fill level of the capture ring in `status` |
| **Envelope** | The outline of a vibration; the bytes around the content of a frame |
| **Profile** | Full rate or monitoring; a deployment profile, which is a preset |
| **Stage** | Stages 1 to 3 of the node concept; stages A to C of baseline v2 |
| **Baseline** | The learned normal state; the unchanged firmware in the energy pages |
| **Reference** | The frozen healthy state; the Python model; a comparison sensor |
| **Drop** | An event below the band; lost blocks (`dropped`) in `status` |
| **Clip** | A short recording; a signal cut off at the range limit |
| **J1 to J4, P1 to P5** | `J` on the bench is the ribbon connector, in older plans the connectors of the first V1 design. `P` belongs to Rev A |

## Related pages

- [USB interfaces](usb-schnittstellen.md): all shell commands and the frame format
- [Event detection](firmware/ereigniserkennung.md): band, triggers and events
- [Quickstart](quickstart.md): from the wires to a verified recording
