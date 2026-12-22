## Line parameters (field solver vs closed form)

| Case | Z0 FD (Ohm) | eps_eff | tpd (ps/mm) | C' (pF/mm) | L' (nH/mm) | Hammerstad-Jensen Z0 | IPC-2141 Z0 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| outer_0.16 | 69.3 | 3.13 | 5.90 | 0.085 | 0.409 | 72.2 | 71.3 |
| outer_0.2 | 63.3 | 3.18 | 5.94 | 0.094 | 0.376 | 65.7 | 64.9 |
| outer_0.24 | 58.3 | 3.22 | 5.98 | 0.103 | 0.349 | 60.4 | 59.5 |
| in2_0.16 | 107.7 | 3.68 | 6.40 | 0.059 | 0.689 |  | 111.7 |
| in2_0.2 | 102.8 | 3.65 | 6.37 | 0.062 | 0.655 |  |  |
| bcu_far_0.16 | 127.3 | 2.80 | 5.59 | 0.044 | 0.711 |  |  |

## Coupled-line coefficients

| Geometry | mm | Cm/C | Lm/L | Kb (NEXT) | Kf/2 (FEXT per tpd/tr) | Cm' (pF/mm) |
| --- | --- | --- | --- | --- | --- | --- |
| outer, edge gap | 0.1 | 0.271 | 0.363 | 0.159 | -0.0459 | 0.0259 |
| outer, edge gap | 0.16 | 0.180 | 0.270 | 0.113 | -0.0448 | 0.0162 |
| outer, edge gap | 0.25 | 0.109 | 0.189 | 0.075 | -0.0401 | 0.0096 |
| outer, edge gap | 0.4 | 0.047 | 0.108 | 0.039 | -0.0304 | 0.0040 |
| outer, edge gap | 0.6 | 0.019 | 0.058 | 0.019 | -0.0197 | 0.0016 |
| In2, edge gap | 0.16 | 0.591 | 0.529 | 0.280 | 0.0311 | 0.0553 |
| In2, edge gap | 0.25 | 0.518 | 0.456 | 0.244 | 0.0312 | 0.0429 |
| In2, edge gap | 0.4 | 0.412 | 0.356 | 0.192 | 0.0278 | 0.0298 |
| In2, edge gap | 0.6 | 0.316 | 0.272 | 0.147 | 0.0218 | 0.0211 |
| In2/B.Cu, centre offset | 0.0 | 0.764 | 0.565 | 0.332 | 0.0997 | 0.0567 |
| In2/B.Cu, centre offset | 0.25 | 0.647 | 0.483 | 0.282 | 0.0819 | 0.0403 |
| In2/B.Cu, centre offset | 0.5 | 0.461 | 0.351 | 0.203 | 0.0552 | 0.0238 |

## Paths

