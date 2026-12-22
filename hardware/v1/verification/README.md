# V1 PCB verification

## Carrier Rev A

The [current design](../README.md) has one external M8 sensor port. The SPI and bridge builds share the board and use different component populations. The speed inputs use Schmitt triggers. Apply the following checks to this revision.

**Build checked on 2026-12-22 with KiCad 8.0.9.** The carrier has 810 copper segments and 159 vias. ERC and DRC reported zero errors and warnings, zero open connections and zero schematic parity issues. The build checked 22 pin maps and both populations. The separate historical vibration board also passed ERC and DRC. It has no connector on Rev A.

| Evidence | What it checks | Limits |
| --- | --- | --- |
| [Build](../tools/build.ps1) and [pin assertions](../tools/check.py) | KiCad electrical and layout rules, schematic parity, BOM and selected net assignments | Cannot detect an incorrect assumption shared by the schematic and the PCB |
| [Wiring](wiring.md) and [P4 leads](p4-sensoranschluss.md) | 91 carrier parts, 290 numbered pads and zero net mismatches. Shared M8 contact map and variant links documented | Verify the physical harness and connector orientation with a continuity test |
| [Enclosure fit](../fit.md) and [FreeCAD measurements](fit.json) | Carrier, M8 socket, plugs, wires as elastic strands, antenna with coax and USB opening in 138 pairs | Trial the socket seal, USB cut, grommets, lead soldering, antenna and lid on the populated assembly |

### Routing and return paths

The default build uses [reviewed carrier copper](../tools/carrier_rev_a.routes) with manual changes around U3, U12 and PULSE_B. When P4 became solder holes and the coax slot was added, [reroute.py](../tools/reroute.py) renewed 14 nets and kept the others. The XIAO lands at pins 2 and 13 are 0.24 mm shorter at the outer edges to maintain the 0.25 mm rule by the column cutouts. Both switching nodes run on the front between U3 and L1. The SD package is on the back under the XIAO.

[Plane and coupling check](../tools/coupling.py) · In1 has one filled GND polygon. **In2 has two GND polygons and 61 routed segments.** The optional strict two-plane target remains open. The speed-input screen found no pair over 2 mm at less than 0.5 mm edge separation. This screen tests same-layer tracks. Inspect return paths at SPI layer changes and check encoder false counts during SPI activity. The largest distance to a ground via on the extracted SPI paths is 2.41 mm. On the DMS build, hold EXC_EN stable during conversions because AINN and EXC_EN run close for about 6 mm.

### SPI and power estimates

[Extracted board geometry](si/out/rev-a-boards.json) · [Results and resistor sweep](si/out/rev-a.json) · [Simulation](si/rev_a.py)

Run `.venv\Scripts\python.exe hardware/v1/verification/si/run.py` from the repository root. The model uses the routed SPI paths including the SD branch. Assumptions include 300 mm of cable at 100 Ω and 5 ps/mm, 5 pF at the SD input, 33 Ω at the remote MISO source and a 0 Ω link at R14. The field table uses the nearest available widths, including 0.16 mm for 0.15 mm signals. Connector parasitics, return discontinuities and driver strengths are approximate. The model omits nonlinear clamps and cable-to-cable coupling.

| Clock | Read margin at the slow end of the model |
| --- | ---: |
| 1 MHz | +407.80 ns |
| 5 MHz | +7.80 ns |
| 8 MHz | −29.70 ns |
| 10 MHz | −42.20 ns |

The conservative read budget uses 50 ns sensor output delay, 35 ns combined controller delays and setup, 3.29 ns clock flight and 3.91 ns data flight. Start at 1 MHz, then test 5 MHz with the actual cable, sensor and SD traffic. Capture SCK and data at both ends. The maximum simulated overshoot at the head across SCK, MOSI and CS with a fast driver was 1.348 V at 33 Ω, 0.455 V at 68 Ω and 0.205 V at **82 Ω**. R15, R29 and R30 use 82 Ω as a starting value. The SD resistors stay at 33 Ω.

