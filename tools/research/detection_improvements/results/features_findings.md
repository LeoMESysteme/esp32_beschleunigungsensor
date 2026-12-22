# Features study: signal features before the rules

[Summary of the study](../../../../docs/research/bearing-detection-improvements.md) · [Independent review](review_findings.md) · [Rules](rules_findings.md) · [Window, band, axes](window_findings.md) · [Bearing diagnosis](../../../../docs/bearing-diagnosis.md) · [Glossary](../../../../docs/glossar-fehlersuche.md)

> **Research record of 2026-12-21.** Nothing on this page is in the firmware.

| | |
| --- | --- |
| Question | Does a change of the signal processing before the rules (averaging, whitening, another band, harmonic sums) make the diagnosis more accurate? |
| Data | 368 [public lab recordings](../../../../docs/research/real-bearing-data.md#1-data): CWRU, Ottawa, UORED and Paderborn (CC BY-NC); simulated windows of six bearing geometries |
| Result | Removing the per-revolution average of the envelope cuts the Paderborn false calls from 18 to 0 of 40 and the simulated windows with a wrong part from 78 to 9 of 1,872 |
| Outcome | Envelope average removal **adopted** as the recommended change: `whole_orders="remove"` in [analysis.py](../../order_analysis/analysis.py), off by default. All 18 false calls are one 100 Hz line on one bearing ([review](review_findings.md#2-coincidence-what-survives-once-the-100-hz-line-is-counted-once)). Low confidence for ball and cage adopted as a reporting policy |
| Rebuild | `features_build.py`, `features_grid.py`, `features_eval.py`, `features_sim.py` ([commands](#10-reproduce)) |

Terms: *Tune part* and *test part* are the records used for choosing parameters and the records held out for scoring ([split](../../../../docs/research/bearing-detection-improvements.md#11-data-and-the-held-out-split)). *Found* means the damaged part is among the suspects, *alone* that it is the only suspect. *Package R* is the rule set that every variant is compared with ([rules](../../../../docs/firmware/order-analysis-design.md#39-other-geometries-and-the-package-r-rules)). The *envelope* is the strength of the vibration in a frequency band over time. *AUC* is the area under the ROC curve: 1 separates faulty from healthy records completely, 0.5 is chance.

Detection improvement study, analyst `features_`, 2026-12-21. Split, cache and metrics as in the common brief. Every Paderborn number below is **Paderborn (CC BY-NC; clarify with KAt before product use)**.

## In short

| Rank | Idea | Test part, baseline → variant | Simulation | Extra node cost per axis and cycle | Verdict |
| ---: | --- | --- | --- | --- | --- |
| 1 | **Remove the per-revolution average of the envelope** before the FFT (`tsa="envelope"`, no fitted parameter) | Paderborn healthy false **18/40 → 0/40** (45 % [31, 60] → 0 % [0, 9]); Paderborn inner found 34 → 35, alone 30 → 35 of 40; every other group unchanged. Paired: 23 better, 0 worse of 172 | 6 geometries, 1,872 windows: wrong 78 → 9, missed 166 → 155, healthy 0 → 0 of 270 | below 1 ms, no memory | **adopt** |
| 2 | **Low-confidence policy** for rolling element and cage (scored and reported as `noted`, never a suspect alone), on top of 1 | Healthy false: Paderborn 18 → 0 of 40, UORED 8 → 7 of 8, CWRU 1 → 1, Ottawa 0 → 0. Race faults alone: CWRU 0 → 3 of 5, Ottawa inner 2 → 4 of 4, UORED 0 → 2 of 8. Ball faults found 3 → 0 of 10 by definition. Paired: 31 better, 3 worse | race and healthy cases of the regression cache: wrong 310 → 88, missed unchanged; all 414 ball and cage windows of the reduced run become "noted" | none | **adopt as reporting policy**, product decision |
| 3 | **Band per installation** from a healthy learning recording (band with the lowest contrast at the bearing orders), on top of 1 | Paderborn inner found 34 → 39, alone 30 → 39 of 40; Ottawa ball 0 → 1 of 4; healthy gains on UORED (8 → 6) and CWRU (1 → 0) are on the learning records themselves and do not count. Paired: 33 better, 1 worse | not run (needs a healthy learning signal per case) | none per cycle; about 12 s once per learning recording | **try on machine data** |
| 4 | **Cepstrum pre-whitening** (CPW), 2–4 kHz, with 1 | CWRU: alone 0 → 5 of 7, ball 1 → 2 of 2, healthy 1 → 0 of 1. Paderborn inner found 34 → 39, alone 30 → 39 of 40. UORED ball 2 → 0 of 4, healthy 8 → 6 of 8. Paired: 39 better, 2 worse. **Without 1 it is worse than the baseline on Paderborn healthy (29/40)** | **fails**: missed 166 → 358 (the weaker of two faults and ball faults in a load zone), wrong 78 → 15 | 0.72 s and 1.5 MiB (whole window); 0.41 s block-wise in internal RAM | **try on machine data, do not adopt now** |
| 5 | Raw synchronous average removed before the band-pass | no effect: 2 better, 3 worse of 172; Paderborn healthy 18 → 18 | wrong 13 → 14, missed 75 → 77 (3 geometries) | 43 ms plus a second resampler pass (139 ms) or 208 KiB | **drop** |
| 6 | Band per record (kurtosis, infogram, contrast at the bearing orders) | kurtosis: 15 better, 27 worse; Paderborn healthy 18 → 30. With 1 the harm on Paderborn goes, Ottawa healthy false rises to 1–2 of 4; no criterion beats 1 alone | not run | about 12 s per cycle: outside the 2 s allowance | **drop** |
| 7 | Harmonic-sum scores | "or": 4 better, 5 worse; "and": 1 better, 2 worse (against package R on the spectrum of 1) | "or": wrong 0–75 → 73–410 per geometry and false calls on healthy windows; "and": missed up by 0–55 per geometry | negligible | **drop** |
| 8 | Ball and cage detectors (2×BSF with cage sidebands, BSF ± FTF, cage lines in the raw spectrum) | nothing robust: best named feature AUC 0.72–0.81 on UORED ball (4 against 8 records), 0.50 on Ottawa; cage at or below 0.50 | — | — | **nothing to adopt; use 2** |

The one clear, cheap, parameter-free gain is the removal of the envelope's per-revolution average. It is the signal-domain form of the whole-order notch: it removes every whole-order line with its window leakage and leaves a line one spectrum step away untouched. It cures the Paderborn false calls and nothing else: CWRU, Ottawa and UORED do not change, so their false calls and misses need the other work packages (rules, relative alarm, speed).

## 1. Method

- **Chain copy:** `features_chain.analyse_v2()` is `analysis.analyse()` with the options `whiten`, `tsa`, `band`, `orders_max`, `scorer`. With the defaults the whole `bearing/1` result is identical on all 368 cached records (`features_build.py --prove`: 368 identical, 0 differ) and in `test_features.py`.
- **Band cache:** per record and pre-processing (none, CPW, raw average removed, both) the envelope order spectrum in 22 bands (the 21 bands of `real_data.GRID` and 0.5–4.9 kHz), each with and without the envelope average. `features_grid.py` scores the up to 64,768 spectra with the unchanged package R rules.
- **Tune objective**, fixed before the first score: per data set (found rate of the valid faulty records + quiet rate of the valid healthy records) / 2, mean over the data sets with a tune part.
- **Freeze:** all variants of `features_eval.FROZEN` and `features_harmonic.FROZEN` were named after phase `tune` and before any test number was computed. Leave-one-data-set-out: the choice within a family is made on the tune parts of the other data sets and scored on the test part of the one left out.
- **Simulation:** signal-level variants cannot use the regression cache. `features_sim.py` runs `study.geometries()` with 10 seeds from 6000 and random slip (the plan of the `fresh` set) through `analyse_v2` and the unchanged chain on the same signals: default, 6205-like and 6203-like for all variants; 6309-like, 12 balls at 15° and inner = outer + 2 (the geometries with a `whole` warning) for the two main candidates. 9 of 10 seeds give valid windows. Rule-level variants (harmonic sum, low confidence) use `sim_cache.rescore` on `confirm` and `fresh`.

## 2. Envelope average removed (adopt)

**What it is.** After the angle resampling the envelope has a whole number of revolutions. Its average over the revolutions, as a function of the shaft angle, is subtracted before the window and the FFT. That removes the spectrum bins at exactly k × revolutions, and with them the Hann leakage of those lines. A line 1 step away loses 0 dB, a line 0.3 steps away about 17 dB.

**Why the raw average is not the same.** The Paderborn line at 4.000 is band noise whose strength follows the shaft angle. Its carrier is random, so the average of the raw signal is zero and subtracting it changes nothing (test `test_shaft_modulated_noise_no_longer_raises_the_rolling_element`). Only content that is itself locked to the shaft in 2–4 kHz (gear mesh, slot harmonics) would go; none of the four data sets has it.

| Part | Group | Baseline | Envelope average removed |
| --- | --- | --- | --- |
| tune | Paderborn healthy, false | 22/40, 55 % [40, 69] | 0/40, 0 % [0, 9] |
| tune | Paderborn inner, found (alone) | 40 (31) of 40 | 40 (40) of 40 |
| tune | Ottawa, UORED, Paderborn outer | — | unchanged (31 records better, 0 worse of 196) |
| **test** | Paderborn healthy, false | 18/40, 45 % [31, 60] | **0/40, 0 % [0, 9]** |
| **test** | Paderborn inner, found (alone) | 34 (30) of 40, 85 % [71, 93] | 35 (35) of 40, 88 % [74, 95] |
| **test** | Paderborn outer | 39 (39) of 40 | 39 (39) of 40 |
| **test** | CWRU, Ottawa | — | every record unchanged |
| **test** | UORED | healthy 8/8 false, cage 1 wrong + 3 missed | healthy 8/8 false, cage 2 wrong + 2 missed; rest unchanged |

- Paired on the test part: 23 records better (18 healthy, 5 inner ring), 0 worse, 149 the same. The inner ring gain of one found record is within noise; the gain in "alone" (30 → 35) comes from the lost outer race extras on the whole order 3.
- **Speed path:** with the measured Paderborn speed channel the result is the same (test: healthy 21/40 → 0/40, inner 36 (32) → 37 (37)). Ottawa with 1 or 16 encoder pulses: unchanged by the option (`features_speed.csv`).
- **It needs the exact speed, like the notch.** UORED does not change: its lines are 0.01 to 0.06 orders off whole orders with the file speed.
- **Against the notch prototype** (`real_data.indicators_notched`, numbers from real-bearing-data.md, measurements 11–20): notch healthy 0/40, inner 34 (34), outer 39; this option 0/40, 35 (35), 39. Same effect. The differences: it needs no `whole` warning and no mask width, it acts on every component, and the pattern rules see the same spectrum as the scores.
- **Simulation** (unpatched chain → option, same signals):

| Geometry | Valid windows | Wrong | Missed | Healthy windows with a suspect |
| --- | ---: | ---: | ---: | ---: |
| default | 207 | 0 → 0 | 19 → 19 | 0 → 0 |
| 6205-like | 351 | 0 → 1 | 22 → 22 | 0 → 0 |
| 6203-like | 351 | 13 → 0 | 34 → 43 | 0 → 0 |
| 6309-like | 351 | 25 → 5 | 46 → 35 | 0 → 0 |
| 12 balls at 15° | 351 | 38 → 0 | 35 → 30 | 0 → 0 |
| inner = outer + 2 | 261 | 2 → 3 | 10 → 6 | 0 → 0 |
| **all** | **1,872** | **78 → 9** | **166 → 155** | **0 → 0** |

- **The cost is visible on the 6203-like:** all 9 new misses come from one seed whose drawn slip puts the outer race line (3.053) onto the whole order 3; it is then removed in every outer race case of that seed. A fault line within about one spectrum step of a whole order cannot be scored. At 266 revolutions that is ±0.004 orders; at the 58 revolutions of a 900 rpm Paderborn record ±0.017. On the 6203 the rolling element lines (1.997 and 3.993) are 0.8 and 1.9 steps from 2 and 4 at 266 revolutions and inside one step in the short Paderborn records, so in short windows the rolling element is practically switched off on this bearing, as with the notch.
- The new wrong windows (6205-like 1, inner = outer + 2 two cage windows with a rolling element suspect) are 3 of 1,872.
- **Node cost.** The FFT of the estimate spreads a power of two over the revolutions, so a revolution is not a whole number of points. Equivalent recipe (`spectrum_without_whole_orders`, tested): FFT of the unwindowed envelope, zero the bins k × revolutions, apply the Hann window as the three-point filter −¼, ½, −¼ on the kept bins. About 3,200 complex bins × 3 taps: below 1 ms (*assumed* from the per-tap time), no extra memory, no battery effect. The time-domain window multiplication of the envelope path falls away.

## 3. Cepstrum pre-whitening (try on machine data)

Whole-window CPW (spectrum divided by its magnitude) before the band-pass. Tune part: with the envelope average removed 36 better, 9 worse of 196 (UORED found 14 → 7 of 24, false 11 → 8 of 12; Paderborn alone 71 → 79, false 22 → 0; Ottawa false 1 → 2 of 8).

| Test group | Baseline | CPW 2–4 kHz | CPW 2–4 kHz, envelope average removed | CPW 0.5–4.9 kHz, envelope average removed | Block CPW (4096), envelope average removed |
| --- | --- | --- | --- | --- | --- |
| CWRU outer, found (alone) of 3 | 3 (0) | 3 (2) | 3 (2) | 3 (2) | 3 (0) |
| CWRU inner of 2 | 2 (0) | 2 (1) | 2 (1) | 2 (1) | 2 (1) |
| CWRU ball of 2 | 1 (0) | 2 (2) | 2 (2) | 2 (1) | 1 (1) |
| CWRU healthy, false of 1 | 1 | 0 | 0 | 1 | 0 |
| Ottawa inner of 4 | 4 (2) | 4 (3) | 4 (3) | 4 (2) | 4 (3) |
| Ottawa outer, ball of 4 each | 0, 0 | 0, 0 | 0, 0 | 0, 0 | 0, 0 |
| Ottawa healthy, false of 4 | 0 | 0 | 0 | 0 | 1 |
| UORED inner, outer of 4 each | 4 (0), 4 (0) | 4 (0), 4 (2) | 4 (0), 4 (2) | 4 (0), 4 (1) | 4 (0), 4 (0) |
| UORED ball of 4 | 2 (1) | 0 | 0 | 0 | 1 (1) |
| UORED cage of 4 | 0 | 1 (0) | 1 (0) | 1 (0) | 0 |
| UORED healthy, false of 8 | 8 | 6 | 6 | 5 | 6 |
| Paderborn outer of 40 | 39 (39) | 39 (39) | 39 (39) | 39 (39) | 39 (39) |
| Paderborn inner of 40 | 34 (30), 85 % [71, 93] | 37 (37) | 39 (39), 98 % [87, 100] | 40 (39) | 39 (39) |
| Paderborn healthy, false of 40 | 18 | **29** | 0 | 0 | 0 |
| paired better / worse of 172 | — | 20 / 14 | 39 / 2 | 37 / 3 | 34 / 3 |

- **CPW alone makes the Paderborn false calls worse** (18 → 29 of 40): it flattens the carrier, not the shaft-synchronous modulation of the envelope, and lifts the line at 4.000 with everything else. It is only usable together with the envelope average.
- **CWRU confirms the literature** (Smith and Randall): 6 of 8 files improve, the normal file becomes quiet, both ball files are found. Eight files, never tuned on; all intervals are wide (ball 2/2: [34, 100]).
- **Beyond the envelope average alone**, CPW adds on the test part: CWRU 6 files, Paderborn inner 4 found and 4 alone, UORED outer 2 alone and 2 healthy quiet; it loses UORED ball 2. On UORED it lowers found and false together (tune 14 → 7 found, 11 → 8 false), which is lower sensitivity, not better separation.
- **Full band** (0.5–4.9 kHz) is not better than 2–4 kHz after CPW (CWRU normal file false again), so CPW does not replace the band here.
- **Leave one data set out** (band and pre-processing chosen freely on the other tune parts): the choice is unstable. CWRU left out: CPW 1.5–2.5 kHz with the envelope average, 6/7 found, 5 alone, 0/1 false. Paderborn left out: CPW 1–2 kHz without the envelope average, 50/80 found and 30/40 false (baseline 73/80 and 18/40). A fitted band does not carry over; only the fixed 2–4 kHz forms above are reported as candidates.
- **Simulation: fails.**

| Variant | Windows | Wrong | Missed |
| --- | ---: | ---: | ---: |
| CPW 2–4 kHz (3 geometries) | 909 | 13 → 16 | 75 → 193 |
| CPW 0.5–4.9 kHz (3 geometries) | 909 | 13 → 12 | 75 → 298 |
| CPW 2–4 kHz, envelope average removed (6 geometries) | 1,872 | 78 → 15 | 166 → 358 |
| Block CPW (4096), envelope average removed (3 geometries) | 909 | 13 → 3 | 75 → 150 |

  Single race faults at 0.02 g are still found. Lost are the weaker of two simultaneous faults (outer 0.02 g beside ball 0.08 g: outer found 9 → 0 of 9; outer 0.08 g beside ball 0.02 g: ball 8 → 0) and ball faults in a load zone. Whitening gives every frequency bin the same weight and keeps only the phase of whatever dominates the bin, so a weaker source and noise-only bins of the band count as much as the resonance. A further limit (test `test_limit_exactly_periodic_impacts_are_removed_too`): at constant speed and without slip an impact train is a set of discrete lines and is whitened away completely; real bearings slip by about 1 % per interval, which keeps them.
- **Node cost.** Whole window: one forward and one inverse complex FFT of 131,072 points in PSRAM: 2 × 131,072 × 17 × 81 ns × 2 (*assumed* PSRAM factor) = **0.72 s**, 1 MiB buffer plus 0.5 MiB table; with a real FFT packed into 65,536 complex points 0.34 s and half the memory. The cycle rises from 0.91 s to 1.63 s per axis, inside the 2 s allowance for one axis, not for three. ESP-DSP limits the FFT size by `CONFIG_DSP_MAX_FFT_SIZE`; whether 131,072 can be configured was not verified. Block-wise with the firmware's 4096-point FFT and half overlap: 104 FFTs × 3.98 ms = **0.41 s** in internal RAM. Battery: 1 s of computing is 0.0195 mAh per cycle (70.3 mA, energy model), so 0.72 s costs about 740 mAh per year at 10 min and 125 mAh at 1 h. Scaled from the energy page (tuned LoRa, 10 min: 406 days with compute factor 2 and 330 days with factor 3, a difference of 1.57 s of computing in the model) that is about −35 days for the whole-window form and −20 days for the block form: the 365-day target at 10 min is then at its limit.
- **Verdict:** promising on real records with strong faults and discrete background, a regression on simulated weak and double faults, and the most expensive option. Do not adopt now. If the machine data show unowned discrete lines like CWRU, try the block form with the envelope average as a second look; decide with the historical data.

## 4. Raw synchronous average (drop)

Per-revolution average of the raw 10 kHz signal in 1,024 to 4,096 angle bins, subtracted before the band-pass. Test: 2 better, 3 worse of 172 (Paderborn healthy 18 → 18, inner 34 → 33); tune 5 better, 4 worse. With the envelope average on top: 22 better, 2 worse, not better than the envelope average alone (23 / 0). Simulation: wrong 13 → 14, missed 75 → 77. Cost: two passes over 106,496 samples (43 ms, *assumed* 200 ns per sample) plus a second resampler pass (139 ms) or a 208 KiB buffer. None of the four rigs has shaft-locked content inside 2–4 kHz; a gearbox would be the case to try it again.

## 5. Band selection (drop per record; try per installation)

Tune part, objective and counts (found/valid faulty, false/healthy):

| Choice | Objective | Ottawa | Paderborn | UORED |
| --- | ---: | --- | --- | --- |
| fixed 2–4 kHz (baseline) | 0.591 | 16/29, 1/8 | 80/80, 22/40 | 14/24, 11/12 |
| fixed 2–4 kHz, envelope average removed | 0.682 | 16/29, 1/8 | 80/80, 0/40 | 14/24, 11/12 |
| per record: largest kurtosis | 0.564 | 16/29, 1/8 | 80/80, 30/40 | 13/24, 10/12 |
| per record: largest kurtosis, envelope average removed | 0.689 | 16/29, 1/8 | 80/80, 0/40 | 13/24, 10/12 |
| per record: infogram (mean of time and spectral negentropy), envelope average removed | 0.650 | 16/29, 3/8 | 80/80, 1/40 | 14/24, 10/12 |
| per record: largest contrast at the bearing orders, envelope average removed | 0.553 | 16/29, 6/8 | 80/80, 1/40 | 13/24, 12/12 |
| per installation: least impulsive healthy band, envelope average removed | 0.698 | 16/29, 0/8 | 74/80, 0/40 | 9/24, 8/12 |
| per installation: lowest contrast at the bearing orders in the healthy recording, envelope average removed | 0.731 | 16/29, 0/8 | 80/80, 0/40 | 8/24, 6/12 |
| best fixed band without pre-processing (2.5–3.5 kHz) | 0.679 | 16/29, 1/8 | 77/80, 1/40 | 13/24, 10/12 |

Test part:

| Choice | CWRU found (alone) of 7, false of 1 | Ottawa found of 16, false of 4 | UORED found of 16, false of 8 | Paderborn outer, inner of 40, false of 40 | Paired better / worse |
| --- | --- | --- | --- | --- | --- |
| baseline | 6 (0), 1 | 8, 0 | 10, 8 | 39 (39), 34 (30), 18 | — |
| per record: largest kurtosis | 6 (1), 1 | 8, 1 | 10, 7 | 39 (36), 40 (30), **30** | 15 / 27 |
| per record: infogram, envelope average removed | 6 (0), 0 | 9, 1 | 11, 8 | 39 (38), 40 (20), 1 | 31 / 21 |
| per record: contrast at the bearing orders, envelope average removed | 6 (0), 1 | 9, 2 | 10, 8 | 39 (38), 40 (20), 2 | 30 / 23 |
| 2.5–3.5 kHz | 6 (0), 1 | 8, 0 | 10, 8 | 39 (39), 32 (20), 1 | 18 / 10 |
| per installation: least impulsive, envelope average removed | 6 (1), 0* | 9, 0 | 10, 7* | 38 (38), 30 (30), 0 | 27 / 6 |
| per installation: lowest contrast at the bearing orders, envelope average removed | 6 (0), 0* | 9, 0 | 10, 6* | 39 (39), **39 (39)**, 0 | 33 / 1 |

\* The healthy record of CWRU and of each UORED bearing is its own learning recording, so these false-call numbers are in-sample and do not count. Paderborn and Ottawa learn from healthy records of the tune part only.

- **Per record, any criterion:** the earlier finding stands. Kurtosis picks 0.5–1.5 and 0.5–2.5 kHz on Paderborn (92 of 120 test records), where the shaft modulation is strongest. Once the envelope average is removed that harm disappears, which shows the scan mostly found shaft-synchronous content. The criteria that target cyclic content (infogram, contrast at the bearing orders) raise the false calls on Ottawa (1–2 of 4, tune 3–6 of 8) and halve the "alone" rate of the Paderborn inner ring (20 of 40): a band chosen for the largest bearing-order contrast finds one on healthy machines too. **No per-record criterion beats the fixed band with the envelope average**, and a scan of 21 bands costs about 12 s per cycle.
- **Per installation:** choosing, from the healthy learning recording, the band with the lowest contrast at the configured bearing orders gives the best test result of this study on Paderborn (inner 39 (39) of 40, 98 % [87, 100], against 35 (35) with the fixed band and the envelope average). The chosen bands are narrow (Paderborn 3–4, 2.5–3.5 and 1.5–2.5 kHz by condition; Ottawa 0.5–2.5 kHz; CWRU 2.5–4.5 kHz). The gain is 4 records of 40, one bearing, one rig; UORED loses found records on the tune part (14 → 8 of 24). Leave one data set out picks a different criterion with Paderborn left out (72 (72) of 80 found, 0 of 40 false). Run-time cost zero, learning about 12 s of computing once (21 bands × 0.59 s, *assumed* 55 ms envelope time per signal second). **Try on machine data** as an installation setting; do not make it automatic.

## 6. Harmonic-sum scores (drop)

Family per component: outer race 3 harmonics; inner race 2 harmonics with ±1 shaft sidebands; rolling element 4 harmonics with ± cage sidebands; cage 3 harmonics. Score: mean contrast in dB, power mean, or count of lines ≥ 10 dB; thresholds scanned on the tune part (`features_harmonic_tune.csv`). Two uses: "or" (a second way to become a suspect, ownership still by package R) and "and" (a suspect needs the family too). Run on the spectrum with the envelope average removed.

| Variant (frozen on tune) | Tune, against package R on the same spectrum | Test | Simulated regression cache |
| --- | --- | --- | --- |
| or, all components, mean ≥ 13 dB | 1 better, 6 worse | 4 better, 5 worse; Ottawa healthy 0 → 1 of 4, CWRU ball 1 → 2 | wrong per geometry 0–75 → 73–410; healthy windows with a suspect 0 → up to 72 |
| and, rolling element and cage, power ≥ 14 dB | 2 better, 1 worse | 1 better, 2 worse | missed up in every geometry with a ball case (e.g. 12 balls at 15°: 60 → 115) |
| and, every component, power ≥ 14 dB | 2 better, 2 worse | 1 better, 2 worse | the same |

Leave one data set out for the threshold: no gain on any data set; with Paderborn left out the "and" threshold fitted elsewhere finds 29 of 80 (package R 74). The single line with the larger of 1× and 2× for the rolling element is as good as any sum tried. The weak ball and cage records have no harmonic family that a sum could collect (section 7).

## 7. Rolling element and cage

**What was tried** (tune part, `features_ballcage_tune.csv`): 12 line families on 4 spectra (2–4 kHz with and without the envelope average, 0.5–4.9 kHz, 0.5–1.5 kHz) and 2 on the raw order spectrum: BSF and 2×BSF lines, BSF harmonics 1–4, 2×BSF and 4×BSF with cage sidebands, BSF ± FTF, FTF line and harmonics, shaft ± FTF, BPFO ± FTF, FTF in the raw spectrum. Measure: area under the ROC curve of faulty against healthy records of the same data set.

| Data set, fault | Records | Package R score | Best on tune | The features named on tune, on the test part |
| --- | --- | --- | --- | --- |
| UORED ball | tune 6 against 12 healthy; test 4 against 8 | AUC 0.40 tune, 0.25 test (healthy scores higher: median 20 against 19 dB) | BSF ± FTF: 0.74–0.78, medians 13–14 against 10 dB | BSF ± FTF 0.72 (2–4 kHz) and 0.81 (0.5–4.9 kHz), medians 12 against 9 dB |
| Ottawa ball | tune 7 against 8; test 4 against 4 | 0.61, 0.62 | shaft ± FTF in 0.5–1.5 kHz 0.84; BSF harmonics 1–4 0.82, medians 8.4 against 7.5 dB | BSF harmonics 1–4 0.75; BSF ± FTF 0.50 |
| CWRU ball | test only, 2 against 1 | 1.00 | — | BSF ± FTF 1.00 (2–4 kHz), 0.00 (0.5–4.9 kHz) |
| UORED cage | tune 6 against 12; test 4 against 8 | 0.32, 0.34 | BSF line in 0.5–1.5 kHz: 0.60 | FTF line 0.50, FTF harmonics 0.47, FTF in the raw spectrum 0.38 |

- **Nothing works robustly.** The only repeatable hint is the BSF ± FTF pair on UORED ball faults (0.74 tune, 0.72–0.81 test), with 6 and 4 faulty records, differences of 3 dB around the 10 dB evidence level, and no support on Ottawa (0.50). With 50 candidates and 6 records, 0.78 on the tune part is what chance offers. On Ottawa every ball feature is lower on ball faults than on race faults (AUC 0.01–0.2 against races): the features measure "something is modulated", not the rolling element.
- **Cage:** no feature separates the UORED cage records from their healthy records in any band or in the raw spectrum (at or below 0.60 tune, 0.50 test).
- **Policy (adopt as reporting policy):** `indicators_variant(..., low_confidence=("BSF", "FTF"))`. Rolling element and cage keep `score_db`; `suspect` is always false, `confidence` is capped at 0.25 and a new field `noted` is true where package R would have raised the suspect. The node reports "rolling element or cage noted, low confidence" and raises no alarm from them alone; a race suspect is unaffected. Ownership rules run unchanged before the policy.

| Test group | Baseline | Policy alone | Policy with the envelope average removed |
| --- | --- | --- | --- |
| Healthy false: CWRU / Ottawa / UORED / Paderborn | 1/1, 0/4, 8/8, 18/40 | 1/1, 0/4, 7/8, 0/40 | 1/1, 0/4, 7/8, 0/40 |
| Race faults found (alone): CWRU 5 | 5 (0) | 5 (3) | 5 (3) |
| Ottawa inner 4 | 4 (2) | 4 (4) | 4 (4) |
| UORED inner + outer 8 | 8 (0) | 8 (2) | 8 (2) |
| Paderborn inner 40 | 34 (30) | 34 (30) | 35 (35) |
| Ball faults found: CWRU 2, Ottawa 4, UORED 4 | 1, 0, 2 | 0, 0, 0 (noted) | 0, 0, 0 (noted) |
| paired better / worse of 172 | — | 26 / 3 | 31 / 3 |

  The 3 worse records are the 3 ball faults that package R found (1 CWRU, 2 UORED); they are still listed as noted. Tune part: 43 better, 5 worse of 196 with the envelope average. Simulation: on the regression cache the race and healthy cases go from 310 to 88 wrong windows with no extra miss (12 balls at 15°: 141 → 0); every simulated ball and cage fault (414 windows of the reduced run) becomes "noted" instead of a suspect. That is the price: the simulated ball and cage detection of package R is given up as an alarm because the real records do not support it (ball found 3 of 10 on the test part, 5 of 13 valid on the tune part; cage 0 of 10; against 61 false calls on 113 healthy records, tune and test together).

## 8. Node cost summary

Constants of `order_analysis/budget.py` (9.65 ns per tap, 81 ns per FFT point and stage, PSRAM factor 2 and 200 ns per interpolated point *assumed*); baseline 0.91 s and 604 KiB per axis at 1500 rpm and 10.65 s; 1 s of computing = 0.0195 mAh per cycle = 1,026 mAh per year at 10 min, 171 mAh at 1 h (energy model, 70.3 mA at 240 MHz).

| Option | Extra time per axis and cycle | Extra memory | Battery | Fits 2 s per cycle |
| --- | ---: | ---: | --- | --- |
| Envelope average removed (spectrum recipe) | below 1 ms | none | none | yes |
| Low-confidence policy | none | none | none | yes |
| Band per installation | none; 12 s once per learning recording | none | 0.24 mAh once | yes |
| Raw synchronous average | 43 ms + 139 ms or 208 KiB | 8–32 KiB of bins | about 190 mAh per year at 10 min | yes |
| CPW, whole window | 0.72 s (0.34 s with a packed real FFT) | 1.5 MiB PSRAM (0.75 MiB) | 740 (350) mAh per year at 10 min | one axis yes (1.63 s), three no |
| CPW, 4096-point blocks | 0.41 s | none (internal 32 KiB buffer) | 420 mAh per year at 10 min | one axis yes (1.32 s) |
| Band scan per record, 21 bands | 12.3 s | none | 12,600 mAh per year at 10 min | no |
| Harmonic sums | below 1 ms | none | none | yes |

## 9. What was looked at on the test part

- All variants in `features_eval.FROZEN` (18) and `features_harmonic.FROZEN` (3) were frozen on the tune part and scored once on the test part. None was changed afterwards. With 21 variants read on the same test part, single-record differences are noise; the conclusions rest on the large effects (Paderborn healthy 18 → 0 of 40) and on agreement between tune, test and simulation.
- **Added after the test results were seen:** the block-wise CPW (block length 4096 from the firmware, nothing tuned; `features_block.py`), the second simulation on the three `whole` geometries, and the speed-path check (`features_speed.py`). Count the block CPW numbers as post-hoc.
- The ball and cage features were named on the tune part; on the test part only those 8 were read.
- CWRU has no tune part: every CWRU number is a test number of a variant frozen on the other data sets.
- Band per installation: the healthy records of CWRU and UORED are their own learning recordings (marked * above).
- The UORED speed reference is unclear (real-bearing-data.md); no variant here changes that, and its numbers say little about any of them.

## 10. Reproduce

```powershell
$py = "..\..\..\.venv\Scripts\python.exe"   # from the script folder
cd tools\research\detection_improvements
& $py -I test_features.py                                              # 20 tests, no data
& $py -I features_build.py --cache <record cache> --prove              # defaults = analysis.analyse on 368 records
& $py -I features_build.py --cache <record cache> --out <band cache>   # about 15 min, 3 workers, 800 MB outside Git
& $py -I features_grid.py --cache <record cache> --bands <band cache> --out <grid.pkl>
& $py -I features_eval.py --cache <record cache> --grid <grid.pkl> --phase tune    # then --phase test
& $py -I features_harmonic.py --cache <record cache> --bands <band cache> --phase tune   # then --phase test --simcache <simcache>
& $py -I features_sim.py --background <stage3-quiet60-20261204.xyz> --out results\features_sim.csv
& $py -I features_speed.py --cache <record cache>
& $py -I features_block.py --cache <record cache>
```

| File | Content |
| --- | --- |
| `features_tune_grid.csv` | tune objective and counts of all 212 candidates |
| `features_test.csv` | frozen variants per data set and fault type, tune and test, Wilson intervals, paired counts |
| `features_lodo.csv` | leave-one-data-set-out choices and their test scores |
| `features_records.csv` | outcome, suspects and band per record and frozen variant (for figures) |
| `features_harmonic_tune.csv`, `features_harmonic_test.csv` | harmonic-sum threshold scan and frozen variants |
| `features_ballcage_tune.csv`, `features_ballcage_test.csv` | AUC and medians of the ball and cage features |
| `features_sim.csv`, `features_sim_whole.csv`, `features_sim_block.csv` | reduced simulation per case and variant |
| `features_speed.csv`, `features_block.csv` | speed-path check, block-wise CPW |
