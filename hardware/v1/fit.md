# V1 static enclosure fit

The bare carrier, vibration PCB and XIAO PCB fit the GSV enclosure model at the checked placement. The enclosure is a Hammond 1551WH (moulded marking, photos of 2026-12-18). The case model now has a milled 13 × 7 mm USB-C opening in the end wall, see [USB-C access](#usb-c-access). The carrier has the F2 outline with 90° corners since 2026-12-21, see [Outline F2](#outline-f2). The complete stack remains open.

> **Stack height changed since this check.** The fit below used a 3.00 mm spacer gap from the first V1 draft. J1 is now a Hirose DF40 pair at 1.5 mm stack height ([V1 README](README.md#3d-models)), so the vibration PCB sits at z = 3.10–4.70 mm. The holes are unchanged; the carrier outline changed to F2 and was checked again ([Outline F2](#outline-f2)). Repeat the check with the populated STEP files in [V1.1 package 5](../../docs/todo/modular-sensor-pcb-v1.1.md#3-work-packages).

## Setup

The check used FreeCAD 26.3 solid intersections and minimum distances between KiCad STEP exports of [the carrier](carrier/carrier.kicad_pcb) and [the vibration PCB](vibration/vibration.kicad_pcb) and `GSV-32L4_SG_Gesamtkonstruktion_Bohrungen_R01.step` from the GSV-32L4 project. The carrier was aligned to the reference PCB by its bounding rectangle and seated on the case bosses at z = 0. Coordinates below are in millimetres, relative to the carrier’s upper-left bounding corner in top view, with x right and y down. Both boards are 1.60 mm thick. A 3.00 mm spacer gap puts the vibration PCB at z = 4.60–6.20 mm.

The fit uses all 37 solids of the Seeed XIAO ESP32S3 v2 STEP. Its PCB envelope was centred on the carrier footprint at (42.983, 14.75) for this check; the footprint now sits at (40.70, 14.75), see [USB-C access](#usb-c-access), with the PCB underside at z = 1.60 mm and USB-C facing +x. The placement assumes nominal seating on the carrier. [Seeed XIAO model source](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/#mechanical-design)

## Results

| Item | Result at nominal geometry |
| --- | --- |
| Carrier PCB, 54.50 × 29.50 mm (now 52.60 mm long, see [USB-C access](#usb-c-access)) | No volume intersection with the case bottom, lid, gasket or lid screws. The bottom touches the boss seating plane. Minimum distance to the lid is 8.20 mm. |
| Vibration PCB, 9.90 × 26.30 mm | No volume intersection with those case parts. Minimum distances are 1.26 mm to the bottom and 3.62 mm to the lid. |
| Mounting | Both V1 boards have two Ø2.60 mm holes at (9.75, 4.75) and (9.75, 24.75). Both align with the left bosses. The right bosses at (44.75, 4.75) and (44.75, 24.75) contact the carrier underside and lack matching fastening holes. |
| Spacer bodies | Two trial 3.00 mm high annuli with Ø4.70 mm outside diameter and Ø2.60 mm bore contact both boards and clear the bottom and lid. Fastener heads, threads and screw engagement remain to be checked using the selected hardware. |
| XIAO PCB (first position) | Clears the unmodified bottom by at least 0.13 mm and the lid by 6.95 mm. |
| USB-C receptacle (first position) | The shell overlaps the unmodified short wall by 0.30 mm³, with up to 0.12 mm of overlap along x. It clears the lid by 3.74 mm. |
| Other XIAO solids | Clear the unmodified bottom by at least 0.62 mm and the lid by 5.00 mm. All XIAO solids clear the gasket and lid screws. |
| Wio-SX1262 | Its separate STEP measures 17.78 × 21.44 mm in plan and 7.30 mm overall in height. The 1.60 mm PCB has geometry extending 3.50 mm below and 2.20 mm above it in the model orientation. Its installed pose and stack clearances remain open. [Seeed Wio model source](https://wiki.seeedstudio.com/wio_sx1262_with_xiao_esp32s3_kit/#resource) |

## Outline F2

**Chosen by the owner on 2026-12-21** from the [outline study, section F](verification/outline-study/outline-study.md#f-every-corner-at-most-90). Every corner of the carrier outline is exactly 90°, and no diagonal flank or small tangent fillet remains. The overall size stays 52.60 × 29.50 mm and the area grows by 17.5 mm² to 1408.3 mm².

| Side | Shape (carrier coordinates, mm) |
| --- | --- |
| Left | Quarter arcs R5.5 about the column axes (1.5, 1.5) and (1.5, 28.0). Straight legs at x = 7.0 meet the top and bottom edges at 90°; legs at y = 7.0 and 22.5 meet the left edge at 90° |
| Right | Legs at x = 47.5 from the long edges to y = 2.4 (27.1), R4 inside corners about (51.5, 2.4) and (51.5, 27.1), straight USB tab edges at y = 6.4 and 23.1, sharp 90° tips at x = 52.6. The tab is 16.7 mm wide (15.0 mm before) |

The generator holds the outline in `edge` in [pcb.py](tools/pcb.py). Copper keepouts follow it with discs over the arcs and rectangles over the legs, 0.2 mm beyond the edge like the straight-edge bands.

**Check of 2026-12-21** with FreeCAD 26.3 on the regenerated `assembly.step` against `case_bottom.step`, `case_lid.step` and `case_gasket_screws.step`, probing the outline at z = 0.02, 0.8 and 1.58 mm:

| Item | Result in the case model |
| --- | --- |
| Carrier | No volume intersection with the case bottom, lid, gasket or lid screws; seated on the bosses, 8.20 mm below the lid |
| Long edges and leg corners at the walls | 0.29 mm to the side walls, as before |
| Left R5.5 arcs | 1.08 mm radial to the R4.42 column corners ([study](verification/outline-study/outline-study.md#1-case-columns-and-bosses)); the nearest case surface along the arcs is the left boss flank below the board, 0.99 mm away |
| Right R4 inside corners | At least 0.70 mm to the columns |
| USB tab tips (52.6, 6.4) and (52.6, 23.1) | **0.50 mm** (0.496 mm) to the R4.42 column corners, the closest point to a column. About 0.40 mm at the physical columns, which stand about 0.1 mm closer per side |
| Copper to edge | 0.37 mm at least (a `VBUS` track beside the bottom right leg); XIAO pads 1 and 14: 0.64 mm; holes H1 and H2: 1.70 mm |
| XIAO PCB | 0.99 mm from the case, unchanged. Its courtyard overhangs the tab edge by 1.4 mm (R7), the module PCB by about 0.5 mm |
| USB-C access | Unchanged: receptacle front at x = 52.70 mm, 4.41 mm behind the outer wall face; the plug overmold envelope passes the opening with 0.25 mm and clears the carrier by 0.10 mm |

## USB-C access

**The XIAO moved 2.3 mm away from the end wall.** The two corner columns at the USB end carry the lid screws. In the model they narrow towards the wall: 20.2 mm apart at x = 50 mm, 18.5 mm at x = 51.2 mm and 17.8 mm from x = 52.5 mm. In the physical Hammond 1551WH they measure about 17.6 mm, narrower than the 17.8 mm XIAO ESP32S3 PCB, so the XIAO did not fit between them at its first position (footprint x = 42.983 mm, PCB end at x = 53.46 mm). A XIAO ESP32C3 is slightly narrower and does slide in; the ESP32S3 does not (test of 2026-12-18). The measured end wall is 2.22 mm thick, matching the model.

The footprint now sits at x = 40.70 mm, in front of the columns. The carrier tab is 1.9 mm shorter and ends at x = 52.60 mm, just behind the receptacle front, so a plug overmold does not land on the board. Results in the case model:

| Item | Result in the case model |
| --- | --- |
| XIAO PCB | x = 30.22–51.18 mm; 0.99 mm from the case, at the column fillet. With the physical columns about 0.2 mm narrower, about 0.3 mm remains on each side. |
| Other XIAO solids | No overlap |
| Receptacle front | x = 52.70 mm, 2.1 mm inside the inner wall face and 4.41 mm behind the outer face |
| Plug overmold, 12.35 × 6.5 mm, 2.75 mm corner radius | Passes the opening with 0.25 mm clearance and clears the carrier by more than 0.1 mm |
| Carrier | Outline shortened at the tab, seated on the bosses. With the F2 outline the tab is 16.7 mm wide and has sharp 90° tips; the USB-C results are unchanged ([Outline F2](#outline-f2)) |

The plug therefore reaches through the wall and about 2.2 mm into the case to latch. The 13 × 7 mm opening guides the overmold straight onto the receptacle. Confirm with the cables in use that the plug body is at least 4.5 mm long in front of the overmold step, and confirm the XIAO position on the first assembled carrier.

**Opening in the case model.** [make_parts.py](3d/make_parts.py) cuts the end wall of `case_bottom.step`:

| Property | Value |
| --- | --- |
| Size | 13.0 × 7.0 mm, 3.0 mm corner radius, through the wall |
| Centre | Board centre line (y = 14.75 mm), 4.5 mm above the boss seat (carrier underside) |
| XIAO clearance | All XIAO solids clear the opening edges |
| Plug overmold | A 12.35 × 6.5 mm envelope reaches the receptacle face with 0.25 mm clearance per side |
| Corner columns | About 2 mm of wall remains on each side |

Check the opening against the cables in use before milling: measure the overmold width and height, and confirm that the plug latches with the board seated on the bosses. The opening breaks the enclosure seal; close it with a rubber cap if the node needs protection. The large BOPLA rail enclosure needs no USB opening.

Confirm the seating height, support at the two right bosses, selected spacer and screw hardware, and sensor coupling in a physical fit and vibration test. The case checks exclude the legacy electronics, glands and harnesses. The installed Wio, antenna, V1 connectors and other V1 components remain outside the checked geometry.
