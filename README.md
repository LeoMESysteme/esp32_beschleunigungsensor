# ESP32-S3 with IIS3DWB

C++ firmware and wiring documentation for reading a three-axis IIS3DWB vibration sensor. The **STEVAL-MKI208V1** sensor board plugs into the **STEVAL-MKIGIBV2** adapter with its original ribbon cable. The **Seeed Studio XIAO ESP32S3** connects to the adapter's DIL24 headers.

[![Wiring diagram showing the sensor board, ribbon cable, adapter, and XIAO jumpers](docs/assets/iis3dwb-xiao-wiring.svg)](docs/hardware/anschlussbilder.md)

| Project status | Details |
| --- | --- |
| Firmware | ESP-IDF **6.0.2**, ESP32-S3 target, C++, USB-C CDC data and shell ports, 8 MB flash with two OTA slots |
| Wiring | **3.3 V**, **4-wire SPI**, **mode 0**. INT1 is not used |
| First sensor check | Read `WHO_AM_I` (`0x0F`) at **1 MHz**. The expected value is **`0x7B`**. |
| Sample output | Binary frames (frame format v1): XYZ raw samples at the full sensor rate of 26.667 kHz, range ±2 to ±16 g. The firmware reads the sensor FIFO every 4 ms. |
| On-device processing | 10 kHz resampling, 1 s statistics, Welch spectra, a learned band with triggers and events (baseline v2 stage A) |
| Settings | Shell commands and presets. Settings and the learned band are saved in flash and survive a restart |

## Start here

New to the project? Read these pages in order.

```mermaid
flowchart LR
    A["1. Setup<br/>install tools"] --> B["2. Quickstart<br/>first recording"]
    B --> C["3. USB interfaces<br/>ports, shell, formats"]
    C --> D["4. Configuration<br/>change settings"]
    B -.-> E["Live view<br/>in the browser"]
    B -.-> F["Troubleshooting<br/>and glossary"]
    C -.-> G["Event detection<br/>band and triggers"]
    D -.-> H["Deployment profiles<br/>presets, saved settings"]
```

| I want to … | Read |
| --- | --- |
| Install everything on a new PC | [Setup](docs/setup.md) |
| Get a first verified recording in 10 minutes | [Quickstart](docs/quickstart.md) |
| Open the shell, read logs, understand the output formats | [USB interfaces](docs/usb-schnittstellen.md) |
| See the vibration live in the browser | [Live view](docs/live-view.md) |
| Send the data over Wi-Fi and TCP instead of USB | [Wi-Fi station and TCP data](docs/wifi-tcp.md) |
| Show values in GSVmulti | [GSVmulti](docs/firmware/gsvmulti.md) |
| Change pins, settings or the ESP-IDF version | [Configuration](docs/config.md) |
| Fix a problem or look up a term | [Troubleshooting and glossary](docs/glossar-fehlersuche.md) |
| Step through the firmware on a drawing of the bench, line by line | [Firmware tour](docs/firmware-tour.md) |
| Understand how data flows from the sensor to the PC: ring buffer, resampling, Welch spectrum, PSRAM | [Data path and processing](docs/firmware/datenpfad-und-verarbeitung.md) |
| Understand how the node learns a band and triggers events | [Event detection](docs/firmware/ereigniserkennung.md) and the [baseline v2 design](docs/firmware/baseline-v2-design.md) |
| Learn which fault-detection methods the research recommends and what the project adopts | [Improving fault detection](docs/firmware/fehlererkennung-verbessern.md) and the full [research report](docs/research/detection-improvements.md) |
| Follow the open question how node, gateway and server share detection without flooding the server with raw data | [Detection architecture](docs/firmware/detection-architecture.md) and the [research brief](docs/research/codex-brief-detection-architecture.md) |
| Understand load, latency and memory, and what to optimise | [Resources and optimisation](docs/firmware/ressourcen-und-optimierung.md) and the [optimisation catalogue](docs/firmware/optimierungen.md) |
| Set the node up for a machine or a rail vehicle, keep settings across restarts | [Deployment profiles](docs/firmware/einsatzprofile.md) |
| See how the firmware is structured and how to add a sensor | [Modularity](docs/firmware/modularitaet.md) |
| Wire the boards | [Wiring diagram](docs/hardware/anschlussbilder.md) and [electrical checklist](docs/hardware/verdrahtung.md) |
| Check the sensor bring-up, the recording commands and the sensor accuracy | [Firmware bring-up](docs/firmware/erste-inbetriebnahme.md) |
| Read the plan for the sensor node and the CAN Edge gateway | [Sensor node concept](docs/firmware/sensorknoten-konzept.md) (draft) |

## Reading the firmware code

Follow one block of 64 XYZ samples from the sensor to the PC.

1. `app_main()` starts the tasks that run independently. The capture task reads the sensor, the data task sends measurements, the shell task answers commands, and the store task saves settings in flash. [main.cpp](main/main.cpp)
2. `capture::acquire()` reads a block from the sensor's FIFO (its built-in queue) into a ring buffer on the ESP. The ring buffer reuses its slots in order as the data task finishes reading them. [xyz_capture.cpp](main/xyz_capture.cpp)
3. Before handing the raw block to the data task, the capture task calls `processing::feed()` on it. This feeds the 10 kHz resampler, the statistics for each second, and the frequency spectrum. [processing.cpp](main/processing.cpp)
4. The monitor judges every 1 s window against its learned band and starts events. [monitor.cpp](main/monitor.cpp) · [Event detection](docs/firmware/ereigniserkennung.md)
5. `RawStream::next_frame()` picks the next packet for USB. For raw data, it reads the oldest ready block with `capture::front()`, copies it into an outgoing packet, and marks the slot reusable with `capture::pop()`. [data_stream.cpp](main/data_stream.cpp)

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
| `tests/` | Unit tests for the recorder: `python -B -m unittest discover -s tests -v` |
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

> [!TIP]
> Open the project directory as an Obsidian vault and start with this README. The docs use relative Markdown links for navigation in the vault and the repository.

Git excludes build output, the local `sdkconfig`, the Obsidian workspace and board notes under `docs/lokal/`.
