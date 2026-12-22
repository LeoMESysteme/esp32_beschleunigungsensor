# Firmware bring-up and full-rate XYZ capture

[Project overview](../../README.md) · [Quickstart](../quickstart.md) · [USB interfaces](../usb-schnittstellen.md) · [Wiring and electrical checks](../hardware/verdrahtung.md) · [Manufacturer references](../referenz/quellen.md)

> [!TIP]
> New here? The [Quickstart](../quickstart.md) is the guided path. This page keeps the technical details of the sensor bring-up, the recording commands and the accuracy figures.

## 1. Wire, build and flash

Wire the sensor for 3.3 V and SPI mode 0. The firmware does not use INT1. It can stay open, and an existing wire from JP2/14 to XIAO D1 / GPIO2 does no harm. ST requires INT1 to be low or open while the sensor powers up ([datasheet, page 4](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=4)). [Wiring table](../hardware/verdrahtung.md)

Run these commands from the project directory in an **ESP-IDF 6.0.2** shell. The flash port is the ROM USB-Serial/JTAG device. COM5 is an example. If the running firmware already uses USB-OTG, type `download` on the shell port, or hold **BOOT**, press **RESET**, release **BOOT**. Then find the ROM port in Windows Device Manager.

~~~powershell
idf.py build
idf.py -p COM5 flash
~~~

After `download` or a manual BOOT + RESET, the ROM port can remain active after flashing. Press RESET with BOOT released, or run the following command against the ROM port to perform a full reset. [Espressif reset modes](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/esptool/advanced-options.html#reset-after-operation-after)

~~~powershell
python -m esptool --chip esp32s3 --port COM5 --before no-reset --after watchdog-reset flash-id
~~~

After the application starts, Windows enumerates two USB CDC ports. The first is the data port and the second is the shell. Windows assigns both COM numbers independently of the ROM port. [How to tell the ports apart](../usb-schnittstellen.md#2-recognise-the-ports)

Firmware log messages are routed to UART0 and do not appear on USB. [How to read them](../usb-schnittstellen.md#5-reading-the-firmware-logs). A local `sdkconfig` from the earlier USB-Serial/JTAG console firmware can override the new defaults. [Delete it and rebuild](../config.md#the-local-sdkconfig-trap). [ESP-IDF configuration](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/kconfig/project-configuration-guide.html)

## 2. Verify sensor identity and acquisition

The firmware probes `WHO_AM_I` (`0x0F`) at **1 MHz**. With CS low, MOSI sends `8F 00` and the second RX byte should be **`0x7B`**. It checks the ID again at the capture clock (default 5 MHz) before configuring the accelerometer for XYZ at nominal 26.667 kHz and the selected range (`range`, default ±2 g). A failed initialization is reported to the logger as a protocol error.

The FIFO batches only XYZ, with a threshold of 64 entries. Each burst starts at register `0x78` and reads 64 × 7 bytes using SPI DMA. The first byte of each entry contains the tag and the remaining six are the XYZ sample. The sensor task checks tag type, parity and time-slot sequence, and stops on a live or latched FIFO overrun. At full rate the FIFO covers about 19.2 ms from empty. [IIS3DWB register map](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=31) · [AN5444, FIFO burst reads](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=35)

## 3. Record and verify on Windows

Install `pyserial==3.5` in the Python environment used for recording. ESP-IDF 6.0.2 typically includes this version. Replace COM12 with your data port. A one-hour recording in full rate takes about 720 MB, in monitoring about 3.6 MB (computed from the frame sizes). Pick a fresh output filename for each run.

~~~powershell
python scripts/capture_xyz.py record COM12 smoke.xyz --seconds 10
python scripts/capture_xyz.py record COM12 development.xyz --seconds 300
python scripts/capture_xyz.py record COM12 endurance.xyz --seconds 3600
python scripts/capture_xyz.py verify endurance.xyz --min-seconds 3600
~~~

The verifier checks CRCs, contiguous sample indices, the final sample count and elapsed device time. It also checks that the device reported FIFO reads and no errors, and the measured rate agrees with the sensor-trim estimate within 1%. The hardware test evidence is a completed file plus the verifier's report. An interrupted or invalid file remains under its `.partial` name. The [troubleshooting tables](../glossar-fehlersuche.md#recording-and-verification) list every message. The unit tests of the recorder are described under [Setup](../setup.md#check-that-it-works).

### Recording format

The recorder reads the binary frames (frame format v1) from the data port. Opening the data port starts a recording by itself, so never open it in a plain terminal. The frame layout, the INFO, RAW, STATS, SPECTRUM, STATUS and ERROR payloads and the conversion to mg are described in [USB interfaces, raw mode](../usb-schnittstellen.md#41-raw-mode-frame-format-v1). For measurements that need a calibrated frequency scale, compare the actual sensor rate against a timed data-ready signal. [IIS3DWB datasheet, actual output data rate](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=25)

## 4. Monitor the capture on the shell port

The shell shows the sensor ID, the capture state and the error counters while a recording runs. How to find the shell port, open it and which commands exist is described in [USB interfaces](../usb-schnittstellen.md#3-open-the-shell).

Use the shell test to keep writing XYZ to disk while issuing status and sample commands and closing and reopening the terminal during capture. Replace the example numbers with your data port (first argument) and shell port (second).

~~~powershell
python scripts/check_usb_shell.py COM12 COM10 shell-check.xyz --seconds 300
~~~

## 5. Sensor accuracy

ST DS12569 Rev. 8, table 3, uses 3.0 V and 25 °C as default test conditions. Its minimum and maximum figures are characterization results based on a limited sample size.

| Characteristic | ST specification |
| --- | --- |
| Zero-g offset | ±60 mg typical, −180 to +180 mg characterized |
| Sensitivity at ±2 g | 0.061 mg/LSB typical, ±2% characterized tolerance |
| Noise density with three axes enabled | 75 µg/√Hz typical on X and Y, 110 µg/√Hz typical on Z |
| Output data rate | 26,667 Hz nominal, ±1% typical and ±2% characterized accuracy |
| Signal bandwidth | 6.3 kHz typical at the 3 dB point |

Mount the sensor rigidly and record its [orientation](../hardware/verdrahtung.md#axis-directions) and the calibration for each axis when absolute amplitude matters. Keep the unmodified counts and the measurement range with the recording; the INFO frame of every recording carries the range. The other ranges have their own sensitivity and noise figures in the same table. [IIS3DWB datasheet, table 3](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=5)

## Related pages

- [Quickstart](../quickstart.md): the guided path with expected results
- [Data path](datenpfad-und-verarbeitung.md): what happens to a block after the sensor
- [Troubleshooting](../glossar-fehlersuche.md): symptoms, causes and fixes
