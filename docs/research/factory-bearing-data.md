# Bearing diagnosis on factory machines and more bearing types

[Bearing diagnosis](../bearing-diagnosis.md) · [Real damaged bearings](real-bearing-data.md) · [Accuracy improvements](bearing-detection-improvements.md) · [Protocol](../../tools/research/factory_data/PROTOCOL.md)

> **In short**
>
> - **Healthy factory machines stayed quiet.** The rules planned for the firmware gave no race alarm in 421 measurements of healthy bearings on three machines, about four months each. This is a first look, not a false alarm rate: the records last only 1.3 to 2 s, and short records alone make the rules quieter.
> - **Seven of ten damaged bearings were reported before they were changed,** between 4 and 116 days ahead. Six of the seven needed a lower envelope band than the node uses, and three belong to the machines on which that band was chosen. One motor can probably be followed for two years: its damage shows **281 days** before the change.
> - **Wrong input is the biggest risk, not the rules.** Bearing orders that were 6 to 9 % off hid every race fault of the Madrid set. A motor speed that was 0.2 % off caused 60 false alarms in 124 measurements.
> - **Rolling elements: better than we thought when the damage is regular and the orders are right,** and hopeless when the damage leaves no pattern. The pump's real ball fault was visible for about two days, then the pattern was gone.
> - **The learned healthy level did not help here.** It removed no false alarm on the three machines and delayed one real alarm by 8 days.
> - **For the firmware:** keep the planned rules and add a vote over 3 of 5 measurements. Require a measured speed and the maker's orders for the exact bearing.

![Ten rows, one per damaged bearing, with one line per measurement before and after the bearing change. The damaged race is named for most of the time before the change in cases 1, 2, 6 and 9, for the last 4 to 10 days in cases 4, 7 and 8, rarely in cases 3 and 10, and not in case 5, a rolling element fault with a few hints. After the change few race alarms remain except in case 2, which shows many wrong ones; cases 8 and 9 still show rolling element hints.](figures/factory-data/machines.svg)

