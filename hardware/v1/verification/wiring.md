# Rev A wiring check

[Carrier schematic](../carrier/carrier.pdf) · [Assembly options](../carrier/bom.csv) · [M8 harness](p4-sensoranschluss.md)

**Zero net mismatches.** [The build](../tools/build.ps1) exports KiCad XML netlists, [reads PCB pads](wiring/dump_pads.py) and [compares both directions](wiring/wiring_check.py) by reference and pad number. This checks assigned nets. Copper connectivity requires DRC. Datasheet pin assignments, cable continuity and electrical behavior need separate verification.

| Board | Schematic parts | Numbered pads |
| --- | ---: | ---: |
| carrier | 91 | 292 |
| vibration | 11 | 42 |

The archived DF40 vibration card is checked independently. The Rev A carrier uses an external sensor head. Select either the SPI or DMS population before assembly. Match M8 and P4 by contact number and check the actual cable before power-up. Keep P1 and P2 clearly labeled because their housings are interchangeable.

## Binder M8 to P4 (contact number to contact number)

| Contact | Binder wire | Carrier net | IIS3DWB | DMS |
| --- | --- | --- | --- | --- |
| 1 | brown | SENSOR_1 | MOSI | +Ud |
| 2 | white | SENSOR_2 | CS | -Ud |
| 3 | blue | SENSOR_3 | SCK | open |
| 4 | black | GND | GND | -Us |
| 5 | grey | SENSOR_5 | MISO | open |
| 6 | pink | SENSOR_6 | 3.3 V | +Us |

## Pad coordinates relative to the KiCad auxiliary origin (100, 80 mm)

### carrier pin map

