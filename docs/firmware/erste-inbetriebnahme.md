# Firmware bring-up and full-rate XYZ capture

[Project overview](../../README.md) · [Wiring and electrical checks](../hardware/verdrahtung.md) · [Manufacturer references](../referenz/quellen.md)

## 1. Wire, build and flash

Wire the sensor for 3.3 V and SPI mode 0. For capture, connect **INT1 from JP2/14 to XIAO D1 / GPIO2**, with no pull-up. INT1 also selects the sensor's interface at power-up, so it must be low or open during power-up. [Wiring table](../hardware/verdrahtung.md)

Run these commands from the project directory in an **ESP-IDF 6.0.2** shell. The flash port is the ROM USB-Serial/JTAG device. COM5 is an example. If the running firmware already uses USB-OTG, hold **BOOT**, press **RESET**, release **BOOT**, then find the ROM port in Windows Device Manager.

~~~powershell
idf.py build
idf.py -p COM5 flash
~~~

After a manual BOOT + RESET, the ROM port can remain active after flashing. Press RESET with BOOT released, or run the following command against the ROM port to perform a full reset. [Espressif reset modes](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/esptool/advanced-options.html#reset-after-operation-after)

~~~powershell
python -m esptool --chip esp32s3 --port COM5 --before no-reset --after watchdog-reset flash-id
~~~

After the application starts, Windows enumerates two USB CDC ports. The first is the data port and the second is the shell. Windows assigns both COM numbers independently of the ROM port. Firmware logs are routed to UART0. A local `sdkconfig` from the earlier USB-Serial/JTAG console firmware can override the new defaults. Use a fresh project configuration or preserve your local settings before regenerating it. [ESP-IDF configuration](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-guides/kconfig/project-configuration-guide.html)

## 2. Verify sensor identity and acquisition

The firmware probes `WHO_AM_I` (`0x0F`) at **1 MHz**. With CS low, MOSI sends `8F 00` and the second RX byte should be **`0x7B`**. It checks the ID again at 5 MHz before configuring the accelerometer for XYZ, ±2 g, and nominal 26.667 kHz. A failed initialization is reported to the logger as a protocol error.

The FIFO batches only XYZ, with a threshold of 64 entries. Each burst starts at register `0x78` and reads 64 × 7 bytes using SPI DMA. The first byte of each entry contains the tag and the remaining six are the XYZ sample. The sensor task checks tag type, parity and time-slot sequence, and stops on a live or latched FIFO overrun. At full rate the FIFO covers about 19.2 ms from empty. [IIS3DWB register map](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=31) · [AN5444, FIFO burst reads](../referenz/pdf/ST_AN5444_IIS3DWB.pdf#page=35)

## 3. Record and verify on Windows

Install `pyserial==3.5` in the Python environment used for recording. ESP-IDF 6.0.2 typically includes this version. Replace COM12 with the application CDC port. A one-hour recording uses about 605 MB. Pick a fresh output filename for each run.

~~~powershell
python scripts/capture_xyz.py record COM12 smoke.xyz --seconds 10
python scripts/capture_xyz.py record COM12 development.xyz --seconds 300
python scripts/capture_xyz.py record COM12 endurance.xyz --seconds 3600
python scripts/capture_xyz.py verify endurance.xyz --min-seconds 3600
python -B -m unittest discover -s tests -v
~~~

The verifier checks CRCs, contiguous sample indices, the final sample count and elapsed device time. It also checks that the FIFO watermark interrupt was observed, the device reported no errors, and the measured rate agrees with the sensor-trim estimate within 1%. The hardware test evidence is a completed file plus the verifier's report. An interrupted or invalid file remains under its `.partial` name.

### XYZ1 recording format

In raw mode the ESP starts a recording as soon as a program opens the data port, once per connection. Closing the port stops it. The host can also send ASCII `START` and `STOP` terminated by LF. STOP ends acquisition at the last complete captured block. The ESP sends a framed stream with **Little Endian** integers. Each frame has the magic `XYZ1` (4 bytes), type (`u8`), payload length (`u16`), first sample index (`u64`), payload and CRC-32/ISO-HDLC over the header and payload (`u32`).

| Type | Payload in wire order |
| --- | --- |
| 1 · START | Range in g (`u8`), nominal rate in Hz (`u32`), signed `INTERNAL_FREQ_FINE` (`i8`) |
| 2 · DATA | 64 XYZ samples. X, Y and Z in `i16` raw counts |
| 3 · END | First and last block read time in ESP32 monotonic microseconds (`u64` each). Next are FIFO overrun, SPI/readout error, tag error, dropped-block, RAM ring high-water and INT1 counts (`u32` each). The header index is the final sample count. A fault may append up to 63 ASCII diagnostic bytes |
| 4 · ERROR | ASCII device error message |

First and last block times describe when those blocks were read. Use the sample index and the measured sample rate to reconstruct sample spacing. For measurements requiring a calibrated frequency scale, compare the actual sensor rate against a timed data-ready signal. [IIS3DWB datasheet, actual output data rate](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=25)

## 4. Monitor the capture on the shell port

In Device Manager, use the USB interface numbers to distinguish the ports. Interface `MI_00` carries measurement data and `MI_02` carries the shell. Open the shell with a terminal set to 115200 baud, 8N1 with no flow control. Enable local echo to see what you type.

~~~powershell
python -m serial.tools.miniterm COM10 115200 --eol CRLF --echo
~~~

The shell greets you when the port opens and shows the `iis3dwb>` prompt after every reply. Press Ctrl+] to leave miniterm.

| Command | Response |
| --- | --- |
| `help` | Available commands |
| `status` | Sensor ID, capture state, estimated sensor rate, counts and buffer occupancy |
| `sample` | The most recent captured XYZ triplet in mg |
| `mode` | Current mode |

Use the shell test to keep writing XYZ to disk while issuing status and sample commands and closing and reopening the terminal during capture. Substitute the current data and shell port numbers.

~~~powershell
python scripts/check_usb_shell.py COM11 COM10 shell-check.xyz --seconds 300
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

Mount the sensor rigidly and record its orientation and the calibration for each axis when absolute amplitude matters. Keep the unmodified counts and the measurement range with the recording. [IIS3DWB datasheet, table 3](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=5)
