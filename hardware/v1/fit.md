# Carrier Rev A · enclosure fit

[Hardware overview](README.md) · [Assembly STEP](assembly.step) · [FreeCAD check](verification/carrier_fit.py) · [Verification reports](verification/README.md)

The carrier clears the enclosure in the nominal model, with the underside resting on the bosses. **Two interferences need attention** before machining. The XIAO intersects the case model slightly at the USB end, and the M8 nut envelope intersects the case at the other end. A real XIAO fitted the tested case. The nut still needs a trial assembly.

![Open enclosure with carrier, M8 and two cable entries](renders/photo-enclosure-open.jpg)

## Datum and outline

Dimensions are in millimetres. In top view, x increases towards USB and y towards the antenna recess. The origin is the upper left of the **original 54.50 × 29.50 study frame**. The new straight left PCB edge lies at **x = 7.00**. Subtract 7.00 from study x coordinates to measure from this board edge. Height z starts at the boss seat, with the carrier top at z = 1.60.

- The four-layer PCB spans **47.50 × 29.50**. The left tab has been removed for the M8. The lower edge steps inward by 0.60 between x = 8.00 and 46.40. The free USB corners have R1.50 fillets.
- H1 and H2 are at (9.75, 4.75) and (9.75, 24.75). Check the M2.5 hardware, contact with the right bosses and retention under vibration.
- Use [the generated outline](tools/carrier_rev_a.py) and [board](carrier/carrier.kicad_pcb) for exact geometry. The case comes from the GSV-32L4 mechanical reference. The [layout study](verification/layout-study-esp32s3/layout-study.md) records the trial with the physical Hammond 1551WHFL.

## Cable entries

| Entry | Wall in study frame | Centre in study frame | Proposed cut |
| --- | --- | --- | --- |
| M8 to P4 | Left end | y = 14.75, z = 2.90 | Ø8.10 pilot, D-flat per Binder drawing |
| Battery to P2 | Long wall at y = 0 | x = 21.40, z = 6.20 | Ø4.90 |
| Speed to P1 | Same wall | x = 33.10, z = 6.20 | Ø4.90 |

The P2 and P1 centres are 11.70 apart. Measured from the new board edge their x positions are 14.40 and 26.10. A Ø3.00 cable leaves 0.95 radial gap in each bore. Confirm the wall orientation on the machining drawing, actual cable diameters, grommets, strain relief and sealing before drilling. The visual preview fills old long-wall holes from the reference model. The numerical fit check uses the reference with the new cuts and the original long-wall holes.

**M8 mounting.** The [Binder 76 6018 0111 00006-0200 drawing](https://www.binder-connector.com/be-nl/producten/datasheet-total-76-6018-0111-00006-0200-m8-flensdoos-aantal-polen-6-onafgeschermd-litzedraad-ip67-ip69k-ul-m8x05.pdf) specifies a 2.50–3.50 wall. The case wall measures 2.22. The conservative nut envelope overlaps the case by 0.536 mm³. Moving the nut inward by 0.50 leaves 0.427 to the case and 3.99 to the PCB. Confirm washer geometry, thread engagement, anti-rotation flat, torque and sealing with Binder. The preview uses a round hole only.

**Harness.** P4 sits across the M8 axis. The Binder AWG26 wire insulation is Ø1.30, above the 1.04 maximum for [Molex 50079-8100](https://www.molex.com/en-us/products/part-detail/0500798100). Use compatible pre-crimped leads in a 51021-0600 housing and trial staggered insulated splices. Check wire bends and connector removal in a physical assembly. See [contact numbers and colours](verification/p4-sensoranschluss.md).

## USB-C access

The XIAO centre is at (44.212, 14.75). The [physical test in section 12](verification/layout-study-esp32s3/layout-study.md#12-xiao-at-the-wall-confirmed-by-the-physical-test) found that the module fitted between the columns and the plug latched in a nominal **9 × 3.4** opening. The CAD model still reports **0.016 mm³** of overlap. Repeat the test on the soldered carrier and measure the actual opening and plug play.

The shell opening in the fit script is centred at y = 14.75, z = 4.45. The [source bottom model](3d/enclosure/case_bottom.step) already has the larger 13 × 7 cut from [make_parts.py](3d/make_parts.py). Removing a smaller box from this opening cannot verify the edges of the intended shell cut. Use the physical measurements for the wall drawing.

## Nominal clearances

| Pair | Gap in mm |
| --- | ---: |
| Bare carrier to lid | 8.20 |
| XIAO to lid | 3.74 |
| M8 barrel to PCB | 2.01 |
| P4 to P2 | 3.05 |
| P4 wires to lid | 2.57 |
| P1 harness to lid | 2.16 |
| P2 harness to lid | 1.97 |
| D4 envelope to bottom, tightest underside check | 0.22 |

FreeCAD checks selected solid pairs and simplified envelopes. The results omit tolerances, solder height variation, actual harness stiffness, radio, antennas and final fasteners. Verify D4 clearance on the populated assembly. These numbers do not establish ingress protection or vibration endurance.

## Outline F2

The [earlier F2 study](verification/outline-study/outline-study.md) describes the 52.60 mm carrier with square tips and a recessed USB connector. Rev A replaces that outline and the internal DF40 stack. The former 0.50 mm column clearance and USB overmold fit belong to F2 only.
