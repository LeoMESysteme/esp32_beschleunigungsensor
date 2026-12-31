# V1 sensor node · Carrier Rev A

[Project](../../README.md) · [Schematic PDF](carrier/carrier.pdf) · [BOM](carrier/bom.csv) · [Copper layers](layout.html) · [Fit](fit.md) · [Sensor head](sensor-head/README.md) · [Verification](verification/README.md) · [Renders](#renders)

Carrier Rev A is the circuit board of the sensor node. It carries a **Seeed XIAO ESP32S3 Standard**, connects one external sensor through an M8 cable, reads a speed encoder, stores recordings on a soldered SD NAND (flash memory that behaves like an SD card) and has a battery input. This page explains what the board does, how it is wired, what has been checked and what is still open before boards are ordered.

> [!NOTE] Engineering draft, state of 2026-12-22
> No board has been manufactured, so nothing about it has been measured. The design passed its automatic checks. The [list before ordering](#before-boards-are-ordered) is open. The firmware in this repository does not yet drive the parts that Rev A adds (I/O expander, SD NAND, bridge converter, speed track B). It reads speed track A on GPIO1 only for the [bearing diagnosis on trial](../../docs/firmware/bearing-core.md#on-the-node-the-diagnosis-in-the-background).

![Render of carrier Rev A in the open enclosure: the metal M8 socket in the front wall feeds six coloured leads into the board, battery and speed cables enter through the long wall, the XIAO with its USB-C receptacle sits at the far end](renders/photo-enclosure-open.jpg)

## The board in one minute

| Property | Rev A |
| --- | --- |
| Size | 47.50 × 29.50 mm, four copper layers, parts on both sides |
| Enclosure | Hammond 1551WHFL with its machined openings, see [enclosure fit](fit.md) |
| Processor | XIAO ESP32S3 Standard, soldered |
| Sensor | One external sensor on a six-pole M8 connection: IIS3DWB over SPI (standard build) **or** a strain-gauge bridge (DMS build) |
| Speed | Two inputs, fitted for 5 V signals from an encoder with its own supply. [An encoder fed with 3.3 V by the board needs other resistors](verification/README.md#which-encoder-fits-the-speed-input) |
| Memory | SD NAND on the SPI bus of the sensor, with its own chip select |
| Supply | USB-C on the bench. The battery path is fitted but separated by the open link R1 |
| Temperature | **Up to 65 °C ambient**, limited by the processor with its built-in PSRAM ([ESP32-S3R8, −40 to 65 °C](../../docs/firmware/interval-energy-sources.md#esp32-s3-chip)). The IIS3DWB goes to 105 °C ([datasheet, page 6](../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=6)). The heat inside the closed case is not measured |
| Radio | Wi-Fi of the XIAO with an antenna on the case floor. No LoRa module |

The parts on the board decide which sensor works. Changing the cable alone does not switch between the two builds.

### Power path

![Power path: battery P2, diode D1, fuse F1 and converter U3 lead to the open link R1. USB-C feeds the 3.3 V rail V3 through the XIAO. Four load switches supply encoder, SD NAND, sensor and bridge](verification/power-path.svg)

Two sources can feed the 3.3 V rail `V3`: the regulator on the XIAO from USB, or the converter U3 from the battery. R1 keeps them apart. While R1 is open, the battery does not power the node. Every load that can be off between measurements has its own switch. The firmware sets the switches through the I/O expander U2.

### Signal paths

![Signal paths from the XIAO GPIOs to the connectors: speed inputs with Schmitt triggers, the SPI bus shared by the sensor at P4 and the SD NAND, and the bridge converter of the DMS build](verification/signal-paths.svg)

The sensor and the SD NAND share clock and data lines. Each has its own chip select. The sensor connection has no interrupt line, so the firmware reads the sensor's buffer on a timer, as it does today.

Both drawings are generated from the board file and the parts list by [carrier_map.py](verification/carrier_map.py).

## Verification status

| Question | State | Evidence |
| --- | --- | --- |
| Does the board match the schematic? | Checked: 290 pads, no difference. KiCad's rule checks (ERC and DRC) report no error | [Build](verification/README.md#carrier-rev-a), [wiring check](verification/wiring.md) |
| Does SPI work over the 30 cm sensor cable? | Computed: 407.80 ns margin at 1 MHz, 7.80 ns at 5 MHz, none at 8 MHz | [SPI and power estimates](verification/README.md#spi-and-power-estimates) |
| Do board, cables and antenna fit the case? | Computed with models in 138 pairs. Two board corners almost touch the case, the XIAO touches it slightly | [Enclosure fit](fit.md) |
| Does the circuit agree with the datasheets? | Reviewed on paper. Seven points are open | [Circuit review](verification/README.md#circuit-review-of-2026-12-22) |
| Does the battery supply work, and is it safe beside USB? | **Not verified** | Bench test on the first board |
| How far does the radio reach with the antenna under the board? | **Not verified** | [Antenna](fit.md#antenna) |
| How accurate is the DMS build, and does it survive ESD? | **Not verified** | [DMS checks](verification/README.md#dms-configuration-and-bench-checks) |
| Is the case tight and does everything survive vibration? | **Not verified** | Trial assembly |

In1 is the continuous ground plane. In2 also carries 61 track segments, see [return paths](verification/README.md#routing-and-return-paths).

### Before boards are ordered

1. Decide on the [open points of the circuit review](verification/README.md#circuit-review-of-2026-12-22), above all the speed divider and the back-feed through the SPI lines.
2. Get the datasheet of the encoder and [check its levels](verification/README.md#which-encoder-fits-the-speed-input).
3. Cut back or test the [two board corners](fit.md#datum-and-outline) that almost touch the case.
4. Solder one M8 socket as [described](fit.md#cable-entries) and try it in the machined wall.
5. Compare the [radio range](fit.md#antenna) of the cut antenna on the case floor with a free antenna, in the closed case on a steel plate.
6. Measure the height of the USB receptacle and [correct the machining drawing](fit.md#usb-c-access).
7. Confirm the underside pads of the exact XIAO revision (TP3 to TP5).
8. Complete the Altium import and an independent electrical and mechanical review.

### Decisions since the draft

The board follows the decisions of 2026-12-21 and 2026-12-22 except where this table says otherwise. The [backlog](../../TODO.md) has the open questions.

| Topic | Decision or open question | Effect on Rev A |
| --- | --- | --- |
| Vibration sensor | Moves out of the case onto the machine, cable of at most 30 cm | Done with P4. The [sensor head](sensor-head/README.md) is an engineering draft |
| LoRa | Very low priority, no Wio-SX1262. A later note asks to keep room for it above the XIAO | No LoRa on Rev A. Nobody has checked the room above the XIAO yet |
| Recordings | Soldered SD NAND as a ring buffer | Part and chip select are on the board. Firmware is missing |
| Antenna | First planned through a cutout to the wall or lid, then moved to the case floor on 2026-12-22 | Coax slot is on the board. The radio test decides |
| Battery plug | Keep the equal plugs of P1 and P2 and warn (2026-12-22) | See the [warning](#connectors) |
| Battery type | Li-ion 18650 for tests; lithium thionyl chloride for a product is under discussion | Open. The input path was not checked for that cell |
| Rail enclosure | The node must also fit a BOPLA case | Open: adapter panel or a [wider carrier](../../docs/todo/modular-sensor-pcb-v1.1.md#7-rail-enclosure-bopla-euromas-x-xt-090604-wl) |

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

P4 is six solder holes, not a plug. Each lead of the Binder M8 socket goes into the hole with its contact number ([order of work](fit.md#cable-entries)). The earlier connector P3 and the digital GSV-pico interface have been removed.

| M8 / P4 | Binder wire | SPI build (default) | DMS build |
| --- | --- | --- | --- |
| 1 | Brown | MOSI | +Ud |
| 2 | White | CS | −Ud |
| 3 | Blue | SCK | Open |
| 4 | Black | GND | −Us |
| 5 | Grey | MISO | Open |
| 6 | Pink | Switched 3.3 V | +Us |

IIS3DWB signals: MOSI and MISO carry data to and from the sensor, SCK is the clock, CS selects the chip. Bridge signals: ±Us is the supply of the bridge, ±Ud its output.

#### Two builds

The [BOM](carrier/bom.csv) has one column per build. `Side` says front (F) or back (B). Both builds start with USB power.

| | SPI build (`Assembly`) | DMS build (`DMS assembly`) |
| --- | --- | --- |
| Measures | Vibration with an external IIS3DWB | Force or torque with a full strain-gauge bridge |
| Only in this build | U8, D2, C8, C9, R14, R15, R29–R31, R36 | U12, U13, R12, R13, R40–R42, R44–R46, C21–C26 |
| Link for contact 6 | R36 | R40 |

> [!WARNING] R36 and R40 are mutually exclusive
> Both feed contact 6. Fit exactly one of them.

The DMS build has no ESD protection at P4, because D2 belongs to the SPI build. Check ESD, noise and the ground return with the bridge connected. More in [sensor port P4](verification/p4-sensoranschluss.md).

The colours above belong to the socket leads inside the carrier. **The cable of the [sensor head](sensor-head/README.md#pin-table) uses other colours for contacts 1 to 4**: go by the contact number.

## Power and control

Details behind the [power path](#power-path) and the [signal paths](#signal-paths).

- **USB on the bench.** Leave R1 open and P2 disconnected. Before R1 is fitted for battery operation, check regulation, sleep current and back-feed. Never connect USB while R1 is fitted: two regulators would drive the same rail. The underside carries the note "R1 BAT ONLY: NO USB".
- **Speed.** U4 supplies the encoder with 3.3 V at contact 1 of P1. This contact is an output without protection: never connect an external encoder supply to it. U5 and U6 are Schmitt triggers: they switch at two different voltages, so noise on a slow edge does not cause extra pulses. For open-collector encoders fit R20 to R22 and D8, D9; the pull-up then uses USB 5 V, so it does not work on battery. [Which encoder fits](verification/README.md#which-encoder-fits-the-speed-input)
- **I²C.** Ports P1 to P3 of the expander U2 (TCA6408A) switch encoder, SD NAND and sensor. Ports P4 to P7 set address A0 and A1, power-down and bridge supply of the DMS build. These port names are not the connectors P1 to P5.
- **SPI.** U7 (SD NAND) and the external sensor share SCK, MOSI and MISO. R15, R29 and R30 have 82 Ω for the [simulated 30 cm cable](verification/README.md#spi-and-power-estimates). Check the chip selects during startup and power cycling, and the timing on the real cable. The board and metal head for the other end of the cable are in [sensor-head](sensor-head/README.md).
- **DMS.** U12 (ADS1234) uses channel 1 at gain 128 and 10 samples/s. The bridge shares the ground return of the board. [Check offset and span](verification/README.md#dms-configuration-and-bench-checks) with the actual cable.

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

D2 (GPIO3) is a strapping pin: the ESP32-S3 reads its level at reset. Confirm the underside pad positions on the exact XIAO revision.

The carrier has its own test points with similar names: TP1 GND, TP2 V3, TP3 VBUS, TP4 BAT_PROT, TP5 GND. GPIO41 was once planned for a LoRa module; that module [does not fit below the XIAO](verification/layout-study-esp32s3/layout-study.md#18-lora-option).

## Design files

| Open | Purpose |
| --- | --- |
| [KiCad 8 project](carrier/carrier.kicad_pro) · [Schematic](carrier/carrier.kicad_sch) · [Board](carrier/carrier.kicad_pcb) | Electrical and layout review |
| [Carrier STEP](carrier/carrier.step) · [Assembly STEP](assembly.step) | Mechanical review with [model limitations](fit.md) |
| [Layout study](verification/layout-study-esp32s3/layout-study.md) | Design alternatives and original assumptions. A table says what Rev A kept. |
| [Verification](verification/README.md) | Current checks and historical results for the earlier DF40 design |
| [Requirements of 2026-12-18](../../docs/hardware/traegerplatine-anforderungen.md) and [PCB plans](../../docs/todo/modular-sensor-pcb.md) | How the design came about. History |

### J1 contacts

The [earlier vibration board](vibration/) and its [schematic](vibration/vibration.pdf) remain for reference. Its Hirose DF40 J1 has no mate on Rev A. The external M8 head is the [sensor head](sensor-head/README.md). The Hirose models in `3d/hirose/` are for internal use only under the supplied licence.

## Renders

The assembly views show the SPI build with the M8 socket, harnesses, antenna and screws modelled from the manufacturer drawings. **The empty TSSOP-28 pads belong to U12 (ADS1234), which only the DMS build fits.** The gold ME logo is on both sides. U2 uses a generic 3 × 3 mm QFN-16 body. The bare copper views show the carrier only. The [layer viewer](layout.html) also includes the earlier vibration board as a separate project.

| Carrier | Assembly |
| --- | --- |
| ![Carrier in the SPI build at an angle: XIAO with USB-C at the near end, white connectors P1 and P2 at the long edge](renders/photo-carrier-front.jpg) | ![Carrier with M8 socket, battery and speed cables and antenna cable, without the case](renders/photo-assembly-front.jpg) |
| ![Underside of the carrier with the SD NAND, both speed input circuits, the note R1 BAT ONLY: NO USB and the boxes to tick for the build](renders/photo-carrier-bottom.jpg) | ![Carrier with M8 socket and all cables straight from above](renders/photo-assembly-top.jpg) |
| ![Close-up of the six coloured M8 leads in the numbered solder holes of P4](renders/photo-p4-detail.jpg) | ![Carrier with all cables from the M8 end, the antenna film visible below the board](renders/photo-assembly-rear.jpg) |
| ![Bare board from above with visible copper tracks](renders/photo-layout-top.jpg) | ![Bare board from below with visible copper tracks](renders/photo-layout-bottom.jpg) |
| ![SPI build from above. The pads of U12 are empty](renders/photo-carrier-top.jpg) | ![DMS build from above with the converter U12 fitted](renders/photo-carrier-dms-top.jpg) |
| ![Carrier in the open enclosure, seen at an angle](renders/photo-enclosure-open.jpg) | ![Carrier in the open enclosure straight from above](renders/photo-enclosure-top.jpg) |
| ![Antenna film with its coax on the case floor between the screw bosses, carrier removed](renders/photo-enclosure-floor.jpg) | ![Photo of the antenna film, cable side: only the marked corner of 7.8 × 3.1 mm beside the text 2.4G A-02 is cut off](renders/antenna-cut.jpg) |
| ![Six-pole M8 socket in the end wall of the case, seen from outside](renders/photo-m8-socket.jpg) | ![Closed case with the M8 sensor cable and the battery and speed cables](renders/photo-enclosure-closed.jpg) |
| ![USB-C receptacle in the opening of the case wall](renders/photo-enclosure-usb.jpg) | ![The USB-C opening in the case wall closed with a silicone cap](renders/photo-enclosure-usb-cap.jpg) |

KiCad views · [Front](renders/carrier-front.jpg) · [Rear](renders/carrier-rear.jpg) · [SPI top](renders/carrier-top.jpg) · [DMS top](renders/carrier-dms-top.jpg) · [Bottom](renders/carrier-bottom.jpg) · [Open enclosure](renders/enclosure-open.jpg) · [All images](renders/)

## Regenerate

Run from the repository root with KiCad 8.0.9 and Visual Studio 2022 C++ tools installed. The build overwrites generated designs and exports. Make design changes in [carrier_rev_a.py](tools/carrier_rev_a.py), [gen.py](tools/gen.py), [pcb.py](tools/pcb.py) and [route.cpp](tools/route.cpp).

```powershell
powershell -ExecutionPolicy Bypass -File hardware/v1/tools/build.ps1
```

[build.ps1](tools/build.ps1) runs ERC, DRC with schematic parity, netlist checks and layer export. Reports default to `%TEMP%\pcb-v1-build`. Keep the design in KiCad 8 format for the company Altium import. The default build reads [the reviewed carrier routes](tools/carrier_rev_a.routes). Coordinates are in 0.1 mm grid units and widths in mm. After moving pads, [reroute.py](tools/reroute.py) replaces only the nets that no longer fit and keeps the rest. An explicit `-Order` runs the experimental router instead and replaces manual edits. Use a separate working copy for routing experiments.

The [KiCad](tools/render.py) and [Blender](tools/render_blender.py) render scripts run separately using KiCad 10. Run `python hardware/v1/tools/render.py --assembly-step` for the open enclosure assembly export. Blender Cycles defaults to 128 samples at 2400 × 1500 px. The published images use `RENDER_SAMPLES=24` with denoising and `RENDER_PERCENT=75` (1800 × 1125 px).

After a change to connectors, cable entries or the enclosure, rebuild the accessory models in this order: `3d/make_parts.py`, `3d/wire_shapes.py`, `3d/make_accessories.py`, `verification/carrier_fit.py`. `wire_shapes.py` runs with FreeCAD's `python.exe`, the others with `freecadcmd`. `carrier_fit.py` needs `PCB_V1_REPO` set to `hardware/v1`.
