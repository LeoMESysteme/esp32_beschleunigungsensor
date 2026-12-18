# ESP32-S3 with IIS3DWB

The **XIAO ESP32S3** records vibration on three axes, learns normal machine behaviour and saves the learned limits in flash. Stream measurements over USB or Wi-Fi.

## Start here

1. [Set up the PC](docs/setup.md) with ESP-IDF 6.0.2.
2. [Connect the boards](docs/hardware/anschlussbilder.md) and [check the wiring](docs/hardware/verdrahtung.md).
3. [Record and verify 10 seconds](docs/quickstart.md) or [open the live view](docs/live-view.md).

**Having trouble?** [Troubleshooting and glossary](docs/glossar-fehlersuche.md) · [First sensor checks](docs/firmware/erste-inbetriebnahme.md)

## Documentation

| Task | Guides |
| --- | --- |
| Connect and record | [USB and shell](docs/usb-schnittstellen.md) · [Wi-Fi and TCP](docs/wifi-tcp.md) · [GSVmulti](docs/firmware/gsvmulti.md) |
| Configure the node | [Pins and settings](docs/config.md) · [Deployment profiles](docs/firmware/einsatzprofile.md) |
| Follow a sample | [Firmware tour](docs/firmware-tour.md) · [Data path](docs/firmware/datenpfad-und-verarbeitung.md) · [Event detection](docs/firmware/ereigniserkennung.md) |
| Check performance | [Firmware size and bench results](docs/firmware/ressourcen-und-optimierung.md) · [Optimisations](docs/firmware/optimierungen.md) · [Power estimates](docs/firmware/energiesparmodus-und-sleep.md) |

### Design and research

- **Firmware** · [Module structure](docs/firmware/modularitaet.md) · [Baseline v2](docs/firmware/baseline-v2-design.md)
- **Fault detection** · [Recommendations](docs/firmware/fehlererkennung-verbessern.md) · [Research report](docs/research/detection-improvements.md)
- **Bearing diagnosis** · [Interval mode](docs/firmware/intervallbetrieb-und-betriebsarten.md) · [Diagnosis demo with a 3D bearing](docs/diagnosis-demo.md)
- **Node and gateway** · [Concept draft](docs/firmware/sensorknoten-konzept.md) · [Detection architecture](docs/firmware/detection-architecture.md) · [Research brief](docs/research/codex-brief-detection-architecture.md)

## Hardware and firmware

Connect the **STEVAL-MKI208V1** sensor board to the **STEVAL-MKIGIBV2** adapter with the original ribbon cable. The XIAO connects to the adapter’s DIL24 headers.

[![Wiring diagram showing the sensor board, ribbon cable, adapter, and XIAO jumpers](docs/assets/iis3dwb-xiao-wiring.svg)](docs/hardware/anschlussbilder.md)

| Feature | Value |
| --- | --- |
| Firmware | C++ on ESP-IDF 6.0.2, 8 MB flash, two OTA slots |
| Sensor bus | 3.3 V, four-wire SPI, mode 0, INT1 unused |
| Sensor check | Read `WHO_AM_I` at `0x0F` over 1 MHz SPI. Expect `0x7B`. |
| Acquisition | 26.667 kHz XYZ, ±2 to ±16 g, 4 ms FIFO timeout |
| Processing | 10 kHz resampling, 1 s statistics, Welch spectra, baseline v2 stage A |
| Output | Binary frames v1 over USB CDC or TCP. The shell uses the second USB port. |
| Saved in flash | Settings, presets and learned limits |

## Reading the firmware code

Follow one block of 64 XYZ samples from the sensor to the PC.

1. `app_main()` starts the tasks that run independently. The capture task reads the sensor, the data task sends measurements, the shell task answers commands, and the store task saves settings in flash. [main.cpp](main/main.cpp)
2. `capture::acquire()` reads a block from the sensor's FIFO (its built-in queue) into a ring buffer on the ESP. The ring buffer reuses its slots in order as the data task finishes reading them. [xyz_capture.cpp](main/xyz_capture.cpp)
3. Before handing the raw block to the data task, the capture task calls `processing::feed()` on it. This feeds the 10 kHz resampler, the statistics for each second, and the frequency spectrum. [processing.cpp](main/processing.cpp)
4. The monitor judges every 1 s window against its learned band and starts events. [monitor.cpp](main/monitor.cpp) · [Event detection](docs/firmware/ereigniserkennung.md)
5. `RawStream::next_frame()` picks the next packet for USB or TCP. For raw data, it reads the oldest ready block with `capture::front()`, copies it into an outgoing packet, and marks the slot reusable with `capture::pop()`. [data_stream.cpp](main/data_stream.cpp)

