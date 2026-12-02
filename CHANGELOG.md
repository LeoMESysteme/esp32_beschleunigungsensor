# Changelog

Notable firmware and documentation changes. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and version numbers follow [Semantic Versioning](https://semver.org/). Releases use Git tags of the form `vX.Y.Z`.

## [Unreleased]

### Added

- Full-rate IIS3DWB XYZ acquisition with a FIFO watermark interrupt, SPI DMA and a buffered USB CDC data stream.
- Windows recorder and offline verifier for the XYZ1 binary format, including sensor configuration and acquisition counters.
- A second USB CDC interface for the monitoring shell and a Windows test that exercises it during a raw recording.
- The raw data port starts a recording automatically when a program opens it.
- Shell greeting, prompt, command table, multi-line status and ANSI colours for terminal use.
- Offline live view `tools/xyz-live.html` for Chrome, Edge and Firefox. It reads the XYZ1 stream over Web Serial and shows board tilt in 3D, spectrum, waterfall, three-axis signal and stream health. It can record `.xyz` files for `capture_xyz.py verify` and includes a labelled simulator.
- `PRODUCT.md`, `DESIGN.md` and `.impeccable/` design context for the live view.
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
