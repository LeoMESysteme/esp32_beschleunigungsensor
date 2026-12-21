# Setup: install everything once

[Project overview](../README.md) · **Next:** [Quickstart](quickstart.md) · [USB interfaces](usb-schnittstellen.md) · [Troubleshooting](glossar-fehlersuche.md)

This page takes you from a fresh Windows PC to a working build environment.

> [!NOTE]
> **In short**
>
> - Do it once per computer. It takes about 30 minutes, most of it download time.
> - Install Git for Windows and ESP-IDF **6.0.2** with the Espressif Installation Manager (EIM), including the `esp-clang` tool.
> - Clone the repository and run `scripts\setup.ps1` once. It ends with `setup: done`.
> - Activate ESP-IDF in every new PowerShell window before you use `idf.py`.

## What you need

| Item | Why | Notes |
| --- | --- | --- |
| Windows 10 or 11 | All scripts and instructions assume Windows and PowerShell | Linux and macOS are untested |
| Seeed Studio **XIAO ESP32S3** | The microcontroller board | Needs a USB-C **data** cable. Charge-only cables show no COM port. |
| **STEVAL-MKI208V1** + **STEVAL-MKIGIBV2** | The IIS3DWB sensor board and its adapter | Connected with the original ribbon cable |
| 6 jumper wires | Wiring between adapter and XIAO | See the [wiring diagram](hardware/anschlussbilder.md) |
| Optional: USB-UART adapter (3.3 V) | Only to read firmware log messages | See [reading logs](usb-schnittstellen.md#5-reading-the-firmware-logs) |

## Install the software

```mermaid
flowchart LR
    A[Git for Windows] --> B[Espressif Installation Manager]
    B --> C[ESP-IDF 6.0.2 + esp-clang]
    C --> D[Python packages]
    D --> E[Clone the repository]
    E --> F[scripts/setup.ps1]
    F --> G[Ready]
```

1. **Git for Windows.** Install it from <https://git-scm.com/download/win> with the default options.
2. **ESP-IDF 6.0.2 with the Espressif Installation Manager (EIM).** Get EIM from the [Espressif documentation](https://docs.espressif.com/projects/idf-im-ui/en/latest/). In the installer choose:
   - ESP-IDF version **v6.0.2** (the project is only tested with this version)
   - target **ESP32-S3**
   - the tool **esp-clang** (needed for the formatting check)

   The default install paths (`C:\esp\v6.0.2\esp-idf` and `C:\Espressif\tools`) are found automatically by the project scripts.
3. **Python packages.** ESP-IDF brings its own Python environment, and `pyserial` is normally included. Check it from an ESP-IDF shell (see below):

   ```powershell
   python -c "import serial; print(serial.VERSION)"
   ```

   The expected output is `3.5`. If the import fails, run `python -m pip install pyserial==3.5`.
4. **Clone the repository** and open a PowerShell window in it:

   ```powershell
   git clone ssh://git@ds1515.me-systeme.de:2222/l.hentschke/esp32_beschleunigungsensor.git esp32-s3_stevalmki_project
   cd esp32-s3_stevalmki_project
   ```

   Git needs your SSH key for this server. Ask the project owner if you have no access yet.
5. **Run the one-time setup script.** It switches on the push check and tests the toolchain:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
   ```

   The script ends with `setup: done`. The first run builds the firmware once and takes about 2–3 minutes.

## Open an ESP-IDF shell

A normal PowerShell window does not know the command `idf.py`. Activate ESP-IDF first. Run this in every new window before you use `idf.py`:

```powershell
. C:\Espressif\tools\Microsoft.v6.0.2.PowerShell_profile.ps1
idf.py --version
```

The expected output is `ESP-IDF v6.0.2`. EIM also creates an "ESP-IDF 6.0.2 PowerShell" shortcut in the Start menu that does the same.

## Check that it works

| Check | Command | Expected result |
| --- | --- | --- |
| ESP-IDF version | `idf.py --version` | `ESP-IDF v6.0.2` |
| Formatting and build | `powershell -ExecutionPolicy Bypass -File scripts\check.ps1` | Ends without errors |
| Unit tests for the recorder | `python -B -m unittest discover -s tests -v` | `OK` |

## Common problems

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `idf.py` is not recognized | ESP-IDF not activated in this window | Run the activation line above |
| `setup.ps1` cannot find ESP-IDF | Installed outside the default paths or another version | Reinstall with EIM and choose **v6.0.2** |
| `git clone` asks for a password or fails | SSH key missing for the Forgejo server | Ask the project owner to register your key |
| Script is blocked from running | PowerShell execution policy | Use the full command with `-ExecutionPolicy Bypass` as shown |

More help: [Troubleshooting](glossar-fehlersuche.md). Continue with the [Quickstart](quickstart.md).

## Related pages

- [Quickstart](quickstart.md): wire, flash and record the first 10 seconds
- [Development on several machines](../README.md#development-on-several-machines): the push check that `setup.ps1` enables
- [USB interfaces](usb-schnittstellen.md): the flash port, the data port and the shell port
- [Troubleshooting and glossary](glossar-fehlersuche.md): symptoms, causes and terms
