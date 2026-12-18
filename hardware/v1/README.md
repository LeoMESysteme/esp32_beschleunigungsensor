# V1 CAD draft

Engineering draft of the modular sensor node, not released for manufacture. It consists of two KiCad 8.0.9 projects: a carrier for the Seeed XIAO ESP32S3 with the Wio-SX1262, and a screw-mounted IIS3DWB daughterboard.

The node mounts to the stationary bearing housing of a machine shaft. It measures vibration, speed and load at the same time and is powered from the XIAO's USB-C.

[Implementation plan](../../docs/todo/modular-sensor-pcb.md) · [Review checklist](../../docs/todo/modular-sensor-pcb.md#review-checklist) · [Claude review](../../docs/todo/modular-sensor-pcb-review.md) · [V1.1 rework plan](../../docs/todo/modular-sensor-pcb-v1.1.md)

## Contents

| Path | Content |
| --- | --- |
| [carrier/](carrier/) | Carrier schematic, 4-layer PCB, project library `V1`, BOM, PDF and STEP |
| [vibration/](vibration/) | IIS3DWB daughterboard schematic, 4-layer PCB, project library, BOM, PDF and STEP |
| [overview.svg](overview.svg) | Assembly concept with connector functions |
| [layout.html](layout.html) | Layer viewer for both boards |
| [fit.md](fit.md) | Static enclosure fit against the GSV-32L4 case STEP, including the 13 × 7 mm USB-C opening |
| [3d/](3d/) | Seeed XIAO ESP32S3 v2 model, enclosure, spacer and DF40 parts, and `assign_models.py`, which assigns the 3D models to both boards |
| [renders/](renders/) | KiCad and Blender renders, see [Renders](#renders) |
| [tools/](tools/) | Board generator, checks and render scripts, see [Regenerate](#regenerate) |

The `bom.csv` files list every reference with its value or candidate part, footprint, population (`Fit`, `DNP`, `Bridge`, `Mechanical`) and placement. `TBD` marks parts that wait for the speed sensor datasheet.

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

`python hardware/v1/tools/render_blender.py [view ...]` exports the carrier, the daughterboard and the accessories as GLB files with KiCad 10. `blender_scene.py` renders them with Blender Cycles on the CPU: black glossy solder mask, ENIG gold, tin terminals, silkscreen, a bundled Blender studio HDRI, a soft key light, floor shadows and depth of field. The views are written as `renders/photo-*.jpg`.

| Setting | Value |
| --- | --- |
| Blender | 5.3.1, portable installation. Set `BLENDER` to its `blender.exe` if it is not under `C:\Users\PaulBrand\Tools\blender-5.3.1-windows-x64` |
| Size | 2400 × 1500 px; the daughterboard views 1950 × 1500 px |
| Samples | `RENDER_SAMPLES`, default 128 per pixel |
| Time | About 2–4 min per view on an 8-core desktop CPU |

| | |
| --- | --- |
| ![Assembly, front](renders/photo-assembly-front.jpg) | ![Carrier, front](renders/photo-carrier-front.jpg) |
| ![Assembly, rear](renders/photo-assembly-rear.jpg) | ![Assembly, top](renders/photo-assembly-top.jpg) |
| ![Carrier, bottom](renders/photo-carrier-bottom.jpg) | ![J1 DF40 receptacle](renders/photo-j1-detail.jpg) |
| ![Daughterboard](renders/photo-vibration.jpg) | ![Daughterboard, underside with the DF40 plug](renders/photo-vibration-bottom.jpg) |
| ![Enclosure, open](renders/photo-enclosure-open.jpg) | ![Enclosure, closed](renders/photo-enclosure-closed.jpg) |

![ME logo in bare ENIG copper on the daughterboard](renders/photo-logo.jpg)

### KiCad renders

`python hardware/v1/tools/render.py` renders the views below into [renders/](renders/) with KiCad 10 (floor, shadows, stackup colours). The boards themselves stay in KiCad 8 format.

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

## Check status

ERC and DRC with schematic parity report 0 violations and 0 unconnected pads on both boards. The pin assignments of U1–U4, J1–J4, the bridges, links and input stages were checked against the exported netlists, and J1 matches on both boards. Open points are in the [review checklist](../../docs/todo/modular-sensor-pcb.md#review-checklist).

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
