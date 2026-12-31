# Bearing damage detection at a glance

[Project overview](../README.md) · [Illustrated explanation](firmware/order-analysis-explained.md) · [Design note](firmware/order-analysis-design.md) · [Test on real bearings](research/real-bearing-data.md) · [Diagnosis demo](diagnosis-demo.md) · [Interval mode](firmware/intervallbetrieb-und-betriebsarten.md)

> **Status, 2026-12-25: research, on trial in the firmware.** The node computes the diagnosis in the background after the shell command `bearing on` ([bearing core](firmware/bearing-core.md#on-the-node-the-diagnosis-in-the-background)). It is off after every start and changes no trigger. On the node it was tested only with test pulses and a sensor without a damaged bearing. The method was tested on the PC on simulations, on public recordings from lab test rigs and from nine machines of a pulp mill ([factory test](research/factory-bearing-data.md)), and on a shaker, never on a machine of our own.

A rolling bearing with a damaged spot knocks in a fixed rhythm, and the rhythm tells which part is damaged. This page explains how that works, starting from zero, and how far the diagnosis can be trusted today. It takes about 10 minutes and needs no prior knowledge of bearings.

**In short:**

- **Each bearing part has its own rhythm.** Whenever a ball rolls over a damaged spot there is a short impact. The number of impacts per shaft turn follows from the geometry of the bearing. It differs for the outer race, the inner race, the balls and the cage.
- **The node will search for these rhythms.** It needs one vibration axis and one pulse per shaft turn from a speed sensor. A part whose rhythm stands out is reported as a **suspect**.
- **Damaged races are mostly found.** On the three public data sets with a trustworthy speed, the diagnosis named 170 of 189 damaged races. Of the 19 misses, 12 are the outer race records of one data set, whose rhythm lies outside the searched range.
- **Ball and cage damage is not found reliably:** 1 of 14 ball faults on the data sets with a trustworthy speed. On UORED, where many speeds are wrong, 7 of 10 ball faults, mostly beside another part, and 0 of 10 cage faults.
- **Healthy bearings are accused too often:** 42 of 93 healthy recordings had a suspect (80 of the 93 come from one bearing), and 19 of 20 on UORED. The node therefore has to learn the healthy level on its own machine before it may raise an alarm.
- **Healthy factory machines were quieter than the lab rigs.** 0 false race alarms in 421 measurements on three machines, but with records of only 1.3 to 2 s. There a learned healthy level brought no gain. Wrong bearing orders or a speed that is 0.2 % off did more harm than the rules ([section 3.6](#36-factory-machines-and-more-bearing-types)).
- **The result names a part, not a place or a size.** It cannot say where on the race the spot is, which ball is damaged or how large the damage is.

## What has been tested, and what has not

| Test | Material | Result | What it shows |
| --- | --- | --- | --- |
| **Simulation** ([3.2](#32-bearing-diagnosis-in-simulation-found-wrong-part-healthy), [3.3](#33-other-bearing-geometries-in-simulation-package-r)) | Computed impacts on top of the noise of a still sensor | Impacts of 0.02 g on races and balls found in every valid window; no wrong part in 1,064 windows; no alarm in 464 healthy windows | The method works as designed. Its assumptions are not tested |
| **Public recordings** ([3.4](#34-real-damaged-bearings-four-public-data-sets), [3.5](#35-what-the-improvements-change)) | 368 recordings of real bearings from four lab test rigs, other sensors | Most race faults found, few ball faults, no cage faults, many healthy bearings accused | The method finds real race damage. The fixed limit is not enough |
| **Factory machines and two more rigs** ([3.6](#36-factory-machines-and-more-bearing-types)) | Public recordings from nine pulp mill machines, HUST and Madrid | 7 of 9 damaged races reported 4 to 116 days before the bearing change; no race alarm on three healthy machines | The method also works outside the lab, with other sensors and short records |
| **Added damage** ([study](diagnostics/artificial-damage.md)) | Computed impacts added to 73 healthy public recordings | Outer race damage named in 59 of 60 recordings at 8 dB below the machine's own level between 2 and 4 kHz | How weak the damage may be |
| **Shaker** ([results](diagnostics/shaker-results.md)) | 36 public recordings and simulated damage, played into **our sensor** | Same verdict as on the original file for 34 of 36 | Sensor, node and recording pass the signal on correctly |
| **Damaged bearing on our own sensor** | none | **never tested** | – |
| **Machine of the target application** | none | **never tested**, not even healthy | – |

## Words used on these pages

| Word | Meaning |
| --- | --- |
| **Order** | Events per shaft turn. Order 3.6 at 1500 rpm (25 turns per second) means 90 events per second |
| **Envelope** | The height of a fast oscillation over time. It turns each ringing impact into one pulse |
| **Window** | The stretch of signal evaluated at once, 10.65 s in the planned measuring cycle |
| **Score** | How far a line stands above the lines beside it, in dB. 20 dB is a factor of 10 |
| **Suspect** | A part with a score of 16 dB or more whose line belongs to no other part |
| **False call** | A suspect on a healthy bearing |
| **Seeded fault** | Damage made on purpose, for example by spark erosion |
| **Held out** | Recordings that were not looked at while the rules were chosen |
| **Package R** | The present set of rules, as Python code since 2026-12-21 and in the C++ [bearing core](firmware/bearing-core.md) |

## 1. From vibration to a damaged part, in four steps

### (a) A spot on a part produces an impact train

![A ball bearing with a red spot on the outer race next to a synthetic acceleration signal: short ringing impacts every 11.1 ms, with the envelope drawn over them.](assets/bearing/impact-train.svg)

*Figure 1. Schematic. A spot on the outer race of the default bearing at 1500 rpm: 3.6 impacts per revolution × 25 revolutions per second = 90 impacts per second, one every 11.1 ms. Synthetic signal from [bearing_figures.py](../tools/research/order_analysis/bearing_figures.py).*

Each impact is too short to show up as a line in a normal spectrum. It makes the housing ring at a structural resonance of a few kHz, and the ringing dies away within about a millisecond. What carries the information is **how often** the ringing starts.

### (b) The geometry fixes how often per revolution each part is hit

![Impact ticks during five shaft revolutions for a spot on each part of the default bearing: outer race 18, inner race 27, rolling element 24 (two hits per spin), cage 2.](assets/bearing/fault-orders.svg)

*Figure 2. Schematic. Impacts during five shaft revolutions, default bearing of the study (9 balls, 8 mm balls, 40 mm pitch diameter, 0° contact angle).*

| Part | Short name | Why it is hit | Formula, `a = d/D · cos α` | Default bearing |
| --- | --- | --- | --- | ---: |
| Outer race | BPFO | the fixed ring: every ball rolls over the spot | `n/2 · (1 − a)` | 3.6 |
| Inner race | BPFI | the turning ring: the balls meet the spot more often | `n/2 · (1 + a)` | 5.4 |
| Rolling element | BSF | a spot on a ball turns once per ball spin and hits both races, so the impacts come at 2 × 2.4 = 4.8 | `D/(2d) · (1 − a²)` | 2.4 |
| Cage | FTF | the ball set turns once around the shaft | `(1 − a)/2` | 0.4 |

`n` is the number of balls, `d` the ball diameter, `D` the pitch diameter and `α` the contact angle. The values are **orders**, events per shaft revolution. At 1500 rpm they are 90, 135, 60 and 10 Hz. For the rolling element 2.4 is the spin rate; its impacts come at 4.8, which is 120 Hz. The website computes them for any geometry on its page "Bearing", with a turning bearing. Source: [explainer, section 1](firmware/order-analysis-explained.md#1-the-problem).

### (c) Envelope and order spectrum make the rate visible

![Three panels with a simulated outer race fault: raw acceleration in which the impacts hide under the shaft line and noise; the envelope of the 2–4 kHz band with one pulse per impact, 11.1 ms apart; the envelope order spectrum with lines at 3.6, 7.2 and 10.8.](assets/bearing/envelope-chain.svg)

*Figure 3. Simulated outer race fault with impacts of 0.05 g at a constant 1500 rpm, processed with the filters and rules of the study. Coloured stripes show where each part would put its line. On the website the figure has controls: choose the damaged part, the impact size and the speed, and switch the speed pulses off.*

**What to notice.** In the raw signal the impacts are hardly higher than the noise. The line at 3.6 orders still stands clearly above everything beside it, because about 960 impacts in 10.65 s add up in one place.

- **Why the envelope.** A band-pass around the resonance removes the shaft line and the low-frequency noise. The envelope, the height of the ringing, then rises once per impact. Its spectrum has a line at the impact rate and its harmonics. The study assumes a resonance at 3 kHz inside a fixed band of 2–4 kHz. On a machine the band must be chosen from a measurement ([design note, section 5](firmware/order-analysis-design.md#5-limits)).
- **Why orders instead of Hz.** On a real machine the speed drifts. With a fixed frequency axis a speed change of 2 % within a 10.65 s window halves the line height. The node therefore time-stamps a speed pulse, one per revolution is enough, and resamples the envelope at equal shaft angles. The line then stays 1.6 spectrum steps wide at any speed ramp:

![Left: line height at a fixed assumed speed falls to 10 to 32 percent at a 60 percent speed change. Right: line width stays at 1.6 spectrum steps with speed pulses and grows to 152 steps without.](firmware/figures/order-analysis/resolution.svg)

*Figure 4. Reused from the [explainer, section 3](firmware/order-analysis-explained.md#3-why-the-speed-pulses-matter). Simulated clean outer race line, with and without speed pulses.*

### (d) Matching: whose pattern of lines is present?

One fault puts lines at several orders, and some of them land on another part's order. The cage comb (every 0.4) hits the rolling element order (6 × 0.4) and the outer race order (9 × 0.4). A load zone puts sidebands one shaft order beside the inner race line:

![Fault orders of the default bearing between order 0 and 12: outer race at 3.6 with harmonics, inner race at 5.4 with sidebands, rolling element at 2.4 and 4.8, cage comb every 0.4.](firmware/figures/order-analysis/order-map.svg)

*Figure 5. The fingerprint of each part. Reused from the [explainer, section 1](firmware/order-analysis-explained.md#1-the-problem).*

The node decides in three steps ([contract](../tools/research/order_analysis/contract.md#scoring-rules)):

1. **Score each part.** Take the highest envelope line within ±2.5 % of its order and compare it in dB with the median of the lines up to 1.5 orders around it. The rolling element is scored at 1× and 2× its order.
2. **Apply the pattern rules.** If a line belongs to another part's comb or sidebands, that part *owns* it. An owned part is not reported. The rules are comb, sideband and modulation; package R adds a shaft comb (section 2).
3. **Verdict.** A part with a score of **16 dB** or more and no owner is a **suspect**. The confidence `(score − 10) / 16`, limited to 0 … 1, is a heuristic, not a probability. A window with bad speed pulses is rejected as `invalid` instead of giving a wrong answer.

![Three envelope order spectra: healthy with flat noise, an outer race fault with lines at 3.6, 7.2 and 10.8, and a cage fault with a comb every 0.4 whose lines at the rolling element and outer race orders are owned by the cage.](firmware/figures/order-analysis/spectrum-examples.svg)

*Figure 6. Three verdicts from the example files (2 s window, 1200 to 1800 rpm, impacts of 0.12 g, white noise only). Healthy: no suspect. Outer race: suspect at 36.6 dB. Cage: the rolling element (20.6 dB) and outer race (19.8 dB) lines pass 16 dB, but they belong to the cage comb, so only the cage is reported. Reused from the [explainer, section 2.1](firmware/order-analysis-explained.md#21-what-the-spectrum-looks-like).*

## 2. What can mimic a bearing fault

| Source | What it does in the envelope spectrum | How the rules handle it |
| --- | --- | --- |
| **Looseness, rubbing, a coupling** | One or two impacts per revolution: a comb of lines at whole orders 1, 2, 3 … | Package R: a complete comb at exactly whole orders belongs to the shaft and is never reported |
| **Unbalance, a load that turns with the shaft** | Modulates an outer race fault at the shaft order. Its upper sideband can sit on the inner race order | Package R: the outer race became a sideband head like the inner race |
| **Load zone** | A fault only hits hard in the loaded part of the bearing. The inner race line gets sidebands at ±1, ±2 shaft orders, the rolling element line gets cage sidebands ([Figure 4 of the explainer](firmware/order-analysis-explained.md#23-the-pattern-rules)) | Sideband and modulation rules since the first review |
| **Smooth shaft lines** (orders 1 to 6, no impacts) | Lie far below the 2–4 kHz band | The band-pass removes them: no suspect in 18 valid windows on each of the five geometries of the second review |

![Top row: a shaft comb at whole orders 1 to 7. Second row: an outer race comb at 3.6 and 7.2. Third row: score windows of the default bearing fall between whole orders. Bottom row: every score window of a 6203-like bearing contains a whole order.](assets/bearing/shaft-vs-bearing-comb.svg)

*Figure 7. Schematic. Orders from `orders()` in [analysis.py](../tools/research/order_analysis/analysis.py). On the default bearing no score window contains a whole order. On a 6203-like bearing (BSF 1.994, BPFO 3.053, BPFI 4.947) every window contains one, so a shaft comb can pose as a bearing fault.*

**The warning sign:** a bearing order, or twice the rolling element order, within 2.5 % of a whole shaft order. Package R's configuration check (`geometry_warnings()`) names such geometries (`whole`). It also names race orders that differ by about a whole number (`races`).

## 3. How accurate is it?

There are two levels. **Event detection** says "something changed" without knowing what. **Bearing diagnosis** names the part. The event detection numbers are from simulations; its only real impact data is a 4 min knock recording, replayed in Python as a regression case. The bearing diagnosis has simulation figures (sections 3.2 and 3.3) and a test on public recordings of real damaged bearings (sections 3.4 to 3.6). The limits in section 3.7 are prototype rules, calculations and the sensor's bandwidth.

### 3.1 Event detection: stage A with rule B

Stage A learns a band per channel (RMS, peak and kurtosis on X, Y and Z) and raises an event when a 1 s window leaves it ([baseline v2](firmware/baseline-v2-design.md#known-limit-recurring-impacts-of-varying-strength)). On a machine that knocks with varying strength, every knock a little harder than the learned ones started an event: 14 in 135 armed windows on the bench. Rule B, an impact cluster line at `z` = 4 with a sustained-rise test, fixes that. **Owner decision of 2026-12-18:** option B is the default, because the target application is slowly developing damage. Rule and parameters stay configurable per preset ([decision](firmware/impact-threshold-study.md#decision-needed)). The rule is in the firmware and on in the preset `machine` ([port](firmware/impact-rule-firmware.md)); a check with real impacts on the board is open.

| Question | Stage A alone | Rule B | Test conditions |
| --- | --- | --- | --- |
| False events with recurring impacts | 40 to 143 per hour | **0.015 per hour** (10 in 666 run-hours, at most 0.025 per hour at 95 %) | synthetic, three channels; a node has nine, so up to three times as many |
| Knock recording, 2026-12-16 | 14 events | **0** in 135 armed windows | the only real impact data, 4 min of hand knocks |
| Smallest single impact, quiet machine | 0.4 m/s² | **0.4 m/s²**, unchanged | synthetic bench level and quiet recordings |
| Smallest single impact while knocks are learned | 1.5 to 3 m/s² | **5 to 20 m/s²** | learned impacts of 1 m/s² mean peak, 1 h learning, spreads 33 to 65 % |
| Rare new group of harder impacts | — | **0 to 38 events per hour**, without end | 1 to 5 % of the impacts; a documented limit |
| Load change under impacts | step test 28 of 30 | **24 of 24** runs with a level rise of ×1.3 to ×2; step test 30 of 30 | sustained-rise test |

Sources: [impact threshold study](firmware/impact-threshold-study.md#in-short), [explained, section 7](firmware/impact-threshold-explained.md#7-the-trade-off-false-events-against-sensitivity).

### 3.2 Bearing diagnosis in simulation: found, wrong part, healthy

**Simulation.** Default bearing, 10.65 s window, speed ramp 1050 to 1950 rpm, noise about 0.011 g RMS (bench recording plus white noise), 3 kHz resonance assumed. The healthy result did not hold on real bearings (section 3.4).

![Detection matrix: for window lengths of 1, 2, 5 and 10.65 s and impact peaks of 0.01 to 0.08 g, the number of valid windows with the right suspect. At 10.65 s outer race, inner race and rolling element are found in 17 of 17 windows from 0.02 g, the cage from 0.08 g.](firmware/figures/order-analysis/detection-matrix.svg)

*Figure 8. Found faults against impact size and window length. Reused from the [explainer, section 5.1](firmware/order-analysis-explained.md#51-detection-against-impact-size).*

| Question | Result | Test conditions |
| --- | --- | --- |
| Smallest fault found in every valid window | **0.02 g** peak (about 0.2 m/s²): outer race, inner race and rolling element, 17 of 17 each | even impact train; 3 of 20 windows rejected for missing pulses |
| Cage | needs **0.08 g**; 0.04 g found in 0 to 3 of 17 | its impacts are nine times rarer than the outer race impacts |
| Rolling element in a 120° load zone | needs **0.08 g**; 0.04 g found in 1 of 19 | one hit per spin |
| Shorter window, 5 s | races 20 of 20; rolling element at 0.02 g only 15 (steady) and 11 (ramp) of 20 | same seeds |
| Wrong part named | **0 of 1,064** held-out windows; 3 of 9,300 in the other tables | load zones, double hits, two faults, random slip. Not included: an outer race fault modulated by the shaft, which also raised the inner race in 9 of 144 windows with the first rules (0 of 144 with package R) |
| Two faults at once | both found in 19 of 19 | outer + inner, outer + rolling element, inner + rolling element at 0.02 and 0.04 g; a cage fault of 0.04 g beside a 0.02 g fault is missed (57 of 57 windows); at 0.08 g beside 0.04 g it is found |
| Alarm on a healthy machine | **0 of 464** windows; highest score 12.3 dB against 16 dB | bench noise only, no shaft content; windows not independent, so no rate can be given. Real healthy bearings raised false calls (section 3.4) |

Sources: [explainer, section 5](firmware/order-analysis-explained.md#5-how-good-it-is-now), [design note, section 3.3](firmware/order-analysis-design.md#33-load-zones-double-impacts-two-faults-and-random-slip).

### 3.3 Other bearing geometries in simulation (package R)

The rules were built on the default bearing. A second review on four other geometries found wrong parts and bearing suspects on healthy shafts ([explainer, section 7.1](firmware/order-analysis-explained.md#71-other-geometries)). Package R (merged into `main` on 2026-12-21) revised the rules and tested them on nine simulated geometries. Each geometry ran single faults (288 windows), shaft-modulated outer race faults (144), two faults (180) and healthy shafts with shaft impacts (90). The default bearing skipped the single faults, which section 3.2 covers, and the two "inner = outer" geometries have no two-fault cases:

![Bars per geometry: windows with a wrong component with the first rules and with the package R rules. Package R: default 0 of 414, 6205-like 2 of 702, 13 balls at 40° 1 of 702, 13 balls at 25° 1 of 702, inner = outer + 2 2 of 522, inner = outer + 1 11 of 522, 6203-like 29 of 702, 6309-like 49 of 702, 12 balls at 15° 71 of 702.](assets/bearing/geometries-wrong.svg)

*Figure 9. Simulation. Final package R run, seeds 5000 to 5019, slip drawn at random within ±2.5 %. Data from [geometries_confirm.csv](../tools/research/order_analysis/geometries_confirm.csv); the first-rule counts from the [design note, section 3.9](firmware/order-analysis-design.md#39-other-geometries-and-the-package-r-rules).*

| Support | Geometries | Wrong part, package R | What to expect |
| --- | --- | ---: | --- |
| **Few wrong parts, no `whole` warning** | default, 6205-like (9 balls, 0°), 13 balls at 40° (`races` warning) | 0 of 414, 2 of 702, 1 of 702 | Wrong parts are rare. The 6205-like errors are a rolling element fault in a 120° zone named as cage. Missed faults still occur: 43 windows each on 6205-like and 13 balls at 40°, mostly a weak fault beside a strong one |
| **`whole` warning, few errors in this run** | 13 balls at 25°, inner = outer + 2 | 1 of 702, 2 of 522 | Mostly clean, but they carry a `whole` warning |
| **Partly supported, `whole` warning** | inner = outer + 1 (11 of 522), 6203-like (29 of 702), 6309-like (49 of 702), 12 balls at 15° (71 of 702) | 11 to 71 per geometry | A rolling element suspect next to a race suspect means "check this race" |

- **Healthy shafts with looseness:** **0 of 810** windows with a suspect, against 396 with the first rules.
- **Missed faults** rose from 385 to 428 windows, all on geometries with an order or a race gap near a whole number. Most misses (321 of 428) are a weak fault next to a strong one.
- **Only the 6203-like bearing is fully independent evidence**, because all other geometries were seen while the rules were chosen or changed: 29 of 702 windows with a wrong part, 0 of 90 healthy windows with shaft impacts raised a suspect.

### 3.4 Real damaged bearings: four public data sets

**Public lab recordings, not field machines.** The package R chain, unchanged, on recordings of real bearings with known damage: seeded faults (CWRU, Ottawa), faults that developed in operation (UORED) and real pitting from life tests (Paderborn). Speed from the file, or on Ottawa from an encoder reduced to 1 pulse per revolution; 2–4 kHz band; 3.9 to 10 s per record. **Found** means the damaged part is among the suspects; a **false call** is any suspect on a healthy bearing. Method, per-record tables and caveats: [real-bearing test](research/real-bearing-data.md).

| Data set | Outer race | Inner race | Rolling element | Cage | Healthy: false calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| CWRU 6205, seeded, constant speed | 3 of 3 | 2 of 2 | 1 of 2 | — | 1 of 1 |
| Ottawa ER16K, seeded, varying speed, encoder | 0 of 12 | 12 of 12 | 0 of 12 | — | 1 of 12 |
| UORED (6203 assumed), developed in operation, **speed read from the signal** | 8 of 10 | **1 of 10** | 7 of 10 | 0 of 10 | 20 of 20 |
| UORED, speed from the file (half are wrong) | 7 of 10 | 10 of 10, not valid | 7 of 10 | 0 of 10 | 19 of 20 |
| Paderborn 6203, real pitting (**CC BY-NC**) | 79 of 80 | 74 of 80 | — | — | 40 of 80 |

The Ottawa combined fault was found in 12 of 12. On CWRU and UORED the damaged race was rarely the only suspect (CWRU never, UORED with the file speed: outer race 2 of 10, inner race never); on Paderborn it was alone in 79 (outer) and 61 (inner) of 80. **Paderborn is under a non-commercial licence (CC BY-NC 4.0)**: its numbers may inform research, not a product, until the licence is clarified with KAt (Paderborn University).

- **Inner and outer race work with a speed signal.** One pulse per revolution was enough under four varying speed profiles (Ottawa); 2 to 16 pulses changed nothing. The exception, the Ottawa outer race, is explained: its line lies at 3.33 to 3.45 orders, below the window around the kinematic 3.572, probably cage slip in a lightly loaded bearing ([improvements, section 2.6](research/bearing-detection-improvements.md#26-the-ottawa-outer-race-explained-try-on-machine-data)).
- **Rolling element and cage are weak.** Ball faults were found mostly beside another suspect or not at all, cage faults never. On two later sets with regular damage and right orders the hint works ([section 3.6](#36-factory-machines-and-more-bearing-types)).
- **The UORED inner race count is not evidence.** Half of the file speeds of this set are more than 3 % off. With the shaft speed read from the signal instead, the inner race is found in only **1 of 10** records and the outer race in 8 of 10; the healthy bearings are accused in 20 of 20. Most inner race hits were lines of the shaft ([speed findings, section 3](../tools/research/detection_improvements/results/speed_findings.md)).
- **Healthy false calls are the open problem.** Every data set raised suspects on healthy bearings, against 0 of 464 in the bench simulation. Causes: shaft and mains lines that land in a bearing window, and on UORED also a line near 3.09 orders that the healthy bearings already have. Repairing the wrong speeds of UORED does not remove them. A fixed 16 dB threshold is not enough on these rigs. The factory machines were quieter, and there a learned healthy reference brought no gain ([section 3.6](#36-factory-machines-and-more-bearing-types)).
- **The speed must be measured.** With the mean speed instead of the encoder pulses, Ottawa found nothing (0 of 48 faulty records). The tacholess estimate from the vibration signal was invalid in most real records and is no substitute for the speed input.

### 3.5 What the improvements change

A follow-up study tested fixes on **held-out** records (repeat measurements of the same bearings on Paderborn and Ottawa, other bearings on UORED, CWRU never tuned on), always against unchanged package R ([improvements report](research/bearing-detection-improvements.md)). **Adopted:** remove the shaft-locked part of the envelope (lines at whole shaft orders) before its spectrum, reject unusable cycles (clipping, dropout, a detached sensor, a single knock), and report rolling element and cage only at low confidence, never as an alarm on their own.

| Held-out records | Package R | With the adopted changes |
| --- | ---: | ---: |
| Paderborn (CC BY-NC) healthy: false calls | 18 of 40 | **0 of 40** |
| Paderborn (CC BY-NC) inner ring: named alone | 30 of 40 | **35 of 40** |
| Paderborn (CC BY-NC) outer ring: named alone | 39 of 40 | 39 of 40 |
| CWRU race faults: named alone | 0 of 5 | 3 of 5 |
| Ottawa inner race: named alone | 2 of 4 | 4 of 4 |
| Ottawa outer race: found | 0 of 4 | 0 of 4 |
| UORED races: named alone | 0 of 8 | 2 of 8 |
| Healthy false calls: UORED, CWRU | 8 of 8, 1 of 1 | 7 of 8, 1 of 1 |
| Clean records rejected as unusable | — | 0 of 172 |
| Simulation, 11,340 windows, shaft-locked part removed: windows with a wrong part, missed | 339, 871 | 75, 828 |

- **The Paderborn gain is one line:** 100 Hz, twice the 50 Hz mains, which sits on order 4.000 at 1500 rpm on one healthy bearing and was known before the split. The CWRU, Ottawa and UORED "alone" gains and the UORED healthy change follow from the low-confidence rule, not from a measured gain in detection.
- **Not solved:** the UORED and CWRU healthy false calls, ball and cage faults.
- **Try on machine data:** an alarm only on a rise over the learned healthy level of the same machine and speed band ([section 2.4](research/bearing-detection-improvements.md#24-two-step-verdict-rise-over-the-learned-healthy-level-and-the-pattern-try-on-machine-data)), not provable on the lab data, and a mask for mains harmonics. **Tried since on factory machines:** the learned level removed no false alarm and delayed one real alarm by 8 days, so it should not be a condition for the alarm ([section 3.6](#36-factory-machines-and-more-bearing-types)).
- **Speed requirement:** removing the shaft-locked part needs the speed to **±0.5 %** (mean, and under 0.5 % drift within the cycle), or pulses. This was tested with about 100 revolutions per window. The need grows with the number of revolutions, to about ±0.2 % at the 266 revolutions of 10.65 s at 1500 rpm (*computed*). For bearings with an order near a whole number even this is too loose: 0.2 % caused false alarms on a 6310 ([section 3.6](#36-factory-machines-and-more-bearing-types)). A pulse per turn meets the need by itself ([section 2.7](research/bearing-detection-improvements.md#27-speed-handling)).
- **Cost:** about 25 ms more per axis and cycle; about 0.4 % less battery life (373 instead of 374 days in the energy model: tuned firmware, LoRa, 10 min, 7 Ah).

### 3.6 Factory machines and more bearing types

Public recordings from a pulp mill (nine machines, ten bearing changes) and from two more test rigs, HUST and Madrid. The rules of section 3.5 were used unchanged, under a protocol written first. Details, intervals and limits: [factory test](research/factory-bearing-data.md).

| Question | Result |
| --- | --- |
| Healthy factory machines, 2 to 4 kHz, race alarms | **0 of 421** measurements, 3 machines, records of 1.3 to 2 s |
| The same in a lower band (exploratory), five machines | 9 of 1,736, none after a vote of 3 of 5 |
| Damaged race reported before the bearing change | 1 of 1 at 2 to 4 kHz (10 days before), 3 of 5 test machines in the lower band |
| Pump with a real ball fault | hint in 6 of 23 measurements, no lasting report |
| HUST, five ball bearing types | single race faults 10 of 10, single ball faults 3 of 4 as a hint, **healthy bearings with a false race alarm 3 of 5**, counted when at least 2 of 3 records agree. With at least one record 4 of 5; 10 of 15 records |
| Madrid, spherical roller bearing 22205 | races 6 of 6 with corrected orders, **0 of 6 with the orders of another maker** |

- **The input decides.** Use the maker's orders of the exact bearing and a measured speed.
- **Short records make the rules quieter.** The false alarm rate for 10.65 s on such machines is still unknown.
- **Ball faults are missed for three reasons:** the damage leaves no pattern (Ottawa), the orders are wrong (HUST 6206), or the record is too short to separate a ball line from a shaft line (pump). No better rule was found.

### 3.7 Limits of speed, input and setup

| Limit | Value |
| --- | --- |
| Speed range, 10.65 s window | **96 rpm** (17 revolutions per window) to **2000 rpm** with today's envelope module. 5682 rpm with a 2.5 kHz envelope; not tested above 3000 rpm |
| At 96 rpm | inner race in every valid window, outer race in part of them, rolling element rarely, cage never |
| Speed change within the window | up to a factor of 2.4 (tested up to 1.86) |
| Slip and geometry error | within ±2.5 % of the order. The same size from another maker can be 6 to 9 % off ([section 3.6](#36-factory-machines-and-more-bearing-types)) |
| Speed accuracy | ±2 % with package R: the line stays in its window, but the part is then often named beside another one; **±0.5 %** with the shaft-locked part removed at about 100 revolutions, about ±0.2 % at 266 (section 3.5); estimated ±0.1 % when a bearing order lies near a whole number (section 3.6) |
| Speed sensor | 1 pulse per revolution is enough, also on real data; edge jitter up to 1.5 % of the interval; at most 0.3 % missing pulses. No diagnosis without it (section 3.4) |
| Bandwidth | the diagnosis uses 2–4 kHz of a signal that ends at 4.5 kHz; the sensor itself reaches about 6 kHz. Early faults that ring at 10–30 kHz are out of reach |

Sources: [explainer, section 5.5](firmware/order-analysis-explained.md#55-speed-range-and-pulses-per-revolution), [design note, section 5](firmware/order-analysis-design.md#5-limits).

### 3.8 How sure can we be?

| Confidence | Statement | Why |
| --- | --- | --- |
| **High** | Speed changes do not blur the result as long as the speed pulse works | Line width 1.6 steps at every simulated ramp; this follows from the method. On real data the Ottawa inner race was found under four speed profiles with 1 pulse per revolution |
| **High** | Bad input is rejected, not misread | Windows with bad pulses are `invalid`; the result never mixes them in. The adopted unusable-cycle check rejected 0 of 172 clean held-out records |
| **High** (lab rigs) | A damaged inner or outer race is found when the speed is measured and the orders are right | Simulation: 0 wrong of 1,064 on the default bearing. Real: CWRU 5 of 5, Ottawa inner race 12 of 12, Paderborn (CC BY-NC) 153 of 160, HUST single faults 30 of 30, Madrid 6 of 6. Often beside another suspect. The Ottawa outer race was missed because its order was shifted, and UORED (17 of 20) does not count because of its wrong speeds (section 3.4) |
| **Medium** | A damaged race on a factory machine is reported before the bearing is changed | 7 of 9 damaged races, 4 to 116 days before; 6 of the 7 in a lower band, 3 of them on the machines used to choose that band. Fault labels come from envelope spectra, so only the time to the change counts |
| **Medium** | A fault of about 0.02 g is found on a real machine | Assumes a resonance in the 2–4 kHz band and a bench-like background; at low speed impacts are weaker. The lab rigs found their race faults in that band, at unknown impact sizes |
| **Medium** | Rule B ignores a knocking process but still reports a growing fault | Synthetic and one 4 min recording; single impacts must then be 5 to 20 times the learned ones |
| **Low to medium** | A healthy machine stays quiet | For: 0 of 421 race alarms on three factory machines, with short records. Against: false calls on nearly every lab set, CWRU 1 of 1, Ottawa 1 of 12, UORED 19 of 20, Paderborn (CC BY-NC) 40 of 80 with package R; HUST with the adopted rules 3 of 5 bearings in at least 2 of 3 records, 4 of 5 in at least one, 10 of 15 records. Not measured with 10.65 s records on a factory machine |
| **Low** | Rolling element and cage faults are found, or told apart | Real: ball 1 of 2, 0 of 12 and 7 of 10 (mostly beside another suspect), HUST 3 of 4 bearings, the pump 6 of 23 measurements; cage 0 of 10. Reported at low confidence only, never as an alarm on their own ([explainer, section 7.2](firmware/order-analysis-explained.md#72-cage-or-rolling-element)) |
| **Low** | Which part on a bearing with a `whole` warning | Up to 71 of 702 wrong in simulation; on the real 6203 (Paderborn) whole-order lines caused the false calls, which the adopted change removes. The setup must show the warning |
| **Not possible today** | Diagnosis without a speed signal | At varying speed with the mean speed instead of pulses: 0 of 48 faulty records found; the tacholess estimate was invalid in most real records |
| **Not possible** | Where on the race the spot is, which ball is damaged, how large the damage is | The method names a part. The inner race turns with the shaft; an outer race position is only known from a configured load zone. The score is a contrast, not a size |

**What would raise the confidence:** the public lab and factory recordings were the first real tests. The next is the about ten years of historical acceleration data from Herr Kabelitz, the **first test on target machines**: healthy score distributions, the false call rate of an alarm on a rise over the learned healthy level, and detection rates where damages or bearing changes are documented. The import is ready ([design note, section 9](firmware/order-analysis-design.md#9-historical-data)). After that, a test rig or prototype with seeded outer race, inner race and rolling element faults; the target is the right part in at least 90 % of valid cycles and never a wrong one ([test rig protocol](firmware/order-analysis-design.md#102-test-rig-with-a-shaft-and-bearings)).

## 4. Try it and read on

- **Page "Bearing" of the website:** a turning bearing with its impacts, and the orders of any geometry you enter, with a warning for risky ones.
- **[Diagnosis demo](diagnosis-demo.md):** open `tools/diagnosis-demo.html` ([file](../tools/diagnosis-demo.html)) in Chrome, Edge or Firefox, offline. It shows a cycle result on a 3D bearing model, tints the suspect part and draws the order spectrum. **Demo** plays a growing outer race defect. It displays results; it computes no diagnosis of its own, and its examples are synthetic.
- **[Order analysis explained](firmware/order-analysis-explained.md):** the full illustrated story with the source of every number.
- **[Shaker replay](diagnostics/shaker-replay.md):** simulated damage and public recordings played into our own sensor, with a drawing of the set-up. The [first series](diagnostics/shaker-results.md) kept the diagnosis of 34 of 36 recordings.
- **[Artificial damage in real recordings](diagnostics/artificial-damage.md):** how weak damage may be before it is missed, and why a physical bearing model was rejected.
- **[Real damaged bearings](research/real-bearing-data.md):** the test on CWRU, Ottawa, UORED and Paderborn (CC BY-NC) recordings. On the website every recording is a dot, and the limit can be moved.
- **[Factory machines](research/factory-bearing-data.md):** nine pulp mill machines and two more test rigs, false alarms, lead times and the reasons for missed ball faults.
- **[Detection improvements](research/bearing-detection-improvements.md):** fixes tested on held-out records, what was adopted, dropped and left for machine data.
- **[Design note](firmware/order-analysis-design.md):** method, limits, speed sensor requirements, ESP32-S3 cost (estimated 0.9 s and 0.6 MiB per axis and window, measured since: 0.44 s) and work packages.
- **[Prototype and result format](../tools/research/order_analysis/):** Python code, CSV results and the `bearing/1` [contract](../tools/research/order_analysis/contract.md).
- **[Impact threshold, explained](firmware/impact-threshold-explained.md):** event detection with recurring impacts and the options A to D.
- **[Interval mode](firmware/intervallbetrieb-und-betriebsarten.md#3-the-measurement-cycle):** where the diagnosis runs in the measurement cycle.
- **[What changed on 2026-12-18](research/2026-12-18-changes.md#10-how-good-is-fault-detection-now):** one table with all detection figures of that day.

Figures 1 to 3, 7 and 9 are drawn by [bearing_figures.py](../tools/research/order_analysis/bearing_figures.py) (`python bearing_figures.py`; Figure 3 needs NumPy and SciPy). The others are reused from the explainer and drawn by [figures.py](../tools/research/order_analysis/figures.py).
