# Order analysis and bearing diagnosis on the node

[Illustrated explanation](order-analysis-explained.md) · [Bearing diagnosis at a glance](../bearing-diagnosis.md) · [Interval mode and operating modes](intervallbetrieb-und-betriebsarten.md) · [Resources, latency and optimisation](ressourcen-und-optimierung.md) · [Prototype](../../tools/research/order_analysis/) · [Result format](../../tools/research/order_analysis/contract.md)

> **Status, 2026-12-25: design and study, with a first version on trial in the firmware.** The Python prototype has the package R rules. The [C++ bearing core](bearing-core.md) computes envelope, order spectrum and rules on the node, with speed pulses from GPIO1, but only after `bearing on`. It changes no trigger and was tested on the node only with test pulses and a sensor without a damaged bearing. Nothing was validated on a target machine. Sections 3 and 4 report the earlier simulated study. The [real-bearing test](../research/real-bearing-data.md) and the [improvement study](../research/bearing-detection-improvements.md) report the results on public recordings. [Reproduce the numbers](#12-reproduce-the-numbers)

The node shall name the suspected bearing component from one vibration axis and the shaft speed, while the speed varies. This page is for whoever builds or reviews that function. It recommends a method, gives its limits and lists what the speed sensor, the board and the firmware need. **New to the topic?** Start with the [illustrated explanation](order-analysis-explained.md).

| Key number | Value | Kind |
| --- | --- | --- |
| Window and axes | 10.65 s, one axis | recommendation |
| Weakest race or ball impact found in every window | 0.02 g, default bearing, impacts at 3 kHz | simulated |
| Wrong part, default bearing | 0 of 1,064 windows | simulated |
| Wrong part, nine geometries with random slip (the default is one of them) | 166 of 5,670 windows | simulated |
| False alarms on the noise of a still sensor | 0 of 464 windows | simulated on a bench recording |
| False alarms on healthy bearings of public test rigs | **61 of 113 recordings** | [measured by others](../research/real-bearing-data.md) |
| Speed range | 96 to 2000 rpm with the present envelope module | computed |
| Speed sensor | one pulse per revolution | simulated |
| Speed error allowed with the shaft lines taken out | ±0.5 % at about 100 revolutions, about ±0.2 % at 266 | measured, computed |
| Computing time per axis and window | 0.44 s at 1500 rpm | measured on 2026-12-23, the estimate was 0.9 s |

**In short:**

- **Method.** Time-stamp the speed pulses, convert them to shaft angle, sample the envelope at equal angle steps and look for lines at the bearing orders. The line width then stays at 1.6 spectrum steps for any speed ramp. Without it a 2 % ramp already halves the line in the default cycle window.
- **Precondition.** Every detection figure assumes that the impacts excite a resonance at 3 kHz, inside the fixed envelope band of 2–4 kHz. On a machine the band must be chosen from a measurement.
- **Measurement time.** The default cycle window of 10.65 s is enough and needs no extra measurement. It found simulated outer race, inner race and rolling element impacts of 0.02 g peak in every valid window. A 5 s window missed a quarter to half of the weak rolling element faults.
- **Rolling element faults are the weak point.** The figure above holds for an even impact train. Inside a load zone of 120° the same fault needed 0.08 g.
- **Wrong components, default geometry only.** None in 1,064 valid windows with load zones, double impacts, two faults and random slip, which were run once after the rules were fixed. In the other tables 3 of 9,300 valid windows had one, two of them a cage fault near the threshold, reported as or with another component.
- **Other geometries: revised rules, one known gap.** Package R added rules for shaft-modulated outer race faults, harmonics of fault lines and impacts once or twice per revolution. In a final run on nine geometries with random slip, 166 of 5,670 valid windows had a wrong component, against 1,127 with the first rules, and shaft impacts without a bearing fault raised no suspect (0 of 810). Geometries without an order near a whole shaft order had at most 2 such windows; on the others up to 71 of 702 remain, and a configuration check names these geometries ([section 3.9](#39-other-geometries-and-the-package-r-rules)).
- **False alarms.** None in 464 valid healthy windows of 10.65 s. The largest healthy score was 12.3 dB against the threshold of 16 dB. This holds for the bench noise only, which has no shaft-related content in the envelope band, and the windows are not independent.
- **Speed sensor.** One pulse per revolution is enough. More pulses did not improve the result. Edge timing must stay within 1.5 % of the pulse interval (standard deviation), and at most 0.3 % of the pulses may be missing.
- **Limits.** 17 revolutions per window: 96 rpm for 10.65 s. The highest speed depends on the envelope path: 2000 rpm with the present envelope module, about 5600 rpm with a 2.5 kHz envelope. Speed may change by a factor of 2.4 within the window. The sensor sample rate must be known to 0.3 %.
- **Cost on the ESP32-S3.** 0.44 s of computing per axis and window at 1500 rpm, [measured](bearing-core.md#measured-on-the-board) (the estimate was 0.9 s), and about 0.6 MiB of PSRAM beside the raw capture for a streaming implementation (*estimate*).
- **Speed accuracy for the firmware port.** For shaft-locked envelope removal, keep the mean speed error within ±0.5 % and the drift of that error below 0.5 % within the window. That was tested at about 100 revolutions; at 266 (10.65 s at 1500 rpm) about ±0.2 % is needed. Use measured pulses on the node. The sensorless fallback remains a research option.

## 1. Recommendation

1. **Use pulse time stamps and angle resampling** as the method for V1.1. It is the only variant in the study that keeps its resolution under a speed ramp and that fails visibly when its input is bad.
2. **Analyse one axis** per cycle, the one in the load direction of the bearing housing. Three axes cost three times the computing time and are an option, not a requirement.
3. **Keep the cycle window of 106,496 samples** (10.65 s at 10 kHz) from the cycle result draft on the cycle result branch, commit `3cdabb0`. Shorter windows are possible down to 5 s with less sensitivity.
4. **Ask for one pulse per revolution** from the speed sensor, on track A. Track B is not needed for the diagnosis.
5. **Report the component, not a place.** The result names outer race, inner race, rolling element or cage with a score. The score is a heuristic contrast, not a probability.
6. **Report rolling element and cage indications with low confidence.** Keep their scores as diagnostic hints. An alarm requires separate evidence from a race or a rise above the healthy level. See [section 2.1](#21-rules-for-the-firmware-port).

## 2. Method

The table describes the package R research baseline used in the synthetic study. The changes for the node follow in [section 2.1](#21-rules-for-the-firmware-port).

| Step | What happens | Parameters in the prototype |
| --- | --- | --- |
| 1. Pulses | Check the pulse times, repair single missing pulses, build shaft turns over time | at least 10 pulses and 16 complete revolutions between the first and the last pulse |
| 2. Envelope | Band-pass around a structural resonance, magnitude of the analytic signal | 2–4 kHz, *assumed*: the simulated resonance is at 3 kHz |
| 3. Low-pass | Limit raw signal and envelope to 32 orders at the lowest speed in the window | at most 2 kHz |
| 4. Angle resampling | Interpolate both signals at equal angle steps over whole revolutions | 128 points per revolution, 64 give the same result |
| 5. Order spectrum | Hann window and FFT. The step is 1 / revolutions | up to 12 orders |
| 6. Orders | BPFO, BPFI, BSF and FTF as multiples of the shaft speed from ball count, ball and pitch diameter and contact angle | outer race fixed |
| 7. Score | Largest envelope line within ±2.5 % of the order, relative to the median of the lines up to 1.5 orders around it. The rolling element takes the larger score of 1× and 2× its order | suspect from 16 dB |
| 8. Patterns | Four rules decide whether a line belongs to the pattern of another component: comb, shaft comb, sideband and modulation | lines compared at half height |

The code is [analysis.py](../../tools/research/order_analysis/analysis.py). The exact rules are in the [result format](../../tools/research/order_analysis/contract.md#scoring-rules). The raw order spectrum is computed and delivered for display, but only the envelope spectrum is scored.

**Why the rolling element is scored twice.** A defect on a rolling element meets the outer and the inner race once per spin each, so the impacts come at twice the spin order. With two equal impacts per spin the line at the spin order itself disappears.

**Why the pattern rules.** One fault puts lines at several orders, and some of them fall on the order of another component:

| Rule | Pattern | What it prevents |
| --- | --- | --- |
| Comb | An impact train puts a line at every multiple of its order. The rule measures the spacing from the lines. It requires a whole multiple of two or more, the comb's own first three lines and a neighbour line on each side | A cage fault reported as outer race or rolling element: the outer race order is always the ball count times the cage order |
| Sideband | A fault that passes through a load zone has sidebands at the shaft order (inner race) or the cage order (rolling element) on both sides of its line | An inner race fault reported as outer race, and a rolling element fault reported as inner race, when a sideband falls on that order |
| Modulation | Cage sidebands on both sides of a rolling element line, without a complete cage comb | A rolling element fault in a load zone reported as cage |

**Default geometry of the study:** 9 balls, ball diameter 8 mm, pitch diameter 40 mm, contact angle 0°. The orders are 3.6 (outer race), 5.4 (inner race), 2.4 (rolling element) and 0.4 (cage). This geometry is a hard case for the rules: the rolling element order is six times the cage order, the inner race order minus three shaft orders is the rolling element order, and twice the rolling element order plus the cage order is 5.2, which slip moves into the window of the inner race order. **The first rules were set and tested on this geometry only;** package R revised them on other geometries ([section 3.9](#39-other-geometries-and-the-package-r-rules)). Every "no wrong component" outside section 3.9 refers to the default geometry. [Section 3.9](#39-other-geometries-and-the-package-r-rules) shows other geometries.

### 2.1 Rules for the firmware port

1. **Reject unusable cycles before scoring.** Check the raw counts of the selected axis before resampling, using the configured sensor full scale for clipping. Reject clipping, dropouts, a flat signal or an RMS far below the learned healthy level of that axis when available, and a dominant isolated knock. Failed pulse checks or speed outside the configured range also invalidate the diagnosis. Report the reason with `quality.state = invalid` and leave bearing scores unavailable. The prototype thresholds are in the [cycle rejection study](../research/bearing-detection-improvements.md#22-unusable-cycle-rejection-adopt).
2. **Remove the shaft-locked part of the envelope by default.** After angle resampling over complete revolutions, average the envelope at each shaft angle and subtract that average revolution from every revolution before windowing and computing the envelope order spectrum. Apply the package R scoring rules to the resulting spectrum. With the planned power-of-two FFT grid, use the equivalent tested procedure that zeros the whole-order bins in the unwindowed envelope spectrum and then applies the Hann window in the frequency domain. Keep the raw order spectrum for display. A fault line within about one spectrum step of a whole order can be suppressed along with the shaft harmonics. See the [envelope study](../research/bearing-detection-improvements.md#21-shaft-locked-envelope-removed-adopt) and the [speed requirement](#6-speed-sensor-requirements-for-j3).
3. **Report rolling element (BSF) and cage (FTF) as hints.** After scoring and applying the pattern rules, keep the component score and surface a hint where the baseline would raise a suspect. The research variant uses `noted = true`, caps confidence at 0.25 and clears `suspect` for these components. A hint alone cannot trigger an alarm. The final rule for combining it with race evidence or a rise above the healthy level remains open. See the [reporting-policy study](../research/bearing-detection-improvements.md#23-rolling-element-and-cage-at-low-confidence-adopt-as-reporting-policy).

The two-step verdict based on a learned healthy level and the configured mains-frequency mask still need tests on target-machine data. See the [two-step verdict study](../research/bearing-detection-improvements.md#24-two-step-verdict-rise-over-the-learned-healthy-level-and-the-pattern-try-on-machine-data) and the [mains-frequency study](../research/bearing-detection-improvements.md#25-mains-harmonic-mask-option-try-on-machine-data).

## 3. Study

### 3.1 Setup and assumptions

- **Signal.** [signals.py](../../tools/research/order_analysis/signals.py) simulates one axis at 10 kHz: a shaft line of 0.02 g, white noise of 0.01 g RMS and one impact per fault passage. Each impact rings at 3 kHz and decays in 0.7 ms. The amplitude in the tables is the initial peak of one impact. The speed ramps linearly.
- **Noise background.** Every run adds a random stretch of the X axis of the local recording `stage3-quiet60-20261204.xyz`: 60 s of a still sensor on the bench with 0.0053 g RMS. The `prov-noise-*` recordings are not used, because the project reader rejects their old event format.
- **Pulses.** 12 pulses per revolution, 20 µs timing noise per edge, 0.3 % of the pulses missing, unless a table says otherwise. The first pulse comes at a random shaft angle.
- **Slip.** The fault order deviates by ±1.6 % from the geometry, with alternating sign between runs. Section 3.3 adds random slip of 0.5 to 2 % per impact.
- **Runs.** 20 seeds per row, each with four faults and one healthy signal on the same noise. The speed is 1500 rpm on average.
- **Fault signatures.** Sections 3.2 and 3.6 to 3.8 use one even impact train per fault. Section 3.3 adds load zones, two impacts per spin of a rolling element, two faults at once and random slip.
- **Not covered:** a real machine, gear mesh and other lines in the envelope, impact strength that depends on speed, speed changes within one revolution, an unknown resonance band. Other bearing geometries and shaft impacts appear only in section 3.9.

### 3.2 Detection against window length and impact size

Windows with a suspect on the right component, out of the valid windows. First value at steady speed, second with a ramp of 900 rpm (60 % of the mean) across the window. Source: [trials.csv](../../tools/research/order_analysis/trials.csv).

| Window | Impact peak | Outer race | Inner race | Rolling element | Cage |
| ---: | ---: | --- | --- | --- | --- |
| 1 s | 0.02 g | 0 · 2 of 20 | 1 · 1 of 20 | 0 · 0 of 20 | 0 · 0 of 20 |
| 1 s | 0.04 g | 20 · 20 of 20 | 20 · 20 of 20 | 20 · 20 of 20 | 0 · 0 of 20 |
| 2 s | 0.02 g | 5 · 5 of 20 | 18 · 19 of 20 | 0 · 0 of 20 | 0 · 0 of 20 |
| 2 s | 0.04 g | 20 · 20 of 20 | 20 · 20 of 20 | 20 · 20 of 20 | 0 · 0 of 20 |
| 5 s | 0.02 g | 20 · 20 of 20 | 20 · 20 of 20 | 15 · 11 of 20 | 0 · 0 of 20 |
| 5 s | 0.04 g | 20 · 20 of 20 | 20 · 20 of 20 | 20 · 20 of 20 | 0 · 0 of 20 |
| 5 s | 0.08 g | 20 · 20 of 20 | 20 · 20 of 20 | 20 · 20 of 20 | 20 · 20 of 20 |
| 10.65 s | 0.01 g | 0 · 0 of 17 | 0 · 2 of 17 | 0 · 0 of 17 | 0 · 0 of 17 |
| 10.65 s | 0.02 g | 17 · 17 of 17 | 17 · 17 of 17 | 17 · 17 of 17 | 0 · 0 of 17 |
| 10.65 s | 0.04 g | 17 · 17 of 17 | 17 · 17 of 17 | 17 · 17 of 17 | 0 · 3 of 17 |
| 10.65 s | 0.08 g | 17 · 17 of 17 | 17 · 17 of 17 | 17 · 17 of 17 | 17 · 17 of 17 |

- **This table uses the simplest fault model:** one impact per passage, equal strength, no load zone. Section 3.3 shows what a load zone costs.
- **The ramp costs nothing.** From 0.02 g upwards the scores of outer race, inner race and rolling element differ by at most 0.9 dB between steady speed and ramp.
- **Doubling the window gains about 3 dB** of score, as expected for a line over noise. An outer race fault of 0.02 g scores 12.0 dB in 1 s, 18.5 dB in 5 s and 22.5 dB in 10.65 s.
- **One wrong component in 2,464 valid fault windows:** a cage fault of 0.04 g at 10.65 s with ramp was reported as rolling element. Its sixth harmonic lies on the rolling element order and passed the threshold, while the cage line did not. No healthy window had a suspect.
- **Rejected windows.** 3 of 20 windows at 10.65 s were invalid because of the missing pulses: a gap at the window edge, or two missing pulses close together. The prototype repairs only single gaps between good neighbours.
- **The cage needs 0.08 g.** Its impacts are nine times rarer than those of the outer race, so its envelope line is weaker by the same factor.

### 3.3 Load zones, double impacts, two faults and random slip

Window 10.65 s, ramp from 1050 to 1950 rpm, 19 valid windows per row. Source: [signatures.csv](../../tools/research/order_analysis/signatures.csv), rows `held_out`.

**How the rows were produced.** The pattern rules were set on seeds 100 to 119 (`tuning`). A first look at seeds 300 to 319 showed rolling element faults in a load zone reported together with the inner race, and two thresholds of the sideband rule were changed (`tuning_2`). Seeds 500 to 519 (`held_out`) were then run once, with no change afterwards.

| Case | Impact peak | Right component | Wrong component |
| --- | ---: | --- | ---: |
| Inner race in a load zone of 120° or 180°, or with smooth modulation at the shaft order | 0.04 and 0.08 g | 19 of 19 in all six rows | 0 |
| Rolling element, two equal impacts per spin | 0.04 and 0.08 g | 19 of 19 | 0 |
| Rolling element, impacts 1 : 0.5 | 0.04 and 0.08 g | 19 of 19 | 0 |
| The same with smooth modulation at the cage order, or in a load zone of 180° | 0.04 and 0.08 g | 19 of 19 | 0 |
| The same in a load zone of 120° | 0.04 g | 17 of 19 | 0 |
| | 0.08 g | 19 of 19 | 0 |
| Rolling element, one impact per spin, load zone of 120° | 0.04 g | **1 of 19** | 0 |
| | 0.08 g | 19 of 19 | 0 |
| Cage | 0.04 and 0.08 g nominal; the study doubles cage impacts, so the peaks were 0.08 and 0.16 g | 19 of 19 | 0 |
| Outer and inner race, outer race and rolling element, inner race and rolling element | 0.02 and 0.04 g each | both in 19 of 19 | 0 |
| Outer race, inner race or rolling element with a cage fault of twice the size | 0.02 g (cage 0.04 g) | the first in 19 of 19, the cage in 0 of 19 | 0 |
| | 0.04 g (cage 0.08 g) | both in 19 of 19 | 0 |
| Outer race with random slip of 0.5, 1 and 2 % per impact, accumulating or independent | 0.02 and 0.04 g | 19 of 19 in all twelve rows | 0 |
| Rolling element with two equal impacts and the same random slip | 0.02 and 0.04 g | 19 of 19 in all twelve rows | 0 |

- **No wrong component in the 1,064 valid windows** of the 56 held-out rows, on the default geometry. The right set of components, no more and no fewer, came out in 987 of them.
- **The misses are weak faults, not wrong names:** the cage beside another fault at 0.04 g (57 windows) and the rolling element in a load zone of 120° at 0.04 g (20 windows).
- **A narrow load zone costs the rolling element a factor of two to four.** It passes the zone only during a third of each cage turn. With one impact per spin the fault needs 0.08 g instead of 0.02 g.
- **On the tuning seeds** one of 952 valid windows had a wrong component: an inner race fault of 0.02 g with a cage fault of 0.04 g also raised the rolling element. The 840 windows of the second tuning set had none after the change.
- **Random slip** of 2 % per impact that accumulates lowers the score by 2 to 3.6 dB (3.6 dB for the rolling element at 0.04 g in `signatures.csv`). The other variants cost about 1 dB or less.
- **Limits of this evidence.** The cases are the ones the rules were built for, with one geometry and one resonance. The held-out seeds change the noise and the pulse errors, not the kind of fault. They do not vary the slip either: it keeps its size of 1.6 % (1 % for a second fault) and takes its sign from the parity of the seed. A real fault can produce a pattern that none of these cases has, and section 3.9 shows three.

### 3.4 False alarms

1,500 healthy windows on fresh seeds, speed ramp from 1050 to 1950 rpm. Source: [healthy.csv](../../tools/research/order_analysis/healthy.csv).

| Window | Valid windows | Largest score ≥ 12 dB | ≥ 14 dB | ≥ 16 dB (suspect) | Median | 99 % | Maximum |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 s | 492 | 0 | 0 | 0 | 7.0 dB | 11.1 dB | 11.4 dB |
| 5 s | 480 | 1 | 0 | 0 | 8.5 dB | 11.4 dB | 12.1 dB |
| 10.65 s | 464 | 4 | 0 | 0 | 9.1 dB | 11.9 dB | 12.3 dB |

- **For the recommended window: 0 of 464.** For independent windows that would mean a rate below 0.65 % per window at 95 % confidence.
- **The windows are not independent.** The recording is 60 s long, so each of its samples is used in about 90 of the 500 windows of 10.65 s. Only the added white noise, the speed and the pulse errors are new in each. The true bound is weaker and cannot be given from this data.
- **No shaft content in the envelope band.** The background is a still sensor, and the simulated shaft line lies far below the band. Impacts once or twice per revolution, as from looseness, raised a bearing suspect on three of five geometries with the first rules and on none of nine with the rules of package R ([section 3.9](#39-other-geometries-and-the-package-r-rules)).
- **This is a bench figure.** A machine adds lines to the envelope that this background does not have. The threshold of 16 dB leaves 3.7 dB of margin here and must be set again from machine data.

### 3.5 Frequency resolution

Half-power width of a clean outer race line (0.3 g, no noise background, 1500 rpm on average), with angle resampling and with a fixed speed instead. Source: [resolution.csv](../../tools/research/order_analysis/resolution.csv).

| Window | Step in orders | Speed change in the window | Width with pulses | Width at fixed speed | Line height at fixed speed |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 s | 0.0417 | 0 | 1.68 Hz | 1.68 Hz | 100 % |
| 1 s | 0.0417 | 10 % | 1.70 Hz | 3.12 Hz | 75 % |
| 1 s | 0.0417 | 60 % | 1.66 Hz | 16.3 Hz | 32 % |
| 5 s | 0.0081 | 0 | 0.33 Hz | 0.33 Hz | 100 % |
| 5 s | 0.0081 | 2 % | 0.33 Hz | 0.66 Hz | 72 % |
| 5 s | 0.0081 | 10 % | 0.33 Hz | 3.25 Hz | 33 % |
| 5 s | 0.0081 | 60 % | 0.32 Hz | 15.6 Hz | 14 % |
| 10.65 s | 0.0038 | 0 | 0.15 Hz | 0.15 Hz | 100 % |
| 10.65 s | 0.0038 | 2 % | 0.15 Hz | 0.64 Hz | 51 % |
| 10.65 s | 0.0038 | 10 % | 0.15 Hz | 3.16 Hz | 23 % |
| 10.65 s | 0.0038 | 60 % | 0.16 Hz | 14.3 Hz | 10 % |

- **The step is 1 / revolutions in the window:** 1/24 order at 1 s, 1/124 at 5 s and 1/266 at 10.65 s for 1500 rpm. In Hz it is the step times the shaft frequency: 0.20 Hz at 5 s and 0.094 Hz at 10.65 s.
- **The line is 1.6 steps wide** with the Hann window, for every ramp. Two lines must be about two steps apart to separate.
- **At fixed speed the line spreads** over the speed change times the order. Longer windows then make it worse, not better: the line loses height while the noise floor falls no further.

### 3.6 Pulse faults, slip and clock error

One factor changed at a time, at 5 s, 1500 rpm on average, ramp of 900 rpm, 12 pulses per revolution (pulse interval 3.3 ms) and 0.08 g. Source: [tach.csv](../../tools/research/order_analysis/tach.csv).

| Factor | Value | Valid windows | Result |
| --- | ---: | ---: | --- |
| Edge timing noise | 0 to 50 µs (1.5 % of the interval) | 80 of 80 | all detected |
| | 70 µs (2.1 %) | 52 of 80 | all valid ones detected |
| | 100 µs (3 %) and more | 0 of 80 | rejected: spacing or speed step out of range |
| Missing pulses | 0.3 % | 80 of 80 | all detected, 90 of 100 windows marked degraded |
| | 1 % | 48 of 80 | all valid ones detected |
| | 3 % | 4 of 80 | |
| | 10 % | 0 of 80 | |
| Slip of the fault order | up to 2 % | 80 of 80 | all detected except 1 cage window |
| | 3 % | 80 of 80 | outer and inner race 0 of 20, rolling element 10, cage 13 |
| | 5 % | 80 of 80 | only the cage (20 of 20: its spacing is measured within ±10 %) |
| Sensor clock error | up to 0.3 % | 76 to 80 of 80 | all valid ones detected |
| | 1 % and 2 % | 80 of 80 | outer race, inner race and rolling element in 10 of 20: the error adds to the slip, which has the other sign in every second run |

- **Bad pulses reject the window.** They did not produce a wrong suspect in any row of this table.
- **The tolerance of ±2.5 % is shared** by slip, geometry error and clock error. A real bearing with a contact angle that differs from the data sheet uses part of it.
- **Timing noise counts relative to the pulse interval.** Uneven tooth spacing acts like timing noise.

**The timing limit depends on the number of intervals in the window.** Every interval is checked, and one bad interval rejects the window. Valid windows of 80, with 0.3 % missing pulses. Source: [jitter.csv](../../tools/research/order_analysis/jitter.csv).

| Case | Intervals in the window | Noise 1 % | 1.5 % | 2 % | 3 % |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1500 rpm, 1 pulse, 10.65 s | 266 | 80 | 80 | 80 | 56 |
| 1500 rpm, 12 pulses, 5 s | 1,500 | 80 | 80 | 76 | 0 |
| 3000 rpm, 12 pulses, 10.65 s | 6,390 | 68 | 68 | 56 | 0 |

The limit of 1.5 % holds for all three. The 12 windows that the last row loses already at 1 % come from the missing pulses: 0.3 % of 6,390 pulses are 19 gaps per window, and some fall close together or on the window edge. In the 3 % column of the first row one window had a wrong component.

### 3.7 Pulses per revolution and speed

0.08 g, 10 seeds per row, ramp of 30 % of the mean speed or none, 20 µs timing noise and 0.3 % missing pulses. Source: [ppr.csv](../../tools/research/order_analysis/ppr.csv).

| Speed | Window | Revolutions | Result |
| ---: | ---: | ---: | --- |
| 96 and 120 rpm | 5 s | 8 and 10 | rejected: fewer than 16 revolutions |
| 96 rpm | 10.65 s | 17 | inner race in every valid window (19 to 21 dB), outer race in 4 to 9 of 10, rolling element in at most 2, cage never |
| 120 rpm | 10.65 s | 21 | outer and inner race in every valid window (19 and 22 dB), rolling element in about half, cage never |
| 300 rpm | 5 s and 10.65 s | 25 and 53 | outer race, inner race and rolling element in every valid window, cage never |
| 600 rpm | 5 s and 10.65 s | 50 and 106 | as 300 rpm, cage in at most 3 of 10 |
| 1500 and 3000 rpm | 5 s and 10.65 s | 125 to 532 | all four components in every valid window, up to 12 pulses per revolution |

| Pulses per revolution | Result |
| ---: | --- |
| 1, 2, 4, 12 | Scores of outer race, inner race and rolling element within 1.7 dB of each other at every speed, with and without ramp |
| 60 | Works up to 600 rpm. At 1500 and 3000 rpm every window is rejected: 20 µs is 3 % and 6 % of the pulse interval |

- **One pulse per revolution is enough,** also when the speed changes by 11 % within one revolution: a ramp from 360 to 840 rpm in 2 s gives the same scores within 0.4 dB for 1, 2, 4 and 12 pulses ([fast_ramp.csv](../../tools/research/order_analysis/fast_ramp.csv)).
- **No clear difference in rejected windows.** From 300 rpm upwards, 624, 632, 624 and 592 of 640 windows were valid with 1, 2, 4 and 12 pulses. Which windows a missing pulse spoils depends on where it falls, and the order of the pulse counts changes from row to row.
- **Lowest speed.** The window needs 16 complete revolutions between the first and the last pulse. With one pulse per revolution at a random angle that takes 17 revolutions in the window: 96 rpm at 10.65 s and 204 rpm at 5 s. At 16.02 revolutions (90.3 and 192 rpm) 1 of 20 pulse positions passed ([min_speed.csv](../../tools/research/order_analysis/min_speed.csv)).
- **The impact size is the same at every speed** in this table. *Assumed*: on a machine slow impacts are weaker, so low speeds will be harder than shown.
- **Not tested:** a speed that oscillates within one revolution, for example from torsional vibration. One pulse per revolution cannot follow it.

**Simulator artefact at constant speed.** In the eight rows at a constant 3000 rpm in `ppr.csv`, 109 of 304 valid fault windows also flagged a second component, about 20 dB below the real one. The simulator samples the abrupt start of each impact without an anti-aliasing filter. At a constant impact rate the samples beat and add lines. With impacts that are low-passed before sampling the extra suspects disappear:

| Constant speed | Windows with a further suspect, abrupt impacts | Band-limited impacts |
| ---: | ---: | ---: |
| 1500 rpm | 0 of 60 | 0 of 60 |
| 2000 rpm | 14 of 60 | 0 of 60 |
| 2400 rpm | 21 of 60 | 0 of 60 |
| 3000 rpm | 26 of 60 | 0 of 60 |

Source: [sampling.csv](../../tools/research/order_analysis/sampling.csv), 5 s, 0.08 g, one pulse per revolution. All other rows of the study use a ramp or a lower speed. *Assumed*: the real sensor, which filters before it samples, behaves like the band-limited model. A constant-speed run on the test rig must confirm it. Making the band-limited model the default of the simulator would remove this caveat. That changes every table and was not done in this round.

### 3.8 Without a speed sensor

[tacholess.py](../../tools/research/order_analysis/tacholess.py) derives pseudo pulses from the signal itself and feeds the same analysis. *Constant* takes the strongest line in a configured speed range as a fixed speed, which equals a plain envelope spectrum in Hz. *Tracked* band-passes that range and uses the unwrapped phase of the shaft line as the angle. Both need a speed range with a maximum below twice the minimum. Source: [tacholess.csv](../../tools/research/order_analysis/tacholess.csv), 0.08 g, 5 s and 10.65 s.

| Method | Shaft line | Speed change | Valid windows | Outer race, inner race, rolling element | Cage |
| --- | ---: | ---: | --- | --- | --- |
| Pulses | 0.02 g | 0 to 60 % | 80 of 80 (5 s), 68 of 80 (10.65 s) | all | all |
| Constant | any | 0 | all | all | all |
| Constant | any | 2 % | all | all, scores 2 to 8 dB lower | 18 of 20 (5 s), 20 of 20 (10.65 s) |
| Constant | any | 10 % | all | all, scores 8 to 15 dB lower, and a **wrong component** in up to 5 of 80 windows | 9 to 11 of 20 |
| Constant | any | 60 % | all | outer race at most 2 of 20, inner race 0, rolling element 3 to 10 | 0 |
| Tracked | 0.02 g | 0 to 60 % | 640 of 640 | all | all |
| Tracked | 0.005 g | 0 to 10 % | all | all | all |
| Tracked | 0.005 g | 60 % | 79 of 80 (5 s), 76 of 80 (10.65 s) | all valid ones | all valid ones |
| Tracked | 0.002 g | any | 35 of 640 | unreliable | – |

With pulses and with the tracked phase, one cage window each at 5 s and a 2 % ramp also flagged the inner race. The constant method had one such window at 10.65 s and a 2 % ramp.

| | Pulses | Tracked phase from the signal | Constant speed from the spectrum |
| --- | --- | --- | --- |
| Extra hardware | speed sensor, cable, J3 | none | none |
| Extra computing per window | pulse check only | about 24 ms: decimation to 500 Hz and two 8192-point FFTs (*estimate*) | one spectrum search |
| Extra memory | 12.5 KiB of pulse times (1500 rpm, 12 pulses) | 64 KiB FFT buffer | none |
| Speed changes | up to a factor of 2.4 | as pulses, while the shaft line is clear | below about 2 % for full sensitivity |
| Needs | clean edges | a dominant once-per-turn line of about 0.005 g in this noise, a known speed range, no other line in that range | the same, and steady speed |
| Fails how | window rejected | window rejected when the phase is noisy. A wrong line in the range gives a wrong speed without a warning | weaker lines and wrong components, no warning |

Computing and memory do not decide between the methods: both are small against the envelope and the FFT in [section 7](#7-esp32-s3-estimate). The decision is robustness. A balanced shaft on a stiff bearing housing may show no usable once-per-turn line, and a neighbouring machine can put a stronger line into the range. Measured pulses are required for node diagnosis. Keep phase tracking for tests on machine data. The [public-recording study](../research/bearing-detection-improvements.md#27-speed-handling) observed a false lock even with the revised tracker.

### 3.9 Other geometries and the package R rules

A second review on 2026-12-18 tried the first rules on four other geometries and on patterns outside sections 3.2 to 3.8, and found wrong components that the default geometry hides. Package R revised the rules on 2026-12-20. The rules for the default geometry give the same result in every table of sections 3.2 to 3.8: no row of `trials.csv`, `signatures.csv`, `healthy.csv`, `tach.csv`, `jitter.csv` and the other tables changed.

**Geometries.** The first five were used to choose the rules. The last four were added for confirmation runs, but only 6203-like was never seen before the rules were frozen: the other three were in the failed confirmation runs below, which changed the rules. The configuration warnings are explained below.

| Geometry | Balls, ball and pitch diameter, contact angle | Outer race, inner race, rolling element, cage order | Configuration warning |
| --- | --- | --- | --- |
| default | 9, 8 mm, 40 mm, 0° | 3.6, 5.4, 2.4, 0.4 | none |
| 6205-like | 9, 7.94 mm, 39 mm, 0° | 3.584, 5.416, 2.354, 0.398 | none |
| 13 balls at 25° | 13, 7.5 mm, 38.5 mm, 25° | 5.352, 7.648, 2.487, 0.412 | twice BSF near 5 |
| inner = outer + 1 | 8, 5 mm, 40 mm, 0° | 3.5, 4.5, 3.938, 0.438 | BSF near 4, twice BSF near 8, races one order apart |
| inner = outer + 2 | 10, 8 mm, 40 mm, 0° | 4.0, 6.0, 2.4, 0.4 | BPFO 4, BPFI 6, races two orders apart |
| 6309-like *(confirmation 1)* | 8, 17.46 mm, 72.5 mm, 0° | 3.037, 4.963, 1.956, 0.380 | BPFO near 3, BPFI near 5, BSF near 2, twice BSF near 4, races about two orders apart |
| 13 balls at 40° *(confirmation 1)* | 13, 9.525 mm, 46 mm, 40° | 5.469, 7.531, 2.354, 0.421 | races about two orders apart |
| 12 balls at 15° *(confirmation 2)* | 12, 7.938 mm, 34 mm, 15° | 4.647, 7.353, 2.033, 0.387 | BSF near 2, twice BSF near 4 |
| 6203-like *(final run only)* | 8, 6.747 mm, 28.5 mm, 0° | 3.053, 4.947, 1.994, 0.382 | BPFO near 3, BPFI near 5, BSF near 2, twice BSF near 4 |

The 6205-, 6309- and 6203-like rows use approximate catalogue dimensions; the others are made up. "inner = outer + 1" and "+ 2" are chosen to be hard.

**What the review found** (first rules, seeds 700 to 719, fixed slip of 1.6 %): wrong components in 477 of 2,862 valid windows. Three patterns had no rule:

1. **Harmonics of fault lines and their sidebands,** such as twice the inner race order or three times the rolling element order with cage sidebands.
2. **An outer race fault modulated at the shaft order,** from unbalance or a load that turns with the shaft. Its upper sideband can be the inner race order.
3. **Combs at whole shaft orders** from looseness, rubbing or a coupling. A bearing order near a whole number took the line, so a healthy machine got a bearing suspect (180 of 450 windows).

**The rules of package R** ([contract](../../tools/research/order_analysis/contract.md#patterns), `explain()` in [analysis.py](../../tools/research/order_analysis/analysis.py)):

- **Sideband rule with three heads.** The outer race joins the inner race as a head with shaft-order sidebands. Each head has harmonic carriers: twice the race orders, and one to four times the rolling element order with cage spacing. When several heads explain the same line, the head with the strongest carrier wins.
- **Shaft comb.** A comb of impacts once or twice per revolution owns its lines at exactly whole orders, its first line included, when the comb is complete around the line. It is never reported.
- **Configuration check.** `geometry_warnings()` names a scored order, or twice the rolling element order, within 2.5 % of a whole order (`whole`), and race orders that differ by about a whole number (`races`).

**How the rules were chosen and checked.** The study draws the slip of every fault at random within ±2.5 % (`study.py --only selection` and `--only confirm`). Each run has 20 seeds per row and the four groups of the review: single faults in 16 variants per geometry, shaft-modulated outer race faults, two faults, and no bearing fault with shaft impacts.

| Run | Seeds | Geometries | Purpose | Windows with a wrong component, first rules | Package R rules |
| --- | --- | --- | --- | ---: | ---: |
| Review | 700 to 719, fixed slip | first five | selection | 477 of 2,862 | 19 of 2,862 |
| Selection | 2000 to 2019 | first five | selection | 491 of 2,862 | 10 of 2,862 |
| Confirmation 1 | 3000 to 3019 | first five, 6309-like, 13 balls at 40° | failed, see below | not run | 92 of 4,503 |
| Confirmation 2 | 4000 to 4019 | as 1, and 12 balls at 15° | failed, see below | not run | 156 of 4,416 |
| **Final** | **5000 to 5019** | **all nine** | **run once** | **1,127 of 5,670** | **166 of 5,670** |

- **Confirmation 1** found that impacts twice per revolution on the 6309-like bearing raised a wrong component in 38 of 95 healthy windows (the rolling element in 36, the outer race in 2): the rolling element order 1.956 lies just below the comb spacing 2, which the shaft comb then did not try. The shaft comb became a rule of its own that tries every component and also its first line ([geometries_confirm_first.csv](../../tools/research/order_analysis/geometries_confirm_first.csv)).
- **Confirmation 2** showed that the shaft comb searched its spacing within ±10 %, like the bearing combs, and so took a real rolling element comb at 1.956 or 2.033 for a shaft comb: rolling element faults were missed. The spacing is now exactly 1 or 2 ([geometries_confirm_second.csv](../../tools/research/order_analysis/geometries_confirm_second.csv); with the final rules the same seeds give 116 instead of 156 wrong and 314 instead of 437 missed windows).
- **Both confirmation runs therefore became selection data,** and with them the 6309-like, 13-balls-at-40° and 12-balls-at-15° geometries. Only the seeds of the final run and the 6203-like geometry were never looked at before the rules were frozen. No pass criterion was set before the final run; it is reported as measured. The first rules were run on the final seeds afterwards, for the comparison only.
- **The fully independent evidence is the 6203-like bearing alone:** 29 of 702 windows with a wrong component (first rules 183), 81 missed (61), and 0 of 90 healthy windows with a suspect (72).

**Final run, per geometry** (windows with a wrong component, and windows where an expected component was missed). Source: [geometries_confirm.csv](../../tools/research/order_analysis/geometries_confirm.csv).

| Geometry | Single faults | Outer race at the shaft order | Two faults | No bearing fault, shaft impacts | Total wrong, package R | Total wrong, first rules | Missed, package R | Missed, first rules |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| default | not run | 0 of 144 | 0 of 180 | 0 of 90 | **0 of 414** | 20 | 38 | 38 |
| 6205-like | 2 of 288 | 0 of 144 | 0 of 180 | 0 of 90 | **2 of 702** | 69 | 43 | 43 |
| 13 balls at 25° | 1 of 288 | 0 of 144 | 0 of 180 | 0 of 90 | **1 of 702** | 60 | 59 | 59 |
| inner = outer + 1 | 11 of 288 | 0 of 144 | not run | 0 of 90 | **11 of 522** | 247 | 9 | 6 |
| inner = outer + 2 | 0 of 288 | 2 of 144 | not run | 0 of 90 | **2 of 522** | 95 | 9 | 9 |
| 6309-like | 30 of 288 | 17 of 144 | 2 of 180 | 0 of 90 | **49 of 702** | 172 | 86 | 66 |
| 13 balls at 40° | 1 of 288 | 0 of 144 | 0 of 180 | 0 of 90 | **1 of 702** | 87 | 43 | 43 |
| 12 balls at 15° | 39 of 288 | 32 of 144 | 0 of 180 | 0 of 90 | **71 of 702** | 194 | 60 | 60 |
| 6203-like | 21 of 288 | 5 of 144 | 3 of 180 | 0 of 90 | **29 of 702** | 183 | 81 | 61 |
| **All** | | | | **0 of 810** (first rules 396) | **166 of 5,670** | **1,127** | **428** | **385** |

**What the numbers say** (the totals pool geometries used for selection with the final seeds; without the default geometry, 166 of 5,256 windows, first rules 1,107):

- **Shaft impacts no longer raise a bearing suspect** on any of the nine geometries: 0 of 810 healthy windows, against 396 with the first rules.
- **Geometries without a `whole` warning stay clean:** default 0, 6205-like 2 and 13 balls at 40° 1 windows with a wrong component. The 6205-like windows are a rolling element fault in a load zone of 120° reported as cage, the known limit of [section 5](#5-limits); the 13-ball window is an inner race fault in a zone of 180° at 0.08 g with the rolling element flagged too.
- **Geometries with a `whole` warning keep most of the remaining errors** (163 of 166). Two patterns cause them:
  - **A race fault in a load zone, or a shaft-modulated outer race fault, puts lines on whole orders 1 to 3.** These are the modulation itself, not sidebands of a carrier, and the shaft comb is incomplete there. When the rolling element order lies near 2 (12 balls at 15°, 6309-like, 6203-like), it takes such a line: 18 of 18 windows for an inner race fault in a zone of 180° on 12 balls at 15°, 5 to 18 of 18 for an outer race fault in a rotating zone at 0.08 g.
  - **The same low lines on an outer race order near 3** (6203-like, 6309-like): an inner race fault in a zone of 120° at 0.08 g raised the outer race in 11 of 18 windows on 6203-like. A probe of this row by the reviewer found the outer race taking the modulation line at exactly 3.000 in most of them. In three windows the outer race at 3.0 owned the real inner race fault through its 2× carrier window, which contains BPFI + 1, so the fault was reported as outer race only.
  - **Races about a whole number apart** (inner = outer + 1, 6309-like): a race fault in a narrow load zone has sidebands as high as its carrier, and the other race can win. The `races` warning uses 2.5 % of BPFO only, which is narrower than the reach of the rules (about 2.5 % of BPFO + BPFI); 6203-like (gap 1.894) gets no `races` warning.
- **Misses rose by 43 windows** (385 to 428), all on geometries with races or an order near a whole number (6309-like +20, 6203-like +20, inner = outer + 1 +3). There the sideband and shaft rules can take the line of a real fault. Most misses on every geometry are two-fault cases where a weak fault beside a strong one is hidden (321 of 428; first rules 302 of 385, the rise is on 6309-like 43 to 49 and 6203-like 42 to 55). Inner = outer + 1 and + 2 have no two-fault rows.
- **A fault on a whole order needs no load zone to be missed.** A reviewer probe on 6203-like: a rolling element impact train of 0.08 g with a strong line at the spin order (hits 1 : 0.2 or 1 : 0) scores 35.5 dB, but when its actual order lands on 2.000 the shaft comb owns it and it is not reported; 0.004 orders away it is reported. The study's model (hits 1 : 0.5) does not exercise this.
- **Harmonic carriers beyond the spectrum do not exist.** The order spectrum ends at 12 orders or at 1.1 times the highest scored order. Twice the inner race order lies beyond it on 13 balls at 25° and 40°, 12 balls at 15° and inner = outer + 2, and three and four times the rolling element order on inner = outer + 1, so these carriers have no line there.
- **The study gives no line in the load zone direction or speed-dependent impact strength**, and the shaft impacts are an even train. A real looseness pattern with uneven impacts may complete or break the shaft comb differently.

**Consequence.** On a geometry with a `whole` warning, read a rolling element suspect next to a race suspect as "check this race", and show the warning in the setup. The remaining pattern (low modulation lines on whole orders) would need a rule that ties lines at orders 1 to 3 to a shaft-modulated race head; it is not implemented, because it was found in the confirmation runs and could not be checked on fresh data any more.

## 4. Required measurement time per cycle

- **10.65 s, the default cycle window, is the recommendation.** It detects the 0.02 g faults of section 3.2 that 5 s finds only in part, and it allows speeds down to 96 rpm.
- **5 s is the lower limit** for a useful diagnosis: 204 rpm minimum and a quarter to half of the weak rolling element faults missed.
- **1 to 2 s find only strong faults** (0.04 g and more) and need 1020 and 510 rpm.
- **Longer than the cycle window** helps the cage, rolling elements in a narrow load zone and very low speeds. One axis fits about 90 s into the free PSRAM ([interval mode, section 3](intervallbetrieb-und-betriebsarten.md#3-the-measurement-cycle)), which would allow 11 rpm. The study did not test windows above 10.65 s.

The diagnosis therefore adds no measuring time to the cycle of the [interval mode](intervallbetrieb-und-betriebsarten.md#7-energy-low-battery-and-remaining-time), only computing time.

## 5. Limits

| Limit | Value | Source |
| --- | --- | --- |
| Pulses and revolutions per window | at least 10 pulses and 16 complete revolutions between the first and the last pulse | prototype rule |
| Lowest speed | 17 revolutions in the window: 96 rpm at 10.65 s, 204 rpm at 5 s, 1020 rpm at 1 s | [section 3.7](#37-pulses-per-revolution-and-speed). At 96 and 120 rpm mainly outer and inner race are found |
| Highest speed | 12 orders must pass the envelope path, see the table below | prototype rule, not tested above 3000 rpm |
| Speed change within the window | highest / lowest speed up to 2.4 | prototype rule, tested up to 1.86 (1050 to 1950 rpm) |
| Speed step between two pulses | below 25 % | prototype rule |
| Pulses per revolution | 1 to 256 accepted, 1 to 12 recommended | [section 3.7](#37-pulses-per-revolution-and-speed) |
| Edge timing | standard deviation up to 1.5 % of the pulse interval, no interval more than 20 % off the median of five | [section 3.6](#36-pulse-faults-slip-and-clock-error) |
| Missing pulses | 0.3 % tolerated, single gaps only | [section 3.6](#36-pulse-faults-slip-and-clock-error) |
| Order tolerance | ±2.5 % for slip, geometry and clock error together | [section 3.6](#36-pulse-faults-slip-and-clock-error) |
| Smallest impact found reliably | 0.02 g peak in 10.65 s for an even impact train. 0.08 g for the cage and for a rolling element in a load zone of 120°. Noise 0.011 g RMS | sections [3.2](#32-detection-against-window-length-and-impact-size) and [3.3](#33-load-zones-double-impacts-two-faults-and-random-slip) |
| Sensor | useful up to about 6 kHz, so early faults that ring at 10–30 kHz are out of reach | [interval mode, section 3](intervallbetrieb-und-betriebsarten.md#3-the-measurement-cycle) |

**Highest speed per envelope path.** The scored range ends at 12 orders, which covers twice the rolling element order of the default geometry with its sidebands. The envelope must pass 12 × speed / 60 Hz, and its sample rate must be at least 2.2 times that.

| Envelope path | Passes | Highest speed |
| --- | --- | ---: |
| [D4 envelope module](envelope.md) as it is: 400 Hz low-pass, 1 kHz output | 400 Hz | 2000 rpm |
| Envelope and raw signal stored at 2.5 kHz, as assumed in [section 7](#7-esp32-s3-estimate) | 1.1 kHz | about 5600 rpm |
| Python prototype: 10 kHz, low-pass at 32 orders up to 2 kHz, check at 1.8 kHz | 1.8 kHz | 9000 rpm |

Source: `python budget.py` prints the three speeds. A bearing with higher orders lowers them in proportion.

**What the method cannot tell.**

- **No location.** An inner race fault turns with the shaft, and the outer race position is only known with a load zone from the configuration.
- **Cage or rolling element.** A rolling element fault in a narrow load zone produces a comb at the cage order. The modulation rule keeps it apart from a cage fault only while the rolling element lines are strong enough. A weak cage fault can show first at its sixth harmonic, which is the rolling element order of the default geometry. Both point to the rolling element set.
- **Orders near a whole shaft order.** A race fault in a load zone and a shaft-modulated outer race fault put lines on whole orders 1 to 3. A rolling element order near 2 then takes one, and races about a whole number apart can be confused in a narrow load zone. `geometry_warnings()` names such geometries; on them up to 71 of 702 windows had a wrong component ([section 3.9](#39-other-geometries-and-the-package-r-rules)).
- **A fault on a whole shaft order** can be taken by the shaft comb and is then missed: when its load zone fills the comb, or when a rolling element fault with a strong line at the spin order lands exactly on order 2.
- **Two faults that fit one pattern** are reported as one. The comb rule hides a real outer race fault beside a cage comb unless its line is more than twice as high as the neighbouring cage lines.
- **The rolling element model is simple.** Scored are the lines at 1× and 2× the spin order. A real fault can change its contact from turn to turn and smear both. Check on the test rig.
- **A fixed outer race** and one direction of rotation are assumed.
- **The envelope band is fixed** at 2–4 kHz. On a machine it must be chosen from the measured resonance during the learning phase ([interval mode, section 5](intervallbetrieb-und-betriebsarten.md#5-learning)).
- **Simulator artefact** at constant speed, see [section 3.7](#37-pulses-per-revolution-and-speed) and the [inputs](../../tools/research/order_analysis/inputs.md#synthetic-model).

## 6. Speed sensor requirements for J3

Input for the J3 pin assignment of the [modular sensor PCB](../todo/modular-sensor-pcb.md). J3 routes track A to D0 (GPIO1) and track B to D1 (GPIO2, shared with the sensor interrupt line).

| Topic | Requirement | Reason |
| --- | --- | --- |
| Track A (D0, GPIO1) | The one required signal: one clean edge per pulse | The analysis uses one edge polarity of one track |
| Track B (D1, GPIO2) | Not needed for the diagnosis. Fit a 0 Ω link for either track B or the sensor interrupt line INT1, never both | The shaft turns in one direction. INT1 is a push-pull output by default (`PP_OD` = 0 in `CTRL3_C`, [IIS3DWB datasheet, page 33](../referenz/pdf/ST_IIS3DWB_Datenblatt.pdf#page=33)), so two drivers on the net would fight. The firmware reads the sensor on a timer and does not use INT1 today |
| Pulses per revolution | **1** preferred, up to 12 accepted | Same scores, and one mark per turn has no spacing error. It also gives the absolute shaft angle |
| High-resolution encoders | Divide in hardware to 1 to 12 pulses per revolution | 60 pulses at 1500 rpm fail at 20 µs timing noise. The MCPWM capture channel has an input prescaler (`prescale` in `mcpwm_capture_channel_config_t`). This was read from the ESP32-C6 page of the release-v6.0 documentation; support on the ESP32-S3 hardware is not confirmed ([ESP32-S3 page to check](https://docs.espressif.com/projects/esp-idf/en/release-v6.0/esp32s3/api-reference/peripherals/mcpwm.html)) |
| Edge timing | Standard deviation at most 1.5 % of the pulse interval, including sensor, cable, input stage and uneven marks | 50 µs at 1500 rpm and 12 pulses, 600 µs at 1500 rpm and 1 pulse, 7.5 ms at 120 rpm and 1 pulse. Tested with up to 6,390 intervals per window ([section 3.6](#36-pulse-faults-slip-and-clock-error)) |
| Speed accuracy for shaft-locked envelope removal | Mean speed error within ±0.5 % and drift of the speed error below 0.5 % within the window | The accuracy target comes from windows of about 100 revolutions and tightens in proportion to their number: about ±0.2 % at 266 revolutions (10.65 s at 1500 rpm), *computed*. Measured pulses meet it by themselves. Drift refers to error against the true speed profile, so an actual speed ramp is allowed. The edge jitter and sample clock have separate limits. [Speed study](../research/bearing-detection-improvements.md#27-speed-handling) |
| Missing or extra pulses | Below 0.3 % | [Section 3.6](#36-pulse-faults-slip-and-clock-error). Extra pulses were not simulated and are rejected as bad spacing |
| Speed range | From 96 rpm for the default window up to the limit of the envelope path: 2000 or about 5600 rpm | [Section 5](#5-limits) |
| Time stamps | Hardware capture of the edge time, not a GPIO interrupt with a software clock | Interrupt latency would add to the timing noise. *Assumed* resolution of 1 µs or better |
| Common time base | The node must relate each pulse time to the sample index, and measure the sensor sample rate against its own clock to 0.3 % in every cycle | [Section 3.6](#36-pulse-faults-slip-and-clock-error), clock error. The cycle result has a flag for a measured sensor rate |
| Constant delays | Harmless up to a few ms | The resampler delay of 2.5 ms shifts the angle by a constant. Only its change during a ramp matters: 0.03 % of the order at 3 rev/s² |
| Input stage | Converts 5–24 V push-pull or open-collector signals to 3.3 V with a defined threshold and hysteresis | From the PCB plan. With an open collector use the driven edge, because the pull-up edge is slow and its timing depends on the cable |
| Supply | Switched by the node and settled before the window starts | Interval mode powers the sensor only for the measurement |

**Questions for the sensor data sheet:** output type and level, pulses per revolution, lowest speed with a valid output (some sensors stop below a minimum frequency), switching delay and its spread, supply voltage, current and settling time.

## 7. ESP32-S3 estimate

**Measured since:** the C++ core takes 0.435 s per axis at 1500 rpm and 10.65 s, about half of this estimate, on top of 2.32 s for the features and spectra of all axes ([measured on 2026-12-23](bearing-core.md#measured-on-the-board)). The [energy budget](interval-energy-budget.md#2-the-cycle) uses the measured times. The table stays as the estimate of the study.

Scaled from the measured processing times of the firmware: the resampler takes 39.1 ms and the Welch spectrum 58.3 ms per second for three axes ([resources, section 2](ressourcen-und-optimierung.md#2-cpu-time-on-core-1)). That gives 9.65 ns per filter tap and 3.98 ms per 4096-point FFT with window and power sums. Source: [budget.csv](../../tools/research/order_analysis/budget.csv), written by [budget.py](../../tools/research/order_analysis/budget.py). One axis:

| Case | FFT points | Resampling to 10 kHz | Envelope | Decimation, angle resampling and two FFTs | Total | Working memory |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 120 rpm, 10.65 s | 2,048 | 139 ms | 586 ms | 24 ms | 0.75 s | 233 KiB |
| 1500 rpm, 5 s | 8,192 | 65 ms | 275 ms | 45 ms | 0.39 s | 200 KiB |
| 1500 rpm, 10.65 s | 32,768 | 139 ms | 586 ms | 189 ms | **0.91 s** | **604 KiB** |
| 3000 rpm, 10.65 s | 65,536 | 139 ms | 586 ms | 383 ms | 1.11 s | 1,001 KiB |

- **The estimate is for a streaming implementation.** Causal filters run block by block, and only the envelope and the low-passed raw signal at 2.5 kHz are kept for the window. The Python prototype instead filters forward and backward over the whole window at 10 kHz and takes the analytic signal of the whole window. A C++ copy of that would need one or two more buffers of 416 KiB each (106,496 float samples): 0.4 to 0.8 MiB on top of the table.
- **Consequence for the golden fixtures.** Causal filters change the envelope slightly, so results of the firmware core will not match the prototype exactly. Compare with a tolerance, or give the prototype a causal mode before the fixtures are made.
- **FFT size.** The prototype's FFT has points per revolution times revolutions: 17,024 points for 1500 rpm, 10.65 s and 64 points per revolution. The estimate uses the next power of two, 32,768, spread over the same revolutions, which gives the same step in orders.
- **Further assumptions:** the envelope costs 55 ms per second of signal, the upper estimate of the [D4 envelope module](envelope.md), which is itself not measured. The bearing core has its own envelope, and its time [was measured](bearing-core.md#measured-on-the-board). The FFT in PSRAM is twice as slow as the measured one in internal RAM. One interpolated point costs 200 ns. 64 points per revolution are used, which the prototype accepts ([test](../../tools/research/order_analysis/test_analysis.py)).
- **Conservative on the FFT.** The raw and the envelope spectrum are two real FFTs here. One complex FFT can carry both and would halve that part.
- **The FFT is larger than today's.** The firmware transforms 4096 real points in a 16 KiB internal buffer. The order spectrum needs up to 65,536 points, 512 KiB, in PSRAM. Lowering the low-pass to 16 orders would halve the size (not tested).
- **The envelope rate limits the speed.** The 2.5 kHz of this estimate reach about 5600 rpm, and the 3000 rpm row needs at least 1.32 kHz. The D4 module with its 1 kHz output stops at 2000 rpm ([section 5](#5-limits)).
- **Memory.** The working memory holds the envelope and the low-passed raw signal at 2.5 kHz, the FFT buffer with its tables and the pulse times. With or without the whole-window buffers it fits the 5,074 KiB of PSRAM that were free on 2026-12-16 (4,176 KiB since 2026-12-24, [measured use](bearing-core.md#measured-on-the-board)) beside the raw capture of 1,664 KiB for XYZ over 10.65 s. No internal RAM is needed beyond filter coefficients.
- **No real-time limit.** Interval mode records first and computes afterwards, so the 3.6 ms blocking budget of the capture task does not apply. In continuous mode the computation belongs to the shadow cycle on core 0.
- **Against the cycle estimate.** The first interval mode plan assumed 2 s of computing per cycle. Measured are 2.8 s with order analysis on one axis and 3.6 s with three, features included.

## 8. Result format and the cycle result

**For display:** the JSON projection `bearing/1` in [contract.md](../../tools/research/order_analysis/contract.md), with the examples [healthy](../../tools/research/order_analysis/examples/healthy.json), [BPFO](../../tools/research/order_analysis/examples/BPFO.json), [BPFI](../../tools/research/order_analysis/examples/BPFI.json), [BSF](../../tools/research/order_analysis/examples/BSF.json), [FTF](../../tools/research/order_analysis/examples/FTF.json), [degraded](../../tools/research/order_analysis/examples/degraded.json), [load_zone](../../tools/research/order_analysis/examples/load_zone.json) and [invalid](../../tools/research/order_analysis/examples/invalid.json). It carries, per component, the order, the frequency at the mean speed, the score, the confidence and the suspect flag, and also the shaft speed, the geometry, the data quality and both order spectra. The [demo page](../diagnosis-demo.md) reads this format.

- **Load zone.** The optional top-level field `load_zone_deg` is `[start, end]` in fixed housing degrees, both in [0, 360). A start above the end wraps through 0°, as in `[300, 60]`. It comes from the installation settings and is passed through. **Open:** the installation configuration must define where 0° lies and in which direction the angle counts.
- **Scoring rules.** A reader that recomputes scores from the spectrum needs the rules in the [contract](../../tools/research/order_analysis/contract.md#scoring-rules). A component that belongs to the pattern of another one keeps its score and has `suspect` false and confidence 0.
- **Firmware port.** Document shaft-locked removal as a chain option in the result contract. Agree on the encoding of an invalid cycle and of a low-confidence hint when integrating the cycle result. The existing `bearing/1` examples describe the research baseline.
- **Proposal for a later `bearing/2`:** an optional field per component that names the owner of its line, so a display can say "part of the cage comb". Not part of `bearing/1`.

**In the cycle result** (draft on the cycle result branch, commit `3cdabb0`, `docs/firmware/zyklusergebnis.md`):

| Cycle result part | What the order analysis fills |
| --- | --- |
| Flags, bit 2 "speed valid" | Set when the pulse check passes |
| Section B, speed and speed variation | Mean speed in rpm and (max − min) / mean in % from the pulse train |
| Quality | Carry the invalid diagnosis reason and the pulse repair status. Encoding is open |
| Section F, verdict | A BSF or FTF hint alone cannot raise an alarm. The combined verdict rule is open |
| Optional section after the bands | *Proposal:* a section "bearing" with geometry, pulses per revolution, revolutions in the window, repaired pulses and per component the order, score in 0.01 dB, confidence and suspect flag. About 60 bytes |
| Diagnostic product tier, 0.3–1 KB | *Proposal:* the envelope order spectrum within ±0.25 order of the four orders, one byte per line in dB |

The draft already reserves the place: "fault frequencies from bearing geometry and speed follow as an optional section once the speed input exists". The section ID, the scaling and the compact LoRa status need the gateway owner's agreement, like the rest of the frame.

## 9. Historical data

Herr Kabelitz's acceleration data from other sensors are not available yet. The import interface is ready:

- **[inputs.py](../../tools/research/order_analysis/inputs.py)** reads a full-rate `.xyz` recording through the project reader, or a CSV file with `# key=value` header lines, and returns one axis in g at 10 kHz. Other sample rates are resampled with a polyphase filter. [Format and limits](../../tools/research/order_analysis/inputs.md)
- **Per data set:** `python study.py --dataset <file> --axis 0 --pulses <times.txt> --ppr 1 --geometry <geometry.json>` prints one `bearing/1` result. Without pulses it prints the sample count and the RMS only.
- **Without a speed signal** the data can be evaluated with `tacholess.tracked` if the speed range is known. That path has no command line yet.
- **Keep the data out of Git,** under `docs/lokal/` or on a company drive.

**To clarify before use:** sample rate and bandwidth (the envelope band needs content up to 4 kHz), sensor and mounting, a synchronous speed signal or at least the speed range, bearing type for the geometry, and documented damages or bearing changes. Without labels the data give false alarm rates and thresholds, not detection rates.

## 10. Measurement protocol

Record commit, date, configuration and the raw data for every run. Keep recordings under `docs/lokal/aufnahmen/`.

### 10.1 Board on the bench, without a machine

| Step | Setup | Record | Pass |
| --- | --- | --- | --- |
| B1 Capture accuracy | Function generator on track A, square wave at 2 Hz, 25 Hz, 300 Hz and 3 kHz, 60 s each | Pulse count, mean and standard deviation of the interval | No missing or extra pulse. Standard deviation below 1.5 % of the interval at every frequency, target below 5 µs |
| B2 Under load | As B1 at 300 Hz while the node measures at full rate and sends over Wi-Fi | As B1, plus core load | As B1 |
| B3 Sweep | Generator sweep 15 to 35 Hz in 10 s | Speed and speed variation in the result, mean error and drift against the reference profile | Within 0.1 % of the generator for the result fields. Mean error and drift meet [section 6](#6-speed-sensor-requirements-for-j3) |
| B4 Common time base | The generator pulse also drives a small exciter or a tap on the sensor | Delay between the pulse time and the burst in the samples, over 10 min | Constant within one sample at 10 kHz after the rate correction |
| B5 Sensor rate | 10 cycles of 10.65 s | Measured sample rate against the node clock | Repeatable within 0.1 % |
| B6 Time and memory | Recorded window with a known result, replayed on the node | Computing time per step, free heap, PSRAM | Compare with [section 7](#7-esp32-s3-estimate) and correct the estimate |
| B7 Input stage | The chosen sensor or its output type on J3 with the planned cable | Edge shape on an oscilloscope at D0, timing spread | Clean single edge, spread inside the limit of B1 |

### 10.2 Test rig with a shaft and bearings

| Step | Setup | Record | Pass |
| --- | --- | --- | --- |
| R1 Healthy reference | Healthy bearing, node on the housing, 120, 300, 600, 1500 and 3000 rpm, held as steady as the rig allows, at least 100 cycles each | Raw XYZ with pulses (training mode), cycle results | No suspect. Note the largest score per speed |
| R2 Resonance | From R1 | Spectrum up to 5 kHz, with a tap test on the housing | Choose the envelope band and repeat R1 if it differs from 2–4 kHz |
| R3 Seeded faults | Bearings with an outer race, inner race and rolling element fault of known size, same speeds held steady, at least 30 cycles each | As R1, including low-confidence hints | Right race in at least 90 % of the valid race-fault cycles and no wrong race, also at constant speed ([section 3.7](#37-pulses-per-revolution-and-speed)). Record the rolling element hint rate separately and check that hints alone raise no alarm |
| R4 Speed changes | R3 with ramps of 2 %, 10 % and 30 % in the window and a run-up | As R1 | Scores within 3 dB of the steady run |
| R5 Load | R3 at two or three loads, with the fault inside and outside the load zone where the rig allows | As R3, with the load | Apply the R3 criteria at each load. Record the score against load as input for the baseline per operating state |
| R6 Slip and geometry | From R3 | Measured order of each fault line against the geometry | Inside ±2.5 %, otherwise correct the geometry or the tolerance |
| R7 Pulses per revolution | R3 at 1500 rpm with 1 pulse and with the highest planned count | Valid cycles, repaired pulses | At least 95 % valid cycles |
| R8 Without sensor | Replay R1 to R4 through the tracked phase | Speed error, valid cycles, detection | Decide whether the fallback is offered |
| R9 Long run | Healthy bearing over several days in interval mode | Suspects per day | Sets the threshold and the false alarm rate |

Speeds below 120 rpm, cage faults and a second vibration source near the housing are optional extensions. Without a test rig, a machine with a known bearing and a planned bearing change gives R1, R2, R6 and R9.

## 11. Work packages for the C++ implementation

After the merge of the cycle result branch (commit `3cdabb0`), which brings the portable processing core (`main/cycle.cpp`, `main/welch.cpp`, `main/resampler.hpp`), the PC replay (`tools/xyz_replay.cpp`) and the golden tests. Effort in working days, *estimated*. The table is the plan of that time. What the firmware has today and what is missing is on the page of the [bearing core](bearing-core.md#still-missing).

| # | Package | Content | Depends on | Days |
| --- | --- | --- | --- | ---: |
| 1 | Pulse capture | MCPWM capture on GPIO1 with hardware time stamps, a pulse ring, the link between pulse time and sample index, the measured sensor rate, a shell readout. Firmware only | board, J3 input stage | 4 |
| 2 | Pulse track in recordings | A frame type for pulse times in the `.xyz` format, reader support in `capture_xyz.py` and `xyz_replay` | agreement with the gateway owner | 3 |
| 3 | Shaft angle in the core | Pulse check, repair of single gaps, turns over time, mean speed and variation into section B of the cycle result. Host tests from the pulse cases of `test_analysis.py`. Verify speed accuracy against [section 6](#6-speed-sensor-requirements-for-j3) | replay merge | 2 |
| 4 | Envelope for the cycle window | Reuse the I/Q envelope of D4 (`main/envelope.cpp`) and keep the decimated envelope of the window. Widen its low-pass and raise its output rate for speeds above 2000 rpm ([section 5](#5-limits)) | D4 | 3 |
| 5 | Angle resampling and order spectrum | Low-pass, interpolation at equal angles, power-of-two FFT in PSRAM shared with `welch.cpp`, shaft-locked envelope removal by default | 3, 4 | 4 |
| R | **Rule revision in the Python prototype. Done on 2026-12-20** on the branch `research/order-analysis-r`: outer race as sideband head, harmonic carriers, strongest carrier wins, shaft comb, configuration check, study with random slip, two failed confirmation runs and a final run with one never-seen geometry, contract, golden test and the JavaScript mirror. One pattern stays open ([section 3.9](#39-other-geometries-and-the-package-r-rules)) | none | 5 |
| 6 | Bearing indicators | Raw-cycle validity checks, orders from the geometry, score and pattern rules, BSF and FTF hints at low confidence. Golden fixtures from the Python prototype with a tolerance | 5, R | 3 |
| 7 | Result | Optional section in the cycle result, replay projection and decoder in `capture_xyz.py`. Agree on the contract for validity and hints and enforce the hint alarm rule | 6, gateway owner | 3 |
| 8 | Settings | Geometry, pulses per revolution, envelope band and tolerance in the settings table and the setup protocol | setup protocol | 2 |
| 9 | On the board | Time and memory per step, buffer placement, bench protocol B1 to B7 | 1 to 7 | 3 |
| 10 | Historical data | Evaluation per data set and a threshold study once the data arrive | data | 2 |

The original estimate was about 34 days, including the completed package R. The work for the rules in [section 2.1](#21-rules-for-the-firmware-port) still needs an estimate. Packages 3 and 5 can start from recordings with simulated pulses before the board has a speed input. Package 2 comes before any test rig recording.

## 12. Reproduce the numbers

From `tools/research/order_analysis/`, with NumPy and SciPy:

```powershell
$env:ORDER_QUIET_XYZ = "<path>\stage3-quiet60-20261204.xyz"
python -m unittest                                   # 40 tests
python study.py --background $env:ORDER_QUIET_XYZ    # all CSV files and the examples
python budget.py                                     # budget.csv
```

| File | Written by | Section |
| --- | --- | --- |
| `trials.csv` | `study.py --only trials` | 3.2 |
| `signatures.csv` | `--only signatures` | 3.3 |
| `healthy.csv` | `--only healthy` | 3.4 |
| `geometries.csv` | `--only geometries` | 3.9 |
| `geometries_selection.csv`, `geometries_confirm.csv` | `--only selection`, `--only confirm`. A full run rewrites `geometries_confirm.csv` with the same content; "run once" refers to the decision, not to the file | 3.9 |
| `geometries_confirm_first.csv`, `geometries_confirm_second.csv` | earlier rules, kept as a record; not written by the present script | 3.9 |
| `rule_cases.json` | `--only rule_cases`, read by `tests/test_diagnosis_data.mjs` | 8 |
| `resolution.csv` | `--only resolution` (no background) | 3.5 |
| `tach.csv`, `jitter.csv` | `--only tach`, `--only jitter` | 3.6 |
| `ppr.csv`, `fast_ramp.csv`, `sampling.csv` | `--only ppr`, `--only fast_ramp`, `--only sampling` | 3.7 |
| `min_speed.csv` | `--only min_speed` (no background) | 3.7 |
| `tacholess.csv` | `--only tacholess` | 3.8 |
| `budget.csv` | `budget.py` | 5, 7 |
| `examples/*.json` | `--only examples`, checked by `test_contract.py` | 8 |

The complete study runs in 20 to 30 minutes on the development PC. The recording is private and stays outside Git; without it the script runs on white noise only and the numbers differ.

## 13. Assumptions and open points

**Assumed, not measured:**

- The impact model: decaying 3 kHz oscillations, equal strength at every speed. Load zones are a clipped raised cosine, and a rolling element hits twice per spin with strengths 1 : 1 or 1 : 0.5.
- The sensor filters the impacts before sampling, so the constant-speed artefact of the simulator does not occur on the board.
- The envelope band of 2–4 kHz fits the structure.
- The bench recording stands for the background of a machine.
- The threshold of 16 dB, the tolerance of ±2.5 %, the half-height ratio of the pattern rules and the confidence scale from 10 to 26 dB.
- The fault models cover what a real bearing does. Section 3.9 shows that one bearing geometry does **not** stand for others; the package R rules were checked on nine synthetic geometries only.
- The ESP32-S3 times in section 7 and the capture resolution in section 6.
- The MCPWM capture facts come from the ESP-IDF release-v6.0 documentation through Context7, which served the ESP32-C6 page. Confirm them for the ESP32-S3 in package 1.

**The board must show:** pulse capture accuracy under load, the common time base and the sensor rate measurement, computing time and memory (B1 to B7).

**The test rig or a machine must show:** detection of real faults, also in the load zone, the patterns of real rolling element and cage faults, the false alarm rate, slip and geometry tolerance, the envelope band, the smallest usable speed and the value of the fallback without a sensor (R1 to R9).

**The historical data can show:** false alarm rates and thresholds on real machines, and detection only if damages are documented and a speed signal or range exists.

**Open work:** a rule for the low modulation lines on whole orders 1 to 3 (section 3.9), to be checked on fresh seeds and new geometries, and the setup tool showing the configuration warnings.

**Open decisions:** the speed sensor type and its pulses per revolution, the use of track B or INT1 on D1, the envelope rate and with it the highest speed, the angle reference of the load zone, the section ID and scaling in the cycle result, and how a suspect enters the verdict.
