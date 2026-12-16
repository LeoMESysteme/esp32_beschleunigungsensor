# Troubleshooting and glossary

[Project overview](../README.md) · [Setup](setup.md) · [Quickstart](quickstart.md) · [USB interfaces](usb-schnittstellen.md) · [Configuration](config.md)

Find your symptom in the table, try the fix and continue with the linked page. When unsure, run `status` in the [shell](usb-schnittstellen.md#3-open-the-shell) first. It shows the sensor ID and all error counters.

## Troubleshooting

### Build and flash

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `idf.py` is not recognized | ESP-IDF not activated | [Open an ESP-IDF shell](setup.md#open-an-esp-idf-shell) |
| Build stops with `-Werror` messages | Warnings are errors in this project | Fix the code warning. Do not disable the flag |
| `could not open port` or `PermissionError` | Another program holds the port | Close terminals, VS Code serial monitors and PuTTY |
| Flash port is missing | The running firmware occupies USB | Type `download` on the shell, or hold **BOOT**, tap **RESET**, release **BOOT**. See [reflashing](quickstart.md#3b-reflashing-after-the-first-flash) |
| The board stays in the ROM after flashing | The ROM port cannot start the application with a plain hard reset | Press **RESET**, or run the watchdog reset in [reflashing](quickstart.md#3b-reflashing-after-the-first-flash) |
| No COM port at all | Charge-only USB cable or defective port | Try another cable and port |
| Still the old behaviour after an update | Old local `sdkconfig` overrides the defaults | [Delete `sdkconfig`](config.md#the-local-sdkconfig-trap) and rebuild |
| `git push` is rejected by the hook | Formatting or build error found | Read the hook message, fix it, or run `scripts\check.ps1` |

### Ports and terminals

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Shell shows codes such as `␛[1m` or `←[36m` | Colours are on (`color on`) and the terminal does not process ANSI | Run `color off`, or start miniterm with `--filter direct`. See [open the shell](usb-schnittstellen.md#3-open-the-shell) |
| Only one COM port appears | Old firmware or old `sdkconfig` | Reflash and [reset the configuration](config.md#the-local-sdkconfig-trap) |
| Terminal shows unreadable characters | You opened the **data** port | Use the **shell** port (`MI_02`). See [recognise the ports](usb-schnittstellen.md#2-recognise-the-ports) |
| Shell is silent | Wrong port, or no greeting because the port was already open | Close and reopen the terminal. Check the port role |
| Typed text is invisible | Firmware older than the shell echo, and local echo is off | Flash current firmware, or add `--echo` to miniterm or enable local echo in PuTTY |
| Every typed character appears twice | The shell echoes and the terminal echoes locally too | Remove `--echo` from miniterm, or disable local echo in PuTTY |
| `busy close data port before switching` | A program has the data port open | Close it, then run `mode raw` or `mode gsvmulti` |
| `error select gsvmulti first` | `stream on` in `raw` mode | Run `mode gsvmulti` first |
| COM numbers changed | Another USB socket or hub | Look up the numbers again (Device Manager) |
| Range, mode or triggers are not the defaults after a restart or reflash | Settings are saved in flash | `store` shows them. `store forget` and a restart return to the defaults. See [runtime settings](config.md#runtime-settings) |

### Sensor and wiring

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| <a id="sensor-id-is-not-0x7b"></a>Sensor ID is not `0x7B` (shows `0x00` or `0xFF`) | Wiring, supply or pin order | Power off, check 3.3 V on VDD and VDDIO, CS/SCK/MISO/MOSI against the [pin table](hardware/verdrahtung.md), ribbon cable orientation |
| `sensor unavailable` or `State unavailable` | Sensor did not answer at start-up | Same as above. Also make sure INT1 is **low or open** while powering up |
| No sample counter increase, `FIFO stalled` in the verifier | Sensor stopped or lost its configuration | Check the supply and the SPI wiring, then press **RESET** on the XIAO |
| Values look wrong when the board lies still | Offset, tilt or range | Flat board: about +1000 mg on the vertical axis, near 0 on the others. The zero-g offset can be ±60 mg typical. Check the range with `range`; tools that ignore the INFO gain show wrong values at ±4 g and above |

### Recording and verification

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `Output already exists` | The recorder never overwrites | Use a new file name |
| File ends in `.partial` | The recording failed or was interrupted | Read the error message. The file is not valid |
| `No FIFO reads` | The firmware read no FIFO block | Check `status` on the shell port. Firmware before the INT1 fix reported INT1 interrupts here instead |
| `FIFO overrun`, `dropped blocks` | PC or USB too slow, or a hub in the way | Short cable directly at the PC, close heavy programs |
| `Sample rate ... differs` | Capture too short or disturbed | Record at least 10 s and repeat |
| `Capture incomplete: timed out` | Device stopped sending | Check the cable, run `status`, restart the XIAO |
| No events, or events all the time | Still learning, or the band does not fit the machine | Run `events` and `baseline` on the shell. See [event detection](firmware/ereigniserkennung.md) |

## Glossary

| Term | Meaning |
| --- | --- |
| **IIS3DWB** | A 3-axis vibration sensor from STMicroelectronics with a bandwidth of about 6 kHz |
| **STEVAL-MKI208V1 / MKIGIBV2** | The sensor evaluation board and its adapter board. The adapter is the connection point for the wires |
| **XIAO ESP32S3** | The small microcontroller board that reads the sensor |
| **ESP-IDF** | Espressif's software kit for ESP32 chips. This project uses version 6.0.2 |
| **SPI** | A 4-wire connection between XIAO and sensor: CS, SCK, MISO, MOSI |
| **CS** | Chip select. Pulled low to talk to the sensor |
| **INT1** | An output of the sensor that can signal "the FIFO is filled". The firmware keeps it off and checks the FIFO every 4 ms instead |
| **FIFO** | A queue in the sensor where samples wait to be read in blocks |
| **WHO_AM_I** | A sensor register holding a fixed ID. It reads `0x7B` for the IIS3DWB, so it proves the wiring works |
| **CDC / COM port** | A USB device that looks like a serial port to Windows |
| **Data port / shell port** | The two COM ports of the XIAO. See [USB interfaces](usb-schnittstellen.md) |
| **UART0** | A serial connection on two pads that carries the firmware log messages |
| **Frame format v1** | The binary format of the measurement stream, modelled on the GSV-32 protocol. Frames start with `0xAA` and end with `0x85` |
| **Spectrum** | Amplitude per frequency. The XIAO averages it over an interval set with `spectrum <s>` |
| **Window** | One second of the 10 kHz signal. The XIAO computes mean, RMS, peak and kurtosis per window |
| **Band** | The normal range of a window value, learned per channel. Values far outside it start an **event**. See [event detection](firmware/ereigniserkennung.md) |
| **Event** | A stretch of unusual vibration, reported with EVENT frames and 10 kHz raw data from before the trigger |
| **Preset** | A named set of range, trigger and spectrum settings for a mounting position. See [deployment profiles](firmware/einsatzprofile.md) |
| **NVS** | Non-volatile storage: a flash partition where the XIAO keeps its settings and the learned band |
| **PSRAM** | 8 MB of extra RAM on the XIAO for large buffers and, since 2026-12-11, the firmware code |
| **GSVmulti** | A measurement program that displays values from the 10 Hz text stream |
| **Raw count** | The unprocessed sensor number. At ±2 g multiply by 0.061 to get mg; the factor doubles with every range step ([conversion](usb-schnittstellen.md#41-raw-mode-frame-format-v1)) |
| **Range** | The full scale of the sensor: ±2, 4, 8 or 16 g, set with `range` |
| **mg** | Milli-g. 1000 mg is Earth's gravity, the pull on a board lying still |
| **Sample rate** | Measurements per second. 26,667 Hz here |
| **CRC** | A checksum, CRC-16/MODBUS here. A wrong CRC means a damaged frame |
| **Sequence** | A frame counter from 0 per session. A gap means a lost frame |
| **Sample index** | A counter from 0. A gap means lost samples |
| **ROM / flash port** | The USB port of the chip's boot loader used for flashing |
| **Forgejo** | The project's Git server |
