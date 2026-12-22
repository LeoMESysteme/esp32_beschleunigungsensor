# Rev A wiring check

[Hardware overview](../README.md) · [Carrier schematic](../carrier/carrier.pdf) · [Bill of materials](../carrier/bom.csv) · [M8 harness](p4-sensoranschluss.md) · [Verification](README.md)

This page answers two questions. Does every pad on the board carry the net that the schematic gives it? And which net is on a given pin? Use it to trace a signal, to probe a board or to write a pin table.

**Result: no mismatch.** Every numbered pad of both boards has the net of its schematic pin. The [board build](../tools/build.ps1) runs the check and writes this page. A mismatch stops the build.

| Board | Parts in the schematic | Numbered pads compared | Nets | Pads left open on purpose | Mismatches |
| --- | ---: | ---: | ---: | ---: | ---: |
| Carrier Rev A | 91 | 290 | 58 | 30 | 0 |
| Vibration board (archived) | 11 | 42 | 9 | 9 | 0 |

The carrier is the current design. The vibration board belongs to the earlier two-board design and has no connector on Rev A. It is checked on its own and kept for reference.

## How the check works

1. KiCad exports the netlist of the schematic: part, pin number, pin name, net.
2. [dump_pads.py](wiring/dump_pads.py) reads every pad from the board file: part, pad number, net, side, position.
3. [wiring_check.py](wiring/wiring_check.py) compares both lists by part and pad number, in both directions. A pin without a pad, a pad without a pin and a different net all count as a mismatch.
4. The script also compares the six contacts of P4 with the harness table below.

Pads without a number have no pin in the schematic and are not compared. They are mounting holes and the split solder-paste areas under U2 and U3 (number of pads in brackets). Carrier Rev A: H1 (1), H2 (1), U2 (4), U3 (4); Vibration board (archived): H1 (1), H2 (1).

## What the check cannot detect

