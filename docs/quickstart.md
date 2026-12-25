# Quickstart: your first recording in 10 minutes

[Project overview](../README.md) · **Before:** [Setup](setup.md) · **After:** [USB interfaces](usb-schnittstellen.md) · [Live view](live-view.md) · [Troubleshooting](glossar-fehlersuche.md)

This page takes you from loose boards to a verified vibration recording. It assumes that the [setup](setup.md) is done. The 10 minutes do not include wiring for the first time. Every step ends with its expected result: compare it before you go on.

> [!NOTE] In short
>
> - Wire six signals at 3.3 V, then build and flash the firmware.
> - The running firmware shows two COM ports: the **data port** (`MI_00`) and the **shell port** (`MI_02`).
> - Check `status` on the shell: the sensor ID must be `0x7B`.
> - Record 10 seconds with `capture_xyz.py` and verify the file.

```mermaid
flowchart TD
    A["1. Wire the boards"] --> B["2. Build the firmware"]
    B --> C["3. Flash the XIAO"]
    C --> D["4. Find the two COM ports"]
    D --> E["5. Open the shell and check status"]
    E --> F["6. Record 10 seconds"]
    F --> G["7. Verify the file"]
    G --> H(["Done"])
```

## 1. Wire the boards

Follow the [complete wiring diagram](hardware/anschlussbilder.md). These six signals are needed. INT1 is not used:

| Signal | XIAO pad |
| --- | --- |
| 3V3 (to VDD **and** VDDIO) | `3V3` |
| GND | `GND` |
| CS | `D3` |
| SCK | `D8` |
| MISO | `D9` |
| MOSI | `D10` |

> [!WARNING]
> Use **3.3 V only**. Never connect `VBUS` (5 V) to the sensor. Wire everything while the USB cable is unplugged.

![Wiring diagram: the original ribbon cable links the sensor board and the adapter, jumpers lead 3V3, GND, CS, SCK, MOSI and MISO from the adapter to the XIAO. The dashed INT1 jumper is not needed.](assets/iis3dwb-xiao-wiring.svg)

