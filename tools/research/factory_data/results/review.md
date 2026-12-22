# Independent review of the factory bearing data study

Reviewed at commit 3c16445 on 2026-12-22. Own loader, scoring, learning, voting and lead time code. Only the method under test was called (`analysis.analyse`, `analysis.contrast`, `usable_cycle`). Speed, cross-talk and label checks use own spectra.

## 1. Recomputed numbers

| Number | Study | Own | Equal |
| --- | --- | --- | --- |
| Part A, false records on new or healthy bearings, `planned` (cases 4, 5, 11) | 0/122, 0/79, 0/220 | same | yes |
| Part A, `two_step`; voted episodes of both rules | 0/421; 0 | same | yes |
| Case 4 inner race named, `planned` / `two_step` | 13/18, 5/18 | same | yes |
| Case 4 lasting alarm, days before label / change | `planned` -6.7 / 9.6; `two_step` -14.4 / 1.9 | same | yes |
| Case 5 rolling element hint, labelled / healthy new bearing | 6/23, 0/79 | same | yes |
| Part B main set, `planned`, test machines 1, 3, 6, 8/11, 10 | 4/207, 1/223, 2/317, 1/789, 1/117; 0 episodes | same | yes |
| Same, `two_step` | 4, 1, 0, 1, 1; 0 episodes | same | yes |
| Part B neighbour set, `planned` / `two_step` | 18/642, 2 episodes / 16/642, 1 episode | 18, 2 / **15**, 1 | one record |
| Damaged race named, `planned`: cases 1, 3, 6, 8, 10 | 82/85, 1/41, 157/170, 16/16, 11/106 | same | yes |
| Lasting alarm, days to label: cases 1, 6, 8 (3 and 10: none) | -3.8, -0.9, -0.2 | same | yes |
| Machine 2/9 main set, `planned` / `two_step` | 303/1200, 14 episodes / 241/1200, 5 | same | yes |
| 2/9 as one history, drive side: records, lasting alarm | 569, 2021-05-23 | same | yes |
| Same: alarmed before, days before label / end | 5 of 318, 192 / 281 | same | yes |
| Band choice A, B, C | 0.663, 0.521, 0.665 | same | yes |
| HUST, all 99 records, all scores and suspects | `records_hust.csv` | largest difference 0.000 dB | yes |
| HUST `planned`: outer, inner, healthy with race alarm | 5/5, 5/5, 3/5 bearings (10/15 records) | same | yes |
| HUST rolling element hint, single faults | 3/4 bearings, 8/12 records | same | yes |
| Madrid, all 75 windows, new and stand-in orders | both tables | 0.000 dB | yes |
| Madrid races F1 to F3; healthy | 6/6 first windows; 0/3 | same | yes |
| `length_summary.csv` (HUST, UORED, Madrid: 15 rows, 608 pieces) | | same | yes |
| `upm_orders.csv`, 8 rows (2 to 4 kHz; runs 01, 02, 13, 14) | 6.143, 8.843, ... | 7 rows within 0.01 orders | 7 of 8 |
| `hust_orders.csv`, 8 rows | B600 4.7141, O500 3.6179, ... | same | yes |

The one difference is a learning record of case 1 (2022-02-13): the study groups speeds after rounding to 0.01 rpm. It has no effect.
The other row (run 13, inner race) is a noise maximum of 8.0 dB in both searches, at 8.184 and 9.131.
Not recomputed: the CWRU rows of `length_summary.csv`, `ball_patterns_tune.csv`.

## 2. Errors and artefacts

