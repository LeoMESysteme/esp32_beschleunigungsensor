# Making the bearing diagnosis more accurate: what the public data can prove

[Bearing diagnosis at a glance](../bearing-diagnosis.md) · [First test on real damaged bearings](real-bearing-data.md) · [Order analysis design](../firmware/order-analysis-design.md) · [Contract](../../tools/research/order_analysis/contract.md) · [Interval energy budget](../firmware/interval-energy-budget.md)

> **Status, 2026-12-22.** Study of 2026-12-21 on public recordings from lab test rigs and on simulations, evaluated on the PC. None of the changes is in the firmware on `main`. The branch `feature/bearing-core` has two of them in C++: shaft lines removed and unusable measurements rejected. Reporting ball and cage only as hints is still to do there.

The first test on real bearings accused many healthy ones and missed most ball and cage faults. This page tests the proposed fixes and says which to adopt, which to try on a machine and which to drop.

| Decision | Proposals |
| --- | --- |
| **Adopt** | take the shaft lines out of the envelope; reject unusable measurements; report ball and cage only as hints; require an exact speed |
| **Try on machine data** | alarm on a rise over the learned healthy level; mains mask; corrected outer race order; speed from the vibration signal; 5 s window; wheel flat and trend |
| **Drop** | sidebands of shaft ± cage, wider sidebands, cepstrum, band per record, harmonic sums, band up to 6 kHz, averaging two cycles, comparing with other bearings |

