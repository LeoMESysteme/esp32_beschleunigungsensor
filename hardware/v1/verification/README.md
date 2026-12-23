# V1 PCB verification

[Hardware overview](../README.md) · [Enclosure fit](../fit.md) · [Wiring check](wiring.md) · [Sensor port P4](p4-sensoranschluss.md) · [Signal integrity](signal-integrity.md) · [SPICE](spice.md)

This page collects the evidence that the circuit boards work as designed, and names what is still unproven. The first part covers the current carrier Rev A. The [second part](#historical-report--f2-carrier-with-df40-daughterboard) is the archived report on the earlier two-board design.

> [!NOTE] State of 2026-12-22
> Everything here is checked by software, computed, simulated or reviewed on paper. **No board exists, so nothing is measured.**

## Carrier Rev A

The carrier has one external M8 sensor port. The SPI build (vibration sensor) and the DMS build (strain-gauge bridge) share the board and differ in the fitted parts.

| Check | Kind | Result | Margin or limit | Verdict |
| --- | --- | --- | --- | --- |
| KiCad rule checks (ERC, DRC) and schematic parity | Software check | 0 errors, 0 warnings, 0 open connections | 0 allowed | Pass |
| [Pads against the schematic](wiring.md) | Software check | 91 parts, 290 numbered pads, 0 differences | 0 allowed | Pass |
| [SPI read timing, 1 MHz](#spi-and-power-estimates) | Computed from simulated delays | 92.2 ns of 500 ns used | +407.80 ns | Pass |
| [SPI read timing, 5 MHz](#spi-and-power-estimates) | Same | 92.2 ns of 100 ns used | +7.80 ns | Pass, small margin |
| [SPI read timing, 8 and 10 MHz](#spi-and-power-estimates) | Same | 92.2 ns of 62.5 and 50 ns | −29.70 and −42.20 ns | Fail |
| [Overshoot at the sensor](#spi-and-power-estimates) | Simulated | At most 0.205 V with 82 Ω | 0.3 V | Pass |
| [Via to ground via on SPI paths](#routing-and-return-paths) | Computed | At most 2.41 mm | No fixed limit | Inspect |
| [Battery path from P2 to U3](#spi-and-power-estimates) | Computed | 101 mΩ of copper | Needs a test with Wi-Fi peaks | Open |
| [Speed input, 5 V encoders](#which-encoder-fits-the-speed-input) | Computed | Fits | 0.91 V | Pass |
| [Speed input, 3.3 V and 24 V encoders](#which-encoder-fits-the-speed-input) | Computed | Does not fit with the fitted divider | −0.19 and −0.40 V | Fail |
| [Enclosure fit](../fit.md) | Computed with 3D models | 138 pairs. XIAO touches the case (0.016 mm³), two board corners almost do | Real parts differ by ±0.1 mm and more | Trial needed |
| [Circuit against datasheets](#circuit-review-of-2026-12-22) | Review | Seven open points | – | Open |

**Build checked on 2026-12-22 with KiCad 8.0.9.** The carrier has 810 copper segments and 159 vias. The build also compared 22 pin maps and both parts lists. The earlier vibration board passed ERC and DRC too. It has no connector on Rev A.

| Evidence | What it checks | What it cannot show |
| --- | --- | --- |
| [Build](../tools/build.ps1) and [pin assertions](../tools/check.py) | KiCad electrical and layout rules, schematic parity, BOM and selected net assignments | An incorrect assumption shared by the schematic and the PCB |
| [Wiring](wiring.md) and [P4 leads](p4-sensoranschluss.md) | Net of every pad, shared M8 contact map, links of both builds | The real cable and connector orientation. Do a continuity test |
| [Enclosure fit](../fit.md) and [FreeCAD measurements](fit.json) | Carrier, M8 socket, plugs, wires as elastic strands, antenna with coax and USB opening | Socket seal, USB cut, grommets, lead soldering, antenna and lid on a real assembly |
| [Power and signal maps](carrier_map.py) | Every path in the [drawings of the overview page](../README.md#power-path) against the pad nets | Values and behaviour of the parts |

### Routing and return paths

The return current of a fast signal flows in the ground plane next to its track. Gaps in that plane and layer changes without a ground via nearby force detours, which radiate and pick up noise.

**In1 has one filled GND polygon. In2 has two GND polygons and 61 routed segments.** The optional target of two unbroken planes remains open. [Plane and coupling check](../tools/coupling.py)

- The largest distance from an SPI via to a ground via is 2.41 mm. Inspect the return paths at the layer changes and check for false encoder counts during SPI activity.
- No speed-input track runs closer than 0.5 mm to another net on its layer for more than 2 mm.
- On the DMS build, hold EXC_EN stable during conversions, because AINN and EXC_EN run close together for about 6 mm.

The default build uses [reviewed carrier copper](../tools/carrier_rev_a.routes) with manual changes around U3, U12 and PULSE_B. When P4 became solder holes and the coax slot was added, [reroute.py](../tools/reroute.py) renewed 14 nets and kept the others. The XIAO lands at pins 2 and 13 are 0.24 mm shorter at the outer edges to maintain the 0.25 mm rule by the column cutouts. Both switching nodes run on the front between U3 and L1. The SD package is on the back under the XIAO.

### SPI and power estimates

**At 1 MHz the sensor cable is uncritical. 5 MHz, the default of the firmware, has 7.80 ns of margin in the slowest case.** Start at 1 MHz, then test 5 MHz with the actual cable, sensor and SD traffic, and capture SCK and data at both ends.

The sensor puts each bit on the line at a falling clock edge. The ESP32-S3 reads it at the next rising edge, half a clock period later. All delays in between have to fit into that half period:

| Step | Slowest case | Kind of value |
| --- | ---: | --- |
| Clock edge travels to the sensor, 300 mm of cable | 3.29 ns | Simulated |
| Sensor puts out the bit | 50 ns | Datasheet maximum ([IIS3DWB, page 8](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=8)) |
| Data travels back | 3.91 ns | Simulated |
| Delays and setup time inside the ESP32-S3 | 35 ns | Assumed, 0 ns in the fastest case |
| **Sum** | **92.2 ns** | |

| Clock | Read margin in the slowest case |
| --- | ---: |
| 1 MHz | +407.80 ns |
| 5 MHz | +7.80 ns |
| 8 MHz | −29.70 ns |
| 10 MHz | −42.20 ns |

The cable is the small part of the sum: each additional 100 mm costs about 1 ns. In this model even 1 m leaves 0.8 ns at 5 MHz. Noise and crosstalk in a long cable are not in the model, so this is no release for longer cables.

![Highest SPI clock with read margin over the cable length from 100 to 1000 mm. With 35 ns inside the ESP32-S3 the limit falls from 5.5 to 5.0 MHz, without it from 9.1 to 7.8 MHz](si/figures/cable-margin.svg)

**Series resistors.** R15, R29 and R30 slow the edges that enter the cable. Without enough resistance the voltage at the sensor swings above the supply (overshoot). The sensor tolerates 0.3 V above its supply ([datasheet, page 9](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=9)). Highest simulated value of SCK, MOSI and CS on the 300 mm cable:

| Resistor | Default driver, 1 ns edge | Fast driver, 0.5 ns edge |
| ---: | ---: | ---: |
| 33 Ω | 0.741 V | 1.348 V |
| 68 Ω | 0.096 V | 0.455 V |
| **82 Ω (fitted)** | 0.063 V | 0.205 V |
| 120 Ω | 0.014 V | 0.101 V |

82 Ω is the starting value for the tests. The resistors of the SD NAND stay at 33 Ω.

**What the model contains.** The routed SPI paths including the branch to the SD NAND, 300 mm of cable at 100 Ω and 5 ps/mm, 5 pF at the SD input, 33 Ω at the MISO output in the sensor head and 0 Ω at R14. Track properties come from the nearest computed width, 0.16 mm for the 0.15 mm signals. Connector parasitics, interruptions of the return path and driver strengths are approximate. Clamp diodes and coupling between the wires of the cable are left out.

[Extracted board geometry](si/out/rev-a-boards.json) · [Results](si/out/rev-a.json) · [Simulation](si/rev_a.py) · [Sweep over length and resistor](si/cable_sweep.py)

Run the simulation from the repository root. The second command repeats the sweep and takes about a quarter of an hour; with `--draw` it only redraws the figure.

```powershell
.venv\Scripts\python.exe hardware/v1/verification/si/run.py
```

```powershell
.venv\Scripts\python.exe hardware/v1/verification/si/cable_sweep.py
```

#### Supply path

At 25 °C the estimated positive copper path from P2 through the BAT_IN, BAT_RECT and BAT_PROT nets to U3 totals about 101 mΩ. VBUCK and V3 add about 30 mΩ between U3 and U1. These estimates exclude the return path, connector, diode, PTC, links and cable. Measure startup sag and regulator ripple on the assembled board.

### Which encoder fits the speed input

**With the fitted divider (22 kΩ / 33 kΩ) the speed inputs reliably read only encoders with 5 V push-pull outputs.** Encoders with 3.3 V or 24 V outputs need other resistors at R16 to R19. The encoder is not chosen yet, so get its datasheet first.

- **An encoder supplied by the board does not fit as built.** P1 supplies 3.3 V, so a push-pull encoder fed from it has 3.3 V outputs, and those may miss the threshold by 0.19 V. It needs 22 kΩ / 100 kΩ.
- **A 5 V encoder needs its own 5 V supply** with a common ground. Never connect that supply to contact 1 of P1, see [point 8 of the circuit review](#circuit-review-of-2026-12-22).
- **Open-collector encoders need parts that neither build has:** R20 to R22, D8 and D9. Their pull-up uses USB 5 V, so they work only with USB connected, on the bench and not on battery.

Each input divides the encoder voltage and compares it in a Schmitt trigger (U5, U6). Below the lower threshold it reads low, above the upper one high. In between the result depends on part, temperature and history.

![Encoder levels against the switching thresholds for three dividers: the fitted 22 kΩ / 33 kΩ suits 5 V and, with the pull-up parts added, open collector, 22 kΩ / 100 kΩ suits 3.3 V, 5 V and open collector, 39 kΩ / 10 kΩ suits only 24 V HTL](speed-levels.svg)

The cells give the margin of the high level and of the low level. A negative number means that pulses can get lost. All values are computed for −40 to 85 °C with 1 % resistors and a supply of exactly 3.3 V, without leakage currents.

| Encoder (assumed levels) | 22 kΩ / 100 kΩ | 22 kΩ / 33 kΩ (fitted) | 39 kΩ / 10 kΩ |
| --- | --- | --- | --- |
| 3.3 V push-pull | +0.65 / +0.78 V | −0.19 / +1.20 V | −6.26 / +4.28 V |
| 5 V push-pull | +1.75 / +0.68 V | +0.91 / +1.10 V | −5.16 / +4.18 V |
| Open collector, pulled up to USB 5 V (R20 to R22, D8, D9 added) | +1.33 / +0.68 V | +0.42 / +1.10 V | −5.67 / +4.18 V |
| 24 V HTL | +17.75 / −0.82 V | +16.91 / −0.40 V | +10.84 / +2.68 V |

- With a supply of 3.0 to 3.6 V the fitted divider misses by more: 0.41 V for 3.3 V encoders and 0.54 V for 24 V HTL. Leakage of D6 and U5 can take up to 0.07 V more from the high level. The verdicts stay the same, and 22 kΩ / 100 kΩ keeps about 0.4 V for 3.3 V encoders.
- 22 kΩ / 100 kΩ would cover 3.3 V, 5 V and open collector with one population. This is a result of the computation, not a decision.
- HTL is the 24 V push-pull output of industrial encoders. Its low level may be as high as 2 V.
- The encoder levels are the [assumptions of the SPICE page](spice.md#assumptions). The thresholds of the 74LVC1G17 at 3.3 V are [interpolated from its datasheet](../../../docs/todo/modular-sensor-pcb-v1.1-parts.md#thresholds-at-the-connector-40-to-85-c). Measure them on the first board.
- [speed_levels.py](speed_levels.py) computes the table and draws the figure.

### DMS configuration and bench checks

U12 uses channel 1, gain 128 and 10 samples/s. GAIN1 and GAIN0 are tied high, SPEED low. Check the bridge span including offset against the [ADS1234 input range](https://www.ti.com/lit/ds/symlink/ads1234.pdf). R44 senses SENSOR_6, and R45 returns to the shared ground plane. This four-wire bridge connection cannot compensate the voltage drop of the cable by itself. Calibrate with the actual harness.

Before release, verify power isolation around R1, battery back-feed and GPIO3 boot levels. Check SD_CS on GPIO41 at startup and when U7 is off. Measure encoder thresholds, switching noise and SPI timing with the intended cable and SD activity. Check bridge noise, excitation, reference return and ESD on a separately populated DMS assembly. The older DF40 timing results cannot qualify the M8 cable.

### Circuit review of 2026-12-22

A second review compared the schematic and board with the datasheets. Pin maps, pad order on both sides and the TPS63031 circuit agree. These points are open. Currents marked "estimated" are calculated, not measured. Points 7 and 8 were added when this page was revised.

| # | Finding | Proposed fix |
| --- | --- | --- |
| 1 | **A battery plug in P1 is a reverse connection without a fuse.** BAT+ meets GND and BAT− meets PULSE_B, and D5 conducts. F1 and D1 are not in that path. | Rev A keeps the connectors and [warns](../README.md#connectors) (decided on 2026-12-22). A later revision can use a different contact count or connector family for the battery |
| 2 | **The 22 k/33 k speed divider suits 5 V encoders only.** A 3.3 V encoder reaches 1.98 V at the Schmitt trigger, which may need about 1.84 V (interpolated). With 24 V HTL, a low level above about 1.6 V may not register. | Divider per variant: 22 k/100 k (3.3 V), 22 k/33 k (5 V), 39 k/10 k (24 V), see [the comparison](#which-encoder-fits-the-speed-input) |
| 3 | **Switching off only the sensor or only the SD NAND back-feeds it** through SCK, MOSI and MISO (about 30 mA, estimated). | Switch both together with the bus low or high-impedance, or add a bus switch |
| 4 | **0.5 A Wi-Fi peaks at a 3.0 V cell are at the limit** of U3 after the drops in D1, F1 and copper. | Ideal diode, lower-resistance fuse or a higher cut-off voltage. Measure first |
| 5 | **USB with R1 fitted** lets U3 and the XIAO regulator drive the same rail. | Never connect USB with R1 fitted, or add a power mux |
| 6 | Unused ADS1234 inputs float. SD NAND has 1.1 µF, its datasheet recommends 2.2 µF. | Ground the inputs, raise the capacitor |
| 7 | **A reversed 24 V encoder signal is not limited.** The TVS diodes D4 and D5 sit directly at P1 and conduct in forward direction. No resistor lies before them (R16 and R17 follow behind). | Resistor or resettable fuse between P1 and the TVS, or a polarised encoder cable |
| 8 | **Contact 1 of P1 (`ENC_3V3`) has no protection.** Only C14 and the output of the switch U4 are on this net. An encoder supply of 24 V there is far above the 6 V that U4 withstands ([TPS22919, page 4](https://www.ti.com/lit/ds/symlink/tps22919.pdf#page=4)). | Mark contact 1 as an output in the harness and warn at the connector. A later revision can add a clamp |

---

## Historical report · F2 carrier with DF40 daughterboard

> **Scope of all sections below.** These results, component references and bring-up notes apply only to the earlier two-board design. The current carrier has no J1–J4 or digital load port. Use the Rev A sections above for the current hardware.

The report of 2026-12-21 asked whether the V1 carrier and its vibration board would work when built. The carrier got the F2 outline the same day and was routed again. The checks were repeated on that state and no result changed in substance.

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
| 5 | **The IIS3DWB's I²C interface stays enabled** (CTRL4_C never written). With its CS high it watches SCK/MOSI and could disturb a second SPI device | original DF40 wiring report in Git history, [IIS3DWB datasheet p. 34](../../../docs/referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=34) | Firmware: set `I2C_disable` after the WHO_AM_I check | In the firmware |
| 6 | **GPIO41 (radio chip select) has no defined level at boot**; radio and sensor could both drive MISO | original DF40 wiring report in Git history | Firmware: pull-up on GPIO41 before the SPI bus starts. Not driven high, because the pin now selects the SD NAND, which has no power at boot | In the firmware |
| 7 | **10 MHz SPI cannot be guaranteed.** The sensor's 50 ns output valid time fills the half period; the XIAO's SPI pins pass the GPIO matrix. The firmware accepts up to 10 MHz (`main/iis3dwb.hpp`, `max_clock_hz`) | [signal-integrity.md](signal-integrity.md) | Keep 5 MHz; measure 8 and 10 MHz on the prototype, then limit `max_clock_hz` | Open |
| 8 | **Tracks on In2 cut the carrier's ground plane around J1/J2** (MID_B, SDA, V3); B.Cu tracks lose their reference for up to 5.3 mm. No timing effect, an EMC risk | [signal-integrity.md](signal-integrity.md) | Solid In2 ground | V1.1 (package 4) |
| 9 | **Signal vias without a nearby GND via** (six on V1). The V1.1 rules stitch 56 of 59 but miss SCK, MISO and V5 near (34.1, 25.5), (34.0, 24.7) and (36.5, 27.6) mm | [signal-integrity.md](signal-integrity.md) | Ground vias by hand in V1.1 | Open |

**Notes worth knowing** (no change needed, details in the reports):

- Fit exactly one of R33, R14, R15 and R34 on the shared interrupt/speed line. Two at once can drive INT1 high at power-up or hold the line low (original DF40 wiring report in Git history).
- The speed stages invert. The rising GPIO edge is the fast one: it follows the falling edge of the sensor within 0.2–0.9 µs ([spice.md](spice.md)). Rev A does not invert.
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
