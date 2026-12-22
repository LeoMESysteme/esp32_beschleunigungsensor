# V1 signal and power integrity from the routed layout

> **Archived DF40 design.** The calculations below describe the internal daughterboard. For the external M8 connection, use the [Rev A SPI and power estimates](README.md#spi-and-power-estimates). The conservative read margin at 5 MHz is +7.80 ns in the 30 cm cable model.

**Scope:** area C of the V1 verification, signal and power integrity of the committed V1 boards: the earlier F2 carrier and the [vibration board](../vibration/vibration.kicad_pcb) on `main` (19d1b95), rerun on the same day after the carrier got the F2 outline and was routed again (working tree, not committed). Only MOSI, SCK and IRQ on the carrier changed, by at most 5 mm of track; no conclusion changed. The pinout review and the SPICE simulation of the circuits are separate parts. **Status:** calculation, 2026-12-21. Nothing was built or measured.

**Result in one paragraph.** The layout carries the SPI bus at the firmware default of 5 MHz with margin: +47 ns read margin if the ESP32-S3 adds no input delay, +12 ns with the pessimistic 25 ns GPIO-matrix synchronisation. Simulated overshoot at the IIS3DWB pins is 31 mV, and crosstalk stays at or below 2 % of the swing. At 10 MHz the read path has no guaranteed margin, and the layout is not the cause: the IIS3DWB's maximum SDO valid time of 50 ns alone fills the 50 ns half period, and the board adds only 2.6 ns. Power integrity is uncritical: the supply drop to the IIS3DWB is 6.5 mV, and 94 % of it is the intended 4.7 Ω filter resistor. The layout weaknesses are return-path problems that matter for EMC more than for timing:
- In2 tracks cut the carrier's In2 plane.
- Some signal vias are 6–10 mm from the nearest GND via.
- Only two GND contacts cross the DF40, both 3.1 mm from the sensor signals.

The V1.1 layout rules remove the first problem and most of the second.

[Findings](#7-findings) · [What the calculation cannot show](#8-what-the-calculation-cannot-show) · [Scripts](si/)

## 1. Method

To reproduce the DF40 analysis, run the following command in a checkout of `6eedee6`, the last revision before the Rev A conversion. In the current checkout the same command models the M8 harness. Add `--resolve` to repeat the field solutions.

```powershell
.venv\Scripts\python.exe hardware/v1/verification/si/run.py
```

| Script at `6eedee6` | Task |
| --- | --- |
| [si/extract_boards.py](si/extract_boards.py) | Runs under the KiCad 8.0.9 Python. It loads both boards with `pcbnew.LoadBoard`, never saves them, and writes tracks, vias, pads, filled zones and the stackup to `si/out/boards.json` |
| [si/fieldsolve.py](si/fieldsolve.py) | 2D finite-difference Laplace solver for trace cross-sections, plus the closed-form Hammerstad–Jensen and IPC-2141 formulas for comparison |
| [si/analyse.py](si/analyse.py) | Net graphs and paths, reference plane under each 0.05 mm of track, impedance and delay, crosstalk extraction, an LC-ladder transient model of the SPI nets, the SPI timing budget, IR drop, decoupling loops and the DF40 return path. Writes `si/out/results.json`, [si/out/tables.md](si/out/tables.md) (all tables, including the ones shortened here) and `si/figures/` |
| [si/run.py](si/run.py) | Runs both steps |

Coordinates in this report are board millimetres as in `pcb.py` (KiCad position minus 100, 80).

### 1.1 Stackup and line parameters

Both boards use the stackup from [`pcb.py`](../tools/pcb.py) (`STACKUP`, also in the board files):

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

The board file gives no solder mask permittivity. The solver assumes εr 3.5.

The field solver gives, per unit length, C and C₀ (C₀ with all dielectric replaced by air). From them it derives L = μ₀ε₀C₀⁻¹, Z₀ = √(L/C), t_pd = √(LC) and ε_eff = C/C₀. These are quasi-TEM and lossless; the grid is 5–20 µm.

| Case | Z₀ field solver | ε_eff | t_pd | C′ | L′ | Hammerstad–Jensen (no mask) | IPC-2141 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F.Cu/B.Cu over the adjacent plane, w 0.16 mm | 69.3 Ω | 3.13 | 5.90 ps/mm | 0.085 pF/mm | 0.41 nH/mm | 72.2 Ω | 71.3 Ω |
| same, w 0.20 mm (V3) | 63.3 Ω | 3.18 | 5.94 ps/mm | 0.094 pF/mm | 0.38 nH/mm | 65.7 Ω | 64.9 Ω |
| same, w 0.24 mm (VS, V5) | 58.3 Ω | 3.22 | 5.98 ps/mm | 0.103 pF/mm | 0.35 nH/mm | 60.4 Ω | 59.5 Ω |
| In2 track, w 0.16 mm (plane In1 1.04 mm away, no plane on the B.Cu side) | 107.7 Ω | 3.68 | 6.40 ps/mm | 0.059 pF/mm | 0.69 nH/mm | — | 111.7 Ω (embedded) |
| B.Cu over a gap in In2 (In1 1.275 mm away) | 127.3 Ω | 2.80 | 5.59 ps/mm | 0.044 pF/mm | 0.71 nH/mm | — | — |

The solder mask lowers Z₀ by about 2–3 Ω compared with the uncoated closed forms, which agree with the solver to within 4 %.

### 1.2 Reference-plane classes

Each track is sampled every 0.05 mm. The adjacent plane is In1 for F.Cu and In2 for B.Cu (h = 0.2 mm). For In2 tracks it is In1 through the 1.04 mm core. Each sample gets one class:

| Class | Meaning |
| --- | --- |
| solid | Adjacent GND plane under the centre and at ±(w/2 + 3h), where most of the return current flows |
| edge | Plane under the centre, but a plane edge or slot within 3h |
| gap | Adjacent plane missing under the centre. The return current moves to the far plane or detours, and Z₀ rises to about 127 Ω |
| antipad | Plane missing only inside a via or hole clearance (Ø about 1 mm). Not counted as a gap |
| In2 | Track on In2, referenced to In1 1.04 mm away, Z₀ about 108 Ω |

[Figure: carrier](si/figures/carrier-reference.svg) · [Figure: vibration board](si/figures/vibration-reference.svg)

![Reference plane under the carrier's SPI, interrupt and I²C tracks](si/figures/carrier-reference.svg)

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
| ESP-IDF 6.0.2 on the ESP32-S3: no MISO sampling delay. `spi_ll_set_miso_delay()` and `spi_ll_master_set_rx_timing_mode()` are empty for this target, and timing tuning is documented for the ESP32 and ESP32-H2 only. CS hold is forced to at least one SPI clock | Local IDF `components/esp_hal_gpspi/esp32s3/include/hal/spi_ll.h`, `components/esp_driver_spi/src/gpspi/spi_master.c` (around line 564), `docs/en/api-reference/peripherals/spi_master.rst` |

The XIAO D8/D9/D10 pins (GPIO 7, 8, 9) are not the SPI2 IO_MUX pins, so the bus runs through the GPIO matrix. The firmware uses SPI mode 0, `input_delay_ns` 0, a 5 MHz default and a 10 MHz maximum ([`main/iis3dwb.hpp`](../../../main/iis3dwb.hpp), [`main/iis3dwb.cpp`](../../../main/iis3dwb.cpp)).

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
| Via (0.6/0.3 mm, 1.6 mm, 1.0 mm antipad) | 0.6 pF | Johnson: C = 1.41 εr T D₁/(D₂ − D₁) |
| ESP32-S3 input delay through the GPIO matrix / output delay / register setup | 0–25 / 0–5 / 0–5 ns | 25 ns = both sync stages (TRM). The IDF uses 25 ns as the GPIO-matrix delay for the ESP32 (`gpio_caps.h`) and defines none for the S3 |
| Solder mask | εr 3.5 | Not in the board file |

## 2. Routed paths and reference planes

The table lists segment paths between pads, found with Dijkstra on the track graph. "Gap" counts only stretches where the adjacent plane is missing under the track centre outside via clearances. The via column gives the via position, the distance to the nearest GND via or GND through-hole pin, the return detour inductance through the In1/In2 cavity, L ≈ μ₀h/π · ln(d/r) with h = 1.04 mm and r = 0.15 mm, and the cavity noise during an edge, L · di/dt for a 27 mA wave rising in 1 ns.

| Path | Length (mm) | F / In2 / B (mm) | Vias: GND stitch distance, detour L, noise | Solid | Gap (mm) | On In2 (mm) | Delay (ps) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **SCK** XIAO D8 → R6 | 8.5 | 8.5 / 0 / 0 | – | 100 % | 0 | 0 | 50 |
| SCK R6 → J1.7 | 32.5 | 9.3 / 0 / 23.2 | (15.0, 14.2) 2.3 mm, 1.1 nH, 30 mV; (31.3, 25.4) 1.6 mm, 1.0 nH, 26 mV | 59 % | 3.6 | 0 | 191 |
| SCK R6 → J2.9 (stub) | 25.0 | 7.4 / 0 / 17.6 | (31.3, 25.4) 1.6 mm | 67 % | 1.4 | 0 | 147 |
| SCK J1.7 → IIS3DWB SPC (vibration board) | 12.0 | 2.2 / 0 / 9.9 | (11.5, 7.9) 1.8 mm, 1.0 nH, 28 mV | 62 % | 0.8 | 0 | 71 |
| **MOSI** XIAO D10 → R7 | 3.4 | 3.4 / 0 / 0 | – | 100 % | 0 | 0 | 20 |
| MOSI R7 → J1.3 | 37.4 | 9.0 / 5.6 / 22.9 | (18.0, 18.9) 3.4 mm, 1.3 nH, 35 mV; **(39.4, 26.7) 6.5 mm, 1.6 nH, 42 mV** | 58 % | 2.3 | 4.4 | 223 |
| MOSI R7 → J2.10 (stub) | 25.7 | 2.8 / 0 / 22.9 | (39.4, 26.7) 6.5 mm | 65 % | 1.1 | 0 | 151 |
| MOSI J1.3 → IIS3DWB SDI | 9.3 | 0.9 / 0 / 8.4 | (9.9, 8.7) 2.0 mm, 1.1 nH, 29 mV | 80 % | 0 | 0 | 55 |
| **MISO** IIS3DWB SDO → J1.5 | 11.0 | 2.2 / 0 / 8.8 | (9.9, 7.9) 2.5 mm, 1.2 nH, 31 mV | 62 % | 0 | 0 | 65 |
| MISO J1.5 → XIAO D9 | 29.8 | 7.2 / 4.9 / 17.7 | (34.1, 24.7) 2.9 mm, 1.2 nH, 33 mV; (15.5, 15.6) 0.8 mm | 60 % | 2.3 | 3.7 | 178 |
| MISO XIAO D9 → J2.11 (stub) | 22.4 | 4.8 / 0 / 17.7 | (34.1, 24.7) 2.9 mm | 74 % | 1.1 | 0 | 132 |
| **CS1** XIAO D3 → R8 | 5.2 | 5.2 / 0 / 0 | – | 100 % | 0 | 0 | 31 |
| CS1 R8 → J1.9 | 35.7 | 8.1 / 0 / 27.7 | (14.9, 13.4) 2.7 mm, 1.2 nH, 32 mV; **(37.3, 3.2) 8.1 mm, 1.7 nH, 44 mV** | 70 % | **5.2** | 0 | 209 |
| CS1 J1.9 → IIS3DWB CS | 8.0 | 0.8 / 0 / 7.2 | (11.5, 8.7) 1.7 mm | 44 % | 1.6 | 0 | 47 |
| **INT1** IIS3DWB → J1.11 | 7.2 | 6.4 / 0 / 0.8 | (12.6, 13.8) 1.0 mm | 86 % | 0 | 0 | 43 |
| INT1 J1.11 → R14 (open bridge) | 28.6 | 3.3 / 0 / 25.2 | **(36.0, 2.0) 6.9 mm, 1.6 nH, 42 mV**; (15.0, 12.1) 3.1 mm | 76 % | 3.2 | 0 | 168 |
| **INT2** IIS3DWB → J1.8 | 10.6 | 2.6 / 7.1 / 0.9 | (15.3, 14.6) 0.8 mm; (12.3, 8.7) 0.9 mm | 23 % | 1.0 | 6.1 | 66 |
| INT2 J1.8 → R34 (open bridge) | 23.6 | 2.9 / 0 / 20.7 | (18.2, 14.3) 0.8 mm; (32.7, 3.9) 3.6 mm | 61 % | 4.7 | 0 | 138 |
| **IRQ** XIAO D1 → R33 | 20.0 | 20.0 / 0 / 0 | – | 77 % | 0 | 0 | 118 |
| **DRDY** J2.5 → R15 (open bridge) | 28.6 | 0.9 / 0 / 27.7 | **(39.1, 2.2) 10.0 mm, 1.8 nH, 46 mV** | 66 % | 4.7 | 0 | 167 |
| **SDA** XIAO D4 → J1.4 | 32.3 | 3.0 / 29.4 / 0 | (17.2, 15.2) 1.5 mm; **(36.6, 8.6) 8.2 mm, 1.7 nH** | 7 % | 2.0 | 27.4 | 205 |
| SDA XIAO D4 → J2.3 | 29.0 | 2.3 / 26.7 / 0 | (36.6, 8.6) 8.2 mm | 6 % | 2.2 | 24.5 | 184 |
| **SCL** XIAO D5 → J1.6 | 27.4 | 6.1 / 3.4 / 17.9 | four vias, one at (33.9, 8.6) 5.9 mm | 55 % | 1.5 | 2.4 | 163 |
| SCL XIAO D5 → J2.4 | 19.0 | 2.4 / 0 / 16.6 | (33.9, 8.6) 5.9 mm | 70 % | 0.6 | 0 | 112 |

Complete SPI paths, ESP32-S3 pad to IIS3DWB pin, including the DF40 (about 1.5 mm, assumed 10 ps):

| Signal | Board copper (mm) | Board delay | Plus XIAO module (assumed 12 mm) |
| --- | --- | --- | --- |
| SCK | 53.0 | 0.31 ns | 0.39 ns |
| MOSI | 50.1 | 0.30 ns | 0.38 ns |
| MISO | 40.8 | 0.24 ns | 0.32 ns |
| CS1 | 49.0 | 0.29 ns | 0.37 ns |

Where the gaps are. All long gaps on the carrier lie in the J1/J2 area at x 14–21 mm, y 9–20 mm, where In2 carries tracks and falls into narrow strips:
- `MID_B` runs on In2 along y = 9.7 mm from x = 26 to 13.8.
- `SDA` runs diagonally on In2 from (36.6, 8.6) to J1.
- `V3` runs on In2 under the J1 receptacle at x = 13.9, y 12.1–17.6.
- `CS2_S`, `SCL`, `MISO`, `MOSI` and `RPM_A` add short In2 pieces.

B.Cu tracks crossing this area lose their adjacent plane:
- CS1: 5.3 mm from (18.2, 9.4) to (15.5, 13.4)
- INT1: 3.3 mm from (17.7, 9.4) to (15.4, 11.7)
- INT2: 2.3 + 2.4 mm along x = 18.2
- DRDY: 2.1 + 2.7 mm along x = 18.6
- SCK: 2.2 mm from (17.5, 14.7) to (15.6, 14.2), plus 0.8 and 0.7 mm near (18.6–19.1, 17.4–19.2)

On the vibration board, the `INT2` track on In2 (7.1 mm) cuts In2. SCK and CS1 cross it on B.Cu with 0.7–0.8 mm gaps at (14.1–14.5, 13.0–14.1). The full list is in [si/out/tables.md](si/out/tables.md#gap-stretches-adjacent-plane-missing-under-the-track-centre).

**V1.1 changes this:** with `PCB_V11_LAYOUT=1`, In2 carries no tracks and stays one GND polygon on both boards ([rework plan, package 4](../../../docs/todo/modular-sensor-pcb-v1.1.md#5-progress)). All gap and In2 classes in this table then disappear; Z₀ is 69 Ω everywhere on 0.16 mm tracks.

### 2.1 Net totals

| Board | Net | Total (mm) | F / In2 / B (mm) | Vias | Solid / edge / gap / antipad / In2 (mm) | Trace C (pF) |
| --- | --- | --- | --- | --- | --- | --- |
| carrier | SCK_IO | 9.0 | 8.9 / 0 / 0 | 0 | 9.0 / 0 / 0 / 0 / 0 | 0.76 |
| carrier | SCK | 33.0 | 9.7 / 0 / 23.3 | 2 | 19.6 / 6.4 / 3.6 / 3.4 / 0 | 2.81 |
| carrier | MOSI_IO | 3.7 | 3.7 / 0 / 0 | 0 | 3.7 / 0 / 0 / 0 / 0 | 0.31 |
| carrier | MOSI | 38.5 | 9.9 / 5.7 / 22.9 | 2 | 22.6 / 6.9 / 1.1 / 3.5 / 4.4 | 3.13 |
| carrier | MISO | 30.9 | 8.3 / 5.0 / 17.7 | 2 | 18.6 / 4.0 / 1.2 / 3.5 / 3.7 | 2.51 |
| carrier | CS1_IO | 5.2 | 5.2 / 0 / 0 | 0 | 5.2 / 0 / 0 / 0 / 0 | 0.45 |
| carrier | CS1 | 42.0 | 9.1 / 0 / 32.9 | 3 | 28.1 / 5.2 / 5.2 / 3.5 / 0 | 3.58 |
| carrier | INT1 | 39.5 | 5.7 / 0 / 33.9 | 4 | 23.2 / 8.2 / 4.1 / 4.1 / 0 | 3.37 |
| carrier | INT2 | 23.6 | 2.9 / 0 / 20.7 | 2 | 14.3 / 2.6 / 4.7 / 2.0 / 0 | 2.01 |
| carrier | DRDY | 28.6 | 0.9 / 0 / 27.7 | 1 | 18.8 / 3.3 / 4.7 / 1.7 / 0 | 2.44 |
| carrier | SDA | 50.4 | 9.9 / 40.5 / 0 | 4 | 7.5 / 0.4 / 0 / 5.3 / 37.3 | 3.25 |
| carrier | SCL | 45.3 | 16.8 / 3.4 / 25.1 | 7 | 27.4 / 6.7 / 0.6 / 8.3 / 2.4 | 3.77 |
| carrier | V3 | 99.8 | 70.7 / 18.4 / 10.7 | 8 | 64.1 / 10.4 / 0.2 / 9.3 / 15.9 | 8.79 |
| vibration | SCK | 12.0 | 2.2 / 0 / 9.9 | 1 | 7.4 / 2.9 / 0.8 / 1.0 / 0 | 1.02 |
| vibration | MOSI | 9.3 | 0.9 / 0 / 8.4 | 1 | 7.5 / 0.9 / 0 / 1.0 / 0 | 0.80 |
| vibration | MISO | 11.0 | 2.2 / 0 / 8.8 | 1 | 6.8 / 3.2 / 0 / 1.0 / 0 | 0.93 |
| vibration | CS1 | 10.0 | 2.8 / 0 / 7.2 | 1 | 4.4 / 2.3 / 1.7 / 1.5 / 0 | 0.85 |
| vibration | INT1 | 7.2 | 6.4 / 0 / 0.8 | 1 | 6.2 / 0 / 0 / 1.0 / 0 | 0.62 |
| vibration | INT2 | 10.6 | 2.6 / 7.1 / 0.9 | 2 | 2.5 / 0 / 0 / 2.0 / 6.1 | 0.72 |
| vibration | VS | 25.2 | 25.2 / 0 / 0 | 0 | 22.4 / 2.8 / 0 / 0 / 0 | 2.58 |

## 3. Impedance, edge rates, termination and ringing

**Critical length.** A line behaves as a lumped load while its one-way delay is below about t_r/6. The simulated SCK edge at the IIS3DWB pin is 1.24 ns (10–90 %, nominal drive), which gives l_crit = 1240 / 6 / 5.9 ≈ 35 mm. The real SCK path is 53 mm of board copper plus the XIAO module and the Wio branch, so it is electrically long. With a 0.5 ns edge, l_crit is 14 mm. A source series resistor is therefore needed on the ESP32-S3-driven lines. It is present: R6–R8, 22 Ω, 3.4–8.5 mm from the XIAO pads. Driver plus resistor give 55 Ω against a 69 Ω line, which is slightly under-matched and damps well. MISO has a 2 ns, ≤ 50 Ω driver and a 41 mm path (l_crit ≈ 56 mm), so it needs no series resistor.

**Transient model.** Every routed segment of the net becomes 0.5 mm LC sections with its own Z₀ and t_pd. The section values depend on the layer, and segments over gaps get 127 Ω. The model also includes:
- vias, 0.6 pF each
- pads
- R6–R8, R1 and R10
- the DF40 contact
- the assumed XIAO trace and Wio branch
- the pin loads

A linear ramp drives the net through the driver resistance, and the network is integrated with the trapezoidal rule at 2 ps steps. There are no clamp diodes, so overshoot above the rail is an upper bound. The model is linear, so the falling edge mirrors the rising edge.

| Case | Probe | Overshoot | Ring-back margin above V_IH | 50 % delay from the driver | 10–90 % |
| --- | --- | --- | --- | --- | --- |
| SCK, 33 Ω, 1 ns (default drive) | IIS3DWB SPC | 31 mV | 0.97 V | 0.89 ns | 1.24 ns |
| SCK, 33 Ω, 1 ns | J2.9 stub end | 39 mV | — | 0.86 ns | 1.45 ns |
| MOSI, 33 Ω, 1 ns | IIS3DWB SDI | 29 mV | 0.97 V | 0.87 ns | 1.23 ns |
| CS1, 33 Ω, 1 ns | IIS3DWB CS | −32 mV (no overshoot) | 0.95 V | 0.77 ns | 1.12 ns |
| SCK, 16.5 Ω, 0.5 ns (PAD_DRIVER 3) | IIS3DWB SPC | **0.81 V** | 0.76 V | 0.74 ns | 0.65 ns |
| SCK, same, without the Wio branch | IIS3DWB SPC | 0.73 V | 0.81 V | 0.66 ns | 0.53 ns |
| MOSI, 16.5 Ω, 0.5 ns | IIS3DWB SDI | 0.82 V | 0.80 V | 0.73 ns | 0.65 ns |
| CS1, 16.5 Ω, 0.5 ns | IIS3DWB CS | 0.54 V | 0.85 V | 0.68 ns | 0.54 ns |
| MISO, 50 Ω, 2 ns | ESP32-S3 pin | 7 mV | 0.82 V (V_IH 0.75 VDD) | 0.86 ns | 2.20 ns |
| MISO | J2.11 stub end | 8 mV | — | 0.88 ns | 2.75 ns |

![Simulated SPI waveforms](si/figures/spi-waveforms.svg)

At the default drive strength, every edge is monotonic through the threshold band. Ring-back stays at least 0.95 V above V_IH, so double-clocking on SCK is not a risk. With the strongest pad driver and a 0.5 ns edge, the unclamped overshoot reaches 0.8 V. That exceeds the IIS3DWB's absolute maximum of V_DD_IO + 0.3 V, so the input clamp diodes would conduct on every edge. The firmware keeps the IDF default drive.

## 4. SPI timing budget

**Read path, the critical one.** In mode 0 the IIS3DWB launches SDO on the SCK falling edge. The ESP32-S3 samples it on the next rising edge, half a period later. The ESP-IDF provides no sampling delay on this target. The chain is:

> T/2 ≥ t_out,ESP + t_flight,SCK + t_v(SO) + t_flight,MISO + t_in,ESP (GPIO-matrix sync) + t_su,ESP

The simulated flight times are:
- SCK: 1.12 ns, from the ESP32-S3 pin at 50 % to the IIS3DWB pin at 0.7 V_DD_IO.
- MISO: 1.52 ns, from the SDO driver's own 50 % point to the ESP32-S3 pin at 0.75 VDD. This charges the slower SDO edge under the board load to the board.

| f | T/2 | Board share (SCK + MISO flight) | t_v(SO) max | ESP32-S3 delays (out + in + setup) | Margin, ESP delays 0 | Margin, ESP delays 5 + 25 + 5 ns |
| --- | --- | --- | --- | --- | --- | --- |
| 1 MHz | 500 ns | 2.6 ns | 50 ns | 0 … 35 ns | +447 ns | +412 ns |
| **5 MHz** (default) | 100 ns | 2.6 ns | 50 ns | 0 … 35 ns | **+47.4 ns** | **+12.4 ns** |
| 8 MHz | 62.5 ns | 2.6 ns | 50 ns | 0 … 35 ns | +9.9 ns | −25.1 ns |
| **10 MHz** (firmware maximum) | 50 ns | 2.6 ns | 50 ns | 0 … 35 ns | **−2.6 ns** | **−37.6 ns** |

The highest clock that meets the budget is 9.5 MHz with ideal ESP32-S3 delays and 5.7 MHz with the pessimistic ones. The layout contributes 2.6 ns of the 52.6 ns minimum. Neither an ideal layout nor any series resistor value can bring 10 MHz into worst-case margin; only a later sampling point in the master could. The bench runs at 5 MHz, and `set_clock()` checks the registers after every clock change, which is the only protection above about 5.7 MHz. The datasheet limits are characterisation values, and typical t_v is likely much shorter, so 10 MHz can work on a given board without being guaranteed.

**Slave input side** (MOSI and CS against SCK at the IIS3DWB, both launched by the ESP32-S3). Simulated skews are MOSI − SCK ≈ 0.0 ns and CS − SCK = −0.12 ns:

| f | SDI setup margin (T/2 − skew − 5 ns) | SDI hold margin (T/2 − skew − 15 ns) |
| --- | --- | --- |
| 5 MHz | 95 ns | 85 ns |
| 10 MHz | 45 ns | 35 ns |

CS timing is set by the driver, not the layout:
- **CS hold:** the IDF forces at least one SPI clock (≥ 100 ns at 10 MHz against the required 20 ns).
- **CS setup:** with `cs_ena_pretrans` = 0, the first rising SCK edge comes half a clock after CS (expected ≥ 50 ns against 5 ns; not measured).
- **Hold at the master:** t_h(SO) ≥ 5 ns after the falling edge is half a period away from the sampling edge.
- **Bus release:** t_dis(SO) ≤ 50 ns. Another device on the shared bus (Wio-SX1262, J2 card) must not drive MISO within 50 ns of CS1 rising. Transactions in the IDF are microseconds apart.

## 5. Crosstalk

The script extracts parallel runs under 0.5 mm edge gap on the same layer, and broadside pairs between In2 and B.Cu tracks within 0.5 mm centre offset. Coupling coefficients come from the field solver at the median gap of each pair:
- near-end: K_b = ¼(C_m/C + L_m/L)
- far-end: K_f = ½(C_m/C − L_m/L)

| Geometry | Gap or offset | C_m/C | L_m/L | K_b |
| --- | --- | --- | --- | --- |
| F.Cu/B.Cu pair | 0.10 / 0.16 / 0.25 / 0.40 mm | 0.27 / 0.18 / 0.11 / 0.05 | 0.36 / 0.27 / 0.19 / 0.11 | 0.16 / 0.11 / 0.075 / 0.039 |
| In2 pair (plane 1.04 mm away) | 0.16 / 0.25 / 0.40 mm | 0.59 / 0.52 / 0.41 | 0.53 / 0.46 / 0.36 | 0.28 / 0.24 / 0.19 |
| In2 under B.Cu (broadside) | 0 / 0.25 / 0.5 mm | 0.76 / 0.65 / 0.46 | 0.57 / 0.48 / 0.35 | 0.33 / 0.28 / 0.20 |

The noise voltages follow from these coefficients, with t_d the delay of the coupled length:
- NEXT = K_b · min(1, 2t_d/t_r) · ΔV
- FEXT = |K_f| · t_d/t_r · ΔV

The tables use a 1 ns aggressor edge.

| Board | Layer | Pair | Coupled length | Median gap | NEXT | FEXT | Victim at risk? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| carrier | B.Cu | CS1 / INT1 | 18.7 mm | 0.22 mm | 2.0 % (64 mV) | 0.5 % | No: INT1 has no MCU receiver (R14 open); CS1 margin about 1 V |
| carrier | B.Cu | DRDY / INT2 | 22.3 mm | 0.26 mm | 1.9 % | 0.5 % | No: both end at open bridges |
| carrier | B.Cu | MISO / SCK | 8.9 mm | 0.41 mm | 0.4 % | 0.2 % | No |
| carrier | In2/B.Cu | DRDY / SDA | 6.7 mm | 0.03 mm | 3.2 % | 0.5 % | No: slow I²C |
| carrier | In2/B.Cu | V3 / V5 | 8.8 mm | 0.10 mm | 3.9 % | 0.6 % | No: supplies |
| carrier | In2 | MID_B / SDA | 4.2 mm | 0.44 mm | 1.1 % | 0.1 % | See below |
| vibration | B.Cu | MISO / MOSI | 10.4 mm | 0.32 mm | 0.7 % | 0.2 % | No |
| vibration | B.Cu | CS1 / SCK | 6.9 mm | 0.24 mm | 0.7 % (21 mV on SCK) | 0.2 % | No |
| vibration | In2/B.Cu | CS1 / INT2 | 3.1 mm | 0.27 mm | 1.1 % | 0.2 % | No |
| vibration | F.Cu | INT1 / VS | 5.6 mm | 0.35 mm | 0.3 % | 0.1 % | No |

The NEXT figures assume a matched victim. A high-impedance receiver end can double the far-end share, so 2 × 2 % = 130 mV is the bound for the worst digital pair. That is about 13 % of the ≈ 1 V noise margin of the IIS3DWB and ESP32-S3 inputs. No digital victim matters. All pairs over 1 mm are listed in [si/out/tables.md](si/out/tables.md#crosstalk-aggressor-edge-1-ns-pairs-over-1-mm-under-05-mm).

**Speed-input victims.** The MID nodes are the 10 kΩ/10 kΩ divider taps before the 100 pF base filter, so they are high-impedance. A terminated-line model does not fit them; the script uses a capacitive divider instead: V_peak = ΔV · C_m / (C_m + C_node), with C_node assumed at 1.5 pF. The injected charge then lands mostly in C6/C8.

| Victim | Aggressor | Layer | C_m | Peak at MID | Decay τ | Step at BASE after C8 |
| --- | --- | --- | --- | --- | --- | --- |
| MID_B | SDA | In2, 4.2 mm | 0.12 pF | 0.24 V | 8 ns | 1.9 mV |
| MID_B | CS1 | broadside, 1.8 mm | 0.07 pF | 0.15 V | 8 ns | 1.2 mV |
| MID_B | INT2, DRDY, INT1 | broadside, about 1.4 mm each | 0.06 pF | 0.12 V | 8 ns | 0.9 mV |
| BASE_B | RPM_B | F.Cu, 1.9 mm | 0.01 pF | 0.03 V | — | 0.2 mV |

The base filter turns every glitch into under 2 mV, against a switching threshold near 0.6 V V_BE. The speed inputs are safe from crosstalk on V1. The V1.1 rules (0.5 mm spacing, no In2 tracks) remove these pairs anyway. In V1.1 the longest remaining pairs are all digital: CS1/INT1 22.7 mm, DRDY/INT2 18.0 mm and INT1/INT2 11.6 mm on B.Cu, and the numbers above apply to them.

## 6. Power and ground

**V3 to the IIS3DWB.** The supply path is:
- XIAO 3V3 pad → carrier V3 track (38.3 mm, 0.2 mm wide, 4 vias)
- → DF40 contact 1
- → vibration-board V3 track (4.6 mm, 1 via)
- → R2 4.7 Ω
- → VS track (0.24 mm) → pins 5 (VDD_IO) and 8 (VDD)

The return runs over the planes and DF40 contacts 2 and 12. Copper resistance is ρ = 1.72 × 10⁻⁸ Ω·m × (1 + 0.00393 (T − 20 °C)) over 35 µm; vias assume 25 µm plating.

| Element | 25 °C | 85 °C |
| --- | --- | --- |
| Carrier V3 track + vias | 96 + 5 mΩ | 118 + 6 mΩ |
| DF40 contact (catalogue maximum) | 90 mΩ | 90 mΩ |
| Vibration V3 track + via | 12 + 1 mΩ | 14 + 1 mΩ |
| R2 | 4.7 Ω | 4.7 Ω |
| VS track to pin 5 / pin 8 | 26 / 21 mΩ | 32 / 25 mΩ |
| GND return (two DF40 contacts in parallel + planes) | 47 mΩ | 48 mΩ |
| **Total** | **4.98 Ω** | **5.01 Ω** |
| Drop at 1.1 mA typ / 1.3 mA max | 5.5 / 6.5 mV | 5.5 / 6.5 mV |
| Drop without R2 at 1.3 mA | 0.36 mV | 0.40 mV |

V_DD is at least 2.1 V and V_DD_IO at least 1.62 V. The drop is irrelevant, and the DF40's 0.3 A rating is never approached. Other V3 branches on the carrier, measured from the XIAO pad:
- J2 VLOG: 122 mΩ, 12 mV at 100 mA.
- U3 VMEAS switch input: 56 mΩ.
- R32 to the speed sensor (DNP): 116 mΩ.

R2 with C1 + C2 + C3 (1.2 µF) forms a 28 kHz low-pass between the XIAO 3V3 rail and the sensor. It attenuates Wi-Fi and SPI noise above it but passes slower ripple, such as Wi-Fi burst envelopes.

**Decoupling on the vibration board.**

| Capacitor → pin | VS track | Centre distance | Cap GND pad → GND via | IC GND pin → GND via | Via to via over In1 | Loop L (estimate) | Self-resonance with 100 nF |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C1 100 nF → pin 5 (VDD_IO) | 1.8 mm | 1.6 mm | 1.0 mm | 0.5 mm (pin 3) | 4.2 mm | 2.1 nH | 11 MHz |
| C2 100 nF → pin 8 (VDD) | 1.3 mm | 1.6 mm | 1.0 mm | 0.5 mm (pin 3) | 5.3 mm | 1.9 nH | 12 MHz |
| C3 1 µF → pin 5 | 11.3 mm | 3.6 mm | 1.0 mm | 0.5 mm | 5.8 mm | 5.4 nH | (bulk) |

The loop estimate adds:
- the VS track as microstrip, L′ from the solver
- the GND tracks
- two vias at 0.1 nH each (F.Cu to In1)
- 0.6 nH mounted ESL for an 0603

The ground leg closes through In1 between two vias 4–6 mm apart. That leg is not a field solution and can add about 1 nH. C1 and C2 sit 1.6 mm from their pins, which meets the datasheet's "as near as possible" for an LGA-14 with 0603 capacitors. A loop of 2–3 nH is adequate for a 1.1 mA sensor with 26.7 kHz internal sampling. The V1.1 rule "no tracks under the IIS3DWB, GND pads outward to vias" will change the GND legs; repeat this row on the V1.1 board.

**DF40 ground return.** GND crosses the stack only on contacts 2 and 12, both at the ends of the even row:
- The retention tabs (13–16) are unconnected.
- The M2.5 holes are non-plated, so the spacers carry no ground.
- All five sensor signals (MOSI 3, MISO 5, SCK 7, CS1 9, INT1 11) sit in the odd row, 3.1–3.2 mm from the nearest GND contact.
- The contacts that do sit next to GND (4, 6, 8, 10: SDA, SCL, INT2, CS2_S) are unused on the vibration board, except INT2.

Both J1 GND pads have a GND via within 0.86–1.26 mm on both boards. With round-wire partial inductances over a 2 mm contact path:
- self inductance about 1.4 nH
- loop signal–GND about 2.1 nH
- the two GND contacts together about 1.0 nH

Ground bounce from L_GND · di/dt:
- about 21 mV per switching input line (5 pF load, 1.24 ns edge)
- about 64 mV if SCK, MOSI and CS1 switched together; in mode 0 MOSI changes on the opposite SCK edge
- about 14 mV for an SDO edge into about 10 pF on the carrier

This is small against the ≈ 1 V noise margins. It is the weakest return path of the assembly, and the main contributor to loop area at the stack.

**I²C.**

| Bus | Capacitance | Make-up | t_r (30–70 %, 4.7 kΩ) | Room for a J2 card at 400 kHz (300 ns) |
| --- | --- | --- | --- | --- |
| SDA | 18.4 pF | 3.3 pF trace, 2.4 pF vias, 12.8 pF pins with U2 at the I²C 10 pF maximum | 74 ns | about 57 pF |
| SCL | 20.8 pF | — | 83 ns | about 55 pF |

## 7. Findings

### Blocking

None. At the firmware default of 5 MHz, no calculated signal or power integrity effect stops the V1 boards from working.

### Should fix

1. **The SPI read clock above about 5.7 MHz is not covered by the worst case, and 10 MHz has no margin even with ideal ESP32-S3 delays (−2.6 ns).** The cause is the IIS3DWB's t_v(SO) of 50 ns plus the ESP32-S3 GPIO-matrix input synchronisation of up to 25 ns. The layout's share is 2.6 ns. Margin at 5 MHz is +12 to +47 ns.
   - *Action (firmware or documentation, not layout):*
     - keep 5 MHz as the default
     - treat 6–10 MHz as "per board, verified by the register check" or limit `max_clock_hz` accordingly
     - measure SDO valid time and sampling slack on the prototype at 8 and 10 MHz
   - The XIAO pins cannot use the SPI2 IO_MUX pins, so a carrier change does not help.
2. **The carrier's In2 plane is cut by In2 tracks in the J1/J2 area.** The worst of them is `MID_B` along y = 9.7 mm, together with `SDA` and the `V3` track under J1. B.Cu SPI and interrupt tracks lose their reference there for 0.55–5.3 mm per path (CS1 5.2 mm, INT2/DRDY 4.7 mm, SCK 3.6 mm), and Z₀ jumps from 69 to 127 Ω.
   - For timing this is negligible: the discontinuities last ≤ 30 ps against ≥ 0.5 ns edges, and the simulation includes them.
   - For EMC it is the main layout weakness: return currents detour around the slots, beside the high-impedance speed nodes.
   - On the vibration board, the `INT2` In2 track produces the same effect for 0.7–0.8 mm under SCK and CS1.
   - *Fixed by the V1.1 rules* (In2 solid GND on both boards, routing on F.Cu and B.Cu only).
3. **Signal vias far from a GND stitch.** The return current must cross from In1 to In2 at a layer change, but these vias have no GND via nearby:
   - CS1 at (37.3, 3.2): 8.1 mm
   - DRDY at (39.1, 2.2): 10.0 mm
   - INT1 at (36.0, 2.0): 6.9 mm
   - MOSI at (39.4, 26.7): 6.5 mm
   - SDA at (36.6, 8.6): 8.2 mm
   - SCL at (33.9, 8.6): 5.9 mm

   Each detour is 1.6–1.8 nH and about 40–46 mV of cavity noise per edge. The noise excites the In1/In2 plane pair, an EMC concern.
   - *V1.1:* the stitching step covers 56 of 59 carrier signal vias. The three it misses include **SCK at (34.1, 25.5) and MISO at (34.0, 24.7)**, the two SPI vias next to the XIAO's lower pad row; stitch them by hand. In V1 these vias have a GND stitch at 1.6 and 2.9 mm.

### Note

4. **DF40 ground.** Only 2 of 12 contacts are GND, both 3.1–3.2 mm from every sensor signal. That gives a loop of about 2.1 nH per signal and ground bounce of about 21 mV per line, about 64 mV for three lines. This is functional but the weakest return path.
   - If the receptacle retention tabs mate with metal on the plug (check the Hirose drawing), tie contacts 13–16 to GND on both boards.
   - Otherwise, consider giving one of the even-row contacts opposite SCK and MISO (6 or 8) to GND in a later revision, if the D7 temperature sensor and INT2 allow it.
5. **Drive strength.** Keep the IDF default of 20 mA (`GPIO_DRIVE_CAP_2`) or lower on GPIO 4, 7 and 9. At 40 mA with a fast edge, the simulated SCK/MOSI overshoot of 0.8 V exceeds the IIS3DWB's V_DD_IO + 0.3 V limit. At the default drive it is 31 mV. The 22 Ω series resistors are needed and correctly placed; MISO needs none.
6. **Stubs and the shared bus.**
   - SCK, MOSI and MISO branch to J2 (22–28 mm) and, on the XIAO, to the Wio-SX1262. At ≤ 160 ps these stubs are below t_r/6 and the simulation shows no harm.
   - A J2 front-end card with long wiring or a large load would change this; re-simulate with its real load.
   - INT1 (39.5 mm), INT2 and DRDY run to open bridges. They are unterminated antennas driven only by the IIS3DWB, harmless for signal integrity.
7. **Power.** The IR drop to the IIS3DWB is 6.5 mV, of which R2 is 94 %. Decoupling C1/C2 sit 1.6 mm from their pins with about 2 nH loops. V3 track resistance is ≤ 0.12 Ω to any carrier load. Nothing to change.
8. **I²C.** Rise time is 74–83 ns with the board alone, leaving room for about 55 pF on J2 at 400 kHz.
9. **Speed inputs.** Crosstalk into MID_B reaches 0.24 V at the node, but under 2 mV at the transistor base after the 100 pF filter. V1.1 removes these pairs.

## 8. What the calculation cannot show

- **EMC.** Emission and immunity depend on:
  - the slot currents, cavity resonances of the In1/In2 pair and the plastic enclosure
  - the J2/J3 cables and the antenna of the Wio-SX1262

  None of these is modelled here. The return-path findings (2–4) are EMC risks whose size needs a pre-compliance scan, not a calculation.
- **Real edge rates and pin capacitances.** The ESP32-S3 datasheet gives no output edge time, and the IIS3DWB datasheet gives no input capacitance or SDO edge. The transient results scale with these assumptions. The test load behind t_v(SO) is not specified either.
- **ESP32-S3 internal timing.**
  - Whether `GPIO_PINn_SYNC1/2_BYPASS` are active for GPIO 8 on this IDF version, and the master's internal setup and output delays, were not read from silicon. The budget brackets them with 0–35 ns.
  - The sampling edge assumes standard mode 0 behaviour.
- **XIAO and Wio-SX1262 routing.** The module traces and the Wio branch are assumed lengths.
- **Connector fields.** The DF40 contact is a lumped 1.2 nH / 0.15 pF estimate; Hirose gives no high-speed data in the catalogue.
- **Clamping and non-linear drivers.** The model is linear with resistive drivers. Overshoot above the rails is an upper bound, and ESD diode currents are not computed.
- **Temperature and process spread.** These affect t_v, drive strength and thresholds. The datasheet SPI values are characterisation values, not production-tested.
- **The V1.1 boards.** They are not committed and were not built here. The statements about V1.1 come from its rework notes. Repeat this analysis on the V1.1 board files once they exist (`run.py` reads whatever `carrier.kicad_pcb` and `vibration.kicad_pcb` contain).
