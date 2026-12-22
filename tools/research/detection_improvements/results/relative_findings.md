# Relative alarming: findings

[Summary of the study](../../../../docs/research/bearing-detection-improvements.md) · [Independent review](review_findings.md) · [Signal features](features_findings.md) · [Rules](rules_findings.md) · [Bearing diagnosis](../../../../docs/bearing-diagnosis.md) · [Glossary](../../../../docs/glossar-fehlersuche.md)

> **Research record of 2026-12-21.** Nothing on this page is in the firmware.

| | |
| --- | --- |
| Question | Is it better to alarm on a rise over the learned healthy level of the same bearing than on a fixed 16 dB threshold? |
| Data | 368 [public lab recordings](../../../../docs/research/real-bearing-data.md#1-data): CWRU, Ottawa, UORED and Paderborn (CC BY-NC), partly cut into 2.5 s pieces; simulated windows of nine bearing geometries |
| Result | The two-step verdict "rise and pattern" cuts the false calls from 25 to 0 of 53 healthy test cycles; 138 of 188 damaged cycles are found before and after |
| Outcome | **Try on machine data**, not adopted. This record recommends "adopt"; the [review](review_findings.md#issues-ranked) showed that the UORED and CWRU part carries no evidence and that all four Ottawa outer race alarms of the test part fall silent |
| Rebuild | `relative_features.py`, `relative_study.py`, `relative_sim.py` ([commands](#7-files)), `relative_combined.py` for section 8 |
| Corrected 2026-12-22 | section 2.1, what the rule removed |

Terms: *Tune part* and *test part* are the records used for choosing parameters and the records held out for scoring ([split](../../../../docs/research/bearing-detection-improvements.md#11-data-and-the-held-out-split)). *Found* means the damaged part is among the suspects, *alone* that it is the only suspect. *Package R* is the rule set that every variant is compared with ([rules](../../../../docs/firmware/order-analysis-design.md#39-other-geometries-and-the-package-r-rules)). *z* is the rise divided by the learned spread. *Stage A*, *stage C* and *rule B* belong to the [event detection](../../../../docs/firmware/baseline-v2-design.md).

Topic: compare each cycle with a learned healthy level of the same bearing and operating state instead of the absolute 16 dB threshold, and the two-step verdict "rise against healthy" plus "pattern".

> **Paderborn numbers are CC BY-NC 4.0 (non-commercial). Clarify with KAt before product use.** They are marked "Paderborn (CC BY-NC)" below.

## In short

- **Adopt the two-step verdict "rise and pattern".** A component is a suspect only when package R names it (16 dB, no pattern owner) **and** its line amplitude stands above its learned healthy level. On the test part it removed every false call on healthy cycles and lost no detection:
  - healthy false calls, all four data sets pooled: **25 of 53 → 0 of 53** (95 % interval 34–60 % → 0–6.8 %)
  - damaged cycles with the right part among the suspects: 138 of 188 → 138 of 188; no cycle got worse (paired: 26 better, 0 worse).
  - simulated regression: no change (wrong 166 → 165 and 173 → 172, missed and healthy unchanged).
- **The rise alone is a good "something changed" flag, but it must never name the part.** It flags 60 of 64 damaged UORED cycles where package R names the right part in 32, but it names all components at once, gave 2 of 4 false calls on Ottawa with two learning cycles, and breaks the simulated set when used as a suspect (wrong 166 → 2898).
- **The reference must belong to the same bearing position and the same speed.** A reference from 900 rpm used at 1500 rpm gave 10 of 10 false "changed" flags; a reference from other bearings of the same rig (UORED) lost most detections. Another load torque or radial force at the same speed did no harm in the Paderborn (CC BY-NC) records.
- **Learning cycles:** the two-step verdict had 0 false calls with any number from 1 to 10. The rise flag alone needs at least 5 (1 cycle: 15 % false on average, 40 % in the worst draw; 10 cycles: 0 %).
- **Node cost:** 40 bytes of NVS per operating state and axis, 72 bytes of RAM while learning, well under 1 ms of computing per cycle (assumed). No effect on the battery.
- **Limits of the evidence:** the healthy reference and the held-out healthy cycles were recorded close together in time (Paderborn: the next ten measurements; UORED and CWRU: sub-windows of one record). Drift over weeks, a remounted sensor and seasonal changes are not in these data. That is the reason for "try on machine data" on everything that depends on the threshold itself.

## 1. What was tested

Code: `relative_alarm.py` (pure functions), `relative_features.py` (one feature row per cycle), `relative_protocol.py` (who learns from whom), `relative_study.py` and `relative_report.py` (tune grid, frozen variants, tables), `relative_sim.py` (simulated regression), `test_relative.py` (24 unit tests, pass).

### 1.1 Features

All from the existing envelope order spectrum, per component (outer race, inner race, rolling element, cage):

| Feature | Meaning |
| --- | --- |
| `score_db` | the `bearing/1` score: line over the local median floor, after package R's transfers |
| `line_db` | the line amplitude itself, 20 log10(peak in g / 1 µg) |
| band level | 20 log10 of the RMS in 2–4 kHz, one value per cycle |

Rise = value − learned mean (dB), or z = rise / (max(spread, floor) × √(1 + 1/n)) with n learning cycles. The floor keeps a very steady or single-cycle reference from alarming on nothing.

### 1.2 Verdict rules

| Rule | Suspects |
| --- | --- |
| (i) absolute | package R as it is (16 dB) |
| (ii) rise only | every component that rose |
| (iii) rise and pattern | rose **and** named by package R |
| (iii-b) rise, no owner | rose and its line has no pattern owner (the relative threshold replaces 16 dB) |
| (iv) rise or high absolute | named by package R and (rose or score ≥ a higher absolute threshold) |
| (v) band level and pattern | package R's suspects, when the band level rose |
| (vi) | named by package R and (rose or band level rose) |

### 1.3 Who learns from whom

| Data set | Reference (learning cycles) | Scored cycles | What it models |
| --- | --- | --- | --- |
| Paderborn (CC BY-NC) | K001, same condition: measurements 1–5 (tune), 1–10 (test) | tune: K001 6–10, KA04 and KI18 1–10; test: all three 11–20 | same machine position, bearing replaced (a proxy, not the same bearing) |
| Ottawa | healthy bearing, same speed profile: the other tune trial (tune, 1 cycle), trials 1–2 (test) | tune: trials 1–2; test: trial 3 | as above, varying speed |
| UORED "own" | sub-windows 1–3 (2.5 s each) of the bearing's own healthy record | its 4th healthy sub-window; 4 sub-windows each of its developing and faulty record | the same bearing before its fault. **The learning cycles are not independent**: one record gives all of them |
| UORED "pop" | healthy whole records of the other tune bearings | whole records | a population reference of the rig |
| CWRU | sub-windows 1–3 of the normal file 98 | its 4th sub-window; 4 sub-windows of each faulty file | cross-dataset check only, never tuned on |

Because UORED and CWRU are scored per 2.5 s sub-window here, their baseline counts differ from the whole-record baseline of the brief (for example UORED healthy 7 of 8 here, 8 of 8 per record). Every table gives the baseline on the same cycles.

### 1.4 How the threshold was chosen

- Grid on the **tune parts** of Paderborn (CC BY-NC), Ottawa and UORED "own" only: 4 feature and mode combinations × 3 rules, plus (iv) to (vi), 806 variants (`relative_grid_tune.csv`).
- Criterion: mean over the three data sets of (found rate of damaged cycles − false rate of healthy cycles). A tie goes to the middle of the tied thresholds.
- **Frozen before any test score** (`relative_frozen.json`): feature `line_db`, mode z, threshold **2.5**, spread floor **2.0 dB**, the same threshold for both steps. It is the best of the family "rise only" and lies on the plateau of "rise and pattern". With a steady reference this is a rise of 5.2 dB (10 learning cycles) to 7.1 dB (1 cycle), close to the +6 dB warn level of the stage C health ratio.
- Tune criterion: absolute 0.20; rise only 0.83; rise and pattern 0.61.
- Nothing was changed after the test tables were seen. Two supplementary tables (section 3.6 and the Ottawa part of 3.5) were added afterwards; they use the frozen variant and tune nothing.

## 2. Main result

Counts are cycles. found = right part among the suspects (alone = only suspect), wrong = suspects without the right part, missed = no suspect, false = any suspect on a healthy cycle. Intervals are 95 % Wilson.

### 2.1 Test part

| Data set | Rule | False on healthy | Found | Alone | Wrong | Missed | Paired vs (i) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| Paderborn (CC BY-NC) | (i) absolute | 18/40 (31–60 %) | 73/80 | 69 | 1 | 6 | |
| | (ii) rise only | 0/40 (0–8.8 %) | 79/80 | 13 | 1 | 0 | 24 better, 56 worse |
| | **(iii) rise and pattern** | **0/40 (0–8.8 %)** | 73/80 | 69 | 1 | 6 | **18 better, 0 worse** |
| Ottawa | (i) absolute | 0/4 (0–49 %) | 8/16 | 6 | 6 | 2 | |
| | (ii) rise only | 2/4 (15–85 %) | 9/16 | 2 | 1 | 6 | 1 better, 6 worse |
| | **(iii) rise and pattern** | 0/4 (0–49 %) | 8/16 | 6 | 2 | 6 | 0 better, 0 worse |
| UORED own (sub-windows) | (i) absolute | 7/8 (53–98 %) | 32/64 | 15 | 5 | 27 | |
| | (ii) rise only | 0/8 (0–32 %) | 60/64 | 1 | 4 | 0 | 35 better, 14 worse |
| | **(iii) rise and pattern** | **0/8 (0–32 %)** | 32/64 | 16 | 5 | 27 | **8 better, 0 worse** |
| CWRU (sub-windows) | (i) absolute | 0/1 | 25/28 | 5 | 3 | 0 | |
| | (ii) rise only | 0/1 | 28/28 | 0 | 0 | 0 | 3 better, 5 worse |
| | **(iii) rise and pattern** | 0/1 | 25/28 | 5 | 3 | 0 | 0 better, 0 worse |

Per fault type (test part, (i) → (iii)); found/n with interval of (iii):

| Data set | Healthy false | Outer | Inner | Ball | Cage | Combined |
| --- | --- | --- | --- | --- | --- | --- |
| Paderborn (CC BY-NC) | 18/40 → 0/40 | 39/40 → 39/40 (87–100 %) | 34/40 → 34/40 (71–93 %) | | | |
| Ottawa | 0/4 → 0/4 | 0/4 → 0/4 (4 wrong → 4 missed) | 4/4 → 4/4 | 0/4 → 0/4 | | 4/4 → 4/4 |
| UORED own | 7/8 → 0/8 | 16/16 → 16/16 (alone 10 → 11) | 13/16 → 13/16 | 0/16 → 0/16 | 3/16 → 3/16 | |
| CWRU | 0/1 → 0/1 | 12/12 → 12/12 | 8/8 → 8/8 | 5/8 → 5/8 | | |

Reading:

- **(iii) only removes suspects**, so it cannot find more than package R. On these data it removed exactly the healthy false calls, four wrong-part calls on the Ottawa outer race records (their inner race line is no stronger than on the healthy bearing) and one extra suspect on a UORED outer race cycle (alone 10 → 11), and nothing else.
- **(ii) shows that the damage is visible where package R is blind**: UORED ball 16/16 and cage 12/16 against 0/16 and 3/16, CWRU ball 8/8 against 5/8. But "alone" drops to 1 of 64: on UORED the whole envelope spectrum rises with the damage (band level +2 to +38 dB on the tune part), so every component rises. This is a change alarm, not a diagnosis.
- **Ottawa healthy, (ii): 2 of 4 false** with two learning cycles under a varying speed. Within noise for n = 4, but it agrees with section 3.1: the rise flag needs more learning cycles.
- **CWRU gives no evidence on false calls** here: one held-out healthy sub-window, which the baseline does not flag either. The false call of the whole file 98 cannot be tested, because there is no second normal record at that speed.

### 2.2 Tune part (what the threshold was chosen on)

| Data set | Rule | False on healthy | Found | Alone | Wrong | Missed |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Paderborn (CC BY-NC) | (i) / (ii) / (iii) | 12/20, 0/20, 0/20 | 80/80, 80/80, 80/80 | 71, 17, 71 | 0, 0, 0 | 0, 0, 0 |
| Ottawa | (i) / (ii) / (iii) | 1/8, 0/8, 0/8 | 16/29, 17/29, 16/29 | 13, 1, 13 | 7, 3, 2 | 6, 9, 11 |
| UORED own | (i) / (ii) / (iii) | 6/12, 0/12, 0/12 | 26/96, 88/96, 26/96 | 12, 11, 12 | 15, 8, 15 | 55, 0, 55 |

### 2.3 All rule families on the test part

Each at the threshold its family got on the tune part (`relative_variants.csv` has tune and test, per fault type, with intervals and paired counts).

| Rule (frozen setting) | False: Paderborn (CC BY-NC), Ottawa, UORED own, CWRU | Found: same order | Worse than (i) |
| --- | --- | --- | --- |
| (i) absolute | 18/40, 0/4, 7/8, 0/1 | 73/80, 8/16, 32/64, 25/28 | |
| (ii) rise only, `line_db` z 2.5 **[final step 1]** | 0, 2, 0, 0 | 79, 9, 60, 28 | 56, 6, 14, 5 (extra suspects) |
| (ii) rise only, `line_db` 8 dB | 3, 1, 0, 0 | 75, 9, 59, 28 | 54, 6, 14, 5 |
| (ii) rise only, `score_db` 8 dB | 1, 0, 0, 0 | 79, 8, 29, 26 | 33, 0, 14, 1 |
| (ii) rise only, `score_db` z 2.5 | 2, 0, 0, 0 | 79, 7, 29, 27 | 46, 2, 15, 4 |
| (iii) rise and pattern, `line_db` z 2.5 **[final step 2]** | **0, 0, 0, 0** | 73, 8, 32, 25 | **0, 0, 0, 0** |
| (iii) rise and pattern, `line_db` 7 dB | 0, 0, 0, 0 | 73, 8, 32, 25 | 0, 0, 0, 0 |
| (iii) rise and pattern, `score_db` 5 dB | 0, 0, 0, 0 | 73, 8, 32, 25 | 0, 0, 0, 0 |
| (iii-b) rise, no owner, `line_db` z 2.5 | 0, 2, 0, 0 | 78, 9, 58, 28 | 48, 6, 13, 5 |
| (iii-b) rise, no owner, `score_db` 8 dB | 1, 0, 0, 0 | 78, 8, 28, 26 | 15, 0, 11, 1 |
| (iv) pattern and (rise 5 dB or score ≥ 32 dB) | 0, 0, 0, 0 | 73, 8, 32, 25 | 0, 0, 0, 0 |
| (v) band level +2 dB and pattern | 0, 0, 0, 0 | **59**, 8, 32, 25 | 14, 0, 0, 0 |
| (vi) pattern and (rise 7 dB or band level +3 dB) | 0, 0, 0, 0 | 73, 8, 32, 25 | 0, 0, 0, 0 |

- **Any "and pattern" rule with a component rise gives the same result**; the choice between `line_db` and `score_db` does not matter for (iii) on these data. `score_db` already is what the node reports, so a reference of `score_db` alone (20 bytes) would do for step 2. `line_db` is the better change flag (step 1): UORED 60/64 against 29/64.
- **(v) fails where the damaged bearing is quieter than the reference**: at 900 rpm the Paderborn (CC BY-NC) bearings with damage have a band level 1 to 4 dB **below** K001 (3 to 5 dB above it at 1500 rpm). The band level alone is no gate.
- **(iv)** adds nothing: no healthy record reaches 32 dB, and no damaged record needs the override.

### 2.4 Population reference (UORED "pop")

| Rule | False on healthy (test) | Found (test) |
| --- | ---: | ---: |
| (i) absolute | 8/8 | 10/16 |
| (ii) rise only [final] | 0/8 | 3/16 |
| (iii) rise and pattern [final] | 0/8 | 3/16 |
| (iii) `score_db` 5 dB | 8/8 | 8/16 |

The healthy bearings of the rig differ by −20 to +21 dB in band level (tune part). The spread of such a reference is so wide that nothing rises above it; with `score_db` the false calls stay. **A reference from other bearings does not work. Drop.**

### 2.5 Leave one data set out

Threshold fitted on the tune parts of the other data sets, scored on the test part of the held-out one (`relative_lodo.csv`). CWRU has no tune part: its row is the main fit.

| Held out | Family | Fitted setting | False | Found | Alone | Wrong | Missed |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Paderborn (CC BY-NC) | rise only, `line_db` z | 2.5, floor 2.0 | 0/40 | 79/80 | 13 | 1 | 0 |
| | rise and pattern, `line_db` z | **6.5, floor 1.5** | 0/40 | **59/80** | 59 | 1 | 20 |
| | rise and pattern, `score_db` dB | 5 dB | 0/40 | 73/80 | 69 | 1 | 6 |
| Ottawa | rise only, `line_db` z | 2.0, floor 2.0 | 2/4 | 9/16 | 2 | 2 | 5 |
| | rise and pattern, `line_db` z | 1.0, floor 2.0 | 0/4 | 8/16 | 6 | 4 | 4 |
| UORED own | rise only, `line_db` z | 3.0, floor 2.0 | 0/8 | 58/64 | 2 | 6 | 0 |
| | rise and pattern, `line_db` z | 3.0, floor 2.0 | 0/8 | 32/64 | 16 | 5 | 27 |
| CWRU | rise only, `line_db` z | 2.5, floor 2.0 | 0/1 | 28/28 | 0 | 0 | 0 |
| | rise and pattern, `line_db` z | 3.0, floor 2.0 | 0/1 | 25/28 | 5 | 3 | 0 |

- **False calls: 0 in every rotation of "rise and pattern".** The gain does not depend on which data sets set the threshold.
- **The threshold itself is not pinned without Paderborn.** On Ottawa and UORED the pattern step does most of the work, so 35 settings tie, and the middle of that plateau (z 6.5) is too high for Paderborn (CC BY-NC): 14 detections lost, all at 900 rpm, where the damaged line stands only 4 to 11 dB above the healthy bearing's (20 to 28 dB at 1500 rpm). The data bound the threshold from below (false calls) only weakly and from above (lost detections) only through one data set. **Take the lowest threshold that keeps the healthy cycles quiet, and check it on machine data.**

### 2.6 Simulated regression

The cached geometry runs have no plain healthy window, so `relative_sim.py build` ran a small simulation of its own: 30 healthy windows (background recording and noise only, seeds 7000–7029, generator settings of `study.geometries`) analysed with each of the nine geometries. Seeds 7000–7009 are the learning cycles, 7010–7029 held-out healthy windows. The cached sets were then re-scored with `sim_cache.rescore` (`relative_sim.csv`).

| Rule | confirm (seeds 5000): wrong, missed, healthy cases with a suspect | fresh (seeds 6000) | Plain healthy windows with a suspect |
| --- | --- | --- | ---: |
| (i) absolute | 166, 428, 0 of 810 | 173, 443, 0 of 810 | 0 of 180 |
| **(iii) rise and pattern [final]** | **165, 428, 0** | **172, 443, 0** | 0 of 180 |
| (iii) rise and pattern, `score_db` 5 dB | 166, 428, 0 | 173, 443, 0 | 0 of 180 |
| (ii) rise only [final] | 2898, 216, 401 | 2890, 221, 398 | 0 of 180 |

- **(iii): no regression** in any geometry (per geometry in the CSV; one wrong call fewer in "6309-like" and in "inner = outer + 1").
- **(ii) as a suspect rule breaks the set**: a fault raises the lines of its neighbours (sidebands, harmonics in other windows), and the "healthy" cases with shaft impacts are a change against a plain reference. This is the reason why the rise may only say "changed".
- The `signatures` set was not re-scored (its windows are not the 10.65 s ramp of the reference windows).

## 3. The questions of the brief

### 3.1 How many learning cycles (Paderborn (CC BY-NC), test part)

Reference = n of the K001 measurements 1–10 of the condition (n = 1: each of the ten; n = 2, 3, 5: 20 random draws; n = 10: all). Mean over the draws, worst draw in brackets (`relative_learning_cycles.csv`).

| n | (ii) rise only: false of 40 | (ii) found of 80 | (iii) rise and pattern: false of 40 | (iii) found of 80 |
| ---: | --- | --- | --- | --- |
| 1 | 6.1 (16) | 74.8 (worst about 60) | 0 (0) | 70.4 (worst about 59) |
| 2 | 2.7 (8) | 74.6 | 0 (0) | 69.5 |
| 3 | 0.7 (2) | 77.3 | 0 (0) | 71.7 |
| 5 | 0.9 (4) | 78.8 | 0 (0) | 72.8 |
| 10 | 0 | 79 | 0 | 73 |

- **Step 2 is safe from the first learning cycle** on false calls. With 1 or 2 cycles an unlucky reference costs detections (about 59 instead of 73 in the worst draws), because one high healthy cycle raises the level.
- **Step 1 needs 5 or more.** With one cycle the spread is unknown and the floor of 2 dB is all there is; `score_db` with a fixed 8 dB is steadier at n = 1 (2.9 of 40) but has a false call left at n = 10 (1 of 40).
- Recommendation: **learn 5 to 10 cycles per speed band**; use the verdict from the first one (step 2), show the change flag (step 1) from the fifth.

### 3.2 Two-step verdict

Section 2. In words: step 1 (rise) says "something changed", step 2 (pattern) says "which part". On the test part, pooled over the four data sets:

| | Healthy cycles (53) | Damaged cycles (188) |
| --- | --- | --- |
| (i) absolute | 25 false | 138 found, 15 wrong, 35 missed |
| step 1 alone: changed | 2 flagged | 182 flagged (176 with the right part among the risen, 6 not) |
| step 2: rise and pattern | **0 false** | 138 found, 11 wrong, 39 missed |
| changed, but no part named | 2 | 33 |

The 33 damaged cycles in the last row are what the node can report as "changed, part unknown" instead of nothing: mostly UORED ball and cage faults.

### 3.3 Trend over cycles, stage A / rule B and stage C

**Multi-cycle accumulation, Paderborn (CC BY-NC) test part.** Sliding blocks of k consecutive measurements of one condition (blocks overlap, so the counts are not independent). vote = suspect in more than half of the cycles; mean of scores = verdict on the averaged dB values; mean spectrum = verdict on the averaged envelope order spectrum, reference learned from averaged blocks. Cells: false healthy blocks / found damaged blocks (`relative_multicycle.csv`).

| Rule | k = 1 | k = 3, vote | k = 3, mean of scores | k = 3, mean spectrum | k = 5, vote |
| --- | --- | --- | --- | --- | --- |
| (i) absolute | 18/40, 73/80 | 17/32, 58/64 | 17/32, 58/64 | 9/32, 54/64 | 14/24, 44/48 |
| (ii) rise only, z = 1.0 | 13/40, 80/80 | 5/32, 64/64 | 3/32, 64/64 | 13/32, 64/64 | 5/24, 48/48 |
| (ii) rise only, z = 1.5 | 5/40, 80/80 | 0/32, 64/64 | 0/32, 64/64 | 5/32, 64/64 | 0/24, 48/48 |
| (ii) rise only, z = 2.5 (frozen) | 0/40, 79/80 | 0/32, 64/64 | 0/32, 64/64 | 2/32, 64/64 | 0/24, 48/48 |
| (iii) rise and pattern, z = 2.5 (frozen) | 0/40, 73/80 | 0/32, 58/64 | 0/32, 58/64 | 0/32, 54/64 | 0/24, 44/48 |

- **Accumulation does not cure the absolute rule.** Its false calls are a steady line (the whole-order line at 4.000), not noise: a vote keeps them (17 of 32). Only a reference removes them.
- **Accumulation lets the rise flag run at a lower threshold.** A vote of 2 of 3 at z = 1.5 has 0 of 32 false and finds 64 of 64; a single cycle at that threshold has 5 of 40 false. That is the way to gain sensitivity for step 1 later. The thresholds below 2.5 were looked at on the test part only, so this is a direction, not a result.
- **The mean spectrum is not worth it**: no better than the vote, and it needs the whole spectrum across deep sleep (about 12.5 KiB per axis and state at 1500 rpm).
- **Ottawa** (three trials of a profile, tune and test mixed, descriptive): the frozen (iii) has 0 of 12 false per cycle and 0 of 4 after a 2-of-3 vote, found 24 of 45 and 8 of 16; (ii) 2 of 12 false per cycle, 0 of 4 after the vote.

**CUSUM over cycles** (`relative_trend.csv`): a one-sided CUSUM of the largest line rise in dB over the ten test measurements of a condition, allowance 4 dB and limit 8 dB chosen on the tune sequences (0 of 4 healthy sequences alarmed there). Test: KA04 and KI18 alarm in cycle 1 or 2 in 8 of 8 sequences; **K001 alarms in 1 of 4** (cycle 7). The largest of four noisy rises has a positive mean, and small steady offsets add up. As tested it is not safe; it needs a per-component allowance from the learned spread and long healthy sequences to set the limit. **Try on machine data.**

**How it fits the existing stages.**

- **Stage A and rule B** watch the time signal per window (RMS, peak, kurtosis; trigger `hi + k × spread`, impact cluster with z = 4) and start events. They stay as they are. The bearing verdict runs once per cycle on the envelope order spectrum, and the reference here is to that verdict what `center` and `spread` are to the stage A channels. The z of this study uses the same idea as rule B's `z_n`: a wider margin while the spread is poorly known (√(1 + 1/n) and a floor).
- **Stage C** already defines the right life cycle: the reference is captured when learning first completes and on `baseline accept`, it goes to NVS, and **it never learns on its own**. The bearing reference should follow exactly that: four more "channels" per speed band (the component lines), captured with the same commands, cleared by `baseline reset all`. The health ratio of stage C becomes the rise in dB per component; "warn" = step 1 (changed), "alarm" = step 2 (part named). A hysteresis as in stage C (end at 0.75 × the threshold) keeps the level from chattering; it was not tested here.
- **Over cycles:** send the rise per component with every cycle (the gateway trends it), and on the node confirm a "changed" by 2 of 3 cycles before the notice. The named part (step 2) needs no confirmation on these data.

### 3.4 Confidence calibration

Largest rise of a cycle → probability of damage, a logistic map fitted on the tune part (`line_db` z: p = 1 / (1 + exp(3.27 − 1.71 z))), checked on the test part (`relative_calibration.csv`).

| Predicted probability | n (test) | Mean predicted | Damaged in fact |
| --- | ---: | ---: | ---: |
| 0.0–0.2 | 44 | 0.11 | 0.09 |
| 0.2–0.4 | 9 | 0.30 | 0.11 |
| 0.4–0.6 | 2 | 0.48 | 0.00 |
| 0.6–0.8 | 2 | 0.65 | 0.50 |
| 0.8–1.0 | 184 | 0.995 | 0.989 |

| Source, test part | Brier score (lower is better) |
| --- | ---: |
| always the share of damaged cycles (0.78) | 0.172 |
| package R `confidence` read as a probability | 0.192 |
| logistic of the `score_db` rise | 0.109 |
| **logistic of the `line_db` z rise** | **0.030** |

- The two ends are calibrated; the middle bins hold 13 cycles and say little.
- Per data set: Paderborn (CC BY-NC) 0.016, UORED 0.002, CWRU 0.0001, **Ottawa 0.25** (worse than its base rate: the outer race and ball records do not rise, the healthy ones sometimes do).
- **The numbers depend on the mix**: 78 to 84 % of the cycles here are damaged. On a machine park where damage is rare, the same rise means a much lower probability. Use the map as an ordering of urgency, and refit the offset on machine data. The package R `confidence` is, as its doc says, no probability: 66 % of the cycles it rates below 0.2 are damaged.

### 3.5 How strictly per operating state

Paderborn (CC BY-NC) test part, reference learned in the row's condition (K001 1–10), cycles from the column's condition. Cells: false of 10 healthy / found of 20 damaged (`relative_operating_state.csv`).

(ii) rise only [final step 1]:

| Reference ↓, cycles → | N09_M07_F10 | N15_M01_F10 | N15_M07_F04 | N15_M07_F10 |
| --- | --- | --- | --- | --- |
| N09_M07_F10 (900 rpm) | 0 / 19 | **10 / 20** | **10 / 20** | **10 / 20** |
| N15_M01_F10 (0.1 Nm) | 0 / **9** | 0 / 20 | 0 / 20 | 0 / 20 |
| N15_M07_F04 (400 N) | 0 / **9** | 0 / 20 | 0 / 20 | 0 / 20 |
| N15_M07_F10 | 0 / **9** | 0 / 20 | 0 / 20 | 0 / 20 |

(iii) rise and pattern [final step 2]:

| Reference ↓, cycles → | N09_M07_F10 | N15_M01_F10 | N15_M07_F04 | N15_M07_F10 |
| --- | --- | --- | --- | --- |
| N09_M07_F10 (900 rpm) | 0 / 14 | **7** / 19 | **7** / 20 | **4** / 20 |
| N15_M01_F10 | 0 / **9** | 0 / 19 | 0 / 20 | 0 / 20 |
| N15_M07_F04 | 0 / **9** | 0 / 19 | 0 / 20 | 0 / 20 |
| N15_M07_F10 | 0 / **9** | 0 / 19 | 0 / 20 | 0 / 20 |

- **Speed must match.** A 900 rpm reference at 1500 rpm: every healthy cycle "changed", and 4 to 7 of 10 false calls even with the pattern. A 1500 rpm reference at 900 rpm: 9 of 20 found instead of 19 (step 1) and 14 (step 2).
- **Load torque (0.1 against 0.7 Nm) and radial force (400 against 1000 N) did not matter** at 1500 rpm: no false call and the same detections with a reference from the other load state. One rig, one healthy bearing: on a machine with a stronger load dependence this may differ.
- **Ottawa** (varying speed, all four profiles cover about 10 to 29 rev/s; `relative_operating_state_ottawa.csv`): reference from another profile, (iii): 0 of 12 false and 24 of 48 found, the same rates as with the own profile (0 of 4, 8 of 16). (ii): 5 of 12 false against 2 of 4. The order-domain features tolerate a different run-up shape over the same speed range.
- Recommendation: **one reference per speed band**, the band of the cycle's mean speed. The width of a band is open: these data only show that 900 against 1500 rpm is too far and that profiles over one range are close enough. Load as a second key only where the machine shows it is needed.

### 3.6 Supplement: more healthy cycles for UORED and CWRU

Added after the test tables had been seen; nothing tuned. Every healthy sub-window against the other three of its record (`relative_rotation.csv`). The four cycles of a record are not independent.

| Data set, part | (i) absolute | (ii) rise only | (iii) rise and pattern |
| --- | ---: | ---: | ---: |
| UORED tune | 23/48 (35–62 %) | 1/48 | 0/48 (0–7.4 %) |
| UORED test | 26/32 (65–91 %) | 1/32 | 0/32 (0–10.7 %) |
| CWRU test | 0/4 | 1/4 | 0/4 |

## 4. Node cost

What the node stores per operating state (speed band) and axis, `pack_reference()`:

| Part | Bytes |
| --- | ---: |
| header: learned cycles (u8), state id (u8), feature count (u16) | 4 |
| band level: mean and spread, 0.01 dB (i16, u16); for display and the trend only | 4 |
| per component (4) and feature (`score_db`, `line_db`): mean i16 and spread u16 in 0.01 dB | 32 |
| **total** | **40** |

- With `line_db` alone (enough for the frozen verdict): 24 bytes. 10 bytes per component and operating state in the default layout.
- Example: 3 axes × 4 speed bands = 480 bytes of NVS. Written once when learning completes and on `baseline accept`: no flash wear.
- **RAM while learning:** a running sum and sum of squares per value (`update_reference()`): 9 values × 2 × f32 = 72 bytes per state and axis. No list of cycles.
- **CPU:** the line peak and its floor are already computed by `contrast()`. Added per cycle: 4 logarithms, 8 subtractions and divisions, 4 comparisons; well under 1 ms against about 0.91 s for the order analysis per axis (**assumed, not measured**). It stays far inside the 2 s allowance of interval mode.
- **Battery:** no measurable effect; the > 365 days target is untouched. Learning needs no extra cycles: the first 5 to 10 regular cycles per speed band are the learning cycles (50 min to 10 h at the 10 min to 1 h interval).
- **Vote over 3 cycles** (optional): 2 bytes of RTC memory per axis and state (the last two suspect masks); an alarm then comes up to two cycles later.
- **Mean spectrum** (not recommended): about 12.5 KiB per axis and state across deep sleep (12 orders × 266 revolutions × 4 bytes at 1500 rpm), more than the 8 KiB of RTC slow memory.

## 5. Recommendations, ranked

| # | Proposal | Test part, before → after | Simulation | Node cost | Recommendation |
| ---: | --- | --- | --- | --- | --- |
| 1 | **Two-step verdict "rise and pattern"**: package R suspect only when its line rose over the learned healthy level (`line_db`, z ≥ 2.5, floor 2 dB); without a reference the absolute rule as today | false 25/53 → 0/53 (Paderborn (CC BY-NC) 18/40 → 0/40, UORED 7/8 → 0/8, Ottawa 0/4, CWRU 0/1); found 138/188 unchanged; 26 cycles better, 0 worse | no regression | 40 B per state and axis, < 1 ms | **Adopt** as the rule once a reference exists. The threshold value: **try on machine data** (section 2.5) |
| 2 | **One reference per bearing position and speed band**, captured like the stage C reference (first learning, `baseline accept`), never self-learning; 5 to 10 learning cycles | wrong speed: 10/10 false flags; reference of other bearings: found 10/16 → 3/16 | – | part of 1 | **Adopt** the principle. Band width and the need for a load key: **try on machine data** |
| 3 | **"Changed" flag from the rise alone** (step 1), reported as a health notice without a part | flags 182/188 damaged and 2/53 healthy cycles; names the part alone in 16/188 | breaks the set if used as a suspect (wrong 166 → 2898) | none beyond 1 | **Try on machine data**, as a notice only, from 5 learning cycles on and confirmed by 2 of 3 cycles. Never as a suspect |
| 4 | **Calibrated probability** from the rise | Brier 0.192 (package R confidence) → 0.030 | – | 2 constants | **Try on machine data**; the offset depends on how rare damage is |
| 5 | **Vote of 2 of 3 cycles** to run the change flag at a lower threshold | z = 1.5: false 5/40 → 0/32, found 80/80 → 64/64 (Paderborn (CC BY-NC), thresholds seen on test) | – | 2 B RTC | **Try on machine data** |
| 6 | CUSUM of the rise over cycles | healthy sequences alarmed 1/4, damaged 8/8 by cycle 2 | – | 4 B RTC | **Drop as tested**; revisit with long healthy sequences |
| 7 | Band level rise as the gate (v) | found 73/80 → 59/80 on Paderborn (CC BY-NC) | – | – | **Drop** |
| 8 | Population reference from other bearings | found 10/16 → 3/16, or false calls stay | – | – | **Drop** |
| 9 | Rise or a higher absolute threshold (iv); rise with no pattern owner (iii-b); mean spectrum over cycles | no gain over 1; (iii-b) 48 Paderborn cycles worse (extra suspects) | – | – | **Drop** |

## 6. Honest notes

- **Test part looked at:** once, for all thirteen frozen variants together (section 2.3), after `relative_frozen.json` was written. The final pair was named in that file beforehand. The multi-cycle thresholds below 2.5 (section 3.3) and the supplements (3.6, Ottawa part of 3.5) were evaluated on test data without a tune step; they are marked.
- **The reference is close in time to the cycles it is tested on.** Paderborn: the next ten measurements of the same run. UORED and CWRU: sub-windows of the same 10 s record. A reference that is weeks old, a remounted sensor, temperature and wear-in are not tested. This is the main open risk, and it is the one that sets the threshold.
- **"Same bearing" exists only in UORED.** In Paderborn, Ottawa and CWRU the damaged bearing is another bearing at the same position, so part of every rise is the difference between two mountings.
- **UORED speed** is a value per file and is off in places; the features are computed with it as they are in the baseline.
- **Small numbers:** Ottawa has 4 healthy test cycles, CWRU 1. "0 false" there carries no weight on its own; the result rests on Paderborn (CC BY-NC, 40) and UORED (8 cycles, 32 in the supplement).
- **Step 2 cannot find more than package R.** Ball and cage faults stay missed as a named part (UORED ball 0/16, cage 3/16); the change flag is the only thing here that sees them.
- **`line_db` is an absolute amplitude.** It depends on the sensor mounting and gain; after remounting, the reference must be captured again. `score_db` (a contrast) gave the same step 2 result and is the fallback if that proves fragile.

## 7. Files

Scripts (in `tools/research/detection_improvements/`): `relative_alarm.py`, `relative_features.py`, `relative_protocol.py`, `relative_study.py`, `relative_report.py`, `relative_sim.py`, `test_relative.py`.

Results (in `results/`): `relative_frozen.json`, `relative_grid_tune.csv`, `relative_variants.csv`, `relative_lodo.csv`, `relative_learning_cycles.csv`, `relative_operating_state.csv`, `relative_operating_state_ottawa.csv`, `relative_multicycle.csv`, `relative_trend.csv`, `relative_calibration.csv`, `relative_rotation.csv`, `relative_sim.csv`, `relative_sim_plain_healthy.csv`.

Reproduce (paths as arguments, the cycle table and the simulated healthy windows stay outside Git):

```text
python -I relative_features.py --cache <record cache> --out <cycles.pkl>
python -I relative_study.py --cycles <cycles.pkl> --stage fit      # tune grid, writes relative_frozen.json
python -I relative_study.py --cycles <cycles.pkl> --stage all
python -I relative_sim.py build --background <stage3-quiet60-20261204.xyz> --out <healthy.pkl>
python -I relative_sim.py check --healthy <healthy.pkl> --cache <simcache>
python -I test_relative.py
```

## 8. Combined stack

Follow-up: the frozen relative verdict (`final.part` of `relative_frozen.json`: `line_db`, z ≥ 2.5, floor 2 dB, rise and pattern) on top of the other analysts' chains. Nothing was re-tuned. Script: `relative_combined.py`; per data set and fault type with Wilson intervals and paired counts: `relative_combined.csv` (300 rows, tune and test).

- **Notch:** `rules_variant.indicators_r2(..., **RECOMMENDED)` (whole-order notch "exact", comb kept, sideband fold) on the unchanged envelope order spectrum.
- **Envelope mean removed:** `features_chain.analyse_v2(..., tsa="envelope")`, package R rules on its spectrum.
- **Both:** `indicators_r2` on the `tsa="envelope"` spectrum.
- **Rejection:** `ext_checks.usable_cycle(x, FS, pulses)` with its `LIMITS`; the level rule uses the median RMS of the cycle's learning cycles. A rejected cycle counts as invalid, a rejected learning cycle is left out of the reference.
- **Protocol:** exactly as in section 1.3: the same learning and scored cycles, the same 2.5 s sub-windows for UORED and CWRU.
- **Reference and chain:** in D to G the reference of a cycle is learned from the **same chain's** line features of its learning cycles (notch: the line found by the masked search). This is required by construction: a notch or a removed revolution mean lowers the healthy line in a flagged window, so a reference from another chain is too high. On these data the mixed case changed no found, wrong, missed or false count (two rows in the CSV: notch or envelope-mean-removed cycles against a package R reference; only two more UORED cycles "alone" in the second), because a too-high reference only makes the rise test stricter and the detected lines stand far above it. On weak faults it would cost detections, so the node must relearn the reference when the chain changes.

### 8.1 Test part, all four data sets pooled (53 healthy, 188 damaged cycles)

| Stack | False on healthy | Found | Alone | Wrong | Missed | Invalid | Paired vs A |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| A package R absolute | 25/53 (34–60 %) | 138/188 | 95 | 15 | 35 | 0 | |
| B notch absolute | 7/53 (6.5–25 %) | 138/188 | 99 | 15 | 35 | 0 | 22 better, 0 worse |
| C envelope mean removed absolute | 6/53 (5.3–23 %) | 139/188 | 99 | 15 | 34 | 0 | 25 better, 2 worse |
| D notch + rise and pattern | **0/53 (0–6.8 %)** | 138/188 | 100 | 11 | 39 | 0 | **30 better, 0 worse** |
| E envelope mean removed + rise and pattern | **0/53** | 139/188 | 101 | 11 | 38 | 0 | 33 better, 2 worse |
| F notch + envelope mean removed + rise and pattern | **0/53** | 139/188 | 101 | 11 | 38 | 0 | 33 better, 2 worse |
| G rejection + F | 0/53 | 139/188 | 101 | 11 | 38 | 0 | 33 better, 2 worse |
| (package R + rise and pattern, section 2) | 0/53 | 138/188 | 96 | 11 | 39 | 0 | 26 better, 0 worse |

### 8.2 Test part per data set: false on healthy; found (alone, wrong)

| Stack | Paderborn (CC BY-NC) | Ottawa | UORED own (sub-windows) | CWRU (sub-windows) |
| --- | --- | --- | --- | --- |
| A | 18/40; 73/80 (69, 1) | 0/4; 8/16 (6, 6) | 7/8; 32/64 (15, 5) | 0/1; 25/28 (5, 3) |
| B | 0/40; 73/80 (73, 1) | 0/4; 8/16 (6, 6) | 7/8; 32/64 (15, 5) | 0/1; 25/28 (5, 3) |
| C | 0/40; 74/80 (74, 1) | 0/4; 8/16 (6, 6) | 6/8; 32/64 (14, 5) | 0/1; 25/28 (5, 3) |
| D | 0/40; 73/80 (73, 1) | 0/4; 8/16 (6, 2) | **0/8**; 32/64 (16, 5) | 0/1; 25/28 (5, 3) |
| E, F, G | 0/40; 74/80 (74, 1) | 0/4; 8/16 (6, 2) | **0/8**; 32/64 (16, 5) | 0/1; 25/28 (5, 3) |

Per fault type, test part, A → F (found/n, alone in brackets; interval of F):

| Data set | Healthy false | Outer | Inner | Ball | Cage | Combined |
| --- | --- | --- | --- | --- | --- | --- |
| Paderborn (CC BY-NC) | 18/40 → 0/40 (0–8.8 %) | 39/40 (39) → 39/40 (39) | 34/40 (30) → 35/40 (35) (74–95 %) | | | |
| Ottawa | 0/4 → 0/4 | 0/4, 4 wrong → 0/4, 4 missed | 4/4 (2) → 4/4 (2) | 0/4 → 0/4 | | 4/4 → 4/4 |
| UORED own | 7/8 → 0/8 (0–32 %) | 16/16 (10) → 16/16 (10) | 13/16 (3) → 13/16 (4) | 0/16 → 0/16 | 3/16 → 3/16 | |
| CWRU | 0/1 → 0/1 | 12/12 (0) → 12/12 (0) | 8/8 (1) → 8/8 (1) | 5/8 → 5/8 | | |

### 8.3 Tune part, pooled (40 healthy, 205 damaged cycles, 3 invalid Ottawa cycles in every stack)

| Stack | False on healthy | Found | Alone | Wrong | Missed | Paired vs A |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| A | 19/40 | 122/205 | 96 | 22 | 61 | |
| B | 6/40 | 122/205 | 105 | 21 | 62 | 22 better, 0 worse |
| C | 6/40 | 122/205 | 105 | 21 | 62 | 22 better, 0 worse |
| D, E, F, G | **0/40** | 122/205 | 105 | 16 | 67 | 28 better, 0 worse |
| (package R + rise and pattern) | 0/40 | 122/205 | 96 | 17 | 66 | 19 better, 0 worse |

### 8.4 Reading

- **The two fixes do different jobs and add up.** The notch and the removed envelope mean take out the whole-order line: all Paderborn (CC BY-NC) false calls (18/40 → 0/40) and its extra suspects (alone 69 → 73 or 74). They leave the UORED false calls (7/8 and 6/8) and the Ottawa one on the tune part, which are not whole-order lines. The relative verdict removes those (0/8, 0/8) and four wrong-part calls on the Ottawa outer race records. The relative verdict alone already had 0 false calls, but it cannot remove an extra suspect on a damaged bearing whose line also rose; the notch does (alone 96 → 100 or 101).
- **Best: F (= E on these data).** 0 of 53 false, 139 of 188 found, 101 alone. Against D it finds one more Paderborn (CC BY-NC) inner ring cycle; that single cycle is within noise. The "2 worse" of C, E and F are on UORED: with the envelope mean removed, the outer race sub-windows that are the only suspect drop from 10 to 8 in C; in F the count is 10 again, but two cycles remain worse than in A in the paired comparison. D has no cycle worse than package R. **D and F are equivalent within the noise of these data**; choose between notch and envelope mean removal on their own merits (node cost, exact-speed need), and put the relative verdict on top of either.
- **G = F.** `usable_cycle` rejected no cycle of the protocol, clean learning cycles included (the three invalid tune cycles are the Ottawa profile B windows that the chain itself rejects). On clean public records the rejection costs nothing and changes nothing; its value is on corrupted cycles, which this table does not contain.
- **Small numbers as before:** Ottawa 4 and CWRU 1 healthy test cycle; the 0 of 53 rests on Paderborn (CC BY-NC) and UORED.
- **Simulation:** not re-run for the combined stack. Section 2.6 covers the relative verdict on package R; the notch and the envelope chain have their own regression runs with their authors. The relative step only removes suspects, so on top of a chain it cannot add wrong calls; it can add misses only where a fault line does not rise 2.5 z over the healthy reference.
