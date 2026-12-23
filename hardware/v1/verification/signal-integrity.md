# V1 signal and power integrity from the routed layout

[Verification overview](README.md) · [SPICE simulations](spice.md) · [All tables](si/out/tables.md) · [Scripts](si/)

This page answers one question: do the copper tracks, planes and connectors of the V1 boards carry the SPI signals and the 3.3 V supply cleanly enough? It covers the F2 carrier and the [IIS3DWB vibration board](../vibration/vibration.kicad_pcb) that plugged into it through a DF40 connector. At the firmware default of 5 MHz the answer is yes, with 12 to 47 ns of read margin. At 10 MHz there is no guaranteed margin, and the sensor is the reason, not the layout.

> [!WARNING] Archived design
> The boards on this page were never built. [Carrier Rev A](../README.md) connects the sensor through an M8 cable. Use the [Rev A SPI and power estimates](README.md#spi-and-power-estimates) for current hardware. [What still applies to Rev A](#what-still-applies-to-rev-a) is listed below.

**Status:** calculated on 2026-12-21, checked against the saved results on 2026-12-22. Nothing on this page was measured.

## Results at a glance

"Computed" values follow from formulas and the board geometry. "Simulated" values come from a circuit model of the routed tracks. Both rest on [datasheet limits](#13-inputs-from-datasheets) and [assumptions](#14-assumptions-not-datasheet-values).

| Check | Result | Limit | Margin | Verdict |
| --- | --- | --- | --- | --- |
| [SPI read at 5 MHz](#4-spi-timing-budget), computed | 52.6 to 87.6 ns delay | 100 ns, half a clock period | +12.4 to +47.4 ns | Pass |
| [SPI read at 10 MHz](#4-spi-timing-budget), computed | 52.6 to 87.6 ns delay | 50 ns | −37.6 to −2.6 ns | Not guaranteed |
| [SPI write at 10 MHz](#4-spi-timing-budget), computed | Setup 50 ns, hold 50 ns | 5 ns and 15 ns | +45 and +35 ns | Pass |
| [Overshoot at the sensor](#3-impedance-edge-rates-termination-and-ringing), default drive, simulated | 31 mV above 3.3 V | 300 mV | 269 mV | Pass |
| Same, 40 mA drive and 0.5 ns edge, simulated | 0.82 V | 300 mV | −0.52 V | Fail, keep the default drive |
| [Ring-back](#3-impedance-edge-rates-termination-and-ringing) at the sensor, default drive, simulated | At least 0.95 V above V_IH | Must stay above V_IH | 0.95 V | Pass |
| [Crosstalk](#5-crosstalk) between fast digital tracks, computed | 2.0 % of the swing (64 mV), at most 130 mV without termination | 0.83 V noise margin | 0.70 V | Pass |
| [Crosstalk into the speed inputs](#5-crosstalk), computed | 1.9 mV at the transistor base | About 0.6 V | Large | Pass |
| [Supply drop to the sensor](#6-power-and-ground), computed | 6.5 mV at 1.3 mA | 1.2 V (3.3 V down to 2.1 V) | Large | Pass |
| [Ground bounce at the DF40](#6-power-and-ground), computed | 21 mV per line, 64 mV for three | 0.83 V noise margin | 0.77 V | Pass |
| [I²C rise time](#6-power-and-ground) without a load card, computed | 74 and 83 ns | 300 ns at 400 kHz | 55 pF left for a card | Pass |
| [Return paths](#2-routed-paths-and-reference-planes), computed | Gaps up to 5.3 mm, six vias 6 to 10 mm from GND | No limit in a datasheet | – | EMC risk, see [findings](#7-findings) |

The next figure compares the read margin with Rev A. Its routing and 30 cm cable cost 4.6 ns more. The highest clock with margin drops from 5.7 to 5.4 MHz under the pessimistic assumption, and from 9.5 to 8.7 MHz if the ESP32-S3 adds no delay.

![Computed SPI read margin over the clock for the archived DF40 design and for Rev A with a 30 cm cable. All cases have margin at 5 MHz and none at 10 MHz](si/figures/read-margin.svg)

## What still applies to Rev A

| Topic | Still valid | Changed on Rev A |
| --- | --- | --- |
| SPI clock | The sensor's 50 ns output delay and the ESP32-S3 input delay set the limit. 5 MHz remains the highest clock with margin in the worst case among 1, 5, 8 and 10 MHz | The cable adds delay: [+7.80 ns at 5 MHz](README.md#spi-and-power-estimates) instead of +12.4 ns |
| Drive strength | Keep the 20 mA default. A stronger, faster driver overshoots the sensor's input limit | Series resistors are 82 Ω instead of 22 Ω |
| Line parameters | Same stackup, so the [impedance table](#11-stackup-and-line-parameters) holds. The Rev A model reuses it | Rev A signals are 0.15 mm wide. The model uses the 0.16 mm values |
| Return paths | The rules: solid plane under fast tracks, a GND via beside each signal via | New routing. [In2 has two GND areas and 61 track segments](README.md#routing-and-return-paths), the farthest SPI via is 2.41 mm from a GND via |
| Paths, crosstalk pairs, supply drop, DF40, I²C to J2 | Nothing. These numbers belong to the old copper | New copper, no DF40, no load card connector |

Reference designators were reassigned. R6, U3 or J1 on this page are not the Rev A parts with those names.

## 1. Method

Three steps lead from the board files to the numbers. A KiCad script reads the copper geometry. A field solver computes the electrical properties of a track from its cross-section. A Python script combines both with the datasheet limits.

| Script | Task |
| --- | --- |
| [si/extract_boards.py](si/extract_boards.py) | Runs under the KiCad 8.0.9 Python. Loads both boards read-only and writes tracks, vias, pads, filled zones and the stackup to `si/out/boards.json` |
| [si/fieldsolve.py](si/fieldsolve.py) | 2D finite-difference solver for track cross-sections, plus the closed-form Hammerstad–Jensen and IPC-2141 formulas for comparison |
| [si/analyse.py](si/analyse.py) | Paths, reference planes, impedance, crosstalk, SPI simulation, timing budget, supply drop, decoupling and DF40 return path. Writes `si/out/results.json`, [si/out/tables.md](si/out/tables.md) and `si/figures/` |
| [si/read_margin.py](si/read_margin.py) | Draws the read margin of both designs from the saved results |
| [si/run.py](si/run.py) | Now models Rev A. It writes `si/out/rev-a.json` and leaves the results of this page alone |

To repeat the analysis from the saved geometry, run this from the repository root. It takes about a minute and needs no KiCad. On 2026-12-22 it reproduced the saved results exactly.

```powershell
.venv\Scripts\python.exe hardware/v1/verification/si/analyse.py
```

Add `--resolve` to repeat the field solutions. To extract the geometry again as well, run `si/run.py` in a checkout of `6eedee6`, the last revision before the Rev A conversion. The saved geometry matches the boards of that revision: all 501 carrier and 79 vibration board tracks are identical. The F2 carrier itself dates from commit `6e42893`.

Coordinates are board millimetres as in `pcb.py` (KiCad position minus 100, 80).

### 1.1 Stackup and line parameters

The stackup is the order and thickness of copper and insulation. Both boards use the one from [`pcb.py`](../tools/pcb.py) (`STACKUP`, also in the board files):

| Layer | Thickness |
| --- | --- |
| Mask | 10 µm |
| F.Cu | 35 µm |
| Prepreg | 0.2 mm, εr 4.5 |
| In1.Cu (GND) | 35 µm |
| Core | 1.04 mm |
| In2.Cu (GND) | 35 µm |
| Prepreg | 0.2 mm |
| B.Cu | 35 µm |
| Mask | 10 µm |

The board file gives no permittivity for the solder mask. The solver assumes εr 3.5.

The solver gives the capacitance per length with the real materials (C) and with air only (C₀). The other values follow: L = μ₀ε₀/C₀, Z₀ = √(L/C), t_pd = √(LC) and ε_eff = C/C₀. Z₀ is the impedance a fast edge sees on the track, t_pd its travel time per length. Losses are ignored. The grid is 5 to 20 µm.

| Case | Z₀ field solver | ε_eff | t_pd | C′ | L′ | Hammerstad–Jensen (no mask) | IPC-2141 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F.Cu/B.Cu over the adjacent plane, w 0.16 mm | 69.3 Ω | 3.13 | 5.90 ps/mm | 0.085 pF/mm | 0.41 nH/mm | 72.2 Ω | 71.3 Ω |
| same, w 0.20 mm (V3) | 63.3 Ω | 3.18 | 5.94 ps/mm | 0.094 pF/mm | 0.38 nH/mm | 65.7 Ω | 64.9 Ω |
| same, w 0.24 mm (VS, V5) | 58.3 Ω | 3.22 | 5.98 ps/mm | 0.103 pF/mm | 0.35 nH/mm | 60.4 Ω | 59.5 Ω |
| In2 track, w 0.16 mm (plane In1 1.04 mm away, no plane on the B.Cu side) | 107.7 Ω | 3.68 | 6.40 ps/mm | 0.059 pF/mm | 0.69 nH/mm | – | 111.7 Ω (embedded) |
| B.Cu over a gap in In2 (In1 1.275 mm away) | 127.3 Ω | 2.80 | 5.59 ps/mm | 0.044 pF/mm | 0.71 nH/mm | – | – |

The closed-form formulas, which ignore the solder mask, agree with the solver to about 4 %. The mask lowers Z₀ by about 1 to 3 Ω.

### 1.2 Reference-plane classes

The return current of a fast signal flows in the copper plane directly under the track. This plane is the reference plane. Where it is missing, the current detours, the impedance rises and the loop radiates more.

Each track is sampled every 0.05 mm. The reference plane is In1 for tracks on F.Cu and In2 for tracks on B.Cu, both h = 0.2 mm away. For In2 tracks it is In1 through the 1.04 mm core. Each sample gets one class:

| Class | Meaning |
| --- | --- |
| solid | GND plane under the centre and at ±(w/2 + 3h), where most of the return current flows |
| edge | Plane under the centre, but an edge or slot within 3h (0.6 mm) of the track |
| gap | Plane missing under the centre. The return current moves to the far plane or detours, and Z₀ rises to about 127 Ω |
| antipad | Plane missing only inside a via or hole clearance (Ø about 1 mm). Not counted as a gap |
| In2 | Track on In2, referenced to In1 1.04 mm away, Z₀ about 108 Ω |

![Top view of the archived carrier. Track colours show the reference plane: mostly solid ground, red gaps between J1 and J2, violet for tracks inside the In2 plane layer](si/figures/carrier-reference.svg)

The same view of the vibration board shows one In2 track cutting the plane near J1:

![Top view of the archived vibration board. The INT2 track on In2 cuts the plane, and SCK and CS1 cross the cut near J1](si/figures/vibration-reference.svg)

### 1.3 Inputs from datasheets

| Value | Source |
| --- | --- |
| IIS3DWB SPI: t_c(SPC) ≥ 100 ns, f ≤ 10 MHz, t_su(CS) 5 ns, t_h(CS) 20 ns, t_su(SI) 5 ns, t_h(SI) 15 ns, t_v(SO) ≤ 50 ns, t_h(SO) ≥ 5 ns, t_dis(SO) ≤ 50 ns. The table note says the values come from characterisation at 10 MHz and are not production-tested; thresholds are 0.3/0.7 V_DD_IO | [IIS3DWB datasheet DS12569 Rev 8, Table 5, page 8](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=8) |
| IIS3DWB I_DD 1.1 mA typ / 1.3 mA max. V_IH 0.7, V_IL 0.3 × V_DD_IO. V_OH ≥ V_DD_IO − 0.2 V at 4 mA (4 mA is the maximum drive) | [Table 4, page 6](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=6) |
| IIS3DWB V_in −0.3 to V_DD_IO + 0.3 V on any control pin | [Table 6, page 9](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=9) |
| 100 nF on VDD and VDD_IO "as near as possible" | [Section 7.1, page 24](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=24) |
| ESP32-S3 C_IN 2 pF. V_IH 0.75, V_IL 0.25 × VDD. I_OH 40 mA at V_OH ≥ 2.64 V and I_OL 28 mA at 0.495 V, both with PAD_DRIVER = 3 | [ESP32-S3 datasheet v2.2, Table 5-4, page 65](https://partsplanai.com/d/2d5a7cb7fd559d8d972bd88db32669c0196d23f22d7afaafb0f63d099b589a3f?page=65) |
| ESP32-S3 default drive strength 20 mA for all pins except GPIO17–20 | [same, page 18, note 5](https://partsplanai.com/d/2d5a7cb7fd559d8d972bd88db32669c0196d23f22d7afaafb0f63d099b589a3f?page=18) |
| ESP32-S3 GPIO-matrix inputs are synchronised to the APB clock in up to two optional stages (`GPIO_PINn_SYNC1/2_BYPASS`), up to 2 × 12.5 ns at 80 MHz | [ESP32-S3 TRM v1.8, section 6.4.2, pages 474–475 and register 6.18, page 507](https://partsplanai.com/d/4484bf8a69035ec42a731c58c64ada6fbd1f1618c5559409f134d9ea083f444f?page=474) |
| DF40 contact resistance ≤ 90 mΩ, 0.3 A per contact | [Hirose DF40 catalogue, Product Specifications, page 5](https://partsplanai.com/d/6fc195e61a343ba6c314f7c784e9eab8194818f87222903e8ff11493042c56e6?page=5) |
| ESP-IDF 6.0.2 on the ESP32-S3: no MISO sampling delay. `spi_ll_set_miso_delay()` and `spi_ll_master_set_rx_timing_mode()` are empty for this target, and sampling adjustments are documented for the ESP32 and ESP32-H2 only. CS hold is forced to at least one SPI clock | Local IDF `components/esp_hal_gpspi/esp32s3/include/hal/spi_ll.h`, `components/esp_driver_spi/src/gpspi/spi_master.c` (around line 564), `docs/en/api-reference/peripherals/spi_master.rst` |

The XIAO pads D8, D9 and D10 (GPIO 7, 8, 9) are not the direct SPI2 pins (IO_MUX) of the ESP32-S3. The bus therefore runs through the GPIO matrix, an internal switch that can add input delay. The firmware uses SPI mode 0, `input_delay_ns` 0, 5 MHz by default and 10 MHz at most ([`main/iis3dwb.hpp`](../../../main/iis3dwb.hpp), [`main/iis3dwb.cpp`](../../../main/iis3dwb.cpp)).

### 1.4 Assumptions (not datasheet values)

| Assumption | Value | Why |
| --- | --- | --- |
| ESP32-S3 output resistance | 33 Ω at the 20 mA default, 16.5 Ω at PAD_DRIVER 3 | (3.3 − 2.64) V / I_OH, linear in the drive setting |
| ESP32-S3 intrinsic edge (10–90 %) | 1 ns nominal, 0.5 ns fast | Not in the datasheet |
| IIS3DWB SDO output resistance / edge | ≤ 50 Ω / 2 ns | 0.2 V / 4 mA; the edge is not specified |
| IIS3DWB input capacitance | 4 pF | Not in the datasheet |
| XIAO module trace from the ESP32-S3 to the pad | 12 mm, 55 Ω | Module routing unknown |
| Wio-SX1262 branch on SCK/MOSI/MISO | 20 mm + 3 pF | The README says the bus is shared; length unknown |
| DF40 mated contact | 1.2 nH, 0.15 pF | Typical for a 0.4 mm board-to-board pair; Hirose gives no RF data in the catalogue |
| Via (0.6/0.3 mm, 1.6 mm, 1.0 mm antipad) | 0.6 pF | Johnson: C = 1.41 εr T D₁/(D₂ − D₁) in pF, lengths in inches |
| ESP32-S3 input delay through the GPIO matrix / output delay / register setup | 0–25 / 0–5 / 0–5 ns | 25 ns = both sync stages (TRM). The IDF uses 25 ns as the GPIO-matrix delay for the ESP32 (`gpio_caps.h`) and defines none for the S3 |
| Solder mask | εr 3.5 | Not in the board file |

## 2. Routed paths and reference planes

The table lists the shortest track path between two pads. "Gap" counts only stretches where the reference plane is missing under the track centre, outside via clearances.

Where a signal changes layers, its return current must cross between In1 and In2 as well. The nearest GND via or GND pin carries it. The via column gives:

- the via position and the distance to that GND via
- the extra inductance of the detour, L ≈ μ₀h/π · ln(d/r) with h = 1.04 mm and r = 0.15 mm
- the noise voltage between the planes during an edge, L · di/dt for a 27 mA wave rising in 1 ns

| Path | Length (mm) | F / In2 / B (mm) | Vias: GND stitch distance, detour L, noise | Solid | Gap (mm) | On In2 (mm) | Delay (ps) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SCK XIAO D8 → R6 | 8.5 | 8.5 / 0 / 0 | – | 100 % | 0 | 0 | 50 |
| SCK R6 → J1.7 | 32.5 | 9.3 / 0 / 23.2 | (15.0, 14.2) 2.3 mm, 1.1 nH, 30 mV; (31.3, 25.4) 1.6 mm, 1.0 nH, 26 mV | 59 % | 3.6 | 0 | 191 |
| SCK R6 → J2.9 (stub) | 25.0 | 7.4 / 0 / 17.6 | (31.3, 25.4) 1.6 mm | 67 % | 1.4 | 0 | 147 |
| SCK J1.7 → IIS3DWB SPC (vibration board) | 12.0 | 2.2 / 0 / 9.9 | (11.5, 7.9) 1.8 mm, 1.0 nH, 28 mV | 62 % | 0.8 | 0 | 71 |
| MOSI XIAO D10 → R7 | 3.4 | 3.4 / 0 / 0 | – | 100 % | 0 | 0 | 20 |
| MOSI R7 → J1.3 | 37.4 | 9.0 / 5.6 / 22.9 | (18.0, 18.9) 3.4 mm, 1.3 nH, 35 mV; (39.4, 26.7) 6.5 mm, 1.6 nH, 42 mV | 58 % | 1.1 | 4.4 | 223 |
| MOSI R7 → J2.10 (stub) | 25.7 | 2.8 / 0 / 22.9 | (39.4, 26.7) 6.5 mm | 65 % | 1.1 | 0 | 151 |
| MOSI J1.3 → IIS3DWB SDI | 9.3 | 0.9 / 0 / 8.4 | (9.9, 8.7) 2.0 mm, 1.1 nH, 29 mV | 80 % | 0 | 0 | 55 |
| MISO IIS3DWB SDO → J1.5 | 11.0 | 2.2 / 0 / 8.8 | (9.9, 7.9) 2.5 mm, 1.2 nH, 31 mV | 62 % | 0 | 0 | 65 |
| MISO J1.5 → XIAO D9 | 29.8 | 7.2 / 4.9 / 17.7 | (34.1, 24.7) 2.9 mm, 1.2 nH, 33 mV; (15.5, 15.6) 0.8 mm | 60 % | 1.1 | 3.7 | 178 |
| MISO XIAO D9 → J2.11 (stub) | 22.4 | 4.8 / 0 / 17.7 | (34.1, 24.7) 2.9 mm | 74 % | 1.1 | 0 | 132 |
| CS1 XIAO D3 → R8 | 5.2 | 5.2 / 0 / 0 | – | 100 % | 0 | 0 | 31 |
| CS1 R8 → J1.9 | 35.7 | 8.1 / 0 / 27.7 | (14.9, 13.4) 2.7 mm, 1.2 nH, 32 mV; (37.3, 3.2) 8.1 mm, 1.7 nH, 44 mV | 70 % | 5.2 | 0 | 209 |
| CS1 J1.9 → IIS3DWB CS | 8.0 | 0.8 / 0 / 7.2 | (11.5, 8.7) 1.7 mm | 44 % | 1.6 | 0 | 47 |
| INT1 IIS3DWB → J1.11 | 7.2 | 6.4 / 0 / 0.8 | (12.6, 13.8) 1.0 mm | 86 % | 0 | 0 | 43 |
| INT1 J1.11 → R14 (open bridge) | 28.6 | 3.3 / 0 / 25.2 | (36.0, 2.0) 6.9 mm, 1.6 nH, 42 mV; (15.0, 12.1) 3.1 mm | 76 % | 3.2 | 0 | 168 |
| INT2 IIS3DWB → J1.8 | 10.6 | 2.6 / 7.1 / 0.9 | (15.3, 14.6) 0.8 mm; (12.3, 8.7) 0.9 mm | 23 % | 0 | 6.1 | 66 |
| INT2 J1.8 → R34 (open bridge) | 23.6 | 2.9 / 0 / 20.7 | (18.2, 14.3) 0.8 mm; (32.7, 3.9) 3.6 mm | 61 % | 4.7 | 0 | 138 |
| IRQ XIAO D1 → R33 | 20.0 | 20.0 / 0 / 0 | – | 77 % | 0 | 0 | 118 |
| DRDY J2.5 → R15 (open bridge) | 28.6 | 0.9 / 0 / 27.7 | (39.1, 2.2) 10.0 mm, 1.8 nH, 46 mV | 66 % | 4.7 | 0 | 167 |
| SDA XIAO D4 → J1.4 | 32.3 | 3.0 / 29.4 / 0 | (17.2, 15.2) 1.5 mm; (36.6, 8.6) 8.2 mm, 1.7 nH | 7 % | 0 | 27.4 | 205 |
| SDA XIAO D4 → J2.3 | 29.0 | 2.3 / 26.7 / 0 | (36.6, 8.6) 8.2 mm | 6 % | 0 | 24.5 | 184 |
| SCL XIAO D5 → J1.6 | 27.4 | 6.1 / 3.4 / 17.9 | four vias, one at (33.9, 8.6) 5.9 mm | 55 % | 0.6 | 2.4 | 163 |
| SCL XIAO D5 → J2.4 | 19.0 | 2.4 / 0 / 16.6 | (33.9, 8.6) 5.9 mm | 70 % | 0.6 | 0 | 112 |

Complete SPI paths from the XIAO pad to the IIS3DWB pin. The delay includes 10 ps assumed for the DF40 contact:

| Signal | Board copper (mm) | Board delay | Plus XIAO module (assumed 12 mm) |
| --- | --- | --- | --- |
| SCK | 53.1 | 0.32 ns | 0.40 ns |
| MOSI | 50.1 | 0.31 ns | 0.39 ns |
| MISO | 40.7 | 0.25 ns | 0.33 ns |
| CS1 | 49.0 | 0.30 ns | 0.38 ns |

**Where the gaps are.** All long gaps on the carrier lie around J1 and J2, at x 14 to 21 mm and y 9 to 20 mm. There In2 carries tracks, and its ground area falls into narrow strips:

- `MID_B` runs on In2 along y = 9.7 mm from x = 26 to 13.8.
- `SDA` runs diagonally on In2 from (36.6, 8.6) to J1.
- `V3` runs on In2 under the J1 receptacle at x = 13.9, y 12.1 to 17.6.
- `CS2_S`, `SCL`, `MISO`, `MOSI` and `RPM_A` add short In2 pieces.

B.Cu tracks that cross this area lose their reference plane:

- CS1: 5.3 mm from (18.2, 9.4) to (15.5, 13.4)
- INT1: 3.3 mm from (17.7, 9.4) to (15.4, 11.7)
- INT2: 2.4 mm from (19.9, 9.4) to (18.2, 11.1) and 2.3 mm along x = 18.2
- DRDY: 2.7 mm from (20.5, 9.5) to (18.6, 11.3) and 2.1 mm along x = 18.6
- SCK: 2.2 mm from (17.5, 14.7) to (15.6, 14.2), plus 0.8 and 0.7 mm near (18.6 to 19.1, 17.4 to 19.2)

On the vibration board, the `INT2` track on In2 (7.1 mm) cuts the plane. SCK and CS1 cross it on B.Cu with gaps of 0.7 and 0.8 mm at (14.1 to 14.5, 13.0 to 14.1). CS1 has a second gap of 0.8 mm at (12.0, 9.2). [Full list of gaps](si/out/tables.md#gap-stretches-adjacent-plane-missing-under-the-track-centre)

**The planned V1.1 layout** would have removed this. With `PCB_V11_LAYOUT=1`, In2 carries no tracks and stays one GND area on both boards ([rework plan, package 4](../../../docs/todo/modular-sensor-pcb-v1.1.md#5-progress)). Rev A replaced that plan and again carries tracks on In2.

### 2.1 Net totals

| Board | Net | Total (mm) | F / In2 / B (mm) | Vias | Solid / edge / gap / antipad / In2 (mm) | Trace C (pF) |
| --- | --- | --- | --- | --- | --- | --- |
| carrier | SCK_IO | 9.0 | 8.9 / 0 / 0 | 0 | 9.0 / 0 / 0 / 0 / 0 | 0.76 |
| carrier | SCK | 33.0 | 9.7 / 0 / 23.3 | 2 | 19.6 / 6.4 / 3.6 / 3.4 / 0 | 2.81 |
| carrier | MOSI_IO | 3.7 | 3.7 / 0 / 0 | 0 | 3.7 / 0 / 0 / 0 / 0 | 0.31 |
| carrier | MOSI | 38.5 | 9.9 / 5.7 / 22.9 | 2 | 22.6 / 6.9 / 1.1 / 3.5 / 4.4 | 3.13 |
| carrier | MISO | 30.9 | 8.3 / 5.0 / 17.7 | 2 | 18.6 / 4.0 / 1.1 / 3.5 / 3.7 | 2.51 |
| carrier | CS1_IO | 5.2 | 5.2 / 0 / 0 | 0 | 5.2 / 0 / 0 / 0 / 0 | 0.45 |
| carrier | CS1 | 42.0 | 9.1 / 0 / 32.9 | 3 | 28.1 / 5.2 / 5.2 / 3.5 / 0 | 3.58 |
| carrier | INT1 | 39.5 | 5.7 / 0 / 33.9 | 4 | 23.2 / 8.2 / 4.1 / 4.1 / 0 | 3.37 |
| carrier | INT2 | 23.6 | 2.9 / 0 / 20.7 | 2 | 14.3 / 2.6 / 4.7 / 2.0 / 0 | 2.01 |
| carrier | DRDY | 28.6 | 0.9 / 0 / 27.7 | 1 | 18.8 / 3.3 / 4.7 / 1.7 / 0 | 2.44 |
| carrier | SDA | 50.4 | 9.9 / 40.5 / 0 | 4 | 7.5 / 0.3 / 0 / 5.3 / 37.3 | 3.25 |
| carrier | SCL | 45.3 | 16.8 / 3.4 / 25.1 | 7 | 27.4 / 6.7 / 0.6 / 8.3 / 2.4 | 3.77 |
| carrier | V3 | 99.8 | 70.7 / 18.4 / 10.7 | 8 | 64.1 / 10.4 / 0.1 / 9.3 / 15.9 | 8.79 |
| vibration | SCK | 12.0 | 2.2 / 0 / 9.9 | 1 | 7.4 / 2.9 / 0.8 / 1.0 / 0 | 1.02 |
| vibration | MOSI | 9.3 | 0.9 / 0 / 8.4 | 1 | 7.5 / 0.9 / 0 / 1.0 / 0 | 0.80 |
| vibration | MISO | 11.0 | 2.2 / 0 / 8.8 | 1 | 6.8 / 3.2 / 0 / 1.0 / 0 | 0.93 |
| vibration | CS1 | 10.0 | 2.8 / 0 / 7.2 | 1 | 4.4 / 2.3 / 1.7 / 1.5 / 0 | 0.85 |
| vibration | INT1 | 7.2 | 6.4 / 0 / 0.8 | 1 | 6.2 / 0 / 0 / 1.0 / 0 | 0.62 |
| vibration | INT2 | 10.6 | 2.6 / 7.1 / 0.9 | 2 | 2.5 / 0 / 0 / 2.0 / 6.1 | 0.72 |
| vibration | VS | 25.2 | 25.2 / 0 / 0 | 0 | 22.4 / 2.8 / 0 / 0 / 0 | 2.58 |

IRQ on the carrier (22.8 mm, F.Cu only) and V3 on the vibration board (4.6 mm) are in the [full table](si/out/tables.md#net-totals).

## 3. Impedance, edge rates, termination and ringing

**When does a track need termination?** A track behaves like a simple capacitor while its one-way delay stays below about a sixth of the edge time. Above that length, edges reflect at the ends and ring.

| Line | Edge time | Critical length | Actual length | Consequence |
| --- | --- | --- | --- | --- |
| SCK at the default drive | 1.24 ns (simulated at the sensor) | 35 mm | 53 mm plus module and Wio branch | Series resistor needed |
| SCK with a fast driver | 0.5 ns (assumed) | 14 mm | Same | Series resistor needed |
| MISO | 2 ns (assumed) | 56 mm | 41 mm | None needed |

The series resistors are present: R6 to R8, 22 Ω, 3.4 to 8.5 mm from the XIAO pads. Driver plus resistor give 55 Ω against a 69 Ω line. That is slightly below a perfect match and damps well. MISO is driven by the sensor with at most 50 Ω.

**Simulation model.** Every routed segment becomes a chain of 0.5 mm LC sections with its own Z₀ and t_pd. Segments over gaps get 127 Ω. The model also includes:

- vias at 0.6 pF each, and pads
- R6 to R8, and the pull-ups R1 and R10
- the DF40 contact
- the assumed XIAO track and Wio branch
- the pin capacitances

A linear ramp drives the net through the driver resistance. The time step is 2 ps. The model has no clamp diodes, so overshoot above the supply is an upper bound. It is linear, so the falling edge mirrors the rising edge.

Overshoot is how far the voltage passes 3.3 V. Ring-back is how far it falls again afterwards. If it fell below the input threshold V_IH, the sensor could count one clock edge twice.

| Case | Probe | Overshoot | Ring-back margin above V_IH | 50 % delay from the driver | 10–90 % |
| --- | --- | --- | --- | --- | --- |
| SCK, 33 Ω, 1 ns (default drive) | IIS3DWB SPC | 31 mV | 0.97 V | 0.89 ns | 1.24 ns |
| SCK, 33 Ω, 1 ns | J2.9 stub end | 36 mV | 0.97 V | 0.86 ns | 1.46 ns |
| MOSI, 33 Ω, 1 ns | IIS3DWB SDI | 29 mV | 0.97 V | 0.87 ns | 1.23 ns |
| CS1, 33 Ω, 1 ns | IIS3DWB CS | −32 mV (no overshoot) | 0.95 V | 0.77 ns | 1.12 ns |
| SCK, 16.5 Ω, 0.5 ns (PAD_DRIVER 3) | IIS3DWB SPC | 0.81 V | 0.76 V | 0.74 ns | 0.65 ns |
| SCK, same, without the Wio branch | IIS3DWB SPC | 0.73 V | 0.81 V | 0.66 ns | 0.53 ns |
| MOSI, 16.5 Ω, 0.5 ns | IIS3DWB SDI | 0.82 V | 0.80 V | 0.73 ns | 0.65 ns |
| CS1, 16.5 Ω, 0.5 ns | IIS3DWB CS | 0.54 V | 0.85 V | 0.68 ns | 0.54 ns |
| MISO, 50 Ω, 2 ns | ESP32-S3 pin | 7 mV | 0.82 V (V_IH 0.75 VDD) | 0.86 ns | 2.20 ns |
| MISO | J2.11 stub end | 8 mV | 0.98 V | 0.88 ns | 2.77 ns |

![Simulated SPI edges. At the default drive SCK rises cleanly. At 40 mA it passes the sensor's 3.6 V limit. MISO rises without ringing](si/figures/spi-waveforms.svg)

At the default drive every edge passes the threshold band once, without turning back. Ring-back at the sensor stays at least 0.95 V above V_IH, so double clocking is not a risk.

With the strongest driver and a 0.5 ns edge, the overshoot reaches 0.8 V. The sensor allows 0.3 V above V_DD_IO, so its input diodes would conduct on every edge. The firmware does not change the drive strength and keeps the 20 mA default.

## 4. SPI timing budget

**Reading is the critical direction.** In mode 0 the sensor puts each bit on SDO after the falling SCK edge. The ESP32-S3 samples it at the next rising edge, half a period later. All delays in between must fit into that half period:

> T/2 ≥ ESP32-S3 output delay + SCK flight + t_v(SO) + MISO flight + ESP32-S3 input delay + ESP32-S3 setup

t_v(SO) is the time the sensor needs to output a valid bit. ESP-IDF offers no later sampling point on this chip. The simulated flight times are:

- SCK 1.12 ns, from the ESP32-S3 pin at 50 % to the sensor pin at 0.7 V_DD_IO
- MISO 1.52 ns, from the 50 % point of the sensor's driver to the ESP32-S3 pin at 0.75 VDD. This counts the slower edge under load as part of the board delay

| Clock | T/2 | Board (SCK + MISO) | t_v(SO) max | ESP32-S3 delays | Margin, ESP32-S3 0 ns | Margin, ESP32-S3 5 + 25 + 5 ns |
| --- | --- | --- | --- | --- | --- | --- |
| 1 MHz | 500 ns | 2.6 ns | 50 ns | 0 to 35 ns | +447.4 ns | +412.4 ns |
| 5 MHz (default) | 100 ns | 2.6 ns | 50 ns | 0 to 35 ns | +47.4 ns | +12.4 ns |
| 8 MHz | 62.5 ns | 2.6 ns | 50 ns | 0 to 35 ns | +9.9 ns | −25.1 ns |
| 10 MHz (firmware maximum) | 50 ns | 2.6 ns | 50 ns | 0 to 35 ns | −2.6 ns | −37.6 ns |

The budget holds up to 9.5 MHz without ESP32-S3 delays and up to 5.7 MHz with the pessimistic ones. The layout contributes only 2.6 ns. No layout and no series resistor can give 10 MHz a guaranteed margin. Only a later sampling point in the ESP32-S3 could.

In practice 10 MHz can still work on a given board. The 50 ns are a maximum from characterisation, and a typical sensor is probably faster. `set_clock()` in the firmware reads known registers after every clock change. Above about 5.7 MHz this check is the only protection.

**Writing has ample margin.** The ESP32-S3 launches MOSI, CS and SCK together. The simulated skew, the difference in arrival time, is −0.01 ns for MOSI and −0.12 ns for CS against SCK:

| Clock | Setup margin (T/2 − skew − 5 ns) | Hold margin (T/2 − skew − 15 ns) |
| --- | --- | --- |
| 5 MHz | 95 ns | 85 ns |
| 10 MHz | 45 ns | 35 ns |

**CS timing** depends on the driver, not on the layout:

- **CS hold:** ESP-IDF keeps CS low for at least one SPI clock, 100 ns at 10 MHz. The sensor needs 20 ns.
- **CS setup:** with `cs_ena_pretrans` = 0, the first rising SCK edge should follow half a clock after CS, at least 50 ns. The sensor needs 5 ns. Not measured.
- **Data hold:** the sensor holds a bit for at least 5 ns after the falling edge. The sampling edge lies half a period earlier.
- **Bus release:** the sensor releases MISO within 50 ns of CS1 rising. Another device on the bus (Wio-SX1262, J2 card) must wait that long. ESP-IDF transactions are microseconds apart.

## 5. Crosstalk

Crosstalk is the voltage a switching track couples into its neighbour. The noise at the end near the driver is called NEXT, at the far end FEXT. The switching track is the aggressor, the other one the victim.

The script finds parallel runs with an edge gap under 0.5 mm on the same layer, and In2 tracks within 0.5 mm of the centre of a B.Cu track. The field solver gives the coupling at the median gap of each pair:

- near end: K_b = ¼(C_m/C + L_m/L)
- far end: K_f = ½(C_m/C − L_m/L)

| Geometry | Gap or offset | C_m/C | L_m/L | K_b |
| --- | --- | --- | --- | --- |
| F.Cu/B.Cu pair | 0.10 / 0.16 / 0.25 / 0.40 mm | 0.27 / 0.18 / 0.11 / 0.05 | 0.36 / 0.27 / 0.19 / 0.11 | 0.16 / 0.11 / 0.075 / 0.039 |
| In2 pair (plane 1.04 mm away) | 0.16 / 0.25 / 0.40 mm | 0.59 / 0.52 / 0.41 | 0.53 / 0.46 / 0.36 | 0.28 / 0.24 / 0.19 |
| In2 under B.Cu (broadside) | 0 / 0.25 / 0.5 mm | 0.76 / 0.65 / 0.46 | 0.57 / 0.48 / 0.35 | 0.33 / 0.28 / 0.20 |

The noise voltages follow with t_d, the delay of the coupled length, and a 1 ns aggressor edge (t_r):

- NEXT = K_b · min(1, 2t_d/t_r) · ΔV
- FEXT = |K_f| · t_d/t_r · ΔV

| Board | Layer | Pair | Coupled length | Median gap | NEXT | FEXT | Victim at risk? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| carrier | B.Cu | CS1 / INT1 | 18.7 mm | 0.22 mm | 2.0 % (64 mV) | 0.5 % | No: INT1 has no receiver (R14 open), CS1 margin about 1 V |
| carrier | B.Cu | DRDY / INT2 | 22.3 mm | 0.26 mm | 1.9 % | 0.5 % | No: both end at open bridges |
| carrier | B.Cu | MISO / SCK | 8.9 mm | 0.41 mm | 0.4 % | 0.2 % | No |
| carrier | In2/B.Cu | DRDY / SDA | 6.7 mm | 0.03 mm | 3.2 % | 0.5 % | No: slow I²C |
| carrier | In2/B.Cu | V3 / V5 | 8.8 mm | 0.10 mm | 3.9 % | 0.6 % | No: supplies |
| carrier | In2 | MID_B / SDA | 4.2 mm | 0.44 mm | 1.1 % | 0.1 % | See below |
| vibration | B.Cu | MISO / MOSI | 10.4 mm | 0.32 mm | 0.7 % | 0.2 % | No |
| vibration | B.Cu | CS1 / SCK | 6.9 mm | 0.24 mm | 0.7 % (21 mV on SCK) | 0.2 % | No |
| vibration | In2/B.Cu | CS1 / INT2 | 3.1 mm | 0.27 mm | 1.1 % | 0.2 % | No |
| vibration | F.Cu | INT1 / VS | 5.6 mm | 0.35 mm | 0.3 % | 0.1 % | No |

These figures assume a terminated victim. At an open receiver the noise can double, so 2 × 2 % = 130 mV is the bound for the worst pair of fast digital tracks. The noise margin of a low input is 0.83 V at the ESP32-S3 (0.25 × VDD) and 0.99 V at the IIS3DWB (0.3 × V_DD_IO). The bound uses at most 16 % of it. The larger values in the table, up to 3.9 %, hit supplies and the slow I²C bus. [All pairs over 1 mm](si/out/tables.md#crosstalk-aggressor-edge-1-ns-pairs-over-1-mm-under-05-mm)

**Speed inputs.** The `MID` nodes sit between the two 10 kΩ resistors in front of each speed input. They are high-impedance and pick up noise easily. The script treats them as a capacitive divider: V_peak = ΔV · C_m / (C_m + C_node), with 1.5 pF assumed for C_node. Most of the charge then ends up in the 100 pF capacitors C6 and C8.

| Victim | Aggressor | Layer | C_m | Peak at MID | Decay τ | Step at BASE after C8 |
| --- | --- | --- | --- | --- | --- | --- |
| MID_B | SDA | In2, 4.2 mm | 0.12 pF | 0.24 V | 8 ns | 1.9 mV |
| MID_B | CS1 | broadside, 1.8 mm | 0.07 pF | 0.15 V | 8 ns | 1.2 mV |
| MID_B | INT2, DRDY, INT1 | broadside, about 1.4 mm each | 0.06 pF | 0.12 V | 8 ns | 0.9 mV |
| BASE_B | RPM_B | F.Cu, 1.9 mm | 0.01 pF | 0.03 V | – | 0.2 mV |

The filter turns every glitch into less than 2 mV. The transistor switches near 0.6 V, so the V1 speed inputs were safe from crosstalk. The planned V1.1 rules (0.5 mm spacing, no In2 tracks) would have removed these pairs. The longest pairs left in the V1.1 test build of 2026-12-21 were digital: CS1/INT1 22.7 mm, DRDY/INT2 18.0 mm and INT1/INT2 11.6 mm on B.Cu.

## 6. Power and ground

**Supply drop (IR drop).** This is the voltage lost in the resistance of the supply path. The path to the IIS3DWB is:

1. XIAO 3V3 pad and carrier V3 track (38.3 mm, 0.2 mm wide, 4 vias)
2. DF40 contact 1
3. V3 track on the vibration board (4.6 mm, 1 via)
4. R2, 4.7 Ω
5. VS track (0.24 mm wide) to pins 5 (VDD_IO) and 8 (VDD)

The return runs through the planes and DF40 contacts 2 and 12. Copper resistance uses ρ = 1.72 × 10⁻⁸ Ω·m × (1 + 0.00393 (T − 20 °C)) at 35 µm thickness. The vias assume 25 µm plating.

| Element | 25 °C | 85 °C |
| --- | --- | --- |
| Carrier V3 track + vias | 96 + 5 mΩ | 118 + 6 mΩ |
| DF40 contact (catalogue maximum) | 90 mΩ | 90 mΩ |
| Vibration V3 track + via | 12 + 1 mΩ | 14 + 1 mΩ |
| R2 | 4.7 Ω | 4.7 Ω |
| VS track to pin 5 / pin 8 | 26 / 21 mΩ | 32 / 25 mΩ |
| GND return (two DF40 contacts in parallel + planes) | 47 mΩ | 48 mΩ |
| Total | 4.98 Ω | 5.01 Ω |
| Drop at 1.1 mA typ / 1.3 mA max | 5.5 / 6.5 mV | 5.5 / 6.5 mV |
| Drop without R2 at 1.3 mA | 0.36 mV | 0.40 mV |

R2 causes 94 % of the drop, on purpose. The sensor accepts V_DD down to 2.1 V and V_DD_IO down to 1.62 V, so the drop does not matter. The DF40 rating of 0.3 A is never approached.

Resistance from the XIAO pad to other V3 loads on the carrier, tracks and vias:

- J2 `VLOG`: 127 mΩ, 13 mV at 100 mA
- U3, the switch for `VMEAS`: 59 mΩ
- R32 to the speed sensor (not fitted): 121 mΩ

R2 with C1, C2 and C3 (1.2 µF) forms a low-pass filter between the 3.3 V rail and the sensor. Its corner is 28 kHz with nominal values. The [SPICE simulation](spice.md#vibration-board-supply-filter) gives 38 kHz because it reduces C3 to 0.7 µF for the DC voltage across it. The filter attenuates Wi-Fi and SPI noise above the corner and passes slower ripple, such as the envelope of Wi-Fi bursts.

**Decoupling on the vibration board.** Decoupling capacitors supply the short current pulses of the chip. The smaller the loop from capacitor to pin and back, the better they work.

| Capacitor → pin | VS track | Centre distance | Cap GND pad → GND via | IC GND pin → GND via | Via to via over In1 | Loop L (estimate) | Self-resonance with 100 nF |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C1 100 nF → pin 5 (VDD_IO) | 1.8 mm | 1.6 mm | 1.0 mm | 0.5 mm (pin 3) | 4.2 mm | 2.1 nH | 11 MHz |
| C2 100 nF → pin 8 (VDD) | 1.3 mm | 1.6 mm | 1.0 mm | 0.5 mm (pin 3) | 5.3 mm | 1.9 nH | 12 MHz |
| C3 1 µF → pin 5 | 11.3 mm | 3.6 mm | 1.0 mm | 0.5 mm | 5.8 mm | 5.4 nH | (bulk) |

The loop estimate adds:

- the VS track as a line over the plane, L′ from the solver
- the GND tracks
- two vias at 0.1 nH each (F.Cu to In1)
- 0.6 nH for a mounted 0603 capacitor (assumed)

The ground side closes through In1 between two vias 4 to 6 mm apart. This part was not solved and can add about 1 nH. C1 and C2 sit 1.6 mm from their pins. That fits the datasheet's request for "as near as possible" with 0603 parts. A loop of 2 to 3 nH is adequate for a sensor that draws 1.1 mA and samples at 26.7 kHz.

**Ground through the DF40.** Ground crosses between the boards only on contacts 2 and 12, both at the ends of the even row:

- The retention tabs (13 to 16) are unconnected.
- The M2.5 holes are not plated, so the spacers carry no ground.
- All five sensor signals (MOSI 3, MISO 5, SCK 7, CS1 9, INT1 11) sit in the odd row, 3.1 to 3.2 mm from the nearest GND contact.
- Of the contacts closer to GND (4, 6, 8, 10: SDA, SCL, INT2, CS2_S), the vibration board uses only INT2.

Both J1 GND pads have a GND via within 0.86 to 1.26 mm on both boards. The contacts are estimated as round wires with a 2 mm current path:

- self-inductance about 1.4 nH
- loop from signal to GND about 2.1 nH
- both GND contacts together about 1.0 nH

Ground bounce is the voltage this inductance creates when a line switches, so the two boards briefly disagree about 0 V:

- about 21 mV per switching input line (5 pF load, 1.24 ns edge)
- about 64 mV if SCK, MOSI and CS1 switched together. In mode 0 MOSI changes on the other SCK edge
- about 14 mV for an SDO edge into about 10 pF on the carrier

This is small against noise margins of 0.83 V and more. It is still the weakest return path of the assembly.

**I²C.** The rise time follows from the 4.7 kΩ pull-ups and the bus capacitance:

| Bus | Capacitance | Tracks / vias / pins | Rise time (30 to 70 %) | Room for a J2 card at 400 kHz |
| --- | --- | --- | --- | --- |
| SDA | 18.4 pF | 3.3 / 2.4 / 12.8 pF | 74 ns | about 57 pF |
| SCL | 20.8 pF | 3.8 / 4.2 / 12.8 pF | 83 ns | about 55 pF |

The pin value counts 10 pF for U2 on both lines. The TCA9536 datasheet allows 10 pF on SDA but only 5 pF on SCL, so SCL is up to 5 pF pessimistic.

## 7. Findings

These findings describe the archived boards. The remarks on V1.1 refer to a rework that Rev A replaced.

### Blocking

None. At 5 MHz no calculated effect stops the V1 boards from working.

### Should fix

1. **SPI reads above about 5.7 MHz are not covered by the worst case.** At 10 MHz there is no margin even without ESP32-S3 delays (−2.6 ns). The cause is the sensor's 50 ns output delay plus up to 25 ns in the GPIO matrix. The layout adds 2.6 ns. This finding also applies to Rev A.
   - Keep 5 MHz as the default.
   - Treat 6 to 10 MHz as "per board, verified by the register check", or limit `max_clock_hz`.
   - Measure the SDO delay and the sampling slack on a prototype at 8 and 10 MHz.
   - A different carrier does not help, because the XIAO pads cannot use the direct SPI2 pins.
2. **Tracks on In2 cut the carrier's ground plane around J1 and J2.** The worst is `MID_B` along y = 9.7 mm, together with `SDA` and `V3` under J1. SPI and interrupt tracks on B.Cu lose their reference there: CS1 for 5.2 mm, INT2 and DRDY 4.7 mm, SCK 3.6 mm, INT1 3.2 mm. Z₀ jumps from 69 to 127 Ω.
   - Timing: negligible. The jumps last at most 30 ps against edges of 0.5 ns and more, and the simulation includes them.
   - EMC: the main weakness of the layout. Return currents detour around the slots, next to the high-impedance speed nodes.
   - On the vibration board, the `INT2` track has the same effect for 0.7 to 0.8 mm under SCK and CS1.
   - The V1.1 rules fixed this with a solid In2 on both boards.
3. **Six signal vias are far from a GND via.** The return current must cross from In1 to In2 there:

   | Net | Via (x, y) | Nearest GND via or pin |
   | --- | --- | --- |
   | DRDY | (39.1, 2.2) | 10.0 mm |
   | SDA | (36.6, 8.6) | 8.2 mm |
   | CS1 | (37.3, 3.2) | 8.1 mm |
   | INT1 | (36.0, 2.0) | 6.9 mm |
   | MOSI | (39.4, 26.7) | 6.5 mm |
   | SCL | (33.9, 8.6) | 5.9 mm |

   Each detour adds 1.5 to 1.8 nH and about 41 to 46 mV of noise per edge between the planes. This is an EMC concern. The V1.1 test build of 2026-12-21 gave 56 of 59 carrier signal vias a GND via within about 2 mm. It missed SCK at (34.1, 25.5), MISO at (34.0, 24.7) and V5 at (36.5, 27.6).

### Note

4. **DF40 ground.** Only 2 of 12 contacts are GND, both 3.1 to 3.2 mm from every sensor signal. This works but is the weakest return path. Two improvements were open: connect the retention tabs 13 to 16 to GND if they touch metal on the plug (check the Hirose drawing), or give contact 6 or 8 to GND.
5. **Drive strength.** Keep the default of 20 mA (`GPIO_DRIVE_CAP_2`) or less on GPIO 4, 7 and 9. At 40 mA with a fast edge, SCK and MOSI overshoot by 0.8 V and exceed the sensor's limit of V_DD_IO + 0.3 V. The 22 Ω resistors were needed and correctly placed. MISO needs none.
6. **Stubs and the shared bus.** Stubs are side branches of a line.
   - SCK, MOSI and MISO branch to J2 (22 to 26 mm) and, on the XIAO, to the Wio-SX1262. With delays up to about 150 ps they stay below a sixth of the edge time, and the simulation shows no harm.
   - A J2 card with long wiring or a large load would change this.
   - INT1 (39.5 mm), INT2 and DRDY run to open solder bridges. They end nowhere, which is harmless for the signals.
7. **Power.** The supply drop to the IIS3DWB is 6.5 mV, 94 % of it in R2. C1 and C2 sit 1.6 mm from their pins with loops of about 2 nH. The V3 path to any carrier load is at most 0.13 Ω. Nothing to change.
8. **I²C.** The rise time is 74 to 83 ns without a load card, which leaves about 55 pF for J2 at 400 kHz.
9. **Speed inputs.** Crosstalk reaches 0.24 V at `MID_B` but less than 2 mV at the transistor base.

## 8. What the calculation cannot show

- **EMC.** Emission and immunity depend on currents around the slots, resonances between In1 and In2, the plastic enclosure, the J2 and J3 cables and the antenna. None of these is modelled. Findings 2 to 4 are EMC risks whose size only a measurement can show.
- **Real edges and pin capacitances.** The ESP32-S3 datasheet gives no output edge time. The IIS3DWB datasheet gives no input capacitance, no SDO edge time and no test load for t_v(SO). The simulated waveforms scale with the assumed values.
- **ESP32-S3 internal timing.** It was not checked whether the synchronisation stages (`GPIO_PINn_SYNC1/2_BYPASS`) are active for GPIO 8. The setup and output delays are not specified. The budget brackets all of them with 0 to 35 ns and assumes standard mode 0 sampling.
- **XIAO and Wio-SX1262 routing.** The track lengths on both modules are assumed.
- **Connector fields.** The DF40 contact is a lumped estimate of 1.2 nH and 0.15 pF. The Hirose catalogue gives no high-speed data.
- **Clamping and real drivers.** The model is linear. Overshoot is an upper bound, and currents through the input diodes are not computed.
- **Temperature and process spread.** They affect t_v(SO), drive strength and thresholds. The sensor's SPI limits come from characterisation and are not tested in production.
- **Other boards.** V1.1 was never committed as a board. For Rev A, see the [separate estimate](README.md#spi-and-power-estimates).

**Related pages:** [Verification overview](README.md) · [SPICE simulations of the same boards](spice.md) · [Wiring](wiring.md) · [V1.1 rework plan](../../../docs/todo/modular-sensor-pcb-v1.1.md)
