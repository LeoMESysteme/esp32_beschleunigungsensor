# Firmware tour

[Project overview](../README.md) · [Data path and processing](firmware/datenpfad-und-verarbeitung.md) · [Wiring](hardware/verdrahtung.md) · [USB interfaces](usb-schnittstellen.md)

`tools/firmware-tour.html` is an interactive walkthrough of the firmware on the bench setup. It shows a top view of the boards and wires. Step by step, it lights up the wires a function uses and pins the exact source lines to that part of the drawing. A title block next to the drawing shows the device state after each step: capture state, tasks per core, FIFO fill, ring buffer, USB ports and sensor registers.

The walkthrough is a simulation. It does not connect to the board. Code, pins and register values are the real ones. Counters such as the number of blocks read are illustrative.

## Open it

Open `tools/firmware-tour.html` in Firefox, Chrome or Edge. It works offline and needs no server.

| Control | Action |
| --- | --- |
| **Step**, **Back** or <kbd>→</kbd>, <kbd>←</kbd> | Next or previous step |
| **Play** or <kbd>Space</kbd> | Run through the steps. The block loop repeats three times before the tour moves on |
| **Slow**, **Normal**, **Fast** | Time per step while playing |
| <kbd>1</kbd>–<kbd>8</kbd> or a chapter in the timeline | Jump to a chapter |
| **Source** or <kbd>S</kbd> | Read the whole file of the current step. <kbd>Esc</kbd> returns to the drawing |
| Click a board or a wire | Pad, GPIO, adapter contact and a link to the wiring docs |

Each step has its own address, for example `firmware-tour.html#who-am-i`, so you can link to a step.

## Chapters

1. **Hardware:** the boards, the four SPI wires with chip select, power and USB. INT1 is not used.
2. **Boot:** `app_main`, USB with two CDC ports, three tasks on two cores.
3. **Sensor init:** SPI bus, probe at 1 MHz, `WHO_AM_I`, 5 MHz, register configuration with INT1 off.
4. **Session:** the PC opens the data port and the FIFO switches to continuous mode.
5. **Block loop:** FIFO fills, the 4 ms timer wakes the task, FIFO status, 448-byte burst, tag check, processing, handover to core 0.
6. **Data out:** frame priority, RAW frame, CRC, USB.
7. **Shell & logs:** the `status` command and the UART0 log on D6.
8. **Stop:** `STOP`, back to FIFO bypass, final STATUS frame.

## Keep it current

The page is generated. Do not edit `tools/firmware-tour.html` by hand.

- The text, steps and drawing live in `tools/firmware-tour.template.html`. The steps are a JSON block at the end of that file.
- Each step points at source lines with an anchor string, for example `{"file": "iis3dwb.cpp", "anchor": "spi_bus_config_t bus{};", "lines": 12}`. The anchor must occur exactly once in the file.
- `scripts/generate_firmware_tour.py` embeds the referenced files from `main/` and resolves the anchors to line numbers. It also checks that the pins in `main/iis3dwb.cpp` match `CONNECTIONS` in `scripts/generate_wiring_diagrams.py`.

Regenerate after changing the template or the firmware:

```powershell
python scripts/generate_firmware_tour.py
```

Check whether the committed page is current:

```powershell
python scripts/generate_firmware_tour.py --check
```

If code moves, the tour follows it. If an anchor line is deleted or becomes ambiguous, the script stops and names the step and the file. Update the anchor in the template, then regenerate.
