# Carrier Rev A · enclosure fit

[Hardware overview](README.md) · [Assembly STEP](assembly.step) · [FreeCAD check](verification/carrier_fit.py) · [Verification reports](verification/README.md)

This page tells you whether carrier Rev A fits its enclosure, where to machine the case and in which order to assemble the node. All clearances are **computed** from the case model and part models with nominal dimensions. Nobody has built it yet. State: 2026-12-22.

The carrier, its cables and the antenna fit the model. Four points need a trial assembly or a decision first:

| Point | What the model says | What to do |
| --- | --- | --- |
| Two board corners at the USB end | Less than 0.01 mm to the case wall at the boss seat, 0.05 mm at the board top | Cut the corners back or try a real board. A normal routing tolerance of ±0.1 mm already collides |
| USB-C opening | The opening on the present drawing is about 1.05 mm too low. The height tolerance is only about ±0.12 mm | [Move the opening up](#usb-c-access), measure the receptacle first |
| Antenna | Fits after one corner is cut. It lies 3.5 mm below the ground planes | [Test the radio range](#antenna) before ordering boards |
| M8 socket and leads | The case wall is thinner than the socket needs. The leads have 7 to 8 mm of slack for soldering | [Washer, spot-face and a trial](#cable-entries) |

The XIAO touches the case model at the USB end (0.016 mm³ overlap). A [real XIAO fitted](verification/layout-study-esp32s3/layout-study.md#12-xiao-at-the-wall-confirmed-by-the-physical-test) in a real case.

![Render of the open enclosure at an angle: carrier on its two screws, M8 socket in the end wall with six leads, battery and speed cable with grommets in the long wall](renders/photo-enclosure-open.jpg)

## Datum and outline

Dimensions are in millimetres. In top view, x increases towards USB and y away from the cable wall. The origin is the upper left of the **original 54.50 × 29.50 study frame**. The new straight left PCB edge lies at **x = 7.00**. Subtract 7.00 from study x coordinates to measure from this board edge. Height z starts at the boss seat, with the carrier top at z = 1.60.

- The four-layer PCB spans **47.50 × 29.50**. The left tab has been removed for the M8. Both long edges are straight, at y = 0 and y = 29.50. The free USB corners have R1.50 fillets.
- **Tight corners.** The board corners at (48.28, 0) and (48.28, 29.50), beside the column cutouts, lie almost on the rounded transition between column and side wall. The gap to the case model is less than 0.01 at the boss seat and 0.05 at the board top. Real cases differ from the model by about −0.1 to +0.04 ([two measurements](verification/outline-study/outline-study.md#method)), so the corners may collide. `fit.json` lists the pair board and case with a gap of 0, because the board rests on the bosses, and so hides this spot.
- H1 and H2 are at (9.75, 4.75) and (9.75, 24.75). Check the M2.5 hardware, contact with the right bosses and retention under vibration.
- Use [the generated outline](tools/carrier_rev_a.py) and [board](carrier/carrier.kicad_pcb) for exact geometry. The case comes from the GSV-32L4 mechanical reference. The [layout study](verification/layout-study-esp32s3/layout-study.md) records the trial with the physical Hammond 1551WHFL.

## Cable entries

| Entry | Wall in study frame | Centre in study frame | Proposed cut |
| --- | --- | --- | --- |
| M8 to P4 | Left end | y = 14.75, z = 2.90 | Ø8.10 pilot, D-flat per Binder drawing |
| Battery to P2 | Long wall at y = 0 | x = 21.40, z = 6.20 | Ø4.90 |
| Speed to P1 | Same wall | x = 33.10, z = 6.20 | Ø4.90 |

The P2 and P1 centres are 11.70 apart. Measured from the new board edge their x positions are 14.40 and 26.10. A Ø3.00 cable leaves 0.95 radial gap in each bore for the grommet. **The two cables have the same plug: never put the battery into P1** ([warning](README.md#connectors)). Confirm the wall orientation on the machining drawing, actual cable diameters, grommets, strain relief and sealing before drilling. The [machined case model](3d/accessories/case.step) closes the old long-wall holes of the reference model.

**M8 mounting.** The [Binder 76 6018 0111 00006-0200 drawing](https://www.binder-connector.com/be-nl/producten/datasheet-total-76-6018-0111-00006-0200-m8-flensdoos-aantal-polen-6-onafgeschermd-litzedraad-ip67-ip69k-ul-m8x05.pdf) specifies a wall of 2.50 to 3.50. The case wall measures 2.20 and has 1.5° of draft, which leaves a wedge of about 0.30 under the flange. Put a 0.50 washer under the nut and spot-face the outer seat flat, about Ø12, so that the O-ring seals evenly. With the washer the nut clears the case by 0.53, and the barrel ends 2.22 from the PCB. The model uses a round hole: machine the anti-rotation flat (7.1) from the Binder drawing. Confirm sealing and the 1 Nm torque on a sample.

**M8 leads.** The six AWG26 leads are soldered into plated holes (P4, Ø0.80, 2.00 pitch), numbered and marked with the wire colour. Work in this order, because the socket goes in from outside and the leads come out inside:

1. Cut the leads to **24** of insulation behind the socket and strip 3 more.
2. Fit the socket in the wall and tighten the nut. It is hard to reach once the board is in.
3. Stand the board upright on the rim at the M8 end, solder side outwards. Push the leads in from the top side, solder them on the underside and trim the ends to 1.0.
4. Check all six contacts for continuity and shorts, then fix the leads to the board top with a drop of adhesive as strain relief. A lead that bends right at the joint breaks under vibration.
5. Pass the antenna plug through the slot, then lower the board, USB end first.

The upright position needs about 16 of lead, so 24 leaves 7 to 8 (calculated, **not tried**). With the board in place, the leads clear the lid by 0.92 and bend to no less than 2.15, which is 1.7 times their diameter. Longer leads touch the lid. See [contact numbers and colours](verification/p4-sensoranschluss.md).

## USB-C access

The wall opening is **9.2 × 3.5 with R1.38 corners, centred at y = 14.74, z = 4.455**. It passes the 8.94 × 3.21 receptacle shell with 0.13 at the sides and 0.145 above and below. The XIAO centre is at (44.212, 14.75) and its receptacle enters the wall by 1.43.

- **Height on the machining drawing.** The present drawing places the opening 5.6 to 9.0 below the rim, centred near z = 3.4. The receptacle on the carrier is centred at z = 4.455, so the opening has to move up by about 1.05, to **4.5 to 8.0 below the rim** (rim at z = 10.7). At the drawn height the receptacle hits the wall.
- **Insertion.** A tilt simulation passes the carrier into the case, USB end first. The vertical tolerance is only about ±0.12. Measure the receptacle height on a soldered carrier before cutting the wall.
- **Plug.** The [physical test in section 12](verification/layout-study-esp32s3/layout-study.md#12-xiao-at-the-wall-confirmed-by-the-physical-test) latched a cable through a nominal 9 × 3.4 opening with a loose XIAO. It did not test the height. Repeat it with the soldered carrier.

A silicone cap closes the opening when USB is not in use ([render](renders/photo-enclosure-usb-cap.jpg)).

## Antenna

The Seeed A-02 lies **flat on the case floor under the carrier**, cable side up. One corner has to go, because the film is 37.4 long and the screw bosses leave 30.1:

![Antenna film from the cable side with the only cut marked in red: the corner of 7.8 × 3.1 mm beside the text 2.4G A-02](renders/antenna-cut.jpg)

- **Cut off only this corner: 7.8 × 3.1**, on the side with the text "2.4G A-02". The cut starts 29.6 from the opposite short edge.
- The copper ends at about 29.3, so **only about 0.3 of plastic remains.** The value comes from a photo of the antenna in hand, scaled to the nominal film size, and may be off by 0.2. Hold the film against a light and cut outside the visible trace.
- **Do not trim the long sides.** An earlier version of this page proposed a width of 14.5. The traces reach the lower and the left film edge, so that cut would have damaged the antenna.

![Antenna film flat on the case floor between the four screw bosses, its coax curls towards the XIAO, carrier removed](renders/photo-enclosure-floor.jpg)

The film covers x 4.6 to 42.0 and y 4.4 to 21.9, with the cut corner at the boss below H1. Seen from above with the M8 on the left, the printed text is upside down. It clears the bosses by 0.20. The raised floor marking (0.15) lies under it. The coax passes a **4.6 × 2.6 slot** at (16.70, 21.95), marked ANT, and runs over U12 to the XIAO with a bend radius of at least 5.0. A U.FL plug for 1.13 mm cable is 3.0 wide and 1.93 high (Hirose U.FL catalogue, page 9, U.FL-LP-068HF) and passes lengthwise with 0.21 at the corners. Measure the plug of the antenna in hand. Plug it in before P1: the U.FL plug is 1.34 from the P1 housing.

**Radio is the open risk.** The film lies 3.5 below the carrier and its ground planes, and Seeed asks to keep it away from large ground planes. Expect detuning and less range. Before ordering boards, compare the signal strength of the floor and of a free antenna in the closed case on a steel plate, with a copper-clad board as the ground plane. The former edge recess at y = 28.90 for an upright antenna on the long wall is gone (decided on 2026-12-22): the board edge is straight at y = 29.50. If the floor position fails the radio test, the antenna needs another place, for example outside the case.

## Board area beside the M8

Extending the carrier to the left around the M8 socket would add two tabs of about 19 mm² each, 3 % of the board. The columns leave y 5.9 to 23.6 at the wall, and the 12 mm washer takes the middle. In the insertion simulation the board still goes in. The tabs are too narrow for a connector, stand unsupported beyond the bosses and hinder access to the nut. Soldering the leads instead of fitting a connector gained about 40 mm² net, which the coax slot now uses in part.

## Nominal clearances

| Pair | Gap in mm |
| --- | ---: |
| M8 barrel to PCB | 2.22 |
| M8 nut to lid | 1.90 |
| M8 leads to lid, PCB edge and parts | 0.92, 0.49, 0.58 |
| P1 wires to lid | 2.08 |
| Antenna film to screw bosses | 0.20 |
| Antenna film to underside parts and P4 joints | 2.39, 2.54 |
| Coax to slot edge, case and parts | 0.07, 0.46, 0.67 |
| U.FL plug to P1 housing | 1.34 |
| Underside parts to case | 0.83 |

[carrier_fit.py](verification/carrier_fit.py) checks 138 pairs and writes [fit.json](verification/fit.json); gaps of 3 mm and more are reported as 3. The connector, antenna and screw models come from the manufacturer drawings ([make_accessories.py](3d/make_accessories.py)). [wire_shapes.py](3d/wire_shapes.py) bends each wire as an elastic strand of fixed length. The leads and the coax are also checked against every part on the board, and the underside parts against case and antenna. Tolerances and solder height are left out, and real wires are less regular. These numbers do not establish ingress protection or vibration endurance. Only H1 and H2 hold the carrier.

## Outline F2

The [earlier F2 study](verification/outline-study/outline-study.md) describes the 52.60 mm carrier with square tips and a recessed USB connector. Rev A replaces that outline and the internal DF40 stack. The former 0.50 mm column clearance and USB overmold fit belong to F2 only.
