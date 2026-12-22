# V1 SPICE verification: analog and interface circuits

> **Archived circuit simulations.** These results cover the earlier transistor inputs and load-card bus. [Carrier Rev A](../README.md#power-and-control) uses Schmitt triggers and a shared M8 sensor port. The [Rev A verification report](README.md#carrier-rev-a) lists the outstanding bench checks.

Area B of the V1 build check: ngspice simulations of the speed inputs, the I²C bus to the load card and the switched supplies on the carrier, plus the supply filter on the vibration board. The pinout review and the signal-integrity calculations are separate.

For the circuit modeled here, use `hardware/v1/tools/gen.py` from commit `6eedee6`.

## Rerun

```powershell
.venv/Scripts/python.exe hardware/v1/verification/spice/run_all.py
```

It runs in about 15 s. It drives the KiCad 8.0.9 ngspice DLL (`%LOCALAPPDATA%\Programs\KiCad 8.0.9\bin\ngspice.dll`) through the shared API with ctypes ([ngspice.py](spice/ngspice.py)). It writes:

- the representative netlists to [spice/netlists/](spice/netlists/);
- the SVG figures to [spice/figures/](spice/figures/), drawn by hand without a plotting library ([svgplot.py](spice/svgplot.py));
- every number in this page to [spice/results.json](spice/results.json).

The device models are in [spice/models.lib](spice/models.lib). Monte Carlo runs use a fixed seed, so a rerun gives the same numbers.

## Summary

### Findings

**Blocking: none** for the default V1 population with a sensor of at most 5 V. This assumes the sensor types described under [Assumptions](#assumptions). The speed sensor is still unknown.

**Should fix**

1. **D5/D6 (PESD24VS1UA) conduct in normal 24 V operation, and nothing limits the current.**
   - **Cause:** breakdown starts at 26.5 V (VBR minimum), and R23/R24 are 0 Ω.
   - **10 Ω source** (sensor driver plus cable), simulated:

     | Input | TVS current | TVS power |
     | --- | --- | --- |
     | 26.4 V (24 V + 10 %) | 1.6 mA | 43 mW |
     | 28.8 V | 100 mA | 2.8 W |
     | 30 V | 160 mA | 4.5 W |

   - **30 V source with a 50 mA short-circuit limit:** the TVS still takes 49 mA, which is 1.3 W.
   - **Consequence:** an ESD diode in SOD-323 does not survive this. Any sensor on a 24 V supply (tolerance up to 30 V) destroys D5/D6.
   - **Reverse polarity, stiff source:** −24 V drives 2.2 A through the forward-biased TVS. If D5 is missing or has failed open, the Q1 base sees −8.0 V against VEBO = 6 V.
   - **Context:** this confirms V1.1 finding R2 and the checklist item, and adds numbers. The planned TSD36 (36 V standoff) and a series resistor in front of the divider address both cases.
2. **The speed input threshold moves with temperature and has no hysteresis.**
   - **Threshold range:** 1.36 to 2.45 V at the connector over −40 to 85 °C, ±1 % resistors, hFE/VBE spread and V3 ±5 %.
   - **What this rules out:**
     - The open-collector option with the 3.3 V supply (R32 fitted, R21/D2 fitted). Its high level is only 2.16 V in the worst case, below the 2.45 V threshold.
     - 24 V HTL sensors whose low level can exceed 1.35 V.
   - **What still works:** 5 V push-pull, 3.3 V push-pull and the open-collector option with the 5 V supply (R31) all pass.
   - **Context:** this confirms V1.1 finding R1.
   - **For V1:** document that the open-collector option needs R31 (5 V). The README currently allows it with either supply.
3. **I²C with 4k7 pull-ups (R12/R13) meets Fast-mode (400 kHz) only up to 75 pF bus capacitance.**
   - **Board only:** about 25–40 pF, which is fine.
   - **With the load card:** a plug-in card or a short cable easily brings the bus to 100 pF. That gives tr = 398 ns against the 300 ns limit.
   - **Standard-mode (100 kHz):** passes up to 251 pF.
   - **Recommendation:** run the load card bus at 100 kHz, or fit 2k2 (Fast-mode up to 161 pF). The V1.1 TCA9517 buffer would split the bus into segments.
4. **An unpowered load card can hold SDA/SCL low (conditional).**
   - **Condition:** the card's I²C device is supplied from `VMEAS` (J2 pin 12) instead of `VLOG` (pin 1).
   - **Mechanism:** with U3 off, the TPS22919 quick output discharge (24 Ω) holds `VMEAS` at 13 mV. The card's ESD diode then clamps SDA to 0.69 V, below the ESP32 VIL of 0.83 V, so the bus stays low.
   - **Consequence:** U2 can no longer be reached to switch `VMEAS` on.
   - **Context:** this confirms V1.1 finding R3. The load card supply assignment decides whether it applies.

**Notes**

1. **Edge delays and which edge to timestamp.**
   - **GPIO rising edge** (sensor output falling): 0.17–0.92 µs for every sensor type and corner.
   - **GPIO falling edge** (sensor output rising):
     - 5 V push-pull: 0.34–0.54 µs
     - 3.3 V push-pull: 0.55–1.04 µs
     - open collector: 1.9–4.0 µs, set by 4k7 × cable capacitance
   - **Recommendation:** timestamp the GPIO rising edge.
   - **Effect on duty cycle and short pulses:**
     - Open-collector duty distortion reaches −7.6 % at 20 kHz.
     - With a 2 µs PCNT glitch filter, as proposed for V1.1, open-collector input pulses must be at least about 6 µs long.
2. **The open input reads high** (no edges): 3.27 V at 85 °C with pessimistic leakage. Back-powering is negligible: 2.2 µA flows into the unpowered V3 rail with 24 V on J3.
3. **Surge and ESD are handled within the PESD24VS1UA ratings.**
   - **8/20 µs, 3 A (IPPM):** the clamp is 54 V in the model (70 V maximum in the data sheet). R17 then carries at most 3.5 mA and the base stays at 0.73 V.
   - **8 kV contact discharge:** at most 28 mA flows into R17 for less than 1 ns, and the base reaches 0.71 V.
   - **Limit:** IEC 61000-4-5 surges on an unshielded line (≥ 12 A at 0.5 kV / 42 Ω) exceed IPPM. This depends on cable and shield.
4. **The switched supplies behave as expected.**
   - **Inrush:** U3 draws 50 mA and U4 36 mA (load assumptions below). V3 dips by 5 mV.
   - **Enable pins:** the TPS22919 ON pins stay at 0.27 V or less when U2 leaves them as inputs, against VIL = 0.35 V maximum. The margin is only 77 mV in the worst case. Do not raise R1/R2 above 2k7.
5. **The vibration board supply filter (R2 4R7, 2 × 100 nF, 1 µF)** has its −3 dB corner at 38 kHz and gives −28.6 dB at 1 MHz. The DC drop is 6 mV at the maximum IIS3DWB current.
6. **Not present in gen.py:** a switch input with debounce, LEDs and a `VMEAS` divider. There was nothing to simulate for them. `SW_M` and `SW_E` are the switched TPS22919 outputs.
7. **Track B has the same values as track A.** The extra copper on `RPM_B` (R33, `IRQ` net, open bridges, assumed 6 pF) adds 0.03 µs.

### Simulations run

| # | Simulation | Criterion | Result |
| --- | --- | --- | --- |
| 0 | MMBT3904 model against the data sheet | hFE, VCE(sat), VBE(sat), ts within limits | Pass |
| 1a | Speed input DC transfer, 3 temperatures, 302 Monte Carlo runs each | Thresholds stated | 1.36–2.45 V (information) |
| 1b | Levels: 3.3 V push-pull | RPM ≤ VIL for a high input, ≥ VIH for a low input, every corner | Pass |
| 1b | Levels: RS-422 driver used single-ended (VOH 2.5 V) | Same | Pass, but only 55 mV margin |
| 1b | Levels: 5 V push-pull | Same | Pass |
| 1b | Levels: 24 V HTL with VOL up to 2.0 V | Same | **Fail** (VOL must stay ≤ 1.35 V) |
| 1b | Levels: open collector with R21/D2 to 5 V (4.4–5.25 V) | Same | Pass (0.72 V margin) |
| 1b | Levels: open collector with R21/D2 to 3.3 V (R32) | Same | **Fail** |
| 2 | Transient, 10/20 kHz, 50 % and 10 % duty, 5 sensor types, 9 corners | Every edge detected | Pass |
| 2b | Noise, no hysteresis: 500 pF and 3 nF cable, up to 400 mV ground noise at 100 kHz and 1 MHz | One GPIO transition per edge | Pass |
| 3a | DC +24/26.4/28.8/30/35 V | TVS not conducting in normal use | 24 V pass, **≥ 26.5 V fail** |
| 3a | DC −24/−30 V, stiff source | TVS survives | **Fail** (2.2–2.8 A) |
| 3a | DC −24 V, 50 mA current-limited source | TVS survives | Pass (39 mW) |
| 3b | Surge 8/20 µs, 1 A and 3 A | Base and GPIO unharmed | Pass |
| 3c | ESD 8 kV contact | Base and GPIO unharmed | Pass |
| 3d | Open input | Defined GPIO level | Pass (high) |
| 3e | Node unpowered, 24 V on J3 | Back-feed into V3 below 10 µA | Pass (2.2 µA) |
| 4a | I²C rise and fall, 25–400 pF, 4k7 and 2k2 | tr ≤ 1000 ns (Standard-mode), ≤ 300 ns (Fast-mode); tf ≤ 300 ns | 4k7: Standard-mode up to 200 pF, Fast-mode up to 50 pF |
| 4b | Unpowered load card on `VMEAS` | SDA released above VIL | **Fail** (conditional) |
| 5a | U3/U4 turn-on and inrush | V3 dip < 50 mV, inrush < 100 mA | Pass |
| 5b | TPS22919 ON pin levels | ≤ 0.35 V off, ≥ 1 V on | Pass (77 mV margin) |
| 5c | VS filter AC and DC | VS ≥ 2.1 V; no peaking | Pass |

## Assumptions

The speed sensor's output type, levels, supply, cable and pulse rate are not known ([review checklist](../../../docs/todo/modular-sensor-pcb.md#review-checklist)). Every speed result therefore uses these assumed sensor types and must be repeated with the sensor datasheet:

| Type | Assumed levels | Source model |
| --- | --- | --- |
| 3.3 V push-pull (Hall/encoder on 3.3 V) | VOH ≥ 2.9 V, VOL ≤ 0.4 V | 50 Ω, 100 ns edges |
| 5 V push-pull | VOH ≥ 4.0 V, VOL ≤ 0.5 V | 50 Ω, 100 ns edges |
| RS-422 line driver used single-ended | VOH ≥ 2.5 V, VOL ≤ 0.5 V | DC only |
| 24 V HTL push-pull | VOH ≥ 20 V, VOL ≤ 2.0 V | 50 Ω (DC abuse: 10 Ω) |
| Open collector with the R21/D2 option | VCE(sat) ≤ 0.5 V | 20 Ω switch |

- **Cable:** 5 m, lumped as 500 pF at J3. The noise check also uses 3 nF (about 30 m).
- **Pulse rate:**
  - **Design point:** 10 kHz, the value used in the [V1.1 part selection](../../../docs/todo/modular-sensor-pcb-v1.1-parts.md).
  - **Margin:** 20 kHz.
  - **Context:** the order analysis studies up to 3000 rpm at 12 pulses per revolution (600 Hz) and up to 60 pulses per revolution. 5600 rpm × 60 is 5.6 kHz ([order analysis design](../../../docs/firmware/order-analysis-design.md)).
- **Supplies:**
  - V3 = 3.3 V ±5 %. The XIAO regulator tolerance was not looked up.
  - `ENC_RAW` (USB 5 V through U4) = 4.4–5.25 V.

## Models and sources

| Part | Model | Source |
| --- | --- | --- |
| Q1, Q2 MMBT3904 | Gummel-Poon parameters of the Fairchild/onsemi Q2N3904 model from the vendor PSpice libraries (same die). Reproduced from that public library, not downloaded in this session. Spread: BF × 0.30–1.0, IS × 0.5–2 (±18 mV VBE) | Checked against the [onsemi MMBT3904L data sheet, Rev. 15, page 2](https://partsplanai.com/d/4b6e35033d04749744557f94dc6c5201952c1400d4e768c613c3441cd76ac592?page=2) (see the table below); VEBO 6 V on [page 1](https://partsplanai.com/d/4b6e35033d04749744557f94dc6c5201952c1400d4e768c613c3441cd76ac592?page=1) |
| D5, D6 PESD24VS1UA | Breakdown diode with BV = 26.5 V (minimum VBR) at 5 mA. RS = 9 Ω, fitted to VCL ≤ 36 V at 1 A. CJO 23 pF; generic forward branch. For ESD, a variant uses RS = 1.53 Ω (TLP Rdyn) | [Nexperia data sheet, 17 April 2023, page 4](https://partsplanai.com/d/05ce3dd07244d25673e8a64eaa49ab5252fb5014442d8b77a8be781d98bb7383?page=4): VRWM 24 V, VBR 26.5/27/27.5 V, IRM ≤ 50 nA, Cd 23 pF typ, VCL ≤ 36 V at 1 A and ≤ 70 V at 3 A, Rdyn 1.53 Ω. [Page 3](https://partsplanai.com/d/05ce3dd07244d25673e8a64eaa49ab5252fb5014442d8b77a8be781d98bb7383?page=3): PPPM 160 W, IPPM 3 A (8/20 µs), 23 kV contact ESD. Unidirectional |
| D2, D8 1N4148W | PSpice D1N4148 model of the vendor libraries | Generic, not checked against a data sheet in this session |
| ESP32-S3 GPIO | 2 pF + 50 nA to GND. VIH = 0.75 VDD, VIL = 0.25 VDD, no hysteresis assumed (none specified) | [ESP32-S3 Series Datasheet v2.2, Table 5-4, page 65](https://partsplanai.com/d/2d5a7cb7fd559d8d972bd88db32669c0196d23f22d7afaafb0f63d099b589a3f?page=65) |
| U3, U4 TPS22919 | Behavioural: output ramp at 2.7 mV/µs (VIN 3.6 V) or 3.2 mV/µs (5 V). RON 0.2 Ω or 0.15 Ω (maximum, −40 to 85 °C). Input current equals output current. QOD 24 Ω. ON pin VIL ≤ 0.35 V, VIH ≥ 1 V | [TI data sheet, Rev. B, page 5](https://partsplanai.com/d/743c59b01fb0891d2d0f1faba779161cd2d2b6c18edf68e6d5b3279016240c84?page=5) and [page 4](https://partsplanai.com/d/743c59b01fb0891d2d0f1faba779161cd2d2b6c18edf68e6d5b3279016240c84?page=4) |
| U2 TCA9536 | P port in input mode: 100 kΩ ±20 % pull-up ([page 15](https://partsplanai.com/d/96e8633ff5d8b9a43dcbf5062e0f9db3058027a4ce8bf8aa8442e304792afe87?page=15)). Input current with pull-up up to −100 µA. VOH ≥ 2.6 V at −8 mA (VCC 3 V). SDA CIO ≤ 10 pF, SCL CI ≤ 5 pF ([page 5](https://partsplanai.com/d/96e8633ff5d8b9a43dcbf5062e0f9db3058027a4ce8bf8aa8442e304792afe87?page=5), [page 6](https://partsplanai.com/d/96e8633ff5d8b9a43dcbf5062e0f9db3058027a4ce8bf8aa8442e304792afe87?page=6)). I²C input rise time ≤ 1000 ns (Standard-mode) and ≤ 300 ns (Fast-mode), Cb ≤ 400 pF ([page 7](https://partsplanai.com/d/96e8633ff5d8b9a43dcbf5062e0f9db3058027a4ce8bf8aa8442e304792afe87?page=7)) | TI SCPS275A |
| IIS3DWB | Load of 1.3 mA (Idd max at 26.7 kHz ODR); VDD 2.1–3.6 V; VDD_IO ≤ VDD + 0.1 V | [ST DS12569 Rev 8, page 6](https://partsplanai.com/d/c73d5e0c9b9ec498955e4d409d2f1009e7a7949f36194001e1bd0fadc12f44df?page=6) |

MMBT3904 model check ([run_all.py](spice/run_all.py), `model_check`):

| Quantity | Model | Data sheet |
| --- | --- | --- |
| hFE at VCE 1 V, 0.1 / 1 / 10 mA | 96 / 133 / 160 | ≥ 40 / ≥ 70 / 100–300 |
| hFE at the low spread corner, 1 / 10 mA | 76 / 79 | ≥ 70 / ≥ 100 (the corner is pessimistic at 10 mA) |
| VCE(sat) at 10 mA / 1 mA | 0.087 V | ≤ 0.2 V |
| VBE(sat) at 10 mA / 1 mA | 0.743 V | 0.65–0.85 V |
| ts, data sheet test circuit (Figure 2) | 116 ns | ≤ 200 ns |

## 1. Speed inputs A and B: thresholds

**Circuit (track A, from gen.py):** J3 contact 3 connects to `PULSE_A` through R23 (0 Ω), with D5 from J3_3 to GND. From `PULSE_A`, R17 10k leads to `MID_A` and R18 10k to `BASE_A`. R19 10k and C6 100 pF go from `BASE_A` to GND. Q1 MMBT3904 has its emitter on GND and its collector on `RPM_A`. R20 10k pulls `RPM_A` up to V3, and `RPM_A` goes to XIAO D0 (GPIO1). The stage inverts.

- **Open-collector option (DNP):** R21 4k7 from `ENC_RAW` to `PU_A`, and D2 1N4148W with its anode on `PU_A` and its cathode on `PULSE_A`.
- **Track B:** the same with R26–R30, C8, Q2, D6 and D8. `RPM_B` also reaches D1 (GPIO2) through R33 (0 Ω).

**Stimulus:**

- A DC source on J3 swept from 0 to 6 V at −40, 25 and 85 °C.
- 300 Monte Carlo runs plus 2 extreme corners per temperature: R ±1 % uniform, BF and IS spread, V3 ±5 %.
- Then DC operating points for the assumed sensor levels over 62 samples × 3 temperatures × both input states.

Netlist: [speed_dc.cir](spice/netlists/speed_dc.cir).

**Result.** Input voltage at J3 at which the GPIO level is guaranteed (VIL/VIH of the ESP32-S3):

| Temperature | Input low: highest input with RPM ≥ VIH (min…max over the spread) | Input high: lowest input with RPM ≤ VIL (min…max) | Nominal midpoint |
| --- | --- | --- | --- |
| −40 °C | 2.12…2.29 V | 2.22…2.45 V | 2.26 V |
| 25 °C | 1.73…1.90 V | 1.84…2.05 V | 1.87 V |
| 85 °C | 1.36…1.53 V | 1.48…1.69 V | 1.52 V |

- **Worst case:** a sensor low level must stay at or below 1.36 V and a high level must reach at least 2.45 V.
- **Transition region:** about 0.1–0.2 V wide in each part, with no hysteresis. The nominal midpoint drifts by −5.9 mV/K, which is about 3 × the VBE coefficient.

![DC transfer](spice/figures/speed_dc_transfer.svg)

Assumed sensor levels against these thresholds, evaluated at every corner and temperature:

| Sensor | RPM with a high input (≤ 0.25 VDD) | RPM with a low input (≥ 0.75 VDD) | Result |
| --- | --- | --- | --- |
| 3.3 V push-pull | 0.023 VDD | 1.00 VDD | Pass; high margin 0.46 V |
| RS-422 driver used single-ended | 0.088 VDD | 1.00 VDD | Pass; high margin only 55 mV |
| 5 V push-pull | 0.016 VDD | 1.00 VDD | Pass; margins 1.56 V high, 0.86 V low |
| 24 V HTL, VOL ≤ 2.0 V | 0.009 VDD | **0.026 VDD** | **Fail:** a 2.0 V low reads as high at 85 °C. VOL must stay ≤ 1.35 V |
| Open collector, 4k7 + D2 to 5 V (4.4–5.25 V) | 0.020 VDD | 1.00 VDD | Pass; `PULSE_A` high level ≥ 3.17 V, margin 0.72 V |
| Open collector, 4k7 + D2 to 3.3 V (R32) | **0.956 VDD** | 1.00 VDD | **Fail at −40 °C:** `PULSE_A` high level only 2.16–2.43 V against a threshold of up to 2.45 V. In the same slow corner it passes at 25 °C (2.27 V) and 85 °C (2.36 V) |

**Limits:**

- The resistor TCR, the temperature coefficient of the ESP32-S3 thresholds and the board leakage are not modelled.
- The BJT spread is a parameter range, not a vendor statistical model.

## 2. Speed inputs: transient

**Stimulus:**

- The five source types above (the open collector at 5.0 V and at 4.4 V), each with 500 pF of cable.
- 10 kHz and 20 kHz at 50 % duty, and 10 kHz at 10 % duty (10 µs pulses).
- 9 corners: 25 °C nominal, and −40 and 85 °C with BF × 0.3 or × 1 and IS × 0.5 or × 2.
- The delay runs from the ideal source edge to the GPIO crossing the guaranteed level: VIL for a falling GPIO, VIH for a rising one.

Netlists: [speed_tran_pp5_20k.cir](spice/netlists/speed_tran_pp5_20k.cir), [speed_tran_oc5_20k.cir](spice/netlists/speed_tran_oc5_20k.cir) and the other `speed_tran_*` files.

**Result** (µs; the same at 10 and 20 kHz, min…max over the corners):

| Source | Sensor rising → GPIO low | Sensor falling → GPIO high | Duty distortion at 20 kHz (% of period) |
| --- | --- | --- | --- |
| 3.3 V push-pull | 0.55…1.04 | 0.23…0.45 | −1.6…−0.2 |
| 5 V push-pull | 0.34…0.54 | 0.28…0.55 | −0.5…+0.4 |
| 24 V HTL | 0.09…0.12 | 0.47…0.92 | +0.7…+1.7 |
| Open collector, 5.0 V | 1.87…3.14 | 0.18…0.44 | −5.9…−2.9 |
| Open collector, 4.4 V | 2.13…3.97 | 0.17…0.41 | −7.6…−3.5 |

- **Edges:** every edge was detected in every case, including the 10 µs pulses.
- **Open collector:** the rising sensor edge is an RC charge of 4k7 × (500 pF + 23 pF TVS), hence the 2–4 µs delays.
- **Track B** (`RPM_B` +6 pF), 5 V push-pull: 0.43 / 0.42 µs, against 0.43 / 0.39 µs on track A.
- **Criterion:** every edge detected, and the delay variation is small against the 20 µs edge timing noise the order analysis assumes. Pass.
- **Timestamps:** only the GPIO rising edge stays below 1 µs for every source type.

![Transient at 20 kHz](spice/figures/speed_transient_20k.svg)

**Noise check, no hysteresis.**

- **Stimulus:** the open-collector edge (5 V) with a sine between sensor ground and node ground: 0–400 mV at 100 kHz and 1 MHz, with 500 pF and with 3 nF of cable.
- **Result:** every case gives exactly one GPIO transition per edge. C6 with the 6.7 kΩ divider source (fc = 240 kHz) and the edge slope keep the output from toggling more than once.
- **Not covered:** slower edges, such as sine-shaped variable-reluctance sensors or several 10 nF of cable. Netlist: [speed_noise.cir](spice/netlists/speed_noise.cir).

![Noise check](spice/figures/speed_noise.svg)

## 3. Speed inputs: abuse cases

### DC overvoltage and reverse polarity

**Stimulus:** a source with 10 Ω series resistance swept from −30 to 35 V into track A, with sense sources in D5, R17 and the base ([speed_abuse_dc.cir](spice/netlists/speed_abuse_dc.cir)). Separately, a 30 V and a −24 V source limited to 50 mA.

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

**Criteria:**

- The TVS does not conduct in normal operation. The data sheet gives no continuous rating; it is rated for pulses only.
- The transistor and resistors stay inside their ratings.

**Results:**

- **Q1, R17, R18:** pass. Up to 35 V the base current stays at 1.44 mA or less, R17 at 23 mW or less, and the voltage across R17 at 15 V or less.
- **TVS:** fails from about 26.5 V and with a stiff reverse source.
- **Base without D5:** fails reverse polarity. B-E breakdown is not in the Gummel-Poon model; −8 V is the divider value, and the real junction breaks down near its VEBO and degrades hFE.

![DC abuse](spice/figures/speed_abuse_dc.svg)

### Surge and ESD

**8/20 µs surge.** An IEC 61000-4-5 current waveform injected at J3 ([speed_surge_8_20.cir](spice/netlists/speed_surge_8_20.cir)):

| Peak current | V(J3) peak | Data sheet VCL max | I(R17) peak | V(base) peak | Energy in R17 |
| --- | --- | --- | --- | --- | --- |
| 1 A | 36.2 V | 36 V | 1.77 mA | 0.71 V | 1.2 µJ |
| 3 A (IPPM) | 54.3 V | 70 V | 2.68 mA | 0.73 V | 1.9 µJ |

- **Model limit:** the model's RS was fitted at 1 A. At 3 A it clamps lower than the data sheet maximum; at 70 V, R17 would carry 3.5 mA.
- **Result:** pass. The base, Q1 and the GPIO are not stressed.
- **Limit:** surges above 3 A, for example 0.5 kV / 42 Ω on an unshielded line (about 12 A), exceed the TVS rating.

![8/20 µs surge](spice/figures/speed_surge_8_20.svg)

**ESD, 8 kV contact.**

- **Model:** 150 pF / 330 Ω, a 0.8 ns switch, a 5 nH lead, 1 nH TVS package inductance and 3 nH of trace to R23/R17. The TVS uses the TLP resistance ([speed_esd_8kV.cir](spice/netlists/speed_esd_8kV.cir)).
- **Result:**
  - TVS current: 38.6 A peak.
  - V(TVS die): 87 V.
  - Pin and `PULSE_A`: up to 0.55 kV for less than 1 ns. This is inductive ringing on the 1 pF pad nodes and partly a lumped-model artefact.
  - I(R17): 28 mA peak.
  - V(base): 0.71 V peak. The GPIO only switches briefly.
- **Criterion:** pass (base and GPIO safe; the PESD24VS1UA is rated for 23 kV contact discharge).

![ESD 8 kV](spice/figures/speed_esd_8kV.svg)

### Open input and back-powering

- **Open input (J3 unconnected):**
  - −40 °C: `RPM_A` = 3.30 V.
  - 85 °C: `RPM_A` = 3.27 V. This includes a pessimistic Q1 leakage of 4.5 µA (ICEX 50 nA at 25 °C, doubled every 10 K) and the 50 nA GPIO leakage.
  - **Result:** the level is defined high. Pass.
- **Node unpowered, sensor still driving** (V3 held near 0 V by the unpowered XIAO, modelled as 100 Ω): with 5 V or 24 V on J3, 2.2 µA flows from `RPM_A` into V3 and `RPM_A` sits at 22 mV. The transistor stage isolates the sensor from the rail. Pass.

## 4. I²C to the load card

**Circuit:** R12 and R13 (4k7) pull SDA and SCL up to V3. The bus connects the XIAO D4/D5, U2 TCA9536, J1 contacts 4 and 6 (open on the IIS3DWB board) and J2 contacts 3 and 4 to the load card.

**Bus capacitance estimate (assumption):**

| Contribution | Capacitance |
| --- | --- |
| ESP32-S3 pin | 2 pF |
| TCA9536 SDA / SCL | ≤ 10 / ≤ 5 pF |
| XIAO and carrier traces | about 10–15 pF |
| J1 and J2 stubs | about 4 pF |
| **Board total** | **about 25–40 pF** |
| Plug-in load card | +10–20 pF |
| 1 m cable | +50–100 pF |

**Stimulus:** an open-drain driver (25 Ω switch) with 4k7 or 2k2 and Cb = 25–400 pF. The rise time is measured from 30 to 70 % ([i2c_rise.cir](spice/netlists/i2c_rise.cir)).

| Cb | tr, 4k7 | Time to ESP32 VIH (75 %), 4k7 | tr, 2k2 | Standard-mode / Fast-mode, 4k7 |
| --- | --- | --- | --- | --- |
| 25 pF | 100 ns | 163 ns | 47 ns | pass / pass |
| 50 pF | 199 ns | 325 ns | 93 ns | pass / pass |
| 100 pF | 398 ns | 650 ns | 186 ns | pass / **fail** |
| 200 pF | 797 ns | 1299 ns | 373 ns | pass / **fail** |
| 400 pF | 1593 ns | 2597 ns | 746 ns | **fail** / **fail** |

- **Limits with 4k7:** Fast-mode up to 75 pF, Standard-mode up to 251 pF (tr = 0.8473 RC).
- **2k2:** stays within the 3 mA sink current at 0.4 V (1.5 mA).
- **Fall times:** always short. With the ideal switch they come out below the 20 × VDD/5.5 ns Fast-mode minimum, so the real fall time is set by the driver and was not judged.

![I²C rise](spice/figures/i2c_rise.svg)

**Unpowered load card (V1.1 finding R3).** This case assumes the card's I²C device is supplied from `VMEAS`.

- **Model:** a CMOS ESD diode from SDA to `VMEAS`, with `VMEAS` off and held by the TPS22919 QOD (24 Ω).
- **Result:** V(SDA) = 0.69 V and V(VMEAS) = 13 mV. This is below the ESP32 VIL of 0.83 V, so the bus is stuck low until `VMEAS` is on, and `VMEAS` can only be switched on over this bus.
- **Applies if:** the card takes its logic supply from J2 pin 12 instead of `VLOG` (pin 1).

## 5. Supplies

**Circuit:**

- **U3:** TPS22919 from V3 to `SW_M`, then R3 (0 Ω) to `VMEAS` on J2 pin 12. C2 1 µF is at the input and C3 1 µF at the output. The ON pin is driven by U2 P0, with R1 2k7 to GND.
- **U4:** TPS22919 from `VIN_E`, which is V5 (VBUS) through R31, to `SW_E`, then R4 to `ENC_RAW`. C4 and C5 are 1 µF, and R2 2k7 pulls the ON pin to GND. U2 P1 drives it.
- **Also on V3:** C7 4.7 µF and C1 100 nF.
- **Not on the board:** a regulator, reverse-polarity protection and a `VMEAS` divider. V3 and VBUS come from the XIAO.

### Turn-on and inrush

**Stimulus and assumptions:**

- XIAO 3V3 and 5V as ideal sources with 0.1 Ω output resistance.
- Load card: 10 µF and 20 mA. Sensor on `ENC_RAW`: 1 µF and 30 mA.

Netlist: [supply_turnon.cir](spice/netlists/supply_turnon.cir).

| Switch | Inrush peak | Supply dip | Output rise, 10–90 % | Final voltage |
| --- | --- | --- | --- | --- |
| U3 `VMEAS` | 50 mA | V3 −5.0 mV | 0.98 ms | 3.294 V |
| U4 `ENC_RAW` | 36 mA | V5 −3.7 mV | 1.25 ms | 4.992 V |

- **Turn-off:** the QOD discharges `VMEAS` (24 Ω, 11 µF assumed) from 90 % to 10 % in 0.51 ms.
- **Criteria:** V3 dip < 50 mV and inrush < 100 mA. Pass.
- **Limit:** the dip depends on the XIAO regulator's output impedance, which was not modelled.

![Supply turn-on](spice/figures/supply_turnon.svg)

### TPS22919 ON pins

| U2 P0/P1 state | ON pin voltage | Limit | Result |
| --- | --- | --- | --- |
| Input, 100 kΩ pull-up −20 % (80 kΩ), R1/R2 +1 % | 0.109 V | ≤ 0.35 V | Pass |
| Input, worst-case pull-up current 100 µA | 0.273 V | ≤ 0.35 V | Pass, 77 mV margin |
| Output high, VOH 2.6 V minimum | 2.55 V | ≥ 1.0 V | Pass |

- **Worst-case current:** the 100 µA is the data sheet maximum across 1.65–5.5 V. At 3.3 V it is lower, so the real margin is larger.
- **Start-up:** the switches stay off until the firmware drives P0/P1. This matches the README note "Clear P0 and P1 latches before setting outputs".

### Vibration board supply filter

**Circuit (vibration board):** R2 4R7 runs from V3 to VS. C1 and C2 (100 nF) and C3 (1 µF) decouple VS. VS supplies the IIS3DWB VDD and VDD_IO.

- **Model:** C3 derated to 0.7 µF at 3.3 V (assumption). ESR 10–20 mΩ and ESL 0.6 nH per capacitor. 1.3 mA load.
- **Netlist:** [vibration_vs_filter.cir](spice/netlists/vibration_vs_filter.cir).

| Frequency | 1 kHz | 10 kHz | 100 kHz | 1 MHz | 10 MHz |
| --- | --- | --- | --- | --- | --- |
| VS/V3 | 0.0 dB | −0.3 dB | −9.1 dB | −28.6 dB | −46.6 dB |

- **Corner and DC drop:** the −3 dB corner is at 38 kHz with no peaking, and the DC drop is 6.1 mV at 1.3 mA.
- **Supply range:** VS stays above the IIS3DWB minimum of 2.1 V for any V3 ≥ 2.11 V.
- **VDD_IO:** VDD_IO ≤ VDD + 0.1 V is met because both pins sit on the same net.
- **Result:** pass.

![VS filter](spice/figures/vibration_vs_filter.svg)

## What remains unverified

- **The speed sensor itself:** output type, levels, supply, cable length and capacitance, pulses per revolution and maximum rate. Every speed result rests on the [assumed sensor types](#assumptions).
- **The load card:** its I²C capacitance, its pull-ups, its supply pin (`VLOG` or `VMEAS`), its input capacitance and its load current.
- **The XIAO side:** the 3V3 regulator's tolerance and output impedance, and the transmit current bursts. The board contains no part of that path.
- **Models:**
  - The MMBT3904 model is the vendor PSpice Q2N3904 reproduced from the public library. Only the data sheet points in the table above were checked.
  - The 1N4148W model was not checked against a data sheet.
  - The PESD24VS1UA model is a fit to three data sheet points. B-E reverse breakdown is not modelled.
  - The TPS22919 model is behavioural, from typical slew rates.
- **ESP32-S3 inputs:** hysteresis and the temperature dependence of VIH/VIL are not specified, so they are not modelled.
- **Layout effects:** coupling into `MID_A`/`MID_B` and the ground return. These belong to the layout and signal-integrity reviews (V1.1 R4/R5).
- **Thermal limits:** the PESD24VS1UA has no continuous power rating, so "destroyed" above means outside its rating, not a simulated failure.
- **Bench confirmation** of the thresholds at −40 and 85 °C and of the edge timing with the real sensor and cable.
