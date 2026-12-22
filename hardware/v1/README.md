# V1 sensor node · Carrier Rev A

[Project](../../README.md) · [Schematic PDF](carrier/carrier.pdf) · [BOM](carrier/bom.csv) · [Copper layers](layout.html) · [Fit](fit.md) · [Sensor head](sensor-head/README.md) · [Verification](verification/README.md) · [Renders](#renders)

The four-layer carrier takes a **Seeed XIAO ESP32S3 Standard** and an external sensor head. Build it for either the **IIS3DWB over SPI** or an **analog strain-gauge bridge (DMS)** with an ADS1234 on the carrier. Both builds have a two-channel speed input, SD NAND and a service UART. **Engineering draft. Manufacturing release is pending.**

![Carrier Rev A in the open enclosure with the external sensor connection](renders/photo-enclosure-open.jpg)

## Verification status

The [Rev A build](verification/README.md#carrier-rev-a) passed ERC, DRC and the 290-pad wiring check. In1 is the continuous ground plane. In2 also carries 61 track segments. Review the [SPI return paths](verification/README.md#routing-and-return-paths) and trial the [M8 socket and USB opening](fit.md) before release. The [circuit review](verification/README.md#circuit-review-of-2026-12-22) lists open points, among them the battery plug and the speed divider.

## Connectors

| Ref | Cable | Carrier contacts in numerical order |
| --- | --- | --- |
| P1 | Speed, Molex 53398-0571 | 1 switched 3.3 V, 2 GND, 3 A, 4 B, 5 unused |
| P2 | External battery, Molex 53398-0571 | 1 unused, 2 BAT+, 3 unused, 4 GND, 5 unused |
| P4 | Binder M8 pigtail, six solder holes | Six contacts, see below |
| P5 | 3.3 V UART service header | 1 XIAO TX, 2 XIAO RX, 3 GND |

The silkscreen names the connectors, their contacts, the ICs' pin 1, the revision, the M8 wire colour at each solder hole and, on the underside, the build variant to tick.

> [!WARNING]
> **Never plug the battery into P1.** P1 (speed) and P2 (battery) take the same five-position plug. In P1 the battery is reversed and **bypasses the fuse F1 and the reverse-polarity diode D1**: BAT+ meets GND, BAT− meets PULSE_B. The board can be destroyed and the battery overheat.
>
> - Label both cables at both ends, **P2 BATTERY** and **P1 SPEED**, before the first assembly.
> - Connect the battery last. Check that its plug sits in P2, next to the printed "BAT", with + on contact 2 and − on contact 4.
> - Use a battery or battery cable with its own fuse or protection circuit, because F1 does not help in this case.

Rev A keeps the equal connectors and relies on this warning (decided on 2026-12-22).

![Render of the open enclosure from above. Labels name the contacts and wire colours of P2 battery, P1 speed and P4 sensor, and point to USB-C, the service UART P5, the antenna slot ANT, the ADS1234 pads U12 and the converter U3](overview.svg)

Render and label positions come from the same Blender scene. After a change of the board, run `render_blender.py overview` and then [overview.py](tools/overview.py).

### Shared sensor port P4

Each Binder lead is soldered into the hole with its contact number ([order of work](fit.md#cable-entries)). Component population selects the sensor. Changing the cable alone cannot switch modes. The separate P3 and the digital GSV-pico interface have been removed from the design.

| M8 / P4 | Binder wire | SPI build (default) | DMS build |
| --- | --- | --- | --- |
| 1 | Brown | MOSI | +Ud |
| 2 | White | CS | −Ud |
| 3 | Blue | SCK | Open |
| 4 | Black | GND | −Us |
| 5 | Grey | MISO | Open |
| 6 | Pink | Switched 3.3 V | +Us |

The [BOM](carrier/bom.csv) uses `Assembly` for SPI and `DMS assembly` for the bridge build. Both start with USB power. `Side` identifies front (F) or back (B). For DMS, omit U8, D2, C8, C9, R14, R15, R29–R31 and R36. Fit U12, U13, R12, R13, R40–R42, R44–R46 and C21–C26. **R36 and R40 are mutually exclusive.** Review reference return routing, noise and ESD protection with the bridge connected. See the [German wiring and assembly notes](verification/p4-sensoranschluss.md).

The colours above belong to the socket leads inside the carrier. **The cable of the [sensor head](sensor-head/README.md#pin-table) uses other colours for contacts 1 to 4**: go by the contact number.

## Power and control

- **USB bench setup.** Leave R1 open and P2 disconnected. R1 separates the TPS63031 output from the XIAO 3.3 V rail. The battery input runs through D1 and F1 to U3. Check regulation, sleep current and back-feed before fitting R1 for standalone battery operation. Keep USB and battery tests separate until the power paths have been validated.
- **Speed.** U4 powers the encoder. U5 and U6 are Schmitt triggers. The optional open-collector pull-ups use R20–R22 and D8/D9 with USB 5 V. Confirm the encoder levels, edge timing and power source before fitting this option.
- **I²C.** U2 (TCA6408A) controls encoder, SD and sensor power on P1–P3 of the expander. Its P4–P7 control ADC address A0/A1, power-down and bridge excitation. These port numbers are local to U2.
- **SPI.** U7 (SD NAND) and the external acceleration sensor share SCK, MOSI and MISO. Verify chip-select states during startup and power cycling. R15, R29 and R30 use 82 Ω for the [simulated 30 cm harness](verification/README.md#carrier-rev-a). The six-wire sensor connection has no interrupt line. The board and metal head for its other end are in [sensor-head](sensor-head/README.md). Check FIFO polling and bus timing on the actual cable.
- **DMS.** U12 uses channel 1 at gain 128 and 10 samples/s. The bridge shares the ground return. [Check offset and span](verification/README.md#dms-configuration-and-bench-checks) with the actual cable.

## MCU pin map

| XIAO pad | GPIO | Net or function |
| --- | --- | --- |
| D0, D1 | 1, 2 | RPM_A, RPM_B |
| D2 | 3 | VBAT_ADC, verify boot strapping with the divider fitted |
| D3 | 4 | HEAD_CS |
| D4, D5 | 5, 6 | SDA, SCL |
| D6, D7 | 43, 44 | TX, RX |
| D8–D10 | 7, 8, 9 | SCK, MISO, MOSI |
| Module underside TP5, TP4, TP3 | 39, 40, 41 | ADC_SCLK, ADC_DOUT, SD_CS |

Confirm the underside pad positions on the exact XIAO revision. The carrier's own TP1–TP5 are separate test points for GND, V3, VBUS, BAT_PROT and GND respectively. The [layout study, section 18](verification/layout-study-esp32s3/layout-study.md#18-lora-option) ruled out the Wio underside stack at this mounting height. Rev A has no LoRa module. GPIO41 belongs to SD_CS.

## Design files

| Open | Purpose |
| --- | --- |
| [KiCad 8 project](carrier/carrier.kicad_pro) · [Schematic](carrier/carrier.kicad_sch) · [Board](carrier/carrier.kicad_pcb) | Electrical and layout review |
| [Carrier STEP](carrier/carrier.step) · [Assembly STEP](assembly.step) | Mechanical review with [model limitations](fit.md) |
| [Layout study](verification/layout-study-esp32s3/layout-study.md) | Design alternatives and original assumptions. The connector arrangement above supersedes the earlier four-port proposal. |
| [Verification](verification/README.md) | Current checks and historical results for the earlier DF40 design |

### J1 contacts

The [earlier vibration board](vibration/) and its [schematic](vibration/vibration.pdf) remain for reference. Its Hirose DF40 J1 has no mate on Rev A. The external M8 head is the [sensor head](sensor-head/README.md). The Hirose models in `3d/hirose/` are for internal use only under the supplied licence.

## Renders

The assembly views show the SPI build with the M8 socket, harnesses, antenna and screws modelled from the manufacturer drawings. **The empty TSSOP-28 pads belong to U12 (ADS1234), which only the DMS build fits.** The gold ME logo is on both sides. U2 uses a generic 3 × 3 mm QFN-16 body. The bare copper views show the carrier only. The [layer viewer](layout.html) also includes the earlier vibration board as a separate project.

| Carrier | Assembly |
| --- | --- |
| ![Front](renders/photo-carrier-front.jpg) | ![Harness](renders/photo-assembly-front.jpg) |
| ![Bottom](renders/photo-carrier-bottom.jpg) | ![Top](renders/photo-assembly-top.jpg) |
| ![M8 leads at P4](renders/photo-p4-detail.jpg) | ![Rear](renders/photo-assembly-rear.jpg) |
| ![Top routing](renders/photo-layout-top.jpg) | ![Bottom routing](renders/photo-layout-bottom.jpg) |
| ![SPI build, top](renders/photo-carrier-top.jpg) | ![DMS build, top](renders/photo-carrier-dms-top.jpg) |
| ![Open enclosure](renders/photo-enclosure-open.jpg) | ![Open enclosure from above](renders/photo-enclosure-top.jpg) |
| ![Antenna on the case floor](renders/photo-enclosure-floor.jpg) | ![Antenna cut line](renders/antenna-cut.jpg) |
| ![M8 socket](renders/photo-m8-socket.jpg) | ![Closed enclosure with M8 cable](renders/photo-enclosure-closed.jpg) |
| ![USB-C opening](renders/photo-enclosure-usb.jpg) | ![USB-C opening with cap](renders/photo-enclosure-usb-cap.jpg) |

KiCad views · [Front](renders/carrier-front.jpg) · [Rear](renders/carrier-rear.jpg) · [SPI top](renders/carrier-top.jpg) · [DMS top](renders/carrier-dms-top.jpg) · [Bottom](renders/carrier-bottom.jpg) · [Open enclosure](renders/enclosure-open.jpg) · [All images](renders/)

## Regenerate

Run from the repository root with KiCad 8.0.9 and Visual Studio 2022 C++ tools installed. The build overwrites generated designs and exports. Make design changes in [carrier_rev_a.py](tools/carrier_rev_a.py), [gen.py](tools/gen.py), [pcb.py](tools/pcb.py) and [route.cpp](tools/route.cpp).

```powershell
powershell -ExecutionPolicy Bypass -File hardware/v1/tools/build.ps1
```

[build.ps1](tools/build.ps1) runs ERC, DRC with schematic parity, netlist checks and layer export. Reports default to `%TEMP%\pcb-v1-build`. Keep the design in KiCad 8 format for the company Altium import. The default build reads [the reviewed carrier routes](tools/carrier_rev_a.routes). Coordinates are in 0.1 mm grid units and widths in mm. After moving pads, [reroute.py](tools/reroute.py) replaces only the nets that no longer fit and keeps the rest. An explicit `-Order` runs the experimental router instead and replaces manual edits. Use a separate working copy for routing experiments.

The [KiCad](tools/render.py) and [Blender](tools/render_blender.py) render scripts run separately using KiCad 10. Run `python hardware/v1/tools/render.py --assembly-step` for the open enclosure assembly export. Blender Cycles defaults to 128 samples at 2400 × 1500 px. The published images use `RENDER_SAMPLES=24` with denoising and `RENDER_PERCENT=75` (1800 × 1125 px).

After a change to connectors, cable entries or the enclosure, rebuild the accessory models in this order: `3d/make_parts.py`, `3d/wire_shapes.py`, `3d/make_accessories.py`, `verification/carrier_fit.py`. `wire_shapes.py` runs with FreeCAD's `python.exe`, the others with `freecadcmd`. `carrier_fit.py` needs `PCB_V1_REPO` set to `hardware/v1`.