*Figure 1. All measurements of the ten damaged bearings. Under each name: envelope band and time from the lasting alarm to the change. The new bearings raise almost no race alarms except in case 2, where the speed is slightly wrong ([section 4](#4-wrong-input-does-more-harm-than-the-rules)). Cases 8 and 9 keep giving rolling element hints, which are no alarm. Rejected measurements are not drawn.*

## 1. What was tested

The [protocol](../../tools/research/factory_data/PROTOCOL.md) was written before the first score. Every later change is in its log. All rules were used unchanged.

| Set | Content | Independent units | Licence |
| --- | --- | --- | --- |
| **SCA** [1] | pulp mill in operation: 11 cases with about four months before and four months after a bearing change, one or two measurements a day | 9 machines, 10 damaged bearings | CC BY 4.0 |
| **HUST** [2] | test rig, ball bearings 6204 to 6208, cracks of 0.2 mm, three loads | 33 bearings, 5 of them healthy | CC BY 4.0 |
| **Madrid** [3] | test rig, spherical roller bearing 22205 at 500 rpm, four depths from 7 to 32 µm | 3 damaged bearings, 1 healthy condition | CC BY 4.0 |

| Rule | Meaning |
| --- | --- |
| **Planned** | shaft-locked part removed, unusable measurements rejected, alarm only for the outer or inner race, rolling element and cage as hints |
| **Package R** | the older rules, alarm for every part |
| **Two-step** | planned, and the line must also have risen over the learned healthy level |
| **Level** | total vibration at least twice the learned level, names no part |

An alarm counts when 3 of the last 5 measurements agree (**vote**). It is **lasting** when at least half of all later measurements agree as well.

**The labels are partly circular.** They were set by looking at an envelope spectrum, and our diagnosis is one too. Agreement with them proves little. The independent facts are the bearing change and the quiet bearing after it.

## 2. Factory machines, 2 to 4 kHz

Only three machines were sampled fast enough for the band of our diagnosis.

**Healthy bearings**

| Machine | Measurements | False race alarms, planned | Package R | Level |
| --- | ---: | ---: | ---: | ---: |
| Pump, case 4 | 122 | 0 | 0 | 1 |
| Pump, case 5 | 79 | 0 | 0 | 0 |
| Pump, case 11, two bearings | 220 | 0 | 11, all rolling element | 0 |
| **All** | **421** | **0** | **11** | **1** |

After the vote, no rule raised an alarm in 8.2 machine months. With three machines the 95 % interval for "machines with a false alarm" still reaches from 0 to 56 %. A node that measures every 10 minutes takes 421 measurements in three days.

**Damaged bearings**

| | Case 4, inner race | Case 5, rolling element |
| --- | --- | --- |
| Named by the planned rules | 13 of 18 labelled measurements | hint in 6 of 23 |
| Lasting alarm before the change | **10 days** | none |
| Against the label | 7 days later | — |
| Two-step rule | 5 of 18, 2 days before the change | — |
| Level | never | 3 of 23, no vote |

In case 4 the inner race line climbs steadily from 12 to 25 dB in 16 days.

### How much of the silence comes from short records?

![Two charts. Left: the share of healthy laboratory bearings with a false race alarm grows with the record length, for UORED from 6 to 74 % and for HUST from 20 to 67 %; the factory machines stay at 0 % for 22, 37 and 53 revolutions. Right: damaged races are named in 89 to 100 % at every length.](figures/factory-data/record-length.svg)

*Figure 2. The same laboratory records, whole and cut to the length of the factory records. Bars are 95 % intervals over pieces. They are too narrow, because pieces of one bearing are not independent.*

- **A part of it.** Cutting laboratory records to 22 to 53 revolutions lowers their false alarms from about 70 % to between 6 and 37 %.
- **Not all of it.** At the same length the factory machines are still quieter.
- **In seconds:** healthy laboratory records of 10 s raise a race alarm in 10 of 15 (HUST) and 14 of 19 cases (UORED), pieces of about 2 s in 22 of 60 and 18 of 75 ([table](../../tools/research/factory_data/results/length_summary.csv), 53 revolutions). So these false alarms do depend on the record length.
- **The node measures 10.65 s.** Its false alarm rate on such machines remains unknown.
- **Short records lose little here:** the damaged races of HUST and Madrid are strong.

## 3. Slower machines in a lower band, exploratory

Six more machines were sampled at 0.5 to 6.4 kHz. For them the envelope used the upper three quarters of the usable range, for example 0.5 to 2 kHz at a sampling rate of 5.12 kHz. The band was chosen on two machines (2/9 and 7) and frozen. Pump 8/11 belongs to both parts.

| Five test machines | Result |
| --- | --- |
| False race alarms on healthy bearings, planned | 9 of 1,736 measurements, **0 after the vote** in 22.9 machine months |
| Damaged race found | **3 of 5** (cases 1, 6, 8), interval 23 to 88 % |
| Not found | case 3 (98 rpm, sampled at 512 Hz) and case 10 |
| Healthy bearing beside a damaged one | 18 of 642 measurements, 2 alarms after the vote on 2 of 4 machines |

- **The band hardly matters.** The runner-up, 1 to 2 kHz, finds the same three machines and also gives no false alarm after the vote. The choice was close and was influenced by wrong labels in case 9.
- **A damaged neighbour can be named at the wrong bearing.** On pump 8 all 10 alarms of the healthy bearing fall into the four days of the fault next to it.
- **The level rule adds something:** it reports case 3 (25 days before the change), which the race rules miss. It also reports the healthy bearing of that machine twice.

### Two years of one motor

![Outer race score and vibration level of one motor from April 2020 to July 2022. The score rises above 16 dB in May 2020, falls after the bearing change in July 2020 and stays low for ten months. It rises again in May 2021, 281 days before the next change in March 2022. The fault label starts only in December 2021. The level doubles only around December 2021.](figures/factory-data/motor-history.svg)

*Figure 3. Cases 9 and 2 in one line, drive side bearing. Looked at after the results were known.*

- **The alarm lasts from 23 May 2021 to the bearing change on 1 March 2022.** Only 5 of the 318 measurements before it were alarmed.
- **The data set calls these months healthy.** They look like false alarms in the tables but are very probably right.
- **The level doubles only 87 days before the change,** so the race line is the earlier sign here.
- **One machine or two?** Bearings, speed, dates, level and spectra fit together. The files name an agitator and an engine, so it is probable and not proven. It is also one of the two machines on which the band was chosen.

## 4. Wrong input does more harm than the rules

![Two envelope spectra. Top: Madrid outer race fault with a line of 31 dB at order 6.14, while the rule searches around 5.65. Bottom: HUST 6206 ball fault with a line of 49 dB at 4.71, while the rule searches around 4.92.](figures/factory-data/bearing-orders.svg)

*Figure 4. Two strong faults that were missed because the bearing orders were wrong. The shaded range is where the rule looks.*

| Input | What was wrong | Effect |
| --- | --- | --- |
| **Bearing orders, Madrid** | the maker's values were not found, so those of another maker for the same size were used (14 rollers instead of 15) | 0 of 6 race records named; with the orders measured on the deepest faults 6 of 6 |
| **Bearing orders, HUST 6206** | the ball order in the data paper is 4.2 % above the measured one | the clearest ball fault of the set gets no ball hint, but a race alarm |
| **Speed, motor 2/9** | 1162 rpm is a nominal value; the shaft turns about 0.2 % faster | 60 inner race alarms and 54 ball hints in 124 measurements of the new bearing; with the speed corrected 2 and 0 |

- **The same bearing size from another maker is not enough.** The search window is ±2.5 %.
- **The speed must be measured.** The fifth shaft order falls into the inner race window of a 6310. At 0.2 % error it is no longer removed. Our requirement of ±0.5 % is too loose for such bearings.

### Tested: a notice for a strong line that fits no part

**Result: not worth building in this form.** The idea was a notice "strong line at order 6.14, check the bearing data or the speed". Rule, limit (20 dB) and criterion were [written down](../../tools/research/factory_data/unexplained_line/PROTOCOL.md) before the only run on 2026-12-23. The failing cases themselves were known.

| Records | Input | With notice |
| --- | --- | ---: |
| Madrid race faults | wrong bearing orders | **3 of 6** |
| HUST 6206 ball fault | wrong ball order | 3 of 3 |
| Motor 2/9, new bearing | speed 0.2 % low | **0 of 124** |
| HUST race faults | all orders 6 or 8 % off on purpose | 113 of 120 |
| The same HUST race faults | right | **23 of 30** |
| Healthy factory bearings, 2 to 4 kHz | right | 0 of 421 |
| Healthy HUST bearings | right, except the ball order of the 6206 | **6 of 15** |
| Healthy Madrid bearing | right | 0 of 3 |

- **It cannot tell wrong data from damage.** A damaged bearing also has strong lines outside the ranges of its parts, so the notice also appears with right orders: 77 % of the records against 94 % with wrong ones.
- **It misses the wrong speed.** The leftover fifth shaft order lies inside the range of the inner race, so the rule takes it for explained.
- **Two of the six healthy HUST notices are right:** they lie at the measured ball order of the 6206, where the data paper is wrong. The other four have no known wrong input.
- **The factory silence proves little,** because those records are short.
- **What remains:** ask for the maker's orders of the exact bearing and measure the speed. The setup cannot leave this check to the signal.

## 5. More bearing types

**HUST**

**Counting rule:** each bearing has three records, one per load. A bearing counts when **at least 2 of its 3 records** say so. This holds for damaged and healthy bearings alike. A rejected record counts as no. The other columns show how the numbers change with a looser or stricter rule.

| Planned rules | Bearings, 2 of 3 records | 95 % interval | At least one record | Every record | Records |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single race fault found | **10 of 10** | 72 to 100 % | 10 | 10 | 30 of 30 |
| Outer race in a double fault | 6 of 10 | 31 to 83 % | 8 | 6 | 20 of 30 |
| Inner race in a double fault | 7 of 9 | 45 to 94 % | 7 | 6 | 20 of 27 |
| Single ball fault, hint | 3 of 4 | 30 to 95 % | 3 | **2** | 8 of 12 |
| Ball in a double fault, hint | 2 of 9 | 6 to 55 % | 4 | 2 | 8 of 27 |
| Wrong race named on a damaged bearing | 8 of 28 | 15 to 47 % | 13 | 3 | 24 of 84 |
| **Healthy, false race alarm** | **3 of 5** | 23 to 88 % | **4** | 3 | 10 of 15 |

- **Single race faults do not depend on the rule.** Single ball faults drop to 2 of 4 under "every record", because one record of the 6207 was rejected.
- **Healthy bearings look worse under "at least one record":** 4 of 5 (interval 38 to 96 %). Only the 6204 stays quiet.
- **Two inner races in double faults were missed** because their records were rejected for clipping.

The false alarms of the healthy bearings lie at the inner race order of each type, not at foreign lines. New bearings on this rig show their own race. This is a case for a learned level, which cannot be tested here because there is no earlier healthy record.

**Madrid**, with the corrected orders and the first 10.65 s of each record:

- **Races:** 6 of 6 records named, down to 7 µm depth, always alone or with a ball hint.
- **Rolling element:** a hint at all four depths. The visible sign is the **cage line**, because the damaged roller passes the load zone once per cage turn.
- **Healthy:** 0 of 3 records with an alarm.

It is one bearing per race, and its orders were read from its own deepest fault. So the result shows what the rules do with correct data, not an independent hit rate.

## 6. Why rolling element faults are missed

![Two charts. Left: the ball line at twice the spin is 35 to 46 dB for HUST ball faults against 9 to 21 dB for healthy bearings, while UORED and Ottawa ball faults lie in the same range as healthy ones. Right: the pump's ball score is above 16 dB on 1 and 2 June 2021 and below afterwards, while the vibration level stays at about twice the learned level.](figures/factory-data/rolling-elements.svg)

*Figure 5. Left: tuning records only. Right: the pump with a real ball fault.*

| Set | What the spectrum shows | Reason for a miss |
| --- | --- | --- |
| HUST | twice the spin with cage sidebands, 35 to 46 dB | wrong order in the paper (6206) |
| Madrid | the cage line, 20 to 30 dB | none missed |
| Pump, case 5 | lines at 2.005, 4.01, 6.02 and 8.02 orders for about two days, then no pattern at twice the level | too close to shaft orders 2 and 4 for a 1.3 s record, then the regular pattern ends |
| UORED | the same as healthy bearings of that rig | unreliable speeds |
| Ottawa | **nothing in seven bands up to 16 kHz** | the damage leaves no pattern |

**The pump:** the lines are 0.27 % above whole shaft orders, and the shaft line itself is exact. So this is the ball and not the shaft. A record of 10.65 s would separate the two.

**No better rule was found.** Three candidates were written down first and then scored on tuning records:

| Rule | Damaged bearings found, of 6 | Healthy records with a false hint, of 29 |
| --- | ---: | ---: |
| Hint today, simplified | 5 | 18 |
| Cage must confirm the ball | 3 | 10 |
| Order free within ±6 % | 5 | 20 |
| Line in three bands at once | 2 | **3** |

None could reach the goal of three more bearings, because the hint already finds five of six there. The test records were therefore not used. The last rule deserves its own test as a way to **fewer false hints**, not to more finds.

## 7. Verdict per criterion

| # | Criterion, fixed beforehand | Result |
| ---: | --- | --- |
| P1 | at most 1 false alarm per machine and month, 2 to 4 kHz | **passed:** 0 in 8.2 months, short records |
| P2 | the learned level halves the false alarms and loses nothing | **failed:** nothing to halve, case 4 no longer found |
| P3 | ball fault of the pump hinted in half of the labelled measurements | **failed:** 6 of 23, healthy 0 of 79 |
| P4 | alarm before the fault label, 2 to 4 kHz | **failed:** 7 days after it in case 4 |
| P5 | HUST: races in 80 %, at most 1 of 5 healthy with an alarm | **failed:** 10 of 10 races, but false race alarms on 3 of 5 healthy bearings (2 of 3 records), 4 of 5 with at least one record |
| P6 | Madrid: races from the second depth on, healthy quiet | **passed** after the orders were corrected |
| P7 | lower band: 3 of 5 machines, at most 1 false alarm per month | **passed:** 3 of 5 and 0 |

## 8. What this means for the firmware

| Item | Recommendation |
| --- | --- |
| Planned rules | **keep** |
| Vote, 3 of 5 measurements | **add:** it removes the 9 single false alarms in section 3 and costs 2 measurements |
| Speed | **measure it.** No diagnosis with a nominal motor speed. Tighten the requirement from ±0.5 % to about ±0.1 % (estimate: 0.2 % fails, smaller errors were not tested), or remove shaft lines with a tolerance |
| Bearing data | the setup must ask for the **maker's orders of the exact bearing** and must not offer values of the same size |
| Learned level as a condition for the alarm | **no.** Report "risen" as extra information, and let the race rule alarm by itself |
| Level twice the learned level | keep as a second notice beside the race rule |
| Rolling element and cage | stay hints |
| Several nodes on one shaft | show the strongest bearing first |
| Next studies | ball line in three bands; false alarms with 10.65 s records on our own machines |

### Tested later: one axis per cycle

**Result: later, not blind, but the criteria fixed beforehand were not met.** Diagnosing one axis per cycle instead of three saves energy ([what is left to save](../firmware/interval-energy-explained.md#what-is-left-to-save)). The question was what it costs in detection. The [protocol](../../tools/research/factory_data/axis_in_turn/PROTOCOL.md) was written on 2026-12-25 before the run. No diagnosis rule changed.

- **In turn:** x, y, z, x, …
- **In turn, with a repeat on a finding:** when an axis names a race, the next cycles measure the same axis again, at most four times, until the vote decides. This costs no more energy.

![Two charts. Left: for seven damaged bearings the lasting alarm comes 2 to 14 cycles later when the axes take turns and 0 to 7 cycles later with repeats on a finding. Right: the computed mean time from the start of a damage to the alarm is 2.0, 7.0 and 3.0 cycles when every measurement names the damage, and 6.3, 19.9 and 12.0 when half of them do.](figures/factory-data/axis-in-turn.svg)

*Figure 6. Delay in measuring cycles. The recorded bearings have one axis; the other two are taken as quiet, and the recorded axis is tried at each of the three places of the turn.*

| Seven damaged bearings that are found today | All axes, as today | In turn | In turn, with repeats |
| --- | ---: | ---: | ---: |
| Lasting alarm before the bearing change | 7 | 7, at every place | 7, at every place |
| Delay of that alarm, mean (range) | – | 5.9 cycles (2 to 14) | **1.8 cycles** (0 to 7) |
| Voted in at least half of the labelled measurements | 7 | **5 to 6** | **5 to 6** |
| False alarms after the vote, healthy bearings without machine 2/9 | 0 | 0 | 0 |

| Criterion, fixed beforehand | In turn | With repeats |
| --- | --- | --- |
| Finds every damage that is found today | **failed:** case 9 at every place, case 4 at one | **failed:** the same |
| No more false alarms than today | passed | passed |
| Repeats halve the delay | | **failed narrowly:** 3.6 against 8.0 cycles when 90 % of the measurements name the damage, but 5.9 against 11.4 at 70 % |

- **What the misses mean, seen after the result:** case 9 is at the limit already today (81 of 159 measurements, one more than half). Case 4 has only 6 to 8 labelled measurements left on one axis. Both still get a lasting alarm. The criterion counts shares, and few measurements make them coarse.
- **Not to be converted into hours.** The recordings hold one or two measurements a day, the node measures every 10 minutes. In the computed case with 90 % the alarm comes after 8.0 cycles in turn and 3.6 with repeats, so 80 and 36 minutes at 10 min, but only if the errors are independent. Errors 10 minutes apart are probably alike, and then repeats help less.
- **The computed case lets one axis see the damage,** as in the recordings. The protocol did not say so clearly. If all three axes see it, the review finds that repeats halve the delay at 70 % as well. The first criterion fails either way.
- **False alarms are hardly tested by the recordings:** there was none to lose. Computed for independent errors in 10 % of the measurements, 19 instead of 58 alarms per month remain in turn, because fewer diagnoses are made. Repeats do not raise that number (19).
- **Consequence:** nothing was changed in the firmware. If the axes shall take turns to reach the battery target, repeat on a finding is the better form. That is a decision of the owner.

## 9. Limits

- **Three machines and 8.2 months** at 2 to 4 kHz. Everything about the slower machines is exploratory.
- **Records of 1.3 to 4 s,** once or twice a day (two very slow machines: 16 and 26 s). The node takes 10.65 s.
- **Fault labels** start with the first record of the file in cases 1, 2, 9 and 10. A lead time to the label means little there, and the time to the change is a lower limit.
- **Rejected measurements:** in case 1 the check for signal dropouts rejects 10 to 26 % because of the coarse steps of slowly sampled data. In cases 7 and 10 up to 26 % lie far below the learned level, probably because the machine stood still.
- **Not independent:** the 220 measurements of case 11 are in sections 2 and 3. Do not add them.
- **Sensor and mounting** are those of the data sets, not ours.

## 10. Review

The key numbers were recomputed independently with separate code and without knowledge of the conclusions ([review](../../tools/research/factory_data/results/review.md)). All verdicts for HUST and Madrid and all counts per factory machine were reproduced; one learning record of a neighbour bearing differs. It listed ten errors and artefacts in the first version, among them a level comparison across sampling rates, a wrong statement on the record length and the speed error of motor 2/9. They are corrected or named here, and the changes are in the protocol log. It did not recompute the pattern tables of section 6.

## 11. Rebuild

The signals stay local in `docs/lokal/datasets/`. Sources, sizes, dates and SHA-256 of all 139 files are in [downloads.json](../../tools/research/factory_data/results/downloads.json).

```powershell
$py = "<main checkout>\.venv\Scripts\python.exe"; $data = "<main checkout>\docs\lokal\datasets"
cd tools\research\factory_data
& $py -I fetch.py get --data $data                                    # 2.34 GB, checks the hashes
& $py -I test_chain.py $data
foreach ($s in "sca", "hust", "upm") { & $py -I run_records.py --data $data --set $s }
foreach ($b in "A", "B", "C") { & $py -I run_records.py --data $data --set sca --band $b --cases 2 7 9 --name "tune_$b" }
& $py -I choose_band.py
foreach ($b in "A", "C") { & $py -I run_records.py --data $data --set sca --band $b --cases 1 3 6 8 10 11 --name "test_$b" }
& $py -I join_lower.py                                                # tune_C and test_C to records_sca_lower.csv
& $py -I evaluate_sca.py results\records_sca_node.csv node
& $py -I evaluate_sca.py results\records_sca_lower.csv lower
& $py -I evaluate_lab.py
& $py -I posthoc.py --data $data
foreach ($s in "check_upm", "check_hust", "pump_ball", "length_check", "figure_spectra") { & $py -I "$s.py" $data }
& $py -I ball_patterns.py $data tune; & $py -I ball_candidates.py
& $py -I figures.py
& $py -I axis_in_turn\axis_in_turn.py; & $py -I axis_in_turn\figure.py
```

## References

1. A. Lundström, M. O'Nils: "Factory-Based Vibration Data for Bearing-Fault Detection", Data 8 (2023) 115, [article](https://www.mdpi.com/2306-5729/8/7/115), [data](https://data.mendeley.com/datasets/tdn96mkkpt/1), DOI 10.17632/tdn96mkkpt.1.
2. N. D. Thuan, H. S. Hong: "HUST bearing: a practical dataset for ball bearing fault diagnosis", BMC Research Notes 16 (2023) 138, [data](https://data.mendeley.com/datasets/cbv7jyx4p9/3), DOI 10.17632/cbv7jyx4p9.3. The order table was read in the preprint.
3. C. R. Soto-Ocampo and others: "Bearing database - Evaluation of isolated cases", [Zenodo](https://zenodo.org/records/8241764), DOI 10.5281/zenodo.8241764, with the [article](https://doi.org/10.3390/math11163498).
4. Orders of an SNR 22205EAKW33, first used for the Madrid bearing: [data sheet](https://docs.rs-online.com/6adb/A700000013906761.pdf).
