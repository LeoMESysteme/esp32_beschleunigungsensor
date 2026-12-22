# Modular sensor PCB: V1.1 part selection for the speed inputs and J2

[Carrier Rev A, the current design](../../hardware/v1/README.md) · [V1.1 rework plan](modular-sensor-pcb-v1.1.md) · [Verification](../../hardware/v1/verification/README.md)

This page chose the parts for two circuits of the planned V1.1 board on 2026-12-18: the speed inputs and the protection of the I²C bus to a load card. The speed inputs live on in carrier Rev A. The load card does not.

| Section | Still valid for Rev A? |
| --- | --- |
| [1. Speed input per channel](#1-speed-input-per-channel-d4) | Yes. Rev A uses the chosen parts in variant (a), 22k / 33k. The part references differ, see below |
| [2. J2 I²C isolation](#2-j2-i2c-isolation-d5) | No. Rev A has no port J2 |
| [3. Open risks](#3-open-risks) | Points 1 to 5 and 7 yes |
| [4. Review corrections](#4-review-corrections) | Points 2 and 3 yes. Rev A has no resistor in the buffer outputs, because each output has its own GPIO |

| Function | On this page (channel A / B) | Rev A (channel A / B) |
| --- | --- | --- |
| Input TVS TSD36 | D5 / D6 | D4 / D5 |
| Series resistor Rs | R17 / R26 | R16 / R17 |
| Resistor to ground Rb | R19 / R28 | R18 / R19 |
| Clamp BZX384-C5V1 | D9 / D10 | D6 / D7 |
| Filter capacitor 100 pF | C6 / C8 | C10 / C11 |
| Schmitt buffer 74LVC1G17 | U5 / U6 | U5 / U6 |
| Open-collector pull-up and diode | R21, D2 / R30, D8 | R20, D8 / R21, D9 |

An independent review on the same day found no blocker. Its corrections in [section 4](#4-review-corrections) take precedence over sections 1 to 3. For the margins of each encoder type see [which encoder fits](../../hardware/v1/verification/README.md#which-encoder-fits-the-speed-input). Datasheet references use the format `[doc-prefix p.N]`; the full hashes are listed under Sources.

## 1. Speed input per channel (D4)

### Chosen parts

| Function | MPN | Package | Key ratings (source) |
| --- | --- | --- | --- |
| Input TVS | **TI TSD36DYFR** | SOD-323 (DYF). Pin 1 = IO (cathode), pin 2 = GND | VRWM 36 V (I < 50 nA over the full temperature range). VBR ≥ 37.1 V. ILEAK 20 nA max at 36 V, 25 °C. VCLAMP max 44 V at 1 A, 59 V at 5 A, 67 V at 7 A (8/20 µs). PPP 300 W, IPP 7 A. TA −55 to 150 °C. Sources: [TSD p.8], [TSD p.4], [TSD p.3], [TSD p.17] |
| Alternative TVS | Nexperia PESD36VS1UJ | SOD323F (flat leads; check the footprint) | VRWM 36 V, VBR 38.2–39.8 V, IRM 10 nA max, VCL 58 V at 1 A / 80 V at 2.5 A, only 150 W / 2.5 A [PESD p.2–4] |
| Input clamp | **Nexperia BZX384-C5V1** | SOD-323 | VZ 4.80–5.40 V at 5 mA. IR 2 µA max at VR = 2 V. Cd up to 300 pF. SZ up to +1.2 mV/K [BZX p.5] |
| Schmitt buffer | **Nexperia 74LVC1G17GW** (non-inverting) | TSSOP5 / SOT353-1 | Pins: 1 n.c., 2 A, 3 GND, 4 Y, 5 VCC [LVC p.3]. VI abs max −0.5 to +6.5 V; the lower limit may be exceeded if IIK stays within −50 mA [LVC p.4]. VI 0–5.5 V recommended at any VCC. TA up to 125 °C [LVC p.5]. II ±1 µA at VI = 5.5 V, VCC = 0–5.5 V. IOFF ±2 µA at VCC = 0 [LVC p.5–6] |

TI SN74LVC1G17 (SCES351Y) is a second source with the same pinout. Its threshold table is laid out differently; this document did not use it.

### Circuit per channel

References are given as channel A / channel B. New designators are proposals and avoid those in the current carrier BOM (R34 and R35 are now the J1 `INT2`/`CS2` bridges).

```
J3.3/J3.4 ─ R23/R24 0R ─┬─ PULSE ─ Rs (R17/R26) ─┬─ IN ──────────── U5/U6 pin 2 (A)
                        │                        ├─ Rb (R19/R28) ─ GND
                    D5/D6 TSD36                  ├─ C6/C8 100p C0G ─ GND
                    (K=PULSE)                    └─ D9/D10 BZX384-C5V1 (K=IN) ─ GND
OC option: VSENS(5 V, R31 only) ─ R21/R30 2k2 ─ D2/D8 1N4148W ─► PULSE
U5/U6: pin 5 = 3V3 with C9/C10 100n, pin 3 = GND, pin 4 (Y) → RPM_A (GPIO1) / IRQ bridge R33 (GPIO2)
```

- **Remove:** Q1, Q2, R18, R27, R20 and R29. The output is no longer inverted: a high signal at the connector now gives a high GPIO, so the firmware edge polarity must change.
- **Divider by population:**

| Variant | Rs (R17/R26) | Rb (R19/R28) | k = Rb/(Rs+Rb) | Rth |
| --- | --- | --- | --- | --- |
| (a) 5 V push-pull / 5 V OC | 22k 1 % | 33k 1 % | 0.600 | 13.2 kΩ |
| (b) 24 V HTL | 39k 1 % | 10k 1 % | 0.204 | 7.96 kΩ |
| (c) 3.3 V push-pull (optional) | 22k | DNP | 1.000 | 22 kΩ |

**Clamp concept.** The LVC input has no clamp diode to VCC, so D9/D10 limits IN with respect to GND. The highest TVS clamp level is 67 V at 7 A.

- Variant (a): (67 − 5.1)/22k gives 2.8 mA in the Zener. At 2.8 mA, VZ is at most 5.40 V, specified at 5 mA. Add the maximum temperature coefficient over +60 K (+72 mV) and the worst case is about 5.47 V. That is below the 5.5 V recommended maximum and the 6.5 V absolute maximum.
- Variant (b): 1.3 mA, with the same result.
- When 3V3 is off, the input still stays ≤ 5.5 V, so the Ioff condition holds and nothing back-feeds the 3V3 rail. This is why a Schottky to 3V3 was not used.

**Rs power.**

| Case | Variant (a), 22k | Variant (b), 39k |
| --- | --- | --- |
| Surge, 62 V across Rs for about 20 µs | 0.17 W peak | about 0.1 W peak |
| Continuous 36 V fault (TVS standoff) | 43 mW, Zener 1.25 mA / 6 mW | 24 mW |

A 0603 resistor rated 0.1 W is enough. Use a series with a working voltage of at least 75 V. This is **not verified** from a resistor datasheet.

**Normal HTL highs (b).** At 24 V, IN is 4.9 V. At 30 V, IN would be 6.1 V; the Zener clamps it to about 5.1 V at 0.13 mA. No rail injection.

**Open-collector option.** Use OC only with R31 (5 V). With R32 (3.3 V), the high level is about 2.6 V, which is below the maximum rising threshold.

### Thresholds at the connector (−40 to 85 °C)

The Nexperia table gives VT values only at VCC = 3.0 V and 4.5 V [LVC p.6, checked against the page image]. The values for 3.3 V are **linearly interpolated, not guaranteed**:

| Parameter | Value at 3.3 V (interpolated) |
| --- | --- |
| VT+ | 1.40–1.84 V |
| VT− | 0.97–1.36 V |
| VH | ≥ 0.33 V |

Connector threshold = VT/k. Add ±1.2 % for 1 % resistors.

| Case | Rising (V) | Falling (V) | Hysteresis min | Margin check |
| --- | --- | --- | --- | --- |
| (a) 5 V push-pull | 2.33–3.07 | 1.61–2.27 | 0.55 V | VOH ≥ 4.5 V: margin 1.4 V. VOL ≤ 0.5 V: margin 1.1 V |
| (a) OC, R21 2k2 to 5 V | 2.33–3.07 | 1.61–2.27 | 0.55 V | High ≥ (4.75 − 0.75)·55/57.2 = 3.85 V: margin 0.78 V. Low ≈ VCE(sat) ≤ 0.4 V: margin 1.2 V. VF(D2) ≤ 0.75 V is **assumed, not checked** |
| (b) 24 V HTL | 6.86–9.02 | 4.75–6.66 | 1.6 V | Also works for 12 V HTL (VOH ≥ 10 V) |
| (c) 3.3 V push-pull | 1.40–1.84 | 0.97–1.36 | 0.33 V | — |

If VCC is allowed to vary from 3.0 to 3.6 V (3.0 V row and 3.6 V extrapolation), the bounds widen:

| Parameter | Range |
| --- | --- |
| VT+ | 1.29–1.97 V |
| VT− | 0.88–1.40 V |
| (a) rising / falling | 2.15–3.28 V / 1.47–2.33 V |
| (b) rising / falling | 6.3–9.7 V / 4.3–6.9 V |

The OC margin stays above 0.5 V.

### Glitch filter

- **RC:** C6/C8 = 100 pF C0G. D9/D10 adds up to 300 pF [BZX p.5]. The resulting time constant is 1.3–5.3 µs in (a) and 0.8–3.2 µs in (b). At 10 kHz the half period is 50 µs, and a 10 % duty pulse is 10 µs, so edges stay intact. The delay to the threshold is below about 3 µs.
- **Firmware:** set the PCNT glitch filter to `pcnt_glitch_filter_config_t.max_glitch_ns = 2000` (2 µs) with `pcnt_unit_set_glitch_filter()`, before `pcnt_unit_enable()`. A value that is too large returns `ESP_ERR_INVALID_ARG` (ESP-IDF release-v6.0 PCNT docs via Context7; the served page was the C6 one). Use 1 µs if pulses below 10 µs are expected.

## 2. J2 I2C isolation (D5)

**Choice: TI TCA9517DGKR, VSSOP-8 (DGK), new U7.**

| Pin | Name | Connect to |
| --- | --- | --- |
| 1 | VCCA | 3V3 (MCU side), C11 100n |
| 2 | SCLA | SCL (MCU, U2, R13) |
| 3 | SDAA | SDA (MCU, U2, R12) |
| 4 | GND | GND |
| 5 | EN | VMEAS through a 0R link (internal pull-up to VCCB) |
| 6 | SDAB | J2 SDA, R36 4k7 to VMEAS |
| 7 | SCLB | J2 SCL, R37 4k7 to VMEAS |
| 8 | VCCB | VMEAS (also the device supply), C12 100n |

Sources: pinout and supply roles [TCA p.4]. VCCA 0.9–5.5 V, VCCB 2.7–5.5 V, TA −40 to 85 °C, IOL 6 mA max [TCA p.5].

**Why this part:**

- With VMEAS off, VCCB = 0 and the whole device is unpowered. The datasheet lists "High-Impedance I2C Pins When Powered-Off", and all I/Os tolerate 5.5 V "even when the device is unpowered (VCCB and/or VCCA = 0 V)" [TCA p.1].
- EN low gives "Outputs disabled" [TCA p.11].
- U2 stays on the A side, so it never sees the J2 bus and stays reachable.
- The A side drives a hard low (VOL ≤ 0.2 V at 6 mA) and needs no offset [TCA p.3, p.6], so the MCU bus is not degraded.
- Leakage on the A side when powered is ±1 µA at VI = VCC and 10 µA at 0.2 V [TCA p.6].

**Constraints:**

- **Offset low on the B side.** The B side drives a "buffered low" of 0.45–0.6 V [TCA p.6]. J2 devices see 0.52 V typical, which is below 0.3·VDD.
- **No incompatible devices on J2.** J2 cards must not put a static-offset buffer or a rise-time accelerator on the bus, and two B sides must never be connected [TCA p.3, p.12].
- **EN timing.** EN should change only while the bus is idle [TCA p.6, p.11]. VMEAS switches after the STOP of the U2 write, so this holds. The firmware must wait for the TPS22919 ramp before accessing J2.

**Alternatives (not checked in PartsPlan):**

- NXP PCA9517A: the same function class.
- TI TCA9617A: Fast-mode Plus.
- PCA9306: FET translator with EN. It has no offset, but its isolation when off depends on the EN/VREF2 network.
- Fallback from D5: power J2 devices from VLOG only.

## 3. Open risks

1. The thresholds at 3.3 V are interpolated. Measure VT± on the prototype at both temperature extremes if possible.
2. The forward voltage of D2/D8 at about 80 µA and −40 °C is not taken from a datasheet. The OC margin depends on it.
3. The voltage and pulse ratings of the 0603 resistors are not verified (62 V peak across Rs).
4. A sustained voltage above 36 V, for example a 48 V miswire, will destroy the TSD36. For the battery build, consider a PTC or fusible resistor in R23/R24.
5. The BZX384 Cd of up to 300 pF is uncharacterised at the operating bias; the condition of footnote [1] was not read. Check the edge timing at 10 kHz on the bench.
6. TCA9517 leakage on the A side with VCCB = 0 and VCCA = 3.3 V is stated qualitatively only (high-impedance), with no number. Package 3 bench test: VMEAS off, J2 card unpowered, U2 must still be reachable.
7. The output polarity is reversed compared with V1. Update the firmware and the README pin map ("inverting input stage").
8. PESD36VS1UJ is SOD323F, not SOD-323. If it is used, check it against the current land pattern.

## 4. Review corrections

Independent review of 2026-12-18. No blocker. Apply these before drawing packages 2 and 3:

1. **J2 SPI lines are not isolated.** J2 also carries SCK, MOSI, MISO, CS2 and DRDY, shared with the IIS3DWB and the Wio-SX1262. An unpowered card clamps them as in R3; the TCA9517 only covers SDA and SCL. Put 0 Ω links in the J2 SPI lines (DNP by default) or require that card SPI I/O runs from `VLOG`.
2. **The open-collector margin is smaller than stated.** With VBUS at 4.4 V the high level is about 3.5 V against a rising threshold of up to 3.07 V (3.28 V at VCC 3.6 V): 0.2–0.4 V instead of 0.78 V. Use 22k/47k for the OC population or a Schottky for D2/D8.
3. **Variant (c) floats with J3 open.** Fit Rb = 100k instead of leaving it out.
4. **The buffer output is push-pull on the shared `IRQ` net.** R33, R14 and R15 join speed track B, IIS3DWB INT1 and J2 DRDY on GPIO2; since the DF40 change, R34 adds J1 `INT2`. Add 470 Ω–1 kΩ in series with each buffer output so that two closed links cannot short two drivers. The firmware in `main` reads the FIFO on a timer and leaves INT1 unused, so R33 fitted by default stays consistent.
5. **Do not tie the TCA9517 EN to `VMEAS`.** A card holding the bus low while it powers up would pull the MCU bus low. Drive EN from the unused U2 P2 with a 10 kΩ pull-down and enable it after the card has settled.

Minor:

- At a 24 V HTL high the buffer input sits near 4.2–4.4 V with about 70–90 µA in the Zener (typical knee, [BZX p.9]), not 4.9 V. Switching is unaffected.
- Risk 5 is answered: the 300 pF Zener capacitance is specified at VR = 0 V, 1 MHz [BZX p.6].
- The Zener surge current in variant (b) is 1.08 mA, not 1.3 mA.
- Keep the TVS on the connector side of the link resistor, as the V1 generator already places it.

Confirmed by the review: the threshold interpolation and connector values [LVC p.6], the clamp below 5.5 V without back-feeding the unpowered 3V3 rail, the TSD36 negative clamp [TSD p.1, p.8], about 3.5 µJ surge energy in Rs, and the TCA9517 A side with the hard low on the MCU bus [TCA p.3, p.6]. Still unverified: the 0603 resistor voltage rating and the 1N4148W forward voltage when cold.

## Sources (PartsPlan)

| Key | Document | doc_sha256 | Pages |
| --- | --- | --- | --- |
| LVC | Nexperia 74LVC1G17, Rev. 16.1, 3 Sep 2024 | b7643dcfc12cbdf9fb967ec2a72c2d8e812707aa4a97e6aa9795946b498f7a86 | 3, 4, 5, 6 |
| TSD | TI TSDxx, SLVSH43C | 2b975384cf4f982cbf4beeac5ceebf35ddc279f89fe2a3918f3cbe1043937a52 | 1, 3, 4, 8, 17 |
| PESD | Nexperia PESD36VS1UJ, 17 Apr 2023 | 9421505931ae44e9e94fbe8faa6a0067f41f7fd2ba0138b6f94a7b352fb611b4 | 1–4 |
| BZX | Nexperia BZX384 series, Rev. 4 | a381ee1ec1ad5a2b2a77d1888ef95e846891aafd2f3d159b620c641cec395cdb | 5 |
| TCA | TI TCA9517, SCPS242D | 7c3ae250cc95b2eeec87fbb371082119da3264371803d825f0747a088b7cd249 | 1, 3, 4, 5, 6, 11 |
