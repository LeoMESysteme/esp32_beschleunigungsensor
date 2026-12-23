# Modular sensor PCB implementation plan

[Carrier Rev A, the current design](../../hardware/v1/README.md) · [Plan review](modular-sensor-pcb-review.md) · [V1.1 rework plan](modular-sensor-pcb-v1.1.md) · [Part selection](modular-sensor-pcb-v1.1-parts.md) · [Backlog](../../TODO.md)

This is the plan of 2026-12-18 for the first own circuit board, V1. V1 was a stack of two boards inside the case: a carrier and a vibration daughterboard on a DF40 connector, with a separate port for a load card. It was drawn but never built.

> [!NOTE] Historical plan
> [Carrier Rev A](../../hardware/v1/README.md) replaced this design on 2026-12-22. It has one M8 connection for either an external IIS3DWB or a strain-gauge bridge. Use its pages for every current question, and the [fit report](../../hardware/v1/fit.md) for machining.

| Part of this plan | Still used for Rev A? |
| --- | --- |
| Company handoff in KiCad 8 for the Altium import | Yes, the import is still open |
| Mechanical reference GSV-32L4, board height and screw positions | Yes |
| Shared SPI bus, same sensor pins, speed inputs on GPIO1 and GPIO2 | Yes |
| [Review checklist](#review-checklist): encoder datasheet, expected vibration, temperature at the bearing housing | Yes, all three are open |
| Vibration daughterboard, DF40 pair, load port J2, LoRa kit on the XIAO | No |
| Bring-up order | In outline. LoRa and J2 steps do not apply |

**Status on 2026-12-18:** the review was completed and the first V1 CAD draft authorized. The rest of the page is unchanged in substance.

**Goal:** Build a XIAO ESP32S3 carrier that fits the existing GSV enclosure and can use different sensor assemblies.

**Architecture:** The carrier and rigidly mounted vibration daughterboard support concurrent vibration, speed and load measurements on the same node. J3 serves the remote speed sensor. J2 is the internal digital port for the parallel load measurement.

**Tools:** KiCad and `kicad-cli` for electrical design and exports, Altium Designer for the editable company handoff, FreeCAD for the enclosure fit, and PartsPlan for manufacturer datasheets.

## Requirements and references

- By decision of the project lead, the project gets its own board in several sensor variants. Use the GSV-32L4 SG Rev01 project only as the mechanical reference. The GSV schematic and its firmware do not define compatibility requirements for the new board.
- Company handoff requires an editable Altium project with its schematic, PCB and project-specific libraries. Use KiCad 8.0.9 for both V1 drafts and KiCad 10 for reference inspection and mechanical checks on separate copies. The company environment still needs to demonstrate that it can import and edit the KiCad projects. [Altium format support](https://www.altium.com/documentation/altium-designer/design-tools-interfacing) · [KiCad file compatibility](https://docs.kicad.org/8.0/en/introduction/introduction.html)
- The Rev01 PCB outline measures **54.5 × 29.5 mm** and has two **Ø2.6 mm** unplated holes. Relative to the upper-left outline bounding corner in the imported top view, the hole centers are **(9.75, 4.75) mm** and **(9.75, 24.75) mm**. Copy the actual outline and cutouts from the reference layout. The enclosure model and a physical fit check are needed for connector positions, tolerances and installed height.
- The XIAO's preinstalled board-to-board socket takes the LoRa module. Reserve clearance for the module, antenna and cable on the new carrier. Verify the exact XIAO and LoRa module revisions before fixing the pin map.
- The current IIS3DWB firmware uses D3 for CS and D8/D9/D10 for SCK/MISO/MOSI. Use that allocation as the starting point. The Seeed XIAO ESP32S3 and Wio-SX1262 kit uses the same three SPI data and clock lines and has a separate radio chip select. Review reset-time bus ownership, power budget during LoRa transmissions and FIFO service time before committing to a shared bus. [Current sensor driver](../../main/iis3dwb.cpp) · [Seeed kit connection](https://wiki.seeedstudio.com/get_started_with_esp32s3_meshcore/#connected-to-sx-1262) · [Kit pin definitions](https://github.com/meshtastic/firmware/blob/develop/variants/esp32s3/seeed_xiao_s3/variant.h#L449-L474)
- Use the earlier carrier requirements for existing firmware constraints and the STEVAL adapter path during bring-up. Reassess the previously planned ribbon-cable connector, board outline and fixed pin allocation against this plan. [Earlier Rev A requirements](../hardware/traegerplatine-anforderungen.md) · [Current bench wiring](../hardware/verdrahtung.md)

Mechanical source files in `Z:\Elektronik\Entwicklungs-Projekte\GSV-32L4`:

- `PCB1.PcbDoc` in the Rev01 project root.
- `Project Outputs\GSV-32L4_SG_Gesamtkonstruktion_Bohrungen_R01.step`.

## V1 draft decisions after the review

- **CAD and mounting.** Draft two KiCad 8.0.9 projects, one for the carrier and one for the vibration daughterboard. Solder the bare IIS3DWB to the daughterboard and use both existing enclosure screw positions to couple it to the enclosure. J1 is a 12-contact Hirose DF40 pair at 1.5 mm stack height ([V1.1 decision D3](modular-sensor-pcb-v1.1.md#2-decisions-before-the-rework)). Confirm the mated-height tolerance, the spacers and the vibration transfer before release. [ST MEMS PCB design guidance, p. 10](https://www.st.com/resource/en/technical_note/tn1383-pcb-design-guidelines-for-mems-sensors-stmicroelectronics.pdf#page=10)
- **Power and radio.** Power V1 from the XIAO's USB-C. Use the Seeed XIAO ESP32S3 and Wio-SX1262 kit, with the radio fitted to the XIAO's board-to-board socket. The interval design wakes by timer. The separate battery enclosure targets about 7 Ah and can include a switched boost supply sized for a 10–30 V speed sensor if required. Switch that supply off between measurements. Check shared SPI startup, timing and transmit current on the exact hardware revisions. [Interval mode and operating modes](../firmware/intervallbetrieb-und-betriebsarten.md) · [USB-C wall clearance](../../hardware/v1/fit.md#usb-c-access)
- **Measurement port and pin budget.** Dedicate J2 to parallel load sensing through I²C polling on D4/D5, with a switched 3.3 V supply. Polling leaves the DRDY line optional. The main pin budget covers concurrent vibration, speed and load with the existing IIS3DWB SPI allocation and no spare castellated pad. Any optional use of GPIO3 must account for strapping and the radio connection.
- **Remote speed sensor.** J3 is a five-pin connector for the speed sensor cable. Give every pin a population option and a TVS footprint. Draft protected pulse inputs for 5–24 V signalling with options for open-collector pull-up, push-pull drive and threshold selection. Keep the V1 supply selectable and switched, with 3.3 V or USB 5 V as candidates. Route track A to D0/GPIO1. Give track B priority on D1/GPIO2 through a link (R33, now a fitted 0 Ω resistor); open bridges on the same net allow IIS3DWB INT1 or front-end DRDY instead. These are MCU-side assignments. The encoder connector pin assignment awaits its datasheet.
- **Company import.** Confirm the company Altium release and importer. Import a KiCad 8 project with a child schematic, a custom symbol and footprint, and a routed PCB. Open and edit the schematic and PCB together in Altium and record the result and which CAD project will be the master for later changes. [Altium KiCad Import Wizard](https://www.altium.com/documentation/altium-designer/design-tools-interfacing/kicad-import)

## Review checklist

- [x] Confirm that the node mounts to the stationary bearing housing and measures vibration, speed and load together. The reviewed main pin budget supports the three measurements.
- [ ] Obtain the remote speed sensor datasheet and approve the J3 pin assignment, supply, output type, levels, tracks, pulses per revolution and TVS population. Confirm cable length, connector, shielding, grounding and isolation.
- [ ] Raise the TVS rating on the speed tracks (D5, D6) before any sensor above 5 V is connected. The PESD24VS1UA has a reverse standoff voltage of 24 V and a breakdown voltage of 26.5 V minimum ([Nexperia datasheet, p. 4](https://assets.nexperia.com/documents/data-sheet/PESD24VS1UA.pdf#page=4)). A 24 V signal with tolerance, or a 10–30 V sensor in the battery build, would make it conduct in normal operation. Use a unidirectional SOD-323 TVS with at least 33 V standoff and check that the input stage survives its clamping voltage. V1 is not affected while J3 supplies the sensor with 5 V at most. Proposed for V1.1: TI TSD36 with a Schmitt-trigger input stage ([part selection](modular-sensor-pcb-v1.1-parts.md)).
- [ ] Specify the torque and load sensor output, excitation or supply, sample rate and synchronization. Validate I²C polling and common timestamps with vibration and speed before finalizing the front end.
- [ ] Establish the expected vibration and shock spectrum at the stationary bearing housing. The housing belongs to a machine shaft, not a rail axle box (answered 2026-12-18), so the IIS3DWB's ±16 g range is a working assumption, not a confirmed fit. Treat the measured range as a gate for sensor and mounting approval and keep the vibration board replaceable. [Deployment profiles](../firmware/einsatzprofile.md#2-sensor-limits-per-mounting-position)
- [ ] Measure the temperature at the bearing housing and inside the closed enclosure in operation, including sun and machine heat. The XIAO's ESP32-S3R8 is rated for –40 to 65 °C ambient because of its octal PSRAM; with PSRAM ECC enabled the limit rises to 85 °C, but less PSRAM is usable ([Espressif ESP32-S3 datasheet v2.2, p. 13](https://partsplanai.com/d/2d5a7cb7fd559d8d972bd88db32669c0196d23f22d7afaafb0f63d099b589a3f?page=13)). The IIS3DWB is rated to 105 °C ([datasheet](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf)). If the enclosure can exceed 65 °C, decide between PSRAM ECC with a smaller capture buffer, thermal decoupling of the enclosure, or a module with a wider temperature range.
- [ ] Review the USB-C receptacle and plug at the end wall. The case model has a 13 × 7 mm opening for the plug overmold; check it with the cables in use (overmold size, latching, cable bend, sealing). [Enclosure fit](../../hardware/v1/fit.md#usb-c-access)
- [ ] Complete company Altium import, electrical and mechanical review, and hardware validation before releasing the draft.

## Draft, release and hardware verification

1. **Place the mechanical reference.** Reconstruct a closed board outline in the new CAD project from the Rev01 geometry, including the cutouts and mounting holes. KiCad DRC flagged near-zero-length arcs in the temporary Altium import. Verify the cleaned outline against the source before exporting STEP. Place the XIAO with LoRa fitted, USB-C and cable access, candidate connectors and a sensor-board mock-up. Compare the PCB STEP export with the enclosure STEP in FreeCAD. Check the lid, mounting points, antenna cable routing and the mating space for each required connector.
2. **Draw the carrier and sensor circuits.** Give the carrier a documented digital sensor interface with ground and the approved supply, SPI and/or I²C signals, and control lines as needed. The vibration daughterboard uses a Hirose DF40 pair at 1.5 mm stack height, chosen after checking both footprints and the available height ([J1 contacts](../../hardware/v1/README.md#j1-contacts)). For an external harness, evaluate a keyed locking connector such as JST GH if its electrical and mechanical ratings match the reviewed input. A raw bridge variant needs its excitation and ADC close to the analog input. Confirm the exact circuit from the sensor requirements. [Hirose DF40](https://www.hirose.com/en/product/pr/df40/) · [JST GH](https://www.jst.com/products/crimp-style-connectors-wire-to-board-type/gh-connector/)
3. **Review and route the PCB.** Use `partsplan:circuit-review` for rail and signal limits, connectors and footprints, startup states, and ground routing. Run electrical rules checking (ERC) and board design rules checking (DRC) in the authoring CAD tool. Check the sensor position and mechanical attachment, then repeat the STEP fit check with populated components and antenna cables.
4. **Verify the editable Altium handoff.** Provide `.PrjPcb`, `.SchDoc`, `.PcbDoc` and the project-specific `.SchLib`/`.PcbLib` or their approved company library equivalents. Open the project in the agreed Altium release and check sheet hierarchy, symbol-to-footprint and pin-to-pad mapping, connectivity, layers and stackup, outline, cutouts, holes, rules, and variant populations. Run Altium project validation and PCB DRC. Include PDF, STEP, BOM and manufacturing exports alongside the editable files.
5. **Bring up V1.** Measure the supplies and current at startup, in sleep and with the radio active. Read IIS3DWB `WHO_AM_I = 0x7B` at 1 MHz, then capture full-rate data at the normal 5 MHz setting. Run `scripts/capture_xyz.py verify` on a recording and inspect the FIFO, SPI and tag counters. Repeat with LoRa transmitting once that firmware path exists. Check timer wake and test INT1 wake if that jumper option is populated. Verify both speed tracks over the specified levels and pulse rates. Measure vibration, speed and load with a common time base, then compare the mounted vibration response against a reference accelerometer up to 6 kHz. [Current bring-up procedure](../firmware/erste-inbetriebnahme.md)

## Local toolchain

- KiCad 8.0.9 was unpacked from the verified official installer as a separate user-local copy. Start it from **KiCad 8.0.9 - Altium exchange** in the Windows Start menu. PDF and STEP exports of a bundled schematic/PCB demo passed; the KiCad libraries and shortcut were verified.
- KiCad 10.0.8 is available. The Altium PCB reference was imported into a temporary copy with `kicad-cli pcb import`, then the outline and holes were measured.
- Altium Designer Agile 26.11.1.28 is installed locally and the KiCad Importer DLL was found. The company target version and an end-to-end editable import still need verification.
- FreeCAD 26.3.0 was installed for the current Windows user. The FreeCAD console opened the GSV enclosure STEP file and found solid geometry. [FreeCAD release](https://www.freecad.org/releases/26-3/)
- PartsPlan, Context7 and the PDF tools are available. Seeed KiCad MCP is optional for scripted netlist inspection and rule checks. KiCad and its CLI cover those checks for V1. [Seeed KiCad MCP](https://github.com/Seeed-Studio/kicad-mcp-server)
