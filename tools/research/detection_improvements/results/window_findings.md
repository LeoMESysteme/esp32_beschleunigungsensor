# Window length, sampling rate and band, axes: findings

[Summary of the study](../../../../docs/research/bearing-detection-improvements.md) · [Independent review](review_findings.md) · [Extensions](ext_findings.md) · [Signal features](features_findings.md) · [Bearing diagnosis](../../../../docs/bearing-diagnosis.md) · [Glossary](../../../../docs/glossar-fehlersuche.md)

> **Research record of 2026-12-21.** Nothing on this page is in the firmware.

| | |
| --- | --- |
| Question | Does another window length, a higher sampling rate, a wider band or three axes make the diagnosis more accurate? |
| Data | 368 [public lab recordings](../../../../docs/research/real-bearing-data.md#1-data): CWRU, Ottawa, UORED and Paderborn (CC BY-NC); a small simulation for weak faults |
| Result | No. 5 s finds the same race faults as the full record (21 of 21), but in simulation it misses a weak outer race fault that 10.65 s finds in 8 of 9 windows |
| Outcome | Nothing changed: **keep 10.65 s, 10 kHz, 2–4 kHz and one axis**. 5 s (644 instead of 388 days, calculated) and three axes: try on machine data |
| Rebuild | `window_length.py`, `window_sim.py`, `window_band.py`, `window_axes.py` ([commands](#reproduce)) |
| Battery days | From the energy model of 2026-12-21 (388 days for the default). The [present model](../../../../docs/firmware/interval-energy-budget.md) gives 374; compare the variants, not the totals |
| Corrected 2026-12-22 | extra suspects of the CWRU measuring points, Ottawa and UORED records found at 4 s, reason for trying 5 s |

Terms: *Tune part* and *test part* are the records used for choosing parameters and the records held out for scoring ([split](../../../../docs/research/bearing-detection-improvements.md#11-data-and-the-held-out-split)). *Found* means the damaged part is among the suspects, *alone* that it is the only suspect. *Package R* is the rule set that every variant is compared with ([rules](../../../../docs/firmware/order-analysis-design.md#39-other-geometries-and-the-package-r-rules)). In the tables *w* and *m* count records with a wrong part and missed records.

Detection improvement study, prefix `window_`, 2026-12-21. Chain: package R, main speed path, unchanged `analysis.analyse()`. Split as fixed in `common.py`. All Paderborn numbers are **Paderborn (CC BY-NC; clarify with KAt before product use)**; this also applies to the Paderborn rows of every `window_*.csv`.

**In short**

- **None of the three topics makes the detection more accurate on the held-out records.** The window length trades found faults against false calls, the sampling rate changes nothing, and wider or higher bands are worse than 2-4 kHz.
- **Window length:** keep 10.65 s as the default. A longer window raises the contrast of every stable line, the fault lines and the machine's own lines alike. On the real records 5 s finds the same race faults as 10 s (21 of 21 on the test part of CWRU, Ottawa inner and combined, UORED), but in simulation the weakest detectable fault grows by about a factor 1.4 per halving. 5 s is a battery setting worth a trial on machine data (644 instead of 388 days). Two cycles accumulated do not help ball faults on real data.
- **Sampling rate and band:** 13.33 kHz and 26.67 kHz with the 2-4 kHz band give the baseline within one record. Bands up to 6 kHz were not chosen on the tune part in any leave-one-dataset-out rotation. Drop.
- **Axes:** no public set has several axes at one bearing, so there is no fair test. CWRU's second and third measuring points add no found fault and two more extra suspects (files 145 and 235). Three axes cost 1.83 s more CPU and about 20 % of the battery life. Keep one axis; try on machine data.

## A. Window length

Method (`window_length.py`): each cached record is cut into non-overlapping windows of 2, 4, 5, 6 and 8 s; "full" is the whole record (CWRU 10.0 s, Ottawa and UORED 9.9 s, Paderborn 3.9 s). Paderborn is too short for more than "2 s" (two windows of 1.95 s) and "full". "First" uses the first window of each record; "all" uses every sub-window and is **not independent** (same bearing, same run). Nothing was tuned, so the test part is a plain measurement. Cells: found / valid (wrong, missed) for damaged bearings, false calls / valid for healthy ones; 95 % Wilson intervals are in `window_length_summary.csv`.

### Test part, first window of each record

| Data set | Type | 2 s | 4 s | 5 s | 6 s | 8 s | full (baseline) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CWRU | outer | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| CWRU | inner | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| CWRU | ball | 1/2 (0w 1m) | 1/2 (1w) | 1/2 (1w) | 1/2 (1w) | 1/2 (1w) | 1/2 (1w) |
| CWRU | healthy, false | 0/1 | 0/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| Ottawa | inner | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| Ottawa | combined | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| Ottawa | outer | 0/4 (1w 3m) | 1/4 (2w 1m) | 0/4 (2w 2m) | 0/4 (3w 1m) | 0/4 (4w) | 0/4 (4w) |
| Ottawa | ball | 0/4 (4m) | 0/4 (2w 2m) | 0/4 (2w 2m) | 0/4 (2w 2m) | 0/4 (2w 2m) | 0/4 (2w 2m) |
| Ottawa | healthy, false | 0/4 | 0/4 | 0/4 | 0/4 | 1/4 | 0/4 |
| UORED | inner | 3/4 (1w) | 3/4 (1w) | 4/4 | 4/4 | 4/4 | 4/4 |
| UORED | outer | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |
| UORED | ball | 0/4 (4m) | 1/4 (3m) | 1/4 (3m) | 1/4 (3m) | 1/4 (1w 2m) | 2/4 (1w 1m) |
| UORED | cage | 0/4 | 1/4 | 0/4 | 0/4 | 0/4 | 0/4 |
| UORED | healthy, false | 5/8 [31-86 %] | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 [68-100 %] |
| Paderborn (CC BY-NC) | outer | 36/40 [77-96 %] | – | – | – | – | 39/40 [87-100 %] (3.9 s) |
| Paderborn (CC BY-NC) | inner | 30/40 [60-86 %] | – | – | – | – | 34/40 [71-93 %] (3.9 s) |
| Paderborn (CC BY-NC) | healthy, false | 2/40 [1-16 %] | – | – | – | – | 18/40 [31-60 %] (3.9 s) |

Paired against the full record, test part (better / same / worse): 2 s: CWRU 2/6/0, Ottawa 2/18/0, UORED 9/12/3, Paderborn 21/91/8. 5 s: CWRU 0/8/0, Ottawa 2/18/0, UORED 0/23/1. 8 s: CWRU 0/8/0, Ottawa 2/17/1, UORED 0/23/1. "Better" at 2 s is mostly a false call that disappeared; "worse" is a lost detection.

### All sub-windows, test part (not independent)

| Data set | Type | 2 s | 4 s | 5 s |
| --- | --- | ---: | ---: | ---: |
| CWRU | outer / inner | 15/15, 10/10 | 6/6, 4/4 | 6/6, 4/4 |
| CWRU | ball | 6/10 | 2/4 | 3/4 |
| CWRU | healthy, false | 0/5 | 1/2 | 1/2 |
| Ottawa | inner / combined | 20/20, 18/20 | 8/8, 8/8 | 8/8, 8/8 |
| Ottawa | outer | 3/20 (8w 9m) | 2/8 | 2/8 |
| Ottawa | ball | 1/20 | 0/8 | 0/8 |
| Ottawa | healthy, false | 0/20 | 0/8 | 0/8 |
| UORED | inner | 11/20 (9w) | 6/8 | 7/8 |
| UORED | outer | 20/20 | 8/8 | 8/8 |
| UORED | ball / cage | 1/20, 2/20 | 1/8, 2/8 | 1/8, 0/8 |
| UORED | healthy, false | 27/40 [52-80 %] | 16/16 | 16/16 |
| Paderborn (CC BY-NC) | outer / inner | 71/80, 60/80 | – | – |
| Paderborn (CC BY-NC) | healthy, false | 5/80 [3-14 %] | – | – |

### Tune part, first window (for comparison; nothing was tuned)

| Data set | Type | 2 s | 5 s | full |
| --- | --- | ---: | ---: | ---: |
| Ottawa | inner / combined | 8/8, 7/8 | 8/8, 8/8 | 8/8, 8/8 |
| Ottawa | outer / ball | 0/8, 0/8 | 0/8, 0/8 | 0/6, 0/7 |
| Ottawa | healthy, false | 0/8 | 0/8 | 1/8 |
| UORED | inner / outer | 5/6, 2/6 | 5/6, 2/6 | 6/6, 3/6 |
| UORED | ball | 0/6 | 3/6 | 5/6 |
| UORED | healthy, false | 6/12 | 8/12 | 11/12 |
| Paderborn (CC BY-NC) | outer / inner | 37/40, 31/40 | – | 40/40, 40/40 |
| Paderborn (CC BY-NC) | healthy, false | 5/40 | – | 22/40 |

### What the numbers say

- **Race faults are found from 4 to 5 s on.** On the test part, the strong race faults of CWRU, Ottawa (inner, combined) and UORED give 21 of 21 at 5 s and at full length. At 2 s UORED inner falls to 3 of 4 (11 of 20 over all sub-windows) and Paderborn loses 7 of 80 (outer 39 to 36, inner 34 to 30 of 40).
- **A longer window also raises the false calls.** The contrast of any line that stays at its order grows by about 3 dB per doubling of the window. That holds for a fault line and for the machine's own lines (shaft harmonics, mains). Paderborn healthy: 2 of 40 false at 1.95 s, 18 of 40 at 3.9 s (the line at order 4.000). UORED healthy: 5 of 8 at 2 s, 8 of 8 from 4 s; tune part 6, 8, 11 of 12 at 2 s, 5 s, full. So the window length moves along the trade-off between found and false; it does not improve it. The false calls need the rule changes of the other packages (whole-order notch, alarm on a rise), not a shorter window.
- **Ball faults:** only UORED shows a gain with length (tune 0, 3, 5 of 6 at 2 s, 5 s, full; test 0, 1, 2 of 4), within noise for the test part alone. Ottawa ball (0 of 4) stays unfound at any length, UORED cage too except for 1 of 4 at 4 s; CWRU 1 of 2 at any length.
- **Ottawa outer race** stays unfound at any length except for 1 of 4 at 4 s (the wrong part appears more often the longer the window).

### Accumulating two cycles

`window_length.py`, `window_util.accumulate()`: power average of the envelope order spectra of windows with the same number of revolutions, then the unchanged rules. Compared: one half of a record, two halves accumulated, and the whole record analysed coherently. Test part:

| Data set | Type | one half | two halves accumulated | whole, coherent |
| --- | --- | ---: | ---: | ---: |
| CWRU | outer / inner / ball | 3/3, 2/2, 1/2 | 3/3, 2/2, 1/2 | 3/3, 2/2, 1/2 |
| CWRU | healthy, false | 1/1 | 0/1 | 1/1 |
| Ottawa | inner / combined | 4/4, 4/4 | 4/4, 4/4 | 4/4, 4/4 |
| Ottawa | outer / ball | 0/4, 0/4 | 0/4, 0/4 | 0/4, 0/4 |
| Ottawa | healthy, false | 1/4 | 0/4 | 0/4 |
| UORED | inner / outer | 4/4, 4/4 | 3/4, 4/4 | 4/4, 4/4 |
| UORED | ball / cage | 1/4, 0/4 | 0/4, 0/4 | 2/4, 1/4 |
| UORED | healthy, false | 8/8 | 8/8 | 8/8 |
| Paderborn (CC BY-NC) | outer | 36/40 | 34/40 [71-93 %] | 39/40 |
| Paderborn (CC BY-NC) | inner | 30/40 | 29/40 [57-84 %] | 35/40 |
| Paderborn (CC BY-NC) | healthy, false | 2/40 | 0/40 [0-9 %] | 16/40 |

Paired against one half, test part: accumulated 6 better / 158 same / 8 worse; whole 11 / 140 / 21. Tune part: accumulated 7 / 180 / 9; whole 17 / 146 / 33.

Paderborn (CC BY-NC), real separate measurements of one bearing and condition accumulated (records cut to the same number of revolutions, so the single-cycle column differs slightly from the baseline):

| Split | Type | 1 cycle | 2 cycles | 4 cycles |
| --- | --- | ---: | ---: | ---: |
| test | outer | 39/40 | 19/20 | 7/8 |
| test | inner | 36/40 [77-96 %] | 14/20 [48-86 %] | 6/8 |
| test | healthy, false | 16/40 [26-55 %] | 4/20 [8-42 %] | 1/8 |
| tune | outer | 40/40 | 20/20 | 8/8 |
| tune | inner | 39/40 | 18/20 | 6/8 |
| tune | healthy, false | 21/40 | 9/20 | 3/8 |

- The power average lowers the false calls (the chance peaks and unstable lines shrink) and loses detections at the fixed 16 dB threshold: lines that move by a spectrum step between cycles are averaged down. It never found an additional ball fault.
- A coherent window of twice the length gains about 3 dB for a weak line. That is the simulation result below; on real data it also doubles the false calls.

### Simulation (signal-level, reduced seed set)

`window_sim.py`: `study.tally()`, default bearing, 1500 rpm constant, bench background, 10 seeds from 100 per cell, hits of 10 (9 valid at 10.65 s). The cached simulated spectra cannot answer a window question, so this is a separate run. Healthy false calls: 0 in every cell.

| Impact size | 2 s outer / inner / ball | 5 s | 10.65 s | 21.3 s |
| --- | ---: | ---: | ---: | ---: |
| 0.010 g | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 1 / 10 / 0 |
| 0.014 g | 0 / 0 / 0 | 0 / 7 / 0 | 8 / 9 / 0 (of 9) | 10 / 10 / 7 |
| 0.020 g | 2 / 9 / 0 | 10 / 10 / 8 | 9 / 9 / 9 (of 9) | 10 / 10 / 10 |

Each doubling of the window lowers the smallest found impact by about a factor 1.4 (3 dB). A ball fault found at 0.02 g in 10.65 s is found at 0.014 g in 21.3 s. The cage fault was not found at these sizes. The existing `trials.csv` (20 seeds) shows the same for 1, 2, 5 and 10.65 s.

### Battery and CPU

Energy model `interval_energy/budget.py` (`window_energy.csv`); the measurement time scales recording and computing. Days with 7 Ah; "tuned" is the tuned firmware with LoRa SF7, "port" the direct port with Wi-Fi. CPU and memory from `order_analysis/budget.py` (one axis, 1500 rpm). All of this is an estimate, nothing was measured on the board.

| Window | Cycle charge, tuned (mAh) | Tuned, 10 min (days) | Tuned, 1 h (days) | Port, 10 min (days) | Order analysis CPU (ms) | Work memory (KiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 s | 0.024 | 1001 | 2058 | 258 | 157 | 87 |
| 4 s | 0.039 | 730 | 1803 | 204 | 316 | 175 |
| 5 s | 0.046 | 644 | 1701 | 185 | 386 | 194 |
| 6 s | 0.054 | 576 | 1610 | 169 | 498 | 310 |
| 8 s | 0.068 | 476 | 1457 | 144 | 637 | 349 |
| 10.65 s | 0.088 | 388 | 1296 | 121 | 913 | 593 |
| 21.3 s (two cycles in one) | 0.168 | 222 | 905 | 73 | 1848 | 1186 |

### Recommendation A

| Idea | Verdict | Reason |
| --- | --- | --- |
| Keep 10.65 s as the default | **keep** | 388 days at 10 min with the tuned firmware meets the 365 day target; 3 dB more margin for weak faults than 5 s in simulation; UORED ball faults gain with length |
| 5 s for race faults only | **try on machine data** | same race detections on the test part (21 of 21), +66 % battery life (644 days), fewer false calls on the UORED tune part (8 instead of 11 of 12; test part 8 of 8 at both lengths); but weaker faults are lost in simulation (0.014 g outer race: 0 of 10 at 5 s, 8 of 9 at 10.65 s) and the 900 rpm misses of Paderborn come from too few revolutions |
| 2 s | **drop** | loses race faults (Paderborn 73 to 66 of 80, UORED inner 11 of 20 sub-windows) |
| Two cycles accumulated (power average) | **drop** as a detection aid | no ball fault gained, inner race lost on Paderborn (36 of 40 to 14 of 20); it is a false-call filter and belongs to the alarm logic (a suspect in several cycles), which the other packages cover |
| One coherent 21.3 s window | **drop** at 10 min, **try on machine data** at 1 h | +3 dB for weak faults in simulation only; 222 days at 10 min, 905 days at 1 h; 1.85 s CPU is at the edge of the 2 s allowance; 1.2 MiB work memory |

## B. Sampling rate and band

Method (`window_band.py`): the raw records (CWRU 12 or 48 kHz, UORED 42 kHz, Paderborn 64 kHz, Ottawa 200 kHz) are resampled to 10, 13.333 and 26.667 kHz with the polyphase filter of `inputs.py`; `analysis.analyse()` runs with its rate constant set to that rate and nothing else changed. The 10 kHz control reproduces the cache: **0 of 368 records differ**. The sensor's response above 6 kHz is **not modelled**, and the CWRU fault files (12 kHz) have no content above 6 kHz and filtered content near it.

**Choice on the tune part only.** Criterion, fixed before the test part was scored: mean over the data sets of (found rate on damaged records minus false call rate on healthy records).

| Variant | Criterion, tune part (three data sets) |
| --- | ---: |
| 26.7 kHz, 2-4 kHz | 0.200 |
| 13.3 kHz, 2-4 kHz | 0.192 |
| **10 kHz, 2-4 kHz (baseline)** | 0.164 |
| 13.3 kHz, 2-6 kHz | 0.083 |
| 26.7 kHz, 2-6 kHz | 0.079 |
| 13.3 kHz, 3-5 kHz | 0.065 |
| 13.3 kHz, 3-6 kHz | 0.057 |
| 13.3 kHz, 2-5 kHz | 0.008 |
| 10 kHz, 3-4.9 kHz | -0.043 |
| 10 kHz, 2-4.9 kHz | -0.061 |
| 26.7 kHz, 4-6 kHz | -0.103 |
| 13.3 kHz, 4-6 kHz | -0.124 |

The three 2-4 kHz variants differ by one or two records of 196 (paired against the baseline: 13.3 kHz 1 better, 26.7 kHz 2 better, 0 worse), which is noise from the different filter. **Leave one data set out:** the choice is 2-4 kHz in all four rotations (at 26.7 kHz three times, at 13.3 kHz when Paderborn is left out); no band above 4 kHz was chosen.

### Test part

| Data set | Type | 10 kHz 2-4 (baseline) | 13.3 kHz 2-4 | 26.7 kHz 2-4 (chosen) | 13.3 kHz 2-6 | 13.3 kHz 3-6 | 13.3 kHz 4-6 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CWRU | outer / inner | 3/3, 2/2 | 3/3, 2/2 | 3/3, 2/2 | 3/3, 2/2 | 3/3, 2/2 | 3/3, 2/2 |
| CWRU | ball | 1/2 | 1/2 | 1/2 | 1/2 | 1/2 | 2/2 |
| CWRU | healthy, false | 1/1 | 1/1 | 1/1 | 0/1 | 0/1 | 0/1 |
| Ottawa | inner / combined | 4/4, 4/4 | 4/4, 4/4 | 4/4, 4/4 | 4/4, 4/4 | 4/4, 4/4 | 4/4, 4/4 |
| Ottawa | outer | 0/4 (4w) | 0/4 (4w) | 0/4 (4w) | 0/4 (4m) | 0/4 (4m) | 0/4 (4m) |
| Ottawa | ball | 0/4 (2w 2m) | 0/4 (3w 1m) | 0/4 (3w 1m) | 0/4 (1w 3m) | 0/4 (4m) | 0/4 (4m) |
| Ottawa | healthy, false | 0/4 | 0/4 | 0/4 | 1/4 | 0/4 | 0/4 |
| UORED | inner / outer | 4/4, 4/4 | 4/4, 4/4 | 4/4, 4/4 | 4/4, 4/4 | 4/4, 4/4 | 4/4, 4/4 |
| UORED | ball / cage | 2/4, 0/4 | 2/4, 0/4 | 2/4, 0/4 | 2/4, 0/4 | 2/4, 0/4 | 3/4, 1/4 |
| UORED | healthy, false | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 | 7/8 |
| Paderborn (CC BY-NC) | outer | 39/40 [87-100 %] | 39/40 | 39/40 | 39/40 | 38/40 | 23/40 [42-72 %] |
| Paderborn (CC BY-NC) | inner | 34/40 [71-93 %] | 34/40 | 34/40 | 38/40 [84-99 %] | 32/40 (7w) | 3/40 [3-20 %] |
| Paderborn (CC BY-NC) | healthy, false | 18/40 [31-60 %] | 19/40 | 18/40 | 30/40 [60-86 %] | 30/40 | 30/40 |

Paired against the baseline on the test part (better / same / worse of 172): 13.3 kHz 2-4: 0 / 171 / 1. 26.7 kHz 2-4: 0 / 172 / 0. 10 kHz 2-4.9: 4 / 156 / 12. 13.3 kHz 2-6: 11 / 144 / 17. 13.3 kHz 3-6: 8 / 142 / 22. 13.3 kHz 4-6: 8 / 102 / 62. 26.7 kHz 2-6: 11 / 144 / 17. Tune part: 2-6 kHz 12 / 165 / 19, 4-6 kHz 6 / 123 / 67.

- **The rate alone changes nothing.** With the same band, 13.33 and 26.67 kHz give the baseline. The envelope depends on the band, not on the rate.
- **Wider or higher bands are worse overall.** 2-6 kHz finds 4 more Paderborn inner ring records (34 to 38 of 40) but raises the Paderborn false calls from 18 to 30 of 40 and adds an Ottawa false call. 4-6 kHz loses the Paderborn faults (inner 3 of 40, outer 23 of 40).
- **Single gains are too small to count:** CWRU ball 2 of 2 and the CWRU healthy file quiet in 4-6 kHz (n = 2 and n = 1, and CWRU at 12 kHz does not test this band properly), UORED ball 3 of 4.
- **Ottawa outer race:** the wrong inner race suspect disappears above 4 kHz (4 wrong become 4 missed), the outer race is still not found.
- **Simulated regression:** not run for other bands. The simulated impacts ring at 3 kHz by construction, so the simulation can only confirm 2-4 kHz; it has no information about real resonances.

### Node cost (assumed scaling, `ext_cost.py`)

| Chain rate | Extra CPU per axis and cycle | Tuned, 10 min (days) | Tuned, 1 h (days) |
| --- | ---: | ---: | ---: |
| 10 kHz (today) | 0 (913 ms in total) | 388 | 1296 |
| 13.333 kHz | +242 ms | 375 | 1270 |
| 26.667 kHz | +838 ms | 347 | 1212 |

Assumed: resampler and envelope time scale with the rate; no resampler at the sensor rate; memory unchanged in a streaming chain that stores the envelope at 2.5 kHz.

### Recommendation B

**Drop** both the higher chain rate and the bands above 4 kHz as defaults. Keep 10 kHz and 2-4 kHz. A band setting per installation, chosen from a learning recording of the machine, stays the open option of `real-bearing-data.md`; these records give no reason for a global change.

## C. One axis against three

| Data set | Vibration channels | Fair test of axes? |
| --- | --- | --- |
| CWRU | accelerometers at the drive end (DE), the fan end (FE) and on the base plate (BA); file 98 has DE and FE, file 3007 only DE | no: three places on the rig, each with one direction, not three axes at one bearing |
| Ottawa | one accelerometer (`Channel_1`) and the encoder (`Channel_2`) | no |
| UORED | one accelerometer (column 0); column 1 is a second low-level signal (taken to be the microphone of the data set title), columns 2 and 3 hold single values (speed, 400), column 4 was not identified | no |
| Paderborn (CC BY-NC) | one vibration channel (`vibration_1`); the rest are motor currents, speed, torque, force, temperature | no |

**No public record here supports a test of one against three axes.** The only thing that can be measured is what a second measuring point adds on CWRU (`window_axes.py`, fault always in the drive end bearing, unchanged chain, 8 files, all test part and in-sample for nothing):

| File | Damage | DE (baseline) | FE | BA | Any channel |
| --- | --- | --- | --- | --- | --- |
| 98 | none | false (inner) | quiet | – | false |
| 106 | inner | inner, ball | inner, ball | inner, ball | inner, ball |
| 210 | inner | inner, ball, cage | inner, ball | inner, ball, cage | inner, ball, cage |
| 131 | outer | outer, inner, cage | outer, inner, cage | outer, cage | outer, inner, cage |
| 145 | outer | outer, inner, cage | outer, cage | outer, ball | outer, inner, ball, cage |
| 235 | outer | outer, cage | outer, inner, cage | outer, cage | outer, inner, cage |
| 223 | ball | wrong (inner) | missed | missed | wrong |
| 3007 | ball | outer, ball | – | – | outer, ball |

- The races are found at every measuring point (5 of 5 on DE, FE and BA). OR-ing the channels adds no found fault and more extra suspects (145 and 235). The other points miss the ball fault 223 too.
- The healthy file is quiet at the fan end (1 file).

**Argument without data.** A radial load makes a race fault strongest in the load direction, and the resonance that carries the impacts has its own direction; the best single axis depends on the mounting. Three axes guard against a badly chosen axis, they do not add independent evidence: the three envelope spectra carry the same impact train. Any-axis fusion raises the false calls with the number of axes (with the baseline's false call rates per axis up to three times as many chances), unless a line must appear in two axes, which then loses weak faults. The cheap alternative is to pick the axis once, in the learning phase, as the one with the highest band RMS or envelope contrast, and to analyse that axis only.

**Cost of three axes** (`window_axes_energy.csv`): +1826 ms CPU per cycle (2 × 913 ms, `order_analysis/budget.py`), +1.2 MiB work memory unless the axes run one after the other, total 2.7 s, above the 2 s allowance. Battery, tuned firmware: 388 to 308 days at 10 min (-21 %) and 1296 to 1126 days at 1 h (-13 %) when the two extra analyses are added to today's computing; the direct port falls from 121 to 109 days.

**Recommendation C:** keep one axis. **Try on machine data:** record three axes in the learning phase on the target machine and compare the per-axis scores before deciding; this needs no firmware change beyond a recording.

## Looked at on the test part

- A and C: nothing was tuned; all test numbers are measurements of fixed variants.
- B: the band was chosen on the tune part by the criterion above, and the test tables of all twelve variants were printed in the same run. The reported choice (2-4 kHz) is the tune choice; no variant was changed afterwards.

## Reproduce

```powershell
$py = "../../../.venv/Scripts/python.exe"   # from the script folder
cd tools/research/detection_improvements
& $py -I window_length.py --cache <cache>
& $py -I window_sim.py --background <stage3-quiet60-20261204.xyz>
& $py -I window_band.py --data <docs/lokal/datasets> --cache <cache> --workers 3
& $py -I window_axes.py --data <docs/lokal/datasets>
& $py -I ext_cost.py
& $py -I test_ext.py
```

CSV files in `results/`: `window_length_records.csv`, `window_length_summary.csv`, `window_length_paired.csv`, `window_accumulate_records.csv`, `window_accumulate_paderborn_records.csv`, `window_accumulate_summary.csv`, `window_energy.csv`, `window_sim.csv`, `window_band_records.csv`, `window_band_summary.csv`, `window_band_choice.csv`, `window_axes_cwru.csv`, `window_axes_energy.csv`.
