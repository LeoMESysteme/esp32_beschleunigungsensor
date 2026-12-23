# Speed handling: findings

[Summary of the study](../../../../docs/research/bearing-detection-improvements.md) · [Independent review](review_findings.md) · [Rules](rules_findings.md) · [Window, band, axes](window_findings.md) · [Bearing diagnosis](../../../../docs/bearing-diagnosis.md) · [Glossary](../../../../docs/glossar-fehlersuche.md)

> **Research record of 2026-12-21.** Nothing on this page is in the firmware.

| | |
| --- | --- |
| Question | How exact must the shaft speed be, can it be estimated without a sensor, and does a wrong speed explain the failures on Ottawa and UORED? |
| Data | 368 [public lab recordings](../../../../docs/research/real-bearing-data.md#1-data): CWRU, Ottawa, UORED and Paderborn (CC BY-NC) |
| Result | With whole-order removal the speed must be right to ±0.5 %. The Ottawa outer race line lies 3.4 to 6.7 % below its calculated order; 30 of 60 UORED file speeds are off by more than 3 % |
| Outcome | Speed requirement, ratio limit and the `comb_speed` check **recommended for adoption**. Mains mask, `track_speed` and a learned order correction: try on machine data. The [review](review_findings.md#7-ottawa-outer-race) limits the Ottawa result to one bearing |
| Rebuild | `speed_eval.py`, `speed_tolerance.py`, `speed_mains.py`, `speed_window.py`, each with `python -I <script> --cache <record cache>` ([all scripts](#files)) |
| Corrected 2026-12-22 | range and count of the 100 Hz line, effect of a constant speed error, level of the Ottawa sidebands |

Terms: *Tune part* and *test part* are the records used for choosing parameters and the records held out for scoring ([split](../../../../docs/research/bearing-detection-improvements.md#11-data-and-the-held-out-split)). *Found* means the damaged part is among the suspects, *alone* that it is the only suspect. *Package R* is the rule set that every variant is compared with ([rules](../../../../docs/firmware/order-analysis-design.md#39-other-geometries-and-the-package-r-rules)). An *order* is a frequency divided by the shaft speed. *Tacholess* means estimating the speed from the vibration itself.

Analyst topic `speed_`, 2026-12-21. Chain: package R of commit `a25b8c0`, 2–4 kHz band, cached records (368). Parameters were chosen on the tune part only; what was looked at on the test part is listed in section 8. Paderborn numbers are marked **Paderborn (CC BY-NC; clarify with KAt before product use)**.

## In short

| # | Finding or proposal | Test part, baseline → variant | Recommendation |
| --- | --- | --- | --- |
| 1 | **Ottawa outer race is not mislabelled.** The fault line is at 3.33–3.45 orders, 3.4–6.7 % below the kinematic 3.572 and outside the ±2.5 % window. The "inner race" line the chain reports is this carrier plus 2 shaft orders. | outer race 0/4 → 4/4 found (2 alone) when the outer race order is set to the tune median 3.400; healthy 0/4 false, inner 4/4, combined 4/4 unchanged | use the records; the ±2.5 % slip tolerance is too tight for lightly loaded bearings → **try on machine data** (order correction learned per installation) |
| 2 | **Mains-locked lines cause the Paderborn false calls**, not shaft harmonics: a line at 99.95 Hz is in 73 of the 80 healthy 900 rpm and 1500 rpm records (tune and test); at 1500 rpm it is order 4.000. Mask lines at fixed mains frequencies in Hz (`indicators_mains`). | Paderborn (CC BY-NC) healthy false 18/40 → 0/40 [0, 8.8 %]; outer 39/40 and inner 34/40 unchanged. UORED healthy 8/8 → 7/8 (noise) | **adopt** as the Hz-based replacement of the whole-order notch (mains harmonics); the mains/2 variant **try on machine data** |
| 3 | **Speed accuracy requirement.** Package R survives a constant speed error of ±2 %: race scores stay within 1.5 dB, Paderborn (CC BY-NC) inner found stays at 34–39 and healthy false at 13–26 of 40; UORED inner drops to 1 of 4 at −1 %. The whole-order notch needs ±0.5 % at 97 revolutions (about ±0.2 % at 266). A drift within the window costs 1–3 dB at 0.5 %, 4–10 dB at 2 %. | see section 2 | requirement for the speed input: **±0.5 % mean, drift below 0.5 %** unless given as pulses |
| 4 | **UORED file speeds are wrong** in 30 of 60 records by more than 3 %. The shaft line is at 29.5–29.8 Hz (bearings 1–15, 20) or 19.3–19.5 Hz (bearings 16–19) whatever the file says. With the corrected speed the healthy false calls stay (8/8), and the inner race detections disappear. | healthy false 8/8 → 8/8; inner 4/4 → 0/4; outer 4/4 → 4/4; ball 2/4 → 1/4; cage 0/4 → 0/4 | UORED false calls are **not** a speed artefact; UORED inner race "found" **is** one. Do not use UORED for rule tuning without the corrected speed |
| 5 | **Speed ratio limit 2.4** comes from the 32-order angular low-pass, not from the method. 48 orders allow 3.6. | no test record is invalid; 172 of 172 unchanged. Tune: 3 invalid → 0 invalid, 193 unchanged | **adopt** (raise the cutoff only when the ratio needs it); do not shorten the window |
| 6 | **`track_speed`**: comb path plus phase of the shaft harmonics, any speed ratio. | Ottawa valid 16/20 (old `tracked`: 8/20); inner 3/4 (old 2/4, encoder 4/4), combined 2/4 (old 0/4, encoder 4/4), healthy false 0/4 | **try on machine data** as the fallback without a speed sensor; replaces `tacholess.tracked` |
| 7 | **`comb_speed`**: nominal ±3 %, bearing-free shaft orders, mains masked, validity test. | CWRU 7/8 valid, largest error 0.055 %; Paderborn (CC BY-NC) 79/120 valid, largest error 0.60 %; outcomes as with the nominal speed. UORED: valid on a foreign line in 3 of 6 records whose file speed is off | **adopt as a plausibility check** ("speed confirmed" in the data quality), not as the speed source. **Drop** `tacholess.constant` and the ±5 % refinement |

Nothing here makes ball or cage faults detectable. The speed input stays mandatory.

## 1. Why the tacholess estimate fails

Evidence per record in `speed_diagnose.csv` (contrast of the lines at 1 to 4 times the reference rate in the raw and the envelope spectrum below 250 Hz, strongest line of the search range, share of the band-passed power in the shaft line, outcome of both old estimators).

| Data set (tune part unless noted) | Raw shaft line 1× / 2× / 3× over the range floor, median | Envelope 1× / 2× / 3× | Share of the band-passed power in the shaft line | `tracked()` accepted by `phase()` | `constant()` within 0.5 % |
| --- | ---: | ---: | ---: | ---: | ---: |
| CWRU faulty (test) | 39 / 33 / 29 dB | 35 / 26 / 23 dB | 0.93 | 2 of 7 | 6 of 7 |
| CWRU normal (test) | 21 / 27 / 26 dB | 10 / 16 / 9 dB | 0.43 | 0 of 1 | 1 of 1 |
| Paderborn (CC BY-NC) 1500 rpm faulty | 16–19 / 4–9 / 5–7 dB | 22 / 16 / 6–9 dB | 0.40–0.57 | 0 of 60 | 60 of 60 |
| Paderborn (CC BY-NC) 1500 rpm healthy | 4–6 / 2–4 / 3–5 dB | 10–17 / 3–9 / 1–4 dB | 0.05–0.08 | 0 of 30 | 4 of 30 |
| Paderborn (CC BY-NC) 900 rpm faulty | 8 / 2 / 1 dB | 14 / 11 / 6 dB | 0.19 | 0 of 20 | 8 of 20 |
| Paderborn (CC BY-NC) 900 rpm healthy | 2 / 4 / 1 dB | 11 / 4 / 4 dB | 0.09 | 0 of 10 | 0 of 10 |
| UORED (against the file speed) | 5 / 11–18 / 17–20 dB | 5 / 5–7 / 7 dB | 0.00 | 6 of 36 | 1 of 36 |
| Ottawa (order domain, encoder) | 31–42 dB (combined fault 17–23) | 7–24 dB | — | 21 of 40 | 0 of 40 |

Causes:

- **Paderborn (CC BY-NC):** the shaft line carries 5–8 % of the power in the 0.68–1.35 × nominal band on the healthy bearing, so the band-passed phase is noise ("Ambiguous pulse spacing" in 234 of 240 records). The strongest low-frequency lines of the damaged bearings are the fault lines themselves (KA04: 76.27 Hz = 3.052 orders, 152.55 Hz; KI18: 123.3 Hz and its shaft sidebands 73.4, 98.3, 148.3 Hz). The healthy bearing has a foreign comb at 52.5 Hz (105.2, 157.8 Hz), which `constant()` takes as 26.3 rev/s (+5 %). The records are 3.9 s long: one spectrum step is 1.0 % of 25 Hz and 1.7 % of 15 Hz.
- **UORED:** the reference is wrong, not the estimate (section 3). The strongest lines are 120 Hz (twice the 60 Hz mains, 50–81 dB over the floor), 91.4–92.0 Hz and the shaft line at 29.7 Hz.
- **Ottawa:** the shaft line is strong (31–42 dB in the order domain), and so is 2× (30–39 dB). `tracked()` refuses a range of a factor of 2 or more (25 of 60 records). Below that, 2× of the low speeds lies inside the band of the high speeds, and the phase jumps between the two lines.
- **A comb of 1× to 5× is fooled by the bearing.** On the 6203 the outer race (3.054) and inner race (4.946) orders and all their shaft sidebands lie within 0.06 of a whole order. A first comb version (orders 1–5 of the raw spectrum) returned a speed about 1 % or more off in 45 of 60 damaged 1500 rpm tune records and called it valid. `free_orders()` therefore removes every order that a race line, a rolling element line, their multiples or a shaft sideband of a race line can reach. On the 6203 only order 1 remains; on the 6205 and the ER16K orders 1–6 and 8.

### 1.1 Estimators and scores

Reference: CWRU file speed, Paderborn measured speed channel (24.993 ± 0.005 rev/s at 1500 rpm; the nominal speed is exact to 0.03 %), Ottawa encoder. UORED has no reference. "Error" is the mean speed error of the estimates the estimator called valid; "track" is the median error of the speed over 0.25 s steps.

**Constant speed, test part** (`speed_eval_summary.csv`). found / alone / wrong / missed / false / invalid.

| Data set | Speed | Estimator valid | Error median, largest | Outer | Inner | Ball | Healthy false |
| --- | --- | ---: | ---: | --- | --- | --- | ---: |
| CWRU | file (baseline) | — | — | 3/0/0/0, n=3 | 2/0/0/0, n=2 | 1/0/1/0, n=2 | 1 of 1 |
| CWRU | `tacholess.constant` 0.68–1.35 | 8/8 | 0.02 %, **20 %** | 3 | 2 | 0, 2 wrong | 1 of 1 |
| CWRU | `comb_speed` ±3 %, invalid stays invalid | 7/8 | 0.02 %, 0.055 % | 3 | 2 | 0, 1 wrong, 1 invalid | 1 of 1 |
| CWRU | `comb_speed`, nominal when invalid | 7/8 | as above | 3 | 2 | 1/0/1/0 | 1 of 1 |
| Paderborn (CC BY-NC) | nominal (baseline) | — | 0.03 % | 39/39/0/1, n=40 | 34/30/1/5, n=40 | | 18 of 40 [30.7, 60.2 %] |
| Paderborn (CC BY-NC) | `tacholess.constant` | 120/120 | 0.10–17.8 %, 32 % | 33, 7 missed | 38 | | 12 of 40 |
| Paderborn (CC BY-NC) | ±5 % refinement (old) | 120/120 | 0.10–1.5 %, 5.0 % | 35, 5 missed | 37 | | 16 of 40 |
| Paderborn (CC BY-NC) | `comb_speed`, invalid stays invalid | 79/120 | 0.03–0.10 %, 0.60 % | 31 of 31 valid | 34 of 37 valid | | 6 of 11 valid |
| Paderborn (CC BY-NC) | `comb_speed`, nominal when invalid | 79/120 | as above | 39/39/0/1 | 35/31/1/4 | | 16 of 40 [26.3, 55.4 %] |

Paired against the baseline (`comb_speed` with fallback): Paderborn (CC BY-NC) test 117 same, 3 better, 0 worse; tune 115 same, 3 better, 2 worse; CWRU 8 same. That is noise: on these data sets the nominal speed is already right. The value of `comb_speed` is the verdict, not the number: no valid estimate was more than 0.9 % off on CWRU and Paderborn (tune and test, 176 valid estimates), against errors of 5–35 % without warning from the old estimators.

**Where it fails:** on UORED the file speed is off by more than 3 % in 30 records (section 3), so the true shaft line is outside the search range. `comb_speed` then rejected 24 of them and called a foreign line valid in 6 (tune 3 of 24, test 3 of 6). With one free order (6203) the validity rests on a single line. A nominal speed that is wrong by more than the span is not reliably caught on such a geometry.

**Varying speed, Ottawa** (speed range as in `real_data.py`: 0.95 × lowest to 1.05 × highest encoder speed; `track_fixed`: 8–32 rev/s without knowledge of the profile).

| Part | Speed | Valid windows | Track error, median per fault type | Inner | Combined | Outer | Ball | Healthy false |
| --- | --- | ---: | ---: | --- | --- | --- | --- | ---: |
| test, n=4 each | encoder (baseline) | 20/20 | — | 4 found (2 alone) | 4 (4) | 0, 4 wrong | 0, 2 wrong | 0 of 4 |
| test | `tacholess.tracked` (old) | 8/20 | 0.24–0.82 % | 2 (1), 2 invalid | 0, 1 missed, 3 invalid | 0, 2 wrong | 0 | 0 of 1 valid |
| test | `track_speed` | 16/20 | 0.26–0.45 % | 3 (1), 1 invalid [43.8, 100 % of valid] | 2 (2), 2 invalid | 0, 3 wrong | 0, 3 wrong | 0 of 4 [0, 49 %] |
| test | `track_speed`, 8–32 rev/s | 15/20 | 0.27–0.43 % | 3 (1), 1 invalid | 2 (2), 2 invalid | 0, 3 wrong | 0, 2 wrong, 1 invalid | 0 of 4 |
| tune, n=8 each | encoder (baseline) | 37/40 | — | 8 (5) | 8 (8) | 0, 6 wrong | 0, 1 wrong | 1 of 8 |
| tune | `tacholess.tracked` (old) | 21/40 | 0.28–0.76 % | 2 (2) | 1 (1) | 0, 6 wrong | 0, 2 wrong | 0 of 5 valid |
| tune | `track_speed` | 33/40 | 0.30–0.44 % | 7 (6) | 6 (6) | 0, 5 wrong | 0, 4 wrong | 0 of 7 valid |

Paired against the encoder: test 16 same, 4 worse (the 4 invalid); tune 32 same, 3 better, 5 worse. `track_speed` doubles the valid windows of the old tracker and finds what the encoder finds in the windows it accepts, but it loses 20 % of the windows and its speed has 0.3–0.5 % of ripple. With 4 records per cell the intervals are wide; inner race 3/4 against 4/4 is within noise.

**Limits of `track_speed`:** on the 8 constant-speed CWRU files with the wide range it lost 2 files and locked onto 0.80 × the speed in one (a comb at 4/5 of the shaft rate), which it called valid. Use `comb_speed` when the speed is steady. Two passes of phase refinement made it worse and were removed (`passes=1`).

**Leave one data set out:** the comb parameters (span 3 %, line 12 dB, rival 0.8, raw plus envelope) were chosen on the Paderborn tune part alone; CWRU and UORED are therefore cross-data-set results (CWRU: 7 of 8 valid, error up to 0.055 %; UORED: the failure above). The tracker settings (1 s frames, 4 orders, demodulation filter) were chosen on the Ottawa tune part; no other set has a varying speed, so there is no cross-data-set score for it.

**Simulated regression:** the estimators do not touch the rules, so `sim_cache` does not apply. They were not run on simulated signals in this study; `test_speed.py` covers synthetic tones, sweeps and impacts only.

## 2. Speed tolerance

`speed_tolerance.py`: every record again with the main speed path multiplied by 1 + e, and with a linear drift of the error across the window (d = total change). Found (faulty) or false calls (healthy); `speed_tolerance_summary.csv` has all columns, the tune part and the intervals.

**Test part, package R:**

| Group (n) | −2 % | −1 % | −0.5 % | 0 | +0.5 % | +1 % | +2 % | drift 0.5 % | drift 1 % | drift 2 % | drift 4 % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CWRU outer (3) / inner (2) | 3 / 2 | 3 / 2 | 3 / 2 | 3 / 2 | 3 / 2 | 3 / 2 | 3 / 2 | 3 / 2 | 3 / 2 | 3 / 2 | 3 / 2 |
| Ottawa inner (4) / combined (4) | 4 / 4 | 4 / 4 | 4 / 4 | 4 / 4 | 4 / 4 | 4 / 4 | 4 / 4 | 4 / 4 | 4 / 4 | 4 / 4 | 4 / 4 |
| Paderborn (CC BY-NC) outer (40) | 39 | 39 | 39 | 39 | 39 | 39 | 39 | 39 | 39 | 39 | 37 |
| Paderborn (CC BY-NC) inner (40) | 37 | 39 | 39 | 34 | 39 | 35 | 37 | 34 | 34 | 33 | 29 |
| Paderborn (CC BY-NC) healthy false (40) | 13 | 15 | 17 | 18 | 20 | 19 | 26 | 15 | 12 | 3 | 0 |
| UORED outer (4) / inner (4) | 4 / 4 | 4 / 1 | 4 / 3 | 4 / 4 | 4 / 4 | 4 / 4 | 4 / 4 | 4 / 4 | 4 / 3 | 4 / 3 | 4 / 2 |
| UORED healthy false (8) | 7 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 5 |

Median score of the damaged part (test): flat within 1.5 dB from −2 % to +2 % for the race faults that are found (CWRU ball: 4 dB lower at −2 %). With drift: CWRU outer 51.5 → 49.8 / 46.1 / 41.5 / 35.4 dB at 0.5 / 1 / 2 / 4 %; Paderborn (CC BY-NC) inner 27.6 → 27.1 / 26.4 / 24.3 / 22.0 dB; UORED outer 41.3 → 40.2 / 37.6 / 34.0 / 30.0 dB.

**Test part, with the whole-order notch prototype** (Paderborn, CC BY-NC):

| | −2 % | −1 % | −0.5 % | 0 | +0.5 % | +1 % | +2 % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| healthy false (40) | 13 | 15 | 0 | 0 | 2 | 19 | 26 |
| inner alone (40) | 5 | 9 | 39 | 34 | 39 | 35 | 7 |
| outer alone (40) | 39 | 39 | 39 | 39 | 39 | 30 | 13 |

- **Package R alone tolerates ±2 % of constant error:** a constant error only shifts the order axis inside the ±2.5 % window. Fluctuations of 34 to 39 on the Paderborn inner ring are the 900 rpm records around the 16 dB threshold, not a trend.
- **The notch needs ±0.5 %** at 97 revolutions; beyond that the false calls return and at ±2 % it masks the fault lines. Its window is 2/rev orders, so the requirement scales to about ±0.2 % at the 266 revolutions of a 10.65 s window at 1500 rpm. A Hz-based mask (section 5) has no such requirement.
- **Drift** is what hurts: 0.5 % costs 1–3 dB, 2 % costs 4–10 dB. A steady speed estimate is only good enough when the speed changes by less than about 0.5 % within the window; otherwise pulses are needed.
- **The Paderborn false calls do not react to a constant error** (13–26 of 40 at every value) but vanish with drift (3 at 2 %, 0 at 4 %). That is the signature of a line at a fixed frequency in Hz (section 5).
- **UORED false calls and misses do not react to ±2 %** (7–8 of 8). The real UORED speed errors are larger (section 3).

## 3. UORED speed

Evidence from the tune bearings first (`speed_diagnose.csv`, spectra in Hz), then confirmed on the test bearings with the frozen search (`wide_raw` in `speed_eval.csv`: raw comb of orders 1–5 between 15 and 40 Hz, no nominal speed, no labels).

- **The file speed is not the shaft speed.** File values spread from 28.3 to 36.5 rev/s. The shaft line is at 29.43–29.77 Hz in every record of bearings 1–15 and 20 (tune 27 records, test 21), and at 18.8–19.5 Hz in bearings 16–19 (tune: C_17, C_18, H_16–H_18; test: C_19, H_19). Two tune records (C_16) have no shaft line; the search returned 39.3 Hz there, which is their supply frequency (see below). 30 of 60 records are more than 3 % off the file speed.
- **29.7 Hz is a four-pole induction motor on 60 Hz mains** (synchronous 30 rev/s, slip 0.9 %). Next to its harmonics the records show lines locked to the mains: 60, 90.2, 120, 149.7, 179.5 Hz, that is at orders 2.02, 3.03, 4.04, 5.04, 6.04. On the 6203 they lie inside the windows of the rolling element, the outer race, twice the rolling element and the inner race, and 0.02–0.05 orders off the whole orders, outside the whole-order notch.
- **Bearings 16–19 ran at 19.5 rev/s** on the loader's time base: the line at twice the supply frequency is at 78.6 Hz instead of 120 Hz in H_17 and H_18 (66 dB), and the shaft comb is at 19.3–19.5 Hz with up to ten harmonics. Either the drive ran at 39.3 Hz or these files have another sample rate than the 42 kHz the loader assumes; the ratio 0.655 fits both. The file says 1780–1800 rpm. With the file speed nothing in these records is at the right order.
- **The assumed 6203 orders are not exact either.** Ball fault records B_11 and B_12 have a cage comb at 11.44–11.49 Hz = 0.3867 × 29.7 (nominal 0.382). The outer race line of bearing 6 is at 92.47 Hz = 3.110 orders, and a line at 91.4–92.0 Hz = 3.08–3.09 orders is in most healthy records of bearings 1–13 (40–54 dB in the raw spectrum). A contact angle of about 15° gives 0.386 and 3.09. Bearing 7 has its outer race line at 88.9 Hz = 8 × its cage line 11.11 Hz = 2.99 orders, so not all bearings have the same geometry.

**Outcome with the corrected speed** (package R, same records; found / alone / wrong / missed, healthy: false):

| Fault type | Tune, file speed | Tune, corrected | Test, file speed | Test, corrected |
| --- | --- | --- | --- | --- |
| healthy false | 11 of 12 | 12 of 12 | 8 of 8 [67.6, 100 %] | 8 of 8 [67.6, 100 %] |
| inner | 6 / 0 / 0 / 0 | 1 / 1 / 2 / 3 | 4 / 0 / 0 / 0 | 0 / 0 / 2 / 2 |
| outer | 3 / 2 / 0 / 3 | 4 / 2 / 2 / 0 | 4 / 0 / 0 / 0 | 4 / 0 / 0 / 0 |
| ball | 5 / 1 / 1 / 0 | 6 / 1 / 0 / 0 | 2 / 1 / 1 / 1 | 1 / 0 / 2 / 1 |
| cage | 0 / 0 / 3 / 3 | 0 / 0 / 3 / 3 | 0 / 0 / 1 / 3 | 0 / 0 / 2 / 2 |

Paired: tune 22 same, 4 better, 10 worse; test 19 same, 5 worse.

- **The false calls are not a speed artefact.** They stay at 20 of 20 with the right speed. Their sources are the mains-locked lines, the line at 3.08–3.09 orders (a bearing-like line already present in the "healthy" stage) and cage-rate combs in healthy records (H_12, H_6: 11.43 Hz comb at 21–25 dB).
- **The inner race detections are a speed artefact.** The inner race records carry a strong comb of shaft harmonics (I_1: 29.57, 59.1, 88.7, 118.3, 147.8, 177.4 Hz) and no clear line at the inner race order. With a file speed 1–2.5 % off, the fifth shaft harmonic is not on a whole order, the shaft comb rule does not own it, and it scores as the inner race (window 4.82–5.07). With the right speed the shaft comb owns it. The baseline "10 of 10, never alone, strongest in 1 of 10" fits this.
- **Outer race** gains bearing 7 (both records found alone) and loses bearing 8 (wrong part); **cage** stays at 0.
- **Is the correction legitimate on a node?** As a data set repair, yes: it uses no label, only the strongest shaft comb in 15–40 Hz. As a node function, no: a node has a configured nominal speed, and `comb_speed` around a nominal that is 35 % off cannot find the shaft; it must reject the window instead, which it did in 24 of 30 such records. The right product reaction to these records is "speed not confirmed", not a corrected diagnosis.

## 4. Ottawa outer race

`speed_ottawa_outer.py` (original 200 kHz data, eight envelope bands from 0.1 to 90 kHz, encoder with all 1024 edges) and `speed_ottawa_slip.py` (cached 2–4 kHz spectra, all 60 records).

| Records | Strongest families in the envelope order spectrum | Sidebands | Shaft lines |
| --- | --- | --- | --- |
| O-* (10 valid of 12) | carrier at **3.332–3.453** (22–27 dB), its double (15–24 dB), in every band up to 4 kHz | **±2 orders** at 16–24 dB (1.33–1.45 and 5.34–5.45); ±1 absent (−5 to 9 dB) | 2× strongest (23–30 dB), 1× weak |
| I-* (12) | 5.404–5.443 (26–34 dB) and 10.88, in every band up to 64 kHz | **±1 order** at 12–21 dB in 2–4 kHz, up to 27 dB above 4 kHz; ±2 at 17–33 dB | 1×, 2×, 3× at 18–28 dB |
| C-* (combined, 12) | 5.42–5.48 (21–29 dB) and 3.43–3.47; in C-A-1 above 4 kHz also 3.57 (26–31 dB) | ±2 | 2×, 3× |
| H-* | nothing above 18 dB at either order | | 1×, 2× |

- **The inner race line of the O records is the carrier plus 2.** In all 10 valid records the difference between the line near 5.4 and the carrier is 2.00 ± 0.01 (5.336 − 3.332, 5.388 − 3.388, 5.412 − 3.412 …). It has no ±1 sidebands and a weak double (6–14 dB), unlike the I records.
- **The carrier is 3.4–6.7 % below the kinematic outer race order 3.572** and differs between profiles (A 3.33–3.39, C 3.37–3.42, B and D 3.45). The window of the chain ends at 3.483. A geometry error would be constant; a value that moves with the speed profile points to **cage slip** in a lightly loaded bearing. A different bearing size for the outer race specimen cannot be ruled out from the data.
- **Stationary defect:** no once-per-revolution modulation, which a rotating (inner) race would show as in the I records. The 2× modulation is a property of the rig: 2× is a strong envelope shaft line in the healthy records too (17–21 dB in the two looked at).
- **Not a label swap, not the encoder:** O and I records do not look alike, and the shaft lines sit at 1.00 and 2.00 in every record.
- **Other bands do not help:** no band up to 64 kHz shows a line at 3.572 in the O records (4–14 dB).
- **Check:** with the outer race order set to the tune median of the carrier (3.400, cage order scaled with it; trials 1–2) the test trial 3 gives outer race **4 of 4 found (2 alone, 2 with the inner race)** against 0 of 4, healthy 0 of 4 false, inner race 4 of 4, combined 4 of 4 as before; tune 6 of 6 valid records found alone, healthy 1 of 8 as before.
- **Data paper:** not read. The PMC copy (PMC6249544) answers automated requests with a challenge page and ScienceDirect with 403; Europe PMC gave the abstract only. The Mendeley page confirms 200 kHz, 10 s, channel 1 accelerometer, channel 2 encoder with 1024 cycles per revolution, and the five health states. The ER16K orders 3.57 and 5.43 remain from the catalogue dimensions.

**Confidence:** high that the O records hold a periodic impact source at 3.33–3.45 orders with harmonics and 2× modulation, and that the reported inner race line is its sideband. Medium that the cause is cage slip rather than another bearing size. **Meaning:** the records are usable as outer race faults. They show that ±2.5 % is too tight for a bearing with little radial load, and that a race line can sit on a shaft sideband of the other race without any geometry warning (5.43 − 3.57 = 1.86, but 5.43 − 3.43 = 2.00). Widening the window globally is a rules question; a learned order per installation is the safer form.

## 5. Mains-locked lines (found during the speed diagnosis)

`speed_fixed_lines.csv`: in the envelope spectrum in Hz, 73 of the 80 healthy Paderborn records (CC BY-NC) have a line of 12 dB or more at **99.85–100.01 Hz** (median 99.95 Hz): at 900 rpm 20 of 20 (where it is order 6.66 and harms nothing), at 1500 rpm 53 of 60 (where it is order 4.000 inside the window of twice the rolling element order 3.993). It is twice the 50 Hz mains, not a shaft harmonic. The whole-order notch removes it only because 1500 rpm happens to be mains-synchronous.

`indicators_mains()` leaves the bins within 0.35 Hz (at least 1.5 spectrum steps) of k × mains / divisor out of the line search of every component; floor and pattern rules see the unmasked spectrum. Divisor 1 masks mains harmonics; divisor 2 also the synchronous speed of a four-pole motor and its harmonics. Not applied when the speed changes by more than 5 % within the window.

| Test part | Package R | Mains harmonics (divisor 1) | Mains / 2 (divisor 2) | Whole-order notch |
| --- | --- | --- | --- | --- |
| Paderborn (CC BY-NC) healthy false, n=40 | 18 [30.7, 60.2 %] | **0 [0, 8.8 %]** | 0 | 0 |
| Paderborn (CC BY-NC) inner found / alone | 34 / 30 | 34 / 30 | 34 / 34 | 34 / 34 |
| Paderborn (CC BY-NC) outer found / alone | 39 / 39 | 39 / 39 | 39 / 39 | 39 / 39 |
| UORED healthy false, n=8 | 8 | 7 | 6 [40.9, 92.9 %] | 8 |
| UORED inner / outer / ball / cage found | 4 / 4 / 2 / 0 | 4 / 4 / 2 / 0 | 4 / 4 / 2 / 0 | 4 / 4 / 2 / 0 |
| CWRU, Ottawa | unchanged | unchanged | unchanged | unchanged |
| paired against package R | | 19 better, 0 worse | 24 better, 0 worse | 22 better, 0 worse |

Tune part: Paderborn (CC BY-NC) healthy 22 → 0 → 0, inner alone 31 → 31 → 40, outer 40 → 40 → 40; UORED healthy 11 → 11 → 11 of 12; paired 22 better and 0 worse (divisor 1), 31 better and 0 worse (divisor 2).

**Simulated regression** (`sim_cache`, worst case: the mask placed as for a machine at exactly 25 rev/s on 50 Hz mains, so that it sits on every second or every whole order; the simulated windows contain no mains line):

| Set, geometry | Wrong, R → divisor 1 → divisor 2 | Missed, R → divisor 1 → divisor 2 | Healthy with a suspect |
| --- | --- | --- | --- |
| confirm 6203-like | 29 → 23 → 13 | 81 → 114 → 137 | 0 → 0 → 0 |
| confirm 6309-like | 49 → 27 → 17 | 86 → 103 → 133 | 0 → 0 → 0 |
| confirm 12 balls at 15° | 71 → 5 → 5 | 60 → 73 → 73 | 0 |
| confirm inner = outer + 2 | 2 → 2 → 2 | 9 → 33 → 33 | 0 |
| confirm inner = outer + 1 | 11 → 18 → 18 | 9 → 10 → 10 | 0 |
| confirm default, 6205-like, 13 balls | unchanged at divisor 1 | unchanged at divisor 1 | 0 |
| fresh 6203-like | 42 → 24 → 12 | 79 → 93 → 140 | 0 |
| fresh 6309-like | 42 → 26 → 16 | 84 → 89 → 143 | 0 |
| fresh 12 balls at 15° | 75 → 20 → 20 | 70 → 105 → 105 | 0 |
| fresh inner = outer + 1 / + 2 | 8 → 18 → 18 / 3 → 1 → 1 | 7 → 16 → 16 / 12 → 27 → 27 | 0 |

- No healthy window gains a suspect and wrong parts mostly fall, but faults whose line lies on a masked order are missed. That is the price of any mask and it only applies where a bearing order times the running speed lands within 0.35 Hz of a mains line; a configuration check can list those speeds per geometry. Away from mains-synchronous speeds the mask removes 0.7 Hz per 50 or 100 Hz and costs nothing.
- A first version that zeroed the bins before the pattern rules gave 36 healthy false calls per whole-order geometry in simulation (the shaft comb lost its lines). The pattern rules must see the unmasked spectrum.
- The 100 Hz line was first seen in tune records (K001 measurements 4 and 5) and the UORED lines in tune bearings; the mask has no fitted parameter except the half width 0.35 Hz, set from the mains tolerance and the 0.1 Hz spectrum step, not from results. The Paderborn test result is therefore a held-out confirmation; the notch comparison in the doc was not.
- UORED is not cured (6–7 of 8 still false): its other sources remain (section 3).

## 6. Speed ratio limit

`analyse()` low-passes the envelope at 32 × the lowest speed before the angular sampling and rejects a window when 12 orders at the highest speed exceed 90 % of that: ratio 0.9 × 32 / 12 = **2.4**. With 128 points per revolution the first alias into the 12 scored orders comes from order 116 at the lowest speed; the 8th-order filter, applied forward and backward, is more than 100 dB down there even with the cutoff at 48 orders, which allows a ratio of **3.6**. `analyse_wide(cutoff_orders=48)`; the default 32 reproduces `analyse()` exactly (unit test).

| Variant (`speed_window_summary.csv`) | Tune: paired against the full window | Test: paired |
| --- | --- | --- |
| cutoff 48 for every record | 193 same, 3 better (the 3 invalid profile B records, ratio 2.41–2.50, now valid), 0 worse | 172 same |
| steadiest 5 s only when the full window is invalid | 193 same, 3 better, 0 worse | 172 same |
| steadiest 5 s always | 184 same, 8 better, 4 worse | 168 same, 2 better, 2 worse (UORED ball 2 → 1, inner 4 → 3 found; Ottawa outer 0 → 1) |
| steadiest 7 s always | 186 same, 7 better, 3 worse | 170 same, 1 better, 1 worse |

- The test part has no invalid record, so nothing can be recovered there; the test result is "no harm". The three recovered tune records are two outer race and one ball record and come out as wrong part, like the other records of these faults (sections 4 and 1).
- A shorter window by default costs detections at constant speed (UORED tune: ball 5 → 3, outer 3 → 2, inner 6 → 5 found). Keep the full window.
- Proposal: keep the cutoff at 32 and raise it to 48 only when the ratio is above 2.4. No window that is valid today changes. With the 64 points per revolution of the node estimate (budget.py) order 52 at the lowest speed folds onto order 12. A filter at 32 orders is 34 dB down there per pass, one at 48 orders only 7 dB. **At 64 points per revolution the cutoff must stay at 32** (`analyse_wide` refuses a higher one); the wider limit needs 128 points per revolution for such windows, with an FFT twice as long for them.

## 7. Node cost

Constants of `order_analysis/budget.py` (9.65 ns per filter tap, 81 ns per FFT point and stage, both measured) and the energy model `interval_energy/budget.py` (tuned LoRa scenario, 7 Ah: 406 days at a 600 s interval, 1332 days at 3600 s, 2.41 s of computing per cycle). Assumed values are marked.

| Function | Extra work per axis and cycle (10.65 s) | Time | Memory | Battery, 600 s / 3600 s interval |
| --- | --- | ---: | ---: | ---: |
| `comb_speed` | decimate the raw signal to 500 Hz (128 taps, assumed) 6.6 ms; envelope from the stored 2.5 kHz stream to 500 Hz (64 taps, assumed) 3.3 ms; two 8192-point FFTs 17 ms; running median and comb scan (assumed 5 ms) | **≈ 30 ms** (+3 % of 0.91 s) | 64 KiB FFT buffer, reusable | −0.6 % (404 d) / −0.3 % |
| `track_speed` | the same decimation; 97 frames of 512 points 36 ms; path search (assumed 20 ns per cell) 6 ms; phase of two harmonics with a 501-tap filter, both directions, 103 ms | **≈ 150 ms** as written, about 55 ms when the mixed signal is decimated to 50 Hz first (assumed) | 78 KiB score table and 39 KiB path table (PSRAM) | −2.8 % (395 d) / −1.7 % |
| `indicators_mains` | a few hundred bins set aside | < 0.1 ms | none | none |
| cutoff 48 when needed | none at 128 points per revolution; a node that runs 64 points needs 128 for the affected windows, which doubles the FFT of those windows (not estimated) | 0 | 0 | none |

The prototype pads the spectrum 8 times (65 536 points); the node figure assumes an 8192-point FFT with peak interpolation instead. That equivalence is assumed, not measured. All variants stay inside the 2 s allowance and above 365 days.

## 8. What was looked at on the test part

- **Tolerance study, window study, Ottawa carrier table, fixed-line table:** run on all records at once; they have no fitted parameter. The Ottawa order 3.400 is the tune median; the test score was computed once.
- **`comb_speed` validity rule was changed after the first test run.** The synthetic tests (written after that run) showed that a strong clean line was called "ambiguous", because its skirt reaches the 25 dB clip level too, and that the clip created ties. The rival is now measured on the unclipped score outside the main lobe, and ties are broken by the unclipped score. CWRU and Paderborn results did not change (identical counts and errors). UORED changed: more inner race records valid (tune 1 → 6, test 0 → 4 of the inner race records), wrong-valid count 3 of 24 (tune) and 3 of 6 (test) in both runs. Count the UORED numbers of `comb_speed` as tuned-on-test in this sense.
- **UORED wide search:** the rule (raw comb, 15–40 Hz) was fixed on the tune bearings; the test bearings then showed the same two speeds.
- **CWRU** was used for scoring only; its row in section 1 is descriptive.
- **Mains mask:** see section 5.

## 9. Open points

- Read the Ottawa data paper (rig, load, outer race specimen) and the UORED data paper (bearing types, drive, sample rate of bearings 16–19).
- Run `comb_speed` and `track_speed` on the simulated signals of `study.py` (shaft line 0.002–0.02 g) and on the bench recordings.
- `comb_speed` on a geometry with one free order cannot catch a nominal speed that is far off (6 wrong-valid of 30). A second, independent check (for example the cage comb against the configured cage order) is untested.
- The mains mask needs the mains frequency (50 or 60 Hz) in the configuration and a warning for speeds where a bearing order lands on a mains line.

## Files

Scripts in `tools/research/detection_improvements/`: `speed_estimate.py` (functions), `test_speed.py` (18 tests), `speed_diagnose.py`, `speed_eval.py`, `speed_tolerance.py`, `speed_ottawa_outer.py` (reads the original Ottawa files), `speed_ottawa_slip.py`, `speed_window.py`, `speed_mains.py`, `speed_fixed_lines.py`. Results in `results/`: `speed_diagnose.csv`, `speed_eval.csv`, `speed_eval_summary.csv`, `speed_tolerance.csv`, `speed_tolerance_summary.csv`, `speed_ottawa_outer.csv`, `speed_ottawa_slip.csv`, `speed_window.csv`, `speed_window_summary.csv`, `speed_mains.csv`, `speed_mains_summary.csv`, `speed_fixed_lines.csv`.
