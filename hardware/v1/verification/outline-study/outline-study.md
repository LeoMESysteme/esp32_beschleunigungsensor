# Carrier outline study: 90° corners

[Hardware overview](../../README.md) · [Enclosure fit of Rev A](../../fit.md) · [Layout study](../layout-study-esp32s3/layout-study.md) · [Verification](../README.md)

> [!NOTE] Design history of 2026-12-21, compared with Rev A on 2026-12-22
> The study compared outlines for the V1 carrier, the two-board design with the DF40 connector. Its result F2 was built into V1 and then replaced by [Rev A](../../README.md). "Today" on this page and in the sketches means the carrier before the study (option A).

The case has four round corner columns that carry the lid screws. The first carrier followed them with curved cutouts. The project lead asked whether plain 90° corners would do, and whether the vibration sensor IIS3DWB could sit directly on the carrier. The project owner then asked for a version in which no corner is larger than 90° and the cutouts stay round (F).

The answer: F2 has only 90° corners, keeps at least 0.50 mm to the columns in the model, moves no part and gains 17.5 mm². The project owner chose it on 2026-12-21. All clearances here are computed from the case model. None was measured on a board.

## Options at a glance

| Option | Size (mm) | Area (mm²) | Gap to the columns, left / right | For | Against | Verdict |
| --- | --- | ---: | --- | --- | --- | --- |
| A Today | 52.6 × 29.5 | 1390.8 | 0.56 / 0.56 | Nothing changes | Curves and slanted flanks | Replaced |
| B 90° notches | 52.6 × 29.5 | 1390.2 | 0.55 / 0.35 | Simple shape | Two XIAO pads miss the copper-to-edge rule by 0.005 mm, one via moves | Only as B′ |
| B′ B with R1 tab tips | 52.6 × 29.5 | 1390.2 | 0.55 / 0.45 | Meets all rules | One via and two track segments move | Best without the 90° wish |
| C Rectangle with USB tab | 45.6 × 29.5 | 1281.6 | 0.55 / 0.35 | Straight left edge | Speed connector J3 and its parts must move | Rejected for V1 |
| C1 Plain rectangle | 40.5 × 29.5 | 1194.8 | 0.55 / 0.55 | Simplest shape for this case | As C, and the XIAO moves away from the USB opening | Rejected |
| D Full rectangle | 52.6 × 29.5 | 1551.7 | Overlaps by 4.0 / 3.5 | Most area | Does not fit the Hammond case | Only for a case without columns |
| E Sensor on the carrier | As B | 1390.2 | 0.55 / 0.35 | Shorter path from sensor to screw | Gives up the plug-in sensor board | Feasible, not taken |
| F1 Round cutouts, concentric | 52.6 × 29.5 | 1408.3 | 0.55 / 0.55 | Even gap around the columns | Tab tips are 94°, not 90° | Rejected |
| F2 Round cutouts, straight tab | 52.6 × 29.5 | 1408.3 | 0.55 / 0.50 | All corners 90°, no part moves | Cutout on the right not concentric | Chosen for V1 |

![Options A to F2 as small top views with area, clearance and parts that must move](options.svg)

## What Rev A kept

| Topic | F2 | Rev A ([outline](../../tools/carrier_rev_a.py)) |
| --- | --- | --- |
| Left side | Two round cutouts, board tab with J3 between them | Straight edge at x = 7.00 as in option C, because the M8 socket needs the space |
| Right cutouts | Leg at x = 47.5, R4 inside corner | Concentric with the columns at R4.72, 0.30 mm away, leg at x = 48.28 |
| USB tab | Ends at x = 52.6 with sharp 90° tips | Ends at x = 54.5 with R1.5 corners |
| Area | 1408.3 mm² | About 1332 mm² (same method, coax slot not subtracted) |
| All corners at most 90° | Yes | Not a goal any more |
| Column data and case frame | Section 1 | Still valid |

> [!WARNING] Tight spot in Rev A
> The two board corners at (48.28, 0) and (48.28, 29.5) lie almost on the rounded transition between column and side wall. Computed with the case slices of this study, the gap is 0.007 mm at the boss seat and 0.05 mm at the top of the board. The leg at x = 47.5 in options B to F2 avoided this. Check the fit on a sample, or cut these corners back.

