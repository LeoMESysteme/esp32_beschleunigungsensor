# Bearing diagnosis on real damaged bearings

[Bearing diagnosis at a glance](../bearing-diagnosis.md) · [Order analysis, explained](../firmware/order-analysis-explained.md) · [Improvements](bearing-detection-improvements.md) · [Artificial damage](../diagnostics/artificial-damage.md) · [Shaker results](../diagnostics/shaker-results.md)

> **Status, 2026-12-22.** Study of 2026-12-21 with public recordings from four lab test rigs, evaluated on the PC. None was made with our sensor or on a target machine. Two questions it left open were answered later: the Ottawa outer race and the speeds of UORED ([section 9](#9-limits-and-open-points)).

Does the diagnosis find real damage, and does it leave healthy bearings alone? This page answers that with 368 recordings of bearings whose condition is known. The rules were set on simulated signals before and were not changed for this test.

| Data set | Outer race | Inner race | Ball | Cage | Healthy, accused | Trust in the result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| CWRU | 3 of 3 | 2 of 2 | 1 of 2 | – | 1 of 1 | good, but only 8 files with strong damage |
| Ottawa | 0 of 12 | 12 of 12 | 0 of 12 | – | 1 of 12 | good: the only set with real speed pulses |
| UORED | 7 of 10 | 10 of 10 | 7 of 10 | 0 of 10 | 19 of 20 | **low: many file speeds are wrong** |
| Paderborn (CC BY-NC) | 79 of 80 | 74 of 80 | – | – | 40 of 80 | good for repetition, but only one bearing per condition |

The 12 Ottawa records with all three faults together are found in 12 of 12.

![Every recording as a dot on a scale from 0 to 60 dB, in lanes by data set and damaged part, with the limit at 16 dB. Damaged races of CWRU, UORED and Paderborn and the Ottawa inner race lie right of the limit. Ottawa outer race and ball faults and the UORED cage faults lie left of it. Most healthy UORED bearings and half of the healthy Paderborn recordings lie right of the limit.](figures/real-bearings/scores-per-record.svg)

*Overview. Score of every recording; data in [explorer.csv](../../tools/research/order_analysis/real_data/explorer.csv). On the website you can move the limit, leave out the speed pulses, take the shaft lines out and read each recording.*

**What it shows:**

- **No limit separates healthy from damaged on all rigs.** At 20 dB all 80 healthy Paderborn recordings are quiet, but only 124 of 160 damaged ones are still named, and 15 of 20 healthy UORED bearings are still accused.
- **Without speed pulses nothing is found when the speed varies:** 0 of 48 on Ottawa.
- **The false calls of Paderborn have one cause,** a line at twice the mains frequency that falls into the window of the rolling element. Taking the shaft lines out of the envelope removes all 40.

> **In detail**
>
> - **Damaged races are found on real bearings when the speed is known.** CWRU 6205: the damaged part was among the suspects in 6 of 7 faulty files and the strongest suspect in 6 of 7, but never the only one. Ottawa (varying speed, encoder): inner race 12 of 12 and the combined fault 12 of 12. UORED (faults developed in operation): inner race 10 of 10, outer race 7 of 10, mostly next to other suspects. Paderborn (real pitting; CC BY-NC, non-commercial): outer ring 79 of 80, inner ring 74 of 80.
> - **The UORED inner race count does not hold.** With the shaft speed read from the signal instead of the file, 1 of 10 is left; the hits were shaft lines ([section 5](#5-results-uored-faults-developed-in-operation-constant-speed)).
> - **Healthy bearings are not quiet.** False calls: CWRU 1 of 1, Ottawa 1 of 12, UORED 19 of 20, Paderborn (CC BY-NC) 40 of 80. On the 6203 every Paderborn false call is a line at exactly 4.000 inside the window of twice the rolling element order (3.993). The 0 of 464 from bench noise does not carry over to machines.
> - **Whole shaft orders cause the trouble on the 6203.** Shaft harmonics at 2, 3, 4 and 5 lie inside the rolling element, outer race, twice-rolling-element and inner race windows. A prototype notch around whole orders for components with a `whole` warning removed all 40 Paderborn false calls and all 13 extra outer race suspects on the inner ring fault, and lost no real fault. It needs an exact speed: on UORED, where the file speed is off, it changed nothing.
> - **Not found:** Ottawa outer race (0 of 12), ball faults (CWRU 1 of 2 with another part, Ottawa 0 of 12, UORED 7 of 10 with others), cage faults (UORED 0 of 10).
> - **Band:** the fixed 2–4 kHz band is the best choice without labels. Picking the band per record by kurtosis made Paderborn (CC BY-NC) worse (60 of 80 false calls). A narrower 2.5–3.5 kHz band chosen on half of the Paderborn records cut false calls on the other half from 18 to 1 of 40, but lost inner ring detections; the notch did better without changing the band.
> - **Speed:** a 1 pulse per revolution encoder is enough at varying speed; 2 to 16 pulses changed nothing of note. The mean speed instead of the pulses found nothing (0 of 48). The tacholess estimate was invalid in most real records and is no substitute for the speed input.
> - **Consequences:** take shaft lines out of the spectrum, keep the fixed band, keep the speed input mandatory, and alarm on a rise over a learned healthy level instead of on any suspect over 16 dB. The [follow-up study](bearing-detection-improvements.md) tested these ideas.

The [order analysis](../firmware/order-analysis-design.md) names the damaged part of a rolling bearing from the envelope order spectrum. Its rules were built and tested on simulated impacts ([section 3.9](../firmware/order-analysis-design.md#39-other-geometries-and-the-package-r-rules)). This page runs the same chain, with the package R rules of commit `8bfdc70`, on public recordings of real bearings with known damage. Nothing was tuned on these records unless a table says so.

## 1. Data

| Data set | Bearing | Records used | Damage | Sampling | Speed | Licence |
| --- | --- | --- | --- | --- | --- | --- |
| **CWRU Bearing Data Center** [1] | SKF 6205-2RS JEM, drive end of a 2 hp motor | 8 files, one 10 s record each | seeded by electro-discharge machining: inner race 0.007 and 0.021 in (106, 210), outer race 0.007 and 0.021 in at 6 o'clock (131, 235), 0.007 in at 3 o'clock (145), ball 0.021 and 0.028 in (223, 3007); normal (98) | drive end accelerometer, 12 kHz (98: 48 kHz) | constant, 1750 to 1774 rpm, a value in the file (98 and 3007: from the CWRU index), no speed signal | none stated; accepted by the owner for internal use |
| **University of Ottawa, varying speed (v2)** [5] | ER16K | 60 records of 10 s: healthy, inner race, outer race, ball, and all three combined; each under 4 speed profiles × 3 trials | seeded faults, healthy bearing as reference | accelerometer, 200 kHz; **encoder with 1024 cycles per revolution** (raw pulse train) | varying: profile A rising, B falling, C rising then falling, D falling then rising, about 9 to 25 rev/s | CC BY 4.0 |
| **UORED-VAFCLS (v5)** [6] | deep groove ball bearing, assumed 6203 (see 2.2) | 60 records of 10 s: 20 bearings each recorded healthy (`_0`), with a developing fault (`_1`) and faulty (`_2`); 5 bearings each with an inner race, outer race, ball and cage fault | faults **developed in operation**, every faulty record has its own healthy record | accelerometer, 42 kHz | constant, a speed value per file (1700 to 2190 rpm; see section 5) | CC BY 4.0 |
| **Paderborn KAt data set** [2] | FAG 6203 | 3 bearings × 4 operating conditions × 20 records = 240 records of 4 s | **real damage from accelerated life tests**: KA04 outer ring pitting (2 × 3 mm, extent 1), KI18 inner ring pitting (2.5 mm long, full width, extent 2); K001 healthy (run-in) | piezo accelerometer (PCB 336C04) on the bearing housing, 64 kHz | constant 1500 rpm (N15) or 900 rpm (N09) from the condition name; a measured speed channel (torque shaft, 4 kHz) | **CC BY-NC 4.0, non-commercial** |

> **Paderborn results are under a non-commercial academic licence (CC BY-NC 4.0).** The Paderborn tables and figures are kept in their own section ([section 6](#6-paderborn-6203-real-damage-non-commercial-licence)); where the summary and sections 7 and 8 quote Paderborn numbers, they are marked CC BY-NC. Clarify with KAt (Paderborn University) before any product use. No raw data is in Git; all records stay in `docs/lokal/datasets/`.

**Operating conditions of the Paderborn records** (from the measuring logs): N15_M07_F10 (1500 rpm, 0.7 Nm load torque, 1000 N radial force), N09_M07_F10 (900 rpm), N15_M01_F10 (0.1 Nm), N15_M07_F04 (400 N). The measured speed varies by less than ±0.1 % within a record.

## 2. Method

### 2.1 The chain

Each record goes through `analysis.analyse()`, unchanged except for one new keyword that selects the envelope band (default 2–4 kHz, as before):

1. **Resample** to the node's 10 kHz with the same polyphase filter as [inputs.py](../../tools/research/order_analysis/inputs.py) (Kaiser window, β = 8), remove the mean and cut 50 ms at both ends against filter transients.
2. **Speed.** Only Ottawa has a pulse signal (its encoder). For the others, uniform pseudo pulses, one per revolution, stand in for it:
   - **nominal:** the speed of the file (CWRU, UORED) or of the condition name (Paderborn).
   - **encoder** (Ottawa only): every 1024th rising edge of the encoder is one pulse per revolution; every 512th, 256th, 128th and 64th give 2, 4, 8 and 16 pulses per revolution. The edges are interpolated between samples. This is the real speed path of the node.
   - **measured** (Paderborn only): pulses from the integrated speed channel.
   - **refined:** the nominal speed corrected from the strongest line within ±5 % of it (`tacholess.constant` with a narrow range), as a node with a configured nominal speed could do.
   - **tacholess:** `tacholess.tracked()` and `tacholess.constant()` estimate the speed from the shaft line in the signal, with a search range of 0.68 to 1.35 times the nominal speed, as in the study. For Ottawa the range is 0.95 times the lowest to 1.05 times the highest encoder speed of the record.
   - For Ottawa, **nominal** means a constant speed at the mean of the encoder speed: what a node without a speed signal would assume.
3. **Envelope** in the band, angle resampling at 128 points per revolution, envelope order spectrum, and the package R rules ([contract](../../tools/research/order_analysis/contract.md#scoring-rules)).
4. **Window.** The records are shorter than the 10.65 s cycle window, so the whole record is used, less 0.1 s: **10.0 s** for CWRU (about 290 revolutions; order resolution 0.0034), **9.9 s** for Ottawa (about 110 to 230 revolutions) and UORED (about 290), **3.9 s** for Paderborn (97 revolutions at 1500 rpm, 58 at 900 rpm; resolution 0.010 and 0.017).

### 2.2 Geometry and configuration check

| Bearing | Balls, ball and pitch diameter, angle | Source | Outer race, inner race, rolling element, cage order | `geometry_warnings()` |
| --- | --- | --- | --- | --- |
| CWRU 6205-2RS | 9, 7.94 mm (0.3126 in), 39.04 mm (1.537 in), 0° | CWRU bearing specification page [1] | 3.585, 5.415, 2.357, 0.398 (the CWRU fault frequency table lists 4.714 for twice the spin) | none |
| KAt 6203 (Paderborn) | 8, 6.75 mm, 28.55 mm, 0° | KAt bearing profiles `KA04.pdf`, `KI18.pdf` in the data set [2] | 3.054, 4.946, 1.997, 0.382 | `whole`: outer race near 3, inner race near 5, rolling element near 2, twice the rolling element near 4 |
| ER16K (Ottawa) | 9, 7.94 mm (5/16 in), 38.52 mm (1.516 in), 0° | ER16K catalogue dimensions; they reproduce the outer and inner race orders 3.57 and 5.43 that the data paper [5] gives. Not checked against the paper here (no local copy) | 3.572, 5.428, 2.323, 0.397 | none |
| 6203 assumed (UORED) | as KAt 6203 | the type is not in the files. The outer race fault of bearing 6 puts its line at 3.054, the 6203 outer race order, in both of its records. Check against the data paper [6] | 3.054, 4.946, 1.997, 0.382 | as KAt 6203 |

The study's "6203-like" geometry (8, 6.747 mm, 28.5 mm) is within 0.2 % of the KAt values. According to the CWRU description, the 0.028 in faults were seeded in NTN bearings of the same size; the 6205 geometry is kept for 3007, and its file names its channel `X050_DE_time` and has no speed value.

### 2.3 Envelope band

The chain assumes a resonance in 2–4 kHz. Three alternatives were run beside it:

- **Kurtosis band, per record and without labels:** of 21 bands of 1, 2 and 3 kHz width between 0.5 and 4.9 kHz, the one whose complex envelope has the highest kurtosis, as a reduced kurtogram [4]. A node could do this in its learning phase.
- **Band grid:** all 21 bands with nominal speed. Choosing the best band from these results is tuning; for Paderborn it was chosen on measurements 1 to 10 and is reported on measurements 11 to 20 only. For CWRU the grid is reported in-sample.
- **Original-rate kurtogram (information only):** the most impulsive band up to 0.45 times the original sample rate, to see whether the damage rings above what the node's sensor can measure (about 6 kHz). When that band lies above 4.9 kHz, it was shifted down in frequency (which keeps the envelope) and run through the unchanged chain.

### 2.4 Scoring a record

| Outcome | Meaning |
| --- | --- |
| right part only | the damaged part is the only suspect |
| right part and another | the damaged part and at least one other suspect |
| wrong part only | suspects, but not the damaged part |
| no suspect | nothing reported on a damaged bearing |
| false call | any suspect on a healthy bearing |
| invalid | the chain rejected the window (speed out of range, missing pulses) |

For the ball faults the rolling element (BSF) is the expected part, for the UORED cage faults the cage (FTF); a cage suspect on a ball fault is listed but not counted as right. For the combined Ottawa fault, outer race, inner race and rolling element all count as right. Scores are the `score_db` and `confidence` of `bearing/1`.

### 2.5 Whole-order notch (prototype, not in the contract)

On a geometry with a `whole` warning, a shaft harmonic can sit inside a bearing window. The prototype in `real_data.indicators_notched()` masks the spectrum within the rule window w = 2/rev around every whole order from 1 upwards, but only inside the windows of the components that `geometry_warnings()` flags (on the 6203: outer race, inner race, rolling element and its double). The contrast of those components is then computed on the masked spectrum; everything else, including the package R rules and the 16 dB threshold, is unchanged. It has no fitted parameter. It was written after the Paderborn false calls of section 6 had been seen, so its Paderborn numbers are not a blind test; the split into measurements 1–10 and 11–20 is given in section 6.2. It has no effect on CWRU and Ottawa, which have no `whole` warning.

## 3. Results: CWRU 6205 (seeded faults, constant speed)

![Stacked bars per data set and fault type for the openly licensed data: CWRU faulty files 6 right part and another, 1 wrong; CWRU normal file 1 false call. Ottawa with the encoder: inner race 7 right only and 5 with another part, outer race 10 wrong and 2 invalid, ball 3 wrong, 8 none, 1 invalid, combined 12 right only, healthy 1 false and 11 quiet. Ottawa with the mean speed: 48 of 48 faulty records without a suspect. UORED: inner race 10 right part and another, outer race 2 right only, 5 with another, 3 none, ball 2, 5, 2 wrong, 1 none, cage 4 wrong, 6 none, healthy 19 false of 20.](figures/real-bearings/open-data-outcomes.svg)

*Figure 1. Outcome per record on the three openly licensed data sets, 2–4 kHz band, package R rules. Generated by `real_data_report.py`.*

Speed from the file, 2–4 kHz band, package R rules, 10.0 s per file.

| File | Damage | rpm | Suspects | Score of the damaged part | Outcome |
| --- | --- | ---: | --- | ---: | --- |
| 98 | none (normal) | 1772 | inner race (20.3 dB, line at 5.401) | — | false call |
| 106 | inner race 0.007 in | 1772 | inner race, rolling element | 47.5 dB | right part and another |
| 210 | inner race 0.021 in | 1774 | inner race, rolling element, cage | 43.2 dB | right part and another |
| 131 | outer race 0.007 in, 6 o'clock | 1773 | outer race, inner race, cage | 57.0 dB | right part and another |
| 145 | outer race 0.007 in, 3 o'clock | 1774 | outer race, inner race, cage | 51.5 dB | right part and another |
| 235 | outer race 0.021 in, 6 o'clock | 1771 | outer race, cage | 39.6 dB | right part and another |
| 223 | ball 0.021 in | 1774 | inner race (23.6 dB) | 15.8 dB | wrong part only |
| 3007 | ball 0.028 in | 1750 | outer race, rolling element | 24.5 dB | right part and another |

- **The damaged race is found and is the strongest suspect** in all five race faults, with scores of 40 to 57 dB, far above the 16 dB threshold.
- **Extra suspects come from one line family.** Every CWRU file, the normal one included, has envelope lines at whole shaft orders ± 0.40 (0.401, 3.599, 4.599, 5.401), shaft harmonics with sidebands at the cage order (0.398). They fall into the outer race window (4 − 0.40 = 3.60 against 3.585), the inner race window (5 + 0.40 = 5.40 against 5.415) and the window of twice the rolling element (5 − 0.40 = 4.60 against 4.714). The package R sideband rule only links sidebands to a bearing head (outer race, inner race, rolling element), not to the shaft, so nothing owns them. This also gives the false call on the normal file. Smith and Randall describe the same background in the CWRU data [3].
- **106, rolling element:** its line at 4.801 is 2 × inner race − 6 shaft orders, a sideband outside the rule's ±4 range.
- **Ball faults:** 223 named the inner race, 3007 found the rolling element beside the outer race. Smith and Randall also found most CWRU ball faults hard to diagnose [3].
- **Speed:** refined speed matched the file speed within 0.2 % and gave the same outcomes. The tacholess constant estimate matched within 1 rpm except for 3007 (1400 instead of 1750 rpm, wrong part). The tracked estimate was invalid in most files ("Ambiguous pulse spacing").
- **Band:** the kurtosis band made 106 right only and turned 3007 into rolling element plus cage; the rest stayed the same. In the band grid (in-sample, 8 files) no band removes the extras on the outer race files; bands from about 2.9 kHz upwards remove the false call on the normal file. The most impulsive band at the original rate lies below 5 kHz in every file, so CWRU does not test the sensor bandwidth limit.

## 4. Results: Ottawa ER16K (seeded faults, varying speed)

**Speed profiles measured from the encoder** (0.25 s steps): A 12.6–28.5 rev/s (ratio within a record 1.65–2.13), B 10.3–29.6 (1.84–2.38), C 12.6–25.1 (1.47–1.71), D 14.0–25.8 (1.36–1.72). Over single pulse intervals the ratio of profile B reaches 2.4 to 2.55, beyond the chain's limit of 2.4; those records are `invalid`, as designed.

Speed from the encoder, 1 pulse per revolution, 2–4 kHz band, package R. Per profile 3 trials: right only / right part and another / wrong part only / no suspect, [strongest suspect right]; healthy: false calls.

| Fault | Profile A | Profile B | Profile C | Profile D |
| --- | ---: | ---: | ---: | ---: |
| healthy | 1 of 3 | 0 of 3 | 0 of 3 | 0 of 3 |
| inner race | 0 / 3 / 0 / 0 [3] | 2 / 1 / 0 / 0 [3] | 2 / 1 / 0 / 0 [3] | 3 / 0 / 0 / 0 [3] |
| outer race | 0 / 0 / 3 / 0 [0] | 0 / 0 / 1 / 0 [0], 2 invalid | 0 / 0 / 3 / 0 [0] | 0 / 0 / 3 / 0 [0] |
| ball | 0 / 0 / 1 / 2 [0] | 0 / 0 / 1 / 1 [0], 1 invalid | 0 / 0 / 0 / 3 [0] | 0 / 0 / 1 / 2 [0] |
| combined (any of the three counts) | 3 / 0 / 0 / 0 [3] | 3 / 0 / 0 / 0 [3] | 3 / 0 / 0 / 0 [3] | 3 / 0 / 0 / 0 [3] |

- **Inner race and the combined fault are found under every profile**, including the falling profile B and the falling-rising profile D. The combined fault is reported as outer race plus inner race in 10 of 12 records.
- **Outer race: wrong in every valid record.** The envelope order spectrum has its strongest family at 5.41 to 5.44, the inner race order, with lines two orders apart, and no line at the outer race order 3.57 (outer race scores 4 to 12 dB, inner race 16 to 21 dB). The original-rate kurtogram puts the most impulsive band at 2.5–4.5 kHz (kurtosis 26), so the impacts are inside the node's band; it is their repetition rate that does not match. Shifting the band to 2.5–4.5 kHz changes nothing. *Explained later:* the strongest line of these records lies at 3.33 to 3.45 orders, below the window, probably because of cage slip; the reported inner race line is that line plus two shaft orders ([improvements, section 2.6](bearing-detection-improvements.md#26-the-ottawa-outer-race-explained-try-on-machine-data)).
- **Ball faults are not found** (3 wrong, 8 without a suspect).
- **Pulses per revolution:** 2, 4, 8 and 16 pulses per revolution gave the same outcomes as 1, except: one more invalid outer race record (profile B, the speed ratio over shorter intervals is higher), one outer race record of profile C without a suspect instead of wrong, one invalid inner race record with 16 pulses, and one more false call on a healthy profile A record with 8 and 16. One pulse per revolution is enough.
- **Without the encoder nothing is found.** With a constant speed at the mean of the encoder speed, all 48 faulty records end without a suspect. The tacholess tracked estimate was invalid in 31 of 60 records (profile B always, it exceeds the method's factor of 2); where valid its median speed error was 0.11 % and it found the inner race in all 4 valid inner race records but the combined fault in only 1 of 4. The constant estimate cannot follow a varying speed (median error 13 %) and found nothing.
- **Band:** the kurtosis band gives the same picture (healthy 2 of 12 false). In the band grid (in-sample) no band finds the outer race, and the ball is found alone in at most 1 of 12.
- **Shaft comb:** owned no component in any Ottawa record.

## 5. Results: UORED (faults developed in operation, constant speed)

Speed from the file, 2–4 kHz band, package R. Per stage 5 bearings: right only / right part and another / wrong part only / no suspect, [strongest suspect right]; healthy: false calls of 20.

| Fault | Healthy (`_0`) | Developing (`_1`) | Faulty (`_2`) |
| --- | ---: | ---: | ---: |
| healthy | 19 of 20 | | |
| inner race | | 0 / 5 / 0 / 0 [0] | 0 / 5 / 0 / 0 [1] |
| outer race | | 1 / 3 / 0 / 1 [3] | 1 / 2 / 0 / 2 [3] |
| ball | | 1 / 3 / 1 / 0 [3] | 1 / 2 / 1 / 1 [2] |
| cage | | 0 / 0 / 3 / 2 [0] | 0 / 0 / 1 / 4 [0] |

- **19 of 20 healthy records raise a suspect**, with scores up to 36 dB (median 22 dB). With the notch: 19 of 20; with the refined speed: 20 of 20 (18 with the notch). The kurtosis band: 17 of 20.
- **Why:** the healthy records carry strong non-bearing lines. The file speeds spread from 1700 to 2190 rpm, but the three healthy records checked in Hz all have a line at 29.70 Hz (1782 rpm) whatever their file speed, a strong 120 Hz line (twice the 60 Hz mains) and a line near 91.8 Hz. The refined speed settles at 1783 to 1786 rpm in 32 of 60 records. At 29.7 Hz the 120 Hz line is order 4.04, inside the window of twice the rolling element (3.99), and 91.8 Hz is order 3.09, inside the outer race window (3.054 ± 0.076). With the file speed, 20 of the 41 healthy suspects lie 0.01 to 0.06 orders off a whole order, outside the notch. On the other hand, the outer race fault of bearing 6 has its line at 92.53 Hz, exactly 3.054 times its file speed of 30.30 Hz. The speed reference of UORED is therefore unclear.
- **With the speed read from the signal** (added after this study, [speed findings, section 3](../../tools/research/detection_improvements/results/speed_findings.md)): the inner race is found in 1 of 10, the outer race in 8 of 10, ball faults in 7 of 10, cage faults in 0 of 10, and 20 of 20 healthy bearings are accused. So the inner race hits below are an artefact of the wrong speed, while the false calls are not: their sources are lines tied to the mains and a line near 3.09 orders that the healthy recordings already contain.
- **Inner race: found in 10 of 10, never alone**, and the strongest suspect in only 1 of 10. **Outer race:** 7 of 10, strongest in 6. **Ball:** 7 of 10 (2 alone). **Cage:** never. Developing and faulty stages look alike.
- **Paired comparison (exploratory, not part of the rules, chosen after seeing the results):** subtracting each bearing's own healthy score from its faulty score, a rise of at least 6 dB on the right part alone or with others appears for the outer race in 7 of 10 records (largest rise on the outer race in 6 of 10), inner race 5 of 10, ball 2 of 10 and cage 3 of 10. This points towards alarming on a rise over a learned healthy level, but it is in-sample.
- **Tacholess:** the tracked estimate was invalid in 50 of 60 records. The constant estimate deviates from the file speed by a median of 3.3 %, which again reflects the unclear reference.
- **Shaft comb:** owned components only on one cage fault record (C_20), never the damaged part.

## 6. Paderborn 6203 (real damage, non-commercial licence)

> **Non-commercial academic licence (CC BY-NC 4.0); clarify with KAt before product use.** The numbers in this section come from the Paderborn KAt data set [2]. They may inform research, not a product, until the licence is clarified.

### 6.1 All 20 measurements per condition

Speed from the condition name, 2–4 kHz band. Per condition 20 measurements: right only / right part and another / wrong part only / no suspect; healthy: false calls.

| Condition | KA04 outer ring, package R | KI18 inner ring, package R | K001 healthy, package R | KI18 with notch | K001 with notch |
| --- | ---: | ---: | ---: | ---: | ---: |
| N15_M07_F10 | 20 / 0 / 0 / 0 | 12 / 8 / 0 / 0 | 12 of 20 | 20 / 0 / 0 / 0 | 0 of 20 |
| N09_M07_F10 | 19 / 0 / 0 / 1 | 15 / 0 / 0 / 5 | 0 of 20 | 15 / 0 / 0 / 5 | 0 of 20 |
| N15_M01_F10 | 20 / 0 / 0 / 0 | 14 / 5 / 1 / 0 | 14 of 20 | 19 / 0 / 1 / 0 | 0 of 20 |
| N15_M07_F04 | 20 / 0 / 0 / 0 | 20 / 0 / 0 / 0 | 14 of 20 | 20 / 0 / 0 / 0 | 0 of 20 |
| **all** | **79 / 0 / 0 / 1** | **61 / 13 / 1 / 5** | **40 of 80** | **74 / 0 / 1 / 5** | **0 of 80** |

KA04 is the same with the notch (79 / 0 / 0 / 1).

![Stacked bars for the Paderborn bearings and four set-ups: package R and notch with the 2–4 kHz band, package R and notch with the kurtosis band. KA04 79 right only in both 2–4 kHz set-ups; KI18 61 right only and 13 with another part with package R, 74 right only with the notch; K001 40 false calls with package R, 0 with the notch, 60 with the kurtosis band.](figures/real-bearings/paderborn-outcomes.svg)

*Figure 2. Paderborn outcomes, 80 records per bearing. Non-commercial data (CC BY-NC 4.0).*

![Three envelope order spectra with the score windows. Healthy K001, measurement 12: a lone line at exactly 4.000 inside the window of twice the rolling element order. Outer ring KA04, measurement 11: line at 3.052 with harmonics. Inner ring KI18, measurement 16: 4.93 with shaft sidebands and lines at orders 1, 2 and 3.](figures/real-bearings/paderborn-spectra.svg)

*Figure 3. Envelope order spectra of three held-out Paderborn records. Non-commercial data (CC BY-NC 4.0).*

- **Outer ring pitting:** 79 of 80 right only, median score 25.7 dB (lowest 8.3 dB, the one miss at 900 rpm), confidence 0.98.
- **Inner ring pitting:** found in 74 of 80, median 27.4 dB. All 5 misses are at 900 rpm with 58 revolutions in the window, scores 14.7 to 18.6 dB just around the threshold (the inner race needs 16 dB plus sideband support). The one wrong record (N15_M01_F10, measurement 19) has its inner race line owned by the rolling element through the sideband rule.
- **Healthy bearing: 40 of 80 false calls**, all on the rolling element, all from the line at exactly 4.000 inside the window of twice the rolling element order (3.993). At 900 rpm none of the 20 records has it. K001 also has a non-synchronous line near 52.5 Hz, which raised no suspect.
- **Measured speed** (from the speed channel) gives nearly the same results: 3 records invalid for pulse coverage; with the notch K001 0 of 80 and KI18 75 of 80 right only.
- **Refined speed** is worse: at 900 rpm it locked onto a wrong line in several records (error up to 5 %), so KA04 had 7 misses instead of 1 and the notch left 12 of 80 false calls on K001 (median speed error 1.6 %).
- **Tacholess:** the tracked estimate was invalid in all records. The constant estimate was within 0.1 % at 1500 rpm on the damaged bearings but often wrong at 900 rpm and on the healthy bearing (10 to 20 % off): KA04 68 of 80, K001 26 false.
- **Shaft comb:** owned the rolling element on KA04 6 times and the outer race on KI18 5 times, never the damaged part. It did not catch the lines at 3.000 and 4.000, because a lone harmonic is not a comb.

### 6.2 The modulation lines at orders 1 to 3 on the 6203

| Bearing | Median contrast at orders 1 / 2 / 3 | Suspects, package R | Suspects, with notch |
| --- | ---: | --- | --- |
| K001 healthy | 11 / 6 / 7 dB | rolling element on the whole order 4 in 40 | none |
| KA04 outer ring | 14 / 8 / 26 dB | outer race 79 | outer race 79 |
| KI18 inner ring | 28 / 22 / 24 dB | inner race 74, outer race on the whole order 3 in 13, rolling element 1 | inner race 74, rolling element 1 |

- Shaft lines at orders 1 to 3 are present even on the healthy bearing and grow with damage, strongest with the inner ring fault (the inner race turns with the shaft and modulates the impacts).
- On the 6203 they do harm only where a window covers a whole order: 2 (rolling element 1.997), 3 (outer race 3.054), 4 (twice the rolling element 3.993) and 5 (inner race 4.946). The lines at 1 to 3 never took over a real fault: the outer race line at 3.052 is 5 spectrum steps from 3.000 at 97 revolutions, and the notch kept it in 79 of 80.
- **Selection and held-out halves:** with package R, K001 had 22 false calls in measurements 1–10 and 18 in 11–20; with the notch 0 and 0. KI18 right only: 31 and 30 with package R, 40 and 34 with the notch. KA04: 40 and 39 in both.

### 6.3 Band

| Band | Chosen on | KA04, held-out 11–20 | KI18 right only (right at all), held-out | K001 false calls, held-out |
| --- | --- | ---: | ---: | ---: |
| 2–4 kHz (fixed) | — | 39 of 40 | 30 (34) of 40 | 18 of 40 |
| 2.5–3.5 kHz | best on measurements 1–10 | 39 of 40 | 20 (32) of 40 | 1 of 40 |
| 3–4 kHz | (second best on 1–10) | 36 of 40 | 16 (29) of 40 | 0 of 40 |
| 2–4 kHz with notch | — | 39 of 40 | 34 (34) of 40 | 0 of 40 |
| kurtosis band per record, package R | no labels | 75 (79) of 80, all records | 60 (80) of 80, all records | 60 of 80, all records |
| kurtosis band per record, notch | no labels | 75 (79) of 80, all records | 39 (80) of 80, all records | 0 of 80, all records |

- A narrower band cuts the false calls but loses inner ring detections; the notch removes the false calls without that cost.
- In the low bands that the kurtosis choice often picks (0.5–1.5 kHz), the notch adds extra suspects on KI18 (41 instead of 20 records with another part). In these bands the shaft lines are wider than the notch, so their skirts still score (rolling element 28 dB at 2.0), while the masked outer race line at 3.0 no longer supports the shaft comb, which then stops owning the rolling element. A product notch should let the shaft comb see the unmasked spectrum and size the mask from the measured line width.
- The most impulsive band at the original rate is 14.5–18.5 kHz in most records (kurtosis 7 to 15 against 0.25 to 2.9 in 2–4 kHz), beyond the node's sensor. Shifted down into the chain (only bands up to 2 kHz wide were run), it gave K001 8 false of 15, KA04 2 misses of 2 and KI18 25 right of 35. The node finds these faults in 2–4 kHz anyway, through the weaker part of the impacts.

## 7. Fixed band against the band scan

| Data set | Fixed 2–4 kHz | Kurtosis band per record | Band grid |
| --- | --- | --- | --- |
| CWRU | race faults found, 1 false call | 106 right only, 3007 changes part; otherwise the same | in-sample: no band removes the outer race extras; bands above 2.9 kHz remove the false call |
| Ottawa | inner race and combined found | same findings, 2 false calls instead of 1 | in-sample: no band finds the outer race or the ball |
| UORED | 19 false of 20 | 17 false of 20; ball 5 of 10 instead of 7 (faulty stage better, developing worse) | in-sample: 15 to 19 false of 20 in every band |
| Paderborn (CC BY-NC) | see 6.1 | worse: 60 of 80 false calls | held-out: 2.5–3.5 kHz trades false calls for inner ring misses (6.3) |

The scan picked low bands (0.5–2.5 kHz) where the healthy machine content is impulsive too. A per-record kurtosis choice is not a safe default. If the band is to change, it should be a setting chosen from a learning recording of the installed machine, not a global change.

## 8. What matched, what did not, and what it means for the rules

| Expectation from the simulation | Real data | Verdict |
| --- | --- | --- |
| Races found from about 0.02 g with a 2–4 kHz resonance | Races found on CWRU, Ottawa inner race, UORED, Paderborn (CC BY-NC) | matched, with extras |
| Wrong part rare on geometries without `whole` warning | CWRU: no wrong race, but extra suspects in every faulty file; Ottawa outer race wrong in all records | partly |
| `whole` geometries are weak (6203-like 29 of 702 wrong) | Paderborn (CC BY-NC): whole-order lines give 40 false calls and 13 extras; the faults themselves are found | matched, and the cause is now known |
| Healthy machine quiet (0 of 464 bench windows) | CWRU 1 of 1, Ottawa 1 of 12, UORED 19 of 20, Paderborn (CC BY-NC) 40 of 80 false | **not matched** |
| Speed changes do not blur the result | Ottawa: inner race found under all four profiles with the encoder; nothing without it | matched |
| 1 pulse per revolution is enough | Ottawa: 2 to 16 pulses change nothing | matched |
| Rolling element and cage are weak | ball 1 of 2 (CWRU), 0 of 12 (Ottawa), 7 of 10 with others (UORED); cage 0 of 10 | matched |
| Shaft comb only owns shaft content | never owned a damaged part in 368 records | matched |

**Proposed rule changes**, in order of evidence:

1. **Whole-order notch** for components with a `whole` warning (section 2.5). Paderborn (CC BY-NC): false calls 40 → 0 and extras 13 → 0 with no fault lost, the same on both halves. Condition: the speed must be exact to within the rule window; with a wrong speed (UORED; Paderborn refined speed at 900 rpm) it does not help. Cost: a real fault line within w of a whole order cannot be scored. On the 6203 the race lines are 0.054 orders from 3 and 5, which needs at least about 40 revolutions per window; the rolling element lines (1.997 and 3.993) are 0.003 and 0.007 from 2 and 4, so the notch practically switches off the rolling element on this bearing, a fault that none of the Paderborn records has. Re-run the simulated geometry set (6203-like, 6309-like, 12 balls at 15°) with it before adopting.
2. **Alarm on a rise over a learned healthy level, not on any suspect above 16 dB.** The absolute threshold failed on every real healthy bearing set. The UORED pairs suggest a rise of about 6 dB works for the outer race; this is in-sample and must be tested on held-out machines or the historical data.
3. **Shaft-plus-cage family:** lines at k ± the cage order next to shaft harmonics (CWRU) should be owned by the shaft, like the comb, when they appear at several k. Evidence: 8 CWRU files only, in-sample.
4. **Sideband range:** the ±4 shaft-order limit misses 2 × inner race − 6 (CWRU 106). Low priority.
5. **Keep the fixed 2–4 kHz band** as the default; do not select the band by kurtosis per record. Offer the band as a per-installation setting chosen from a learning recording.
6. **Keep the speed input mandatory** for diagnosis. The tacholess estimates were invalid in most real records and, where valid at constant speed, often off by more than the order tolerance.
7. **Report rolling element and cage at low confidence** (no alarm on them alone).

## 9. Limits and open points

- **Ottawa outer race:** the line lies 3.4 to 6.7 % below the computed order, probably because of cage slip ([improvements, section 2.6](bearing-detection-improvements.md#26-the-ottawa-outer-race-explained-try-on-machine-data)). Another bearing size cannot be excluded without the data paper [5].
- **ER16K geometry** is from catalogue dimensions that reproduce the paper's orders; it was not checked against the paper itself.
- **UORED bearing type** is assumed to be a 6203 (supported only by the outer race line of bearing 6), and half of its file speeds are more than 3 % off (section 5). Check both against the data paper [6].
- **Record length:** Paderborn records give 3.9 s (58 to 97 revolutions), not the node's 10.65 s.
- **Sample rate:** all records were resampled to 10 kHz; the IIS3DWB's own response above 6 kHz is not modelled.
- **No real record of the target machine.** All four sets are test rigs. The historical data from Herr Kabelitz remains the test on the target machines.
- The notch and the paired comparison were written after seeing the results; only the band grid on Paderborn has a held-out test.

## 10. Reproduce

The records stay local under `docs/lokal/datasets/` (not in Git). The scripts are in [tools/research/order_analysis](../../tools/research/order_analysis/); the derived per-record CSV files are in [real_data](../../tools/research/order_analysis/real_data/).

```powershell
$py = ".venv\Scripts\python.exe"
cd tools\research\order_analysis
& $py -I real_data.py --cwru <cwru folder> --paderborn <paderborn\extracted> --ottawa <ottawa-v2> --uored <uored-v5>
& $py -I real_data_report.py --paderborn <paderborn\extracted>   # tables to stdout, figures to docs/research/figures/real-bearings
& $py -m unittest test_real_data                                # REAL_BEARING_DATA=<datasets folder> adds two checks on real files
& $py -I real_data_scores.py <docs\lokal\datasets>               # explorer.csv of the overview, 1 to 2 minutes; compares its verdicts with both studies
& $py score_figures.py                                          # overview figure and the data of its interactive version
```

A full run takes several hours on one core; `--bearings`, `--condition` and `--merge` split it into parallel parts. The loaders check the MAT header and refuse anything but MAT v5.

## References

1. Case Western Reserve University Bearing Data Center, seeded fault test data. https://engineering.case.edu/bearingdatacenter
2. C. Lessmeier, J. K. Kimotho, D. Zimmer, W. Sextro: *Condition Monitoring of Bearing Damage in Electromechanical Drive Systems by Using Motor Current Signals of Electric Motors: A Benchmark Data Set for Data-Driven Classification.* European Conference of the PHM Society (PHME), 2016. Data: KAt-DataCenter, Chair of Design and Drive Technology, Paderborn University, http://mb.uni-paderborn.de/kat/datacenter. Licence CC BY-NC 4.0.
3. W. A. Smith, R. B. Randall: *Rolling element bearing diagnostics using the Case Western Reserve University data: A benchmark study.* Mechanical Systems and Signal Processing 64–65 (2015) 100–131.
4. J. Antoni: *Fast computation of the kurtogram for the detection of transient faults.* Mechanical Systems and Signal Processing 21 (2007) 108–124.
5. H. Huang, N. Baddour: *Bearing vibration data collected under time-varying rotational speed conditions.* Data in Brief 21 (2018) 1745–1749, doi:10.1016/j.dib.2018.11.019. Data: Mendeley Data, doi:10.17632/v43hmbwxpm.2 (version 2). Licence CC BY 4.0.
6. S. Sehri, P. Dumond: *University of Ottawa constant load and speed rolling-element bearing vibration and acoustic fault signature datasets (UORED-VAFCLS).* Data in Brief (2023), PMC10331275. Data: Mendeley Data, doi:10.17632/y2px5tg92h.5 (version 5). Licence CC BY 4.0.