At 25 °C the estimated positive copper path from P2 through the BAT_IN, BAT_RECT and BAT_PROT nets to U3 totals about 101 mΩ. VBUCK and V3 add about 30 mΩ between U3 and U1. These estimates exclude the return path, connector, diode, PTC, links and cable. Measure startup sag and regulator ripple on the assembled board.

### DMS configuration and bench checks

U12 uses channel 1, gain 128 and 10 samples/s. GAIN1 and GAIN0 are tied high, SPEED low. Check the bridge span including offset against the [ADS1234 input range](https://www.ti.com/lit/ds/symlink/ads1234.pdf). R44 senses SENSOR_6, and R45 returns to the shared ground plane. This four-wire bridge connection cannot compensate cable drops independently. Calibrate with the actual harness.

Before release, verify power isolation around R1, battery back-feed and GPIO3 boot levels. Check SD_CS on GPIO41 at startup and when U7 is off. Measure encoder thresholds, switching noise and SPI timing with the intended cable and SD activity. Check bridge noise, excitation, reference return and ESD on a separately populated DMS assembly. The older DF40 timing results cannot qualify the M8 cable.

### Circuit review of 2026-12-22

A second review compared the schematic and board with the datasheets. Pin maps, pad order on both sides and the TPS63031 circuit agree. These points are open. Currents marked "estimated" are calculated, not measured.

| # | Finding | Proposed fix |
| --- | --- | --- |
| 1 | **A battery plug in P1 is a reverse connection without a fuse.** BAT+ meets GND and BAT− meets PULSE_B, and D5 conducts. F1 and D1 are not in that path. | Rev A keeps the connectors and [warns](../README.md#connectors) (decided on 2026-12-22). A later revision can use a different contact count or connector family for the battery |
| 2 | **The 22 k/33 k speed divider suits 5 V encoders only.** A 3.3 V encoder reaches 1.98 V at the Schmitt trigger, which may need about 1.84 V (interpolated). With 24 V HTL, a low level above about 1.6 V may not register. | Divider per variant: 22 k/100 k (3.3 V), 22 k/33 k (5 V), 39 k/10 k (24 V) |
| 3 | **Switching off only the sensor or only the SD NAND back-feeds it** through SCK, MOSI and MISO (about 30 mA, estimated). | Switch both together with the bus low or high-impedance, or add a bus switch |
| 4 | **0.5 A Wi-Fi peaks at a 3.0 V cell are at the limit** of U3 after the drops in D1, F1 and copper. | Ideal diode, lower-resistance fuse or a higher cut-off voltage. Measure first |
| 5 | **USB with R1 fitted** lets U3 and the XIAO regulator drive the same rail. | Never connect USB with R1 fitted, or add a power mux |
| 6 | Unused ADS1234 inputs float. SD NAND has 1.1 µF, its datasheet recommends 2.2 µF. | Ground the inputs, raise the capacitor |

---

## Historical report · F2 carrier with DF40 daughterboard

> **Scope of all sections below.** These results, component references and bring-up notes apply only to the earlier two-board design. The current carrier has no J1–J4 or digital load port. Use the Rev A links above for the current hardware.


This page answers one question before a prototype is ordered: **would the V1 carrier and vibration board work when built?** It lists every check that was run on the committed V1 design (main, 2026-12-21), what it showed, and what only a built prototype can show. The same day the carrier got the F2 outline chosen by the owner and was routed again; design rules, wiring, signal integrity, coupling and fit were rerun on that state (working tree) and no result changed in substance.

> **In short**
> - No check found a blocking error. The boards are wired as designed, the sensor reaches the GPIOs the firmware uses, and SPI works at the 5 MHz default with 12–47 ns margin.
> - Nine points should be fixed. Five are already planned in the [V1.1 rework](../../../docs/todo/modular-sensor-pcb-v1.1.md), two are firmware changes, and two are settings or small layout additions.
> - The largest unknowns are outside the board: the speed sensor type and the load card. Every speed-input result assumes common sensor types.
> - Simulation and calculation cannot replace prototype bring-up and EMC measurements. See [what remains](#what-only-a-prototype-can-show).

## What was checked

| Area | Method and tools | Scope | Result | Report |
| --- | --- | --- | --- | --- |
| **Design rules** | KiCad ERC and DRC, schematic-to-PCB check (`hardware/v1/tools/build.ps1`, `check.py`) | Both boards | 0 errors, 0 unconnected | [hardware README](../README.md) |
| **Wiring and pinout** | Netlist export, pad-by-pad comparison, every pin against its datasheet (PartsPlan, local ST and Seeed PDFs), ST reference schematic, firmware pin constants | 87 parts, 232 pads, 90 pins on 10 parts against datasheets, all 12 DF40 contacts across both boards | 0 netlist mismatches, DF40 contact n meets the same net on both boards, sensor on GPIO4/7/8/9 as in the firmware | original DF40 wiring report in Git history |
| **Analog circuits** | ngspice (from KiCad 8.0.9) driven from Python, manufacturer models, Monte Carlo over ±1 % resistors and transistor spread, −40 / 25 / 85 °C | Speed inputs A/B, TVS clamps, I²C to J2, load switches U3/U4, sensor supply filter | 21 simulations; 16 pass, 5 fail under the conditions shown below | [spice.md](spice.md) |
| **Signal and power integrity** | Board geometry read with KiCad's `pcbnew`, 2D field solver for the stackup, SPI timing budget from the IIS3DWB and ESP32-S3 data, crosstalk and IR-drop calculation | Every SPI, interrupt and I²C net on both boards, DF40 transition, 3.3 V path to the sensor | SPI margin +12 to +47 ns at 5 MHz, −3 to −38 ns at 10 MHz; crosstalk ≤ 4 %; IR drop 6.5 mV | [signal-integrity.md](signal-integrity.md) |
| **Mechanical fit** | FreeCAD against the enclosure STEP models | Hammond 1551WH, USB-C plug through the end wall, carrier outline F2 | Fits with the 2.3 mm move-back; F2 keeps 0.50 mm from the tab tips to the columns (about 0.40 mm physical) and 0.29 mm at the walls | [fit.md](../fit.md#outline-f2), [outline study](outline-study/outline-study.md) |
| **Routing coupling** | `hardware/v1/tools/coupling.py` | Parallel runs and plane continuity | V1: In2 is two GND pieces and carries 38 track segments, unchanged after the F2 reroute; V1.1 rules: one plane, no FAIL | [V1.1 plan, package 4](../../../docs/todo/modular-sensor-pcb-v1.1.md) |

## Findings to fix

Ordered by when they bite. "V1.1" means the [rework plan](../../../docs/todo/modular-sensor-pcb-v1.1.md) already contains the fix and this check confirmed it with numbers.

| # | Finding | Evidence | Fix | Status |
| --- | --- | --- | --- | --- |
| 1 | **Speed-input TVS diodes D5/D6 conduct in normal 24 V operation** and nothing limits their current: 2.8 W at 28.8 V, 4.5 W at 30 V; a reversed stiff 24 V source drives 2.2 A | [spice.md](spice.md) | Higher-voltage TVS and a series resistor | V1.1 (R2) |
| 2 | **Speed-input threshold drifts from 1.36 to 2.45 V** (temperature, tolerances) with no hysteresis. An open-collector sensor on the 3.3 V pull-up (R32) fails at −40 °C; 24 V HTL sensors with a low level above 1.35 V fail | [spice.md](spice.md) | Comparator or Schmitt input; until then use R31 (5 V) for open-collector sensors | V1.1 (R1) |
| 3 | **I²C to the load card:** with 4.7 kΩ pull-ups, 400 kHz works only up to about 75 pF of bus capacitance (board about 20 pF) | [spice.md](spice.md), [signal-integrity.md](signal-integrity.md) | Run the load card at 100 kHz, or fit 2.2 kΩ (400 kHz up to 161 pF) | Open |
| 4 | **An unpowered load card can hold I²C low** if its chip runs from `VMEAS`; the node then cannot switch `VMEAS` back on | [spice.md](spice.md) | Bus protection or isolation on J2; power the card's I²C side from `VLOG` | V1.1 (R3, D5) |
| 5 | **The IIS3DWB's I²C interface stays enabled** (CTRL4_C never written). With its CS high it watches SCK/MOSI and could disturb a second SPI device | original DF40 wiring report in Git history, [IIS3DWB datasheet p. 34](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=34) | Firmware: set `I2C_disable` after the WHO_AM_I check | Branch `fix/iis3dwb-i2c-disable` |
| 6 | **GPIO41 (radio chip select) has no defined level at boot**; radio and sensor could both drive MISO | original DF40 wiring report in Git history | Firmware: drive GPIO41 high before the SPI bus starts, or confirm a pull-up on the Wio-SX1262 | Branch `fix/iis3dwb-i2c-disable` |
| 7 | **10 MHz SPI cannot be guaranteed.** The sensor's 50 ns output valid time fills the half period; the XIAO's SPI pins pass the GPIO matrix. The firmware accepts up to 10 MHz (`main/iis3dwb.hpp`, `max_clock_hz`) | [signal-integrity.md](signal-integrity.md) | Keep 5 MHz; measure 8 and 10 MHz on the prototype, then limit `max_clock_hz` | Open |
| 8 | **Tracks on In2 cut the carrier's ground plane around J1/J2** (MID_B, SDA, V3); B.Cu tracks lose their reference for up to 5.3 mm. No timing effect, an EMC risk | [signal-integrity.md](signal-integrity.md) | Solid In2 ground | V1.1 (package 4) |
| 9 | **Signal vias without a nearby GND via** (six on V1). The V1.1 rules stitch 56 of 59 but miss SCK and MISO near (34.1, 25.5) / (34.0, 24.7) mm | [signal-integrity.md](signal-integrity.md) | Two GND vias by hand in V1.1 | Open |

**Notes worth knowing** (no change needed, details in the reports):

- Fit exactly one of R33, R14, R15 and R34 on the shared interrupt/speed line. Two at once can drive INT1 high at power-up or hold the line low (original DF40 wiring report in Git history).
- The speed stages invert: the firmware must count the falling GPIO edge, which follows the sensor within 0.2–0.9 µs ([spice.md](spice.md)).
- Keep the ESP32-S3 drive strength at the 20 mA default. At 40 mA the overshoot exceeds the sensor's VDD_IO + 0.3 V limit ([signal-integrity.md](signal-integrity.md)).
- The DF40 carries ground on only two contacts. It works (about 21 mV ground bounce per line) but is the weakest return path ([signal-integrity.md](signal-integrity.md)).
- Passed: surge 3 A 8/20 µs and ESD 8 kV contact on the speed inputs, open input, back-powering of an unpowered node, load switch inrush (5 mV dip), sensor supply filter, crosstalk, IR drop, decoupling placement.

## What only a prototype can show

- **Real edge rates and delays** of the ESP32-S3 pads and the IIS3DWB output, and so the true SPI limit between 5 and 10 MHz.
- **EMC:** emissions, immunity, plane resonances. Needs a lab measurement.
- **The speed sensor and load card** that will actually be used: levels, cable, pulse rate, bus capacitance.
- **Temperature:** the threshold drift at −40 and 85 °C on the bench.
- **Assembly:** land patterns against the makers' recommendations, the XIAO underside pads, the 1N4148W and connector placeholders, which the wiring review could not verify.

The bring-up order is in the [V1 plan](../../../docs/todo/modular-sensor-pcb.md#draft-release-and-hardware-verification): supplies and current, `WHO_AM_I` at 1 MHz, a full-rate capture, then speed and load together.

## Reproducing the earlier DF40 checks

Use the earlier DF40 revision of the repository for the commands below. The simulation fixtures and pin assignments are specific to that revision.

From the repository root, with the project's Python:

```powershell
.venv\Scripts\python.exe hardware/v1/verification/spice/run_all.py
```

```powershell
.venv\Scripts\python.exe hardware/v1/verification/si/run.py
```

The SI command above now runs the Rev A model. The saved DF40 results refer to the earlier design. The wiring check scripts are in [wiring/](wiring/).