| Ref | Value | Footprint | Pad | Symbol pin | Schematic net | PCB pad net | Side, x, y (mm) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | 100u 6.3V X5R | C1206 | 1 | 1 | `BAT_PROT` | `BAT_PROT` | F, 23.900, 1.500 |
| C1 | 100u 6.3V X5R | C1206 | 2 | 2 | `GND` | `GND` | F, 26.700, 1.500 |
| C10 | 100p C0G | C0402 | 1 | 1 | `IN_A` | `IN_A` | B, 13.450, 15.200 |
| C10 | 100p C0G | C0402 | 2 | 2 | `GND` | `GND` | B, 12.450, 15.200 |
| C11 | 100p C0G | C0402 | 1 | 1 | `IN_B` | `IN_B` | B, 20.400, 15.200 |
| C11 | 100p C0G | C0402 | 2 | 2 | `GND` | `GND` | B, 19.400, 15.200 |
| C12 | 100n | C0402 | 1 | 1 | `V3` | `V3` | B, 12.950, 13.200 |
| C12 | 100n | C0402 | 2 | 2 | `GND` | `GND` | B, 12.950, 12.200 |
| C13 | 100n | C0402 | 1 | 1 | `V3` | `V3` | B, 19.900, 13.200 |
| C13 | 100n | C0402 | 2 | 2 | `GND` | `GND` | B, 19.900, 12.200 |
| C14 | 1u | C0603 | 1 | 1 | `ENC_3V3` | `ENC_3V3` | B, 14.000, 8.225 |
| C14 | 1u | C0603 | 2 | 2 | `GND` | `GND` | B, 14.000, 6.675 |
| C15 | 1u | C0603 | 1 | 1 | `SD_3V3` | `SD_3V3` | B, 34.075, 14.400 |
| C15 | 1u | C0603 | 2 | 2 | `GND` | `GND` | B, 35.625, 14.400 |
| C16 | 100n | C0603 | 1 | 1 | `SD_3V3` | `SD_3V3` | B, 38.875, 14.400 |
| C16 | 100n | C0603 | 2 | 2 | `GND` | `GND` | B, 37.325, 14.400 |
| C2 | 10u | C0603 | 1 | 1 | `BAT_PROT` | `BAT_PROT` | F, 39.375, 25.350 |
| C2 | 10u | C0603 | 2 | 2 | `GND` | `GND` | F, 37.825, 25.350 |
| C21 | 100n | C0402 | 1 | 1 | `CAP_P` | `CAP_P` | F, 23.550, 21.500 |
| C21 | 100n | C0402 | 2 | 2 | `CAP_N` | `CAP_N` | F, 24.550, 21.500 |
| C22 | 10n C0G | C0402 | 1 | 1 | `AINP` | `AINP` | F, 22.600, 20.400 |
| C22 | 10n C0G | C0402 | 2 | 2 | `AINN` | `AINN` | F, 23.600, 20.400 |
| C23 | 10n C0G | C0402 | 1 | 1 | `REFP` | `REFP` | F, 23.650, 25.850 |
| C23 | 10n C0G | C0402 | 2 | 2 | `REFN` | `REFN` | F, 24.650, 25.850 |
| C24 | 100n | C0402 | 1 | 1 | `AVDD` | `AVDD` | F, 31.700, 28.100 |
| C24 | 100n | C0402 | 2 | 2 | `GND` | `GND` | F, 32.700, 28.100 |
| C25 | 100n | C0402 | 1 | 1 | `V3` | `V3` | F, 25.800, 26.500 |
| C25 | 100n | C0402 | 2 | 2 | `GND` | `GND` | F, 25.800, 25.500 |
| C26 | 1u | C0402 | 1 | 1 | `EXC_3V3` | `EXC_3V3` | F, 16.800, 23.650 |
| C26 | 1u | C0402 | 2 | 2 | `GND` | `GND` | F, 17.800, 23.650 |
| C3 | 10u | C0603 | 1 | 1 | `VBUCK` | `VBUCK` | F, 39.375, 28.000 |
| C3 | 10u | C0603 | 2 | 2 | `GND` | `GND` | F, 37.825, 28.000 |
| C4 | 10u | C0603 | 1 | 1 | `VBUCK` | `VBUCK` | F, 34.250, 26.925 |
| C4 | 10u | C0603 | 2 | 2 | `GND` | `GND` | F, 34.250, 25.375 |
| C5 | 100n | C0402 | 1 | 1 | `VINA` | `VINA` | F, 39.500, 26.670 |
| C5 | 100n | C0402 | 2 | 2 | `GND` | `GND` | F, 38.500, 26.670 |
| C6 | 100n | C0402 | 1 | 1 | `VBAT_ADC` | `VBAT_ADC` | F, 39.400, 3.350 |
| C6 | 100n | C0402 | 2 | 2 | `GND` | `GND` | F, 39.400, 2.350 |
| C7 | 100n | C0603 | 1 | 1 | `V3` | `V3` | F, 25.025, 14.300 |
| C7 | 100n | C0603 | 2 | 2 | `GND` | `GND` | F, 26.575, 14.300 |
| C8 | 1u | C0603 | 1 | 1 | `HEAD_3V3` | `HEAD_3V3` | F, 18.125, 19.300 |
| C8 | 1u | C0603 | 2 | 2 | `GND` | `GND` | F, 19.675, 19.300 |
| C9 | 100n | C0603 | 1 | 1 | `V3` | `V3` | F, 19.725, 21.200 |
| C9 | 100n | C0603 | 2 | 2 | `GND` | `GND` | F, 21.275, 21.200 |
| D1 | PMEG1020EH | SOD123F | 1 | K | `BAT_RECT` | `BAT_RECT` | F, 19.150, 1.700 |
| D1 | PMEG1020EH | SOD123F | 2 | A | `BAT_IN` | `BAT_IN` | F, 22.250, 1.700 |
| D2 | TPD4E05U06DQAR | USON10_DQA | 1 | IO1 | `SENSOR_1` | `SENSOR_1` | F, 8.865, 15.000 |
| D2 | TPD4E05U06DQAR | USON10_DQA | 2 | IO2 | `SENSOR_2` | `SENSOR_2` | F, 8.865, 15.500 |
| D2 | TPD4E05U06DQAR | USON10_DQA | 3 | GND1 | `GND` | `GND` | F, 8.865, 16.000 |
| D2 | TPD4E05U06DQAR | USON10_DQA | 4 | IO3 | `SENSOR_3` | `SENSOR_3` | F, 8.865, 16.500 |
| D2 | TPD4E05U06DQAR | USON10_DQA | 5 | IO4 | `SENSOR_5` | `SENSOR_5` | F, 8.865, 17.000 |
| D2 | TPD4E05U06DQAR | USON10_DQA | 6 | NC6 | `unconnected-(D2-NC6-Pad6)` | `unconnected-(D2-NC6-Pad6)` | F, 9.635, 17.000 |
| D2 | TPD4E05U06DQAR | USON10_DQA | 7 | NC7 | `unconnected-(D2-NC7-Pad7)` | `unconnected-(D2-NC7-Pad7)` | F, 9.635, 16.500 |
| D2 | TPD4E05U06DQAR | USON10_DQA | 8 | GND2 | `GND` | `GND` | F, 9.635, 16.000 |
| D2 | TPD4E05U06DQAR | USON10_DQA | 9 | NC9 | `unconnected-(D2-NC9-Pad9)` | `unconnected-(D2-NC9-Pad9)` | F, 9.635, 15.500 |
| D2 | TPD4E05U06DQAR | USON10_DQA | 10 | NC10 | `unconnected-(D2-NC10-Pad10)` | `unconnected-(D2-NC10-Pad10)` | F, 9.635, 15.000 |
| D4 | TSD36DYFR | SOD323 | 1 | K | `PULSE_A` | `PULSE_A` | B, 11.450, 8.600 |
| D4 | TSD36DYFR | SOD323 | 2 | A | `GND` | `GND` | B, 9.350, 8.600 |
| D5 | TSD36DYFR | SOD323 | 1 | K | `PULSE_B` | `PULSE_B` | B, 18.400, 8.000 |
| D5 | TSD36DYFR | SOD323 | 2 | A | `GND` | `GND` | B, 16.300, 8.000 |
| D6 | BZX384-C5V1 | SOD323 | 1 | K | `IN_A` | `IN_A` | B, 11.450, 17.000 |
| D6 | BZX384-C5V1 | SOD323 | 2 | A | `GND` | `GND` | B, 9.350, 17.000 |
| D7 | BZX384-C5V1 | SOD323 | 1 | K | `IN_B` | `IN_B` | B, 18.400, 17.000 |
| D7 | BZX384-C5V1 | SOD323 | 2 | A | `GND` | `GND` | B, 16.300, 17.000 |
| D8 | 1N4148WS OC only | SOD323 | 1 | K | `PULSE_A` | `PULSE_A` | B, 11.450, 19.100 |
| D8 | 1N4148WS OC only | SOD323 | 2 | A | `PU_A` | `PU_A` | B, 9.350, 19.100 |
| D9 | 1N4148WS OC only | SOD323 | 1 | K | `PULSE_B` | `PULSE_B` | B, 18.400, 19.100 |
| D9 | 1N4148WS OC only | SOD323 | 2 | A | `PU_B` | `PU_B` | B, 16.300, 19.100 |
| F1 | 1206L110TH or 0R | R1206 | 1 | 1 | `BAT_RECT` | `BAT_RECT` | F, 14.700, 1.700 |
| F1 | 1206L110TH or 0R | R1206 | 2 | 2 | `BAT_PROT` | `BAT_PROT` | F, 17.500, 1.700 |
| L1 | 1.5uH XFL2520-152 | L2520 | 1 | 1 | `SW2` | `SW2` | F, 45.400, 27.380 |
| L1 | 1.5uH XFL2520-152 | L2520 | 2 | 2 | `SW1` | `SW1` | F, 45.400, 25.420 |
| P1 | 53398-0571 SPEED | PicoBlade5 | 1 | VENC | `ENC_3V3` | `ENC_3V3` | F, 29.300, 9.100 |
| P1 | 53398-0571 SPEED | PicoBlade5 | 2 | GND | `GND` | `GND` | F, 29.300, 7.850 |
| P1 | 53398-0571 SPEED | PicoBlade5 | 3 | A | `PULSE_A` | `PULSE_A` | F, 29.300, 6.600 |
| P1 | 53398-0571 SPEED | PicoBlade5 | 4 | B | `PULSE_B` | `PULSE_B` | F, 29.300, 5.350 |
| P1 | 53398-0571 SPEED | PicoBlade5 | 5 | AUX | `unconnected-(P1-AUX-Pad5)` | `unconnected-(P1-AUX-Pad5)` | F, 29.300, 4.100 |
| P1 | 53398-0571 SPEED | PicoBlade5 | 6 | TAB_L | `unconnected-(P1-TAB_L-Pad6)` | `unconnected-(P1-TAB_L-Pad6)` | F, 32.050, 11.650 |
| P1 | 53398-0571 SPEED | PicoBlade5 | 7 | TAB_R | `unconnected-(P1-TAB_R-Pad7)` | `unconnected-(P1-TAB_R-Pad7)` | F, 32.050, 1.550 |
| P2 | 53398-0571 BAT | PicoBlade5 | 1 | NC1 | `unconnected-(P2-NC1-Pad1)` | `unconnected-(P2-NC1-Pad1)` | F, 18.050, 4.400 |
| P2 | 53398-0571 BAT | PicoBlade5 | 2 | BAT | `BAT_IN` | `BAT_IN` | F, 19.300, 4.400 |
| P2 | 53398-0571 BAT | PicoBlade5 | 3 | NC3 | `unconnected-(P2-NC3-Pad3)` | `unconnected-(P2-NC3-Pad3)` | F, 20.550, 4.400 |
| P2 | 53398-0571 BAT | PicoBlade5 | 4 | GND | `GND` | `GND` | F, 21.800, 4.400 |
| P2 | 53398-0571 BAT | PicoBlade5 | 5 | NC5 | `unconnected-(P2-NC5-Pad5)` | `unconnected-(P2-NC5-Pad5)` | F, 23.050, 4.400 |
| P2 | 53398-0571 BAT | PicoBlade5 | 6 | TAB_L | `unconnected-(P2-TAB_L-Pad6)` | `unconnected-(P2-TAB_L-Pad6)` | F, 15.500, 7.150 |
| P2 | 53398-0571 BAT | PicoBlade5 | 7 | TAB_R | `unconnected-(P2-TAB_R-Pad7)` | `unconnected-(P2-TAB_R-Pad7)` | F, 25.600, 7.150 |
| P4 | 53398-0671 M8 SENSOR | PicoBlade6 | 1 | MOSI_OR_SIGP | `SENSOR_1` | `SENSOR_1` | F, 12.850, 18.825 |
| P4 | 53398-0671 M8 SENSOR | PicoBlade6 | 2 | CS_OR_SIGN | `SENSOR_2` | `SENSOR_2` | F, 12.850, 17.575 |
| P4 | 53398-0671 M8 SENSOR | PicoBlade6 | 3 | SCK | `SENSOR_3` | `SENSOR_3` | F, 12.850, 16.325 |
| P4 | 53398-0671 M8 SENSOR | PicoBlade6 | 4 | GND | `GND` | `GND` | F, 12.850, 15.075 |
| P4 | 53398-0671 M8 SENSOR | PicoBlade6 | 5 | MISO | `SENSOR_5` | `SENSOR_5` | F, 12.850, 13.825 |
| P4 | 53398-0671 M8 SENSOR | PicoBlade6 | 6 | SUPPLY | `SENSOR_6` | `SENSOR_6` | F, 12.850, 12.575 |
| P4 | 53398-0671 M8 SENSOR | PicoBlade6 | 7 | TAB_L | `unconnected-(P4-TAB_L-Pad7)` | `unconnected-(P4-TAB_L-Pad7)` | F, 15.600, 21.375 |
| P4 | 53398-0671 M8 SENSOR | PicoBlade6 | 8 | TAB_R | `unconnected-(P4-TAB_R-Pad8)` | `unconnected-(P4-TAB_R-Pad8)` | F, 15.600, 10.025 |
| P5 | UART 3V3 | UART_3 | 1 | TX | `TX` | `TX` | F, 21.730, 11.000 |
| P5 | UART 3V3 | UART_3 | 2 | RX | `RX` | `RX` | F, 23.000, 11.000 |
| P5 | UART 3V3 | UART_3 | 3 | GND | `GND` | `GND` | F, 24.270, 11.000 |
| R1 | 0R BAT MODE | R0805 | 1 | 1 | `VBUCK` | `VBUCK` | B, 49.000, 21.525 |
| R1 | 0R BAT MODE | R0805 | 2 | 2 | `V3` | `V3` | B, 49.000, 19.475 |
| R10 | 100k | R0402 | 1 | 1 | `EN_E` | `EN_E` | F, 18.920, 11.400 |
| R10 | 100k | R0402 | 2 | 2 | `GND` | `GND` | F, 19.880, 11.400 |
| R12 | 100k | R0402 | 1 | 1 | `EXC_EN` | `EXC_EN` | F, 32.300, 16.730 |
| R12 | 100k | R0402 | 2 | 2 | `GND` | `GND` | F, 32.300, 15.770 |
| R13 | 100k | R0402 | 1 | 1 | `ADC_PD` | `ADC_PD` | F, 25.900, 18.930 |
| R13 | 100k | R0402 | 2 | 2 | `GND` | `GND` | F, 25.900, 17.970 |
| R14 | 0R HEAD SOURCE 33R | R0402 | 1 | 1 | `MISO` | `MISO` | F, 13.400, 24.280 |
| R14 | 0R HEAD SOURCE 33R | R0402 | 2 | 2 | `SENSOR_5` | `SENSOR_5` | F, 13.400, 23.320 |
| R15 | 82R | R0402 | 1 | 1 | `HEAD_CS` | `HEAD_CS` | F, 13.400, 7.180 |
| R15 | 82R | R0402 | 2 | 2 | `SENSOR_2` | `SENSOR_2` | F, 13.400, 6.220 |
| R16 | 22k 1% | R0603 | 1 | 1 | `PULSE_A` | `PULSE_A` | B, 11.225, 10.200 |
| R16 | 22k 1% | R0603 | 2 | 2 | `IN_A` | `IN_A` | B, 9.575, 10.200 |
| R17 | 22k 1% | R0603 | 1 | 1 | `PULSE_B` | `PULSE_B` | B, 18.175, 10.200 |
| R17 | 22k 1% | R0603 | 2 | 2 | `IN_B` | `IN_B` | B, 16.525, 10.200 |
| R18 | 33k 1% | R0603 | 1 | 1 | `IN_A` | `IN_A` | B, 11.225, 15.100 |
| R18 | 33k 1% | R0603 | 2 | 2 | `GND` | `GND` | B, 9.575, 15.100 |
| R19 | 33k 1% | R0603 | 1 | 1 | `IN_B` | `IN_B` | B, 18.175, 15.100 |
| R19 | 33k 1% | R0603 | 2 | 2 | `GND` | `GND` | B, 16.525, 15.100 |
| R2 | 100R | R0402 | 1 | 1 | `BAT_PROT` | `BAT_PROT` | F, 36.450, 26.130 |
| R2 | 100R | R0402 | 2 | 2 | `VINA` | `VINA` | F, 36.450, 25.170 |
| R20 | 2k2 OC only | R0402 | 1 | 1 | `OC_5V` | `OC_5V` | B, 13.980, 19.150 |
| R20 | 2k2 OC only | R0402 | 2 | 2 | `PU_A` | `PU_A` | B, 13.020, 19.150 |
| R21 | 2k2 OC only | R0402 | 1 | 1 | `OC_5V` | `OC_5V` | B, 19.850, 19.630 |
| R21 | 2k2 OC only | R0402 | 2 | 2 | `PU_B` | `PU_B` | B, 19.850, 18.670 |
| R22 | 0R USB 5V OC only | R0402 | 1 | 1 | `VBUS` | `VBUS` | B, 21.000, 18.230 |
| R22 | 0R USB 5V OC only | R0402 | 2 | 2 | `OC_5V` | `OC_5V` | B, 21.000, 17.270 |
| R23 | 33R | R0402 | 1 | 1 | `SCK` | `SCK` | B, 35.280, 25.250 |
| R23 | 33R | R0402 | 2 | 2 | `SD_SCK` | `SD_SCK` | B, 34.320, 25.250 |
| R24 | 33R | R0402 | 1 | 1 | `MOSI` | `MOSI` | B, 31.400, 17.880 |
| R24 | 33R | R0402 | 2 | 2 | `SD_DI` | `SD_DI` | B, 31.400, 16.920 |
| R25 | 33R | R0402 | 1 | 1 | `SD_DO` | `SD_DO` | B, 31.400, 20.130 |
| R25 | 33R | R0402 | 2 | 2 | `MISO` | `MISO` | B, 31.400, 19.170 |
| R26 | 10k | R0402 | 1 | 1 | `SD_3V3` | `SD_3V3` | B, 37.480, 25.250 |
| R26 | 10k | R0402 | 2 | 2 | `SD_CS` | `SD_CS` | B, 36.520, 25.250 |
| R27 | 47k | R0402 | 1 | 1 | `SD_3V3` | `SD_3V3` | B, 31.400, 15.680 |
| R27 | 47k | R0402 | 2 | 2 | `SD_DI` | `SD_DI` | B, 31.400, 14.720 |
| R28 | 47k | R0402 | 1 | 1 | `SD_3V3` | `SD_3V3` | B, 31.400, 22.330 |
| R28 | 47k | R0402 | 2 | 2 | `SD_DO` | `SD_DO` | B, 31.400, 21.370 |
| R29 | 82R | R0402 | 1 | 1 | `SCK` | `SCK` | F, 29.720, 28.050 |
| R29 | 82R | R0402 | 2 | 2 | `SENSOR_3` | `SENSOR_3` | F, 30.680, 28.050 |
| R3 | 1M 0.1% | R0402 | 1 | 1 | `BAT_PROT` | `BAT_PROT` | F, 40.600, 3.230 |
| R3 | 1M 0.1% | R0402 | 2 | 2 | `VBAT_ADC` | `VBAT_ADC` | F, 40.600, 2.270 |
| R30 | 82R | R0402 | 1 | 1 | `MOSI` | `MOSI` | F, 36.250, 28.280 |
| R30 | 82R | R0402 | 2 | 2 | `SENSOR_1` | `SENSOR_1` | F, 36.250, 27.320 |
| R31 | 10k | R0402 | 1 | 1 | `HEAD_3V3` | `HEAD_3V3` | F, 8.020, 20.100 |
| R31 | 10k | R0402 | 2 | 2 | `SENSOR_2` | `SENSOR_2` | F, 8.980, 20.100 |
| R36 | 0R SPI supply | R0402 | 1 | 1 | `HEAD_3V3` | `HEAD_3V3` | F, 18.720, 14.750 |
| R36 | 0R SPI supply | R0402 | 2 | 2 | `SENSOR_6` | `SENSOR_6` | F, 19.680, 14.750 |
| R4 | 1M 0.1% | R0402 | 1 | 1 | `VBAT_ADC` | `VBAT_ADC` | F, 39.220, 4.350 |
| R4 | 1M 0.1% | R0402 | 2 | 2 | `GND` | `GND` | F, 40.180, 4.350 |
| R40 | 0R BRIDGE | R0402 | 1 | 1 | `EXC_3V3` | `EXC_3V3` | F, 20.720, 25.600 |
| R40 | 0R BRIDGE | R0402 | 2 | 2 | `SENSOR_6` | `SENSOR_6` | F, 21.680, 25.600 |
| R41 | 100R | R0402 | 1 | 1 | `SENSOR_1` | `SENSOR_1` | F, 21.620, 22.600 |
| R41 | 100R | R0402 | 2 | 2 | `AINP` | `AINP` | F, 22.580, 22.600 |
| R42 | 100R | R0402 | 1 | 1 | `SENSOR_2` | `SENSOR_2` | F, 21.620, 23.800 |
| R42 | 100R | R0402 | 2 | 2 | `AINN` | `AINN` | F, 22.580, 23.800 |
| R44 | 100R | R0402 | 1 | 1 | `SENSOR_6` | `SENSOR_6` | F, 23.520, 23.000 |
| R44 | 100R | R0402 | 2 | 2 | `REFP` | `REFP` | F, 24.480, 23.000 |
| R45 | 100R | R0402 | 1 | 1 | `GND` | `GND` | F, 23.520, 24.400 |
| R45 | 100R | R0402 | 2 | 2 | `REFN` | `REFN` | F, 24.480, 24.400 |
| R46 | 600R@100MHz FB | R0402 | 1 | 1 | `V3` | `V3` | F, 33.720, 28.300 |
| R46 | 600R@100MHz FB | R0402 | 2 | 2 | `AVDD` | `AVDD` | F, 34.680, 28.300 |
| R5 | 10k | R0402 | 1 | 1 | `V3` | `V3` | F, 25.770, 15.650 |
| R5 | 10k | R0402 | 2 | 2 | `IOX_RST` | `IOX_RST` | F, 26.730, 15.650 |
| R6 | 4k7 | R0402 | 1 | 1 | `V3` | `V3` | F, 25.920, 12.600 |
| R6 | 4k7 | R0402 | 2 | 2 | `SDA` | `SDA` | F, 26.880, 12.600 |
| R7 | 4k7 | R0402 | 1 | 1 | `V3` | `V3` | F, 22.500, 18.280 |
| R7 | 4k7 | R0402 | 2 | 2 | `SCL` | `SCL` | F, 22.500, 17.320 |
| R8 | 100k | R0402 | 1 | 1 | `EN_HEAD` | `EN_HEAD` | F, 23.520, 17.350 |
| R8 | 100k | R0402 | 2 | 2 | `GND` | `GND` | F, 24.480, 17.350 |
| R9 | 100k | R0402 | 1 | 1 | `EN_SD` | `EN_SD` | F, 23.920, 18.400 |
| R9 | 100k | R0402 | 2 | 2 | `GND` | `GND` | F, 24.880, 18.400 |
| TP1 | GND | Probe | 1 | 1 | `GND` | `GND` | F, 20.600, 12.900 |
| TP2 | V3 | Probe | 1 | 1 | `V3` | `V3` | F, 21.800, 14.300 |
| TP3 | VBUS | Probe | 1 | 1 | `VBUS` | `VBUS` | F, 42.000, 4.200 |
| TP4 | BAT_PROT | Probe | 1 | 1 | `BAT_PROT` | `BAT_PROT` | F, 27.050, 3.800 |
| TP5 | GND | Probe | 1 | 1 | `GND` | `GND` | F, 8.000, 22.200 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 1 | D0_IO1 = D0 / GPIO1 | `RPM_A` | `RPM_A` | F, 51.832, 7.395 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 2 | D1_IO2 = D1 / GPIO2 | `RPM_B` | `RPM_B` | F, 49.292, 6.880 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 3 | D2_IO3 = D2 / GPIO3 | `VBAT_ADC` | `VBAT_ADC` | F, 46.752, 6.670 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 4 | D3_IO4 = D3 / GPIO4 | `HEAD_CS` | `HEAD_CS` | F, 44.212, 6.670 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 5 | D4_IO5 = D4 / GPIO5 | `SDA` | `SDA` | F, 41.672, 6.670 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 6 | D5_IO6 = D5 / GPIO6 | `SCL` | `SCL` | F, 39.132, 6.670 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 7 | D6_TX = D6 / GPIO43 (U0TXD) | `TX` | `TX` | F, 36.592, 6.670 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 8 | D7_RX = D7 / GPIO44 (U0RXD) | `RX` | `RX` | F, 36.592, 22.830 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 9 | D8_IO7 = D8 / GPIO7 | `SCK` | `SCK` | F, 39.132, 22.830 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 10 | D9_IO8 = D9 / GPIO8 | `MISO` | `MISO` | F, 41.672, 22.830 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 11 | D10_IO9 = D10 / GPIO9 | `MOSI` | `MOSI` | F, 44.212, 22.830 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 12 | 3V3 = 3V3 | `V3` | `V3` | F, 46.752, 22.830 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 13 | GND = GND | `GND` | `GND` | F, 49.292, 22.620 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 14 | 5V = 5V | `VBUS` | `VBUS` | F, 51.832, 22.105 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 15 | TP5_IO39 = TP5 / GPIO39 | `ADC_SCLK` | `ADC_SCLK` | F, 47.707, 16.020 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 16 | TP4_IO40 = TP4 / GPIO40 | `ADC_DOUT` | `ADC_DOUT` | F, 52.787, 16.020 |
| U1 | XIAO ESP32S3 Standard | XIAO_S3 | 17 | TP3_IO41 = TP3 / GPIO41 | `SD_CS` | `SD_CS` | F, 52.787, 13.480 |
| U12 | ADS1234IPW | TSSOP28 | 1 | DVDD | `V3` | `V3` | F, 27.138, 18.225 |
| U12 | ADS1234IPW | TSSOP28 | 2 | DGND | `GND` | `GND` | F, 27.138, 18.875 |
| U12 | ADS1234IPW | TSSOP28 | 3 | CLKIN | `GND` | `GND` | F, 27.138, 19.525 |
| U12 | ADS1234IPW | TSSOP28 | 4 | XTAL2 | `unconnected-(U12-XTAL2-Pad4)` | `unconnected-(U12-XTAL2-Pad4)` | F, 27.138, 20.175 |
| U12 | ADS1234IPW | TSSOP28 | 5 | DGND2 | `GND` | `GND` | F, 27.138, 20.825 |
| U12 | ADS1234IPW | TSSOP28 | 6 | DGND3 | `GND` | `GND` | F, 27.138, 21.475 |
| U12 | ADS1234IPW | TSSOP28 | 7 | A1 | `ADC_A1` | `ADC_A1` | F, 27.138, 22.125 |
| U12 | ADS1234IPW | TSSOP28 | 8 | A0 | `ADC_A0` | `ADC_A0` | F, 27.138, 22.775 |
| U12 | ADS1234IPW | TSSOP28 | 9 | CAP1 | `CAP_P` | `CAP_P` | F, 27.138, 23.425 |
| U12 | ADS1234IPW | TSSOP28 | 10 | CAP2 | `CAP_N` | `CAP_N` | F, 27.138, 24.075 |
| U12 | ADS1234IPW | TSSOP28 | 11 | AINP1 | `AINP` | `AINP` | F, 27.138, 24.725 |
| U12 | ADS1234IPW | TSSOP28 | 12 | AINN1 | `AINN` | `AINN` | F, 27.138, 25.375 |
| U12 | ADS1234IPW | TSSOP28 | 13 | AINP3 | `unconnected-(U12-AINP3-Pad13)` | `unconnected-(U12-AINP3-Pad13)` | F, 27.138, 26.025 |
| U12 | ADS1234IPW | TSSOP28 | 14 | AINN3 | `unconnected-(U12-AINN3-Pad14)` | `unconnected-(U12-AINN3-Pad14)` | F, 27.138, 26.675 |
| U12 | ADS1234IPW | TSSOP28 | 15 | AINN4 | `unconnected-(U12-AINN4-Pad15)` | `unconnected-(U12-AINN4-Pad15)` | F, 32.863, 26.675 |
| U12 | ADS1234IPW | TSSOP28 | 16 | AINP4 | `unconnected-(U12-AINP4-Pad16)` | `unconnected-(U12-AINP4-Pad16)` | F, 32.863, 26.025 |
| U12 | ADS1234IPW | TSSOP28 | 17 | AINN2 | `unconnected-(U12-AINN2-Pad17)` | `unconnected-(U12-AINN2-Pad17)` | F, 32.863, 25.375 |
| U12 | ADS1234IPW | TSSOP28 | 18 | AINP2 | `unconnected-(U12-AINP2-Pad18)` | `unconnected-(U12-AINP2-Pad18)` | F, 32.863, 24.725 |
| U12 | ADS1234IPW | TSSOP28 | 19 | REFN | `REFN` | `REFN` | F, 32.863, 24.075 |
| U12 | ADS1234IPW | TSSOP28 | 20 | REFP | `REFP` | `REFP` | F, 32.863, 23.425 |
| U12 | ADS1234IPW | TSSOP28 | 21 | AGND | `GND` | `GND` | F, 32.863, 22.775 |
| U12 | ADS1234IPW | TSSOP28 | 22 | AVDD | `AVDD` | `AVDD` | F, 32.863, 22.125 |
| U12 | ADS1234IPW | TSSOP28 | 23 | GAIN0 | `V3` | `V3` | F, 32.863, 21.475 |
| U12 | ADS1234IPW | TSSOP28 | 24 | GAIN1 | `V3` | `V3` | F, 32.863, 20.825 |
| U12 | ADS1234IPW | TSSOP28 | 25 | SPEED | `GND` | `GND` | F, 32.863, 20.175 |
| U12 | ADS1234IPW | TSSOP28 | 26 | PDWN | `ADC_PD` | `ADC_PD` | F, 32.863, 19.525 |
| U12 | ADS1234IPW | TSSOP28 | 27 | SCLK | `ADC_SCLK` | `ADC_SCLK` | F, 32.863, 18.875 |
| U12 | ADS1234IPW | TSSOP28 | 28 | DOUT | `ADC_DOUT` | `ADC_DOUT` | F, 32.863, 18.225 |
| U13 | TPS22919DCKR | SC70_6 | 1 | VIN | `V3` | `V3` | F, 16.050, 25.500 |
| U13 | TPS22919DCKR | SC70_6 | 2 | GND | `GND` | `GND` | F, 16.050, 26.150 |
| U13 | TPS22919DCKR | SC70_6 | 3 | ON | `EXC_EN` | `EXC_EN` | F, 16.050, 26.800 |
| U13 | TPS22919DCKR | SC70_6 | 4 | NC | `unconnected-(U13-NC-Pad4)` | `unconnected-(U13-NC-Pad4)` | F, 17.950, 26.800 |
| U13 | TPS22919DCKR | SC70_6 | 5 | QOD | `EXC_3V3` | `EXC_3V3` | F, 17.950, 26.150 |
| U13 | TPS22919DCKR | SC70_6 | 6 | VOUT | `EXC_3V3` | `EXC_3V3` | F, 17.950, 25.500 |
| U2 | TCA6408ARGTR | QFN16_RGT | 1 | RESET | `IOX_RST` | `IOX_RST` | F, 28.037, 14.050 |
| U2 | TCA6408ARGTR | QFN16_RGT | 2 | P0 | `unconnected-(U2-P0-Pad2)` | `unconnected-(U2-P0-Pad2)` | F, 28.037, 14.550 |
| U2 | TCA6408ARGTR | QFN16_RGT | 3 | P1 | `EN_E` | `EN_E` | F, 28.037, 15.050 |
| U2 | TCA6408ARGTR | QFN16_RGT | 4 | P2 | `EN_SD` | `EN_SD` | F, 28.037, 15.550 |
| U2 | TCA6408ARGTR | QFN16_RGT | 5 | P3 | `EN_HEAD` | `EN_HEAD` | F, 28.750, 16.263 |
| U2 | TCA6408ARGTR | QFN16_RGT | 6 | GND | `GND` | `GND` | F, 29.250, 16.263 |
| U2 | TCA6408ARGTR | QFN16_RGT | 7 | P4 | `ADC_A0` | `ADC_A0` | F, 29.750, 16.263 |
| U2 | TCA6408ARGTR | QFN16_RGT | 8 | P5 | `ADC_A1` | `ADC_A1` | F, 30.250, 16.263 |
| U2 | TCA6408ARGTR | QFN16_RGT | 9 | P6 | `ADC_PD` | `ADC_PD` | F, 30.963, 15.550 |
| U2 | TCA6408ARGTR | QFN16_RGT | 10 | P7 | `EXC_EN` | `EXC_EN` | F, 30.963, 15.050 |
| U2 | TCA6408ARGTR | QFN16_RGT | 11 | INT | `unconnected-(U2-INT-Pad11)` | `unconnected-(U2-INT-Pad11)` | F, 30.963, 14.550 |
| U2 | TCA6408ARGTR | QFN16_RGT | 12 | SCL | `SCL` | `SCL` | F, 30.963, 14.050 |
| U2 | TCA6408ARGTR | QFN16_RGT | 13 | SDA | `SDA` | `SDA` | F, 30.250, 13.338 |
| U2 | TCA6408ARGTR | QFN16_RGT | 14 | VCCP | `V3` | `V3` | F, 29.750, 13.338 |
| U2 | TCA6408ARGTR | QFN16_RGT | 15 | VCCI | `V3` | `V3` | F, 29.250, 13.338 |
| U2 | TCA6408ARGTR | QFN16_RGT | 16 | ADDR | `GND` | `GND` | F, 28.750, 13.338 |
| U2 | TCA6408ARGTR | QFN16_RGT | 17 | EP | `GND` | `GND` | F, 29.500, 14.800 |
| U3 | TPS63031DSKR | WSON10_DSK | 1 | VOUT | `VBUCK` | `VBUCK` | F, 43.213, 27.650 |
| U3 | TPS63031DSKR | WSON10_DSK | 2 | L2 | `SW2` | `SW2` | F, 43.213, 27.150 |
| U3 | TPS63031DSKR | WSON10_DSK | 3 | PGND | `GND` | `GND` | F, 43.213, 26.650 |
| U3 | TPS63031DSKR | WSON10_DSK | 4 | L1 | `SW1` | `SW1` | F, 43.213, 26.150 |
| U3 | TPS63031DSKR | WSON10_DSK | 5 | VIN | `BAT_PROT` | `BAT_PROT` | F, 43.213, 25.650 |
| U3 | TPS63031DSKR | WSON10_DSK | 6 | EN | `BAT_PROT` | `BAT_PROT` | F, 40.787, 25.650 |
| U3 | TPS63031DSKR | WSON10_DSK | 7 | PS_SYNC | `GND` | `GND` | F, 40.787, 26.150 |
| U3 | TPS63031DSKR | WSON10_DSK | 8 | VINA | `VINA` | `VINA` | F, 40.787, 26.650 |
| U3 | TPS63031DSKR | WSON10_DSK | 9 | GND | `GND` | `GND` | F, 40.787, 27.150 |
| U3 | TPS63031DSKR | WSON10_DSK | 10 | FB | `VBUCK` | `VBUCK` | F, 40.787, 27.650 |
| U3 | TPS63031DSKR | WSON10_DSK | 11 | EP | `GND` | `GND` | F, 42.000, 26.650 |
| U4 | TPS22919DCKR | SC70_6 | 1 | VIN | `V3` | `V3` | B, 15.950, 3.850 |
| U4 | TPS22919DCKR | SC70_6 | 2 | GND | `GND` | `GND` | B, 15.950, 4.500 |
| U4 | TPS22919DCKR | SC70_6 | 3 | ON | `EN_E` | `EN_E` | B, 15.950, 5.150 |
| U4 | TPS22919DCKR | SC70_6 | 4 | NC | `unconnected-(U4-NC-Pad4)` | `unconnected-(U4-NC-Pad4)` | B, 14.050, 5.150 |
| U4 | TPS22919DCKR | SC70_6 | 5 | QOD | `ENC_3V3` | `ENC_3V3` | B, 14.050, 4.500 |
| U4 | TPS22919DCKR | SC70_6 | 6 | VOUT | `ENC_3V3` | `ENC_3V3` | B, 14.050, 3.850 |
| U5 | 74LVC1G17GW | SC70_5 | 1 | NC | `unconnected-(U5-NC-Pad1)` | `unconnected-(U5-NC-Pad1)` | B, 11.350, 12.050 |
| U5 | 74LVC1G17GW | SC70_5 | 2 | A | `IN_A` | `IN_A` | B, 11.350, 12.700 |
| U5 | 74LVC1G17GW | SC70_5 | 3 | GND | `GND` | `GND` | B, 11.350, 13.350 |
| U5 | 74LVC1G17GW | SC70_5 | 4 | Y | `RPM_A` | `RPM_A` | B, 9.450, 13.350 |
| U5 | 74LVC1G17GW | SC70_5 | 5 | VCC | `V3` | `V3` | B, 9.450, 12.050 |
| U6 | 74LVC1G17GW | SC70_5 | 1 | NC | `unconnected-(U6-NC-Pad1)` | `unconnected-(U6-NC-Pad1)` | B, 18.300, 12.050 |
| U6 | 74LVC1G17GW | SC70_5 | 2 | A | `IN_B` | `IN_B` | B, 18.300, 12.700 |
| U6 | 74LVC1G17GW | SC70_5 | 3 | GND | `GND` | `GND` | B, 18.300, 13.350 |
| U6 | 74LVC1G17GW | SC70_5 | 4 | Y | `RPM_B` | `RPM_B` | B, 16.400, 13.350 |
| U6 | 74LVC1G17GW | SC70_5 | 5 | VCC | `V3` | `V3` | B, 16.400, 12.050 |
| U7 | CSNP4GCR01-DPW | SD_NAND | 1 | DAT2 | `unconnected-(U7-DAT2-Pad1)` | `unconnected-(U7-DAT2-Pad1)` | B, 37.715, 23.490 |
| U7 | CSNP4GCR01-DPW | SD_NAND | 2 | CS | `SD_CS` | `SD_CS` | B, 36.445, 23.490 |
| U7 | CSNP4GCR01-DPW | SD_NAND | 3 | CLK | `SD_SCK` | `SD_SCK` | B, 35.175, 23.490 |
| U7 | CSNP4GCR01-DPW | SD_NAND | 4 | VSS | `GND` | `GND` | B, 33.905, 23.490 |
| U7 | CSNP4GCR01-DPW | SD_NAND | 5 | DI | `SD_DI` | `SD_DI` | B, 33.905, 16.510 |
| U7 | CSNP4GCR01-DPW | SD_NAND | 6 | DO | `SD_DO` | `SD_DO` | B, 35.175, 16.510 |
| U7 | CSNP4GCR01-DPW | SD_NAND | 7 | DAT1 | `unconnected-(U7-DAT1-Pad7)` | `unconnected-(U7-DAT1-Pad7)` | B, 36.445, 16.510 |
| U7 | CSNP4GCR01-DPW | SD_NAND | 8 | VCC | `SD_3V3` | `SD_3V3` | B, 37.715, 16.510 |
| U7 | CSNP4GCR01-DPW | SD_NAND | 9 | MP | `unconnected-(U7-MP-Pad9)` | `unconnected-(U7-MP-Pad9)` | B, 33.285, 20.047 |
| U8 | TPS22919DCKR | SC70_6 | 1 | VIN | `V3` | `V3` | F, 17.950, 16.350 |
| U8 | TPS22919DCKR | SC70_6 | 2 | GND | `GND` | `GND` | F, 17.950, 17.000 |
| U8 | TPS22919DCKR | SC70_6 | 3 | ON | `EN_HEAD` | `EN_HEAD` | F, 17.950, 17.650 |
| U8 | TPS22919DCKR | SC70_6 | 4 | NC | `unconnected-(U8-NC-Pad4)` | `unconnected-(U8-NC-Pad4)` | F, 19.850, 17.650 |
| U8 | TPS22919DCKR | SC70_6 | 5 | QOD | `HEAD_3V3` | `HEAD_3V3` | F, 19.850, 17.000 |
| U8 | TPS22919DCKR | SC70_6 | 6 | VOUT | `HEAD_3V3` | `HEAD_3V3` | F, 19.850, 16.350 |
| U9 | TPS22919DCKR | SC70_6 | 1 | VIN | `V3` | `V3` | B, 36.950, 10.350 |
| U9 | TPS22919DCKR | SC70_6 | 2 | GND | `GND` | `GND` | B, 36.950, 11.000 |
| U9 | TPS22919DCKR | SC70_6 | 3 | ON | `EN_SD` | `EN_SD` | B, 36.950, 11.650 |
| U9 | TPS22919DCKR | SC70_6 | 4 | NC | `unconnected-(U9-NC-Pad4)` | `unconnected-(U9-NC-Pad4)` | B, 35.050, 11.650 |
| U9 | TPS22919DCKR | SC70_6 | 5 | QOD | `SD_3V3` | `SD_3V3` | B, 35.050, 11.000 |
| U9 | TPS22919DCKR | SC70_6 | 6 | VOUT | `SD_3V3` | `SD_3V3` | B, 35.050, 10.350 |

