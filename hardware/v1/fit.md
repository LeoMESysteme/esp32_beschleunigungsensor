# V1 static enclosure fit

The bare carrier, vibration PCB and XIAO PCB fit the GSV enclosure model at the checked placement. The unmodified short wall still intersects the USB-C receptacle and blocks plug insertion. The provisional wall relief clears all modeled XIAO solids. USB plug access and the complete stack remain open.

> **Stack height changed since this check.** The fit below used a 3.00 mm spacer gap from the first V1 draft. J1 is now a Hirose DF40 pair at 1.5 mm stack height ([V1 README](README.md#3d-models)), so the vibration PCB sits at z = 3.10–4.70 mm. Board outlines and holes are unchanged. Repeat the check with the populated STEP files in [V1.1 package 5](../../docs/todo/modular-sensor-pcb-v1.1.md#3-work-packages).

## Setup

The check used FreeCAD 26.3 solid intersections and minimum distances between KiCad STEP exports of [the carrier](carrier/carrier.kicad_pcb) and [the vibration PCB](vibration/vibration.kicad_pcb) and `GSV-32L4_SG_Gesamtkonstruktion_Bohrungen_R01.step` from the GSV-32L4 project. The carrier was aligned to the reference PCB by its bounding rectangle and seated on the case bosses at z = 0. Coordinates below are in millimetres, relative to the carrier’s upper-left bounding corner in top view, with x right and y down. Both boards are 1.60 mm thick. A 3.00 mm spacer gap puts the vibration PCB at z = 4.60–6.20 mm.

The fit uses all 37 solids of the Seeed XIAO ESP32S3 v2 STEP. Its PCB envelope is centred on the current carrier footprint at (42.983, 14.75), with the PCB underside at z = 1.60 mm and USB-C facing +x. The placement assumes nominal seating on the carrier. [Seeed XIAO model source](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/#mechanical-design)

## Results

| Item | Result at nominal geometry |
| --- | --- |
| Carrier PCB, 54.50 × 29.50 mm | No volume intersection with the case bottom, lid, gasket or lid screws. The bottom touches the boss seating plane. Minimum distance to the lid is 8.20 mm. |
| Vibration PCB, 9.90 × 26.30 mm | No volume intersection with those case parts. Minimum distances are 1.26 mm to the bottom and 3.62 mm to the lid. |
| Mounting | Both V1 boards have two Ø2.60 mm holes at (9.75, 4.75) and (9.75, 24.75). Both align with the left bosses. The right bosses at (44.75, 4.75) and (44.75, 24.75) contact the carrier underside and lack matching fastening holes. |
| Spacer bodies | Two trial 3.00 mm high annuli with Ø4.70 mm outside diameter and Ø2.60 mm bore contact both boards and clear the bottom and lid. Fastener heads, threads and screw engagement remain to be checked using the selected hardware. |
| XIAO PCB | Clears the unmodified bottom by at least 0.13 mm and the lid by 6.95 mm. |
| USB-C receptacle | The shell overlaps the unmodified short wall by 0.30 mm³, with up to 0.12 mm of overlap along x. It clears the lid by 3.74 mm. |
| Other XIAO solids | Clear the unmodified bottom by at least 0.62 mm and the lid by 5.00 mm. All XIAO solids clear the gasket and lid screws. |
| Wio-SX1262 | Its separate STEP measures 17.78 × 21.44 mm in plan and 7.30 mm overall in height. The 1.60 mm PCB has geometry extending 3.50 mm below and 2.20 mm above it in the model orientation. Its installed pose and stack clearances remain open. [Seeed Wio model source](https://wiki.seeedstudio.com/wio_sx1262_with_xiao_esp32s3_kit/#resource) |

## USB wall clearance for review

The unmodified case blocks the straight USB plug path. At z = 4.46 mm through the receptacle, the wall occupies x = 54.91–57.11 mm at y = 10.30, 14.75 and 19.20 mm.

An in-memory Boolean cut of the case bottom at x = 53.50–59.00, y = 8.50–21.00 and z = 1.25–7.50 mm clears all modeled XIAO solids. With this 12.50 × 6.25 mm candidate opening, the minimum distance to the modified bottom is 0.13 mm for the XIAO PCB, 1.44 mm for the USB-C shell and 1.43 mm for the other XIAO solids. Review the opening using the actual mating plug, including overmold, insertion travel, cable bend, tolerances and sealing.

Confirm the seating height, support at the two right bosses, selected spacer and screw hardware, and sensor coupling in a physical fit and vibration test. The case checks exclude the legacy electronics, glands and harnesses. The installed Wio, antenna, V1 connectors and other V1 components remain outside the checked geometry.
