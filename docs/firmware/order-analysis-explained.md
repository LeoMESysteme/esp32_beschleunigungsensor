# Bearing diagnosis by order analysis, explained with pictures

[Bearing diagnosis at a glance](../bearing-diagnosis.md) · [Design note](order-analysis-design.md) · [Test on real bearings](../research/real-bearing-data.md) · [Prototype](../../tools/research/order_analysis/) · [Result format](../../tools/research/order_analysis/contract.md)

> **Status, 2026-12-25: research, on trial in the firmware.** This page explains the Python prototype. The [C++ version](bearing-core.md) runs in the background of the firmware after `bearing on`, is off after every start and changes no trigger. The detection figures on this page are **simulated**: computed impacts added to the noise of a sensor lying still. Nothing here was measured on a machine.

This page explains with pictures how the diagnosis gets from a vibration signal and a speed pulse to the name of a bearing part, how good that is in simulation, and where it fails. If the topic is new to you, read the [overview](../bearing-diagnosis.md) first; it takes 10 minutes. For the results on real damaged bearings see the [public recordings](../research/real-bearing-data.md) and the [follow-up study](../research/bearing-detection-improvements.md).

Three changes for the firmware came out of those tests ([design note, section 2.1](order-analysis-design.md#21-rules-for-the-firmware-port)): take the shaft lines out of the envelope, reject unusable measurements, and treat rolling element and cage findings as hints only.

**In short:**

- The node shall say **which bearing part is damaged**: outer race, inner race, rolling element or cage. It uses one vibration axis and a speed pulse from the shaft.
- On the default bearing of the study it found simulated impacts of **0.02 g** in every valid 10.65 s window, for the outer race, the inner race and the rolling elements. The cage needs **0.08 g**.
- It raised **no wrong component** in 1,064 held-out windows and **no false alarm** in 464 healthy windows. The largest healthy score was 3.7 dB below the threshold.
- On **eight other bearing geometries** the revised rules of package R raised a wrong component in 166 of 5,256 windows (first rules: 1,107) and **no suspect from shaft impacts** without a bearing fault. Almost all remaining errors are on geometries where a bearing order lies near a whole shaft order; a configuration check names them ([section 6.3](#63-package-r-rules-for-other-geometries)).
- Speed range: **96 rpm** to **2000 rpm** with today's envelope module. One pulse per revolution is enough.

## 1. The problem

A damaged spot in a rolling bearing produces a short impact every time a rolling element passes over it. The impacts repeat at a rate that depends only on the bearing's geometry and the shaft speed. Each bearing part has its own rate:

| Name | Part | In plain words | Formula (`a = d/D · cos α`) | Default geometry |
| --- | --- | --- | --- | ---: |
| BPFO | Outer race | Every ball rolls over a spot on the fixed outer ring | `n/2 · (1 − a)` | 3.6 |
| BPFI | Inner race | Every ball rolls over a spot on the turning inner ring | `n/2 · (1 + a)` | 5.4 |
| BSF | Rolling element | A spot on a ball turns once per ball spin | `D/(2d) · (1 − a²)` | 2.4 |
| FTF | Cage | The ball set turns once around the shaft | `(1 − a)/2` | 0.4 |

`n` is the number of balls, `d` the ball diameter, `D` the pitch diameter and `α` the contact angle. The values are **orders**: events per shaft revolution. The default geometry of the study has 9 balls, 8 mm balls, a 40 mm pitch diameter and 0° contact angle. At 1500 rpm (25 revolutions per second) its orders are 90, 135, 60 and 10 Hz. Source: `orders()` in [analysis.py](../../tools/research/order_analysis/analysis.py) and the `order` and `hz` fields of [examples/healthy.json](../../tools/research/order_analysis/examples/healthy.json).

**Why the envelope.** One impact is too short to show as a line in a plain spectrum. It rings a structural resonance at a few kHz instead. The detector band-passes that resonance and takes its envelope (the magnitude of the signal). The envelope rises at every impact, so its spectrum has a line at the impact rate.

**Why orders and a speed input.** If the speed changes by 2 % during a 10.65 s window, a line at a fixed frequency smears over many spectrum bins and loses half its height. The speed pulses tell where the shaft was at every moment. The detector resamples the signal at equal shaft angles instead of equal times, and the line stays sharp at any speed ramp ([section 3](#3-why-the-speed-pulses-matter)).

**Why naming the part is hard.** One fault produces lines at several orders, and some of them fall on the order of another part:

![Fault orders of the default geometry between order 0 and 12. Outer race at 3.6 with harmonics, inner race at 5.4 with sidebands at plus and minus 1 and 2, rolling element at 2.4 and 4.8, cage comb every 0.4 whose 6th and 9th lines fall on the rolling element and outer race orders.](figures/order-analysis/order-map.svg)

*Figure 1. Where each fault puts its lines. The cage comb hits the rolling element order (6 × 0.4 = 2.4) and the outer race order (9 × 0.4 = 3.6). A load zone puts sidebands one shaft order beside the inner race line. Gray bands are the ±2.5 % windows the score searches. Generated from the orders in the example files.*

## 2. How one window is processed

![Processing chain: speed pulses, pulse check and shaft angle feed the angle resampling. The acceleration goes through envelope and low-pass into the same resampling, then the order spectrum, the score, the pattern rules and the bearing/1 result.](figures/order-analysis/pipeline.svg)

*Figure 2. The steps of the Python prototype. Parameters from [analysis.py](../../tools/research/order_analysis/analysis.py) and the [method table](order-analysis-design.md#2-method) of the design note.*

| Step | What happens | Prototype value |
| --- | --- | --- |
| 1. Pulses | Check the pulse times, repair a single missing pulse between good neighbours, count shaft turns over time | at least 10 pulses and 16 complete revolutions, speed step between pulses below 25 % |
| 2. Envelope | Band-pass around the resonance, magnitude of the analytic signal | 2–4 kHz, *assumed*: the simulated resonance is at 3 kHz |
| 3. Low-pass | Remove everything above 32 orders at the lowest speed | at most 2 kHz |
| 4. Angle resampling | Interpolate at equal angle steps over whole revolutions | 128 points per revolution (64 give the same result) |
| 5. Order spectrum | Hann window and FFT. The spectrum step is 1 / revolutions | scored up to 12 orders |
| 6. Score | Highest envelope line within ±2.5 % of each order, against the median of the lines up to 1.5 orders around it, in dB | suspect from 16 dB |
| 7. Pattern rules | Decide whether a line belongs to the pattern of another component | lines compared at half height |

A window of 10.65 s at 1500 rpm holds 266 revolutions, so the spectrum step is 1/266 order (0.094 Hz). Source: `mean_step` and `mean_hz_bin` in [trials.csv](../../tools/research/order_analysis/trials.csv) (0.00376 order, 0.094 Hz).

### 2.1 What the spectrum looks like

![Three envelope order spectra on a log scale. Healthy: flat noise around 0.1 mg. Outer race fault: lines at 3.6, 7.2 and 10.8 orders of about 10 mg. Cage fault: a comb of lines every 0.4 orders at about 1 mg.](figures/order-analysis/spectrum-examples.svg)

*Figure 3. Envelope order spectra of the example files: 2 s window, speed 1200 to 1800 rpm, 12 pulses per revolution, impacts of 0.12 g, white noise only. Coloured bands: the windows in which each component is scored. Source: [healthy.json](../../tools/research/order_analysis/examples/healthy.json), [BPFO.json](../../tools/research/order_analysis/examples/BPFO.json), [FTF.json](../../tools/research/order_analysis/examples/FTF.json).*

- **Healthy:** the highest of the four scores is 7.1 dB, well below 16 dB.
- **Outer race fault:** a line at 3.6 orders and its harmonics at 7.2 and 10.8. Score 36.6 dB, confidence 1.
- **Cage fault:** a comb every 0.4 orders. Its sixth line is at the rolling element order and its ninth at the outer race order, so the rolling element scores 20.6 dB and the outer race 19.8 dB. The comb rule assigns both lines to the cage, and only the cage is reported.

### 2.2 The score

For each component the detector takes the highest envelope line within ±2.5 % of its order (the *tolerance*, for slip, geometry error and clock error together). It divides that line by the median of the lines further out, up to 1.5 orders away, and expresses the ratio in dB. A clean line over noise gains about 3 dB per doubling of the window: an outer race fault of 0.02 g scores 12.0 dB in 1 s, 18.5 dB in 5 s and 22.5 dB in 10.65 s (`db_outer` in [trials.csv](../../tools/research/order_analysis/trials.csv), steady speed).

**The rolling element is scored twice.** A spall on a ball hits the outer and the inner race once per spin each, so the impacts come at twice the spin order. With two equal hits per spin the line at the spin order itself disappears. The detector therefore takes the larger of the scores at 1× and 2× the spin order. This was a blocking review finding ([section 6](#6-what-the-two-reviews-changed)).

### 2.3 The pattern rules

Four rules run after the scores and decide whether a component's line belongs to the pattern of another component, its *owner*. An owned component keeps its score but is not reported. The owner takes the highest score of its pattern. The exact rules are in the [contract](../../tools/research/order_analysis/contract.md#scoring-rules).

| Rule | Pattern | Example |
| --- | --- | --- |
| Comb | An impact train has a line at every multiple of its order. A component at a whole multiple (2 or more) of a measured spacing belongs to that comb, when the comb has its first three lines and a line on each side of the component | Cage comb owns the outer race (9×) and the rolling element (6×) in Figure 3 |
| Shaft comb | Impacts once or twice per revolution (looseness) put lines on whole orders. A component on a complete comb of this kind belongs to the shaft and is never reported | Package R ([section 6.3](#63-package-r-rules-for-other-geometries)) |
| Sideband | A fault that passes through a load zone, or that the shaft modulates, has sidebands: a race fault at ±1, ±2 … shaft orders, a rolling element fault at ± the cage order, also around their harmonics. A component on such a sideband belongs to the carrier; the strongest carrier wins | In Figure 4 the upper cage sideband of the rolling element line falls on the inner race order |
| Modulation | Cage sidebands on both sides of a rolling element line, without a complete cage comb | The cage line of a rolling element in a load zone belongs to the rolling element |

![Three simulated envelope order spectra. Inner race fault in a 120 degree load zone: carrier at 5.49 with sidebands at plus and minus 1 and 2 shaft orders. Rolling element fault with hits 1 to 0.5 in a 120 degree load zone: line at twice the spin order with cage sidebands; the inner race and cage lines are owned by the rolling element. Rolling element fault with two equal hits: a strong line at twice the spin order and none at the spin order.](figures/order-analysis/spectrum-patterns.svg)

*Figure 4. Load zones and rolling elements, simulated with the first held-out seed (500) of [study.py](../../tools/research/order_analysis/study.py) `signatures`: 10.65 s, 1050 to 1950 rpm, 0.08 g, slip +1.6 %, bench noise background. The "owned lines" in the subtitles come from the rules. Regenerate with `figures.py --simulate` ([section 10](#10-reproduce-the-figures)).*

- **Inner race in a load zone:** the sidebands at ±1 shaft order are almost as high as the carrier. The old comb rule looked for neighbour lines within ±0.36 orders and did not check for a whole multiple, so sidebands one shaft order apart made the outer race the owner of this fault ([section 6.1](#61-first-review-two-blocking-findings)). Today only the inner race is reported.
- **Rolling element in a load zone:** the inner race scores 25.2 dB and the cage 24.1 dB, but both belong to the rolling element (sideband and modulation rule). Only the rolling element is reported.
- **Two equal hits per spin:** the score at the spin order alone is 8.0 dB. At twice the spin order it is 41.1 dB.

### 2.4 Load zone

"Load zone" means two different things on this page:

- **As a fault signature:** a fault only produces strong impacts while it is in the loaded part of the bearing. That modulates the impact train and adds the sidebands of Figure 4. The study simulates it with a raised cosine clipped to 120° or 180° ([inputs.md](../../tools/research/order_analysis/inputs.md#synthetic-model)).
- **As a result field:** `load_zone_deg` is an optional `[start, end]` in fixed housing degrees from the installation settings. The analysis passes it through for display and does not use it. Where 0° lies is still open ([contract](../../tools/research/order_analysis/contract.md#optional-load-zone)).

## 3. Why the speed pulses matter

![Two panels. Left: height of a line at a fixed assumed speed against the speed change within the window, falling to 10 to 32 percent at 60 percent change. Right: line width in spectrum steps, 1.6 steps with pulses in every case, up to 152 steps at a fixed speed.](figures/order-analysis/resolution.svg)

*Figure 5. A clean outer race line (0.3 g, no background, 1500 rpm on average) with angle resampling and with a fixed assumed speed. Height is relative to the angle-resampled line of the same row. Source: `peak_g`, `fixed_peak_g`, `width_order`, `step_order`, `fixed_width_order` and `fixed_step_order` in [resolution.csv](../../tools/research/order_analysis/resolution.csv).*

| Window | Speed change | Line height at fixed speed | Line width at fixed speed | Line width with pulses |
| ---: | ---: | ---: | ---: | ---: |
| 10.65 s | 2 % | 51 % | 0.64 Hz | 0.15 Hz |
| 10.65 s | 10 % | 23 % | 3.16 Hz | 0.15 Hz |
| 10.65 s | 60 % | 10 % | 14.3 Hz | 0.16 Hz |
| 5 s | 2 % | 72 % | 0.66 Hz | 0.33 Hz |

With pulses the line is 1.6 spectrum steps wide at every ramp (0.00608 / 0.00376 at 10.65 s). At a fixed speed the line spreads over the speed change times the order, 14 to 18 Hz at a 60 % change for every window length (`fixed_width_hz`). A longer window then only loses more line height: 32 % at 1 s, 10 % at 10.65 s.

### 3.1 How exact must speed and geometry be?

The detector looks for each line in a window of ±2.5 % around the order that it computed from the geometry. The line leaves this window when the speed is wrong, when the cage slips, or when the entered geometry does not match the bearing. Then the fault is there and is not seen, or it is taken for another part.

![Two charts. Top: how far lines lie from their expected order. A speed set 1 or 2 % too high and a contact angle of 25 degrees instead of 0 stay inside the window of ±2.5 %, a speed 5 % too high does not. In recordings, the CWRU outer race and Ottawa inner race lines lie within 0.5 %, the ten Ottawa outer race lines 3.4 to 6.7 % too low. Bottom: with package R, 91 to 98 % of the damaged races are named up to 2 % speed error, while 33 to 65 % of the healthy bearings are accused; with whole orders masked, no healthy bearing is accused up to about 0.2 %, and the benefit is gone at 1 %.](figures/order-analysis/speed-error.svg)

*Effect of a wrong speed or geometry. Top: computed, and measured in public recordings. Bottom: 120 held-out Paderborn recordings (CC BY-NC 4.0) evaluated again with a wrong speed. On the website you can set the errors yourself. Drawn by [score_figures.py](../../tools/research/order_analysis/score_figures.py) from the [speed study](../../tools/research/detection_improvements/results/speed_findings.md).*

| Rule set | Speed may be wrong by | Why |
| --- | --- | --- |
| Package R | ±2 %, with a cost | The line stays inside the window of ±2.5 %, but the part is often named beside another one: inner ring alone in 30 of 40 recordings at 0 %, in 8 and 7 at −2 and +2 % |
| With the shaft lines taken out (planned for the node) | **±0.5 %** at about 100 revolutions in the window, about ±0.2 % at 266 (*computed*) | A shaft line must lie on a whole order to be removed. More revolutions make the lines narrower |

One pulse per shaft turn meets both by itself. The numbers matter when the speed is typed in or comes from another device.

**What real recordings add.** All ten usable Ottawa outer race lines lie 3.4 to 6.7 % below the computed order, probably because the cage of the lightly loaded bearing slips. The diagnosis missed all of them.

## 4. What "detected" means in `bearing/1`

The result of one window is a JSON object in the format `bearing/1` ([contract](../../tools/research/order_analysis/contract.md)). Per component it carries:

| Field | Meaning |
| --- | --- |
| `order`, `hz` | Fault order from the geometry, and its frequency at the mean speed |
| `score_db` | The contrast of section 2.2. For an owner, the highest score of its pattern |
| `suspect` | **The detection.** True when the component has no owner and its score is at least 16 dB |
| `confidence` | `(score − 10) / 16`, limited to 0 … 1, times 0.75 when a pulse was repaired, 0 for an owned component. A heuristic, not a probability |

`quality.state` is `ok`, `degraded` (single missing pulses were repaired) or `invalid` (the window is rejected; scores are null). Bad pulses reject a window instead of producing a wrong result.

**Read `suspect`, not `score_db`.** In [FTF.json](../../tools/research/order_analysis/examples/FTF.json) the outer race scores 19.8 dB and the rolling element 20.6 dB, both above 16 dB, but `suspect` is false because the cage comb owns them. The cage reports 20.6 dB, the highest score in its pattern, with confidence 0.663. A component with a score between 10 and 16 dB and no owner has a confidence above 0 without being a suspect. Source: example files and [contract.md](../../tools/research/order_analysis/contract.md#result).

## 5. How good it is now

All numbers in this section are simulations on the default geometry, unless a row says otherwise. The noise is the X axis of a 60 s recording of a still sensor on the bench (0.0053 g RMS) plus 0.01 g of white noise, about 0.011 g RMS in total ([design note, section 5](order-analysis-design.md#5-limits)).

### 5.1 Detection against impact size

![Detection matrix: for each window length 1, 2, 5 and 10.65 s and impact peaks 0.01 to 0.08 g, the number of valid windows with the right suspect. At 10.65 s outer race, inner race and rolling element are found in 17 of 17 from 0.02 g; the cage from 0.08 g.](figures/order-analysis/detection-matrix.svg)

*Figure 6. Windows with a suspect on the right component, speed ramp from 1050 to 1950 rpm. Source: `hit_outer`, `hit_inner`, `hit_ball`, `hit_cage` and `valid` (four faults per seed, so valid / 4 per component) in [trials.csv](../../tools/research/order_analysis/trials.csv), rows with `ramp_rpm` 900.*

![Median score against impact peak for 5 s and 10.65 s windows, with the 16 dB threshold and the range of healthy windows. Outer race, inner race and rolling element cross the threshold below 0.02 g at 10.65 s; the cage only above 0.04 g.](figures/order-analysis/scores-vs-amplitude.svg)

*Figure 7. Median score of the right component. Gray band: healthy windows of the same length, median to maximum. Sources: `db_outer`, `db_inner`, `db_ball`, `db_cage` in [trials.csv](../../tools/research/order_analysis/trials.csv) (`ramp_rpm` 900) and `median_db`, `max_db` in [healthy.csv](../../tools/research/order_analysis/healthy.csv).*

| Window | Impact peak | Outer race | Inner race | Rolling element | Cage |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10.65 s | 0.01 g | 0 of 17 | 2 of 17 | 0 of 17 | 0 of 17 |
| 10.65 s | 0.02 g | 17 of 17 (22.3 dB) | 17 of 17 (24.9 dB) | 17 of 17 (19.8 dB) | 0 of 17 (5.8 dB) |
| 10.65 s | 0.04 g | 17 of 17 | 17 of 17 | 17 of 17 | 3 of 17 (15.2 dB) |
| 10.65 s | 0.08 g | 17 of 17 | 17 of 17 | 17 of 17 | 17 of 17 (22.4 dB) |
| 5 s | 0.02 g | 20 of 20 | 20 of 20 | 11 of 20 (15 at steady speed) | 0 of 20 |

With ramp, from [trials.csv](../../tools/research/order_analysis/trials.csv); dB values are medians. At 10.65 s, 3 of 20 seeds were rejected because of missing pulses (`valid` 68 of 80 fault windows, `top_reason` "Ambiguous pulse spacing"), which is why the denominator is 17. Between steady speed and the ramp the scores of outer race, inner race and rolling element differ by at most 0.9 dB from 0.02 g up.

- **The cage is weakest** because its impacts are nine times rarer than those of the outer race.
- **This is the easiest fault model:** one impact of equal size per passage, no load zone. Section 5.2 shows what a load zone costs.

### 5.2 Load zones, two faults and random slip

Held-out seeds 500 to 519, 10.65 s, 1050 to 1950 rpm, 19 valid windows per row. Source: [signatures.csv](../../tools/research/order_analysis/signatures.csv), rows `held_out`, columns `suspect_*`, `exact` and `wrong`.

| Case | 0.04 g | 0.08 g |
| --- | ---: | ---: |
| Inner race in a load zone of 120° or 180°, or modulated at the shaft order | 19 of 19 | 19 of 19 |
| Rolling element, two hits per spin (1 : 1 or 1 : 0.5), also with cage modulation or a 180° zone | 19 of 19 | 19 of 19 |
| Rolling element, hits 1 : 0.5, load zone 120° | **17 of 19** | 19 of 19 |
| Rolling element, one hit per spin, load zone 120° | **1 of 19** | 19 of 19 |
| Cage: the study doubles the cage impacts, so the real peaks are 0.08 and 0.16 g | 19 of 19 | 19 of 19 |

- **Two faults at once** (outer + inner, outer + rolling element, inner + rolling element, at 0.02 and 0.04 g): both found in 19 of 19. A cage fault of 0.04 g beside another fault of 0.02 g was missed in all 57 windows; at 0.08 g beside 0.04 g it was found.
- **Random slip** of 0.5 to 2 % per impact: 19 of 19 in all 24 rows.
- **No wrong component in any of the 1,064 held-out windows.** The exact set of components, no more and no fewer, came out in 987.

**How honest is "held out"?** The rules were set on seeds 100 to 119 (`tuning`). A first look at seeds 300 to 319 changed two thresholds, so they count as tuning too (`tuning_2`). Seeds 500 to 519 were run once after the last change. They change the noise and the pulse errors, not the kind of fault or the geometry ([design note, section 3.3](order-analysis-design.md#33-load-zones-double-impacts-two-faults-and-random-slip)).

### 5.3 Wrong components

![Two matrices of reported against true component. Default geometry: every flag on the diagonal. Eight other geometries, final package R run: mostly on the diagonal; the largest orange cells are 69 rolling element and 33 outer race flags for 864 inner race windows, and 50 rolling element flags for 1,152 shaft-modulated outer race windows. No flag in 720 windows without a bearing fault.](figures/order-analysis/confusion.svg)

*Figure 8. Windows in which each component was a suspect, for each true fault, single-fault cases only. Sources: [signatures.csv](../../tools/research/order_analysis/signatures.csv) (`held_out`), [healthy.csv](../../tools/research/order_analysis/healthy.csv) (10.65 s), [geometries.csv](../../tools/research/order_analysis/geometries.csv) (default rows with *) and [geometries_confirm.csv](../../tools/research/order_analysis/geometries_confirm.csv) (other geometries; columns `suspect_*`, `missed`). Missed for signatures.csv rows is `valid` minus the flags of the expected component.*

- **Default geometry:** 0 wrong components in the held-out cases and in 464 healthy windows. The study's other tables had 3 wrong components in 9,300 valid fault windows ([section 8](#8-where-the-design-note-and-the-data-differ)). With the first rules an outer race fault in a zone that turns with the shaft also raised the inner race (9 of 144); package R removed that.
- **Eight other geometries:** see [section 7.1](#71-other-geometries). The errors left are race faults in a load zone that also raise the rolling element or the other race.

### 5.4 False alarms

![Median, 99th percentile and maximum of the largest component score in healthy windows of 1, 5 and 10.65 s. All maxima are between 11.4 and 12.3 dB, below the 16 dB threshold; margin 3.7 dB at 10.65 s.](figures/order-analysis/healthy-scores.svg)

*Figure 9. Largest of the four scores per healthy window. Only these quantiles are stored. Source: [healthy.csv](../../tools/research/order_analysis/healthy.csv).*

| Window | Valid windows | ≥ 12 dB | ≥ 16 dB (suspect) | Median | 99 % | Maximum |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 s | 492 of 500 | 0 | 0 | 7.0 dB | 11.1 dB | 11.4 dB |
| 5 s | 480 of 500 | 1 | 0 | 8.5 dB | 11.4 dB | 12.1 dB |
| 10.65 s | 464 of 500 | 4 | 0 | 9.1 dB | 11.9 dB | 12.3 dB |

- **0 of 464 at 10.65 s.** For independent windows that would bound the false alarm rate below 0.65 % per window at 95 % confidence (3 / 464).
- **The windows are not independent.** All 500 windows of 10.65 s are cut from one 60 s recording, so each of its samples appears in about 90 windows. The real bound is weaker and cannot be given from this data.
- **The bench has no shaft content in the envelope band.** On other geometries, one or two impacts per revolution (looseness) already raised bearing suspects (Figure 8, last row). The 16 dB threshold must be set again from machine data.

### 5.5 Speed range and pulses per revolution

![Speed range per window length on a log scale. Lowest speed 1020 rpm at 1 s, 510 at 2 s, 204 at 5 s and 96 at 10.65 s. Highest speed 2000 rpm with the D4 envelope, 5682 rpm with a 2.5 kHz envelope and 9000 rpm in the prototype. Dots mark tested speeds; 96 and 120 rpm were rejected at 5 s.](figures/order-analysis/speed-range.svg)

*Figure 10. The window must hold 16 complete revolutions between the first and the last pulse, which takes 17 revolutions with one pulse at a random angle. The envelope must pass 12 orders. Sources: [min_speed.csv](../../tools/research/order_analysis/min_speed.csv), `max_rpm()` in [budget.py](../../tools/research/order_analysis/budget.py), tested speeds from [ppr.csv](../../tools/research/order_analysis/ppr.csv), [trials.csv](../../tools/research/order_analysis/trials.csv) and [fast_ramp.csv](../../tools/research/order_analysis/fast_ramp.csv).*

| Limit | Value | Source |
| --- | --- | --- |
| Lowest speed, 10.65 s window | 96 rpm (17 revolutions). At 16.02 revolutions (90.3 rpm) 1 of 20 pulse positions passed | [min_speed.csv](../../tools/research/order_analysis/min_speed.csv), `ppr` 1 |
| Lowest speed, 5 s window | 204 rpm | same |
| At 96 rpm | Inner race in every valid window (19–21 dB), outer race in 4 to 9 of 9 or 10, rolling element in at most 2, cage never | [ppr.csv](../../tools/research/order_analysis/ppr.csv), 10.65 s rows |
| Highest speed | 2000 rpm with the D4 envelope module (400 Hz low-pass, 1 kHz output); 5682 rpm with a 2.5 kHz envelope; 9000 rpm in the prototype. Not tested above 3000 rpm | `max_rpm()` in [budget.py](../../tools/research/order_analysis/budget.py) |
| Speed change within the window | highest / lowest speed up to 2.4, tested up to 1.86 (1050 to 1950 rpm) | prototype rule in [analysis.py](../../tools/research/order_analysis/analysis.py) |
| Pulses per revolution | 1, 2, 4 and 12 give scores within 1.7 dB of each other. 60 pulses fail at 1500 and 3000 rpm, where 20 µs of timing noise is 3 and 6 % of the interval | `db_*` and `valid` in [ppr.csv](../../tools/research/order_analysis/ppr.csv) |
| Speed change within one revolution | 360 to 840 rpm in 2 s (11 % per revolution): the same scores within 0.4 dB for 1, 2, 4 and 12 pulses | [fast_ramp.csv](../../tools/research/order_analysis/fast_ramp.csv), `ramp_rpm` 480 |
| Edge timing noise | up to 1.5 % of the pulse interval (standard deviation), tested with 266 to 6,390 intervals per window | [jitter.csv](../../tools/research/order_analysis/jitter.csv) |
| Missing pulses | 0.3 %: 80 of 80 valid; 1 %: 48 of 80 | [tach.csv](../../tools/research/order_analysis/tach.csv), `factor` missing |
| Sensor clock error | up to 0.3 % | [tach.csv](../../tools/research/order_analysis/tach.csv), `factor` clock |

**One pulse per revolution is enough** and is the recommendation for J3 ([design note, section 6](order-analysis-design.md#6-speed-sensor-requirements-for-j3)). *Assumed:* impacts have the same size at every speed. On a machine slow impacts are weaker, so low speeds will be harder than shown.

### 5.6 Time and memory on the ESP32-S3

**Measured since:** 0.435 s per axis at 1500 rpm and 10.65 s, about half of the estimate below ([bearing core](bearing-core.md#measured-on-the-board)).

An *estimate*, scaled from the measured resampler and Welch times on the board ([resources, section 2](ressourcen-und-optimierung.md#2-cpu-time-on-core-1)) for a streaming implementation. One axis. Source: [budget.csv](../../tools/research/order_analysis/budget.csv), written by [budget.py](../../tools/research/order_analysis/budget.py).

| Case | FFT points | Resampling | Envelope | Decimation, angle, FFT | Total | Working memory |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 120 rpm, 10.65 s | 2,048 | 139 ms | 586 ms | 24 ms | 0.75 s | 233 KiB |
| 1500 rpm, 5 s | 8,192 | 65 ms | 275 ms | 45 ms | 0.39 s | 200 KiB |
| **1500 rpm, 10.65 s** | 32,768 | 139 ms | 586 ms | 189 ms | **0.91 s** | **604 KiB** |
| 3000 rpm, 10.65 s | 65,536 | 139 ms | 586 ms | 383 ms | 1.11 s | 1,001 KiB |

- **The envelope dominates** and its 55 ms per second is the *assumed* upper estimate of the D4 module, not a measurement.
- **Memory fits in PSRAM**: 0.6 MiB beside the 1,664 KiB raw XYZ capture. A C++ copy of the prototype's whole-window filters would need 0.4 to 0.8 MiB more ([design note, section 7](order-analysis-design.md#7-esp32-s3-estimate)).
- Interval mode records first and computes afterwards, so there is no real-time limit.

<a id="6-what-changed-today-and-why"></a>

## 6. What the two reviews changed

The first version was reviewed twice on 2026-12-18. Both reviews found errors in the rules. The [design note](order-analysis-design.md) records the result; this section shows what changed.

### 6.1 First review: two blocking findings

**Finding 1: the old comb rule named a realistic inner race fault as outer race.** The old rule credited a line to a lower-order component when lines appeared in wide neighbour windows (±10 % of the order, ±0.36 orders for the outer race). The shaft sidebands of an inner race fault in a load zone (Figure 4, top) fell into those windows, and nothing checked for a whole multiple.

| Inner race fault, 120° load zone, seeds 100–119 | Before (review run) | After (`tuning` rows, same seeds) | After (`held_out`) |
| --- | --- | --- | --- |
| 0.04 g | inner race 0 of 17, outer race 14 of 17, rolling element 3 of 17 | inner race 17 of 17, wrong 0 | 19 of 19, wrong 0 |
| 0.08 g | inner race 0 of 17, outer race 17 of 17 | inner race 17 of 17, wrong 0 | 19 of 19, wrong 0 |

**Fix:** the single comb rule was replaced by the three rules of section 2.3. The comb rule now measures the spacing from the lines, needs a whole multiple of at least 2 and checks narrow windows (±2 spectrum steps) on both sides.

**Finding 2: the rolling element was only scored at its spin order.** Simulator and detector shared the assumption of one impact per spin. A ball spall hits both races, so the line is at twice the spin order, often with cage sidebands.

| Rolling element fault | Before (review run, seeds 100–119) | After (`tuning`, same seeds) | After (`held_out`) |
| --- | --- | --- | --- |
| Two equal hits per spin, 0.04 and 0.08 g | rolling element 0 of 17, no suspect at all | 17 of 17, wrong 0 | 19 of 19, wrong 0 |
| Hits 1 : 0.5 with cage modulation | cage 17 of 17, inner race 5–7 of 17, rolling element 4 of 17 | 17 of 17, wrong 0 | 19 of 19, wrong 0 |

**Fix:** score at the larger of 1× and 2× the spin order, the sideband and modulation rules for cage sidebands, and the 2× hit model in the simulator ([signals.py](../../tools/research/order_analysis/signals.py) `hits`, `zone`).

![Rolling element score per held-out window with two equal hits per spin. Before, scored at the spin order only: 0 of 19 suspect at 0.04 and 0.08 g, medians 7.4 and 7.5 dB. After: 19 of 19, medians 33.9 and 41.0 dB.](figures/order-analysis/review-ball-2x.svg)

*Figure 11. Finding 2 recomputed: one dot per held-out window, scored at 1× only and with today's rule. The "after" medians (33.9 and 41.0 dB) equal `db_ball` of the matching `held_out` rows in [signatures.csv](../../tools/research/order_analysis/signatures.csv).*

**Where the "before" numbers come from.** The tables quote the first review's report of 2026-12-18, which is not stored in the repository. The five commits on `research/order-analysis` contain only the final code, so the old comb rule cannot be rerun. Figure 11 recomputes finding 2 with today's contrast function at 1× only, which is how the rolling element was scored before.

**The first review's other fixes** (the "before" column again from the review report):

| Topic | Before | After |
| --- | --- | --- |
| False alarm statistic | "< 0.21 % at 95 %", pooled over three window lengths as if independent | 0 of 464 for the recommended window, < 0.65 % only if independent, and stated as not independent ([section 5.4](#54-false-alarms)) |
| Highest speed | 9000 rpm, while the planned D4 envelope passes only 400 Hz | One limit per envelope path: 2000, 5682 and 9000 rpm |
| Memory | Whole-window buffers of the prototype not counted | Streaming estimate, plus 0.4–0.8 MiB for a whole-window copy |
| Pulse check at the window edges | Median filter padded with zeros, so a speed change of about 9.5 % per revolution at the edge was rejected | Edge intervals repeated (`mode="nearest"`) |
| First pulse | Always at t = 0, so no revolution was lost at the edges | Random angle per seed: the lowest speed became 17 revolutions (96 rpm) |
| `load_zone_deg` | Location undefined | Optional top-level `[start, end]`, start > end wraps through 0° |

### 6.2 Second review: other geometries

The second review re-ran the first review's cases and tried four other bearing geometries, shaft-modulated outer race faults and shaft impacts without a bearing fault, on new seeds 700 to 719. It found wrong components that the default geometry hides ([section 7.1](#71-other-geometries)).

**What changed:** the claims were narrowed to the default geometry, [section 3.9](order-analysis-design.md#39-other-geometries-and-the-package-r-rules) of the design note records the cases, and the rule revision became **package R** (5 days, *estimated*), which must come **before firmware package 6** and before the JavaScript mirror of the demo is called final ([work packages](order-analysis-design.md#11-work-packages-for-the-c-implementation)). The contract got exact expressions, tie and rounding rules, and a second implementation in plain Python as golden test ([test_contract.py](../../tools/research/order_analysis/test_contract.py)). The contract now also defines owner chains (a score follows owners to the top of the chain) and `round(x) = floor(x + 0.5)`. The three rules themselves stayed; the revision for the uncovered patterns followed later in package R ([section 6.3](#63-package-r-rules-for-other-geometries)).

### 6.3 Package R: rules for other geometries

On 2026-12-20 the rules were revised for the three patterns of the second review ([design note, section 3.9](order-analysis-design.md#39-other-geometries-and-the-package-r-rules)):

- **The outer race became a sideband head** like the inner race: an outer race fault that is stronger on one side of the shaft has sidebands one shaft order apart, and one of them can sit on the inner race order.
- **Harmonics carry sidebands too:** twice the race orders, and up to four times the rolling element order with cage spacing. When two heads explain the same line, the one with the stronger line wins.
- **Impacts once or twice per revolution** (looseness, rubbing) form a comb on whole orders. That comb now owns its lines and is never reported, so a healthy machine with looseness raises no bearing suspect.
- **A configuration check** names geometries where a bearing order lies within 2.5 % of a whole order, or where the two race orders differ by about a whole number.

**How it was tested.** The slip of each fault is now drawn at random within ±2.5 %. The rules were chosen on five geometries and two seed sets. Two confirmation runs on fresh seeds found two flaws in the new shaft comb rule, which were fixed; those runs then counted as selection data. A final run on seeds never used before, with nine geometries, was made once. Only one of the nine, a 6203-like bearing, had not been seen before; it alone is fully independent evidence: 29 of 702 windows with a wrong component (first rules 183) and no suspect in 90 healthy windows (first rules 72). No pass criterion was set beforehand.

| Final run, seeds 5000 to 5019 | First rules | Package R |
| --- | ---: | ---: |
| Windows with a wrong component, nine geometries | 1,127 of 5,670 | **166 of 5,670** |
| Of these without any bearing fault (shaft impacts) | 396 of 810 | **0 of 810** |
| Default geometry | 20 of 414 | **0 of 414** |
| Windows with a missed component | 385 | 428 |

Source: [geometries_confirm.csv](../../tools/research/order_analysis/geometries_confirm.csv); the first rules were run on the same seeds for this table only.

**What it costs:** 43 more missed windows, all on geometries with an order or a race gap near a whole number. There the shaft comb or a sideband can take the line of a real fault.

## 7. Known limits

### 7.1 Other geometries

Windows with a wrong component in the final package R run, 20 seeds per row, slip drawn within ±2.5 %. Source: column `wrong` of [geometries_confirm.csv](../../tools/research/order_analysis/geometries_confirm.csv).

| Geometry (balls, ball, pitch, angle) | Orders BPFO, BPFI, BSF, FTF | Warning | Wrong, package R | Wrong, first rules |
| --- | --- | --- | ---: | ---: |
| default (9, 8 mm, 40 mm, 0°) | 3.6, 5.4, 2.4, 0.4 | none | 0 of 414 | 20 |
| 6205-like (9, 7.94 mm, 39 mm, 0°) | 3.584, 5.416, 2.354, 0.398 | none | 2 of 702 | 69 |
| 13 balls at 40° (13, 9.525 mm, 46 mm, 40°) | 5.469, 7.531, 2.354, 0.421 | races | 1 of 702 | 87 |
| 13 balls at 25° (13, 7.5 mm, 38.5 mm, 25°) | 5.352, 7.648, 2.487, 0.412 | whole | 1 of 702 | 60 |
| inner = outer + 2 (10, 8 mm, 40 mm, 0°) | 4.0, 6.0, 2.4, 0.4 | whole, races | 2 of 522 | 95 |
| inner = outer + 1 (8, 5 mm, 40 mm, 0°) | 3.5, 4.5, 3.938, 0.438 | whole, races | 11 of 522 | 247 |
| 6203-like (8, 6.747 mm, 28.5 mm, 0°) | 3.053, 4.947, 1.994, 0.382 | whole | 29 of 702 | 183 |
| 6309-like (8, 17.46 mm, 72.5 mm, 0°) | 3.037, 4.963, 1.956, 0.380 | whole, races | 49 of 702 | 172 |
| 12 balls at 15° (12, 7.938 mm, 34 mm, 15°) | 4.647, 7.353, 2.033, 0.387 | whole | 71 of 702 | 194 |

The orders are computed by `orders()` and the warnings by `geometry_warnings()` in [analysis.py](../../tools/research/order_analysis/analysis.py). The default geometry has no single-fault rows in this run, because sections 5.1 and 5.2 cover them.

**What is left:**

1. **Low lines on whole orders.** An inner race fault in a load zone, or an outer race fault modulated by the shaft, puts lines at orders 1, 2 and 3: the modulation itself. A rolling element order near 2 (6203-, 6309-like, 12 balls at 15°) or an outer race order near 3 (6203-, 6309-like) takes such a line. On 12 balls at 15° an inner race fault in a zone of 180° raised the rolling element in every window.
2. **Races a whole number apart** (inner = outer + 1, 6309-like). In a narrow load zone the sidebands of a race fault are as high as the line itself, and the other race can win.
3. **A fault on a whole order** can be taken by the shaft comb and is then missed: when its load zone fills the comb, or when a rolling element fault with a strong line at the spin order lands exactly on order 2.
4. **Harmonic carriers beyond the end of the spectrum** (12 orders, or 1.1 times the highest scored order) have no line, so on bearings with high orders the harmonic sideband rule does not act.

**A bearing order, or twice the rolling element order, near a whole shaft order is still a warning sign**, now named by the configuration check. On such a bearing, read a rolling element suspect next to a race suspect as "check the race".

### 7.2 Cage or rolling element

- A cage line needs four times the impact size of the other components (0.08 g against 0.02 g, Figure 6).
- A rolling element fault in a narrow load zone produces a comb at the cage order. The modulation rule separates it from a cage fault only while the rolling element lines are strong.
- A weak cage fault can show first at its sixth harmonic, which is the rolling element order of the default geometry. The one wrong component in [trials.csv](../../tools/research/order_analysis/trials.csv) (`wrong_extra` 1, 10.65 s, 0.04 g, ramp) is such a case according to the design note; the CSV counts the window but does not name the component.
- On the 6205-like geometry, a rolling element fault in a 120° zone at 0.04 g was reported as cage in 3 of 18 windows.

**Recommendation of the design note:** read cage and rolling element as one group ("rolling element set") until a test rig says otherwise.

### 7.3 Other limits

- **Simulator artefact at constant speed.** The simulator samples the abrupt start of each impact without an anti-aliasing filter. At a constant 2000 to 3000 rpm this added a second suspect in 14 to 26 of 60 windows; with band-limited impacts in 0 ([sampling.csv](../../tools/research/order_analysis/sampling.csv)). *Assumed:* the real sensor behaves like the band-limited model.
- **No location.** The method names the part, not where on it the damage is.
- **Two faults that fit one pattern** are reported as one.
- **The diagnosis uses 2–4 kHz** of a signal that ends at 4.5 kHz; the sensor itself reaches about 6 kHz. Early faults that ring at 10–30 kHz are out of reach ([interval mode, section 3](intervallbetrieb-und-betriebsarten.md#3-the-measurement-cycle)).

### 7.4 Measured, simulated, assumed

| Item | Status | Where |
| --- | --- | --- |
| Bench background noise, 0.0053 g RMS, 60 s still sensor | measured | [inputs.md](../../tools/research/order_analysis/inputs.md) (0.00528 g) |
| Resampler 39.1 ms and Welch 58.3 ms per second for three axes | measured on the board | [resources, section 2](ressourcen-und-optimierung.md#2-cpu-time-on-core-1) |
| Every detection, false alarm and pulse figure on this page | simulated | the CSV files named in each table |
| Impact model: 3 kHz ringing, 0.7 ms decay, same size at every speed, load zone as clipped raised cosine | assumed | [signals.py](../../tools/research/order_analysis/signals.py) |
| Envelope band 2–4 kHz fits the structure | assumed | [analysis.py](../../tools/research/order_analysis/analysis.py) |
| Threshold 16 dB, tolerance ±2.5 %, ratio 0.5 of the pattern rules, confidence from 10 to 26 dB | assumed, set on simulations | [contract.md](../../tools/research/order_analysis/contract.md#scoring-rules) |
| The bench recording stands for a machine background | assumed | [design note, section 13](order-analysis-design.md#13-assumptions-and-open-points) |
| The sensor's anti-aliasing filter removes the constant-speed artefact | assumed | [sampling.csv](../../tools/research/order_analysis/sampling.csv) |
| ESP32-S3 envelope cost (55 ms/s), FFT in PSRAM twice as slow, 200 ns per interpolated point | assumed | [budget.py](../../tools/research/order_analysis/budget.py) |
| Pulse capture resolution of 1 µs, MCPWM capture on the ESP32-S3 | assumed (read from the ESP32-C6 page of the IDF docs) | [design note, section 6](order-analysis-design.md#6-speed-sensor-requirements-for-j3) |

## 8. Where the design note and the data differ

Checked against the CSV files on 2026-12-18. The design note has since been corrected for the first, second and fifth row (eight rows, up to 3.6 dB, cage peaks 0.08 and 0.16 g); the other rows still apply.

| Design note says | Data says | Where |
| --- | --- | --- |
| "In the **four rows** at a constant 3000 rpm, 109 of 304 valid fault windows also flagged a second component" ([section 3.7](order-analysis-design.md#37-pulses-per-revolution-and-speed)) | 109 of 304 is right, but it is **eight rows**: 1, 2, 4 and 12 pulses at 5 s and at 10.65 s | [ppr.csv](../../tools/research/order_analysis/ppr.csv), `rpm` 3000, `ramp_rpm` 0, `wrong_extra` |
| Random slip of 2 % that accumulates "lowers the score by 2 to 3 dB" ([section 3.3](order-analysis-design.md#33-load-zones-double-impacts-two-faults-and-random-slip)) | For the rolling element at 0.04 g it is **3.6 dB**: 33.9 dB with two equal hits, 30.3 dB with the 2 % walk, same seeds | [signatures.csv](../../tools/research/order_analysis/signatures.csv), `held_out`, `db_ball` |
| Highest speed "about 5600 rpm" with a 2.5 kHz envelope | `max_rpm(rate_hz=2500)` gives **5682 rpm** (2500 / 2.2 / 12 × 60) | [budget.py](../../tools/research/order_analysis/budget.py) |
| "In the other tables 3 of 9,300 valid windows had one" (wrong component) | Reproduced only as the sum of trials (2,464), tach (1,380), jitter (724), ppr without the constant 3000 rpm rows (3,192), fast_ramp (948) and the encoder rows of tacholess (592): 9,300 windows, 3 wrong. The note does not name the tables. The tracked rows of tacholess (1 of 1,310) and the constant rows (21 of 1,920) are not in it | `valid`, `wrong_extra` of those files |
| Cage, held-out: "0.04 and 0.08 g, 19 of 19" ([section 3.3](order-analysis-design.md#33-load-zones-double-impacts-two-faults-and-random-slip)) | The single cage case doubles its impacts (`gain=2` in `study.signatures`), so the peaks were **0.08 and 0.16 g**. At 0.04 g the cage is found in only 0 to 3 of 17 windows of trials.csv | [study.py](../../tools/research/order_analysis/study.py), [signatures.csv](../../tools/research/order_analysis/signatures.csv) case `cage` |
| Which component a single wrong window raised (for example "a cage fault … reported as rolling element") | The CSV files count windows with any extra suspect (`wrong_extra`) and do not name the component, so these statements cannot be checked from the data | [trials.csv](../../tools/research/order_analysis/trials.csv), [jitter.csv](../../tools/research/order_analysis/jitter.csv), [tacholess.csv](../../tools/research/order_analysis/tacholess.csv) |

The line heights in the resolution table of the design note are relative to the angle-resampled line of the same row, as in Figure 5. Against the steady-speed line of the same window, the 5 s and 2 % value would be 71 % instead of 72 %.

## 9. What the board, the test rig and the historical data must show

**On the board, without a machine** ([protocol B1 to B7](order-analysis-design.md#101-board-on-the-bench-without-a-machine)):

- Pulse capture from a function generator at 2 Hz to 3 kHz: no missing or extra pulse, timing spread below 1.5 % of the interval, also under full load with Wi-Fi.
- Speed from a generator sweep within 0.1 %.
- A common time base between pulses and samples, and the sensor sample rate measured to 0.1 % (the analysis tolerates 0.3 %).
- Computing time and memory per step against [section 5.6](#56-time-and-memory-on-the-esp32-s3).

**On a test rig or a machine with known bearings** ([protocol R1 to R9](order-analysis-design.md#102-test-rig-with-a-shaft-and-bearings)):

- A healthy reference at 120 to 3000 rpm: no suspect. The largest score per speed sets the threshold.
- The real resonance, to choose the envelope band instead of the assumed 2–4 kHz.
- Seeded outer and inner race faults: the right race in at least 90 % of valid cycles and no wrong race, including at constant speed. Measure how often seeded rolling element faults produce a hint and check that hints alone raise no alarm.
- Load zone, slip and geometry tolerance, pulses per revolution, trials of the experimental sensorless fallback, and a several-day run for the false alarm rate.

**Herr Kabelitz's historical data** (about ten years, other sensors, not yet available). The import is ready: [inputs.py](../../tools/research/order_analysis/inputs.py) and `python study.py --dataset <file> --axis 0 --pulses <times.txt> --ppr 1 --geometry <geometry.json>` ([design note, section 9](order-analysis-design.md#9-historical-data)). The data can show:

- **False alarm rates and thresholds on real machines**: the healthy score distribution that this page only has for the bench.
- **Detection only with labels**: documented damages or bearing changes, and a speed signal or at least the speed range.
- **Whether the rules work on the real bearing geometries**, which matters most after section 7.1.

To clarify first: sample rate and bandwidth (the envelope band needs content up to 4 kHz), sensor and mounting, speed signal, bearing type, documented damages and usage rights. Keep the data out of Git.

## 10. Reproduce the figures

From `tools/research/order_analysis/`:

```powershell
python figures.py                                   # nine figures, plain Python
python figures.py --simulate --background <path>\stage3-quiet60-20261204.xyz
                                                    # also Figures 4 and 11, needs NumPy and SciPy
```

| Figure | File | Data |
| --- | --- | --- |
| 1 | [order-map.svg](figures/order-analysis/order-map.svg) | orders in `examples/healthy.json` |
| 2 | [pipeline.svg](figures/order-analysis/pipeline.svg) | none (diagram) |
| 3 | [spectrum-examples.svg](figures/order-analysis/spectrum-examples.svg) | `examples/healthy.json`, `BPFO.json`, `FTF.json` |
| 4 | [spectrum-patterns.svg](figures/order-analysis/spectrum-patterns.svg) | runs `signals.py` and `analysis.py`, seed 500 |
| 5 | [resolution.svg](figures/order-analysis/resolution.svg) | `resolution.csv` |
| 6 | [detection-matrix.svg](figures/order-analysis/detection-matrix.svg) | `trials.csv` |
| 7 | [scores-vs-amplitude.svg](figures/order-analysis/scores-vs-amplitude.svg) | `trials.csv`, `healthy.csv` |
| 8 | [confusion.svg](figures/order-analysis/confusion.svg) | `signatures.csv`, `healthy.csv`, `geometries.csv` |
| 9 | [healthy-scores.svg](figures/order-analysis/healthy-scores.svg) | `healthy.csv` |
| 10 | [speed-range.svg](figures/order-analysis/speed-range.svg) | `min_speed.csv`, `ppr.csv`, `trials.csv`, `fast_ramp.csv`, limits of `budget.py` |
| 11 | [review-ball-2x.svg](figures/order-analysis/review-ball-2x.svg) | runs `signals.py` and `analysis.py`, seeds 500–519 |

The recording is private and stays outside Git. Without `--background` (or `ORDER_QUIET_XYZ`) Figures 4 and 11 use white noise only and say so in their subtitle. The CSV files themselves come from `study.py` ([design note, section 12](order-analysis-design.md#12-reproduce-the-numbers)); the long studies were not rerun for this page.
