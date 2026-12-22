# Layout study: ESP32-S3 carrier without the Wio-SX1262

[Hardware overview](../../README.md) · [Enclosure fit of Rev A](../../fit.md) · [Outline study](../outline-study/outline-study.md) · [P4 wiring](../p4-sensoranschluss.md) · [Verification](../README.md)

> [!NOTE] Design history of 2026-12-21, compared with Rev A on 2026-12-22
> This study prepared [carrier Rev A](../../README.md). Rev A took over most of it and changed the antenna, the cable entries and the load interface. For the present board use the hardware overview and the enclosure fit. This page explains why the board looks the way it does.

The question was: can the carrier drop the stacked radio module Wio-SX1262 and use an ESP32-S3 module "between the columns" of the case? The carrier also had to take a soldered SD NAND (a flash memory chip that behaves like an SD card), cables through the four Ø4.9 mm wall holes of the machining drawing, and a 2.4 GHz antenna inside the case.

The answer was yes, with the XIAO ESP32S3 pushed against the USB end wall. All dimensions come from the case and part models unless a line says "physical test". Radio behaviour was never measured here, only judged from distances.

## Result and what Rev A does

"Holds" means that the built design follows the study.

| Topic | Result of the study | Rev A | Holds? |
| --- | --- | --- | --- |
| Module | XIAO ESP32S3, no Wio | XIAO ESP32S3 Standard | Yes |
| XIAO position | PCB end 0.10 mm from the inner USB end wall, centre at x = 44.21 | Centre at (44.212, 14.75) | Yes |
| USB-C | Cut that passes only the receptacle shell, silicone cap | 9.2 × 3.5 mm cut with cap, about 1.05 mm higher than drawn ([fit](../../fit.md#usb-c-access)) | Yes, size and height corrected |
| Outline | 1310 mm²: left edge at x = 7, USB tab to x = 54.5, lower edge cut back 0.6 mm for the antenna | About 1332 mm² (computed from the outline, coax slot not subtracted): same left edge and tab, tab corners R1.5, lower edge straight at y = 29.5 | Partly |
| Antenna A-02 | Bent into an L on the long wall | Flat on the case floor under the carrier, one corner of 7.8 × 3.1 mm cut off ([fit](../../fit.md#antenna)) | No |
| Vibration sensor | External IIS3DWB head, M8 6-pin socket opposite USB-C, 4-wire SPI | The same | Yes |
| M8 leads to P4 | PicoBlade header or six solder pads | Six plated solder holes | Yes, second option |
| Series resistors for the sensor cable | 33 Ω at both ends | 82 Ω for SCK, MOSI and CS on the carrier, 33 Ω for MISO at the head ([simulation](../README.md#spi-and-power-estimates)) | No |
| Cables through the long wall | P1 speed, P2 battery, P3 load, hole 4 for a vent | P2 battery at x = 21.40, P1 speed at x = 33.10. The two outer holes are not used | Partly |
| Load interface J2 | P3 for a digital GSV-pico or an analog bridge | P3 and the digital interface removed. The bridge uses P4 instead of the vibration sensor | No |
| Power path | PMEG1020EH, PTC or 0 Ω, TPS63031, XIAO 3V3 pad | The same, with the open link R1 before the 3V3 pad | Yes, back-feed test open |
| Speed inputs | Two Schmitt-trigger channels on the underside | The same | Yes |
| I/O expander | TCA6408A, eight ports assigned | The same ports P1 to P7. P0 is unused | Yes |
| SD NAND | Underside, chip select on GPIO41 | The same, now under the XIAO | Yes |
| LoRa | SX1262 module as an option on the underside | No LoRa module | No |
| IIS3DWB on the carrier | Optional footprint | Removed | No |

## Variants compared

First round, before the feedback. Areas in mm². "Free" is the area left on top after all blocks and kept parts.

| | A: XIAO ESP32S3 (chosen) | B: ESP32-S3-WROOM-1U | C: ESP32-S3-MINI-1U |
| --- | --- | --- | --- |
| Module size | 17.78 × 20.96 mm | 18.0 × 19.2 mm | 15.4 × 15.4 mm |
| Where it fits | At the USB end | Only in the middle of the board | Between the columns, but its antenna plug competes with USB-C. Drawn in the middle |
| Board area / free area | 1408 / 500 | 1455 / 538 | 1455 / 621 |
| Earlier parts to place again | 31 | 53 | 46 |
| For | Regulator, charger, USB-C and buttons are on the module. No new USB or boot circuit | 8 MB PSRAM as on the XIAO, many free pins | Smallest module, most free area |
| Against | Tight between the columns. The solder joints take the plug force | Needs its own USB-C, regulator and boot circuit | As B. Only 2 MB PSRAM, the firmware needs more. Solder joints hidden below the module |
| Verdict | Chosen, later moved to the wall | Dropped | Dropped |

![Variants A, B and C in the case, seen from above](overview.svg)

The five USB-C options are compared in [section 3](#five-usb-c-options-at-the-end-wall) and the eight antenna placements in [section 14](#14-antenna-a-02-systematic-fit).

## Where to find what

| Section | What you find there | Still valid for Rev A? |
| --- | --- | --- |
| [1](#1-which-module-fits-between-the-columns) | Clear width between the USB-end columns, by height | Yes, model values. The real case is at least 0.04 mm wider at the XIAO |
| [2](#2-xiao-against-the-end-wall) | XIAO moved towards the wall step by step | Table yes. Conclusion replaced by section 12 |
| [3](#3-usb-c-cutout-in-the-end-wall) | Cut sizes and five USB-C options | Option A chosen. The mating estimate was too pessimistic |
| [4](#4-variants) | Variants A, B and C in detail | History |
| [5](#5-free-pins-and-sd-nand-chip-select) | Pins of the first round | No, see the [pin map](../../README.md#mcu-pin-map) |
| [6](#6-cable-entries-picoblade) | Wall holes, PicoBlade ratings, cable voltage drop | Ratings and voltage drop yes. Hole use no |
| [7](#7-power-input-path) | Power input of the first round | No, see section 16 |
| [8](#8-carrier-underside) | Free height below the board, keepouts | Yes: 4.0 mm to the floor. The antenna now takes part of it |
| [9](#9-antenna) | Antenna data, lid position | Data yes. Lid position no |
| [10](#10-conflicts), [11](#11-open-questions-for-the-owner) | Conflicts and questions of the first round | Answered |
| [12](#12-xiao-at-the-wall-confirmed-by-the-physical-test) | Physical test of the XIAO at the wall | Yes |
| [13](#13-carrier-block-plan-after-the-feedback) | Block plan, expander ports, pin map | Ports and pins yes, except P0, GPIO42 and J2. Placement no |
| [14](#14-antenna-a-02-systematic-fit) | Eight placements of the uncut antenna | Yes for the uncut film. Rev A cuts one corner |
| [15](#15-external-iis3dwb-head) | M8 link, clock limits, sensor head | Socket and contacts yes. Resistor values no. The head is [still a proposal](../p4-sensoranschluss.md) |
| [16](#16-power-path) | Power parts, back-feed question | Yes |
| [17](#17-j2-digital-gsv-pico-or-analog-bridge) | Digital or analog load interface | Analog part yes, now on P4 |
| [18](#18-lora-option) | Why the Wio-SX1262 does not fit below the XIAO | Yes |
| [19](#19-parts-shared-with-the-gsv-6pico-or-gsv-pico-and-new) | Parts by origin | Partly, use the [BOM](../../carrier/bom.csv) |
| [20](#20-conflicts-and-open-questions-after-the-feedback) | Conflicts and questions with their state in Rev A | Yes |
| [21](#21-decisions-after-the-study) | Decisions right after the study | Yes |

## Feedback that changed the study

The first round (sections 1 to 11) assumed that the case floor faces the machine. The project owner then answered, all on 2026-12-21. Where the rounds disagree, sections 12 to 21 win.

1. USB-C is only for setup and readout. USB option A (shell-only cut) is chosen, with the silicone dust cap of option C in the renders.
2. The lid faces the machine: the node is bolted to the machine by its lid flanges.
3. The physical test beats the model. A real XIAO with its PCB end against the inner wall fits between the columns, its receptacle sits in the milled 9 × 3.4 mm cut, and a cable plugs in fully with play.
4. Check systematically whether the supplied 37.4 × 17.5 mm antenna fits anywhere.
5. The IIS3DWB moves outside onto the machine: external head, cable of at most 30 cm through a wall hole.
6. LoRa may come back: keep room for it.
7. Reuse the GSV-pico parts and the GSV-6pico schematic where possible.
8. Decisions: PMEG1020EH reverse-polarity Schottky ahead of the TPS63031; J2 for both the digital GSV-pico and an analog full bridge (ADS1234 option); a PTC footprint in the battery path, bridgeable with 0 Ω, for 0.5 A peaks.
9. Decisions: speed inputs with the Schmitt-trigger topology of [V1.1 parts, section 1](../../../../docs/todo/modular-sensor-pcb-v1.1-parts.md#1-speed-input-per-channel-d4); I/O expander TCA6408ARGTR instead of the TCA9536DGKR.

![Variant A after the feedback from above: XIAO at the USB wall, M8 port at the opposite end, cable connectors along the long edge](A-v11-top.svg)

<a id="recommendation-current"></a>

## Recommendation of 2026-12-21, after the feedback

This is the state at the end of the study. The [comparison with Rev A](#result-and-what-rev-a-does) shows what changed the day after.

| Item | Recommendation | Key numbers |
| --- | --- | --- |
| Module | A: XIAO ESP32S3 with its PCB end 0.10 mm from the inner USB end wall (dx = +3.512 mm from V1) | PCB x 33.73–54.69. Confirmed by the physical test. The model shows 0.02 mm overlap per side with the columns, so the STEP case is at least 0.02 mm per side too narrow. [Section 12](#12-xiao-at-the-wall-confirmed-by-the-physical-test) |
| USB-C | Option A: a shell-only cut, 9.2 × 3.5 mm in Rev A and about 1.05 mm higher than on the machining drawing ([fit](../../fit.md#usb-c-access)), silicone dust cap | Receptacle front 56.22: 1.43 mm in the wall, 0.79 mm behind the outer face. Carrier goes in tilted, USB end first. |
| Outline | F2W (USB tab to x 54.5), left tab removed for the M8 socket (x < 7), lower long edge cut back 0.6 mm over x 8–46.4 for the antenna | 1310 mm² (F2W 1455) |
| Antenna | Supplied A-02 as a long-wall L on the y = 29.79 wall: vertical leg 0.3 mm off the wall, R3 bend, 2.76 mm flap under the lid lip | Fits in FreeCAD (case 0.19, lid 1.28, gasket 2.45 mm). 6.1 mm from the steel at the flap, 0.5 mm from the carrier edge (edge-on). Cable about 36 of 63 mm. RF is a compromise; measure RSSI. [Section 14](#14-antenna-a-02-systematic-fit) |
| Vibration sensor | External IIS3DWB head on the machine; M8 6-pin flange socket (GSV-pico part) in the end wall opposite USB-C; 4-wire SPI at 4–5 MHz over ≤ 30 cm of 6 × 0.25 mm² shielded cable | Read margin +26 ns at 5 MHz with 33 Ω, use 4 MHz with the 100 Ω of the GSV-6pico. Wall 2.22 mm is below Binder's 2.5 mm minimum: ask Binder. [Section 15](#15-external-iis3dwb-head) |
| Wall holes (y = 0 wall) | 1 speed (P1), 2 battery (P2), 3 load J2 (P3), 4 vent (DAE) or plug | Hole 4 cannot take a header (boss and XIAO). PicoBlade housings do not pass Ø4.9: thread, then crimp; seal with a grommet. |
| Power | External battery box → P2 → PMEG1020EH → PTC 1206L110 (0 Ω option) → TPS63031 → XIAO 3V3 pad. XIAO BAT pad open. Vbat divider 2 × 1 MΩ 0.1 % + 100 nF on GPIO3. | Back-feeding the XIAO 3V3 pin is not documented by Seeed or in the SGM6029 datasheet: bench-test it. TPS63031 Iq about 29 µA = 0.25 Ah per year. [Section 16](#16-power-path) |
| J2 | P3 serves the digital GSV-pico (I²C through the TCA9517 of decision D5) or, with the ADC block fitted, a full bridge (ADS1234 option, 13 × 11 mm area) | ADS1234 control lines A0, A1, PDWN, EXC_EN on TCA6408A ports; SCLK and DOUT on GPIO39/40. [Section 17](#17-j2-digital-gsv-pico-or-analog-bridge) |
| Speed inputs | Two Schmitt-trigger channels (74LVC1G17GW, TSD36DYFR, BZX384-C5V1, divider by population, 100 pF C0G, 100 nF) on the underside below P1 | 12.8 × 8.3 mm block. |
| LoRa | The Wio-SX1262 cannot stack on a XIAO soldered flat (its B2B socket is on the XIAO underside). Assembly option: SX1262 module on the carrier underside under the XIAO | Excludes the ADS1234 option (pins and expander ports). Needs its own sub-GHz antenna. [Section 18](#18-lora-option) |
| Underside | Speed inputs, SD NAND, SD load switch, LoRa option | 4.0 mm free to the floor, parts ≤ 3.0 mm. |

## First-round recommendation (superseded)

| Item | Recommendation | Key numbers |
| --- | --- | --- |
| Module | A: XIAO ESP32S3 without the Wio, moved +1.80 mm toward the USB end | PCB x 32.02–52.98. Clearance to the corner columns: 0.26 mm per side in the model, about 0.16 mm in the real case. PCB end 1.81 mm from the inner wall face. |
| End wall against the XIAO | Does not fit as asked (PCB end 0.1 mm from the wall) | The XIAO PCB is 17.78 mm wide; the columns leave 17.74 mm at PCB height (model) and about 17.54 mm in the real case. [Section 2](#2-xiao-against-the-end-wall) |
| USB-C cutout | 13.0 × 7.0 mm through-cut (minimum 12.5 × 6.7), centred at y 14.75, z 4.45: option B of five | A shell-only cut (9.5 × 3.8) lets standard plugs fall short. An IP67 panel-mount part does not fit the wall. With no hole, programming goes through pogo pads. [Section 3](#3-usb-c-cutout-in-the-end-wall) |
| Outline | F2 unchanged for A | The XIAO overhangs the tab end by 0.38 mm. All 14 castellated pads stay on the carrier. Extending the tab to x 54.5 is optional for A and required for B and C. |
| IIS3DWB U5 | Top side at (14.40, 24.75), next to the H2 screw | 4.65 mm from the H2 screw axis, 15.5 mm from the board centre, 17.7 mm from the XIAO |
| SD NAND U6 | Top at (17.3, 18.1), or on the underside | CS on GPIO3 (D2). Load switch TPS22919, enabled by TCA9536 P2. |
| Cable entries | P1 speed (hole 1, behind the H1 screw), P2 Vbat in (hole 2), P3 I²C or bridge (hole 3). Hole 4 is blocked. | PicoBlade 53398-0571. 1 A per contact against a 0.36–0.5 A Wi-Fi peak. |
| Antenna | Lid inside, radiator at x 6.2–43.6, y 6.0–23.5, long axis along x. No PCB cutout needed. | 8.1 mm to the XIAO shield, 10.1 mm to the XIAO PCB, 11.4 mm to the carrier. Cable 52 mm needed of 63 mm. Only valid if the case floor faces the machine. [Section 9](#9-antenna) |
| Underside | Move the SD NAND, load switch, power-in protection and speed front end down | 4.0 mm free to the floor; parts up to 3.0 mm high. Frees 298 mm² on top. [Section 8](#8-carrier-underside) |

## Method and frame

- **Reference.** "V1" is the carrier before this study, with the outline F2, the DF40 connector and the Wio radio. "V1 fit check" is the [fit page](../../fit.md) of that revision (`8a80281`). The present fit page describes Rev A.
- **Frame.** Carrier coordinates in mm, as in the [outline study](../outline-study/outline-study.md) and the [fit page](../../fit.md):
  - origin at the upper left corner in top view, x to the right (USB end at +x), y down;
  - z = 0 at the boss seat (the carrier underside), carrier top at z = 1.6.
  - The FreeCAD scripts use y_model = −y.
- **[layout_study.py](layout_study.py)** uses the Python standard library only. It reuses the helpers of [study.py](../outline-study/study.py): the F2 outline from `pcb.py`, the V1 courtyards from `carrier.kicad_pcb` and the case columns from `columns.json`. For each variant it:
  - places the blocks;
  - computes their clearances to the outline, the columns and the walls;
  - finds overlaps between blocks and with the screw-head and spacer keepouts;
  - lists the V1 parts that have to move;
  - computes the area budget, the USB position table, the pad landing of the XIAO footprint and the cable voltage drop.
  It writes `placement.json` and all SVGs.
- **FreeCAD 26.3 scripts** (`freecadcmd <script>`). They read the case STEP parts in `hardware/v1/3d/enclosure` and the Seeed XIAO STEP with the transform of `assign_models.py`.
  - [xiao_wall_fit.py](xiao_wall_fit.py) moves the XIAO in +x in steps and measures each XIAO solid against the case. It also slices the column gap at several heights. Output: `xiao_wall.json`.
  - [underside_fit.py](underside_fit.py) casts rays from the carrier underside to the floor on a 0.5 mm grid. Output: `underside.json`.
  - [antenna_fit.py](antenna_fit.py) searches the radiator positions on the lid, builds the cable as a chain of Ø1.13 mm cylinders, checks it in 3D, and tests the floor and wall positions. Output: `antenna.json`.
- **Reproduce it.** The V1 parts come from `carrier.kicad_pcb`, which now holds Rev A, so the scripts need a copy of the earlier revision. With it they redraw every sketch on this page unchanged (checked on 2026-12-22; the FreeCAD scripts were not run again):

  ```bash
  mkdir -p /tmp/v1 && git archive 8a80281 hardware/v1/tools hardware/v1/carrier | tar -x -C /tmp/v1
  PCB_V1_OUTPUT=/tmp/v1/hardware/v1 python hardware/v1/verification/layout-study-esp32s3/layout_study.py
  ```
- **Run order:**
  1. `python layout_study.py` writes `placement.json`.
  2. `freecadcmd xiao_wall_fit.py`, `freecadcmd underside_fit.py` and `freecadcmd antenna_fit.py`.
  3. `python layout_study.py` again to draw the results.
- **Model and real case.** At the USB end the real columns stand about 0.2 mm closer together than in the model (measured on 2026-12-18, V1 fit check). "Real" values subtract 0.1 mm per side from the model clearance. This turned out wrong for the case used later: the physical test (section 12) shows the real case is at least 0.02 mm per side wider than the model at the XIAO.

## 1. Which module fits "between the columns"

Clear width between the two USB-end columns, from `xiao_wall.json`:

| z (mm) | x = 52.0 | x = 52.5 | x = 53.0 | x = 53.5 | x = 54.0 | x = 54.5 (wall fillet) |
| --- | --- | --- | --- | --- | --- | --- |
| 1.62 (XIAO PCB underside) | 17.93 | 17.76 | 17.71 | 17.71 | 17.67 | 17.11 |
| 2.23 (XIAO PCB middle) | 17.95 | 17.78 | 17.74 | 17.74 | 17.70 | 17.19 |
| 2.83 (XIAO PCB top) | 17.97 | 17.80 | 17.76 | 17.76 | 17.72 | 17.24 |
| 4.85 (shield top) | 18.04 | 17.88 | 17.83 | 17.83 | 17.81 | 17.39 |
| 6.00 (receptacle top) | 18.08 | 17.92 | 17.87 | 17.87 | 17.86 | 17.48 |

| Module | Width | Fits fully between the USB-end columns? | Where it fits |
| --- | --- | --- | --- |
| XIAO ESP32S3 | 17.78 (STEP); corners rounded, 17.34 at 1 mm from the end | No. The model leaves −0.02 mm per side at PCB height, the real case about −0.12 mm. | With its end up to x ≈ 53.0 (A) |
| ESP32-S3-WROOM-1U | 18.0 × 19.2 × 3.2 | No, −0.13 mm per side in the model | In the central field x 6.92–47.58 (B) |
| ESP32-S3-MINI-1U | 15.4 × 15.4 × 2.4 | Yes, +1.1 mm per side. But its U.FL and the USB receptacle then compete for the same end. | In the central field (C) |

So "between the columns" holds only for the MINI-1U. The XIAO fits with its rounded end reaching a little way into the column zone, which is what variant A uses.

## 2. XIAO against the end wall

> **Superseded by [section 12](#12-xiao-at-the-wall-confirmed-by-the-physical-test):** the physical test shows that the XIAO fits with its PCB end 0.1 mm from the wall. The model numbers below are at least 0.02 mm per side too pessimistic.

`xiao_wall_fit.py` moves the XIAO from the V1 position (PCB x 30.22–51.18, receptacle front 52.71) in +x:

| Shift dx | PCB end | Gap to the inner wall | PCB to columns (model) | Real (−0.1) | Receptacle front | Drops in vertically? |
| --- | --- | --- | --- | --- | --- | --- |
| 0 (V1) | 51.18 | 3.61 | 0.99 | 0.89 | 52.71 | yes |
| 1.50 | 52.68 | 2.11 | 0.35 | 0.25 | 54.21 | yes |
| 1.80 (recommended) | 52.98 | 1.81 | 0.26 | 0.16 | 54.51 (0.28 behind the wall) | yes |
| 2.00 | 53.18 | 1.61 | 0.20 | 0.10 | 54.71 (0.08 behind) | only just |
| 2.42 | 53.60 | 1.19 | 0.10 | 0.00 | 55.13 (0.34 into the wall) | no: tilt in, receptacle first |
| 3.00 | 54.18 | 0.61 | 0.01 | −0.09 | 55.71 | no |
| 3.51 (owner, 0.1 mm gap) | 54.69 | 0.10 | contact, 0.008 mm³ overlap per side | about −0.12 | 56.22 | no |
| 3.61 (PCB on the wall) | 54.79 | 0 | contact | about −0.12 | 56.32 | no |

- **The asked position does not fit.** At 0.1 mm from the wall the XIAO PCB touches both column flanks over x 52.5–54.5. In the real case it would interfere by about 0.1 mm per side, more with the PCB width tolerance. The other XIAO parts (shield, buttons, receptacle) keep at least 0.2 mm from the case up to dx 3.51 (0.11 mm at 3.61); only the PCB edge collides.
- **The closest working position is dx = 1.80** (PCB end 52.98, centre (42.50, 14.75)):
  - 0.26 mm per side to the columns (model), about 0.16 mm real;
  - the receptacle stays 0.28 mm behind the inner wall face, so the carrier still drops straight onto the bosses with the screw-hole play;
  - every position further out needs the board tilted in receptacle first. With dx ≥ 1.0 and the 0.29 mm left-end gap of F2, a straight slide is not possible.
- **Outline at the USB end.**
  - With F2 unchanged the XIAO PCB overhangs the tab end (x 52.6) by 0.38 mm. In y it already overhangs the R4 notch corners by 0.54 mm, as in V1.
  - **All 14 castellated pads stay fully on the carrier** at dx 1.80. At dx 3.51 pads 1 (RPM_A), 14 (VBUS), 2 (IRQ) and 13 (GND) would sit only 82–88 % on F2.
  - A re-cut USB end ("F2W", blue dashed in the sketches) runs the tab to x 54.5 and lets the notches follow the columns at 0.30 mm (R4.72 about (53, 1.5) and (53, 28)). It adds 46.5 mm² and supports the XIAO fully. It is optional for A and needed for B and C.
- **Mechanical support.** The XIAO is held only by its 14 castellations. A Type-C plug needs up to about 20 N to insert, which loads them in shear. The receptacle does not bear on the wall in the 13 × 7 cut. Underfill or epoxy staking at the four corner pads, or the F2W tab, are worth considering. USB is setup-only, so few mating cycles are expected.
- **Antenna cable.** The U.FL moves with the XIAO to (33.75, 10.02). Section 9 is computed for this position.
- **What the shift frees.** A strip of x 30.05–31.85 over y 5–24.5 (about 35 mm²) to the left of the XIAO. The P3 header still touches the XIAO edge (0.01 mm), because hole 3 fixes its x position.

## 3. USB-C cutout in the end wall

> **Superseded:** option A with the 9 × 3.4 mm cut is chosen and confirmed by the physical test ([section 12](#12-xiao-at-the-wall-confirmed-by-the-physical-test)). The mating estimate below was at least 0.49 mm too pessimistic.

Inputs:

- end wall 2.22 mm thick (x 54.79–57.01);
- Type-C plug shell 8.25 × 2.40 mm, about 6.6 mm long in front of the overmold;
- largest overmold allowed by the Type-C specification 12.35 × 6.5 mm, the value of the V1 fit check;
- XIAO receptacle 8.94 × 3.26 mm (typical shell height; the later Rev A check uses 3.21 mm), 1.53 mm beyond the XIAO PCB end;
- full mating needs the overmold face to come within about 0.3 mm of the receptacle front.

| Cutout | Plug shell passes | Overmold enters | Result with the XIAO at dx 1.80 (recess 2.50 mm) |
| --- | --- | --- | --- |
| 9 × 3.4 (handwritten) | yes, 0.38 / 0.50 mm per side | no | Plug stops about 2.2 mm short. Full mating would need the PCB end at x 55.18, inside the wall. |
| 12.5 × 6.7 (minimum) | yes | yes, 0.08 / 0.10 mm per side | Mates, with the overmold 2.2 mm inside the cut. No tolerance left for position or for a fatter overmold. |
| 13.0 × 7.0 (recommended) | yes | yes, 0.33 / 0.25 mm per side | Mates, the same depth as in the V1 fit check. |

- **Size.** Through-cut 13.0 × 7.0 mm, corner radius ≤ 0.5 mm, centred at y = 14.75 (board centre line) and z = 4.45 (receptacle centre: 4.45 mm above the boss seat, about 10.65 mm above the case floor underside).
- **Height.** The cut must sit on the receptacle centre within about ±0.25 mm.
- **The XIAO does not have to move for USB.** With a 13 × 7 cut, V1's 4.30 mm recess already mates (the V1 fit check gives 4.41 mm). The shift only shortens the plug path, centres the receptacle in the opening and frees room at the left of the XIAO.
- **Variants B and C** put a mid-mount receptacle on the carrier with its front at the F2W tab end (x 54.5). That gives a recess of 2.51 mm, and the same 13 × 7 cut works.

![Section through the end wall at the USB-C receptacle with the possible cutout sizes](usb-cutout.svg)

### Five USB-C options at the end wall

The owner asked for one sketch per option with the XIAO PCB end against the inner wall face (gap 0.1 mm: receptacle front at x 56.22, 0.79 mm behind the outer face). Section 2 shows that this XIAO position touches the corner columns. The numbers for the recommended dx = 1.80 are added in the last column.

Sketches: [usb-options.svg](usb-options.svg) (all five), [A](usb-A.svg), [B](usb-B.svg), [C](usb-C.svg), [D](usb-D.svg), [E](usb-E.svg). They come from [usb_options.py](usb_options.py).

**Dimensions used:**

- receptacle 8.94 × 3.26 mm (width from the Seeed STEP, typical height);
- plug shell 8.25 × 2.40 mm, 6.65 mm long in front of the overmold. This is the mating envelope on connector makers' drawings, for example [GCT USB4720](https://www.mouser.com/catalog/specsheets/GCT_USB4720_revB.pdf); the USB-IF text itself was not checked.
- overmold at most 12.35 × 6.5 mm (Type-C specification, as in the V1 fit check); typical cables are 10–13 × 5–7 mm. One recessed-port product limits the overmold length to 12.5 mm ([DigiKey forum](https://forum.digikey.com/t/overmold-size-of-the-usb-c-male-end/70874)).
- full mating assumed when the overmold face gets within 0.3 mm of the receptacle front;
- IP67 panel-mount USB-C needs a cutout of about 16 mm ([RS PRO 2317890](https://uk.rs-online.com/web/p/products/2317890)), plus a rear nut.

| Option | Cutout: minimum / recommended | Sealing | Cable compatibility | Cost | What has to move | At dx = 1.80 |
| --- | --- | --- | --- | --- | --- | --- |
| A Shell-only cut | 9.1 × 3.4 / 9.5 × 3.8, R1 corners. The receptacle enters the wall by 1.43 mm, so the cut must pass the receptacle, not just the shell. | None (open) | Standard cables do not mate fully: the overmold stops at the outer face, 0.49 mm short. Only extended-tip cables (shell ≥ about 7.2 mm). | One milling step | XIAO against the wall: the columns collide (relieve the flanks by about 0.15 mm). The receptacle sits in the wall, so the carrier must tilt in. | Does not work: 2.2 mm short |
| B Overmold cut | 12.5 × 6.7 / 13.0 × 7.0, R ≤ 0.5 | None (open, about 90 mm²) | Any cable up to the largest allowed overmold. Mates with the overmold 0.49 mm inside the cut. | One milling step | At the wall, same column issue as A. At dx 1.80, nothing. | Works, overmold 2.2 mm inside the cut; carrier drops in vertically |
| C A plus silicone dust cap | as A | Dust and splash, not rated. The cap stem sits in the receptacle; 12 × 6.4 mm flange outside, tether. | as A | Cap about 1 €, plus a tether anchor | as A | as A. A cap fitting the 13 × 7 cut of B is the better combination. |
| D IP67 panel-mount receptacle plus a short cable to the XIAO | Ø16 round cut plus a nut of about Ø20 | IP67 (mated or capped) | Any cable | Connector 10–25 € plus an internal cable and assembly | Does not fit: the end wall offers 13.8 mm from floor to lid lip and 17.66 mm between the columns. The rear body (about 15 mm) needs the XIAO about 18 mm further from the wall. | Does not fit either |
| E No hole, USB with the lid off | none | Wall intact | No plug can enter: the wall stands in front of the receptacle. Program over four carrier pads (VBUS, D−, D+, GND, from the XIAO bottom pads TP7/TP8) with a pogo adapter, or unscrew H1/H2 and lift the carrier. | 4 pads; pogo adapter once (about 40 €) | The receptacle must stay at least 0.3 mm inside the wall (dx ≤ 1.98). The XIAO bottom pads need reflow. Every setup means opening the lid (4 screws, gasket). | Works the same way |

**Recommendation:**

- **B at dx = 1.80** with a 13.0 × 7.0 mm cut, plus a silicone cap sized for that cut if dust matters.
- If the wall must stay closed, use **E**.
- A and C only work with extended-tip cables.
- D does not fit the 1551 end wall.

![Five USB-C options A to E at the end wall, each from outside and as a section](usb-options.svg)

## 4. Variants

> **A is chosen.** The on-carrier IIS3DWB U5 is replaced by the external head ([section 15](#15-external-iis3dwb-head)); the current blocks are in [section 13](#13-carrier-block-plan-after-the-feedback).

| | A: XIAO ESP32S3 | B: ESP32-S3-WROOM-1U-N4R8 | C: ESP32-S3-MINI-1U-N4R2 |
| --- | --- | --- | --- |
| Module position | PCB 32.02–52.98 × 5.86–23.64 | 23.2–42.4 × 11.15–29.15, U.FL end toward −x | 26.9–42.3 × 13.75–29.15 |
| To columns / walls / board edge | 0.26 / 1.72 / −0.66 (overhang as in section 2) | 5.64 / 2.75 / +0.35 | 5.74 / 2.84 / +0.35 |
| USB-C access | XIAO receptacle, front 54.51; 13 × 7 cut | Carrier receptacle 47.15–54.50, needs F2W; 13 × 7 cut | as B |
| Extra parts | none (XIAO has regulator, charger, boot/reset) | USB-C + ESD + CC resistors, 3V3 LDO ≥ 0.5 A with bulk capacitance, BOOT/RESET, EN RC. No charger. | as B |
| IIS3DWB U5 | (14.40, 24.75), 4.65 mm from H2, 17.7 mm from the module | same, 8.8 mm from the module | same, 12.5 mm from the module |
| SD NAND U6 | 13.7–20.9 × 13.6–22.6 (or underside) | same | same |
| Free pins / SD CS | see [section 5](#5-free-pins-and-sd-nand-chip-select) | | |
| V1 parts removed | J1, J2, J3, R9, R15, R35, U1 | also U2, C1 | also U2, C1 |
| V1 parts to re-place | 31 | 53 | 46 |
| Board / new blocks / kept V1 / to re-place / free (mm²) | 1408 / 701 / 154 / 159 / 500 | 1455 / 818 / 45 / 240 / 538 | 1455 / 710 / 70 / 215 / 621 |
| Outline | F2 unchanged | F2W (USB end to x 54.5) | F2W |
| Risks | Columns only 0.16 mm real; P3 touches the XIAO; castellations carry the plug force | Module 3.2 mm high; temperature range of N8R8/N16R8 only to 65 °C (N4R8 to 85 °C); more parts and a new USB/boot design | 2 MB quad PSRAM is below today's need (8 MB, about 2.3 MB free); LGA pads need X-ray or careful reflow |

Sketches: [A](A-xiao.svg), [B](B-wroom1u.svg), [C](C-mini1u.svg).

![Variant A of the first round from above: XIAO at the USB end, PicoBlade headers along the hole wall, SD NAND and IIS3DWB at the left](A-xiao.svg)

**Common blocks, all variants:**

- **U5 IIS3DWB** (LGA-14 2.5 × 3, courtyard 3.6 × 3.1) at (14.40, 24.75), with C9/C10 and its pull-ups at x 16.4–19.6.
  - It sits next to the screwed boss H2, which is the stiffest mounting point, far from the board centre and from the module's heat.
  - The H2 screw-head keepout (r 2.75) leaves 0.10 mm.
- **U6 SD NAND** (CS SD NAND, LGA-8, 6 × 8 mm; courtyard 7.2 × 9.0) at (17.3, 18.1).
- **U7** TPS22919 load switch plus SD pull-ups at 16.0–21.9 × 8.2–12.8.
- **PWR** power-in protection at 22.2–29.8 × 6.1–9.6 ([section 7](#7-power-input-path)).
- **P1–P3** PicoBlade headers ([section 6](#6-cable-entries-picoblade)).
- **Speed front end** (D3–D7, R16–R26 and the DNP options) re-placed in the zone 0.6–13.4 × 13.6–21.9 below P1.
- **Lid press spacers** at the right bosses (decision D2): at most **Ø2.2 mm** when centred on the boss, because the XIAO PCB edge is at y 5.86. The study uses Ø2.0. A Ø4 spacer would cover the XIAO edge by 0.9 mm.

## 5. Free pins and SD NAND chip select

> **Updated pin map:** [section 13](#13-carrier-block-plan-after-the-feedback).

Seeed's pages show the Wio-SX1262 pin map only as images, and no copy is in the repo. The study takes NSS = GPIO41 from the brief. BUSY, DIO1, RESET and the RF switch are assumed to be GPIO40, GPIO39, GPIO42 and GPIO38, which is not verified.

| | A: XIAO | B / C: module on the carrier |
| --- | --- | --- |
| Used | D0 GPIO1 RPM_A, D1 GPIO2 IRQ, D3 GPIO4 CS1 (IIS3DWB), D4/D5 GPIO5/6 I²C, D6/D7 GPIO43/44 UART0, D8–D10 GPIO7/8/9 SPI | Same functions on free pins. GPIO19/20 USB, GPIO43/44 UART0. |
| Freed | D2 GPIO3: CS2 of J1/J2 disappears, castellated pad. GPIO39–42 (former Wio DIO1, BUSY, NSS, RESET) on the XIAO bottom test pads TP5, TP4, TP3, TP2 ([XIAO schematic, page 4](../../../../docs/referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf#page=4)). GPIO38 (RF switch) is only on the B2B socket and cannot be reached. | GPIO1–18, 21, 38–42, 47, 48. GPIO35–37 are taken by the octal PSRAM of the N4R8 and free on the MINI-1U-N4R2. Strapping pins 0, 3, 45, 46. |
| SD NAND CS | GPIO3 (D2) with a 10 kΩ pull-up to 3V3. GPIO3 is a strapping pin only for the JTAG source, and only when that eFuse is burnt. Alternative: GPIO41 (bottom pad TP3, the former Wio NSS). | Own SPI3 bus on GPIO38–41 (SCK, MOSI, MISO, CS), or a CS such as GPIO10 on the shared bus |
| SD load switch enable | TCA9536 P2 (free today; P0 EN_M, P1 EN_E) or GPIO40 | a GPIO, for example GPIO42. The TCA9536 is no longer needed. |

**Risks:**

- **Shared bus latency.** On the shared SPI bus, SD NAND busy times and long writes delay the IIS3DWB FIFO reads. A separate SPI3 bus or SDMMC 1-bit on GPIO39–42 avoids that, but on the XIAO it needs the bottom pads soldered by reflow.
- **Back-powering.** With the load switch off, the SD NAND's I/O clamps are powered from SCK, MOSI and CS. Tri-state the lines or drive them low before switching off.

## 6. Cable entries: PicoBlade

> **Updated hole use:** 1 speed, 2 battery, 3 load J2, 4 vent or plug; the sensor enters through an M8 socket in the end wall ([sections 13](#13-carrier-block-plan-after-the-feedback) and [15](#15-external-iis3dwb-head)). P1 moves right to x 7.3–18.9 because the left board tab is removed.

**Holes (machining drawing).**

- Four Ø4.9 mm holes in one long wall at 11.7 mm pitch, symmetric about the case centre, at carrier **x = 9.70, 21.40, 33.10, 44.80**.
- Hole centre at z ≈ 6.2 (4.5 mm below the box rim); the hole spans z 3.75–8.65.
- The bottom view and section B-B disagree on which long wall carries the holes. The study assumes the **y = 0 wall** (top edge in the sketches); see the open questions.

| Header | Hole | Courtyard (11.6 × 5.6) | Use | Status |
| --- | --- | --- | --- | --- |
| P1 | 1, x 9.70 | 3.9–15.5 × 7.75–13.35 | Speed input (replaces J3) | Must sit behind the H1 screw head. The wires pass over the screw. Speed front end goes below it. |
| P2 | 2, x 21.40 | 15.6–27.2 × 0.25–5.85 | Power input Vbat | Fits at the edge. Displaces U4, C4–C6, R2, R4, R21, R28. |
| P3 | 3, x 33.10 | 27.3–38.9 × 0.25–5.85 | Load/bridge or external I²C (replaces J2) | Touches the XIAO PCB edge (0.01 mm). Offset it about 0.3 mm toward −x or use a right-angle header. |
| P4 | 4, x 44.80 | 39.0–50.6 | none | Blocked: leaves the outline beyond x 47.5, covers the right boss and the XIAO. Use the hole for a pressure-compensation element (DAE M6 in the V1.1 accessories list) or plug it. |

**Spacing.** At 11.7 mm pitch, neighbouring 11.6 mm courtyards leave only 0.1 mm (P2/P3). The land pattern itself is 11.4 mm wide.

**Ratings.**

- **Current.** PicoBlade 53047 is rated 1.0 A per contact, 125 V, −40 to +85 °C, 30 mating cycles, mated height 5.20 mm (`Z:\Elektronik\GSVpico\Steckverbinder\Molex-Picoblade-5-pol-stiftwanne-0900766b813c4436.pdf`). The SMD header 53398-0571 is drawing SD-53398-032; that file is an image PDF, `MOLEX_53398XXXX_DB_EN.pdf`.
- **Peak load.** The Wi-Fi TX peak is 355 mA at 3.3 V ([WROOM-1U datasheet, table "RF current consumption"](https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf)). Through the XIAO buck from a 3.0–4.2 V cell that is about 0.3–0.4 A at the battery; the study designs with 0.5 A. That is half the contact rating.
- **Cable assembly.** 218112-0504 uses **AWG28** discrete wire, 425 mm long, not AWG30. The ME cable Tensility 30-01129 (5 × AWG30, shielded, OD 3.0 mm) needs PicoBlade crimp terminals for AWG30, which is to be checked. The 3.0 mm jacket passes the Ø4.9 hole with 0.95 mm per side for a seal or grommet. Inside, the jacket ends and the discrete wires bend down into the vertical plug, about 1.5 mm bend radius.

**AWG30 voltage drop** (0.385 Ω/m per conductor, owner's value; loop = 2 conductors):

| Cable length | Loop resistance | Drop at 0.355 A | Drop at 0.5 A | 0.5 A with two contacts per rail |
| --- | --- | --- | --- | --- |
| 0.2 m | 0.15 Ω | 0.05 V | 0.08 V | 0.04 V |
| 0.5 m | 0.39 Ω | 0.14 V | 0.19 V | 0.10 V |
| 1.0 m | 0.77 Ω | 0.27 V | 0.39 V | 0.19 V |
| 2.0 m | 1.54 Ω | 0.55 V | 0.77 V | 0.39 V |
| 3.0 m | 2.31 Ω | 0.82 V | 1.16 V | 0.58 V |

For a 1S Li-ion source (3.0–4.2 V) the drop limits the cable to about 0.5 m. Longer runs need bulk capacitance at P2 (it covers the short TX bursts, not the average), two contacts per rail, or a higher battery voltage with a regulator on the carrier.

**Replacing J2, J3 and J4.**

- **J3 (speed) → P1.** Five pins cover encoder supply, GND and up to three signals. The encoder pinout is still open (V1 review checklist).
- **J2 (load) → P3**, if the load card is the digital GSV-pico. The pin sheet's digital row is VCC 3.3, Vbat, SCL, GND, SDA, which maps directly onto the I²C bus.
- **The analog bridge row** (1 +Us red, 2 +Ud blue, 3 −Ud yellow, 4 −Us black, 5 QB white) would need a bridge ADC and excitation on the carrier, which V1 does not have.
- **J4 (debug UART)** needs no wall hole. A 3-pin PicoBlade 53398-0371 or test pads are enough.

## 7. Power input path

> **Superseded by [section 16](#16-power-path):** PMEG1020EH, PTC 1206L110 (0 Ω option), TPS63031 to the XIAO 3V3 pad.

Order, from the wall:

1. **P2 PicoBlade** (pin 2 Vbat, pin 4 GND per the digital pin sheet).
2. **PTC or fuse**, about 0.75 A hold.
3. **Reverse-polarity protection and reverse-current blocking:** an ideal-diode controller or a P-FET with reverse blocking.
   - Blocking matters with the XIAO. Its charger SGM40567 (110 mA) charges whatever sits on BAT whenever USB is plugged in ([XIAO schematic, page 4](../../../../docs/referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf#page=4)). With a primary lithium cell that is a hazard.
4. **TVS** for the cable.
5. **Bulk capacitor** of 100–470 µF low-ESR for the TX bursts.
6. **Destination:**
   - **A:** the XIAO BAT+ pad on its underside (the carrier needs a pad there).
   - **B and C:** a 3V3 LDO or buck rated ≥ 0.5 A.

**Input range.** 1S Li-ion 3.0–4.2 V or Li-SOCl₂ 3.6 V; the repo's battery chemistry is not chosen. The XIAO buck SGM6029 needs about 3.3 V plus dropout at 0.5 A, so allow for the cable drop above.

**Size and placement.** About 7.6 × 3.5 mm on top (block PWR), or on the underside ([section 8](#8-carrier-underside)).

## 8. Carrier underside

> **Current underside blocks:** [section 13](#13-carrier-block-plan-after-the-feedback). The free-height figures below still hold.

`underside_fit.py` (0.5 mm grid over the board):

- **Free height: 4.0 mm** from the carrier underside to the floor top over 5156 of the grid points inside the cavity.
- **Lower spots:**
  - 3.9 mm over raised floor marks (0.1 mm high) at x 24.6–29.9, y 8.1–21.3;
  - 3.5–3.9 mm along the floor-to-wall fillets within 0.5 mm of the long edges.
- **Bosses:** Ø4.76 at the seat, Ø4.9 at the floor, with their Ø1.9 screw holes.
- **No ribs.** No screw heads or nuts below the board: the H1/H2 screws come from above into the bosses.
- **The antenna cable stays above the board** with the lid route.

**Underside keepouts.**

- Boss contact areas Ø5.8 (boss Ø4.78 plus 0.5 mm): 105 mm².
- A 0.5 mm edge band: 76 mm².
- Usable underside: **1227 mm²**.

**What can move down** (component height ≤ 3.0 mm, keeping 1 mm to the floor for board bow and vibration):

| To the underside | Size | Note |
| --- | --- | --- |
| SD NAND U6 | 7.2 × 9.0, 0.8 mm high | Under the area between P2 and the XIAO, close to the SPI pads |
| U7 load switch, SD pull-ups | 6.0 × 4.6 | Next to U6 |
| Power-in protection (TVS, PTC, FET) | 13 × 3.8 | Right under P2 |
| Speed front end D3–D7, R16–R26 | 12.6 × 12.4 | Under P1; keeps clear of the H1/H2 boss keepouts |
| Sum freed on top | 298 mm² | |

**What must stay on top:**

- the module (heat, U.FL and the USB receptacle facing the wall cut);
- the IIS3DWB U5 and its decoupling, for the shortest path to the H2 screw and the board top;
- the PicoBlade headers P1–P3, because the wall holes are at z 3.75–8.65, above the board;
- test pads used with the board in the case.

**Costs.**

- A second reflow side, or selective soldering.
- Two-sided AOI or inspection.
- Bottom parts must survive the second reflow: all candidates are small and light.
- Parts limited to 3.0 mm.
- Bottom test points are reachable only with the board out of the case.
- The carrier under the XIAO also needs pads for the XIAO bottom pads (BAT, TP1–TP8) if those are used.

![Underside of variant A in the first round with speed front end, input protection, SD NAND and keepouts around the screw bosses](A-underside.svg)

## 9. Antenna

> **Superseded by [section 14](#14-antenna-a-02-systematic-fit):** the lid faces the machine, so the lid position below is 2.5 mm from steel and unusable.

### Dimensions and sources

| Property | Seeed 2.4 GHz FPC antenna A-02 (SKU 318020968) | Source |
| --- | --- | --- |
| Radiator | 37.4 ± 0.2 × 17.5 ± 0.2 mm. Thickness not stated; 0.2 mm FPC on the sister part A-01, about 0.3 mm with adhesive assumed. | [Datasheet 318020968, drawing on page 5](https://files.seeedstudio.com/Bazaar/product_pdf/318020968.pdf) |
| Cable | 65 ± 2 mm, Ø1.13 ± 0.1 mm coax, I-PEX 1 (U.FL compatible) | same |
| Feed | Solder point about 11.5 mm from one short end and 6.9 mm from one long edge. The cable runs over the radiator to the far end with a tape strain relief about 8 mm after the feed. | same, drawing |
| Electrical | 2400–2500 MHz, linear polarisation, 0.32 dBi at 2450 MHz, 1.16 dBi at 2500 MHz, efficiency up to 61.8 %, VSWR ≤ 4.5 | same |
| Mounting | 3M adhesive backing | [product page](https://www.seeedstudio.com/2-4GHz-FPC-Antenna-1-16dBi-for-XIAO-ESP32S3-p-6440.html), photos |
| Shipped with the XIAO | The XIAO page lists "Antenna ×1" ([XIAO ESP32S3](https://www.seeedstudio.com/XIAO-ESP32S3-p-5627.html)). The FCC filing describes a 40 × 20 mm FPC with a 1.13 × 80 mm cable ([FCC Z4T-XIAOESP32S3](https://fcc.report/FCC-ID/Z4T-XIAOESP32S3/6487266.pdf)). A forum post reports 39 × 19. | Measure the antenna in hand. |
| U.FL on the XIAO | Top side at the end away from USB-C, on the D0–D6 side: centre (31.95, 10.02) in V1, (33.75, 10.02) after the +1.80 mm shift, body z 2.85–4.10 (Seeed STEP). The Seeed wiki puts it at the "bottom left of the front". | [Seeed wiki](https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/) |
| Cable bend radius | 4.5 mm minimum ([Multicomp Pro Mini-1.13](https://www.farnell.com/datasheets/2921254.pdf)); about 5 × OD ([Data-Alliance](https://www.data-alliance.net/blog/bend-radiuses-of-ufl-cables-coax-types-113-132-137-rg174-rg178-/)); 6.8 mm (Samtec MH113). Study: R = 5 mm, checked again with 7 mm. | |

### Positions checked in FreeCAD

| Position | Fits | Cable needed / available | Clearances | Distance to ground and sensor | RF assessment |
| --- | --- | --- | --- | --- | --- |
| Lid inside, radiator flat on the lid underside (z 12.99–13.29), long axis along x | yes: x 6.2–43.6, y 6.0–23.5 | 52.0 mm of 63 (65 − 2); 61.7 mm with R = 7 | 0.70 mm to the lid lip and corner posts and to the Ø2 press spacers. 6.2 mm to the PicoBlade plugs. Cable ≥ 0.31 mm from every solid in 3D. | 8.1 mm to the XIAO shield top, 10.1 to the XIAO PCB, 11.4 to the carrier top copper, 10.6 to the IIS3DWB | Meets the 10 mm rule to the ground planes but not 15 mm. The shield at 8.1 mm is closer. Expect some detuning toward lower frequency and lost efficiency. Plastic lid on one side; linear polarisation along x. |
| Floor under the board | no: every position overlaps a boss by ≥ 1.21 mm | — | The bosses leave 30.2 × 15.2 mm between them. Only a radiator up to 33.7 × 15.7 mm fits. | 4.0 mm under the carrier copper | Worst position: a ground plane 4 mm above. If the floor sits on the machine, steel is about 2.2 mm below. |
| Long side wall above the board | no: hits the lid (67 mm³) | — | Only z 1.6–9.8 (8.2 mm) is free above the board, against 17.5 mm needed. The board edge is 0.29 mm from the wall. | | |
| Long side wall from the floor | no: case, lid and board | — | | | |
| End wall opposite USB-C, standing or lying | no | — | 15.66 mm between the column fillets against 17.5 mm; 13.8 mm height | | |

**Cable path (lid).**

1. The U.FL plug exits toward +y.
2. An S-curve rises from the plug axis (z 4.5) to the lid with R 5: 78°, 9.8 mm run.
3. In the lid plane a turn-straight-turn path leads to the tape point: L 8.1 mm, straight 4.8 mm, L 15.5 mm.
4. The last 8.1 mm run over the radiator to the feed at (32.1, 16.6).

The remaining 11 mm is slack for lifting the lid. **The lid cannot be opened fully with the U.FL plugged in**: unplug it first, or use the 80 mm cable version if it exists.

**No PCB cutout is needed** for the lid route. The owner's idea of passing the cable under the board applies only to a floor antenna. For a smaller FPC (≤ 33.7 × 15.7 mm) on the floor:

- the cable would cross the board through a 4.0 × 2.5 mm slot (R1.25 ends) at about (27.4, 10.0);
- that slot collides with the PWR block, so the PWR block would have to move.

![Antenna A-02 on the inside of the lid with the cable path, top view and section](antenna.svg)

### Antenna recommendation

- **If the case floor sits on the machine:** use the **lid inside**, radiator at x 6.2–43.6, y 6.0–23.5.
  - The radiator is then about 19 mm above the steel (lid at z 13.0, floor underside at z −6.2).
  - The lid underside is flat over x 2–52, so the adhesive takes the whole radiator.
  - Keep the lid press spacers at the right bosses ≤ Ø2.2 mm; the sweep allows up to Ø4 for the antenna alone.
- **If the node is mounted by the lid flanges, so the lid faces the steel:** do not use the lid. The radiator would be about 2.5 mm from metal. Options:
  - an FPC ≤ 33 × 15 mm on the floor, which is RF-poor with the board 4 mm above;
  - an external antenna through a wall bushing, which needs a larger hole (SMA bulkhead about Ø6.4) than the Ø4.9 holes.

**What only a measurement shows.**

- An RSSI or throughput test in the closed, mounted case at the real installation, against a reference XIAO with its antenna in free air.
- A VNA check of the antenna's match on the lid, if one is available.
- The polarisation loss against the access point's antenna.

## 10. Conflicts

> First-round list. Current list: [section 20](#20-conflicts-and-open-questions-after-the-feedback).

1. **XIAO against the wall:** does not fit in the model (it does in reality, [section 12](#12-xiao-at-the-wall-confirmed-by-the-physical-test)). The PCB touches the columns at dx ≥ 3.0 in the model and at dx ≥ about 2.4 in the real case. Recommended dx 1.80.
2. **9 × 3.4 cutout:** the plug cannot mate, because the overmold cannot enter. Use 13 × 7, minimum 12.5 × 6.7.
3. **Receptacle in the wall:** any position with the receptacle front past the inner wall face (dx > 2.08) prevents dropping the carrier in. The board would have to tilt in, and a straight slide is impossible with 0.29 mm at the left end.
4. **Lid press spacers:** must be ≤ Ø2.2 mm when centred on the right bosses (XIAO edge at y 5.86). Larger spacers also shrink the antenna window (Ø4 leaves 0.33 mm, Ø5 none).
5. **P3 touches the XIAO edge** (0.01 mm). P2/P3 have 0.10 mm between courtyards.
6. **Hole 4 cannot take a header** (outline, right boss, XIAO).
7. **P1 has to sit behind the H1 screw head**, so its cable crosses the screw. J3 and the speed front end move.
8. **IIS3DWB U5** is 0.10 mm outside the assumed H2 screw-head keepout (r 2.75). It depends on the screw and washer chosen.
9. **AWG30 cable:** more than about 0.5 m of cable drops too much at 0.5 A from a 1S cell.
10. **The 218112-0504 assembly is AWG28,** not AWG30 like the ME cable.
11. **The XIAO charger charges the BAT pad from USB:** the power input needs reverse-current blocking.
12. **Antenna on the lid:** 8.1 mm to the XIAO shield, under the 10–15 mm guideline.
13. **The U.FL must be unplugged** before the lid is opened fully.
14. **Variant C's 2 MB PSRAM** is below the firmware's current use.

## 11. Open questions for the owner

First-round list with the answers up to Rev A.

| # | Question | Answer |
| --- | --- | --- |
| 1 | Mounting: does the floor or the flanged lid face the machine? It decides the antenna position | The lid |
| 2 | Hole wall: which long wall carries the four holes? The bottom view and section B-B of the drawing disagree. Is the hole centre about 4.5 mm below the rim right? | Rev A uses the wall y = 0 and z = 6.20. Confirm it on the drawing before machining |
| 3 | Antenna: which one ships with the XIAO, A-02 (37.4 × 17.5, 65 mm) or 40 × 20 with 80 mm? | A-02 |
| 4 | XIAO position: is dx = 1.80 acceptable? Closer needs the column flanks relieved by about 0.15 mm at z 1.5–3.0 and the board tilted in | At the wall, dx = 3.51, without machining the columns ([section 12](#12-xiao-at-the-wall-confirmed-by-the-physical-test)) |
| 5 | USB cut: 13 × 7 mm at y 14.75, z 4.45? Does it need a cover, since USB is only for setup? | Shell-only cut with a silicone cap |
| 6 | Lid press spacers at the right bosses: a pin of at most Ø2.2, a foam pad, or pressing elsewhere? | Open. In Rev A only H1 and H2 hold the carrier |
| 7 | Power cable: which length and battery chemistry? They decide whether AWG30 over P2 is enough | Open |
| 8 | J2: digital GSV-pico over I²C, or the analog bridge with its own ADC? | First both, then only the analog bridge, on P4 |
| 9 | Variant C: is 2 MB PSRAM acceptable? | Not needed, A was chosen |
| 10 | Wio pin map: confirm GPIO38–42 | Not needed, Rev A has no Wio |
| 11 | XIAO bottom pads (GPIO39–42, BAT, USB D±): use them? That means reflow of the XIAO and pads below it | Yes, three of them: TP3 to TP5 (GPIO41, 40, 39) |
| 12 | Underside: may the carrier use both sides (second reflow, 3.0 mm height limit)? | Yes, 32 parts are on the back |

## 12. XIAO at the wall, confirmed by the physical test

The owner put a real XIAO ESP32S3 against the inner wall of a real 1551WHFL: it fits between the corner columns, its receptacle sits in the milled 9 × 3.4 mm cut, and a standard USB-C cable plugs in fully, with play.

| | Model (STEP case, Seeed STEP XIAO) | Physical test | Model pessimism |
| --- | --- | --- | --- |
| XIAO PCB between the USB-end columns at PCB height (z 2.23) | 0.019 mm (upper) and 0.020 mm (lower) overlap per side, 0.016 mm³ in total ([xiao_wall_top_fit.py](xiao_wall_top_fit.py)) | fits | ≥ 0.02 mm per side (≥ 0.04 mm over the width) |
| Column spacing at the PCB end | 17.74 mm (STEP), against a 17.78 mm PCB | the PCB passes | the STEP spacing is at least 0.04 mm too small |
| Plug mating through a shell-only cut | plug stops 0.49 mm short (shell 6.65 mm in front of the overmold, full mating within 0.3 mm) | mates fully, with play | ≥ 0.49 mm too pessimistic |

- The V1 fit check had measured the real columns 0.2 mm narrower than the model. That does not hold for this case.
- **Position:** dx = +3.512 mm from V1: PCB x 33.73–54.69 (end 0.10 mm from the inner wall), receptacle front at x 56.22, U.FL at (35.46, 10.02). The 8.94 × 3.26 receptacle shell leaves only 0.03 mm at the sides and 0.07 mm above and below in the 9 × 3.4 cut (computed). An earlier text gave 1.15 mm: that is `usb_dist` in `xiao_wall_top.json`, which cannot be the gap of the shell.
- **Assembly:** the receptacle enters the wall by 1.43 mm, so the carrier goes in tilted, USB end first, then drops onto the bosses.
- **Outline:** F2W is needed. On F2, pads 1 and 14 would sit only 82 % and pads 2 and 13 only 88 % on the carrier.
- **Open:** measure the real cut (width, height, corner radius, position) and the plug play, and put them on the machining drawing.

![XIAO seen from above between the two case columns at the USB end, pushed against the inner wall](xiao-wall-top.svg)

![The USB-C arrangement confirmed by the physical test: receptacle in the 9 × 3.4 mm cut with the cable plugged in](usb-confirmed.svg)

The column-milling and wall-pocket variants of section 2 and the cut sizes of section 3 are dropped.

## 13. Carrier block plan after the feedback

[variant_a_v11.py](variant_a_v11.py) places courtyard blocks on the new outline and checks edge clearance, overlaps and the screw-head, spacer and boss keepouts. Output: `variant_a_v11.json`, [A-v11-top.svg](A-v11-top.svg), [A-v11-underside.svg](A-v11-underside.svg).

| Block | Side | x × y (mm) | Content |
| --- | --- | --- | --- |
| U1 | top | 33.73–54.69 × 5.86–23.64 | XIAO ESP32S3 |
| P1 / P2 / P3 | top | holes 1–3, 11.6 × 5.6 each | PicoBlade 53398-0571: speed, battery, load J2 |
| P4 | top | 7.3–20.2 × 14.0–19.6 | PicoBlade 53398-0671 6-pin for the M8 leads, or six solder pads |
| HEAD | top | 12.7–20.2 × 19.9–24.6 | TPD4E05U06, 4 × 33 Ω, TPS22919 for the head supply |
| U5o | top | 16.4–20.0 × 25.0–28.3 | IIS3DWB footprint as a DNP option, on the same SPI bus and CS |
| PROT | top | 19.2–29.6 × 6.1–8.9 | PMEG1020EH, PTC 1206 or 0 Ω, TVS (DNP), 100 µF |
| BB | top | 34.0–43.4 × 23.9–28.6 | TPS63031 + L1 1.5 µH + caps, Vbat divider; next to the XIAO 3V3 pad |
| ADC | top, option | 20.5–33.4 × 17.6–28.6 | ADS1234, input and REF filters, TPS22919 excitation switch |
| IOX | top | 26.8–31.6 × 12.9–17.3 | TCA6408ARGTR with RESET pull-up |
| J2B | top | 26.8–33.4 × 9.3–12.6 | TCA9517DGKR J2 bus buffer (decision D5 still open) |
| DBG | top | 19.5–26.4 × 9.3–13.7 | UART0 and boot test pads |
| FE | underside | 7.6–20.4 × 8.0–16.3 | speed inputs × 2 |
| U6 / U7 | underside | 21.0–28.2 × 15.6–24.6 / 21.0–27.0 × 10.2–14.8 | SD NAND, its load switch and pull-ups |
| LORA | underside, option | 35.0–47.6 × 8.6–21.0 | SX1262 module + U.FL |

**Checks:** no block overlaps except U1/P3 (0.01 mm gap) and P2/P3 (0.10 mm), both known from section 6. The lid press spacers at the right bosses stay 0.11 mm from the XIAO edge (Ø2.0). Top blocks use 975 mm² of 1310 mm², the underside 355 mm². Free on top: about 6 × 3 mm at x 20.5–26.4, y 14.0–17.3.

**TCA6408A ports:** P0 EN_M (J2 supply), P1 EN_E (encoder supply), P2 SD NAND power, P3 head supply, P4 ADS1234 A0, P5 A1, P6 PDWN, P7 EXC_EN. With the LoRa option instead of the ADC, P4 becomes the SX1262 RESET. Address 0x20 (ADDR low); check it against the I²C address of the GSV-pico. The TCA6408A has no internal port pull-ups: the enables need pull-downs so the loads stay off until the expander is configured.

**Pin map (variant A, after the feedback):**

| GPIO | XIAO pad | Use |
| --- | --- | --- |
| 1 | D0 | speed A (74LVC1G17 output) |
| 2 | D1 | speed B (bridge R33, as in the V1.1 parts plan). The external head has no INT1. |
| 3 | D2 | Vbat sense, ADC1_CH2 |
| 4 | D3 | head CS (and the U5o option) |
| 5 / 6 | D4 / D5 | I²C: TCA6408A, J2 through the TCA9517 |
| 7 / 8 / 9 | D8 / D9 / D10 | SPI SCK / MISO / MOSI: head, SD NAND |
| 43 / 44 | D6 / D7 | UART0 logs |
| 39 / 40 | bottom pads TP5 / TP4 | ADS1234 SCLK / DOUT-DRDY, or SX1262 BUSY / DIO1 |
| 41 | bottom pad TP3 | SD NAND CS |
| 42 | bottom pad TP2 | SX1262 CS (LoRa option) |

The bottom pads need carrier pads under the XIAO and reflow of the XIAO. The SD NAND shares the SPI bus with the head, so long SD writes delay FIFO reads. The study assumed a tolerance of about 16 ms. The FIFO holds about 19 ms, and the firmware has [about 12 ms of slack on average](../../../../docs/firmware/datenpfad-und-verarbeitung.md).

![Underside of variant A after the feedback with the speed inputs, the SD NAND, its load switch and room for an optional LoRa module](A-v11-underside.svg)

## 14. Antenna A-02: systematic fit

Inputs: radiator 37.4 ± 0.2 × 17.5 ± 0.2 mm, cable 65 mm Ø1.13 with I-PEX 1 ([Seeed 318020968, page 5](https://files.seeedstudio.com/Bazaar/product_pdf/318020968.pdf)), 0.3 mm thick with adhesive (assumed). The datasheet gives no bend radius; it asks not to crease the FPC sharply and to keep it away from metal and large ground planes. The study bends with an inner radius of 3 mm (10 × thickness) and also checks 1 mm. The lid outer face (z 15.8) is the steel.

Scripts: [antenna_a02_fit.py](antenna_a02_fit.py) (flat planes over all angles and centres, bent and folded shapes as 3D solids against the case, lid, gasket and screws, carrier and XIAO) → `antenna_a02.json`; [antenna_a02_diag.py](antenna_a02_diag.py) (where the overlaps sit, small corrections, and the low flat planes again with every obstacle point, because the coarse grid of the first script seeded from every fourth point and misfired there) → `antenna_a02_diag.json`; sketch [antenna_a02_sketch.py](antenna_a02_sketch.py).

| # | Placement | Fits | Margin / collision | Cable needed (of 63 mm) | Distance to copper | Distance to the machine | RF |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Long-wall L at y = 29.79: vertical leg 0.3 mm off the wall from z −3.4, R3, 2.76 mm flap under the lid lip at z 9.55; x 8.5–45.9 | yes, with the carrier edge cut back 0.6 mm (y 28.9) over x 8–46.4 | case 0.19, lid 1.28, gasket/screws 2.45 mm. With 0.03 mm to the wall the drafted wall overlaps 2.3 mm³ (z −3.4 to −1.25). | about 36 (U.FL → left of the XIAO → along the board edge; feed at about z 3.5) | carrier edge 0.5 (edge-on), XIAO 5.3 | 6.1 (flap) to 19 (bottom of the leg) | best of the fitting placements: beside the ground plane rather than over it, most of the radiator 10–19 mm from the steel |
| 2 | Floor channel between the boss rows, edges bent up with R3 (plan 14.4 wide, 3.2 high), any x0 from 0.4 to 16 | yes, if raised 0.15 mm | the only overlap (1.65 mm³) is the 0.1 mm raised floor marking at x 24.6–29.9; R1 (16.6 wide) hits the boss feet | about 30, through a 3.5 × 2.6 mm carrier slot at about (31.9, 10.0) | carrier underside 0.78 above, XIAO 2.4 | 16.6 | poor: the radiator lies under the carrier ground plane; no underside parts above it |
| 3 | Flat on spacers at mid height (z 8.45) | yes | margin 2.34 mm at (25.75, 15.5), 11° | about 25 | 6.85 above the carrier copper, 3.6 above the XIAO shield (from the middle of the film) | 7.2 | poor to fair: whole radiator parallel to both the board and the steel; needs standoffs or a foam block |
| 4 | Flat under the lid (first-round position) | yes | margin 2.97 mm | 52 | shield 8.1 | 2.5 | unusable with the lid on steel |
| 5 | Flat on the floor, on spacers at z −2.0, or stuck to the carrier underside, all angles including diagonal | no | best −1.20 / −1.01 / −1.00 mm (bosses); only a radiator up to 33.7 × 15.7 fits. Rev A cuts off one corner of 7.8 × 3.1 mm, which clears the boss | — | — | 16–19 | — |
| 6 | U across the floor and up both long walls | no as checked | needs both long carrier edges cut back 0.6 mm; 2.2 mm³ left against the case (not resolved) | — | under the carrier | 14.4 | as 2 |
| 7 | End-wall L at x = 0 (opposite USB-C), flap over the carrier | geometrically yes (0.003 mm³) | the M8 socket uses this wall | about 45 | carrier 0.7 (edge cut to x 1.6) | 6.1 | only if the M8 moved to the y = 29.79 wall, which removes 1 |
| 8 | Flat on a wall, standing or lying; folded along the wall–floor corner; plate leaning on the long wall | no / no / see 1 / top 2.55 mm from the steel | walls: 17.5 > 13.8 mm floor-to-lip height; 15.66 mm between the end-wall column fillets | — | — | — | — |

**Recommendation of the study.** Rev A uses the floor instead ([fit](../../fit.md#antenna)). Use the supplied A-02 as the long-wall L (1). It needs a 0.6 mm cut-back of the lower long carrier edge over x 8–46.4, a copper-free strip of about 2 mm along that edge, and the antenna formed with an R3 bend before it is stuck to the wall. The flap rests under the lid lip; the lid does not touch it (1.28 mm).

**Risks and checks.** Folding the radiator changes its tuning; Seeed gives no data for bent use. Measure RSSI or throughput in the closed case bolted to a steel plate, against a reference XIAO with its antenna in free air. Fallbacks, in order: the mid-height flat position (3); a narrower FPC standing flat on the long wall (Kyocera AVX W1F35X8 35.2 × 8.5, TE 2344657 35 × 8; 45 mm parts such as Linx ANT-2.4-FPC-LV 45.2 × 7.2 are marginal along the 43–46 mm free wall length; not re-checked in this round); an external antenna through an SMA bulkhead, which needs a Ø6.4 hole.

![Sections through the case with the placements tried for the uncut A-02 antenna](antenna-a02.svg)

## 15. External IIS3DWB head

**Decision of the project lead:** the IIS3DWB moves onto the machine on a cable of at most 30 cm. The carrier loses U5 and its decoupling; the footprint can stay as a DNP option (U5o).

**Connector: M8 6-pin (recommended)**, because it reuses GSV-pico parts and keeps 4-wire SPI without a firmware change:

- Socket Binder 76 6018 0111 00006-0200: front mount, potted, IP67/IP69K, unshielded, 6 × AWG26 leads 0.2 m, 1.5 A, 30 V; mating thread M8 × 1, mounting thread M8 × 0.5, flange Ø11.5. Panel hole Ø8.1 (D-flat 7.1), **wall 2.5–3.5 mm; our wall is 2.22 mm**: ask Binder, or use a washer on the inside. Tightening torque 1 Nm.
- Position: end wall opposite USB-C, centre y 14.75, z 2.9 (body z −1.1 to 6.9 inside floor −4.0 and lid lip 9.8; the flange sits under the lid flange with about 5 mm to spare). The nut and thread tail reach about x 6.5, so the left board tab (x < 7) is removed. Bond the brass housing to GND with a ring lug under the nut.
- Cable plug Binder 77 3505 0000 50706-0500: 6 × 0.25 mm², shielded (shield on the housing), PUR, Ø5.6, plug Ø10.8 × 39.2, 5 m. Cut it to 0.3 m or order the short version. Minimum bend radius 28 mm (5 × Ø).
- Pinout: 1 MOSI, 2 CS, 3 SCK, 4 GND, 5 MISO, 6 VDD; pairs SCK–GND, MISO–VDD, MOSI–CS.
- Inside, shorten the six leads, crimp them into a PicoBlade 6-pin housing on P4, or solder them to six pads.

**Alternative: PicoBlade 5-pin with 3-wire SPI** through a Ø4.9 hole and a gland: pins 1 VDD, 2 SCK, 3 GND, 4 SDIO, 5 CS; Tensility 30-01129 (5 × AWG30, spiral shield, Ø3.0). Firmware: write CTRL3_C = 0x4C (SIM) blind, then the I2C disable bit in CTRL4_C, then WHO_AM_I; SIM resets with SW_RESET. ESP-IDF 6.0.2 on the S3 supports `SPI_DEVICE_3WIRE | SPI_DEVICE_HALFDUPLEX` with a command phase plus a read phase. It needs a free wall hole (all four are taken) and frees GPIO8.

**Link numbers:**

- Clock: read-timing budget about 74 ns (89 ns pessimistic). At 5 MHz the margin is +26 ns (+11 ns) with 33 Ω series resistors at both ends; 8 MHz fails. The 100 Ω of the GSV-6pico cost about 10 ns, so use 4 MHz with them. Bus duty at 26.7 kHz ODR: 2 MHz 75 %, 4 MHz 37 %, 5 MHz 30 %.
- ESD: TPD4E05U06 (0.5 pF, Vclamp 10 V) at both ends; 10 kΩ CS pull-up at the head; head supply filter 22 Ω + 10 µF + 100 nF; shield to GND at the node only.
- Voltage drop: negligible (IIS3DWB 1.3 mA max, [datasheet, page 6](../../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=6): 0.30 mV over 30 cm of AWG30 at 0.385 Ω/m).
- Head supply switched by a TPS22919 from TCA6408A P3, so the head can be power-cycled after a fault.

**Head:** PCB Ø14 × 1.0 with the IIS3DWB on the stud axis; aluminium or 316L puck Ø20–22 × 16, hex 19, M6 or 1/4-28 stud; rigid epoxy potting; cable soldered and potted, radial exit with strain relief. Usable bandwidth: stud mount above 6 kHz, thin rigid adhesive 2.5–5 kHz, magnet about 2 kHz.

**Vibration path:** with the sensor on the machine, the path machine → lid → gasket → case → carrier no longer affects the measurement. The carrier only has to survive the vibration.

![External IIS3DWB head on its cable and the connector block on the carrier](external-sensor.svg)

**M8 against PicoBlade through Ø4.9 + gland:**

| | M8 6-pin | PicoBlade 5-pin + gland |
| --- | --- | --- |
| Sealing | IP67/IP69K mated | depends on the gland or grommet |
| Field service | plug and unplug | open the case, crimp inside |
| Wall | Ø8.1 hole in the end wall, 2.22 mm wall below Binder's 2.5 mm | Ø4.9, from the drawing |
| SPI | 4-wire, firmware unchanged | 3-wire, SIM bit and half-duplex driver |
| Parts | in stock (GSV-pico) | in stock (GSV-pico); the gland is new |

## 16. Power path

**Decided parts:** reverse-polarity Schottky Nexperia **PMEG1020EH** in series with the battery input, ahead of the **TPS63031** buck-boost; a **PTC** footprint in the battery path, bridgeable with 0 Ω, for 0.5 A peaks. No ideal-diode IC.

Chain: battery box → P2 (pin 2 Vbat, pin 4 GND) → PMEG1020EH → PTC 1206 (or 0 Ω) → 100 µF → TPS63031 (VIN 1.8–5.5 V, 3.3 V fixed, L1 1.5 µH Isat ≥ 1.5 A) → XIAO 3V3 pad.

| Part | Values used | Source |
| --- | --- | --- |
| PMEG1020EH, SOD123F | 10 V, 2 A. VF 100/130 mV at 10 mA, 170/200 mV at 0.1 A, 350/460 mV at 2 A (typ/max). IR 0.7/2 mA at 5 V, 25 °C, much higher at 85 °C. Listed application: inverse polarity protection. | PartsPlan 4d028e9a… (Nexperia, Rev. 04) |
| PTC Littelfuse 1206L110TH (recommended) | Ihold 1.10 A at 20 °C, 0.52 A at 85 °C, Itrip 2.20 A, Vmax 8 V, R 0.040–0.210 Ω (0.1 V at 0.5 A worst case) | PartsPlan 09cba505…, pages 1–2 |
| PTC 1206L075/13.2 (if the node stays ≤ 60 °C) | Ihold 0.75 A at 20 °C, 0.54 A at 60 °C, 0.41 A at 85 °C, Vmax 13.2 V, R 0.09–0.35 Ω | same |
| TPS63031DSK, VSON-10 2.5 × 2.5 | 800 mA at 3.3 V in buck mode (VIN 3.6–5.5), up to 500 mA in boost mode (VIN > 2.4); Iq 25/35 µA (VIN) + 4/6 µA (VOUT); switch limit 900–1300 mA; power save with PS/SYNC low | PartsPlan 7332b6b3… (SLVS696D) |

The Wi-Fi TX peak of about 355 mA at 3.3 V stays below the 500 mA boost-mode limit; the PTC sees the short peaks only through their heating, and the average current is tens of milliamps.

**Where the 3.3 V goes.** XIAO schematic, page 4: VBAT reaches VIN through the P-FET Q1 (LP0404N3T5G), VBUS through the Schottky D2; the buck SGM6029 (EN tied to VIN, 600 mA) makes VCC_3V3, which is the 3V3 pad; the charger SGM40567 (110 mA, R10 220 kΩ) charges BAT from VBUS ([XIAO schematic, page 4](../../../../docs/referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf#page=4)).

| Option | Pro | Con |
| --- | --- | --- |
| TPS63031 → 3V3 pad, BAT open (recommended) | full use of the cell down to about 2 V; the XIAO charger has no battery to charge | Back-feeding the 3V3 pin is not documented. The SGM6029 datasheet describes 100 % duty mode and a 120 nA shutdown current but says nothing about reverse current (PartsPlan 79d7e25a…, page 16; "reverse" and "body diode" not found). Without USB, VIN rises through the high-side switch or its body diode. With USB plugged, the two regulators run in parallel. |
| Raw pack → PMEG → PTC → BAT pad | no regulator on the carrier | the PMEG drop (0.2–0.3 V) plus the SGM6029 dropout brown out a Li-ion cell at about 3.4–3.5 V; the charger pushes into the pack through the PMEG leakage (mA) when USB is plugged |
| TPS63030 (adjustable, new part) at 3.6 V → BAT | XIAO regulator stays in charge | charger pushes 110 mA against the TPS63030 output with USB plugged; new part |

**Bench test before the layout:** feed 3.3 V into the 3V3 pad of a XIAO with BAT and USB open; measure the current at rest and in deep sleep and check the 5V pad for back-feed. Then plug USB with the supply on and measure both currents. If either is unacceptable, put a Schottky or a load switch between the TPS63031 and the 3V3 pad, or take the TPS63030 route.

**XIAO BAT pad and charger:** leave the BAT pad unconnected. The battery is external and is not charged by the node.

**Battery monitor:** 2 × 1 MΩ 0.1 % plus 100 nF (GSV-6pico) on GPIO3 (ADC1_CH2), after the PTC. It draws 2.1 µA at 4.2 V, about 18 mAh per year.

**Energy budget:** the TPS63031 quiescent current of about 29 µA is about 0.25 Ah per year, 3.6 % of a 7 Ah pack. Add it to the [energy budget](../../../../docs/firmware/interval-energy-budget.md).

**Battery box.** The BOX4U 6U-060604 (outside 59.9 × 59.9 × 40.1 mm, inside about 52–53 mm with corner posts) cannot take an 18650 (65 mm). A cell of at most 50 mm length (18500, ER14505 AA, ER26500 C) might fit; check with the box drawing. With AWG30 and a 1S cell, keep the battery cable at or below about 0.5 m (section 6); the buck-boost tolerates the drop better than the XIAO buck did.

## 17. J2: digital GSV-pico or analog bridge

- **Digital (default):** P3 carries the digital row of the GSV-pico pin sheet (VCC 3.3, Vbat, SCL, GND, SDA). The bus goes through the TCA9517 of the V1.1 plan (decision D5).
- **Analog full bridge (assembly option):** P3 carries +Us, +Ud, −Ud, −Us, shield (QB) as on the GSV-pico pin sheet. The GSV-6pico front end fits as the ADC block (20.5–33.4 × 17.6–28.6, 142 mm²):
  - ADS1234IPW (TSSOP-28) on AIN1; 100 Ω / 10 nF C0G input filter; REF filter; ratiometric reference from the excitation;
  - excitation +Us switched by a TPS22919 (EXC_EN on TCA6408A P7); A0, A1, PDWN on P4–P6; GAIN and SPEED strapped by resistors;
  - SCLK and DOUT/DRDY on GPIO39/40. The ADS1234 drives DOUT continuously, so it cannot share MISO with the head and the SD NAND.
  - In the digital build, the ADC block is not fitted, and the TCA9517 is fitted; in the analog build, the reverse.
- **Not checked:** the routing of the ADC block, the AVDD supply (3.3 V from the TPS63031 or a separate LDO for low noise), and the bridge excitation current from the TPS63031 (about 9.4 mA for 350 Ω at 3.3 V).

## 18. LoRa option

- **The Wio-SX1262 cannot stack.** The XIAO B2B socket J3 (Hirose DF40C-30DP-0.4V) sits on the XIAO underside. The Wio STEP (downloaded) gives a 17.78 × 21.44 × 1.6 mm PCB, an 11 × 11.6 × 2.2 mm SX1262 module on one side and a 3.5 mm B2B connector on the other: 7.3 mm below the XIAO underside.
  - XIAO soldered flat: the module reaches z −5.7, 1.7 mm into the floor, and the carrier would need a full XIAO-size hole under the castellations. Does not fit.
  - XIAO raised on headers over the Wio: the receptacle centre rises to z 11.9, above the rim and the lid lip, and its top at 13.7 hits the lid plate (13.3). Does not fit.
  - A forum post says the plain XIAO ESP32S3 does not populate the B2B socket at all (only the Sense and Plus versions and the kit); check on a board.
- **Option instead:** an SX1262 module (about 11 × 11.6 × 2.2 mm) on the carrier underside under the XIAO (block LORA), on the shared SPI bus with CS on GPIO42, BUSY and DIO1 on GPIO39/40 and RESET on TCA6408A P4. It excludes the ADS1234 option (same pins and ports).
- **Antenna:** an 868 MHz antenna is much larger than the 2.4 GHz one and the case is bolted to steel. Plan an SMA bulkhead (Ø6.4 hole, a fifth hole) with an external antenna; an internal chip antenna would be very inefficient.

![Sections of the stack with the Wio-SX1262 below the XIAO, showing that the height is missing](wio-stack.svg)

## 19. Parts: shared with the GSV-6pico or GSV-pico, and new

| Function | Part | Source |
| --- | --- | --- |
| Buck-boost | TPS63031DSK, L1 1.5 µH (Isat ≥ 1.5 A) | GSV-6pico |
| Load switches (head, SD NAND, J2/encoder supply, bridge excitation) | TPS22919DCKR | GSV-6pico |
| Passives | 0603: 10/22 µF 10 V X7R, 1 µF, 100 nF, 10 nF C0G, 100k, 10k, 100R; FB 600 Ω at 100 MHz; 1 MΩ 0.1 % × 2 | GSV-6pico |
| Bridge ADC (option) | ADS1234IPW with the 100 Ω / 10 nF C0G filters | GSV-6pico |
| Cable entries | Molex PicoBlade 53398-0571 SMD, 53047-0510 THT, housings, pre-made cables; Tensility 30-01129 | GSV-pico |
| Sensor connector | Binder M8 6-pin socket 76 6018 0111 00006-0200, cable plug 77 3505 0000 50706-0500 | GSV-pico |
| Reverse polarity | Nexperia PMEG1020EH | new (owner decision) |
| PTC | Littelfuse 1206L110TH (or 1206L075/13.2), 1206 0 Ω | new |
| I/O expander | TI TCA6408ARGTR (replaces the TCA9536DGKR) | new (owner decision) |
| J2 bus buffer | TI TCA9517DGKR | new (V1.1 plan, D5) |
| Speed inputs × 2 | 74LVC1G17GW, TSD36DYFR, BZX384-C5V1, 100 pF C0G, 1 % dividers, 1N4148W (OC option) | new (owner decision, V1.1 parts plan) |
| Head link ESD | TI TPD4E05U06 × 2; 33 Ω × 8 if 5 MHz is wanted | new |
| Sensor head | Ø14 × 1.0 PCB, IIS3DWB, puck, M6 stud, epoxy | new (IIS3DWB from stock) |
| SD NAND | CS SD NAND, LGA-8 6 × 8 | new (V1.1 plan) |
| P4 | PicoBlade 53398-0671 6-pin, 51021-0600 housing, crimps for AWG26 (or solder pads) | new |
| Case parts | M8 nut and ring lug (check what comes with the socket), three grommets or glands for Ø4.9, DAE vent or plug for hole 4, silicone USB-C dust cap | new |
| LoRa (option) | SX1262 module, U.FL, sub-GHz antenna, SMA bulkhead | new |
| Not suitable | ESP32-S3-MINI-1-N8 of the GSV-6pico (no PSRAM; the firmware uses about 5.7 MB of the XIAO's 8 MB); Conec HD D-sub 15 (too tall for the 13.8 mm wall) | — |

The GSV-6pico has no reverse-polarity, TVS or ESD parts; its README says to charge externally and never connect USB 5 V to VBAT.

## 20. Conflicts and open questions after the feedback

**Conflicts:**

| # | Conflict | State in Rev A (2026-12-22) |
| --- | --- | --- |
| 1 | The M8 needs a 2.5–3.5 mm wall; the 1551 wall is 2.22 mm | A 0.50 mm washer under the nut. Confirm sealing on a sample |
| 2 | The end-wall antenna L and the M8 compete for the same wall | The M8 has the wall |
| 3 | The long-wall antenna needs the lower long carrier edge cut back 0.6 mm and a copper-free edge strip; BB and the ADC block end 0.3 mm inside the new edge | Gone. The antenna lies on the floor and the edge is straight |
| 4 | Back-feeding the XIAO 3V3 pad is undocumented | Open. R1 stays open until the bench test |
| 5 | LoRa and the ADS1234 option exclude each other (GPIO39/40, TCA6408A P4) | Gone. No LoRa module |
| 6 | All four wall holes are used; a PicoBlade sensor entry or an SMA bulkhead needs a fifth hole | Two holes are used |
| 7 | The SD NAND shares the SPI bus with the head | Still so. Test the bus timing during SD access |
| 8 | P2/P3 courtyards 0.10 mm apart, P3/XIAO 0.01 mm | Gone. P3 was removed |

**Questions:**

| # | Question | State in Rev A (2026-12-22) |
| --- | --- | --- |
| 1 | Measure the milled USB cut and the plug play for the drawing | A 9.2 × 3.5 mm cut is proposed. Test it with the soldered carrier |
| 2 | Is the long-wall L acceptable, with a test of the received signal strength on a steel plate before release? Or fund an external antenna now? | Replaced by the floor position. The radio test is still open |
| 3 | Is the M8 × 0.5 socket allowed on a 2.22 mm wall, and what comes with it (nut, O-ring)? | See conflict 1 |
| 4 | M8 leads into P4 (PicoBlade 6-pin) or soldered to pads? | Soldered into six plated holes |
| 5 | Which cell fits the battery box BOX4U 6U-060604, and which cable length? | Open |
| 6 | Run the 3V3 back-feed bench test, or design in the TPS63030 → BAT alternative? | Test planned |
| 7 | GSV-pico I²C address, to check against the TCA6408A (0x20/0x21) | Not needed, the digital interface was removed |
| 8 | Does the plain XIAO ESP32S3 have the B2B socket fitted? It matters only for a future stack | Open |

## Files

**Current (after the feedback):**

- Scripts, standard library: [variant_a_v11.py](variant_a_v11.py) (block plan, checks), [wall_sketches.py](wall_sketches.py) (XIAO at the wall, USB-C, external head, Wio stack), [antenna_a02_sketch.py](antenna_a02_sketch.py).
- Scripts, FreeCAD (`freecadcmd <script>`): [xiao_wall_top_fit.py](xiao_wall_top_fit.py), [antenna_a02_fit.py](antenna_a02_fit.py), [antenna_a02_diag.py](antenna_a02_diag.py) (run after the fit).
- Data: `variant_a_v11.json`, `xiao_wall_top.json`, `antenna_a02.json`, `antenna_a02_diag.json`.
- Sketches: [A-v11-top.svg](A-v11-top.svg), [A-v11-underside.svg](A-v11-underside.svg), [xiao-wall-top.svg](xiao-wall-top.svg), [usb-confirmed.svg](usb-confirmed.svg), [antenna-a02.svg](antenna-a02.svg), [external-sensor.svg](external-sensor.svg), [wio-stack.svg](wio-stack.svg).

**First round (history):**

- Scripts: [layout_study.py](layout_study.py); [xiao_wall_fit.py](xiao_wall_fit.py), [underside_fit.py](underside_fit.py), [antenna_fit.py](antenna_fit.py) for FreeCAD; [usb_options.py](usb_options.py).
- Data: `placement.json`, `xiao_wall.json`, `underside.json`, `antenna.json`.
- Sketches: [overview.svg](overview.svg); [A-xiao.svg](A-xiao.svg), [B-wroom1u.svg](B-wroom1u.svg), [C-mini1u.svg](C-mini1u.svg); [A-underside.svg](A-underside.svg); [antenna.svg](antenna.svg); [usb-cutout.svg](usb-cutout.svg); [usb-options.svg](usb-options.svg) and `usb-A.svg` to `usb-E.svg`. They still show dx 1.80, the on-carrier IIS3DWB and the lid antenna.

**Sources:**

- Downloaded only to the session scratchpad, not to the repo: Seeed A-02 antenna `318020968.pdf`; Espressif ESP32-S3-WROOM-1/1U datasheet v1.8; Espressif ESP32-S3-MINI-1/1U datasheet v1.7; Seeed `Wio-SX1262_for_XIAO_3D_file.step` (3.75 MB).
- PartsPlan (doc hash, pages): PMEG1020EH 4d028e9a…; TPS63031 7332b6b3… (SLVS696D); SGM6029 79d7e25a…, page 16; ADS1234 1fa87dc2… (SBAS350H); Littelfuse 1206L 09cba505…, pages 1–2.
- Company share, read only: `Z:\Elektronik\GSVpico\` (Binder, Tensility, Molex, BOX4U 6U-060604, Hammond 1551, Conec, pin sheet `Belegung-Picoblade.pdf`, machining drawing `Gehaeuse-Bearbeitung.pdf`); GSV-6pico `README.txt` and `BOM.csv`.
- Repo: [XIAO schematic, pages 3–4](../../../../docs/referenz/pdf/Seeed_XIAO_ESP32S3_Schaltplan.pdf#page=4); [V1.1 parts plan](../../../../docs/todo/modular-sensor-pcb-v1.1-parts.md).

## 21. Decisions after the study

Taken with the project lead on 2026-12-21, if no other date is given.

- **External sensor connector, update the same day:** the project lead prefers the 6-pin Binder M8 (series 718, flange socket 76 6018 0111 00006-0200 in the end wall, as in section 15) over a PicoBlade cable entry. The sensor head plugs in with a 6-core M8 cable; inside, the socket's six AWG26 leads go to the carrier, preferably through a 6-pin PicoBlade header with AWG26 crimp contacts (soldered pads as the alternative). Still open: Binder's confirmation for the 2.22 mm wall. Rev A solders the leads into six holes and puts a 0.50 mm washer under the nut.
- **External sensor link (earlier the same day, superseded at the wall by the M8 decision above):** a 6-core cable and a 6-pin Molex PicoBlade header on the carrier, 4-wire SPI as today (CS, SCK, MOSI, MISO, 3V3, GND). This replaces the M8 recommendation of section 15 and the 5-core Tensility 30-01129 / 3-wire SPI alternative. Still to choose: the 6-core cable (shielded, temperature rating at the bearing housing; the Tensility cable is rated only to 70 °C), the cable entry (gland in a wall hole) and the matching PicoBlade housing and crimp contacts for the chosen gauge.
- **Speed inputs:** Schmitt-trigger channels with the 74LVC1G17 (D4 answered); the MMBT3904 / NSBC114ED transistor stage is dropped.
- **I/O expander:** TCA6408A replaces the TCA9536.
- **Reverse polarity:** PMEG1020EH; PTC footprint with 0 Ω option.
- **3V3 back-feed of the XIAO:** stays an open question with a planned bench test; keep room for the fallback. Rev A has the open link R1 for this.
- **Antenna:** the A-02 radiator may be trimmed outside its copper traces (owner); Rev A uses the flat floor placement since 2026-12-22 with one corner of 7.8 × 3.1 mm cut off ([fit](../../fit.md#antenna)). Trimming the long sides would cut traces. The long-wall L remains the fallback.
