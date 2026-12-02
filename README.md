# ESP32-S3 with IIS3DWB

C++ firmware and wiring documentation for reading a three-axis IIS3DWB vibration sensor. The **STEVAL-MKI208V1** sensor board plugs into the **STEVAL-MKIGIBV2** adapter with its original ribbon cable. The **Seeed Studio XIAO ESP32S3** connects to the adapter's DIL24 headers.

[![Wiring diagram showing the sensor board, ribbon cable, adapter, and XIAO jumpers](docs/assets/iis3dwb-xiao-wiring.svg)](docs/hardware/anschlussbilder.md)

| Project status | Details |
| --- | --- |
| Firmware | ESP-IDF **6.0.2**, ESP32-S3 target, C++, USB-C CDC data and shell ports |
| Wiring | **3.3 V**, **4-wire SPI**, **mode 0** |
| First sensor check | Read `WHO_AM_I` (`0x0F`) at **1 MHz**. The expected value is **`0x7B`**. |
| Sample output | Binary XYZ raw samples at the full sensor rate. INT1 triggers FIFO reads. |

## Quick start

1. **Wire the boards.** Follow the [complete wiring diagram](docs/hardware/anschlussbilder.md) and [electrical checklist](docs/hardware/verdrahtung.md). The [XIAO pinout](docs/hardware/xiao-esp32s3-pinout.md) shows all edge pads.
2. **Build the firmware.** Run `idf.py build` from the project directory in an ESP-IDF 6.0.2 shell.
3. **Record and verify XYZ.** Follow [Firmware bring-up](docs/firmware/erste-inbetriebnahme.md) to connect INT1, flash and record the binary stream on Windows.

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

The first push on a machine builds everything once in `.git/prepush-worktree` (about 2–3 minutes). Later pushes build incrementally in a few seconds. The required ESP-IDF version comes from the image tag in [`.forgejo/workflows/build.yml`](.forgejo/workflows/build.yml), so hook and CI stay on the same version.

## Project layout

| Path | Contents |
| --- | --- |
| `main/` | C++ sensor driver, capture task and USB transport |
| `scripts/capture_xyz.py` | Windows recorder and offline verifier |
| `scripts/check_usb_shell.py` | Simultaneous capture and shell test on Windows |
| `sdkconfig.defaults` | Shared target, FreeRTOS and USB settings |
| `.clang-format` | C/C++ formatting rules checked by CI |
| `.forgejo/workflows/` | Forgejo Actions workflow for formatting and the firmware build |
| `.githooks/pre-push` | Runs `scripts/check.ps1` for the pushed commits |
| `scripts/check.ps1`, `scripts/setup.ps1` | Local formatting and build check, one-time setup per clone |
| [`CHANGELOG.md`](CHANGELOG.md) | Changes to the firmware and documentation |
| [`docs/hardware/`](docs/hardware/anschlussbilder.md) | Complete wiring diagram, pad diagrams and electrical checks |
| [`docs/firmware/`](docs/firmware/erste-inbetriebnahme.md) | Build, flash, register check and FIFO notes |
| [`docs/referenz/`](docs/referenz/quellen.md) | Manufacturer schematics, datasheets and checksums |
| `scripts/generate_wiring_diagrams.py` | Pin data and SVG generation. [Regeneration instructions](docs/hardware/anschlussbilder.md#regenerate-the-diagrams) |

> [!TIP]
> Open the project directory as an Obsidian vault and start with this README. The docs use relative Markdown links for navigation in the vault and the repository.

Git excludes build output, the local `sdkconfig`, the Obsidian workspace and board notes under `docs/lokal/`.