1. **Machine 2/9, inner race alarms on the new drive side bearing are a speed error.** The speed is a fixed nominal value (1162 rpm). Shaft lines lie about 0.1 to 0.2 % higher. The line at 5.017 orders is the fifth shaft order, inside the window of BPFI 4.95, and the removal of whole orders misses it. With the speed times 1.002 the inner race alarms of case 2 `train` fall from 60 to 2 of 124. The third shaft order (3.017) also sits in the BPFO window.
2. **Most alarms on the free side of 2/9 and 8 are cross-talk from the damaged neighbour.** 2/9: lines at 6.083 = 2 x 3.04 and 4.04 = 3.04 + 1 of the drive side outer race, inside the windows of the 6209 (5.95, 4.05). In case 2 `test` 65 of 65 and in case 9 `train` 72 of 74 such records fall on days with the drive side alarm. Case 8: all 10 alarms fall on the four fault days, 9 of them at 5.214 = 4.214 + 1. They are a real damage named at the wrong bearing. In case 9 `test` the link is weaker (67 of 136).
3. **Possible wrong healthy label:** case 9 `test`, free side, April 2020: 23 of 23 records alarm at 4.05, the bearing's own BPFO, before the drive side shows anything. The line is gone after July 2020.
4. **Level check mixes sampling rates** (`evaluate_sca.py:111`; both rates admitted in `run_records.py:42`). Case 11 `test` has 12.8 kHz and 5.12 kHz records. Their RMS covers different bands (median 6.1 and 1.5). 80 of 81 records at 5.12 kHz on the drive side are rejected as "far below the learned level". None would alarm, so only the denominator (789) and the months are wrong. `level` is invalid there.
5. **"Dropout" in cases 1 and 3 is quantisation** (`ext_checks.py:126`). At 640 and 512 Hz the limit is three equal samples, and one step is 0.5 to 1 % of the RMS. 85 records of case 1 are rejected wrongly, 30 of them fault records in which the race is named.
6. **Record length is misstated** (`PROTOCOL.md:122`, "37 to 53 revolutions"). The 220 records of case 11, 52 % of the part A set, have **21 to 22** revolutions. `length_check.py` does not test that length. Own run at 23 revolutions: healthy race alarm HUST 27/120, UORED 8/142; HUST damaged race 215/240.
7. **`hust_summary.csv`, column `alone`** (`evaluate_lab.py:67`) counts records in which any expected part was found alone. It gives 24 "alone" with 20 hits (BPFO, double faults) and 12 with 0 hits (BSF, double faults). Do not use it for double faults.
8. **HUST inner race in double faults, 7 of 9:** both misses (6205IB, 6208IB) are records rejected for real clipping at +-51.15, not failed diagnoses.
9. **Not reproducible as committed:** `check_upm.py` takes its table values from `chain.UPM` (`chain.py:117`), which was changed after its run. It would now print 6.143 as table value. No command writes `records_upm_standin.csv`. `check_hust.py` announces healthy bearings but skips them.

10. **`PROTOCOL.md:126` is too short.** It says the many false alarms of 2/9 come from one episode. Of 303 records, 164 are drive side records of case 9 `train`; 64 are the speed error (item 1), 74 the free side of case 9 `train` (item 2) and 1 the free side of case 2 `train`. Of 14 episodes, 1 is that episode.

## 3. Leakage and protocol

- **Order of commits:** protocol 18:46:13, first result file 18:47:46, band frozen 18:58:58, test machine scores 19:02:43. This is consistent with the claim. It rests on local times and the author's statement, so it is support and not proof. The tuning files hold only cases 2, 7 and 9.
- **Rules:** unchanged. The later change of the month count changes no verdict (checked in the diff).
- **Band choice was affected by labels.** The healthy records of case 9 from 2021-05-23 on carry the outer race line. Without them the scores are A 0.753, B 0.555, C 0.747, so the rule would have chosen **A**. A and C differ by less than one record of machine 7. Band A on the test machines, computed here after the fact: found 1, 6, 8 and not 3, 10; 0 main episodes. The result of P7 does not depend on it.
- **Parts A and B share data:** the 220 records of case 11 at 12.8 kHz are in both main sets. Do not add them up.
- **Madrid orders from F4:** allowed by the protocol and physically sound. The orders add up to 14.99, the shaft harmonics confirm 500 rpm within 0.03 %, and own searches in F1 to F3 give 6.14 to 6.16 and 8.83 to 8.85. But by the protocol F1 to F4 are depths of the same bearing. The result means "the rule finds the races once the orders are right", for one bearing per race. With the data sheet stand-in it found none at any depth.
- **Question 4 could not pass on the tuning part.** The criterion asks for 3 more bearings than the hint; the hint already finds 5 of 6. The closure follows from the criterion, not from evidence that no better rule exists. K3 cut false hints from 18 to 3 of 29 for 2 instead of 5 bearings.