## Where to find what

| Section | What you find there | Still valid? |
| --- | --- | --- |
| [Method](#method) | Inputs, computed values, how to run the scripts | Yes, with the earlier board files |
| [1. Case columns and bosses](#1-case-columns-and-bosses) | Position, radius and draft of the columns | Yes, for every board in this case |
| [2. Options](#2-options) | Each outline with clearances, conflicts and sketch | History. Parts and nets are those of V1 |
| [3. Recommendation](#3-recommendation) | Order of choice and reasons | History |
| [4. Open questions](#4-open-questions) | Questions of the study with their state | Yes |

## Method

- **Case.** [extract_columns.py](extract_columns.py) (FreeCAD 26.3) slices `hardware/v1/3d/enclosure/case_bottom.step` at 11 heights from the boss seat (z = 0.02 mm) to just below the lid (z = 9.6 mm; the lid starts at z = 9.80 mm). [make_parts.py](../../3d/make_parts.py) cut this solid out of `GSV-32L4_SG_Gesamtkonstruktion_Bohrungen_R01.step` and moved it into carrier coordinates, the frame of the [fit page](../../fit.md#datum-and-outline). The slices go to [columns.json](columns.json).
- **Board.** [study.py](study.py) uses only the Python standard library. It reads the outline from [pcb.py](../../tools/pcb.py) (`edge`) and reads the courtyards, pads, tracks, vias, holes and the copper logo from [carrier.kicad_pcb](../../carrier/carrier.kicad_pcb). Both files are only read. It then computes for each option:
  - the clearance from the board edge to the column surfaces at board height (z = 0 to 1.6 mm);
  - the board area by scan lines, plus the areas removed and added compared with today;
  - courtyards that leave the outline;
  - copper closer to the edge than 0.25 mm (`min_copper_edge_clearance` in [gen.py](../../tools/gen.py));
  - support of the four boss tops.
- **Physical columns.** A measurement of 2026-12-18 gave 17.6 mm between the real columns at the USB end instead of 17.8 mm in the model. "Phys." values therefore subtract 0.1 mm from every clearance to the right columns. A [later test with a real XIAO](../layout-study-esp32s3/layout-study.md#12-xiao-at-the-wall-confirmed-by-the-physical-test) in the case found the opposite: at least 0.04 mm more room than the model. Treat the "phys." values as the cautious case.
- **Router radius.** The V1 docs give none, so the study assumes 0.5 mm. The outlines model it in every inside corner. Outside corners stay sharp.
- **Run.** The board files now hold Rev A, so `study.py` needs a copy of the revision it was made for. With it the script redraws the sketches exactly, and the numbers on this page were checked against its output (2026-12-22). The case slices were not computed again; they need `freecadcmd extract_columns.py`.

  ```bash
  mkdir -p /tmp/v1 && git archive ea5b0fd hardware/v1/tools hardware/v1/carrier | tar -x -C /tmp/v1
  PCB_V1_OUTPUT=/tmp/v1/hardware/v1 python hardware/v1/verification/outline-study/study.py
  ```

## 1. Case columns and bosses

All values are in carrier coordinates (mm) at the boss seat. The cavity measures −0.29 to 54.79 × −0.29 to 29.79 mm, so 0.29 mm remains between the board's straight edges and the side walls in every option. That is already just under the 0.3 mm target today.

| Column | Occupies (from the walls) | Inner corner | Wall fillets | Lid screw hole |
| --- | --- | --- | --- | --- |
| Top left | x ≤ 5.92, y ≤ 5.92 | R4.42 about (1.50, 1.50) | R1.0, tangent at x = 6.92 and y = 6.92 | Ø2.4 at (1.50, 1.50) |
| Bottom left | x ≤ 5.92, y ≥ 23.58 | R4.42 about (1.50, 28.00) | R1.0, tangent at x = 6.92 and y = 22.58 | Ø2.4 at (1.50, 28.00) |
| Top right | x ≥ 48.58, y ≤ 5.92 | R4.42 about (53.00, 1.50) | R1.0, tangent at x = 47.58 and y = 6.92 | Ø2.4 at (53.00, 1.50) |
| Bottom right | x ≥ 48.58, y ≥ 23.58 | R4.42 about (53.00, 28.00) | R1.0, tangent at x = 47.58 and y = 22.58 | Ø2.4 at (53.00, 28.00) |

- **Draft.** The columns get slimmer with height by about 0.02 mm per mm:

  | z (mm) | Faces at x (left / right) | Inner corner radius |
  | --- | --- | --- |
  | 0.02 | 5.92 / 48.58 | R4.42 |
  | 1.6 | 5.89 / 48.61 | R4.39 |
  | 3.2 | 5.87 / 48.63 | R4.37 |
  | 6.4 | 5.81 / 48.69 | R4.31 |

  At z = 9.6 mm the slice cuts the column head below the lid seat. The section at the seat is the largest one. Every part that stays inside the board outline therefore clears the columns at least as well as the board edge does, up to the lid. The tallest parts (XIAO with Wio) are not in this check; the [fit page](../../fit.md) covers the XIAO.
- **Bosses.** Four bosses carry the board, each Ø4.78 mm with a Ø1.9 mm hole, at (9.75, 4.75), (9.75, 24.75), (44.75, 4.75) and (44.75, 24.75). Their tops are at z = 0. The slices show no ribs or fillets that would connect them to the columns or walls at board height. Every option below supports all four boss tops completely.

## 2. Options

| Option | Area (mm²) | Change | Columns left | Columns right, model / phys. | What has to move |
| --- | --- | --- | --- | --- | --- |
| **A** Today | 1390.8 | – | 0.56 | 0.56 / ~0.46 | – |
| **B** 90° notches | 1390.2 | −0.6 (10.5 removed, 9.9 added) | 0.55 | 0.35 / ~0.25 | STRAP via and 2 track segments; XIAO pads 1 and 14 end 0.245 mm from the edge |
| **B′** = B with R1 tab tips, notches to y = 6.2 | 1390.2 | −0.5 | 0.55 | 0.45 / ~0.35 | STRAP via and 2 track segments only |
| **C** Rectangle 7.0–47.5 plus USB tab | 1281.6 | −109.2 (−7.9 %) | 0.55 | 0.35 / ~0.25 | J3, D3–D7, R16, R22–R25, 29 track segments, 6 vias, plus everything listed for B |
| C1 Pure rectangle 7.0–47.5 × 29.5 | 1194.8 | −196.0 (−14.1 %) | 0.55 | 0.55 / ~0.45 | As C, plus the XIAO moves 2.1 mm towards −x, see below |
| **D** Plain rectangle 52.6 × 29.5 (BOPLA only) | 1551.7 | +160.9 (+11.6 %) | Overlaps by 4.0 | Overlaps by 3.5 | Nothing; cannot fit the Hammond case |
| **E** Sensor on the carrier, B outline | 1390.2 | −0.6 | 0.55 | 0.35 / ~0.25 | As B. J1 (DF40) and R35 are removed, and U5, C9, C10 and J5 are added |
| **F1** Max. 90°, R5.5 cutouts concentric with the columns | 1408.3 | +17.5 (+1.3 %; 3.7 removed, 21.2 added) | 0.55 | 0.55 / ~0.45 | Nothing. But the two USB tab tips are 94°, not 90° |
| **F2** Max. 90°, R4 inside corner, straight tab edge at y = 6.4 (chosen) | 1408.3 | +17.5 (+1.3 %; 3.2 removed, 20.7 added) | 0.55 | 0.50 / ~0.40 | Nothing |

"Columns" is the smallest distance to a column, including its R1.0 wall fillets. In B to F the left value of 0.55 mm is set by the fillet next to the notch corner; the column faces and R4.42 corners are 1.08 mm away there. Where the fillets run into the walls, every option that fits the Hammond case has 0.29 mm, the same as along the straight walls.

The holes H1 and H2 stay at least 1.10 mm from the edge (today 1.10 mm; 1.45 mm in B, B′, C, C1 and E; 1.70 mm in D, F1 and F2). All test points keep their clearance in every option.

### A. Today (reference)

![Option A: curved cutouts follow the four columns, slanted flanks lead to the USB tab](A-today.svg)

The concave R4.42 arcs follow the columns with 0.56 mm of clearance (about 0.46 mm at the real USB-end columns). The chamfered flanks from (47.3, 4.18) to (52.28, 6.78) and the mirrored pair at the bottom leave room for the XIAO's USB-end corners. The XIAO courtyard already overhangs these flanks by 1.15 mm; this is known item R7 in the [V1.1 plan](../../../../docs/todo/modular-sensor-pcb-v1.1.md).

### B. 90° notches

![Option B: rectangular notches at the four columns; two XIAO pads and one via are too close to the edge](B-90deg-notches.svg)

- **Outline.**
  - Left: 7.0 × 7.0 mm notches.
  - Right: notches from x = 47.5 mm to the end, down to y = 6.25 mm and up from y = 23.25 mm. The tab between them is 17.0 mm wide instead of 15.0 mm.
  - Overall size stays 52.6 × 29.5 mm.
  - Four inside corners with the router radius.
- **Why these sizes.** The notch edges sit where the R1.0 wall fillets of the columns end. The outer notch corners at the walls therefore keep 0.29 mm, the same as the straight edges along the walls. The column bodies are 0.55 mm away at the left, and 0.35 mm away at the tab tip.
- **The tight spot is the USB end.** The tip of the tab at (52.6, 6.25) is 0.35 mm from the R4.42 corner of the column in the model, about 0.25 mm at the real columns. XIAO pads 1 (D0) and 14 (5 V) reach y = 6.495, which leaves 0.245 mm to the notch edge (rule 0.25 mm). No sharp-cornered notch depth meets both the column target and the copper rule:

  | Notch to y = | Column clearance, model / phys. | Pad-to-edge clearance |
  | --- | --- | --- |
  | 6.15 | 0.25 / 0.15 | 0.35 |
  | 6.20 | 0.30 / 0.20 | 0.30 |
  | 6.25 | 0.35 / 0.25 | 0.245 |

- **B′ solves it.** Give the two outer tab corners an R1.0 (an outside corner, not a cutout) and stop the notches at y = 6.2 mm. The right columns then have 0.45 mm (about 0.35 mm physical), and the pads have 0.295 mm. A dotted line in [B-90deg-notches.svg](B-90deg-notches.svg) shows B′.
- **Copper conflict.** Only one, in the removed area at the top right: the STRAP net via at (47.80, 6.00) with its F.Cu segment from (46.0, 4.2) and its B.Cu segment to (46.1, 7.7). STRAP connects the DNP R9 to XIAO D2. Moving the via about 0.7 mm towards −x or +y is enough. No part has to move.
- **Conflict with R7.** The plan says to extend XIAO pads 1 and 14 to the module edge (y = 5.85). That conflicts with B and B′, because those pads would then hang over the notch. A stepped right notch keeps both possible:
  - x = 47.5–49.6: notch only down to y = 4.85; this step corner keeps 0.35 mm to the column in the model;
  - from x = 49.6: notch down to y = 6.2.
  - It is not drawn.

### C. Rectangle that fits the Hammond case

![Option C: the straight left edge cuts off connector J3 and its protection diodes](C-rectangle-hammond.svg)

- **Size.** The largest full-height rectangle runs from x = 7.0 to 47.5 mm (40.5 × 29.5 mm). Its four corners land where the column wall fillets end: they keep 0.29 mm there, as the walls do, and 0.55 mm to the column faces. The next best rectangle uses the full length between the columns, 52.6 × 17.0 mm, and is far smaller (894 mm²).
- **C, rectangle plus the USB tab.** This is what the XIAO needs: it keeps the right side of B, so B′'s R1 tab tips apply here too. The plain left edge at x = 7.0 cuts away:
  - the whole speed-input entry: J3 and the ESD diodes D3–D7;
  - the pads of the series links R16 and R22–R25, which end 0.10 mm from the new edge;
  - 29 track segments and 6 vias (5 GND, 1 STRAP).

  J3 would have to move about 7 mm inwards, between H1 and H2. That area holds R16–R26 today, and the daughterboard sits above it at z = 3.1–4.7 mm. The cable entry would also move away from the left wall.
- **C1, pure rectangle without a tab.** The XIAO pads reach x = 49.32, so the XIAO would have to move 2.07 mm towards −x. Its courtyard would then overlap Q2, R3, R11, R12, R13, C1, C3, U2, R27 and R20. The USB-C receptacle front would end 4.16 mm behind the inner end wall and 6.38 mm behind the outer face at x = 57.01 (today 2.09 and 4.31 mm). The plug might no longer latch.

### D. Plain rectangle for the BOPLA case only

![Option D: the full rectangle overlaps all four columns](D-rectangle-bopla.svg)

The full 52.6 × 29.5 mm rectangle adds 161 mm² (+11.6 %). No part, pad or track is affected, and the XIAO corner overhang from R7 disappears.

It cannot go into the Hammond case: it overlaps all four columns, by up to 4.0 mm at the left and 3.5 mm at the right.

The BOPLA rail enclosure ([rework plan, section 7](../../../../docs/todo/modular-sensor-pcb-v1.1.md#7-rail-enclosure-bopla-euromas-x-xt-090604-wl)) has no columns where the board sits. Its inner opening is about 80.1 × 52.9 mm. The 29.5 mm wide board cannot reach the domes, which are about 54 × 43 mm apart, so it needs the mounting plate or a wider board anyway. A wider BOPLA board would need no USB tab either, because that enclosure needs no USB opening.

### E. IIS3DWB on the carrier

![Option E: IIS3DWB, capacitors and cable connector J5 on the carrier near H2](E-sensor-on-carrier.svg)

The outline is B (B′ works the same way). J1 (the DF40 receptacle), the daughterboard and R35 (the CS2_S bridge that only served J1) are removed. A free-space search placed the new parts against the existing courtyards, with a 0.1 mm margin and 5.2 mm keepouts at H1 and H2. No courtyards overlap. All values are rough.

| New part | Position (mm) | Note |
| --- | --- | --- |
| U5 IIS3DWB, LGA-14 (courtyard 3.6 × 3.1) | (14.0, 20.4) | Centre 6.1 mm from H2. Today's U1 on the daughterboard is 5.8 mm from H1 |
| C9, 100 nF at VDD (pin 8) | (16.7, 20.4) | [Datasheet, figure 20 and note: C1 and C2 = 100 nF ceramic, as close as possible to the supply pins](../../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=24) |
| C10, 100 nF at VDD_IO (pin 5) | (14.4, 17.9) | The 4R7/1 µF filter used on today's daughterboard (R2, C3) can be added beside them |
| J5, optional external sensor, JST SH 6-pin top entry (about 4.5 × 8 mm) | (15.2, 13.0), in the freed J1 area | 3V3, GND, SCK, MOSI, MISO, CS |

- **Signals.** SCK, MOSI, MISO and CS1 reuse the existing J1 nets to XIAO D8, D10, D9 and D3, including the series resistors R6, R7, R8 and the CS1 pull-up R10. INT1 and INT2 keep their bridges R14 and R34.
- **J5 shares the bus with U5.** Fit either U5 or the cable sensor on CS1, or give J5 its own chip select (open).
- **Coupling.** U5 sits on the board that is screwed down at H2. That removes the DF40 and spacer interface. But the carrier is only screwed at H1 and H2; the lid presses the right side onto the bosses (decision D2). The free spot closest to a screw is set by today's parts. If the DNP open-collector options D8/R30 and D2/R21 moved, U5 could sit about 4 mm from H1 or H2.

### F. Every corner at most 90°

![Options F1 and F2 from above with radii, tab width and clearances](F-max-90deg.svg)

**Reading.** Every corner of the outline is exactly 90° (outside) or 270° (inside):
- no diagonal flanks;
- no small tangent fillets where an arc meets a straight edge;
- the cutouts stay round and end in straight legs that meet the board edges at 90°.

A straight leg can join a round arc without forming a new, non-90° corner only if the leg is tangent to the arc. Both F variants are built from tangent legs and arcs, so neither has a concave corner, and the router radius does not matter (the smallest inside curve is R4).

**Left side (same in F1 and F2).**
- Each cutout is a quarter arc of R5.5 about the column axis, at (1.5, 1.5) and (1.5, 28.0).
- Vertical legs at x = 7.0 meet the top and bottom edges at 90°. Horizontal legs at y = 7.0 and y = 22.5 meet the left edge near J3 at 90°.
- The legs cannot move closer: with a leg corner at x < 6.92 the R1.0 wall fillet comes closer than the 0.29 mm the walls allow. So the radius follows from the leg position: R = 7.0 − 1.5 = 5.5.
- Clearance: 1.08 mm to the column faces and arcs, 0.55 mm to the fillet beside the leg corner, 0.29 mm at the walls.
- Nothing on the left is affected: J3 and D3–D7 start at y = 9.45, and H1/H2 keep 1.70 mm.

**Right side: the two readings differ, because the right column axes lie at x = 53.0, beyond the tab end at x = 52.6.** An arc concentric with the column would turn horizontal only at x = 53.0, so it cannot end in a 90° corner on the board.

- **F1, concentric ("the round cutouts stay" taken literally).**
  - Shape: a vertical leg at x = 47.5 (where the top wall fillet ends), then an R5.5 arc about (53.0, 1.5) down to the tab end. The arc reaches x = 52.6 at y = 6.99.
  - **The two outer tab corners are 94.2°, not 90°.** That conflicts with the wish for 90°. A 90° tip would need the tab end at x = 53.0, 0.3 mm beyond the USB-C receptacle front at x = 52.70. That would put the plug overmold back on the board, which the USB-C rework of V1 had avoided.
  - Tab width at the end: 15.5 mm (today 15.0 mm).
  - Clearance: 1.08 mm radial to the columns (0.98 mm physical) and 0.55 mm at the wall fillets.
  - XIAO pads 1 and 14 keep 0.70 mm, and the STRAP via 1.08 mm.
- **F2, rectangular tab. Chosen by the project owner on 2026-12-21.**
  - Shape: a vertical leg at x = 47.5, an R4 inside corner tangent to that leg and to a straight horizontal tab edge at y = 6.4 (bottom: y = 23.1), and a sharp 90° tip at x = 52.6. The inside corner is round, but it is not concentric with the column; a concentric one hits the same x = 53.0 limit as F1.
  - The tab tip is the closest point to the column: 0.50 mm in the model, about 0.40 mm physical.
  - XIAO pads 1 and 14 are far from that tip, because the R4 corner curves away above them. They keep 0.64 mm, so the tab edge y is no longer a trade-off with the copper rule:

    | Tab edge at y = | Clearance at the tab tip, model / phys. | Smallest copper-to-edge clearance |
    | --- | --- | --- |
    | 6.25 | 0.35 / 0.25 | 0.60 |
    | 6.3 | 0.40 / 0.30 | 0.60 |
    | **6.4** (drawn) | **0.50 / 0.40** | **0.60** |
    | 6.5 | 0.60 / 0.50 | 0.55 |

  - The tab is 16.7 mm wide. The STRAP via keeps 0.86 mm.
- **No conflicts in either variant.** No part, pad, track, via, test point or hole conflicts in F1 or F2. The STRAP via that B moves stays on the board. Both add the area of today's flanks: +17.5 mm² (+1.3 %).
- **XIAO overhang.** The XIAO courtyard still overhangs at the USB end (1.6 mm in F1, 1.4 mm in F2, 1.15 mm today, R7). The XIAO module PCB itself overhangs the tab edge by about 0.5 mm in F2, as it does today along the flanks. The fit check found 0.99 mm from that PCB to the case, and the outline does not change that.
- **R7 pad extension.** Extending pads 1 and 14 to the module edge (corner at (49.32, 5.85)) would leave too little copper-to-edge clearance in both variants: 0.08 mm in F2 and 0.20 mm in F1.
  - F2 with a 5.1 mm inside radius allows it, with 0.51 mm. The arc then runs straight into the tab tip, so no straight tab edge is left; the tip is still exactly 90°.
  - Decide this together with R7.

## 3. Recommendation

0. **With every corner at most 90°, take F2.** Taken on 2026-12-21.
   - Every corner is exactly 90°, the column cutouts stay round, and the tab edges are straight with sharp tips.
   - It meets the column target with margin: 0.55 mm left, 0.50 mm right (about 0.40 mm physical).
   - It moves no part, pad, track or via, and it gains 17.5 mm².
   - F1 fits the "concentric" reading better, but its tab tips cannot be 90° unless the tab grows beyond the USB-C front.
1. **Without the "at most 90°" requirement, take B′.** That is 90° notches at all four columns, with an R1 on the two outside corners of the USB tab and the notches to y = 6.2 mm.
   - Area is unchanged (−0.5 mm²).
   - Clearance is 0.55 mm at the left columns and 0.45 mm at the right columns (about 0.35 mm at the real columns).
   - XIAO pads 1 and 14 keep 0.295 mm to the edge.
   - Only the STRAP via and two segments move.
   - Pure B with all corners sharp misses the 0.3 mm target at the real USB-end columns (~0.25 mm) and the 0.25 mm copper rule at XIAO pads 1 and 14 (0.245 mm). If pads 1 and 14 are to be extended (R7), use the stepped right notch.
2. **Do not take C or C1 for the Hammond case.** They lose 8–14 % of the area and force the speed-input entry (J3 with its ESD and link parts), and for C1 also the XIAO, to move, without any benefit at the columns.
3. **D only for a board that will never go into the Hammond case.** If the node moves to the BOPLA enclosure for good, a plain rectangle (or a larger board sized to the domes) is the natural choice.
4. **E is feasible on the B or B′ outline with today's parts.** It shortens the mechanical path from sensor to screw, but it gives up the modular DF40 daughterboard concept. Decide that question first; the outline does not depend on it.

## 4. Open questions

State on 2026-12-22, with Rev A.

| Question | State |
| --- | --- |
| F: is the round, non-concentric R4 inside corner at the right columns acceptable, or is F1 with 94° tab tips better? | Answered: F2 (2026-12-21) |
| F: does R5.5 on the left (legs at x = 7.0 and y = 7.0) match the intended look? | Answered with F2 as drawn. Rev A has a straight left edge |
| Should "90°" include the two USB tab tips (pure B), or is an R1 outside corner acceptable (B′)? | No longer relevant. Rev A rounds the tab corners with R1.5 |
| Which router radius does the board maker use for inside corners? The study assumes 0.5 mm. Is a sharp-cornered outline wanted (punched or laser cut)? | Open. Rev A has R4.72 arcs in the notches |
| Measure the real right columns again at board height (z = 0 to 1.6 mm), not only at the XIAO. The 0.1 mm correction comes from one measurement at the USB end | Open, and more important for Rev A because of the tight corners above |
| The side walls leave 0.29 mm along the straight edges. Keep the 29.5 mm width, or reduce it by 0.1–0.2 mm? | Rev A keeps 29.5 mm |
| R7: extend XIAO pads 1 and 14 to the module edge? With F2 that needs the 5.1 mm inside radius on the right (0.51 mm copper to edge, see [F](#f-every-corner-at-most-90)); with B the stepped right notch | Replaced. In Rev A the XIAO moved 3.51 mm and has its own land pattern |
| E: keep the plug-in DF40 sensor board, or put the IIS3DWB on the carrier? | Answered: neither. The sensor sits in an external head |
| E: chip select, cable type and length for a cable sensor (SPI up to 10 MHz), cable entry | Answered: HEAD_CS on GPIO4, at most 30 cm, M8 socket. Start at 1 MHz, then test 5 MHz |
| E: vibration transfer test of the carrier mounting (H1/H2 screwed, right bosses pressed by the lid) | No longer needed for the measurement, since the sensor is outside. Retention under vibration is open |
| D: the BOPLA STEP model is needed to decide between the mounting plate and a board sized to the domes | Open |
