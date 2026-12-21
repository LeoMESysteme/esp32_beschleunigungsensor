# ESP32-S3 with IIS3DWB

A vibration sensor node for machine and rail monitoring. A **Seeed XIAO ESP32S3** reads the **IIS3DWB** three-axis vibration sensor at 26.667 kHz, computes statistics and spectra on the device, learns the machine's normal behaviour and saves the learned limits in flash. It reports unusual events with raw data and streams measurements over USB or Wi-Fi to a PC or the CAN Edge gateway. The firmware runs on a bench setup with ST evaluation boards. A dedicated PCB, interval operation on battery and bearing diagnosis on the node are in design.

![Render of the V1 sensor node CAD draft in its enclosure: black carrier board with the XIAO ESP32S3 and its USB-C socket at the end wall, and the vibration daughterboard with the IIS3DWB stacked on top](hardware/v1/renders/photo-enclosure-open.jpg)

*V1 CAD draft of the sensor node in the GSV enclosure (Blender render, not yet manufactured). See [Hardware: V1 sensor node PCB](#hardware-v1-sensor-node-pcb).*

## Find your way

| I want to … | Go to |
| --- | --- |
| Set up a PC, wire the bench boards and record data | [Get started](#get-started) |
| Understand how the node detects faults, before and now | [How fault detection works](docs/fault-detection.md) · [Firmware and fault detection](#firmware-and-fault-detection) |
| See how the node will name a damaged bearing part | [Bearing diagnosis](#bearing-diagnosis) |
| Look at the dedicated sensor node PCB | [Hardware: V1 sensor node PCB](#hardware-v1-sensor-node-pcb) |
| Compare the node with competing products | [Competitor comparison](docs/competitor-comparison.md) |
| Read the studies, design notes and open decisions | [Research and design](#research-and-design) |
| Catch up on the latest work | [What changed on 2026-12-18](docs/research/2026-12-18-changes.md) · [Backlog](TODO.md) · [Changelog](CHANGELOG.md) |

## System overview

![Block diagram: the IIS3DWB sends 26.667 kHz XYZ data over SPI to the XIAO ESP32S3. The firmware captures FIFO blocks, resamples to 10 kHz, computes 1 s statistics and Welch spectra, and a monitor judges every window against a learned band. Flash keeps settings, presets and the band. Interval mode with bearing diagnosis is planned. Output goes over USB CDC to PC tools and over Wi-Fi TCP to the CAN Edge gateway; LoRa is planned.](docs/assets/system-overview.svg)

| Feature | Value |
| --- | --- |
| Firmware | C++ on ESP-IDF 6.0.2, 8 MB flash, two OTA slots |
| Sensor bus | 3.3 V, four-wire SPI, mode 0, INT1 unused |
| Sensor check | Read `WHO_AM_I` at `0x0F` over 1 MHz SPI. Expect `0x7B`. |
| Acquisition | 26.667 kHz XYZ, ±2 to ±16 g, 4 ms FIFO timeout |
| Processing | 10 kHz resampling, 1 s statistics, Welch spectra, baseline v2 stage A |
| Output | Binary frames v1 over USB CDC or TCP. The shell uses the second USB port. |
| Saved in flash | Settings, presets and learned limits |

## Get started

The bench setup uses the **STEVAL-MKI208V1** sensor board on the **STEVAL-MKIGIBV2** adapter, connected with the original ribbon cable. The XIAO connects to the adapter's DIL24 headers with six jumper wires.

1. [Set up the PC](docs/setup.md) with ESP-IDF 6.0.2. Once per computer, about 30 minutes.
2. [Connect the boards](docs/hardware/anschlussbilder.md) and [check the wiring](docs/hardware/verdrahtung.md). INT1 is not used. Pads: [XIAO pinout](docs/hardware/xiao-esp32s3-pinout.md).
3. [Record and verify 10 seconds](docs/quickstart.md), or [open the live view](docs/live-view.md) in the browser.

[![Wiring diagram showing the sensor board, ribbon cable, adapter, and XIAO jumpers](docs/assets/iis3dwb-xiao-wiring.svg)](docs/hardware/anschlussbilder.md)

**Quick start in short**

1. **Wire the boards** as shown above.
2. **Build and flash** in an ESP-IDF 6.0.2 shell: `idf.py build`, then `idf.py -p COM5 flash`. To reflash a running board, type `download` on the shell first ([quickstart, step 3b](docs/quickstart.md#3b-reflashing-after-the-first-flash)).
3. **Record and verify XYZ:** `python scripts/capture_xyz.py record COM12 smoke.xyz --seconds 10`. The numbered steps with expected results are in the [Quickstart](docs/quickstart.md).

**Having trouble?** [Troubleshooting and glossary](docs/glossar-fehlersuche.md) · [First sensor checks](docs/firmware/erste-inbetriebnahme.md)

## Firmware and fault detection

The firmware judges every 1 s window of nine channels (RMS, peak and kurtosis per axis) against a band it learned from the machine. A value beyond the band starts an event, and the node sends the raw data around it. This is **baseline v2 stage A**; its acceptance is still open, and a rule for recurring impacts of varying strength was decided on 2026-12-18 and waits for the firmware port.

**New to the project?** [How fault detection works](docs/fault-detection.md) explains every detection layer in plain words, from the old CAN Edge features to bearing diagnosis.

| Task | Guides |
| --- | --- |
| Connect and record | [USB and shell](docs/usb-schnittstellen.md) · [Wi-Fi and TCP](docs/wifi-tcp.md) · [GSVmulti](docs/firmware/gsvmulti.md) |
| Configure the node | [Pins and settings](docs/config.md) · [Deployment profiles](docs/firmware/einsatzprofile.md) |
| Follow a sample | [Firmware tour](docs/firmware-tour.md) · [Data path](docs/firmware/datenpfad-und-verarbeitung.md) · [Module structure](docs/firmware/modularitaet.md) |
| Understand fault detection | [Event detection](docs/firmware/ereigniserkennung.md) · [Baseline v2 design](docs/firmware/baseline-v2-design.md) · [Improving fault detection](docs/firmware/fehlererkennung-verbessern.md) |
| Check performance | [Firmware size and bench results](docs/firmware/ressourcen-und-optimierung.md) · [Optimisations](docs/firmware/optimierungen.md) · [Power estimates](docs/firmware/energiesparmodus-und-sleep.md) |

### Reading the firmware code

Follow one block of 64 XYZ samples from the sensor to the PC.

1. `app_main()` starts the tasks that run independently. The capture task reads the sensor, the data task sends measurements, the shell task answers commands, and the store task saves settings in flash. [main.cpp](main/main.cpp)
2. `capture::acquire()` reads a block from the sensor's FIFO (its built-in queue) into a ring buffer on the ESP. The ring buffer reuses its slots in order as the data task finishes reading them. [xyz_capture.cpp](main/xyz_capture.cpp)
3. Before handing the raw block to the data task, the capture task calls `processing::feed()` on it. This feeds the 10 kHz resampler, the statistics for each second, and the frequency spectrum. [processing.cpp](main/processing.cpp)
4. The monitor judges every 1 s window against its learned band and starts events. [monitor.cpp](main/monitor.cpp) · [Event detection](docs/firmware/ereigniserkennung.md)
5. `RawStream::next_frame()` picks the next packet for USB or TCP. For raw data, it reads the oldest ready block with `capture::front()`, copies it into an outgoing packet, and marks the slot reusable with `capture::pop()`. [data_stream.cpp](main/data_stream.cpp)

The [data path overview](docs/firmware/datenpfad-und-verarbeitung.md#1-overview) shows which task runs on which core and how the buffers connect them. To see the same path on the hardware, open the [firmware tour](docs/firmware-tour.md). It steps through boot, sensor setup, one block and the USB frame, and pins each source line to the wire it drives.

## Bearing diagnosis

The target application measures in intervals of 10 min to 1 h, sleeps in between, takes the shaft speed and the load as inputs and names the suspected bearing part on the node: outer race, inner race, rolling element or cage. This is **research and concept; nothing is in the firmware yet.**

![Processing steps of one window: speed pulses become a shaft angle, the acceleration becomes an envelope, is resampled at equal angle steps and turned into an order spectrum, which is scored at the four bearing orders and checked against pattern rules](docs/firmware/figures/order-analysis/pipeline.svg)

- **Method.** Order analysis: sample the envelope at equal shaft angle steps, so the bearing lines stay sharp while the speed varies. In a synthetic study it found simulated outer race, inner race and rolling element impacts of 0.02 g in every valid 10.65 s window, with no false alarm on bench noise. The decision rules must be revised for other bearing geometries before the firmware work.
- **Start here:** [Bearing diagnosis overview](docs/bearing-diagnosis.md) · [Explained with pictures](docs/firmware/order-analysis-explained.md)

| Topic | Pages |
| --- | --- |
| Method and results | [Order analysis design note](docs/firmware/order-analysis-design.md) · [Detection research with a real bearing fault](docs/research/detection-improvements.md) |
| Operating modes | [Interval mode and operating modes](docs/firmware/intervallbetrieb-und-betriebsarten.md) · [Power consumption and sleep](docs/firmware/energiesparmodus-und-sleep.md) |
| Battery life | [Interval energy budget](docs/firmware/interval-energy-budget.md) · [Explained with figures](docs/firmware/interval-energy-explained.md) |
| Demonstration | [Diagnosis demo with a 3D bearing](docs/diagnosis-demo.md) |

## Hardware: V1 sensor node PCB

The dedicated node consists of two boards: a **carrier** for the XIAO ESP32S3 with the Wio-SX1262 radio, a speed input, a load port and a debug UART, and a screw-mounted **vibration daughterboard** with the IIS3DWB. Both are KiCad 8.0.9 projects generated by scripts and designed for the GSV-32L4 enclosure. The node mounts to the stationary bearing housing of a machine shaft. The V1 draft is **not released for manufacture**; the V1.1 rework turns it into an orderable prototype.

![Render of the V1 assembly: the carrier board with the XIAO footprint and USB-C socket, and the vibration daughterboard stacked on top on the left](hardware/v1/renders/photo-assembly-front.jpg)

| Page | What it covers |
| --- | --- |
| [V1 CAD draft](hardware/v1/README.md) | The two boards, key specs, design files, renders, pin map and how to regenerate them |
| [Enclosure fit](hardware/v1/fit.md) | Static fit in the GSV enclosure and the 13 × 7 mm USB-C opening |
| [Verification](hardware/v1/verification/README.md) | Checks before a prototype: wiring against datasheets, circuit simulations, signal integrity and fit |
| [V1.1 rework plan](docs/todo/modular-sensor-pcb-v1.1.md) | Review findings, open decisions D1–D7 and the work packages up to the prototype |
| [Implementation plan](docs/todo/modular-sensor-pcb.md) · [Claude review](docs/todo/modular-sensor-pcb-review.md) | Requirements, working assumptions and the review checklist |
| [Competitor analysis](docs/research/competitor-analysis-sensor-node.md) | Competing nodes and what the board should add to beat them |
| [Bench wiring](docs/hardware/anschlussbilder.md) · [Electrical checks](docs/hardware/verdrahtung.md) | The ST evaluation board setup used today |

## Research and design

| Topic | Pages | Status |
| --- | --- | --- |
| Node concept | [Smart sensor node concept](docs/firmware/sensorknoten-konzept.md) · [Module structure](docs/firmware/modularitaet.md) | Stages 1–3 built, the rest proposed |
| Detection baseline | [Baseline v2 design](docs/firmware/baseline-v2-design.md) · [Compact learned set](docs/research/compact-learned-set.md) | Stage A built, B and C planned |
| Recurring impacts | [Impact threshold study](docs/firmware/impact-threshold-study.md) · [Explained](docs/firmware/impact-threshold-explained.md) | Option B decided, firmware port next |
| Fault detection research | [Recommendations](docs/firmware/fehlererkennung-verbessern.md) · [Research report](docs/research/detection-improvements.md) | Research |
| Node, gateway and server | [Detection architecture](docs/firmware/detection-architecture.md) · [Review](docs/research/detection-architecture-review.md) · [Research brief](docs/research/codex-brief-detection-architecture.md) | Open decision |
| Interval mode and bearing diagnosis | See [Bearing diagnosis](#bearing-diagnosis) | Concept and research |
| Product | [Competitor comparison](docs/competitor-comparison.md) · [Competitor analysis](docs/research/competitor-analysis-sensor-node.md) | Research |
| Daily overview | [What changed on 2026-12-18](docs/research/2026-12-18-changes.md) | Snapshot |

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
| `tools/research/` | Python prototypes behind the order analysis, impact threshold and interval energy studies |
| [`hardware/v1/`](hardware/v1/README.md) | V1 CAD draft of the carrier and vibration daughterboard: KiCad projects, renders, enclosure fit and generator scripts |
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
| [`docs/todo/`](docs/todo/modular-sensor-pcb-v1.1.md) | Board plans, the Claude review and the V1.1 rework plan |
| [`docs/referenz/`](docs/referenz/quellen.md) | Manufacturer schematics, datasheets and checksums |
| `scripts/generate_wiring_diagrams.py` | Pin data and SVG generation. [Regeneration instructions](docs/hardware/anschlussbilder.md#regenerate-the-diagrams) |

**Obsidian** · Open the project directory as a vault and start with this README.

Git excludes build output, the local `sdkconfig`, the Obsidian workspace and board notes under `docs/lokal/`.