| Not covered | Where to look |
| --- | --- |
| A wrong pin assignment that the schematic and the board share, for example a pin read wrongly from a datasheet | [Circuit review](README.md#circuit-review-of-2026-12-22) and the datasheets |
| Missing or broken copper: the check reads the net assigned to a pad, not the tracks | KiCad design rule check (DRC) in the [board build](README.md#carrier-rev-a) |
| Wrong part values and a wrong population. R36 and R40 must never be fitted together, but both are correct in the netlist | [Bill of materials](../carrier/bom.csv), columns `Assembly` and `DMS assembly` |
| The real cable: contact order, wire colours, a battery plug in P1 instead of P2 | Continuity test and the [warning on P1 and P2](../README.md#connectors) |
| Footprint geometry and electrical behaviour | [Verification overview](README.md) and tests on the first board |

## Find a pin or a net

- **You know the net:** search for it in the [net index](#net-index-of-the-carrier). It lists all pads as `part.pad`, for example `U1.10`.
- **You know the part:** search for the reference and the pad, for example `U12.27`, or open the [connectors](#connectors), the [ICs and modules](#ics-and-modules) or the [two-pad parts](#two-pad-parts).
- **You have a board in front of you:** the test points are listed [here](#test-points).

"Fitted in" and the note at each part name the build. The SPI build takes the external IIS3DWB, the DMS build a strain-gauge bridge. Both use the same board and the same nets. Parts marked "not fitted" are options (R1, and the open-collector pull-ups of the speed inputs). "open" means that the pin has no net on purpose.

## Binder M8 to P4 (contact number to contact number)

Match the M8 contact and the P4 hole by number. The wire colours are those of the Binder socket. Check the actual cable for continuity before power-up.

| Contact | Binder wire | Carrier net | SPI build (IIS3DWB) | DMS build (strain-gauge bridge) |
| --- | --- | --- | --- | --- |
| 1 | brown | `SENSOR_1` | MOSI | +Ud |
| 2 | white | `SENSOR_2` | CS | -Ud |
| 3 | blue | `SENSOR_3` | SCK | open |
| 4 | black | `GND` | GND | -Us |
| 5 | grey | `SENSOR_5` | MISO | open |
| 6 | pink | `SENSOR_6` | 3.3 V | +Us |

## Net index of the carrier

| Net | Pads (part.pad) |
| --- | --- |
| `ADC_A0` | U2.7, U12.8 |
| `ADC_A1` | U2.8, U12.7 |
| `ADC_DOUT` | U1.16, U12.28 |
| `ADC_PD` | R13.1, U2.9, U12.26 |
| `ADC_SCLK` | U1.15, U12.27 |
| `AINN` | C22.2, R42.2, U12.12 |
| `AINP` | C22.1, R41.2, U12.11 |
| `AVDD` | C24.1, R46.2, U12.22 |
| `BAT_IN` | D1.2, P2.2 |
| `BAT_PROT` | C1.1, C2.1, F1.2, R2.1, R3.1, TP4.1, U3.5, U3.6 |
| `BAT_RECT` | D1.1, F1.1 |
| `CAP_N` | C21.2, U12.10 |
| `CAP_P` | C21.1, U12.9 |
| `ENC_3V3` | C14.1, P1.1, U4.5, U4.6 |
| `EN_E` | R10.1, U2.3, U4.3 |
| `EN_HEAD` | R8.1, U2.5, U8.3 |
| `EN_SD` | R9.1, U2.4, U9.3 |
| `EXC_3V3` | C26.1, R40.1, U13.5, U13.6 |
| `EXC_EN` | R12.1, U2.10, U13.3 |
| `GND` | C1.2, C2.2, C3.2, C4.2, C5.2, C6.2, C7.2, C8.2, C9.2, C10.2, C11.2, C12.2, C13.2, C14.2, C15.2, C16.2, C24.2, C25.2, C26.2, D2.3, D2.8, D4.2, D5.2, D6.2, D7.2, P1.2, P2.4, P4.4, P5.3, R4.2, R8.2, R9.2, R10.2, R12.2, R13.2, R18.2, R19.2, R45.1, TP1.1, TP5.1, U1.13, U2.6, U2.16, U2.17, U3.3, U3.7, U3.9, U3.11, U4.2, U5.3, U6.3, U7.4, U8.2, U9.2, U12.2, U12.3, U12.5, U12.6, U12.21, U12.25, U13.2 |
| `HEAD_3V3` | C8.1, R31.1, R36.1, U8.5, U8.6 |
| `HEAD_CS` | R15.1, U1.4 |
| `IN_A` | C10.1, D6.1, R16.2, R18.1, U5.2 |
| `IN_B` | C11.1, D7.1, R17.2, R19.1, U6.2 |
| `IOX_RST` | R5.2, U2.1 |
| `MISO` | R14.1, R25.2, U1.10 |
| `MOSI` | R24.1, R30.1, U1.11 |
| `OC_5V` | R20.1, R21.1, R22.2 |
| `PULSE_A` | D4.1, D8.1, P1.3, R16.1 |
| `PULSE_B` | D5.1, D9.1, P1.4, R17.1 |
| `PU_A` | D8.2, R20.2 |
| `PU_B` | D9.2, R21.2 |
| `REFN` | C23.2, R45.2, U12.19 |
| `REFP` | C23.1, R44.2, U12.20 |
| `RPM_A` | U1.1, U5.4 |
| `RPM_B` | U1.2, U6.4 |
| `RX` | P5.2, U1.8 |
| `SCK` | R23.1, R29.1, U1.9 |
| `SCL` | R7.2, U1.6, U2.12 |
| `SDA` | R6.2, U1.5, U2.13 |
| `SD_3V3` | C15.1, C16.1, R26.1, R27.1, R28.1, U7.8, U9.5, U9.6 |
| `SD_CS` | R26.2, U1.17, U7.2 |
| `SD_DI` | R24.2, R27.2, U7.5 |
| `SD_DO` | R25.1, R28.2, U7.6 |
| `SD_SCK` | R23.2, U7.3 |
| `SENSOR_1` | D2.1, P4.1, R30.2, R41.1 |
| `SENSOR_2` | D2.2, P4.2, R15.2, R31.2, R42.1 |
| `SENSOR_3` | D2.4, P4.3, R29.2 |
| `SENSOR_5` | D2.5, P4.5, R14.2 |
| `SENSOR_6` | P4.6, R36.2, R40.2, R44.1 |
| `SW1` | L1.2, U3.4 |
| `SW2` | L1.1, U3.2 |
| `TX` | P5.1, U1.7 |
| `V3` | C7.1, C9.1, C12.1, C13.1, C25.1, R1.2, R5.1, R6.1, R7.1, R46.1, TP2.1, U1.12, U2.14, U2.15, U4.1, U5.5, U6.5, U8.1, U9.1, U12.1, U12.23, U12.24, U13.1 |
| `VBAT_ADC` | C6.1, R3.2, R4.1, U1.3 |
| `VBUCK` | C3.1, C4.1, R1.1, U3.1, U3.10 |
| `VBUS` | R22.1, TP3.1, U1.14 |
| `VINA` | C5.1, R2.2, U3.8 |

## Pad coordinates relative to the KiCad auxiliary origin (100, 80 mm)

The tables show one net per pad, because schematic and board agree. x and y are pad centres in millimetres, seen from the top for both sides: x grows towards USB, y away from the cable wall. The origin is that of the [enclosure fit](../fit.md#datum-and-outline), so the left edge of the carrier is at x = 7. The vibration board has its own frame.

### Carrier pin map

The GPIO names of U1 come from the [XIAO pinout](../../../docs/hardware/xiao-esp32s3-pinout.md). TP3 to TP5 in the U1 table are pads on the underside of the XIAO, not the test points of the carrier.

#### Connectors

##### P1: 53398-0571 SPEED

Footprint PicoBlade5, front side, both builds.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| P1.1 | VENC | `ENC_3V3` | 29.300, 9.100 |
| P1.2 | GND | `GND` | 29.300, 7.850 |
| P1.3 | A | `PULSE_A` | 29.300, 6.600 |
| P1.4 | B | `PULSE_B` | 29.300, 5.350 |
| P1.5 | AUX | open | 29.300, 4.100 |
| P1.6 | TAB_L | open | 32.050, 11.650 |
| P1.7 | TAB_R | open | 32.050, 1.550 |

##### P2: 53398-0571 BAT

Footprint PicoBlade5, front side, both builds.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| P2.1 | NC1 | open | 18.050, 4.400 |
| P2.2 | BAT | `BAT_IN` | 19.300, 4.400 |
| P2.3 | NC3 | open | 20.550, 4.400 |
| P2.4 | GND | `GND` | 21.800, 4.400 |
| P2.5 | NC5 | open | 23.050, 4.400 |
| P2.6 | TAB_L | open | 15.500, 7.150 |
| P2.7 | TAB_R | open | 25.600, 7.150 |

##### P4: M8 LEADS 6x AWG26 SOLDER

Footprint Leads6, front side, both builds.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| P4.1 | MOSI_OR_SIGP | `SENSOR_1` | 14.900, 19.600 |
| P4.2 | CS_OR_SIGN | `SENSOR_2` | 14.900, 17.600 |
| P4.3 | SCK | `SENSOR_3` | 14.900, 15.600 |
| P4.4 | GND | `GND` | 14.900, 13.600 |
| P4.5 | MISO | `SENSOR_5` | 14.900, 11.600 |
| P4.6 | SUPPLY | `SENSOR_6` | 14.900, 9.600 |

##### P5: UART 3V3

Footprint UART_3, front side, both builds.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| P5.1 | TX | `TX` | 21.730, 11.000 |
| P5.2 | RX | `RX` | 23.000, 11.000 |
| P5.3 | GND | `GND` | 24.270, 11.000 |

#### ICs and modules

##### D2: TPD4E05U06DQAR

Footprint USON10_DQA, front side, SPI build.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| D2.1 | IO1 | `SENSOR_1` | 8.865, 15.000 |
| D2.2 | IO2 | `SENSOR_2` | 8.865, 15.500 |
| D2.3 | GND1 | `GND` | 8.865, 16.000 |
| D2.4 | IO3 | `SENSOR_3` | 8.865, 16.500 |
| D2.5 | IO4 | `SENSOR_5` | 8.865, 17.000 |
| D2.6 | NC6 | open | 9.635, 17.000 |
| D2.7 | NC7 | open | 9.635, 16.500 |
| D2.8 | GND2 | `GND` | 9.635, 16.000 |
| D2.9 | NC9 | open | 9.635, 15.500 |
| D2.10 | NC10 | open | 9.635, 15.000 |

##### U1: XIAO ESP32S3 Standard

Footprint XIAO_S3, front side, both builds.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| U1.1 | D0_IO1 = D0 / GPIO1 | `RPM_A` | 51.832, 7.395 |
| U1.2 | D1_IO2 = D1 / GPIO2 | `RPM_B` | 49.292, 6.880 |
| U1.3 | D2_IO3 = D2 / GPIO3 | `VBAT_ADC` | 46.752, 6.670 |
| U1.4 | D3_IO4 = D3 / GPIO4 | `HEAD_CS` | 44.212, 6.670 |
| U1.5 | D4_IO5 = D4 / GPIO5 | `SDA` | 41.672, 6.670 |
| U1.6 | D5_IO6 = D5 / GPIO6 | `SCL` | 39.132, 6.670 |
| U1.7 | D6_TX = D6 / GPIO43 (U0TXD) | `TX` | 36.592, 6.670 |
| U1.8 | D7_RX = D7 / GPIO44 (U0RXD) | `RX` | 36.592, 22.830 |
| U1.9 | D8_IO7 = D8 / GPIO7 | `SCK` | 39.132, 22.830 |
| U1.10 | D9_IO8 = D9 / GPIO8 | `MISO` | 41.672, 22.830 |
| U1.11 | D10_IO9 = D10 / GPIO9 | `MOSI` | 44.212, 22.830 |
| U1.12 | 3V3 = 3V3 | `V3` | 46.752, 22.830 |
| U1.13 | GND = GND | `GND` | 49.292, 22.620 |
| U1.14 | 5V = 5V | `VBUS` | 51.832, 22.105 |
| U1.15 | TP5_IO39 = TP5 / GPIO39 | `ADC_SCLK` | 47.707, 16.020 |
| U1.16 | TP4_IO40 = TP4 / GPIO40 | `ADC_DOUT` | 52.787, 16.020 |
| U1.17 | TP3_IO41 = TP3 / GPIO41 | `SD_CS` | 52.787, 13.480 |

##### U2: TCA6408ARGTR

Footprint QFN16_RGT, front side, both builds.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| U2.1 | RESET | `IOX_RST` | 28.037, 14.050 |
| U2.2 | P0 | open | 28.037, 14.550 |
| U2.3 | P1 | `EN_E` | 28.037, 15.050 |
| U2.4 | P2 | `EN_SD` | 28.037, 15.550 |
| U2.5 | P3 | `EN_HEAD` | 28.750, 16.263 |
| U2.6 | GND | `GND` | 29.250, 16.263 |
| U2.7 | P4 | `ADC_A0` | 29.750, 16.263 |
| U2.8 | P5 | `ADC_A1` | 30.250, 16.263 |
| U2.9 | P6 | `ADC_PD` | 30.963, 15.550 |
| U2.10 | P7 | `EXC_EN` | 30.963, 15.050 |
| U2.11 | INT | open | 30.963, 14.550 |
| U2.12 | SCL | `SCL` | 30.963, 14.050 |
| U2.13 | SDA | `SDA` | 30.250, 13.338 |
| U2.14 | VCCP | `V3` | 29.750, 13.338 |
| U2.15 | VCCI | `V3` | 29.250, 13.338 |
| U2.16 | ADDR | `GND` | 28.750, 13.338 |
| U2.17 | EP | `GND` | 29.500, 14.800 |

##### U3: TPS63031DSKR

Footprint WSON10_DSK, front side, both builds.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| U3.1 | VOUT | `VBUCK` | 43.213, 27.650 |
| U3.2 | L2 | `SW2` | 43.213, 27.150 |
| U3.3 | PGND | `GND` | 43.213, 26.650 |
| U3.4 | L1 | `SW1` | 43.213, 26.150 |
| U3.5 | VIN | `BAT_PROT` | 43.213, 25.650 |
| U3.6 | EN | `BAT_PROT` | 40.787, 25.650 |
| U3.7 | PS_SYNC | `GND` | 40.787, 26.150 |
| U3.8 | VINA | `VINA` | 40.787, 26.650 |
| U3.9 | GND | `GND` | 40.787, 27.150 |
| U3.10 | FB | `VBUCK` | 40.787, 27.650 |
| U3.11 | EP | `GND` | 42.000, 26.650 |

##### U4: TPS22919DCKR

Footprint SC70_6, back side, both builds.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| U4.1 | VIN | `V3` | 15.950, 3.850 |
| U4.2 | GND | `GND` | 15.950, 4.500 |
| U4.3 | ON | `EN_E` | 15.950, 5.150 |
| U4.4 | NC | open | 14.050, 5.150 |
| U4.5 | QOD | `ENC_3V3` | 14.050, 4.500 |
| U4.6 | VOUT | `ENC_3V3` | 14.050, 3.850 |

##### U5: 74LVC1G17GW

Footprint SC70_5, back side, both builds.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| U5.1 | NC | open | 11.350, 12.050 |
| U5.2 | A | `IN_A` | 11.350, 12.700 |
| U5.3 | GND | `GND` | 11.350, 13.350 |
| U5.4 | Y | `RPM_A` | 9.450, 13.350 |
| U5.5 | VCC | `V3` | 9.450, 12.050 |

##### U6: 74LVC1G17GW

Footprint SC70_5, back side, both builds.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| U6.1 | NC | open | 18.300, 12.050 |
| U6.2 | A | `IN_B` | 18.300, 12.700 |
| U6.3 | GND | `GND` | 18.300, 13.350 |
| U6.4 | Y | `RPM_B` | 16.400, 13.350 |
| U6.5 | VCC | `V3` | 16.400, 12.050 |

##### U7: CSNP4GCR01-DPW

Footprint SD_NAND, back side, both builds.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| U7.1 | DAT2 | open | 37.715, 23.490 |
| U7.2 | CS | `SD_CS` | 36.445, 23.490 |
| U7.3 | CLK | `SD_SCK` | 35.175, 23.490 |
| U7.4 | VSS | `GND` | 33.905, 23.490 |
| U7.5 | DI | `SD_DI` | 33.905, 16.510 |
| U7.6 | DO | `SD_DO` | 35.175, 16.510 |
| U7.7 | DAT1 | open | 36.445, 16.510 |
| U7.8 | VCC | `SD_3V3` | 37.715, 16.510 |
| U7.9 | MP | open | 33.285, 20.047 |

##### U8: TPS22919DCKR

Footprint SC70_6, front side, SPI build.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| U8.1 | VIN | `V3` | 17.950, 16.350 |
| U8.2 | GND | `GND` | 17.950, 17.000 |
| U8.3 | ON | `EN_HEAD` | 17.950, 17.650 |
| U8.4 | NC | open | 19.850, 17.650 |
| U8.5 | QOD | `HEAD_3V3` | 19.850, 17.000 |
| U8.6 | VOUT | `HEAD_3V3` | 19.850, 16.350 |

##### U9: TPS22919DCKR

Footprint SC70_6, back side, both builds.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| U9.1 | VIN | `V3` | 36.950, 10.350 |
| U9.2 | GND | `GND` | 36.950, 11.000 |
| U9.3 | ON | `EN_SD` | 36.950, 11.650 |
| U9.4 | NC | open | 35.050, 11.650 |
| U9.5 | QOD | `SD_3V3` | 35.050, 11.000 |
| U9.6 | VOUT | `SD_3V3` | 35.050, 10.350 |

##### U12: ADS1234IPW

Footprint TSSOP28, front side, DMS build.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| U12.1 | DVDD | `V3` | 27.138, 18.225 |
| U12.2 | DGND | `GND` | 27.138, 18.875 |
| U12.3 | CLKIN | `GND` | 27.138, 19.525 |
| U12.4 | XTAL2 | open | 27.138, 20.175 |
| U12.5 | DGND2 | `GND` | 27.138, 20.825 |
| U12.6 | DGND3 | `GND` | 27.138, 21.475 |
| U12.7 | A1 | `ADC_A1` | 27.138, 22.125 |
| U12.8 | A0 | `ADC_A0` | 27.138, 22.775 |
| U12.9 | CAP1 | `CAP_P` | 27.138, 23.425 |
| U12.10 | CAP2 | `CAP_N` | 27.138, 24.075 |
| U12.11 | AINP1 | `AINP` | 27.138, 24.725 |
| U12.12 | AINN1 | `AINN` | 27.138, 25.375 |
| U12.13 | AINP3 | open | 27.138, 26.025 |
| U12.14 | AINN3 | open | 27.138, 26.675 |
| U12.15 | AINN4 | open | 32.863, 26.675 |
| U12.16 | AINP4 | open | 32.863, 26.025 |
| U12.17 | AINN2 | open | 32.863, 25.375 |
| U12.18 | AINP2 | open | 32.863, 24.725 |
| U12.19 | REFN | `REFN` | 32.863, 24.075 |
| U12.20 | REFP | `REFP` | 32.863, 23.425 |
| U12.21 | AGND | `GND` | 32.863, 22.775 |
| U12.22 | AVDD | `AVDD` | 32.863, 22.125 |
| U12.23 | GAIN0 | `V3` | 32.863, 21.475 |
| U12.24 | GAIN1 | `V3` | 32.863, 20.825 |
| U12.25 | SPEED | `GND` | 32.863, 20.175 |
| U12.26 | PDWN | `ADC_PD` | 32.863, 19.525 |
| U12.27 | SCLK | `ADC_SCLK` | 32.863, 18.875 |
| U12.28 | DOUT | `ADC_DOUT` | 32.863, 18.225 |

##### U13: TPS22919DCKR

Footprint SC70_6, front side, DMS build.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| U13.1 | VIN | `V3` | 16.050, 25.500 |
| U13.2 | GND | `GND` | 16.050, 26.150 |
| U13.3 | ON | `EXC_EN` | 16.050, 26.800 |
| U13.4 | NC | open | 17.950, 26.800 |
| U13.5 | QOD | `EXC_3V3` | 17.950, 26.150 |
| U13.6 | VOUT | `EXC_3V3` | 17.950, 25.500 |

#### Two-pad parts

Diodes: pad 1 is the cathode (K), pad 2 the anode (A).

| Part | Value | Footprint | Pad 1 net | Pad 2 net | Side | Pad 1 x, y | Pad 2 x, y | Fitted in |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | 100u 6.3V X5R | C1206 | `BAT_PROT` | `GND` | front | 23.900, 1.500 | 26.700, 1.500 | both builds |
| C2 | 10u | C0603 | `BAT_PROT` | `GND` | front | 39.375, 25.350 | 37.825, 25.350 | both builds |
| C3 | 10u | C0603 | `VBUCK` | `GND` | front | 39.375, 28.000 | 37.825, 28.000 | both builds |
| C4 | 10u | C0603 | `VBUCK` | `GND` | front | 34.250, 26.925 | 34.250, 25.375 | both builds |
| C5 | 100n | C0402 | `VINA` | `GND` | front | 39.500, 26.670 | 38.500, 26.670 | both builds |
| C6 | 100n | C0402 | `VBAT_ADC` | `GND` | front | 39.400, 3.350 | 39.400, 2.350 | both builds |
| C7 | 100n | C0603 | `V3` | `GND` | front | 25.025, 14.300 | 26.575, 14.300 | both builds |
| C8 | 1u | C0603 | `HEAD_3V3` | `GND` | front | 18.125, 19.300 | 19.675, 19.300 | SPI build |
| C9 | 100n | C0603 | `V3` | `GND` | front | 19.725, 21.200 | 21.275, 21.200 | SPI build |
| C10 | 100p C0G | C0402 | `IN_A` | `GND` | back | 13.450, 15.200 | 12.450, 15.200 | both builds |
| C11 | 100p C0G | C0402 | `IN_B` | `GND` | back | 20.400, 15.200 | 19.400, 15.200 | both builds |
| C12 | 100n | C0402 | `V3` | `GND` | back | 12.950, 13.200 | 12.950, 12.200 | both builds |
| C13 | 100n | C0402 | `V3` | `GND` | back | 19.900, 13.200 | 19.900, 12.200 | both builds |
| C14 | 1u | C0603 | `ENC_3V3` | `GND` | back | 13.200, 8.225 | 13.200, 6.675 | both builds |
| C15 | 1u | C0603 | `SD_3V3` | `GND` | back | 34.075, 14.400 | 35.625, 14.400 | both builds |
| C16 | 100n | C0603 | `SD_3V3` | `GND` | back | 38.875, 14.400 | 37.325, 14.400 | both builds |
| C21 | 100n | C0402 | `CAP_P` | `CAP_N` | front | 23.550, 21.500 | 24.550, 21.500 | DMS build |
| C22 | 10n C0G | C0402 | `AINP` | `AINN` | front | 22.600, 20.400 | 23.600, 20.400 | DMS build |
| C23 | 10n C0G | C0402 | `REFP` | `REFN` | front | 23.650, 25.850 | 24.650, 25.850 | DMS build |
| C24 | 100n | C0402 | `AVDD` | `GND` | front | 31.700, 28.100 | 32.700, 28.100 | DMS build |
| C25 | 100n | C0402 | `V3` | `GND` | front | 25.800, 26.500 | 25.800, 25.500 | DMS build |
| C26 | 1u | C0402 | `EXC_3V3` | `GND` | front | 16.800, 24.050 | 17.800, 24.050 | DMS build |
| D1 | PMEG1020EH | SOD123F | `BAT_RECT` | `BAT_IN` | front | 19.150, 1.700 | 22.250, 1.700 | both builds |
| D4 | TSD36DYFR | SOD323 | `PULSE_A` | `GND` | back | 11.450, 8.600 | 9.350, 8.600 | both builds |
| D5 | TSD36DYFR | SOD323 | `PULSE_B` | `GND` | back | 18.400, 8.000 | 16.300, 8.000 | both builds |
| D6 | BZX384-C5V1 | SOD323 | `IN_A` | `GND` | back | 11.450, 17.000 | 9.350, 17.000 | both builds |
| D7 | BZX384-C5V1 | SOD323 | `IN_B` | `GND` | back | 18.400, 17.000 | 16.300, 17.000 | both builds |
| D8 | 1N4148WS OC only | SOD323 | `PULSE_A` | `PU_A` | back | 11.450, 19.100 | 9.350, 19.100 | not fitted |
| D9 | 1N4148WS OC only | SOD323 | `PULSE_B` | `PU_B` | back | 18.400, 19.100 | 16.300, 19.100 | not fitted |
| F1 | 1206L110TH or 0R | R1206 | `BAT_RECT` | `BAT_PROT` | front | 14.700, 1.700 | 17.500, 1.700 | both builds |
| L1 | 1.5uH XFL2520-152 | L2520 | `SW2` | `SW1` | front | 45.400, 27.380 | 45.400, 25.420 | both builds |
| R1 | 0R BAT MODE | R0805 | `VBUCK` | `V3` | back | 49.000, 21.525 | 49.000, 19.475 | not fitted |
| R2 | 100R | R0402 | `BAT_PROT` | `VINA` | front | 36.450, 26.130 | 36.450, 25.170 | both builds |
| R3 | 1M 0.1% | R0402 | `BAT_PROT` | `VBAT_ADC` | front | 40.600, 3.230 | 40.600, 2.270 | both builds |
| R4 | 1M 0.1% | R0402 | `VBAT_ADC` | `GND` | front | 39.220, 4.350 | 40.180, 4.350 | both builds |
| R5 | 10k | R0402 | `V3` | `IOX_RST` | front | 25.770, 15.650 | 26.730, 15.650 | both builds |
| R6 | 4k7 | R0402 | `V3` | `SDA` | front | 25.920, 12.600 | 26.880, 12.600 | both builds |
| R7 | 4k7 | R0402 | `V3` | `SCL` | front | 22.500, 18.280 | 22.500, 17.320 | both builds |
| R8 | 100k | R0402 | `EN_HEAD` | `GND` | front | 23.520, 17.350 | 24.480, 17.350 | both builds |
| R9 | 100k | R0402 | `EN_SD` | `GND` | front | 23.920, 18.400 | 24.880, 18.400 | both builds |
| R10 | 100k | R0402 | `EN_E` | `GND` | front | 18.920, 11.400 | 19.880, 11.400 | both builds |
| R12 | 100k | R0402 | `EXC_EN` | `GND` | front | 32.300, 16.730 | 32.300, 15.770 | DMS build |
| R13 | 100k | R0402 | `ADC_PD` | `GND` | front | 25.900, 18.930 | 25.900, 17.970 | DMS build |
| R14 | 0R HEAD SOURCE 33R | R0402 | `MISO` | `SENSOR_5` | front | 13.400, 24.280 | 13.400, 23.320 | SPI build |
| R15 | 82R | R0402 | `HEAD_CS` | `SENSOR_2` | front | 13.400, 7.180 | 13.400, 6.220 | SPI build |
| R16 | 22k 1% | R0603 | `PULSE_A` | `IN_A` | back | 11.225, 10.200 | 9.575, 10.200 | both builds |
| R17 | 22k 1% | R0603 | `PULSE_B` | `IN_B` | back | 18.175, 10.200 | 16.525, 10.200 | both builds |
| R18 | 33k 1% | R0603 | `IN_A` | `GND` | back | 11.225, 15.100 | 9.575, 15.100 | both builds |
| R19 | 33k 1% | R0603 | `IN_B` | `GND` | back | 18.175, 15.100 | 16.525, 15.100 | both builds |
| R20 | 2k2 OC only | R0402 | `OC_5V` | `PU_A` | back | 13.350, 19.580 | 13.350, 18.620 | not fitted |
| R21 | 2k2 OC only | R0402 | `OC_5V` | `PU_B` | back | 19.850, 19.630 | 19.850, 18.670 | not fitted |
| R22 | 0R USB 5V OC only | R0402 | `VBUS` | `OC_5V` | back | 21.000, 18.230 | 21.000, 17.270 | not fitted |
| R23 | 33R | R0402 | `SCK` | `SD_SCK` | back | 35.280, 25.250 | 34.320, 25.250 | both builds |
| R24 | 33R | R0402 | `MOSI` | `SD_DI` | back | 31.400, 17.880 | 31.400, 16.920 | both builds |
| R25 | 33R | R0402 | `SD_DO` | `MISO` | back | 31.400, 20.130 | 31.400, 19.170 | both builds |
| R26 | 10k | R0402 | `SD_3V3` | `SD_CS` | back | 37.480, 25.250 | 36.520, 25.250 | both builds |
| R27 | 47k | R0402 | `SD_3V3` | `SD_DI` | back | 31.400, 15.680 | 31.400, 14.720 | both builds |
| R28 | 47k | R0402 | `SD_3V3` | `SD_DO` | back | 31.400, 22.330 | 31.400, 21.370 | both builds |
| R29 | 82R | R0402 | `SCK` | `SENSOR_3` | front | 29.720, 28.050 | 30.680, 28.050 | SPI build |
| R30 | 82R | R0402 | `MOSI` | `SENSOR_1` | front | 36.250, 28.280 | 36.250, 27.320 | SPI build |
| R31 | 10k | R0402 | `HEAD_3V3` | `SENSOR_2` | front | 8.020, 20.100 | 8.980, 20.100 | SPI build |
| R36 | 0R SPI supply | R0402 | `HEAD_3V3` | `SENSOR_6` | front | 18.720, 14.750 | 19.680, 14.750 | SPI build |
| R40 | 0R BRIDGE | R0402 | `EXC_3V3` | `SENSOR_6` | front | 20.720, 25.600 | 21.680, 25.600 | DMS build |
| R41 | 100R | R0402 | `SENSOR_1` | `AINP` | front | 21.620, 22.600 | 22.580, 22.600 | DMS build |
| R42 | 100R | R0402 | `SENSOR_2` | `AINN` | front | 21.620, 23.800 | 22.580, 23.800 | DMS build |
| R44 | 100R | R0402 | `SENSOR_6` | `REFP` | front | 23.520, 23.000 | 24.480, 23.000 | DMS build |
| R45 | 100R | R0402 | `GND` | `REFN` | front | 23.520, 24.400 | 24.480, 24.400 | DMS build |
| R46 | 600R@100MHz FB | R0402 | `V3` | `AVDD` | front | 33.720, 28.300 | 34.680, 28.300 | DMS build |

#### Test points

| Part | Net | Side | x, y (mm) |
| --- | --- | --- | --- |
| TP1 | `GND` | front | 20.600, 12.900 |
| TP2 | `V3` | front | 21.800, 14.300 |
| TP3 | `VBUS` | front | 42.000, 4.200 |
| TP4 | `BAT_PROT` | front | 27.050, 3.800 |
| TP5 | `GND` | front | 8.000, 22.200 |

### Vibration pin map

This is the archived sensor board with the Hirose DF40 plug J1. Its nets are independent of the carrier.

| Net | Pads (part.pad) |
| --- | --- |
| `CS1` | J1.9, R1.1, U1.12 |
| `GND` | C1.2, C2.2, C3.2, J1.2, J1.12, TP1.1, U1.2, U1.3, U1.6, U1.7 |
| `INT1` | J1.11, U1.4 |
| `INT2` | J1.8, U1.9 |
| `MISO` | J1.5, U1.1 |
| `MOSI` | J1.3, U1.14 |
| `SCK` | J1.7, U1.13 |
| `V3` | J1.1, R2.2 |
| `VS` | C1.1, C2.1, C3.1, R1.2, R2.1, TP2.1, U1.5, U1.8 |

#### Vibration board, connectors

##### Vibration board, J1: SENSOR

Footprint DF40_Plug_12, back side, fitted.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| J1.1 | 3V3 | `V3` | 13.445, 15.800 |
| J1.2 | GND | `GND` | 16.155, 15.800 |
| J1.3 | SDI | `MOSI` | 13.445, 15.400 |
| J1.4 | SDA | open | 16.155, 15.400 |
| J1.5 | SDO | `MISO` | 13.445, 15.000 |
| J1.6 | SCL | open | 16.155, 15.000 |
| J1.7 | SCK | `SCK` | 13.445, 14.600 |
| J1.8 | INT2 | `INT2` | 16.155, 14.600 |
| J1.9 | CS | `CS1` | 13.445, 14.200 |
| J1.10 | CS2 | open | 16.155, 14.200 |
| J1.11 | INT1 | `INT1` | 13.445, 13.800 |
| J1.12 | GND | `GND` | 16.155, 13.800 |
| J1.13 | MP1 | open | 13.445, 16.275 |
| J1.14 | MP2 | open | 16.155, 16.275 |
| J1.15 | MP3 | open | 13.445, 13.325 |
| J1.16 | MP4 | open | 16.155, 13.325 |

#### Vibration board, ICs and modules

##### Vibration board, U1: IIS3DWBTR

Footprint LGA14, front side, fitted.

| Part.pad | Pin | Net | x, y (mm) |
| --- | --- | --- | --- |
| U1.1 | SDO | `MISO` | 9.237, 9.750 |
| U1.2 | RES | `GND` | 9.237, 10.250 |
| U1.3 | RES | `GND` | 9.237, 10.750 |
| U1.4 | INT1 | `INT1` | 9.237, 11.250 |
| U1.5 | VDDIO | `VS` | 9.900, 11.412 |
| U1.6 | GND | `GND` | 10.400, 11.412 |
| U1.7 | GND | `GND` | 10.900, 11.412 |
| U1.8 | VDD | `VS` | 11.562, 11.250 |
| U1.9 | INT2 | `INT2` | 11.562, 10.750 |
| U1.10 | RES | open | 11.562, 10.250 |
| U1.11 | RES | open | 11.562, 9.750 |
| U1.12 | CS | `CS1` | 10.900, 9.588 |
| U1.13 | SPC | `SCK` | 10.400, 9.588 |
| U1.14 | SDI | `MOSI` | 9.900, 9.588 |

#### Vibration board, two-pad parts

| Part | Value | Footprint | Pad 1 net | Pad 2 net | Side | Pad 1 x, y | Pad 2 x, y | Fitted in |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | 100n | C0603 | `VS` | `GND` | front | 9.475, 12.950 | 11.025, 12.950 | fitted |
| C2 | 100n | C0603 | `VS` | `GND` | front | 13.150, 11.025 | 13.150, 9.475 | fitted |
| C3 | 1u | C0603 | `VS` | `GND` | front | 9.425, 15.000 | 10.975, 15.000 | fitted |
| R1 | 10k | R0603 | `CS1` | `VS` | front | 12.675, 7.550 | 14.325, 7.550 | fitted |
| R2 | 4R7 | R0603 | `VS` | `V3` | front | 13.675, 19.250 | 15.325, 19.250 | fitted |

#### Vibration board, test points

| Part | Net | Side | x, y (mm) |
| --- | --- | --- | --- |
| TP1 | `GND` | front | 11.000, 18.000 |
| TP2 | `VS` | front | 9.000, 18.000 |
