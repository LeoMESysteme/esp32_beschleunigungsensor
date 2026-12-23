# Wiring and electrical checks

[Project overview](../../README.md) · [Quickstart](../quickstart.md) · [Complete wiring diagram](anschlussbilder.md) · [XIAO pinout](xiao-esp32s3-pinout.md) · [Firmware bring-up](../firmware/erste-inbetriebnahme.md)

This page is the reference for the bench wiring: which contact goes where, what to check with a multimeter before the first start, and which contacts stay open. The [wiring diagram](anschlussbilder.md) shows the same as a picture.

> [!WARNING]
> **Power both VDD and VDDIO from a regulated 3.3 V rail and share ground.** Keep 5 V and USB VBUS away from the sensor supply and signal pins. The MKIGIBV2 passes power and signals through directly.

## 4-wire SPI pin assignments

Connect the XIAO to the DIL24 headers on the green MKIGIBV2. Contacts on header **JP2 are numbered 13–24**. The **ST J1** column refers to the same contact number at each end of the ribbon cable. [ST schematic, sheet 1](../referenz/pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf#page=1) · [Kit data brief, page 2](../referenz/pdf/DB_steval-mki208v1k.pdf#page=2)

| Signal | MKIGIBV2 DIL24 | ST J1 | XIAO pad / chip GPIO | Direction |
| --- | --- | --- | --- | --- |
| VDD | `JP1/1` | `1` | `3V3` | XIAO → sensor |
| VDDIO | `JP1/2` | `3` | Same `3V3` rail | XIAO → sensor |
| GND | `JP2/13` | `2` | `GND` | Shared |
| CS, active low | `JP2/19` | `10` | `D3` / `GPIO4` | XIAO → sensor |
| SCK / SCL/SPC | `JP2/20` | `8` | `D8` / `GPIO7` | XIAO → sensor |
| MOSI / SDA/SDI | `JP2/21` | `6` | `D10` / `GPIO9` | XIAO → sensor |
| MISO / SDO/SA0 | `JP2/22` | `4` | `D9` / `GPIO8` | Sensor → XIAO |
| INT1, not used | `JP2/14` | `11` | Open, or `D1` / `GPIO2`, which the firmware keeps as an input without pull-up. The firmware turns the INT1 output off ([why](../firmware/datenpfad-und-verarbeitung.md#why-int1-is-off)) | Sensor → XIAO |
| INT2, optional | `JP2/15` | `12` | Open | Sensor → XIAO |

Use the XIAO pad labels to attach the jumpers and the chip GPIO numbers in ESP-IDF. The GPIO matrix routes SPI to the selected pads. GPIO19 and GPIO20 connect to the XIAO's native USB port. [XIAO pinout](xiao-esp32s3-pinout.md) · [ESP-IDF · USB-Serial/JTAG](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/usb-serial-jtag-console.html#hardware-requirements)

### Extra contacts and INT2

- **JP1/3–6** carry OCS, CSX, SDX and OSDO. OCS is part of the optional R1 route. The other three terminate at J1 contacts 5, 7 and 9, which are unconnected on the sensor board. Leave them open for the IIS3DWB.
- **JP1/7–12, JP2/16–18 and JP2/23–24** are unconnected in the schematic. The four 33 Ω resistors on the sensor board are in series with the SPI lines.
- **INT2** goes through R2 (0 Ω) to JP2/15 in the schematic, where R1 is marked unpopulated. The bill of materials lists R1 and omits R2. Before using INT2, power off the adapter and check continuity from **J1/12 to JP2/15**. [ST schematic, sheet 1](../referenz/pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf#page=1) · [ST bill of materials, table 3](../referenz/pdf/ST_STEVAL-MKI208V1K_Stueckliste.pdf#page=1)

## Checklist before the first SPI test

- [ ] **Disconnect power.** Unplug the XIAO and sensor. Remove the MKIGIBV2 from the STEVAL-MKI109V3 if installed. Supply both sensor rails from the same 3.3 V source and prevent backfeeding. [ST UM2116, page 37](https://www.st.com/resource/en/user_manual/dm00331058-stevalmki109v3-professional-mems-tool-motherboard-for-mems-adapter-boards-stmicroelectronics.pdf#page=37)
- [ ] **Orient the connectors.** Identify pin 1 and the key on both J1 connectors. With a replacement cable, check continuity for relevant contacts, especially 1→1, 2→2 and 3→3. [Wiring diagrams](anschlussbilder.md)
- [ ] **Check the supply connections.** Check continuity from `JP1/1` to `J1/1`, `JP1/2` to `J1/3` and `JP2/13` to `J1/2`. Check for a short between 3V3 and GND. If the XIAO provides power, confirm you are using its 3V3 output.
- [ ] **Power up and measure.** Measure VDD and VDDIO against GND at the adapter. The IIS3DWB operating ranges are VDD 2.1–3.6 V and VDDIO 1.62 V to VDD + 0.1 V. INT1 must be low or open at power-up. Leave it open for the first test. [IIS3DWB datasheet, pages 6 and 9](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=6) · [AN5444, page 3](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=3)
- [ ] **Start SPI.** Use short jumpers. The firmware keeps CS high when idle and starts in mode 0 at 1 MHz. Type `status` on the [shell](../usb-schnittstellen.md#3-open-the-shell).

**Expected result:** `Sensor   id 0x7B` and `State    idle`. Any other ID: see [Sensor and wiring](../glossar-fehlersuche.md#sensor-and-wiring).

### Levels at rest

Measure against GND with USB plugged in while no recording runs. The levels follow from the firmware, SPI mode 0 and the datasheet. They were not measured on this bench.

| Signal | Adapter contact | Expected | If it differs |
| --- | --- | --- | --- |
| VDD | `JP1/1` | 3.3 V | `3V3` jumper open |
| VDDIO | `JP1/2` | 3.3 V | Second end of the split `3V3` wire open |
| CS | `JP2/19` | About 3.3 V | `D3` jumper open, or swapped with a neighbour |
| SCK | `JP2/20` | About 0 V | `D8` jumper swapped |
| MOSI, MISO | `JP2/21`, `JP2/22` | No fixed level | A multimeter cannot judge them. Check continuity without USB |
| INT1 | `JP2/14` | Low or open | Must not touch `3V3` |

## Axis directions

![Sensor board STEVAL-MKI208V1 from above with J1 at the top. The sensor sits in the middle, its pin 1 mark at the upper right. X points down, away from J1. Y points to the right. Z points out of the component side. A second view from the left edge shows J1 on the left, Z up and X to the right.](../assets/sensor-axes.svg)

*Outline, J1 and pin 1 mark after the photo in the [kit data brief, page 1](../referenz/pdf/DB_steval-mki208v1k.pdf#page=1). Directions from the [IIS3DWB datasheet, page 3, figure 1](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=3), confirmed by a tilt test.*

- **X** points away from J1, **Y** to the right when J1 is at the top, **Z** out of the component side.
- An axis that points **up** reads about +1000 mg at rest, one that points down about −1000 mg. The live view draws the board with the same directions.

**Check your mounting:** start a recording, type `sample` on the [shell](../usb-schnittstellen.md#3-open-the-shell) and compare:

| Position of the sensor board | About ±1000 mg on |
| --- | --- |
| Flat, components up | `z` positive |
| Flat, components down | `z` negative |
| Upright, J1 at the top | `x` negative |
| Upright, J1 at the bottom | `x` positive |
| Upright, right edge at the top | `y` positive |

The other two axes read near 0. The zero point of each axis can be off by 60 mg (typical, [accuracy](../firmware/erste-inbetriebnahme.md#5-sensor-accuracy)). Write the directions down with every recording: the file does not contain them.

<a id="i2c-test"></a>

## I²C register diagnostics

ST allows I²C only for single-axis operation and does not recommend it. Use it only to check registers: start the ESP32-S3 I²C controller at 100 kHz. Its master limit is 400 kHz. Disable the SPI outputs while using I²C. [IIS3DWB datasheet, pages 11 and 24](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=11) · [ESP-IDF I²C](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/peripherals/i2c.html)

| Adapter contact | I²C connection |
| --- | --- |
| `JP2/19` / CS | Tie to VDDIO |
| `JP2/22` / SA0 | GND → 7-bit address `0x6A`, VDDIO → `0x6B` |
| `JP2/21` / SDA | XIAO `D4` / `GPIO5`, with pull-up to 3.3 V |
| `JP2/20` / SCL | XIAO `D5` / `GPIO6`, with pull-up to 3.3 V |

For short leads, 4.7 kΩ per bus line is a starting point. Account for existing pull-ups and bus capacitance. ESP-IDF expects the 7-bit address. The ST C driver constants `0xD5` and `0xD7` are 8-bit values.

## Related pages

- [Wiring diagrams](anschlussbilder.md): the same connections as a picture
- [Troubleshooting, sensor and wiring](../glossar-fehlersuche.md#sensor-and-wiring): wrong ID, wrong values
- [Manufacturer references](../referenz/quellen.md): schematics and datasheets
