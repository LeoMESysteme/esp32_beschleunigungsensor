# Changelog

Notable firmware and documentation changes. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and version numbers follow [Semantic Versioning](https://semver.org/). Releases use Git tags of the form `vX.Y.Z`.

## [Unreleased]

### Added

- Initial sensor access using SPI2 in mode 0 at 1 MHz. The firmware checks `WHO_AM_I` (`0x7B`), configures ±2 g at 26.667 kHz and prints XYZ values in mg over USB-Serial/JTAG.
- Seeed XIAO ESP32S3 pinout and the manufacturer schematic.
- Complete sensor-to-XIAO wiring diagram and a Python generator for all three wiring SVGs.
- `.clang-format` for clang-format 20, with four-space indentation and function braces on a separate line.
- Forgejo Actions workflow to check formatting and run `idf.py build` in `espressif/idf:v6.0.2`.
- Local pre-push check (`.githooks/pre-push`, `scripts/check.ps1`, `scripts/setup.ps1`) that checks formatting and builds the pushed commits until a Forgejo runner exists.

### Changed

- Switched the wiring documentation from the ESP32-S3-DevKitC-1 to the XIAO ESP32S3.
- Translated the project documentation, diagram labels and code comments to English.

## Baseline – 2026-12-02

### Added

- ESP-IDF 6.0.2 project scaffold for the ESP32-S3 with a C++ entry point and native USB console.
- STEVAL-MKI208V1 and STEVAL-MKIGIBV2 wiring documentation, manufacturer references and checksums.
