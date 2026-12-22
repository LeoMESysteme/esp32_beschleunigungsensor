# Wiring diagrams

[Project overview](../../README.md) · [Quickstart](../quickstart.md) · [XIAO pinout](xiao-esp32s3-pinout.md) · [Electrical checklist](verdrahtung.md) · [Manufacturer references](../referenz/quellen.md)

This page shows how the three boards of the bench setup are connected: the sensor board, the adapter and the XIAO. Six signals are enough. On the website you can select a wire and read both ends, its level and how to check it.

## Complete assembly

![Complete wiring view with STEVAL-MKI208V1 on the left, STEVAL-MKIGIBV2 in the middle and XIAO ESP32S3 on the right. The original J1 ribbon links the ST boards. Individual jumpers connect 3V3, GND, CS, SCK, MOSI and MISO. The dashed INT1 jumper is not used.](../assets/iis3dwb-xiao-wiring.svg)

*Pins from the firmware and the ST schematic. The XIAO is drawn with USB-C down, the adapter with its square pin 1 at the upper left.*

> [!WARNING] 3.3 V only
> Unplug USB before you change a wire. Never connect `VBUS` (5 V) to the sensor.

1. Place the three boards component-side up, turned as in the figure.
2. Plug the original ribbon cable into **J1 on both ST boards**. Align the key and the pin-1 markings at each connector.

   **Expected result:** the cable sits flat and the key fits without force.
3. Connect the six signals as drawn. Split the XIAO `3V3` connection to feed both `JP1/1` (VDD) and `JP1/2` (VDDIO).

   **Expected result:** seven contacts on the adapter are used: `JP1/1`, `JP1/2`, `JP2/13` and `JP2/19` to `JP2/22`.
4. Leave INT1, INT2 and VBUS open. The firmware reads the sensor FIFO every 4 ms and keeps the INT1 output off, so the dashed INT1 jumper (`D1`) is not needed. An existing one does no harm. [Why INT1 is off](../firmware/datenpfad-und-verarbeitung.md#why-int1-is-off)
5. Go through the [checklist](verdrahtung.md#checklist-before-the-first-spi-test) before you plug in USB.

   **Expected result:** after flashing, `status` on the shell shows `Sensor   id 0x7B`. If not, see [Sensor and wiring](../glossar-fehlersuche.md#sensor-and-wiring).

[Open the full-size wiring diagram](../assets/iis3dwb-xiao-wiring.svg)

## DIL24 adapter detail

For this detail view, rotate the adapter so its **square DIL pad 1 is at the lower left**. The top row is JP2, numbered 24 to 13 from left to right. The bottom row is JP1, numbered 1 to 12.

![Component-side view of the MKIGIBV2 with JP2 on top and JP1 below. The square pad marks pin 1.](../assets/mkigibv2-dil24.svg)

**J1 ribbon connectors.** In the kit photo, the blue sensor board's J1 pin 1 is at the upper right of the connector. The green adapter's J1 pin 1 is at the lower left. Use the actual markings and the connector key when plugging in the cable. DIL pin 1 belongs to JP1. [ST kit photo, page 1](../referenz/pdf/DB_steval-mki208v1k.pdf#page=1) · [ST schematic, sheet 1](../referenz/pdf/ST_STEVAL-MKI208V1K_Schaltplaene.pdf#page=1)

The [XIAO pinout](xiao-esp32s3-pinout.md) shows the XIAO with USB-C **up**, along with pad names and GPIO numbers. For continuity checks, use the [complete pin table](verdrahtung.md), which also lists the J1 ribbon contacts.

## Regenerate the diagrams

Run from the project root with Python 3.10 or later. The script uses the standard library.

```powershell
python scripts/generate_wiring_diagrams.py
python scripts/generate_wiring_diagrams.py --check
```

Edit `CONNECTIONS` in [the generator](../../scripts/generate_wiring_diagrams.py) to change a wire's pad, adapter pin or color. If a wire changes sides on a board, adjust its route in `overview()` and check the rendered diagram. Keep the wiring tables and C++ pin constants aligned with the new connections. The `--check` option reports generated files that are out of date.

## Related pages

- [Wiring and electrical checks](verdrahtung.md): pin table, checklist, unused contacts
- [XIAO pinout](xiao-esp32s3-pinout.md): all pads of the XIAO
- [Carrier Rev A](../../hardware/v1/README.md): the board that will replace this wiring
