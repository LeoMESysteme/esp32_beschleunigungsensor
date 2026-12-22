# V1 SPICE verification: analog and interface circuits

[Verification overview](README.md) · [Signal integrity of the same boards](signal-integrity.md) · [Results as JSON](spice/results.json) · [Netlists](spice/netlists/) · [Figures](spice/figures/)

This page answers one question: do the analog circuits of the V1 boards work with real tolerances, temperatures and faults at the connector? SPICE is a program that simulates circuits from models of their parts. It was run on the two speed inputs, the I²C bus to the load card, the switched supplies and the supply filter of the vibration sensor. The circuits work with 3.3 V and 5 V speed sensors. They are not safe with 24 V sensors.

> [!WARNING] Archived design
> These circuits belong to the F2 carrier with transistor speed inputs and a load card connector. [Carrier Rev A](../README.md#power-and-control) uses Schmitt triggers and has no load card. Its circuits were not simulated here. The [Rev A report](README.md#carrier-rev-a) lists its open checks. [What still applies to Rev A](#what-still-applies-to-rev-a) is summarised below.

**Status:** simulated on 2026-12-21. A rerun on 2026-12-22 gave the same numbers. Nothing on this page was measured. The speed sensor type is unknown, so every speed result rests on [assumed sensor types](#assumptions).

## Summary

### Simulations run

Speed input levels are guaranteed only outside the band from 1.355 to 2.445 V, see [section 1](#1-speed-inputs-a-and-b-thresholds). The margins for sensor levels refer to these two values.

| # | Check | Result | Limit | Margin | Verdict |
| --- | --- | --- | --- | --- | --- |
| 0 | Transistor model against its [data sheet](#models-and-sources) | Gain, saturation voltages and storage time | Data sheet limits | – | Pass |
| 1a | [Speed input threshold](#1-speed-inputs-a-and-b-thresholds), 3 temperatures, 302 part samples each | 1.355 to 2.445 V | None set | – | Information |
| 1b | 3.3 V push-pull sensor | High 2.9 V, low 0.4 V | ≥ 2.445 V, ≤ 1.355 V | 0.46 V, 0.96 V | Pass |
| 1b | RS-422 driver used single-ended | High 2.5 V, low 0.5 V | Same | 0.055 V, 0.86 V | Pass, barely |
| 1b | 5 V push-pull sensor | High 4.0 V, low 0.5 V | Same | 1.56 V, 0.86 V | Pass |
| 1b | 24 V HTL sensor | High 20 V, low up to 2.0 V | Same | 17.6 V, −0.65 V | **Fail** |
| 1b | Open collector, pull-up to 5 V (4.4 to 5.25 V) | High 3.17 V, low 0.5 V | Same | 0.72 V, 0.86 V | Pass |
| 1b | Open collector, pull-up to 3.3 V (R32) | High 2.16 V, low 0.5 V | Same | −0.29 V, 0.86 V | **Fail** |
| 2 | [Pulses](#2-speed-inputs-transient) at 10 and 20 kHz, 5 sources, 9 corners | All edges detected, GPIO rising edge within 0.92 µs | Every edge detected | – | Pass |
| 2b | Ground noise up to 400 mV at 100 kHz and 1 MHz | 1 GPIO change per edge | 1 | – | Pass |
| 3a | [Overvoltage](#dc-overvoltage-and-reverse-polarity), 24 to 35 V | TVS conducts from about 26.4 V, 4.5 W at 30 V | No conduction in normal use | 2.4 V above 24 V | **Fail** above about 26.4 V |
| 3a | Reverse polarity −24 and −30 V, stiff source | 2.2 and 2.8 A through the TVS | TVS survives | – | **Fail** |
| 3a | Reverse polarity −24 V, source limited to 50 mA | 39 mW in the TVS | TVS survives | – | Pass |
| 3b | [Surge](#surge-and-esd) 8/20 µs, 1 and 3 A | Base at 0.73 V, R17 at 2.7 mA | Base and GPIO unharmed | – | Pass |
| 3c | ESD 8 kV contact | Base at 0.71 V | Base and GPIO unharmed | – | Pass |
| 3d | [Open input](#open-input-and-back-powering) | GPIO at 3.27 V or more | ≥ 2.48 V | 0.79 V | Pass, reads high |
| 3e | Node unpowered, 24 V on J3 | 2.2 µA into V3 | 10 µA | 7.8 µA | Pass |
| 4a | [I²C rise time](#4-i²c-to-the-load-card), 4.7 kΩ pull-ups | 400 kHz up to 75 pF, 100 kHz up to 251 pF | 300 ns, 1000 ns | About 55 pF for a load card at 400 kHz | Pass, card limited |
| 4b | Unpowered load card supplied from `VMEAS` | SDA stuck at 0.69 V | Above 0.83 V | −0.14 V | **Fail**, conditional |
| 5a | [Supply switches](#turn-on-and-inrush) turning on | V3 dip 5 mV, inrush 50 and 36 mA | 50 mV, 100 mA | 45 mV, 50 mA | Pass |
| 5b | [Enable pins](#tps22919-on-pins) of the switches | Off ≤ 0.273 V, on 2.55 V | ≤ 0.35 V, ≥ 1 V | 0.077 V, 1.55 V | Pass |
| 5c | [Supply filter](#vibration-board-supply-filter) of the sensor | 6.1 mV drop, corner 38 kHz, no peaking | V_DD ≥ 2.1 V | 1.2 V | Pass |

### Findings

**Blocking:** none for the default V1 population with a sensor of at most 5 V.

**Should fix**

1. **The TVS diodes D5 and D6 (PESD24VS1UA) conduct in normal 24 V operation, and nothing limits the current.** A TVS diode protects an input by conducting above its breakdown voltage. This type starts at 26.5 V (minimum), and R23 and R24 are only 0 Ω links.
   - With a 10 Ω source (sensor driver plus cable):

     | Input | TVS current | TVS power |
     | --- | --- | --- |
     | 26.4 V (24 V + 10 %) | 1.6 mA | 43 mW |
     | 28.8 V | 100 mA | 2.8 W |
     | 30 V | 160 mA | 4.5 W |

   - A 30 V source limited to 50 mA still puts 49 mA and 1.3 W into the TVS.
   - The data sheet rates this SOD-323 diode only for short pulses. Continuous power of this size is outside its rating and likely destroys it. That can happen with any sensor on a 24 V supply with a tolerance up to 30 V.
   - A reversed, stiff 24 V source drives 2.2 A through the TVS. If D5 is missing or has failed open, the base of Q1 sees −8.0 V, but it is rated for 6 V.
   - This confirmed V1.1 finding R2. The planned remedy was a TSD36 diode (36 V standoff) and a series resistor in front of the divider.
2. **The threshold of the speed inputs moves with temperature and has no hysteresis.** Hysteresis means separate switching points for rising and falling inputs, which keeps noise from switching the output repeatedly. The threshold lies between 1.355 and 2.445 V over −40 to 85 °C and all part tolerances.
   - Ruled out: the open-collector option on 3.3 V (R32 with R21 and D2). Its high level is only 2.16 V in the worst case.
   - Ruled out: 24 V HTL sensors (industrial encoders whose output swings to the 24 V supply) with a low level above 1.35 V.
   - Still fine: 5 V push-pull, 3.3 V push-pull and the open-collector option on 5 V (R31).
   - This confirmed V1.1 finding R1. On V1, fit R31 for open-collector sensors, never R32.
3. **I²C with 4.7 kΩ pull-ups (R12, R13) meets 400 kHz only up to 75 pF of bus capacitance.** The board alone has about 20 pF. A load card with a short cable can bring the bus to 100 pF. The rise time is then 398 ns against a limit of 300 ns. At 100 kHz the limit is 251 pF.
   - Run the load card at 100 kHz, or fit 2.2 kΩ (400 kHz up to 161 pF).
   - The V1.1 buffer TCA9517 would have split the bus into segments.
4. **An unpowered load card can hold the I²C bus low.** This happens if the card supplies its I²C chip from `VMEAS` (J2 pin 12) instead of `VLOG` (pin 1).
   - With U3 off, the discharge circuit of the switch (24 Ω) holds `VMEAS` at 13 mV. The protection diode of the card then clamps SDA to 0.69 V. The ESP32-S3 reads everything below 0.83 V as low.
   - U2, which switches `VMEAS` on, sits on the same bus and can no longer be reached.
   - This confirmed V1.1 finding R3.

**Notes**

1. **Timestamp the rising GPIO edge.** The input stage inverts, so this edge belongs to the falling sensor edge. It follows within 0.17 to 0.92 µs for every sensor type and corner. The falling GPIO edge depends on the sensor:

   | Sensor | Delay of the falling GPIO edge |
   | --- | --- |
   | 24 V HTL | 0.09 to 0.12 µs |
   | 5 V push-pull | 0.34 to 0.54 µs |
   | 3.3 V push-pull | 0.55 to 1.04 µs |
   | Open collector | 1.9 to 4.0 µs, set by 4.7 kΩ and the cable capacitance |

   With open collectors the duty cycle shifts by up to −7.6 % of the period at 20 kHz. With the 2 µs glitch filter proposed for V1.1, their input pulses must be at least about 6 µs long.
2. **An open input reads high** and gives no edges, 3.27 V at 85 °C with pessimistic leakage. An unpowered node is not back-powered: 24 V on J3 pushes 2.2 µA into V3.
3. **Surge and ESD stay within the ratings of the TVS.**
   - Surge 8/20 µs with 3 A, the rated peak: the model clamps at 54 V. At the data sheet maximum of 70 V, R17 would carry 3.5 mA.
   - ESD, 8 kV contact discharge: at most 28 mA reaches R17, for less than 1 ns.
   - A surge test on an unshielded line (0.5 kV through 42 Ω, about 12 A) exceeds the 3 A rating. This depends on cable and shield.
4. **Do not raise R1 or R2 above 2.7 kΩ.** The enable pins of U3 and U4 stay at 0.27 V or less while U2 leaves them as inputs. The limit is 0.35 V.
5. **Not on the board:** a switch input with debounce, LEDs and a `VMEAS` divider. There was nothing to simulate. `SW_M` and `SW_E` are the outputs of the supply switches.
6. **Track B equals track A.** The extra copper on `RPM_B` (R33, `IRQ` net, open bridges, assumed 6 pF instead of 3 pF) adds 0.03 µs.

## What still applies to Rev A

Rev A reuses many designators for other parts. D5 there is the TSD36 diode of speed channel B, U3 the buck-boost converter. Compare circuits by function. The Rev A values below come from [carrier_rev_a.py](../tools/carrier_rev_a.py).

| Circuit | V1, simulated here | Rev A | Use of these results |
| --- | --- | --- | --- |
| Speed input | 10 kΩ/10 kΩ/10 kΩ divider and MMBT3904 transistor, inverting | 22 kΩ/33 kΩ divider, 5.1 V Zener and 74LVC1G17 Schmitt trigger, not inverting | Thresholds, delays and edge polarity do not apply. The divider suits 5 V encoders only, see [circuit review, point 2](README.md#circuit-review-of-2026-12-22) |
| Speed input protection | PESD24VS1UA, no series resistor | TSD36DYFR, no series resistor | The 26.5 V limit does not apply. Nothing limits the current of a reversed, stiff source on Rev A either. Not simulated |
| Encoder supply | 5 V or 3.3 V | Switched 3.3 V. Open-collector pull-ups (2.2 kΩ, not fitted) from USB 5 V | The sensor types under [Assumptions](#assumptions) remain a useful checklist |
| I²C | 4.7 kΩ, load card on J2 | 4.7 kΩ, no external connector | The rise-time table holds for any bus with 4.7 kΩ. Findings 3 and 4 do not apply |
| Supply switches | TPS22919 with 2.7 kΩ pull-downs and TCA9536 expander | TPS22919 with 100 kΩ pull-downs and TCA6408A expander | The slew rate of the switch holds. Inrush and enable levels depend on the new parts and were not simulated |
| Sensor supply filter | 4.7 Ω and 1.2 µF on the vibration board | The sensor sits at the end of the M8 cable | Does not apply |

## Rerun

```powershell
.venv/Scripts/python.exe hardware/v1/verification/spice/run_all.py
```

The script takes about 15 s on an idle PC and about a minute on a busy one. It drives the ngspice library of KiCad 8.0.9 (`%LOCALAPPDATA%\Programs\KiCad 8.0.9\bin\ngspice.dll`) through [ngspice.py](spice/ngspice.py). It overwrites:

- the representative netlists in [spice/netlists/](spice/netlists/)
- the figures in [spice/figures/](spice/figures/), drawn by [svgplot.py](spice/svgplot.py)
- the numbers in [spice/results.json](spice/results.json)

The netlists are written in the script and do not follow the current board. The modelled circuit is `hardware/v1/tools/gen.py` at commit `6eedee6`. The device models are in [spice/models.lib](spice/models.lib). The random part samples use a fixed seed, so a rerun gives the same numbers.

## Assumptions

The output type, levels, supply, cable and pulse rate of the speed sensor are not known ([review checklist](../../../docs/todo/modular-sensor-pcb.md#review-checklist)). The simulations use these types. Repeat them with the data sheet of the real sensor.

| Type | Assumed levels | Source model |
| --- | --- | --- |
| 3.3 V push-pull (Hall sensor or encoder on 3.3 V) | High ≥ 2.9 V, low ≤ 0.4 V | 50 Ω, 100 ns edges |
| 5 V push-pull | High ≥ 4.0 V, low ≤ 0.5 V | 50 Ω, 100 ns edges |
| RS-422 line driver, one of its two lines used | High ≥ 2.5 V, low ≤ 0.5 V | DC only |
| 24 V HTL push-pull | High ≥ 20 V, low ≤ 2.0 V | 50 Ω (overvoltage: 10 Ω) |
| Open collector with the R21/D2 option | Low ≤ 0.5 V | 20 Ω switch |

An open-collector output only pulls low. A pull-up resistor creates the high level. A push-pull output drives both levels.

- **Cable:** 5 m, modelled as 500 pF at J3. The noise check also uses 3 nF (about 30 m).
- **Pulse rate:** 10 kHz, the value of the [V1.1 part selection](../../../docs/todo/modular-sensor-pcb-v1.1-parts.md), and 20 kHz as reserve. The order analysis needs less: 3000 rpm at 12 pulses per revolution is 600 Hz, and 5600 rpm at 60 pulses is 5.6 kHz ([order analysis design](../../../docs/firmware/order-analysis-design.md)).
- **Supplies:** V3 = 3.3 V ±5 %. The tolerance of the XIAO regulator was not looked up. `ENC_RAW` (USB 5 V through U4) = 4.4 to 5.25 V.

## Models and sources

| Part | Model | Source |
| --- | --- | --- |
| Q1, Q2 MMBT3904 | Gummel-Poon parameters of the Fairchild/onsemi Q2N3904 model from the vendor PSpice libraries (same die), reproduced from that public library. Spread: BF × 0.30–1.0, IS × 0.5–2 (±18 mV VBE) | Checked against the [onsemi MMBT3904L data sheet, Rev. 15, page 2](https://partsplanai.com/d/4b6e35033d04749744557f94dc6c5201952c1400d4e768c613c3441cd76ac592?page=2) (see the table below); VEBO 6 V on [page 1](https://partsplanai.com/d/4b6e35033d04749744557f94dc6c5201952c1400d4e768c613c3441cd76ac592?page=1) |
| D5, D6 PESD24VS1UA | Breakdown diode with BV = 26.5 V (minimum VBR) at 5 mA. RS = 9 Ω, fitted to VCL ≤ 36 V at 1 A. CJO 23 pF; generic forward branch. For ESD, a variant uses RS = 1.53 Ω (TLP Rdyn) | [Nexperia data sheet, 17 April 2023, page 4](https://partsplanai.com/d/05ce3dd07244d25673e8a64eaa49ab5252fb5014442d8b77a8be781d98bb7383?page=4): VRWM 24 V, VBR 26.5/27/27.5 V, IRM ≤ 50 nA, Cd 23 pF typ, VCL ≤ 36 V at 1 A and ≤ 70 V at 3 A, Rdyn 1.53 Ω. [Page 3](https://partsplanai.com/d/05ce3dd07244d25673e8a64eaa49ab5252fb5014442d8b77a8be781d98bb7383?page=3): PPPM 160 W, IPPM 3 A (8/20 µs), 23 kV contact ESD. Unidirectional |
| D2, D8 1N4148W | PSpice D1N4148 model of the vendor libraries | Generic, not checked against a data sheet |
| ESP32-S3 GPIO | 2 pF + 50 nA to GND. VIH = 0.75 VDD, VIL = 0.25 VDD, no hysteresis assumed (none specified) | [ESP32-S3 Series Datasheet v2.2, Table 5-4, page 65](https://partsplanai.com/d/2d5a7cb7fd559d8d972bd88db32669c0196d23f22d7afaafb0f63d099b589a3f?page=65) |
| U3, U4 TPS22919 | Behavioural: output ramp at 2.7 mV/µs (VIN 3.6 V) or 3.2 mV/µs (5 V). RON 0.2 Ω or 0.15 Ω (maximum, −40 to 85 °C). Input current equals output current. Quick output discharge (QOD) 24 Ω typical. ON pin VIL ≤ 0.35 V, VIH ≥ 1 V | [TI data sheet, Rev. B, page 5](https://partsplanai.com/d/743c59b01fb0891d2d0f1faba779161cd2d2b6c18edf68e6d5b3279016240c84?page=5) and [page 4](https://partsplanai.com/d/743c59b01fb0891d2d0f1faba779161cd2d2b6c18edf68e6d5b3279016240c84?page=4) |
| U2 TCA9536 | P port in input mode: 100 kΩ ±20 % pull-up ([page 15](https://partsplanai.com/d/96e8633ff5d8b9a43dcbf5062e0f9db3058027a4ce8bf8aa8442e304792afe87?page=15)). Input current with pull-up up to −100 µA. VOH ≥ 2.6 V at −8 mA (VCC 3 V). SDA CIO ≤ 10 pF, SCL CI ≤ 5 pF ([page 5](https://partsplanai.com/d/96e8633ff5d8b9a43dcbf5062e0f9db3058027a4ce8bf8aa8442e304792afe87?page=5), [page 6](https://partsplanai.com/d/96e8633ff5d8b9a43dcbf5062e0f9db3058027a4ce8bf8aa8442e304792afe87?page=6)). I²C input rise time ≤ 1000 ns (Standard-mode) and ≤ 300 ns (Fast-mode), Cb ≤ 400 pF ([page 7](https://partsplanai.com/d/96e8633ff5d8b9a43dcbf5062e0f9db3058027a4ce8bf8aa8442e304792afe87?page=7)) | TI SCPS275A |
| IIS3DWB | Load of 1.3 mA (Idd max at 26.7 kHz ODR); VDD 2.1–3.6 V; VDD_IO ≤ VDD + 0.1 V | [ST DS12569 Rev 8, page 6](https://partsplanai.com/d/c73d5e0c9b9ec498955e4d409d2f1009e7a7949f36194001e1bd0fadc12f44df?page=6) |

Check of the transistor model ([run_all.py](spice/run_all.py), `model_check`):

| Quantity | Model | Data sheet |
| --- | --- | --- |
| Gain hFE at VCE 1 V, 0.1 / 1 / 10 mA | 96 / 133 / 160 | ≥ 40 / ≥ 70 / 100–300 |
| hFE at the low spread corner, 1 / 10 mA | 76 / 79 | ≥ 70 / ≥ 100 (the corner is pessimistic at 10 mA) |
| VCE(sat) at 10 mA / 1 mA | 0.087 V | ≤ 0.2 V |
| VBE(sat) at 10 mA / 1 mA | 0.743 V | 0.65–0.85 V |
| Storage time ts, data sheet test circuit (Figure 2) | 116 ns | ≤ 200 ns |

## 1. Speed inputs A and B: thresholds

**Circuit, track A.** The sensor signal enters at J3 contact 3 and leaves inverted at the XIAO:

1. J3 contact 3, protected by the TVS diode D5 to GND
2. R23 (0 Ω) to `PULSE_A`
3. R17 (10 kΩ) to `MID_A`, R18 (10 kΩ) to `BASE_A`
4. R19 (10 kΩ) and C6 (100 pF) from `BASE_A` to GND
5. Q1 (MMBT3904), emitter on GND, collector on `RPM_A`
6. R20 (10 kΩ) pulls `RPM_A` up to V3. `RPM_A` goes to XIAO D0 (GPIO1)

The open-collector option (not fitted) adds R21 (4.7 kΩ) from `ENC_RAW` to `PU_A` and the diode D2 (1N4148W) from `PU_A` to `PULSE_A`. Track B is the same with R26 to R30, C8, Q2, D6 and D8. `RPM_B` also reaches D1 (GPIO2) through R33 (0 Ω).

**Stimulus.** A DC voltage on J3 rises from 0 to 6 V at −40, 25 and 85 °C. Each temperature uses 300 random part samples (Monte Carlo) and the 2 extreme combinations: resistors ±1 %, transistor gain and base voltage, V3 ±5 %. The assumed sensor levels are then checked with 62 of these samples at all temperatures. Netlist: [speed_dc.cir](spice/netlists/speed_dc.cir)

**Result.** The table gives the input voltages at J3 for which the ESP32-S3 surely reads the right level. "Lowest to highest" is the spread over the part samples:

| Temperature | Input counts as low up to (lowest to highest) | Input counts as high from (lowest to highest) | Nominal midpoint |
| --- | --- | --- | --- |
| −40 °C | 2.12 to 2.29 V | 2.22 to 2.45 V | 2.26 V |
| 25 °C | 1.73 to 1.90 V | 1.84 to 2.05 V | 1.87 V |
| 85 °C | 1.36 to 1.53 V | 1.48 to 1.69 V | 1.52 V |

- **Worst case:** a sensor's low level must stay at or below 1.355 V, and its high level must reach 2.445 V.
- **Between the two levels** lies a band of about 0.1 to 0.2 V in each part, without hysteresis. The nominal midpoint drifts by −5.9 mV/K, about three times the drift of the base voltage, because the divider multiplies it.

![Simulated GPIO voltage over the input voltage at three temperatures. The switching point falls from 2.26 V at −40 °C to 1.52 V at 85 °C](spice/figures/speed_dc_transfer.svg)

The assumed sensors against these thresholds, worst value over all samples and temperatures. The ESP32-S3 needs at most 0.25 VDD for a low and at least 0.75 VDD for a high GPIO:

| Sensor | GPIO with a high input | GPIO with a low input | Result |
| --- | --- | --- | --- |
| 3.3 V push-pull | 0.023 VDD | 1.00 VDD | Pass |
| RS-422 driver, single-ended | 0.088 VDD | 1.00 VDD | Pass, high level only 55 mV above the threshold |
| 5 V push-pull | 0.016 VDD | 1.00 VDD | Pass |
| 24 V HTL, low ≤ 2.0 V | 0.009 VDD | **0.026 VDD** | **Fail:** a low of 2.0 V reads as high at 85 °C |
| Open collector, 4.7 kΩ and D2 to 5 V | 0.020 VDD | 1.00 VDD | Pass, high level at `PULSE_A` ≥ 3.17 V |
| Open collector, 4.7 kΩ and D2 to 3.3 V (R32) | **0.956 VDD** | 1.00 VDD | **Fail at −40 °C** |

The last case fails because the high level at `PULSE_A` reaches only 2.16 to 2.43 V at −40 °C, depending on V3. The threshold there goes up to 2.45 V. The same slow part combination passes at 25 °C (2.27 V) and 85 °C (2.36 V).

**Limits.** The temperature drift of the resistors and of the ESP32-S3 thresholds and the leakage of the board are not modelled. The transistor spread is a chosen parameter range, not statistics from the maker.

## 2. Speed inputs: transient

**Stimulus.** Push-pull sources with 3.3, 5 and 24 V and an open collector on 5.0 and 4.4 V, each with 500 pF of cable. The pulses run at 10 and 20 kHz with 50 % duty cycle, and at 10 kHz with 10 % (10 µs pulses). Nine corners cover 25 °C nominal, and −40 and 85 °C with low and high transistor gain and base voltage.

The delay runs from the source edge to the GPIO crossing its guaranteed level. Netlists: [speed_tran_pp5_20k.cir](spice/netlists/speed_tran_pp5_20k.cir), [speed_tran_oc5_20k.cir](spice/netlists/speed_tran_oc5_20k.cir) and the other `speed_tran_*` files.

**Result.** Delays in µs, lowest to highest over the corners. They are the same at 10 and 20 kHz. Duty distortion is positive if the GPIO stays low longer than the input is high:

| Source | Sensor rising → GPIO low | Sensor falling → GPIO high | Duty distortion at 20 kHz (% of period) |
| --- | --- | --- | --- |
| 3.3 V push-pull | 0.55 to 1.04 | 0.23 to 0.45 | −1.6 to −0.2 |
| 5 V push-pull | 0.34 to 0.54 | 0.28 to 0.55 | −0.5 to +0.4 |
| 24 V HTL | 0.09 to 0.12 | 0.47 to 0.92 | +0.7 to +1.7 |
| Open collector, 5.0 V | 1.87 to 3.14 | 0.18 to 0.44 | −5.9 to −2.9 |
| Open collector, 4.4 V | 2.13 to 3.97 | 0.17 to 0.41 | −7.6 to −3.5 |

- **Pass:** every edge was detected, including the 10 µs pulses. The delays vary little compared with the 20 µs of edge timing noise that the order analysis assumes.
- **Open collector:** the slow rise is the charging of 500 pF cable and 23 pF TVS through 4.7 kΩ.
- **Track B** with 5 V push-pull: 0.43 and 0.42 µs, against 0.43 and 0.39 µs on track A (nominal parts).

![Simulated input, base and GPIO signals at 20 kHz for 5 V push-pull, open collector and 24 V HTL. Only the open collector delays the falling GPIO edge visibly](spice/figures/speed_transient_20k.svg)

**Noise check.** The slow edge of the open collector is the critical case without hysteresis. A sine of 0 to 400 mV at 100 kHz and 1 MHz was added between sensor ground and node ground, with 500 pF and with 3 nF of cable. Every case gives exactly one GPIO change per input edge. C6 and the divider (6.7 kΩ source resistance) form a low-pass at 240 kHz, and the edges are steep enough.

Slower edges were not covered, for example from sine-shaped variable-reluctance sensors or several 10 nF of cable. Netlist: [speed_noise.cir](spice/netlists/speed_noise.cir)

![Simulated slow open-collector edge with 200 mV ripple at 100 kHz. The GPIO changes only once per edge](spice/figures/speed_noise.svg)

## 3. Speed inputs: abuse cases

### DC overvoltage and reverse polarity

**Stimulus.** A source with 10 Ω in series rises from −30 to 35 V on track A ([speed_abuse_dc.cir](spice/netlists/speed_abuse_dc.cir)). Two more runs use 30 V and −24 V sources limited to 50 mA.

| Input | I(D5) | P(D5) | V(J3) | I(R17) | P(R17) | I(base) | V(base) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 V | 0 | 0 | 5.0 V | 0.22 mA | 0.5 mW | 0.15 mA | 0.65 V |
| 24 V | 0 | 0 | 24.0 V | 1.17 mA | 13.6 mW | 1.10 mA | 0.70 V |
| 26.4 V | 1.6 mA | 43 mW | 26.4 V | 1.28 mA | 16.5 mW | 1.21 mA | 0.70 V |
| 28.8 V | 100 mA | 2.8 W | 27.8 V | 1.35 mA | 18.3 mW | 1.28 mA | 0.70 V |
| 30 V | 160 mA | 4.5 W | 28.4 V | 1.38 mA | 19.2 mW | 1.31 mA | 0.70 V |
| −24 V | −2.25 A | 3.5 W | −1.5 V | −0.05 mA | 0 | 0 | −0.51 V |
| 30 V, 50 mA limit | 49 mA | 1.3 W | 27.2 V | | | | |
| −24 V, 50 mA limit | −50 mA | 39 mW | −0.8 V | | | | |
| −24 V, D5 absent | | | | | | | **−8.0 V** (VEBO 6 V) |

**Results:**

- **TVS:** fails from about 26.4 V and with a stiff reversed source. The data sheet gives no continuous rating, only pulse ratings.
- **Q1, R17, R18:** pass. Up to 35 V the base current stays at 1.44 mA or less, R17 at 23 mW and 15 V.
- **Base without D5:** fails with reversed polarity. The transistor model has no reverse breakdown, so −8 V is the value of the divider. The real junction breaks down near its rating of 6 V and loses gain.

![Simulated TVS and base currents over the source voltage. The TVS carries nothing at 24 V, 160 mA at 30 V and −2.2 A at −24 V](spice/figures/speed_abuse_dc.svg)

### Surge and ESD

**Surge.** A surge is a pulse from lightning or switching on long cables. The simulation injects the standard current shape of IEC 61000-4-5 (8 µs rise, 20 µs to half) at J3 ([speed_surge_8_20.cir](spice/netlists/speed_surge_8_20.cir)):

| Peak current | V(J3) peak | Data sheet VCL max | I(R17) peak | V(base) peak | Energy in R17 |
| --- | --- | --- | --- | --- | --- |
| 1 A | 36.2 V | 36 V | 1.77 mA | 0.71 V | 1.2 µJ |
| 3 A (IPPM) | 54.3 V | 70 V | 2.68 mA | 0.73 V | 1.9 µJ |

- **Pass:** the base, Q1 and the GPIO are not stressed.
- **Model limit:** the series resistance of the TVS model was fitted at 1 A. At 3 A it clamps lower than the data sheet maximum. At 70 V, R17 would carry 3.5 mA.
- **Not covered:** surges above 3 A, for example 0.5 kV through 42 Ω on an unshielded line (about 12 A).

![Simulated 8/20 µs surge. J3 stays below the data sheet clamping limits of 36 V at 1 A and 70 V at 3 A](spice/figures/speed_surge_8_20.svg)

**ESD, 8 kV contact.** ESD is the discharge of a charged person or tool. The model uses 150 pF through 330 Ω, a 0.8 ns switch, 5 nH of lead, 1 nH in the TVS and 3 nH of track to R23 and R17. The TVS uses its resistance from short-pulse measurements (TLP) ([speed_esd_8kV.cir](spice/netlists/speed_esd_8kV.cir)).

| Quantity | Peak |
| --- | --- |
| TVS current | 38.6 A |
| Voltage at the TVS die | 87 V |
| Voltage at the pin and `PULSE_A` | 0.54 and 0.57 kV for less than 1 ns, inductive ringing, partly an artefact of the model |
| Current in R17 | 28 mA |
| Voltage at the base | 0.71 V. The GPIO only switches briefly |

**Pass:** base and GPIO are safe, and the TVS is rated for 23 kV contact discharge.

![Simulated 8 kV discharge. The TVS takes up to 39 A, R17 passes at most 28 mA for nanoseconds](spice/figures/speed_esd_8kV.svg)

### Open input and back-powering

- **Open input.** `RPM_A` stays at 3.30 V at −40 °C and 3.27 V at 85 °C. The 85 °C value includes a pessimistic transistor leakage of 3.2 µA (50 nA at 25 °C, doubled every 10 K) and 50 nA of GPIO leakage. Pass: the level is defined as high.
- **Unpowered node, sensor still on.** The unpowered XIAO is modelled as 100 Ω from V3 to GND. With 5 or 24 V on J3, 2.2 µA flows into V3, and `RPM_A` sits at 22 mV. Pass: the transistor isolates the sensor from the rail.

## 4. I²C to the load card

I²C lines are only pulled low by the chips. The pull-up resistors R12 and R13 (4.7 kΩ to V3) bring them high again, against the capacitance of everything connected. The bus joins the XIAO D4/D5, U2 (TCA9536), J1 contacts 4 and 6 (open on the vibration board) and J2 contacts 3 and 4 to the load card.

**Bus capacitance.** This estimate was made before the layout was analysed:

| Contribution | Capacitance |
| --- | --- |
| ESP32-S3 pin | 2 pF |
| TCA9536 SDA / SCL | ≤ 10 / ≤ 5 pF |
| XIAO and carrier traces | about 10–15 pF |
| J1 and J2 stubs | about 4 pF |
| Board total | about 25–40 pF |
| Plug-in load card | +10–20 pF |
| 1 m cable | +50–100 pF |

The [layout calculation](signal-integrity.md#6-power-and-ground) gives 18.4 pF for SDA and 20.8 pF for SCL without a load card. Use those values. The estimate above is on the safe side.

**Stimulus.** A 25 Ω switch releases and pulls the line with 4.7 kΩ or 2.2 kΩ and 25 to 400 pF. The rise time t_r runs from 30 to 70 % ([i2c_rise.cir](spice/netlists/i2c_rise.cir)).

| Capacitance | t_r, 4.7 kΩ | Time to ESP32-S3 high (75 %), 4.7 kΩ | t_r, 2.2 kΩ | 100 kHz / 400 kHz with 4.7 kΩ |
| --- | --- | --- | --- | --- |
| 25 pF | 100 ns | 163 ns | 47 ns | pass / pass |
| 50 pF | 199 ns | 325 ns | 93 ns | pass / pass |
| 100 pF | 398 ns | 650 ns | 186 ns | pass / **fail** |
| 200 pF | 797 ns | 1299 ns | 373 ns | pass / **fail** |
| 400 pF | 1593 ns | 2597 ns | 746 ns | **fail** / **fail** |

- **Limits with 4.7 kΩ:** 75 pF for 400 kHz (Fast-mode, 300 ns) and 251 pF for 100 kHz (Standard-mode, 1000 ns), computed from t_r = 0.8473 RC.
- **2.2 kΩ:** 161 pF for 400 kHz. The chips then sink 1.5 mA, half of the 3 mA every I²C output must handle.
- **Fall time:** not judged. The ideal switch pulls faster than a real chip.

![Simulated rise of the I²C lines with 4.7 kΩ for 25 to 400 pF. The more capacitance, the slower the rise](spice/figures/i2c_rise.svg)

**Unpowered load card (V1.1 finding R3).** The case assumes that the card supplies its I²C chip from `VMEAS`. The model puts a protection diode from SDA to `VMEAS`, which the switched-off TPS22919 holds down with 24 Ω. SDA then sits at 0.69 V and `VMEAS` at 13 mV. The bus stays low until `VMEAS` is on, and `VMEAS` can only be switched on over this bus. A card supplied from `VLOG` (J2 pin 1) does not have this problem.

## 5. Supplies

| Switch | Path | Capacitors | Enable |
| --- | --- | --- | --- |
| U3 (TPS22919) | V3 → `SW_M` → R3 (0 Ω) → `VMEAS` on J2 pin 12 | C2 and C3, 1 µF each | U2 port P0, R1 2.7 kΩ to GND |
| U4 (TPS22919) | V5 (USB) → R31 → `VIN_E` → `SW_E` → R4 (0 Ω) → `ENC_RAW` | C4 and C5, 1 µF each | U2 port P1, R2 2.7 kΩ to GND |

V3 also carries C7 (4.7 µF) and C1 (100 nF). The board has no regulator, no reverse-polarity protection and no `VMEAS` divider. V3 and USB 5 V come from the XIAO.

### Turn-on and inrush

Inrush is the current that charges the capacitors behind a switch when it turns on. A high inrush would pull the supply down. The simulation ([supply_turnon.cir](spice/netlists/supply_turnon.cir)) assumes:

- the XIAO 3V3 and 5V outputs as ideal sources with 0.1 Ω
- a load card with 10 µF and 20 mA, and a sensor on `ENC_RAW` with 1 µF and 30 mA

| Switch | Inrush peak | Supply dip | Output rise, 10–90 % | Final voltage |
| --- | --- | --- | --- | --- |
| U3 `VMEAS` | 50 mA | V3 −5.0 mV | 0.98 ms | 3.294 V |
| U4 `ENC_RAW` | 36 mA | V5 −3.7 mV | 1.25 ms | 4.992 V |

- **Pass:** the criteria were a V3 dip below 50 mV and an inrush below 100 mA.
- **Turn-off:** the switch discharges `VMEAS` through 24 Ω (11 µF assumed) from 90 to 10 % in 0.51 ms.
- **Limit:** the dip depends on the output impedance of the XIAO regulator, which is not modelled.

![Simulated turn-on of both switched supplies. The outputs rise within 1.6 ms, the switch currents peak at 50 and 36 mA](spice/figures/supply_turnon.svg)

### TPS22919 ON pins

| U2 P0/P1 state | ON pin voltage | Limit | Result |
| --- | --- | --- | --- |
| Input, 100 kΩ pull-up −20 % (80 kΩ), R1/R2 +1 % | 0.109 V | ≤ 0.35 V | Pass |
| Input, worst-case pull-up current 100 µA | 0.273 V | ≤ 0.35 V | Pass, 77 mV margin |
| Output high, VOH 2.6 V minimum | 2.55 V | ≥ 1.0 V | Pass |

- **Worst-case current:** 100 µA is the data sheet maximum for supplies from 1.65 to 5.5 V. At 3.3 V it is lower, so the real margin is larger.
- **Start-up:** the switches stay off until the firmware drives P0 and P1. Clear both output latches before setting the ports as outputs.

### Vibration board supply filter

R2 (4.7 Ω) runs from V3 to VS. C1 and C2 (100 nF) and C3 (1 µF) decouple VS, which supplies V_DD and V_DD_IO of the IIS3DWB. The model reduces C3 to 0.7 µF because a ceramic capacitor loses capacitance under DC voltage (assumed). Each capacitor has 10 to 20 mΩ and 0.6 nH in series. The load is 1.3 mA. Netlist: [vibration_vs_filter.cir](spice/netlists/vibration_vs_filter.cir)

| Frequency | 1 kHz | 10 kHz | 100 kHz | 1 MHz | 10 MHz |
| --- | --- | --- | --- | --- | --- |
| VS/V3 | 0.0 dB | −0.3 dB | −9.1 dB | −28.6 dB | −46.6 dB |

- **Corner:** 38 kHz at −3 dB, without peaking.
- **DC drop:** 6.1 mV in R2 at 1.3 mA. With tracks and contacts it is [6.5 mV](signal-integrity.md#6-power-and-ground).
- **Supply range:** VS stays above the minimum of 2.1 V while V3 is at least 2.11 V. Both supply pins sit on the same net, so V_DD_IO never exceeds V_DD + 0.1 V.

![Simulated gain of the supply filter over frequency. It falls to −28.6 dB at 1 MHz](spice/figures/vibration_vs_filter.svg)

## What remains unverified

- **The speed sensor:** output type, levels, supply, cable length and capacitance, pulses per revolution and maximum rate.
- **The load card:** its I²C capacitance, pull-ups, supply pin (`VLOG` or `VMEAS`), input capacitance and current.
- **The XIAO:** the tolerance and output impedance of its 3.3 V regulator, and the current bursts while it transmits.
- **The models:**
  - MMBT3904: the vendor's Q2N3904 model, reproduced from the public library. Only the data sheet points in the table above were checked.
  - 1N4148W: not checked against a data sheet.
  - PESD24VS1UA: a fit to three data sheet points. The reverse breakdown of the transistor's base is not modelled.
  - TPS22919: a behavioural model with typical slew rates.
- **ESP32-S3 inputs:** the data sheet gives no hysteresis and no temperature dependence of the thresholds, so neither is modelled.
- **Layout effects:** coupling into `MID_A` and `MID_B` and the ground return. See [signal integrity](signal-integrity.md#5-crosstalk).
- **Thermal limits:** "fails" for the TVS means outside its rating. Its destruction was not simulated.
- **Bench confirmation** of the thresholds at −40 and 85 °C and of the edge timing with a real sensor and cable. It did not happen before the design was archived.

**Related pages:** [Verification overview](README.md) · [Signal integrity](signal-integrity.md) · [Carrier Rev A](../README.md) · [V1.1 part selection](../../../docs/todo/modular-sensor-pcb-v1.1-parts.md)
