# V1 sensor node PCB (CAD draft)

[Project overview](../../README.md) · [Enclosure fit](fit.md) · [Verification](verification/README.md) · [V1.1 rework plan](../../docs/todo/modular-sensor-pcb-v1.1.md) · [Implementation plan](../../docs/todo/modular-sensor-pcb.md) · [Review checklist](../../docs/todo/modular-sensor-pcb.md#review-checklist) · [Claude review](../../docs/todo/modular-sensor-pcb-review.md)

> [!NOTE]
> **In short**
>
> - Engineering draft of the modular sensor node, **not released for manufacture**. Two KiCad 8.0.9 projects: a **carrier** for the Seeed XIAO ESP32S3 with the Wio-SX1262, and a screw-mounted **IIS3DWB daughterboard**.
> - The node mounts to the stationary bearing housing of a machine shaft. It measures vibration, speed and load at the same time and is powered from the XIAO's USB-C.
> - ERC and DRC report 0 violations on both boards; the [verification](verification/README.md) collects every further check. The [V1.1 rework plan](../../docs/todo/modular-sensor-pcb-v1.1.md) turns the draft into an orderable prototype.
> - Scripts in [tools/](tools/) generate both boards. Change the design there, not in the KiCad files, until the layout is frozen for company review.

![Blender render of the V1 assembly: black carrier with the XIAO ESP32S3 footprint and USB-C socket, the vibration daughterboard with the IIS3DWB stacked on the left](renders/photo-assembly-front.jpg)

## The two boards

| | Carrier | Vibration daughterboard |
| --- | --- | --- |
| Job | Holds the XIAO ESP32S3 with the stacked Wio-SX1262 radio, the speed input, the load port and the debug UART | Carries the IIS3DWB, screwed rigidly to the carrier so that the sensor couples to the enclosure |
| Size | 52.60 × 29.50 mm (54.50 mm before the [USB-C rework](fit.md#usb-c-access)) | 9.90 × 26.30 mm |
| Outline | **F2** (owner's choice, 2026-12-21): every corner exactly 90°. Left: R5.5 quarter-arc cutouts about the case columns with straight legs at x = 7.0 and y = 7.0 / 22.5. Right: legs at x = 47.5, R4 inside corners and a 16.7 mm wide USB tab with straight edges at y = 6.4 / 23.1 and sharp tips at x = 52.6. [Outline study, section F](verification/outline-study/outline-study.md#f-every-corner-at-most-90) · [Fit](fit.md#outline-f2) | Rectangle |
| Layers | 4, 1.60 mm | 4, 1.60 mm |
| Main parts | U1 XIAO ESP32S3, U2 TCA9536 I/O expander, U3 and U4 TPS22919 load switches, Q1 and Q2 speed input stages, D5 and D6 PESD24VS1UA | U1 IIS3DWB and its decoupling |
| Folder | [carrier/](carrier/) | [vibration/](vibration/) |

![Assembly concept: scaled top view of the carrier with the vibration daughterboard over the left screws, the XIAO and Wio-SX1262 at the right with USB-C facing out, J3 along the left edge, J2 in the middle and J4 at the bottom](overview.svg)

*Assembly concept of the first V1 draft with the connector functions. Since then J1 has become a Hirose DF40 pair ([decision D3](../../docs/todo/modular-sensor-pcb-v1.1.md#2-decisions-before-the-rework)), the carrier is 1.9 mm shorter and has the F2 outline with 90° corners; the connector functions are unchanged.*

## Key specs

| Item | Value |
| --- | --- |
| MCU | Seeed XIAO ESP32S3 on the carrier, Wio-SX1262 LoRa module on the XIAO's board-to-board socket |
| Sensor | IIS3DWB on the daughterboard, SPI shared with J2 and the Wio-SX1262 |
| Power | XIAO USB-C only. No battery in V1 |
| Board-to-board | J1, Hirose DF40, 12 contacts, 1.5 mm stack height. The two M2.5 spacers and screws carry the daughterboard; the connector only carries signals |
| Connectors | J2 load port, J3 speed sensor, J4 UART0 debug, see [Connectors](#connectors) |
| Mounting | Two Ø2.60 mm holes at (9.75, 4.75) and (9.75, 24.75) mm on both boards, on the left enclosure bosses. The lid presses the carrier onto the right bosses ([decision D2](../../docs/todo/modular-sensor-pcb-v1.1.md#2-decisions-before-the-rework)) |
| Enclosure | GSV-32L4 case (Hammond 1551WH) with a 13 × 7 mm USB-C opening in the end wall. [Enclosure fit](fit.md) |
| Finish | Black solder mask, white silkscreen, ENIG, ME logo in bare gold-plated copper ([decision D6](../../docs/todo/modular-sensor-pcb-v1.1.md#2-decisions-before-the-rework)) |
| Design tool | KiCad 8.0.9, so that the company Altium importer can read the projects. Renders use KiCad 10 and Blender |

### Connectors

| Ref | Function | Part in V1 |
| --- | --- | --- |
| J1 | Sensor link between carrier and daughterboard | DF40B-12DS-0.4V receptacle on the carrier, DF40C-12DP-0.4V plug on the daughterboard underside. [Contacts](#j1-contacts) |
| J2 | Internal load measurement port: I²C load front end, `VMEAS` switched by U3 | 2 × 6 pin header, 1.27 mm, placeholder |
| J3 | Remote speed sensor, five contacts, every contact configurable | 2.00 mm pin header, placeholder. The contact assignment is a bench proposal until the speed sensor datasheet exists |
| J4 | UART0 debug: `TX`, `RX`, `GND` | 3-pin header, placeholder |

## View and open the design

| To … | Open | With |
| --- | --- | --- |
| Read the schematics | [carrier.pdf](carrier/carrier.pdf), [vibration.pdf](vibration/vibration.pdf) | Any PDF viewer |
| Browse the copper layers of both boards | [layout.html](layout.html) | A browser, offline |
| Look at the boards in 3D | [Renders](#renders) | Images in this page |
| Check the mechanics | [carrier.step](carrier/carrier.step), [vibration.step](vibration/vibration.step), [assembly.step](assembly.step) | FreeCAD or any STEP viewer |
| Read the parts lists | [carrier/bom.csv](carrier/bom.csv), [vibration/bom.csv](vibration/bom.csv) | A spreadsheet |
| Edit the projects | [carrier.kicad_pro](carrier/carrier.kicad_pro), [vibration.kicad_pro](vibration/vibration.kicad_pro) | KiCad 8.0.9 (**KiCad 8.0.9 - Altium exchange** in the Start menu) |

The `bom.csv` files list every reference with its value or candidate part, footprint, population (`Fit`, `DNP`, `Bridge`, `Mechanical`) and placement. `TBD` marks parts that wait for the speed sensor datasheet.

### Contents

| Path | Content |
| --- | --- |
| [carrier/](carrier/) | Carrier schematic, 4-layer PCB, project library `V1`, BOM, PDF and STEP |
| [vibration/](vibration/) | IIS3DWB daughterboard schematic, 4-layer PCB, project library, BOM, PDF and STEP |
| [overview.svg](overview.svg) | Assembly concept with connector functions |
| [layout.html](layout.html) | Layer viewer for both boards |
| [fit.md](fit.md) | Static enclosure fit against the GSV-32L4 case STEP, including the 13 × 7 mm USB-C opening |
| [verification/](verification/README.md) | Design rule, wiring, circuit simulation, signal integrity and fit checks of the V1 design |
| [3d/](3d/) | Seeed XIAO ESP32S3 v2 model, enclosure, spacer and DF40 parts, and `assign_models.py`, which assigns the 3D models to both boards |
| [renders/](renders/) | KiCad and Blender renders, see [Renders](#renders) |
| [tools/](tools/) | Board generator, checks and render scripts, see [Regenerate](#regenerate) |

## Status and checks

ERC and DRC with schematic parity report 0 violations and 0 unconnected pads on both boards. The pin assignments of U1–U4, J1–J4, the bridges, links and input stages were checked against the exported netlists, and J1 matches on both boards. Open points are in the [review checklist](../../docs/todo/modular-sensor-pcb.md#review-checklist).

| Check | Where |
| --- | --- |
| Netlists, pin maps, layer viewer and README links | `tools/check.py`, run by `tools/build.ps1` ([Regenerate](#regenerate)) |
| Ground planes and speed input spacing | `tools/coupling.py`. On V1 it lists the open findings as `OPEN` |
| Fit in the enclosure | [Enclosure fit](fit.md). The check used the earlier 3.00 mm spacer gap and is repeated with the populated stack in V1.1 package 5 |
| Wiring against datasheets, circuit simulations, signal integrity, and what only a prototype can show | [V1 PCB verification](verification/README.md) |

## What is open

The [V1.1 rework plan](../../docs/todo/modular-sensor-pcb-v1.1.md) lists the review findings R1–R12, the decisions D1–D7 and eight work packages up to a small prototype batch. In short:

- **Open decisions:** D1 (generator as master, assumed), D4 (speed input topology), D5 (J2 bus protection) and D7 (temperature at the bearing housing). [Part selection](../../docs/todo/modular-sensor-pcb-v1.1-parts.md) proposes parts for D4 and D5.
- **Next work:** the V1.1 layout (package 4: solid GND planes, spacing of the speed inputs, no tracks under the IIS3DWB), the fit with the populated stack (package 5), and silkscreen and fabrication data (package 6).
- **Later:** company Altium import, independent review and a prototype batch, and the fit into the BOPLA rail enclosure ([section 7](../../docs/todo/modular-sensor-pcb-v1.1.md#7-rail-enclosure-bopla-euromas-x-xt-090604-wl)).

## MCU pin map

| XIAO pad | GPIO | Net | Function |
| --- | --- | --- | --- |
| D0 | 1 | `RPM_A` | Speed track A, inverting input stage Q1 |
| D1 | 2 | `IRQ` | Speed track B through R33 (0 Ω, fitted). Open bridges: R14 IIS3DWB INT1, R15 J2 DRDY, R34 J1 INT2. Connect exactly one source |
| D2 | 3 | `STRAP` | Strapping pin. R9 to J2 `CS2` stays open until the boot and radio checks |
| D3 | 4 | `CS1_IO` | IIS3DWB CS through R8 |
| D4, D5 | 5, 6 | `SDA`, `SCL` | J1, J2 load port and U2 I/O expander |
| D6, D7 | 43, 44 | `TX`, `RX` | J4 UART0 debug |
| D8, D9, D10 | 7, 8, 9 | `SCK`, `MISO`, `MOSI` | SPI shared by J1, J2 and the Wio-SX1262 |

These are MCU-side assignments. The J3 contact assignment is a bench proposal until the speed sensor datasheet exists.

### J1 contacts

Hirose DF40, 12 contacts. The odd contacts form the row towards the IIS3DWB.

| Contact | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Carrier net | `V3` | `GND` | `MOSI` | `SDA` | `MISO` | `SCL` | `SCK` | `INT2` | `CS1` | `CS2_S` | `INT1` | `GND` |
| Daughterboard (IIS3DWB) | 3V3 | GND | SDI | open | SDO | open | SCK | INT2 | CS | open | INT1 | GND |

No XIAO pin is free for `INT2` and `CS2`, so both reach the XIAO through open solder bridges onto shared nets:

- **R34** joins `INT2` to the shared `IRQ` net on D1, which already offers speed track B (R33), INT1 (R14) and DRDY (R15). Fit exactly one source.
- **R35** joins `CS2_S` to J2's `CS2`, which reaches D2 through R9. J1 and J2 cannot use CS2 at the same time.

The DF40 retention tabs (contacts 13–16) are unconnected.

## Configuration options

- **J3 speed connector.** Every contact has a series link (R16, R22–R25) and a TVS footprint (D3–D7). Fitted by default: GND on contact 2, track A on 3 and track B on 4, with PESD24VS1UA on both tracks. Supply (contact 1) and AUX (contact 5) stay open until the harness is defined.
- **Speed sensor supply.** U2 P1 switches U4. R31 selects switched USB 5 V, R32 switched 3.3 V. Never fit both. The battery build can add a switched boost supply for 10–30 V sensors.
- **Open-collector sensors.** Fit R21 and D2 for track A, R30 and D8 for track B.
- **Load port.** U2 P0 switches U3, which feeds `VMEAS` on J2. The load front end is polled over I²C, so DRDY stays optional.

## 3D models

The footprints use the KiCad 8 standard models through `${KICAD8_3DMODEL_DIR}` and the Seeed XIAO model through `${KIPRJMOD}/../3d/`. Run `python hardware/v1/3d/assign_models.py` again after regenerating a board.

| Part | Model |
| --- | --- |
| J1 | Hirose DF40 pair at 1.5 mm stack height ([decision D3](../../docs/todo/modular-sensor-pcb-v1.1.md#2-decisions-before-the-rework)): receptacle DF40B-12DS-0.4V on the carrier, plug DF40C-12DP-0.4V on the daughterboard underside. Hirose STEP models from `3d/hirose/`, turned into the footprint frame by `3d/make_parts.py` |
| J2–J4 | Generic 1.27 mm and 2.00 mm pin headers as placeholders until the connectors are selected |
| R14, R15, R34, R35, test points, holes | No model (solder bridges, probes and holes) |

**Hirose licence.** The DF40 models were downloaded from the Hirose product pages. Hirose allows them for internal use only and forbids passing them on or modifying them without written permission (`3d/hirose/Read me.pdf`). Keep them in the private repository. Without them, `make_parts.py` falls back to blocks with the catalogue body sizes.

The STEP exports leave out DNP parts. `carrier.step` and `vibration.step` contain the single boards; `assembly.step` contains the carrier with the daughterboard and spacers.

### Assembly view

`assign_models.py` also adds two board-only footprints to the carrier: **A1** holds the daughterboard and its two M2.5 spacers, **A2** the GSV-32L4 enclosure. They have no pads, no schematic symbol and no BOM or placement entry. The stack height is `STACK_GAP` in `assign_models.py`: 1.5 mm, the mated height of the DF40 pair. `3d/make_parts.py` (FreeCAD) writes the enclosure parts from the company assembly model, the spacer and the DF40 parts.

In the KiCad 3D viewer, open the appearance panel on the right and switch:

| Checkbox | Effect |
| --- | --- |
| Models marked DNP | Shows or hides the enclosure (A2) and the unpopulated parts |
| Models not in POS file | Shows or hides the daughterboard and the enclosure (A1 and A2) |

## Renders

### Photorealistic renders (Blender Cycles)

| | |
| --- | --- |
| ![Assembly, front](renders/photo-assembly-front.jpg) | ![Carrier, front](renders/photo-carrier-front.jpg) |
| ![Assembly, rear](renders/photo-assembly-rear.jpg) | ![Assembly, top](renders/photo-assembly-top.jpg) |
| ![Carrier, bottom](renders/photo-carrier-bottom.jpg) | ![J1 DF40 receptacle](renders/photo-j1-detail.jpg) |
| ![Daughterboard](renders/photo-vibration.jpg) | ![Daughterboard, underside with the DF40 plug](renders/photo-vibration-bottom.jpg) |
| ![Enclosure, open](renders/photo-enclosure-open.jpg) | ![Enclosure, closed](renders/photo-enclosure-closed.jpg) |

![ME logo in bare ENIG copper on the daughterboard](renders/photo-logo.jpg)

**Routing views.** Both boards side by side, without solder mask and parts, on a dark laminate so that the outer copper layers are readable. The inner layers In1 and In2 are not shown; use [layout.html](layout.html) for them.

| Top side (F.Cu) | Bottom side (B.Cu, board turned over about its long axis) |
| --- | --- |
| ![Routing of the top side of the carrier and the daughterboard, without solder mask](renders/photo-layout-top.jpg) | ![Routing of the bottom side of the carrier and the daughterboard, without solder mask](renders/photo-layout-bottom.jpg) |

`python hardware/v1/tools/render_blender.py [view ...]` exports the carrier, the daughterboard and the accessories as GLB files with KiCad 10. `blender_scene.py` renders them with Blender Cycles on the CPU: black glossy solder mask, ENIG gold, tin terminals, silkscreen, a bundled Blender studio HDRI, a soft key light, floor shadows and depth of field. The views are written as `renders/photo-*.jpg`.

**Tracks under the mask.** On a real black board the mask follows the copper, so tracks show as slightly raised, glossier lines. `blender_scene.py` first renders a top-down map of each copper side of each board, then uses it as a 25 µm bump on the mask and to make the mask over copper slightly lighter and glossier (`RELIEF`, `MASK_CU`). The boards stay black with gold pads; the routing views (`layout-top`, `layout-bottom`) hide the mask completely.

| Setting | Value |
| --- | --- |
| Blender | 5.3.1, portable installation. Set `BLENDER` to its `blender.exe` if it is not under `C:\Users\PaulBrand\Tools\blender-5.3.1-windows-x64` |
| Size | 2400 × 1500 px; the daughterboard views 1950 × 1500 px |
| Samples | `RENDER_SAMPLES`, default 128 per pixel |
| Time | About 2–4 min per view on an 8-core desktop CPU, plus about 20 s once for the copper maps |

### KiCad renders

`python hardware/v1/tools/render.py` renders the views below into [renders/](renders/) with KiCad 10 (floor, shadows, stackup colours). The boards themselves stay in KiCad 8 format. The render copies give the black mask about 70 % opacity instead of KiCad's predefined "Black", so the tracks under it show as brown lines; the board files keep "Black". The daughterboard in the assembly views is a STEP model with an opaque mask.

| Carrier | With daughterboard |
| --- | --- |
| ![Carrier, front](renders/carrier-front.jpg) | ![Assembly, front](renders/assembly-front.jpg) |
| ![Carrier, rear](renders/carrier-rear.jpg) | ![Assembly, rear](renders/assembly-rear.jpg) |
| ![Carrier, top](renders/carrier-top.jpg) | ![Assembly, top](renders/assembly-top.jpg) |
| ![Carrier, bottom](renders/carrier-bottom.jpg) | ![Daughterboard](renders/vibration.jpg) |
| ![Enclosure, open](renders/enclosure-open.jpg) | ![Enclosure, closed](renders/enclosure-closed.jpg) |

![ME logo in bare ENIG copper on the daughterboard](renders/logo.jpg)

### Decision sheets

Made for the V1.1 decisions, labels in German: [J1 connector options](renders/j1-options.png) (D3) and [colour variants](renders/colour-variants.png) (D6).

## Regenerate

The boards are generated by scripts in [tools/](tools/):

| Script | Task |
| --- | --- |
| `gen.py` | Schematics, BOMs and project libraries |
| `pcb.py`, `route.cpp` | Placement and routing with the grid router. It negotiates congestion (PathFinder): every pass reroutes all nets and makes shared grid cells more expensive until no cell is shared, so the net order in `-Order` is only a hint. |
| `view.py` | Layer viewer |
| `check.py` | Netlists, pin maps and README links |
| `coupling.py` | Whether In1 and In2 are single GND planes, and where speed input nodes run closer than 0.5 mm to other nets. On V1 it lists these as `OPEN` |
| `render.py`, `render_blender.py` | [Renders](#renders) |

One command regenerates, checks and exports both boards:

```powershell
powershell -ExecutionPolicy Bypass -File hardware/v1/tools/build.ps1
```

It needs KiCad 8.0.9 and the Visual Studio 2022 C++ tools, which compile the router once. Intermediate files, ERC and DRC reports and netlists go to `%TEMP%\pcb-v1-build`. Change the design in the scripts, not in the generated files, until the layout is frozen for company review.

`PCB_V11_LAYOUT=1` switches on the V1.1 layout rules: routing on F.Cu and B.Cu only so that In2 stays a solid GND plane, 0.5 mm spacing for speed input nodes, GND vias next to signal vias and no tracks under the IIS3DWB. The coupling check then fails on any violation. The router connects every net under these rules, but not every signal via gets a GND via yet, so they wait for the V1.1 placement ([rework plan, package 4](../../docs/todo/modular-sensor-pcb-v1.1.md#3-work-packages)).

Edit the KiCad projects in KiCad 8.0.9 (**KiCad 8.0.9 - Altium exchange** in the Start menu) so that the company Altium importer can read them.