### vibration pin map

| Ref | Value | Footprint | Pad | Symbol pin | Schematic net | PCB pad net | Side, x, y (mm) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | 100n | C0603 | 1 | 1 | `VS` | `VS` | F, 9.475, 12.950 |
| C1 | 100n | C0603 | 2 | 2 | `GND` | `GND` | F, 11.025, 12.950 |
| C2 | 100n | C0603 | 1 | 1 | `VS` | `VS` | F, 13.150, 11.025 |
| C2 | 100n | C0603 | 2 | 2 | `GND` | `GND` | F, 13.150, 9.475 |
| C3 | 1u | C0603 | 1 | 1 | `VS` | `VS` | F, 9.425, 15.000 |
| C3 | 1u | C0603 | 2 | 2 | `GND` | `GND` | F, 10.975, 15.000 |
| J1 | SENSOR | DF40_Plug_12 | 1 | 3V3 | `V3` | `V3` | B, 13.445, 15.800 |
| J1 | SENSOR | DF40_Plug_12 | 2 | GND | `GND` | `GND` | B, 16.155, 15.800 |
| J1 | SENSOR | DF40_Plug_12 | 3 | SDI | `MOSI` | `MOSI` | B, 13.445, 15.400 |
| J1 | SENSOR | DF40_Plug_12 | 4 | SDA | `unconnected-(J1-SDA-Pad4)` | `unconnected-(J1-SDA-Pad4)` | B, 16.155, 15.400 |
| J1 | SENSOR | DF40_Plug_12 | 5 | SDO | `MISO` | `MISO` | B, 13.445, 15.000 |
| J1 | SENSOR | DF40_Plug_12 | 6 | SCL | `unconnected-(J1-SCL-Pad6)` | `unconnected-(J1-SCL-Pad6)` | B, 16.155, 15.000 |
| J1 | SENSOR | DF40_Plug_12 | 7 | SCK | `SCK` | `SCK` | B, 13.445, 14.600 |
| J1 | SENSOR | DF40_Plug_12 | 8 | INT2 | `INT2` | `INT2` | B, 16.155, 14.600 |
| J1 | SENSOR | DF40_Plug_12 | 9 | CS | `CS1` | `CS1` | B, 13.445, 14.200 |
| J1 | SENSOR | DF40_Plug_12 | 10 | CS2 | `unconnected-(J1-CS2-Pad10)` | `unconnected-(J1-CS2-Pad10)` | B, 16.155, 14.200 |
| J1 | SENSOR | DF40_Plug_12 | 11 | INT1 | `INT1` | `INT1` | B, 13.445, 13.800 |
| J1 | SENSOR | DF40_Plug_12 | 12 | GND | `GND` | `GND` | B, 16.155, 13.800 |
| J1 | SENSOR | DF40_Plug_12 | 13 | MP1 | `unconnected-(J1-MP1-Pad13)` | `unconnected-(J1-MP1-Pad13)` | B, 13.445, 16.275 |
| J1 | SENSOR | DF40_Plug_12 | 14 | MP2 | `unconnected-(J1-MP2-Pad14)` | `unconnected-(J1-MP2-Pad14)` | B, 16.155, 16.275 |
| J1 | SENSOR | DF40_Plug_12 | 15 | MP3 | `unconnected-(J1-MP3-Pad15)` | `unconnected-(J1-MP3-Pad15)` | B, 13.445, 13.325 |
| J1 | SENSOR | DF40_Plug_12 | 16 | MP4 | `unconnected-(J1-MP4-Pad16)` | `unconnected-(J1-MP4-Pad16)` | B, 16.155, 13.325 |
| R1 | 10k | R0603 | 1 | 1 | `CS1` | `CS1` | F, 12.675, 7.550 |
| R1 | 10k | R0603 | 2 | 2 | `VS` | `VS` | F, 14.325, 7.550 |
| R2 | 4R7 | R0603 | 1 | 1 | `VS` | `VS` | F, 13.675, 19.250 |
| R2 | 4R7 | R0603 | 2 | 2 | `V3` | `V3` | F, 15.325, 19.250 |
| TP1 | GND | Probe | 1 | 1 | `GND` | `GND` | F, 11.000, 18.000 |
| TP2 | VS | Probe | 1 | 1 | `VS` | `VS` | F, 9.000, 18.000 |
| U1 | IIS3DWBTR | LGA14 | 1 | SDO | `MISO` | `MISO` | F, 9.237, 9.750 |
| U1 | IIS3DWBTR | LGA14 | 2 | RES | `GND` | `GND` | F, 9.237, 10.250 |
| U1 | IIS3DWBTR | LGA14 | 3 | RES | `GND` | `GND` | F, 9.237, 10.750 |
| U1 | IIS3DWBTR | LGA14 | 4 | INT1 | `INT1` | `INT1` | F, 9.237, 11.250 |
| U1 | IIS3DWBTR | LGA14 | 5 | VDDIO | `VS` | `VS` | F, 9.900, 11.412 |
| U1 | IIS3DWBTR | LGA14 | 6 | GND | `GND` | `GND` | F, 10.400, 11.412 |
| U1 | IIS3DWBTR | LGA14 | 7 | GND | `GND` | `GND` | F, 10.900, 11.412 |
| U1 | IIS3DWBTR | LGA14 | 8 | VDD | `VS` | `VS` | F, 11.562, 11.250 |
| U1 | IIS3DWBTR | LGA14 | 9 | INT2 | `INT2` | `INT2` | F, 11.562, 10.750 |
| U1 | IIS3DWBTR | LGA14 | 10 | RES | `unconnected-(U1-RES-Pad10)` | `unconnected-(U1-RES-Pad10)` | F, 11.562, 10.250 |
| U1 | IIS3DWBTR | LGA14 | 11 | RES | `unconnected-(U1-RES-Pad11)` | `unconnected-(U1-RES-Pad11)` | F, 11.562, 9.750 |
| U1 | IIS3DWBTR | LGA14 | 12 | CS | `CS1` | `CS1` | F, 10.900, 9.588 |
| U1 | IIS3DWBTR | LGA14 | 13 | SPC | `SCK` | `SCK` | F, 10.400, 9.588 |
| U1 | IIS3DWBTR | LGA14 | 14 | SDI | `MOSI` | `MOSI` | F, 9.900, 9.588 |
