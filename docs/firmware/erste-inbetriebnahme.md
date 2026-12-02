# Firmware bring-up with ESP-IDF and C++

[Project overview](../../README.md) · [Wiring and electrical checks](../hardware/verdrahtung.md) · [Manufacturer references](../referenz/quellen.md)

## 1. Build, flash and open the console

Open an **ESP-IDF 6.0.2** shell and run these commands from the project directory. [ESP-IDF build system](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/build-system.html)

```powershell
idf.py --version
idf.py build
```

The shared `sdkconfig.defaults` selects the ESP32-S3 target and enables the native USB-Serial/JTAG console. A local `sdkconfig` can override these defaults. The firmware image is `build/esp32s3_iis3dwb.bin`. [ESP-IDF configuration](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/kconfig/project-configuration-guide.html) · [Native USB console](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/usb-serial-jtag-console.html#software-configuration)

Close any monitor already using the USB-Serial/JTAG port, then flash using the current port. Use `COM5` on the documented Windows setup.

```powershell
idf.py -p COM5 flash monitor
```

The firmware logs `ESP32-S3 + IIS3DWB, SPI 1000000 Hz` at startup. After a successful identity check it logs register readback and prints XYZ acceleration in mg.

## 2. Verify sensor identity

> [!IMPORTANT]
> In a single transaction, send **`8F 00`** with CS low across both bytes. The IIS3DWB returns **`0x7B` in the second RX byte**. The firmware proceeds with configuration after it reads this value.

| Parameter | Setting |
| --- | --- |
| XIAO wiring | CS `D3` / `GPIO4`, SCK `D8` / `GPIO7`, MISO `D9` / `GPIO8`, MOSI `D10` / `GPIO9`. [XIAO pinout](../hardware/xiao-esp32s3-pinout.md) |
| Host and transfer | `SPI2_HOST`, polling, `SPI_DMA_DISABLED` |
| SPI settings | Mode 0, 1 MHz, MSB first, hardware CS, `queue_size=1` |
| Transaction | 16 bits, full duplex, with zero extra command, address and dummy bits |
| Power-up delay | Allow at least 10 ms after the supply stabilizes. Account for RTOS tick rounding when selecting a delay. |

The firmware includes `driver/spi_master.h` from the `esp_driver_spi` component. It sets `sclk_io_num = 7`, `miso_io_num = 8` and `mosi_io_num = 9` for `spi_bus_initialize`, then sets `spics_io_num = 4` for `spi_bus_add_device`. The GPIO matrix routes SPI2 to these XIAO pads. Unused quad and octal data lines are set to `-1`. The entry point is `extern "C" void app_main()`. [ESP-IDF SPI Master](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/peripherals/spi_master.html) · [C++ in ESP-IDF](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/cplusplus.html)

Equivalent two-byte transaction using the ESP-IDF inline buffers:

```cpp
// spi is an initialized spi_device_handle_t.
spi_transaction_t transaction{};
transaction.flags = SPI_TRANS_USE_TXDATA | SPI_TRANS_USE_RXDATA;
transaction.length = 16;
transaction.tx_data[0] = 0x8F;
transaction.tx_data[1] = 0x00;

ESP_ERROR_CHECK(spi_device_polling_transmit(spi, &transaction));
const uint8_t who_am_i = transaction.rx_data[1];
```

`WHO_AM_I` is register `0x0F`. Bit 7 marks the read command, so the first byte on MOSI is `0x8F`. Discard the first RX byte. Confirm `0x7B` across several restarts. If the ID is `0x00`, `0xFF` or unstable, check the supply and pin order, then inspect SCK, MOSI, MISO and CS together. [IIS3DWB datasheet, pages 11–13 and 31](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=11) · [AN5444, page 20](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=20)

## 3. Check acceleration readings

1. **Check configuration readback.** The firmware enables Block Data Update (BDU) and automatic address increment with `CTRL3_C=0x44`. It sets `CTRL6_C=0x00` and `CTRL1_XL=0xA0` for XYZ, ±2 g and a nominal output data rate of 26.667 kHz. If adding a software reset, start it in power-down and wait for the reset bit to clear with a finite timeout. Trigger BOOT and reset separately. [AN5444, pages 8–10 and 20](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=8)
2. **Read back XYZ.** Wait for `XLDA` (bit 0 of `STATUS_REG`, `0x1E`) and read six bytes starting at `OUTX_L_A=0x28`. Each axis is a signed 16-bit little-endian value. BDU keeps each axis's low and high bytes together. Use the FIFO for coherent samples during continuous capture. [IIS3DWB register map](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=31)
3. **Check the response to gravity.** With default filtering (`FDS=0`, `LPF2_XL_EN=0`), allow 12 samples for settling. Typical sensitivity at ±2 g is 0.061 mg/LSB. Point one axis up and then down. Its reading should reverse between about +1 g and −1 g, depending on the axis convention. The other axes should be closer to zero. [AN5444, pages 8–10](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=8)

The firmware uses direct register access. If integrating the ST reference driver later, pin a documented revision, retain the BSD-3-Clause notice and compile `iis3dwb_reg.c` as C. Attach it to C++ with `stmdev_ctx_t`. Its SPI callbacks return `0` on success and a nonzero value on failure. Set transfer limits and timeouts. [ST reference driver](https://github.com/STMicroelectronics/iis3dwb-pid)

## 4. Plan continuous FIFO capture

| Quantity at 26.667 kHz | Design figure |
| --- | --- |
| Nominal FIFO capacity | 512 entries at 7 bytes each (1-byte tag, 6-byte XYZ payload) |
| Buffer time from empty | About 19.2 ms with acceleration-only entries |
| SPI payload including tags | About 187 kB/s (1.49 Mbit/s), before bus overhead |
| Initial FIFO test SPI rate | About 5 MHz after a successful 1 MHz identity check |
| Maximum sensor SPI frequency | 10 MHz per the datasheet |

- **Drain the FIFO.** Let INT1 notify a task at the FIFO watermark. The task reads SPI/DMA blocks, decodes tags and writes to a bounded ring buffer. Extra data types reduce the remaining time margin.
- **Record losses.** Count overruns, SPI errors, data gaps and sequence numbers. Emit binary batches. Track sample capture time separately from block arrival time.
- **Verify the sustained rate.** Check signal quality at higher clock rates and log a sustained run under the expected workload. Account for mounting, sample rate, filtering and decimation when taking spectral measurements. Keep SPI mode 0. For mode 3, ST limits the time that CS is low while SCK is high during FIFO reads to 25 µs. [AN5444, FIFO from page 22](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=22) · [IIS3DWB datasheet, SPI timing](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=8)
