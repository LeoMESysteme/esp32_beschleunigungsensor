# Quickstart: your first recording in 10 minutes

[Project overview](../README.md) · **Before:** [Setup](setup.md) · **After:** [USB interfaces](usb-schnittstellen.md) · [Live view](live-view.md) · [Troubleshooting](glossar-fehlersuche.md)

This page walks you from the wired hardware to a verified vibration recording. It assumes the [setup](setup.md) is done.

> [!NOTE]
> **In short**
>
> - Wire six signals at 3.3 V, then build and flash the firmware.
> - The running firmware shows two COM ports: the **data port** (`MI_00`) and the **shell port** (`MI_02`).
> - Check `status` on the shell: the sensor ID must be `0x7B`.
> - Record 10 seconds with `capture_xyz.py` and verify the file. Each step below ends with its expected result.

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

[![Wiring diagram showing the sensor board, ribbon cable, adapter, and XIAO jumpers](assets/iis3dwb-xiao-wiring.svg)](hardware/anschlussbilder.md)

**Expected result:** every jumper sits on the pad named in the table. Check the [electrical checklist](hardware/verdrahtung.md) if this is your first build.

## 2. Build the firmware

Open an [ESP-IDF shell](setup.md#open-an-esp-idf-shell) in the project folder:

```powershell
idf.py build
```

**Expected result:** the last lines say `Project build complete`. The first build takes 2–3 minutes.

## 3. Flash the XIAO

Plug the XIAO into the PC with a USB-C data cable. A new COM port appears (here `COM5`, yours may differ). This is the **flash port**.

```powershell
idf.py -p COM5 flash
```

**Expected result:** the output ends with `Hard resetting via RTS pin`. If the port is not found, hold **BOOT**, tap **RESET**, release **BOOT** and look for the port again. See [Troubleshooting](glossar-fehlersuche.md).

## 3b. Reflashing after the first flash

Once the firmware runs, the XIAO no longer shows the flash port. To flash again without touching the buttons:

1. Open the shell (step 5) and type `download`. The two COM ports disappear and the flash port appears within a few seconds.
2. Flash on the flash port, then start the application with a watchdog reset. The ROM port cannot start it with a plain hard reset:

   ```powershell
   idf.py -p COM5 flash
   python -m esptool --chip esp32s3 --port COM5 --before no-reset --after watchdog-reset flash-id
   ```

If the shell does not answer, use the BOOT + RESET sequence above. More on the ports in [USB interfaces](usb-schnittstellen.md#1-the-big-picture).

## 4. Find the two COM ports

After a reset the firmware presents **two virtual COM ports**:

| Port | Purpose | Example |
| --- | --- | --- |
| First (interface `MI_00`) | **Data port** with the measurement stream | `COM12` |
| Second (interface `MI_02`) | **Shell port** for typed commands | `COM10` |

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

**Expected result:** a block of lines with `Sensor   id 0x7B, +/-2 g`, `State idle` or `recording`, and `Errors fifo 0, spi 0, tag 0, dropped 0`. Press **Ctrl+]** to leave miniterm. If the ID is not `0x7B`, see [Troubleshooting](glossar-fehlersuche.md#sensor-id-is-not-0x7b).

> [!NOTE]
> The XIAO keeps its settings in flash across restarts and reflashing. A board that was used before may show another range or mode. `store` shows what is saved, and `preset machine` returns range, trigger and spectrum settings to the defaults.

Close miniterm before the next step or keep it open in another window: the shell and the data port are independent.

## 6. Record 10 seconds

```powershell
python scripts/capture_xyz.py record COM12 smoke.xyz --seconds 10
```

> [!NOTE]
> Never open the data port in a normal terminal program. Opening it **starts a recording automatically** and fills the terminal with unreadable binary data. Use only `capture_xyz.py`, the [live view](live-view.md) or [GSVmulti](firmware/gsvmulti.md) on that port.

**Expected result:** the script runs about 10 seconds and prints a summary with the sample count, duration and measured rate (about 26,667 Hz). The file `smoke.xyz` appears. The recorder already checks the file at the end. A problem is reported as an error message and the file keeps the name `smoke.xyz.partial`. Choose a new file name for each run, because the script refuses to overwrite.

## 7. Verify the file

Check any recording again at any time, for example before archiving it:

```powershell
python scripts/capture_xyz.py verify smoke.xyz --min-seconds 10
```

**Expected result:** the same summary appears without an error. The check covers checksums, gap-free sample numbers, error counters, that the device read the FIFO, and that the measured rate is within 1 % of the sensor estimate.

## Where to go next

| I want to … | Read |
| --- | --- |
| Understand ports, shell commands and data formats | [USB interfaces](usb-schnittstellen.md) |
| Watch the vibration live in the browser | [Live view](live-view.md) |
| Show values in GSVmulti | [GSVmulti](firmware/gsvmulti.md) |
| Change pins or settings | [Configuration](config.md) |
| Fix a problem | [Troubleshooting](glossar-fehlersuche.md) |
