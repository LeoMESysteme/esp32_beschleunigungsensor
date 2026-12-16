# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Firmware: C++ on ESP-IDF 6.0.2 for the Seeed XIAO ESP32S3. Host tools: Python (`scripts/capture_xyz.py`) and static HTML pages (`tools/xyz-live.html`, `tools/xyz-setup.html`) with no framework and no external dependencies. `scripts/build_xyz_setup.py` joins the setup page from its sources.

## Users

Internal firmware and hardware developers. They bring up and check the IIS3DWB vibration sensor (STEVAL-MKI208V1 on the STEVAL-MKIGIBV2 adapter) at their own desk or lab bench, connected to a XIAO ESP32S3 over USB. The live view is a development tool, not a customer-facing product.

## Product Purpose

Read the IIS3DWB over SPI at its full output data rate (nominal 26,667 Hz, three axes, ±2 g) and move every sample to a PC over USB. Success means a gap-free full-rate XYZ stream that can be proven: contiguous sample indices, valid CRCs, no FIFO overruns or dropped blocks, and a measured rate that matches the sensor trim, as checked by the `capture_xyz.py verify` step.

## Operating Context

- The developer flashes the firmware through the ROM USB port, then uses the application's USB CDC data port. Windows lists a second CDC port for the text status shell.
- The host sends `START` and `STOP`. The device answers with binary frames of format v1 (GSV-32 style): INFO, RAW blocks of 64 samples, STATS every second, SPECTRUM per interval, a final STATUS with the device report, or ERROR. The format is documented in `docs/usb-schnittstellen.md`.
- Recordings are `.xyz` files checked with `scripts/capture_xyz.py verify`. A one-hour recording is about 605 MB.
- The live view shows the stream as it arrives: tilt from gravity on a 3D model of the board, spectrum, waterfall, three-axis signal, per-axis statistics and stream health, plus optional recording of a session.
- Work happens in daylight at a desk monitor, often for long stretches during bring-up.

## Capabilities and Constraints

- The live view must handle the full rate on the main thread of a normal PC browser without dropping data.
- The live view stays a single offline HTML file: no CDN, no build step, works without internet in the lab.
- UI text, documentation and code comments are in English.
- Supported browsers are current desktop Chrome, Edge and Firefox, because the page depends on Web Serial. Firefox is the team's default browser, so rendering performance is checked there too.
- The page includes a clearly labelled simulator so the views can be checked without hardware. Simulated data must never be presented as a measurement.
- Axis directions on the STEVAL-MKI208V1 come from the datasheet pin 1 mark and the kit photo: with J1 at the top and the components up, +X points away from J1, +Y points right and +Z points out of the component side. The live view uses this mapping, and a tilt test on hardware confirmed it.

## Evidence on Hand

- Manufacturer references in `docs/referenz/pdf/`: IIS3DWB datasheet, AN5444, ST schematics and bill of materials, XIAO schematic.
- Wiring and pinout docs in `docs/hardware/`.
- No real-machine recordings or measurement results are in the repository yet. Do not invent sample measurements, accuracy figures beyond the datasheet, or customer use.

## Product Principles

1. Prove completeness before interpreting data: stream health (rate, CRC, gaps, device report) is always visible next to the analysis.
2. Keep the raw counts and the recording format honest; any view or file must be traceable to the device's own frames.
3. Full rate is the baseline, not a mode; features must not cost samples.
4. Tools stay lightweight and offline so they run on any lab PC without setup.
