# Seeed Studio XIAO ESP32S3 pinout

[Project overview](../../README.md) · [Quickstart](../quickstart.md) · [Complete wiring diagram](anschlussbilder.md) · [Electrical checklist](verdrahtung.md)

This page shows all pads of the XIAO ESP32S3 with their GPIO numbers and marks the ones that the bench setup uses. The pad name is printed on the board, the GPIO number is what the firmware needs.

## XIAO top view

Hold the XIAO with the **component side toward you and the USB-C port at the top**. Pads `D0` through `D6` are on the left. The right side starts with `VBUS`, `GND` and `3V3` from the top. The diagram shows all 14 edge pads and labels the jumpers for the MKIGIBV2. [Seeed Studio · XIAO ESP32-S3 pin map](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/#hardware-overview)

![Top view of the XIAO ESP32S3. D3 is CS, D8 is SCK, D9 is MISO, D10 is MOSI and D1 is INT1, which is not used. 3V3 and GND are below VBUS on the right.](../assets/xiao-esp32s3-pinout.svg)

[Open the full-size pinout](../assets/xiao-esp32s3-pinout.svg)

## Connect to the MKIGIBV2

| XIAO pad | GPIO in ESP-IDF | MKIGIBV2 DIL24 | Signal |
| --- | --- | --- | --- |
| `3V3` | — | **`JP1/1` and `JP1/2`** | VDD and VDDIO |
| `GND` | — | `JP2/13` | Ground |
| `D3` | `GPIO4` | `JP2/19` | CS, active low |
| `D8` | `GPIO7` | `JP2/20` | SCK |
| `D9` | `GPIO8` | `JP2/22` | MISO, sensor → XIAO |
| `D10` | `GPIO9` | `JP2/21` | MOSI, XIAO → sensor |
| `D1` | `GPIO2` | `JP2/14` | INT1, not used, may stay open |

> [!WARNING]
> With the XIAO powered over USB, connect **`3V3`** to both sensor supply inputs. Leave the 5 V `VBUS` pad disconnected from the sensor. Leave INT1 and INT2 open for the first SPI test.

ESP-IDF takes the **chip GPIO number**. For example, XIAO pad `D8` is GPIO7, so set `spi_bus_config_t.sclk_io_num` to `7`. This project uses `D3` for chip select. [ESP-IDF · GPIO Matrix](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/peripherals/spi_master.html#gpio-matrix-and-io-mux)

**Other pads with a fixed use:** `D6` and `D7` carry the [firmware log](../usb-schnittstellen.md#5-reading-the-firmware-logs) (UART0). GPIO19 and GPIO20 are the USB port and are not on an edge pad. Carrier Rev A uses more pads, see its [pin map](../../hardware/v1/README.md#mcu-pin-map).

## Related pages

- [Wiring diagrams](anschlussbilder.md): the XIAO with adapter and sensor board. The XIAO is drawn there with USB-C down
- [Wiring and electrical checks](verdrahtung.md): the complete pin table
- [Configuration](../config.md): where the pins are set in the firmware
