# Firmware tour

[Project overview](../README.md) · [Data path and processing](firmware/datenpfad-und-verarbeitung.md) · [Wiring](hardware/verdrahtung.md) · [USB interfaces](usb-schnittstellen.md)

`tools/firmware-tour.html` is an interactive walkthrough of the firmware for developers who are new to the project. Read this page to learn how to open and steer it, what it shows, and how to keep it in step with the code.

**Status 2026-12-31:** the tour matches the firmware. `scripts/generate_firmware_tour.py --check` passes and runs with the tests before every push.

The tour shows a top view of the boards and wires. Step by step, it lights up the parts a function uses and pins the exact source lines to that part of the drawing. A small diagram under each text shows where the step sits on the way from the sensor to the PC. The fields on the right show the device state after each step: capture state, detector, tasks per core, FIFO and ring, ports, saved data, sensor registers and log.

The walkthrough is a simulation. It does not connect to the board. Code, pins and register values are the real ones. Counters, the detector chart and the IP address are made up.

## Open it

Open `tools/firmware-tour.html` in Firefox, Chrome or Edge. It works offline and needs no server.

| Control | Action |
| --- | --- |
| **Step**, **Back** or <kbd>→</kbd>, <kbd>←</kbd> | Next or previous step |
| **Play** or <kbd>K</kbd> | Run through the steps. Each step stays long enough to read it. The block loop repeats three times, **Skip the repeats** moves on |
| **Slow**, **Normal**, **Fast** | Time per step while playing |
| **Contents** | List of all chapters and steps |
| A chapter in the timeline, <kbd>Shift</kbd>+<kbd>→</kbd>, <kbd>Shift</kbd>+<kbd>←</kbd> or <kbd>1</kbd>–<kbd>9</kbd> | Jump to a chapter |
| A box in the data path diagram | Jump to the step that explains this stage |
| A term with a dotted line | Show its definition |
| **Source** or <kbd>S</kbd> | Read the whole file of the current step. <kbd>Esc</kbd> returns to the drawing |
| Click a board, a wire or a memory chip | Pads, GPIOs, sizes and a link to the docs |

Each step has its own address, for example `firmware-tour.html#who-am-i`, so you can link to a step.

## Chapters

1. **Hardware:** what the firmware does, the boards, the four SPI wires, power, USB and radio.
2. **Boot:** `app_main`, the settings store in NVS, two USB ports, Wi-Fi, the tasks on two cores and the buffers in PSRAM.
3. **Sensor init:** SPI bus, `WHO_AM_I`, 5 MHz, register configuration with INT1 off. Saved settings take effect.
4. **Session:** the PC opens the data port, full-rate and monitoring profile, FIFO in continuous mode.
5. **Block loop:** timed wake, FIFO status, DMA burst of 448 data bytes, tag check, capture ring, processing, handover to core 0.
6. **Data out:** frame order, RAW frame, CRC, USB.
7. **Detector:** nine channels per second, learned set, band, thresholds, events and their raw data.
8. **Shell & settings:** `status`, the UART0 log, presets, and how settings and band are saved.
9. **Stop:** `STOP`, back to FIFO bypass, final STATUS frame.
10. **Wi-Fi & TCP:** join a network, switch the output, client and send deadline.
11. **Restart:** the shell command `download`, and the saved band after a restart.

## Keep it current

The page is generated. Do not edit `tools/firmware-tour.html` by hand.

- The text, steps and drawing live in `tools/firmware-tour.template.html`. The steps are a JSON block in that file.
- Each step points at source lines with an anchor string, for example `{"file": "iis3dwb.cpp", "anchor": "spi_bus_config_t bus{};", "until": "spi_bus_initialize("}`. The anchor must occur exactly once in the file. The range ends at the first following line that contains `until`, so it grows and shrinks with the code. A range has at most 12 lines.
- A plain file name is in `main/`. A name with a slash is relative to the repository, for example `components/wifi/wifi_station.cpp`.
- In the text, `` `name` `` sets code and `[[term]]` links a definition from `GLOSSARY` in the template's script.
- `path` lists the filled boxes of the data path diagram, `panels` of a chapter the fields that start open.
- `scripts/generate_firmware_tour.py` embeds the referenced files and resolves the anchors to line numbers. It also checks that every documentation link leads to an existing heading and that the pins in `main/iis3dwb.cpp` match `CONNECTIONS` in `scripts/generate_wiring_diagrams.py`.

Regenerate after changing the template or the firmware:

```powershell
python scripts/generate_firmware_tour.py
```

Check whether the committed page is current:

```powershell
python scripts/generate_firmware_tour.py --check
```

If code moves, the tour follows it. If an anchor or an end line is deleted or becomes ambiguous, the script stops and names the step and the file. Update the template, then regenerate. The script cannot tell whether the text still describes the code, so read the affected steps after a larger change.
