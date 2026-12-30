# ESP32-S3 with IIS3DWB

A vibration sensor node for machine and rail monitoring. A **Seeed XIAO ESP32S3** reads the **IIS3DWB** three-axis vibration sensor at 26.667 kHz, computes statistics and spectra, learns the normal behaviour of the machine and reports unusual events with their raw data over USB or Wi-Fi. This works today on a bench setup with ST evaluation boards. A dedicated circuit board and battery operation are in design, and bearing diagnosis on the node is on trial.

![Carrier Rev A in the open enclosure with an external M8 sensor connection](hardware/v1/renders/photo-enclosure-open.jpg)

*Computer rendering of the planned sensor node in its enclosure. The board has not been manufactured. See [Hardware](#hardware-v1-sensor-node-pcb).*

## Find your way

| I want to … | Go to |
| --- | --- |
| **Use the bench node** | [Set up the PC](docs/setup.md) → [Connect the boards](docs/hardware/anschlussbilder.md) → [Quickstart](docs/quickstart.md) → [Live view](docs/live-view.md) |
| **Put the node on a machine** | [First day on a machine](docs/firmware/einsatzprofile.md#first-day-on-a-machine) → [Read an event](docs/firmware/ereigniserkennung.md#read-an-event) |
| **Fix a problem or look up a term** | [Troubleshooting](docs/glossar-fehlersuche.md#troubleshooting) · [Glossary](docs/glossar-fehlersuche.md#glossary) |
| **Understand the detection** | [How fault detection works](docs/fault-detection.md) → [Event detection](docs/firmware/ereigniserkennung.md) → [Bearing diagnosis](docs/bearing-diagnosis.md) |
| **Work on the firmware** | [Firmware tour](docs/firmware-tour.md) → [Data path](docs/firmware/datenpfad-und-verarbeitung.md) → [Module structure](docs/firmware/modularitaet.md) → [Development on several machines](#development-on-several-machines) |
| **Read the data in my own program** | [Recording to Excel, MATLAB or Python](docs/usb-schnittstellen.md#47-turn-a-recording-into-a-table) · [USB interfaces and frame format](docs/usb-schnittstellen.md) · [Wi-Fi and TCP](docs/wifi-tcp.md) |
| **Work on the circuit board** | [Carrier Rev A](hardware/v1/README.md) → [Verification](hardware/v1/verification/README.md) → [Enclosure fit](hardware/v1/fit.md) |
| **Judge the product** | [Competitor comparison](docs/competitor-comparison.md) · [Battery life explained](docs/firmware/interval-energy-explained.md) · [Operating modes](docs/firmware/intervallbetrieb-und-betriebsarten.md) |
| **Catch up on the latest work** | [Changelog](CHANGELOG.md) · [Backlog](TODO.md) · [What changed on 2026-12-18](docs/research/2026-12-18-changes.md) |

## System overview

![Block diagram of the node. The IIS3DWB sends 26,667 samples per second and axis over SPI to the XIAO ESP32S3. Core 1 captures blocks of 64 samples into a ring of 2048 blocks, resamples to 10 kHz, computes 1 s statistics and spectra, and a monitor compares every window with a learned band. The data task on core 0 sends frames over USB or Wi-Fi TCP to a program on the PC. Flash keeps settings and the band. Rule B, the bearing diagnosis on trial and the start without a PC are part of the firmware. Dashed boxes name what is compiled but not connected, and what is planned.](docs/assets/system-overview.svg)

*Data rates computed from the frame sizes. Solid boxes run on the node, dashed boxes do not.*

| Property | Value |
| --- | --- |
| Firmware | C++ on ESP-IDF 6.0.2, 8 MB flash with two firmware slots |
| Sensor bus | Four-wire SPI at 3.3 V, mode 0, 1 MHz for the first check and 5 MHz for the capture |
| Sensor check | Register `WHO_AM_I` (`0x0F`) must return `0x7B` |
| Acquisition | X, Y and Z at 26,667 Hz, 16 bits, ±2 to ±16 g. The firmware reads the sensor's FIFO every 4 ms, INT1 is not used |
| Processing | Resampling to 10 kHz, statistics per 1 s window, spectra by the Welch method, learned band (baseline v2 stage A) |
| Output | Binary frames v1 over USB or TCP, or text lines for GSVmulti. A second USB port carries the shell |
| Saved in flash | Settings, last preset, learned band, Wi-Fi credentials. No measurements |

## What works today

Status of the firmware in this repository on 2026-12-25.

| Function | Status | Evidence and limits |
| --- | --- | --- |
| Gap-free recording over USB, all raw data | **Works** | 1 h with 96 million samples per axis without an error, on the bench ([latency](docs/firmware/ressourcen-und-optimierung.md#3-latency)) |
| Values and events over Wi-Fi (monitoring) | **Works** | 1 h at 1,017 B/s on the bench ([Wi-Fi and TCP](docs/wifi-tcp.md#hardware-acceptance)) |
| All raw data over Wi-Fi (full rate) | **Works on a good link** | 1 h without a loss on 2026-12-24, stalls of up to about 4 s are bridged ([stability](docs/wifi-tcp.md#stability-at-full-rate)). A link that loses packets is not tested. For complete recordings use USB |
| Learned band and events | **Works, acceptance open** | Without rule B, false events on machines that knock regularly ([known limit](docs/firmware/baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength)). Not yet tested on a real machine |
| Settings and band survive a restart | **Works** | [Saved settings and band](docs/firmware/einsatzprofile.md#3-saved-settings-and-band) |
| Live view in the browser, recorder, GSVmulti | **Works** | [Live view](docs/live-view.md) · [Quickstart](docs/quickstart.md) · [GSVmulti](docs/firmware/gsvmulti.md) |
| Measuring without a connected program | **Works** | `acquisition start`, or at every boot with `acquisition autostart on` ([saved settings](docs/firmware/einsatzprofile.md#3-saved-settings-and-band)). Off by default: then the node measures and learns only while a program is connected |
| Rule for machines with recurring impacts | **Built, impacts not tested on the board** | Rule B, on in the preset `machine` ([firmware](docs/firmware/impact-rule-firmware.md), [explained](docs/firmware/impact-threshold-explained.md)). A node updated from older settings keeps it off until you set it |
| Input in the CAN Edge gateway | **Open pull request** in the CAN Edge repository | [Integration plan](docs/superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md) |
| Naming the damaged bearing part | **On trial** | Runs in the background after `bearing on` and changes no trigger ([firmware](docs/firmware/bearing-core.md#on-the-node-the-diagnosis-in-the-background)). On the node tested only with test pulses and without a damaged bearing. The method is research ([overview](docs/bearing-diagnosis.md)) |
| Interval mode with sleep, battery operation, updates over Wi-Fi | **Planned** | Battery life is computed, not measured ([energy budget](docs/firmware/interval-energy-budget.md)) |
| Circuit board Carrier Rev A | **Draft** | Passed the design checks, not manufactured ([carrier](hardware/v1/README.md)) |

## Get started

You need a Windows PC, the XIAO, the ST sensor board **STEVAL-MKI208V1** with its ribbon cable, the adapter **STEVAL-MKIGIBV2** and jumper wires.

1. [Set up the PC](docs/setup.md) with ESP-IDF 6.0.2. Once per computer, about 30 minutes.
2. [Connect the boards](docs/hardware/anschlussbilder.md): six signals at 3.3 V. The figure there shows every wire with both ends.
3. Follow the [Quickstart](docs/quickstart.md). It ends with a verified recording of 10 seconds.

For experienced users, in an [ESP-IDF shell](docs/setup.md#open-an-esp-idf-shell) with your own port numbers:

```powershell
idf.py build
idf.py -p COM5 flash
python scripts/capture_xyz.py record COM12 smoke.xyz --seconds 10
```

A board that already runs the firmware needs the shell command `download` first ([reflashing](docs/quickstart.md#3b-reflashing-after-the-first-flash)).

## Firmware and fault detection

The firmware judges every 1 s window of nine channels (RMS, peak and kurtosis of each axis) against a band it learned from the machine. A value beyond the band starts an event, and the node sends the raw data around it. [How fault detection works](docs/fault-detection.md) explains all layers in plain words.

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

The target application measures every 10 min to 1 h, sleeps in between, takes shaft speed and load as inputs and names the suspected bearing part: outer race, inner race, rolling element or cage. Interval mode and sleep are **planned**. The diagnosis itself is **on trial**: the firmware computes it in the background after the shell command `bearing on`. It is off after every start and changes no trigger. On the node it was tested only with test pulses and a sensor without a damaged bearing ([details](docs/firmware/bearing-core.md#on-the-node-the-diagnosis-in-the-background)).

![Processing steps of one window: speed pulses become a shaft angle, the acceleration becomes an envelope, is resampled at equal angle steps and turned into an order spectrum, which is scored at the four bearing orders and checked against pattern rules](docs/firmware/figures/order-analysis/pipeline.svg)

The method samples the envelope of the vibration at equal shaft angles, so the lines of a damaged part stay sharp while the speed varies. In simulation it finds weak impacts on the races and rolling elements. On public recordings of real damaged bearings it finds most race faults, misses most ball and cage faults and also suspects many healthy bearings. Our own sensor has not measured a damaged bearing in a machine yet.

| Topic | Pages |
| --- | --- |
| Start here | [Bearing diagnosis at a glance](docs/bearing-diagnosis.md) · [Explained with pictures](docs/firmware/order-analysis-explained.md) · [Demo with a 3D bearing](docs/diagnosis-demo.md) |
| Method and results | [Design note](docs/firmware/order-analysis-design.md) · [Real bearing data](docs/research/real-bearing-data.md) · [Improvements](docs/research/bearing-detection-improvements.md) · [Artificial damage in real recordings](docs/diagnostics/artificial-damage.md) |
| Bench tests with a shaker | [Guide](docs/diagnostics/shaker-replay.md) · [Results](docs/diagnostics/shaker-results.md) |
| Gateway | [Protocol with CAN Edge](docs/firmware/can-edge-protocol.md) · [Cycle result](docs/firmware/zyklusergebnis.md) |
| Operating modes | [Interval mode and operating modes](docs/firmware/intervallbetrieb-und-betriebsarten.md) · [Power consumption and sleep](docs/firmware/energiesparmodus-und-sleep.md) |
| Battery life | [Explained with figures](docs/firmware/interval-energy-explained.md) · [Energy budget](docs/firmware/interval-energy-budget.md) |

## Hardware: V1 sensor node PCB

The **Carrier Rev A** connects a XIAO ESP32S3 to a speed sensor and one external sensor head. Its M8 port serves either an IIS3DWB over SPI or a strain-gauge bridge, depending on assembly. It also has SD NAND, a battery input and a service UART. It is a draft and has not been manufactured. The board changes again after the decisions of 2026-12-21 ([backlog](TODO.md)).

![Carrier with M8 harness and separate speed and battery leads](hardware/v1/renders/photo-assembly-front.jpg)

| Page | What it covers |
| --- | --- |
| [Carrier Rev A](hardware/v1/README.md) | Variants, connectors, design files, renders, pin map |
| [Enclosure fit](hardware/v1/fit.md) | M8, USB-C and two cable entries in the reference enclosure |
| [Verification](hardware/v1/verification/README.md) | Checks of Rev A and earlier results |
| [V1.1 rework plan](docs/todo/modular-sensor-pcb-v1.1.md) | Decisions and findings of the earlier design with two boards |
| [Implementation plan](docs/todo/modular-sensor-pcb.md) · [Plan review](docs/todo/modular-sensor-pcb-review.md) | Requirements, working assumptions and the review checklist |
| [Bench wiring](docs/hardware/anschlussbilder.md) · [Electrical checks](docs/hardware/verdrahtung.md) | The setup with ST evaluation boards that is used today |

## Research and design

| Topic | Pages | Status |
| --- | --- | --- |
| Node concept | [Smart sensor node concept](docs/firmware/sensorknoten-konzept.md) · [Module structure](docs/firmware/modularitaet.md) | Stages 1 to 3 built, the rest proposed |
| Detection baseline | [Baseline v2 design](docs/firmware/baseline-v2-design.md) · [Compact learned set](docs/research/compact-learned-set.md) | Stage A built, B and C planned |
| Recurring impacts | [Impact threshold study](docs/firmware/impact-threshold-study.md) · [Explained](docs/firmware/impact-threshold-explained.md) | Rule B built, check with real impacts open |
| Fault detection research | [Recommendations](docs/firmware/fehlererkennung-verbessern.md) · [Research report](docs/research/detection-improvements.md) | Research |
| Node, gateway and server | [Detection architecture](docs/firmware/detection-architecture.md) · [Review](docs/research/detection-architecture-review.md) · [Research brief](docs/research/detection-architecture-brief.md) | Direction decided on 2026-12-21, details open |
| Product | [Competitor comparison](docs/competitor-comparison.md) · [Competitor analysis](docs/research/competitor-analysis-sensor-node.md) | Research |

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
| `scripts/generate_*.py` | Generators for the SVG figures in `docs/assets/` and the firmware tour. `generate_system_overview.py` and `generate_fault_places.py` take their numbers from the firmware sources, `generate_wiring_diagrams.py` holds the pin data ([instructions](docs/hardware/anschlussbilder.md#regenerate-the-diagrams)) |
| `tools/xyz-live.html` | Live view for the browser. See [Live view](docs/live-view.md) |
| `site/` | Generator of the documentation website. See [About this website](docs/website.md) |
| `tools/firmware-tour.html` | Interactive firmware tour. See [Firmware tour](docs/firmware-tour.md) |
| `tools/diagnosis-demo.html` | Bearing diagnosis demo with a 3D bearing for `bearing/1` cycle results. See [Diagnosis demo](docs/diagnosis-demo.md) |
| `tools/research/` | Python prototypes behind the order analysis, impact threshold and interval energy studies |
| [`hardware/v1/`](hardware/v1/README.md) | Rev A carrier and earlier vibration daughterboard, KiCad projects, renders, enclosure fit and generator scripts |
| `tests/` | Unit tests for the recorder and the reference models ([how to run them](docs/setup.md#check-that-it-works)). Browser tools: `node --test "tests/*.mjs"` (Node 22 or newer). All together: `scripts/check_tests.ps1` |
| `tools/energy-calculator.html` | Battery life for your own settings. See [Battery life explained](docs/firmware/interval-energy-explained.md) |
| `PRODUCT.md`, `DESIGN.md` | Design context for the live view |
| `sdkconfig.defaults` | Shared target, FreeRTOS and USB settings |
| `.clang-format` | C/C++ formatting rules checked by CI |
| `.forgejo/workflows/` | Forgejo Actions workflow for formatting and the firmware build |
| `.githooks/pre-push` | Runs `scripts/check.ps1` for the pushed commits |
| `scripts/check.ps1`, `scripts/setup.ps1` | Local check of formatting, firmware build and [all tests](docs/setup.md#tests-before-every-push), one-time setup per clone |
| [`CHANGELOG.md`](CHANGELOG.md) | Changes to the firmware and documentation |
| [`docs/hardware/`](docs/hardware/anschlussbilder.md) | Complete wiring diagram, pad diagrams and electrical checks |
| [`docs/`](docs/setup.md) | Setup, quickstart, USB interfaces, configuration, live view and troubleshooting |
| [`docs/firmware/`](docs/firmware/erste-inbetriebnahme.md) | Sensor bring-up, [data path](docs/firmware/datenpfad-und-verarbeitung.md), [event detection](docs/firmware/ereigniserkennung.md), [improving fault detection](docs/firmware/fehlererkennung-verbessern.md), [detection architecture](docs/firmware/detection-architecture.md), [resources](docs/firmware/ressourcen-und-optimierung.md), [optimisation catalogue](docs/firmware/optimierungen.md), [deployment profiles](docs/firmware/einsatzprofile.md), [modularity](docs/firmware/modularitaet.md), [GSVmulti](docs/firmware/gsvmulti.md), [smart sensor node concept](docs/firmware/sensorknoten-konzept.md) (draft) and [baseline v2 design](docs/firmware/baseline-v2-design.md) |
| [`docs/research/`](docs/research/detection-improvements.md), `scripts/research/` | Detection research report with figures, and the offline replays behind it |
| [`docs/todo/`](docs/todo/modular-sensor-pcb-v1.1.md) | Board plans, the plan review and the V1.1 rework plan |
| [`docs/referenz/`](docs/referenz/quellen.md) | Manufacturer schematics, datasheets and checksums |

**Obsidian** · Open the project directory as a vault and start with this README.

Git excludes build output, the local `sdkconfig`, the Obsidian workspace and board notes under `docs/lokal/`.