**Expected result:** every jumper sits on the pad named in the table. If this is your first build, go through the [electrical checklist](hardware/verdrahtung.md#checklist-before-the-first-spi-test) before you plug in USB.

## 2. Build the firmware

Open an [ESP-IDF shell](setup.md#open-an-esp-idf-shell) in the project folder:

```powershell
idf.py build
```

**Expected result:** the last lines say `Project build complete`. The first build takes 2 to 3 minutes and downloads three components from the internet.

## 3. Flash the XIAO

Plug the XIAO into the PC with a USB-C data cable. A new COM port appears (here `COM5`, yours may differ). This is the **flash port**.

```powershell
idf.py -p COM5 flash
```

**Expected result:** the output ends with `Hard resetting via RTS pin`, and two new COM ports appear (step 4). If they do not appear, press **RESET**.

If no flash port is there, hold **BOOT**, tap **RESET**, release **BOOT** and look again. If two ports are there from the start, the board already runs the firmware: go to step 3b. More cases: [Build and flash](glossar-fehlersuche.md#build-and-flash).

## 3b. Reflashing after the first flash

Once the firmware runs, the XIAO no longer shows the flash port. To flash again without touching the buttons:

1. Open the shell (step 5) and type `download`. The two COM ports disappear and the flash port appears within a few seconds.
2. Build, flash and start the application with a watchdog reset. The ROM port cannot start it with a plain hard reset:

   ```powershell
   idf.py build
   cd build
   python -m esptool --chip esp32s3 -p COM5 -b 460800 --before default-reset --after watchdog-reset write-flash "@flash_args"
   cd ..
   ```

   After `idf.py -p COM5 flash` the board stays in the ROM. This command then starts the application without flashing again:

   ```powershell
   python -m esptool --chip esp32s3 --port COM5 --before no-reset --after watchdog-reset flash-id
   ```

**Expected result:** the flash port disappears and the two ports of the firmware return.

If the shell does not answer, use the BOOT + RESET sequence above. More on the ports in [USB interfaces](usb-schnittstellen.md#1-the-big-picture).

## 4. Find the two COM ports

After a reset the firmware presents **two virtual COM ports**:

| Port | Purpose | Example on this page |
| --- | --- | --- |
| **Data port** (interface `MI_00`) | The measurement stream | `COM12` |
| **Shell port** (interface `MI_02`) | Typed commands | `COM10` |

To tell them apart: open Device Manager → *Ports (COM & LPT)* → double-click a port → tab *Details* → property *Hardware Ids*. The ID contains `MI_00` for the data port and `MI_02` for the shell. The full explanation is in [USB interfaces](usb-schnittstellen.md#2-recognise-the-ports).

**Expected result:** you know both numbers. The rest of this page uses `COM12` (data) and `COM10` (shell). Replace them with yours.

## 5. Open the shell and check the status

```powershell
python -m serial.tools.miniterm COM10 115200 --eol CRLF --filter direct
```

You see a greeting and the prompt `iis3dwb>`. Type:

```text
status
```

**Expected result:** a block of eleven lines. Three of them matter now:

```text
  Sensor   id 0x7B, +/-2 g
  State    idle
  Errors   fifo 0, spi 0, tag 0, dropped 0
```

`State recording` is fine too. Press **Ctrl+]** to leave miniterm. If the ID is not `0x7B`, see [Troubleshooting](glossar-fehlersuche.md#sensor-id-is-not-0x7b).

> [!NOTE]
> The XIAO keeps its settings in flash across restarts and reflashing. A board that was used before may show another range or mode. `store` shows what is saved, and `preset machine` returns range, trigger and spectrum settings to the defaults.

Close miniterm before the next step or keep it open in another window: the shell and the data port are independent.

## 6. Record 10 seconds

```powershell
python scripts/capture_xyz.py record COM12 smoke.xyz --seconds 10
```

> [!NOTE]
> Never open the data port in a normal terminal program. Opening it **starts a recording automatically** and fills the terminal with unreadable binary data. Use only `capture_xyz.py`, the [live view](live-view.md) or [GSVmulti](firmware/gsvmulti.md) on that port.

**Expected result:** after about 10 seconds the script checks the file, prints a report in JSON format and names the file `smoke.xyz`. These fields tell you most:

| Field | Healthy value |
| --- | --- |
| `sensor_id` | `"0x7B"` |
| `duration_s` | At least 10 |
| `samples` | About 267,000 |
| `measured_hz` | 26,133 to 27,200, that is within 2 % of 26,667 Hz, and within 1 % of `estimated_sensor_hz` |
| `ring_high_water_blocks` | Far below 128. The capture ring was never close to full |
| `stats_windows`, `spectra` | About 10 each |
| `trailer` | `"final STATUS"`. The device confirmed the end with all error counters at 0 |

If something is wrong, the script prints one error line and the file keeps the name `smoke.xyz.partial`. Look up the line under [Recording and verification](glossar-fehlersuche.md#recording-and-verification). Choose a new file name for each run, because the script refuses to overwrite.

**File size.** Ten seconds take about 2 MB, one hour about 720 MB (computed from the frame sizes). Without `--seconds` the script records for one hour. `--profile monitoring` records only values, limits and events, about 3.6 MB per hour.

## 7. Verify the file

Check any recording again at any time, for example before archiving it:

```powershell
python scripts/capture_xyz.py verify smoke.xyz --min-seconds 10
```

**Expected result:** the same report appears without an error. The check covers checksums, gap-free sample numbers, error counters, that the device read the FIFO, and that the measured rate is within 1 % of the sensor estimate.

> [!NOTE] Learning
> The node learns the normal vibration and looks for events only while a program has the data port open, or after `acquisition start`. With the default settings it needs one hour of recording before it can report anything. For a bench test type `trigger learn 2m` on the shell. See [Events and learning](glossar-fehlersuche.md#events-and-learning).

## Where to go next

| I want to … | Read |
| --- | --- |
| Understand ports, shell commands and data formats | [USB interfaces](usb-schnittstellen.md) |
| Watch the vibration live in the browser | [Live view](live-view.md) |
| Open the recording: play it, or turn it into a table for Excel, MATLAB or Python | [Replay in the live view](live-view.md#replay-a-recording) · [Turn a recording into a table](usb-schnittstellen.md#47-turn-a-recording-into-a-table) |
| Put the node on a real machine | [First day on a machine](firmware/einsatzprofile.md#first-day-on-a-machine) |
| Record over Wi-Fi | [Wi-Fi and TCP](wifi-tcp.md) |
| Understand how events are found | [How fault detection works](fault-detection.md) |
| Show values in GSVmulti | [GSVmulti](firmware/gsvmulti.md) |
| Change pins or settings | [Configuration](config.md) |
| Fix a problem or look up a word | [Troubleshooting and glossary](glossar-fehlersuche.md) |