The diagram shows which task runs on which core and how the buffers connect them. [Data path overview](docs/firmware/datenpfad-und-verarbeitung.md#1-overview)

To see the same path on the hardware, open the [firmware tour](docs/firmware-tour.md). It steps through boot, sensor setup, one block and the USB frame, and pins each source line to the wire it drives.

## Quick start in short

1. **Wire the boards**. INT1 is not used. See the [wiring diagram](docs/hardware/anschlussbilder.md) and the [XIAO pinout](docs/hardware/xiao-esp32s3-pinout.md).
2. **Build and flash** in an ESP-IDF 6.0.2 shell: `idf.py build`, then `idf.py -p COM5 flash`. To reflash a running board, type `download` on the shell first ([quickstart, step 3b](docs/quickstart.md#3b-reflashing-after-the-first-flash)).
3. **Record and verify XYZ:** `python scripts/capture_xyz.py record COM12 smoke.xyz --seconds 10`. The numbered steps with expected results are in the [Quickstart](docs/quickstart.md).

## Development on several machines

Every `git push` checks formatting and builds exactly the pushed commits on the pushing machine. This replaces the Forgejo CI until a runner exists. A failed check stops the push.

**Requirements per machine:** Git for Windows and ESP-IDF **6.0.2** installed with the [Espressif Installation Manager (EIM)](https://docs.espressif.com/projects/idf-im-ui/en/latest/) including the `esp-clang` tool. Default install paths are found automatically.

**One-time setup per clone:**

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

The script enables the hook with `core.hooksPath` and runs the check once. Git does not enable hooks from a clone on its own, so each clone needs this step.

| Task | Command |
| --- | --- |
| Check the working tree manually | `powershell -ExecutionPolicy Bypass -File scripts\check.ps1` |
| Skip the check for one push | `git push --no-verify` |

The first push on a machine builds everything once in `.git/prepush-worktree` (about 2–3 minutes). Later pushes build incrementally in a few seconds. Parallel pushes wait for each other. The required ESP-IDF version comes from the image tag in [`.forgejo/workflows/build.yml`](.forgejo/workflows/build.yml), so hook and CI stay on the same version.

## Project layout

| Path | Contents |
| --- | --- |
| `main/` | C++ sensor driver, capture, processing, monitor, NVS store, presets and USB transport. See [modularity](docs/firmware/modularitaet.md) |
| `partitions.csv` | 8 MB flash layout: NVS, two OTA app slots, factory NVS and storage |
| `scripts/capture_xyz.py` | Windows recorder and offline verifier |
| `scripts/window_stats.py`, `scripts/events.py` | Reference models: statistics, spectra, band and events replayed from a recording |
| `scripts/check_usb_shell.py` | Simultaneous capture and shell test on Windows |
| `scripts/generate_*.py` | Generators for the SVG figures in `docs/assets/` and the firmware tour |
| `tools/xyz-live.html` | Live view for the browser. See [Live view](docs/live-view.md) |
| `tools/firmware-tour.html` | Interactive firmware tour. See [Firmware tour](docs/firmware-tour.md) |
| `tools/diagnosis-demo.html` | Bearing diagnosis demo with a 3D bearing for `bearing/1` cycle results. See [Diagnosis demo](docs/diagnosis-demo.md) |
| `tests/` | Unit tests for the recorder: `python -B -m unittest discover -s tests -v`. Browser tools: `node --test "tests/*.mjs"` (Node 21 or newer for the glob) |
| `PRODUCT.md`, `DESIGN.md` | Design context for the live view |
| `sdkconfig.defaults` | Shared target, FreeRTOS and USB settings |
| `.clang-format` | C/C++ formatting rules checked by CI |
| `.forgejo/workflows/` | Forgejo Actions workflow for formatting and the firmware build |
| `.githooks/pre-push` | Runs `scripts/check.ps1` for the pushed commits |
| `scripts/check.ps1`, `scripts/setup.ps1` | Local formatting and build check, one-time setup per clone |
| [`CHANGELOG.md`](CHANGELOG.md) | Changes to the firmware and documentation |
| [`docs/hardware/`](docs/hardware/anschlussbilder.md) | Complete wiring diagram, pad diagrams and electrical checks |
| [`docs/`](docs/setup.md) | Setup, quickstart, USB interfaces, configuration, live view and troubleshooting |
| [`docs/firmware/`](docs/firmware/erste-inbetriebnahme.md) | Sensor bring-up, [data path](docs/firmware/datenpfad-und-verarbeitung.md), [event detection](docs/firmware/ereigniserkennung.md), [improving fault detection](docs/firmware/fehlererkennung-verbessern.md), [detection architecture](docs/firmware/detection-architecture.md), [resources](docs/firmware/ressourcen-und-optimierung.md), [optimisation catalogue](docs/firmware/optimierungen.md), [deployment profiles](docs/firmware/einsatzprofile.md), [modularity](docs/firmware/modularitaet.md), [GSVmulti](docs/firmware/gsvmulti.md), [smart sensor node concept](docs/firmware/sensorknoten-konzept.md) (draft) and [baseline v2 design](docs/firmware/baseline-v2-design.md) |
| [`docs/research/`](docs/research/detection-improvements.md), `scripts/research/` | Detection research report with figures, and the offline replays behind it |
| [`docs/referenz/`](docs/referenz/quellen.md) | Manufacturer schematics, datasheets and checksums |
| `scripts/generate_wiring_diagrams.py` | Pin data and SVG generation. [Regeneration instructions](docs/hardware/anschlussbilder.md#regenerate-the-diagrams) |

**Obsidian** · Open the project directory as a vault and start with this README.

Git excludes build output, the local `sdkconfig`, the Obsidian workspace and board notes under `docs/lokal/`.
