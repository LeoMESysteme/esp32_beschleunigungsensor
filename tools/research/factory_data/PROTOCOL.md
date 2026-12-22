# Protocol: bearing diagnosis on factory recordings and more bearing types

Written on 2026-12-22, before any score, spectrum or verdict of the three new data sets was computed. Known at that time: the papers, the readme files, the labels, speeds, sampling rates and dates in the files, and a few raw sample values printed while checking the file format. Later changes are only in the [log](#log).

## Questions

1. How often do the rules planned for the firmware raise a false alarm on healthy factory machines, per machine and month?
2. How long before the labelled fault and before the bearing change is a damage reported, and is the real rolling element fault of the pump (case 5) seen?
3. How do the rules do on five more ball bearing types (HUST) and on a spherical roller bearing (Madrid)?
4. What do the spectra of rolling element faults really show?

## Data

| Set | Used | Independent units |
| --- | --- | --- |
| **SCA**, pulp mill, 10.17632/tdn96mkkpt.1 | all 11 cases, both bearings of a machine where recorded | machines |
| **HUST**, 10.17632/cbv7jyx4p9.3 | all 99 files: 5 bearing types, 3 loads | 33 bearings (one per type and condition; the 3 loads repeat the same bearing) |
| **UPM/CITEF Madrid**, 10.5281/zenodo.8241764 | all 15 files, sensor `Rod_1` | 3 damaged bearings with 4 depths each, 1 healthy condition with 3 repeats |
| Ottawa, CWRU, UORED (known sets) | rolling element, healthy and race records, question 4 only | bearings |

**SCA facts that shape the evaluation**

- The file `train` holds about four months **after** the bearing change (new bearing), `test` about four months **before** it.
- Case 11 `train` is byte-identical to case 8 `train` (490 rows). Counted once. Cases 8 and 11 are the same pump.
- Cases 2 and 9 have the same bearings on both sides, the same speed, and dates that follow each other. Treated as **one** machine.
- So there are 9 machines: 1, 3, 4, 5, 6, 7, 10, 8/11, 2/9.
- Label −1 (off or no speed) is excluded. Speed 0 is excluded.
- The files name the bearing of case 4 `7328 BCBM`, the article `NU328 E`. The orders of the file are used.
- Cases 1, 3 and 10 give multiples of a shaft that is not the bearing's shaft (the race multiples do not add up to the number of rolling elements). With `n = round(BPFO/FTF)` the ratio is `r = (BPFO + BPFI)/n`. Speed is multiplied by `r` and every order divided by `r`.
- `BPF` in the files is the spin order of the rolling element (case 5: 1.99, kinematic 2.07), so it is used as `BSF`.
- The labels were set by looking at an envelope spectrum. **Agreement with them is partly circular**, because the diagnosis is an envelope spectrum too. The independent facts are the bearing change and the new bearing after it.

## Rules under test, all unchanged

Every record: resampled to 10 kHz (`real_data.to_node_rate`), speed as one pseudo pulse per revolution from the speed of the file, `analysis.analyse()`. The bearing orders come from the file or the table below instead of a geometry; nothing else changes. HUST and Madrid records are cut to the node window of 10.65 s where longer.

| Name | Rule |
| --- | --- |
| `package_r` | `whole_orders="keep"`, any of the four parts a suspect at 16 dB |
| `planned` | `whole_orders="remove"`, unusable cycles invalid, **alarm** only from outer or inner race; rolling element and cage are **hints** |
| `two_step` | `planned`, and the line rose over the learned level (`relative_alarm.DEFAULTS`, z ≥ 2.5, 10 learning records) |
| `level` | RMS of the 10 kHz record at least 2.0 times the learned mean (the level hint of the run-to-failure study). Names no part |

- **Vote:** each rule per record and after a causal vote, 3 of the last 5 valid records of the sequence.
- **Speed bands for learning:** a record joins an existing band when its speed is within ±5 % of the speed of the band's first record, else it opens a band. The first 10 valid records of each band are learned. During learning `two_step` falls back to `planned` and `level` is silent. Comparisons of `two_step` with `planned` use the same records after learning.
- **Reference of a `test` file:** its own first 10 valid records when all of them are labelled 0, else the first 10 of the `train` file of the same bearing position (a later bearing, marked). Sensitivity: the `train` reference for all.

## Part A: envelope band 2 to 4 kHz

Only records that contain this band: case 5 (12.8 kHz), case 4 (8.192 kHz, content above about 3.2 kHz is probably reduced by the recorder's filter) and the 12.8 kHz records of case 11 (111 measurements on two bearings, September to November 2019). Three machines, four bearing positions.

## Part B: lower band, exploratory

For the machines sampled at 6.4 kHz or less. With `fmax = fs/2.56` three candidates: A `fmax/2 … fmax`, B `fmax/4 … fmax/2`, C `fmax/4 … fmax`.

- **Tuning machines:** 2/9 and 7. **Test machines:** 6, 8/11, 10, 1, 3.
- **Choice:** the largest (share of labelled fault records in which `planned` names the damaged race) − (share of healthy `train` records with a race alarm), averaged over the two tuning machines. On a tie the higher band.
- The chosen band is frozen in the log before a test machine is scored. The test machines are scored with this band only.
- 46 records of case 9 at 2.56 kHz are left out (other band).

## What counts

**False alarm set, main:** the `train` sequences (new bearings) and both bearings of case 11 `test` (no bearing fault). **Second:** the healthy neighbour bearing in the `test` files (a damaged bearing is on the same shaft). **Third:** records labelled 0 before the fault on the damaged bearing; an alarm there may be early and right, so it is neither false nor credited.

- **False record:** a healthy record with an alarm. **False episode:** a change of the voted alarm from off to on.
- **Months:** days with at least one valid record, divided by 30.44. The machines were measured about once or twice per day, the node would measure every 10 to 60 min, so episodes per month hold for this schedule only.
- **Rates** are given per machine and as mean over machines. Machines with any false episode get a Wilson interval. Intervals over records are given too, marked as too narrow.

**Damage found:** the damaged part is named by the voted rule in at least half of the labelled fault records. **Lasting alarm:** the first voted alarm on the damaged part from which at least half of all later valid records have it too. Lead times: from there to the first record with the fault label (positive = earlier), and to the last record before the change.

**HUST, Madrid:** outcomes as in the first real-data test (found alone, found with another, wrong part, missed, false, quiet, invalid). For double faults each part counts by itself. HUST per bearing: found when 2 of 3 loads find it. Madrid: first full window of 10.65 s is the verdict; all five windows are listed.

**Orders used**

| Bearing | BPFO | BPFI | BSF | FTF | Source |
| --- | ---: | ---: | ---: | ---: | --- |
| HUST 6204 | 3.093 | 4.907 | 2.0905 | BPFO/8 | data paper, table 2; ball value there is twice the spin |
| HUST 6205 | 3.588 | 5.412 | 2.3665 | BPFO/9 | same |
| HUST 6206 | 3.620 | 5.380 | 2.4575 | BPFO/9 | same |
| HUST 6207 | 3.575 | 5.425 | 2.329 | BPFO/9 | same |
| HUST 6208 | 3.600 | 5.400 | 2.400 | BPFO/9 | same |
| Madrid 22205-E1 | 5.645 | 8.355 | 2.425 | 0.403 | **stand-in:** data sheet of an SNR 22205EA, the maker's values for the FAG bearing were not found |

- HUST speed: `fs` of the file (shaft frequency in Hz). IO602 has the value of the 400 W run (22.89), probably an error; it is scored as given and marked.
- **Madrid check of the stand-in:** the deepest fault F4 on the outer and inner race may be used to check the orders. If its strongest comb lies outside ±2.5 % and within ±10 % of the table value, the orders are set from F4, and F4 is left out of the counts for that race. Speed is nominal (500 rpm); no speed signal exists.

## Expectations and pass criteria

| # | Statement | Passed when |
| ---: | --- | --- |
| P1 | The planned rules are quiet on healthy factory machines (part A) | at most 1 false episode (voted) per machine and month as mean over machines, and no machine above 3 |
| P2 | A learned healthy level helps | `two_step` has at most half the false records of `planned` on the same records, and finds every damage that `planned` finds |
| P3 | The ball fault of the pump is seen | a rolling element hint in at least half of the 23 labelled records, and in at most a quarter of that share of the healthy records of the new bearing |
| P4 | Damage is reported early (part A) | lasting alarm on the damaged part before the first fault label |
| P5 | HUST races | found in at least 80 % of the 10 bearings with a single race fault, false alarm (race) on at most 1 of 5 healthy bearings |
| P6 | Madrid races | found from F2 on for both races, healthy quiet in 3 of 3 |
| P7 | Lower band (part B) | on the test machines the damaged race is found in at least 3 of 5, with at most 1 false episode per machine and month |

A failed criterion is reported as failed.

## Rolling element faults (question 4)

1. **Description on tuning records only:** Ottawa ball trials 1 and 2, UORED ball bearings of the earlier tuning part, HUST ball 6205 and 6207. For each record: the contrast at 1×, 2× and 4× the spin order, their cage sidebands, the cage order, the same with the order free within ±6 %, and the 2× spin contrast in other bands up to half the sampling rate. The same numbers from healthy records of the same rig are the comparison.
2. **At most three candidate rules**, written down in the log with their reason before they are scored on the tuning records. At most one is frozen.
3. **One test** on untouched records: Ottawa trial 3, UORED test bearings, CWRU 223 and 3007, HUST 6206 and 6208, Madrid rolling element F1 to F4, SCA case 5; false hints on the healthy and race records of the same parts.
4. **Passed when** it finds at least 3 more damaged bearings than the hint of `planned` and raises false hints on healthy records by at most 5 percentage points. If no candidate reaches this on the tuning records, no test is run and the test records stay untouched for this purpose.

The main evaluation (questions 1 to 3) scores the unchanged rules on all records, so the test records of question 4 are untouched only for the new rule.

## Limits known beforehand

- Three machines in part A cannot prove a false alarm rate. The result is a first look, not an acceptance.
- SCA records last 1.28 s to 3.2 s in part A and B (25.6 s and 16 s for cases 1 and 3), the node takes 10.65 s. Short records have less sensitivity.
- One measurement or two per day.
- HUST and Madrid are laboratory rigs with cut or milled faults.

## Log

- 2026-12-22: protocol written.
- 2026-12-22, after the first run of part A, HUST and Madrid (rules unchanged):
  - **Madrid orders set from F4**, as foreseen above. With the stand-in orders no race fault was found at any depth. The F4 records have combs of 26 and 30 dB (mean of three harmonics; healthy at most 9) at 6.143 and 8.843, 8.8 % and 5.9 % above the stand-in. They add up to 14.99, so the bearing has 15 rollers and not 14. Orders now: 6.143, 8.843, cage 6.143/15 = 0.410, spin 2.63 by the kinematic formula. F4 is left out of the race counts. The rolling element records were not used. The first run stays in `records_upm_standin.csv`.
  - **Added check, not foreseen: record length.** Part A gave no race alarm in 421 healthy records, but they last 1.28 to 2 s (37 to 53 revolutions). The healthy laboratory records and the race faults of HUST are therefore also scored cut to 53 revolutions, to see how much of the silence comes from the short record.
- 2026-12-22, **part B, band frozen:** C (`fmax/4 … fmax`). Mean score on the tuning machines A 0.663, B 0.521, C 0.665 (`band_choice.csv`). A and C are equal for practical purposes; the rule asks for the largest value, so C. No record of the test machines 6, 8/11, 10, 1, 3 was scored in any of these bands before this entry.
- 2026-12-22, after parts A and B were scored. Looks added with the result known, all marked "after the result" in the report:
  - **Pump, case 5** (`pump_ball.py`): fine position of the ball lines, because the spin order 1.99 lies next to shaft order 2.
  - **Machine 2/9 as one history** (`posthoc.py`): its many "false" alarms come from one episode that runs into the labelled fault of the next file.
  - **Rejected records** are counted by reason.
  - **Correction of the evaluation:** months of a machine are days on which any of its bearings gave a valid record. The first version added the months of both bearings. No verdict changed.
- 2026-12-22, **question 4, three candidates**, written after the description of the tuning records (`ball_patterns_tune.csv`) and before scoring them. Seen in the description: HUST has 2× spin with cage sidebands and a cage line in every band; Ottawa shows nothing above its healthy bearings in any of seven bands up to 16 kHz; UORED looks like its healthy bearings.
  - **K1, cage confirms the ball:** 2× spin ≥ 16 dB, and both cage sidebands of it ≥ 10 dB or the cage order ≥ 16 dB. Reason: a ball passes the load zone once per cage turn, a foreign line does not.
  - **K2, free order:** 1× or 2× spin ≥ 16 dB anywhere within ±6 %. Reason: slip and contact angle move the spin order (pump: +0.8 %).
  - **K3, broad band:** 2× spin ≥ 16 dB in all three bands 0.5–2, 2–4 and 4–6 kHz. Reason: an impact is broad, a foreign line often narrow.
- 2026-12-22, **question 4 closed without a test.** Damaged ball bearings found on the tuning part (of 6) and healthy records with a false hint (of 29): plain hint 5 and 18, K1 3 and 10, K2 5 and 20, K3 2 and 3 (`ball_candidates.csv`). None finds more bearings than the hint, so none can pass. The test records were not scored with any candidate.
  - After that: a check of the HUST order table (`check_hust.py`), because the only missed ball bearing is the 6206, and the paper's ball diameter of 9.0 mm for it is unusual.
- 2026-12-22, **after the independent review** ([review](results/review.md)), with all results known:
  - **Corrected above:** part A records have 21 to 53 revolutions, not 37 to 53. The 12.8 kHz records of case 11 have only 21 to 22. `length_check.py` now also uses 22.
  - **Corrected above:** the single episode of machine 2/9 that runs into the next fault explains 161 of its 303 false records and 1 of its 14 episodes, not all of them. The others have other causes, see the report.
  - **Correction of the evaluation:** a speed band now also needs the same sampling rate. Before, 80 of 81 records of case 11 (drive side, 5.12 kHz) were rejected, because their level was compared with one learned at 12.8 kHz.
  - **Table fault:** the column `alone` is empty for double faults. **Reproduction:** `check_upm.py` uses the stand-in orders again, `run_records.py --standin` writes the first Madrid run.
  - **Added:** part B with band A on the test machines, and the speed of machine 2/9 raised by 0.2 % (`posthoc.py`).
  - **Record lengths:** the limits above leave out case 7, whose first records last 4.0 s.
- 2026-12-22, **HUST counting rule completed**, with all results known. The section on outcomes says "found when 2 of 3 loads find it" and so covers only damaged bearings. The evaluation used the same rule, at least 2 of 3 records, for false alarms on healthy bearings and for wrong parts, which was not written down. Rejected records count as no.
  - `hust_summary.csv` now also has `bearings_any` (at least one record) and `bearings_every`. Healthy bearings with a false race alarm: 3 of 5 by the rule, **4 of 5 with at least one record**, 3 of 5 with every record, 10 of 15 records.
  - Single race faults stay at 10 of 10 under all three. Single ball faults: 3, 3 and 2 of 4. P5 fails under each of them.
