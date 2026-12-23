# Sensor port P4 and the external sensor head

[Hardware overview](../README.md) · [Enclosure fit](../fit.md) · [Verification](README.md) · [Wiring check](wiring.md) · [BOM](../carrier/bom.csv)

<a id="gemeinsamer-sensoranschluss-p4"></a>

P4 connects the one external sensor of carrier Rev A. This page tells you which wire goes where, which parts belong to which build, how to solder the socket and what the planned sensor head looks like. State of 2026-12-22: the port is designed and checked in the board files. The assembly has not been tried, and the sensor head is an engineering draft.

The other cables are not sensors for P4: P1 takes the speed encoder, P2 the battery.

## Contacts

P4 consists of six plated solder holes. An M8 socket from Binder sits in the case wall, and its six leads are soldered into the holes. Contact and hole have the same number. Number and wire colour are printed beside each hole.

| M8 / P4 | Wire | IIS3DWB (SPI build) | Strain-gauge bridge (DMS build) |
| --- | --- | --- | --- |
| 1 | Brown | MOSI | +Ud |
| 2 | White | CS | −Ud |
| 3 | Blue | SCK | Open |
| 4 | Black | GND | −Us |
| 5 | Grey | MISO | Open |
| 6 | Pink | 3.3 V | +Us |

±Us is the supply of the bridge, ±Ud its output voltage. Check the finished cable for continuity contact by contact before power-up.

> [!WARNING] Never plug the battery into P1
> P1 (speed) and P2 (battery) have the same five-pole plug. In P1 the battery is reversed, and the fuse F1 and the reverse-polarity diode D1 are bypassed. Label both cables at both ends, "P2 BATTERY" and "P1 SPEED". Connect the battery last, and use only a battery with its own fuse or protection circuit. [Details](../README.md#connectors)

## Parts of the two builds

The fitted parts decide the mode. The [BOM](../carrier/bom.csv) has the column `Assembly` for SPI and `DMS assembly` for the bridge.

| | SPI build | DMS build |
| --- | --- | --- |
| Leave out | U12, U13, R12, R13, R40–R42, R44–R46, C21–C26 | U8, D2, C8, C9, R14, R15, R29–R31, R36 |
| Fit | U8, D2, C8, C9, R14, R15, R29–R31, R36 | U12, U13, R12, R13, R40–R42, R44–R46, C21–C26 |
| Supply at contact 6 | R36 from U8 | R40 from U13 |

**Never fit R36 and R40 together.** They connect two different supplies to contact 6.

**SPI build.** R15, R29 and R30 are 82 Ω. R14 is a 0 Ω link. The 33 Ω resistor for MISO belongs at the output of the sensor, so it sits in the sensor head. Start at 1 MHz and test 5 MHz on the real cable while the SD NAND is active. [Computed margins](README.md#spi-and-power-estimates)

**DMS build.** The converter U12 works on channel 1 with gain 128 and 10 samples per second. R44 senses the bridge supply at contact 6 (`SENSOR_6`). R45 connects the negative reference to the shared ground plane. There is no separate sense wire to the bridge, so the voltage drop on cable and board becomes part of the reading. Check these on a prototype with the intended bridge: voltage drop, zero offset, usable range, ESD protection and noise.

<a id="mechanik-mit-quer-gedrehtem-p4"></a>

## Mounting: the row of holes across the socket

The row of holes (Ø 0.80 mm, pitch 2.00 mm) lies across the axis of the M8 socket, and the leads fan out between them.

1. Cut the leads to 24 mm of insulation.
2. Screw the socket into the wall.
3. Stand the board upright at the rim of the open case and solder the leads from below.
4. Check all six contacts for continuity and shorts.
5. Fix the leads with a drop of adhesive as strain relief.
6. Insert the board, USB end first.

The [full instructions and dimensions](../fit.md#cable-entries) are computed and have not been tried. Still open: the Binder socket needs a wall of 2.5 to 3.5 mm and the case wall measures only 2.2 mm, and nobody has tried the assembly with real leads.

The two middle holes of the machining sketch are used for the other cables. Coordinates refer to the frame of the [layout study](layout-study-esp32s3/layout-study.md). The left board edge lies at x = 7.00 mm, and z starts at the seat of the board. In the model the holes are in the long wall at y = 0. Confirm the side on the drawing before machining.

| Cable entry | Position x | Height z | Hole | From the left board edge |
| --- | ---: | ---: | ---: | ---: |
| P2 battery | 21.40 mm | 6.20 mm | Ø 4.90 mm | 14.40 mm |
| P1 speed | 33.10 mm | 6.20 mm | Ø 4.90 mm | 26.10 mm |

The centres are 11.70 mm apart. The model assumes cable jackets of Ø 3 mm. Choose grommets for the real cable and add strain relief. The case model is a preview. The machining drawing and the real cables decide.

The two free board corners at the USB end have a radius of 1.5 mm. The cutouts for the case columns are part of the mounting geometry, see [enclosure fit](../fit.md).

<a id="externer-sensorkopf-vorschlag-vom-2026-12-22-noch-nicht-entschieden"></a>

## External sensor head: proposal of 2026-12-22, not decided

Worked out as a KiCad draft with metal head, drawing and checks: [Sensor head Rev A](../sensor-head/README.md). Where this page and the draft differ, the draft is newer.

The vibration sensor sits outside the case on the machine. The wish: the sensor board is potted in a metal hexagon with a magnet at the bottom, and the cable leaves in a narrow shape to the side. The model is the magnetic base [PCB Piezotronics 080A27](https://www.pcb.com/products?m=080A27) (number read off the part): hexagon 19 mm, 6.86 mm high, thread 10-32, 54 N holding force according to the maker. The length of its stud still has to be measured.

![Section through two proposed sensor heads on the magnetic base, true to scale: A with the planned cable of 5.6 mm is 13 mm high, B with a thin cable of 3 mm is 10.5 mm high. The sensor board is glued flat to the floor of the head and potted](sensorkopf.svg)

| Topic | Proposal | Reason or open point |
| --- | --- | --- |
| Magnetic base | Leave it as it is, do not mill it out | Board and sensor need at least about 2.4 mm with potting, and the planned M8 cable is almost as thick as the whole base. The magnet lies just below at an unknown depth. It can break during milling or weaken from heat |
| Head | Own part screwed onto the base: aluminium or stainless steel, 22 mm across flats, pocket Ø 16 mm, thread 10-32 below | 13 mm high with the cable of Ø 5.6 mm, 10.5 mm with a cable of Ø 3 mm. No suitable six-wire shielded cable of Ø 3 mm has been found |
| Cable exit | To the side in a slot that is open at the top | The board is soldered outside and inserted from above together with the cable. The jacket reaches about 2 mm into the potting, with a cable tie or crimp sleeve as strain relief. Fix the cable to the machine after 5 to 10 cm |
| Bonding | Board without parts on its underside, glued flat to the floor with thin, hard epoxy | A soft filler below the board would damp the vibration |
| Frequency limit of the magnet | Compare magnet, screw and glue on a shaker | General tables give about 2 kHz for a magnet. The bearing diagnosis uses 2 to 4 kHz |
| Place | Only on the stationary bearing housing, never on the rotating shaft | The magnet needs a flat, bare steel surface |

The drawing comes from [sensorkopf.py](sensorkopf.py). The depth of the magnet in it is estimated.
