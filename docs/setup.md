# Setup: install everything once

[Project overview](../README.md) · **Next:** [Quickstart](quickstart.md) · [USB interfaces](usb-schnittstellen.md) · [Troubleshooting](glossar-fehlersuche.md)

This page takes you from a fresh Windows PC to a working build environment. You do it once per computer. It takes about 30 minutes, most of it download time. At the end the firmware builds on your PC and the recorder is ready.

> [!NOTE] In short
>
> - Install Git for Windows and ESP-IDF **6.0.2** with the Espressif Installation Manager (EIM), including the `esp-clang` tool.
> - Clone the repository and run `scripts\setup.ps1` once. It ends with `setup: done`.
> - Activate ESP-IDF in every new PowerShell window before you use `idf.py`.

## What you need

| Item | Why | Notes |
| --- | --- | --- |
| Windows 10 or 11 | All scripts and instructions assume Windows and PowerShell | Linux and macOS are untested |
| Seeed Studio **XIAO ESP32S3** | The microcontroller board | Needs a USB-C **data** cable. Charge-only cables show no COM port. |
| **STEVAL-MKI208V1** + **STEVAL-MKIGIBV2** | The IIS3DWB sensor board and its adapter | Connected with the original ribbon cable |
| Jumper wires for six signals | Wiring between adapter and XIAO | 3V3 goes to two contacts, so it needs a split wire or a small breadboard. See the [wiring diagram](hardware/anschlussbilder.md) |
| Internet access | Installation, and the first build, which downloads three components | A company proxy can block it |
| Optional: Chrome or Edge | The [live view](live-view.md) in the browser | The recorder does not need it |
| Optional: multimeter | [Electrical checks](hardware/verdrahtung.md) of the wiring | Recommended for the first build |
| Optional: USB-UART adapter (3.3 V) | Only to read firmware log messages | See [reading logs](usb-schnittstellen.md#5-reading-the-firmware-logs) |

## Install the software

```mermaid
flowchart LR
    A[Git for Windows] --> B[Espressif Installation Manager]
    B --> C[ESP-IDF 6.0.2 + esp-clang]
    C --> D[Check pyserial]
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

   **Expected result:** `setup: pre-push check enabled …`, then `check: OK` and at the end `setup: done. Every git push now checks formatting, the firmware build and the tests.` The first run builds the firmware and takes about 2 to 3 minutes. The script finds ESP-IDF by itself, so a normal PowerShell window is enough.

## Open an ESP-IDF shell

A normal PowerShell window does not know the command `idf.py`. Activate ESP-IDF first. Run this in every new window before you use `idf.py`:

```powershell
. C:\Espressif\tools\Microsoft.v6.0.2.PowerShell_profile.ps1
idf.py --version
```

**Expected result:** `ESP-IDF v6.0.2`. The installer also puts a shortcut on the desktop (`IDF_v6.0.2_Powershell` on our PC) that opens such a window.

If PowerShell answers `running scripts is disabled on this system`, allow scripts for this window first:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
```

## Check that it works

| Check | Command | Expected result |
| --- | --- | --- |
| ESP-IDF version | `idf.py --version` | `ESP-IDF v6.0.2` |
| Formatting, build and all tests | `powershell -ExecutionPolicy Bypass -File scripts\check.ps1` | Ends with `check: OK` |
| Only the tests of pages, scripts and website | `powershell -ExecutionPolicy Bypass -File scripts\check_tests.ps1` | Ends with `check_tests: … tests passed` after about 30 s |
| Recorder | `python -B -m unittest discover -s tests -p "test_capture_xyz.py"` | `Ran 40 tests` and `OK` (2026-12-22) |

Run the commands in an ESP-IDF shell in the project folder.

**All Python tests** also cover the reference models and need `numpy` and `scipy`. Put them into an environment of their own, not into the one of ESP-IDF, which contains another package named `tests` and stops the full run with an import error. Create it once in an ESP-IDF shell:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install numpy scipy pyserial==3.5
.venv\Scripts\python -B -m unittest discover -s tests
```

**Expected result:** `OK` at the end, after more than 100 tests. Later test runs need only the last line. You need this environment to change the recorder, to work with the reference models, and for the full check below.

### Tests before every push

`git push` checks the formatting, builds the firmware and runs the C++ host tests. Then `scripts/check_tests.ps1` runs, side by side:

| Part | Needs | Without it |
| --- | --- | --- |
| Tests of the web pages (`tests/test_*.mjs`) | Node.js 22 or later | `NOT RUN` |
| Website (`site/build.ps1`) | Node.js 22 or later and the Python of KiCad 10 with Pillow, unless all pictures are already converted | `NOT RUN` |
| Operating the setup page (`tests/test_xyz_setup_page.mjs`) | Chrome or Edge, or a browser named in `XYZ_BROWSER` | `NOT RUN` |
| Python tests (`tests/test_*.py`) | `.venv` of this or the main checkout with `numpy`, `scipy` and `pyserial`, or a Python named in `XYZ_PYTHON` | `NOT RUN` |

- A failed test stops the push.
- A missing tool does not stop it, but the check then ends with `check: OK, but some tests did NOT RUN` and names them.
- Commits from before 2026-12-30 have no `check_tests.ps1`. They are checked as before.

## Common problems

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `idf.py` is not recognized | ESP-IDF not activated in this window | Run the activation line above |
| `setup.ps1` cannot find ESP-IDF | Installed outside the default paths or another version | Reinstall with EIM and choose **v6.0.2** |
| `git clone` asks for a password or fails | SSH key missing for the Forgejo server | Ask the project owner to register your key |
| Script is blocked from running | PowerShell execution policy | Use the full command with `-ExecutionPolicy Bypass` as shown |
| The first build cannot fetch components | No internet access or a proxy | Connect the PC and build again |

More help: [Build and flash](glossar-fehlersuche.md#build-and-flash) in the troubleshooting tables. Continue with the [Quickstart](quickstart.md).

## Related pages

- [Quickstart](quickstart.md): wire, flash and record the first 10 seconds
- [Development on several machines](../README.md#development-on-several-machines): the push check that `setup.ps1` enables
- [USB interfaces](usb-schnittstellen.md): the flash port, the data port and the shell port
- [Troubleshooting and glossary](glossar-fehlersuche.md): symptoms, causes and terms
