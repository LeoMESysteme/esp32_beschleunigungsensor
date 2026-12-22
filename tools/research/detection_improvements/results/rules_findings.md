# Rule-level changes on the envelope order spectrum (prefix `rules_`)

[Summary of the study](../../../../docs/research/bearing-detection-improvements.md) · [Independent review](review_findings.md) · [Signal features](features_findings.md) · [Speed](speed_findings.md) · [Bearing diagnosis](../../../../docs/bearing-diagnosis.md) · [Glossary](../../../../docs/glossar-fehlersuche.md)

> **Research record of 2026-12-21.** Nothing on this page is in the firmware.

| | |
| --- | --- |
| Question | Can changed scoring rules on the finished spectrum remove false calls and extra suspects? |
| Data | 368 [public lab recordings](../../../../docs/research/real-bearing-data.md#1-data): CWRU, Ottawa, UORED and Paderborn (CC BY-NC); 14,196 simulated windows |
| Result | The whole-order notch cuts the Paderborn false calls from 18 to 0 of 40 and the simulated windows with a wrong part from 339 to 89 of 11,340, with 34 more missed |
| Outcome | Notch **not adopted**: the [envelope average removal](features_findings.md#2-envelope-average-removed-adopt) replaced it (same result on real data, fewer simulated misses). Mains mask: option, try on machine data. The other rules were dropped |
| Rebuild | `python -I rules_score.py --cache <record cache> --simcache <sim cache> --alt`; both caches: [summary, section 6](../../../../docs/research/bearing-detection-improvements.md#6-reproduce) |
| Corrected 2026-12-22 | low band result of the product version in section 1 |

Terms: *Tune part* and *test part* are the records used for choosing parameters and the records held out for scoring ([split](../../../../docs/research/bearing-detection-improvements.md#11-data-and-the-held-out-split)). *Found* means the damaged part is among the suspects, *alone* that it is the only suspect. *Package R* is the rule set that every variant is compared with ([rules](../../../../docs/firmware/order-analysis-design.md#39-other-geometries-and-the-package-r-rules)). The *notch* skips lines at whole multiples of the shaft speed. *BPFO* and *BPFI* are the outer and inner race orders. `confirm` and `fresh` are two simulated sets with different random seeds.

All variants are options of `rules_variant.indicators_r2()`. They work on the cached envelope order spectrum alone, so every record and every simulated window was re-scored. Numbers are from `rules_score.py` (`rules_records.csv`, `rules_per_record.csv`, `rules_sim.csv`, `rules_alt.csv`).

> Paderborn numbers are **CC BY-NC; clarify with KAt before product use**.

## In short

1. **Whole-order notch, product version: adopt.** On the test part it removes all Paderborn false calls (18 of 40 → 0 of 40) and all 4 extra suspects on the inner ring, and loses no detection. In simulation it cuts windows with a wrong component from 166 to 38 (`confirm`) and 173 to 51 (`fresh`), with 11 and 23 more missed windows of 5670. The prototype had 62 and 97 more missed.
2. **The Paderborn "line at exactly 4.000" is a 100 Hz line, not a shaft line.** At 900 rpm the healthy bearing has it at 100 Hz (order 6.67) and nothing at order 4. A mask on mains harmonics (50 Hz configured) removes the same 18 false calls at any speed. **Adopt as a configured option; try on machine data.**
3. **Shaft ± cage family rule: drop.** The frozen rule changed nothing on CWRU. The family is the fault line itself: this bearing's cage order is 0.400, so 4 − cage is the outer race order and 5 + cage the inner race order.
4. **Sideband range ±6: drop.** No change on any record or simulated window. The mirrored sideband of 2 × BPFI − 6 lies beyond the end of the spectrum (order 12).
5. **UORED healthy false calls are not explained by lines fixed in Hz.** 0 of 22 suspect lines on the tune part sit on a 60 Hz harmonic; test part 8 → 7 of 8 false, within noise.
6. **Dropped on the tune part and the simulation:** a higher threshold (18 or 20 dB), a second-harmonic requirement for races, both rolling element lines required, a one-sided sideband rule, a minor-line rule.
7. **Still open after these rules:** CWRU (1 of 1 false, no race alone), UORED (7 of 8 false), Ottawa outer race and ball, cage faults. No rule on one spectrum fixed these.

## What was scored and when

- **Split** as in `common.py`. Parameters were chosen on the tune part and on the simulated set only.
- **Frozen before the test part was scored:** notch (`exact`, snap 0.5, keep comb), shaft-cage `mirror`, mains harmonics, learned lines, sideband 6, and their combination.
- **Looked at on the test part afterwards, and counted as such:**
  - The CWRU spectra, to find out why the shaft-cage rule did nothing. The options `fold`, `one_sided` with `fold`, and `minor_ratio` were written after that look. CWRU is not a blind test for them.
  - The low-band Paderborn check (section 1). The combination with mains harmonics gave 20 of 40 inner ring records alone on the test part. The cause was a rule-order bug (the mains mask ran before the shaft comb saw the spectrum). It was fixed and confirmed on the tune part, then re-scored. The 2–4 kHz results did not change.
- **Identity:** with all options off, `indicators_r2()` equals `analysis.indicators()` on 365 of 365 cached record spectra and 14,196 of 14,196 simulated windows (0 differ), and on the example and rule-case files (`test_rules.py`).

## Baseline and recommended variant, test part

Recommended = notch (`exact`, snap 0.5, keep comb) + sideband fold + mains harmonics at constant speed (50 Hz Paderborn, 60 Hz the others). Found = damaged part among the suspects, with "alone" in brackets. Interval: 95 % Wilson, of found (faulty) or false (healthy).

| Data set | Type | n | Found (alone) | Wrong | Missed | False | Rate [95 % CI] before → after |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| CWRU | outer | 3 | 3 (0) → 3 (0) | 0 → 0 | 0 → 0 | | 100 [44, 100] → same |
| CWRU | inner | 2 | 2 (0) → 2 (0) | 0 → 0 | 0 → 0 | | 100 [34, 100] → same |
| CWRU | ball | 2 | 1 (0) → 1 (0) | 1 → 1 | 0 → 0 | | 50 [10, 91] → same |
| CWRU | healthy | 1 | | | | 1 → 1 | 100 [21, 100] → same |
| Ottawa | inner | 4 | 4 (2) → 4 (2) | 0 → 0 | 0 → 0 | | 100 [51, 100] → same |
| Ottawa | combined | 4 | 4 (4) → 4 (4) | 0 → 0 | 0 → 0 | | 100 [51, 100] → same |
| Ottawa | outer | 4 | 0 → 0 | 4 → 4 | 0 → 0 | | 0 [0, 49] → same |
| Ottawa | ball | 4 | 0 → 0 | 2 → 2 | 2 → 2 | | 0 [0, 49] → same |
| Ottawa | healthy | 4 | | | | 0 → 0 | 0 [0, 49] → same |
| UORED | inner | 4 | 4 (0) → 4 (0) | 0 → 0 | 0 → 0 | | 100 [51, 100] → same |
| UORED | outer | 4 | 4 (0) → 4 (0) | 0 → 0 | 0 → 0 | | 100 [51, 100] → same |
| UORED | ball | 4 | 2 (1) → 2 (1) | 1 → 1 | 1 → 1 | | 50 [15, 85] → same |
| UORED | cage | 4 | 0 → 0 | 1 → 1 | 3 → 3 | | 0 [0, 49] → same |
| UORED | healthy | 8 | | | | 8 → 7 | 100 [68, 100] → 88 [53, 98] |
| Paderborn (CC BY-NC) | outer | 40 | 39 (39) → 39 (39) | 0 → 0 | 1 → 1 | | 98 [87, 100] → same |
| Paderborn (CC BY-NC) | inner | 40 | 34 (30) → 34 (34) | 1 → 1 | 5 → 5 | | 85 [71, 93] → same |
| Paderborn (CC BY-NC) | healthy | 40 | | | | 18 → 0 | 45 [31, 60] → 0 [0, 9] |

- **Paired, test part:** Paderborn 22 records better, 0 worse. UORED 1 better, 0 worse. CWRU and Ottawa unchanged.
- **Tune part:** Paderborn healthy 22 → 0 of 40 false, inner ring 40 (31) → 40 (40), outer ring 40 (40) unchanged; 31 better, 0 worse. Ottawa and UORED unchanged (UORED healthy 11 of 12 false before and after).
- **The whole gain is on Paderborn.** The UORED change is one record and within noise. CWRU and Ottawa have no `whole` warning, and no mains line in a window.

## Simulated regression (recommended variant)

Windows with a wrong component / with a missed component, package R → recommended. No healthy window had a suspect in any variant (0 of 810 per set).

| Geometry | Valid | `confirm` wrong | `confirm` missed | `fresh` wrong | `fresh` missed |
| --- | ---: | --- | --- | --- | --- |
| 12 balls at 15° | 702 | 71 → 0 | 60 → 60 | 75 → 12 | 70 → 82 |
| 13 balls at 25° | 702 | 1 → 5 | 59 → 60 | 0 → 0 | 57 → 56 |
| 13 balls at 40° | 702 | 1 → 1 | 43 → 43 | 1 → 1 | 51 → 51 |
| 6203-like | 702 | 29 → 6 | 81 → 83 | 42 → 8 | 79 → 91 |
| 6205-like | 702 | 2 → 2 | 43 → 43 | 2 → 2 | 45 → 45 |
| 6309-like | 702 | 49 → 11 | 86 → 94 | 42 → 14 | 84 → 84 |
| default | 414 | 0 → 0 | 38 → 38 | 0 → 0 | 38 → 38 |
| inner = outer + 1 | 522 | 11 → 11 | 9 → 9 | 8 → 12 | 7 → 7 |
| inner = outer + 2 | 522 | 2 → 2 | 9 → 9 | 3 → 2 | 12 → 12 |
| **all** | 5670 | **166 → 38** | **428 → 439** | **173 → 51** | **443 → 466** |

- `signatures` (default bearing, 2856 windows): wrong 1 → 1, missed 198 → 198.
- **Where the extra misses are** (both sets together): two faults, outer race plus rolling element, on the three geometries with the rolling element near order 2 (23 windows); a rolling element fault alone on those geometries (13); an outer race fault at the shaft order on the 6203-like and 6309-like (8, and 4 more in the plain geometry cases). These are faults whose line sits on the whole order itself.
- **Small regressions:** 13 balls at 25° `confirm` wrong 1 → 5, inner = outer + 1 `fresh` wrong 8 → 12.

## 1. Whole-order notch, product version — adopt

**Rule** (`notch="exact", notch_snap=.5, notch_keep_comb=True`):

- Only components with a `whole` warning of `geometry_warnings()` are affected.
- First pass on the unmasked spectrum. A component that the shaft comb owns there stays with the shaft.
- For the others, the line search skips a shaft line: the largest bin within w = 2/rev of a whole order counts as a shaft line only when it lies within 0.5/rev of it (the same bin). The mask is that line as measured: the top, two bins on either side, and each skirt down to the first rise.
- The floor and all pattern rules read the unmasked spectrum.

**Parameters:** one, the snap of 0.5/rev. It is the tightest possible value (the exact bin). It was compared with 1 and 2 on the Paderborn tune part and in simulation.

| Variant | Paderborn tune, outer found | Sim `confirm` wrong / missed | Sim `fresh` wrong / missed |
| --- | ---: | --- | --- |
| package R | 40 of 40 | 166 / 428 | 173 / 443 |
| prototype (`window`, all bins within w) | 40 | 51 / 490 | 62 / 540 |
| exact, snap 0.5 | 40 | 38 / 439 | 51 / 466 |
| exact, snap 0.5, keep comb | 40 | 38 / 439 | 51 / 466 |
| exact, snap 1, keep comb | 39 | 44 / 488 | 65 / 538 |
| exact, snap 2 | 32 | not run | not run |

**Test part** (Paderborn, CC BY-NC): identical for the prototype and the product version: healthy 18 → 0 of 40 [0, 9], inner ring alone 30 → 34 of 40, outer ring 39 of 40 unchanged. With snap 1 the outer ring drops to 37 of 40 on the test part.

**Why the product version is better than the prototype:**

- **Fewer lost faults in simulation:** 11 and 23 more missed windows against 62 and 97. A fault line one bin beside the whole order is kept.
- **Measured speed** (Paderborn speed channel, test part): healthy 21 → 0 of 40, inner ring 36 (32) → 36 (36), outer ring 38 of 39 valid unchanged. The exact-bin test holds with a measured speed.
- **Low band** (0.5–1.5 kHz, test part, see the note above on when it was looked at): prototype inner ring alone 30 → 20 of 40; product version 30 → 40 of 40, healthy 30 → 1 of 40 (0 with the mains mask added).
  - The extras of the prototype are not skirts of the shaft line. They are the inner race sideband BPFI − 1 at 3.94, inside the window of twice the rolling element order. Package R never scores it, because the shaft comb owns the rolling element through its line at 2.000. The measured width alone did not help (19 of 40 alone on the tune part). Keeping the comb's ownership did (40 of 40).

**Limits:**

- **It needs the exact speed.** On UORED the notch changes nothing, tune and test.
- **A fault exactly on a whole order is lost.** On the 6203 the rolling element lines (1.997, 3.993) are 0.9 and 2 bins from orders 2 and 4 at 290 revolutions. A real rolling element line is kept only when it is at least one bin off. None of the real 6203 records has a rolling element fault with a trusted speed, so this is not tested on real data.
- **Not a blind test:** the notch idea came from the Paderborn false calls. The split into tune and test measurements gives the same result on both halves.

**Node cost:** see the last section.

## 2. Shaft ± cage family ownership — drop

**Rule tested** (`shaft_cage`): a line at k ± the measured cage line belongs to the shaft when the family is present around it. Three forms were defined before CWRU was scored: `mirror` (mirrored line and both neighbours one order away; frozen as the candidate), `three` (neighbours and the same-side lines at orders 1 to 3), `neighbours`. No new threshold: all use the package R ratio 0.5 and window w.

| Form | Tune part | Sim `confirm` wrong / missed | Sim `fresh` | CWRU (unseen) |
| --- | --- | --- | --- | --- |
| `mirror` | no change | 166 / 428 (unchanged) | 173 / 443 (unchanged) | no change |
| `three` | no change | unchanged | unchanged | no change |
| `neighbours` | no change | 170 / 433 | 178 / 448 | outer race 3 → 2 found, 1 wrong |

**Why it does nothing** (found by looking at the CWRU spectra afterwards):

- The fault lines of CWRU lie at 3.597 to 3.599 and 5.401 to 5.405, not at the nominal 3.585 and 5.415. The cage line is at 0.401 to 0.407. With a cage order of 0.400, **4 − cage is the outer race order and 5 + cage is the inner race order**, exactly as in the study's default geometry.
- The "family" in the faulty files is the fault line with its shaft sidebands. A rule that gives it to the shaft takes the fault away, which `neighbours` did on one file.
- The extra suspects have other causes:
  - **Cage on the outer race files (131, 145, 235):** the sideband BPFO − 4 is below order 0 and appears mirrored at 4 − BPFO = 0.40, in the cage window.
  - **Inner race on the outer race files (131, 145):** a line 31 to 37 dB below the outer race line that still has 20 dB contrast.
  - **Rolling element on the inner race files (106, 210):** BPFI sidebands (2 × BPFI − 6, BPFI − 3) whose mirrored sideband is weaker than half the line.
  - **Normal file 98:** a lone line at 5.401 of 0.0023 g (20 dB). No family around it. No rule on one spectrum can tell it from an early inner race fault.

## 3. Lines fixed in Hz: mains harmonics and learned lines

**Rule** (`fixed_orders`): the line search of every component skips a line that sits within one bin of a given frequency, with the same measured mask as the notch. The frequencies are the mains harmonics (`mains_orders()`), or lines learned from commissioning cycles (`learn_lines()`: lines of 16 dB or more that at least half of the cycles have). Applied at constant speed only: at varying speed a line fixed in Hz is no line in the order spectrum.

**Paderborn (CC BY-NC): the false calls are a 100 Hz line.**

| Healthy K001, tune part, median contrast | 1500 rpm | 900 rpm |
| --- | ---: | ---: |
| order 4 | 17 dB (= 100 Hz) | 5 dB |
| 100 Hz | 17 dB (= order 4) | 21 dB (order 6.67) |
| 52.5 Hz | 22 to 23 dB | 30 dB |

- Lines learned from K001 at 900 rpm only (52.5, 99.8, 105.3, 157.8 Hz) remove the false calls at 1500 rpm on the other tune measurements: 12 → 0 of 20. The line is fixed in Hz.
- The damaged bearings KA04 and KI18 do not have the 100 Hz line (4 to 8 dB).
- **Test part:** mains harmonics (50 Hz): healthy 18 → 0 of 40 [0, 9], no detection lost. Learned lines (from tune measurements 1–10 of K001): the same. Neither removes the 4 extra outer race suspects on the inner ring; those are the shaft line at order 3 and need the notch.
- At 1500 rpm a 50 Hz machine has every mains harmonic on an even shaft order. Mains mask and notch cannot be told apart there.

**UORED: lines fixed in Hz explain almost nothing.**

| 22 suspect lines in 11 false healthy records, tune part | Count |
| --- | ---: |
| within 1 to 3 bins of a 60 Hz harmonic | 0 |
| within 5 bins of a 60 Hz harmonic | 1 |
| on a line that at least 3 of the other 11 healthy bearings have, within 1 bin | 4 |
| the same within 3 bins | 12 |
| on a whole multiple of the strongest line near 29.7 Hz | 5 |

- The lines recur across bearings (29.7, 59.5, 91.4, 118.8, 146.2 Hz) but move by several bins from record to record. They are tied to the true speed and slip, not to the mains.
- **Healthy false calls removed:** tune part 0 of 11 with the mains mask and 0 of 11 with lines learned from the other bearings (leave one bearing out). Test part 8 → 7 of 8 with the mains mask, 8 → 8 with learned lines.
- **True detections lost:** none on tune or test (inner 4 of 4, outer 4 of 4, ball 2 of 4 unchanged). Masking each bearing's own healthy lines in its faulty records also changed nothing on the tune part.

**Cost when a mains harmonic meets a bearing order** (simulation, worst case: a mask on every even order, as at exactly 1500 rpm with 50 Hz): missed 428 → 459 and 443 → 485 of 5670, wrong 166 → 63 and 173 → 82.

**Leave one data set out:** the mask has no fitted parameter. The mains frequency is configuration. The learning thresholds (16 dB, half of the cycles) reuse existing values and were not tuned.

**Recommendation:** adopt the mains mask as a configured option (mains frequency per installation, off by default), and try the learned list on machine data. Evidence is one rig with one healthy bearing.

## 4. Sideband range ±6 — drop

- **Tune, test, simulation:** no change in any record or window.
- **CWRU 106 is not fixed.** The rule needs the mirrored sideband 2 × BPFI + 6 = 16.8, and the spectrum ends at order 12.
- Widening the spectrum to order 17 would cost FFT range and speed range for one file.

## 5. Other ideas

| Idea | Option | Tune part | Simulation (`confirm`, `fresh` missed) | Test part | Verdict |
| --- | --- | --- | --- | --- | --- |
| Threshold 18 dB | `suspect_db=18` | Paderborn healthy 22 → 5, inner 40 → 33 found | 428 → 661, 443 → 677 | Paderborn healthy 18 → 4, inner 34 → 29 | drop |
| Threshold 20 dB | `suspect_db=20` | healthy 22 → 0, inner 40 → 30, outer 40 → 32 | 428 → 1130, 443 → 1097 | inner 34 → 29, outer 39 → 33 | drop |
| Race needs its 2× line (10 dB) | `second_db=10` | Paderborn outer 40 → 34 | 428 → 808, 443 → 809 | outer 39 → 36 | drop |
| Rolling element needs 1× and 2× (10 dB) | `ball_both_db=10` | Paderborn healthy 22 → 1, UORED ball 5 → 3 | signatures missed 198 → 906 | healthy 18 → 3 | drop |
| Sideband without mirror when the carrier is higher | `one_sided=True` | no change | 428 → 464, 443 → 477 | CWRU ball 1 more alone | drop |
| Sideband folded at order 0 (post hoc) | `fold=True` | no change | no change | removes the cage suspect on CWRU 145; outcome classes unchanged | keep, low evidence |
| Fold + one-sided (post hoc) | | no change | 428 → 464, 443 → 477 | CWRU: 5 extra suspects removed, 2 more files with the damaged part alone | try on machine data |
| Minor line below 0.1 of the largest suspect (post hoc) | `minor_ratio=.1` | no change | 428 → 565, 443 → 566 | CWRU inner 1 alone, UORED outer 2 alone | drop |

- **Sideband fold** is physics (the envelope spectrum of a real signal mirrors at 0) and changed nothing in 14,196 simulated windows or on the tune part. It is in the recommended set. Its only evidence is one CWRU file, seen before it was written.
- **A higher threshold** trades false calls for misses almost one for one on real data and costs far more in simulation.

## Combination

- **Frozen combination** (notch + shaft-cage `mirror` + sideband 6 + mains): test part exactly as the recommended variant above; simulation 38 / 439 and 51 / 466.
- **With learned lines on top:** the same on the test part.
- **Without mains:** UORED healthy stays at 8 of 8; everything else the same.
- The shaft-cage rule and sideband 6 add nothing, so the recommended set leaves them out: `rules_variant.RECOMMENDED` plus `mains_orders()` at constant speed.

## Node cost

Counted on the 6203-like simulated windows (266 revolutions, 3193 bins). Assumed: 200 ns per bin touched in PSRAM (`POINT_NS` of `order_analysis/budget.py`); the rule code itself has not been measured on the board.

| | Line searches | Bins in them | Floor medians |
| --- | ---: | ---: | ---: |
| package R | 38 | 1282 | 10 (about 800 bins each) |
| recommended, geometry with a `whole` warning | 75 | 2564 | 10, when the floors of the first pass are reused |
| recommended, no warning, no mains | 38 | 1282 | 10 |

- **CPU:** about 40 more line searches and 1300 bins, plus up to 9 masks of about 7 bins and up to 12 mains lines: about 0.3 ms per axis per cycle. If the floors are recomputed instead of reused, about 5 ms. Against 910 ms per axis per cycle this is 0.03 to 0.6 %.
- **RAM:** the mask as a list of at most 64 bin indices, and at most 16 line frequencies: under 0.5 KiB. No PSRAM.
- **Battery:** at about 21 µAh per second of computing (`interval-energy-budget.md`), 5 ms is about 0.1 µAh per cycle, under 0.2 % of a tuned 83 µAh cycle. No visible effect on the 365-day target.
- **Learning lines** is one scan of the spectrum per commissioning cycle, outside the measuring cycle.

## Recommendations

| # | Change | Recommendation | Test part, before → after | Simulation |
| ---: | --- | --- | --- | --- |
| 1 | Whole-order notch, product version | **adopt** | Paderborn (CC BY-NC) healthy false 18 → 0 of 40; inner alone 30 → 34 | wrong 166 → 38, 173 → 51; missed +11, +23 of 5670 |
| 2 | Mains harmonics mask, configured | **adopt as option, try on machine data** | Paderborn healthy 18 → 0 of 40 alone; UORED healthy 8 → 7 of 8 | worst case missed +31, +42 |
| 3 | Learned lines from commissioning | **try on machine data** | Paderborn healthy 18 → 0; UORED no effect | not applicable |
| 4 | Sideband fold at order 0 | **keep, low evidence** | one cage suspect less on CWRU | no change |
| 5 | Shaft ± cage family | **drop** | no change | no change (`neighbours`: worse) |
| 6 | Sideband range ±6 | **drop** | no change | no change |
| 7 | Threshold, harmonic support, one-sided, minor line | **drop** | see section 5 | many more missed |

## Files

- `rules_variant.py`: `indicators_r2()`, `RECOMMENDED`, `mains_orders()`, `learn_lines()`, `lines_hz()`, `measured_line()`.
- `rules_lib.py`: loading and scoring helpers. `rules_score.py`: all tables.
- `test_rules.py`: 17 unit tests on synthetic spectra, all pass (`python -I test_rules.py`).
- `results/rules_records.csv`, `rules_per_record.csv`, `rules_sim.csv`, `rules_alt.csv`.