| Path | Length (mm) | F / In2 / B (mm) | Vias | Via (x, y): nearest GND stitch, detour L, cavity noise | Solid ref. | Edge (mm) | Gap (mm) | Antipad (mm) | On In2 (mm) | Delay (ps) | Z0 range (Ohm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SCK: XIAO D8 to R6 | 8.52 | 8.5 / 0.0 / 0.0 | 0 | - | 100 % | 0.0 | 0.0 | 0.0 | 0.0 | 50.3 | [69.3, 69.3] |
| SCK: R6 to J1.7 | 32.52 | 9.3 / 0.0 / 23.2 | 2 | (15.0, 14.2) 2.31 mm, 1.14 nH, 30.3 mV; (31.3, 25.4) 1.6 mm, 0.98 nH, 26.2 mV | 59 % | 6.4 | 3.6 | 3.3 | 0.0 | 190.9 | [69.3, 127.3] |
| SCK: R6 to J2.9 (stub to front end) | 25.0 | 7.4 / 0.0 / 17.6 | 1 | (31.3, 25.4) 1.6 mm, 0.98 nH, 26.2 mV | 67 % | 5.2 | 1.4 | 1.6 | 0.0 | 147.1 | [69.3, 127.3] |
| SCK: J1.7 to IIS3DWB SPC | 12.02 | 2.2 / 0.0 / 9.9 | 1 | (11.5, 7.9) 1.8 mm, 1.03 nH, 27.5 mV | 62 % | 2.9 | 0.8 | 1.0 | 0.0 | 70.7 | [69.3, 127.3] |
| MOSI: XIAO D10 to R7 | 3.39 | 3.4 / 0.0 / 0.0 | 0 | - | 100 % | 0.0 | 0.0 | 0.0 | 0.0 | 20.0 | [69.3, 69.3] |
| MOSI: R7 to J1.3 | 37.41 | 9.0 / 5.6 / 22.9 | 2 | (39.4, 26.7) 6.53 mm, 1.57 nH, 41.8 mV; (18.0, 18.9) 3.4 mm, 1.3 nH, 34.5 mV | 58 % | 6.9 | 1.1 | 3.4 | 4.4 | 223.3 | [69.3, 127.3] |
| MOSI: R7 to J2.10 (stub) | 25.69 | 2.8 / 0.0 / 22.9 | 1 | (39.4, 26.7) 6.53 mm, 1.57 nH, 41.8 mV | 65 % | 6.2 | 1.1 | 1.7 | 0.0 | 151.3 | [69.3, 127.3] |
| MOSI: J1.3 to IIS3DWB SDI | 9.34 | 0.9 / 0.0 / 8.4 | 1 | (9.9, 8.7) 1.98 mm, 1.07 nH, 28.6 mV | 80 % | 0.9 | 0.0 | 1.0 | 0.0 | 55.2 | [69.3, 69.3] |
| MISO: IIS3DWB SDO to J1.5 | 10.97 | 2.2 / 0.0 / 8.8 | 1 | (9.9, 7.9) 2.5 mm, 1.17 nH, 31.1 mV | 62 % | 3.2 | 0.0 | 1.0 | 0.0 | 64.8 | [69.3, 69.3] |
| MISO: J1.5 to XIAO D9 | 29.76 | 7.2 / 4.9 / 17.7 | 2 | (15.5, 15.6) 0.82 mm, 0.71 nH, 18.9 mV; (34.1, 24.7) 2.86 mm, 1.23 nH, 32.7 mV | 60 % | 4.0 | 1.1 | 3.1 | 3.7 | 177.8 | [69.3, 127.3] |
| MISO: XIAO D9 to J2.11 (stub) | 22.44 | 4.8 / 0.0 / 17.7 | 1 | (34.1, 24.7) 2.86 mm, 1.23 nH, 32.7 mV | 74 % | 3.2 | 1.1 | 1.4 | 0.0 | 132.1 | [69.3, 127.3] |
| CS1: XIAO D3 to R8 | 5.24 | 5.2 / 0.0 / 0.0 | 0 | - | 100 % | 0.0 | 0.0 | 0.0 | 0.0 | 30.9 | [69.3, 69.3] |
| CS1: R8 to J1.9 | 35.73 | 8.1 / 0.0 / 27.7 | 2 | (14.9, 13.4) 2.73 mm, 1.21 nH, 32.1 mV; (37.3, 3.2) 8.1 mm, 1.66 nH, 44.2 mV | 70 % | 3.4 | 5.2 | 2.0 | 0.0 | 209.3 | [69.3, 127.3] |
| CS1: J1.9 to IIS3DWB CS | 8.01 | 0.8 / 0.0 / 7.2 | 1 | (11.5, 8.7) 1.71 mm, 1.01 nH, 27.0 mV | 44 % | 1.9 | 1.6 | 1.0 | 0.0 | 46.8 | [69.3, 127.3] |
| INT1: IIS3DWB to J1.11 | 7.23 | 6.4 / 0.0 / 0.8 | 1 | (12.6, 13.8) 1.0 mm, 0.79 nH, 21.0 mV | 86 % | 0.0 | 0.0 | 1.0 | 0.0 | 42.7 | [69.3, 69.3] |
| INT1: J1.11 to R14 (open bridge) | 28.55 | 3.3 / 0.0 / 25.2 | 2 | (36.0, 2.0) 6.91 mm, 1.59 nH, 42.4 mV; (15.0, 12.1) 3.11 mm, 1.26 nH, 33.6 mV | 76 % | 1.6 | 3.2 | 2.1 | 0.0 | 167.5 | [69.3, 127.3] |
| INT2: IIS3DWB to J1.8 | 10.61 | 2.6 / 7.1 / 0.9 | 2 | (15.3, 14.6) 0.8 mm, 0.7 nH, 18.5 mV; (12.3, 8.7) 0.92 mm, 0.76 nH, 20.1 mV | 23 % | 0.0 | 0.0 | 2.0 | 6.1 | 66.2 | [69.3, 107.7] |
| INT2: J1.8 to R34 (open bridge) | 23.61 | 2.9 / 0.0 / 20.7 | 2 | (32.7, 3.9) 3.57 mm, 1.32 nH, 35.1 mV; (18.2, 14.3) 0.78 mm, 0.69 nH, 18.3 mV | 61 % | 2.6 | 4.7 | 2.0 | 0.0 | 137.9 | [69.3, 127.3] |
| IRQ: XIAO D1 to R33 (track B) | 20.04 | 20.0 / 0.0 / 0.0 | 0 | - | 77 % | 4.7 | 0.0 | 0.0 | 0.0 | 118.3 | [69.3, 69.3] |
| DRDY: J2.5 to R15 (open bridge) | 28.6 | 0.9 / 0.0 / 27.7 | 1 | (39.1, 2.2) 9.95 mm, 1.75 nH, 46.4 mV | 66 % | 3.3 | 4.7 | 1.7 | 0.0 | 167.3 | [69.3, 127.3] |
| SDA: XIAO D4 to J2.3 | 28.95 | 2.3 / 26.7 / 0.0 | 1 | (36.6, 8.6) 8.2 mm, 1.66 nH, 44.3 mV | 6 % | 0.0 | 0.0 | 2.7 | 24.5 | 184.1 | [69.3, 107.7] |
| SDA: XIAO D4 to U2 | 16.83 | 3.1 / 13.7 / 0.0 | 2 | (26.9, 14.3) 3.05 mm, 1.25 nH, 33.4 mV; (36.6, 8.6) 8.2 mm, 1.66 nH, 44.3 mV | 11 % | 0.3 | 0.0 | 2.0 | 12.7 | 106.1 | [69.3, 107.7] |
| SDA: XIAO D4 to J1.4 | 32.34 | 3.0 / 29.4 / 0.0 | 2 | (17.2, 15.2) 1.46 mm, 0.95 nH, 25.2 mV; (36.6, 8.6) 8.2 mm, 1.66 nH, 44.3 mV | 7 % | 0.0 | 0.0 | 2.8 | 27.4 | 205.4 | [69.3, 107.7] |
| SCL: XIAO D5 to J2.4 | 19.04 | 2.4 / 0.0 / 16.6 | 1 | (33.9, 8.6) 5.88 mm, 1.53 nH, 40.6 mV | 70 % | 3.5 | 0.6 | 1.6 | 0.0 | 112.2 | [69.3, 127.3] |
| SCL: XIAO D5 to U2 | 15.26 | 4.0 / 0.0 / 11.3 | 2 | (33.9, 8.6) 5.88 mm, 1.53 nH, 40.6 mV; (26.9, 15.1) 3.41 mm, 1.3 nH, 34.6 mV | 76 % | 1.1 | 0.6 | 2.0 | 0.0 | 89.9 | [69.3, 127.3] |
| SCL: XIAO D5 to J1.6 | 27.38 | 6.1 / 3.4 / 17.9 | 4 | (33.9, 8.6) 5.88 mm, 1.53 nH, 40.6 mV; (20.1, 10.9) 1.07 mm, 0.82 nH, 21.7 mV; (15.5, 14.8) 1.61 mm, 0.99 nH, 26.3 mV; (17.6, 12.3) 1.5 mm, 0.96 nH, 25.5 mV | 55 % | 5.9 | 0.6 | 3.5 | 2.4 | 163.2 | [69.3, 127.3] |

### Gap stretches (adjacent plane missing under the track centre)

| Path | Layer | From to (board mm) | Length (mm) |
| --- | --- | --- | --- |
| SCK: R6 to J1.7 | B.Cu | (19.08, 19.18) to (18.6, 18.63) | 0.80 |
| SCK: R6 to J1.7 | B.Cu | (18.6, 17.86) to (18.83, 17.37) | 0.65 |
| SCK: R6 to J1.7 | B.Cu | (17.47, 14.67) to (15.58, 14.2) | 2.15 |
| SCK: R6 to J2.9 (stub to front end) | B.Cu | (19.08, 19.18) to (18.6, 18.63) | 0.80 |
| SCK: R6 to J2.9 (stub to front end) | B.Cu | (18.6, 17.86) to (18.83, 17.37) | 0.65 |
| SCK: J1.7 to IIS3DWB SPC | B.Cu | (14.48, 14.12) to (14.48, 14.12) | 0.05 |
| SCK: J1.7 to IIS3DWB SPC | B.Cu | (14.5, 13.42) to (14.5, 14.07) | 0.70 |
| MOSI: R7 to J1.3 | B.Cu | (32.36, 24.1) to (31.86, 24.1) | 0.55 |
| MOSI: R7 to J1.3 | B.Cu | (22.24, 16.9) to (21.75, 16.9) | 0.55 |
| MOSI: R7 to J2.10 (stub) | B.Cu | (32.36, 24.1) to (31.86, 24.1) | 0.55 |
| MOSI: R7 to J2.10 (stub) | B.Cu | (22.24, 16.9) to (21.75, 16.9) | 0.55 |
| MISO: J1.5 to XIAO D9 | B.Cu | (19.88, 18.68) to (19.88, 18.68) | 0.05 |
| MISO: J1.5 to XIAO D9 | B.Cu | (19.9, 19.17) to (19.9, 18.73) | 0.50 |
| MISO: J1.5 to XIAO D9 | B.Cu | (32.38, 24.7) to (31.82, 24.7) | 0.60 |
| MISO: XIAO D9 to J2.11 (stub) | B.Cu | (32.38, 24.7) to (31.82, 24.7) | 0.60 |
| MISO: XIAO D9 to J2.11 (stub) | B.Cu | (19.9, 19.17) to (19.88, 18.68) | 0.55 |
| CS1: R8 to J1.9 | B.Cu | (18.16, 9.44) to (15.47, 13.4) | 5.30 |
| CS1: J1.9 to IIS3DWB CS | B.Cu | (14.1, 13.04) to (14.1, 13.78) | 0.80 |
| CS1: J1.9 to IIS3DWB CS | B.Cu | (12.04, 9.24) to (12.57, 9.77) | 0.80 |
| INT1: J1.11 to R14 (open bridge) | B.Cu | (17.67, 9.43) to (15.41, 11.69) | 3.25 |
| INT2: J1.8 to R34 (open bridge) | B.Cu | (18.2, 11.12) to (18.2, 13.34) | 2.30 |
| INT2: J1.8 to R34 (open bridge) | B.Cu | (19.87, 9.43) to (18.22, 11.08) | 2.40 |
| DRDY: J2.5 to R15 (open bridge) | B.Cu | (18.6, 11.33) to (18.6, 13.38) | 2.10 |
| DRDY: J2.5 to R15 (open bridge) | B.Cu | (20.45, 9.45) to (18.62, 11.28) | 2.65 |
| SCL: XIAO D5 to J2.4 | B.Cu | (26.68, 13.72) to (26.33, 14.07) | 0.55 |
| SCL: XIAO D5 to U2 | B.Cu | (26.68, 13.72) to (26.33, 14.07) | 0.55 |
| SCL: XIAO D5 to J1.6 | B.Cu | (26.68, 13.72) to (26.33, 14.07) | 0.55 |

## Net totals

| Board | Net | Total (mm) | F / In2 / B (mm) | Vias | Solid / edge / gap / antipad / In2 (mm) | Trace C (pF) | Pads |
| --- | --- | --- | --- | --- | --- | --- | --- |
| carrier | SCK_IO | 8.95 | 8.9 / 0.0 / 0.0 | 0 | 8.9 / 0.0 / 0.0 / 0.0 / 0.0 | 0.76 | U1.9 R6.2 |
| carrier | SCK | 33.02 | 9.7 / 0.0 / 23.3 | 2 | 19.6 / 6.4 / 3.6 / 3.4 / 0.0 | 2.81 | TP1.1 J1.7 J2.9 R6.1 |
| carrier | MOSI_IO | 3.69 | 3.7 / 0.0 / 0.0 | 0 | 3.7 / 0.0 / 0.0 / 0.0 / 0.0 | 0.31 | R7.2 U1.11 |
| carrier | MOSI | 38.46 | 9.9 / 5.7 / 22.9 | 2 | 22.6 / 6.9 / 1.1 / 3.5 / 4.4 | 3.13 | R7.1 J1.3 J2.10 TP3.1 |
| carrier | MISO | 30.93 | 8.3 / 5.0 / 17.7 | 2 | 18.6 / 4.0 / 1.1 / 3.5 / 3.7 | 2.51 | J1.5 J2.11 TP2.1 U1.10 |
| carrier | CS1_IO | 5.24 | 5.2 / 0.0 / 0.0 | 0 | 5.2 / 0.0 / 0.0 / 0.0 / 0.0 | 0.45 | R8.2 U1.4 |
| carrier | CS1 | 42.0 | 9.1 / 0.0 / 32.9 | 3 | 28.1 / 5.2 / 5.2 / 3.5 / 0.0 | 3.58 | J1.9 R8.1 TP4.1 R10.2 |
| carrier | INT1 | 39.51 | 5.7 / 0.0 / 33.9 | 4 | 23.2 / 8.2 / 4.1 / 4.1 / 0.0 | 3.37 | TP12.1 R14.1 J1.11 |
| carrier | INT2 | 23.61 | 2.9 / 0.0 / 20.7 | 2 | 14.3 / 2.6 / 4.7 / 2.0 / 0.0 | 2.01 | J1.8 R34.1 |
| carrier | IRQ | 22.77 | 22.8 / 0.0 / 0.0 | 0 | 17.9 / 4.9 / 0.0 / 0.0 / 0.0 | 1.94 | R14.2 U1.2 R34.2 R15.2 R33.2 |
| carrier | DRDY | 28.6 | 0.9 / 0.0 / 27.7 | 1 | 18.8 / 3.3 / 4.7 / 1.7 / 0.0 | 2.44 | J2.5 R15.1 |
| carrier | SDA | 50.41 | 9.9 / 40.5 / 0.0 | 4 | 7.5 / 0.3 / 0.0 / 5.3 / 37.3 | 3.25 | R12.2 J1.4 J2.3 U1.5 U2.7 TP5.1 |
| carrier | SCL | 45.3 | 16.8 / 3.4 / 25.1 | 7 | 27.4 / 6.7 / 0.6 / 8.3 / 2.4 | 3.77 | R13.2 J1.6 J2.4 U1.6 U2.6 TP6.1 |
| carrier | V3 | 99.82 | 70.7 / 18.4 / 10.7 | 8 | 64.1 / 10.4 / 0.1 / 9.3 / 15.9 | 8.79 | U3.1 R11.2 R12.1 R13.1 C1.1 J1.1 J2.1 R32.1 U1.12 U2.8 R29.1 R10.1 R20.1 C7.1 TP10.1 C2.1 |
| vibration | SCK | 12.02 | 2.2 / 0.0 / 9.9 | 1 | 7.4 / 2.9 / 0.8 / 1.0 / 0.0 | 1.02 | U1.13 J1.7 |
| vibration | MOSI | 9.34 | 0.9 / 0.0 / 8.4 | 1 | 7.5 / 0.9 / 0.0 / 1.0 / 0.0 | 0.8 | U1.14 J1.3 |
| vibration | MISO | 10.97 | 2.2 / 0.0 / 8.8 | 1 | 6.8 / 3.2 / 0.0 / 1.0 / 0.0 | 0.93 | U1.1 J1.5 |
| vibration | CS1 | 9.96 | 2.8 / 0.0 / 7.2 | 1 | 4.4 / 2.3 / 1.7 / 1.5 / 0.0 | 0.85 | U1.12 R1.1 J1.9 |
| vibration | INT1 | 7.23 | 6.4 / 0.0 / 0.8 | 1 | 6.2 / 0.0 / 0.0 / 1.0 / 0.0 | 0.62 | U1.4 J1.11 |
| vibration | INT2 | 10.61 | 2.6 / 7.1 / 0.9 | 2 | 2.5 / 0.0 / 0.0 / 2.0 / 6.1 | 0.72 | U1.9 J1.8 |
| vibration | V3 | 4.58 | 1.1 / 0.0 / 3.5 | 1 | 3.6 / 0.0 / 0.0 / 1.0 / 0.0 | 0.43 | R2.2 J1.1 |
| vibration | VS | 25.16 | 25.2 / 0.0 / 0.0 | 0 | 22.4 / 2.8 / 0.0 / 0.0 / 0.0 | 2.58 | C3.1 C1.1 U1.5 U1.8 TP2.1 C2.1 R1.2 R2.1 |

## Crosstalk (aggressor edge 1 ns, pairs over 1 mm under 0.5 mm)

| Board | Layer | Pair | Coupled (mm) | Min gap | Median gap | Kb | Td (ps) | NEXT (% of swing) | FEXT (%) | Cm (pF) | Roles |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| carrier | B.Cu | DRDY / INT2 | 22.27 | 0.24 | 0.264 | 0.071 | 132.1 | 1.88 | 0.52 | 0.202 | fast/fast |
| carrier | B.Cu | CS1 / INT1 | 18.73 | 0.194 | 0.219 | 0.088 | 111.4 | 1.95 | 0.47 | 0.222 | fast/fast |
| carrier | B.Cu | MISO / SCK | 8.9 | 0.406 | 0.406 | 0.038 | 52.5 | 0.4 | 0.16 | 0.035 | fast/fast |
| carrier | In2/B broadside | V3 / V5 | 8.83 | 0.005 | 0.103 | 0.312 | 62.6 | 3.91 | 0.58 | 0.441 | supply/supply |
| carrier | In2/B broadside | CS2_S / V5 | 7.18 | 0.071 | 0.071 | 0.318 | 51.5 | 3.28 | 0.49 | 0.374 | slow/supply |
| carrier | B.Cu | SCK / V5 | 6.77 | 0.4 | 0.4 | 0.039 | 39.9 | 0.31 | 0.12 | 0.027 | fast/supply |
| carrier | In2/B broadside | DRDY / SDA | 6.68 | 0.0 | 0.025 | 0.327 | 48.7 | 3.19 | 0.48 | 0.368 | fast/slow |
| carrier | F.Cu | IRQ / STRAP | 5.86 | 0.24 | 0.325 | 0.057 | 34.7 | 0.39 | 0.12 | 0.04 | fast/slow |
| carrier | In2/B broadside | INT2 / SDA | 5.53 | 0.025 | 0.407 | 0.232 | 35.2 | 1.63 | 0.23 | 0.165 | fast/slow |
| carrier | F.Cu | SCK_IO / V3 | 5.19 | 0.22 | 0.232 | 0.082 | 30.8 | 0.51 | 0.13 | 0.057 | fast/supply |
| carrier | F.Cu | SDA / V3 | 5.04 | 0.315 | 0.42 | 0.037 | 29.7 | 0.22 | 0.09 | 0.019 | slow/supply |
| carrier | In2.Cu | CS2_S / V3 | 4.86 | 0.22 | 0.22 | 0.256 | 37.1 | 1.9 | 0.12 | 0.229 | slow/supply |
| carrier | B.Cu | MISO / MOSI | 4.25 | 0.44 | 0.44 | 0.035 | 25.1 | 0.17 | 0.07 | 0.015 | fast/fast |
| carrier | In2.Cu | MID_B / SDA | 4.15 | 0.44 | 0.44 | 0.183 | 28.9 | 1.06 | 0.08 | 0.116 | analog/slow |
| carrier | In2.Cu | SCL / SDA | 3.69 | 0.24 | 0.337 | 0.214 | 26.7 | 1.14 | 0.08 | 0.13 | slow/slow |
| carrier | F.Cu | RX / TX | 3.64 | 0.194 | 0.277 | 0.068 | 21.6 | 0.29 | 0.08 | 0.031 | fast/fast |
| carrier | F.Cu | ENC_RAW / SW_E | 3.39 | 0.44 | 0.44 | 0.035 | 20.0 | 0.14 | 0.06 | 0.012 | supply/supply |
| carrier | B.Cu | CS1 / INT2 | 3.01 | 0.24 | 0.406 | 0.038 | 17.7 | 0.13 | 0.05 | 0.012 | fast/fast |
| carrier | F.Cu | CS2 / V3 | 3.01 | 0.244 | 0.303 | 0.062 | 17.8 | 0.22 | 0.07 | 0.023 | slow/supply |
| carrier | F.Cu | SCL / SDA | 2.97 | 0.241 | 0.44 | 0.035 | 17.5 | 0.12 | 0.05 | 0.011 | slow/slow |
| carrier | B.Cu | CS2 / SCL | 2.95 | 0.406 | 0.406 | 0.038 | 17.4 | 0.13 | 0.05 | 0.012 | slow/slow |
| carrier | In2/B broadside | SCK / SDA | 2.84 | 0.004 | 0.262 | 0.279 | 19.0 | 1.06 | 0.15 | 0.112 | fast/slow |
| carrier | B.Cu | MID_B / V5 | 2.77 | 0.4 | 0.4 | 0.039 | 16.3 | 0.13 | 0.05 | 0.011 | analog/supply |
| carrier | B.Cu | CS1 / DRDY | 2.7 | 0.406 | 0.406 | 0.038 | 15.9 | 0.12 | 0.05 | 0.011 | fast/fast |
| carrier | F.Cu | TX / V3 | 2.69 | 0.22 | 0.263 | 0.071 | 16.0 | 0.23 | 0.06 | 0.024 | fast/supply |
| carrier | B.Cu | MISO / VMEAS | 2.56 | 0.406 | 0.406 | 0.038 | 15.1 | 0.11 | 0.05 | 0.01 | fast/supply |
| carrier | F.Cu | MISO / SCK | 2.46 | 0.24 | 0.24 | 0.079 | 14.6 | 0.23 | 0.06 | 0.025 | fast/fast |
| carrier | F.Cu | CS1 / SCK | 2.45 | 0.24 | 0.312 | 0.06 | 14.5 | 0.17 | 0.05 | 0.018 | fast/fast |
| carrier | F.Cu | PULSE_A / V3 | 2.4 | 0.32 | 0.405 | 0.038 | 14.1 | 0.11 | 0.04 | 0.01 | analog/supply |
| carrier | F.Cu | SCL / VMEAS | 2.28 | 0.194 | 0.282 | 0.067 | 13.5 | 0.18 | 0.05 | 0.019 | slow/supply |
| carrier | B.Cu | INT1 / V5 | 2.05 | 0.2 | 0.289 | 0.065 | 12.1 | 0.16 | 0.05 | 0.017 | fast/supply |
| carrier | In2/B broadside | MISO / MOSI | 1.98 | 0.025 | 0.318 | 0.261 | 13.0 | 0.68 | 0.1 | 0.071 | fast/fast |
| carrier | In2.Cu | MOSI / RPM_A | 1.95 | 0.44 | 0.44 | 0.183 | 13.6 | 0.5 | 0.04 | 0.055 | fast/fast |
| carrier | F.Cu | BASE_B / RPM_B | 1.85 | 0.206 | 0.333 | 0.055 | 10.9 | 0.12 | 0.04 | 0.012 | analog/fast |
| carrier | In2/B broadside | CS1 / MID_B | 1.78 | 0.011 | 0.246 | 0.283 | 12.0 | 0.68 | 0.1 | 0.072 | fast/analog |
| carrier | In2/B broadside | MOSI / SCK | 1.77 | 0.006 | 0.265 | 0.278 | 11.9 | 0.66 | 0.1 | 0.07 | fast/fast |
| carrier | In2/B broadside | CS2 / SDA | 1.75 | 0.003 | 0.288 | 0.27 | 11.6 | 0.63 | 0.09 | 0.066 | slow/slow |
| carrier | F.Cu | EN_M / SW_M | 1.73 | 0.335 | 0.382 | 0.043 | 10.2 | 0.09 | 0.03 | 0.008 | slow/supply |
| carrier | In2/B broadside | MID_B / V5 | 1.7 | 0.018 | 0.247 | 0.283 | 11.5 | 0.65 | 0.09 | 0.069 | analog/supply |
| carrier | In2/B broadside | MISO / SCK | 1.67 | 0.0 | 0.258 | 0.28 | 11.2 | 0.63 | 0.09 | 0.066 | fast/fast |
| carrier | F.Cu | MOSI / V3 | 1.62 | 0.221 | 0.456 | 0.033 | 9.5 | 0.06 | 0.03 | 0.005 | fast/supply |
| carrier | In2/B broadside | MOSI / VMEAS | 1.55 | 0.025 | 0.275 | 0.274 | 10.3 | 0.57 | 0.08 | 0.06 | fast/supply |
| carrier | F.Cu | MISO / MOSI | 1.45 | 0.24 | 0.259 | 0.072 | 8.6 | 0.12 | 0.03 | 0.013 | fast/fast |
| carrier | In2/B broadside | INT2 / MID_B | 1.43 | 0.002 | 0.25 | 0.282 | 9.6 | 0.54 | 0.08 | 0.058 | fast/analog |
| carrier | In2/B broadside | MID_B / V3 | 1.43 | 0.004 | 0.252 | 0.282 | 9.6 | 0.54 | 0.08 | 0.057 | analog/supply |
| carrier | In2/B broadside | SDA / TX | 1.43 | 0.003 | 0.251 | 0.282 | 9.6 | 0.54 | 0.08 | 0.058 | slow/fast |
| carrier | In2/B broadside | DRDY / MID_B | 1.42 | 0.004 | 0.251 | 0.282 | 9.6 | 0.54 | 0.08 | 0.057 | fast/analog |
| carrier | In2/B broadside | CS2 / RPM_A | 1.4 | 0.005 | 0.248 | 0.283 | 9.4 | 0.53 | 0.08 | 0.057 | slow/fast |
| carrier | In2/B broadside | INT1 / V3 | 1.4 | 0.013 | 0.248 | 0.283 | 9.4 | 0.53 | 0.08 | 0.057 | fast/supply |
| carrier | In2/B broadside | INT1 / MID_B | 1.4 | 0.014 | 0.247 | 0.283 | 9.4 | 0.53 | 0.08 | 0.057 | fast/analog |
| carrier | In2/B broadside | SCK / SCL | 1.4 | 0.015 | 0.248 | 0.283 | 9.4 | 0.53 | 0.08 | 0.057 | fast/slow |
| carrier | F.Cu | CS2 / INT1 | 1.25 | 0.44 | 0.44 | 0.035 | 7.4 | 0.05 | 0.02 | 0.004 | slow/fast |
| carrier | F.Cu | CS2_S / MOSI | 1.25 | 0.44 | 0.44 | 0.035 | 7.4 | 0.05 | 0.02 | 0.004 | slow/fast |
| carrier | F.Cu | INT1 / MID_B | 1.23 | 0.406 | 0.442 | 0.035 | 7.3 | 0.05 | 0.02 | 0.004 | fast/analog |
| carrier | In2.Cu | CS2_S / MOSI | 1.2 | 0.406 | 0.44 | 0.183 | 8.4 | 0.31 | 0.02 | 0.034 | slow/fast |
| carrier | F.Cu | CS1 / INT1 | 1.0 | 0.241 | 0.327 | 0.056 | 5.9 | 0.07 | 0.02 | 0.007 | fast/fast |
| carrier | In2/B broadside | MISO / SDA | 1.0 | 0.025 | 0.25 | 0.282 | 6.7 | 0.38 | 0.06 | 0.04 | fast/slow |
| carrier | In2/B broadside | MOSI / RPM_A | 1.0 | 0.025 | 0.25 | 0.282 | 6.7 | 0.38 | 0.06 | 0.04 | fast/fast |
| carrier | In2/B broadside | MOSI / SDA | 1.0 | 0.025 | 0.25 | 0.282 | 6.7 | 0.38 | 0.06 | 0.04 | fast/slow |
| carrier | In2/B broadside | SCL / SDA | 1.0 | 0.01 | 0.25 | 0.282 | 6.7 | 0.38 | 0.06 | 0.04 | slow/slow |
| vibration | B.Cu | MISO / MOSI | 10.41 | 0.194 | 0.317 | 0.058 | 61.6 | 0.72 | 0.22 | 0.074 | fast/fast |
| vibration | B.Cu | CS1 / SCK | 6.93 | 0.194 | 0.24 | 0.079 | 41.2 | 0.65 | 0.17 | 0.071 | fast/fast |
| vibration | F.Cu | INT1 / VS | 5.56 | 0.2 | 0.348 | 0.051 | 32.9 | 0.34 | 0.11 | 0.033 | fast/supply |
| vibration | F.Cu | CS1 / SCK | 3.21 | 0.34 | 0.406 | 0.038 | 18.9 | 0.14 | 0.06 | 0.013 | fast/fast |
| vibration | In2/B broadside | CS1 / INT2 | 3.07 | 0.009 | 0.265 | 0.278 | 20.6 | 1.14 | 0.17 | 0.121 | fast/fast |
| vibration | In2/B broadside | INT2 / SCK | 1.8 | 0.006 | 0.264 | 0.278 | 12.1 | 0.67 | 0.1 | 0.071 | fast/fast |
| vibration | F.Cu | INT2 / VS | 1.45 | 0.3 | 0.33 | 0.055 | 8.6 | 0.09 | 0.03 | 0.01 | fast/supply |
| vibration | F.Cu | MOSI / SCK | 1.25 | 0.34 | 0.341 | 0.053 | 7.4 | 0.08 | 0.03 | 0.008 | fast/fast |

## Speed-input victims (capacitive divider into the MID node)

| Board | Layer | Victim | Aggressor | Coupled (mm) | Median gap | Cm (pF) | Peak at MID (V) | tau (ns) | Step at BASE (mV) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| carrier | In2.Cu | MID_B | SDA | 4.15 | 0.44 | 0.116 | 0.237 | 8.1 | 1.91 |
| carrier | B.Cu | MID_B | V5 | 2.77 | 0.4 | 0.011 | 0.0 | 7.6 | 0.0 |
| carrier | F.Cu | PULSE_A | V3 | 2.4 | 0.405 | 0.01 | 0.0 | 7.6 | 0.0 |
| carrier | F.Cu | BASE_B | RPM_B | 1.85 | 0.333 | 0.012 | 0.026 | 7.6 | 0.2 |
| carrier | In2/B broadside | MID_B | CS1 | 1.78 | 0.246 | 0.072 | 0.151 | 7.9 | 1.19 |
| carrier | In2/B broadside | MID_B | V5 | 1.7 | 0.247 | 0.069 | 0.0 | 7.8 | 0.0 |
| carrier | In2/B broadside | MID_B | INT2 | 1.43 | 0.25 | 0.058 | 0.123 | 7.8 | 0.96 |
| carrier | In2/B broadside | MID_B | V3 | 1.43 | 0.252 | 0.057 | 0.0 | 7.8 | 0.0 |
| carrier | In2/B broadside | MID_B | DRDY | 1.42 | 0.251 | 0.057 | 0.121 | 7.8 | 0.94 |
| carrier | In2/B broadside | MID_B | INT1 | 1.4 | 0.247 | 0.057 | 0.121 | 7.8 | 0.94 |
| carrier | F.Cu | MID_B | INT1 | 1.23 | 0.442 | 0.004 | 0.009 | 7.5 | 0.07 |
| carrier | F.Cu | MID_B | RPM_A | 0.28 | 0.458 | 0.001 | 0.002 | 7.5 | 0.02 |
| carrier | In2.Cu | MID_B | V3 | 0.25 | 0.469 | 0.007 | 0.0 | 7.5 | 0.0 |

## Transient simulation

| Case | Rsrc (Ohm) | tr (ns) | Probe | Overshoot (V) | Ring-down after peak (V) | Ring-back margin above VIH (V) | t50 (ns) | t at VIH (ns) | 10-90 % (ns) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SCK_nom | 33.0 | 1.0 | ESP32-S3 pin | 0.01 | 0.009 | 0.816 | 0.459 | 1.237 | 2.29 |
| SCK_nom | 33.0 | 1.0 | XIAO pad | 0.024 | 0.027 | 0.963 | 0.519 | 1.015 | 2.174 |
| SCK_nom | 33.0 | 1.0 | J2.9 (stub end) | 0.036 | 0.024 | 0.966 | 0.857 | 1.237 | 1.458 |
| SCK_nom | 33.0 | 1.0 | IIS3DWB pin | 0.031 | 0.025 | 0.965 | 0.885 | 1.117 | 1.242 |
| SCK_fast | 16.5 | 0.5 | ESP32-S3 pin | 0.163 | 0.042 | 0.783 | 0.205 | 0.524 | 1.738 |
| SCK_fast | 16.5 | 0.5 | XIAO pad | 0.299 | 0.113 | 0.877 | 0.258 | 0.445 | 1.062 |
| SCK_fast | 16.5 | 0.5 | J2.9 (stub end) | 0.529 | 0.225 | 0.765 | 0.695 | 0.966 | 0.958 |
| SCK_fast | 16.5 | 0.5 | IIS3DWB pin | 0.813 | 0.229 | 0.761 | 0.735 | 0.871 | 0.652 |
| MOSI_nom | 33.0 | 1.0 | ESP32-S3 pin | 0.007 | 0.009 | 0.816 | 0.455 | 1.223 | 2.268 |
| MOSI_nom | 33.0 | 1.0 | XIAO pad | 0.021 | 0.02 | 0.97 | 0.515 | 1.015 | 2.188 |
| MOSI_nom | 33.0 | 1.0 | J2.10 (stub end) | 0.025 | 0.024 | 0.966 | 0.847 | 1.243 | 1.552 |
| MOSI_nom | 33.0 | 1.0 | IIS3DWB pin | 0.029 | 0.017 | 0.973 | 0.873 | 1.107 | 1.232 |
| MOSI_fast | 16.5 | 0.5 | ESP32-S3 pin | 0.17 | 0.052 | 0.773 | 0.203 | 0.518 | 1.736 |
| MOSI_fast | 16.5 | 0.5 | XIAO pad | 0.312 | 0.097 | 0.893 | 0.255 | 0.437 | 1.03 |
| MOSI_fast | 16.5 | 0.5 | J2.10 (stub end) | 0.509 | 0.171 | 0.819 | 0.688 | 0.951 | 1.006 |
| MOSI_fast | 16.5 | 0.5 | IIS3DWB pin | 0.822 | 0.194 | 0.796 | 0.73 | 0.869 | 0.648 |
| CS1_nom | 33.0 | 1.0 | ESP32-S3 pin | -0.02 | 0.023 | 0.802 | 0.341 | 1.105 | 2.118 |
| CS1_nom | 33.0 | 1.0 | XIAO pad | -0.018 | 0.025 | 0.965 | 0.423 | 0.765 | 1.914 |
| CS1_nom | 33.0 | 1.0 | R10.2 (stub end) | -0.029 | 0.042 | 0.948 | 0.749 | 1.239 | 1.87 |
| CS1_nom | 33.0 | 1.0 | IIS3DWB pin | -0.032 | 0.04 | 0.95 | 0.767 | 1.021 | 1.118 |
| CS1_fast | 16.5 | 0.5 | ESP32-S3 pin | 0.102 | 0.035 | 0.79 | 0.115 | 0.308 | 1.586 |
| CS1_fast | 16.5 | 0.5 | XIAO pad | 0.153 | 0.057 | 0.933 | 0.177 | 0.312 | 1.316 |
| CS1_fast | 16.5 | 0.5 | R10.2 (stub end) | 0.286 | 0.093 | 0.897 | 0.358 | 1.128 | 1.334 |
| CS1_fast | 16.5 | 0.5 | IIS3DWB pin | 0.541 | 0.137 | 0.853 | 0.68 | 0.793 | 0.54 |
| SCK_fast_nowio | 16.5 | 0.5 | ESP32-S3 pin | 0.161 | 0.05 | 0.775 | 0.111 | 0.297 | 1.552 |
| SCK_fast_nowio | 16.5 | 0.5 | XIAO pad | 0.184 | 0.072 | 0.918 | 0.164 | 0.313 | 1.22 |
| SCK_fast_nowio | 16.5 | 0.5 | J2.9 (stub end) | 0.542 | 0.17 | 0.82 | 0.611 | 0.921 | 0.95 |
| SCK_fast_nowio | 16.5 | 0.5 | IIS3DWB pin | 0.731 | 0.183 | 0.807 | 0.657 | 0.78 | 0.528 |
| MISO | 50.0 | 2.0 | IIS3DWB SDO pin | 0.004 | 0.005 | 0.985 | 0.882 | 1.422 | 3.178 |
| MISO | 50.0 | 2.0 | ESP32-S3 pin | 0.007 | 0.01 | 0.815 | 0.864 | 1.522 | 2.202 |
| MISO | 50.0 | 2.0 | J2.11 (stub end) | 0.008 | 0.008 | 0.982 | 0.876 | 1.374 | 2.766 |
| MISO | 50.0 | 2.0 | Wio-SX1262 pin | 0.006 | 0.01 | 0.98 | 0.838 | 1.386 | 2.1 |

## SPI read timing (master samples MISO half a period after the launching SCK edge)

| f (MHz) | Case | T/2 (ns) | SCK out | SCK flight | tv(SO) | MISO flight | ESP in | ESP setup | Used (ns) | Margin (ns) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | best | 500.0 | 0 | 1.12 | 50 | 1.52 | 0 | 0 | 52.64 | 447.36 |
| 1 | worst | 500.0 | 5 | 1.12 | 50 | 1.52 | 25 | 5 | 87.64 | 412.36 |
| 5 | best | 100.0 | 0 | 1.12 | 50 | 1.52 | 0 | 0 | 52.64 | 47.36 |
| 5 | worst | 100.0 | 5 | 1.12 | 50 | 1.52 | 25 | 5 | 87.64 | 12.36 |
| 8 | best | 62.5 | 0 | 1.12 | 50 | 1.52 | 0 | 0 | 52.64 | 9.86 |
| 8 | worst | 62.5 | 5 | 1.12 | 50 | 1.52 | 25 | 5 | 87.64 | -25.14 |
| 10 | best | 50.0 | 0 | 1.12 | 50 | 1.52 | 0 | 0 | 52.64 | -2.64 |
| 10 | worst | 50.0 | 5 | 1.12 | 50 | 1.52 | 25 | 5 | 87.64 | -37.64 |

fmax from the budget: best 9.5 MHz, worst 5.71 MHz

| f (MHz) | SDI setup margin (ns) | SDI hold margin (ns) | MOSI-SCK skew (ns) | CS-SCK skew (ns) |
| --- | --- | --- | --- | --- |
| 5 | 95.0 | 85.0 | -0.01 | -0.12 |
| 10 | 45.0 | 35.0 | -0.01 | -0.12 |

## Power

```
{
 "25C": {
  "carrier_V3": {
   "length": 38.25,
   "r_trace_mohm": 95.8,
   "vias": 4,
   "r_via_mohm": 4.76,
   "widths": [
    0.2
   ]
  },
  "vibration_V3": {
   "length": 4.58,
   "r_trace_mohm": 11.5,
   "vias": 1,
   "r_via_mohm": 1.19,
   "widths": [
    0.2
   ]
  },
  "VS_to_pin5": {
   "length": 12.61,
   "r_trace_mohm": 26.3,
   "vias": 0,
   "r_via_mohm": 0.0,
   "widths": [
    0.24
   ]
  },
  "VS_to_pin8": {
   "length": 9.88,
   "r_trace_mohm": 20.6,
   "vias": 0,
   "r_via_mohm": 0.0,
   "widths": [
    0.24
   ]
  },
  "r_df40_ohm": 0.09,
  "r_gnd_return_ohm": 0.047,
  "r_total_ohm": 4.977,
  "drop_typ_mV": 5.47,
  "drop_max_mV": 6.47,
  "drop_without_R2_max_mV": 0.36
 },
 "85C": {
  "carrier_V3": {
   "length": 38.25,
   "r_trace_mohm": 118.0,
   "vias": 4,
   "r_via_mohm": 5.87,
   "widths": [
    0.2
   ]
  },
  "vibration_V3": {
   "length": 4.58,
   "r_trace_mohm": 14.1,
   "vias": 1,
   "r_via_mohm": 1.47,
   "widths": [
    0.2
   ]
  },
  "VS_to_pin5": {
   "length": 12.61,
   "r_trace_mohm": 32.4,
   "vias": 0,
   "r_via_mohm": 0.0,
   "widths": [
    0.24
   ]
  },
  "VS_to_pin8": {
   "length": 9.88,
   "r_trace_mohm": 25.4,
   "vias": 0,
   "r_via_mohm": 0.0,
   "widths": [
    0.24
   ]
  },
  "r_df40_ohm": 0.09,
  "r_gnd_return_ohm": 0.0475,
  "r_total_ohm": 5.009,
  "drop_typ_mV": 5.51,
  "drop_max_mV": 6.51,
  "drop_without_R2_max_mV": 0.402
 }
}
```

```
{
 "carrier_V3_branches": {
  "J2.1 VLOG": {
   "length": 48.57,
   "r_trace_mohm": 121.7,
   "vias": 4,
   "r_via_mohm": 4.76,
   "widths": [
    0.2
   ]
  },
  "U3.1 VMEAS switch": {
   "length": 22.47,
   "r_trace_mohm": 56.3,
   "vias": 2,
   "r_via_mohm": 2.38,
   "widths": [
    0.2
   ]
  },
  "U2.8 expander": {
   "length": 21.98,
   "r_trace_mohm": 55.1,
   "vias": 0,
   "r_via_mohm": 0.0,
   "widths": [
    0.2
   ]
  },
  "R32 (V3 to speed sensor, DNP)": {
   "length": 46.45,
   "r_trace_mohm": 116.4,
   "vias": 4,
   "r_via_mohm": 4.76,
   "widths": [
    0.2
   ]
  }
 },
 "decoupling": {
  "C1->pin5": {
   "vs_track_mm": 1.81,
   "centre_distance_mm": 1.6,
   "cap_gnd_track_to_via_mm": 1.0,
   "ic_gnd_pin": "3",
   "ic_gnd_track_to_via_mm": 0.5,
   "via_to_via_over_plane_mm": 4.22,
   "cap_gnd_pad_to_gnd_via_mm": 0.98,
   "L_vs_track_nH": 0.63,
   "L_gnd_tracks_vias_nH": 0.81,
   "L_loop_nH": 2.05,
   "f_srf_100n_MHz": 11.1
  },
  "C2->pin8": {
   "vs_track_mm": 1.3,
   "centre_distance_mm": 1.6,
   "cap_gnd_track_to_via_mm": 1.0,
   "ic_gnd_pin": "3",
   "ic_gnd_track_to_via_mm": 0.5,
   "via_to_via_over_plane_mm": 5.32,
   "cap_gnd_pad_to_gnd_via_mm": 0.98,
   "L_vs_track_nH": 0.45,
   "L_gnd_tracks_vias_nH": 0.81,
   "L_loop_nH": 1.87,
   "f_srf_100n_MHz": 11.6
  },
  "C3->pin5": {
   "vs_track_mm": 11.29,
   "centre_distance_mm": 3.62,
   "cap_gnd_track_to_via_mm": 1.0,
   "ic_gnd_pin": "3",
   "ic_gnd_track_to_via_mm": 0.5,
   "via_to_via_over_plane_mm": 5.81,
   "cap_gnd_pad_to_gnd_via_mm": 1.0,
   "L_vs_track_nH": 3.94,
   "L_gnd_tracks_vias_nH": 0.81,
   "L_loop_nH": 5.35,
   "f_srf_100n_MHz": 6.9
  }
 },
 "df40": {
  "gnd_contacts": [
   "2",
   "12"
  ],
  "signal_to_nearest_gnd_mm": {
   "1 V3/V3": 3.08,
   "3 MOSI/MOSI": 3.11,
   "4 SDA/open": 0.4,
   "5 MISO/MISO": 3.18,
   "6 SCL/open": 0.8,
   "7 SCK/SCK": 3.18,
   "8 INT2/INT2": 0.8,
   "9 CS1/CS1": 3.11,
   "10 CS2_S/open": 0.4,
   "11 INT1/INT1": 3.08
  },
  "gnd_pad_to_gnd_via_mm": {
   "carrier J1.2": 0.88,
   "carrier J1.12": 1.26,
   "vibration J1.2": 0.86,
   "vibration J1.12": 0.86
  },
  "loop_L_est_nH": {
   "L_self_nH": 1.38,
   "M SCK-GND12 (0.8 mm row offset)": 0.328,
   "L_loop SCK-GND12 (0.8 mm row offset)": 2.1,
   "M adjacent 0.4 mm": 0.601,
   "L_loop adjacent 0.4 mm": 1.56,
   "M V3-GND2 across rows": 0.321,
   "L_loop V3-GND2 across rows": 2.12
  },
  "L_gnd_pair_nH": 0.99,
  "bounce_per_input_line_mV": 21.3,
  "bounce_3_lines_mV": 63.8,
  "bounce_miso_mV": 13.5
 },
 "i2c": {
  "SDA": {
   "C_trace_pF": 3.25,
   "C_vias_pF": 2.4,
   "C_pins_pF": 12.8,
   "C_total_pF": 18.4,
   "tr_30_70_ns": 73.5,
   "room_for_J2_card_pF_at_400kHz": 57.0
  },
  "SCL": {
   "C_trace_pF": 3.77,
   "C_vias_pF": 4.2,
   "C_pins_pF": 12.8,
   "C_total_pF": 20.8,
   "tr_30_70_ns": 82.7,
   "room_for_J2_card_pF_at_400kHz": 55.0
  }
 }
}
```

## Assumptions

| Name | Value |
| --- | --- |
| esp_rout_drv2_ohm | 32.999999999999986 |
| esp_rout_drv3_ohm | 16.499999999999993 |
| esp_tr_fast_ns | 0.5 |
| esp_tr_nom_ns | 1.0 |
| iis_rout_ohm | 50.0 |
| iis_tr_ns | 2.0 |
| iis_cin_pF | 4.0 |
| sx1262_cin_pF | 3.0 |
| xiao_internal_mm | 12.0 |
| xiao_z0 | 55.0 |
| wio_stub_mm | 20.0 |
| df40_L_nH | 1.2 |
| df40_C_pF | 0.15 |
| tht_pad_pF | 0.4 |
| smd_pad_pF | 0.1 |
| tp_pF | 0.2 |
| mask_er | 3.5 |
| esp_out_delay_ns | (0, 5) |
| esp_in_delay_ns | (0, 25) |
| esp_setup_ns | (0, 5) |
| mid_node_pF | 1.5 |