## 4. Are cases 9 and 2 one machine?

Probable, not proven. For: same bearing pair and nominal speed; files follow each other without overlap (gap 2021-11-08 to 2021-12-01); level goes on rising on both sides (0.80 to 1.19 and 1.51 to 1.76) and drops on both sides at the two changes; the outer race line continues (3.07, then 3.03 to 3.05). Spectral shape correlates 0.73 and 0.72 across the file gap, against 0.50 to 0.58 across the bearing changes. Against: the files say "Agitator" and "Engine", and twin machines would share bearings, speed and part of the spectrum.

## 5. Circular reasoning

- The labels come from envelope spectra, so "named in x of y labelled records", "days before the label" and the band score measure agreement with another envelope reading. They cannot carry a detection rate.
- In cases 1, 2, 9 and 10 the first record of the file already has the fault label. Lead times to the label are then bounded by the file start. **The 192 days of 2/9 are the distance to the start of a file, not to an onset.** The 281 days to the bearing change are the independent figure, from one bearing of a tuning machine, if the cases are one machine.
- Independent evidence: the bearing change, the silence of the new bearing after it, and the laboratory faults.

## 6. Statistics and fairness

- 0 of 421 records is about three days of a node that measures every 10 min. Months count days with one or two records. Zero episodes in 8.2 machine months holds for that schedule only. Three machines give 0 to 56 %.
- Length explains only part of the silence: at 53 revolutions healthy HUST and UORED bearings still alarm in 37 and 24 % of the pieces. At the node's 10.65 s the factory rate is unknown; healthy laboratory records alarm in 10/15 (HUST) and 14/19 (UORED).
- "Lasting" is defined with hindsight, and one voted alarm on the last record is enough. Case 4 `two_step` rests on 3 voted records.
- **`two_step` is treated unfairly in case 2.** Its reference is the later bearing, whose BPFO window holds the third shaft order. With the bearing's own start as reference (2/9 as one history) it names 92 of 92 instead of 59 of 92, lasting from 2021-05-23. In case 4 its own reference scatters by 5.5 dB, which explains 5 instead of 13. For part A the comparison of false records is empty (0 against 0).
- `level` against a later bearing measures the difference between bearings: case 5 alarms in 77 of 124 healthy records.
- Case 5: in 11 of 23 labelled records `pump_ball.csv` has a clear line at 4.01 orders, 0.3 % above the fourth shaft order. It is less than one spectrum step away, so the shaft rules weaken it. The low hint count is partly a limit of short records, not only a missing fault line.
- Rejection hides no detection except in case 1 (30 records); in case 10 only 4 of the 32 rejected fault records would name the race.

## 7. Claims a reader should not draw

1. "No false alarms in the factory" or a rate for the node.
2. "Damage is reported 192 days early", or early warning in general: on the other machines with a lasting race alarm it came after the label.
3. "The rule fails on healthy bearings of machine 2/9": these are a true early alarm, cross-talk and a speed error.
4. "Band C is better than A."
5. "Madrid confirms the method independently", or that a data sheet order is good enough.
6. "No rule can improve the rolling element hint."
7. "3 of 5 machines" as a detection rate (interval 23 to 88 %).