> **In detail**
>
> - **One change is worth adopting for accuracy now: remove the shaft-locked part of the envelope before its spectrum** (`analyse(..., whole_orders="remove")`). It takes lines at whole shaft orders (shaft harmonics, and a mains harmonic that happens to sit on one) out of the bearing windows. In simulation, over 11,340 windows on nine bearing types, windows with a wrong part fall from 339 to 75 and missed faults from 871 to 828. On held-out real records it removes the Paderborn false calls (18 of 40 → 0 of 40, CC BY-NC) and the extra outer race suspect on the inner ring fault (alone 30 → 35 of 40) and loses nothing. It costs under 1 ms per cycle.
> - **The real-data gain is narrower than it looks.** All 18 Paderborn false calls are one line, at 100 Hz (twice the mains), on one healthy bearing. It sits at order 4.000 only because 1500 rpm is mains-synchronous. Every fix that removes whole-order lines removes it. Its "held-out" result was also already published before this study fixed its split. The independent real-data evidence is one bearing (KI18) where an extra suspect at order 3.000 disappears.
> - **Healthy false calls elsewhere are not solved.** UORED (7 of 8 false on held-out bearings) and the CWRU normal file keep their false calls. On UORED they stay with the speed read from the signal too (8 of 8): the sources are lines tied to the mains and a line near 3.09 orders. The wrong file speeds of that set affect its inner race result instead ([section 2.7](#27-speed-handling)).
> - **The two-step verdict "rise over the learned healthy level, and the pattern names the part" is the right design, but the public data cannot prove it.** It cut Paderborn false calls to 0 too (the same line), and silenced all four Ottawa outer race alarms. The UORED and CWRU numbers compare pieces of one 10 s record with each other and carry no evidence. **Try on machine data.**
> - **Adopt two safety rules that do not change accuracy on clean data:** reject unusable cycles (clipping, dropout, a detached sensor, a single knock; 0 of 172 clean held-out records rejected, about 22 ms per cycle), and report rolling element and cage only at low confidence, never as an alarm on their own (ball found 3 of 10, cage 0 of 4 on held-out records, against 27 healthy false calls of 53).
> - **Explained:** the Ottawa outer race fault lies at 3.33 to 3.45 orders, below the window around the kinematic 3.572, which is why it was never found. **Dropped:** shaft ± cage family rule, wider sideband range, cepstrum whitening, per-record band choice, harmonic sums, a faster chain with bands up to 6 kHz, two-cycle averaging, a population reference.
> - **Everything else needs machine data:** the healthy reference and its threshold, a mains mask, the wheel flat detector, trend amplitudes, a sensorless speed fallback, a 5 s window.

The [first real-data test](real-bearing-data.md) showed that the package R rules find damaged races when the speed is known, but call healthy bearings faulty in every data set and miss most ball and cage faults. This page tests the proposed fixes and other ideas against **held-out records**, always next to the unchanged package R baseline, and reports what each costs on the node.

## 1. How the proposals were tested

### 1.1 Data and the held-out split

The four public data sets of the [first test](real-bearing-data.md#1-data), all 368 records, resampled to the node's 10 kHz chain with the same speed paths. The split was fixed and committed before any variant was scored (commit `a25b8c0`, [common.py](../../tools/research/detection_improvements/common.py)):

| Data set | Tuning (choices made here) | Scoring (held out) | What is really held out |
| --- | --- | --- | --- |
| Paderborn (CC BY-NC) | measurements 1–10 | measurements 11–20 | repeat measurements of the **same three bearings** |
| Ottawa | trials 1 and 2 | trial 3 | repeat runs of the **same bearing** per fault type |
| UORED | 12 bearings | 8 bearings (4, 5, 9, 10, 14, 15, 19, 20) with their healthy records | **whole bearings** |
| CWRU | none | all 8 files | a data set never tuned on |

> **Paderborn results are under a non-commercial academic licence (CC BY-NC 4.0); clarify with KAt before product use.** They are marked "CC BY-NC" wherever they appear.

Anything with a fitted parameter was also scored leave-one-data-set-out (tuned on three, scored on the fourth).

### 1.2 Outcomes

Per record: **found** (the damaged part is a suspect; **alone** when it is the only one), **wrong part**, **missed** (no suspect), **false call** (any suspect on a healthy bearing), **invalid**. Intervals are 95 % Wilson intervals. With 4 Ottawa and 1 CWRU healthy held-out records, most per-data-set differences are within noise, and the text says so.

### 1.3 Simulated regression set

Every rule change was also re-scored on the package R geometry runs: nine bearing types with single faults, faults modulated at the shaft order, two faults at once, and healthy shafts with looseness. Two seed sets of 5,670 windows each: `confirm` (the final package R run) and `fresh` (new for this study). Re-scoring the cached spectra with package R reproduces `geometries_confirm.csv` exactly ([sim_cache.py](../../tools/research/detection_improvements/sim_cache.py)).

### 1.4 Independent review

A separate reviewer re-ran the key numbers from the cache (all matched) and checked for leakage and coincidences ([review](../../tools/research/detection_improvements/results/review_findings.md)). Its main points are built into the verdicts below. The most important: the ideas came from the [first test](real-bearing-data.md), which had scored all records, so **the split holds out parameter values, not the designs**. About 80 variants were read on one held-out part; apart from the Paderborn 100 Hz line, no difference survives a correction for that many comparisons.

### 1.5 Baseline on the held-out part

Package R, 2–4 kHz band, main speed path:

| Data set | Healthy: false calls | Outer race | Inner race | Rolling element | Cage | Combined |
| --- | --- | --- | --- | --- | --- | --- |
| CWRU | 1 of 1 | 3 of 3 found (0 alone) | 2 of 2 (0 alone) | 1 of 2 (1 wrong) | — | — |
| Ottawa | 0 of 4 | 0 of 4 (4 wrong) | 4 of 4 (2 alone) | 0 of 4 (2 wrong, 2 missed) | — | 4 of 4 |
| UORED | 8 of 8 | 4 of 4 (0 alone) | 4 of 4 (0 alone) | 2 of 4 | 0 of 4 | — |
| Paderborn (CC BY-NC) | 18 of 40 | 39 of 40 | 34 of 40 (30 alone, 1 wrong, 5 missed) | — | — | — |

## 2. Results per proposal

| # | Proposal | Held-out evidence against package R | Simulation | Node cost per axis and cycle | Recommendation |
| ---: | --- | --- | --- | --- | --- |
| 1 | Shaft-locked envelope removed | Paderborn (CC BY-NC) false 18 → 0 of 40, inner alone 30 → 35 of 40; others unchanged | wrong 339 → 75, missed 871 → 828 | < 1 ms, no memory | **adopt** |
| 2 | Unusable-cycle rejection | clean records rejected 0 of 172; corrupted cycles 90–100 % rejected | 0 of 200 rejected | ≈ 22 ms, < 1 KiB | **adopt** |
| 3 | Rolling element and cage at low confidence | healthy false calls from these parts removed; 3 found ball faults become "noted" | ball and cage become "noted" | none | **adopt** as reporting policy (product decision) |
| 4 | Two-step verdict: rise over learned healthy level and pattern | Paderborn (CC BY-NC) false 18 → 0 of 40 (same line as 1); Ottawa outer race alarms 4 → 0 of 4 | no change | 40 bytes per speed band, < 1 ms | **try on machine data** |
| 5 | Mains harmonic mask (configured mains) | Paderborn (CC BY-NC) false 18 → 0 of 40 (same line); UORED 8 → 7 of 8 (noise) | worst case missed +88 and +78 | < 0.1 ms | **option, try on machine data** |
| 6 | Outer race order tolerance (Ottawa) | with the order at 3.40: outer race 0 → 4 of 4 (same bearing as tuning) | not run | none | **try on machine data** |
| 7 | Speed: accuracy requirement, ratio limit, comb check, tracker | see section 2.7 | — | 0 to 150 ms | adopt the requirement and the limit; **try** the tracker |
| 8 | Window length 5 s | races 21 of 21 at 5 s and at full length | weak outer race 8 of 9 → 0 of 10 at 5 s | −0.53 s | **keep 10.65 s**; try 5 s on machine data |
| 9 | Wheel flat, trend, unbalance indicators | no labelled data; see section 2.9 | wheel flat found from 0.02 g | 1 to 5 ms | **try on machine data** |
| — | Spectrum notch, shaft ± cage family, sideband ±6, cepstrum whitening, raw synchronous average, band per record, harmonic sums, 2–6 kHz chain, two-cycle averaging, three axes, population reference | none or worse | — | — | **drop** (section 2.10) |

### 2.1 Shaft-locked envelope removed (adopt)

**Idea.** After the envelope is resampled to shaft angle, it covers a whole number of revolutions. Its average revolution holds everything that repeats exactly once per revolution: shaft harmonics, looseness, and any line at a whole order. Subtracting it before the FFT removes the spectrum bins at every whole order and their window leakage, and leaves lines more than one spectrum step away untouched. A bearing line is not locked to the shaft (its order is not a whole number), so it stays. Package R needed a `whole` warning and the shaft comb rule for these lines; this removes them at the source.

![Stacked bars per data set and fault type on the held-out records, package R against the shaft-locked envelope removed. Paderborn healthy: 18 false calls of 40 with package R, none with the change. Paderborn inner ring: 30 right part only and 4 with another part, then 35 right part only. All other rows are unchanged, including UORED healthy 8 of 8 false and the Ottawa outer race 4 of 4 wrong part.](figures/detection-improvements/heldout-outcomes.svg)

*Figure 1. Held-out records, whole records, package R against `whole_orders="remove"`. Generated by [report_figures.py](../../tools/research/detection_improvements/report_figures.py).*

**Evidence on held-out records.**

| Data set | Package R | Shaft-locked envelope removed | Paired |
| --- | --- | --- | --- |
| Paderborn (CC BY-NC) healthy | 18 of 40 false (31–60 %) | **0 of 40** (0–9 %) | 18 better |
| Paderborn (CC BY-NC) inner ring | 34 found, 30 alone | 35 found, **35 alone** | 5 better |
| Paderborn (CC BY-NC) outer ring | 39 of 40 alone | 39 of 40 alone | — |
| CWRU, Ottawa | — | every record unchanged | — |
| UORED | healthy 8 of 8 false | 8 of 8 false; one cage record wrong instead of missed | — |

- **What the Paderborn numbers are.** All 18 false calls are the line at 100 Hz, twice the 50 Hz mains, on the healthy bearing K001. At 1500 rpm it is exactly order 4.000, inside the window of twice the rolling element order (3.993). At 900 rpm it is order 6.67 and harms nothing (figure 3). The healthy bearing's score sits around the threshold (median 16.6 dB). So this result is one line on one bearing. It was known from the [first test](real-bearing-data.md#62-the-modulation-lines-at-orders-1-to-3-on-the-6203) before the split, so it is a replication, not a blind test.
- **Independent of that line:** on the inner ring fault KI18 an extra outer race suspect on the shaft line at order 3.000 disappears (4 held-out records, 13 with the tuning part). One bearing.
- **Measured speed:** with the Paderborn speed channel instead of the condition speed the result is the same (false 21 → 0 of 40).
- **UORED does not change**, because its file speeds are off and its lines are not on whole orders of the file speed.

**Simulation.** All nine geometries, both seed sets ([whole_order_sim.csv](../../tools/research/detection_improvements/results/whole_order_sim.csv)):

![Grouped bars per bearing geometry, confirm and fresh seed sets added, for package R, the spectrum notch and the shaft-locked envelope removed. Windows with a wrong part fall most on the geometries with a whole-order warning: 12 balls at 15 degrees from 146 to 5, 6309-like from 91 to 13, 6203-like from 71 to 10. 13 balls at 25 degrees rises from 1 to 14. Missed faults fall slightly overall.](figures/detection-improvements/simulated-wrong-missed.svg)

*Figure 2. Simulated regression set, 11,340 windows per variant.*

| Variant | Windows with a wrong part | Windows with a missed fault | Healthy windows with a suspect |
| --- | ---: | ---: | ---: |
| package R | 339 | 871 | 0 of 1,620 |
| spectrum notch (rules option) | 89 | 905 | 0 |
| **shaft-locked envelope removed** | **75** | **828** | 0 |
| both | 75 | 828 | 0 |

- The gain is in the cases built for it: outer race faults modulated at the shaft order (wrong 117 → 6) and the geometries with a `whole` warning (12 balls at 15°, 6309-like, 6203-like).
- **Regression:** on "13 balls at 25°" a ball fault gains a race suspect in one window per case (1 → 7 and 0 → 7 of 702), and the two-fault cases go from 9 to 18 wrong windows over both sets. Gross: 21 new wrong and 26 new missed windows of 11,340. The cause, probably the shaft comb losing its lines, is not verified.
- **Limits.** It needs the exact speed: a line 0.5 spectrum steps off a whole order keeps most of its height. A fault line within about one spectrum step of a whole order is lost: ±0.004 orders at 266 revolutions, ±0.017 at the 58 revolutions of a 3.9 s window at 900 rpm. On the 6203 that switches off the rolling element in short windows (1.997 and 3.993 lie 0.003 and 0.007 from 2 and 4). The simulated set has no healthy false call to remove, so it cannot confirm the false-call benefit.
- **Against the spectrum notch** of the [first test](real-bearing-data.md#25-whole-order-notch-prototype-not-in-the-contract), refined in this study: the same real-data result, fewer simulated wrong parts and, unlike the notch, fewer misses. It needs no `whole` warning and no mask width.

**Node cost.** On the node the FFT length is a power of two, so one revolution is not a whole number of points. The equivalent recipe zeroes the bins at k × revolutions of the unwindowed envelope spectrum and applies the Hann window as a three-point filter afterwards (`spectrum_without_whole_orders` in [features_chain.py](../../tools/research/detection_improvements/features_chain.py), tested). About 3,200 bins × 3 taps: under 1 ms (assumed from the measured tap time), no memory, no battery effect.

**Code.** `analysis.analyse(..., whole_orders="remove")` in [analysis.py](../../tools/research/order_analysis/analysis.py); the default `"keep"` is package R. Test: `test_whole_orders_removed` in [test_analysis.py](../../tools/research/order_analysis/test_analysis.py). The `bearing/1` contract does not change: the rules run on the spectrum as before.

**Recommendation: adopt** as the node default once the firmware port starts, and add it to the contract as a chain option. Report the speed requirement with it (section 2.7).

### 2.2 Unusable-cycle rejection (adopt)

**Idea.** Do not diagnose a cycle that cannot be trusted; mark it `invalid` with a reason instead. One pass over the raw samples ([ext_checks.py](../../tools/research/detection_improvements/ext_checks.py) `usable_cycle`):

| Reason | Rule |
| --- | --- |
| clipped | more than 0.05 % of samples at 98 % of full scale |
| dropout | 3 ms or more without any change of the sample value |
| flat / far below the learned level | RMS zero, or below 0.3 × the learned healthy RMS of this axis |
| single knock | the largest 50 ms peak above 6 × the median block peak, and at most 3 blocks reach half of it |
| speed | the pulse checks of the chain fail, or the speed leaves the configured range |

**Evidence.** Clean records rejected: 0 of 172 held-out (0–2.2 %), 0 of 365 valid records overall. Corrupted held-out cycles rejected: clipping from half the peak 99–100 %, a detached sensor 97 %, dropouts of 5 to 500 ms 100 %, a single knock of 10 × the peak 100 % and of 5 × 90 %. Without the rule, corrupted cycles mostly lose faults (about 300 lost detections on the held-out part) rather than invent them (2 new false calls). **Gap:** a knock up to 3 × the record's peak changes 13 to 51 of 172 verdicts and is rejected in at most 12 %; a suspect that must repeat over cycles (section 2.4) covers that better. The corruption tests are synthetic and were designed by the rule's author; the knock and level limits were set on the tuning part.

**Node cost.** About 22 ms per axis and cycle, under 1 KiB; about 0.5 % of the battery life: 388 → 386 days in the energy model of 2026-12-21, 374 → 373 in the [present one](../firmware/interval-energy-budget.md) (tuned firmware, LoRa SF7, 7 Ah, 10 min interval).

**Recommendation: adopt.** It makes no clean detection more accurate; it stops silent wrong "healthy" reports. On the node the clipping and dropout tests belong on the raw counts before the resampler, with the sensor's full scale.

### 2.3 Rolling element and cage at low confidence (adopt as reporting policy)

**Idea.** Nothing tried made ball or cage faults detectable on these data (section 2.10). Package R found 3 of 10 held-out ball faults and 0 of 4 cage faults, while healthy bearings raised 27 false calls of 53. Most of the remaining false calls outside Paderborn are rolling element or cage suspects. Report these two parts with their score and a `noted` flag, capped at low confidence, and never raise an alarm from them alone (`indicators_variant(..., low_confidence=("BSF", "FTF"))` in [features_chain.py](../../tools/research/detection_improvements/features_chain.py)).

**Effect on held-out records** (with section 2.1): race faults named alone rise (CWRU 0 → 3 of 5, Ottawa inner 2 → 4 of 4, UORED races 0 → 2 of 8), healthy UORED false calls 8 → 7 of 8, and the 3 found ball faults become "noted". In simulation every ball and cage fault becomes "noted". These counts follow from the rule; they are not measured accuracy.

**Recommendation: adopt as the reporting policy** (a product decision): "rolling element or cage noted, low confidence" in the cycle result, alarm only together with a race or a rise over the healthy level. Revisit with a test rig that has seeded ball and cage faults.

### 2.4 Two-step verdict: rise over the learned healthy level, and the pattern (try on machine data)

**Idea.** The node learns, per bearing position and speed band, the healthy level of each component's line during its first 5 to 10 cycles, like the stage C [health reference](../firmware/baseline-v2-design.md#6-reference-and-health), and never updates it by itself. A cycle then gives two answers:

1. **Something changed:** a component's line rose above its healthy level (z ≥ 2.5 against the learned spread, spread at least 2 dB, so about 5 dB with 10 learning cycles and 7 dB with one).
2. **Which part:** only a component that rose **and** that package R names is a suspect.

The threshold was chosen on the tuning parts and frozen before any held-out score ([relative_alarm.py](../../tools/research/detection_improvements/relative_alarm.py), [findings](../../tools/research/detection_improvements/results/relative_findings.md)).

**What the held-out data show, and what they do not:**

| Data set | Package R | Two-step verdict | Weight |
| --- | --- | --- | --- |
| Paderborn (CC BY-NC) healthy | 18 of 40 false | 0 of 40 | the same 100 Hz line as in 2.1; reference = 10 measurements of the same healthy bearing minutes earlier |
| Paderborn (CC BY-NC) damaged | 73 of 80 found | 73 of 80 | the damaged bearings are other bearings than the reference |
| Ottawa | any alarm on 14 of 16 damaged | 10 of 16; **all 4 outer race records silenced** | the wrong-part alarms on the outer race disappear, and with them the only sign of the fault |
| UORED, CWRU | — | **no evidence** | reference and scored cycle are 2.5 s pieces of one 10 s record. A control with a damaged record as its own "reference" silences 19 of 19 damaged records just as well |

- **Reference per operating state is essential.** A 900 rpm reference used at 1500 rpm flagged 10 of 10 healthy cycles as changed; a reference from other bearings of the UORED rig lost most detections. Another load at the same speed did no harm (Paderborn).
- **Learning cycles:** step 2 never raised a false call with 1 to 10 learning cycles. Step 1 alone needs at least 5.
- **Stacked with section 2.1** it removes no further real-data false call, because the remaining ones (UORED) have no usable reference.
- **No data set tests** a reference weeks old, a remounted sensor or a second healthy bearing.

**Node cost.** 40 bytes of NVS per speed band and axis, 72 bytes of RAM while learning, under 1 ms per cycle.

**Recommendation: try on machine data**, in shadow mode beside package R. It is the right shape for the product (it matches stage C and the one-reference-per-operating-state rule), but the only real evidence is one line on one rig, and it can silence a fault that package R reports as the wrong part. Report step 1 ("changed") as a notice even when step 2 names no part, so such a fault is not lost.

### 2.5 Mains harmonic mask (option, try on machine data)

**Idea.** A line fixed in hertz is not a bearing line. With the mains frequency configured (50 or 60 Hz), leave the bins within 0.35 Hz of its harmonics out of the line search of every component; the pattern rules still see the whole spectrum. Not applied when the speed changes by more than 5 % within the cycle ([speed_estimate.py](../../tools/research/detection_improvements/speed_estimate.py) `indicators_mains`).

![Envelope spectra of the healthy Paderborn bearing at 1500 and 900 rpm, 0 to 200 Hz. At 1500 rpm a line at 100 Hz lies inside the window of twice the rolling element order; at 900 rpm the same 100 Hz line lies far from that window.](figures/detection-improvements/paderborn-100hz-line.svg)

*Figure 3. The Paderborn false calls are a 100 Hz line (twice the 50 Hz mains). Non-commercial data (CC BY-NC 4.0).*

**Evidence.** It removes the same 18 Paderborn (CC BY-NC) false calls as section 2.1, for the right reason; UORED 8 → 7 of 8 is noise. Its held-out result is not blind either (the line was known). In simulation, where no mains line exists, the worst case (mask on every second order at a mains-synchronous speed) costs 88 and 78 more missed windows of 5,670 in the two seed sets, all on the geometries with a `whole` warning ([speed findings, section 5](../../tools/research/detection_improvements/results/speed_findings.md)). A narrower mask of one spectrum bin costs 31 and 42.

**Node cost.** Under 0.1 ms.

**Recommendation: keep as a configured option and try on machine data.** With section 2.1 adopted it only matters where a mains harmonic falls on a bearing window at a non-synchronous speed. A setup check can list those speeds per geometry.

### 2.6 The Ottawa outer race (explained; try on machine data)

The outer race records never showed a line at the kinematic outer race order 3.572. In all 10 valid records the strongest line lies at **3.33 to 3.45 orders**, 3.4 to 6.7 % low, with its second harmonic and sidebands at ± 2 orders. The line the rules reported as "inner race" (5.4) is that carrier plus 2. The carrier moves with the speed profile, which points to cage slip in a lightly loaded bearing; a different bearing size cannot be excluded, because the data paper could not be read (its pages refused automated access).

![Envelope order spectra of the Ottawa outer race record O-A-1 and the healthy record H-A-1. The outer race record has its strongest line at 3.33 orders, below the shaded window around the kinematic outer race order 3.572, with sidebands 2 orders away; the one near 5.4 falls into the inner race window.](figures/detection-improvements/ottawa-outer-race.svg)

*Figure 4. Ottawa outer race fault, profile A, trial 1: the line lies at 3.33, below the ± 2.5 % window (3.33 to 3.45 over all valid records).*

With the outer race order set to the tuning median 3.400, the held-out trial finds the outer race in 4 of 4 records (2 alone). That is the same bearing as the tuning trials, the search range was chosen with all records in view, and the shifted window coincides with the inner race order − 2 (on inner race records that line is three times stronger). **No rule change follows.** What it shows: the ± 2.5 % window can be too narrow for a lightly loaded bearing, and a race line can sit on a shaft sideband of the other race without a geometry warning. **Try on machine data:** a learned order correction per installation from a confirmed fault, not a wider global window.

### 2.7 Speed handling

- **Accuracy requirement (adopt):** with a constant speed error of ± 2 % package R still names most damaged races (Paderborn, CC BY-NC, held out: 73 of 80 at 0 %, 76 at −2 and +2 %), but rarely alone (inner ring 30 of 40 at 0 %, 8 at −2 %, 7 at +2 %), and at +2 % it accuses 26 instead of 18 of 40 healthy records. The whole-order removal (section 2.1) needs **± 0.5 %** at about 100 revolutions, about ± 0.2 % at the 266 revolutions of a full cycle at 1500 rpm (*computed*), and drift within the cycle costs 1 to 3 dB at 0.5 % and 4 to 10 dB at 2 %. Specify the speed input to ± 0.5 % mean and under 0.5 % drift, or pulses.
- **Ratio limit (adopt):** the limit of 2.4 within a window comes from the 32-order low-pass; 48 orders allow 3.6. Raise the cutoff only when the ratio needs it and only at 128 points per revolution. Three tuning records recovered, nothing changed on held-out records.
- **Speed check `comb_speed` (adopt as a check):** nominal speed ± 3 %, bearing-free shaft orders, mains masked, rejects ambiguous estimates. CWRU 7 of 8 valid with at most 0.055 % error; Paderborn (CC BY-NC) 79 of 120 valid with at most 0.60 %. About 30 ms and 64 KiB. Use it to confirm the configured or measured speed, not as a substitute: on UORED it called a foreign line valid in 6 of 30 cases.
- **Why the tacholess estimates failed:** the shaft line is weak against the band noise (Paderborn), 2× is as strong as 1× (Ottawa), or the reference itself is wrong (UORED: 31 of 60 file speeds more than 3 % off, test bearing 19 by 35 %). With the speed read from the signal, the UORED inner race is found in 1 of 10 records instead of 10, so its "found" is a speed artefact; its false calls are not (20 of 20).
- **Sensorless fallback `track_speed` (try on machine data):** valid in 16 of 20 Ottawa windows against 8 for the old tracker, speed error 0.26–0.45 %, but it once locked onto 0.8 × the speed and called it valid. About 150 ms per cycle (about 3 % battery). The speed input stays mandatory for diagnosis.

### 2.8 Window length, sampling rate and axes

- **Window length:** a longer window raises every stable line, the machine's own included, so it moves along the trade-off between finding and false calls instead of improving both. Race faults: 21 of 21 at 5 s and at full length. Simulation: a weak outer race fault (0.014 g) 0 of 10 at 5 s against 8 of 9 at 10.65 s. A 5 s cycle would cost 386 instead of 913 ms. **Keep 10.65 s**; try 5 s on machines with strong faults or at short intervals.
- **Two cycles accumulated:** Paderborn (CC BY-NC) false calls down, but inner ring detections down too (36 of 40 → 14 of 20). **Drop.**
- **Sampling rate and band:** a chain at 13.33 or 26.67 kHz with the 2–4 kHz band gives the same results as 10 kHz. Bands up to 6 kHz trade false calls for detections (2–6 kHz: Paderborn inner 34 → 38 of 40, healthy false 18 → 30 of 40), at 0.24 to 0.84 s more CPU. **Drop**; keep 10 kHz and 2–4 kHz.
- **Three axes:** no data set has several axes at one bearing. CWRU's other measuring points added no found fault, only extra suspects. Three axes would need about 2.7 s per cycle, over the 2 s allowance, and about a fifth of the battery life (308 instead of 388 days; 324 instead of 374 in the present energy model, which has the measured computing times). **Keep one axis**; the profile setting stays open for machine data.

### 2.9 Extensions

| Extension | What was found | Node cost | Recommendation |
| --- | --- | --- | --- |
| **Wheel flat / once-per-revolution impacts** (`once_per_rev`): peak-to-median ratio of the envelope averaged over revolutions | 0 of 53 healthy held-out records falsely flagged (the existing order-1 line would flag 15); injected impacts found in 41 of 53 records at 4 × band RMS, 52 of 53 at 8 ×; bench simulation from 0.02 g at 1500 rpm. Also fires on 4 of 40 Paderborn inner ring records | ≈ 5 ms, 0.5 KiB | **try on machine data** (no rail data) |
| **Severity trend**: amplitudes beside the score | UORED, same bearings healthy → faulty: 2–4 kHz RMS rises in 20 of 20, Spearman 0.74 (0.71–0.79); the score in dB only 0.27. Developing and faulty stages are not ordered | ≈ 1 ms, 20 bytes | **try on machine data**; report the line amplitude in g and the band RMS next to the score |
| **Unbalance / misalignment** from 1×, 2× of the raw order spectrum | no labelled fault; healthy spread on one machine and speed 2–9 dB (1×), 3–11 dB (2×) | none | **try on machine data** as a rise over the learned level |

### 2.10 Dropped

| Idea | Why |
| --- | --- |
| Spectrum notch (rules option) | superseded by 2.1: same real-data result, more simulated misses (905 against 828) |
| Shaft ± cage-order family (CWRU) | on the CWRU bearing the cage order is 0.400, so 4 − cage and 5 + cage are the race orders: the "family" is the fault with its shaft sidebands. Giving it to the shaft would remove the fault. No change on CWRU |
| Sideband range ± 6 | no change; the CWRU 106 sideband it was meant for lies beyond the scored spectrum |
| Cepstrum pre-whitening | single-rig gains (CWRU: the damaged part alone in 0 → 5 of 7 faulty files) do not survive the simulation: missed 166 → 358 of 1,872 (weaker of two faults, ball in a load zone); 0.41 to 0.72 s per cycle |
| Raw synchronous average | removes nothing: the 100 Hz line is band noise modulated by the shaft, its carrier is not shaft-locked |
| Band per record (kurtosis, infogram, contrast) | worse (Paderborn false 18 → 30 of 40 with kurtosis); 12 s per cycle. A band chosen per installation from a healthy recording helped one Paderborn bearing only: try on machine data |
| Harmonic-sum scores | more wrong parts in simulation (up to 410 per geometry) |
| Ball and cage detectors (BSF ± FTF and others) | best area under the curve 0.72–0.81 on 4 UORED ball records, 0.50 on Ottawa; cage at or below 0.50 |
| Population reference (other bearings of the rig) | healthy bearings differ by −20 to +21 dB; detections lost |
| CUSUM over cycles | 1 of 4 healthy held-out sequences alarmed |

## 3. Node cost and battery

Constants of [budget.py](../../tools/research/order_analysis/budget.py) (measured tap and FFT times; PSRAM and interpolation assumed) and the [interval energy model](../firmware/interval-energy-budget.md). Today's order analysis: about 0.91 s per axis and cycle at 1500 rpm and 10.65 s; interval-mode allowance about 2 s; the battery figures are the tuned firmware, LoRa SF7, 7 Ah, 10 min interval in the model of 2026-12-21 (388 days). The [present model](../firmware/interval-energy-budget.md#compute-levers) gives 374 days for the same case; the relative cost is about the same. The extra times below have not been measured on the board. The order analysis itself has: [0.435 s per axis](../firmware/bearing-core.md#measured-on-the-board) instead of 0.91 s.

| Adopted or to try | Extra time per axis and cycle | Memory | Battery, 10 min interval |
| --- | ---: | ---: | --- |
| Shaft-locked envelope removed | < 1 ms | none | none |
| Unusable-cycle rejection | ≈ 22 ms | < 1 KiB | 388 → 386 days |
| Low-confidence policy | none | none | none |
| Two-step verdict | < 1 ms | 40 B NVS per speed band, 72 B RAM | none |
| Mains mask | < 0.1 ms | none | none |
| `comb_speed` check | ≈ 30 ms | 64 KiB, reusable | about −0.6 % |
| Wheel flat detector | ≈ 5 ms | 0.5 KiB | none |
| `track_speed` fallback | ≈ 150 ms | 117 KiB PSRAM | about −2.8 % |
| **Adopted set together** | **≈ 25 ms** (0.91 → 0.94 s) | **< 2 KiB** | **≈ 386 days** |

All adopted changes fit the 2 s allowance. In this LoRa case they also keep the target of more than 365 days; carrier Rev A has no LoRa ([what the target needs](../firmware/interval-energy-explained.md#4-what-a-year-of-battery-life-needs)).

## 4. What needs machine data

1. **The healthy reference and its threshold** (2.4): healthy cycles of the same machine over weeks, across speed bands and a remounted sensor. Herr Kabelitz's historical data can give the spread of healthy line levels and the false call rate of "rise and pattern" against package R; a prototype on a machine gives the drift over weeks.
2. **False calls on a real machine** with 2.1 adopted: none of the public rigs is the target machine, and the UORED false calls stay with the corrected speed too ([speed findings, section 3](../../tools/research/detection_improvements/results/speed_findings.md)).
3. **Ball and cage**: a test rig with seeded ball and cage faults, before they can raise an alarm.
4. **Mains and other fixed-frequency lines** (2.5) on mains-driven machines.
5. **The outer race order under light load** (2.6): one confirmed outer race fault on a machine.
6. **The extensions** (2.9): a wheel flat on rail, a documented unbalance, and severity against measured damage.
7. **Window length** (2.8) and the **sensorless speed fallback** (2.7) on the machines' own speed profiles.

## 5. Limits

- The split holds out parameter values, not ideas: every idea came from the [first test](real-bearing-data.md), which had seen all records.
- Paderborn and Ottawa hold out repeat measurements of the same bearings; only UORED holds out whole bearings, and its speeds are unreliable.
- About 80 variants were read once on one held-out part. Only the Paderborn healthy result (one line, one bearing) survives a correction for that.
- The simulated set has no healthy false call and no fixed-frequency line, so it confirms the effect on wrong parts and misses, not on false calls.
- Records are 3.9 to 10 s long, not the node's 10.65 s, and were resampled to 10 kHz; the sensor's response above 6 kHz is not modelled.

## 6. Reproduce

The records stay local under `docs/lokal/datasets/` (not in Git). The scripts are in [tools/research/detection_improvements](../../tools/research/detection_improvements/); each analysis writes its findings and CSV files to [results](../../tools/research/detection_improvements/results/).

```powershell
$py = ".venv\Scripts\python.exe"
cd tools\research\detection_improvements
& $py -I build_cache.py --data <docs\lokal\datasets> --cache <cache folder>          # 368 records, about 15 s
& $py -I sim_cache.py build --background <stage3-quiet60-20261204.xyz> --cache <sim folder>
& $py -I sim_cache.py check --cache <sim folder>                                    # reproduces geometries_confirm.csv
& $py -I whole_order_sim.py build --background <xyz> --cache <sim folder> --out <second sim folder>
& $py -I whole_order_sim.py compare --cache <sim folder> --out <second sim folder>
& $py -I report_figures.py --cache <cache folder>
foreach ($t in "test_rules", "test_relative", "test_features", "test_speed", "test_ext") { & $py -I "$t.py" }
```

| Topic | Findings | Code |
| --- | --- | --- |
| Rule changes on the spectrum | [rules_findings.md](../../tools/research/detection_improvements/results/rules_findings.md) | `rules_variant.py` |
| Relative alarming | [relative_findings.md](../../tools/research/detection_improvements/results/relative_findings.md) | `relative_alarm.py` |
| Signal features | [features_findings.md](../../tools/research/detection_improvements/results/features_findings.md) | `features_chain.py` |
| Speed handling | [speed_findings.md](../../tools/research/detection_improvements/results/speed_findings.md) | `speed_estimate.py` |
| Window, rate, axes | [window_findings.md](../../tools/research/detection_improvements/results/window_findings.md) | `window_*.py` |
| Extensions | [ext_findings.md](../../tools/research/detection_improvements/results/ext_findings.md) | `ext_checks.py` |
| Independent review | [review_findings.md](../../tools/research/detection_improvements/results/review_findings.md) | — |

The data sets and their licences are listed in the [first test](real-bearing-data.md#1-data) and its [references](real-bearing-data.md#references).
